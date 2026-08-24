import { useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { QueryError, QueryLoading } from '@/components/QueryState'
import { Textarea } from '@/components/ui/textarea'
import { ChatMessageBody } from '@/components/chat/ChatMessageBody'
import { useChatMessages, useChatSession } from '@/hooks/use-chat'
import { streamChatTurn, type ChatContextType, type ChatProposalSummary } from '@/api/chat'
import { useQueryClient } from '@tanstack/react-query'

/**
 * Context-aware chat panel — present on workflow / opportunity / prototype
 * pages (design §11). Streams over SSE, renders citations inline (clickable,
 * with uncited/hallucinated refs visibly flagged), surfaces the truncated
 * context state, and links through to the review queue when the assistant
 * proposes an action mid-chat.
 */
export function ChatPanel({ contextType, contextId }: { contextType: ChatContextType; contextId: number }) {
  const queryClient = useQueryClient()
  const session = useChatSession(contextType, contextId)
  const messages = useChatMessages(session.data?.id)

  const [input, setInput] = useState('')
  const [isStreaming, setIsStreaming] = useState(false)
  const [draftReply, setDraftReply] = useState('')
  const [pendingUserText, setPendingUserText] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [proposals, setProposals] = useState<ChatProposalSummary[]>([])
  const abortRef = useRef<AbortController | null>(null)

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    const text = input.trim()
    if (!text || !session.data || isStreaming) return

    setInput('')
    setError(null)
    setNotice(null)
    setProposals([])
    setPendingUserText(text)
    setDraftReply('')
    setIsStreaming(true)

    const controller = new AbortController()
    abortRef.current = controller
    const sessionId = session.data.id

    try {
      await streamChatTurn(
        sessionId,
        text,
        {
          onDelta: (chunk) => setDraftReply((prev) => prev + chunk),
          onNotice: setNotice,
          onError: setError,
          onProposals: setProposals,
          onDone: () => {
            queryClient.invalidateQueries({ queryKey: ['chat-messages', sessionId] }).then(() => {
              setPendingUserText(null)
              setDraftReply('')
            })
          },
        },
        controller.signal,
      )
    } catch {
      setError('Lost connection to the assistant. Try again.')
    } finally {
      setIsStreaming(false)
    }
  }

  return (
    <Card className="flex h-[32rem] flex-col">
      <CardHeader>
        <CardTitle className="text-base">Ask the assistant</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-1 flex-col gap-3 overflow-hidden">
        <div className="flex flex-1 flex-col gap-3 overflow-y-auto pr-1">
          {messages.isLoading || session.isLoading ? (
            <QueryLoading />
          ) : messages.isError ? (
            <QueryError message="Could not load this conversation." />
          ) : (
            <>
              {!messages.data?.length && !pendingUserText && (
                <p className="text-sm text-muted-foreground">
                  Ask about this {contextType} — every factual claim will cite the record it came from.
                </p>
              )}
              {messages.data?.map((message) => (
                <div key={message.id} className={message.role === 'user' ? 'self-end text-right' : ''}>
                  <div
                    className={
                      message.role === 'user'
                        ? 'inline-block rounded-lg bg-secondary px-3 py-2 text-secondary-foreground'
                        : 'rounded-lg border bg-card px-3 py-2'
                    }
                  >
                    {message.role === 'user' ? (
                      <p className="whitespace-pre-wrap text-sm">{message.content}</p>
                    ) : (
                      <ChatMessageBody content={message.content} citations={message.citations} />
                    )}
                  </div>
                  {message.context_truncated && (
                    <p className="mt-1 text-xs text-amber-700 dark:text-amber-500">
                      Context truncated — the assistant only saw part of this record's data to fit the
                      token budget.
                    </p>
                  )}
                </div>
              ))}
              {pendingUserText && (
                <div className="self-end text-right">
                  <div className="inline-block rounded-lg bg-secondary px-3 py-2 text-secondary-foreground">
                    <p className="whitespace-pre-wrap text-sm">{pendingUserText}</p>
                  </div>
                </div>
              )}
              {isStreaming && (
                <div className="rounded-lg border bg-card px-3 py-2">
                  <p className="whitespace-pre-wrap text-sm">
                    {draftReply || <span className="text-muted-foreground">Thinking…</span>}
                  </p>
                </div>
              )}
            </>
          )}
        </div>

        {notice && <p className="text-xs text-muted-foreground">{notice}</p>}
        {error && <QueryError message={error} />}
        {proposals.length > 0 && (
          <div className="rounded-md border border-primary/30 bg-primary/5 p-2 text-sm">
            The assistant proposed {proposals.length} action{proposals.length > 1 ? 's' : ''}.{' '}
            <Link to="/review" className="font-medium underline">
              Review {proposals.length > 1 ? 'them' : 'it'} in the review queue
            </Link>
            .
          </div>
        )}

        <form className="flex items-end gap-2" onSubmit={handleSubmit}>
          <Textarea
            className="min-h-10"
            placeholder="Ask a question…"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault()
                handleSubmit(e)
              }
            }}
            disabled={isStreaming || !session.data}
          />
          <Button type="submit" disabled={isStreaming || !input.trim() || !session.data}>
            {isStreaming ? 'Sending…' : 'Send'}
          </Button>
        </form>
        {session.isError && (
          <Badge variant="destructive">Could not start a chat session for this page.</Badge>
        )}
      </CardContent>
    </Card>
  )
}
