import { Link } from 'react-router-dom'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardAction, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { QueryBoundary } from '@/components/QueryState'
import { useWorkflows } from '@/hooks/use-domain-queries'

export function WorkflowList() {
  const workflows = useWorkflows()

  return (
    <Card>
      <CardHeader>
        <CardTitle>Workflows</CardTitle>
        <CardAction>
          <Button size="sm" nativeButton={false} render={<Link to="/workflows/new" />}>
            New workflow
          </Button>
        </CardAction>
      </CardHeader>
      <CardContent>
        <QueryBoundary isLoading={workflows.isLoading} isError={workflows.isError} error={workflows.error}>
          {workflows.data?.results.length ? (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Name</TableHead>
                  <TableHead>Business unit</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Volume / mo</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {workflows.data.results.map((wf) => (
                  <TableRow key={wf.id}>
                    <TableCell>
                      <Link to={`/workflows/${wf.id}`} className="font-medium hover:underline">
                        {wf.name}
                      </Link>
                    </TableCell>
                    <TableCell>{wf.business_unit_name ?? wf.business_unit}</TableCell>
                    <TableCell>
                      <Badge variant="secondary">{wf.status}</Badge>
                    </TableCell>
                    <TableCell>{wf.volume_per_month ?? '—'}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          ) : (
            <p className="text-sm text-muted-foreground">No workflows yet.</p>
          )}
        </QueryBoundary>
      </CardContent>
    </Card>
  )
}
