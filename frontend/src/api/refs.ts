import { apiClient } from '@/lib/api-client'

/**
 * Friendly labels for the "app_label.model" strings the backend attaches to
 * generic-FK targets (ChatCitation, ProposedAction) — see
 * assistant/serializers.py `_content_type_label`.
 */
export const CONTENT_TYPE_LABELS: Record<string, string> = {
  'discovery.workflow': 'Workflow',
  'discovery.workflowstep': 'Workflow step',
  'discovery.painpoint': 'Pain point',
  'opportunities.automationopportunity': 'Opportunity',
  'prototypes.agentprototype': 'Prototype',
  'prototypes.testcase': 'Test case',
  'prototypes.evaluationrun': 'Evaluation run',
  'prototypes.evaluationresult': 'Evaluation result',
  'patterns.reusablepattern': 'Pattern',
}

export function contentTypeLabel(name: string | null | undefined): string {
  if (!name) return 'Object'
  return CONTENT_TYPE_LABELS[name] ?? name
}

/**
 * Workflow id parsed from a ref id like "wf:12:step:3" (design §5's stable
 * ref-id format) — undefined if the ref id isn't workflow-shaped. Used to link
 * a step citation back to its workflow without a second network round trip,
 * since the citation's target_object_id is the step's own pk, not its workflow.
 */
export function workflowIdFromRefId(refId: string | null | undefined): number | undefined {
  if (!refId) return undefined
  const match = /^wf:(\d+)/.exec(refId)
  return match ? Number(match[1]) : undefined
}

/**
 * Only pain points need this: their citation/proposal target carries just
 * their own id, and (unlike a step) their ref id ("pp:88") doesn't encode a
 * workflow id. One extra GET, cached by React Query — see use-ref-link.ts.
 */
export async function fetchPainPointWorkflowId(id: number): Promise<number | undefined> {
  const { data } = await apiClient.GET('/api/pain-points/{id}/', { params: { path: { id } } })
  return data?.workflow
}
