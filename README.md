# DiscoveryForge

[![check](https://github.com/oliversignorini/discovery-forge/actions/workflows/check.yml/badge.svg)](https://github.com/oliversignorini/discovery-forge/actions/workflows/check.yml)
[![licence: MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)

An "agentic discovery analyst" — a Django REST + React application for mapping messy business
workflows, identifying where AI could plausibly help, and scoring those opportunities against a
real rubric instead of a gut feeling.

**The assistant can analyse and propose database changes, but no code path exists from a model
response to a domain-table write.** Every write passes a human reviewer and lands in an audit
log. `backend/assistant/tests/test_no_llm_write_backdoor.py` asserts this structurally, by
walking every domain app's source for a write path that skips `ProposedAction`.

That guarantee, not the AI itself, is the thing this project is arguing for.

## Three things that make it not a CRUD app

**No AI write path.** The assistant's tool surface is read-only queries plus one `propose_action`
tool, which writes a `ProposedAction` row — never a domain row. Acceptance runs the payload
through the same DRF serializer the public API uses, checks the target hasn't changed since the
proposal was made (409 on conflict, no silent overwrite), and only a `reviewer` or `admin` role
can do it (`analyst` gets a 403, tested explicitly). Accepted or not, an `AuditEvent` records what
happened. There is no delete path at all — retiring something is a proposed status change, not a
destructive action.

**A real evaluation harness.** Agent prototypes run against frozen test cases in three layers:
deterministic assertions (`must_cite`, `must_not_contain`, `must_classify_as`, `must_flag_missing`,
`json_schema_matches`) decide pass/fail and are authoritative; an LLM judge scores the fuzzy
dimensions — tone, completeness — and is recorded but never overrides an assertion; a human
verdict, when set, overrides both. `EvaluationResult.final_verdict` documents that precedence in
one property, tested at every level. The judge is a different model from the one under test, on
purpose — grading your own homework is a known failure mode, and the README says so rather than
hiding it.

**Grounded chat with detectable hallucinated citations.** `ContextBuilder` renders the objects fed
to the model as blocks, each carrying a stable reference id (`[wf:12:step:3]`, `[pp:88]`). The
system prompt requires every factual claim to cite one. After the model responds, a
post-processor resolves emitted ids against the ids that were actually in context — any id the
model invents is dropped and logged as a hallucinated citation, and any claim with no citation is
flagged in the UI. That turns "the assistant is grounded" from a claim into something a test can
check.

## Architecture

```mermaid
flowchart TD
    subgraph frontend["React (Vite, TypeScript)"]
        UI["dashboard · workflow · opportunity · review queue · chat widget<br/>TanStack Query over a generated OpenAPI client"]
    end

    subgraph api["DRF API layer"]
        API["serializers · viewsets · filters · permissions"]
    end

    subgraph services["Service layer — all business logic lives here"]
        SVC["scoring · context_builder · prototype_runner · evaluation · proposals · audit"]
    end

    subgraph models["Domain models — Django ORM, constraints, validation"]
        DOM["discovery · opportunities · prototypes · patterns · common"]
    end

    subgraph llm["LLMClient protocol"]
        LLM["AnthropicClient  |  FakeLLMClient (every test)"]
    end

    UI -- "JSON + SSE" --> API
    API --> SVC
    SVC --> DOM
    SVC --> LLM

    ASSIST["assistant app<br/>(chat, citations, ProposedAction)"] -.->|"may import"| DOM
    DOM -.->|"never imports"| ASSIST
```

Rules the codebase enforces, not just documents:

- **Views contain no business logic.** They validate, delegate to a service, and serialise.
- **`assistant` may import domain apps. Domain apps never import `assistant`** — enforced by
  `common/tests/test_architecture.py`, which walks the AST of every non-`assistant` app for both
  literal imports and string-based lazy FK references (a bare `import` check would have missed a
  real violation the design caught: a `ForeignKey("assistant.ProposedAction", ...)` on a `common`
  model, which resolves as a string, not an `ast.Import` node).
- **`common` is the foundation layer.** Everything may depend on it; it depends on nothing above
  it. The architecture test covers `common` for exactly this reason.
- **Only services write `AuditEvent`.** Views and serializers never do. (Admin-panel writes are
  the one exception — see Design decisions.)

## Demo flow

The seeded Claims / First Notice of Loss (FNOL) workflow, walked end to end.

**1. Capture the workflow** — steps, pain points, systems touched, all editable, none fabricated.

![Workflow detail](docs/screenshots/workflow-detail.png)

**2. Identify the opportunity** — an opportunity links back to the pain points it addresses and
states its AI role and whether a human stays in the loop.

**3. Score it** — the rubric runs on value (hours/month reclaimed), feasibility (integration
surface), risk (customer/control exposure), and data readiness (human-assessed, on purpose — see
below). Every matching rule fires, not just the primary one, and the score card shows why.

![Opportunity score card](docs/screenshots/opportunity-detail-score.png)

**3b. …or not, honestly** — if any input to a score component is missing, that component is
`None`, not a guess. The recommendation becomes `gather_evidence` and the UI renders the missing
tile dashed rather than showing a fabricated number.

![Insufficient evidence, dashed treatment](docs/screenshots/opportunity-insufficient-evidence.png)

**4. Review the register** — filterable by business unit, status, value, risk, data readiness, and
recommendation.

![Opportunity register with filters](docs/screenshots/opportunity-register.png)

**5. Ask the assistant** — the chat widget is context-aware (it knows which workflow, opportunity,
or evaluation you're looking at) and shows that context explicitly.

![Chat widget with context indicator](docs/screenshots/chat-widget.png)

**6. Review a proposed change** — every AI-proposed create/update lands here first, as a field-by
field diff against current state, with the rationale and the citations that produced it, each
linking back to the source object.

![Review queue diff](docs/screenshots/review-queue.png)

**7. Evaluation results, three layers** — assertions, judge, human, with the precedence visible on
one result. (There is no dedicated frontend screen for this yet — see Limitations — so this is
Django admin.)

![Evaluation result, three scoring layers](docs/screenshots/evaluation-result.png)

**Also: Django admin**, kept and fully configured as the interim UI for anything the React app
doesn't cover yet, and the repair tool for seed data.

![Django admin index](docs/screenshots/django-admin.png)

**And: dark mode**, because the toggle exists.

![Dark theme](docs/screenshots/dark-theme.png)

## Local setup

Requires Docker (for Postgres) and Python 3.12+.

```bash
python -m venv .venv
.venv/Scripts/python.exe -m pip install -e ".[dev]"
cp .env.example .env              # edit POSTGRES_PORT if 5433 is taken locally
docker compose up -d
cd backend
../.venv/Scripts/python.exe manage.py migrate
../.venv/Scripts/python.exe manage.py seed_demo
cd ..
```

`seed_demo` creates two of the three demo logins — `demo.analyst` / `demo` and `demo.reviewer` /
`demo` — but not an admin account. Create that separately:

```bash
cd backend
../.venv/Scripts/python.exe manage.py createsuperuser
cd ..
```

Then the frontend, and the generated API types it depends on:

```bash
cd frontend && npm install && cd ..
make types      # generates frontend/src/api/schema.d.ts from the live OpenAPI schema
```

Run both dev servers (any two free ports work; these are just examples):

```bash
cd backend && ../.venv/Scripts/python.exe manage.py runserver 8400
cd frontend && VITE_API_TARGET=http://localhost:8400 npx vite --port 4400 --strictPort
```

Open `http://localhost:4400` and sign in as `demo.analyst` / `demo`, `demo.reviewer` / `demo`, or
the admin account you just created. Django admin is at `http://localhost:8400/admin/`.

By default `LLM_CLIENT` is `assistant.llm.fake.FakeLLMClient` — chat and evaluations work
out of the box with scripted responses and cost nothing. To use a real Anthropic key, set
`LLM_CLIENT=assistant.llm.anthropic_client.AnthropicClient` and `ANTHROPIC_API_KEY` in `.env`, and
read the note in Limitations first.

_These instructions were followed from a clean checkout — a fresh venv, a fresh `.env`, a new
Postgres container on a non-default port — to write this README._

## Design decisions worth defending

- **Scores are append-only computed snapshots, not editable fields.** `OpportunityScore` rows are
  never updated in place; recomputing appends a new one with a bumped `algorithm_version`. That
  buys score history for free and means the chat can quote exactly which rule produced a given
  number, at the time it produced it.
- **Null means "not assessed" and propagates.** An unscored component is `None`, not a fabricated
  low score. If any scoring input is `unknown`, the whole `data_readiness` component is `None` and
  the recommendation becomes `gather_evidence`, naming what's missing. A confident wrong number is
  worse than an honest blank.
- **Provenance is an id, not a foreign key.** The four AI-proposable model types carry
  `created_via_proposal_id = PositiveBigIntegerField(null=True)` — no database constraint, no
  reverse relation. A real FK would mean those apps import `assistant`, which inverts the one
  dependency rule the architecture test enforces. The one real FK in the flow —
  `ProposedAction.applied_object` — lives in `assistant`, the app allowed to know both sides.
- **The assistant may propose evidence but never a score.** Scores are computed outputs of a rubric,
  not something with an opinion attached. Letting the assistant propose a score would mean
  proposing a conclusion instead of the evidence behind one, so the proposable types are pain
  points, opportunities (including the human-entered data-readiness inputs), test cases, and
  patterns — never `OpportunityScore` itself.
- **Data readiness is partly human-assessed, by design.** There's no honest way to fully derive
  whether data is labelled, structured, or privacy-constrained from the ORM alone — pretending
  otherwise would be exactly the kind of overclaim this project argues against. The assistant may
  *propose* readiness values from evidence it can see, but only through the same reviewed
  `ProposedAction` path as everything else.

## Limitations

- **The live chat path has never been run against a real Anthropic API key.** `AnthropicClient` is
  implemented and unit-tested against a scripted fake client; no real call has ever been made.
  `propose_action` firing mid-conversation and arriving as an SSE `proposals` event is implemented
  and type-checked, but has never been observed against a live model. Every chat screenshot in
  this README used `FakeLLMClient`. This is the single largest unverified claim in the project.
- **No prototype-lab or pattern-library screens in the frontend yet.** Both are fully modelled and
  API-backed (`AgentPrototype`, `Tool`, `PromptVersion`, `TestCase`, `EvaluationRun`,
  `EvaluationResult`, `ReusablePattern`), and evaluations can be triggered and inspected through the
  API and Django admin — the evaluation-results screenshot above is admin, not a dedicated screen.
- **No pagination past the first page** in chat history or the review queue (25 rows each). Fine
  for the seeded demo, not for scale.
- **`TestCase` has no create/edit UI.** A proposed test case falls back to a raw JSON editor in
  the review queue.
- **CI is a single job and runs the same checks as `make check`.** It is not a matrix; it tests
  one Python version, one Node version, one database.
- **Local only, synthetic data only.** No deployment story, no production-readiness or
  enterprise-scale claim. The seeded workspace is three business units and six workflows, with
  Claims/FNOL built out in depth and the other two left thin.
- **Admin writes bypass the service layer.** Editing a row in Django admin does not produce an
  `AuditEvent` — admin is an operator tool, not part of the governed write path.

## Tech stack

Python 3.12, Django 6.0 (ASGI/Uvicorn), Django REST Framework + drf-spectacular, SimpleJWT,
django-filter, Postgres via `psycopg`, django-tasks (database backend for evaluation runs, no
Celery/Redis), Anthropic SDK behind an `LLMClient` protocol. Vite + React + TypeScript, TanStack
Query, shadcn/ui + Tailwind, React Router, a TypeScript client generated from the live OpenAPI
schema.

## Commands

```bash
make check    # ruff + mypy + makemigrations --check --dry-run + pytest + frontend typecheck/build — the same checks CI runs
make lint     # ruff check backend
make mypy     # mypy over the whole backend
make test     # pytest backend  (276 tests)
make types    # regenerate the OpenAPI schema and the TypeScript client from it
make seed     # docker compose up -d db, migrate, seed_demo
```
