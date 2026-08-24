/** Display labels for the schema enums used by the authoring forms — design §4. */

export const WORKFLOW_STATUS_OPTIONS = [
  { value: 'discovery', label: 'Discovery' },
  { value: 'evaluating', label: 'Evaluating' },
  { value: 'prototype', label: 'Prototype' },
  { value: 'pilot', label: 'Pilot' },
  { value: 'parked', label: 'Parked' },
  { value: 'rejected', label: 'Rejected' },
] as const

export const PAIN_POINT_CATEGORY_OPTIONS = [
  { value: 'rework', label: 'Rework' },
  { value: 'data_quality', label: 'Data quality' },
  { value: 'duplication', label: 'Duplication' },
  { value: 'handoff', label: 'Handoff' },
  { value: 'ownership', label: 'Ownership' },
  { value: 'control', label: 'Control' },
  { value: 'reporting', label: 'Reporting' },
  { value: 'customer', label: 'Customer' },
] as const

export const AI_ROLE_OPTIONS = [
  { value: 'summarise', label: 'Summarise' },
  { value: 'classify', label: 'Classify' },
  { value: 'retrieve', label: 'Retrieve' },
  { value: 'draft', label: 'Draft' },
  { value: 'recommend', label: 'Recommend' },
  { value: 'monitor', label: 'Monitor' },
  { value: 'orchestrate', label: 'Orchestrate' },
  { value: 'write_back', label: 'Write back' },
] as const

export const OPPORTUNITY_STATUS_OPTIONS = [
  { value: 'identified', label: 'Identified' },
  { value: 'scored', label: 'Scored' },
  { value: 'approved', label: 'Approved' },
  { value: 'in_progress', label: 'In progress' },
  { value: 'parked', label: 'Parked' },
  { value: 'rejected', label: 'Rejected' },
] as const

export const DATA_READINESS_TRISTATE_OPTIONS = [
  { value: 'yes', label: 'Yes' },
  { value: 'partial', label: 'Partial' },
  { value: 'no', label: 'No' },
  { value: 'unknown', label: 'Unknown' },
] as const

export const PII_CONSTRAINT_OPTIONS = [
  { value: 'none', label: 'None' },
  { value: 'manageable', label: 'Manageable' },
  { value: 'significant', label: 'Significant' },
  { value: 'unknown', label: 'Unknown' },
] as const

export const POLARITY_OPTIONS = [
  { value: 'pattern', label: 'Pattern' },
  { value: 'best_practice', label: 'Best practice' },
  { value: 'anti_pattern', label: 'Anti-pattern' },
] as const

// Order matches RecommendationId's TextChoices in backend/opportunities/models.py.
// Labels only — used for filter option lists, which need the raw value to build
// a query string. When rendering an actual score, use the API's
// `primary_recommendation_display`/`primary_recommendation_meaning` instead
// (TASK.md §2: don't hand-maintain label maps for anything the API can supply).
export const RECOMMENDATION_OPTIONS = [
  { value: 'gather_evidence', label: 'Gather evidence' },
  { value: 'data_remediation_first', label: 'Data remediation first' },
  { value: 'narrow_scope_or_add_controls', label: 'Narrow scope or add controls' },
  { value: 'feasibility_spike', label: 'Feasibility spike' },
  { value: 'build_prototype', label: 'Build prototype' },
  { value: 'park', label: 'Park' },
  { value: 'manual_triage', label: 'Manual triage' },
] as const

export const SYSTEM_TYPE_OPTIONS = [
  { value: 'core', label: 'Core' },
  { value: 'crm', label: 'CRM' },
  { value: 'document', label: 'Document' },
  { value: 'spreadsheet', label: 'Spreadsheet' },
  { value: 'email', label: 'Email' },
  { value: 'manual', label: 'Manual' },
] as const
