import { authedFetch } from '@/lib/api-client'
import type {
  AutomationOpportunity,
  BusinessUnit,
  CursorPage,
  OpportunityFilters,
  PainPoint,
  Workflow,
  WorkflowFilters,
  WorkflowStep,
} from '@/types/domain'

/**
 * Stub fetchers for endpoints the `api` worktree has not shipped yet.
 * Paths follow the DRF router naming convention design §10 implies
 * (ModelViewSets over discovery/opportunities). Update these to the real
 * paths once `make types` picks up the merged schema — see
 * docs/plans/2026-08-24-frontend-shell-report.md for the seam.
 */

async function getJson<T>(url: string): Promise<T> {
  const res = await authedFetch(url)
  if (!res.ok) {
    throw new Error(`${res.status} ${res.statusText}: ${url}`)
  }
  return (await res.json()) as T
}

export function listWorkflows(filters: WorkflowFilters = {}): Promise<CursorPage<Workflow>> {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(filters)) {
    if (value !== undefined && value !== null && value !== '') {
      params.set(key, String(value))
    }
  }
  const query = params.toString()
  return getJson(`/api/workflows/${query ? `?${query}` : ''}`)
}

export function getWorkflow(id: number): Promise<Workflow> {
  return getJson(`/api/workflows/${id}/`)
}

export function listBusinessUnits(): Promise<CursorPage<BusinessUnit>> {
  return getJson('/api/business-units/')
}

export function listOpportunities(filters: OpportunityFilters = {}): Promise<CursorPage<AutomationOpportunity>> {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(filters)) {
    if (value !== undefined && value !== null && value !== '') {
      params.set(key, String(value))
    }
  }
  const query = params.toString()
  return getJson(`/api/opportunities/${query ? `?${query}` : ''}`)
}

export function getOpportunity(id: number): Promise<AutomationOpportunity> {
  return getJson(`/api/opportunities/${id}/`)
}

export function listWorkflowSteps(workflowId: number): Promise<CursorPage<WorkflowStep>> {
  return getJson(`/api/workflow-steps/?workflow=${workflowId}`)
}

export function listPainPoints(workflowId: number): Promise<CursorPage<PainPoint>> {
  return getJson(`/api/pain-points/?workflow=${workflowId}`)
}
