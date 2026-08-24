import { Fragment, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Badge } from '@/components/ui/badge'
import { useRefLink } from '@/hooks/use-ref-link'
import type { ChatCitation } from '@/api/proposals'

// Mirrors assistant/services/citations.py's REF_ID_PATTERN exactly — the ref
// ids the system prompt tells the model to emit inline, e.g. "[wf:12:step:3]".
const REF_ID_PATTERN = /\[((?:[a-z_]+:\d+)(?::[a-z_]+:\d+)*)\]/g

function CitationToken({ refId, citation }: { refId: string; citation: ChatCitation | undefined }) {
  const { label, href } = useRefLink(
    citation?.target_content_type_name,
    citation?.target_object_id,
    citation?.ref_id,
  )

  if (!citation) {
    // design §5: a ref id the model emitted that was never in the context
    // window is a hallucinated citation — dropped server-side, not stored.
    // Surfacing it here (rather than silently rendering plain text) is the
    // point: grounding failure should be visible, not a vibe.
    return (
      <Badge
        variant="destructive"
        className="mx-0.5 h-auto px-1.5 py-0 align-baseline text-[10px]"
        title="This reference was not found in the assistant's context — it may be hallucinated."
      >
        unverified: {refId}
      </Badge>
    )
  }

  const body = (
    <Badge variant="secondary" className="mx-0.5 h-auto px-1.5 py-0 align-baseline text-[10px]" title={label}>
      {refId}
    </Badge>
  )
  return href ? (
    <Link to={href} className="no-underline">
      {body}
    </Link>
  ) : (
    body
  )
}

/**
 * Renders assistant text with inline citation ref ids (`[wf:12]`) swapped for
 * clickable badges, and any ref id absent from the resolved citation list —
 * a hallucinated/uncited claim — visibly flagged instead of rendered as plain
 * text (TASK.md: "Uncited claims should be visibly marked as such — the
 * design treats that as a feature, not a defect").
 */
export function ChatMessageBody({ content, citations }: { content: string; citations: ChatCitation[] }) {
  const byRefId = new Map(citations.map((c) => [c.ref_id, c]))
  const parts: ReactNode[] = []
  let lastIndex = 0
  let match: RegExpExecArray | null

  // Fresh RegExp instance per render — REF_ID_PATTERN is a module-level
  // const, and mutating its shared .lastIndex would corrupt any exec() call
  // that interrupts this one (e.g. concurrent renders).
  const pattern = new RegExp(REF_ID_PATTERN)
  while ((match = pattern.exec(content)) !== null) {
    if (match.index > lastIndex) {
      parts.push(<Fragment key={`t${lastIndex}`}>{content.slice(lastIndex, match.index)}</Fragment>)
    }
    const refId = match[1]
    parts.push(<CitationToken key={`c${match.index}`} refId={refId} citation={byRefId.get(refId)} />)
    lastIndex = match.index + match[0].length
  }
  if (lastIndex < content.length) {
    parts.push(<Fragment key={`t${lastIndex}`}>{content.slice(lastIndex)}</Fragment>)
  }

  return <p className="whitespace-pre-wrap text-sm">{parts}</p>
}
