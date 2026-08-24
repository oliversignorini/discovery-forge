"""POST /api/chat/sessions/{id}/messages/ — SSE stream (design §5/§10).

A plain async Django view, not a DRF `APIView`: DRF's authentication/view
machinery is synchronous, and the whole point of `stream_chat_turn` is that it
streams text deltas to the client as they arrive over ASGI. Authentication is
done by hand with SimpleJWT's `JWTAuthentication`, which only needs
`request.META` and works the same on a plain `HttpRequest` as it does wrapped
in a DRF `Request`.
"""

from __future__ import annotations

import json

from asgiref.sync import sync_to_async
from django.http import (
    HttpResponse,
    HttpResponseNotAllowed,
    JsonResponse,
    StreamingHttpResponse,
)
from django.shortcuts import aget_object_or_404
from django.views.decorators.csrf import csrf_exempt
from rest_framework.permissions import IsAuthenticated
from rest_framework.viewsets import ModelViewSet, ReadOnlyModelViewSet
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed, InvalidToken

from .models import ChatMessage, ChatSession
from .serializers import ChatMessageSerializer, ChatSessionSerializer


class ChatSessionViewSet(ModelViewSet):
    """List/create/retrieve a user's own chat sessions. No update or delete —
    a session's context is set once at creation; editing it mid-conversation
    would contradict design §5's 'rebuilt every turn from *this* context'."""

    serializer_class = ChatSessionSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ChatSession.objects.none()
        return ChatSession.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class ChatMessageViewSet(ReadOnlyModelViewSet):
    """Read a user's own message history (with resolved citations) — the
    write path is exclusively POST .../messages/ below, never this."""

    serializer_class = ChatMessageSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["session"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ChatMessage.objects.none()
        return (
            ChatMessage.objects.filter(session__user=self.request.user)
            .select_related("session")
            .prefetch_related("citations")
        )


async def _authenticate(request) -> object | None:
    auth = JWTAuthentication()
    try:
        result = await sync_to_async(auth.authenticate)(request)
    except (InvalidToken, AuthenticationFailed):
        return None
    if result is None:
        return None
    user, _token = result
    return user


def _format_sse(event: str, data: object) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@csrf_exempt
async def chat_session_messages(request, pk: int):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    user = await _authenticate(request)
    if user is None or not user.is_authenticated:
        return HttpResponse(status=401)

    try:
        body = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return JsonResponse({"detail": "Invalid JSON body."}, status=400)

    content = body.get("content")
    if not content or not isinstance(content, str):
        return JsonResponse({"detail": "content is required."}, status=400)

    session = await aget_object_or_404(ChatSession, pk=pk, user=user)

    from .services.chat import stream_chat_turn

    async def event_stream():
        async for sse_event in stream_chat_turn(session, content):
            yield _format_sse(sse_event.event, sse_event.data)

    response = StreamingHttpResponse(event_stream(), content_type="text/event-stream")
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"
    return response
