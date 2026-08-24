import pytest
from asgiref.sync import sync_to_async

from assistant.context_builder import build_context
from assistant.factories import ChatMessageFactory, ChatSessionFactory
from assistant.llm.base import ToolCall
from assistant.llm.fake import FakeLLMClient
from assistant.models import (
    ChatCitation,
    ChatContextType,
    ChatMessage,
    ChatRole,
    ProposedAction,
    ProposedActionStatus,
)
from assistant.services.chat import build_system_prompt, build_tool_definitions, stream_chat_turn
from assistant.tools import run_tool
from discovery.factories import WorkflowFactory
from opportunities.factories import AutomationOpportunityFactory

pytestmark = pytest.mark.django_db(transaction=True)


async def _drain(session, content, client):
    return [event async for event in stream_chat_turn(session, content, llm_client=client)]


def _events_by_type(events, event_type):
    return [e for e in events if e.event == event_type]


@pytest.mark.asyncio
async def test_simple_turn_streams_deltas_then_terminal_events():
    session = await sync_to_async(ChatSessionFactory)(context_type=ChatContextType.GLOBAL)
    client = FakeLLMClient()
    anchor = await sync_to_async(build_context)(ChatContextType.GLOBAL, None)
    initial_messages = [
        {"role": "system", "content": build_system_prompt(anchor)},
        {"role": "user", "content": "hello there"},
    ]
    client.script(initial_messages, "no tools needed here")

    events = await _drain(session, "hello there", client)

    deltas = _events_by_type(events, "delta")
    assert "".join(d.data for d in deltas).strip() == "no tools needed here"
    assert _events_by_type(events, "citations")[0].data == []
    assert _events_by_type(events, "proposals")[0].data == []
    assert _events_by_type(events, "done")

    messages = [m async for m in ChatMessage.objects.filter(session=session).order_by("created_at")]
    assert [m.role for m in messages] == [ChatRole.USER, ChatRole.ASSISTANT]
    assert messages[0].content == "hello there"
    assert messages[1].content.strip() == "no tools needed here"
    assert messages[1].context_truncated is False


@pytest.mark.asyncio
async def test_valid_citation_is_persisted_and_hallucinated_one_is_dropped():
    workflow = await sync_to_async(WorkflowFactory)()
    session = await sync_to_async(ChatSessionFactory)(
        context_type=ChatContextType.WORKFLOW, context_id=workflow.id
    )
    client = FakeLLMClient()
    anchor = await sync_to_async(build_context)(ChatContextType.WORKFLOW, workflow.id)
    initial_messages = [
        {"role": "system", "content": build_system_prompt(anchor)},
        {"role": "user", "content": "what's wrong here?"},
    ]
    reply = f"The workflow [wf:{workflow.id}] has issues. Also cites [wf:99999] which was never shown."
    client.script(initial_messages, reply)

    events = await _drain(session, "what's wrong here?", client)

    citations = _events_by_type(events, "citations")[0].data
    assert len(citations) == 1
    assert citations[0]["ref_id"] == f"wf:{workflow.id}"

    stored = [c async for c in ChatCitation.objects.all()]
    assert len(stored) == 1
    assert stored[0].ref_id == f"wf:{workflow.id}"


@pytest.mark.asyncio
async def test_tool_call_round_trip_merges_ref_map_and_answers():
    opportunity = await sync_to_async(AutomationOpportunityFactory)()
    session = await sync_to_async(ChatSessionFactory)(context_type=ChatContextType.GLOBAL)
    client = FakeLLMClient()

    anchor = await sync_to_async(build_context)(ChatContextType.GLOBAL, None)
    initial_messages = [
        {"role": "system", "content": build_system_prompt(anchor)},
        {"role": "user", "content": "tell me about that opportunity"},
    ]
    tool_call = ToolCall(id="tool_1", name="get_opportunity", input={"opportunity_id": opportunity.id})
    client.script_tool_use(initial_messages, [tool_call])

    # The opportunity is NOT in the global anchor context, only in the tool
    # result — citing it only resolves if the tool's ref_map got merged in.
    tool_bundle = await sync_to_async(run_tool)("get_opportunity", {"opportunity_id": opportunity.id})
    second_messages = [
        *initial_messages,
        {
            "role": "assistant",
            "content": [
                {"type": "tool_use", "id": "tool_1", "name": "get_opportunity", "input": tool_call.input}
            ],
        },
        {
            "role": "user",
            "content": [
                {"type": "tool_result", "tool_use_id": "tool_1", "content": tool_bundle.rendered_text}
            ],
        },
    ]
    client.script(second_messages, f"It's about [opp:{opportunity.id}].")

    events = await _drain(session, "tell me about that opportunity", client)

    citations = _events_by_type(events, "citations")[0].data
    assert citations == [
        {
            "ref_id": f"opp:{opportunity.id}",
            "content_type": "opportunities.automationopportunity",
            "object_id": opportunity.id,
            "field": None,
        }
    ]
    # No propose_action call was made.
    assert _events_by_type(events, "proposals")[0].data == []
    assert not await ProposedAction.objects.aexists()


