"""Serializers for the small CRUD surface this worktree adds around chat:
creating/listing a user's own `ChatSession`s and reading their `ChatMessage`
history. No other worktree brief claims these — `api` explicitly scopes to
"the domain apps" and lists the chat endpoint as `assistant-stream`'s, but
without *some* way to create a `ChatSession`, POST .../messages/ has nothing
to post to. See the worktree report for why this lives here."""

from rest_framework import serializers

from .models import ChatCitation, ChatMessage, ChatSession, ProposedAction


def _content_type_label(content_type) -> str | None:
    """"app_label.model" for a ContentType, or None. Lets the frontend route a
    citation/proposal target to the right screen without a second round trip —
    the generic FK on the model only carries the numeric pk (design §5/§6)."""
    if content_type is None:
        return None
    return f"{content_type.app_label}.{content_type.model}"


class ChatCitationSerializer(serializers.ModelSerializer):
    target_content_type_name = serializers.SerializerMethodField()

    class Meta:
        model = ChatCitation
        fields = [
            "id",
            "ref_id",
            "target_content_type",
            "target_content_type_name",
            "target_object_id",
            "field_reference",
            "quote",
            "created_at",
        ]
        read_only_fields = fields

    def get_target_content_type_name(self, obj: ChatCitation) -> str | None:
        return _content_type_label(obj.target_content_type)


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
    to assistant.services.proposals; nothing here writes a ProposedAction.

    Nests citations (rather than the default PK list) and adds
    `*_content_type_name` ("app_label.model") for target/parent/applied so the
    review queue can resolve a link back to the source object and render the
    right kind of diff without a second round trip per row."""

    citations = ChatCitationSerializer(many=True, read_only=True)
    target_content_type_name = serializers.SerializerMethodField()
    parent_content_type_name = serializers.SerializerMethodField()
    applied_content_type_name = serializers.SerializerMethodField()
    action_type_display = serializers.CharField(source="get_action_type_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = ProposedAction
        fields = [
            "id",
            "action_type",
            "action_type_display",
            "target_content_type",
            "target_content_type_name",
            "target_object_id",
            "parent_content_type",
            "parent_content_type_name",
            "parent_object_id",
            "payload",
            "rationale",
            "source_message",
            "citations",
            "status",
            "status_display",
            "reviewed_by",
            "reviewed_at",
            "applied_content_type",
            "applied_content_type_name",
            "applied_object_id",
            "target_version",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_target_content_type_name(self, obj: ProposedAction) -> str | None:
        return _content_type_label(obj.target_content_type)

    def get_parent_content_type_name(self, obj: ProposedAction) -> str | None:
        return _content_type_label(obj.parent_content_type)

    def get_applied_content_type_name(self, obj: ProposedAction) -> str | None:
        return _content_type_label(obj.applied_content_type)


class ProposedActionAcceptSerializer(serializers.Serializer):
    """Body for POST /api/proposals/{id}/accept/. `payload` present = "edit
    then accept" (design §6): it replaces the proposal's payload before
    validation and the result is recorded as `edited_accepted`."""

    payload = serializers.JSONField(required=False)


class ProposedActionRejectSerializer(serializers.Serializer):
    """Body for POST /api/proposals/{id}/reject/."""

    rationale = serializers.CharField(required=False, allow_blank=True, default="")
