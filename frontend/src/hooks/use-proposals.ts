import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  acceptProposal,
  fetchCurrentObject,
  getProposal,
  listProposals,
  rejectProposal,
  type ProposedAction,
  type ProposedActionStatus,
} from '@/api/proposals'

export function useProposals(status?: ProposedActionStatus) {
  return useQuery({
    queryKey: ['proposals', status ?? 'all'],
    queryFn: () => listProposals(status),
  })
}

export function useProposal(id: number) {
  return useQuery({
    queryKey: ['proposals', 'detail', id],
    queryFn: () => getProposal(id),
    enabled: Number.isFinite(id),
  })
}

/** The target's current state, for the diff view — null while loading or for a create. */
export function useCurrentTargetObject(
  contentTypeName: string | null | undefined,
  objectId: number | null | undefined,
) {
  return useQuery({
    queryKey: ['proposal-target', contentTypeName, objectId],
    queryFn: () => fetchCurrentObject(contentTypeName, objectId),
    enabled: !!contentTypeName && objectId != null,
  })
}

/** Invalidates every query key a proposal's target type could have touched.
 * Prefix invalidation ('pain-points' also matches ['pain-points', workflowId]
 * and ['pain-points-typed', workflowId]) so this stays correct without
 * knowing which workflow/opportunity was affected. */
function invalidateForContentType(queryClient: ReturnType<typeof useQueryClient>, name: string | null) {
  queryClient.invalidateQueries({ queryKey: ['proposals'] })
  if (name === 'discovery.painpoint') {
    queryClient.invalidateQueries({ queryKey: ['pain-points'] })
    queryClient.invalidateQueries({ queryKey: ['pain-points-typed'] })
  } else if (name === 'opportunities.automationopportunity') {
    queryClient.invalidateQueries({ queryKey: ['opportunities'] })
  }
  // prototypes.testcase / patterns.reusablepattern: no read screens exist in
  // this frontend yet (no prototype-lab / pattern-library worktree scope
  // here), so there's nothing else to invalidate.
}

export function useAcceptProposal(proposal: ProposedAction) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload?: unknown) => acceptProposal(proposal.id, payload),
    onSuccess: () => invalidateForContentType(queryClient, proposal.target_content_type_name),
  })
}

export function useRejectProposal(proposal: ProposedAction) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (rationale?: string) => rejectProposal(proposal.id, rationale),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['proposals'] }),
  })
}