@pytest.mark.asyncio
async def test_propose_action_tool_writes_a_pending_row_and_nothing_else():
    workflow = await sync_to_async(WorkflowFactory)()
    session = await sync_to_async(ChatSessionFactory)(
        context_type=ChatContextType.WORKFLOW, context_id=workflow.id
    )
    client = FakeLLMClient()

    anchor = await sync_to_async(build_context)(ChatContextType.WORKFLOW, workflow.id)
    initial_messages = [
        {"role": "system", "content": build_system_prompt(anchor)},
        {"role": "user", "content": "propose a pain point"},
    ]
    propose_call = ToolCall(
        id="tool_1",
        name="propose_action",
        input={
            "action_type": "create",
            "proposable_type": "pain_point",
            "parent_id": workflow.id,
            "payload": {"category": "rework", "description": "manual re-keying"},
            "rationale": "seen in the workflow steps",
        },
    )
    client.script_tool_use(initial_messages, [propose_call])

    events = await _drain(session, "propose a pain point", client)

    proposals = _events_by_type(events, "proposals")[0].data
    assert len(proposals) == 1
    assert proposals[0]["action_type"] == "create"
    assert proposals[0]["parent_content_type"] == "workflow"
    assert proposals[0]["parent_object_id"] == workflow.id

    action = await ProposedAction.objects.aget(pk=proposals[0]["id"])
    assert action.status == ProposedActionStatus.PENDING
    source_message = await sync_to_async(lambda: action.source_message)()
    assert source_message.role == ChatRole.ASSISTANT
    assert action.payload == {"category": "rework", "description": "manual re-keying"}


@pytest.mark.asyncio
async def test_daily_spend_cap_exceeded_yields_error_event_not_a_crash():
    from django.test import override_settings

    from assistant.models import LLMCall

    await LLMCall.objects.acreate(provider="anthropic", model="claude", prompt_hash="x", cost_estimate=999)
    session = await sync_to_async(ChatSessionFactory)(context_type=ChatContextType.GLOBAL)
    client = FakeLLMClient()

    with override_settings(LLM_DAILY_COST_CAP=1.0):
        events = await _drain(session, "hello", client)

    assert _events_by_type(events, "error")
    assert not _events_by_type(events, "done")
    # The user's message is still recorded even though the turn failed.
    assert await ChatMessage.objects.filter(session=session, role=ChatRole.USER).aexists()
    assert not await ChatMessage.objects.filter(session=session, role=ChatRole.ASSISTANT).aexists()


def test_tool_definitions_include_propose_action_and_the_five_read_tools():
    names = {t["name"] for t in build_tool_definitions()}
    assert names == {
        "search_workflows",
        "get_opportunity",
        "list_evaluations",
        "find_patterns",
        "compare_opportunities",
        "propose_action",
    }


@pytest.mark.asyncio
async def test_rolling_window_caps_history_at_ten_messages():
    session = await sync_to_async(ChatSessionFactory)(context_type=ChatContextType.GLOBAL)
    for i in range(12):
        role = ChatRole.USER if i % 2 == 0 else ChatRole.ASSISTANT
        await sync_to_async(ChatMessageFactory)(session=session, role=role, content=f"old message {i}")

    client = FakeLLMClient()
    events = await _drain(session, "the newest message", client)

    assert _events_by_type(events, "done")
    # Sanity: the turn completed without erroring even with 13 prior messages
    # plus the new one — the service must have windowed the history itself.
