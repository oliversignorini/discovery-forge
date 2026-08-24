"""Unit tests for assistant.services.proposals — design §6's acceptance order:
permission check -> concurrency check -> validation -> write -> audit. These
call the service directly (no HTTP) so the reviewer/admin-only rule and the
"same serializer as the public API" guarantee are both testable without a client."""

import pytest
from django.utils import timezone

from assistant.factories import ProposedActionFactory
from assistant.models import ProposedActionStatus, ProposedActionType
from assistant.services.proposals import (
    ProposalConcurrencyConflict,
    ProposalNotPending,
    ProposalPermissionDenied,
    ProposalTargetMissing,
    ProposalValidationFailed,
    accept_proposed_action,
    reject_proposed_action,
)
from common.models import AuditEvent, AuditSource
from discovery.factories import PainPointFactory, WorkflowFactory
from discovery.models import PainPoint, PainPointCategory
from opportunities.models import AutomationOpportunity
from patterns.factories import ReusablePatternFactory
from prototypes.factories import TestCaseFactory

pytestmark = pytest.mark.django_db


# --- permission check --------------------------------------------------------


def test_analyst_cannot_accept(analyst_client):
    workflow = WorkflowFactory()
    action = ProposedActionFactory(
        model_hint=PainPoint,
        payload={
            "workflow": workflow.id,
            "category": PainPointCategory.REWORK,
            "description": "Manual re-keying between two systems.",
        },
    )
    with pytest.raises(ProposalPermissionDenied):
        accept_proposed_action(action, user=analyst_client.user)
    action.refresh_from_db()
    assert action.status == ProposedActionStatus.PENDING


def test_analyst_cannot_reject(analyst_client):
    action = ProposedActionFactory(model_hint=PainPoint, payload={})
    with pytest.raises(ProposalPermissionDenied):
        reject_proposed_action(action, user=analyst_client.user)


def test_no_role_cannot_accept(no_role_client):
    action = ProposedActionFactory(model_hint=PainPoint, payload={})
    with pytest.raises(ProposalPermissionDenied):
        accept_proposed_action(action, user=no_role_client.user)


@pytest.mark.parametrize("client_fixture", ["reviewer_client", "admin_client"])
def test_reviewer_or_admin_can_accept(request, client_fixture):
    client = request.getfixturevalue(client_fixture)
    workflow = WorkflowFactory()
    action = ProposedActionFactory(
        model_hint=PainPoint,
        payload={
            "workflow": workflow.id,
            "category": PainPointCategory.REWORK,
            "description": "Manual re-keying between two systems.",
        },
    )
    result = accept_proposed_action(action, user=client.user)
    assert result.status == ProposedActionStatus.ACCEPTED


# --- pending-only --------------------------------------------------------


def test_cannot_accept_already_rejected(reviewer_client):
    action = ProposedActionFactory(
        model_hint=PainPoint, status=ProposedActionStatus.REJECTED, payload={}
    )
    with pytest.raises(ProposalNotPending):
        accept_proposed_action(action, user=reviewer_client.user)


def test_cannot_reject_already_accepted(reviewer_client):
    action = ProposedActionFactory(
        model_hint=PainPoint, status=ProposedActionStatus.ACCEPTED, payload={}
    )
    with pytest.raises(ProposalNotPending):
        reject_proposed_action(action, user=reviewer_client.user)


# --- concurrency check --------------------------------------------------------


def test_stale_target_version_returns_conflict(reviewer_client):
    pain_point = PainPointFactory(description="original")
    action = ProposedActionFactory(target=pain_point, payload={"description": "proposed edit"})
    # Simulate someone else editing the row after the proposal was made.
    pain_point.description = "edited by someone else in the meantime"
    pain_point.save()

    with pytest.raises(ProposalConcurrencyConflict) as excinfo:
        accept_proposed_action(action, user=reviewer_client.user)
    assert excinfo.value.current_updated_at == pain_point.updated_at
    action.refresh_from_db()
    assert action.status == ProposedActionStatus.PENDING


def test_matching_target_version_accepts(reviewer_client):
    pain_point = PainPointFactory(description="original")
    action = ProposedActionFactory(target=pain_point, payload={"description": "proposed edit"})

    result = accept_proposed_action(action, user=reviewer_client.user)

    pain_point.refresh_from_db()
    assert pain_point.description == "proposed edit"
    assert result.status == ProposedActionStatus.ACCEPTED
    assert result.applied_object_id == pain_point.id


def test_deleted_target_raises_target_missing(reviewer_client):
    pain_point = PainPointFactory()
    action = ProposedActionFactory(target=pain_point, payload={"description": "x"})
    pain_point_id = pain_point.id
    PainPoint.objects.filter(pk=pain_point_id).delete()

    with pytest.raises(ProposalTargetMissing):
        accept_proposed_action(action, user=reviewer_client.user)


# --- validation through the public API serializer -----------------------------


def test_invalid_payload_is_rejected(reviewer_client):
    workflow = WorkflowFactory()
    action = ProposedActionFactory(
        model_hint=PainPoint,
        payload={"workflow": workflow.id, "category": "not-a-real-category", "description": "x"},
    )
    with pytest.raises(ProposalValidationFailed) as excinfo:
        accept_proposed_action(action, user=reviewer_client.user)
    assert "category" in excinfo.value.errors
    action.refresh_from_db()
    assert action.status == ProposedActionStatus.PENDING


