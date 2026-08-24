"""Snapshot test for ContextBuilder — design §5 calls it "the highest-value unit
in the project". A frozen render of a fully-populated workflow, keyed by stable
ref ids so the assertion survives dict/queryset ordering changes but still
catches any accidental change to the rendered text shape."""

import pytest

from assistant.context_builder import build_context
from discovery.factories import PainPointFactory, WorkflowFactory, WorkflowStepFactory
from discovery.models import PainPointCategory

pytestmark = pytest.mark.django_db


def test_workflow_context_snapshot():
    workflow = WorkflowFactory(
        name="Claims FNOL intake",
        description="First notice of loss capture",
        current_state_summary="Manual, email-driven",
        desired_outcome="Faster triage",
        volume_per_month=500,
        frequency="daily",
        criticality="high",
    )
    step = WorkflowStepFactory(
        workflow=workflow,
        sequence=1,
        actor="Claims consultant",
        action="Read incoming email and log the claim",
        manual_effort_minutes=15,
        pain_level=4,
        risk_level=2,
    )
    workflow_level_pain = PainPointFactory(
        workflow=workflow,
        step=None,
        category=PainPointCategory.HANDOFF,
        description="No single view of claim status across systems",
        frequency=3,
        impact=4,
        confidence=3,
        evidence="Consultants check three systems per claim",
    )
    step_level_pain = PainPointFactory(
        workflow=workflow,
        step=step,
        category=PainPointCategory.DATA_QUALITY,
        description="Free-text claim numbers are inconsistently formatted",
        frequency=4,
        impact=3,
        confidence=4,
        evidence="Sampled 20 claims, 6 had malformed numbers",
    )

    bundle = build_context("workflow", workflow.id, budget_tokens=6000)

    assert bundle.truncated is False
    # PainPoint's default ordering is -created_at with no id tiebreaker, so
    # which of two pain points created in the same instant sorts first is not
    # guaranteed — assert the leading anchor/step order strictly, and the pain
    # points as a set.
    ref_ids = [b.ref_id for b in bundle.blocks]
    assert ref_ids[:2] == [f"wf:{workflow.id}", f"wf:{workflow.id}:step:1"]
    assert set(ref_ids[2:]) == {f"pp:{step_level_pain.id}", f"pp:{workflow_level_pain.id}"}

    by_ref = {b.ref_id: b.text for b in bundle.blocks}

    assert by_ref[f"wf:{workflow.id}"] == (
        f"[wf:{workflow.id}] Workflow: Claims FNOL intake\n"
        "Business unit: " + workflow.business_unit.name + "\n"
        "Status: Discovery\n"
        "Description: First notice of loss capture\n"
        "Current state: Manual, email-driven\n"
        "Desired outcome: Faster triage\n"
        "Volume/month: 500\n"
        "Frequency: daily\n"
        "Criticality: high\n"
        "Systems: none recorded"
    )

    assert by_ref[f"wf:{workflow.id}:step:1"] == (
        f"[wf:{workflow.id}:step:1] Step 1: Claims consultant — Read incoming email and log the claim\n"
        "System: none\n"
        "Manual effort: 15 min\n"
        "Pain level: 4\n"
        "Risk level: 2\n"
        "Controls: none"
    )

    assert by_ref[f"pp:{workflow_level_pain.id}"] == (
        f"[pp:{workflow_level_pain.id}] Pain point (Handoff): "
        "No single view of claim status across systems\n"
        "Frequency: 3, Impact: 4, Confidence: 3\n"
        "Evidence: Consultants check three systems per claim"
    )

    assert by_ref[f"pp:{step_level_pain.id}"] == (
        f"[pp:{step_level_pain.id}] Pain point (Data quality): "
        "Free-text claim numbers are inconsistently formatted\n"
        "Frequency: 4, Impact: 3, Confidence: 4\n"
        "Evidence: Sampled 20 claims, 6 had malformed numbers"
    )
