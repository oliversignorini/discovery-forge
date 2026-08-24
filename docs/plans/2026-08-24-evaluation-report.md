# `evaluation` worktree report

Scope per `2026-08-24-worktree-briefs.md`: prototype runner, assertion engine, judge, eval
endpoints. Built against the frozen schema — no model or migration changes.

## Environment

`.env` copied from `.env.example`, `POSTGRES_PORT=5437` (this worktree's assigned port).
`pip install -e ".[dev]"` fails here — `pyproject.toml`'s flat layout has both `backend/` and
`frontend/` at repo root, so setuptools refuses to guess a package (`Multiple top-level packages
discovered in a flat-layout`). Installed the same dependency set directly instead
(`pip install "django>=6.0,<6.1" ...` — the exact list from `[project.dependencies]` +
`[project.optional-dependencies.dev]`), which works fine since nothing here actually needs the
project installed as an importable package (`pythonpath = ["backend"]` in `pytest.ini_options`
handles that). Not a code change, just how I got a working venv; worth knowing if other worktrees
hit the same wall.

`docker compose up -d` + `manage.py migrate` clean on Postgres 16 @ 5437.

## What was built

**Assertion engine** (`prototypes/services/assertions.py`) — all five types from design §7:
`must_cite` (checks `[ref_id]` token presence), `must_not_contain` (regex absence),
`must_classify_as` (parses JSON output, field equality), `must_flag_missing` (checks a
`missing_fields` array in the parsed output — see Ambiguity 1), `json_schema_matches` (via
`jsonschema`, schema from the assertion config or falling back to the prototype's
`output_schema`). Declarative, pure, deterministic. Unknown assertion types fail closed rather
than raising. 14 tests.

**Judge** (`prototypes/services/judge.py`) — `run_judge()` builds a judge prompt, calls any
LLMClient-shaped object's `.complete()`, parses a `{"score", "rationale"}` JSON response, clamps
score to [0, 1], and falls back to `score=None` + the raw text as rationale if the response
doesn't parse. Always tagged with the `judge_model` passed in, kept separate from the model under
test. 3 tests.

**Cost cap** (`prototypes/services/cost.py`) — `check_prototype_cost_cap()` sums today's
`EvaluationResult.cost_estimate` against `settings.LLM_DAILY_COST_CAP`. See Ambiguity 2 for why
this is a local ledger rather than the shared one in `assistant.llm.base`. 3 tests.

**Context provider seam** (`prototypes/services/context.py`) — see Ambiguity 3. A `ContextProvider`
Protocol + `StubContextProvider` default (renders opportunity/workflow into one anchor block, no
budget/truncation), resolved via `settings.PROTOTYPE_CONTEXT_PROVIDER` (dotted path, same pattern
as `LLM_CLIENT`). 3 tests.

**Runner** (`prototypes/services/runner.py`) —
- `run_evaluation(prototype, prompt_version, test_case_ids, *, triggered_by=None) -> EvaluationRun`:
  validates the prompt version and test cases belong to the prototype, freezes each test case
  (`TestCase.freeze()` — first-use freezing from design §4.3), creates the `EvaluationRun` row,
  enqueues `execute_evaluation_run.enqueue(run.pk)` via the Django 6.0 Tasks API, returns
  immediately.
- `execute_run(run_id, llm_client)`: the actual async work, taking the LLM client as a plain
  parameter (see Ambiguity 4 on why). Per test case, in `test_case_ids` order: checks the cost cap
  (skips + records `skipped_cost_cap` and continues to the next case if tripped — see Ambiguity 2
  on how "marked" is represented without a model field), builds context, calls the model, runs
  assertions, runs the judge, does a lightweight per-run citation check (Ambiguity 5), estimates
  cost (Ambiguity 6), and writes one `EvaluationResult`. Sets `EvaluationRun.started_at` /
  `finished_at`.
- `execute_evaluation_run`: the `@task`-decorated entry point — the *only* place that resolves the
  real LLM client via `import_string(settings.LLM_CLIENT)`; everything else is testable without it.
- TASKS backend already correct per design (`DummyBackend` in test — enqueue asserted, nothing
  executes; `ImmediateBackend` in local). 7 tests, including two that exercise the cost-cap
  mid-run behaviour end to end.

**Endpoint** — `POST /api/prototypes/{id}/evaluate/` (`prototypes/views.py`, `serializers.py`,
`urls.py`, wired additively into `config/urls.py` via `path("api/", include("prototypes.urls"))`).
Validates `prompt_version_id` + `test_case_ids` belong to the prototype (400 on mismatch), calls
`run_evaluation()`, returns `{"run_id", "status": "enqueued"}` with 202. `IsAuthenticated` only —
see Ambiguity 7 on role-gating. Wired into `drf-spectacular` (`@extend_schema`) so
`manage.py spectacular` stays clean; verified full schema generation still succeeds. 4 tests.

All new code is under `prototypes/` — I did not touch `discovery`, `opportunities`, `patterns`, or
`assistant` beyond the additive `config/urls.py` include and a `jsonschema` dependency added to
`pyproject.toml` (I use it directly in `assertions.py`, not just transitively via
drf-spectacular).

## Verification

- `pytest backend -q` → 79 passed (was 45 at Phase 0 handoff; +34 all in `prototypes/`).
- `ruff check backend` → clean.
- `mypy` over every app's `services/` + `assistant/llm` → clean.
- `manage.py makemigrations --check --dry-run` → `No changes detected`.
- `manage.py check` → no issues.
- `manage.py spectacular` → 0 errors, 0 warnings (checked after adding `@extend_schema` to the one
  APIView I added).
- No frontend changes, so `npm run typecheck && npm run build` wasn't re-run.

## Ambiguities and the calls I made

1. **`must_flag_missing` contract.** Design says this assertion "checks output identifies a
   deliberately absent field" but doesn't specify the output shape. I require the prototype's JSON
   output to include a `missing_fields` array and check the field name is in it
   (`{"missing_fields": ["customer_dob"]}`). A future prototype's `output_schema` should declare
   this array if it wants to use the assertion. Documented in the assertion's own module docstring.

2. **Cost cap is a local ledger, not the shared one.** `assistant.llm.base.check_daily_spend_cap()`
   sums `assistant.models.LLMCall.cost_estimate`, but `prototypes` may not import `assistant`
   (architecture test — confirmed it scans test files too, and flags bare string literals matching
   `^assistant\.[A-Za-z_]`, not just imports, so I couldn't even reference the dotted path as a
   string). I built a parallel enforcement in `prototypes/services/cost.py` against
   `EvaluationResult.cost_estimate`, same `settings.LLM_DAILY_COST_CAP` value. **This means a
   demo that runs both chat and prototype evaluations on the same day has two independent budgets,
   not one shared cap** — a chat-heavy day won't count against prototype runs and vice versa. A
   true shared cap needs a ledger both apps can write to without either importing the other (maybe
   a `common`-level spend table, or `assistant` polling `EvaluationResult` the same way it polls its
   own `LLMCall`s) — I'd flag this for whoever integrates the two, not fix it unilaterally since it
   touches `common`'s frozen schema question.

   Relatedly: **`skipped_cost_cap` has no model field to record it in** (`EvaluationResult` has no
   status/outcome field). I encode it as `token_usage = {"status": "skipped_cost_cap"}` — chosen
   because `token_usage` is already a free-form JSONField with no other consumer yet, and it keeps
   `assertion_results` empty (so `final_verdict` correctly reads as "not evaluated" — `None` — for
   a skipped case, not a fabricated pass or fail). A dedicated field would be cleaner but is a model
   change, which is out of scope here.

3. **Context building is stubbed behind a settings-resolved seam, not implemented for real.**
   Design §7 says the runner "builds context from the prototype's `context_recipe`" — that's
   `assistant.context_builder.build_context()`, owned by `assistant-core`, which doesn't exist yet
   and which `prototypes` can never import regardless. `PROTOTYPE_CONTEXT_PROVIDER` (a
   `LLM_CLIENT`-style dotted-path setting) is the seam: `StubContextProvider` (default) renders one
   plain anchor block from the opportunity/workflow ORM directly, no token budgeting, no
   truncation. Whoever finishes `assistant-core` should point this setting at a small adapter over
   the real `ContextBuilder` (living in `assistant`, which *may* import `prototypes`) rather than
   have the runner call it directly.

4. **The LLM client is dependency-injected, not resolved deep inside runner logic.** `judge.py` and
   `execute_run()` take `llm_client` as a plain parameter; only `execute_evaluation_run` (the
   `@task`-decorated entry point) resolves it via `import_string(settings.LLM_CLIENT)`. This is
   partly an architecture necessity (can't statically import `assistant.llm.fake.FakeLLMClient`,
   even in tests — see below) and partly good practice regardless. Tests use a small local
   `_ScriptedLLMClient` double (duck-typed to the same `stream`/`complete` shape as
   `assistant.llm.base.LLMClient`) rather than the real `FakeLLMClient` — I confirmed
   `common/tests/test_architecture.py` scans every `.py` file including `tests/`, and its detector
   flags any string constant *starting with* `assistant.`, so even writing
   `"assistant.llm.fake.FakeLLMClient"` as a literal in a test (e.g. to pass to
   `override_settings(LLM_CLIENT=...)`) would trip it. The brief's "Use `FakeLLMClient` throughout"
   is satisfied at the production settings layer (`settings.LLM_CLIENT` still defaults to
   `assistant.llm.fake.FakeLLMClient`, resolved dynamically, never a static import) — my tests just
   can't reference that value by name.

5. **Hallucination/citation flags on `EvaluationResult` are a lightweight per-run check, not the
   full chat citation resolver.** Design §5's citation resolution (drop ref ids never in the
   context window, log as hallucinated) is scoped to grounded chat (`ChatCitation` model,
   assistant-core/assistant-stream's job). There's no `ChatCitation`-equivalent for prototype runs
   in the schema, so I implemented a narrower analog directly in the runner: regex-extract
   `[ref:id]`-shaped tokens from `raw_output`, check each against *this run's own* `ref_map` (from
   the context provider). `citation_flag` = at least one such token found; `hallucination_flag` =
   at least one found that wasn't in the ref_map. This only exists because I had the ref_map on
   hand anyway from context building — it's a reasonable stand-in but not the same guarantee the
   full chat path gives (no separate audit row, no per-citation resolution).

