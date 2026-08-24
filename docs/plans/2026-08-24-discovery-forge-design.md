# DiscoveryForge — design

Companion to `2026-08-24-discovery-forge-schema-review.md`, which this design resolves. Source brief: the Notion page *DiscoveryForge — Agentic Discovery Analyst portfolio build*.

**Status:** all open questions closed. No code written yet.

---

## 1. What it is

A Django REST + React application for mapping messy business workflows and evaluating where agentic AI could safely help. Three things distinguish it from a CRUD portfolio app:

1. **Grounded chat with provable citations** — the assistant can only cite objects it was actually shown, and hallucinated citations are detected and logged.
2. **A real evaluation harness** — prototypes run against frozen test cases with deterministic assertions, an LLM judge, and human override.
3. **No AI write path** — the assistant can propose database changes but cannot execute them. Every write passes a human reviewer and lands in an audit log.

Everything else exists to make those three demonstrable.

---

## 2. Decisions locked

| Area | Decision |
|---|---|
| Scope | Full — all four modules, no MVP phasing |
| Database | Postgres via `docker-compose`, local only |
| Runtime | Python 3.12+, Django 6.0, ASGI (Uvicorn) |
| API | DRF + drf-spectacular → OpenAPI → generated TypeScript client |
| Auth | JWT (SimpleJWT), roles: `analyst` / `reviewer` / `admin` |
| Frontend | Vite + React + TypeScript, TanStack Query, shadcn/ui + Tailwind, React Router |
| Chat transport | SSE streaming |
| Assistant | Hybrid — pre-stuffed anchor context + read-only tools |
| Prototypes | Data, not code: prompt + context recipe + tool allowlist, one generic runner |
| Eval scoring | Assertions (authoritative) → judge (advisory) → human (override) |
| Background work | Django 6.0 Tasks API + `django-tasks` database backend — no Celery, no Redis |
| LLM | Anthropic behind an `LLMClient` protocol; Sonnet for chat/prototypes, Opus as judge; `FakeLLMClient` in tests |
| Audit | Explicit `AuditEvent`, written by services only |
| Patterns | Single `ReusablePattern` with polarity; seeded + AI-proposable |
| Seed data | 3 business units, ~6 workflows, Claims/FNOL built out deeply |
| Testing | Local `make check` before every merge; no CI |
| Repo | Private now, public once the spine works |
| Delivery | Schema built once on main, then parallel worktrees |

---

## 3. Architecture

```
┌─────────────────────────────────────────────────────────┐
│ React (Vite, TS)                                        │
│ dashboard · workflow · opportunity · prototype · review  │
│ TanStack Query over a generated OpenAPI client           │
└───────────────┬─────────────────────────────────────────┘
                │ JSON + SSE
┌───────────────▼─────────────────────────────────────────┐
│ DRF API layer — serializers, viewsets, filters, perms   │
├─────────────────────────────────────────────────────────┤
│ Service layer  (all business logic lives here)          │
│  scoring · context_builder · prototype_runner ·         │
│  evaluation · proposals · audit                         │
├─────────────────────────────────────────────────────────┤
│ Domain models — Django ORM, constraints, validation     │
├─────────────────────────────────────────────────────────┤
│ LLMClient protocol → AnthropicClient | FakeLLMClient    │
└─────────────────────────────────────────────────────────┘
```

**Rules that hold everywhere:**

- Views contain no business logic. They validate, delegate to a service, and serialise.
- React contains no business logic. Scores, verdicts and recommendations arrive computed.
- `assistant` may import domain apps. Domain apps never import `assistant` — enforced by a test.
- ▲ `common` is the **foundation layer**: everything may depend on it, it depends on nothing above it. In particular `common` must never hold a FK to `assistant`, even a lazy string one — that inverts the layering and makes `common`'s migrations depend on `assistant`'s. The architecture test covers `common` too.
- Only services write `AuditEvent`. Views and serializers never do.
- No code path exists from an LLM response to a domain-table write. Asserted by a test.

### Repo layout

