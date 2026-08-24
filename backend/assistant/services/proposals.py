"""ProposedAction acceptance service (design §6) — the only path from an LLM
response toward a domain-table write, and it never writes one directly.

Acceptance order matters and is enforced in this exact sequence:
    1. permission check   — reviewer or admin only, analyst gets 403.
    2. concurrency check  — target.updated_at must still equal target_version.
    3. validation          — through the SAME DRF serializer the public API uses,
                             at accept time, not propose time. This is the
                             demonstration that the AI path has no privileged
                             back door.
    4. write               — inside a transaction; created_via_proposal_id set
                             on the created/updated row; applied_content_type/
                             applied_object_id set on the ProposedAction.
    5. audit               — an AuditEvent with source=ai_proposal.

Convention this module establishes (not in the schema, decided here because no
field distinguishes "what model type" a CREATE proposal is for): `target_content_type`
is set for BOTH create and update — it names which of the four proposable models
this action concerns. `target_object_id` stays null for creates (there is no row
yet) and is set for updates. `ProposedAction.target` (a GenericForeignKey) returns
None when object_id is null, so this costs nothing and needs no migration. Whoever
constructs ProposedAction rows (assistant-stream's propose_action tool, or a direct
write before that lands) must follow this convention or accept_proposed_action /
reject_proposed_action cannot resolve a serializer.
"""

from __future__ import annotations

from typing import Any

from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError as DRFValidationError

from common.models import AuditEvent, AuditSource
from common.roles import ADMIN, REVIEWER, has_any_role
from discovery.models import PainPoint
from discovery.serializers import PainPointSerializer
from opportunities.models import AutomationOpportunity
from opportunities.serializers import AutomationOpportunitySerializer
from patterns.models import ReusablePattern
from patterns.serializers import ReusablePatternSerializer
from prototypes.models import TestCase
from prototypes.serializers import TestCaseSerializer

from ..models import ProposedAction, ProposedActionStatus, ProposedActionType

# The four proposable types (design §6). Deliberately not here: OpportunityScore
# (computed), EvaluationResult (evidence), AuditEvent — none of those are proposable.
PROPOSABLE_SERIALIZERS: dict[type, type] = {
    PainPoint: PainPointSerializer,
    AutomationOpportunity: AutomationOpportunitySerializer,
    TestCase: TestCaseSerializer,
    ReusablePattern: ReusablePatternSerializer,
}


class ProposalError(Exception):
    """Base for every acceptance/rejection failure; the view translates each
    subclass to the HTTP status design §6 implies."""


class ProposalPermissionDenied(ProposalError):
    pass


class ProposalNotPending(ProposalError):
    pass


class ProposalTargetMissing(ProposalError):
    """The update's target row no longer exists (deleted since the proposal
    was made). Distinct from a stale-version conflict — there is nothing left
    to reconcile against."""


class ProposalConcurrencyConflict(ProposalError):
    """design §6: 'if target.updated_at != target_version, return 409 with a
    conflict payload for the reviewer to resolve. No silent overwrite.'"""

    def __init__(self, message: str, *, current_updated_at) -> None:
        super().__init__(message)
        self.current_updated_at = current_updated_at


class ProposalValidationFailed(ProposalError):
    def __init__(self, errors: Any) -> None:
        super().__init__("Payload failed validation against the public API serializer.")
        self.errors = errors


def _require_reviewer_or_admin(user) -> None:
    if not has_any_role(user, [REVIEWER, ADMIN]):
        raise ProposalPermissionDenied(
            "Only a reviewer or admin may accept or reject a proposed action."
        )


def _require_pending(action: ProposedAction) -> None:
    if action.status != ProposedActionStatus.PENDING:
        raise ProposalNotPending(f"Proposed action #{action.pk} is already {action.status}.")


def _serializer_class_for(action: ProposedAction) -> type:
    content_type = action.target_content_type
    if content_type is None:
        raise ProposalError(
            f"Proposed action #{action.pk} has no target_content_type set; "
            "cannot resolve which serializer validates its payload."
        )
    model_cls = content_type.model_class()
    if model_cls is None or model_cls not in PROPOSABLE_SERIALIZERS:
        name = model_cls.__name__ if model_cls is not None else content_type
        raise ProposalError(f"{name} is not a proposable type.")
    return PROPOSABLE_SERIALIZERS[model_cls]


