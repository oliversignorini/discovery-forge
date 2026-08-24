from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import models

from common.models import TimeStampedModel
from discovery.models import PainPoint, ScoreLevel, Workflow


class AiRole(models.TextChoices):
    SUMMARISE = "summarise", "Summarise"
    CLASSIFY = "classify", "Classify"
    RETRIEVE = "retrieve", "Retrieve"
    DRAFT = "draft", "Draft"
    RECOMMEND = "recommend", "Recommend"
    MONITOR = "monitor", "Monitor"
    ORCHESTRATE = "orchestrate", "Orchestrate"
    WRITE_BACK = "write_back", "Write back"


class OpportunityStatus(models.TextChoices):
    IDENTIFIED = "identified", "Identified"
    SCORED = "scored", "Scored"
    APPROVED = "approved", "Approved"
    IN_PROGRESS = "in_progress", "In progress"
    PARKED = "parked", "Parked"
    REJECTED = "rejected", "Rejected"


class DataReadinessTriState(models.TextChoices):
    YES = "yes", "Yes"
    PARTIAL = "partial", "Partial"
    NO = "no", "No"
    UNKNOWN = "unknown", "Unknown"


class PiiConstraint(models.TextChoices):
    NONE = "none", "None"
    MANAGEABLE = "manageable", "Manageable"
    SIGNIFICANT = "significant", "Significant"
    UNKNOWN = "unknown", "Unknown"


class AutomationOpportunity(TimeStampedModel):
    """Human-entered evidence and judgements only. Computed scores live on
    OpportunityScore — see design §4.2 / review A1. No *_score fields here."""

    workflow = models.ForeignKey(Workflow, on_delete=models.CASCADE, related_name="opportunities")
    pain_points = models.ManyToManyField(PainPoint, related_name="opportunities", blank=True)
    title = models.CharField(max_length=200)
    proposed_solution = models.TextField(blank=True)
    ai_role = models.CharField(max_length=20, choices=AiRole.choices)
    human_in_loop_required = models.BooleanField(default=True)
    suggested_next_experiment = models.TextField(blank=True)
    status = models.CharField(
        max_length=20, choices=OpportunityStatus.choices, default=OpportunityStatus.IDENTIFIED
    )

    # Data-readiness inputs — human-assessed, all default to unknown (design §9).
    dr_input_structured = models.CharField(
        max_length=10, choices=DataReadinessTriState.choices, default=DataReadinessTriState.UNKNOWN
    )
    dr_programmatic_access = models.CharField(
        max_length=10, choices=DataReadinessTriState.choices, default=DataReadinessTriState.UNKNOWN
    )
    dr_labelled_history = models.CharField(
        max_length=10, choices=DataReadinessTriState.choices, default=DataReadinessTriState.UNKNOWN
    )
    dr_pii_constraint = models.CharField(
        max_length=12, choices=PiiConstraint.choices, default=PiiConstraint.UNKNOWN
    )
    data_readiness_notes = models.TextField(blank=True)

    # Provenance only — deliberately NOT a ForeignKey. A domain-app FK pointing at
    # `assistant` would invert the dependency direction the architecture requires
    # (design §3 / review F2); the id is looked up via assistant's API when needed.
    created_via_proposal_id = models.PositiveBigIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.title

    def clean(self):
        super().clean()
        self.validate_pain_points()

    def validate_pain_points(self):
        if not self.pk:
            return
        foreign = self.pain_points.exclude(workflow_id=self.workflow_id)
        if foreign.exists():
            raise ValidationError(
                {"pain_points": "All linked pain points must belong to this opportunity's workflow."}
            )


class RecommendationId(models.TextChoices):
    GATHER_EVIDENCE = "gather_evidence", "Gather evidence"
    DATA_REMEDIATION_FIRST = "data_remediation_first", "Data remediation first"
    NARROW_SCOPE_OR_ADD_CONTROLS = "narrow_scope_or_add_controls", "Narrow scope or add controls"
    FEASIBILITY_SPIKE = "feasibility_spike", "Feasibility spike"
    BUILD_PROTOTYPE = "build_prototype", "Build prototype"
    PARK = "park", "Park"
    MANUAL_TRIAGE = "manual_triage", "Manual triage"


class OpportunityScore(TimeStampedModel):
    """Append-only computed snapshot. Never updated in place — recomputation
    appends a new row; the latest row wins for display (design §4.2 / review A1)."""

    opportunity = models.ForeignKey(
        AutomationOpportunity, on_delete=models.CASCADE, related_name="scores"
    )
    value = models.IntegerField(null=True, blank=True, choices=ScoreLevel.choices)
    feasibility = models.IntegerField(null=True, blank=True, choices=ScoreLevel.choices)
    risk = models.IntegerField(null=True, blank=True, choices=ScoreLevel.choices)
    data_readiness = models.IntegerField(null=True, blank=True, choices=ScoreLevel.choices)

    matched_rule_ids = models.JSONField(default=list, blank=True)
    primary_recommendation = models.CharField(max_length=40, choices=RecommendationId.choices)
    rationale = models.JSONField(default=dict, blank=True)
    algorithm_version = models.CharField(max_length=20)
    computed_at = models.DateTimeField()

    class Meta:
        ordering = ["-computed_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(value__isnull=True) | models.Q(value__gte=1, value__lte=5),
                name="opportunityscore_value_range",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(feasibility__isnull=True) | models.Q(feasibility__gte=1, feasibility__lte=5)
                ),
                name="opportunityscore_feasibility_range",
            ),
            models.CheckConstraint(
                condition=models.Q(risk__isnull=True) | models.Q(risk__gte=1, risk__lte=5),
                name="opportunityscore_risk_range",
            ),
            models.CheckConstraint(
                condition=models.Q(data_readiness__isnull=True)
                | models.Q(data_readiness__gte=1, data_readiness__lte=5),
                name="opportunityscore_data_readiness_range",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.opportunity.title} score @ {self.computed_at:%Y-%m-%d}"


class ReviewVerdict(models.TextChoices):
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    NEEDS_CHANGES = "needs_changes", "Needs changes"


class HumanReview(TimeStampedModel):
    """A generic review event. `status` on the target is the derived current-state
    projection that reviews mutate — one event log, one derived state (review A2)."""

    target_content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE, related_name="+")
    target_object_id = models.PositiveBigIntegerField()
    target = GenericForeignKey("target_content_type", "target_object_id")

    verdict = models.CharField(max_length=20, choices=ReviewVerdict.choices)
    rationale = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="reviews"
    )
    reviewed_at = models.DateTimeField()

    class Meta:
        ordering = ["-reviewed_at"]
        indexes = [models.Index(fields=["target_content_type", "target_object_id"])]

    def __str__(self) -> str:
        return f"{self.verdict} on {self.target_content_type}:{self.target_object_id}"
