"""Serializers for the small CRUD surface this worktree adds around chat:
creating/listing a user's own `ChatSession`s and reading their `ChatMessage`
history. No other worktree brief claims these — `api` explicitly scopes to
"the domain apps" and lists the chat endpoint as `assistant-stream`'s, but
without *some* way to create a `ChatSession`, POST .../messages/ has nothing
to post to. See the worktree report for why this lives here."""

from rest_framework import serializers

from .models import ChatCitation, ChatMessage, ChatSession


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
