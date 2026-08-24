import { useQuery, useQueryClient } from '@tanstack/react-query'
import { findOrCreateChatSession, listChatMessages, type ChatContextType } from '@/api/chat'

export function useChatSession(contextType: ChatContextType, contextId: number | null) {
  return useQuery({
    queryKey: ['chat-session', contextType, contextId],
    queryFn: () => findOrCreateChatSession(contextType, contextId),
    enabled: contextId === null || Number.isFinite(contextId),
    staleTime: Infinity,
  })
}

export function useChatMessages(sessionId: number | undefined) {
  return useQuery({
    queryKey: ['chat-messages', sessionId],
    queryFn: () => listChatMessages(sessionId as number),
    enabled: sessionId != null,
  })
}

export function useInvalidateChatMessages() {
  const queryClient = useQueryClient()
  return (sessionId: number) => queryClient.invalidateQueries({ queryKey: ['chat-messages', sessionId] })
}
