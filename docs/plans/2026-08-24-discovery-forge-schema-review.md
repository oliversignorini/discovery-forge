# DiscoveryForge — schema & design review

Reviewing the Notion brief *DiscoveryForge — Agentic Discovery Analyst portfolio build* before any code exists.

Decisions already locked: full scope; real LLM calls behind a swappable provider interface; local-only + README screenshots; React from the start with Django admin as the interim UI; three-layer eval scoring (deterministic assertions + LLM judge + human override); JWT auth with roles; pattern library seeded *and* AI-proposable.

Findings are ordered by how expensive they are to fix later.

---

## A. Correctness / data-integrity problems in the sketched models

### A1. Opportunity scores have two homes and no declared winner

`AutomationOpportunity` stores `value_score`, `feasibility_score`, `risk_score`, `data_readiness_score` as editable integers. But MVP 2 defines `score_opportunity()`, which *computes* those same four numbers and returns an `OpportunityScore`. Nothing says which is authoritative, so they will drift — and the chat assistant will confidently quote whichever one it was handed.

**Fix.** Split inputs from outputs:

- `AutomationOpportunity` keeps only human-entered *evidence and judgements* (AI role, human-in-loop required, proposed solution, linked pain points, qualitative notes).
- `OpportunityScore` becomes an **append-only computed snapshot**: the four component scores, a `recommendation`, `rationale` (JSON: which rule fired, what each component contributed), `algorithm_version`, `computed_at`. Never updated in place — recomputing appends a new row.

This buys score history when the rubric changes, an auditable "explain this score" answer for the chat, and a scoring service that is a pure function over the opportunity graph.

### A2. Three overlapping ways to record a decision

The brief names `Decision`, `HumanReview`, *and* `AutomationOpportunity.status`. All three encode "a human decided something".

**Fix.** Drop `Decision`. Keep `HumanReview` as a generic review *event* (generic FK to target, `verdict`, `rationale`, `reviewed_by`, `reviewed_at`); `status` becomes the current-state projection that reviews mutate. One event log, one derived state.

### A3. `BestPractice` and `AntiPattern` are the same table as `ReusablePattern`

Three models with identical shape and a different sign.

**Fix.** One `ReusablePattern` with `polarity` (`pattern` / `best_practice` / `anti_pattern`). `PatternExample` stays as the join to concrete workflows and opportunities.

### A4. `Control` and `DataSource` are named but never specified

They appear in the module-1 model list and nowhere else.

**Recommendation.** Cut `DataSource` (`System` plus `PainPoint.category=data_quality` covers it). Keep `Control` — compliance/control is a genuinely IAG-relevant dimension — defined as attaching to a `WorkflowStep` with `control_type`, `description`, `is_automated`, `owner`.

### A5. No uniqueness constraint on step ordering

`WorkflowStep.sequence` is a plain `PositiveIntegerField`. Duplicate sequences within a workflow are legal, which makes ordering non-deterministic and breaks any "step 3" citation.

**Fix.** `UniqueConstraint(fields=["workflow", "sequence"])`. Consequence: reordering now needs a renumber-inside-a-transaction service (or a deferred constraint on Postgres). Write that service once, test it, and reordering stops being a source of 500s.

### A6. Defaults that fabricate data

`pain_level`, `risk_level`, `frequency`, `impact` all `default=1`; `confidence` `default=3`. An unassessed opportunity is indistinguishable from one genuinely scored "lowest". `confidence=3` is worse — it invents medium confidence for a field nobody filled in.

**Fix.** Assessment fields become `null=True`, with null meaning *not assessed*. Add `IntegerChoices` so the 1–5 scale is documented in code, plus `CheckConstraint`s on range. The scoring service must then handle "insufficient evidence" as a first-class outcome — a better portfolio story than a fake number anyway.

### A7. Cross-workflow referential integrity is unenforced

Two holes:

- `PainPoint.step` can point at a `WorkflowStep` belonging to a *different* `Workflow` than `PainPoint.workflow`.
- `AutomationOpportunity.pain_points` (M2M) can link pain points from any workflow, not just its own.