```
backend/
  config/            settings: base / local / test; asgi.py
  common/            TimeStampedModel, generic-FK helpers, AuditEvent, roles
  discovery/         BusinessUnit, System, Workflow, WorkflowStep, PainPoint, Control
  opportunities/     AutomationOpportunity, OpportunityScore, HumanReview
  prototypes/        AgentPrototype, Tool, PromptVersion, TestCase, EvaluationRun, EvaluationResult
  patterns/          ReusablePattern, PatternExample
  assistant/         ChatSession, ChatMessage, ChatCitation, ProposedAction, LLMCall,
                     context_builder, tools, streaming
frontend/            Vite + React + TS + shadcn/ui
docker-compose.yml   Postgres
Makefile             check, seed, dev, types
```

Every app has `models.py`, `serializers.py`, `views.py`, `services/`, `tests/`.

---

## 4. Domain model

Changes from the brief are marked ▲. Every model inherits `TimeStampedModel` (`created_at`, `updated_at`).

### 4.1 discovery

**`BusinessUnit`** — name, description.

**`System`** — name, description, ▲ `system_type` (core / crm / document / spreadsheet / email / manual).

**`Workflow`** — name, business_unit FK, description, ▲ `owner` FK to `User` (nullable — a real accountable person, filterable), current_state_summary, desired_outcome, volume_per_month, frequency, criticality, status *(discovery / evaluating / prototype / pilot / parked / rejected)*.
▲ `systems` is **derived from steps**, not a hand-edited M2M — exposed as a read-only property and serializer field.

**`WorkflowStep`** — workflow FK (`related_name="steps"`), sequence, `actor` (free text — a role like "Claims consultant", not an account), action, ▲ `system` FK to `System` (nullable), input_data, output_data, manual_effort_minutes, ▲ `pain_level` / `risk_level` nullable `IntegerChoices` 1–5, notes.
▲ `UniqueConstraint(workflow, sequence)`. Reordering goes through `discovery.services.reorder_steps()`, which renumbers inside a transaction.

**`PainPoint`** — workflow FK, step FK (nullable, `SET_NULL`), category *(rework / data_quality / duplication / handoff / ownership / control / reporting / customer)*, description, ▲ frequency / impact / confidence nullable 1–5, evidence.
▲ `clean()` enforces `step.workflow_id == workflow_id`.

**`Control`** ▲ *(specified, was a bare name)* — step FK, control_type *(approval / reconciliation / four_eyes / audit_trail / regulatory)*, description, is_automated, owner.

▲ **`DataSource` is cut.** `System` plus `PainPoint.category=data_quality` covers it.

### 4.2 opportunities

**`AutomationOpportunity`** — workflow FK, pain_points M2M, title, proposed_solution, ai_role *(summarise / classify / retrieve / draft / recommend / monitor / orchestrate / write_back)*, human_in_loop_required, suggested_next_experiment, status.
▲ Data-readiness inputs (§9), all defaulting to `UNKNOWN`: `dr_input_structured`, `dr_programmatic_access`, `dr_labelled_history` *(each yes / partial / no / unknown)*, `dr_pii_constraint` *(none / manageable / significant / unknown)*, plus `data_readiness_notes`.
▲ **The four `*_score` fields are removed from this model.** They live only on `OpportunityScore`.
▲ `validate_pain_points` rejects pain points from another workflow, in both `clean()` and the serializer.

**`OpportunityScore`** ▲ *(append-only)* — opportunity FK, value / feasibility / risk / data_readiness (nullable 1–5), `primary_recommendation`, ▲ `matched_rule_ids` (ordered list — every rule that fired, not just the primary), `rationale` JSON (per-component inputs and contributions), `algorithm_version`, `computed_at`. Never updated; recomputation appends. Latest row wins for display.

**`HumanReview`** — generic FK target, verdict *(approved / rejected / needs_changes)*, rationale, reviewed_by, reviewed_at.
▲ **`Decision` is cut** — it duplicated this plus `status`.

### 4.3 prototypes

**`AgentPrototype`** ▲ *(a configuration, not code)* — opportunity FK, name, goal, agent_type, `context_recipe` (which ContextBuilder recipe feeds it), `tool_allowlist` (subset of registered read-only tools), `output_schema` JSON, limitations, status.

**`Tool`** — registry row: name, description, JSON parameter schema, `handler_path`. All handlers are read-only.

**`PromptVersion`** — prototype FK, version, system_prompt, notes. Immutable once referenced by a run.

