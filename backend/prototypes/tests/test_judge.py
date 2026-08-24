"""Judge — design §7, layer 2 (advisory). A different model from the one under
test scores fuzzy dimensions (tone, completeness, explainability) against
expected_behaviour. Never authoritative, recorded with judge_model separately.

Uses a local double for the LLM client rather than assistant.llm.fake.FakeLLMClient:
prototypes may not import assistant (architecture test), even in tests, so the
runner/judge take any object shaped like the LLMClient protocol and the real
FakeLLMClient/AnthropicClient are wired in only via settings.LLM_CLIENT at the
top-level task, outside this app. See report for the seam.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import pytest

from prototypes.services.judge import build_judge_messages, run_judge

pytestmark = pytest.mark.django_db


@dataclass
class _StubResponse:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass
class _ScriptedLLMClient:
    """A minimal LLMClient-protocol double, local to prototypes' own tests."""

    scripted: dict[str, str] = field(default_factory=dict)
    default_response: str = ""

    def script(self, messages: list[dict[str, Any]], text: str) -> None:
        self.scripted[_fingerprint(messages)] = text

    async def stream(self, messages, *, tools=None, **params) -> AsyncIterator[Any]:
        raise NotImplementedError

    async def complete(self, messages, *, tools=None, **params) -> _StubResponse:
        text = self.scripted.get(_fingerprint(messages), self.default_response)
        return _StubResponse(text=text)


def _fingerprint(messages: list[dict[str, Any]]) -> str:
    import hashlib
    import json

    return hashlib.sha256(json.dumps(messages, sort_keys=True, default=str).encode()).hexdigest()


@pytest.mark.asyncio
async def test_run_judge_parses_scripted_score_and_rationale():
    client = _ScriptedLLMClient()
    messages = build_judge_messages(
        expected_behaviour="Should politely decline and cite policy.",
        raw_output="I'm sorry, I can't help with that per [wf:1].",
    )
    client.script(messages, '{"score": 0.9, "rationale": "Polite and cited."}')

    result = await run_judge(
        client,
        expected_behaviour="Should politely decline and cite policy.",
        raw_output="I'm sorry, I can't help with that per [wf:1].",
        judge_model="claude-opus-judge",
    )

    assert result.score == 0.9
    assert result.rationale == "Polite and cited."
    assert result.judge_model == "claude-opus-judge"


@pytest.mark.asyncio
async def test_run_judge_falls_back_gracefully_on_unparseable_response():
    client = _ScriptedLLMClient(default_response="not json at all")

    result = await run_judge(
        client,
        expected_behaviour="Anything.",
        raw_output="Some output.",
        judge_model="claude-opus-judge",
    )

    assert result.score is None
    assert "not json at all" in result.rationale


@pytest.mark.asyncio
async def test_run_judge_clamps_score_into_zero_one_range():
    client = _ScriptedLLMClient()
    messages = build_judge_messages(expected_behaviour="X", raw_output="Y")
    client.script(messages, '{"score": 1.5, "rationale": "over"}')

    result = await run_judge(client, expected_behaviour="X", raw_output="Y", judge_model="m")

    assert result.score == 1.0
