"""Serializers for the small CRUD surface this worktree adds around chat:
creating/listing a user's own `ChatSession`s and reading their `ChatMessage`
history. No other worktree brief claims these — `api` explicitly scopes to
"the domain apps" and lists the chat endpoint as `assistant-stream`'s, but
without *some* way to create a `ChatSession`, POST .../messages/ has nothing
to post to. See the worktree report for why this lives here."""

from rest_framework import serializers

from .models import ChatCitation, ChatMessage, ChatSession, ProposedAction


class ChatCitationSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChatCitation
        fields = [
            "id",
            "ref_id",
            "target_content_type",
            "target_object_id",
            "field_reference",
            "quote",
            "created_at",
        ]
        read_only_fields = fields


class ChatMessageSerializer(serializers.ModelSerializer):
    citations = ChatCitationSerializer(many=True, read_only=True)

    class Meta:
        model = ChatMessage
        fields = [
            "id",
            "session",
            "role",
            "content",
            "context_truncated",
            "citations",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "session",
            "role",
            "content",
            "context_truncated",
            "citations",
            "created_at",
        ]


class ChatSessionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChatSession
        fields = ["id", "user", "context_type", "context_id", "title", "created_at", "updated_at"]
        read_only_fields = ["id", "user", "created_at", "updated_at"]


class ProposedActionSerializer(serializers.ModelSerializer):
    """Read surface for the review queue (design §11) — list/retrieve only.
    Accept/reject go through the dedicated actions in views.py, which delegate
    to assistant.services.proposals; nothing here writes a ProposedAction."""

    class Meta:
        model = ProposedAction
        fields = [
            "id",
            "action_type",
            "target_content_type",
            "target_object_id",
            "parent_content_type",
            "parent_object_id",
            "payload",
            "rationale",
            "source_message",
            "citations",
            "status",
            "reviewed_by",
            "reviewed_at",
            "applied_content_type",
            "applied_object_id",
            "target_version",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class ProposedActionAcceptSerializer(serializers.Serializer):
    """Body for POST /api/proposals/{id}/accept/. `payload` present = "edit
    then accept" (design §6): it replaces the proposal's payload before
    validation and the result is recorded as `edited_accepted`."""

    payload = serializers.JSONField(required=False)


class ProposedActionRejectSerializer(serializers.Serializer):
    """Body for POST /api/proposals/{id}/reject/."""

    rationale = serializers.CharField(required=False, allow_blank=True, default="")
