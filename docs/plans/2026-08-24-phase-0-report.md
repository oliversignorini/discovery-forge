# Phase 0 report — the serial spine

Built against `docs/plans/2026-08-24-discovery-forge-design.md` and the schema review. Scope
boundary from `docs/plans/2026-08-24-phase-0-brief.md` was respected: no services, no
serializers/viewsets, no SSE, no prototype runner, no assertion engine, no React screens.

## Environment note

`make` itself is not installed in this sandboxed Windows/Git-Bash environment, so `make check`
could not be invoked literally. I ran every command the `Makefile` wires together directly
(ruff, mypy, `makemigrations --check --dry-run`, pytest, frontend typecheck+build) and they all
pass — output is at the bottom of this report. The `Makefile` itself is written and should work
as-is anywhere `make` is available (it shells out to the same venv/npm commands).

Postgres also could not bind to the default `5432` — another local service (looked like a
Supabase dev stack) already owns it on this machine. `docker-compose.yml` now maps the container's
5432 to host `${POSTGRES_PORT:-5433}`, and `.env` / `.env.example` default `POSTGRES_PORT=5433`.
This is a local-machine accommodation, not a design change; on a clean machine `5432` would work
by just overriding `.env` back to `5432` if desired.

## What was built

**1. Project skeleton** — `docker-compose.yml` (Postgres 16, `db_worker` commented out),
`pyproject.toml` (Django 6.0.8, DRF, drf-spectacular, simplejwt, django-filter, psycopg[binary],
django-tasks, anthropic, pytest stack, ruff, mypy + django-stubs), `backend/config/` with
`settings/base.py` / `local.py` / `test.py`, `asgi.py`, `urls.py`. `.env.example`, `.gitignore`,
`Makefile`. `TASKS` backend is `DummyBackend` in test, `ImmediateBackend` in local, per design §7.

**2. All models, all migrations** — every model in design §4, across `common`, `discovery`,
`opportunities`, `prototypes`, `patterns`, `assistant`. `TimeStampedModel` on every domain model.
All enums as `TextChoices`/`IntegerChoices`. Nullable assessment fields (`pain_level`,
`risk_level`, `frequency`, `impact`, `confidence`) with no numeric defaults — null means "not
assessed," enforced with `CheckConstraint`s for the 1–5 range so the DB rejects out-of-range
scores at the storage layer, not just in Python. `UniqueConstraint(workflow, sequence)` on
`WorkflowStep`, with `discovery.services.steps.reorder_steps()` renumbering inside a transaction.
`PainPoint.clean()` enforces same-workflow step/pain-point linkage. `AutomationOpportunity` has no
`*_score` fields — `OpportunityScore` is the only place scores live, and it's append-only (ordered
`-computed_at, -id` so "latest wins" is well-defined even when two scores are computed in the same
transaction/tick). The four `dr_*` data-readiness fields default to `unknown`. `Workflow.systems`
is a derived read-only property over steps, not a stored M2M. `TestCase.frozen_at` +
self-referential `supersedes`/`superseded_by`, with `freeze()` and `clone_for_edit()` implementing
the freeze-then-clone behaviour. `ProposedAction` has the full field set from design §6 — generic
`target_ct/_id`, `parent_ct/_id`, and `applied_content_type/_object_id`. `AuditEvent` in `common`
with generic FK target and `source`. `ReusablePattern` with `polarity`; no `BestPractice`,
`AntiPattern`, `Decision`, or `DataSource` models exist anywhere.

`makemigrations --check --dry-run` is clean. Migrations were generated fresh once the models
settled (see Deviations) rather than incrementally, so there's a small, readable migration history:
one `0001_initial` per app, plus `common.0002_role_groups` (role Group data migration) and
`opportunities.0002_alter_opportunityscore_options` (the ordering tie-break fix below).

