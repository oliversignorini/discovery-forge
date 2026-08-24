from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models


class TimeStampedModel(models.Model):
    """Abstract base adding created_at / updated_at to every domain model."""

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class AuditSource(models.TextChoices):
    HUMAN = "human", "Human"
    AI_PROPOSAL = "ai_proposal", "AI proposal"
    SYSTEM = "system", "System"


class AuditEvent(TimeStampedModel):
    """Append-only audit log. Written by services only — never views/serializers."""

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_events",
    )
    verb = models.CharField(max_length=100)

    target_content_type = models.ForeignKey(
        ContentType,
        on_delete=models.CASCADE,
        related_name="+",
    )
    target_object_id = models.PositiveBigIntegerField()
    target = GenericForeignKey("target_content_type", "target_object_id")

    before = models.JSONField(null=True, blank=True)
    after = models.JSONField(null=True, blank=True)

    source = models.CharField(max_length=20, choices=AuditSource.choices)
    # Provenance only — deliberately NOT a ForeignKey. `common` sits underneath every
    # domain app (they all import TimeStampedModel from here) and `assistant` in turn
    # imports domain apps, so a hard FK from `common` to `assistant.ProposedAction`
    # would close a real import cycle: common -> assistant -> common. Same pattern as
    # the *_via_proposal_id fields on the domain models (design §3 / review F2).
    proposed_action_id = models.PositiveBigIntegerField(null=True, blank=True)
    request_id = models.CharField(max_length=64, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["target_content_type", "target_object_id"]),
        ]

    def __str__(self) -> str:
        return f"{self.verb} on {self.target_content_type}:{self.target_object_id}"
