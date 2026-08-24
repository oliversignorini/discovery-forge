import pytest
from django.test import override_settings

from assistant.llm.base import DailySpendCapExceeded, check_daily_spend_cap
from assistant.llm.fake import FakeLLMClient
from assistant.models import LLMCall

pytestmark = pytest.mark.django_db


async def _drain(aiter):
    return [chunk async for chunk in aiter]


@pytest.mark.asyncio
async def test_fake_client_returns_scripted_response():
    client = FakeLLMClient()
    messages = [{"role": "user", "content": "hello"}]
    client.script(messages, "scripted reply")

    response = await client.complete(messages)

    assert response.text == "scripted reply"


@pytest.mark.asyncio
async def test_fake_client_streams_default_when_unscripted():
    client = FakeLLMClient()
    deltas = await _drain(client.stream([{"role": "user", "content": "anything"}]))

    assert deltas[-1].done is True
    assert "".join(d.text for d in deltas).strip() == client.default_response


def test_daily_spend_cap_blocks_once_exceeded():
    LLMCall.objects.create(provider="anthropic", model="claude", prompt_hash="x", cost_estimate=10)

    with override_settings(LLM_DAILY_COST_CAP=5.0):
        with pytest.raises(DailySpendCapExceeded):
            check_daily_spend_cap()


def test_daily_spend_cap_allows_when_under_cap():
    LLMCall.objects.create(provider="anthropic", model="claude", prompt_hash="x", cost_estimate=1)

    with override_settings(LLM_DAILY_COST_CAP=5.0):
        check_daily_spend_cap()  # should not raise
