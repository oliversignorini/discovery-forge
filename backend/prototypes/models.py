from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from common.models import TimeStampedModel
from opportunities.models import AutomationOpportunity


class PrototypeStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    ACTIVE = "active", "Active"
    ARCHIVED = "archived", "Archived"


class AgentPrototype(TimeStampedModel):
    """A configuration, not code — prompt + context recipe + tool allowlist,
    executed by one generic runner (design §4.3 / §7)."""

    opportunity = models.ForeignKey(
        AutomationOpportunity, on_delete=models.CASCADE, related_name="prototypes"
    )
    name = models.CharField(max_length=200)
    goal = models.TextField(blank=True)
    agent_type = models.CharField(max_length=100, blank=True)
    context_recipe = models.CharField(max_length=100)
    tool_allowlist = models.JSONField(default=list, blank=True)
    output_schema = models.JSONField(default=dict, blank=True)
    limitations = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=PrototypeStatus.choices, default=PrototypeStatus.DRAFT)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.name


class Tool(TimeStampedModel):
    """Registry row for a read-only tool the assistant/prototype runner may call."""

    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    parameter_schema = models.JSONField(default=dict, blank=True)
    handler_path = models.CharField(max_length=255)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class PromptVersion(TimeStampedModel):
    """Immutable once referenced by a run."""

    prototype = models.ForeignKey(AgentPrototype, on_delete=models.CASCADE, related_name="prompt_versions")
    version = models.PositiveIntegerField()
    system_prompt = models.TextField()
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["prototype", "version"]
        constraints = [
            models.UniqueConstraint(fields=["prototype", "version"], name="unique_prototype_prompt_version"),
        ]

    def __str__(self) -> str:
        return f"{self.prototype.name} v{self.version}"

    @property
    def is_locked(self) -> bool:
        return self.runs.exists()

    def clean(self):
        super().clean()
        if self.pk and self.is_locked:
            original = PromptVersion.objects.get(pk=self.pk)
            if original.system_prompt != self.system_prompt:
                raise ValidationError("A prompt version referenced by a run is immutable.")


class TestCase(TimeStampedModel):
    """Frozen on first use in a run; edits thereafter clone instead of mutating
    (design §4.3 / review D2)."""

    prototype = models.ForeignKey(AgentPrototype, on_delete=models.CASCADE, related_name="test_cases")
    name = models.CharField(max_length=200)
    input = models.JSONField(default=dict, blank=True)
    expected_behaviour = models.TextField(blank=True)
    assertions = models.JSONField(default=list, blank=True)
    frozen_at = models.DateTimeField(null=True, blank=True)
    supersedes = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="superseded_by"
    )
    # Provenance only — deliberately NOT a ForeignKey; see opportunities.models for why.
    created_via_proposal_id = models.PositiveBigIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.name

    @property
    def is_frozen(self) -> bool:
        return self.frozen_at is not None

    def freeze(self) -> None:
        if not self.is_frozen:
            self.frozen_at = timezone.now()
            self.save(update_fields=["frozen_at", "updated_at"])

    def clone_for_edit(self, **changes) -> "TestCase":
        """Editing a frozen case clones it: the new case starts unfrozen with
        `supersedes` set; the original is marked superseded but never altered."""
        if not self.is_frozen:
            raise ValueError("Only frozen test cases need cloning; edit unfrozen cases directly.")
        data = {
            "prototype_id": self.prototype_id,
            "name": self.name,
            "input": self.input,
            "expected_behaviour": self.expected_behaviour,
            "assertions": self.assertions,
        }
        data.update(changes)
        data["supersedes"] = self
        return TestCase.objects.create(**data)


class EvaluationRun(TimeStampedModel):
    prototype = models.ForeignKey(AgentPrototype, on_delete=models.CASCADE, related_name="runs")
    prompt_version = models.ForeignKey(PromptVersion, on_delete=models.CASCADE, related_name="runs")
    provider = models.CharField(max_length=50)
    model_id = models.CharField(max_length=100)
    temperature = models.FloatField(default=0.0)
    test_case_ids = models.JSONField(default=list)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    triggered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="triggered_runs",
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Run {self.pk} of {self.prototype.name}"


class HumanVerdict(models.TextChoices):
    PASS_ = "pass", "Pass"
    FAIL = "fail", "Fail"
    INCONCLUSIVE = "inconclusive", "Inconclusive"


class EvaluationResult(TimeStampedModel):
    run = models.ForeignKey(EvaluationRun, on_delete=models.CASCADE, related_name="results")
    test_case = models.ForeignKey(TestCase, on_delete=models.CASCADE, related_name="results")
    raw_output = models.TextField(blank=True)
    assertion_results = models.JSONField(default=list, blank=True)
    judge_score = models.FloatField(null=True, blank=True)
    judge_rationale = models.TextField(blank=True)
    judge_model = models.CharField(max_length=100, blank=True)
    human_verdict = models.CharField(max_length=20, choices=HumanVerdict.choices, null=True, blank=True)
    human_notes = models.TextField(blank=True)
    hallucination_flag = models.BooleanField(default=False)
    citation_flag = models.BooleanField(default=False)
    latency_ms = models.PositiveIntegerField(null=True, blank=True)
    token_usage = models.JSONField(default=dict, blank=True)
    cost_estimate = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.test_case.name} @ run {self.run_id}"

    @property
    def assertions_passed(self) -> bool | None:
        if not self.assertion_results:
            return None
        return all(r.get("passed") for r in self.assertion_results)

    @property
    def final_verdict(self) -> str | None:
        """Precedence: human > assertions > judge (design §7 / review D3)."""
        if self.human_verdict:
            return self.human_verdict
        assertions_passed = self.assertions_passed
        if assertions_passed is not None:
            return HumanVerdict.PASS_ if assertions_passed else HumanVerdict.FAIL
        if self.judge_score is not None:
            return HumanVerdict.PASS_ if self.judge_score >= 0.5 else HumanVerdict.FAIL
        return None