**`TestCase`** — prototype FK, name, input, expected_behaviour, `assertions` JSON (see §7), ▲ `frozen_at` — set on first use in a run; edits rejected thereafter, ▲ `supersedes` FK (nullable, self-referential), `superseded_by` reverse.
▲ Editing a frozen case clones it: the new case starts unfrozen with `supersedes` set, the original is marked superseded but never altered or deleted. Historic runs stay readable and the eval screen can show the lineage.

**`EvaluationRun`** ▲ — prototype, prompt_version, provider, model_id, temperature, `test_case_ids` snapshot, started_at, finished_at, triggered_by.

**`EvaluationResult`** ▲ — run FK, test_case FK, `raw_output`, `assertion_results` JSON, `judge_score` / `judge_rationale` / `judge_model`, `human_verdict` / `human_notes` (nullable), hallucination_flag, citation_flag, latency_ms, token_usage, cost_estimate.
`final_verdict` is a derived property: **human > assertions > judge.**

### 4.4 patterns

**`ReusablePattern`** ▲ — name, polarity *(pattern / best_practice / anti_pattern)*, description, when_to_use, risks, `is_seeded`, `created_via_proposal_id` (see §6 — an id, deliberately not a FK).
▲ `BestPractice` and `AntiPattern` are cut — they were this model with a different sign.

**`PatternExample`** — pattern FK, generic FK to a workflow or opportunity, notes.

### 4.5 assistant

**`ChatSession`** — user, context_type *(global / workflow / opportunity / prototype / evaluation)*, context_id, title.

**`ChatMessage`** — session FK, role, content, `context_truncated` bool, llm_call FK (nullable).

**`ChatCitation`** — message FK, generic FK to the cited object, `ref_id` (the token the model emitted), `field_reference`, `quote`.

**`ProposedAction`** — see §6.

**`LLMCall`** — provider, model, prompt_hash, input/output tokens, cost_estimate, latency_ms, request_id, generic FK to what triggered it.

### 4.6 common

**`AuditEvent`** — actor FK (nullable), verb, generic FK target, `before` / `after` JSON, `source` *(human / ai_proposal / system)*, ▲ `proposed_action_id` (an id, **not** a FK — `common` is the foundation layer and must never depend on `assistant`; see §6), request_id.

---

## 5. Grounded chat

### Context building

`assistant/context_builder.py` is a pure function:

```python
build_context(context_type, object_id, budget_tokens) -> ContextBundle
```

`ContextBundle` carries rendered blocks, a `ref_map` (`ref_id → (content_type, object_id, field)`), and `truncated: bool`.

Every block carries a stable reference id: `[wf:12]`, `[wf:12:step:3]`, `[pp:88]`, `[opp:41]`, `[eval:5:case:2]`.

**Token budget.** Each context type has a budget. When content exceeds it, blocks are dropped in a deterministic order — pain points ascending by `frequency × impact`, then steps ascending by `pain_level` — and `truncated` is set. The system prompt is told what was dropped, so the assistant says "I only saw the 20 highest-impact steps" instead of answering confidently from a partial view. Silent truncation is the failure mode this exists to prevent.

`ContextBuilder` is snapshot-tested. It is the highest-value unit in the project.

### The hybrid loop

1. Anchor context for the current object is pre-stuffed — grounding is guaranteed for the obvious case without a round-trip.
2. The model may call read-only tools to reach further: `search_workflows`, `get_opportunity`, `list_evaluations`, `find_patterns`, `compare_opportunities`. Tool results are rendered through the same block format, so they get ref ids too.
3. `propose_action` is the only non-read tool, and it writes a `ProposedAction` — never a domain row.

### Citation resolution

The system prompt requires every factual claim to carry a ref id. After the stream completes, a post-processor:

- resolves emitted ref ids against `ref_map` → `ChatCitation` rows;
- **drops any ref id that was never in the context window and logs it as a hallucinated citation** — this makes grounding failure a measurable event rather than a vibe;
- flags claims with no citation, surfaced in the UI as an "uncited" marker.

### Multi-turn

Context is **rebuilt every turn**, with a rolling window of the last 10 messages. Rebuilding costs tokens, but it is the only way the assistant sees edits made mid-conversation — including proposals accepted during the chat. Building once per session would leave it citing a version of a row that no longer exists.

No summarisation of older turns: it adds an LLM call and a distortion path, and sessions here are short by nature.

