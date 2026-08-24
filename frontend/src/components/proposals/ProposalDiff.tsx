import { Badge } from '@/components/ui/badge'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { QueryLoading } from '@/components/QueryState'
import { useCurrentTargetObject } from '@/hooks/use-proposals'
import { fieldLabel, formatFieldValue } from '@/lib/proposal-format'
import type { ProposedAction } from '@/api/proposals'

/** Field-by-field before/after — never a raw JSON blob (TASK.md). For a
 * create there is no "current state" to diff against, so every payload field
 * renders as new. For an update, only the fields the proposal actually
 * touches are shown, each against the target's current value. */
export function ProposalDiff({ proposal }: { proposal: ProposedAction }) {
  const isCreate = proposal.action_type === 'create'
  const current = useCurrentTargetObject(
    isCreate ? null : proposal.target_content_type_name,
    isCreate ? null : proposal.target_object_id,
  )

  const payload = (proposal.payload && typeof proposal.payload === 'object'
    ? (proposal.payload as Record<string, unknown>)
    : {}) as Record<string, unknown>
  const keys = Object.keys(payload)

  if (!isCreate && current.isLoading) return <QueryLoading label="Loading current state…" />
  if (!isCreate && current.isError) {
    return (
      <p className="text-sm text-destructive">
        Could not load the current state of this record — it may have been deleted.
      </p>
    )
  }

  if (!keys.length) {
    return <p className="text-sm text-muted-foreground">This proposal has no payload fields.</p>
  }

  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Field</TableHead>
          {!isCreate && <TableHead>Current</TableHead>}
          <TableHead>{isCreate ? 'New value' : 'Proposed'}</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {keys.map((key) => {
          const after = payload[key]
          const before = isCreate ? undefined : current.data?.[key]
          const changed = isCreate || JSON.stringify(before) !== JSON.stringify(after)
          return (
            <TableRow key={key}>
              <TableCell className="align-top font-medium text-muted-foreground">
                {fieldLabel(key)}
              </TableCell>
              {!isCreate && (
                <TableCell className="align-top text-muted-foreground">
                  {formatFieldValue(key, before)}
                </TableCell>
              )}
              <TableCell className="align-top">
                {changed ? (
                  <Badge variant="secondary" className="h-auto whitespace-normal px-2 py-1 text-left">
                    {formatFieldValue(key, after)}
                  </Badge>
                ) : (
                  formatFieldValue(key, after)
                )}
              </TableCell>
            </TableRow>
          )
        })}
      </TableBody>
    </Table>
  )
}
