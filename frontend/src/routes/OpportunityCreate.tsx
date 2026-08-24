import { useNavigate, useSearchParams } from 'react-router-dom'
import { OpportunityForm } from '@/components/forms/OpportunityForm'

export function OpportunityCreate() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const workflowParam = searchParams.get('workflow')
  const defaultWorkflowId = workflowParam ? Number(workflowParam) : undefined

  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-4">
      <h1 className="text-xl font-semibold">New opportunity</h1>
      <OpportunityForm
        defaultWorkflowId={defaultWorkflowId}
        onSuccess={(opportunity) => navigate(`/opportunities/${opportunity.id}`)}
      />
    </div>
  )
}
