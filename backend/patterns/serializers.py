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

class EmergingOpportunitySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    title = serializers.CharField()
    workflow_id = serializers.IntegerField()
    workflow_name = serializers.CharField()
    business_unit = serializers.CharField()


class EmergingShapeGroupSerializer(serializers.Serializer):
    ai_role = serializers.CharField()
    human_in_loop_required = serializers.BooleanField()
    business_unit_count = serializers.IntegerField()
    business_units = serializers.ListField(child=serializers.CharField())
    opportunity_count = serializers.IntegerField()
    opportunities = EmergingOpportunitySerializer(many=True)
    is_emerging = serializers.BooleanField()
    note = serializers.CharField()
    matched_patterns = serializers.ListField(child=serializers.CharField())