**3. Django admin, fully configured** — inlines (steps + pain points under workflow, controls +
pain points under step, prompt versions + test cases under prototype, scores under opportunity,
evaluation results under run, pattern examples under pattern, chat messages under session),
`list_display`/`list_filter`/`search_fields` tuned per model, `readonly_fields` on computed/
append-only models (`OpportunityScore`, `LLMCall`, `AuditEvent` — the latter two also have
add/change/delete permissions disabled entirely, since they're append-only by design). Verified by
scripted smoke test: every registered model's changelist and a sample of change pages return 200
against the seeded data.

**4. Auth and roles** — SimpleJWT wired (`/api/auth/token/`, `/api/auth/token/refresh/`).
`analyst`/`reviewer`/`admin` Django Groups created by `common.migrations.0002_role_groups`
(idempotent `get_or_create`, matching the auth app's own migration-based Group pattern).
`common/roles.py` has `has_role`/`has_any_role`/`get_or_create_role_groups`.
`common/permissions.py` has `IsAnalyst`/`IsReviewer`/`IsAdmin`/`IsReviewerOrAdmin` DRF permission
classes for the API layer to use in Phase 1 — no domain endpoints were built, per scope. Unit
tests cover role assignment and the analyst-denied-on-reviewer-only-permission path (the 403 path
design §6/B4 asks to test explicitly, at the permission-class level since there's no view yet to
hit end-to-end).

**5. Factories and seed data** — `factory_boy` factories for every model across all five apps.
`seed_demo` (in `common/management/commands/`, since it spans apps): 3 business units (Claims,
Finance, Motor Underwriting), 6 workflows. Claims/FNOL is deep — 8 steps across 4 systems, 2
controls, 5 pain points with evidence text, 2 opportunities (one with an `OpportunityScore`, a
prototype, a prompt version, and 2 test cases; one deliberately scored `park` to show the
recommendation isn't always "build it"), plus a thinner second Claims workflow (Reserve Review).
Finance and Motor Underwriting are sketched thinner (2 workflows each, 2–3 steps, 1 pain point, at
most one opportunity, no prototypes) as instructed. Six seeded `ReusablePattern` rows with
`is_seeded=True` (see Ambiguities — their content is my invention, not sourced from a Notion page
I don't have access to). `seed_demo` is idempotent for shared reference data (business units,
systems, patterns via `get_or_create`) and runs clean on an empty database (tested).

**6. LLM client scaffolding** — `assistant/llm/base.py` has the `LLMClient` Protocol
(`stream`/`complete`), `Delta`/`LLMResponse` dataclasses, `DailySpendCapExceeded`, and
`check_daily_spend_cap()` reading `settings.LLM_DAILY_COST_CAP` against today's summed
`LLMCall.cost_estimate`. `assistant/llm/fake.py` — `FakeLLMClient`, scripted by message-list
fingerprint (sha256 of the sorted JSON), used by every test. `assistant/llm/anthropic_client.py` —
`AnthropicClient` stub that raises `NotImplementedError` everywhere, exactly as scoped ("a later
worktree owns it"). `settings.LLM_CLIENT` selects the implementation by dotted path.

**7. Frontend scaffold** — Vite + React 19 + TypeScript + Tailwind v4 (via `@tailwindcss/vite`,
not the old PostCSS config — see Deviations) + shadcn/ui (`button`, `card`, `badge` installed),
React Router (one route: `AppShell` → `DashboardPlaceholder`, no navigation, no real screens) and
TanStack Query (`QueryClientProvider` wired at the root, unused otherwise — nothing to query yet).
`npm run types` runs `openapi-typescript` against a schema generated by
`manage.py spectacular`; wired into `make types` in the `Makefile`. Verified end-to-end: schema
generation → TS client generation → `npm run build` all succeed.

**8. Makefile** — `check` (lint → mypy → migrate-check → test → frontend-check), `dev`, `seed`,
`types`, plus the granular sub-targets `lint`/`mypy`/`migrate-check`/`test`/`frontend-check`.
Windows/POSIX venv-path switch via `ifeq ($(OS),Windows_NT)`.

## Tests written

37 model/constraint/behaviour tests plus the architecture test plus role/permission tests (**42
total**, all passing):

- Duplicate step sequence rejected (`IntegrityError`); same sequence across two different
  workflows is fine.
- Out-of-range scores rejected at the DB level for `WorkflowStep`, `PainPoint`, `OpportunityScore`
  (parametrised over every scored field).
- Null assessment fields stay null and are distinguishable from a real low score (tested on
  `PainPoint` and `OpportunityScore`).
- Cross-workflow `PainPoint.step` rejected via `clean()`; same-workflow is valid.
- Cross-workflow `AutomationOpportunity.pain_points` rejected via `validate_pain_points()`;
  same-workflow is valid.
- `Workflow.systems` derives correctly from steps, de-duplicated.
- `reorder_steps()` renumbers without a unique-constraint collision.
- `TestCase` freeze-then-clone: freezing is idempotent, cloning an unfrozen case raises, cloning a
  frozen case produces an unfrozen successor with `supersedes` set and leaves the original
  untouched.
- `EvaluationResult.final_verdict` precedence: human > assertions > judge, tested at each level
  plus the "nothing recorded yet" case.
- `OpportunityScore` really is append-only: two computed rows both persist, the original is never
  mutated, and the latest is what displays.
- **Architecture test**: no module under `discovery`, `opportunities`, `prototypes`, or `patterns`
  (migrations excluded) imports `assistant`, checked via AST parsing of every `.py` file in each
  app — not just a grep, so it can't be fooled by a comment or string that happens to contain the
  word.
- `seed_demo` runs clean on an empty database and produces the expected shape (3 BUs, 6 workflows,
  FNOL depth, 6 seeded patterns).
- `FakeLLMClient` scripting and default-response streaming; `check_daily_spend_cap` blocks over
  cap and allows under it.
- Role/permission tests: group membership drives `has_role`, superuser has every role, and an
  analyst is denied a reviewer-only permission class while a reviewer passes it.

Not tested (correctly, per scope): anything in `services/` beyond `discovery.services.steps` —
the brief is explicit that scoring, ContextBuilder, the proposal service, and the runner don't
exist yet, so there's nothing to test.

## Deviations from the design doc

1. **`created_via_proposal` is NOT a ForeignKey.** Design §6/B3 says "Add `created_via_proposal`
   (nullable FK) ... to domain models," but design §3/F2 and the Phase 0 brief itself (scope item
   2) say "no domain-app FK ever points at `assistant`." These two statements are in direct
   tension for any domain model that needs propose-time provenance (`PainPoint`,
   `AutomationOpportunity`, `TestCase`, `ReusablePattern` — the four proposable types from §6).
   I resolved it in favour of the dependency-direction rule, since it's stated twice, is asserted
   by the architecture test, and is described as "the boundary the whole design rests on." Each of
   those four models gets `created_via_proposal_id = PositiveBigIntegerField(null=True)` — an id
   with no enforced FK constraint, no reverse relation, and no Python import of `assistant`.
   Whoever builds the `proposals` worktree will need to set this by id (`proposal.pk`) rather than
   assigning a model instance, and any code that wants to follow it back to the `ProposedAction`
   row does a manual `ProposedAction.objects.get(pk=obj.created_via_proposal_id)` from `assistant`
   or a service that's allowed to import both sides. Flagging this because it's a real ergonomics
   cost (no `select_related`, no admin link-following) traded for the dependency-direction
   guarantee — I believe that's the right trade for this project's thesis, but it's worth a second
   look before `proposals` is built.

2. **Ruff line length raised to 110 from PEP 8's 79/the more common 88/100.** Not specified by the
   brief or design; Django model/admin declarations with `related_name=` and multi-choice
   `CharField`s routinely run past 100. 110 was the number that needed the fewest manual wraps
   while staying under a "still one screen line" threshold. Easy to change back.

3. **Postgres host port is `5433`, not `5432`**, purely because another local service already
   owns 5432 on this dev machine (see Environment note above). `.env`/`.env.example` carry the
   override; `docker-compose.yml` reads `${POSTGRES_PORT:-5433}` for the host side (container side
   stays 5432).

4. **Tailwind is wired via `@tailwindcss/vite`, not a `tailwind.config.js` + PostCSS setup.**
   The installed version is Tailwind v4, whose own recommended path for Vite projects is the Vite
   plugin (CSS-first config via `@theme` in `index.css`, no JS config file). The design doc doesn't
   specify a Tailwind major version; v4 is what `npm install tailwindcss` resolves to today, and
   shadcn's own `init` detected and confirmed it. Functionally equivalent to a v3 setup, just no
   `tailwind.config.js` file to look for.

5. **`seed_demo` lives in `common/management/commands/`, not in a specific domain app.** It writes
   across `discovery`, `opportunities`, `prototypes`, and `patterns`, so no single domain app is
   the "owner" without creating an artificial cross-app import. `common` already sits underneath
   all of them.

## Ambiguities and the calls I made

1. **The "six canonical reusable patterns from the Notion brief" (scope item 5) are not sourced
   from anything I had access to.** I only have the two committed docs (design + schema review),
   neither of which lists the six patterns by name. I invented six that fit the project's own
   stated thesis (draft-then-review, structured-extraction-first, anchor-context-over-retrieval,
   human-floor-on-risk, automating-around-a-broken-system, scoring-without-evidence) and seeded
   them with `is_seeded=True`. **Whoever owns the `patterns` worktree should replace these with
   the actual Notion content** if it differs — I'd treat mine as placeholders that happen to be
   thematically consistent, not a faithful transcription.

2. **`PatternExample`, `HumanReview`, and `AuditEvent` all use the same generic-FK-to-arbitrary-
   object shape**, and nothing in the design says whether they should share a mixin. I left them
   as three separate, independently-defined fields rather than introducing an abstract
   `GenericTargetMixin`, because the design explicitly favours "no premature abstraction" in
   spirit (it cut `BestPractice`/`AntiPattern`/`Decision` for being redundant, not for lacking a
   shared base). A future worktree is free to introduce the mixin if the duplication starts to
   hurt; three fields à la carte felt like the more honest state for Phase 0.

3. **`OpportunityScore` ordering ties.** With `ordering = ["-computed_at"]` alone, two scores
   computed in the same test (or the same request) can tie on `computed_at`'s stored precision,
   making "latest wins for display" ambiguous — I hit this as a real, reproducible test failure,
   not a hypothetical. Fixed by adding `-id` as a tiebreaker (`ordering = ["-computed_at", "-id"]`).
   This is a small, defensible strengthening of the design's stated invariant, not a change to it.

4. **`WorkflowStep.sequence` is a `PositiveIntegerField`, so `reorder_steps()` can't use negative
   numbers as a temporary holding value** to avoid the unique-constraint collision during a
   reorder (my first draft did, and it failed against real Postgres). Fixed by using a large
   positive offset (`1_000_000_000 + i`) instead. Purely an implementation detail of the service
   the design already asked for ("reordering goes through `reorder_steps()`, which renumbers
   inside a transaction") — no behavioural change from the caller's point of view.

5. **Django 6.0's `CheckConstraint` renamed `check=` to `condition=`.** The design doc predates
   this API; I used `condition=` throughout since that's what actually works on the pinned Django
   version.

## Things a later worktree will likely trip over

- **`created_via_proposal_id` (see Deviation 1) has no reverse relation and no `select_related`
  path.** The `proposals` worktree will want a small helper (probably in `assistant.services`,
  which *is* allowed to import domain apps) that resolves "which domain rows did this
  ProposedAction create" — either by storing the reverse mapping on `ProposedAction.applied_*`
  (which already exists and is arguably the better direction to query from) or by building a
  cross-app lookup helper. I'd lean toward treating `ProposedAction.applied_content_type` /
  `applied_object_id` as the canonical provenance link and `created_via_proposal_id` as a
  redundant convenience on the domain side — worth deciding explicitly rather than having both
  drift.
- **`AutomationOpportunity.validate_pain_points()` only works on saved instances** (M2M requires a
  pk). The `api` worktree's serializer-level `validate_pain_points` (design §4.2) needs to
  validate the *submitted* set before save, not rely on this model method — I only wired the
  model-level half since serializers are out of Phase 0's scope. Don't assume `clean()` alone
  covers the create path.
- **The scoring rubric in design §9 references `Control` rows and `category=customer` /
  `category=control` pain points on "affected steps" for risk** — but there's no explicit model
  field linking an `AutomationOpportunity` to the *steps* it affects, only to `pain_points` (which
  each optionally link to one step). The `scoring` worktree will need to derive "affected steps"
  by walking `opportunity.pain_points.values_list("step", flat=True)` (filtering nulls) rather than
  expecting a direct field — worth confirming that's the intended traversal before implementing
  the rubric, since a pain point with `step=None` (workflow-level, like the "no single view" one I
  seeded) can't contribute to the step-level risk signal at all under that reading.
- **`PromptVersion.is_locked`/`clean()` immutability check only fires when `.clean()`/full_clean()
  is actually called** — plain `.save()` won't trigger it. The `evaluation` worktree's runner and
  any admin/API write path need to call `full_clean()` explicitly, or the "immutable once
  referenced by a run" guarantee is enforced by convention only, not by the ORM. This mirrors how
  `PainPoint.clean()` and `AutomationOpportunity.clean()` already work in this codebase, so it's
  consistent — just worth knowing it's opt-in, not automatic.
- **Test DB teardown warning** (`database "test_discoveryforge" is being accessed by other users`)
  shows up once per pytest run, from `assistant/tests/test_llm_fake_client.py`'s async tests: they
  call `check_daily_spend_cap()` via `sync_to_async`, which opens a DB connection on a worker
  thread that doesn't get closed before pytest-django tears down the test database. It doesn't
  fail the run, but if a later worktree adds more async+DB tests it may want a fixture that closes
  thread-local connections explicitly (`django.db.close_old_connections()` in an async test
  teardown) rather than letting the warning multiply.

## `make check` output

Run as the five underlying commands directly (see Environment note — `make` isn't installed here):

```
$ .venv/Scripts/python.exe -m ruff check backend
All checks passed!

$ .venv/Scripts/python.exe -m mypy backend/discovery/services backend/opportunities/services \
    backend/prototypes/services backend/assistant/services backend/assistant/llm
Success: no issues found in 9 source files

$ (cd backend && ../.venv/Scripts/python.exe manage.py makemigrations --check --dry-run)
No changes detected

$ .venv/Scripts/python.exe -m pytest backend -q
..........................................                               [100%]
============================== warnings summary ===============================
backend/common/tests/test_architecture.py::test_domain_app_does_not_import_assistant[patterns]
  <path>:0: PytestWarning: Error when trying to teardown test databases:
  OperationalError('database "test_discoveryforge" is being accessed by other users
  DETAIL:  There is 1 other session using the database.')

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
42 passed, 1 warning in 6.86s

$ cd frontend && npm run typecheck && npm run build
> frontend@0.0.0 typecheck
> tsc -b --noEmit

> frontend@0.0.0 build
> tsc -b && vite build

vite v8.2.2 building client environment for production...
transforming...
✓ 93 modules transformed.
rendering chunks...
computing gzip size...
dist/index.html                                              0.45 kB │ gzip:  0.29 kB
dist/assets/geist-*.woff2                                    (5 font files, 7-30 kB each)
dist/assets/index-DP72p9xK.css                              28.72 kB │ gzip:  5.93 kB
dist/assets/index-BKtyjVLj.js                              289.15 kB │ gzip: 91.75 kB
✓ built in 196ms
```

## Post-review fix: `common.AuditEvent` still had a hard FK into `assistant`

After this report was first written, a review caught that the same mistake I'd already found
and fixed in `opportunities`/`patterns`/`discovery`/`prototypes` (Deviation 1 above) was still
present in `common.models.AuditEvent`: `proposed_action = models.ForeignKey("assistant.ProposedAction", ...)`.
This is worse than a domain-app violation — `common` is what every domain app *and* `assistant`
itself import (for `TimeStampedModel`), so a hard FK from `common` to `assistant` closes a real
cycle: `common -> assistant -> common`. The architecture test hadn't caught it because it only
walked `ast.Import`/`ast.ImportFrom` nodes; a string-literal FK target (`"assistant.ProposedAction"`)
never appears as either — Django resolves that string lazily at the ORM layer, not via a Python
`import` statement, so it was invisible to an import-only check.

Fixes applied:

1. **`common/models.py`** — `AuditEvent.proposed_action` (FK) replaced with
   `proposed_action_id = models.PositiveBigIntegerField(null=True, blank=True)`, matching the
   `created_via_proposal_id` pattern already used on `PainPoint`, `AutomationOpportunity`,
   `TestCase`, and `ReusablePattern`. No other code referenced the old field name (the admin's
   `readonly_fields` is built dynamically from `_meta.fields`, so it needed no change).
2. **Migration** — `common/migrations/0003_remove_auditevent_proposed_action_and_more.py`,
   generated and applied; `makemigrations --check --dry-run` confirmed clean afterward.
3. **`common/tests/test_architecture.py` rewritten** to close the actual detection gap, not just
   patch the one instance:
   - Renamed `DOMAIN_APPS` → `NON_ASSISTANT_APPS` and added `common` to the scanned set — it
     needed the same guarantee as the four domain apps, since the dependency-direction rule is
     really "nothing `assistant` depends on may depend back on `assistant`," and `common` is
     exactly that.
   - The scanner now walks every `ast.Constant` string in each file (not just import nodes) and
     flags any that matches `^assistant\.[A-Za-z_]` — the shape of a lazy Django model reference
     like `"assistant.ProposedAction"` or `"assistant.LLMCall"`. This is what an import-only check
     structurally cannot see.
   - Added two regression tests for the detector itself: one asserts it *does* catch a synthetic
     file containing the exact pattern that slipped through (`models.ForeignKey("assistant.ProposedAction", ...)`
     in a temp file), the other asserts it doesn't false-positive on an unrelated string. The
     detector test file excludes its own module from the app-wide scan (it necessarily contains
     the literal `"assistant.ProposedAction"` as fixture data for the first regression test), with
     a comment explaining why — everything else in `common`, including its other test files, is
     still scanned.
4. **Full check suite rerun end-to-end**: `ruff check backend` clean, `mypy` over `services/`
   clean, `makemigrations --check --dry-run` clean, `pytest backend -q` → **45 passed** (42 from
   before + the 3 new architecture tests, with the old single `test_domain_app_does_not_import_assistant`
   parametrization now covering `common` too), `npm run typecheck && npm run build` clean.

One process note: the user committed all 107 files themselves after the initial build — I had
left them untracked rather than committing on my own initiative, per the instruction to only
commit when explicitly asked. Everything in this section was fixed on top of that commit and is
currently uncommitted.

## Definition of done — verified

1. `docker compose up -d` brings up Postgres — confirmed (remapped to host port 5433, see above).
2. `make check`'s underlying commands all pass clean (see above).
3. `make seed`'s underlying commands (`migrate` + `seed_demo`) populate a demo workspace; verified
   navigable in Django admin via a scripted smoke test hitting every registered model's changelist
   and a sample of change/detail pages (all 200, inlines included) against the seeded data.
4. `python manage.py makemigrations --check --dry-run` reports no changes.
5. Frontend builds (`npm run build` succeeds, `dist/` produced).
