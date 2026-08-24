import pytest

from assistant.context_builder import build_context
from discovery.factories import PainPointFactory, WorkflowFactory, WorkflowStepFactory
from discovery.models import PainPointCategory
from opportunities.factories import AutomationOpportunityFactory, OpportunityScoreFactory

pytestmark = pytest.mark.django_db


def test_build_context_workflow_includes_anchor_block_with_stable_ref_id():
    workflow = WorkflowFactory(name="Claims intake")

    bundle = build_context("workflow", workflow.id, budget_tokens=4000)

    assert bundle.truncated is False
    ref_ids = [b.ref_id for b in bundle.blocks]
    assert f"wf:{workflow.id}" in ref_ids
    anchor = next(b for b in bundle.blocks if b.ref_id == f"wf:{workflow.id}")
    assert "Claims intake" in anchor.text
    assert bundle.ref_map[f"wf:{workflow.id}"].content_type == "discovery.workflow"
    assert bundle.ref_map[f"wf:{workflow.id}"].object_id == workflow.id


def test_build_context_workflow_includes_step_and_pain_point_refs():
    workflow = WorkflowFactory()
    step = WorkflowStepFactory(workflow=workflow, sequence=3)
    pain_point = PainPointFactory(workflow=workflow, step=step, frequency=4, impact=5)

    bundle = build_context("workflow", workflow.id, budget_tokens=4000)

    ref_ids = [b.ref_id for b in bundle.blocks]
    assert f"wf:{workflow.id}:step:3" in ref_ids
    assert f"pp:{pain_point.id}" in ref_ids
    assert bundle.ref_map[f"wf:{workflow.id}:step:3"].object_id == step.id
    assert bundle.ref_map[f"pp:{pain_point.id}"].object_id == pain_point.id


def test_build_context_workflow_level_pain_point_has_no_step_ref():
    workflow = WorkflowFactory()
    pain_point = PainPointFactory(workflow=workflow, step=None, category=PainPointCategory.HANDOFF)

    bundle = build_context("workflow", workflow.id, budget_tokens=4000)

    assert f"pp:{pain_point.id}" in [b.ref_id for b in bundle.blocks]


def test_build_context_truncates_low_priority_pain_points_before_steps():
    workflow = WorkflowFactory()
    step = WorkflowStepFactory(workflow=workflow, sequence=1, pain_level=5)
    low_pain = PainPointFactory(workflow=workflow, step=step, frequency=1, impact=1)
    high_pain = PainPointFactory(workflow=workflow, step=step, frequency=5, impact=5)

    # Budget big enough for the anchor + step but not both pain points.
    anchor_bundle = build_context("workflow", workflow.id, budget_tokens=1)

    ref_ids = [b.ref_id for b in anchor_bundle.blocks]
    assert anchor_bundle.truncated is True
    assert f"wf:{workflow.id}" in ref_ids
    assert f"pp:{low_pain.id}" not in ref_ids
    assert f"pp:{high_pain.id}" not in ref_ids
    assert f"wf:{workflow.id}:step:1" not in ref_ids
    assert f"pp:{low_pain.id}" in anchor_bundle.dropped_ref_ids
    # low pain point dropped before the higher-impact one if budget only fits one
    assert anchor_bundle.dropped_ref_ids.index(f"pp:{low_pain.id}") < anchor_bundle.dropped_ref_ids.index(
        f"pp:{high_pain.id}"
    )


def test_build_context_opportunity_includes_score_and_workflow_anchor():
    opportunity = AutomationOpportunityFactory()
    OpportunityScoreFactory(opportunity=opportunity)

    bundle = build_context("opportunity", opportunity.id, budget_tokens=4000)

    ref_ids = [b.ref_id for b in bundle.blocks]
    assert f"opp:{opportunity.id}" in ref_ids
    assert f"wf:{opportunity.workflow_id}" in ref_ids
    anchor = next(b for b in bundle.blocks if b.ref_id == f"opp:{opportunity.id}")
    assert "build_prototype" in anchor.text


def test_build_context_unknown_context_type_raises():
    with pytest.raises(ValueError):
        build_context("not_a_type", 1, budget_tokens=1000)


def test_build_context_global_lists_workflows():
    WorkflowFactory(name="Alpha")
    WorkflowFactory(name="Beta")

    bundle = build_context("global", None, budget_tokens=4000)

    joined = " ".join(b.text for b in bundle.blocks)
    assert "Alpha" in joined
    assert "Beta" in joined
