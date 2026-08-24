import { useState, type ReactElement, type ReactNode } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowDownIcon, ArrowUpIcon, PencilIcon } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { QueryBoundary } from '@/components/QueryState'
import { PainPointForm } from '@/components/forms/PainPointForm'
import { WorkflowStepForm } from '@/components/forms/WorkflowStepForm'
import type { PainPoint, WorkflowStep } from '@/api/authoring'
import { useOpportunities, useWorkflow } from '@/hooks/use-domain-queries'
import {
  usePainPointsForEdit,
  useReorderWorkflowSteps,
  useSystems,
  useWorkflowStepsForEdit,
} from '@/hooks/use-authoring-mutations'

function StepDialog({
  workflowId,
  nextSequence,
  step,
  trigger,
}: {
  workflowId: number
  nextSequence: number
  step?: WorkflowStep
  trigger: ReactNode
}) {
  const [open, setOpen] = useState(false)
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger render={trigger as ReactElement} />
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{step ? 'Edit step' : 'Add step'}</DialogTitle>
        </DialogHeader>
        <WorkflowStepForm
          workflowId={workflowId}
          nextSequence={nextSequence}
          initial={step}
          onSuccess={() => setOpen(false)}
        />
      </DialogContent>
    </Dialog>
  )
}

function PainPointDialog({
  workflowId,
  steps,
  painPoint,
  trigger,
}: {
  workflowId: number
  steps: { id: number; sequence: number; action: string }[]
  painPoint?: PainPoint
  trigger: ReactNode
}) {
  const [open, setOpen] = useState(false)
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger render={trigger as ReactElement} />
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{painPoint ? 'Edit pain point' : 'Add pain point'}</DialogTitle>
        </DialogHeader>
        <PainPointForm
          workflowId={workflowId}
          steps={steps}
          initial={painPoint}
          onSuccess={() => setOpen(false)}
        />
      </DialogContent>
    </Dialog>
  )
}

