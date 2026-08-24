from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models

from common.models import TimeStampedModel


class PatternPolarity(models.TextChoices):
    PATTERN = "pattern", "Pattern"
    BEST_PRACTICE = "best_practice", "Best practice"
    ANTI_PATTERN = "anti_pattern", "Anti-pattern"


class ReusablePattern(TimeStampedModel):
    """One model with polarity replaces separate BestPractice/AntiPattern tables
    that were the same shape with a different sign (design §4.4 / review A3)."""

    name = models.CharField(max_length=200)
    polarity = models.CharField(max_length=20, choices=PatternPolarity.choices)
    description = models.TextField(blank=True)
    when_to_use = models.TextField(blank=True)
    risks = models.TextField(blank=True)
    is_seeded = models.BooleanField(default=False)
    # Provenance only — deliberately NOT a ForeignKey; see opportunities.models for why.
    created_via_proposal_id = models.PositiveBigIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class PatternExample(TimeStampedModel):
    pattern = models.ForeignKey(ReusablePattern, on_delete=models.CASCADE, related_name="examples")
    target_content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE, related_name="+")
    target_object_id = models.PositiveBigIntegerField()
    target = GenericForeignKey("target_content_type", "target_object_id")
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["target_content_type", "target_object_id"])]

    def __str__(self) -> str:
        return f"{self.pattern.name} example"
