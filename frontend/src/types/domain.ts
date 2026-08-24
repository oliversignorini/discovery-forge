/**
 * Stub domain types mirroring design §4. The `api` worktree owns the real
 * serializers/viewsets; once merged, `make types` will produce these from
 * the OpenAPI schema and this file should be deleted in favour of
 * `src/api/schema.d.ts`. See docs/plans/2026-08-24-frontend-shell-report.md.
 */

export interface CursorPage<T> {
  next: string | null
  previous: string | null
  results: T[]
}

export type WorkflowStatus =
  | 'discovery'
  | 'evaluating'
  | 'prototype'
  | 'pilot'
  | 'parked'
  | 'rejected'

export type SystemType = 'core' | 'crm' | 'document' | 'spreadsheet' | 'email' | 'manual'

export interface BusinessUnit {
  id: number
  name: string
  description: string
}

export interface DomainSystem {
  id: number
  name: string
  description: string
  system_type: SystemType
}

export interface Workflow {
  id: number
  name: string
  business_unit: number
  business_unit_name?: string
  description: string
  owner: number | null
  owner_name?: string | null
  current_state_summary: string
  desired_outcome: string
  volume_per_month: number | null
  frequency: string
  criticality: string
  status: WorkflowStatus
  systems: DomainSystem[]
  created_at: string
  updated_at: string
}

export type PainPointCategory =
  | 'rework'
  | 'data_quality'
  | 'duplication'
  | 'handoff'
  | 'ownership'
  | 'control'
  | 'reporting'
  | 'customer'

export interface WorkflowStep {
  id: number
  workflow: number
  sequence: number
  actor: string
  action: string
  system: number | null
  system_name?: string | null
  input_data: string
  output_data: string
  manual_effort_minutes: number | null
  pain_level: number | null
  risk_level: number | null
  notes: string
}

export interface PainPoint {
  id: number
  workflow: number
  step: number | null
  category: PainPointCategory
  description: string
  frequency: number | null
  impact: number | null
  confidence: number | null
  evidence: string
}

export type AiRole =
  | 'summarise'
  | 'classify'
  | 'retrieve'
  | 'draft'
  | 'recommend'
  | 'monitor'
  | 'orchestrate'
  | 'write_back'

export type DataReadinessTristate = 'yes' | 'partial' | 'no' | 'unknown'
export type PiiConstraint = 'none' | 'manageable' | 'significant' | 'unknown'

export interface AutomationOpportunity {
  id: number
  workflow: number
  workflow_name?: string
  pain_points: number[]
  title: string
  proposed_solution: string
  ai_role: AiRole
  human_in_loop_required: boolean
  suggested_next_experiment: string
  status: string
  dr_input_structured: DataReadinessTristate
  dr_programmatic_access: DataReadinessTristate
  dr_labelled_history: DataReadinessTristate
  dr_pii_constraint: PiiConstraint
  data_readiness_notes: string
  latest_score: OpportunityScore | null
  created_at: string
  updated_at: string
}

export interface OpportunityScore {
  id: number
  opportunity: number
  value: number | null
  feasibility: number | null
  risk: number | null
  data_readiness: number | null
  primary_recommendation: string
  matched_rule_ids: string[]
  rationale: Record<string, unknown>
  algorithm_version: string
  computed_at: string
}

export interface OpportunityFilters {
  workflow?: number
  business_unit?: number
  status?: string
  value?: number
  risk?: number
  data_readiness?: number
}
