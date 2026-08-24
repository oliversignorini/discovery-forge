import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from discovery.factories import PainPointFactory, WorkflowFactory
from opportunities.factories import AutomationOpportunityFactory
from opportunities.models import OpportunityScore, RecommendationId

pytestmark = pytest.mark.django_db


def test_cross_workflow_opportunity_pain_points_rejected():
    opportunity = AutomationOpportunityFactory()
    foreign_pain_point = PainPointFactory()  # belongs to a different workflow
    opportunity.pain_points.add(foreign_pain_point)

    with pytest.raises(ValidationError):
        opportunity.validate_pain_points()


def test_same_workflow_opportunity_pain_point_is_valid():
    workflow = WorkflowFactory()
    opportunity = AutomationOpportunityFactory(workflow=workflow)
    pain_point = PainPointFactory(workflow=workflow)
    opportunity.pain_points.add(pain_point)

    opportunity.validate_pain_points()  # should not raise


@pytest.mark.parametrize("field", ["value", "feasibility", "risk", "data_readiness"])
def test_opportunity_score_out_of_range_rejected(field):
    opportunity = AutomationOpportunityFactory()
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            OpportunityScore.objects.create(
                opportunity=opportunity,
                primary_recommendation=RecommendationId.MANUAL_TRIAGE,
                algorithm_version="v1",
                computed_at=timezone.now(),
                **{field: 6},
            )


def test_opportunity_score_null_components_distinguishable_from_low_score():
    opportunity = AutomationOpportunityFactory()
    unassessed = OpportunityScore.objects.create(
        opportunity=opportunity,
        primary_recommendation=RecommendationId.GATHER_EVIDENCE,
        algorithm_version="v1",
        computed_at=timezone.now(),
    )
    assert unassessed.value is None

    assessed = OpportunityScore.objects.create(
        opportunity=opportunity,
        value=1,
        primary_recommendation=RecommendationId.PARK,
        algorithm_version="v1",
        computed_at=timezone.now(),
    )
    assert assessed.value == 1


def test_opportunity_score_is_append_only_by_convention():
    opportunity = AutomationOpportunityFactory()
    first = OpportunityScore.objects.create(
        opportunity=opportunity,
        value=2,
        primary_recommendation=RecommendationId.PARK,
        algorithm_version="v1",
        computed_at=timezone.now(),
    )
    second = OpportunityScore.objects.create(
        opportunity=opportunity,
        value=4,
        primary_recommendation=RecommendationId.BUILD_PROTOTYPE,
        algorithm_version="v2",
        computed_at=timezone.now(),
    )
    assert opportunity.scores.count() == 2
    assert opportunity.scores.first() == second  # latest wins for display (ordering=-computed_at)
    first.refresh_from_db()
    assert first.value == 2  # never mutated
