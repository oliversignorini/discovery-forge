import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardAction, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { QueryBoundary } from '@/components/QueryState'
import { RecommendationBadge } from '@/components/domain/RecommendationBadge'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useBusinessUnits, useOpportunities } from '@/hooks/use-domain-queries'
import { OPPORTUNITY_STATUS_OPTIONS, RECOMMENDATION_OPTIONS } from '@/lib/enums'
import type { OpportunityFilters } from '@/types/domain'

const SCALE_OPTIONS = [1, 2, 3, 4, 5]

const ANY = '__any__'

export function OpportunityRegister() {
  const [filters, setFilters] = useState<OpportunityFilters>({})
  const businessUnits = useBusinessUnits()
  const opportunities = useOpportunities(filters)

  function setFilter<K extends keyof OpportunityFilters>(key: K, value: OpportunityFilters[K]) {
    setFilters((prev) => ({ ...prev, [key]: value }))
  }

  return (
    <div className="flex flex-col gap-6">
      <Card>
        <CardHeader>
          <CardTitle>Filters</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-3">
          <Select
            value={filters.business_unit ? String(filters.business_unit) : ANY}
            onValueChange={(v) => setFilter('business_unit', v === ANY ? undefined : Number(v))}
          >
            <SelectTrigger className="w-48">
              <SelectValue placeholder="Business unit">
                {(v: string) =>
                  v === ANY ? 'All business units' : (businessUnits.data?.results.find((bu) => String(bu.id) === v)?.name ?? v)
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

          <Select
            value={filters.status ?? ANY}
            onValueChange={(v) => setFilter('status', v === ANY || !v ? undefined : v)}
          >
            <SelectTrigger className="w-44">
              <SelectValue placeholder="Status">
                {(v: string) =>
                  v === ANY ? 'All statuses' : (OPPORTUNITY_STATUS_OPTIONS.find((o) => o.value === v)?.label ?? v)
                }
              </SelectValue>
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={ANY}>All statuses</SelectItem>
              {OPPORTUNITY_STATUS_OPTIONS.map((o) => (
                <SelectItem key={o.value} value={o.value}>
                  {o.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>

          <Select
            value={filters.value ? String(filters.value) : ANY}
            onValueChange={(v) => setFilter('value', v === ANY ? undefined : Number(v))}
          >
            <SelectTrigger className="w-36">
              <SelectValue placeholder="Value ≥">
                {(v: string) => (v === ANY ? 'Any value' : `Value ${v}`)}
              </SelectValue>
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={ANY}>Any value</SelectItem>
              {SCALE_OPTIONS.map((n) => (
                <SelectItem key={n} value={String(n)}>
                  Value {n}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>

          <Select
            value={filters.risk ? String(filters.risk) : ANY}
            onValueChange={(v) => setFilter('risk', v === ANY ? undefined : Number(v))}
          >
            <SelectTrigger className="w-36">
              <SelectValue placeholder="Risk ≥">
                {(v: string) => (v === ANY ? 'Any risk' : `Risk ${v}`)}
              </SelectValue>
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={ANY}>Any risk</SelectItem>
              {SCALE_OPTIONS.map((n) => (
                <SelectItem key={n} value={String(n)}>
                  Risk {n}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>

          <Select
            value={filters.data_readiness ? String(filters.data_readiness) : ANY}
            onValueChange={(v) => setFilter('data_readiness', v === ANY ? undefined : Number(v))}
          >
            <SelectTrigger className="w-44">
              <SelectValue placeholder="Data readiness ≥">
                {(v: string) => (v === ANY ? 'Any data readiness' : `Readiness ${v}`)}
              </SelectValue>
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={ANY}>Any data readiness</SelectItem>
              {SCALE_OPTIONS.map((n) => (
                <SelectItem key={n} value={String(n)}>
                  Readiness {n}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>

          <Select
            value={filters.recommendation ?? ANY}
            onValueChange={(v) => setFilter('recommendation', v === ANY ? undefined : v)}
          >
            <SelectTrigger className="w-56">
              <SelectValue placeholder="Recommendation">
                {(v: string) =>
                  v === ANY
                    ? 'All recommendations'
                    : (RECOMMENDATION_OPTIONS.find((o) => o.value === v)?.label ?? v)
                }
              </SelectValue>
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={ANY}>All recommendations</SelectItem>
              {RECOMMENDATION_OPTIONS.map((o) => (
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
          <CardTitle>Opportunities</CardTitle>
          <CardAction>
            <Button size="sm" nativeButton={false} render={<Link to="/opportunities/new" />}>
              New opportunity
            </Button>
          </CardAction>
        </CardHeader>
        <CardContent>
          <QueryBoundary
            isLoading={opportunities.isLoading}
            isError={opportunities.isError}
            error={opportunities.error}
          >
            {opportunities.data?.results.length ? (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Title</TableHead>
                    <TableHead>Workflow</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead>Value</TableHead>
                    <TableHead>Risk</TableHead>
                    <TableHead>Data readiness</TableHead>
                    <TableHead>Recommendation</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {opportunities.data.results.map((opp) => (
                    <TableRow key={opp.id}>
                      <TableCell>
                        <Link to={`/opportunities/${opp.id}`} className="font-medium hover:underline">
                          {opp.title}
                        </Link>
                      </TableCell>
                      <TableCell>{opp.workflow_name ?? opp.workflow}</TableCell>
                      <TableCell>
                        <Badge variant="secondary">{opp.status_display ?? opp.status}</Badge>
                      </TableCell>
                      <TableCell>{opp.latest_score?.value ?? '—'}</TableCell>
                      <TableCell>{opp.latest_score?.risk ?? '—'}</TableCell>
                      <TableCell>{opp.latest_score?.data_readiness ?? '—'}</TableCell>
                      <TableCell>
                        <RecommendationBadge
                          value={opp.latest_score?.primary_recommendation}
                          label={opp.latest_score?.primary_recommendation_display}
                        />
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            ) : (
              <p className="text-sm text-muted-foreground">No opportunities match these filters.</p>
            )}
          </QueryBoundary>
        </CardContent>
      </Card>
    </div>
  )
}
