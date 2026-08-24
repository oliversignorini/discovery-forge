import { useState } from 'react'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { QueryBoundary } from '@/components/QueryState'
import { ProposalCard } from '@/components/proposals/ProposalCard'
import { useAuth } from '@/lib/auth-context'
import { useProposals } from '@/hooks/use-proposals'
import type { ProposedActionStatus } from '@/api/proposals'

const STATUS_TABS: { value: ProposedActionStatus | 'all'; label: string }[] = [
  { value: 'pending', label: 'Pending' },
  { value: 'accepted', label: 'Accepted' },
  { value: 'edited_accepted', label: 'Edited & accepted' },
  { value: 'rejected', label: 'Rejected' },
  { value: 'all', label: 'All' },
]

/**
 * The review queue — pending ProposedActions with a field-by-field diff,
 * the citations/rationale that produced them, and Accept / Edit-then-accept /
 * Reject (design §11, TASK.md). This is the screen the whole project exists
 * to demonstrate: it's the visible proof that no code path writes to the
 * database from an LLM response without passing through a human.
 */
export function ReviewQueue() {
  const [status, setStatus] = useState<ProposedActionStatus | 'all'>('pending')
  const { hasRole, roles } = useAuth()
  const proposals = useProposals(status === 'all' ? undefined : status)

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-1">
        <h1 className="text-xl font-semibold">Review queue</h1>
        <p className="text-sm text-muted-foreground">
          Every write the assistant proposes lands here first. Nothing is written to a domain
          record until a reviewer accepts it — see the citations behind each proposal before you
          decide.
        </p>
        {roles && !hasRole('reviewer', 'admin') && (
          <p className="text-sm text-amber-700 dark:text-amber-500">
            You're signed in as {hasRole('analyst') ? 'an analyst' : 'a user without a review role'} — you
            can see everything below, but accepting or rejecting is restricted to reviewers and admins.
          </p>
        )}
      </div>

      <Tabs value={status} onValueChange={(v) => setStatus(v as ProposedActionStatus | 'all')}>
        <TabsList>
          {STATUS_TABS.map((tab) => (
            <TabsTrigger key={tab.value} value={tab.value}>
              {tab.label}
            </TabsTrigger>
          ))}
        </TabsList>
      </Tabs>

      <QueryBoundary isLoading={proposals.isLoading} isError={proposals.isError} error={proposals.error}>
        {proposals.data?.length ? (
          <div className="flex flex-col gap-4">
            {proposals.data.map((proposal) => (
              <ProposalCard key={proposal.id} proposal={proposal} />
            ))}
          </div>
        ) : (
          <p className="text-sm text-muted-foreground">No proposals in this state.</p>
        )}
      </QueryBoundary>
    </div>
  )
}
