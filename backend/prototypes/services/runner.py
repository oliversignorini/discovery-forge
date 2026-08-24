"""The prototype runner — design §7. One generic runner executes any prototype
because a prototype is data: prompt + context recipe + tool allowlist.

`run_evaluation` enqueues via the Django 6.0 Tasks API and returns immediately
(a ten-case run is roughly a minute of background work — fine backgrounded,
looks broken synchronously). `execute_run` is the actual work, kept as a plain
async function taking an injected LLM client so it's testable without touching
settings.LLM_CLIENT — `execute_evaluation_run` (the enqueued task) resolves the
real client from settings and is the only place that does.
"""

import json
import re
from decimal import Decimal
from typing import Any

from asgiref.sync import sync_to_async
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.module_loading import import_string
from django_tasks import task

from ..models import AgentPrototype, EvaluationResult, EvaluationRun, PromptVersion, TestCase
from .assertions import evaluate_assertions
from .context import get_context_provider
from .cost import CostCapExceeded, check_prototype_cost_cap
from .judge import run_judge

DEFAULT_PROTOTYPE_MODEL = "claude-sonnet-4-5"
DEFAULT_JUDGE_MODEL = "claude-opus-4-5"

# Placeholder per-1k-token rates — design gives no pricing table and
# AnthropicClient is still a stub. Used only to produce a deterministic,
# non-None cost_estimate for the cost cap and the UI; revisit once real
# pricing is wired in.
_INPUT_COST_PER_1K = Decimal("0.003")
_OUTPUT_COST_PER_1K = Decimal("0.015")

_REF_TOKEN_RE = re.compile(r"\[([a-zA-Z]+:[\w:]+)\]")


def estimate_cost(input_tokens: int, output_tokens: int) -> Decimal:
    return (Decimal(input_tokens) / 1000 * _INPUT_COST_PER_1K) + (
        Decimal(output_tokens) / 1000 * _OUTPUT_COST_PER_1K
    )


def run_evaluation(
    prototype: AgentPrototype,
    prompt_version: PromptVersion,
    test_case_ids: list[int],
    *,
    triggered_by=None,
) -> EvaluationRun:
    if prompt_version.prototype_id != prototype.pk:
        raise ValueError("prompt_version does not belong to this prototype")

    test_cases = list(TestCase.objects.filter(prototype=prototype, pk__in=test_case_ids))
    found_ids = {tc.pk for tc in test_cases}
    missing = [tc_id for tc_id in test_case_ids if tc_id not in found_ids]
    if missing:
        raise ValueError(f"test cases not found on prototype {prototype.pk}: {missing}")

    with transaction.atomic():
        for test_case in test_cases:
            test_case.freeze()
        run = EvaluationRun.objects.create(
            prototype=prototype,
            prompt_version=prompt_version,
            provider="anthropic",
            model_id=getattr(settings, "LLM_PROTOTYPE_MODEL", DEFAULT_PROTOTYPE_MODEL),
            test_case_ids=list(test_case_ids),
            triggered_by=triggered_by,
        )

    execute_evaluation_run.enqueue(run.pk)
    return run


def _build_messages(
    prompt_version: PromptVersion, context_suffix: str, test_case: TestCase
) -> list[dict[str, Any]]:
    system_prompt = prompt_version.system_prompt
    if context_suffix:
        system_prompt = f"{system_prompt}\n\n{context_suffix}"
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": json.dumps(test_case.input)},
    ]


def _check_citations(raw_output: str, ref_map: dict[str, Any]) -> tuple[bool, bool]:
    """A lightweight, per-run analog of the chat citation resolver (design §5):
    any [ref:id] token the output emits that isn't in this run's own context
    ref_map is a hallucinated citation. There's no ChatCitation-equivalent for
    prototype runs in the schema, so this only sets the two result flags."""
    tokens = _REF_TOKEN_RE.findall(raw_output)
    if not tokens:
        return False, False
    hallucinated = any(token not in ref_map for token in tokens)
    return True, hallucinated


async def _mark_skipped(run: EvaluationRun, test_case: TestCase) -> None:
    await EvaluationResult.objects.acreate(
        run=run,
        test_case=test_case,
        raw_output="",
        assertion_results=[],
        token_usage={"status": "skipped_cost_cap"},
    )


async def execute_run(run_id: int, llm_client: Any) -> None:
    run = await EvaluationRun.objects.select_related("prototype", "prompt_version").aget(pk=run_id)
    run.started_at = timezone.now()
    await run.asave(update_fields=["started_at", "updated_at"])

    test_cases = {tc.pk: tc async for tc in TestCase.objects.filter(pk__in=run.test_case_ids)}
    context_provider = get_context_provider()
    judge_model = getattr(settings, "LLM_JUDGE_MODEL", DEFAULT_JUDGE_MODEL)

    for test_case_id in run.test_case_ids:
        test_case = test_cases.get(test_case_id)
        if test_case is None:
            continue

        try:
            await sync_to_async(check_prototype_cost_cap)()
        except CostCapExceeded:
            await _mark_skipped(run, test_case)
            continue

        context_result = await sync_to_async(context_provider.build)(run.prototype, test_case)
        messages = _build_messages(run.prompt_version, context_result.system_prompt_suffix, test_case)

        started = timezone.now()
        response = await llm_client.complete(messages, model=run.model_id)
        latency_ms = int((timezone.now() - started).total_seconds() * 1000)

        assertion_results = evaluate_assertions(
            test_case.assertions, response.text, run.prototype.output_schema
        )
        judge_result = await run_judge(
            llm_client,
            expected_behaviour=test_case.expected_behaviour,
            raw_output=response.text,
            judge_model=judge_model,
        )
        citation_flag, hallucination_flag = _check_citations(response.text, context_result.ref_map)

        await EvaluationResult.objects.acreate(
            run=run,
            test_case=test_case,
            raw_output=response.text,
            assertion_results=assertion_results,
            judge_score=judge_result.score,
            judge_rationale=judge_result.rationale,
            judge_model=judge_result.judge_model,
            hallucination_flag=hallucination_flag,
            citation_flag=citation_flag,
            latency_ms=latency_ms,
            token_usage={
                "input_tokens": response.input_tokens,
                "output_tokens": response.output_tokens,
            },
            cost_estimate=estimate_cost(response.input_tokens, response.output_tokens),
        )

    run.finished_at = timezone.now()
    await run.asave(update_fields=["finished_at", "updated_at"])


@task()
async def execute_evaluation_run(run_id: int) -> None:
    """The enqueued task. The only place that resolves the real LLM client from
    settings.LLM_CLIENT — everything else takes it as a parameter."""
    llm_client_cls = import_string(settings.LLM_CLIENT)
    await execute_run(run_id, llm_client_cls())
