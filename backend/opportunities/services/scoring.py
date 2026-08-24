"""Scoring rubric — design §9. Pure functions over the opportunity graph.

Nulls propagate: a component is ``None`` when its underlying evidence is
missing, never a fabricated number.
"""

from collections.abc import Callable
from dataclasses import dataclass

from django.utils import timezone

from discovery.models import Control, PainPointCategory, WorkflowStep
from opportunities.models import OpportunityScore

ALGORITHM_VERSION = "v1"

_HIGH_INTEGRATION_AI_ROLES = {"orchestrate", "write_back"}
_RISK_RAISING_AI_ROLES = {"orchestrate", "write_back"}

_TRISTATE_POINTS = {"yes": 2, "partial": 1, "no": 0}
_LABELLED_HISTORY_POINTS = {"yes": 4, "partial": 2, "no": 0}
_PII_POINTS = {"none": 2, "manageable": 1, "significant": 0}


def _affected_steps(opportunity):
    return WorkflowStep.objects.filter(pain_points__in=opportunity.pain_points.all()).distinct()


def compute_value(opportunity):
    """Estimated hours/month reclaimed, banded 1-5. See design §9."""
    pain_points = list(opportunity.pain_points.all())
    if not pain_points:
        return None, {"reason": "No pain points linked to this opportunity."}

    if opportunity.workflow.volume_per_month is None:
        return None, {"reason": "Workflow has no volume_per_month recorded."}

    severity_inputs = [pp for pp in pain_points if pp.frequency is not None and pp.impact is not None]
    if not severity_inputs:
        return None, {
            "reason": "No linked pain point has both frequency and impact assessed to compute severity."
        }

    affected_steps = _affected_steps(opportunity)
    total_effort_minutes = sum(step.manual_effort_minutes or 0 for step in affected_steps)
    base_hours = total_effort_minutes * opportunity.workflow.volume_per_month / 60

    raw_severities = [pp.frequency * pp.impact for pp in severity_inputs]
    mean_raw_severity = sum(raw_severities) / len(raw_severities)
    # Normalise the 1-25 product range onto 0.5-1.5.
    severity = 0.5 + (mean_raw_severity - 1) / 24

    value_raw = base_hours * severity

    if value_raw < 5:
        score = 1
    elif value_raw <= 20:
        score = 2
    elif value_raw <= 60:
        score = 3
    elif value_raw <= 160:
        score = 4
    else:
        score = 5

    rationale = {
        "base_hours": base_hours,
        "severity": severity,
        "value_raw": value_raw,
        "affected_step_count": affected_steps.count(),
        "pain_point_count": len(severity_inputs),
    }
    return score, rationale


def compute_feasibility(opportunity):
    """Derived, starting at 5. Integration surface dominates. See design §9."""
    affected_steps = _affected_steps(opportunity)
    distinct_systems_touched = affected_steps.exclude(system__isnull=True).values("system").distinct().count()

    score = 5

    if distinct_systems_touched >= 6:
        systems_penalty = 3
    elif distinct_systems_touched >= 4:
        systems_penalty = 2
    elif distinct_systems_touched >= 2:
        systems_penalty = 1
    else:
        systems_penalty = 0
    score -= systems_penalty

    ai_role_penalty = 1 if opportunity.ai_role in _HIGH_INTEGRATION_AI_ROLES else 0
    score -= ai_role_penalty

    workflow_step_count = opportunity.workflow.steps.count()
    step_count_penalty = 1 if workflow_step_count > 12 else 0
    score -= step_count_penalty

    score = max(1, min(5, score))

    rationale = {
        "distinct_systems_touched": distinct_systems_touched,
        "systems_penalty": systems_penalty,
        "ai_role": opportunity.ai_role,
        "ai_role_penalty": ai_role_penalty,
        "workflow_step_count": workflow_step_count,
        "step_count_penalty": step_count_penalty,
    }
    return score, rationale


