# frontend-shell report

Scope: routing, layout, auth, generated client, dashboard, workflow detail, opportunity
register with filters, opportunity detail with score card. No review queue, no chat panel
(`frontend-review` owns those).

## Environment setup

- `.venv` created, `pip install -e '.[dev]'` — needed one fix (see Deviations).
- `frontend/node_modules` installed via `npm install --legacy-peer-deps` (needed because
  `shadcn@4.19.0`'s `cosmiconfig` peer pulls in a `typescript@6.0.3` devDependency that conflicts
  with `openapi-typescript`'s `^5.x` peer range — a pre-existing conflict in the committed
  `package.json`/lockfile, not something I introduced).
- `.env` copied from `.env.example`, `POSTGRES_PORT=5439` per my worktree assignment.
- `docker compose up -d` → Postgres healthy on 5439. `migrate` clean, `seed_demo` ran (6 patterns
  seeded; no workflows/opportunities seeded yet, since the design's ~6 workflows / FNOL depth
  seed data was Phase 0 scope, and Phase 0's `seed_demo` command already covers it — I didn't
  re-seed workflows, just ran the existing command).
- `make types` (spectacular → openapi-typescript) run against the live schema: as of this
  worktree, only `/api/auth/token/` and `/api/auth/token/refresh/` exist. No domain viewsets yet
  — `api` worktree owns those and hasn't merged. See "Seam: domain endpoints don't exist yet"
  below.

## What was built

**Auth** (`src/lib/auth.ts`, `src/lib/auth-context.tsx`, `src/lib/api-client.ts`)
- JWT access/refresh stored in `localStorage`. `auth.isAuthenticated()` decodes the JWT locally
  and checks `exp` — no network round-trip needed to gate routes.
- `openapi-fetch` client (`apiClient`) typed against the generated schema, with a middleware that
  attaches `Authorization: Bearer <access>` to every request and, on a 401, refreshes the access
  token once and retries the original request. A second `authedFetch` plain-fetch wrapper exists
  for the stubbed domain endpoints (see below) with the same attach/refresh-retry behaviour, since
  those aren't in the generated `paths` type yet and can't go through `apiClient`.
- `AuthProvider`/`useAuth()` — React context wrapping login/logout/`isAuthenticated`/`username`.
  `login()` calls `POST /api/auth/token/` via `apiClient`.
- `ProtectedRoute` — redirects to `/login` (preserving `location.state.from` for post-login
  redirect) when unauthenticated.

**Routing** (`src/App.tsx`, `src/routes/*`)
- `/login` (public), then everything else behind `ProtectedRoute` → `AppShell` (nav: Dashboard /
  Workflows / Opportunities, username, sign-out button) → `/` (Dashboard), `/workflows`,
  `/workflows/:id`, `/opportunities`, `/opportunities/:id`.

**TanStack Query** (`src/lib/query-client.ts`)
- `staleTime: 30s`, `gcTime: 5min`, `refetchOnWindowFocus: false`, retry twice except on
  401/403-shaped errors, no mutation retries. Query keys are per-hook in
  `src/hooks/use-domain-queries.ts`.

**Screens**
- `Dashboard` — workflow/opportunity counts, a "recommended to build" count filtered on
  `primary_recommendation === 'build_prototype'`, and a workflow list.
- `WorkflowList` — table of all workflows (name, business unit, status, volume/mo).
- `WorkflowDetail` — workflow header card, steps table, pain points list, opportunities list
  (each linking onward).
