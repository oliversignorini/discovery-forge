"""ChatSession/ChatMessage CRUD — a small gap-fill (see report): without a way
to create a ChatSession, POST /api/chat/sessions/{id}/messages/ has nothing to
post to, and no other worktree brief claims this surface."""

import pytest
from rest_framework.test import APIClient

from assistant.factories import ChatMessageFactory, ChatSessionFactory
from assistant.models import ChatContextType, ChatSession
from discovery.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_create_session_is_owned_by_the_requesting_user():
    user = UserFactory()
    client = APIClient()
    client.force_authenticate(user)

    response = client.post(
        "/api/chat/sessions/", {"context_type": ChatContextType.GLOBAL, "title": "hi"}, format="json"
    )

    assert response.status_code == 201
    session = ChatSession.objects.get(pk=response.data["id"])
    assert session.user == user


def test_list_sessions_only_returns_the_requesting_users_own():
    user = UserFactory()
    other_user = UserFactory()
    mine = ChatSessionFactory(user=user)
    ChatSessionFactory(user=other_user)

    client = APIClient()
    client.force_authenticate(user)
    response = client.get("/api/chat/sessions/")

    ids = {row["id"] for row in response.data["results"]}
    assert ids == {mine.id}


def test_list_messages_only_returns_the_requesting_users_own_sessions():
    user = UserFactory()
    other_user = UserFactory()
    my_session = ChatSessionFactory(user=user)
    other_session = ChatSessionFactory(user=other_user)
    mine = ChatMessageFactory(session=my_session, content="mine")
    ChatMessageFactory(session=other_session, content="theirs")

    client = APIClient()
    client.force_authenticate(user)
    response = client.get("/api/chat/messages/")

    ids = {row["id"] for row in response.data["results"]}
    assert ids == {mine.id}


def test_unauthenticated_requests_are_rejected():
    client = APIClient()
    assert client.get("/api/chat/sessions/").status_code == 401
    assert client.get("/api/chat/messages/").status_code == 401
