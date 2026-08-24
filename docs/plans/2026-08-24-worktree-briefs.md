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