export function WorkflowDetail() {
  const params = useParams<{ id: string }>()
  const workflowId = Number(params.id)

  const workflow = useWorkflow(workflowId)
  const systems = useSystems()
  const steps = useWorkflowStepsForEdit(workflowId)
  const painPoints = usePainPointsForEdit(workflowId)
  const opportunities = useOpportunities({ workflow: workflowId })
  const reorderSteps = useReorderWorkflowSteps(workflowId)

  const sortedSteps = (steps.data ?? []).slice().sort((a, b) => a.sequence - b.sequence)
  const nextSequence = sortedSteps.length
    ? Math.max(...sortedSteps.map((s) => s.sequence)) + 1
    : 1

  function moveStep(index: number, direction: -1 | 1) {
    const target = index + direction
    if (target < 0 || target >= sortedSteps.length) return
    const ids = sortedSteps.map((s) => s.id)
    ;[ids[index], ids[target]] = [ids[target], ids[index]]
    reorderSteps.mutate(ids)
  }

  return (
    <div className="flex flex-col gap-6">
      <QueryBoundary isLoading={workflow.isLoading} isError={workflow.isError} error={workflow.error}>
        {workflow.data && (
          <Card>
            <CardHeader className="flex flex-row items-start justify-between gap-4">
              <div>
                <CardTitle className="text-xl">{workflow.data.name}</CardTitle>
                <p className="mt-1 text-sm text-muted-foreground">{workflow.data.description}</p>
              </div>
              <div className="flex items-center gap-2">
                <Badge variant="secondary">{workflow.data.status_display ?? workflow.data.status}</Badge>
                <Button
                  size="sm"
                  variant="outline"
                  nativeButton={false}
                  render={<Link to={`/workflows/${workflowId}/edit`} />}
                >
                  Edit
                </Button>
              </div>
            </CardHeader>
            <CardContent className="grid grid-cols-2 gap-4 text-sm sm:grid-cols-4">
              <div>
                <p className="text-muted-foreground">Volume / mo</p>
                <p className="font-medium">{workflow.data.volume_per_month ?? '—'}</p>
              </div>
              <div>
                <p className="text-muted-foreground">Frequency</p>
                <p className="font-medium">{workflow.data.frequency || '—'}</p>
              </div>
              <div>
                <p className="text-muted-foreground">Criticality</p>
                <p className="font-medium">{workflow.data.criticality || '—'}</p>
              </div>
              <div>
                <p className="text-muted-foreground">Systems</p>
                <p className="font-medium">
                  {workflow.data.systems
                    .map((id) => systems.data?.find((s) => s.id === id)?.name)
                    .filter(Boolean)
                    .join(', ') || '—'}
                </p>
              </div>
            </CardContent>
          </Card>
        )}
      </QueryBoundary>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between gap-4">
          <CardTitle>Steps</CardTitle>
          <StepDialog
            workflowId={workflowId}
            nextSequence={nextSequence}
            trigger={<Button size="sm">Add step</Button>}
          />
        </CardHeader>
        <CardContent>
          <QueryBoundary isLoading={steps.isLoading} isError={steps.isError} error={steps.error}>
            {sortedSteps.length ? (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>#</TableHead>
                    <TableHead>Actor</TableHead>
                    <TableHead>Action</TableHead>
                    <TableHead>Pain level</TableHead>
                    <TableHead>Risk level</TableHead>
                    <TableHead className="text-right">Actions</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {sortedSteps.map((step, index) => (
                    <TableRow key={step.id} id={`step-${step.id}`} className="scroll-mt-20">
                      <TableCell>{step.sequence}</TableCell>
                      <TableCell>{step.actor}</TableCell>
                      <TableCell>{step.action}</TableCell>
                      <TableCell>{step.pain_level ?? '—'}</TableCell>
                      <TableCell>{step.risk_level ?? '—'}</TableCell>
                      <TableCell>
                        <div className="flex items-center justify-end gap-1">
                          <Button
                            size="icon-sm"
                            variant="ghost"
                            disabled={index === 0 || reorderSteps.isPending}
                            onClick={() => moveStep(index, -1)}
                            aria-label="Move step up"
                          >
                            <ArrowUpIcon />
                          </Button>
                          <Button
                            size="icon-sm"
                            variant="ghost"
                            disabled={index === sortedSteps.length - 1 || reorderSteps.isPending}
                            onClick={() => moveStep(index, 1)}
                            aria-label="Move step down"
                          >
                            <ArrowDownIcon />
                          </Button>
                          <StepDialog
                            workflowId={workflowId}
                            nextSequence={nextSequence}
                            step={step}
                            trigger={
                              <Button size="icon-sm" variant="ghost" aria-label="Edit step">
                                <PencilIcon />
                              </Button>
                            }
                          />
                        </div>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            ) : (
              <p className="text-sm text-muted-foreground">No steps recorded.</p>
            )}
            {reorderSteps.isError && (
              <p className="mt-2 text-sm text-destructive">Could not reorder steps. Try again.</p>
            )}
          </QueryBoundary>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between gap-4">
          <CardTitle>Pain points</CardTitle>
          <PainPointDialog
            workflowId={workflowId}
            steps={sortedSteps}
            trigger={<Button size="sm">Add pain point</Button>}
          />
        </CardHeader>
        <CardContent>
          <QueryBoundary isLoading={painPoints.isLoading} isError={painPoints.isError} error={painPoints.error}>
            {painPoints.data?.length ? (
              <ul className="flex flex-col divide-y">
                {painPoints.data.map((pp) => (
                  <li key={pp.id} id={`pain-point-${pp.id}`} className="flex items-start justify-between gap-4 py-3 scroll-mt-20">
                    <div>
                      <p className="font-medium">{pp.description}</p>
                      {pp.evidence && <p className="text-sm text-muted-foreground">{pp.evidence}</p>}
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge variant="outline">{pp.category_display ?? pp.category}</Badge>
                      <PainPointDialog
                        workflowId={workflowId}
                        steps={sortedSteps}
                        painPoint={pp}
                        trigger={
                          <Button size="icon-sm" variant="ghost" aria-label="Edit pain point">
                            <PencilIcon />
                          </Button>
                        }
                      />
                    </div>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted-foreground">No pain points recorded.</p>
            )}
          </QueryBoundary>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between gap-4">
          <CardTitle>Opportunities</CardTitle>
          <Button
            size="sm"
            nativeButton={false}
            render={<Link to={`/opportunities/new?workflow=${workflowId}`} />}
          >
            New opportunity
          </Button>
        </CardHeader>
        <CardContent>
          <QueryBoundary
            isLoading={opportunities.isLoading}
            isError={opportunities.isError}
            error={opportunities.error}
          >
            {opportunities.data?.results.length ? (
              <ul className="flex flex-col divide-y">
                {opportunities.data.results.map((opp) => (
                  <li key={opp.id} className="flex items-center justify-between py-3">
                    <Link to={`/opportunities/${opp.id}`} className="font-medium hover:underline">
                      {opp.title}
                    </Link>
                    <Badge variant="secondary">{opp.status_display ?? opp.status}</Badge>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted-foreground">No opportunities identified yet.</p>
            )}
          </QueryBoundary>
        </CardContent>
      </Card>
    </div>
  )
}
