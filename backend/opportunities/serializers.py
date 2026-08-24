from django.utils import timezone
from rest_framework import serializers

from .models import AutomationOpportunity, HumanReview, OpportunityScore


class OpportunityScoreSerializer(serializers.ModelSerializer):
    """Read-only: OpportunityScore is append-only and written only by the
    scoring service (owned by the `scoring` worktree) — see design §4.2."""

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


class AutomationOpportunitySerializer(serializers.ModelSerializer):
    latest_score = serializers.SerializerMethodField()

    def get_latest_score(self, obj) -> dict | None:
        # OpportunityScore.Meta.ordering is `-computed_at, -id`, so `.first()`
        # is exactly "the latest row wins for display" (design §4.2).
        score = obj.scores.first()
        return OpportunityScoreSerializer(score).data if score else None

    class Meta:
        model = AutomationOpportunity
        fields = [
            "id",
            "workflow",
            "pain_points",
            "title",
            "proposed_solution",
            "ai_role",
            "human_in_loop_required",
            "suggested_next_experiment",
            "status",
            "dr_input_structured",
            "dr_programmatic_access",
            "dr_labelled_history",
            "dr_pii_constraint",
            "data_readiness_notes",
            "created_via_proposal_id",
            "latest_score",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_via_proposal_id"]

    def validate(self, attrs):
        """Mirrors `AutomationOpportunity.validate_pain_points()`, which only
        works on saved instances (M2M needs a pk) and so cannot cover the create
        path — see the Phase 0 report. Validate the submitted set here instead."""
        workflow = attrs.get("workflow", getattr(self.instance, "workflow", None))
        pain_points = attrs.get("pain_points")
        if pain_points is None and self.instance is not None:
            pain_points = self.instance.pain_points.all()
        if workflow is not None and pain_points:
            foreign = [pp for pp in pain_points if pp.workflow_id != workflow.id]
            if foreign:
                raise serializers.ValidationError(
                    {"pain_points": "All linked pain points must belong to this opportunity's workflow."}
                )
        return attrs


class HumanReviewSerializer(serializers.ModelSerializer):
    class Meta:
        model = HumanReview
        fields = [
            "id",
            "target_content_type",
            "target_object_id",
            "verdict",
            "rationale",
            "reviewed_by",
            "reviewed_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["reviewed_by", "reviewed_at"]

    def create(self, validated_data):
        request = self.context.get("request")
        validated_data["reviewed_by"] = getattr(request, "user", None)
        validated_data["reviewed_at"] = timezone.now()
        return super().create(validated_data)
