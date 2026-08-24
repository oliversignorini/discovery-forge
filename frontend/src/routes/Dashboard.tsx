import { Link } from 'react-router-dom'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { QueryBoundary } from '@/components/QueryState'
import { useOpportunities, useWorkflows } from '@/hooks/use-domain-queries'

export function Dashboard() {
  const workflows = useWorkflows()
  const opportunities = useOpportunities({})

  return (
    <div className="flex flex-col gap-6">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle className="text-sm font-medium text-muted-foreground">Workflows mapped</CardTitle>
          </CardHeader>
          <CardContent className="text-3xl font-semibold">
            <QueryBoundary isLoading={workflows.isLoading} isError={workflows.isError} error={workflows.error}>
              {workflows.data?.results.length ?? 0}
            </QueryBoundary>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle className="text-sm font-medium text-muted-foreground">Opportunities identified</CardTitle>
          </CardHeader>
          <CardContent className="text-3xl font-semibold">
            <QueryBoundary
              isLoading={opportunities.isLoading}
              isError={opportunities.isError}
              error={opportunities.error}
            >
              {opportunities.data?.results.length ?? 0}
            </QueryBoundary>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle className="text-sm font-medium text-muted-foreground">Recommended to build</CardTitle>
          </CardHeader>
          <CardContent className="text-3xl font-semibold">
            <QueryBoundary
              isLoading={opportunities.isLoading}
              isError={opportunities.isError}
              error={opportunities.error}
            >
              {opportunities.data?.results.filter(
                (o) => o.latest_score?.primary_recommendation === 'build_prototype',
              ).length ?? 0}
            </QueryBoundary>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Workflows</CardTitle>
        </CardHeader>
        <CardContent>
          <QueryBoundary isLoading={workflows.isLoading} isError={workflows.isError} error={workflows.error}>
            {workflows.data?.results.length ? (
              <ul className="flex flex-col divide-y">
                {workflows.data.results.map((wf) => (
                  <li key={wf.id} className="flex items-center justify-between py-3">
                    <Link to={`/workflows/${wf.id}`} className="font-medium hover:underline">
                      {wf.name}
                    </Link>
                    <Badge variant="secondary">{wf.status_display ?? wf.status}</Badge>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted-foreground">No workflows yet.</p>
            )}
          </QueryBoundary>
        </CardContent>
      </Card>
    </div>
  )
}