- `OpportunityRegister` — filter bar (business unit, status, value ≥, risk ≥, data readiness ≥ —
  design §10's filter set) driving a table of opportunities with their latest score's
  value/risk/data_readiness/primary_recommendation columns.
- `OpportunityDetail` — score card showing **all four components**, the primary recommendation,
  and **every entry in `matched_rule_ids`** (not just the primary) each with its reason pulled
  from `rationale[ruleId].reason` if present, plus the data-readiness input panel.

Every data-bearing screen goes through `QueryBoundary` (`src/components/QueryState.tsx`) for a
consistent loading-skeleton / error-message treatment.

## Seam: domain endpoints don't exist yet

The `api` worktree owns serializers/viewsets for `discovery`/`opportunities`/`prototypes`/
`patterns` and hasn't merged, so `make types` only generated auth. Per the brief ("code against
the generated types and stub the call"), I:

1. Hand-wrote `src/types/domain.ts` — TypeScript interfaces mirroring design §4 exactly
   (`Workflow`, `WorkflowStep`, `PainPoint`, `AutomationOpportunity`, `OpportunityScore`,
   `BusinessUnit`, `CursorPage<T>` wrapper for DRF cursor pagination).
2. Hand-wrote `src/api/domain.ts` — fetch functions guessing REST-conventional paths from a DRF
   router (`/api/workflows/`, `/api/workflow-steps/?workflow=`, `/api/pain-points/?workflow=`,
   `/api/opportunities/?business_unit=&status=&value=&risk=&data_readiness=&workflow=`,
   `/api/business-units/`). **These paths are a guess** — I do not know what `api` will actually
   name its routers or its filter query params. They currently 404 against the live backend
   (verified: `curl` against `/api/workflows/` after a valid login returns 404), and the UI
   surfaces that through `QueryBoundary`'s error state rather than crashing.
3. `src/hooks/use-domain-queries.ts` wraps these in `useQuery` hooks — this is the layer that
   screens actually import, so swapping the stub fetchers for the real generated client later is
   a one-file change plus deleting `src/types/domain.ts` in favour of `src/api/schema.d.ts`.

**When `api` merges**: run `make types`, delete `src/types/domain.ts`, rewrite
`src/api/domain.ts` to call `apiClient.GET(...)` against the real generated paths, and fix any
field-name mismatches the real serializers introduce (I do not know, for instance, whether
`business_unit_name`/`workflow_name`/`owner_name` denormalized fields will actually exist on the
list serializers, or whether `latest_score` will be embedded on `AutomationOpportunity` vs. a
separate `/scores/` lookup — I assumed embedding since design §4.2 says "latest row wins for
display" and nothing else in the design implies a client-side join).

## Deviations

1. **`pyproject.toml`** — `pip install -e '.[dev]'` failed with setuptools' flat-layout
   multi-package error (`backend/` and `frontend/` both look like top-level packages). Added
   `[tool.setuptools]\npackages = []` — this is a packaging-only change (no models, no app code),
   makes the editable install a dependency-only marker package, and doesn't affect how
   `pythonpath = ["backend"]` already makes tests/mypy resolve `config`/`common`/etc. Every other
   parallel worktree installing from this same `pyproject.toml` will hit the identical error;
   worth propagating this fix (or an equivalent) to `main` rather than each worktree re-deriving
   it independently.
2. **`npm install --legacy-peer-deps`** — see Environment setup above. Not a `package.json`
   change, just how the install was invoked. If another worktree's `npm install` fails the same
   way, this is why.
3. Added `openapi-fetch` as a new frontend dependency (typed client paired with
   `openapi-typescript`, which was already in the scaffold) and `input`/`label`/`select`/`table`/
   `separator`/`skeleton`/`tabs`/`dropdown-menu` via the shadcn CLI (`tabs`/`dropdown-menu` pulled
   in but currently unused — left in case `frontend-review` wants them, easy to prune otherwise).

## Not built (out of scope, per brief)

- No review queue, no diff view, no chat panel — `frontend-review`.
- No propose/accept/reject UI.
- Prototype lab / eval run screens — not this worktree's scope per the brief's screen list
  (dashboard, workflow, opportunity register/detail only).

## Verification

- `ruff check backend` — clean.
- `mypy` over `services/` — clean (untouched by this worktree).
- `makemigrations --check --dry-run` — **No changes detected** (no models touched).
- `pytest backend` — 45 passed (untouched by this worktree; same suite as Phase 0).
- `npm run typecheck` — clean.
- `npm run build` — clean, `dist/` produced.
- `npm run lint` (oxlint, not in the `make check` chain but checked anyway) — only pre-existing
  `only-export-components` fast-refresh warnings, same pattern shadcn's own generated files
  already have.
- Manual smoke test: ran the Django dev server + Vite dev server together, created a demo user in
  the `analyst` group, confirmed `POST /api/auth/token/` returns 200 with a real access/refresh
  pair through the Vite proxy, and confirmed the stubbed `/api/workflows/` correctly 404s (proving
  the seam behaves as documented rather than silently). **I could not visually drive the app in a
  real browser** — the `claude-in-chrome` extension was not connected in this sandboxed
  environment (`tabs_context_mcp` reported "Browser extension is not connected"). Typecheck +
  build + the curl-level smoke test are the verification I have; an actual click-through
  (login → dashboard → workflow detail → opportunity detail) has not been visually confirmed and
  should be done by a human or a session with browser access before this is called fully done.

## Things a neighbouring worktree will trip over

- `frontend-review` will want to extend `AppShell`'s nav and likely wants the same
  `QueryBoundary`/`authedFetch`/`useAuth` primitives — reuse them rather than duplicating.
- `api`'s serializer field names determine how much of `src/api/domain.ts` survives unchanged;
  see the Seam section above for my specific assumptions (embedded `latest_score`, denormalized
  `*_name` fields).
