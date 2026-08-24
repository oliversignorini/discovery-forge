import pytest
from rest_framework.test import APIClient

from common.roles import ANALYST, get_or_create_role_groups
from discovery.factories import PainPointFactory, UserFactory, WorkflowFactory, WorkflowStepFactory
from opportunities.factories import AutomationOpportunityFactory
from opportunities.models import AiRole, DataReadinessTriState, PiiConstraint

pytestmark = pytest.mark.django_db


def _analyst_client():
    user = UserFactory()
    groups = get_or_create_role_groups()
    user.groups.add(groups[ANALYST])
    client = APIClient()
    client.force_authenticate(user=user)
    return client, user


def _scoreable_opportunity():
    workflow = WorkflowFactory(volume_per_month=200)
    opportunity = AutomationOpportunityFactory(
        workflow=workflow,
        ai_role=AiRole.SUMMARISE,
        human_in_loop_required=True,
        dr_input_structured=DataReadinessTriState.YES,
        dr_programmatic_access=DataReadinessTriState.YES,
        dr_labelled_history=DataReadinessTriState.YES,
        dr_pii_constraint=PiiConstraint.NONE,
    )
    step = WorkflowStepFactory(workflow=workflow, manual_effort_minutes=60)
    pain_point = PainPointFactory(workflow=workflow, step=step, frequency=4, impact=4)
    opportunity.pain_points.add(pain_point)
    return opportunity


def test_score_endpoint_requires_authentication():
    opportunity = _scoreable_opportunity()
    client = APIClient()

    response = client.post(f"/api/opportunities/{opportunity.id}/score/")

    assert response.status_code == 401


def test_score_endpoint_creates_and_returns_a_score():
    opportunity = _scoreable_opportunity()
    client, _ = _analyst_client()

    response = client.post(f"/api/opportunities/{opportunity.id}/score/")

    assert response.status_code == 201
    assert opportunity.scores.count() == 1
    body = response.json()
    assert body["primary_recommendation"]
    assert body["matched_rule_ids"]
    assert "rationale" in body


def test_score_endpoint_403_for_user_without_a_role():
    opportunity = _scoreable_opportunity()
    user = UserFactory()
    client = APIClient()
    client.force_authenticate(user=user)

    response = client.post(f"/api/opportunities/{opportunity.id}/score/")

    assert response.status_code == 403


def test_score_endpoint_404_for_unknown_opportunity():
    client, _ = _analyst_client()

    response = client.post("/api/opportunities/999999/score/")

    assert response.status_code == 404


def test_score_endpoint_appends_not_replaces_on_repeat_calls():
    opportunity = _scoreable_opportunity()
    client, _ = _analyst_client()

    client.post(f"/api/opportunities/{opportunity.id}/score/")
    client.post(f"/api/opportunities/{opportunity.id}/score/")

    assert opportunity.scores.count() == 2
