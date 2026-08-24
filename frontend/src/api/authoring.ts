import { apiClient } from '@/lib/api-client'
import type { components } from '@/api/schema'

export type Workflow = components['schemas']['Workflow']
export type WorkflowWrite = components['schemas']['WorkflowRequest']
export type WorkflowStep = components['schemas']['WorkflowStep']
export type WorkflowStepWrite = components['schemas']['WorkflowStepRequest']
export type PainPoint = components['schemas']['PainPoint']
export type PainPointWrite = components['schemas']['PainPointRequest']
export type AutomationOpportunity = components['schemas']['AutomationOpportunity']
export type AutomationOpportunityWrite = components['schemas']['AutomationOpportunityRequest']
export type DomainSystem = components['schemas']['System']

/**
 * Raised for any non-2xx response. `body` is the parsed DRF error payload —
 * usually `{field: string[]}`, sometimes `{detail: string}` — so callers can
 * map it onto form fields instead of showing a generic toast (design: "show
 * it there", not as a toast).
 */
export class ApiValidationError extends Error {
  readonly status: number
  readonly body: unknown

  constructor(status: number, body: unknown) {
    super(`Request failed with status ${status}`)
    this.name = 'ApiValidationError'
    this.status = status
    this.body = body
  }
}

/** Flattens a DRF error body into one message per field for form display. */
export function fieldErrorsFrom(error: unknown): Record<string, string> {
  if (!(error instanceof ApiValidationError)) return {}
  const body = error.body
  if (!body || typeof body !== 'object') return {}
  const out: Record<string, string> = {}
  for (const [key, value] of Object.entries(body as Record<string, unknown>)) {
    if (Array.isArray(value)) {
      out[key] = value.map(String).join(' ')
    } else if (typeof value === 'string') {
      out[key] = value
    }
  }
  return out
}

/** A message not tied to any field — non_field_errors, detail, or a network/parse failure. */
export function formErrorFrom(error: unknown): string | null {
  if (error instanceof ApiValidationError) {
    const body = error.body
    if (body && typeof body === 'object') {
      const record = body as Record<string, unknown>
      const nonField = record.non_field_errors ?? record.detail
      if (Array.isArray(nonField)) return nonField.map(String).join(' ')
      if (typeof nonField === 'string') return nonField
      if ('step' in record || 'title' in record || Object.keys(record).length) {
        // Field errors exist and were already surfaced via fieldErrorsFrom — no separate banner needed.
        return null
      }
    }
    return error.message
  }
  if (error instanceof Error) return error.message
  return null
}

async function unwrap<T>(
  call: Promise<{ data?: T; error?: unknown; response: Response }>
): Promise<T> {
  const { data, error, response } = await call
  if (!response.ok) {
    throw new ApiValidationError(response.status, error)
  }
  return data as T
}

export function createWorkflow(body: WorkflowWrite): Promise<Workflow> {
  return unwrap(apiClient.POST('/api/workflows/', { body }))
}

export function updateWorkflow(id: number, body: WorkflowWrite): Promise<Workflow> {
  return unwrap(
    apiClient.PATCH('/api/workflows/{id}/', { params: { path: { id } }, body })
  )
}

export function createWorkflowStep(body: WorkflowStepWrite): Promise<WorkflowStep> {
  return unwrap(apiClient.POST('/api/workflow-steps/', { body }))
}

export function updateWorkflowStep(id: number, body: WorkflowStepWrite): Promise<WorkflowStep> {
  return unwrap(
    apiClient.PATCH('/api/workflow-steps/{id}/', { params: { path: { id } }, body })
  )
}

export async function reorderWorkflowSteps(
  workflowId: number,
  orderedStepIds: number[]
): Promise<WorkflowStep[]> {
  const page = await unwrap(
    apiClient.POST('/api/workflows/{id}/reorder-steps/', {
      params: { path: { id: workflowId } },
      body: { ordered_step_ids: orderedStepIds },
    })
  )
  return page.results ?? []
}

export function createPainPoint(body: PainPointWrite): Promise<PainPoint> {
  return unwrap(apiClient.POST('/api/pain-points/', { body }))
}

export function updatePainPoint(id: number, body: PainPointWrite): Promise<PainPoint> {
  return unwrap(
    apiClient.PATCH('/api/pain-points/{id}/', { params: { path: { id } }, body })
  )
}

export function createOpportunity(
  body: AutomationOpportunityWrite
): Promise<AutomationOpportunity> {
  return unwrap(apiClient.POST('/api/opportunities/', { body }))
}

export function updateOpportunity(
  id: number,
  body: AutomationOpportunityWrite
): Promise<AutomationOpportunity> {
  return unwrap(
    apiClient.PATCH('/api/opportunities/{id}/', { params: { path: { id } }, body })
  )
}

export async function listSystems(): Promise<DomainSystem[]> {
  const page = await unwrap(apiClient.GET('/api/systems/', {}))
  return page.results ?? []
}

/**
 * Fetches a single object through the generated client for an edit form's
 * `initial` prop — the read-only list hooks in use-domain-queries.ts return
 * the frontend-shell worktree's stub types, which don't line up field-for-field
 * with the real generated schema types the write forms are built against.
 */
export function getWorkflowForEdit(id: number): Promise<Workflow> {
  return unwrap(apiClient.GET('/api/workflows/{id}/', { params: { path: { id } } }))
}

export function getOpportunityForEdit(id: number): Promise<AutomationOpportunity> {
  return unwrap(apiClient.GET('/api/opportunities/{id}/', { params: { path: { id } } }))
}

/**
 * Typed (generated-client) reads of a workflow's steps and pain points, for the
 * authoring UI on WorkflowDetail — the equivalent hooks in use-domain-queries.ts
 * return frontend-shell's stub types, which the write forms above can't accept
 * as an `initial` value (see the frontend-authoring report for why).
 */
export async function listWorkflowStepsForEdit(workflowId: number): Promise<WorkflowStep[]> {
  const page = await unwrap(
    apiClient.GET('/api/workflow-steps/', { params: { query: { workflow: workflowId } } })
  )
  return page.results ?? []
}

export async function listPainPointsForEdit(workflowId: number): Promise<PainPoint[]> {
  const page = await unwrap(
    apiClient.GET('/api/pain-points/', { params: { query: { workflow: workflowId } } })
  )
  return page.results ?? []
}
