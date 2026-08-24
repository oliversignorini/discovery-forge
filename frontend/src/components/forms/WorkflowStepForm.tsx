import { useState, type FormEvent } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { QueryError } from '@/components/QueryState'
import { Textarea } from '@/components/ui/textarea'
import { Field, OptionalSelect, ScaleSelect } from '@/components/forms/form-fields'
import type { WorkflowStep, WorkflowStepWrite } from '@/api/authoring'
import { fieldErrorsFrom, formErrorFrom } from '@/api/authoring'
import { useCreateWorkflowStep, useSystems, useUpdateWorkflowStep } from '@/hooks/use-authoring-mutations'

export function WorkflowStepForm({
  workflowId,
  nextSequence,
  initial,
  onSuccess,
}: {
  workflowId: number
  /** Default sequence for a new step — ignored when editing. */
  nextSequence: number
  initial?: WorkflowStep
  onSuccess: (step: WorkflowStep) => void
}) {
  const systems = useSystems()
  const createStep = useCreateWorkflowStep(workflowId)
  const updateStep = useUpdateWorkflowStep(workflowId)

  const [sequence, setSequence] = useState(initial?.sequence ?? nextSequence)
  const [actor, setActor] = useState(initial?.actor ?? '')
  const [action, setAction] = useState(initial?.action ?? '')
  const [system, setSystem] = useState<number | null>(initial?.system ?? null)
  const [inputData, setInputData] = useState(initial?.input_data ?? '')
  const [outputData, setOutputData] = useState(initial?.output_data ?? '')
  const [manualEffortMinutes, setManualEffortMinutes] = useState(
    initial?.manual_effort_minutes != null ? String(initial.manual_effort_minutes) : ''
  )
  const [painLevel, setPainLevel] = useState<number | null>(initial?.pain_level ?? null)
  const [riskLevel, setRiskLevel] = useState<number | null>(initial?.risk_level ?? null)
  const [notes, setNotes] = useState(initial?.notes ?? '')

  const mutation = initial ? updateStep : createStep
  const fieldErrors = fieldErrorsFrom(mutation.error)
  const formError = formErrorFrom(mutation.error)

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    const body: WorkflowStepWrite = {
      workflow: workflowId,
      sequence,
      actor,
      action,
      system,
      input_data: inputData,
      output_data: outputData,
      manual_effort_minutes: manualEffortMinutes === '' ? null : Number(manualEffortMinutes),
      pain_level: painLevel as WorkflowStepWrite['pain_level'],
      risk_level: riskLevel as WorkflowStepWrite['risk_level'],
      notes,
    }
    if (initial) {
      updateStep.mutate({ id: initial.id, body }, { onSuccess })
    } else {
      createStep.mutate(body, { onSuccess })
    }
  }

  return (
    <form className="flex flex-col gap-4" onSubmit={handleSubmit}>
      {formError && <QueryError message={formError} />}

      <div className="grid grid-cols-2 gap-4">
        <Field label="Sequence" htmlFor="step-sequence" error={fieldErrors.sequence} required>
          <Input
            id="step-sequence"
            type="number"
            min={1}
            value={sequence}
            onChange={(e) => setSequence(Number(e.target.value))}
            required
          />
        </Field>
        <Field label="Actor" htmlFor="step-actor" error={fieldErrors.actor} required>
          <Input
            id="step-actor"
            placeholder="e.g. Customer service officer"
            value={actor}
            onChange={(e) => setActor(e.target.value)}
            required
          />
        </Field>
      </div>

      <Field label="Action" htmlFor="step-action" error={fieldErrors.action} required>
        <Textarea id="step-action" value={action} onChange={(e) => setAction(e.target.value)} required />
      </Field>

      <Field label="System" error={fieldErrors.system}>
        <OptionalSelect
          value={system}
          onChange={setSystem}
          placeholder={systems.isLoading ? 'Loading…' : 'No system'}
          options={(systems.data ?? []).map((s) => ({ value: s.id, label: s.name }))}
        />
      </Field>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field label="Input data" htmlFor="step-input" error={fieldErrors.input_data}>
          <Textarea id="step-input" value={inputData} onChange={(e) => setInputData(e.target.value)} />
        </Field>
        <Field label="Output data" htmlFor="step-output" error={fieldErrors.output_data}>
          <Textarea id="step-output" value={outputData} onChange={(e) => setOutputData(e.target.value)} />
        </Field>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <Field
          label="Manual effort (min)"
          htmlFor="step-effort"
          error={fieldErrors.manual_effort_minutes}
        >
          <Input
            id="step-effort"
            type="number"
            min={0}
            value={manualEffortMinutes}
            onChange={(e) => setManualEffortMinutes(e.target.value)}
          />
        </Field>
        <Field label="Pain level" error={fieldErrors.pain_level}>
          <ScaleSelect value={painLevel} onChange={setPainLevel} />
        </Field>
        <Field label="Risk level" error={fieldErrors.risk_level}>
          <ScaleSelect value={riskLevel} onChange={setRiskLevel} />
        </Field>
      </div>

      <Field label="Notes" htmlFor="step-notes" error={fieldErrors.notes}>
        <Textarea id="step-notes" value={notes} onChange={(e) => setNotes(e.target.value)} />
      </Field>

      <Button type="submit" disabled={mutation.isPending} className="self-start">
        {mutation.isPending ? 'Saving…' : initial ? 'Save changes' : 'Add step'}
      </Button>
    </form>
  )
}
