import { useState, type FormEvent } from 'react'
import { Button } from '@/components/ui/button'
import { QueryError } from '@/components/QueryState'
import { Textarea } from '@/components/ui/textarea'
import { ChoiceSelect, Field, OptionalSelect, ScaleSelect } from '@/components/forms/form-fields'
import type { PainPoint, PainPointWrite } from '@/api/authoring'
import { fieldErrorsFrom, formErrorFrom } from '@/api/authoring'
import { useCreatePainPoint, useUpdatePainPoint } from '@/hooks/use-authoring-mutations'
import { PAIN_POINT_CATEGORY_OPTIONS } from '@/lib/enums'

type Category = PainPointWrite['category']

export function PainPointForm({
  workflowId,
  steps,
  initial,
  onSuccess,
}: {
  workflowId: number
  /** Steps of this same workflow — the only valid choices for `step` (design: cross-workflow rule). */
  steps: { id: number; sequence: number; action: string }[]
  initial?: PainPoint
  onSuccess: (painPoint: PainPoint) => void
}) {
  const createPainPoint = useCreatePainPoint(workflowId)
  const updatePainPoint = useUpdatePainPoint(workflowId)

  const [step, setStep] = useState<number | null>(initial?.step ?? null)
  const [category, setCategory] = useState<Category>((initial?.category as Category) ?? 'rework')
  const [description, setDescription] = useState(initial?.description ?? '')
  const [frequency, setFrequency] = useState<number | null>(initial?.frequency ?? null)
  const [impact, setImpact] = useState<number | null>(initial?.impact ?? null)
  const [confidence, setConfidence] = useState<number | null>(initial?.confidence ?? null)
  const [evidence, setEvidence] = useState(initial?.evidence ?? '')

  const mutation = initial ? updatePainPoint : createPainPoint
  const fieldErrors = fieldErrorsFrom(mutation.error)
  const formError = formErrorFrom(mutation.error)

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    const body: PainPointWrite = {
      workflow: workflowId,
      step,
      category,
      description,
      frequency: frequency as PainPointWrite['frequency'],
      impact: impact as PainPointWrite['impact'],
      confidence: confidence as PainPointWrite['confidence'],
      evidence,
    }
    if (initial) {
      updatePainPoint.mutate({ id: initial.id, body }, { onSuccess })
    } else {
      createPainPoint.mutate(body, { onSuccess })
    }
  }

  return (
    <form className="flex flex-col gap-4" onSubmit={handleSubmit}>
      {formError && <QueryError message={formError} />}

      <Field label="Category" error={fieldErrors.category} required>
        <ChoiceSelect<Category> value={category} onChange={setCategory} options={PAIN_POINT_CATEGORY_OPTIONS} />
      </Field>

      <Field label="Step (optional)" error={fieldErrors.step}>
        <OptionalSelect
          value={step}
          onChange={setStep}
          placeholder="Workflow-level (no specific step)"
          options={steps
            .slice()
            .sort((a, b) => a.sequence - b.sequence)
            .map((s) => ({ value: s.id, label: `#${s.sequence} — ${s.action.slice(0, 60)}` }))}
        />
      </Field>

      <Field label="Description" htmlFor="pp-description" error={fieldErrors.description} required>
        <Textarea
          id="pp-description"
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          required
        />
      </Field>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <Field label="Frequency" error={fieldErrors.frequency}>
          <ScaleSelect value={frequency} onChange={setFrequency} />
        </Field>
        <Field label="Impact" error={fieldErrors.impact}>
          <ScaleSelect value={impact} onChange={setImpact} />
        </Field>
        <Field label="Confidence" error={fieldErrors.confidence}>
          <ScaleSelect value={confidence} onChange={setConfidence} />
        </Field>
      </div>

      <Field label="Evidence" htmlFor="pp-evidence" error={fieldErrors.evidence}>
        <Textarea id="pp-evidence" value={evidence} onChange={(e) => setEvidence(e.target.value)} />
      </Field>

      <Button type="submit" disabled={mutation.isPending} className="self-start">
        {mutation.isPending ? 'Saving…' : initial ? 'Save changes' : 'Add pain point'}
      </Button>
    </form>
  )
}