### Streaming

ASGI + SSE. The view streams text deltas as they arrive; citation resolution and proposed-action extraction run after the final chunk and are emitted as terminal SSE events (`citations`, `proposals`, `done`). The chat service returns an async iterator; the view is a thin wrapper over it, so the service stays testable without HTTP.

---

## 6. ProposedAction — the human-in-the-loop flow

```
action_type        create | update
target_ct/_id      nullable — set for updates
parent_ct/_id      nullable — set for creates (e.g. the Workflow a PainPoint goes under)
payload            JSON, serializer-shaped
rationale          text
source_message     FK ChatMessage
citations          M2M ChatCitation
status             pending | accepted | edited_accepted | rejected
reviewed_by / reviewed_at
applied_object_id  set after acceptance
target_version     target.updated_at captured at propose time
```

**Provenance is an id, never a FK.** The four proposable types each carry `created_via_proposal_id = PositiveBigIntegerField(null=True)` — no database constraint, no reverse relation, no import of `assistant`. The dependency rule in §3 wins over the convenience of a real FK.

`ProposedAction.applied_content_type` / `applied_object_id` is the **canonical** link: a real generic FK, living in the app allowed to know both sides, and the direction you query when asking "what did this proposal create". `created_via_proposal_id` is a deliberate denormalisation the other way, earning its place by answering "was this row AI-originated?" on a list query with no cross-app join — exactly what the UI badge needs. Only `assistant.services.proposals` writes it, and nothing may `select_related` through it.

**Acceptance** (`assistant/services/proposals.py`):

1. Permission check — `reviewer` or `admin` only. `analyst` gets 403, tested explicitly.
2. Concurrency check — if `target.updated_at != target_version`, return 409 with a conflict payload for the reviewer to resolve. No silent overwrite.
3. Validation — the payload runs through **the same DRF serializer the public API uses**, at accept time, not propose time. This is the demonstration that the AI path has no privileged back door.
4. Write inside a transaction; set `applied_content_type` / `applied_object_id`; set `created_via_proposal_id` on the created row so provenance survives.
5. Emit `AuditEvent` with `source=ai_proposal`.

"Edit then accept" replaces `payload` before step 3 and records `edited_accepted`.

Proposable types: `PainPoint`, `AutomationOpportunity` (including the data-readiness inputs of §9), `TestCase`, `ReusablePattern`. Deliberately not: scores (computed), evaluation results (evidence), audit events.

**No deletions.** `action_type` is `create` or `update` only. Deletion is the highest-consequence, lowest-value action an assistant could take here, and the real need — retiring something — is served by proposing a status change to `parked` or `rejected`. There is no destructive AI path to get wrong.

---

## 7. Evaluation harness

### The runner

One generic runner executes any prototype, because a prototype is data:

```python
run_evaluation(prototype, prompt_version, test_case_ids) -> EvaluationRun
```

For each test case: build context from the prototype's `context_recipe`, apply its `tool_allowlist`, call the model, capture output plus latency and tokens, then score in three layers.

**Execution — Django 6.0 Tasks API, `django-tasks` database backend.** `POST /api/prototypes/{id}/evaluate/` enqueues and returns the run id immediately; the frontend polls run status and results appear in the table as each case completes. A ten-case run is roughly a minute of background work — fine backgrounded, looks broken synchronously.

One caveat that shapes the setup: Django 6.0 ships the `@task` / `.enqueue()` API and a `TASKS` setting, but its bundled backends are **development and testing only** — `ImmediateBackend` runs the task inline (which would reproduce the 50-second request) and `DummyBackend` doesn't run it at all. A durable queue needs a third-party backend behind the same API. So:

| Environment | `TASKS["default"]["BACKEND"]` |
|---|---|
| tests | `DummyBackend` — enqueue is asserted, nothing executes |
| local dev | `ImmediateBackend` — inline, no worker process to babysit |
| demo | `django_tasks.backends.database.DatabaseBackend` + a `db_worker` process in `docker-compose` |

Still no Celery and no Redis — one extra container, Postgres as the queue, and the application code is stock Django 6.0 either way, so the backend choice stays a settings change.

If the daily spend cap (§8) trips mid-run, remaining cases are marked `skipped_cost_cap` and the run finishes with a partial result rather than dying silently — a half-finished run that says so is more useful than one that pretends.

