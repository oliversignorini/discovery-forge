import type { ChatContextType } from '@/api/chat'

export interface ChatScope {
  contextType: ChatContextType
  contextId: number | null
}

/**
 * Maps the current route to a chat scope (TASK.md §4 / design §5's four
 * context types, plus global). Workflow and opportunity detail pages scope
 * to that object; every other screen — dashboard, list pages, review queue,
 * new/edit forms — falls back to the global workspace scope.
 */
export function chatScopeForPath(pathname: string): ChatScope {
  const workflowMatch = pathname.match(/^\/workflows\/(\d+)$/)
  if (workflowMatch) {
    return { contextType: 'workflow', contextId: Number(workflowMatch[1]) }
  }
  const opportunityMatch = pathname.match(/^\/opportunities\/(\d+)$/)
  if (opportunityMatch) {
    return { contextType: 'opportunity', contextId: Number(opportunityMatch[1]) }
  }
  return { contextType: 'global', contextId: null }
}
