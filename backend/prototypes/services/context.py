"""Context provider seam.

Design §7 says the runner "builds context from the prototype's context_recipe" —
that is `assistant.context_builder.build_context(context_type, object_id,
budget_tokens) -> ContextBundle` (design §5), owned by the `assistant-core`
worktree. `prototypes` may not import `assistant` (architecture test), so this
module defines a local Protocol with the same shape as far as the runner cares,
resolved via a dotted-path setting exactly like `settings.LLM_CLIENT` already is.

Until assistant-core exists, `StubContextProvider` renders a minimal anchor block
from the ORM directly (opportunity + workflow), with no token budgeting or
truncation. Wiring `settings.PROTOTYPE_CONTEXT_PROVIDER` to a real adapter over
`assistant.context_builder` is the seam a later worktree should close.
"""

from dataclasses import dataclass, field
from typing import Any, Protocol

from django.conf import settings
from django.utils.module_loading import import_string

from .. import models as prototype_models


@dataclass
class ContextResult:
    system_prompt_suffix: str
    ref_map: dict[str, Any] = field(default_factory=dict)
    truncated: bool = False


class ContextProvider(Protocol):
    def build(
        self, prototype: "prototype_models.AgentPrototype", test_case: "prototype_models.TestCase"
    ) -> ContextResult: ...


class StubContextProvider:
    """Minimal, budget-less anchor context straight from the ORM."""

    def build(
        self, prototype: "prototype_models.AgentPrototype", test_case: "prototype_models.TestCase"
    ) -> ContextResult:
        opportunity = prototype.opportunity
        workflow = opportunity.workflow
        ref_id = f"opp:{opportunity.pk}"
        block = (
            f"[{ref_id}] Opportunity: {opportunity.title}\n"
            f"Workflow: {workflow.name}\n"
            f"Proposed solution: {opportunity.proposed_solution}"
        )
        return ContextResult(
            system_prompt_suffix=block,
            ref_map={ref_id: ("opportunities.automationopportunity", opportunity.pk, None)},
            truncated=False,
        )


def get_context_provider() -> ContextProvider:
    dotted_path = getattr(settings, "PROTOTYPE_CONTEXT_PROVIDER", None)
    if not dotted_path:
        return StubContextProvider()
    provider_cls = import_string(dotted_path)
    return provider_cls()
