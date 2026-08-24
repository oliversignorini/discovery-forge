import { useNavigate } from 'react-router-dom'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { WorkflowForm } from '@/components/forms/WorkflowForm'

export function WorkflowCreate() {
  const navigate = useNavigate()

  return (
    <Card className="mx-auto max-w-2xl">
      <CardHeader>
        <CardTitle>New workflow</CardTitle>
      </CardHeader>
      <CardContent>
        <WorkflowForm onSuccess={(workflow) => navigate(`/workflows/${workflow.id}`)} />
      </CardContent>
    </Card>
  )
}
