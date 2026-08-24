from rest_framework import serializers

from .models import ProposedAction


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
