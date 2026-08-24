import pytest

from discovery.factories import ControlFactory, PainPointFactory, WorkflowFactory, WorkflowStepFactory
from discovery.models import PainPointCategory
from opportunities.factories import AutomationOpportunityFactory
from opportunities.models import AiRole
from opportunities.services.scoring import compute_risk

pytestmark = pytest.mark.django_db


def _opportunity(workflow, *, ai_role=AiRole.SUMMARISE, human_in_loop_required=False):
    return AutomationOpportunityFactory(
        workflow=workflow, ai_role=ai_role, human_in_loop_required=human_in_loop_required
    )


def test_risk_none_when_no_pain_points_linked():
    opportunity = AutomationOpportunityFactory()

    score, rationale = compute_risk(opportunity)

    assert score is None
    assert "no pain points" in rationale["reason"].lower()


def test_risk_baseline_is_one_with_no_signals():
    workflow = WorkflowFactory()
    opportunity = _opportunity(workflow)
    pain_point = PainPointFactory(workflow=workflow, category=PainPointCategory.REWORK)
    opportunity.pain_points.add(pain_point)

    score, rationale = compute_risk(opportunity)

    assert score == 1


def test_risk_driven_by_max_risk_level_across_affected_steps():
    workflow = WorkflowFactory()
    opportunity = _opportunity(workflow)
    low_risk_step = WorkflowStepFactory(workflow=workflow, risk_level=2)
    high_risk_step = WorkflowStepFactory(workflow=workflow, risk_level=5)
    opportunity.pain_points.add(PainPointFactory(workflow=workflow, step=low_risk_step))
    opportunity.pain_points.add(PainPointFactory(workflow=workflow, step=high_risk_step))

    score, rationale = compute_risk(opportunity)

    assert rationale["max_step_risk_level"] == 5
    assert score == 4  # 1 baseline + 3 for risk_level 5


def test_risk_raised_by_control_presence_on_affected_steps():
    workflow = WorkflowFactory()
    opportunity = _opportunity(workflow)
    step = WorkflowStepFactory(workflow=workflow)
    ControlFactory(step=step)
    opportunity.pain_points.add(PainPointFactory(workflow=workflow, step=step))

    score, rationale = compute_risk(opportunity)

    assert rationale["has_controls_on_affected_steps"] is True
    assert score == 2  # 1 baseline + 1 control


def test_risk_raised_by_category_control_pain_point_even_without_step():
    workflow = WorkflowFactory()
    opportunity = _opportunity(workflow)
    # workflow-level pain point (no step) still contributes via category
    pain_point = PainPointFactory(workflow=workflow, step=None, category=PainPointCategory.CONTROL)
    opportunity.pain_points.add(pain_point)

    score, rationale = compute_risk(opportunity)

    assert rationale["has_control_category_pain_point"] is True
    assert score == 2


def test_risk_raised_by_category_customer_pain_point():
    workflow = WorkflowFactory()
    opportunity = _opportunity(workflow)
    pain_point = PainPointFactory(workflow=workflow, step=None, category=PainPointCategory.CUSTOMER)
    opportunity.pain_points.add(pain_point)

    score, rationale = compute_risk(opportunity)

    assert rationale["has_customer_category_pain_point"] is True
    assert score == 2


def test_risk_raised_by_write_back_or_orchestrate_ai_role():
    workflow = WorkflowFactory()
    opportunity = _opportunity(workflow, ai_role=AiRole.WRITE_BACK)
    opportunity.pain_points.add(PainPointFactory(workflow=workflow))

    score, rationale = compute_risk(opportunity)

    assert score == 2


def test_human_in_loop_required_reduces_risk_by_one_floored_at_two():
    workflow = WorkflowFactory()
    opportunity = _opportunity(workflow, human_in_loop_required=True)
    step = WorkflowStepFactory(workflow=workflow, risk_level=5)
    opportunity.pain_points.add(PainPointFactory(workflow=workflow, step=step))

    score, rationale = compute_risk(opportunity)

    # baseline 1 + 3 (risk_level 5) = 4, human-in-loop -1 = 3
    assert score == 3


def test_human_in_loop_required_floor_never_drops_below_two():
    workflow = WorkflowFactory()
    opportunity = _opportunity(workflow, human_in_loop_required=True)
    opportunity.pain_points.add(PainPointFactory(workflow=workflow, category=PainPointCategory.REWORK))

    score, rationale = compute_risk(opportunity)

    # baseline 1, human-in-loop would drop to 0 but floors at 2
    assert score == 2
