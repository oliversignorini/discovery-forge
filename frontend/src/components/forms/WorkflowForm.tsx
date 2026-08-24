import { useState, type FormEvent } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { QueryError } from '@/components/QueryState'
import { Textarea } from '@/components/ui/textarea'
import { ChoiceSelect, Field } from '@/components/forms/form-fields'
import type { Workflow, WorkflowWrite } from '@/api/authoring'
import { fieldErrorsFrom, formErrorFrom } from '@/api/authoring'
import { useCreateWorkflow, useUpdateWorkflow } from '@/hooks/use-authoring-mutations'
import { useBusinessUnits } from '@/hooks/use-domain-queries'
import { WORKFLOW_STATUS_OPTIONS } from '@/lib/enums'

type WorkflowStatus = WorkflowWrite['status'] & string

function toWrite(state: {
  name: string
  business_unit: number | null
  description: string
  current_state_summary: string
  desired_outcome: string
  volume_per_month: string
  frequency: string
  criticality: string
  status: WorkflowStatus
}): WorkflowWrite {
  return {
    name: state.name,
    business_unit: state.business_unit as number,
    description: state.description,
    current_state_summary: state.current_state_summary,
    desired_outcome: state.desired_outcome,
    volume_per_month: state.volume_per_month === '' ? null : Number(state.volume_per_month),
    frequency: state.frequency,
    criticality: state.criticality,
    status: state.status,
  }
}

export function WorkflowForm({
  initial,
  onSuccess,
}: {
  initial?: Workflow
  onSuccess: (workflow: Workflow) => void
}) {
  const businessUnits = useBusinessUnits()
  const createWorkflow = useCreateWorkflow()
  // Always called (rules of hooks) — the mutation is only invoked when `initial` is set.
  const updateWorkflow = useUpdateWorkflow(initial?.id ?? -1)

  const [name, setName] = useState(initial?.name ?? '')
  const [businessUnit, setBusinessUnit] = useState<number | null>(initial?.business_unit ?? null)
  const [description, setDescription] = useState(initial?.description ?? '')
  const [currentStateSummary, setCurrentStateSummary] = useState(
    initial?.current_state_summary ?? ''
  )
  const [desiredOutcome, setDesiredOutcome] = useState(initial?.desired_outcome ?? '')
  const [volumePerMonth, setVolumePerMonth] = useState(
    initial?.volume_per_month != null ? String(initial.volume_per_month) : ''
  )
  const [frequency, setFrequency] = useState(initial?.frequency ?? '')
  const [criticality, setCriticality] = useState(initial?.criticality ?? '')
  const [status, setStatus] = useState<WorkflowStatus>((initial?.status as WorkflowStatus) ?? 'discovery')

  const mutation = initial ? updateWorkflow : createWorkflow
  const fieldErrors = fieldErrorsFrom(mutation.error)
  const formError = formErrorFrom(mutation.error)

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    const body = toWrite({
      name,
      business_unit: businessUnit,
      description,
      current_state_summary: currentStateSummary,
      desired_outcome: desiredOutcome,
      volume_per_month: volumePerMonth,
      frequency,
      criticality,
      status,
    })
    mutation.mutate(body, { onSuccess })
  }

  return (
    <form className="flex flex-col gap-4" onSubmit={handleSubmit}>
      {formError && <QueryError message={formError} />}

      <Field label="Name" htmlFor="wf-name" error={fieldErrors.name} required>
        <Input id="wf-name" value={name} onChange={(e) => setName(e.target.value)} required />
      </Field>

      <Field label="Business unit" error={fieldErrors.business_unit} required>
        <ChoiceSelect
          value={businessUnit === null ? '' : String(businessUnit)}
          onChange={(v) => setBusinessUnit(v === '' ? null : Number(v))}
          placeholder={businessUnits.isLoading ? 'Loading…' : 'Select a business unit'}
          options={(businessUnits.data?.results ?? []).map((bu) => ({
            value: String(bu.id),
            label: bu.name,
          }))}
        />
      </Field>

      <Field label="Description" htmlFor="wf-description" error={fieldErrors.description}>
        <Textarea
          id="wf-description"
          value={description}
          onChange={(e) => setDescription(e.target.value)}
        />
      </Field>

      <Field
        label="Current state summary"
        htmlFor="wf-current-state"
        error={fieldErrors.current_state_summary}
      >
        <Textarea
          id="wf-current-state"
          value={currentStateSummary}
          onChange={(e) => setCurrentStateSummary(e.target.value)}
        />
      </Field>

      <Field label="Desired outcome" htmlFor="wf-desired-outcome" error={fieldErrors.desired_outcome}>
        <Textarea
          id="wf-desired-outcome"
          value={desiredOutcome}
          onChange={(e) => setDesiredOutcome(e.target.value)}
        />
      </Field>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <Field
          label="Volume / month"
          htmlFor="wf-volume"
          error={fieldErrors.volume_per_month}
        >
          <Input
            id="wf-volume"
            type="number"
            min={0}
            value={volumePerMonth}
            onChange={(e) => setVolumePerMonth(e.target.value)}
          />
        </Field>

        <Field label="Frequency" htmlFor="wf-frequency" error={fieldErrors.frequency}>
          <Input
            id="wf-frequency"
            placeholder="e.g. daily"
            value={frequency}
            onChange={(e) => setFrequency(e.target.value)}
          />
        </Field>

        <Field label="Criticality" htmlFor="wf-criticality" error={fieldErrors.criticality}>
          <Input
            id="wf-criticality"
            placeholder="e.g. high"
            value={criticality}
            onChange={(e) => setCriticality(e.target.value)}
          />
        </Field>
      </div>

      <Field label="Status" error={fieldErrors.status}>
        <ChoiceSelect<WorkflowStatus> value={status} onChange={setStatus} options={WORKFLOW_STATUS_OPTIONS} />
      </Field>

      <Button type="submit" disabled={mutation.isPending} className="self-start">
        {mutation.isPending ? 'Saving…' : initial ? 'Save changes' : 'Create workflow'}
      </Button>
    </form>
  )
}
