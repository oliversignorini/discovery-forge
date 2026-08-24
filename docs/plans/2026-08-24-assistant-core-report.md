# assistant-core report

Scope per `2026-08-24-worktree-briefs.md`: `assistant/context_builder.py`, the read-only tool
registry, citation resolution. No HTTP, no streaming, no models/migrations changed.

## Environment

- No `.venv`/`node_modules` existed; created both. `pip install -e '.[dev]'` fails on this repo
  layout (`backend/` and `frontend/` both look like top-level packages to setuptools flat-layout
  discovery) — installed the dependency list directly instead (non-editable; nothing imports the
  package by its distribution name, so this is equivalent for local dev).
- `.env` copied from `.env.example`, `POSTGRES_PORT=5436` per this worktree's assignment.
  `docker compose up -d` + `migrate` both clean.
- `npm install` fails on a `typescript` peer-dependency conflict with `openapi-typescript@7.13.0`
  on the currently-resolved npm registry versions; `npm install --legacy-peer-deps` works and
  `typecheck`/`build` both pass clean afterward. Not a code issue — flagging in case another
  worktree hits the same thing fresh.

## What was built

**`assistant/context_builder.py`** — `build_context(context_type, object_id, budget_tokens) ->
ContextBundle`, pure function, no HTTP/LLM calls. Supports `workflow`, `opportunity`, `prototype`,
`evaluation`, `global`.

