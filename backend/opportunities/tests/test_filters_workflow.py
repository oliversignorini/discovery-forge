"""A filter that is not declared is silently dropped by django-filter, so an
unknown `?workflow=` returned every row rather than none. Design §10 listed
business unit / status / value / risk / data readiness and omitted workflow,
which the frontend needs. Regression test for the silent pass-through."""

import pytest

from discovery.factories import BusinessUnitFactory, WorkflowFactory
from opportunities.factories import AutomationOpportunityFactory


@pytest.mark.django_db
def test_workflow_filter_narrows_and_rejects_unknown_ids(analyst_client):
    bu = BusinessUnitFactory()
    wf_a, wf_b = WorkflowFactory(business_unit=bu), WorkflowFactory(business_unit=bu)
    AutomationOpportunityFactory(workflow=wf_a)
    AutomationOpportunityFactory(workflow=wf_b)

    def ids(query):
        response = analyst_client.get(f"/api/opportunities/{query}")
        assert response.status_code == 200
        body = response.json()
        return {row["id"] for row in body.get("results", body)}

    assert len(ids("")) == 2
    assert len(ids(f"?workflow={wf_a.pk}")) == 1
    assert ids("?workflow=999999") == set()
