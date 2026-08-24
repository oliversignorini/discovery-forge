# `api` worktree report

Scope: serializers, viewsets, filters, permissions, OpenAPI for `discovery`, `opportunities`,
`prototypes`, `patterns`. Not the chat endpoint, not the proposal endpoints, not the score
endpoint (per brief). Built against the frozen Phase 0 schema — no model or migration changes.

## Environment

- `.venv` + deps installed directly (not `pip install -e .` — `pyproject.toml` has no
  `[tool.setuptools]` package config and setuptools refuses editable-install with two top-level
  dirs (`backend/`, `frontend/`) at the repo root. Installed the dependency list from
  `[project.dependencies]`/`[project.optional-dependencies.dev]` directly instead. `manage.py`
  and `pytest` both work via `pythonpath`, so nothing needed the editable install anyway. Worth
  fixing in `pyproject.toml` for every other worktree hitting the same wall, but that's not a
  models/migrations change so I didn't want to touch shared config without flagging it here first.
- `.env` copied from `.env.example`, `POSTGRES_PORT=5435` per this worktree's assignment.
  `docker compose up -d`, `migrate` — clean.
- **Frontend `npm install` fails outright** (not just a warning) with an ERESOLVE conflict:
  `typescript@~6.0.2` (pinned in `package.json`) vs. `openapi-typescript@7.13.0`'s peer dep
  `typescript@^5.x`. Every worktree that touches `frontend/` will hit this. I installed with
  `npm install --legacy-peer-deps` to get `make types`/`frontend-check` actually running (needed
  to verify the generated OpenAPI schema produces a usable client — that's explicitly part of my
  scope). `package-lock.json` isn't tracked in this repo so nothing about this workaround is
  committed; it just needs to be redone the same way in every worktree until someone either pins
  `typescript` to `~5.x` or bumps `openapi-typescript`. Flagging for whoever owns `frontend-shell`.

## What was built

**ModelViewSets** (cursor pagination, `django-filter`, drf-spectacular-clean) over every model in
my four apps, registered under `/api/`:

- `discovery`: `BusinessUnit`, `System`, `Workflow` (filter: `business_unit`, `status`),
  `WorkflowStep` (filter: `workflow`), `PainPoint` (filter: `workflow`, `category`), `Control`.
- `opportunities`: `AutomationOpportunity` (filter: `business_unit`, `status`, `value`, `risk`,
  `data_readiness` — see below), `OpportunityScore` (**read-only** — append-only, written only by
  the `scoring` worktree's service), `HumanReview`.
- `prototypes`: `AgentPrototype`, `Tool`, `PromptVersion`, `TestCase`, `EvaluationRun` /
  `EvaluationResult` (**read-only** — see Seams).
- `patterns`: `ReusablePattern`, `PatternExample`.

**Serializer-level validation** (design explicitly calls this out as not covered by Phase 0's
model-level `clean()`, since M2M/FK cross-checks need a pk that doesn't exist yet on create):
- `PainPointSerializer.validate()` — step must belong to the same workflow.
- `AutomationOpportunitySerializer.validate()` — every linked pain point must belong to the
  opportunity's workflow; handles create and partial-update (falls back to the instance's current
  `workflow`/`pain_points` when they're not in the submitted payload).
- `WorkflowStepSerializer.validate()` — explicit duplicate-sequence check (400, not a raw
  `IntegrityError` 500).
- `PromptVersionSerializer` — calls `instance.full_clean()` on create/update. Phase 0 report
  flagged that `PromptVersion.clean()`'s immutability-once-referenced-by-a-run check only fires on
  `full_clean()`, not plain `.save()` — the API write path is exactly where that needed wiring.
  Tested both the locked-rejects and unlocked-accepts paths.
- `TestCaseSerializer.update()` — rejects any edit to a frozen `TestCase` outright (400) rather
  than silently cloning underneath the caller. The model provides `clone_for_edit()` but doesn't
  enforce non-editability itself (unlike `PromptVersion`) — see Ambiguities below.

**Permissions** — extended `common/permissions.py` (no model changes, just new `BasePermission`
classes) rather than building ad hoc checks per view:
- `ReadAnyWriteAnalyst` — any authenticated user reads, analyst/reviewer/admin write. Used for
  `discovery` and `opportunities` (except `HumanReview`), matching design §10's "analyst — read
  all, write discovery/opportunity data" literally.
- `ReadAnyWriteReviewer` — any authenticated user reads, reviewer/admin write. Used for
  `prototypes` and `patterns`, and for `HumanReview` — see Ambiguities.
- Both explicitly check `request.user.is_authenticated` even for reads — worth calling out because
  the naive version (`if request.method in SAFE_METHODS: return True`) silently let anonymous
  requests through for GET, since `SAFE_METHODS` doesn't imply authenticated. Caught by a test
  (`test_list_business_units_requires_authentication`) before it shipped.
- `IsAnalystOrAbove` added alongside for completeness/future use, not currently wired to a view.

**OpenAPI/`make types`** — `manage.py spectacular` produces zero warnings, zero errors (down from
7 warnings on the first pass): added `ENUM_NAME_OVERRIDES` in `SPECTACULAR_SETTINGS` so the
shared `ScoreLevel`/`DataReadinessTriState` choice sets collapse into one TS enum each instead of
five near-duplicate per-field enums (`ImpactEnum`, `PainLevelEnum`, `FeasibilityEnum`, ...), and
gave `Workflow.systems` (a derived property, not a model field) an explicit
`@extend_schema_field` type hint. Verified end-to-end: `spectacular` → `openapi-typescript` →
`tsc -b --noEmit` → `vite build`, all clean.

**Cursor pagination bug fixed**: DRF's `CursorPagination` defaults to ordering by a field literally
named `created`, which doesn't exist on any model here (every model has `created_at` via
`TimeStampedModel`). Every list endpoint 500'd until I added `common/pagination.py` with a
`DefaultCursorPagination(ordering="-created_at")` and pointed
`REST_FRAMEWORK["DEFAULT_PAGINATION_CLASS"]` at it. This would have hit every worktree building
list views the same way — worth knowing it wasn't a me-only problem.

## Tests

76 tests total (31 new API tests across the four apps + the 45 already there), all green:
- 403-path coverage for every permission tier: no-role vs analyst vs reviewer, per app.
- Both cross-workflow-rejection serializer validators (create path — the thing the model-level
  `clean()` can't cover).
- `PromptVersion` full_clean-immutability, both locked and unlocked.
- `TestCase` frozen-rejects / unfrozen-accepts.
- `OpportunityScore`/`EvaluationRun`/`EvaluationResult` read-only enforcement (405 on write).
- Filter correctness, including the `value`/`risk`/`data_readiness` subquery-based filter on
  `AutomationOpportunity` (see below) — confirms it reads the *latest* score, not an arbitrary one.
- `latest_score` nested field: present when scored, `null` when not.

`make check`'s five components all pass: `ruff check backend` clean, `mypy` over `services/`
clean (I didn't touch any `services/` module), `makemigrations --check --dry-run` → "No changes
detected", `pytest backend` → 76 passed, `frontend-check` (`tsc -b --noEmit && vite build`) clean.

## Ambiguities and the calls I made

1. **`value`/`risk`/`data_readiness` filters don't exist as fields on `AutomationOpportunity`** —
   design §10 lists them as required filters, but those numbers only exist on the append-only
   `OpportunityScore` (design §4.2, enforced by Phase 0). Resolved by annotating the viewset's
   queryset with a correlated subquery per field (`latest_value`, `latest_risk`,
   `latest_data_readiness`, each `Subquery(OpportunityScore.objects.filter(opportunity=OuterRef(pk)).order_by("-computed_at","-id").values(field)[:1])`)
   and filtering against those annotations. Confirmed by test that recomputing a score changes
   what the filter matches (latest wins, not first/any).

2. **`HumanReview` ownership wasn't explicitly assigned to any worktree.** It's in the
   `opportunities` app (mine per "ModelViewSets over ... opportunities"), but setting a verdict is
   reviewer work by nature (mirrors "reviewer ... sets `human_verdict`" in design §7, a different
   model but the same kind of action). I gated writes with `ReadAnyWriteReviewer` and set
   `reviewed_by`/`reviewed_at` server-side from the request rather than trusting the payload.
   Flagging in case `proposals` or another worktree expected to own this instead — nothing else
   currently writes to it.

3. **Direct write access to `prototypes`/`patterns` restricted to reviewer/admin, analyst gets
   read-only.** Design §10's role table only grants analysts direct write on "discovery/opportunity
   data." `TestCase` and `ReusablePattern` are two of the four proposable types (§6) — an analyst's
   path to them is `ProposedAction`, not a direct PATCH. I read that as intentional rather than an
   omission and enforced it (`ReadAnyWriteReviewer` on both apps), with a test confirming analyst
   gets 403 on `POST /api/prototypes/` and `POST /api/patterns/`. If that reading is wrong, it's a
   one-line permission-class swap in `discovery`... `prototypes/views.py` / `patterns/views.py`.

4. **`TestCase` frozen-edit rejection is API-layer only, not model-layer.** Design §4.3 says
   "editing a frozen case clones it ... edits rejected thereafter," and the model has
   `clone_for_edit()`, but (unlike `PromptVersion`) nothing in `TestCase.save()`/`clean()` actually
   *rejects* a plain edit to a frozen row — Phase 0 didn't wire that enforcement (only flagged the
   analogous gap for `PromptVersion`). I enforce it in `TestCaseSerializer.update()`: a
   PATCH/PUT against a frozen `TestCase` returns 400 telling the caller to create a new case
   instead of silently cloning underneath them. I did **not** build a "clone via API" endpoint —
   that's runner/evaluation territory (freeze happens when a run starts) and felt outside "serializers,
   viewsets, filters" scope. Whoever owns `evaluation` will want an explicit
   `POST /api/test-cases/{id}/clone/` or similar if the UI needs "edit a frozen case" to feel like
   one action instead of "create new, manually supersede."

5. **`EvaluationRun`/`EvaluationResult` are read-only in this worktree.** The `evaluation` worktree
   explicitly owns "the prototype runner ... and eval endpoints" (worktree brief), which reasonably
   includes writing run/result rows and setting `human_verdict` (design §7 layer 3). I built
   `ReadOnlyModelViewSet`s for both so list/detail work today against seeded/factory data, and left
   all mutation to `evaluation`'s own endpoints (`POST /api/prototypes/{id}/evaluate/` per design
   §10, plus whatever `human_verdict`-setting endpoint they build). Confirmed both reject POST/PATCH
   with 405 via test, so there's no accidental dual write-path.

6. **`ReusablePattern.is_seeded` is read-only via the API.** It exists to distinguish fixture data
   from real content; nothing in the design says a client should be able to set it, and letting a
   normal write flip it felt like an easy way to corrupt the "seeded vs. real" signal the `patterns`
   worktree's emerging-pattern analysis presumably relies on. Confirmed by test that
   `POST /api/patterns/` with `is_seeded: true` in the payload is silently ignored (created row has
   `is_seeded: false`).

## Seams for other worktrees

- **`patterns` worktree, routing trap**: I registered `router.register("patterns", ReusablePatternViewSet, ...)`
  in `patterns/urls.py`, giving a `DefaultRouter` detail route at `/api/patterns/{pk}/`. Design §10's
  `GET /api/patterns/emerging/` will **not** reach a plain `path("api/patterns/emerging/", ...)`
  added after the router urls, because DRF's router `pk` lookup pattern is permissive enough to
  swallow `emerging` as a (non-numeric, so 404ing) pk lookup first if order/registration isn't
  handled correctly. The clean way in: add it as `@action(detail=False, url_path="emerging")` on
  `ReusablePatternViewSet` itself (or a separate view registered *before* the router urls in
  `patterns/urls.py`) — don't append a plain `path()` after `router.urls` and expect it to work.
- **`scoring` worktree**: `OpportunityScore` is wired read-only and `AutomationOpportunityViewSet`
  already annotates `latest_value`/`latest_risk`/`latest_data_readiness` for filtering — your
  `POST /api/opportunities/{id}/score/` action just needs to append a row; the filters and the
  `latest_score` nested field on the opportunity serializer will pick it up automatically, no
  coordination needed on the read side.
- **`proposals` worktree**: `PainPointSerializer`/`AutomationOpportunitySerializer`/
  `TestCaseSerializer`/`ReusablePatternSerializer` are exactly "the same DRF serializer the public
  API uses" that design §6 step 3 requires acceptance to validate through — they're importable
  as-is from `discovery.serializers` / `opportunities.serializers` / `prototypes.serializers` /
  `patterns.serializers`. `created_via_proposal_id` and `is_seeded`/`frozen_at`/`supersedes` are
  all read-only on these serializers, so accept-time code needs to set them directly on the model
  instance post-`serializer.save()`, not via serializer input.
- **`frontend-shell`/`frontend-review`**: generated client types are accurate (0 warnings from
  `spectacular`). Remember the `npm install --legacy-peer-deps` requirement above or `make types`
  won't even get past `npm install`.
