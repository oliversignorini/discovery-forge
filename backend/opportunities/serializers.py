from rest_framework import serializers

from .models import OpportunityScore


class OpportunityScoreSerializer(serializers.ModelSerializer):
    class Meta:
        model = OpportunityScore
        fields = [
            "id",
            "opportunity",
            "value",
            "feasibility",
            "risk",
            "data_readiness",
            "matched_rule_ids",
            "primary_recommendation",
            "rationale",
            "algorithm_version",
            "computed_at",
        ]
        read_only_fields = fields
