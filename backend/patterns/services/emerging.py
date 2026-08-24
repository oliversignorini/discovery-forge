"""Cross-workspace pattern discovery.

Groups `AutomationOpportunity` rows by their (ai_role, human_in_loop_required)
"shape" and reports which shapes recur across more than one business unit.
A shape seen in only one business unit is evidence of a local habit, not a
cross-workspace pattern — the honesty requirement from the worktree brief is
enforced here by refusing to call anything "emerging" until it clears the
business-unit threshold, and saying explicitly why it did not.
"""

from dataclasses import dataclass, field

from django.contrib.contenttypes.models import ContentType

from discovery.models import Workflow
from opportunities.models import AutomationOpportunity
from patterns.models import PatternExample

DEFAULT_MIN_BUSINESS_UNITS = 2


@dataclass
class OpportunityRef:
    id: int
    title: str
    workflow_id: int
    workflow_name: str
    business_unit: str


@dataclass
class ShapeGroup:
    ai_role: str
    human_in_loop_required: bool
    business_unit_count: int
    business_units: list[str]
    opportunity_count: int
    opportunities: list[OpportunityRef]
    is_emerging: bool
    note: str
    matched_patterns: list[str] = field(default_factory=list)


def find_shape_groups(min_business_units: int = DEFAULT_MIN_BUSINESS_UNITS) -> list[ShapeGroup]:
    opportunities = AutomationOpportunity.objects.select_related(
        "workflow", "workflow__business_unit"
    ).all()

    buckets: dict[tuple[str, bool], list[AutomationOpportunity]] = {}
    for opp in opportunities:
        key = (opp.ai_role, opp.human_in_loop_required)
        buckets.setdefault(key, []).append(opp)

    groups = [_build_group(key, opps, min_business_units) for key, opps in buckets.items()]
    for group in groups:
        group.matched_patterns = _matched_pattern_names(group.opportunities)
    groups.sort(
        key=lambda g: (not g.is_emerging, -g.business_unit_count, g.ai_role, not g.human_in_loop_required)
    )
    return groups


def _build_group(
    key: tuple[str, bool], opps: list[AutomationOpportunity], min_business_units: int
) -> ShapeGroup:
    ai_role, human_in_loop_required = key
    business_units = sorted({opp.workflow.business_unit.name for opp in opps})
    is_emerging = len(business_units) >= min_business_units

    refs = [
        OpportunityRef(
            id=opp.id,
            title=opp.title,
            workflow_id=opp.workflow_id,
            workflow_name=opp.workflow.name,
            business_unit=opp.workflow.business_unit.name,
        )
        for opp in opps
    ]

    if is_emerging:
        note = (
            f"Seen across {len(business_units)} business units "
            f"({', '.join(business_units)}) — enough independent evidence to call this "
            "an emerging cross-workspace pattern."
        )
    elif len(business_units) == 1:
        note = (
            f"Seen in only one business unit ({business_units[0]}) — not enough evidence "
            "to call this an emerging cross-workspace pattern yet."
        )
    else:
        note = (
            f"Seen in {len(business_units)} business units, short of the "
            f"{min_business_units}-business-unit threshold for calling it emerging."
        )

    return ShapeGroup(
        ai_role=ai_role,
        human_in_loop_required=human_in_loop_required,
        business_unit_count=len(business_units),
        business_units=business_units,
        opportunity_count=len(opps),
        opportunities=refs,
        is_emerging=is_emerging,
        note=note,
    )


def _matched_pattern_names(refs: list[OpportunityRef]) -> list[str]:
    """Library patterns already wired (via PatternExample) to an opportunity in this
    shape, or to the workflow one of those opportunities belongs to."""
    opportunity_ct = ContentType.objects.get_for_model(AutomationOpportunity)
    workflow_ct = ContentType.objects.get_for_model(Workflow)

    opportunity_ids = {ref.id for ref in refs}
    workflow_ids = {ref.workflow_id for ref in refs}

    names = PatternExample.objects.filter(
        target_content_type=opportunity_ct, target_object_id__in=opportunity_ids
    ).values_list("pattern__name", flat=True)
    workflow_names = PatternExample.objects.filter(
        target_content_type=workflow_ct, target_object_id__in=workflow_ids
    ).values_list("pattern__name", flat=True)

    return sorted(set(names) | set(workflow_names))
