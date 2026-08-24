"""HTTP-level tests for POST /api/chat/sessions/{id}/messages/ — confirms the
URL wiring, JWT auth, and that the view is a thin wrapper streaming what
`stream_chat_turn` yields as SSE. The service's own behaviour (tool loop,
citations, propose_action, spend cap) is covered by test_chat_service.py
without going through HTTP at all, per the worktree brief."""

import json

import pytest
from asgiref.sync import sync_to_async
from django.test import AsyncClient
from rest_framework_simplejwt.tokens import AccessToken

from assistant.factories import ChatSessionFactory
from assistant.models import ChatContextType
from discovery.factories import UserFactory

pytestmark = pytest.mark.django_db(transaction=True)


async def _auth_header(user):
    token = await sync_to_async(AccessToken.for_user)(user)
    return {"Authorization": f"Bearer {token}"}


def _parse_sse(body: str):
    events = []
    for block in body.strip().split("\n\n"):
        if not block.strip():
            continue
        event_line, data_line = block.split("\n", 1)
        events.append((event_line.removeprefix("event: "), json.loads(data_line.removeprefix("data: "))))
    return events


@pytest.mark.asyncio
async def test_post_message_streams_sse_events_for_the_sessions_owner():
    user = await sync_to_async(UserFactory)()
    session = await sync_to_async(ChatSessionFactory)(user=user, context_type=ChatContextType.GLOBAL)
    headers = await _auth_header(user)

    client = AsyncClient()
    response = await client.post(
        f"/api/chat/sessions/{session.pk}/messages/",
        data=json.dumps({"content": "hello"}),
        content_type="application/json",
        headers=headers,
    )

    assert response.status_code == 200
    assert response["Content-Type"] == "text/event-stream"
    body = b"".join([chunk async for chunk in response.streaming_content]).decode()
    events = _parse_sse(body)
    event_names = [name for name, _ in events]
    assert "done" in event_names
    assert "citations" in event_names
    assert "proposals" in event_names


@pytest.mark.asyncio
async def test_post_message_without_a_token_is_401():
    session = await sync_to_async(ChatSessionFactory)(context_type=ChatContextType.GLOBAL)

    client = AsyncClient()
    response = await client.post(
        f"/api/chat/sessions/{session.pk}/messages/",
        data=json.dumps({"content": "hello"}),
        content_type="application/json",
    )

    assert response.status_code == 401


@pytest.mark.asyncio
async def test_post_message_for_someone_elses_session_is_404():
    user = await sync_to_async(UserFactory)()
    other_user = await sync_to_async(UserFactory)()
    session = await sync_to_async(ChatSessionFactory)(user=other_user, context_type=ChatContextType.GLOBAL)
    headers = await _auth_header(user)

    client = AsyncClient()
    response = await client.post(
        f"/api/chat/sessions/{session.pk}/messages/",
        data=json.dumps({"content": "hello"}),
        content_type="application/json",
        headers=headers,
    )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_post_message_requires_content():
    user = await sync_to_async(UserFactory)()
    session = await sync_to_async(ChatSessionFactory)(user=user, context_type=ChatContextType.GLOBAL)
    headers = await _auth_header(user)

    client = AsyncClient()
    response = await client.post(
        f"/api/chat/sessions/{session.pk}/messages/",
        data=json.dumps({}),
        content_type="application/json",
        headers=headers,
    )

    assert response.status_code == 400
