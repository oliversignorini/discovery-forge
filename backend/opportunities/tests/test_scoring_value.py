import pytest

from discovery.factories import PainPointFactory, WorkflowFactory, WorkflowStepFactory
from opportunities.factories import AutomationOpportunityFactory
from opportunities.services.scoring import compute_value

pytestmark = pytest.mark.django_db


def _opportunity_with_pain_point(
    *, volume_per_month=100, effort_minutes=30, frequency=3, impact=3, step=True
):
    workflow = WorkflowFactory(volume_per_month=volume_per_month)
    opportunity = AutomationOpportunityFactory(workflow=workflow)
    linked_step = (
        WorkflowStepFactory(workflow=workflow, manual_effort_minutes=effort_minutes) if step else None
    )
    pain_point = PainPointFactory(
        workflow=workflow, step=linked_step, frequency=frequency, impact=impact
    )
    opportunity.pain_points.add(pain_point)
    return opportunity


def test_value_none_when_no_pain_points_linked():
    workflow = WorkflowFactory(volume_per_month=100)
    opportunity = AutomationOpportunityFactory(workflow=workflow)

    score, rationale = compute_value(opportunity)

    assert score is None
    assert "no pain points" in rationale["reason"].lower()


def test_value_none_when_volume_per_month_missing():
    opportunity = _opportunity_with_pain_point(volume_per_month=None)

    score, rationale = compute_value(opportunity)

    assert score is None
    assert "volume" in rationale["reason"].lower()


def test_value_none_when_no_pain_point_has_both_frequency_and_impact():
    workflow = WorkflowFactory(volume_per_month=100)
    opportunity = AutomationOpportunityFactory(workflow=workflow)
    pain_point = PainPointFactory(workflow=workflow, frequency=None, impact=3)
    opportunity.pain_points.add(pain_point)

    score, rationale = compute_value(opportunity)

    assert score is None
    assert "severity" in rationale["reason"].lower()


@pytest.mark.parametrize(
    "effort_minutes,volume_per_month,frequency,impact,expected_band",
    [
        # value_raw = base_hours * severity; base_hours = effort*volume/60
        (1, 100, 1, 1, 1),  # base_hours ~1.67h, severity floor 0.5 -> value_raw < 5 -> band 1
        (6, 100, 1, 1, 2),  # base_hours=10h, severity floor 0.5 -> value_raw=5 -> band 2
        (60, 300, 5, 5, 5),  # base_hours=300h, severity ceiling 1.5 -> value_raw=450 -> band 5
    ],
)
def test_value_band_boundaries(effort_minutes, volume_per_month, frequency, impact, expected_band):
    opportunity = _opportunity_with_pain_point(
        volume_per_month=volume_per_month,
        effort_minutes=effort_minutes,
        frequency=frequency,
        impact=impact,
    )

    score, rationale = compute_value(opportunity)

    assert score == expected_band
    assert rationale["value_raw"] > 0


def test_value_uses_only_affected_step_effort_not_unrelated_steps():
    workflow = WorkflowFactory(volume_per_month=100)
    opportunity = AutomationOpportunityFactory(workflow=workflow)
    linked_step = WorkflowStepFactory(workflow=workflow, manual_effort_minutes=10)
    WorkflowStepFactory(workflow=workflow, manual_effort_minutes=1000)  # unrelated, not linked
    pain_point = PainPointFactory(workflow=workflow, step=linked_step, frequency=3, impact=3)
    opportunity.pain_points.add(pain_point)

    score, rationale = compute_value(opportunity)

    assert rationale["base_hours"] == pytest.approx(10 * 100 / 60)


def test_value_treats_missing_step_effort_as_zero_not_blocking():
    opportunity = _opportunity_with_pain_point(step=False)

    score, rationale = compute_value(opportunity)

    assert score is not None
    assert rationale["base_hours"] == 0
