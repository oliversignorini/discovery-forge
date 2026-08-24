import { Link, useParams } from 'react-router-dom'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Separator } from '@/components/ui/separator'
import { QueryBoundary } from '@/components/QueryState'
import { RecommendationBadge } from '@/components/domain/RecommendationBadge'
import { cn } from '@/lib/utils'
import { NULL_SCORE_CLASSES, riskClasses } from '@/lib/recommendations'
import { useOpportunity } from '@/hooks/use-domain-queries'

const COMPONENT_LABELS = {
  value: 'Value',
  feasibility: 'Feasibility',
  risk: 'Risk',
  data_readiness: 'Data readiness',
} as const

function ScoreComponent({
  label,
  score,
  isRisk,
}: {
  label: string
  score: number | null
  isRisk?: boolean
}) {
  // A null component is missing evidence, not a low score — it must look
  // different in kind, not just in hue (design §9 null-propagation, TASK §5).
  const classes = score == null ? NULL_SCORE_CLASSES : isRisk ? riskClasses(score) : ''
  return (
    <div className={cn('flex flex-col items-center gap-1 rounded-md border p-3', classes)}>
      <span className="text-xs text-muted-foreground">{label}</span>
      <span className="text-2xl font-semibold">{score ?? '—'}</span>
    </div>
  )
}

export function OpportunityDetail() {
  const params = useParams<{ id: string }>()
  const opportunityId = Number(params.id)
  const opportunity = useOpportunity(opportunityId)

  return (
    <QueryBoundary
      isLoading={opportunity.isLoading}
      isError={opportunity.isError}
      error={opportunity.error}
    >
      {opportunity.data && (
        <div className="flex flex-col gap-6">
          <Card>
            <CardHeader className="flex flex-row items-start justify-between gap-4">
              <div>
                <CardTitle className="text-xl">{opportunity.data.title}</CardTitle>
                <p className="mt-1 text-sm text-muted-foreground">{opportunity.data.proposed_solution}</p>
              </div>
              <div className="flex items-center gap-2">
                <Badge variant="secondary">{opportunity.data.status_display ?? opportunity.data.status}</Badge>
                <Button
                  size="sm"
                  variant="outline"
                  nativeButton={false}
                  render={<Link to={`/opportunities/${opportunity.data.id}/edit`} />}
                >
                  Edit
                </Button>
              </div>
            </CardHeader>
            <CardContent className="grid grid-cols-2 gap-4 text-sm sm:grid-cols-3">
              <div>
                <p className="text-muted-foreground">AI role</p>
                <p className="font-medium">{opportunity.data.ai_role_display ?? opportunity.data.ai_role}</p>
              </div>
              <div>
                <p className="text-muted-foreground">Human in the loop</p>
                <p className="font-medium">{opportunity.data.human_in_loop_required ? 'Required' : 'No'}</p>
              </div>
              <div>
                <p className="text-muted-foreground">Next experiment</p>
                <p className="font-medium">{opportunity.data.suggested_next_experiment || '—'}</p>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Score card</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-4">
              {opportunity.data.latest_score ? (
                <>
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                    {(Object.keys(COMPONENT_LABELS) as Array<keyof typeof COMPONENT_LABELS>).map((key) => (
                      <ScoreComponent
                        key={key}
                        label={COMPONENT_LABELS[key]}
                        score={opportunity.data!.latest_score![key]}
                        isRisk={key === 'risk'}
                      />
                    ))}
                  </div>

                  <Separator />

                  <div>
                    <p className="text-sm text-muted-foreground">Primary recommendation</p>
                    <div className="mt-1 flex items-center gap-2">
                      <RecommendationBadge
                        value={opportunity.data.latest_score.primary_recommendation}
                        label={opportunity.data.latest_score.primary_recommendation_display}
                        className="text-sm"
                      />
                    </div>
                    {opportunity.data.latest_score.primary_recommendation_meaning && (
                      <p className="mt-2 text-sm text-muted-foreground">
                        {opportunity.data.latest_score.primary_recommendation_meaning}
                      </p>
                    )}
                  </div>

                  <div>
                    <p className="mb-2 text-sm text-muted-foreground">
                      Matched rules ({opportunity.data.latest_score.matched_rule_ids.length})
                    </p>
                    {opportunity.data.latest_score.matched_rule_ids.length ? (
                      <ul className="flex flex-col gap-2">
                        {opportunity.data.latest_score.matched_rule_ids.map((ruleId) => {
                          const rationale = opportunity.data!.latest_score!.rationale as Record<
                            string,
                            { reason?: string } | undefined
                          >
                          const reason = rationale?.[ruleId]?.reason
                          return (
                            <li key={ruleId} className="rounded-md border p-3">
                              <div className="flex items-center gap-2">
                                <Badge
                                  variant={
                                    ruleId === opportunity.data!.latest_score!.matched_rule_ids[0]
                                      ? 'default'
                                      : 'outline'
                                  }
                                >
                                  {ruleId}
                                </Badge>
                              </div>
                              {reason && <p className="mt-2 text-sm text-muted-foreground">{reason}</p>}
                            </li>
                          )
                        })}
                      </ul>
                    ) : (
                      <p className="text-sm text-muted-foreground">No rules fired.</p>
                    )}
                  </div>

                  <p className="text-xs text-muted-foreground">
                    algorithm {opportunity.data.latest_score.algorithm_version} · computed{' '}
                    {new Date(opportunity.data.latest_score.computed_at).toLocaleString()}
                  </p>
                </>
              ) : (
                <p className="text-sm text-muted-foreground">Not scored yet.</p>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Data readiness inputs</CardTitle>
            </CardHeader>
            <CardContent className="grid grid-cols-2 gap-4 text-sm sm:grid-cols-4">
              <div>
                <p className="text-muted-foreground">Input structured</p>
                <p className="font-medium">
                  {opportunity.data.dr_input_structured_display ?? opportunity.data.dr_input_structured}
                </p>
              </div>
              <div>
                <p className="text-muted-foreground">Programmatic access</p>
                <p className="font-medium">
                  {opportunity.data.dr_programmatic_access_display ?? opportunity.data.dr_programmatic_access}
                </p>
              </div>
              <div>
                <p className="text-muted-foreground">Labelled history</p>
                <p className="font-medium">
                  {opportunity.data.dr_labelled_history_display ?? opportunity.data.dr_labelled_history}
                </p>
              </div>
              <div>
                <p className="text-muted-foreground">PII constraint</p>
                <p className="font-medium">
                  {opportunity.data.dr_pii_constraint_display ?? opportunity.data.dr_pii_constraint}
                </p>
              </div>
            </CardContent>
          </Card>
        </div>
      )}
    </QueryBoundary>
  )
}
