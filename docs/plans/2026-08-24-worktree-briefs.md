# Parallel worktree briefs

Phase 0 is merged. The schema is frozen. Read `2026-08-24-discovery-forge-design.md` first — it is the contract. `2026-08-24-phase-0-report.md` lists what already exists and several traps worth knowing.

## Rules for every worktree

1. **Do not change models or generate migrations.** The schema is frozen so nine branches can run at once. If you genuinely believe a model must change, stop and write the reason in your report instead — do not migrate. A single unexpected migration invalidates everyone else's branch.
2. **Stay inside your section.** If you need something another worktree owns, stub it behind a small interface and note the seam in your report. Do not build it.
3. **Business logic lives in `services/`.** Not in views, not in serializers, not in React.
4. `assistant` may import domain apps. **Nothing imports `assistant`** — `common` included. There is an architecture test; do not weaken it.
5. **TDD for logic.** Scoring rules, context building, assertions, proposal acceptance — test first. Not for wiring and config.
6. **Before you finish:** ruff, mypy over `services/`, `makemigrations --check --dry-run` (must report *no changes*), pytest, and the frontend build if you touched it.
7. **Report** to `docs/plans/2026-08-24-<worktree>-report.md`: what you built, what you did not, deviations with reasoning, and anything a neighbouring worktree will trip over. Flag disagreements rather than silently deviating.
8. Update the worktree comment at checkpoints: `orca worktree set --worktree active --comment "<status>" --json`
9. Commit as you go. Do not leave work untracked.
10. Work autonomously. Record ambiguities and your chosen resolution in the report rather than stopping to ask.

---

## Two decisions made for you

### The six reusable patterns are these

Phase 0 seeded six invented placeholders. These are the real ones from the source brief, and the `patterns` worktree must replace the seeded content with them:

| Name | Meaning |
|---|---|
| **Draft-but-don't-send** | AI drafts an email or customer response; a human approves before it goes out. |
| **Classify-with-confirmation** | AI classifies incoming work; a user confirms before it is routed. |
| **Retrieve-before-reasoning** | AI must fetch policy or process context before recommending anything. |
| **Suggest-don't-write** | AI proposes database updates; a user confirms the write-back. |
| **Evidence-first summary** | AI summarises only from attached source material. |
| **Exception surfacing** | AI flags unusual cases for humans rather than forcing them through automation. |

All six are `polarity=pattern`, `is_seeded=True`.

### "Affected steps" for the scoring rubric

Design §9 refers to "affected steps" for the risk component, but no field links an `AutomationOpportunity` to steps. The Phase 0 report flagged this. Resolution:

```python
affected_steps = WorkflowStep.objects.filter(
    pain_points__in=opportunity.pain_points.all()
).distinct()
```

Workflow-level pain points (`step=None`) cannot contribute a step-level risk signal — that is correct and intended, not a bug to work around. **But they must still contribute to risk via their own `category` and `impact`.** So risk reads two sources: step-level signals from `affected_steps`, and pain-point-level signals from every linked pain point regardless of whether it has a step. Do not silently drop the workflow-level ones.

---

## Worktree: `scoring`

Owns `opportunities/services/scoring.py` and the score endpoint.

- Implement design §9 exactly: the four components, the data-readiness weighting with labelled-history counted double, null propagation, and the seven-rule table.
- **Rules are data, not control flow.** A list of rule objects — id, predicate, recommendation, reason template — evaluated in priority order. Every matching rule fires; `R0` short-circuits; `R6_default` only when the matched set is otherwise empty.
- Populate `matched_rule_ids`, `primary_recommendation`, `rationale` (per-component inputs and contributions, enough for the chat to explain a score), `algorithm_version`.
- Scoring appends an `OpportunityScore`. It never mutates one.
- `POST /api/opportunities/{id}/score/` — the one endpoint you own. Coordinate nothing else with `api`.
- Test the rubric hard: each component at its boundaries, every rule firing and not firing, overlapping rules, and the insufficient-evidence path. This is the most reviewable Python in the project — treat it that way.

## Worktree: `api`

Owns serializers, viewsets, filters, permissions, OpenAPI, and API tests for the domain apps. **Not** the chat endpoint, **not** the proposal endpoints, **not** the score endpoint.

- ModelViewSets over `discovery`, `opportunities`, `prototypes`, `patterns`. Cursor pagination. `DjangoFilterBackend` with the filters in design §10 (business unit, status, value, risk, data readiness).
- `validate_pain_points` **at the serializer level** — the Phase 0 model method only works on saved instances, so it does not cover the create path. See the Phase 0 report.
- Permission classes from `common/permissions.py`. Test the 403 path, not just the happy path.
- drf-spectacular wired so `make types` produces a usable TypeScript client. The generated schema is the contract other worktrees build against — make it accurate.

## Worktree: `assistant-core`

Owns `assistant/context_builder.py`, the read-only tool registry, and citation resolution. **No HTTP, no streaming** — `assistant-stream` owns those.

- `build_context(context_type, object_id, budget_tokens) -> ContextBundle` — a pure function returning rendered blocks, a `ref_map`, and `truncated`.
- Stable ref ids: `[wf:12]`, `[wf:12:step:3]`, `[pp:88]`, `[opp:41]`, `[eval:5:case:2]`.
- Per-context-type token budgets. Deterministic truncation: pain points dropped ascending by `frequency × impact`, then steps ascending by `pain_level`. Set `truncated` and make sure the system prompt says what was dropped.
- Read-only tools: `search_workflows`, `get_opportunity`, `list_evaluations`, `find_patterns`, `compare_opportunities`. Tool results render through the same block format so they get ref ids too.
- Citation resolution: map emitted ref ids back to objects, **drop any id that was never in the context window and log it as a hallucinated citation**. That detection is the point of the whole design — do not skip it.
- Snapshot-test the builder. This is the highest-value unit in the project.

