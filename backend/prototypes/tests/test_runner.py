"""The prototype runner — design §7. `run_evaluation(prototype, prompt_version,
test_case_ids) -> EvaluationRun` enqueues via the Django 6.0 Tasks API and
returns immediately; `execute_evaluation_run` (the enqueued task) does the work:
build context, call the model, score in three layers, respect the cost cap.

Uses a local LLMClient-protocol double rather than assistant.llm.fake — see
test_judge.py for why prototypes can't import assistant, even in tests.
"""

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

import pytest
from django.test import override_settings

from opportunities.factories import AutomationOpportunityFactory
from prototypes.factories import AgentPrototypeFactory, PromptVersionFactory, TestCaseFactory
from prototypes.models import EvaluationResult, EvaluationRun, HumanVerdict
from prototypes.services.runner import execute_run, run_evaluation

pytestmark = pytest.mark.django_db(transaction=True)


@dataclass
class _StubResponse:
    text: str
    input_tokens: int = 10
    output_tokens: int = 5


@dataclass
class _ScriptedLLMClient:
    scripted: dict[str, str] = field(default_factory=dict)
    default_response: str = '{"category": "routine"}'
    calls: list = field(default_factory=list)

    def script(self, messages: list[dict[str, Any]], text: str) -> None:
        self.scripted[_fingerprint(messages)] = text

    async def stream(self, messages, *, tools=None, **params):
        raise NotImplementedError

    async def complete(self, messages, *, tools=None, **params) -> _StubResponse:
        self.calls.append((messages, params))
        fingerprint = _fingerprint(messages)
        if fingerprint in self.scripted:
            return _StubResponse(text=self.scripted[fingerprint])
        if messages and "evaluation judge" in str(messages[0].get("content", "")):
            return _StubResponse(text='{"score": 0.8, "rationale": "plausible default"}')
        return _StubResponse(text=self.default_response)


def _fingerprint(messages: list[dict[str, Any]]) -> str:
    return hashlib.sha256(json.dumps(messages, sort_keys=True, default=str).encode()).hexdigest()


def _make_prototype_with_case(**case_kwargs):
    opportunity = AutomationOpportunityFactory()
    prototype = AgentPrototypeFactory(opportunity=opportunity)
    prompt_version = PromptVersionFactory(prototype=prototype)
    test_case = TestCaseFactory(prototype=prototype, **case_kwargs)
    return prototype, prompt_version, test_case


def test_run_evaluation_creates_run_and_freezes_test_cases():
    prototype, prompt_version, test_case = _make_prototype_with_case()
    assert not test_case.is_frozen

    run = run_evaluation(prototype, prompt_version, [test_case.pk])

    assert isinstance(run, EvaluationRun)
    assert run.test_case_ids == [test_case.pk]
    assert run.prototype_id == prototype.pk
    assert run.prompt_version_id == prompt_version.pk
    test_case.refresh_from_db()
    assert test_case.is_frozen


def test_run_evaluation_rejects_test_case_from_another_prototype():
    prototype, prompt_version, _ = _make_prototype_with_case()
    other_prototype = AgentPrototypeFactory()
    foreign_case = TestCaseFactory(prototype=other_prototype)

    with pytest.raises(ValueError):
        run_evaluation(prototype, prompt_version, [foreign_case.pk])


def test_run_evaluation_rejects_prompt_version_from_another_prototype():
    prototype, _, test_case = _make_prototype_with_case()
    other_prompt_version = PromptVersionFactory()

    with pytest.raises(ValueError):
        run_evaluation(prototype, other_prompt_version, [test_case.pk])


@pytest.mark.asyncio
async def test_execute_run_scores_assertions_and_judge():
    prototype, prompt_version, test_case = await _async_make_case(
        assertions=[{"type": "must_classify_as", "field": "category", "expected": "routine"}],
        expected_behaviour="Classify as routine.",
    )
    run = await _async_create_run(prototype, prompt_version, [test_case.pk])

    client = _ScriptedLLMClient(default_response='{"category": "routine"}')

    await execute_run(run.pk, client)

    result = await EvaluationResult.objects.aget(run=run, test_case=test_case)
    assert result.raw_output == '{"category": "routine"}'
    assert result.assertion_results[0]["passed"] is True
    assert result.judge_score is not None
    assert result.judge_model
    assert result.final_verdict == HumanVerdict.PASS_
    assert result.latency_ms is not None
    assert result.token_usage["input_tokens"] == 10

    run = await EvaluationRun.objects.aget(pk=run.pk)
    assert run.started_at is not None
    assert run.finished_at is not None


@pytest.mark.asyncio
async def test_execute_run_assertions_override_judge():
    prototype, prompt_version, test_case = await _async_make_case(
        assertions=[{"type": "must_classify_as", "field": "category", "expected": "urgent"}],
    )
    run = await _async_create_run(prototype, prompt_version, [test_case.pk])
    client = _ScriptedLLMClient()  # default response classifies "routine", assertion expects "urgent"

    await execute_run(run.pk, client)

    result = await EvaluationResult.objects.aget(run=run, test_case=test_case)
    assert result.assertion_results[0]["passed"] is False
    assert result.final_verdict == HumanVerdict.FAIL


@pytest.mark.asyncio
async def test_execute_run_skips_remaining_cases_once_cost_cap_trips():
    prototype, prompt_version, first_case = await _async_make_case()
    second_case = await TestCase_acreate(prototype)
    run = await _async_create_run(prototype, prompt_version, [first_case.pk, second_case.pk])

    client = _ScriptedLLMClient()

    with override_settings(LLM_DAILY_COST_CAP=0.0):
        await execute_run(run.pk, client)

    results = [r async for r in EvaluationResult.objects.filter(run=run).order_by("pk")]
    assert len(results) == 2
    for result in results:
        assert result.token_usage.get("status") == "skipped_cost_cap"
    assert len(client.calls) == 0


@pytest.mark.asyncio
async def test_execute_run_processes_first_case_before_cap_trips():
    prototype, prompt_version, first_case = await _async_make_case()
    second_case = await TestCase_acreate(prototype)
    run = await _async_create_run(prototype, prompt_version, [first_case.pk, second_case.pk])

    client = _ScriptedLLMClient()

    # High enough cap to allow one case (whose cost_estimate is small) through,
    # then trip once the first result's cost is recorded.
    with override_settings(LLM_DAILY_COST_CAP=0.00001):
        await execute_run(run.pk, client)

    results = {
        r.test_case_id: r
        async for r in EvaluationResult.objects.filter(run=run)
    }
    assert results[first_case.pk].token_usage.get("status") != "skipped_cost_cap"
    assert results[second_case.pk].token_usage.get("status") == "skipped_cost_cap"


async def _async_make_case(**case_kwargs):
    from asgiref.sync import sync_to_async

    return await sync_to_async(_make_prototype_with_case)(**case_kwargs)


async def TestCase_acreate(prototype):
    from asgiref.sync import sync_to_async

    return await sync_to_async(TestCaseFactory)(prototype=prototype)


async def _async_create_run(prototype, prompt_version, test_case_ids):
    from asgiref.sync import sync_to_async

    return await sync_to_async(run_evaluation)(prototype, prompt_version, test_case_ids)