6. **Cost estimate uses placeholder per-1k-token rates**, since design gives no pricing table and
   `AnthropicClient` is still a stub (`$0.003`/`$0.015` per 1k input/output tokens, Sonnet-ish,
   defined as constants in `runner.py`). Exists only to make `cost_estimate` and the cost cap
   non-trivial and testable; trivially swappable for real pricing later.

7. **No role-gating specified for `POST /evaluate/`.** Design §10's role matrix lists what
   `analyst`/`reviewer`/`admin` can do but doesn't mention triggering evaluation runs specifically.
   Defaulted to `IsAuthenticated` only. The `api` worktree owns permission wiring generally and can
   tighten this if a specific role should be required.

8. **`prototype_version`/`test_case` ownership validated at both the serializer and the service
   layer** (`run_evaluation()` re-validates even though the view's serializer already checked) —
   deliberate defense in depth since `run_evaluation()` is a public service function another
   caller (admin action, management command, another worktree) could invoke directly without going
   through the serializer.

## Seams for other worktrees

- **`assistant-core`**: point `settings.PROTOTYPE_CONTEXT_PROVIDER` at a real adapter over
  `ContextBuilder` once it exists (see Ambiguity 3). The `ContextProvider` Protocol
  (`prototypes/services/context.py`) is the shape to implement: `build(prototype, test_case) ->
  ContextResult(system_prompt_suffix, ref_map, truncated)`.
- **Whoever unifies the daily spend cap** (see Ambiguity 2): `prototypes` and `assistant` currently
  enforce `LLM_DAILY_COST_CAP` against two separate tables. Fine for a demo, not fine for a shared
  production cap.
- **`api` worktree**: I did not build `ModelViewSet`s for any `prototypes` models (that's yours per
  the brief) — only the one non-CRUD `/evaluate/` endpoint design §10 lists under this worktree.
  Frontend polling for run status/results should go through your `EvaluationRun`/`EvaluationResult`
  viewsets, not a new endpoint from me.
- **`patterns`/`frontend-*`**: no overlap encountered.
