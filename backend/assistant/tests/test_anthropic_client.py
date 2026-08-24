"""AnthropicClient tests. No network call is ever made: the SDK's
`AsyncAnthropic` client is constructed for real (that alone does no I/O), then
its `.messages.create` / `.messages.stream` are monkeypatched with fakes that
mimic the shapes this client reads from a response."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from django.test import override_settings

from assistant.llm.anthropic_client import AnthropicClient, estimate_cost
from assistant.llm.base import DailySpendCapExceeded
from assistant.models import LLMCall

pytestmark = pytest.mark.django_db(transaction=True)


class _FakeMessageStream:
    def __init__(self, chunks, final_message):
        self._chunks = chunks
        self._final_message = final_message

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    @property
    def text_stream(self):
        return self._agen()

    async def _agen(self):
        for chunk in self._chunks:
            yield chunk

    async def get_final_message(self):
        return self._final_message


def _make_client(**overrides):
    client = AnthropicClient(api_key="test-key", **overrides)
    return client


@pytest.mark.asyncio
async def test_complete_returns_text_writes_llm_call_and_reports_tool_calls():
    client = _make_client()
    response = SimpleNamespace(
        content=[
            SimpleNamespace(type="text", text="Here is the answer."),
            SimpleNamespace(
                type="tool_use", id="tool_1", name="get_opportunity", input={"opportunity_id": 3}
            ),
        ],
        usage=SimpleNamespace(input_tokens=100, output_tokens=20),
        stop_reason="tool_use",
    )
    client._client.messages.create = AsyncMock(return_value=response)

    result = await client.complete([{"role": "system", "content": "sys"}, {"role": "user", "content": "hi"}])

    assert result.text == "Here is the answer."
    assert result.input_tokens == 100
    assert result.output_tokens == 20
    assert result.stop_reason == "tool_use"
    assert len(result.tool_calls) == 1
    assert result.tool_calls[0].name == "get_opportunity"
    assert result.tool_calls[0].input == {"opportunity_id": 3}

    call = await LLMCall.objects.aget(pk=result.llm_call_id)
    assert call.provider == "anthropic"
    assert call.input_tokens == 100
    assert call.output_tokens == 20
    assert call.cost_estimate == estimate_cost(call.model, 100, 20)

    # The system-role entry must never reach the SDK as a message — Anthropic
    # takes it as a top-level `system` kwarg.
    kwargs = client._client.messages.create.call_args.kwargs
    assert kwargs["system"] == "sys"
    assert kwargs["messages"] == [{"role": "user", "content": "hi"}]


@pytest.mark.asyncio
async def test_complete_refuses_once_daily_cap_exceeded():
    await LLMCall.objects.acreate(provider="anthropic", model="claude", prompt_hash="x", cost_estimate=999)
    client = _make_client()
    client._client.messages.create = AsyncMock()

    with override_settings(LLM_DAILY_COST_CAP=1.0):
        with pytest.raises(DailySpendCapExceeded):
            await client.complete([{"role": "user", "content": "hi"}])

    client._client.messages.create.assert_not_awaited()


@pytest.mark.asyncio
async def test_stream_yields_text_deltas_then_a_done_delta_with_llm_call_id():
    client = _make_client()
    final_message = SimpleNamespace(usage=SimpleNamespace(input_tokens=50, output_tokens=10))
    client._client.messages.stream = lambda **kwargs: _FakeMessageStream(["Hel", "lo"], final_message)

    deltas = [d async for d in client.stream([{"role": "user", "content": "hi"}])]

    assert [d.text for d in deltas[:-1]] == ["Hel", "lo"]
    assert deltas[-1].done is True
    assert deltas[-1].llm_call_id is not None

    call = await LLMCall.objects.aget(pk=deltas[-1].llm_call_id)
    assert call.input_tokens == 50
    assert call.output_tokens == 10


def test_estimate_cost_uses_the_pricing_table_and_falls_back_for_unknown_models():
    known = estimate_cost("claude-sonnet-4-5-20250929", 1000, 1000)
    assert known == estimate_cost("claude-sonnet-4-5", 1000, 1000)

    unknown = estimate_cost("some-future-model", 1000, 1000)
    assert unknown > 0
