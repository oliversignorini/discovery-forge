import pytest

from discovery.factories import PainPointFactory, WorkflowFactory, WorkflowStepFactory
from opportunities.factories import AutomationOpportunityFactory
from opportunities.models import AiRole, DataReadinessTriState, PiiConstraint
from opportunities.services.scoring import ALGORITHM_VERSION, compute_and_save_score

pytestmark = pytest.mark.django_db


def _ready_opportunity(**overrides):
    workflow = overrides.pop("workflow", None) or WorkflowFactory(volume_per_month=200)
    opportunity = AutomationOpportunityFactory(
        workflow=workflow,
        ai_role=AiRole.SUMMARISE,
        human_in_loop_required=True,
        dr_input_structured=DataReadinessTriState.YES,
        dr_programmatic_access=DataReadinessTriState.YES,
        dr_labelled_history=DataReadinessTriState.YES,
        dr_pii_constraint=PiiConstraint.NONE,
        **overrides,
    )
    step = WorkflowStepFactory(workflow=workflow, manual_effort_minutes=60)
    pain_point = PainPointFactory(workflow=workflow, step=step, frequency=4, impact=4)
    opportunity.pain_points.add(pain_point)
    return opportunity


def test_compute_and_save_score_appends_a_score_row():
    opportunity = _ready_opportunity()
    assert opportunity.scores.count() == 0

    score = compute_and_save_score(opportunity)

    assert opportunity.scores.count() == 1
    assert score.opportunity_id == opportunity.id
    assert score.algorithm_version == ALGORITHM_VERSION


def test_compute_and_save_score_never_mutates_prior_scores():
    opportunity = _ready_opportunity()
    first = compute_and_save_score(opportunity)

    # change underlying evidence so the second score differs
    opportunity.pain_points.add(PainPointFactory(workflow=opportunity.workflow, frequency=5, impact=5))
    second = compute_and_save_score(opportunity)

    first.refresh_from_db()
    assert opportunity.scores.count() == 2
    assert first.id != second.id
    assert opportunity.scores.order_by("-computed_at", "-id").first() == second


def test_compute_and_save_score_populates_matched_rule_ids_and_primary_recommendation():
    opportunity = _ready_opportunity()

    score = compute_and_save_score(opportunity)

    assert isinstance(score.matched_rule_ids, list)
    assert len(score.matched_rule_ids) >= 1
    assert score.primary_recommendation == score.rationale["rules"][0]["recommendation"]


def test_compute_and_save_score_insufficient_evidence_path():
    workflow = WorkflowFactory(volume_per_month=None)
    opportunity = AutomationOpportunityFactory(workflow=workflow)

    score = compute_and_save_score(opportunity)

    assert score.value is None
    assert score.matched_rule_ids == ["R0_insufficient"]
    assert score.primary_recommendation == "gather_evidence"
    assert "value" in score.rationale
    assert score.rationale["value"]["score"] is None


def test_compute_and_save_score_rationale_has_per_component_breakdown():
    opportunity = _ready_opportunity()

    score = compute_and_save_score(opportunity)

    for component in ("value", "feasibility", "risk", "data_readiness"):
        assert component in score.rationale
        assert "score" in score.rationale[component]
