import { apiClient } from '@/lib/api-client'
import type { components } from '@/api/schema'

export type ProposedAction = components['schemas']['ProposedAction']
export type ProposedActionStatus = components['schemas']['ProposedActionStatusEnum']
export type ChatCitation = components['schemas']['ChatCitation']

/** Raised for any non-2xx response from the proposals endpoints — carries the
 * parsed DRF body so callers can branch on status (403 permission, 409
 * concurrency, 400 validation) per design §6 and TASK.md's review-queue spec. */
export class ProposalApiError extends Error {
  readonly status: number
  readonly body: unknown

  constructor(status: number, body: unknown) {
    super(`Request failed with status ${status}`)
    this.name = 'ProposalApiError'
    this.status = status
    this.body = body
  }
}

async function unwrap<T>(
  call: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  const { data, error, response } = await call
  if (!response.ok) {
    throw new ProposalApiError(response.status, error)
  }
  return data as T
}

export async function listProposals(status?: ProposedActionStatus): Promise<ProposedAction[]> {
  const page = await unwrap(
    apiClient.GET('/api/proposals/', { params: { query: status ? { status } : {} } }),
  )
  return page.results ?? []
}

export function getProposal(id: number): Promise<ProposedAction> {
  return unwrap(apiClient.GET('/api/proposals/{id}/', { params: { path: { id } } }))
}

/** `payload` present = "edit then accept" (design §6) — omit it to accept as proposed. */
export function acceptProposal(id: number, payload?: unknown): Promise<ProposedAction> {
  return unwrap(
    apiClient.POST('/api/proposals/{id}/accept/', {
      params: { path: { id } },
      body: payload !== undefined ? { payload } : {},
    }),
  )
}

export function rejectProposal(id: number, rationale?: string): Promise<ProposedAction> {
  return unwrap(
    apiClient.POST('/api/proposals/{id}/reject/', {
      params: { path: { id } },
      body: { rationale: rationale ?? '' },
    }),
  )
}

/** The four proposable content types (design §6), each mapped to the same
 * public-API endpoint `accept_proposed_action` validates against. */
export const PROPOSABLE_TYPES = [
  'discovery.painpoint',
  'opportunities.automationopportunity',
  'prototypes.testcase',
  'patterns.reusablepattern',
] as const

export type ProposableTypeName = (typeof PROPOSABLE_TYPES)[number]

export function isProposableType(name: string | null | undefined): name is ProposableTypeName {
  return !!name && (PROPOSABLE_TYPES as readonly string[]).includes(name)
}

/**
 * Fetches the current state of a proposal's target object, for the diff view
 * ("show the proposed change as a diff against current state" — TASK.md).
 * `null` for a create (no current row) or an unrecognised content type.
 */
export async function fetchCurrentObject(
  contentTypeName: string | null | undefined,
  objectId: number | null | undefined,
): Promise<Record<string, unknown> | null> {
  if (!contentTypeName || objectId == null) return null

  switch (contentTypeName as ProposableTypeName) {
    case 'discovery.painpoint': {
      const { data } = await apiClient.GET('/api/pain-points/{id}/', {
        params: { path: { id: objectId } },
      })
      return (data as Record<string, unknown> | undefined) ?? null
    }
    case 'opportunities.automationopportunity': {
      const { data } = await apiClient.GET('/api/opportunities/{id}/', {
        params: { path: { id: objectId } },
      })
      return (data as Record<string, unknown> | undefined) ?? null
    }
    case 'prototypes.testcase': {
      const { data } = await apiClient.GET('/api/test-cases/{id}/', {
        params: { path: { id: objectId } },
      })
      return (data as Record<string, unknown> | undefined) ?? null
    }
    case 'patterns.reusablepattern': {
      const { data } = await apiClient.GET('/api/patterns/{id}/', {
        params: { path: { id: objectId } },
      })
      return (data as Record<string, unknown> | undefined) ?? null
    }
    default:
      return null
  }
}
