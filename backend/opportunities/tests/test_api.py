import pytest
from django.contrib.contenttypes.models import ContentType

from discovery.factories import PainPointFactory, WorkflowFactory
from discovery.models import Workflow
from opportunities.factories import AutomationOpportunityFactory, OpportunityScoreFactory

pytestmark = pytest.mark.django_db


def test_analyst_can_create_opportunity(analyst_client):
    workflow = WorkflowFactory()
    resp = analyst_client.post(
        "/api/opportunities/",
        {
            "workflow": workflow.id,
            "title": "Auto-triage claims intake",
            "ai_role": "classify",
        },
    )
    assert resp.status_code == 201


def test_no_role_client_cannot_create_opportunity(no_role_client):
    workflow = WorkflowFactory()
    resp = no_role_client.post(
        "/api/opportunities/",
        {"workflow": workflow.id, "title": "x", "ai_role": "classify"},
    )
    assert resp.status_code == 403


def test_opportunity_rejects_pain_point_from_another_workflow(analyst_client):
    workflow = WorkflowFactory()
    foreign_pain_point = PainPointFactory()  # different workflow
    resp = analyst_client.post(
        "/api/opportunities/",
        {
            "workflow": workflow.id,
            "title": "x",
            "ai_role": "classify",
            "pain_points": [foreign_pain_point.id],
        },
    )
    assert resp.status_code == 400
    assert "pain_points" in resp.data


def test_opportunity_accepts_same_workflow_pain_point(analyst_client):
    workflow = WorkflowFactory()
    pain_point = PainPointFactory(workflow=workflow)
    resp = analyst_client.post(
        "/api/opportunities/",
        {
            "workflow": workflow.id,
            "title": "x",
            "ai_role": "classify",
            "pain_points": [pain_point.id],
        },
    )
    assert resp.status_code == 201


def test_opportunity_detail_exposes_latest_score(analyst_client):
    opportunity = AutomationOpportunityFactory()
    OpportunityScoreFactory(opportunity=opportunity, primary_recommendation="park")
    latest = OpportunityScoreFactory(opportunity=opportunity, primary_recommendation="build_prototype")

    resp = analyst_client.get(f"/api/opportunities/{opportunity.id}/")
    assert resp.data["latest_score"]["id"] == latest.id
    assert resp.data["latest_score"]["primary_recommendation"] == "build_prototype"


def test_opportunity_with_no_score_has_null_latest_score(analyst_client):
    opportunity = AutomationOpportunityFactory()
    resp = analyst_client.get(f"/api/opportunities/{opportunity.id}/")
    assert resp.data["latest_score"] is None


def test_opportunity_filter_by_value_uses_latest_score(analyst_client):
    opportunity = AutomationOpportunityFactory()
    OpportunityScoreFactory(opportunity=opportunity, value=1)
    OpportunityScoreFactory(opportunity=opportunity, value=5)  # latest wins
    other = AutomationOpportunityFactory()
    OpportunityScoreFactory(opportunity=other, value=1)

    resp = analyst_client.get("/api/opportunities/?value=5")
    ids = [row["id"] for row in resp.data["results"]]
    assert ids == [opportunity.id]


def test_opportunity_filter_by_workflow(analyst_client):
    workflow = WorkflowFactory()
    opportunity = AutomationOpportunityFactory(workflow=workflow)
    AutomationOpportunityFactory()  # different workflow — must not show up

    resp = analyst_client.get(f"/api/opportunities/?workflow={workflow.id}")

    ids = [row["id"] for row in resp.data["results"]]
    assert ids == [opportunity.id]


def test_opportunity_serializer_includes_display_and_name_fields(analyst_client):
    workflow = WorkflowFactory(name="First Notice of Loss")
    opportunity = AutomationOpportunityFactory(workflow=workflow, ai_role="classify", status="identified")

    resp = analyst_client.get(f"/api/opportunities/{opportunity.id}/")

    assert resp.data["workflow_name"] == "First Notice of Loss"
    assert resp.data["ai_role_display"] == "Classify"
    assert resp.data["status_display"] == "Identified"


def test_opportunity_score_includes_recommendation_display_and_meaning(analyst_client):
    opportunity = AutomationOpportunityFactory()
    OpportunityScoreFactory(opportunity=opportunity, primary_recommendation="build_prototype")

    resp = analyst_client.get(f"/api/opportunities/{opportunity.id}/")

    score = resp.data["latest_score"]
    assert score["primary_recommendation_display"] == "Build prototype"
    assert score["primary_recommendation_meaning"]


def test_opportunity_filter_by_recommendation_uses_latest_score(analyst_client):
    built = AutomationOpportunityFactory()
    OpportunityScoreFactory(opportunity=built, primary_recommendation="park")
    OpportunityScoreFactory(opportunity=built, primary_recommendation="build_prototype")
    other = AutomationOpportunityFactory()
    OpportunityScoreFactory(opportunity=other, primary_recommendation="park")

    resp = analyst_client.get("/api/opportunities/?recommendation=build_prototype")

    ids = [row["id"] for row in resp.data["results"]]
    assert ids == [built.id]


def test_opportunity_score_endpoint_is_read_only(analyst_client):
    opportunity = AutomationOpportunityFactory()
    resp = analyst_client.post(
        "/api/opportunity-scores/",
        {"opportunity": opportunity.id, "primary_recommendation": "build_prototype"},
    )
    assert resp.status_code == 405


def test_human_review_requires_reviewer_role(analyst_client, reviewer_client):
    workflow = WorkflowFactory()
    ct = ContentType.objects.get_for_model(Workflow)
    payload = {
        "target_content_type": ct.id,
        "target_object_id": workflow.id,
        "verdict": "approved",
    }
    resp = analyst_client.post("/api/human-reviews/", payload)
    assert resp.status_code == 403

    resp = reviewer_client.post("/api/human-reviews/", payload)
    assert resp.status_code == 201
    assert resp.data["reviewed_by"] == reviewer_client.user.id
