import { useQuery } from '@tanstack/react-query'
import { contentTypeLabel, fetchPainPointWorkflowId, workflowIdFromRefId } from '@/api/refs'

export interface RefLink {
  label: string
  /** Route to the source object, or null when no frontend page exists for it
   * (prototypes/evaluations/patterns have no screens in this app) or the link
   * can't be resolved yet. Citations/proposal targets are still shown either
   * way — a missing link is not a missing citation. */
  href: string | null
}

/**
 * Resolves a generic-FK citation/proposal target to a route in this app —
 * "the citations that produced it, each linking back to the source object"
 * (TASK.md). `refId` (only present on chat citations, not proposal targets)
 * carries a workflow id for step citations that a bare object id can't.
 */
export function useRefLink(
  contentTypeName: string | null | undefined,
  objectId: number | null | undefined,
  refId?: string | null,
): RefLink {
  const label = contentTypeLabel(contentTypeName)
  const isPainPoint = contentTypeName === 'discovery.painpoint' && objectId != null

  const painPointWorkflow = useQuery({
    queryKey: ['pain-point-workflow', objectId],
    queryFn: () => fetchPainPointWorkflowId(objectId as number),
    enabled: isPainPoint,
    staleTime: 5 * 60_000,
  })

  if (!contentTypeName || objectId == null) return { label, href: null }

  if (contentTypeName === 'discovery.workflow') {
    return { label, href: `/workflows/${objectId}` }
  }
  if (contentTypeName === 'discovery.workflowstep') {
    const workflowId = workflowIdFromRefId(refId)
    return { label, href: workflowId ? `/workflows/${workflowId}#step-${objectId}` : null }
  }
  if (contentTypeName === 'discovery.painpoint') {
    const workflowId = painPointWorkflow.data
    return { label, href: workflowId ? `/workflows/${workflowId}#pain-point-${objectId}` : null }
  }
  if (contentTypeName === 'opportunities.automationopportunity') {
    return { label, href: `/opportunities/${objectId}` }
  }
  return { label, href: null }
}
