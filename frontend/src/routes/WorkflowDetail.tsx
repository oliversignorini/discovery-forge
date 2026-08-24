import { Link, useParams } from 'react-router-dom'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { QueryBoundary } from '@/components/QueryState'
import {
  useOpportunities,
  usePainPoints,
  useWorkflow,
  useWorkflowSteps,
} from '@/hooks/use-domain-queries'

export function WorkflowDetail() {
  const params = useParams<{ id: string }>()
  const workflowId = Number(params.id)

  const workflow = useWorkflow(workflowId)
  const steps = useWorkflowSteps(workflowId)
  const painPoints = usePainPoints(workflowId)
  const opportunities = useOpportunities({ workflow: workflowId })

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
              <Badge variant="secondary">{workflow.data.status}</Badge>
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
                <p className="font-medium">{workflow.data.systems.map((s) => s.name).join(', ') || '—'}</p>
              </div>
            </CardContent>
          </Card>
        )}
      </QueryBoundary>

      <Card>
        <CardHeader>
          <CardTitle>Steps</CardTitle>
        </CardHeader>
        <CardContent>
          <QueryBoundary isLoading={steps.isLoading} isError={steps.isError} error={steps.error}>
            {steps.data?.results.length ? (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>#</TableHead>
                    <TableHead>Actor</TableHead>
                    <TableHead>Action</TableHead>
                    <TableHead>Pain level</TableHead>
                    <TableHead>Risk level</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {steps.data.results
                    .slice()
                    .sort((a, b) => a.sequence - b.sequence)
                    .map((step) => (
                      <TableRow key={step.id}>
                        <TableCell>{step.sequence}</TableCell>
                        <TableCell>{step.actor}</TableCell>
                        <TableCell>{step.action}</TableCell>
                        <TableCell>{step.pain_level ?? '—'}</TableCell>
                        <TableCell>{step.risk_level ?? '—'}</TableCell>
                      </TableRow>
                    ))}
                </TableBody>
              </Table>
            ) : (
              <p className="text-sm text-muted-foreground">No steps recorded.</p>
            )}
          </QueryBoundary>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Pain points</CardTitle>
        </CardHeader>
        <CardContent>
          <QueryBoundary isLoading={painPoints.isLoading} isError={painPoints.isError} error={painPoints.error}>
            {painPoints.data?.results.length ? (
              <ul className="flex flex-col divide-y">
                {painPoints.data.results.map((pp) => (
                  <li key={pp.id} className="flex items-start justify-between gap-4 py-3">
                    <div>
                      <p className="font-medium">{pp.description}</p>
                      {pp.evidence && <p className="text-sm text-muted-foreground">{pp.evidence}</p>}
                    </div>
                    <Badge variant="outline">{pp.category}</Badge>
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
        <CardHeader>
          <CardTitle>Opportunities</CardTitle>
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
                    <Badge variant="secondary">{opp.status}</Badge>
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
