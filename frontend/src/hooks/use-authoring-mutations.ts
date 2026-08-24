import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  createOpportunity,
  createPainPoint,
  createWorkflow,
  createWorkflowStep,
  getOpportunityForEdit,
  getWorkflowForEdit,
  listPainPointsForEdit,
  listSystems,
  listWorkflowStepsForEdit,
  reorderWorkflowSteps,
  updateOpportunity,
  updatePainPoint,
  updateWorkflow,
  updateWorkflowStep,
  type AutomationOpportunityWrite,
  type PainPointWrite,
  type WorkflowStepWrite,
  type WorkflowWrite,
} from '@/api/authoring'

export function useSystems() {
  return useQuery({ queryKey: ['systems'], queryFn: listSystems })
}

export function useWorkflowForEdit(id: number) {
  return useQuery({
    queryKey: ['workflows', id, 'edit'],
    queryFn: () => getWorkflowForEdit(id),
    enabled: Number.isFinite(id),
  })
}

export function useOpportunityForEdit(id: number) {
  return useQuery({
    queryKey: ['opportunities', id, 'edit'],
    queryFn: () => getOpportunityForEdit(id),
    enabled: Number.isFinite(id),
  })
}

/**
 * Deliberately a different cache key from use-domain-queries.ts's useWorkflowSteps
 * (['workflow-steps', id]) — that hook returns a CursorPage of the stub type, this
 * one a plain array of the generated type; sharing a key would let whichever query
 * ran last silently overwrite the other's cached shape. Mutations below invalidate
 * both prefixes.
 */
export function useWorkflowStepsForEdit(workflowId: number) {
  return useQuery({
    queryKey: ['workflow-steps-typed', workflowId],
    queryFn: () => listWorkflowStepsForEdit(workflowId),
    enabled: Number.isFinite(workflowId),
  })
}

export function usePainPointsForEdit(workflowId: number) {
  return useQuery({
    queryKey: ['pain-points-typed', workflowId],
    queryFn: () => listPainPointsForEdit(workflowId),
    enabled: Number.isFinite(workflowId),
  })
}

export function useCreateWorkflow() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: WorkflowWrite) => createWorkflow(body),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['workflows'] })
    },
  })
}

export function useUpdateWorkflow(id: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: WorkflowWrite) => updateWorkflow(id, body),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['workflows'] })
    },
  })
}

export function useCreateWorkflowStep(workflowId: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: WorkflowStepWrite) => createWorkflowStep(body),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['workflow-steps', workflowId] })
      queryClient.invalidateQueries({ queryKey: ['workflow-steps-typed', workflowId] })
      queryClient.invalidateQueries({ queryKey: ['workflows', workflowId] })
    },
  })
}

export function useUpdateWorkflowStep(workflowId: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: WorkflowStepWrite }) =>
      updateWorkflowStep(id, body),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['workflow-steps', workflowId] })
      queryClient.invalidateQueries({ queryKey: ['workflow-steps-typed', workflowId] })
      queryClient.invalidateQueries({ queryKey: ['workflows', workflowId] })
    },
  })
}

export function useReorderWorkflowSteps(workflowId: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (orderedStepIds: number[]) => reorderWorkflowSteps(workflowId, orderedStepIds),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['workflow-steps', workflowId] })
      queryClient.invalidateQueries({ queryKey: ['workflow-steps-typed', workflowId] })
    },
  })
}

export function useCreatePainPoint(workflowId: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: PainPointWrite) => createPainPoint(body),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['pain-points', workflowId] })
      queryClient.invalidateQueries({ queryKey: ['pain-points-typed', workflowId] })
    },
  })
}

export function useUpdatePainPoint(workflowId: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: PainPointWrite }) =>
      updatePainPoint(id, body),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['pain-points', workflowId] })
      queryClient.invalidateQueries({ queryKey: ['pain-points-typed', workflowId] })
    },
  })
}

export function useCreateOpportunity() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: AutomationOpportunityWrite) => createOpportunity(body),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['opportunities'] })
    },
  })
}

export function useUpdateOpportunity(id: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: AutomationOpportunityWrite) => updateOpportunity(id, body),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['opportunities'] })
    },
  })
}