### Layer 1 — assertions (authoritative)

Declarative, JSON-configured on the test case. Five types:

| Assertion | Checks |
|---|---|
| `must_cite` | output cites a specific object ref |
| `must_not_contain` | regex absent (e.g. an invented policy number format) |
| `must_classify_as` | structured output field equals an expected value |
| `must_flag_missing` | output identifies a deliberately absent field |
| `json_schema_matches` | output validates against the prototype's `output_schema` |

Deterministic, free, and they decide pass/fail.

### Layer 2 — judge (advisory)

Opus scores the fuzzy dimensions — tone, completeness, explainability — against `expected_behaviour`. **Recorded with `judge_model`, never authoritative, never overrides an assertion.** The judge is a different model from the one under test; the README says why.

### Layer 3 — human (override)

A reviewer sets `human_verdict` in the UI. When present, it wins.

`final_verdict` documents the precedence in one property, tested at each level.

---

## 8. LLM integration

```python
class LLMClient(Protocol):
    async def stream(self, messages, *, tools=None, **params) -> AsyncIterator[Delta]: ...
    async def complete(self, messages, *, tools=None, **params) -> LLMResponse: ...
```

- `AnthropicClient` — live. Sonnet for chat and prototype runs, Opus for the judge.
- `FakeLLMClient` — scripted responses keyed by prompt fingerprint. Used by every test. Tests are free, deterministic, and offline.

Selected by `settings.LLM_CLIENT`. Every call writes an `LLMCall` row.

**Spend control:** `LLM_DAILY_COST_CAP` in settings; the client refuses calls once the day's summed `cost_estimate` exceeds it, and surfaces a clear error in the UI. Cheap to build, and it means a demo can't quietly burn money.

---

## 9. Scoring rubric — **needs your redline**

`opportunities/services/scoring.py`. Pure function over the opportunity graph, `algorithm_version` bumped on any change.

**Nulls propagate.** If the evidence for a component is missing, the component is `None`, and the recommendation becomes `insufficient_evidence` naming what to gather. Better story than a fabricated number.

### Components (1–5)

**Value** — measured in **estimated hours per month reclaimed**, so the number means something outside the app.

```
base_hours = (Σ manual_effort_minutes across affected steps
              × workflow.volume_per_month) / 60

severity   = mean(frequency × impact) of linked pain points,
             normalised from the 1–25 range onto 0.5–1.5

value_raw  = base_hours × severity
```

| value_raw | value |
|---|---|
| < 5 h/mo | 1 |
| 5–20 | 2 |
| 20–60 | 3 |
| 60–160 | 4 |
| > 160 | 5 |

**Customer impact is deliberately not weighted here.** It raises *risk* instead (below). Customer exposure is a risk dimension, and folding it into value too would count the same signal twice.

**Feasibility** — derived, starting at 5. **Integration surface dominates**, because that is where the effort actually goes; the AI role is comparatively the easy part.

```
feasibility = 5

  distinct systems touched      1     −0
                                2–3   −1
                                4–5   −2
                                6+    −3

  ai_role                       summarise/classify/retrieve  −0
                                draft/recommend/monitor      −0
                                orchestrate/write_back       −1

  workflow step count           > 12                         −1

clamped to 1–5
```

**Risk** — derived, higher = riskier. Driven by max `risk_level` across affected steps, presence of `Control` rows on those steps, any `category=control` pain point, **any `category=customer` pain point** (this is where customer impact lands), and `ai_role` — `write_back` / `orchestrate` raise it.

`human_in_loop_required=True` reduces *residual* risk by 1, **floored at 2**. The floor is the point: without it, "add a human" becomes a way to score anything as safe.

**Data readiness** — **partly human-assessed, and the design says so.** There is no honest way to fully derive it; pretending otherwise would be the kind of thing this app exists to argue against. Four structured inputs on the opportunity, weighted, with labelled history counting double:

| Input | Field | Scoring |
|---|---|---|
| Input data is structured, not free text | `dr_input_structured` | yes 2 · partial 1 · no 0 |
| Data is programmatically accessible (API/DB) | `dr_programmatic_access` | yes 2 · partial 1 · no 0 |
| Labelled history exists to evaluate against | `dr_labelled_history` | yes **4** · partial **2** · no 0 |
| PII / privacy constraints | `dr_pii_constraint` | none 2 · manageable 1 · significant 0 |

