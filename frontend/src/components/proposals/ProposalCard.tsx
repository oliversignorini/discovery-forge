import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Separator } from '@/components/ui/separator'
import { Textarea } from '@/components/ui/textarea'
import { QueryError } from '@/components/QueryState'
import { CitationList } from '@/components/proposals/CitationList'
import { ProposalDiff } from '@/components/proposals/ProposalDiff'
import { ProposalPayloadEditor } from '@/components/proposals/ProposalPayloadEditor'
import { useAuth } from '@/lib/auth-context'
import { useRefLink } from '@/hooks/use-ref-link'
import { useAcceptProposal, useRejectProposal } from '@/hooks/use-proposals'
import { ProposalApiError, type ProposedAction } from '@/api/proposals'
import { contentTypeLabel } from '@/api/refs'

const STATUS_VARIANTS: Record<ProposedAction['status'], 'secondary' | 'default' | 'outline' | 'destructive'> = {
  pending: 'secondary',
  accepted: 'default',
  edited_accepted: 'default',
  rejected: 'destructive',
}

function describeApiError(error: unknown): { title: string; detail?: string } {
  if (error instanceof ProposalApiError) {
    const body = error.body as Record<string, unknown> | undefined
    if (error.status === 403) {
      return {
        title: 'Refused: reviewer or admin required.',
        detail:
          typeof body?.detail === 'string'
            ? body.detail
            : 'Your account does not have permission to accept or reject proposals. Sign in as demo.reviewer or an admin.',
      }
    }
    if (error.status === 409) {
      const currentUpdatedAt = body?.current_updated_at
      return {
        title: 'Conflict: the target changed since this proposal was made.',
        detail:
          typeof currentUpdatedAt === 'string'
            ? `Current record was last updated ${new Date(currentUpdatedAt).toLocaleString()}. Review the current state before deciding — accepting would silently overwrite a newer change, so it was refused.`
            : 'The underlying record changed after this proposal was made. Review the current state before deciding.',
      }
    }
    if (error.status === 400) {
      const errors = body && typeof body === 'object' ? (body as { errors?: Record<string, string[]> }).errors : undefined
      if (errors) {
        const lines = Object.entries(errors).map(([field, msgs]) => `${field}: ${msgs.join(' ')}`)
        return { title: 'Validation failed.', detail: lines.join(' · ') }
      }
      return { title: 'This proposal can no longer be actioned.', detail: 'It may have already been accepted or rejected.' }
    }
    return { title: 'Something went wrong.', detail: error.message }
  }
  if (error instanceof Error) return { title: 'Something went wrong.', detail: error.message }
  return { title: 'Something went wrong.' }
}

