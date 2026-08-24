import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { ChoiceSelect, Field, ScaleSelect } from '@/components/forms/form-fields'
import {
  AI_ROLE_OPTIONS,
  DATA_READINESS_TRISTATE_OPTIONS,
  OPPORTUNITY_STATUS_OPTIONS,
  PAIN_POINT_CATEGORY_OPTIONS,
  PII_CONSTRAINT_OPTIONS,
  POLARITY_OPTIONS,
} from '@/lib/enums'
import { fieldLabel } from '@/lib/proposal-format'

const ENUM_FIELDS: Record<string, readonly { value: string; label: string }[]> = {
  category: PAIN_POINT_CATEGORY_OPTIONS,
  ai_role: AI_ROLE_OPTIONS,
  status: OPPORTUNITY_STATUS_OPTIONS,
  dr_input_structured: DATA_READINESS_TRISTATE_OPTIONS,
  dr_programmatic_access: DATA_READINESS_TRISTATE_OPTIONS,
  dr_labelled_history: DATA_READINESS_TRISTATE_OPTIONS,
  dr_pii_constraint: PII_CONSTRAINT_OPTIONS,
  polarity: POLARITY_OPTIONS,
}

const SCALE_FIELDS = new Set(['frequency', 'impact', 'confidence'])
const BOOLEAN_FIELDS = new Set(['human_in_loop_required'])
const NUMBER_LIST_FIELDS = new Set(['pain_points'])
const NUMBER_FIELDS = new Set(['workflow', 'step', 'prototype'])
const READONLY_FIELDS = new Set(['is_frozen', 'is_seeded'])
const LONG_TEXT_FIELDS = new Set([
  'description',
  'evidence',
  'proposed_solution',
  'suggested_next_experiment',
  'data_readiness_notes',
  'when_to_use',
  'risks',
  'expected_behaviour',
])

function FieldEditor({
  fieldKey,
  value,
  onChange,
}: {
  fieldKey: string
  value: unknown
  onChange: (value: unknown) => void
}) {
  if (READONLY_FIELDS.has(fieldKey)) {
    return <p className="text-sm text-muted-foreground">{String(value)} (read-only)</p>
  }

  const enumOptions = ENUM_FIELDS[fieldKey]
  if (enumOptions) {
    return (
      <ChoiceSelect
        value={String(value ?? '')}
        onChange={(v) => onChange(v)}
        options={enumOptions}
      />
    )
  }

  if (SCALE_FIELDS.has(fieldKey)) {
    return (
      <ScaleSelect
        value={typeof value === 'number' ? value : null}
        onChange={onChange}
      />
    )
  }

  if (BOOLEAN_FIELDS.has(fieldKey)) {
    return (
      <div className="flex items-center gap-2">
        <Checkbox
          id={`payload-${fieldKey}`}
          checked={value === true}
          onCheckedChange={(checked) => onChange(checked === true)}
        />
        <Label htmlFor={`payload-${fieldKey}`}>Yes</Label>
      </div>
    )
  }

  if (NUMBER_LIST_FIELDS.has(fieldKey)) {
    const text = Array.isArray(value) ? value.join(', ') : ''
    return (
      <Input
        value={text}
        placeholder="Comma-separated ids"
        onChange={(e) => {
          const ids = e.target.value
            .split(',')
            .map((s) => Number(s.trim()))
            .filter((n) => Number.isFinite(n))
          onChange(ids)
        }}
      />
    )
  }

  if (NUMBER_FIELDS.has(fieldKey)) {
    return (
      <Input
        type="number"
        value={typeof value === 'number' ? value : ''}
        onChange={(e) => onChange(e.target.value === '' ? null : Number(e.target.value))}
      />
    )
  }

  if (LONG_TEXT_FIELDS.has(fieldKey)) {
    return (
      <Textarea
        value={typeof value === 'string' ? value : ''}
        onChange={(e) => onChange(e.target.value)}
      />
    )
  }

  if (value !== null && typeof value === 'object') {
    return (
      <Textarea
        className="font-mono text-xs"
        defaultValue={JSON.stringify(value, null, 2)}
        onBlur={(e) => {
          try {
            onChange(JSON.parse(e.target.value))
          } catch {
            // Leave the last valid value in place rather than corrupt the payload.
          }
        }}
      />
    )
  }

  return (
    <Input
      value={typeof value === 'string' || typeof value === 'number' ? String(value) : ''}
      onChange={(e) => onChange(e.target.value)}
    />
  )
}

/**
 * Generic field-by-field editor over a proposal's payload — "Edit opens the
 * payload in a form before accepting" (TASK.md). One dispatcher over field
 * *names* rather than four bespoke forms: the payload is already
 * serializer-shaped (design §6), and the four proposable types don't share
 * field names with conflicting meanings, so a name-keyed editor covers all of
 * them. Unrecognised fields fall back to a plain text/JSON input rather than
 * being silently dropped.
 */
export function ProposalPayloadEditor({
  payload,
  onChange,
}: {
  payload: Record<string, unknown>
  onChange: (next: Record<string, unknown>) => void
}) {
  const keys = Object.keys(payload)
  if (!keys.length) {
    return <p className="text-sm text-muted-foreground">This proposal has no payload fields to edit.</p>
  }

  return (
    <div className="flex flex-col gap-4">
      {keys.map((key) => (
        <Field key={key} label={fieldLabel(key)}>
          <FieldEditor
            fieldKey={key}
            value={payload[key]}
            onChange={(value) => onChange({ ...payload, [key]: value })}
          />
        </Field>
      ))}
    </div>
  )
}
