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
from django.contrib.auth.base_user import AbstractBaseUser
from django.http import (
    HttpResponse,
    HttpResponseNotAllowed,
    JsonResponse,
    StreamingHttpResponse,
)
from django.shortcuts import aget_object_or_404
from django.views.decorators.csrf import csrf_exempt
from drf_spectacular.utils import extend_schema
from rest_framework import mixins
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet, ModelViewSet, ReadOnlyModelViewSet
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed, InvalidToken

from common.permissions import IsReviewerOrAdmin

from .models import ChatMessage, ChatSession, ProposedAction
from .serializers import (
    ChatMessageSerializer,
    ChatSessionSerializer,
    ProposedActionAcceptSerializer,
    ProposedActionRejectSerializer,
    ProposedActionSerializer,
)
from .services.proposals import (
    ProposalConcurrencyConflict,
    ProposalNotPending,
    ProposalPermissionDenied,
    ProposalTargetMissing,
    ProposalValidationFailed,
    accept_proposed_action,
    reject_proposed_action,
)


class ChatSessionViewSet(ModelViewSet):
    """List/create/retrieve a user's own chat sessions. No update or delete —
    a session's context is set once at creation; editing it mid-conversation
    would contradict design §5's 'rebuilt every turn from *this* context'."""

    serializer_class = ChatSessionSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "head", "options"]
    # Lets the chat panel find-or-create the one session for a given
    # workflow/opportunity/prototype page instead of creating a new session
    # on every visit (frontend-review scope — no other worktree needed this).
    filterset_fields = ["context_type", "context_id"]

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


async def _authenticate(request) -> AbstractBaseUser | None:
    """Returns the authenticated user, or None.

    Typed concretely rather than as `object` so mypy can see through the
    `is_authenticated` check at the call site — this is hand-rolled auth on the
    one endpoint that bypasses DRF, so it is the last place to lose type safety.
    """
    def _authenticate_sync() -> AbstractBaseUser | None:
        # sync_to_async's generic signature does not accept DRF's
        # `authenticate` directly (its tuple element is inferred as Never), so
        # unwrap the tuple here where the types are concrete.
        result = JWTAuthentication().authenticate(request)
        return None if result is None else result[0]

    try:
        return await sync_to_async(_authenticate_sync)()
    except (InvalidToken, AuthenticationFailed):
        return None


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


class ProposedActionViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, GenericViewSet):
    """design §10: POST /api/proposals/{id}/accept/ | /reject/, reviewer-only.
    List/retrieve are read for any authenticated user (an analyst who triggered a
    proposal via chat can see its status); accept/reject are reviewer/admin only.
    Creating a ProposedAction is not exposed here — that's assistant-stream's
    propose_action tool, not a client-facing write."""

    queryset = ProposedAction.objects.select_related(
        "target_content_type",
        "parent_content_type",
        "applied_content_type",
        "source_message",
        "reviewed_by",
    ).prefetch_related("citations")
    serializer_class = ProposedActionSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["status"]

    def get_permissions(self):
        if self.action in {"accept", "reject"}:
            return [IsReviewerOrAdmin()]
        return super().get_permissions()

    @extend_schema(request=ProposedActionAcceptSerializer, responses=ProposedActionSerializer)
    @action(detail=True, methods=["post"])
    def accept(self, request, pk=None):
        proposed_action = self.get_object()
        body = ProposedActionAcceptSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        edited_payload = body.validated_data.get("payload")

        try:
            result = accept_proposed_action(
                proposed_action, user=request.user, edited_payload=edited_payload
            )
        except ProposalPermissionDenied as exc:
            return Response({"detail": str(exc)}, status=403)
        except ProposalNotPending as exc:
            return Response({"detail": str(exc)}, status=400)
        except (ProposalConcurrencyConflict, ProposalTargetMissing) as exc:
            payload = {"detail": str(exc)}
            if isinstance(exc, ProposalConcurrencyConflict):
                payload["current_updated_at"] = exc.current_updated_at
            return Response(payload, status=409)
        except ProposalValidationFailed as exc:
            return Response({"detail": "Validation failed.", "errors": exc.errors}, status=400)

        return Response(ProposedActionSerializer(result).data, status=200)

    @extend_schema(request=ProposedActionRejectSerializer, responses=ProposedActionSerializer)
    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        proposed_action = self.get_object()
        body = ProposedActionRejectSerializer(data=request.data)
        body.is_valid(raise_exception=True)

        try:
            result = reject_proposed_action(
                proposed_action, user=request.user, rationale=body.validated_data.get("rationale", "")
            )
        except ProposalPermissionDenied as exc:
            return Response({"detail": str(exc)}, status=403)
        except ProposalNotPending as exc:
            return Response({"detail": str(exc)}, status=400)

        return Response(ProposedActionSerializer(result).data, status=200)
