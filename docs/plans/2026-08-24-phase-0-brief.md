# Phase 0 — the serial spine

**You are building Phase 0 only.** Read `docs/plans/2026-08-24-discovery-forge-design.md` in full before writing any code. `docs/plans/2026-08-24-discovery-forge-schema-review.md` explains *why* the schema differs from the original brief — read it when a model decision looks arbitrary.

Phase 0 exists so that nine parallel worktrees can later build features against a frozen schema without generating competing migrations. **Getting the models complete and correct matters far more than getting anything working end to end.** There is no UI to demo at the end of this and that is fine.

## Scope — build exactly this

### 1. Project skeleton
- `docker-compose.yml` — Postgres 16 only (plus a `db_worker` service definition, commented out until the demo needs it).
- `pyproject.toml` — Python 3.12+, Django 6.0, DRF, drf-spectacular, djangorestframework-simplejwt, django-filter, psycopg[binary], django-tasks, anthropic, pytest, pytest-django, factory-boy, ruff, mypy.
- `backend/config/` — settings split `base.py` / `local.py` / `test.py`, `asgi.py`, `urls.py`.
- `.env.example`, `.gitignore`, `Makefile`.
- `TASKS` backend per §7 of the design: `DummyBackend` in test, `ImmediateBackend` in local.

### 2. All models, all migrations
Every model in §4 of the design, across `common`, `discovery`, `opportunities`, `prototypes`, `patterns`, `assistant`.

This is the deliverable. Be exhaustive and get the details right:

- `TimeStampedModel` abstract base (`created_at`, `updated_at`) on every domain model.
- All `TextChoices` / `IntegerChoices` enums spelled out.
- **Nullable assessment fields** — `pain_level`, `risk_level`, `frequency`, `impact`, `confidence` are `null=True`. Null means *not assessed*. Do not add numeric defaults; see review finding A6.
- `UniqueConstraint(workflow, sequence)` on `WorkflowStep`.
- `CheckConstraint`s enforcing 1–5 ranges on every scored field.
- `PainPoint.clean()` enforcing `step.workflow_id == workflow_id`.
- `AutomationOpportunity` has **no** `*_score` fields — scores live only on `OpportunityScore`.
- `OpportunityScore` with `matched_rule_ids`, `primary_recommendation`, `rationale` JSON, `algorithm_version`, `computed_at`.
- The four data-readiness fields on `AutomationOpportunity`, all defaulting to `UNKNOWN`.
- `Workflow.owner` is a FK to `User`; `WorkflowStep.actor` stays free text.
- `Workflow.systems` is a **derived property** from steps, not a stored M2M.
- `TestCase.frozen_at` and the self-referential `supersedes` FK.
- `ProposedAction` with the full field set in §6, including `parent_ct/_id`, `target_version`, `applied_object_id`. Generic FKs — no domain-app FK ever points at `assistant`.
- `AuditEvent` in `common` with generic FK target and `source` (human / ai_proposal / system).
- `ReusablePattern` with `polarity`; no `BestPractice` or `AntiPattern` models.
- No `Decision` model. No `DataSource` model.

Generate migrations and confirm `makemigrations --check --dry-run` is clean afterwards.

### 3. Django admin, fully configured
Not a bare `admin.site.register` sweep. Inlines (steps and pain points under workflow, test cases under prototype), `list_display`, `list_filter`, `search_fields`, sensible `readonly_fields` on computed/append-only models. This is the interim UI for Phase 1 and a competence signal in its own right.

### 4. Auth and roles
SimpleJWT. Three roles — `analyst`, `reviewer`, `admin` — as Django Groups created by a data migration, plus a `has_role` helper and the permission classes the API layer will use later. Do not build domain endpoints; just the auth plumbing and the role primitives.

### 5. Factories and seed data
- `factory_boy` factories for every model.
- A `seed_demo` management command: 3 business units, ~6 workflows. Claims / First Notice of Loss built out **deeply** — full step sequence, pain points with real evidence text, systems, at least two opportunities, a prototype with prompt version and test cases. Finance and Motor Underwriting sketched thinner so cross-business-unit pattern questions have something real to work with.
- Seed the six canonical reusable patterns from the Notion brief with `is_seeded=True`.
- Synthetic data only. No real names, no real claim data.

### 6. LLM client scaffolding
`assistant/llm/` — the `LLMClient` protocol (`stream` + `complete`), `FakeLLMClient` with scripted responses keyed by prompt fingerprint, `LLMCall` model wiring, and the daily spend-cap check. **Do not implement `AnthropicClient`** beyond a stub that raises `NotImplementedError`; a later worktree owns it.

### 7. Frontend scaffold
Vite + React + TypeScript + Tailwind + shadcn/ui initialised, React Router and TanStack Query installed and wired to an empty shell, `make types` target that runs the OpenAPI → TypeScript client generation. One placeholder route. **No screens** — those are Phase 1.

### 8. Makefile
`make check` must run: ruff, mypy over `services/`, `makemigrations --check --dry-run`, pytest, frontend typecheck and build. Also `make dev`, `make seed`, `make types`.

## Tests to write
Models and constraints only — services and API come later.

- Every constraint actually rejects what it should: duplicate step sequence, out-of-range scores, cross-workflow pain point, cross-workflow opportunity pain points.
- Null assessment fields stay null and are distinguishable from a real low score.
- `Workflow.systems` derives correctly from steps.
- `TestCase` freeze-then-clone behaviour.
- **An architecture test asserting no module in `discovery`, `opportunities`, `prototypes` or `patterns` imports from `assistant`.** This one matters — it is the boundary the whole design rests on.
- `seed_demo` runs clean on an empty database.

## Explicitly NOT in scope
Do not build: the scoring service, the ContextBuilder, DRF serializers or viewsets, the SSE chat view, the ProposedAction accept/reject service, the prototype runner, the assertion engine, or any React screen. Nine later worktrees own those. Building them here defeats the point of Phase 0.

Models for all of the above must exist. Their *behaviour* must not.

## Working style
- TDD where it pays: constraints and validation, yes; admin config, no.
- Small commits with real messages.
- If the design doc is wrong, ambiguous, or you disagree with it — **say so in your report rather than silently deviating.** A deviation you flag is useful; one you hide costs a later worktree a day.
- Update the Orca worktree comment at checkpoints:
  `orca worktree set --worktree active --comment "<status>" --json`

## Definition of done
1. `docker compose up -d` brings up Postgres.
2. `make check` passes clean.
3. `make seed` populates a demo workspace visible and navigable in Django admin.
4. `python manage.py makemigrations --check --dry-run` reports no changes.
5. Frontend builds.

## Report back
When done, write `docs/plans/2026-08-24-phase-0-report.md` containing:

- What you built, and anything in scope you did **not** finish.
- Every deviation from the design doc, with your reasoning.
- Ambiguities you hit and the call you made.
- Anything you think is wrong with the design that a later worktree will trip over.
- The exact `make check` output.

Then set the worktree comment to `phase-0 complete — report written` and stop. Do not start Phase 1.