Labelled history is weighted double because without it the evaluation harness has nothing to measure against — it gates the part of the project that carries the thesis.

Adjustments applied to the raw total (max 10):

- −1 per `data_quality` pain point on the workflow, capped at −2.
- −1 if the mean `confidence` of linked pain points is below 2.5 — weak evidence should not produce a confident readiness score.

Clamped to 0–10, then banded: 0–1 → 1, 2–3 → 2, 4–5 → 3, 6–7 → 4, 8–10 → 5.

**Unknowns.** If *any* of the four inputs is `unknown`, `data_readiness` is `None` and rule `R0_insufficient` fires, naming which input is missing. Consistent with null propagation elsewhere, and it means the app refuses to score on absent evidence — its own argument, applied to itself.

**PII sits in readiness only.** It is deliberately *not* a risk input, so the two components stay independent and a privacy constraint isn't counted twice.

**Who fills them in.** Human-entered. The assistant may *propose* values from evidence — reading the workflow's systems, step inputs/outputs and data-quality pain points to suggest `dr_input_structured = no` with a citation — but only through `ProposedAction`, reviewed like any other write. That makes the readiness fields another demonstration of the human-in-the-loop flow rather than a form nobody fills in.

### Recommendation rules (data, not control flow)

**Every matching rule fires**, not just the first. `OpportunityScore` stores `matched_rule_ids` (ordered by priority) with a `primary_recommendation` and the full list; the score card renders them stacked with each rule's reason, and the chat can quote any fired rule id. An opportunity that is high-value, high-risk *and* low-readiness genuinely has two problems, and saying so is more useful than picking one.

Priority governs which recommendation is primary — readiness before risk, because you cannot narrow-scope your way out of having no usable data, and you cannot evaluate the narrowed version either.

| priority | id | when | recommendation |
|---|---|---|---|
| 0 | `R0_insufficient` | any component is None | `gather_evidence` *(short-circuits — nothing else fires)* |
| 1 | `R2_data_first` | value ≥ 4, readiness ≤ 2 | `data_remediation_first` |
| 2 | `R3_narrow` | value ≥ 4, risk ≥ 4 | `narrow_scope_or_add_controls` |
| 3 | `R4_spike` | value ≥ 3, feasibility ≤ 2 | `feasibility_spike` |
| 4 | `R1_build` | value ≥ 4, risk ≤ 2, feasibility ≥ 3, readiness ≥ 3 | `build_prototype` |
| 5 | `R5_park` | value ≤ 2 | `park` |
| 6 | `R6_default` | nothing else matched | `manual_triage` |

`R0` short-circuits — scoring on absent evidence is the thing this rubric refuses to do. `R6_default` only fires when the matched set is otherwise empty. `R1_build` and `R5_park` are mutually exclusive with `R2`/`R3` by construction; the realistic overlaps are `R2`/`R3`/`R4`.

Every number above is tunable, and `algorithm_version` exists so tuning them doesn't corrupt historic scores.

---

## 10. API

DRF ModelViewSets over each domain model, `DjangoFilterBackend` for the filters the brief calls for (business unit, status, value, risk, data readiness), cursor pagination, drf-spectacular generating OpenAPI.

Non-CRUD endpoints:

| Endpoint | Purpose |
|---|---|
| `POST /api/opportunities/{id}/score/` | recompute, append an `OpportunityScore` |
| `POST /api/chat/sessions/{id}/messages/` | SSE stream |
| `POST /api/proposals/{id}/accept/` `\|` `/reject/` | reviewer-only |
| `POST /api/prototypes/{id}/evaluate/` | trigger an `EvaluationRun` |
| `GET /api/patterns/emerging/` | cross-workspace pattern analysis |

**Roles:** `analyst` — read all, write discovery/opportunity data, start chats, trigger proposals. `reviewer` — plus accept/reject proposals and set `human_verdict`. `admin` — everything. Permission classes are unit-tested on the 403 path, not just the happy path.

`make types` regenerates the TypeScript client from the OpenAPI schema. Frontend branches build against types before endpoints exist, and drift becomes a compile error.

---

## 11. Frontend

