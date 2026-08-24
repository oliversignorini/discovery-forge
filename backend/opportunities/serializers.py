from django.utils import timezone
from rest_framework import serializers

from .models import AutomationOpportunity, HumanReview, OpportunityScore

# Plain-English meaning of each recommendation — sourced from design §9's rule
# table (the "when" a rule fires), not hand-guessed. Paired with the label DRF
# already derives from RecommendationId's TextChoices via get_..._display.
RECOMMENDATION_MEANINGS = {
    "build_prototype": (
        "Value is high and risk, feasibility and data readiness are all acceptable — go and "
        "build it."
    ),
    "data_remediation_first": (
        "Worth doing, but the data isn't ready — remediate the data before building anything."
    ),
    "narrow_scope_or_add_controls": (
        "High value but high risk — cut the scope down or put controls around it before "
        "proceeding."
    ),
    "feasibility_spike": (
        "Worth doing but hard to build — run a short spike to prove it's technically possible."
    ),
    "park": "Not enough value to justify the effort — park it and revisit if the picture changes.",
    "gather_evidence": (
        "A scoring component has no evidence behind it — this is not a low score, it's no "
        "score. Gather what's missing before judging."
    ),
    "manual_triage": "Nothing in the rubric fired decisively — a human needs to look at this one.",
}


class OpportunityScoreSerializer(serializers.ModelSerializer):
    """Read-only: OpportunityScore is append-only and written only by the
    scoring service (owned by the `scoring` worktree) — see design §4.2."""

    primary_recommendation_display = serializers.CharField(
        source="get_primary_recommendation_display", read_only=True
    )
    primary_recommendation_meaning = serializers.SerializerMethodField()

    def get_primary_recommendation_meaning(self, obj: OpportunityScore) -> str | None:
        return RECOMMENDATION_MEANINGS.get(obj.primary_recommendation)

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
            "primary_recommendation_display",
            "primary_recommendation_meaning",
            "rationale",
            "algorithm_version",
            "computed_at",
        ]
        read_only_fields = fields


class AutomationOpportunitySerializer(serializers.ModelSerializer):
    latest_score = serializers.SerializerMethodField()
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    ai_role_display = serializers.CharField(source="get_ai_role_display", read_only=True)
    workflow_name = serializers.CharField(source="workflow.name", read_only=True)
    dr_input_structured_display = serializers.CharField(
        source="get_dr_input_structured_display", read_only=True
    )
    dr_programmatic_access_display = serializers.CharField(
        source="get_dr_programmatic_access_display", read_only=True
    )
    dr_labelled_history_display = serializers.CharField(
        source="get_dr_labelled_history_display", read_only=True
    )
    dr_pii_constraint_display = serializers.CharField(
        source="get_dr_pii_constraint_display", read_only=True
    )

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
            "workflow_name",
            "pain_points",
            "title",
            "proposed_solution",
            "ai_role",
            "ai_role_display",
            "human_in_loop_required",
            "suggested_next_experiment",
            "status",
            "status_display",
            "dr_input_structured",
            "dr_input_structured_display",
            "dr_programmatic_access",
            "dr_programmatic_access_display",
            "dr_labelled_history",
            "dr_labelled_history_display",
            "dr_pii_constraint",
            "dr_pii_constraint_display",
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
    verdict_display = serializers.CharField(source="get_verdict_display", read_only=True)

    class Meta:
        model = HumanReview
        fields = [
            "id",
            "target_content_type",
            "target_object_id",
            "verdict",
            "verdict_display",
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
