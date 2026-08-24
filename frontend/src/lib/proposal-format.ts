import {
  AI_ROLE_OPTIONS,
  DATA_READINESS_TRISTATE_OPTIONS,
  OPPORTUNITY_STATUS_OPTIONS,
  PAIN_POINT_CATEGORY_OPTIONS,
  PII_CONSTRAINT_OPTIONS,
  POLARITY_OPTIONS,
} from '@/lib/enums'

/** Friendlier labels than a bare humanize() for fields whose snake_case name
 * reads awkwardly once split ("dr input structured", "ai role"). */
const FIELD_LABELS: Record<string, string> = {
  workflow: 'Workflow',
  step: 'Step',
  pain_points: 'Pain points',
  proposed_solution: 'Proposed solution',
  ai_role: 'AI role',
  human_in_loop_required: 'Human in the loop required',
  suggested_next_experiment: 'Suggested next experiment',
  dr_input_structured: 'Input structured',
  dr_programmatic_access: 'Programmatic access',
  dr_labelled_history: 'Labelled history',
  dr_pii_constraint: 'PII constraint',
  data_readiness_notes: 'Data readiness notes',
  when_to_use: 'When to use',
  expected_behaviour: 'Expected behaviour',
  is_frozen: 'Frozen',
}

/** field name -> {value,label} options, for rendering an enum's label instead
 * of its raw code. Safe to key by bare field name across all four proposable
 * types since none of them share a field name with a conflicting enum. */
const FIELD_ENUM_OPTIONS: Record<string, readonly { value: string; label: string }[]> = {
  category: PAIN_POINT_CATEGORY_OPTIONS,
  ai_role: AI_ROLE_OPTIONS,
  status: OPPORTUNITY_STATUS_OPTIONS,
  dr_input_structured: DATA_READINESS_TRISTATE_OPTIONS,
  dr_programmatic_access: DATA_READINESS_TRISTATE_OPTIONS,
  dr_labelled_history: DATA_READINESS_TRISTATE_OPTIONS,
  dr_pii_constraint: PII_CONSTRAINT_OPTIONS,
  polarity: POLARITY_OPTIONS,
}

export function fieldLabel(key: string): string {
  if (FIELD_LABELS[key]) return FIELD_LABELS[key]
  return key
    .split('_')
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(' ')
}

export function formatFieldValue(key: string, value: unknown): string {
  if (value === null || value === undefined || value === '') return '—'
  const options = FIELD_ENUM_OPTIONS[key]
  if (options && typeof value === 'string') {
    return options.find((opt) => opt.value === value)?.label ?? value
  }
  if (typeof value === 'boolean') return value ? 'Yes' : 'No'
  if (Array.isArray(value)) {
    return value.length ? value.map((v) => String(v)).join(', ') : '—'
  }
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}