- `ContextBlock` (ref_id, text, target, droppable, priority) and `ContextBundle` (blocks, ref_map,
  truncated, dropped_ref_ids, `.rendered_text` property that appends a truncation note listing what
  was dropped, so the system prompt can tell the model what it didn't see).
- `RefTarget(content_type, object_id, field)` — `content_type` is `"app_label.model_name"`, resolved
  lazily via `ContentType.objects.get_by_natural_key` only where a citation is actually persisted
  (citations.py), so this module never touches the DB for content types.
- Stable ref ids implemented as specified: `wf:{id}`, `wf:{id}:step:{sequence}`, `pp:{id}`,
  `opp:{id}`. Extended for the object types the design mentions but doesn't give example ref ids
  for: `proto:{id}` (prototype), `proto:{id}:case:{test_case_id}` (test case),
  `eval:{run_id}` (evaluation run), `eval:{run_id}:case:{test_case_id}` (evaluation result),
  `pattern:{id}` (reusable pattern, used only by the `find_patterns` tool).
- Per-context-type token budgets (`DEFAULT_BUDGETS`), overridable via the `budget_tokens` param.
  `estimate_tokens` is `len(text) // 4` — a rough chars-per-token heuristic, not a real tokenizer;
  fine for deterministic truncation, not for cost accounting.
- Truncation: droppable blocks carry a two-part `priority` tuple — `(0, frequency*impact)` for
  pain points, `(1, pain_level)` for steps — so ascending sort exhausts *all* pain points before
  *any* step is touched, matching "pain points dropped ascending by frequency×impact, then steps
  ascending by pain_level" literally (read as two sequential passes, not an interleaved one). Nulls
  treated as 0, so unassessed items are the first to go. Anchor blocks (the object itself, its
  parent workflow, its latest score) are never droppable. Truncation only *removes* blocks — it
  does not reorder the ones that survive, so output order is stable regardless of whether the
  budget was tight.
- Workflow-level pain points (`step=None`) get a `pp:{id}` block same as step-level ones; they
  correctly cannot produce a `wf:...:step:...` ref, consistent with the worktree-briefs resolution
  that they still count via category/impact (that's the `scoring` worktree's concern, not mine —
  I just don't drop them or fail to render them).
- Snapshot-tested (`test_context_builder_snapshot.py`) per the design's explicit call-out that this
  is "the highest-value unit in the project." One caveat: `PainPoint`'s default ordering is
  `-created_at` with no id tiebreaker (same class of issue Phase 0 hit and fixed on
  `OpportunityScore`), so two pain points created in the same test can tie and their *relative*
  order isn't guaranteed — the snapshot asserts that pair as a set rather than an exact sequence.
  Not a context_builder bug; flagging in case a later worktree wants the same `-created_at, -id`
  tiebreak fix applied to `PainPoint.Meta.ordering`. I did not make that change myself — it's a
  model edit and this worktree does not touch models.

**`assistant/tools.py`** — the five read-only tools from design §5, each returning a
`ContextBundle` built from the same `ContextBlock` renderers as `context_builder.py` (imported and
reused, not duplicated): `search_workflows(query)`, `get_opportunity(opportunity_id)`,
`list_evaluations(prototype_id)`, `find_patterns(query)`, `compare_opportunities(opportunity_ids)`.
`TOOL_REGISTRY: dict[str, ToolHandler]` and `run_tool(name, params)` (raises `KeyError` on an
unknown name) are what the `assistant-stream` worktree calls when the model requests a tool. Tool
result blocks are not budget-truncated — they're already scoped to a specific query/id set, and the
caller (assistant-stream) will fold them into the running context under whatever budget remains for
that turn.

**`assistant/services/citations.py`** — `extract_ref_ids(text)` (regex over `[type:id]` and
compound `[type:id:type:id]` forms), `resolve_citations(text, ref_map) -> CitationResolution`
(pure, no DB — splits into `valid: list[ResolvedCitation]` and `hallucinated_ref_ids: list[str]`,
deduped, logs each hallucination via `logging.getLogger(__name__).warning(...)`), and
`persist_citations(message, text, ref_map)` — the DB-writing wrapper `assistant-stream` calls after
a turn completes: resolves, then creates one `ChatCitation` row per valid ref id, and never writes a
row for a hallucinated one. Ref ids never seen in the context window are dropped and logged, never
stored — that's the whole point of the design's grounding-failure detection.

## Deviations / ambiguities and resolutions

1. **Render-helper visibility.** The per-object renderers (`render_workflow_anchor`,
   `render_step_block`, `render_pain_point_block`, `render_opportunity_anchor`,
   `render_prototype_anchor`, `render_test_case_block`, `render_evaluation_anchor`,
   `render_evaluation_result_block`) are public functions in `context_builder.py`, not
   underscore-private, specifically so `tools.py` can reuse them instead of re-rendering the same
   object shape twice. Only the budget/truncation internals (`_finalize`, `_build_*_context`) stay
   private.
2. **`eval:{run_id}:case:{n}` — what "n" is.** The design's example `[eval:5:case:2]` doesn't say
   whether the trailing number is a test case id or a 1-based index into the run. I used the
   `TestCase` id directly (`eval:{run_id}:case:{test_case_id}`) rather than a position index, so the
   ref is stable even if `test_case_ids` on the run gets reordered or a case is later superseded via
   `clone_for_edit()`. Same choice for `proto:{id}:case:{test_case_id}` in the prototype context.
3. **`wf:{id}:step:{n}` — sequence vs. step id.** Used the step's `sequence` number, not its primary
   key, because the rendered text already says "Step 3: ..." and the two should match for a human
   reading a citation. This does mean a ref id could point at a different step after a
   `reorder_steps()` renumber — acceptable, since ref ids are only meant to be stable *within one
   context-build / one chat turn*, and context is rebuilt every turn per design §5.
4. **Global context type.** The design mentions `context_type=global` on `ChatSession` but doesn't
   specify what global context should contain. I rendered a droppable block per workflow (reusing
   `render_workflow_anchor`, forced droppable with priority `(0, workflow.id)` — oldest dropped
   first) with no steps/pain points, on the reasoning that global chat is "ask about the portfolio
   in general" and doesn't anchor to one workflow's detail. No ordering rule exists for this case in
   the design, so I picked oldest-first arbitrarily and documented it here rather than inventing an
   unstated priority scheme.
5. **Controls and systems are not separate ref-able objects.** The design's ref-id examples don't
   include a control or system ref. I fold `Control` rows into the owning step's rendered text
   (comma-joined control types) and `System` into the workflow anchor's `Systems:` line, both
   inline, un-cited individually. If a later worktree needs "the assistant cited this specific
   control," that's a real gap — flagging it rather than inventing a ref format nothing asked for.
6. **Tool results aren't budget-truncated.** Design §5 says tool results "render through the same
   block format so they get ref ids too" but doesn't say they're subject to the per-context-type
   budget. I left them untruncated since a tool call is already a scoped, bounded query (a specific
   opportunity id, a specific prototype's evaluations, a search result set) — truncating on top of
   that felt like solving a problem that doesn't exist yet. `assistant-stream` can wrap `run_tool`
   results in `_finalize`-style truncation later if a tool call turns out to return something huge
   (e.g. an unfiltered `search_workflows("")`).

## What a later worktree will trip over

- **`assistant-stream`** is the consumer of everything here: call `build_context(...)` for anchor
  context, call `run_tool(name, params)` when the model emits a tool call, merge both bundles' text
  into the prompt, then call `persist_citations(message, full_response_text, merged_ref_map)` after
  the stream completes. `ChatMessage.context_truncated` should be set from
  `bundle.truncated` — I did not wire that myself since it requires the streaming loop, which isn't
  mine to build.
- **`ContentType.objects.get_by_natural_key`** in `persist_citations` does one DB hit per distinct
  content type per call (cached within the call via a local dict). Fine at chat-turn scale; not
  optimized further since there was nothing to profile against.
- Per worktree-briefs' "affected steps" resolution note: I did **not** implement any affected-steps
  traversal here — that's the `scoring` worktree's job on `AutomationOpportunity`. The opportunity
  context render surfaces the workflow's pain points (which is what scoring reads from), not a
  computed affected-steps list.

## Checks run

- `ruff check backend` — clean.
- `mypy backend/discovery/services backend/opportunities/services backend/prototypes/services
  backend/assistant/services backend/assistant/llm` — clean (per-Makefile scope; also ran mypy over
  `assistant/context_builder.py` and `assistant/tools.py` directly since they sit outside
  `services/` — also clean).
- `manage.py makemigrations --check --dry-run` — "No changes detected." No models touched.
- `pytest backend` — 65 passed (45 pre-existing + 20 new: 7 context_builder, 1 snapshot, 5
  citations, 7 tools).
- `npm run typecheck && npm run build` — clean (frontend untouched by this worktree).
