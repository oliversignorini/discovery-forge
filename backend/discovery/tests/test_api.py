import pytest
from rest_framework.test import APIClient

from discovery.factories import (
    BusinessUnitFactory,
    PainPointFactory,
    SystemFactory,
    WorkflowFactory,
    WorkflowStepFactory,
)

pytestmark = pytest.mark.django_db


def test_list_business_units_requires_authentication():
    """Any authenticated user reads (design §10) — but no auth at all is 401/403."""
    resp = APIClient().get("/api/business-units/")
    assert resp.status_code in (401, 403)


def test_no_role_user_can_read(no_role_client):
    BusinessUnitFactory()
    resp = no_role_client.get("/api/business-units/")
    assert resp.status_code == 200
    assert resp.data["results"]


def test_no_role_user_cannot_write_business_unit(no_role_client):
    resp = no_role_client.post("/api/business-units/", {"name": "Claims"})
    assert resp.status_code == 403


def test_analyst_can_write_business_unit(analyst_client):
    resp = analyst_client.post("/api/business-units/", {"name": "Claims"})
    assert resp.status_code == 201


def test_workflow_systems_is_derived_from_steps(analyst_client):
    system = SystemFactory()
    step = WorkflowStepFactory(system=system)
    resp = analyst_client.get(f"/api/workflows/{step.workflow_id}/")
    assert resp.status_code == 200
    assert resp.data["systems"] == [system.id]


def test_workflow_filter_by_business_unit(analyst_client):
    bu1, bu2 = BusinessUnitFactory(), BusinessUnitFactory()
    wf1 = WorkflowFactory(business_unit=bu1)
    WorkflowFactory(business_unit=bu2)
    resp = analyst_client.get(f"/api/workflows/?business_unit={bu1.id}")
    ids = [row["id"] for row in resp.data["results"]]
    assert ids == [wf1.id]


def test_workflow_step_duplicate_sequence_rejected(analyst_client):
    step = WorkflowStepFactory(sequence=1)
    resp = analyst_client.post(
        "/api/workflow-steps/",
        {
            "workflow": step.workflow_id,
            "sequence": 1,
            "actor": "Someone",
            "action": "Do a thing",
        },
    )
    assert resp.status_code == 400
    assert "sequence" in resp.data


def test_pain_point_create_rejects_step_from_another_workflow(analyst_client):
    other_step = WorkflowStepFactory()
    workflow = WorkflowFactory()
    resp = analyst_client.post(
        "/api/pain-points/",
        {
            "workflow": workflow.id,
            "step": other_step.id,
            "category": "rework",
            "description": "Cross-workflow step",
        },
    )
    assert resp.status_code == 400
    assert "step" in resp.data


def test_pain_point_create_same_workflow_step_is_valid(analyst_client):
    step = WorkflowStepFactory()
    resp = analyst_client.post(
        "/api/pain-points/",
        {
            "workflow": step.workflow_id,
            "step": step.id,
            "category": "rework",
            "description": "Same-workflow step",
        },
    )
    assert resp.status_code == 201


def test_pain_point_filter_by_workflow(analyst_client):
    pp1 = PainPointFactory()
    PainPointFactory()
    resp = analyst_client.get(f"/api/pain-points/?workflow={pp1.workflow_id}")
    ids = [row["id"] for row in resp.data["results"]]
    assert ids == [pp1.id]


def test_reviewer_can_also_write_discovery_data(reviewer_client):
    """design §10: reviewer has everything analyst has, plus review powers."""
    resp = reviewer_client.post("/api/business-units/", {"name": "Finance"})
    assert resp.status_code == 201


def test_reorder_steps_endpoint_renumbers_via_service(analyst_client):
    workflow = WorkflowFactory()
    s1 = WorkflowStepFactory(workflow=workflow, sequence=1)
    s2 = WorkflowStepFactory(workflow=workflow, sequence=2)
    s3 = WorkflowStepFactory(workflow=workflow, sequence=3)

    resp = analyst_client.post(
        f"/api/workflows/{workflow.id}/reorder-steps/",
        {"ordered_step_ids": [s3.id, s1.id, s2.id]},
        format="json",
    )

    assert resp.status_code == 200
    by_id = {row["id"]: row["sequence"] for row in resp.data["results"]}
    assert by_id == {s3.id: 1, s1.id: 2, s2.id: 3}


def test_reorder_steps_rejects_ids_outside_workflow(analyst_client):
    workflow = WorkflowFactory()
    own_step = WorkflowStepFactory(workflow=workflow, sequence=1)
    foreign_step = WorkflowStepFactory(sequence=1)

    resp = analyst_client.post(
        f"/api/workflows/{workflow.id}/reorder-steps/",
        {"ordered_step_ids": [own_step.id, foreign_step.id]},
        format="json",
    )

    assert resp.status_code == 400


def test_workflow_serializer_includes_display_and_name_fields(analyst_client):
    bu = BusinessUnitFactory(name="Claims")
    workflow = WorkflowFactory(business_unit=bu, status="evaluating")
    resp = analyst_client.get(f"/api/workflows/{workflow.id}/")
    assert resp.status_code == 200
    assert resp.data["business_unit_name"] == "Claims"
    assert resp.data["status"] == "evaluating"
    assert resp.data["status_display"] == "Evaluating"


def test_pain_point_serializer_includes_category_display(analyst_client):
    pp = PainPointFactory(category="data_quality")
    resp = analyst_client.get(f"/api/pain-points/{pp.id}/")
    assert resp.status_code == 200
    assert resp.data["category"] == "data_quality"
    assert resp.data["category_display"] == "Data quality"


def test_reorder_steps_requires_write_role(no_role_client):
    workflow = WorkflowFactory()
    step = WorkflowStepFactory(workflow=workflow, sequence=1)

    resp = no_role_client.post(
        f"/api/workflows/{workflow.id}/reorder-steps/",
        {"ordered_step_ids": [step.id]},
        format="json",
    )

    assert resp.status_code == 403
