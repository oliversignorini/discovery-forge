"""Scripted LLM client used by every test — free, deterministic, offline (design §8)."""

import hashlib
import json
from collections.abc import AsyncIterator
from typing import Any

from asgiref.sync import sync_to_async

from .base import Delta, LLMResponse, check_daily_spend_cap


def fingerprint(messages: list[dict[str, Any]]) -> str:
    payload = json.dumps(messages, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode()).hexdigest()


class FakeLLMClient:
    """Responses are keyed by the fingerprint of the message list. Register a
    response with `.script(messages, text)` before calling stream/complete."""

    def __init__(self) -> None:
        self._scripted: dict[str, str] = {}
        self.default_response = "This is a fake LLM response."

    def script(self, messages: list[dict[str, Any]], text: str) -> None:
        self._scripted[fingerprint(messages)] = text

    def _resolve(self, messages: list[dict[str, Any]]) -> str:
        return self._scripted.get(fingerprint(messages), self.default_response)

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
        )
