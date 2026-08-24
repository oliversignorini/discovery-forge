import { apiClient, authedFetch } from '@/lib/api-client'
import type { components } from '@/api/schema'

export type ChatSession = components['schemas']['ChatSession']
export type ChatMessage = components['schemas']['ChatMessage']
export type ChatContextType = components['schemas']['ContextTypeEnum']

/** `contextId` is null for global-scope sessions (design §4.5: `ChatSession.context_id`
 * is nullable). The dashboard, register and other list pages fall back to this
 * scope (TASK.md §4) — `context_type=global` sessions never carry a non-null id by
 * convention, so filtering on `context_type` alone is sufficient when it's null. */
export async function listChatSessions(
  contextType: ChatContextType,
  contextId: number | null,
): Promise<ChatSession[]> {
  const { data } = await apiClient.GET('/api/chat/sessions/', {
    params: {
      query:
        contextId == null
          ? { context_type: contextType }
          : { context_type: contextType, context_id: contextId },
    },
  })
  return data?.results ?? []
}

export async function createChatSession(
  contextType: ChatContextType,
  contextId: number | null,
): Promise<ChatSession> {
  const { data, error, response } = await apiClient.POST('/api/chat/sessions/', {
    body: { context_type: contextType, context_id: contextId ?? undefined },
  })
  if (!response.ok || !data) throw new Error('Could not start a chat session.')
  if (error) throw new Error('Could not start a chat session.')
  return data
}

/** Reuses the most recent session for this context (ChatSession is ordered
 * -updated_at) rather than starting a fresh one on every page visit. */
export async function findOrCreateChatSession(
  contextType: ChatContextType,
  contextId: number | null,
): Promise<ChatSession> {
  const existing = await listChatSessions(contextType, contextId)
  if (existing.length) return existing[0]
  return createChatSession(contextType, contextId)
}

export async function listChatMessages(sessionId: number): Promise<ChatMessage[]> {
  const { data } = await apiClient.GET('/api/chat/messages/', {
    params: { query: { session: sessionId } },
  })
  // common.pagination.DefaultCursorPagination orders every list -created_at
  // (it has to — CursorPagination needs one global ordering, and most lists
  // in this app want newest-first). A conversation reads oldest-first, so
  // reverse this page back into chronological order for display.
  return (data?.results ?? []).slice().reverse()
}

export interface ChatProposalSummary {
  id: number
  action_type: string
  status: string
  target_content_type: string | null
}

export interface ChatSSEHandlers {
  onDelta?: (text: string) => void
  onProposals?: (proposals: ChatProposalSummary[]) => void
  onNotice?: (message: string) => void
  onError?: (message: string) => void
  onDone?: (messageId: number) => void
}

/**
 * Hand-written SSE POST — `POST /api/chat/sessions/{id}/messages/` is a plain
 * async Django view, not DRF, so it's absent from the OpenAPI schema and the
 * generated client (see docs/plans/2026-08-24-assistant-stream-report.md).
 * Renders the terminal events design §5 defines (`citations`, `proposals`,
 * `done`) plus the two enrichment events assistant-stream added (`error`,
 * `notice`) — `citations` itself is intentionally NOT handled here: the
 * canonical, schema-typed citations (with resolved content-type names) come
 * from re-fetching the persisted ChatMessage via the generated client once
 * `done` fires (see use-chat.ts), rather than hand-parsing a second payload
 * shape here.
 */
export async function streamChatTurn(
  sessionId: number,
  content: string,
  handlers: ChatSSEHandlers,
  signal?: AbortSignal,
): Promise<void> {
  const response = await authedFetch(`/api/chat/sessions/${sessionId}/messages/`, {
    method: 'POST',
    body: JSON.stringify({ content }),
    signal,
  })

  if (!response.ok || !response.body) {
    let message = `Request failed with status ${response.status}`
    try {
      const body = (await response.json()) as { detail?: string }
      if (body?.detail) message = body.detail
    } catch {
      // ignore — keep the generic message
    }
    handlers.onError?.(message)
    return
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })

    let sepIndex: number
    while ((sepIndex = buffer.indexOf('\n\n')) !== -1) {
      const rawEvent = buffer.slice(0, sepIndex)
      buffer = buffer.slice(sepIndex + 2)
      handleSSEChunk(rawEvent, handlers)
    }
  }
}

function handleSSEChunk(rawEvent: string, handlers: ChatSSEHandlers) {
  const eventLine = rawEvent.split('\n').find((line) => line.startsWith('event: '))
  const dataLine = rawEvent.split('\n').find((line) => line.startsWith('data: '))
  if (!eventLine || !dataLine) return

  const eventName = eventLine.slice('event: '.length)
  let data: unknown
  try {
    data = JSON.parse(dataLine.slice('data: '.length))
  } catch {
    return
  }

  switch (eventName) {
    case 'delta':
      if (typeof data === 'string') handlers.onDelta?.(data)
      break
    case 'proposals':
      if (Array.isArray(data)) handlers.onProposals?.(data as ChatProposalSummary[])
      break
    case 'notice':
      handlers.onNotice?.((data as { message?: string })?.message ?? 'Notice from the assistant.')
      break
    case 'error':
      handlers.onError?.((data as { message?: string })?.message ?? 'The assistant turn failed.')
      break
    case 'done':
      handlers.onDone?.((data as { message_id?: number })?.message_id ?? 0)
      break
  }
}
