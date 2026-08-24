"""Scripted LLM client used by every test — free, deterministic, offline (design §8)."""

import hashlib
import json
from collections.abc import AsyncIterator
from typing import Any

from asgiref.sync import sync_to_async

from .base import Delta, LLMResponse, ToolCall, check_daily_spend_cap


def fingerprint(messages: list[dict[str, Any]]) -> str:
    payload = json.dumps(messages, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode()).hexdigest()


class FakeLLMClient:
    """Responses are keyed by the fingerprint of the message list. Register a
    response with `.script(messages, text)` before calling stream/complete."""

    def __init__(self) -> None:
        self._scripted: dict[str, str] = {}
        self._scripted_tool_calls: dict[str, list[ToolCall]] = {}
        self.default_response = "This is a fake LLM response."

    def script(self, messages: list[dict[str, Any]], text: str) -> None:
        self._scripted[fingerprint(messages)] = text

    def script_tool_use(
        self, messages: list[dict[str, Any]], tool_calls: list[ToolCall], text: str = ""
    ) -> None:
        """Register a scripted tool-use response for `complete()` — the hybrid
        loop resolves tool calls via complete(), never stream(), so that's the
        only method that needs to return them (see assistant/services/chat.py)."""
        fp = fingerprint(messages)
        self._scripted[fp] = text
        self._scripted_tool_calls[fp] = tool_calls

    def _resolve(self, messages: list[dict[str, Any]]) -> str:
        return self._scripted.get(fingerprint(messages), self.default_response)

    def _resolve_tool_calls(self, messages: list[dict[str, Any]]) -> list[ToolCall]:
        return self._scripted_tool_calls.get(fingerprint(messages), [])

    async def stream(
        self, messages: list[dict[str, Any]], *, tools: list[dict[str, Any]] | None = None, **params: Any
    ) -> AsyncIterator[Delta]:
        await sync_to_async(check_daily_spend_cap)()
        text = self._resolve(messages)
        for word in text.split(" "):
            yield Delta(text=word + " ")
        yield Delta(done=True)

    async def complete(
        self, messages: list[dict[str, Any]], *, tools: list[dict[str, Any]] | None = None, **params: Any
    ) -> LLMResponse:
        await sync_to_async(check_daily_spend_cap)()
        text = self._resolve(messages)
        return LLMResponse(
            text=text,
            input_tokens=sum(len(m.get("content", "")) for m in messages) // 4,
            output_tokens=len(text) // 4,
            tool_calls=self._resolve_tool_calls(messages),
        )