Screens: dashboard · workflow detail (steps, pain points, opportunities) · opportunity register with filters · opportunity detail with score card and rationale · prototype lab with eval run results · **review queue** for pending proposals · chat panel, context-aware, present on workflow / opportunity / prototype pages.

The **review queue** is the screen that sells the project. It shows the proposed change as a diff against current state, the rationale, the citations that produced it — each linking back to the source object — and Accept / Edit / Reject. Build it properly.

TanStack Query handles the propose → accept → invalidate → refresh cycle. shadcn/ui for tables, dialogs, forms and the diff view.

---

## 12. Delivery

### Phase 0 — serial, on main

Nothing forks until this lands:

1. `docker-compose.yml` (Postgres), `pyproject.toml`, settings split, ASGI, `Makefile`.
2. **All models, all migrations, all constraints, admin registrations, factories.**
3. `TimeStampedModel`, `AuditEvent`, roles, JWT.
4. Seed command: 3 business units, ~6 workflows, Claims/FNOL fully detailed.
5. `LLMClient` protocol + `FakeLLMClient`.
6. Vite/React/TS/Tailwind/shadcn scaffold + `make types`.

This exists so the fan-out branches never generate competing migrations. It is the single most important scheduling decision in the project.

### Phase 1 — parallel worktrees

Against a frozen schema, these barely touch each other:

| Worktree | Owns |
|---|---|
| `scoring` | scoring service, rules table, score endpoint, tests |
| `api` | serializers, viewsets, filters, permissions, OpenAPI, API tests |
| `assistant-core` | ContextBuilder, tool registry, citation resolution |
| `assistant-stream` | SSE view, chat service, streaming client |
| `proposals` | ProposedAction service, accept/reject, audit wiring |
| `evaluation` | prototype runner, assertion engine, judge, eval endpoints |
| `frontend-shell` | routing, layout, auth, generated client, dashboard |
| `frontend-review` | review queue, diff view, chat panel |
| `patterns` | pattern models, seeded library, emerging-patterns endpoint |

Sequencing constraints: `assistant-stream` needs `assistant-core`; `proposals` needs `api` serializers; `frontend-review` needs `proposals` + `assistant-stream`. Everything else is independent.

### Merge gate

`make check` before every merge: ruff, mypy over `services/`, `makemigrations --check --dry-run`, pytest, frontend typecheck and build.

No CI by decision. `makemigrations --check` in that list is the one guarding the parallel-worktree failure mode, so it is not optional.

### Django admin

Kept and **fully configured** — inlines, `list_display`, `list_filter`, search. It is the interim UI through Phase 1, the repair tool for seed data, and a well-built admin is itself a Django-competence signal a reviewer will notice. It stays enabled in the demo config.

Caveat worth stating in the README: admin writes bypass the service layer, so admin edits do not produce `AuditEvent` rows. Admin is for operators, not part of the governed path.

### Going public

Once the spine works: LICENSE (MIT), CONTRIBUTING, README, architecture diagram, demo flow, screenshots and honest limitations.

**The README leads with the human-in-the-loop guarantee** — that no code path exists from an LLM response to a domain-table write, and the test that proves it — before it describes anything else. The evaluation harness comes second, grounded chat third, the product loop fourth. That ordering is deliberate: the governance claim is the part that matches the role's framing and the part least likely to appear in another candidate's portfolio.

---

## 13. What this deliberately does not do

Named so the README can say them out loud, which is worth more than pretending otherwise:

- No production deployment, no ML-Ops, no enterprise-readiness claim.
- No RAG or vector search — context is assembled from the ORM, and the token budget is the honest constraint.
- No real customer data, ever. Synthetic only.
- The judge is advisory. Assertions decide.
- Data readiness is partly human-assessed, because deriving it would be fabrication.

---

## 14. Open items

None blocking. Two things deliberately deferred rather than undecided:

1. **Prototype agent depth.** A prototype is a prompt + context recipe + tool allowlist, executed by a generic runner — genuinely tool-using, with no per-prototype code. If a bespoke hand-written agent is wanted later, it slots in as a `handler_path` on `AgentPrototype` without disturbing anything else.
2. **Rubric tuning.** Every threshold in §9 is a defensible first guess, not a measured value. `algorithm_version` on `OpportunityScore` exists precisely so they can be revised against the seeded workspace once there is something to calibrate against.
