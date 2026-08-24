from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models

from common.models import TimeStampedModel


class ChatContextType(models.TextChoices):
    GLOBAL = "global", "Global"
    WORKFLOW = "workflow", "Workflow"
    OPPORTUNITY = "opportunity", "Opportunity"
    PROTOTYPE = "prototype", "Prototype"
    EVALUATION = "evaluation", "Evaluation"


class ChatSession(TimeStampedModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="chat_sessions")
    context_type = models.CharField(max_length=20, choices=ChatContextType.choices)
    context_id = models.PositiveBigIntegerField(null=True, blank=True)
    title = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return self.title or f"Session {self.pk}"


class ChatRole(models.TextChoices):
    USER = "user", "User"
    ASSISTANT = "assistant", "Assistant"
    SYSTEM = "system", "System"


class ChatMessage(TimeStampedModel):
    session = models.ForeignKey(ChatSession, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=20, choices=ChatRole.choices)
    content = models.TextField()
    context_truncated = models.BooleanField(default=False)
    llm_call = models.ForeignKey(
        "assistant.LLMCall", null=True, blank=True, on_delete=models.SET_NULL, related_name="chat_messages"
    )

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.role}: {self.content[:40]}"


class ChatCitation(TimeStampedModel):
    """Resolved from a ref id emitted by the model against the context ref_map.
    Ref ids never seen in context are dropped and logged, not stored here (design §5)."""

    message = models.ForeignKey(ChatMessage, on_delete=models.CASCADE, related_name="citations")
    target_content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE, related_name="+")
    target_object_id = models.PositiveBigIntegerField()
    target = GenericForeignKey("target_content_type", "target_object_id")
    ref_id = models.CharField(max_length=100)
    field_reference = models.CharField(max_length=100, blank=True)
    quote = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["target_content_type", "target_object_id"])]

    def __str__(self) -> str:
        return self.ref_id


class ProposedActionType(models.TextChoices):
    CREATE = "create", "Create"
    UPDATE = "update", "Update"


class ProposedActionStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    ACCEPTED = "accepted", "Accepted"
    EDITED_ACCEPTED = "edited_accepted", "Edited and accepted"
    REJECTED = "rejected", "Rejected"


class ProposedAction(TimeStampedModel):
    """The only path from an LLM response toward a domain-table write, and it never
    writes one directly. Generic FKs so no domain app ever imports assistant (design §6)."""

    action_type = models.CharField(max_length=10, choices=ProposedActionType.choices)

    # Set for updates — the existing row the action would change.
    target_content_type = models.ForeignKey(
        ContentType, null=True, blank=True, on_delete=models.CASCADE, related_name="+"
    )
    target_object_id = models.PositiveBigIntegerField(null=True, blank=True)
    target = GenericForeignKey("target_content_type", "target_object_id")

    # Set for creates — the parent a new row would attach under (e.g. the Workflow a
    # PainPoint goes under).
    parent_content_type = models.ForeignKey(
        ContentType, null=True, blank=True, on_delete=models.CASCADE, related_name="+"
    )
    parent_object_id = models.PositiveBigIntegerField(null=True, blank=True)
    parent = GenericForeignKey("parent_content_type", "parent_object_id")

    payload = models.JSONField()
    rationale = models.TextField(blank=True)
    source_message = models.ForeignKey(
        ChatMessage, on_delete=models.CASCADE, related_name="proposed_actions"
    )
    citations = models.ManyToManyField(ChatCitation, related_name="proposed_actions", blank=True)
    status = models.CharField(
        max_length=20, choices=ProposedActionStatus.choices, default=ProposedActionStatus.PENDING
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_proposed_actions",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)

    # Set after acceptance — links the audit trail to what was actually written.
    applied_content_type = models.ForeignKey(
        ContentType, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    applied_object_id = models.PositiveBigIntegerField(null=True, blank=True)
    applied_object = GenericForeignKey("applied_content_type", "applied_object_id")

    # target.updated_at captured at propose time, for the accept-time concurrency check.
    target_version = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["target_content_type", "target_object_id"]),
            models.Index(fields=["parent_content_type", "parent_object_id"]),
        ]

    def __str__(self) -> str:
        return f"{self.action_type} proposal #{self.pk} ({self.status})"


class LLMCall(TimeStampedModel):
    triggered_by_content_type = models.ForeignKey(
        ContentType, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    triggered_by_object_id = models.PositiveBigIntegerField(null=True, blank=True)
    triggered_by = GenericForeignKey("triggered_by_content_type", "triggered_by_object_id")

    provider = models.CharField(max_length=50)
    model = models.CharField(max_length=100)
    prompt_hash = models.CharField(max_length=64)
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    cost_estimate = models.DecimalField(max_digits=10, decimal_places=4, default=0)
    latency_ms = models.PositiveIntegerField(null=True, blank=True)
    request_id = models.CharField(max_length=100, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["created_at"])]

    def __str__(self) -> str:
        return f"{self.provider}:{self.model} @ {self.created_at:%Y-%m-%d %H:%M}"
