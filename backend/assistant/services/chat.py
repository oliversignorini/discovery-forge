"""The chat service (design §5) — assistant-stream's core deliverable.

`stream_chat_turn` is a plain async function returning an async iterator of
`SSEEvent`s. It has no HTTP dependency at all — `assistant/views.py` is a thin
wrapper that turns the iterator into an `text/event-stream` response, so this
module is testable by just draining the iterator (see
`assistant/tests/test_chat_service.py`).

The hybrid loop (design §5 / worktree brief):
  1. Anchor context is pre-stuffed from `assistant.context_builder.build_context`
     for the session's `context_type`/`context_id`.
  2. The model may call the read-only tools from `assistant.tools.TOOL_REGISTRY`
     to reach further; tool results render through the same `ContextBundle`
     format, so they get ref ids too and their `ref_map` is merged into the
     turn's citation-resolution map.
  3. `propose_action` is the only non-read tool — it writes a `ProposedAction`
     row directly (the `proposals` worktree hasn't merged; see design §6 and
     the worktree brief) and never touches a domain table.
  4. Once the model stops calling tools, the final answer is streamed to the
     caller as `delta` events. `citations`, `proposals` and `done` follow as
     terminal events after the last delta.

Tool-call resolution deliberately uses `LLMClient.complete()` in a bounded
loop, not `stream()`. The protocol's `Delta` only carries text — modelling a
provider-agnostic *streamed* tool-use event (partial JSON input arriving
incrementally) is out of scope here, and a tool's `input` isn't safe to act on
until it's fully assembled anyway. Once the model has no more tool calls left
to make, exactly one final `stream()` call produces the user-visible text.
This costs one extra non-streamed round trip on tool-using turns compared to a
single fully-streamed agentic loop, and is a deliberate scope cut — see the
worktree report.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from asgiref.sync import sync_to_async
from django.contrib.contenttypes.models import ContentType
from django.db.models import Model
from django.utils.module_loading import import_string

from assistant.context_builder import ContextBundle, RefTarget, build_context
from assistant.llm.base import ToolCall
from assistant.models import (
    ChatMessage,
    ChatRole,
    ChatSession,
    ProposedAction,
    ProposedActionStatus,
    ProposedActionType,
)
from assistant.services.citations import persist_citations
from assistant.tools import TOOL_REGISTRY, run_tool

MAX_TOOL_ITERATIONS = 4
ROLLING_WINDOW_SIZE = 10  # design §5: rebuilt every turn, last 10 messages, no summarisation.

# proposable_type -> "app_label.model" (design §6's four proposable types).
PROPOSABLE_CONTENT_TYPES: dict[str, str] = {
    "pain_point": "discovery.painpoint",
    "automation_opportunity": "opportunities.automationopportunity",
    "test_case": "prototypes.testcase",
    "reusable_pattern": "patterns.reusablepattern",
}

# Implicit parent type per proposable type, for `create` proposals (design §6:
# "parent_ct/_id nullable — set for creates, e.g. the Workflow a PainPoint goes
# under"). ReusablePattern has no parent — it's not nested under anything.
PARENT_CONTENT_TYPES: dict[str, str | None] = {
    "pain_point": "discovery.workflow",
    "automation_opportunity": "discovery.workflow",
    "test_case": "prototypes.agentprototype",
    "reusable_pattern": None,
}

SYSTEM_PROMPT_HEADER = (
    "You are DiscoveryForge's agentic discovery analyst assistant. You help "
    "analysts, reviewers and admins understand workflows, pain points, "
    "automation opportunities, prototypes and evaluations.\n\n"
    "Grounding rules:\n"
    "- Every factual claim about a specific object MUST cite its ref id inline, "
    "e.g. '...the manual re-keying step [wf:12:step:3] is the main driver...'. "
    "Only use ref ids that appear in the context below or in a tool result you "
    "received this turn — inventing one is a hallucinated citation and is "
    "logged as a grounding failure.\n"
    "- If the context below says it was truncated, say so plainly rather than "
    "answering as if you saw everything.\n"
    "- You cannot write to the database yourself. The only way to change "
    "anything is the propose_action tool, and even that only creates a "
    "pending proposal — a human reviewer must accept it before anything is "
    "written. Never claim a change has been made until a reviewer has "
    "accepted it.\n"
)


@dataclass
class SSEEvent:
    event: str
    data: Any


def _read_tool_definitions() -> list[dict[str, Any]]:
    return [
        {
            "name": "search_workflows",
            "description": "Search workflows by name or description.",
            "input_schema": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        },
        {
            "name": "get_opportunity",
            "description": "Fetch one automation opportunity by id, with its workflow and latest score.",
            "input_schema": {
                "type": "object",
                "properties": {"opportunity_id": {"type": "integer"}},
                "required": ["opportunity_id"],
            },
        },
        {
            "name": "list_evaluations",
            "description": "List evaluation runs for a prototype.",
            "input_schema": {
                "type": "object",
                "properties": {"prototype_id": {"type": "integer"}},
                "required": ["prototype_id"],
            },
        },
        {
            "name": "find_patterns",
            "description": "Search reusable patterns (pattern / best_practice / anti_pattern) by name or description.",
            "input_schema": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        },
        {
            "name": "compare_opportunities",
            "description": "Fetch several automation opportunities side by side.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "opportunity_ids": {"type": "array", "items": {"type": "integer"}}
                },
                "required": ["opportunity_ids"],
            },
        },
    ]


def _propose_action_tool_definition() -> dict[str, Any]:
    return {
        "name": "propose_action",
        "description": (
            "Propose a create or update to a domain row for human review. This "
            "never writes directly — it only creates a pending ProposedAction "
            "that a reviewer or admin must accept."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "action_type": {"type": "string", "enum": ["create", "update"]},
                "proposable_type": {
                    "type": "string",
                    "enum": list(PROPOSABLE_CONTENT_TYPES),
                },
                "target_id": {
                    "type": "integer",
                    "description": "Required when action_type=update: the row's id.",
                },
                "parent_id": {
                    "type": "integer",
                    "description": (
                        "Required when action_type=create, except for "
                        "reusable_pattern: the parent row's id (e.g. the "
                        "workflow a pain point or opportunity belongs to, or "
                        "the prototype a test case belongs to)."
                    ),
                },
                "payload": {
                    "type": "object",
                    "description": "Serializer-shaped fields for the create/update.",
                },
                "rationale": {"type": "string"},
            },
            "required": ["action_type", "proposable_type", "payload", "rationale"],
        },
    }


def build_tool_definitions() -> list[dict[str, Any]]:
    return [*_read_tool_definitions(), _propose_action_tool_definition()]


def build_system_prompt(bundle: ContextBundle) -> str:
    return f"{SYSTEM_PROMPT_HEADER}\n---\n{bundle.rendered_text}"


def _get_content_type(dotted: str) -> ContentType:
    app_label, model = dotted.split(".")
    return ContentType.objects.get_by_natural_key(app_label, model)


def _execute_propose_action(params: dict[str, Any], source_message: ChatMessage) -> ProposedAction:
    action_type = params.get("action_type")
    proposable_type = params.get("proposable_type")
    payload = params.get("payload")
    rationale = params.get("rationale", "")

    if action_type not in (ProposedActionType.CREATE, ProposedActionType.UPDATE):
        raise ValueError(f"Invalid action_type: {action_type!r}")
    if proposable_type not in PROPOSABLE_CONTENT_TYPES:
        raise ValueError(f"Invalid proposable_type: {proposable_type!r}")
    if not isinstance(payload, dict):
        raise ValueError("payload must be an object")

    content_type = _get_content_type(PROPOSABLE_CONTENT_TYPES[proposable_type])

    target_content_type = None
    target_object_id = None
    target_version = None
    parent_content_type = None
    parent_object_id = None

    if action_type == ProposedActionType.UPDATE:
        target_object_id = params.get("target_id")
        if target_object_id is None:
            raise ValueError("target_id is required for action_type=update")
        model_cls = content_type.model_class()
        assert model_cls is not None
        target_obj: Model = model_cls.objects.get(pk=target_object_id)
        target_content_type = content_type
        target_version = target_obj.updated_at  # type: ignore[attr-defined]
    else:
        parent_dotted = PARENT_CONTENT_TYPES[proposable_type]
        if parent_dotted is not None:
            parent_object_id = params.get("parent_id")
            if parent_object_id is None:
                raise ValueError(f"parent_id is required for creating a {proposable_type}")
            parent_content_type = _get_content_type(parent_dotted)

    return ProposedAction.objects.create(
        action_type=action_type,
        target_content_type=target_content_type,
        target_object_id=target_object_id,
        parent_content_type=parent_content_type,
        parent_object_id=parent_object_id,
        payload=payload,
        rationale=rationale,
        source_message=source_message,
        target_version=target_version,
    )


def _run_read_tool(name: str, tool_input: dict[str, Any]) -> ContextBundle:
    return run_tool(name, tool_input)


def _serialize_proposed_action(action: ProposedAction) -> dict[str, Any]:
    return {
        "id": action.pk,
        "action_type": action.action_type,
        "status": action.status,
        "target_content_type": action.target_content_type.model if action.target_content_type else None,
        "target_object_id": action.target_object_id,
        "parent_content_type": action.parent_content_type.model if action.parent_content_type else None,
        "parent_object_id": action.parent_object_id,
        "payload": action.payload,
        "rationale": action.rationale,
    }


def _serialize_citation(ref_id: str, target: RefTarget) -> dict[str, Any]:
    return {
        "ref_id": ref_id,
        "content_type": target.content_type,
        "object_id": target.object_id,
        "field": target.field,
    }


async def _get_recent_messages(session: ChatSession) -> list[ChatMessage]:
    messages = [
        m
        async for m in ChatMessage.objects.filter(session=session)
        .order_by("-created_at")[:ROLLING_WINDOW_SIZE]
    ]
    messages.reverse()
    return messages


def _to_anthropic_role(role: str) -> str:
    return "assistant" if role == ChatRole.ASSISTANT else "user"


def _get_llm_client() -> Any:
    from django.conf import settings

    client_cls = import_string(settings.LLM_CLIENT)
    return client_cls()


async def stream_chat_turn(
    session: ChatSession, user_content: str, *, llm_client: Any | None = None
) -> Any:
    """Async generator: yields `SSEEvent`s for one chat turn. `llm_client` is
    injectable for tests; the view resolves the real one from
    `settings.LLM_CLIENT` (mirrors `prototypes/services/runner.py`)."""

    client = llm_client if llm_client is not None else _get_llm_client()

    await ChatMessage.objects.acreate(session=session, role=ChatRole.USER, content=user_content)

    try:
        anchor_bundle = await sync_to_async(build_context)(session.context_type, session.context_id)
    except Exception as exc:  # noqa: BLE001 — surfaced to the caller as an error event, not a 500.
        yield SSEEvent("error", {"message": str(exc)})
        return

    system_prompt = build_system_prompt(anchor_bundle)
    ref_map: dict[str, RefTarget] = dict(anchor_bundle.ref_map)

    recent = await _get_recent_messages(session)
    messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    messages.extend(
        {"role": _to_anthropic_role(m.role), "content": m.content}
        for m in recent
        if m.role in (ChatRole.USER, ChatRole.ASSISTANT)
    )

    tool_defs = build_tool_definitions()
    proposed_actions: list[ProposedAction] = []
    source_message: ChatMessage | None = None  # set once we have an assistant message to attach to

    try:
        for _ in range(MAX_TOOL_ITERATIONS):
            response = await client.complete(messages, tools=tool_defs)
            if not response.tool_calls:
                break

            messages.append(
                {
                    "role": "assistant",
                    "content": [
                        {"type": "tool_use", "id": call.id, "name": call.name, "input": call.input}
                        for call in response.tool_calls
                    ],
                }
            )

            tool_result_blocks = []
            for call in response.tool_calls:
                result_text, proposal, tool_ref_map = await _handle_tool_call(call, session)
                if proposal is not None:
                    proposed_actions.append(proposal)
                ref_map.update(tool_ref_map)
                tool_result_blocks.append(
                    {"type": "tool_result", "tool_use_id": call.id, "content": result_text}
                )
            messages.append({"role": "user", "content": tool_result_blocks})
        else:
            yield SSEEvent(
                "notice",
                {"message": f"Stopped after {MAX_TOOL_ITERATIONS} tool calls; answering with what's known."},
            )

        full_text = ""
        llm_call_id = None
        async for delta in client.stream(messages):
            if delta.text:
                full_text += delta.text
                yield SSEEvent("delta", delta.text)
            if delta.llm_call_id is not None:
                llm_call_id = delta.llm_call_id
    except Exception as exc:  # noqa: BLE001 — the stream has already started; fail as an event, not a 500.
        yield SSEEvent("error", {"message": str(exc)})
        return

    message = await ChatMessage.objects.acreate(
        session=session,
        role=ChatRole.ASSISTANT,
        content=full_text,
        context_truncated=anchor_bundle.truncated,
        llm_call_id=llm_call_id,
    )

    for proposal in proposed_actions:
        if proposal.source_message_id is None:
            proposal.source_message = message
            await proposal.asave(update_fields=["source_message", "updated_at"])

    resolution = await sync_to_async(persist_citations)(message, full_text, ref_map)

    yield SSEEvent(
        "citations", [_serialize_citation(c.ref_id, c.target) for c in resolution.valid]
    )
    yield SSEEvent("proposals", [_serialize_proposed_action(p) for p in proposed_actions])
    yield SSEEvent("done", {"message_id": message.pk})


async def _handle_tool_call(
    call: ToolCall, session: ChatSession
) -> tuple[str, ProposedAction | None, dict[str, RefTarget]]:
    if call.name == "propose_action":
        try:
            source = await sync_to_async(_latest_user_message)(session)
            proposal = await sync_to_async(_execute_propose_action)(call.input, source)
        except Exception as exc:  # noqa: BLE001 — reported back to the model as a tool error, turn continues.
            return f"propose_action failed: {exc}", None, {}
        return (
            f"Proposal #{proposal.pk} recorded as {proposal.status} and is now pending human review.",
            proposal,
            {},
        )

    if call.name not in TOOL_REGISTRY:
        return f"Unknown tool: {call.name!r}", None, {}

    try:
        bundle = await sync_to_async(_run_read_tool)(call.name, call.input)
    except Exception as exc:  # noqa: BLE001 — reported back to the model as a tool error, turn continues.
        return f"Tool {call.name} failed: {exc}", None, {}
    return bundle.rendered_text or "No results.", None, bundle.ref_map


def _latest_user_message(session: ChatSession) -> ChatMessage:
    """`ProposedAction.source_message` is NOT NULL, but the assistant message a
    proposal belongs to doesn't exist until the turn's final text has streamed
    — which is *after* the tool loop that creates proposals. Attach to this
    turn's own user message instead (it always exists by this point) and
    re-point to the real assistant message once it's created — see the
    reattachment loop in `stream_chat_turn`."""
    return ChatMessage.objects.filter(session=session, role=ChatRole.USER).latest("created_at")
