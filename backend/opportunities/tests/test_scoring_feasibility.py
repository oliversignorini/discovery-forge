import pytest

from discovery.factories import PainPointFactory, SystemFactory, WorkflowFactory, WorkflowStepFactory
from opportunities.factories import AutomationOpportunityFactory
from opportunities.models import AiRole
from opportunities.services.scoring import compute_feasibility

pytestmark = pytest.mark.django_db


def _link_step_with_system(opportunity, workflow, system):
    step = WorkflowStepFactory(workflow=workflow, system=system)
    pain_point = PainPointFactory(workflow=workflow, step=step)
    opportunity.pain_points.add(pain_point)
    return step


def test_feasibility_starts_at_five_with_no_penalties():
    workflow = WorkflowFactory()
    opportunity = AutomationOpportunityFactory(workflow=workflow, ai_role=AiRole.SUMMARISE)

    score, rationale = compute_feasibility(opportunity)

    assert score == 5
    assert rationale["distinct_systems_touched"] == 0


def test_feasibility_penalised_by_distinct_systems_touched():
    workflow = WorkflowFactory()
    opportunity = AutomationOpportunityFactory(workflow=workflow, ai_role=AiRole.SUMMARISE)
    for _ in range(4):
        _link_step_with_system(opportunity, workflow, SystemFactory())

    score, rationale = compute_feasibility(opportunity)

    assert rationale["distinct_systems_touched"] == 4
    assert score == 3  # 5 - 2 (4-5 systems)


def test_feasibility_penalised_for_orchestrate_or_write_back_ai_role():
    workflow = WorkflowFactory()
    opportunity = AutomationOpportunityFactory(workflow=workflow, ai_role=AiRole.WRITE_BACK)

    score, rationale = compute_feasibility(opportunity)

    assert score == 4


def test_feasibility_penalised_for_long_workflows():
    workflow = WorkflowFactory()
    for i in range(13):
        WorkflowStepFactory(workflow=workflow, sequence=i + 1)
    opportunity = AutomationOpportunityFactory(workflow=workflow, ai_role=AiRole.SUMMARISE)

    score, rationale = compute_feasibility(opportunity)

    assert score == 4
    assert rationale["workflow_step_count"] == 13


def test_feasibility_clamped_at_one():
    workflow = WorkflowFactory()
    opportunity = AutomationOpportunityFactory(workflow=workflow, ai_role=AiRole.ORCHESTRATE)
    for _ in range(6):
        _link_step_with_system(opportunity, workflow, SystemFactory())
    for i in range(13):
        WorkflowStepFactory(workflow=workflow, sequence=1000 + i)

    score, rationale = compute_feasibility(opportunity)

    assert score == 1  # 5 - 3 - 1 - 1 = 0, clamped to 1