def test_cross_workflow_pain_point_rejected_same_as_public_api(reviewer_client):
    """AutomationOpportunitySerializer.validate() rejects pain points from another
    workflow — accept-time validation must inherit that, proving there is no
    privileged AI-only path (design §6 step 3)."""
    workflow = WorkflowFactory()
    foreign_pain_point = PainPointFactory()  # different workflow
    action = ProposedActionFactory(
        model_hint=AutomationOpportunity,
        payload={
            "workflow": workflow.id,
            "title": "Auto-draft renewal letter",
            "ai_role": "draft",
            "pain_points": [foreign_pain_point.id],
        },
    )

    with pytest.raises(ProposalValidationFailed) as excinfo:
        accept_proposed_action(action, user=reviewer_client.user)
    assert "pain_points" in excinfo.value.errors


def test_frozen_test_case_update_rejected(reviewer_client):
    test_case = TestCaseFactory()
    test_case.frozen_at = timezone.now()
    test_case.save(update_fields=["frozen_at"])
    action = ProposedActionFactory(target=test_case, payload={"name": "renamed"})

    with pytest.raises(ProposalValidationFailed):
        accept_proposed_action(action, user=reviewer_client.user)
    test_case.refresh_from_db()
    assert test_case.name != "renamed"


# --- write + provenance --------------------------------------------------------


def test_create_sets_created_via_proposal_id(reviewer_client):
    workflow = WorkflowFactory()
    action = ProposedActionFactory(
        model_hint=PainPoint,
        payload={
            "workflow": workflow.id,
            "category": PainPointCategory.DATA_QUALITY,
            "description": "Free-text field should be structured.",
        },
    )
    result = accept_proposed_action(action, user=reviewer_client.user)

    created = PainPoint.objects.get(pk=result.applied_object_id)
    assert created.created_via_proposal_id == action.pk
    assert result.applied_content_type.model_class() is PainPoint


def test_update_does_not_touch_created_via_proposal_id(reviewer_client):
    pain_point = PainPointFactory()
    assert pain_point.created_via_proposal_id is None
    action = ProposedActionFactory(target=pain_point, payload={"description": "updated text"})

    accept_proposed_action(action, user=reviewer_client.user)

    pain_point.refresh_from_db()
    assert pain_point.created_via_proposal_id is None


def test_edit_then_accept_uses_edited_payload_and_records_edited_accepted(reviewer_client):
    pain_point = PainPointFactory(description="original")
    action = ProposedActionFactory(target=pain_point, payload={"description": "AI-proposed text"})

    result = accept_proposed_action(
        action, user=reviewer_client.user, edited_payload={"description": "reviewer-edited text"}
    )

    pain_point.refresh_from_db()
    assert pain_point.description == "reviewer-edited text"
    assert result.status == ProposedActionStatus.EDITED_ACCEPTED
    assert result.payload == {"description": "reviewer-edited text"}


def test_reusable_pattern_and_test_case_are_proposable(reviewer_client):
    prototype_case = TestCaseFactory()
    action = ProposedActionFactory(
        target=prototype_case, payload={"name": "renamed via proposal"}
    )
    accept_proposed_action(action, user=reviewer_client.user)
    prototype_case.refresh_from_db()
    assert prototype_case.name == "renamed via proposal"

    pattern = ReusablePatternFactory(name="original name")
    action2 = ProposedActionFactory(target=pattern, payload={"name": "renamed pattern"})
    accept_proposed_action(action2, user=reviewer_client.user)
    pattern.refresh_from_db()
    assert pattern.name == "renamed pattern"


# --- audit ---------------------------------------------------------------------


def test_accept_writes_audit_event(reviewer_client):
    pain_point = PainPointFactory()
    action = ProposedActionFactory(target=pain_point, payload={"description": "new text"})

    accept_proposed_action(action, user=reviewer_client.user)

    event = AuditEvent.objects.latest("created_at")
    assert event.source == AuditSource.AI_PROPOSAL
    assert event.proposed_action_id == action.pk
    assert event.target_object_id == pain_point.id
    assert event.actor == reviewer_client.user


def test_reject_writes_audit_event_and_no_domain_write(reviewer_client):
    workflow = WorkflowFactory()
    action = ProposedActionFactory(
        model_hint=PainPoint,
        payload={
            "workflow": workflow.id,
            "category": PainPointCategory.REWORK,
            "description": "should never be written",
        },
    )
    before_count = PainPoint.objects.count()

    result = reject_proposed_action(action, user=reviewer_client.user, rationale="not relevant")

    assert result.status == ProposedActionStatus.REJECTED
    assert PainPoint.objects.count() == before_count
    event = AuditEvent.objects.latest("created_at")
    assert event.verb == "proposal_rejected"
    assert event.source == AuditSource.AI_PROPOSAL


# --- no deletes ------------------------------------------------------------


def test_proposed_action_type_choices_have_no_delete():
    assert set(ProposedActionType.values) == {"create", "update"}
