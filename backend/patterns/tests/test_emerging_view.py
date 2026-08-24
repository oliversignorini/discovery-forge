import pytest
from rest_framework.test import APIClient

from discovery.factories import BusinessUnitFactory, UserFactory, WorkflowFactory
from opportunities.factories import AutomationOpportunityFactory
from opportunities.models import AiRole

pytestmark = pytest.mark.django_db


def _opportunity(business_unit, ai_role):
    workflow = WorkflowFactory(business_unit=business_unit)
    return AutomationOpportunityFactory(workflow=workflow, ai_role=ai_role)


def test_emerging_endpoint_requires_authentication():
    client = APIClient()

    response = client.get("/api/patterns/emerging/")

    assert response.status_code == 401


def test_emerging_endpoint_returns_shape_groups():
    bu_a = BusinessUnitFactory(name="Claims")
    bu_b = BusinessUnitFactory(name="Finance")
    _opportunity(bu_a, AiRole.RETRIEVE)
    _opportunity(bu_b, AiRole.RETRIEVE)

    client = APIClient()
    client.force_authenticate(UserFactory())

    response = client.get("/api/patterns/emerging/")

    assert response.status_code == 200
    body = response.json()
    assert body["min_business_units"] == 2
    assert len(body["groups"]) == 1
    group = body["groups"][0]
    assert group["ai_role"] == AiRole.RETRIEVE
    assert group["is_emerging"] is True
    assert group["business_unit_count"] == 2
    assert set(group["business_units"]) == {"Claims", "Finance"}
    assert len(group["opportunities"]) == 2
    assert "note" in group


def test_emerging_endpoint_accepts_min_business_units_query_param():
    bu_a = BusinessUnitFactory(name="Claims")
    bu_b = BusinessUnitFactory(name="Finance")
    _opportunity(bu_a, AiRole.MONITOR)
    _opportunity(bu_b, AiRole.MONITOR)

    client = APIClient()
    client.force_authenticate(UserFactory())

    response = client.get("/api/patterns/emerging/", {"min_business_units": 3})

    assert response.status_code == 200
    assert response.json()["groups"][0]["is_emerging"] is False
