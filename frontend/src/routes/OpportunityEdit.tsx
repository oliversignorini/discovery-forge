import { useNavigate, useParams } from 'react-router-dom'
import { QueryBoundary } from '@/components/QueryState'
import { OpportunityForm } from '@/components/forms/OpportunityForm'
import { useOpportunityForEdit } from '@/hooks/use-authoring-mutations'

export function OpportunityEdit() {
  const params = useParams<{ id: string }>()
  const opportunityId = Number(params.id)
  const navigate = useNavigate()
  const opportunity = useOpportunityForEdit(opportunityId)

  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-4">
      <h1 className="text-xl font-semibold">Edit opportunity</h1>
      <QueryBoundary
        isLoading={opportunity.isLoading}
        isError={opportunity.isError}
        error={opportunity.error}
      >
        {opportunity.data && (
          <OpportunityForm
            initial={opportunity.data}
            onSuccess={(updated) => navigate(`/opportunities/${updated.id}`)}
          />
        )}
      </QueryBoundary>
    </div>
  )
}
