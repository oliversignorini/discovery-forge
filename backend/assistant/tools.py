"""Read-only tool registry (design §5). Every handler is read-only — the only
non-read tool is `propose_action`, and that belongs to the `proposals` worktree
(it writes a ProposedAction, never a domain row).

Tool results render through the same ContextBlock/ContextBundle format as
build_context, so they get ref ids the same way and can be cited identically.
"""

from __future__ import annotations

from typing import Any, Protocol

from django.db.models import Q

from assistant.context_builder import (
    ContextBlock,
    ContextBundle,
    RefTarget,
    render_opportunity_anchor,
    render_workflow_anchor,
)
from discovery.models import Workflow
from opportunities.models import AutomationOpportunity
from patterns.models import ReusablePattern
from prototypes.models import EvaluationRun


class ToolHandler(Protocol):
    def __call__(self, params: dict[str, Any]) -> ContextBundle: ...


def _bundle(context_type: str, blocks: list[ContextBlock]) -> ContextBundle:
    return ContextBundle(
        context_type=context_type,
        object_id=None,
        blocks=blocks,
        ref_map={b.ref_id: b.target for b in blocks},
        truncated=False,
        dropped_ref_ids=[],
    )


def search_workflows(params: dict[str, Any]) -> ContextBundle:
    query = params.get("query", "")
    workflows = Workflow.objects.select_related("business_unit").filter(
        Q(name__icontains=query) | Q(description__icontains=query)
    )
    return _bundle("tool:search_workflows", [render_workflow_anchor(w) for w in workflows])


def get_opportunity(params: dict[str, Any]) -> ContextBundle:
    opportunity = AutomationOpportunity.objects.select_related(
        "workflow", "workflow__business_unit"
    ).prefetch_related("scores").get(pk=params["opportunity_id"])
    return _bundle(
        "tool:get_opportunity",
        [render_opportunity_anchor(opportunity), render_workflow_anchor(opportunity.workflow)],
    )


def list_evaluations(params: dict[str, Any]) -> ContextBundle:
    runs = EvaluationRun.objects.select_related("prototype", "prompt_version").filter(
        prototype_id=params["prototype_id"]
    )
    blocks = []
    for run in runs:
        text = (
            f"[eval:{run.id}] Evaluation run of {run.prototype.name}, prompt v{run.prompt_version.version}\n"
            f"Provider: {run.provider}, model: {run.model_id}\n"
            f"Started: {run.started_at}, finished: {run.finished_at}"
        )
        blocks.append(
            ContextBlock(
                ref_id=f"eval:{run.id}",
                text=text,
                target=RefTarget("prototypes.evaluationrun", run.id),
            )
        )
    return _bundle("tool:list_evaluations", blocks)


def find_patterns(params: dict[str, Any]) -> ContextBundle:
    query = params.get("query", "")
    patterns = ReusablePattern.objects.filter(
        Q(name__icontains=query) | Q(description__icontains=query)
    )
    blocks = []
    for pattern in patterns:
        text = (
            f"[pattern:{pattern.id}] {pattern.get_polarity_display()}: {pattern.name}\n"
            f"Description: {pattern.description}\n"
            f"When to use: {pattern.when_to_use}\n"
            f"Risks: {pattern.risks}"
        )
        blocks.append(
            ContextBlock(
                ref_id=f"pattern:{pattern.id}",
                text=text,
                target=RefTarget("patterns.reusablepattern", pattern.id),
            )
        )
    return _bundle("tool:find_patterns", blocks)


def compare_opportunities(params: dict[str, Any]) -> ContextBundle:
    opportunities = AutomationOpportunity.objects.select_related(
        "workflow", "workflow__business_unit"
    ).prefetch_related("scores").filter(pk__in=params["opportunity_ids"])
    return _bundle("tool:compare_opportunities", [render_opportunity_anchor(o) for o in opportunities])


TOOL_REGISTRY: dict[str, ToolHandler] = {
    "search_workflows": search_workflows,
    "get_opportunity": get_opportunity,
    "list_evaluations": list_evaluations,
    "find_patterns": find_patterns,
    "compare_opportunities": compare_opportunities,
}


def run_tool(name: str, params: dict[str, Any]) -> ContextBundle:
    if name not in TOOL_REGISTRY:
        raise KeyError(f"Unknown tool: {name!r}")
    return TOOL_REGISTRY[name](params)
