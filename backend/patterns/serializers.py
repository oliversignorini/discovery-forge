from rest_framework import serializers

from .models import PatternExample, ReusablePattern


class ReusablePatternSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReusablePattern
        fields = [
            "id",
            "name",
            "polarity",
            "description",
            "when_to_use",
            "risks",
            "is_seeded",
            "created_via_proposal_id",
            "created_at",
            "updated_at",
        ]
        # is_seeded distinguishes fixture data from real content and shouldn't be
        # settable by a client; created_via_proposal_id is provenance only.
        read_only_fields = ["is_seeded", "created_via_proposal_id"]


class PatternExampleSerializer(serializers.ModelSerializer):
    class Meta:
        model = PatternExample
        fields = [
            "id",
            "pattern",
            "target_content_type",
            "target_object_id",
            "notes",
            "created_at",
            "updated_at",
        ]
