# Scoring worktree — report

Scope per `2026-08-24-worktree-briefs.md`: `opportunities/services/scoring.py` and
`POST /api/opportunities/{id}/score/`. Nothing else touched.

## Environment

No `.venv`/`node_modules` existed. `pip install -e '.[dev]'` fails on this repo layout
(`backend`/`frontend` both at root → setuptools flat-layout ambiguity, same as any worktree
would hit) — installed the dependency list from `pyproject.toml` directly instead, non-editable.
`pythonpath = ["backend"]` in `pytest.ini` makes that unnecessary anyway. `.env` copied from
`.env.example` with `POSTGRES_PORT=5434` per instructions; `docker compose up -d` came up clean
on that port, no conflicts. Frontend untouched — no `node_modules` installed, no frontend build
run (rule 6 only requires it "if you touched it").

## What was built

**`opportunities/services/scoring.py`** — pure functions, no view/serializer logic inside:

- `compute_value`, `compute_feasibility`, `compute_risk`, `compute_data_readiness` — each
  returns `(score: int | None, rationale: dict)`. Null propagates per component; the rationale
  dict always explains why, whether scored or `None`.
- `Rule` dataclass + `RULES` — the seven rules as data, in priority order, each with a
  `predicate`, `recommendation`, and `reason_template`. `apply_rules()` returns every matching
  rule; R0 short-circuits; R6 only fires when the matched set is otherwise empty.
- `compute_and_save_score(opportunity)` — orchestrates the four components + rules, builds a
  per-component + per-rule `rationale` JSON, and appends an `OpportunityScore` row. Never
  mutates an existing row.

**`opportunities/views.py` / `serializers.py` / `permissions.py` / `urls.py`** —
`OpportunityScoreView` (`APIView`, not a viewset — this is the one non-CRUD endpoint I own),
wired at `POST /api/opportunities/{id}/score/` in `config/urls.py`. `CanScoreOpportunity`
permission: any of analyst/reviewer/admin (see Ambiguity 5). `OpportunityScoreSerializer` is a
read-only output serializer scoped to this endpoint — see the seam note below for `api`.

## Tests

98 tests pass (56 new). One file per concern, TDD'd component-by-component (watched each fail
for the right reason — `ImportError`/`ModuleNotFoundError` on the not-yet-written function —
before implementing):

