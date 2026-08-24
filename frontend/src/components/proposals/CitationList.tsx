import { Link } from 'react-router-dom'
import { Badge } from '@/components/ui/badge'
import { useRefLink } from '@/hooks/use-ref-link'
import type { ChatCitation } from '@/api/proposals'

/** One citation as a small pill: ref id, resolved label, and — where a page
 * exists for the source object — a link to it. TASK.md: "the citations that
 * produced it, each linking back to the source object". */
function CitationPill({ citation }: { citation: ChatCitation }) {
  const { label, href } = useRefLink(
    citation.target_content_type_name,
    citation.target_object_id,
    citation.ref_id,
  )

  const body = (
    <>
      <span className="font-mono text-[10px] opacity-70">{citation.ref_id}</span>
      <span>{label}</span>
    </>
  )

  return (
    <Badge variant={href ? 'secondary' : 'outline'} className="h-auto gap-1.5 px-2 py-1" title={citation.quote || undefined}>
      {href ? (
        <Link to={href} className="flex items-center gap-1.5 hover:underline">
          {body}
        </Link>
      ) : (
        <span className="flex items-center gap-1.5">{body}</span>
      )}
    </Badge>
  )
}

export function CitationList({ citations }: { citations: ChatCitation[] }) {
  if (!citations.length) {
    return <p className="text-sm text-muted-foreground">No citations.</p>
  }
  return (
    <div className="flex flex-wrap gap-1.5">
      {citations.map((c) => (
        <CitationPill key={c.id} citation={c} />
      ))}
    </div>
  )
}
