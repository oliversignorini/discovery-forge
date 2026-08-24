import { useEffect, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { MessageCircleIcon, XIcon } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { ChatPanel } from '@/components/chat/ChatPanel'
import { cn } from '@/lib/utils'
import { chatScopeForPath } from '@/lib/chat-scope'

const OPEN_STORAGE_KEY = 'discovery-forge:chat-open'

const SCOPE_LABELS: Record<string, string> = {
  global: 'Workspace',
  workflow: 'This workflow',
  opportunity: 'This opportunity',
  prototype: 'This prototype',
  evaluation: 'This evaluation',
}

/**
 * Floating chat launcher (TASK.md §4). A fixed circular button, bottom-right,
 * on every screen; opens a right-side drawer over the page without pushing
 * content. The drawer stays mounted at all times — only its visibility is
 * toggled with CSS — so the in-flight SSE stream and draft state inside
 * ChatPanel survive close/reopen and route changes.
 */
export function ChatWidget() {
  const location = useLocation()
  const scope = chatScopeForPath(location.pathname)

  const [open, setOpen] = useState(() => {
    try {
      return sessionStorage.getItem(OPEN_STORAGE_KEY) === '1'
    } catch {
      return false
    }
  })

  useEffect(() => {
    try {
      sessionStorage.setItem(OPEN_STORAGE_KEY, open ? '1' : '0')
    } catch {
      // sessionStorage unavailable (private browsing, etc.) — open state just
      // won't persist across navigation; not worth failing the toggle over.
    }
  }, [open])

  const scopeLabel = SCOPE_LABELS[scope.contextType] ?? 'Workspace'

  return (
    <>
      {/* Hidden (not just visually covered) once the drawer is open — its own
          header close button takes over, so the two controls never overlap. */}
      {!open && (
        <Button
          type="button"
          onClick={() => setOpen(true)}
          aria-label="Open assistant"
          className="fixed right-6 bottom-6 z-40 size-14 rounded-full p-0 shadow-lg"
        >
          <MessageCircleIcon className="size-6" />
        </Button>
      )}

      <div
        role="dialog"
        aria-label="Assistant"
        aria-hidden={!open}
        className={cn(
          'fixed inset-y-0 right-0 z-30 flex w-full flex-col border-l border-border bg-card shadow-xl transition-transform duration-200 sm:w-96',
          open ? 'translate-x-0' : 'translate-x-full pointer-events-none',
        )}
      >
        <div className="flex items-center justify-between border-b border-border px-4 py-3">
          <div>
            <p className="text-sm font-semibold">Assistant</p>
            <p className="text-xs text-muted-foreground">Context: {scopeLabel}</p>
          </div>
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            onClick={() => setOpen(false)}
            aria-label="Close assistant"
          >
            <XIcon />
          </Button>
        </div>
        <div className="min-h-0 flex-1">
          <ChatPanel
            key={`${scope.contextType}:${scope.contextId ?? 'null'}`}
            contextType={scope.contextType}
            contextId={scope.contextId}
          />
        </div>
      </div>
    </>
  )
}