def compute_risk(opportunity):
    """Higher = riskier. See design §9 and the worktree brief's resolution for
    'affected steps': step-level signals from affected_steps, plus category
    signals from every linked pain point regardless of whether it has a step."""
    pain_points = list(opportunity.pain_points.all())
    if not pain_points:
        return None, {"reason": "No pain points linked to this opportunity."}

    affected_steps = _affected_steps(opportunity)

    step_risk_levels = [s.risk_level for s in affected_steps if s.risk_level is not None]
    max_step_risk_level = max(step_risk_levels) if step_risk_levels else None
    if max_step_risk_level is None:
        step_risk_contribution = 0
    elif max_step_risk_level <= 2:
        step_risk_contribution = 0
    elif max_step_risk_level == 3:
        step_risk_contribution = 1
    elif max_step_risk_level == 4:
        step_risk_contribution = 2
    else:
        step_risk_contribution = 3

    has_controls_on_affected_steps = Control.objects.filter(step__in=affected_steps).exists()
    has_control_category_pain_point = any(pp.category == PainPointCategory.CONTROL for pp in pain_points)
    has_customer_category_pain_point = any(pp.category == PainPointCategory.CUSTOMER for pp in pain_points)
    ai_role_raises_risk = opportunity.ai_role in _RISK_RAISING_AI_ROLES

    score = 1
    score += step_risk_contribution
    score += 1 if has_controls_on_affected_steps else 0
    score += 1 if has_control_category_pain_point else 0
    score += 1 if has_customer_category_pain_point else 0
    score += 1 if ai_role_raises_risk else 0
    score = max(1, min(5, score))

    if opportunity.human_in_loop_required:
        score = max(score - 1, 2)

    rationale = {
        "max_step_risk_level": max_step_risk_level,
        "step_risk_contribution": step_risk_contribution,
        "has_controls_on_affected_steps": has_controls_on_affected_steps,
        "has_control_category_pain_point": has_control_category_pain_point,
        "has_customer_category_pain_point": has_customer_category_pain_point,
        "ai_role_raises_risk": ai_role_raises_risk,
        "human_in_loop_required": opportunity.human_in_loop_required,
    }
    return score, rationale


def compute_data_readiness(opportunity):
    """Partly human-assessed. See design §9. If any of the four dr_* inputs is
    'unknown', the component is None (R0_insufficient names which is missing)."""
    dr_fields = {
        "dr_input_structured": opportunity.dr_input_structured,
        "dr_programmatic_access": opportunity.dr_programmatic_access,
        "dr_labelled_history": opportunity.dr_labelled_history,
        "dr_pii_constraint": opportunity.dr_pii_constraint,
    }
    for field_name, value in dr_fields.items():
        if value == "unknown":
            return None, {"reason": f"{field_name} is unknown."}

    raw_total = (
        _TRISTATE_POINTS[opportunity.dr_input_structured]
        + _TRISTATE_POINTS[opportunity.dr_programmatic_access]
        + _LABELLED_HISTORY_POINTS[opportunity.dr_labelled_history]
        + _PII_POINTS[opportunity.dr_pii_constraint]
    )

    workflow_data_quality_pain_points = opportunity.workflow.pain_points.filter(
        category=PainPointCategory.DATA_QUALITY
    ).count()
    data_quality_penalty = -min(2, workflow_data_quality_pain_points)

    linked_confidences = [
        pp.confidence for pp in opportunity.pain_points.all() if pp.confidence is not None
    ]
    if linked_confidences and (sum(linked_confidences) / len(linked_confidences)) < 2.5:
        low_confidence_penalty = -1
    else:
        low_confidence_penalty = 0

    adjusted_total = max(0, min(10, raw_total + data_quality_penalty + low_confidence_penalty))

    if adjusted_total <= 1:
        score = 1
    elif adjusted_total <= 3:
        score = 2
    elif adjusted_total <= 5:
        score = 3
    elif adjusted_total <= 7:
        score = 4
    else:
        score = 5

    rationale = {
        "raw_total": raw_total,
        "data_quality_penalty": data_quality_penalty,
        "low_confidence_penalty": low_confidence_penalty,
        "adjusted_total": adjusted_total,
    }
    return score, rationale


@dataclass(frozen=True)
class Rule:
    id: str
    priority: int
    predicate: Callable[..., bool]
    recommendation: str
    reason_template: str