Neither is catchable by a database constraint in Django without denormalisation.

**Fix.** Validate in `Model.clean()` *and* in the serializer (`validate_pain_points`), and cover both with tests. Exactly the kind of invariant an interviewer pokes at.

### A8. Two sources of truth for "which systems are involved"

`Workflow.systems` is a directly-edited M2M, while `WorkflowStep` also records the system used (free text in the field list). They will disagree, and the assistant will report both.

**Fix.** `WorkflowStep.system` becomes `ForeignKey(System, null=True)`. `Workflow.systems` becomes derived from its steps, never hand-edited.

### A9. `updated_at` is missing everywhere

Only `created_at` appears. Needed for the concurrency check in B2 and for any "what changed since" question. Add a `TimeStampedModel` abstract base used by every domain model.

---

## B. The ProposedAction flow — the centrepiece, and the least specified

### B1. The target is polymorphic, and for creates there is no target at all

"Target object" cannot be a single FK. A proposed *update* points at an existing row; a proposed *create* points at a parent and has no target yet.

```
action_type        create | update
target_ct/_id      nullable — set for updates
parent_ct/_id      nullable — set for creates (e.g. the Workflow a PainPoint goes under)
payload            JSONField — serializer-shaped body
rationale          text
source_message     FK ChatMessage
citations          M2M ChatCitation
status             pending | accepted | edited_accepted | rejected
reviewed_by        FK User (null until reviewed)
reviewed_at        datetime (null until reviewed)
applied_object_id  set after acceptance — links the audit trail to what was written
target_version     target's updated_at captured at propose time
```

### B2. Validate at accept time, not propose time

The world moves between proposal and review. Validation runs through **the same DRF serializer the API uses**, at the moment of acceptance — which is also the cleanest possible demonstration that the AI path has no privileged back door into the database. If `target.updated_at != target_version`, refuse and surface a conflict to the reviewer rather than silently overwriting an edit.

### B3. Provenance must survive acceptance

Once accepted, the created row looks like any other. Add `created_via_proposal` (nullable FK) or `is_ai_originated` to domain models written through this path. Without it, "the AI proposed this" is lost the moment it succeeds — and that provenance is half the governance story.

### B4. Only reviewers accept

`analyst` may create/edit discovery data and trigger proposals; `reviewer` may accept/reject; `admin` everything. Enforce in a DRF permission class; test the 403 path explicitly.

---

## C. Grounded chat — currently a claim, not a mechanism

### C1. Citations must be *produced*, not parsed

The brief has `ChatCitation` but no mechanism guaranteeing the assistant's claims map to real rows. Parsing citations back out of model prose is unreliable.

**Mechanism.** `ContextBuilder` emits context blocks each carrying a stable reference id — `[wf:12:step:3]`, `[pp:88]`, `[eval:5:case:2]`. The system prompt requires every factual claim to carry one of those ids. A post-processor resolves ids to `ChatCitation` rows and drops ids that were never in the context window — a hallucinated citation becomes a *detectable, loggable* event. Uncited claims get flagged in the UI. That is a demonstrable grounding guarantee rather than an assertion.

### C2. No token budget

A workflow with 40 steps, 20 pain points and 6 opportunities will not fit a sensible context window. `ContextBuilder` needs per-context-type budgets, deterministic truncation order (highest impact × frequency first), and a `truncated` marker passed to the model so it can say "I only saw the top 20 steps" instead of answering confidently from a partial view. Silent truncation is the single most likely way this app quietly starts lying.

### C3. Context building belongs in one service, not in views

`ContextBuilder` is the highest-value testable unit in the project: a pure function from (context_type, object_id) to structured context plus a ref map. Snapshot-test it.

---

## D. Evaluation harness

### D1. Runs must pin everything, or cross-run comparison is meaningless

`EvaluationRun` needs `prototype`, `prompt_version`, `provider`, `model_id`, `temperature`, `test_case_set_version`, `started_at`, `finished_at`. Without these, "run 4 scored better than run 2" says nothing.

### D2. Test cases must be immutable once used

Editing a `TestCase` after a run silently rewrites history. Freeze on first use (simpler) or version them and have runs reference a version.

