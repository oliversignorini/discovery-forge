"""HTTP-level coverage for POST /api/proposals/{id}/accept/ and /reject/
(design §10). The service-level rules are covered in test_proposals_service.py;
this file confirms the view wiring — status codes, permission_classes, and that
list/retrieve are reachable for the review queue."""

import pytest

from assistant.factories import ProposedActionFactory
from assistant.models import ProposedActionStatus
from discovery.factories import PainPointFactory, WorkflowFactory
from discovery.models import PainPoint, PainPointCategory

pytestmark = pytest.mark.django_db


def test_analyst_gets_403_on_accept(analyst_client):
    action = ProposedActionFactory(model_hint=PainPoint, payload={})
    resp = analyst_client.post(f"/api/proposals/{action.id}/accept/")
    assert resp.status_code == 403


def test_analyst_gets_403_on_reject(analyst_client):
    action = ProposedActionFactory(model_hint=PainPoint, payload={})
    resp = analyst_client.post(f"/api/proposals/{action.id}/reject/")
    assert resp.status_code == 403


def test_no_role_gets_403_on_accept(no_role_client):
    action = ProposedActionFactory(model_hint=PainPoint, payload={})
    resp = no_role_client.post(f"/api/proposals/{action.id}/accept/")
    assert resp.status_code == 403


def test_reviewer_can_accept_a_create_proposal(reviewer_client):
    workflow = WorkflowFactory()
    action = ProposedActionFactory(
        model_hint=PainPoint,
        payload={
            "workflow": workflow.id,
            "category": PainPointCategory.REWORK,
            "description": "Duplicate data entry across two systems.",
        },
    )
    resp = reviewer_client.post(f"/api/proposals/{action.id}/accept/")
    assert resp.status_code == 200
    assert resp.data["status"] == ProposedActionStatus.ACCEPTED
    assert PainPoint.objects.filter(pk=resp.data["applied_object_id"]).exists()


def test_admin_can_reject(admin_client):
    action = ProposedActionFactory(model_hint=PainPoint, payload={})
    resp = admin_client.post(f"/api/proposals/{action.id}/reject/", {"rationale": "duplicate"})
    assert resp.status_code == 200
    assert resp.data["status"] == ProposedActionStatus.REJECTED


def test_stale_version_returns_409(reviewer_client):
    pain_point = PainPointFactory(description="original")
    action = ProposedActionFactory(target=pain_point, payload={"description": "proposed"})
    pain_point.description = "changed underneath the proposal"
    pain_point.save()

    resp = reviewer_client.post(f"/api/proposals/{action.id}/accept/")
    assert resp.status_code == 409
    assert "current_updated_at" in resp.data


def test_invalid_payload_returns_400_with_field_errors(reviewer_client):
    workflow = WorkflowFactory()
    action = ProposedActionFactory(
        model_hint=PainPoint,
        payload={"workflow": workflow.id, "category": "bogus", "description": "x"},
    )
    resp = reviewer_client.post(f"/api/proposals/{action.id}/accept/")
    assert resp.status_code == 400
    assert "category" in resp.data["errors"]


def test_edit_then_accept_via_api(reviewer_client):
    pain_point = PainPointFactory(description="original")
    action = ProposedActionFactory(target=pain_point, payload={"description": "AI text"})

    resp = reviewer_client.post(
        f"/api/proposals/{action.id}/accept/",
        {"payload": {"description": "reviewer edit"}},
        format="json",
    )
    assert resp.status_code == 200
    assert resp.data["status"] == ProposedActionStatus.EDITED_ACCEPTED
    pain_point.refresh_from_db()
    assert pain_point.description == "reviewer edit"


def test_already_resolved_proposal_returns_400(reviewer_client):
    action = ProposedActionFactory(
        model_hint=PainPoint, status=ProposedActionStatus.ACCEPTED, payload={}
    )
    resp = reviewer_client.post(f"/api/proposals/{action.id}/reject/")
    assert resp.status_code == 400


def test_authenticated_users_can_list_proposals(analyst_client):
    ProposedActionFactory(model_hint=PainPoint, payload={})
    resp = analyst_client.get("/api/proposals/")
    assert resp.status_code == 200
    assert resp.data["results"] or resp.data.get("count", 0) >= 1 or len(resp.data) >= 1


def test_unauthenticated_cannot_list_proposals():
    from rest_framework.test import APIClient

    resp = APIClient().get("/api/proposals/")
    assert resp.status_code in (401, 403)
