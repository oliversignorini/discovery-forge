from django.db import transaction

from discovery.models import Workflow, WorkflowStep

_TEMP_SEQUENCE_BASE = 1_000_000_000


@transaction.atomic
def reorder_steps(workflow: Workflow, ordered_step_ids: list[int]) -> None:
    """Renumber a workflow's steps to match ordered_step_ids, avoiding unique-constraint
    collisions by shifting every step to a temporary out-of-range positive sequence first
    (sequence is a PositiveIntegerField, so negative values are not an option)."""
    steps = {step.id: step for step in workflow.steps.filter(id__in=ordered_step_ids)}
    if len(steps) != len(ordered_step_ids):
        raise ValueError("ordered_step_ids must reference exactly this workflow's steps")

    for offset, step_id in enumerate(ordered_step_ids):
        WorkflowStep.objects.filter(id=step_id).update(sequence=_TEMP_SEQUENCE_BASE + offset)

    for new_sequence, step_id in enumerate(ordered_step_ids, start=1):
        WorkflowStep.objects.filter(id=step_id).update(sequence=new_sequence)
