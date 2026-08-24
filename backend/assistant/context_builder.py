"""Pure context assembly for the grounded chat (design §5).

build_context(context_type, object_id, budget_tokens) -> ContextBundle

No HTTP, no LLM calls, no streaming — this module only reads the ORM and renders
deterministic text blocks with stable reference ids. Everything downstream (the
chat service, tool results, citation resolution) renders through the same block
format so it all gets ref ids the same way.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from discovery.models import Workflow
from opportunities.models import AutomationOpportunity
from prototypes.models import AgentPrototype, EvaluationRun

# Per-context-type token budgets (design §5). Rough estimate: ~4 chars/token —
# good enough for deterministic truncation, not meant to match a real tokenizer.
DEFAULT_BUDGETS: dict[str, int] = {
    "global": 4000,
    "workflow": 6000,
    "opportunity": 5000,
    "prototype": 4000,
    "evaluation": 4000,
}


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


@dataclass(frozen=True)
class RefTarget:
    """What a ref id resolves back to — the shape stored in ContextBundle.ref_map."""

    content_type: str  # "app_label.model_name"
    object_id: int
    field: str | None = None


@dataclass
class ContextBlock:
    ref_id: str
    text: str
    target: RefTarget
    droppable: bool = False
    # Ascending sort key used only when droppable=True. Lower drops first.
    # Two-part so one category of block (e.g. pain points) is fully exhausted
    # before the next category (e.g. steps) is ever touched.
    priority: tuple[int, int] = (0, 0)


@dataclass
class ContextBundle:
    context_type: str
    object_id: int | None
    blocks: list[ContextBlock] = field(default_factory=list)
    ref_map: dict[str, RefTarget] = field(default_factory=dict)
    truncated: bool = False
    dropped_ref_ids: list[str] = field(default_factory=list)

    @property
    def rendered_text(self) -> str:
        parts = [b.text for b in self.blocks]
        if self.truncated:
            parts.append(
                "[context truncated — the following were dropped to fit the token budget: "
                + ", ".join(self.dropped_ref_ids)
                + "]"
            )
        return "\n\n".join(parts)


def _finalize(
    context_type: str, object_id: int | None, blocks: list[ContextBlock], budget: int
) -> ContextBundle:
    def total_tokens(bs: list[ContextBlock]) -> int:
        return sum(estimate_tokens(b.text) for b in bs)

    # Drop order is priority-ascending (pain points before steps, lowest
    # severity/pain_level first within each). Final block order — for
    # rendering and for the snapshot test — stays the original build order,
    # so truncation only removes items, it never reshuffles the rest.
    drop_order = sorted((b for b in blocks if b.droppable), key=lambda b: b.priority)
    dropped: list[ContextBlock] = []
    dropped_ids: set[int] = set()
    remaining = list(drop_order)
    while total_tokens([b for b in blocks if id(b) not in dropped_ids]) > budget and remaining:
        victim = remaining.pop(0)
        dropped.append(victim)
        dropped_ids.add(id(victim))

    kept = [b for b in blocks if id(b) not in dropped_ids]

    ref_map = {b.ref_id: b.target for b in kept}
    truncated = bool(dropped)

    return ContextBundle(
        context_type=context_type,
        object_id=object_id,
        blocks=kept,
        ref_map=ref_map,
        truncated=truncated,
        dropped_ref_ids=[b.ref_id for b in dropped],
    )


def render_workflow_anchor(workflow: Workflow) -> ContextBlock:
    systems = ", ".join(s.name for s in workflow.systems) or "none recorded"
    text = (
        f"[wf:{workflow.id}] Workflow: {workflow.name}\n"
        f"Business unit: {workflow.business_unit.name}\n"
        f"Status: {workflow.get_status_display()}\n"
        f"Description: {workflow.description}\n"
        f"Current state: {workflow.current_state_summary}\n"
        f"Desired outcome: {workflow.desired_outcome}\n"
        f"Volume/month: {workflow.volume_per_month}\n"
        f"Frequency: {workflow.frequency}\n"
        f"Criticality: {workflow.criticality}\n"
        f"Systems: {systems}"
    )
    return ContextBlock(
        ref_id=f"wf:{workflow.id}",
        text=text,
        target=RefTarget("discovery.workflow", workflow.id),
        droppable=False,
    )


def render_step_block(workflow_id: int, step: Any) -> ContextBlock:
    controls = ", ".join(c.get_control_type_display() for c in step.controls.all())
    ref_id = f"wf:{workflow_id}:step:{step.sequence}"
    text = (
        f"[{ref_id}] Step {step.sequence}: {step.actor} — {step.action}\n"
        f"System: {step.system.name if step.system else 'none'}\n"
        f"Manual effort: {step.manual_effort_minutes} min\n"
        f"Pain level: {step.pain_level}\n"
        f"Risk level: {step.risk_level}\n"
        f"Controls: {controls or 'none'}"
    )
    return ContextBlock(
        ref_id=ref_id,
        text=text,
        target=RefTarget("discovery.workflowstep", step.id, field="action"),
        droppable=True,
        priority=(1, step.pain_level or 0),
    )


def render_pain_point_block(pain_point: Any) -> ContextBlock:
    ref_id = f"pp:{pain_point.id}"
    text = (
        f"[{ref_id}] Pain point ({pain_point.get_category_display()}): {pain_point.description}\n"
        f"Frequency: {pain_point.frequency}, Impact: {pain_point.impact}, "
        f"Confidence: {pain_point.confidence}\n"
        f"Evidence: {pain_point.evidence}"
    )
    severity = (pain_point.frequency or 0) * (pain_point.impact or 0)
    return ContextBlock(
        ref_id=ref_id,
        text=text,
        target=RefTarget("discovery.painpoint", pain_point.id, field="description"),
        droppable=True,
        priority=(0, severity),
    )


def _build_workflow_context(object_id: int, budget: int) -> ContextBundle:
    workflow = Workflow.objects.select_related("business_unit").get(pk=object_id)
    blocks = [render_workflow_anchor(workflow)]

    steps = list(workflow.steps.select_related("system").prefetch_related("controls").all())
    for step in steps:
        blocks.append(render_step_block(workflow.id, step))

    pain_points = list(workflow.pain_points.all())
    for pain_point in pain_points:
        blocks.append(render_pain_point_block(pain_point))

    return _finalize("workflow", object_id, blocks, budget)


def render_opportunity_anchor(opportunity: AutomationOpportunity) -> ContextBlock:
    latest_score = opportunity.scores.first()
    if latest_score is not None:
        score_text = (
            f"Latest score: value={latest_score.value} feasibility={latest_score.feasibility} "
            f"risk={latest_score.risk} data_readiness={latest_score.data_readiness} "
            f"primary_recommendation={latest_score.primary_recommendation} "
            f"matched_rules={latest_score.matched_rule_ids}"
        )
    else:
        score_text = "Latest score: not yet computed"

    text = (
        f"[opp:{opportunity.id}] Opportunity: {opportunity.title}\n"
        f"AI role: {opportunity.get_ai_role_display()}\n"
        f"Status: {opportunity.get_status_display()}\n"
        f"Proposed solution: {opportunity.proposed_solution}\n"
        f"Human in loop required: {opportunity.human_in_loop_required}\n"
        f"Data readiness: structured={opportunity.dr_input_structured} "
        f"programmatic_access={opportunity.dr_programmatic_access} "
        f"labelled_history={opportunity.dr_labelled_history} "
        f"pii={opportunity.dr_pii_constraint}\n"
        f"{score_text}"
    )
    return ContextBlock(
        ref_id=f"opp:{opportunity.id}",
        text=text,
        target=RefTarget("opportunities.automationopportunity", opportunity.id),
        droppable=False,
    )


def _build_opportunity_context(object_id: int, budget: int) -> ContextBundle:
    opportunity = (
        AutomationOpportunity.objects.select_related("workflow", "workflow__business_unit")
        .prefetch_related("scores")
        .get(pk=object_id)
    )
    blocks = [render_opportunity_anchor(opportunity), render_workflow_anchor(opportunity.workflow)]

    for pain_point in opportunity.pain_points.all():
        blocks.append(render_pain_point_block(pain_point))

    return _finalize("opportunity", object_id, blocks, budget)


def render_prototype_anchor(prototype: AgentPrototype) -> ContextBlock:
    text = (
        f"[proto:{prototype.id}] Prototype: {prototype.name}\n"
        f"Goal: {prototype.goal}\n"
        f"Context recipe: {prototype.context_recipe}\n"
        f"Tool allowlist: {prototype.tool_allowlist}\n"
        f"Status: {prototype.get_status_display()}\n"
        f"Limitations: {prototype.limitations}"
    )
    return ContextBlock(
        ref_id=f"proto:{prototype.id}",
        text=text,
        target=RefTarget("prototypes.agentprototype", prototype.id),
        droppable=False,
    )


def render_test_case_block(prototype_id: int, test_case: Any) -> ContextBlock:
    ref_id = f"proto:{prototype_id}:case:{test_case.id}"
    text = (
        f"[{ref_id}] Test case: {test_case.name}\n"
        f"Input: {test_case.input}\n"
        f"Expected behaviour: {test_case.expected_behaviour}\n"
        f"Frozen: {test_case.is_frozen}"
    )
    return ContextBlock(
        ref_id=ref_id,
        text=text,
        target=RefTarget("prototypes.testcase", test_case.id, field="expected_behaviour"),
        droppable=True,
        priority=(0, test_case.id),
    )


def _build_prototype_context(object_id: int, budget: int) -> ContextBundle:
    prototype = (
        AgentPrototype.objects.select_related("opportunity", "opportunity__workflow")
        .prefetch_related("test_cases")
        .get(pk=object_id)
    )
    blocks = [
        render_prototype_anchor(prototype),
        render_opportunity_anchor(prototype.opportunity),
    ]
    for test_case in prototype.test_cases.all():
        blocks.append(render_test_case_block(prototype.id, test_case))

    return _finalize("prototype", object_id, blocks, budget)


def render_evaluation_anchor(run: EvaluationRun) -> ContextBlock:
    text = (
        f"[eval:{run.id}] Evaluation run of {run.prototype.name}, prompt v{run.prompt_version.version}\n"
        f"Provider: {run.provider}, model: {run.model_id}, temperature: {run.temperature}\n"
        f"Started: {run.started_at}, finished: {run.finished_at}\n"
        f"Test cases: {run.test_case_ids}"
    )
    return ContextBlock(
        ref_id=f"eval:{run.id}",
        text=text,
        target=RefTarget("prototypes.evaluationrun", run.id),
        droppable=False,
    )


def render_evaluation_result_block(run_id: int, result: Any) -> ContextBlock:
    ref_id = f"eval:{run_id}:case:{result.test_case_id}"
    text = (
        f"[{ref_id}] Result for '{result.test_case.name}'\n"
        f"Raw output: {result.raw_output}\n"
        f"Assertion results: {result.assertion_results}\n"
        f"Judge score: {result.judge_score} ({result.judge_model})\n"
        f"Human verdict: {result.human_verdict}\n"
        f"Final verdict: {result.final_verdict}\n"
        f"Hallucination flag: {result.hallucination_flag}, citation flag: {result.citation_flag}"
    )
    return ContextBlock(
        ref_id=ref_id,
        text=text,
        target=RefTarget("prototypes.evaluationresult", result.id, field="raw_output"),
        droppable=True,
        priority=(0, result.test_case_id),
    )


def _build_evaluation_context(object_id: int, budget: int) -> ContextBundle:
    run = EvaluationRun.objects.select_related("prototype", "prompt_version").get(pk=object_id)
    blocks = [render_evaluation_anchor(run)]
    for result in run.results.select_related("test_case").all():
        blocks.append(render_evaluation_result_block(run.id, result))

    return _finalize("evaluation", object_id, blocks, budget)


def _build_global_context(budget: int) -> ContextBundle:
    blocks = []
    for workflow in Workflow.objects.select_related("business_unit").all():
        anchor = render_workflow_anchor(workflow)
        # In the global view every workflow is a summary, not the anchor object,
        # so it is droppable — least-recently-created dropped first (arbitrary
        # but deterministic; the design gives no ordering rule for this case).
        anchor.droppable = True
        anchor.priority = (0, workflow.id)
        blocks.append(anchor)

    return _finalize("global", None, blocks, budget)


_BUILDERS = {
    "workflow": _build_workflow_context,
    "opportunity": _build_opportunity_context,
    "prototype": _build_prototype_context,
    "evaluation": _build_evaluation_context,
}


def build_context(
    context_type: str, object_id: int | None, budget_tokens: int | None = None
) -> ContextBundle:
    if context_type not in DEFAULT_BUDGETS:
        raise ValueError(f"Unknown context_type: {context_type!r}")

    budget = budget_tokens if budget_tokens is not None else DEFAULT_BUDGETS[context_type]

    if context_type == "global":
        return _build_global_context(budget)

    if object_id is None:
        raise ValueError(f"object_id is required for context_type={context_type!r}")

    return _BUILDERS[context_type](object_id, budget)
