"""LLMClient protocol — design §8. Implementations: FakeLLMClient (tests, default
in Phase 0), AnthropicClient (stub only — a later worktree owns it)."""

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class Delta:
    """One streamed chunk of an assistant response."""

    text: str = ""
    done: bool = False
    # Set on the terminal (done=True) delta by clients that write an LLMCall
    # row per call (AnthropicClient). None for clients that don't (FakeLLMClient).
    llm_call_id: int | None = None


@dataclass
class ToolCall:
    """A tool-use request emitted by the model. `id` is the provider's tool-use
    id, echoed back in the tool_result block so the model can match its request
    to the response."""

    id: str
    name: str
    input: dict[str, Any] = field(default_factory=dict)


@dataclass
class LLMResponse:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0
    stop_reason: str = "end_turn"
    raw: dict[str, Any] = field(default_factory=dict)
    tool_calls: list[ToolCall] = field(default_factory=list)
    # Set by clients that write an LLMCall row per call (AnthropicClient).
    llm_call_id: int | None = None


class LLMClient(Protocol):
    async def stream(
        self, messages: list[dict[str, Any]], *, tools: list[dict[str, Any]] | None = None, **params: Any
    ) -> AsyncIterator[Delta]: ...

    async def complete(
        self, messages: list[dict[str, Any]], *, tools: list[dict[str, Any]] | None = None, **params: Any
    ) -> LLMResponse: ...


class DailySpendCapExceeded(Exception):
    """Raised when today's summed LLMCall.cost_estimate exceeds settings.LLM_DAILY_COST_CAP."""


def check_daily_spend_cap() -> None:
    from django.conf import settings
    from django.db.models import Sum
    from django.utils import timezone

    from assistant.models import LLMCall

    today = timezone.now().date()
    spent = (
        LLMCall.objects.filter(created_at__date=today).aggregate(total=Sum("cost_estimate"))["total"] or 0
    )
    if float(spent) >= settings.LLM_DAILY_COST_CAP:
        raise DailySpendCapExceeded(
            f"Daily LLM spend cap of {settings.LLM_DAILY_COST_CAP} reached (spent {spent})."
        )
