# `patterns` worktree report

Scope per `docs/plans/2026-08-24-worktree-briefs.md`: pattern library and cross-workspace
analysis. No model or migration changes — `makemigrations --check --dry-run` is clean.

## What was built

**1. Replaced the six seeded placeholder patterns** in `common/management/commands/seed_demo.py`
with the real six from the source brief: Draft-but-don't-send, Classify-with-confirmation,
Retrieve-before-reasoning, Suggest-don't-write, Evidence-first summary, Exception surfacing. All
`polarity=pattern`, `is_seeded=True`, as specified. Wrote description/when_to_use/risks for each
from the one-line brief meaning, since the brief only gave names + a sentence.

**2. `GET /api/patterns/emerging/`** — `patterns/views.py` + `patterns/serializers.py` +
`patterns/urls.py`, wired at `api/patterns/` in `config/urls.py`. `IsAuthenticated` only (design
§10: all three roles can read); no new permission class needed.

**3. `patterns/services/emerging.py`** — the actual cross-workspace analysis, TDD'd
(`patterns/tests/test_emerging.py`, `test_emerging_view.py`, 15 tests total):

- Groups every `AutomationOpportunity` by shape = `(ai_role, human_in_loop_required)`.
- A shape counts as **emerging** only once it spans `min_business_units` (default 2, overridable
  via `?min_business_units=`) distinct business units. Below that, the group is still returned but
  `is_emerging=False` with a `note` explaining why (e.g. "seen in only one business unit").
  This is the honesty requirement in the brief — nothing is called emerging on one data point.
- `matched_patterns`: cross-references `PatternExample` rows already linked to an opportunity (or
  its workflow) in the group, so the endpoint surfaces which library pattern a shape corresponds
  to, when one has been wired. Empty list, not a guess, when nothing is linked.
- Pure function over the ORM, no view/HTTP coupling — same shape as `context_builder`/`scoring`.

**4. `PatternExample` wiring.** Added `_seed_pattern_examples()` to `seed_demo.py`, called after
all workflows/opportunities exist. Linked 4 of the 6 patterns to a genuine seeded instance:

| Pattern | Linked to |
|---|---|
| Draft-but-don't-send | Claims / "Draft acknowledgement email for consultant review" opportunity |
| Classify-with-confirmation | Claims / "Structured extraction of FNOL email details" opportunity |
| Retrieve-before-reasoning | Finance / "Auto-match invoices to POs on exact reference" opportunity |
| Exception surfacing | Motor Underwriting / "New Policy Quoting" workflow (referred quotes *are* the surfaced exceptions) |

**Suggest-don't-write** and **Evidence-first summary** are deliberately left unlinked — no seeded
opportunity has `ai_role=write_back` or `ai_role=summarise`, so any link would be a stretch example
rather than a real one. Same "don't invent a pattern you can't back with evidence" principle the
brief applies to the emerging endpoint, applied here to example-wiring too. Flagging this rather
than forcing a link.

Ran the emerging endpoint against the actual seeded workspace: all three shapes currently present
(classify/Claims, draft/Claims, retrieve/Finance) come back `is_emerging=False` — each is seen in
exactly one business unit so far. That's the correct, honest answer given six workflows across
three business units with only three opportunities seeded outside Claims/Finance overlap; it is
not a bug. Once another worktree or a demo session adds a second opportunity with a matching shape
in a different business unit, the same shape will flip to `is_emerging=True` with no code change.

## Ambiguities and resolutions

1. **No explicit spec for what counts as a "repeated shape."** The brief says "grouping repeated
   shapes across business units" without defining the grouping key. I chose
   `(ai_role, human_in_loop_required)` because it's the one structural pair every
   `AutomationOpportunity` always has populated (unlike pain-point categories, which are
   many-to-many and optional), and it maps directly onto the six named patterns above (each is
   essentially an ai_role + a human-in-loop stance). `min_business_units` is a query param, not a
   hardcoded 2, so a reviewer can tune the threshold without redeploying — mirrors how
   `algorithm_version`/threshold tuning is handled in the scoring rubric.

2. **Whether to auto-link the endpoint's shapes to `ReusablePattern` by name/role matching.**
   Rejected an automatic ai_role→pattern name mapping (e.g. "retrieve always means
   Retrieve-before-reasoning") because that's fabricating a citation the same way the design
   explicitly forbids elsewhere (hallucinated chat citations). Instead `matched_patterns` only
   surfaces patterns that already have a real `PatternExample` row pointing at something in the
   group — an actual link, not an inferred one.

3. **Route placement.** Added `patterns/urls.py` included at `api/patterns/` directly in
   `config/urls.py`, since no router/viewset exists yet for `patterns` (that's `api` worktree's
   job — see design §10, "ModelViewSets over ... patterns"). **Seam for `api` worktree:** when they
   add a `PatternsViewSet` under the same `api/patterns/` prefix via a DRF router, make sure
   `emerging/` doesn't collide with a `<pk>/` detail route — put the `emerging/` path before the
   router include, or move it under the router as a `@action(detail=False)` on the viewset instead
   of a separate `APIView`. I kept it as a standalone `APIView` for worktree isolation; merging it
   into the eventual viewset is a five-minute follow-up, not a redesign.

## Verification

- `ruff check backend` — clean.
- `mypy` over all `services/` dirs including `patterns/services` — clean, 11 source files.
- `makemigrations --check --dry-run` — no changes.
- `pytest backend -q` — 58 passed (45 baseline from Phase 0 + 13 new: 9 in
  `test_emerging.py`, 3 in `test_emerging_view.py`, 1 new assertion in `test_seed_demo.py`).
- `manage.py spectacular` — schema generates cleanly, `/api/patterns/emerging/` present with the
  `min_business_units` query param documented.
- Ran `migrate` + `seed_demo` against real Postgres (`docker compose`, port 5438) and queried
  `find_shape_groups()` directly against the seeded data — output matches the "honest, not
  emerging yet" expectation above.
- Did not touch the frontend; no frontend build run (nothing in this worktree's scope changed it).
