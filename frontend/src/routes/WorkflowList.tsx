import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardAction, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { QueryBoundary } from '@/components/QueryState'
import { WORKFLOW_STATUS_OPTIONS } from '@/lib/enums'
import { useBusinessUnits, useWorkflows } from '@/hooks/use-domain-queries'

const ANY = '__any__'

export function WorkflowList() {
  const [businessUnit, setBusinessUnit] = useState<number | undefined>(undefined)
  const [status, setStatus] = useState<string | undefined>(undefined)
  const businessUnits = useBusinessUnits()
  const workflows = useWorkflows({ business_unit: businessUnit, status })

  return (
    <div className="flex flex-col gap-6">
      <Card>
        <CardHeader>
          <CardTitle>Filters</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-3">
          <Select
            value={businessUnit !== undefined ? String(businessUnit) : ANY}
            onValueChange={(v) => setBusinessUnit(v === ANY ? undefined : Number(v))}
          >
            <SelectTrigger className="w-48">
              <SelectValue placeholder="Business unit">
                {(v: string) =>
                  v === ANY
                    ? 'All business units'
                    : (businessUnits.data?.results.find((bu) => String(bu.id) === v)?.name ?? v)
                }
              </SelectValue>
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={ANY}>All business units</SelectItem>
              {businessUnits.data?.results.map((bu) => (
                <SelectItem key={bu.id} value={String(bu.id)}>
                  {bu.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>

          <Select value={status ?? ANY} onValueChange={(v) => setStatus(v === ANY ? undefined : v)}>
            <SelectTrigger className="w-44">
              <SelectValue placeholder="Status">
                {(v: string) =>
                  v === ANY ? 'All statuses' : (WORKFLOW_STATUS_OPTIONS.find((o) => o.value === v)?.label ?? v)
                }
              </SelectValue>
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={ANY}>All statuses</SelectItem>
              {WORKFLOW_STATUS_OPTIONS.map((o) => (
                <SelectItem key={o.value} value={o.value}>
                  {o.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </CardContent>
      </Card>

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
                        <Badge variant="secondary">{wf.status_display ?? wf.status}</Badge>
                      </TableCell>
                      <TableCell>{wf.volume_per_month ?? '—'}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            ) : (
              <p className="text-sm text-muted-foreground">No workflows match these filters.</p>
            )}
          </QueryBoundary>
        </CardContent>
      </Card>
    </div>
  )
}
