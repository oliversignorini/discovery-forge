import { useQuery } from '@tanstack/react-query'
import {
  getOpportunity,
  getWorkflow,
  listBusinessUnits,
  listOpportunities,
  listPainPoints,
  listWorkflows,
  listWorkflowSteps,
} from '@/api/domain'
import type { OpportunityFilters, WorkflowFilters } from '@/types/domain'

export function useWorkflows(filters: WorkflowFilters = {}) {
  return useQuery({ queryKey: ['workflows', filters], queryFn: () => listWorkflows(filters) })
}

export function useWorkflow(id: number) {
  return useQuery({
    queryKey: ['workflows', id],
    queryFn: () => getWorkflow(id),
    enabled: Number.isFinite(id),
  })
}

export function useBusinessUnits() {
  return useQuery({ queryKey: ['business-units'], queryFn: listBusinessUnits })
}

export function useOpportunities(filters: OpportunityFilters) {
  return useQuery({
    queryKey: ['opportunities', filters],
    queryFn: () => listOpportunities(filters),
  })
}

export function useOpportunity(id: number) {
  return useQuery({
    queryKey: ['opportunities', id],
    queryFn: () => getOpportunity(id),
    enabled: Number.isFinite(id),
  })
}

export function useWorkflowSteps(workflowId: number) {
  return useQuery({
    queryKey: ['workflow-steps', workflowId],
    queryFn: () => listWorkflowSteps(workflowId),
    enabled: Number.isFinite(workflowId),
  })
}

export function usePainPoints(workflowId: number) {
  return useQuery({
    queryKey: ['pain-points', workflowId],
    queryFn: () => listPainPoints(workflowId),
    enabled: Number.isFinite(workflowId),
  })
}
