"""Live Anthropic-backed LLMClient. NOT implemented in Phase 0 — a later worktree
(assistant-stream / assistant-core) owns this per the Phase 0 brief."""

from collections.abc import AsyncIterator
from typing import Any

from .base import Delta, LLMResponse


class AnthropicClient:
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        raise NotImplementedError("AnthropicClient is implemented by a later worktree.")

    async def stream(
        self, messages: list[dict[str, Any]], *, tools: list[dict[str, Any]] | None = None, **params: Any
    ) -> AsyncIterator[Delta]:
        raise NotImplementedError("AnthropicClient is implemented by a later worktree.")
        yield  # pragma: no cover — makes this an async generator

    async def complete(
        self, messages: list[dict[str, Any]], *, tools: list[dict[str, Any]] | None = None, **params: Any
    ) -> LLMResponse:
        raise NotImplementedError("AnthropicClient is implemented by a later worktree.")
