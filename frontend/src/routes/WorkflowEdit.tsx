import { useNavigate, useParams } from 'react-router-dom'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { QueryBoundary } from '@/components/QueryState'
import { WorkflowForm } from '@/components/forms/WorkflowForm'
import { useWorkflowForEdit } from '@/hooks/use-authoring-mutations'

export function WorkflowEdit() {
  const params = useParams<{ id: string }>()
  const workflowId = Number(params.id)
  const navigate = useNavigate()
  const workflow = useWorkflowForEdit(workflowId)

  return (
    <Card className="mx-auto max-w-2xl">
      <CardHeader>
        <CardTitle>Edit workflow</CardTitle>
      </CardHeader>
      <CardContent>
        <QueryBoundary isLoading={workflow.isLoading} isError={workflow.isError} error={workflow.error}>
          {workflow.data && (
            <WorkflowForm
              initial={workflow.data}
              onSuccess={(updated) => navigate(`/workflows/${updated.id}`)}
            />
          )}
        </QueryBoundary>
      </CardContent>
    </Card>
  )
}
