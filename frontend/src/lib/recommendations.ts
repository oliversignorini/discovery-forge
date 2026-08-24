/**
 * Styling metadata for `primary_recommendation` values — colour only. Labels
 * and the plain-English meaning come from the API (`*_display`,
 * `*_meaning`, added by the ui-polish worktree's serializer change) so they
 * never drift from Django's `RecommendationId` — see TASK.md §2.
 *
 * Semantic colour mapping is design §9 / TASK.md §5:
 *   build_prototype                        emerald
 *   park, feasibility_spike, manual_triage  slate (no strong verdict)
 *   narrow_scope_or_add_controls            amber
 *   data_remediation_first                  sky
 *   gather_evidence                         slate, dashed — different in kind
 */

export type RecommendationClasses = {
  badge: string
  dashed?: boolean
}

const BUILD: RecommendationClasses = {
  badge: 'border-rec-build-border bg-rec-build-bg text-rec-build',
}

const NEUTRAL: RecommendationClasses = {
  badge: 'border-rec-neutral-border bg-rec-neutral-bg text-rec-neutral',
}

const CAUTION: RecommendationClasses = {
  badge: 'border-rec-caution-border bg-rec-caution-bg text-rec-caution',
}

const REMEDIATE: RecommendationClasses = {
  badge: 'border-rec-remediate-border bg-rec-remediate-bg text-rec-remediate',
}

const EVIDENCE: RecommendationClasses = {
  badge: 'border-rec-evidence-border border-dashed bg-transparent text-rec-evidence',
  dashed: true,
}

export const RECOMMENDATION_STYLES: Record<string, RecommendationClasses> = {
  build_prototype: BUILD,
  park: NEUTRAL,
  feasibility_spike: NEUTRAL,
  manual_triage: NEUTRAL,
  narrow_scope_or_add_controls: CAUTION,
  data_remediation_first: REMEDIATE,
  gather_evidence: EVIDENCE,
}

export function recommendationClasses(value: string | null | undefined): RecommendationClasses {
  if (!value) return EVIDENCE
  return RECOMMENDATION_STYLES[value] ?? NEUTRAL
}

/** A score component (value/feasibility/risk/data_readiness) that is `null`
 * is missing evidence, not a low score — TASK.md §5: "must look different in
 * kind, not just in hue." Style it identically to the gather_evidence badge. */
export const NULL_SCORE_CLASSES = EVIDENCE.badge

/** Risk is the one scale where higher = worse (design §9) — only 4-5 gets a
 * caution treatment; anything lower stays plain like the other score tiles,
 * so risk isn't visually flagged when it's actually fine. Never let risk
 * share the emerald ramp used for "build" outcomes. */
export function riskClasses(risk: number | null | undefined): string {
  if (risk == null) return NULL_SCORE_CLASSES
  return risk >= 4 ? CAUTION.badge : ''
}
