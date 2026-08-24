import { Outlet } from 'react-router-dom'

/**
 * Phase 0 scaffold only — no navigation, no screens. Phase 1 worktrees
 * (frontend-shell, frontend-review) build the real layout on top of this.
 */
export function AppShell() {
  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="border-b px-6 py-4">
        <h1 className="text-lg font-semibold">DiscoveryForge</h1>
      </header>
      <main className="p-6">
        <Outlet />
      </main>
    </div>
  )
}
