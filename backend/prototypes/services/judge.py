"""Judge — design §7, layer 2 (advisory). Scores fuzzy dimensions (tone,
completeness, explainability) against `expected_behaviour`. Recorded with
`judge_model`, never authoritative — `EvaluationResult.final_verdict` never lets
a judge score override an assertion failure.

Takes any object shaped like the `LLMClient` protocol (`assistant.llm.base`) as a
plain argument rather than importing it: `prototypes` may not import `assistant`
(architecture test), so the concrete client is resolved elsewhere (via
settings.LLM_CLIENT) and handed in here.
"""

import json
from dataclasses import dataclass
from typing import Any, Protocol


class _LLMClientLike(Protocol):
    async def complete(
        self, messages: list[dict[str, Any]], *, tools: list[dict[str, Any]] | None = None, **params: Any
    ) -> Any: ...


@dataclass
class JudgeResult:
    score: float | None
    rationale: str
    judge_model: str


JUDGE_SYSTEM_PROMPT = (
    "You are an evaluation judge scoring an AI assistant's output against expected "
    "behaviour. Respond with a JSON object: {\"score\": <float 0-1>, \"rationale\": "
    "<one sentence>}. Score tone, completeness and explainability — you are advisory "
    "only, never authoritative over deterministic assertions."
)


def build_judge_messages(*, expected_behaviour: str, raw_output: str) -> list[dict[str, Any]]:
    return [
        {"role": "system", "content": JUDGE_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"Expected behaviour: {expected_behaviour}\n\nActual output:\n{raw_output}"
            ),
        },
    ]


def _clamp(score: float) -> float:
    return max(0.0, min(1.0, score))


async def run_judge(
    llm_client: _LLMClientLike,
    *,
    expected_behaviour: str,
    raw_output: str,
    judge_model: str,
) -> JudgeResult:
    messages = build_judge_messages(expected_behaviour=expected_behaviour, raw_output=raw_output)
    response = await llm_client.complete(messages, model=judge_model)
    try:
        parsed = json.loads(response.text)
        score = _clamp(float(parsed["score"]))
        rationale = str(parsed["rationale"])
    except (json.JSONDecodeError, KeyError, TypeError, ValueError):
        return JudgeResult(score=None, rationale=response.text, judge_model=judge_model)
    return JudgeResult(score=score, rationale=rationale, judge_model=judge_model)