export function ProposalCard({ proposal }: { proposal: ProposedAction }) {
  const { hasRole } = useAuth()
  const isReviewer = hasRole('reviewer', 'admin')
  const isPending = proposal.status === 'pending'

  const [editing, setEditing] = useState(false)
  const [editedPayload, setEditedPayload] = useState<Record<string, unknown> | null>(null)
  const [rejectRationale, setRejectRationale] = useState('')
  const [showReject, setShowReject] = useState(false)

  const accept = useAcceptProposal(proposal)
  const reject = useRejectProposal(proposal)

  const targetLink = useRefLink(
    proposal.action_type === 'create' ? proposal.applied_content_type_name : proposal.target_content_type_name,
    proposal.action_type === 'create' ? proposal.applied_object_id : proposal.target_object_id,
  )
  const parentLink = useRefLink(proposal.parent_content_type_name, proposal.parent_object_id)

  const typeLabel = contentTypeLabel(proposal.target_content_type_name)

  function startEdit() {
    setEditedPayload({ ...((proposal.payload as Record<string, unknown>) ?? {}) })
    setEditing(true)
  }

  function handleAccept() {
    accept.mutate(undefined)
  }

  function handleAcceptEdited() {
    if (editedPayload) accept.mutate(editedPayload)
  }

  function handleReject() {
    reject.mutate(rejectRationale)
  }

  const acceptError = accept.error ? describeApiError(accept.error) : null
  const rejectError = reject.error ? describeApiError(reject.error) : null

  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3">
        <div className="flex flex-col gap-1">
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant={proposal.action_type === 'create' ? 'default' : 'outline'}>
              {proposal.action_type === 'create' ? 'Create' : 'Update'}
            </Badge>
            <CardTitle className="text-base">{typeLabel}</CardTitle>
            <Badge variant={STATUS_VARIANTS[proposal.status]}>{proposal.status.replace('_', ' ')}</Badge>
          </div>
          <p className="text-xs text-muted-foreground">
            Proposed {new Date(proposal.created_at).toLocaleString()}
            {targetLink.href && (
              <>
                {' · '}
                <Link to={targetLink.href} className="hover:underline">
                  View {targetLink.label.toLowerCase()}
                </Link>
              </>
            )}
            {proposal.action_type === 'create' && parentLink.href && (
              <>
                {' · '}
                <span>under </span>
                <Link to={parentLink.href} className="hover:underline">
                  {parentLink.label}
                </Link>
              </>
            )}
          </p>
          {!isReviewer && isPending && (
            <p className="text-xs text-amber-700 dark:text-amber-500">
              You're signed in without reviewer/admin access — you can view this proposal but accepting or
              rejecting it will be refused.
            </p>
          )}
        </div>
        {proposal.status !== 'pending' && proposal.reviewed_by && (
          <p className="text-xs text-muted-foreground">
            Reviewed {proposal.reviewed_at ? new Date(proposal.reviewed_at).toLocaleString() : ''}
          </p>
        )}
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {proposal.rationale && (
          <div>
            <p className="mb-1 text-xs font-medium text-muted-foreground">Rationale</p>
            <p className="text-sm">{proposal.rationale}</p>
          </div>
        )}

        <div>
          <p className="mb-1 text-xs font-medium text-muted-foreground">Citations</p>
          <CitationList citations={proposal.citations} />
        </div>

        <Separator />

        <div>
          <p className="mb-2 text-xs font-medium text-muted-foreground">
            {proposal.action_type === 'create' ? 'Proposed new record' : 'Proposed change'}
          </p>
          {editing ? (
            <ProposalPayloadEditor payload={editedPayload ?? {}} onChange={setEditedPayload} />
          ) : (
            <ProposalDiff proposal={proposal} />
          )}
        </div>

        {isPending && (
          <>
            <Separator />
            {acceptError && <QueryError message={`${acceptError.title} ${acceptError.detail ?? ''}`.trim()} />}
            {rejectError && <QueryError message={`${rejectError.title} ${rejectError.detail ?? ''}`.trim()} />}

            {showReject ? (
              <div className="flex flex-col gap-2">
                <Textarea
                  placeholder="Reason for rejecting (optional)"
                  value={rejectRationale}
                  onChange={(e) => setRejectRationale(e.target.value)}
                />
                <div className="flex gap-2">
                  <Button variant="destructive" disabled={reject.isPending} onClick={handleReject}>
                    {reject.isPending ? 'Rejecting…' : 'Confirm reject'}
                  </Button>
                  <Button variant="outline" onClick={() => setShowReject(false)}>
                    Cancel
                  </Button>
                </div>
              </div>
            ) : editing ? (
              <div className="flex gap-2">
                <Button disabled={accept.isPending} onClick={handleAcceptEdited}>
                  {accept.isPending ? 'Saving…' : 'Save and accept'}
                </Button>
                <Button variant="outline" onClick={() => setEditing(false)}>
                  Cancel edit
                </Button>
              </div>
            ) : (
              <div className="flex flex-wrap gap-2">
                <Button disabled={accept.isPending} onClick={handleAccept}>
                  {accept.isPending ? 'Accepting…' : 'Accept'}
                </Button>
                <Button variant="outline" onClick={startEdit}>
                  Edit then accept
                </Button>
                <Button variant="outline" className="text-destructive" onClick={() => setShowReject(true)}>
                  Reject
                </Button>
              </div>
            )}
          </>
        )}
      </CardContent>
    </Card>
  )
}