## Worktree: `evaluation`

Owns the prototype runner, the assertion engine, the judge, and eval endpoints.

- `run_evaluation(prototype, prompt_version, test_case_ids) -> EvaluationRun`, executed via the Django 6.0 Tasks API. Enqueue and return the run id; do not block the request.
- Five assertion types: `must_cite`, `must_not_contain`, `must_classify_as`, `must_flag_missing`, `json_schema_matches`. Declarative, JSON-configured, deterministic.
- Three-layer scoring with the precedence in `final_verdict` (already on the model): human > assertions > judge. **The judge never overrides an assertion.** Record `judge_model` separately from the model under test.
- Freeze test cases on first use. Cost cap trips mid-run → remaining cases marked `skipped_cost_cap`, run finishes partial.
- Use `FakeLLMClient` throughout. `AnthropicClient` is still a stub and is not yours.

## Worktree: `patterns`

Owns the pattern library and cross-workspace analysis.

- Replace the six seeded placeholder patterns with the real ones in the table above.
- `GET /api/patterns/emerging/` — cross-workspace analysis grouping repeated shapes across business units.
- `PatternExample` wiring so patterns link to concrete workflows and opportunities.
- Keep it honest: if there is not enough data to claim a pattern is emerging, say so rather than inventing one.

## Worktree: `frontend-shell`

Owns routing, layout, auth, the generated client, and the dashboard. **No review queue, no chat panel** — `frontend-review` owns those.

- React Router structure, app shell, nav.
- JWT login, token storage, refresh, an authenticated fetch wrapper.
- TanStack Query configured with sensible defaults.
- Dashboard, workflow detail, opportunity register with filters, opportunity detail with the score card showing every matched rule and its reason — not just the primary.
- shadcn/ui. Use the generated TypeScript client; do not hand-write API types.
- If an endpoint you need does not exist yet, code against the generated types and stub the call. Note the seam in your report.

---

# Wave 2

Six worktrees are merged. The API, scoring, context builder, evaluation harness, patterns and the read-only frontend all exist on master. `make check` passes; do not break it.

Three run now in parallel. `frontend-review` is held until `proposals` and `assistant-stream` land, because it consumes both.

## Worktree: `assistant-stream`

Owns the chat service, the SSE endpoint, and — newly assigned — the real `AnthropicClient`.

- **Implement `AnthropicClient`.** It is currently a stub raising `NotImplementedError`. Satisfy the `LLMClient` protocol in `assistant/llm/base.py`: `stream` and `complete`, tool-use support, and an `LLMCall` row written for every call with tokens, cost estimate and latency. Sonnet for chat. Respect `LLM_DAILY_COST_CAP` — `check_daily_spend_cap()` already exists, call it.
- `POST /api/chat/sessions/{id}/messages/` streaming over SSE, per design §5. ASGI is already configured.
- The chat service returns an **async iterator**; the view is a thin wrapper. The service must be testable without HTTP.
- Wire the hybrid loop: pre-stuffed anchor context from `assistant-core`'s `ContextBuilder`, plus its read-only tools. Do not rebuild either — they exist and are tested.
- Context is rebuilt every turn with a rolling window of the last 10 messages (design §5). No summarisation.
- Terminal SSE events after the final chunk: `citations`, `proposals`, `done`. Citation resolution is `assistant-core`'s — call it, don't reimplement it.
- **`propose_action` is the only non-read tool.** It writes a `ProposedAction` row and nothing else. If `proposals` has not merged yet, write the row directly and leave acceptance alone — that service is theirs.
- Every test uses `FakeLLMClient`. No test may make a network call.

## Worktree: `proposals`

Owns `assistant/services/proposals.py` and the accept/reject endpoints. Design §6 is the spec — follow it exactly.

- Acceptance order matters: permission check → concurrency check → validation → write → audit.
- **Reviewer or admin only.** `analyst` gets 403. Test that explicitly; `demo.analyst` and `demo.reviewer` now exist for exactly this.
- **Validate at accept time, through the same DRF serializer the public API uses.** Not at propose time. This is the demonstration that the AI path has no privileged back door — make it obvious in the code and say so in a comment.
- Concurrency: if `target.updated_at != target_version`, return **409** with a payload the reviewer can act on. Never silently overwrite.
- On success: write in a transaction, set `applied_content_type` / `applied_object_id`, set `created_via_proposal_id` on the created row, emit an `AuditEvent` with `source=ai_proposal`.
- "Edit then accept" replaces `payload` before validation and records `edited_accepted`.
- Proposable types: `PainPoint`, `AutomationOpportunity` (data-readiness fields included), `TestCase`, `ReusablePattern`. **Create and update only — no deletes.**
- Add a test asserting no code path writes a domain row from an LLM response without passing through acceptance.

## Worktree: `frontend-authoring`

Owns create and edit UI for the domain data. This was missed in wave 1 — the app is currently read-only, so nobody can add a workflow.

- Create and edit forms for `Workflow`, `WorkflowStep`, `PainPoint`, `AutomationOpportunity`, and the opportunity's four data-readiness fields.
- Step reordering in the UI. **Call the existing `reorder_steps` service through the API** — do not renumber client-side; the unique constraint will bite you.
- Validation errors from DRF must surface on the right field, not as a toast. The cross-workflow pain-point rule in particular returns a field error — show it there.
- shadcn form components, TanStack Query mutations with proper invalidation so a created workflow appears without a reload.
- Use the generated TypeScript client. Run `make types` first; do not hand-write API types.
- Delete is out of scope unless the API already exposes it.
- Touch routing and nav as little as you can — `frontend-review` lands in the same files next.