- `test_scoring_value.py` — no pain points, no volume, no severity-capable pain point (all →
  `None`), band boundaries, affected-step scoping (unrelated steps don't count), missing
  per-step effort treated as 0 not blocking.
- `test_scoring_feasibility.py` — baseline 5, systems-touched penalty tiers, ai_role penalty,
  step-count penalty, combined clamp to 1.
- `test_scoring_risk.py` — no pain points → `None`, baseline 1, max step risk_level tiers,
  control presence, category=control / category=customer pain points (including workflow-level,
  no step), ai_role, human-in-loop reduction and its floor at 2 (including the case where the
  floor *raises* the score above the unreduced baseline).
- `test_scoring_data_readiness.py` — `None` on each of the four unknown inputs individually,
  full-YES max score, partial/no mix, data-quality penalty capped at −2, low-confidence penalty
  (and its absence when no linked pain point has confidence), floor at 0.
- `test_scoring_rules.py` — R0 firing on each component individually, every rule firing and not
  firing, an overlapping case (R2 + R3 both fire, R2 primary since higher priority), R6 only
  when nothing else matches, R1/R5 mutual exclusion by construction.
- `test_scoring_compute_and_save.py` — appends not replaces, prior scores never mutated,
  `matched_rule_ids`/`primary_recommendation` populated correctly, the insufficient-evidence
  path end-to-end, rationale has all four component breakdowns.
- `test_score_endpoint.py` — 401 unauthenticated, 403 role-less, 201 + score body on success,
  404 unknown opportunity, repeated calls append not replace.

`make check`'s underlying commands all pass: `ruff check backend` clean, `mypy` over every
`services/` package (incl. `opportunities/services`) clean, `makemigrations --check --dry-run`
→ **no changes** (no models touched, as required), `pytest backend -q` → 98 passed.

## Ambiguities and the calls I made

1. **"Affected steps" for value and feasibility.** The worktree brief resolves this explicitly
   for *risk* only ("risk reads two sources..."). For *value* and *feasibility* the design gives
   no equivalent resolution. I used the same `affected_steps` derivation
   (`WorkflowStep.objects.filter(pain_points__in=opportunity.pain_points.all())`) for all three
   components, since it's the only concrete satisfaction of "affected steps" the schema
   supports. For feasibility's "distinct systems touched" specifically, I scoped it to the
   *opportunity's* affected steps (not `workflow.systems`, which is workflow-wide) — feasibility
   is about this specific automation's integration surface, not the whole workflow's.

2. **Missing per-step `manual_effort_minutes` on an affected step doesn't block value.** I
   treat a `None` effort as 0 minutes rather than making the whole `value` component `None`.
   Rationale: not every step needs recorded effort for value to still mean something (the
   pain-point/volume evidence is the real gate); blocking on any single unrecorded step would
   make partially-evidenced opportunities permanently `insufficient_evidence`. Value *does*
   still return `None` if there are literally no pain points, no `volume_per_month`, or no
   pain point with both `frequency` and `impact` set — those are the genuine evidence gates.

3. **Risk's numeric formula was underspecified.** Design §9 lists risk's *drivers* (max
   step risk_level, control presence, category=control/customer pain points, ai_role) but gives
   no point values, unlike value and feasibility which have explicit tables. I built a defensible
   scale: baseline 1; step risk_level 3/4/5 → +1/+2/+3 (1-2 → +0); +1 each for control presence,
   category=control, category=customer; +1 for orchestrate/write_back ai_role; clamp 1-5; then
   the human-in-loop −1/floor-2 adjustment. `algorithm_version="v1"` exists precisely so this can
   be retuned later without corrupting history — flagging it as the one component where I
   invented the numbers rather than transcribing them.

4. **Data readiness's `data_quality` pain-point penalty reads "on the workflow" as workflow-wide,
   not opportunity-linked** — i.e. `workflow.pain_points.filter(category=data_quality)`, not
   `opportunity.pain_points.filter(...)`. The design text says "− 1 per `data_quality` pain point
   **on the workflow**", in contrast to the adjacent bullet which explicitly says "**linked**
   pain points" for the confidence penalty. I read that wording difference as deliberate: data
   readiness is about the workflow's underlying data situation, which a pain point can evidence
   even if it isn't (yet) linked to this specific opportunity. The confidence penalty, by
   contrast, does use `opportunity.pain_points.all()` per the explicit "linked" wording.

5. **Score-endpoint permission.** Design §10 doesn't name a role restriction for `POST
   .../score/` specifically (only for proposal accept/reject, which is reviewer/admin-only).
   Scoring computes and appends a derived row, doesn't write opportunity evidence, and isn't a
   destructive action, so I allowed all three roles (analyst/reviewer/admin) rather than
   restricting to reviewer+. Tested the 403 path for a user with no role at all, per rule 6.

6. **Band boundary inclusivity.** Design's value table ("< 5", "5–20", "20–60", "60–160", "> 160")
   and data-readiness bands ("0–1", "2–3", "4–5", "6–7", "8–10") don't state whether the shared
   boundary belongs to the lower or upper band. I made each band's *stated upper bound* inclusive
   (`<=`) and the next band start exclusive, e.g. `value_raw <= 20` → band 2, `value_raw <= 21`... 
   is unreachable since 21 falls in the next range's `<= 60`. Consistent, not tested against any
   external source since none exists.

## Seams for other worktrees

- **`opportunities/serializers.py` now exists**, containing only `OpportunityScoreSerializer`
  (read-only, output-only, scoped to the score endpoint). The `api` worktree will add its own
  serializers to this same module for the CRUD viewsets — expect a merge conflict on this file,
  not a design conflict. Same for `opportunities/views.py`, `urls.py`, `permissions.py` — all new
  files, all currently containing only score-endpoint code.
- **`config/urls.py`** now has one added line: `path("api/", include("opportunities.urls"))`.
  When `api` adds its router-based CRUD urls for opportunities, it'll likely want its own
  `include()` at a compatible prefix — flagging so it's a deliberate merge, not an accidental
  double-registration of `api/opportunities/...`.
- **`CanScoreOpportunity`** in `opportunities/permissions.py` duplicates the any-of-three-roles
  check that `common/permissions.py` doesn't currently expose as a single class (it has
  `IsAnalyst`/`IsReviewer`/`IsAdmin`/`IsReviewerOrAdmin` but no `IsAnyRole`). If `api` ends up
  wanting the same "any authenticated role" gate elsewhere, it may be worth promoting this into
  `common/permissions.py` rather than each worktree reinventing it — noting it rather than doing
  it myself, since `common` is out of my section.
- **Rationale JSON shape** (`{"value": {"score": ..., ...}, "feasibility": {...}, "risk": {...},
  "data_readiness": {...}, "rules": [{"id", "recommendation", "reason"}, ...]}`) is not specified
  anywhere except "enough for the chat to explain a score" (worktree brief). `assistant-core`
  will read this when rendering opportunity context/citations — the shape is stable but not
  contractually frozen; happy to adjust field names if that worktree needs something different,
  since nothing else currently depends on it.
