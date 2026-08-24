import pytest

from discovery.factories import PainPointFactory, WorkflowFactory
from discovery.models import PainPointCategory
from opportunities.factories import AutomationOpportunityFactory
from opportunities.models import DataReadinessTriState, PiiConstraint
from opportunities.services.scoring import compute_data_readiness

pytestmark = pytest.mark.django_db


def _opportunity(**overrides):
    defaults = dict(
        dr_input_structured=DataReadinessTriState.YES,
        dr_programmatic_access=DataReadinessTriState.YES,
        dr_labelled_history=DataReadinessTriState.YES,
        dr_pii_constraint=PiiConstraint.NONE,
    )
    defaults.update(overrides)
    return AutomationOpportunityFactory(**defaults)


@pytest.mark.parametrize(
    "field",
    ["dr_input_structured", "dr_programmatic_access", "dr_labelled_history", "dr_pii_constraint"],
)
def test_data_readiness_none_when_any_input_unknown(field):
    unknown = PiiConstraint.UNKNOWN if field == "dr_pii_constraint" else DataReadinessTriState.UNKNOWN
    kwargs = {field: unknown}
    opportunity = _opportunity(**kwargs)

    score, rationale = compute_data_readiness(opportunity)

    assert score is None
    assert field in rationale["reason"]


def test_data_readiness_max_score_with_all_yes_and_no_pii():
    opportunity = _opportunity()

    score, rationale = compute_data_readiness(opportunity)

    # raw = 2 + 2 + 4 + 2 = 10 -> band 5
    assert rationale["raw_total"] == 10
    assert score == 5


def test_data_readiness_partial_and_no_scoring():
    opportunity = _opportunity(
        dr_input_structured=DataReadinessTriState.PARTIAL,
        dr_programmatic_access=DataReadinessTriState.NO,
        dr_labelled_history=DataReadinessTriState.PARTIAL,
        dr_pii_constraint=PiiConstraint.MANAGEABLE,
    )

    score, rationale = compute_data_readiness(opportunity)

    # raw = 1 + 0 + 2 + 1 = 4 -> band 3
    assert rationale["raw_total"] == 4
    assert score == 3


def test_data_readiness_deducts_for_data_quality_pain_points_on_workflow_capped_at_two():
    workflow = WorkflowFactory()
    opportunity = _opportunity(workflow=workflow)
    for _ in range(3):
        PainPointFactory(workflow=workflow, category=PainPointCategory.DATA_QUALITY)

    score, rationale = compute_data_readiness(opportunity)

    assert rationale["data_quality_penalty"] == -2
    # raw = 10 - 2 = 8 -> band 5 (8-10)
    assert score == 5


def test_data_readiness_deducts_for_low_confidence_linked_pain_points():
    workflow = WorkflowFactory()
    opportunity = _opportunity(workflow=workflow)
    pp = PainPointFactory(workflow=workflow, confidence=1)
    opportunity.pain_points.add(pp)

    score, rationale = compute_data_readiness(opportunity)

    assert rationale["low_confidence_penalty"] == -1
    # raw = 10 - 1 = 9 -> band 5
    assert score == 5


def test_data_readiness_no_confidence_penalty_when_no_linked_pain_points_have_confidence():
    opportunity = _opportunity()

    score, rationale = compute_data_readiness(opportunity)

    assert rationale["low_confidence_penalty"] == 0


def test_data_readiness_clamped_at_zero_floor():
    workflow = WorkflowFactory()
    opportunity = _opportunity(
        workflow=workflow,
        dr_input_structured=DataReadinessTriState.NO,
        dr_programmatic_access=DataReadinessTriState.NO,
        dr_labelled_history=DataReadinessTriState.NO,
        dr_pii_constraint=PiiConstraint.SIGNIFICANT,
    )
    for _ in range(3):
        PainPointFactory(workflow=workflow, category=PainPointCategory.DATA_QUALITY)
    low_conf_pp = PainPointFactory(workflow=workflow, confidence=1)
    opportunity.pain_points.add(low_conf_pp)

    score, rationale = compute_data_readiness(opportunity)

    # raw = 0, penalties -2 -1 = -3, clamped to 0 -> band 1
    assert rationale["raw_total"] == 0
    assert score == 1
