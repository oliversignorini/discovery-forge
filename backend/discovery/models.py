from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from common.models import TimeStampedModel

SCORE_1_5_CHOICES = [(i, str(i)) for i in range(1, 6)]


class ScoreLevel(models.IntegerChoices):
    ONE = 1, "1"
    TWO = 2, "2"
    THREE = 3, "3"
    FOUR = 4, "4"
    FIVE = 5, "5"


class BusinessUnit(TimeStampedModel):
    name = models.CharField(max_length=200, unique=True)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class SystemType(models.TextChoices):
    CORE = "core", "Core"
    CRM = "crm", "CRM"
    DOCUMENT = "document", "Document"
    SPREADSHEET = "spreadsheet", "Spreadsheet"
    EMAIL = "email", "Email"
    MANUAL = "manual", "Manual"


class System(TimeStampedModel):
    name = models.CharField(max_length=200, unique=True)
    description = models.TextField(blank=True)
    system_type = models.CharField(max_length=20, choices=SystemType.choices)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class WorkflowStatus(models.TextChoices):
    DISCOVERY = "discovery", "Discovery"
    EVALUATING = "evaluating", "Evaluating"
    PROTOTYPE = "prototype", "Prototype"
    PILOT = "pilot", "Pilot"
    PARKED = "parked", "Parked"
    REJECTED = "rejected", "Rejected"


class Workflow(TimeStampedModel):
    name = models.CharField(max_length=200)
    business_unit = models.ForeignKey(
        BusinessUnit, on_delete=models.CASCADE, related_name="workflows"
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="owned_workflows",
    )
    description = models.TextField(blank=True)
    current_state_summary = models.TextField(blank=True)
    desired_outcome = models.TextField(blank=True)
    volume_per_month = models.PositiveIntegerField(null=True, blank=True)
    frequency = models.CharField(max_length=100, blank=True)
    criticality = models.CharField(max_length=100, blank=True)
    status = models.CharField(
        max_length=20, choices=WorkflowStatus.choices, default=WorkflowStatus.DISCOVERY
    )

    class Meta:
        ordering = ["business_unit__name", "name"]

    def __str__(self) -> str:
        return self.name

    @property
    def systems(self):
        """Derived from steps — never a hand-edited M2M (design §4.1 / review A8)."""
        return System.objects.filter(steps__workflow=self).distinct()


class WorkflowStep(TimeStampedModel):
    workflow = models.ForeignKey(Workflow, on_delete=models.CASCADE, related_name="steps")
    sequence = models.PositiveIntegerField()
    actor = models.CharField(
        max_length=200, help_text="A role, e.g. 'Customer service officer' — not an account."
    )
    action = models.TextField()
    system = models.ForeignKey(
        System, null=True, blank=True, on_delete=models.SET_NULL, related_name="steps"
    )
    input_data = models.TextField(blank=True)
    output_data = models.TextField(blank=True)
    manual_effort_minutes = models.PositiveIntegerField(null=True, blank=True)
    pain_level = models.IntegerField(null=True, blank=True, choices=ScoreLevel.choices)
    risk_level = models.IntegerField(null=True, blank=True, choices=ScoreLevel.choices)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["workflow", "sequence"]
        constraints = [
            models.UniqueConstraint(fields=["workflow", "sequence"], name="unique_workflow_step_sequence"),
            models.CheckConstraint(
                condition=models.Q(pain_level__isnull=True) | models.Q(pain_level__gte=1, pain_level__lte=5),
                name="workflowstep_pain_level_range",
            ),
            models.CheckConstraint(
                condition=models.Q(risk_level__isnull=True) | models.Q(risk_level__gte=1, risk_level__lte=5),
                name="workflowstep_risk_level_range",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.workflow.name} — step {self.sequence}"


class PainPointCategory(models.TextChoices):
    REWORK = "rework", "Rework"
    DATA_QUALITY = "data_quality", "Data quality"
    DUPLICATION = "duplication", "Duplication"
    HANDOFF = "handoff", "Handoff"
    OWNERSHIP = "ownership", "Ownership"
    CONTROL = "control", "Control"
    REPORTING = "reporting", "Reporting"
    CUSTOMER = "customer", "Customer"


class PainPoint(TimeStampedModel):
    workflow = models.ForeignKey(Workflow, on_delete=models.CASCADE, related_name="pain_points")
    step = models.ForeignKey(
        WorkflowStep, null=True, blank=True, on_delete=models.SET_NULL, related_name="pain_points"
    )
    category = models.CharField(max_length=20, choices=PainPointCategory.choices)
    description = models.TextField()
    frequency = models.IntegerField(null=True, blank=True, choices=ScoreLevel.choices)
    impact = models.IntegerField(null=True, blank=True, choices=ScoreLevel.choices)
    confidence = models.IntegerField(null=True, blank=True, choices=ScoreLevel.choices)
    evidence = models.TextField(blank=True)
    # Provenance only — deliberately NOT a ForeignKey; see opportunities.models for why.
    created_via_proposal_id = models.PositiveBigIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(frequency__isnull=True) | models.Q(frequency__gte=1, frequency__lte=5),
                name="painpoint_frequency_range",
            ),
            models.CheckConstraint(
                condition=models.Q(impact__isnull=True) | models.Q(impact__gte=1, impact__lte=5),
                name="painpoint_impact_range",
            ),
            models.CheckConstraint(
                condition=models.Q(confidence__isnull=True) | models.Q(confidence__gte=1, confidence__lte=5),
                name="painpoint_confidence_range",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.workflow.name}: {self.description[:40]}"

    def clean(self):
        super().clean()
        if self.step_id and self.step.workflow_id != self.workflow_id:
            raise ValidationError(
                {"step": "Pain point step must belong to the same workflow as the pain point."}
            )


class ControlType(models.TextChoices):
    APPROVAL = "approval", "Approval"
    RECONCILIATION = "reconciliation", "Reconciliation"
    FOUR_EYES = "four_eyes", "Four eyes"
    AUDIT_TRAIL = "audit_trail", "Audit trail"
    REGULATORY = "regulatory", "Regulatory"


class Control(TimeStampedModel):
    step = models.ForeignKey(WorkflowStep, on_delete=models.CASCADE, related_name="controls")
    control_type = models.CharField(max_length=20, choices=ControlType.choices)
    description = models.TextField(blank=True)
    is_automated = models.BooleanField(default=False)
    owner = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.get_control_type_display()} on {self.step}"