def reject_proposed_action(action: ProposedAction, *, user, rationale: str = "") -> ProposedAction:
    """No payload validation, no write to any domain row — reject just closes
    out the proposal. Still gated identically to accept: reviewer/admin, pending only."""
    _require_reviewer_or_admin(user)
    _require_pending(action)

    with transaction.atomic():
        action.status = ProposedActionStatus.REJECTED
        action.reviewed_by = user
        action.reviewed_at = timezone.now()
        if rationale:
            action.rationale = f"{action.rationale}\n\n[Rejected] {rationale}".strip()
        action.save(update_fields=["status", "reviewed_by", "reviewed_at", "rationale", "updated_at"])

        AuditEvent.objects.create(
            actor=user,
            verb="proposal_rejected",
            target_content_type=ContentType.objects.get_for_model(ProposedAction),
            target_object_id=action.pk,
            source=AuditSource.AI_PROPOSAL,
            proposed_action_id=action.pk,
        )
    return action


def accept_proposed_action(
    action: ProposedAction, *, user, edited_payload: dict | None = None
) -> ProposedAction:
    """"Edit then accept" is `edited_payload is not None`: it replaces `payload`
    before validation (step 3) and records status `edited_accepted` (design §6)."""
    _require_reviewer_or_admin(user)
    _require_pending(action)

    serializer_class = _serializer_class_for(action)

    target = None
    before_data = None
    if action.action_type == ProposedActionType.UPDATE:
        target = action.target
        if target is None:
            raise ProposalTargetMissing(
                f"The target of proposed action #{action.pk} no longer exists."
            )
        if action.target_version is None or target.updated_at != action.target_version:
            raise ProposalConcurrencyConflict(
                "The target has changed since this action was proposed.",
                current_updated_at=target.updated_at,
            )
        before_data = serializer_class(target).data

    edited = edited_payload is not None
    payload = edited_payload if edited else action.payload

    # The same DRF serializer the public API uses — this is the whole point of
    # design §6 step 3, not a parallel/lighter validation path for the AI route.
    serializer = serializer_class(instance=target, data=payload, partial=target is not None)
    if not serializer.is_valid():
        raise ProposalValidationFailed(serializer.errors)

    with transaction.atomic():
        try:
            instance = serializer.save()
        except DRFValidationError as exc:
            # Some serializers (e.g. TestCaseSerializer.update on a frozen case)
            # raise from inside .save() rather than populating .errors via
            # is_valid() — surface it through the same failure path either way.
            raise ProposalValidationFailed(exc.detail) from exc

        if action.action_type == ProposedActionType.CREATE:
            # created_via_proposal_id is read-only on every proposable serializer
            # (see the `api` worktree report) precisely so it can't be set via
            # payload — only accept-time code, here, sets it.
            instance.created_via_proposal_id = action.pk
            instance.save(update_fields=["created_via_proposal_id"])

        content_type = ContentType.objects.get_for_model(type(instance))
        action.applied_content_type = content_type
        action.applied_object_id = instance.pk
        action.status = (
            ProposedActionStatus.EDITED_ACCEPTED if edited else ProposedActionStatus.ACCEPTED
        )
        action.reviewed_by = user
        action.reviewed_at = timezone.now()
        if edited:
            action.payload = payload
        action.save(
            update_fields=[
                "applied_content_type",
                "applied_object_id",
                "status",
                "reviewed_by",
                "reviewed_at",
                "payload",
                "updated_at",
            ]
        )

        AuditEvent.objects.create(
            actor=user,
            verb=f"proposal_{action.action_type}_{action.status}",
            target_content_type=content_type,
            target_object_id=instance.pk,
            before=before_data,
            after=serializer_class(instance).data,
            source=AuditSource.AI_PROPOSAL,
            proposed_action_id=action.pk,
        )
    return action
