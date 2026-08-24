import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'

/**
 * Placeholder route so `make dev` and `make check` have something to build
 * and render. Real screens are Phase 1 (see docs/plans/2026-08-24-phase-0-brief.md).
 */
export function DashboardPlaceholder() {
  return (
    <Card className="max-w-md">
      <CardHeader>
        <CardTitle>Phase 0 scaffold</CardTitle>
      </CardHeader>
      <CardContent className="flex items-center gap-2">
        <Badge variant="secondary">No screens yet</Badge>
        <span className="text-sm text-muted-foreground">Phase 1 builds the dashboard here.</span>
      </CardContent>
    </Card>
  )
}
