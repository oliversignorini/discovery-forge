import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from discovery.factories import PainPointFactory, WorkflowFactory, WorkflowStepFactory
from discovery.models import PainPoint, WorkflowStep

pytestmark = pytest.mark.django_db


def test_duplicate_step_sequence_rejected():
    workflow = WorkflowFactory()
    WorkflowStepFactory(workflow=workflow, sequence=1)
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            WorkflowStepFactory(workflow=workflow, sequence=1)


def test_step_sequence_can_repeat_across_workflows():
    WorkflowStepFactory(sequence=1)
    WorkflowStepFactory(sequence=1)  # different workflow — must not collide


@pytest.mark.parametrize("field", ["pain_level", "risk_level"])
def test_step_score_out_of_range_rejected(field):
    workflow = WorkflowFactory()
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            WorkflowStep.objects.create(
                workflow=workflow, sequence=1, actor="x", action="y", **{field: 6}
            )


@pytest.mark.parametrize("field", ["frequency", "impact", "confidence"])
def test_painpoint_score_out_of_range_rejected(field):
    workflow = WorkflowFactory()
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            PainPoint.objects.create(
                workflow=workflow, category="rework", description="x", **{field: 0}
            )


def test_painpoint_null_assessment_fields_stay_null():
    pain_point = PainPointFactory(frequency=None, impact=None, confidence=None)
    pain_point.refresh_from_db()
    assert pain_point.frequency is None
    assert pain_point.impact is None
    assert pain_point.confidence is None
    # Distinguishable from a real low score:
    other = PainPointFactory(frequency=1, impact=1, confidence=1)
    assert other.frequency == 1 and pain_point.frequency is None


def test_cross_workflow_pain_point_step_rejected():
    other_workflow_step = WorkflowStepFactory()
    workflow = WorkflowFactory()
    pain_point = PainPoint(
        workflow=workflow, step=other_workflow_step, category="rework", description="x"
    )
    with pytest.raises(ValidationError):
        pain_point.clean()


def test_same_workflow_pain_point_step_is_valid():
    workflow = WorkflowFactory()
    step = WorkflowStepFactory(workflow=workflow)
    pain_point = PainPoint(workflow=workflow, step=step, category="rework", description="x")
    pain_point.clean()  # should not raise


def test_workflow_systems_derives_from_steps():
    from discovery.factories import SystemFactory

    workflow = WorkflowFactory()
    system_a = SystemFactory()
    system_b = SystemFactory()
    WorkflowStepFactory(workflow=workflow, system=system_a)
    WorkflowStepFactory(workflow=workflow, system=system_b)
    WorkflowStepFactory(workflow=workflow, system=system_a)  # duplicate should not repeat

    assert set(workflow.systems.values_list("id", flat=True)) == {system_a.id, system_b.id}


def test_reorder_steps_renumbers_without_collision():
    from discovery.services.steps import reorder_steps

    workflow = WorkflowFactory()
    s1 = WorkflowStepFactory(workflow=workflow, sequence=1)
    s2 = WorkflowStepFactory(workflow=workflow, sequence=2)
    s3 = WorkflowStepFactory(workflow=workflow, sequence=3)

    reorder_steps(workflow, [s3.id, s1.id, s2.id])

    s1.refresh_from_db()
    s2.refresh_from_db()
    s3.refresh_from_db()
    assert (s3.sequence, s1.sequence, s2.sequence) == (1, 2, 3)