### D3. Three-layer result, with an explicit precedence

```
assertion_results   JSON, deterministic, machine-checked   -> authoritative pass/fail
judge_score         + judge_rationale + judge_model        -> advisory only, never authoritative
human_verdict       + human_notes (nullable)               -> overrides everything when present
final_verdict       derived: human > assertions > judge
```

Also store `raw_output`, `latency_ms`, `token_usage`, `cost_estimate`. Cheap to capture, and they turn the eval screen from a table of opinions into something that looks like a real harness.

**Assertion types worth supporting** (small, declarative, JSON-configured): `must_cite(object_ref)`, `must_not_contain(pattern)`, `must_classify_as(value)`, `must_flag_missing(field)`, `json_schema_matches(schema)`. Five is plenty; each is a few lines and a test.

### D4. The judge must not grade its own homework

Record the judge model separately from the model under test, and prefer a different model, or at minimum a different prompt. Say so in the README — knowing this is a failure mode is itself the signal.

---

## E. LLM integration

### E1. Provider interface

```python
class LLMClient(Protocol):
    def complete(self, messages, *, tools=None, **params) -> LLMResponse: ...
```

Implementations: `AnthropicClient` (live) and `FakeLLMClient` (scripted responses, used by every test and by CI). Selected via settings, so tests are free and deterministic while the demo is real.

### E2. Log every call

An `LLMCall` model — provider, model, prompt hash, token counts, cost estimate, latency, request id — linked to whatever triggered it (chat message or eval result). This is the cost-control story, the debugging story, and a strong portfolio detail that costs almost nothing.

### E3. Never let the assistant hold a database write path

The assistant's tool surface is read-only queries plus `propose_action`. No code path runs from a model response to a domain-table write without passing through a human-reviewed `ProposedAction`. Assert this with a test.

---

## F. Structure

### F1. Monorepo

```
backend/
  config/            settings split: base / local / test
  discovery/         BusinessUnit, System, Workflow, WorkflowStep, PainPoint, Control
  opportunities/     AutomationOpportunity, OpportunityScore, HumanReview
  prototypes/        AgentPrototype, Tool, PromptVersion, TestCase, EvaluationRun, EvaluationResult
  patterns/          ReusablePattern, PatternExample
  assistant/         ChatSession, ChatMessage, ChatCitation, ProposedAction, LLMCall, ContextBuilder
  common/            TimeStampedModel, generic-FK helpers, audit log
frontend/            Vite + React + TypeScript
```

Each app gets a `services/` module. Business logic lives there, not in views and not in React components.

### F2. Dependency direction is a hard rule

`assistant` may import domain apps. **Domain apps must never import `assistant`.** That is why `ProposedAction` uses generic FKs — a domain FK back to `assistant` would invert the dependency and create import cycles. Worth a test that asserts it.

### F3. Scoring rules should be data, not control flow

`determine_next_step()` is where a reviewer looks for actual Python. A nested if-tree reads as undergraduate work. A small declarative rules table — each rule with an id, a predicate, a recommendation, and a human-readable reason — reads as engineering, is exhaustively testable, and lets the chat quote the rule id that fired.

### F4. Tooling

`pyproject.toml`, ruff, mypy over `services/` only (poor value over models), pytest + pytest-django + factory_boy, `.env.example`, seeded synthetic demo data via a management command. Django 6.0 requires Python 3.12+; pin it.

---

## G. Scope observations

Full scope is the decision, so this is sequencing rather than a cut list.

- Modules 1–2 (discovery + opportunity register) are the spine. Nothing else is testable without them.
- `ContextBuilder` (C) and `ProposedAction` (B) carry the portfolio's actual thesis. Budget real time for them; they are not glue.
- The pattern library is the weakest module standing alone, and becomes the strongest demo of the ProposedAction flow once AI-proposed patterns land. Build it *after* proposals work, not before.
- SQLite is fine locally, but two constraints here (deferred unique constraints for step reordering, JSON field querying) are nicer on Postgres. A `docker-compose.yml` with Postgres is worth considering even for a local-only project — it is also a mild portfolio signal.
