"""Live Anthropic-backed LLMClient (design §8). Sonnet for chat; the judge
(Opus) is the `evaluation` worktree's concern — it takes a `model` kwarg on
`complete()` per `prototypes/services/judge.py`, so this client serves both.

Message convention: this codebase puts the system prompt as a
`{"role": "system", "content": ...}` entry at the front of the `messages` list
(see `prototypes/services/runner.py::_build_messages`,
`prototypes/services/judge.py::build_judge_messages`) rather than passing it as
a separate parameter, so every caller builds messages the same way regardless
of which LLMClient implementation is behind `settings.LLM_CLIENT`. The
Anthropic API itself takes `system` as a top-level parameter, not a message
role, so this client is the one place that peels it back off.
"""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import AsyncIterator
from decimal import Decimal
from typing import Any

from asgiref.sync import sync_to_async

from .base import Delta, LLMResponse, ToolCall, check_daily_spend_cap

DEFAULT_MODEL = "claude-sonnet-4-5-20250929"
DEFAULT_MAX_TOKENS = 4096

# Placeholder per-1k-token rates, matching the ones prototypes/services/runner.py
# already uses for the same reason: the design gives no pricing table. Kept as a
# small local table (not imported from prototypes) so this module's pricing
# doesn't silently drift if the eval runner's placeholder is ever tuned
# independently — same values today, deliberately not the same constant.
_PRICING_PER_1K: dict[str, tuple[Decimal, Decimal]] = {
    "claude-sonnet-4-5-20250929": (Decimal("0.003"), Decimal("0.015")),
    "claude-sonnet-4-5": (Decimal("0.003"), Decimal("0.015")),
    "claude-opus-4-5": (Decimal("0.015"), Decimal("0.075")),
}
_DEFAULT_PRICING = (Decimal("0.003"), Decimal("0.015"))


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> Decimal:
    input_rate, output_rate = _PRICING_PER_1K.get(model, _DEFAULT_PRICING)
    return (Decimal(input_tokens) / 1000 * input_rate) + (Decimal(output_tokens) / 1000 * output_rate)


def _prompt_hash(messages: list[dict[str, Any]]) -> str:
    payload = json.dumps(messages, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode()).hexdigest()


def _split_system(messages: list[dict[str, Any]]) -> tuple[str | None, list[dict[str, Any]]]:
    system_parts = [m["content"] for m in messages if m.get("role") == "system"]
    rest = [m for m in messages if m.get("role") != "system"]
    system = "\n\n".join(str(p) for p in system_parts) if system_parts else None
    return system, rest


def _record_llm_call(
    *, model: str, prompt_hash: str, input_tokens: int, output_tokens: int, latency_ms: int
) -> int:
    from assistant.models import LLMCall

    call = LLMCall.objects.create(
        provider="anthropic",
        model=model,
        prompt_hash=prompt_hash,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cost_estimate=estimate_cost(model, input_tokens, output_tokens),
        latency_ms=latency_ms,
    )
    return call.pk


class AnthropicClient:
    """Satisfies the `LLMClient` protocol against the real Anthropic API.
    Every `complete`/`stream` call checks `check_daily_spend_cap()` up front and
    writes one `LLMCall` row after the call completes, with tokens, a cost
    estimate and latency (design §8, worktree brief)."""

    def __init__(self, *, model: str | None = None, api_key: str | None = None) -> None:
        import anthropic
        from django.conf import settings

        self.model = model or getattr(settings, "ANTHROPIC_CHAT_MODEL", DEFAULT_MODEL)
        self._client = anthropic.AsyncAnthropic(api_key=api_key or settings.ANTHROPIC_API_KEY)

    async def complete(
        self, messages: list[dict[str, Any]], *, tools: list[dict[str, Any]] | None = None, **params: Any
    ) -> LLMResponse:
        await sync_to_async(check_daily_spend_cap)()

        model: str = params.pop("model", None) or self.model  # type: ignore[assignment]
        max_tokens = params.pop("max_tokens", DEFAULT_MAX_TOKENS)
        system, rest = _split_system(messages)

        kwargs: dict[str, Any] = {"model": model, "max_tokens": max_tokens, "messages": rest, **params}
        if system is not None:
            kwargs["system"] = system
        if tools:
            kwargs["tools"] = tools

        started = time.monotonic()
        response = await self._client.messages.create(**kwargs)
        latency_ms = int((time.monotonic() - started) * 1000)

        text = "".join(block.text for block in response.content if block.type == "text")
        tool_calls = [
            ToolCall(id=block.id, name=block.name, input=block.input)
            for block in response.content
            if block.type == "tool_use"
        ]

        llm_call_id = await sync_to_async(_record_llm_call)(
            model=model,
            prompt_hash=_prompt_hash(messages),
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            latency_ms=latency_ms,
        )

        return LLMResponse(
            text=text,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            stop_reason=response.stop_reason or "end_turn",
            raw=response.model_dump() if hasattr(response, "model_dump") else {},
            tool_calls=tool_calls,
            llm_call_id=llm_call_id,
        )

    async def stream(
        self, messages: list[dict[str, Any]], *, tools: list[dict[str, Any]] | None = None, **params: Any
    ) -> AsyncIterator[Delta]:
        await sync_to_async(check_daily_spend_cap)()

        model: str = params.pop("model", None) or self.model  # type: ignore[assignment]
        max_tokens = params.pop("max_tokens", DEFAULT_MAX_TOKENS)
        system, rest = _split_system(messages)

        kwargs: dict[str, Any] = {"model": model, "max_tokens": max_tokens, "messages": rest, **params}
        if system is not None:
            kwargs["system"] = system
        if tools:
            kwargs["tools"] = tools

        started = time.monotonic()
        async with self._client.messages.stream(**kwargs) as stream:
            async for text in stream.text_stream:
                yield Delta(text=text)
            final = await stream.get_final_message()

        latency_ms = int((time.monotonic() - started) * 1000)
        llm_call_id = await sync_to_async(_record_llm_call)(
            model=model,
            prompt_hash=_prompt_hash(messages),
            input_tokens=final.usage.input_tokens,
            output_tokens=final.usage.output_tokens,
            latency_ms=latency_ms,
        )

        yield Delta(done=True, llm_call_id=llm_call_id)