def _r0_predicate(value, feasibility, risk, data_readiness):
    return any(c is None for c in (value, feasibility, risk, data_readiness))


RULES: list[Rule] = [
    Rule(
        id="R0_insufficient",
        priority=0,
        predicate=_r0_predicate,
        recommendation="gather_evidence",
        reason_template="At least one score component is missing evidence.",
    ),
    Rule(
        id="R2_data_first",
        priority=1,
        predicate=lambda value, feasibility, risk, data_readiness: value >= 4 and data_readiness <= 2,
        recommendation="data_remediation_first",
        reason_template="High value ({value}) but data readiness is low ({data_readiness}).",
    ),
    Rule(
        id="R3_narrow",
        priority=2,
        predicate=lambda value, feasibility, risk, data_readiness: value >= 4 and risk >= 4,
        recommendation="narrow_scope_or_add_controls",
        reason_template="High value ({value}) but risk is high ({risk}).",
    ),
    Rule(
        id="R4_spike",
        priority=3,
        predicate=lambda value, feasibility, risk, data_readiness: value >= 3 and feasibility <= 2,
        recommendation="feasibility_spike",
        reason_template="Reasonable value ({value}) but feasibility is low ({feasibility}).",
    ),
    Rule(
        id="R1_build",
        priority=4,
        predicate=lambda value, feasibility, risk, data_readiness: (
            value >= 4 and risk <= 2 and feasibility >= 3 and data_readiness >= 3
        ),
        recommendation="build_prototype",
        reason_template="High value, low risk, feasible, and data-ready.",
    ),
    Rule(
        id="R5_park",
        priority=5,
        predicate=lambda value, feasibility, risk, data_readiness: value <= 2,
        recommendation="park",
        reason_template="Value is too low ({value}) to justify pursuing now.",
    ),
    Rule(
        id="R6_default",
        priority=6,
        predicate=lambda value, feasibility, risk, data_readiness: True,
        recommendation="manual_triage",
        reason_template="No other rule matched; needs manual triage.",
    ),
]


def apply_rules(*, value, feasibility, risk, data_readiness) -> list[Rule]:
    """Every matching rule fires, in priority order. R0 short-circuits everything
    else. R6_default only fires when nothing else (excluding R0) matched."""
    r0 = RULES[0]
    if r0.predicate(value, feasibility, risk, data_readiness):
        return [r0]

    matched = [
        rule
        for rule in RULES[1:-1]
        if rule.predicate(value, feasibility, risk, data_readiness)
    ]
    if matched:
        return matched
    return [RULES[-1]]


def compute_and_save_score(opportunity):
    """Compute the rubric over `opportunity` and append an OpportunityScore.
    Never mutates an existing score row (design §4.2 / §9)."""
    value, value_rationale = compute_value(opportunity)
    feasibility, feasibility_rationale = compute_feasibility(opportunity)
    risk, risk_rationale = compute_risk(opportunity)
    data_readiness, data_readiness_rationale = compute_data_readiness(opportunity)

    matched = apply_rules(value=value, feasibility=feasibility, risk=risk, data_readiness=data_readiness)
    matched_rule_ids = [rule.id for rule in matched]
    primary_recommendation = matched[0].recommendation

    rationale = {
        "value": {"score": value, **value_rationale},
        "feasibility": {"score": feasibility, **feasibility_rationale},
        "risk": {"score": risk, **risk_rationale},
        "data_readiness": {"score": data_readiness, **data_readiness_rationale},
        "rules": [
            {
                "id": rule.id,
                "recommendation": rule.recommendation,
                "reason": rule.reason_template.format(
                    value=value, feasibility=feasibility, risk=risk, data_readiness=data_readiness
                ),
            }
            for rule in matched
        ],
    }

    return OpportunityScore.objects.create(
        opportunity=opportunity,
        value=value,
        feasibility=feasibility,
        risk=risk,
        data_readiness=data_readiness,
        matched_rule_ids=matched_rule_ids,
        primary_recommendation=primary_recommendation,
        rationale=rationale,
        algorithm_version=ALGORITHM_VERSION,
        computed_at=timezone.now(),
    )
