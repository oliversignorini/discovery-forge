import { useState, type FormEvent } from 'react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { QueryError } from '@/components/QueryState'
import { Textarea } from '@/components/ui/textarea'
import { ChoiceSelect, Field } from '@/components/forms/form-fields'
import type { AutomationOpportunity, AutomationOpportunityWrite } from '@/api/authoring'
import { fieldErrorsFrom, formErrorFrom } from '@/api/authoring'
import { useCreateOpportunity, useUpdateOpportunity } from '@/hooks/use-authoring-mutations'
import { usePainPoints, useWorkflows } from '@/hooks/use-domain-queries'
import {
  AI_ROLE_OPTIONS,
  DATA_READINESS_TRISTATE_OPTIONS,
  OPPORTUNITY_STATUS_OPTIONS,
  PII_CONSTRAINT_OPTIONS,
} from '@/lib/enums'

type AiRole = AutomationOpportunityWrite['ai_role']
type Status = NonNullable<AutomationOpportunityWrite['status']>
type Tristate = NonNullable<AutomationOpportunityWrite['dr_input_structured']>
type Pii = NonNullable<AutomationOpportunityWrite['dr_pii_constraint']>

export function OpportunityForm({
  initial,
  defaultWorkflowId,
  onSuccess,
}: {
  initial?: AutomationOpportunity
  defaultWorkflowId?: number
  onSuccess: (opportunity: AutomationOpportunity) => void
}) {
  const workflows = useWorkflows()
  const createOpportunity = useCreateOpportunity()
  const updateOpportunity = useUpdateOpportunity(initial?.id ?? -1)

  const [workflowId, setWorkflowId] = useState<number | null>(
    initial?.workflow ?? defaultWorkflowId ?? null
  )
  const [painPointIds, setPainPointIds] = useState<number[]>(initial?.pain_points ?? [])
  const [title, setTitle] = useState(initial?.title ?? '')
  const [proposedSolution, setProposedSolution] = useState(initial?.proposed_solution ?? '')
  const [aiRole, setAiRole] = useState<AiRole>((initial?.ai_role as AiRole) ?? 'summarise')
  const [humanInLoop, setHumanInLoop] = useState(initial?.human_in_loop_required ?? true)
  const [suggestedNextExperiment, setSuggestedNextExperiment] = useState(
    initial?.suggested_next_experiment ?? ''
  )
  const [status, setStatus] = useState<Status>((initial?.status as Status) ?? 'identified')
  const [drInputStructured, setDrInputStructured] = useState<Tristate>(
    (initial?.dr_input_structured as Tristate) ?? 'unknown'
  )
  const [drProgrammaticAccess, setDrProgrammaticAccess] = useState<Tristate>(
    (initial?.dr_programmatic_access as Tristate) ?? 'unknown'
  )
  const [drLabelledHistory, setDrLabelledHistory] = useState<Tristate>(
    (initial?.dr_labelled_history as Tristate) ?? 'unknown'
  )
  const [drPiiConstraint, setDrPiiConstraint] = useState<Pii>(
    (initial?.dr_pii_constraint as Pii) ?? 'unknown'
  )
  const [dataReadinessNotes, setDataReadinessNotes] = useState(initial?.data_readiness_notes ?? '')

  const painPoints = usePainPoints(workflowId ?? Number.NaN)

  const mutation = initial ? updateOpportunity : createOpportunity
  const fieldErrors = fieldErrorsFrom(mutation.error)
  const formError = formErrorFrom(mutation.error)

  function togglePainPoint(id: number, checked: boolean) {
    setPainPointIds((prev) => (checked ? [...prev, id] : prev.filter((x) => x !== id)))
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    const body: AutomationOpportunityWrite = {
      workflow: workflowId as number,
      pain_points: painPointIds,
      title,
      proposed_solution: proposedSolution,
      ai_role: aiRole,
      human_in_loop_required: humanInLoop,
      suggested_next_experiment: suggestedNextExperiment,
      status,
      dr_input_structured: drInputStructured,
      dr_programmatic_access: drProgrammaticAccess,
      dr_labelled_history: drLabelledHistory,
      dr_pii_constraint: drPiiConstraint,
      data_readiness_notes: dataReadinessNotes,
    }
    mutation.mutate(body, { onSuccess })
  }

  return (
    <form className="flex flex-col gap-6" onSubmit={handleSubmit}>
      {formError && <QueryError message={formError} />}

      <Card>
        <CardHeader>
          <CardTitle>Opportunity</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <Field label="Workflow" error={fieldErrors.workflow} required>
            <ChoiceSelect
              value={workflowId === null ? '' : String(workflowId)}
              onChange={(v) => {
                setWorkflowId(v === '' ? null : Number(v))
                setPainPointIds([])
              }}
              placeholder={workflows.isLoading ? 'Loading…' : 'Select a workflow'}
              options={(workflows.data?.results ?? []).map((wf) => ({
                value: String(wf.id),
                label: wf.name,
              }))}
            />
          </Field>

          <Field label="Title" htmlFor="opp-title" error={fieldErrors.title} required>
            <Input id="opp-title" value={title} onChange={(e) => setTitle(e.target.value)} required />
          </Field>

          <Field
            label="Proposed solution"
            htmlFor="opp-solution"
            error={fieldErrors.proposed_solution}
          >
            <Textarea
              id="opp-solution"
              value={proposedSolution}
              onChange={(e) => setProposedSolution(e.target.value)}
            />
          </Field>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Field label="AI role" error={fieldErrors.ai_role} required>
              <ChoiceSelect<AiRole> value={aiRole} onChange={setAiRole} options={AI_ROLE_OPTIONS} />
            </Field>
            <Field label="Status" error={fieldErrors.status}>
              <ChoiceSelect<Status> value={status} onChange={setStatus} options={OPPORTUNITY_STATUS_OPTIONS} />
            </Field>
          </div>

          <div className="flex items-center gap-2">
            <Checkbox
              id="opp-human-in-loop"
              checked={humanInLoop}
              onCheckedChange={(checked) => setHumanInLoop(checked === true)}
            />
            <Label htmlFor="opp-human-in-loop">Human in the loop required</Label>
          </div>

          <Field
            label="Suggested next experiment"
            htmlFor="opp-next-experiment"
            error={fieldErrors.suggested_next_experiment}
          >
            <Textarea
              id="opp-next-experiment"
              value={suggestedNextExperiment}
              onChange={(e) => setSuggestedNextExperiment(e.target.value)}
            />
          </Field>

          <Field label="Pain points" error={fieldErrors.pain_points}>
            {!workflowId ? (
              <p className="text-sm text-muted-foreground">Select a workflow first.</p>
            ) : painPoints.isLoading ? (
              <p className="text-sm text-muted-foreground">Loading…</p>
            ) : painPoints.data?.results.length ? (
              <div className="flex max-h-48 flex-col gap-2 overflow-y-auto rounded-md border p-3">
                {painPoints.data.results.map((pp) => (
                  <label key={pp.id} className="flex items-start gap-2 text-sm">
                    <Checkbox
                      checked={painPointIds.includes(pp.id)}
                      onCheckedChange={(checked) => togglePainPoint(pp.id, checked === true)}
                    />
                    <span>{pp.description}</span>
                  </label>
                ))}
              </div>
            ) : (
              <p className="text-sm text-muted-foreground">No pain points recorded on this workflow yet.</p>
            )}
          </Field>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Data readiness</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Field label="Input is structured" error={fieldErrors.dr_input_structured}>
              <ChoiceSelect<Tristate>
                value={drInputStructured}
                onChange={setDrInputStructured}
                options={DATA_READINESS_TRISTATE_OPTIONS}
              />
            </Field>
            <Field label="Programmatic access" error={fieldErrors.dr_programmatic_access}>
              <ChoiceSelect<Tristate>
                value={drProgrammaticAccess}
                onChange={setDrProgrammaticAccess}
                options={DATA_READINESS_TRISTATE_OPTIONS}
              />
            </Field>
            <Field label="Labelled history" error={fieldErrors.dr_labelled_history}>
              <ChoiceSelect<Tristate>
                value={drLabelledHistory}
                onChange={setDrLabelledHistory}
                options={DATA_READINESS_TRISTATE_OPTIONS}
              />
            </Field>
            <Field label="PII constraint" error={fieldErrors.dr_pii_constraint}>
              <ChoiceSelect<Pii>
                value={drPiiConstraint}
                onChange={setDrPiiConstraint}
                options={PII_CONSTRAINT_OPTIONS}
              />
            </Field>
          </div>
          <Field
            label="Data readiness notes"
            htmlFor="opp-dr-notes"
            error={fieldErrors.data_readiness_notes}
          >
            <Textarea
              id="opp-dr-notes"
              value={dataReadinessNotes}
              onChange={(e) => setDataReadinessNotes(e.target.value)}
            />
          </Field>
        </CardContent>
      </Card>

      <Button type="submit" disabled={mutation.isPending} className="self-start">
        {mutation.isPending ? 'Saving…' : initial ? 'Save changes' : 'Create opportunity'}
      </Button>
    </form>
  )
}
