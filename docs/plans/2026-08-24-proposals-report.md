# `proposals` worktree report

Scope: `assistant/services/proposals.py` (the ProposedAction acceptance/rejection
service) and the accept/reject endpoints (design §6). Built against the frozen
Phase 0 schema and the already-merged `api` worktree's serializers — no model or
migration changes.

## Environment

- `.venv` + `pip install -e ".[dev]"` worked cleanly this time (the `api` report's
  editable-install failure didn't reproduce — worth someone re-checking whether
  that was fixed or was a transient environment issue on their machine).
- `.env` from `.env.example`, `POSTGRES_PORT=5435` per this worktree's assignment.
  `docker compose up -d`, `migrate`, `seed_demo` all clean.
- Did not touch `frontend/` — this worktree's scope is backend-only (accept/reject
  endpoints), so `npm install`/`make types` were not run.

## What was built

**`assistant/services/proposals.py`** — `accept_proposed_action()` and
`reject_proposed_action()`, implementing design §6's exact acceptance order:

1. **Permission** — `reviewer` or `admin` only (`common.roles.has_any_role`),
   raises `ProposalPermissionDenied` otherwise. Checked in the service itself
   (not just the view) so it's unit-testable without HTTP, per the brief.
2. **Pending-only** — both accept and reject additionally require
   `status == PENDING`; acting twice on the same proposal raises
   `ProposalNotPending`. Not explicitly required by design §6's five steps, but
   necessary for the semantics to make sense (see Ambiguities #2).
3. **Concurrency** — for `action_type=update`, compares `target.updated_at` to
   the proposal's stored `target_version`; mismatch raises
   `ProposalConcurrencyConflict` (view maps to 409 with `current_updated_at` in
   the body). A deleted target raises `ProposalTargetMissing` (also 409) rather
   than a 500.
4. **Validation** — instantiates the *same* `ModelSerializer` the public API uses
   (`PainPointSerializer`, `AutomationOpportunitySerializer`, `TestCaseSerializer`,
   `ReusablePatternSerializer` — all imported as-is from `discovery`/
   `opportunities`/`prototypes`/`patterns`, per the `api` worktree's seam note).
   `serializer.is_valid()` failures raise `ProposalValidationFailed`; a serializer
   that raises `rest_framework.exceptions.ValidationError` from inside `.save()`
   itself (only `TestCaseSerializer.update()` does this, for a frozen test case)
   is caught and converted the same way, so both failure shapes produce one
   consistent 400.
5. **Write** — inside `transaction.atomic()`. For creates, `created_via_proposal_id`
   is set on the instance and saved with `update_fields` *after* `serializer.save()`,
   since that field is read-only on every proposable serializer by design (so a
   proposal payload can never forge its own provenance). `applied_content_type`/
   `applied_object_id` are set on the `ProposedAction`; status becomes `accepted`
   or `edited_accepted`.
6. **Audit** — one `AuditEvent` per accept/reject, `source=ai_proposal`,
   `proposed_action_id` set, `before`/`after` snapshots (via the same serializer)
   for updates.

**"Edit then accept"** — `accept_proposed_action(..., edited_payload={...})`
replaces the payload before step 4 and the row is saved back onto the
`ProposedAction` so the edit is visible afterward; status is `edited_accepted`.

**No deletes** — `ProposedActionType` only has `create`/`update` (already true on
the Phase 0 model); added a one-line regression test pinning that.

**API** (`assistant/views.py`, `assistant/urls.py`, `assistant/serializers.py`):
- `ProposedActionViewSet` — list/retrieve open to any authenticated user (an
  analyst who triggered a proposal via chat can see its status; the review queue
  needs a list endpoint that isn't explicitly assigned to anyone else), `accept`/
  `reject` actions gated by the existing `common.permissions.IsReviewerOrAdmin`
  (Phase-0-era class, already exactly right — didn't need to add a new one).
  Registered at `/api/proposals/`, giving `POST /api/proposals/{id}/accept/` and
  `/reject/` exactly matching design §10.
- Exceptions from the service map to status codes in the view: permission → 403,
  not-pending → 400, concurrency/missing-target → 409, validation → 400 with
  `errors` from the serializer.

## Tests

48 new tests, all green (244 total, up from the 196-test baseline):

- `test_proposals_service.py` (20 tests) — calls the service directly, no HTTP:
  every role × accept/reject, pending-only, concurrency (stale version, deleted
  target, matching version), validation (bad enum, cross-workflow pain point
  rejection *identical to the public API's own rule*, frozen-TestCase rejection),
  `created_via_proposal_id` set on create / untouched on update, edit-then-accept,
  all four proposable types round-tripping through their real serializers, audit
  events on both accept and reject.
- `test_proposals_api.py` (11 tests) — the same shape over HTTP: 403 for
  analyst/no-role, 200 for reviewer/admin, 409 with `current_updated_at` on a
  stale version, 400 with field-level `errors`, edit-then-accept via the API,
  list/retrieve auth.
- `test_no_llm_write_backdoor.py` (17 tests) — the brief's explicit ask: "a test
  asserting no code path writes a domain row from an LLM response without
  passing through acceptance." AST-walks every non-test, non-migration file in
  `assistant` (parametrized per file) and fails if any file *other than*
  `services/proposals.py` calls `.save(`/`.create(`/`.get_or_create(`/
  `.update_or_create(`/`.bulk_create(`/`.update(` on `PainPoint`,
  `AutomationOpportunity`, `TestCase`, or `ReusablePattern`; a companion test
  confirms `created_via_proposal_id` is referenced in exactly one file. See
  Ambiguities #4 for what this test does *not* cover.

`make check`'s five components: `ruff check backend` clean, `mypy` over
`services/` + `assistant/llm` clean (two pre-existing, unrelated errors fixed —
see below), `makemigrations --check --dry-run` → "No changes detected",
`pytest backend` → 244 passed, `manage.py spectacular --fail-on-warn` → 0
warnings (frontend build not run — out of scope, not touched).

## Ambiguities and the calls I made

1. **How does the accept service know what model type a *create* proposal is
   for?** Design §6 says `target_ct/_id` is "nullable — set for updates" and
   `parent_ct/_id` is "set for creates" — but `parent` only identifies the
   *parent* object (e.g. the Workflow a PainPoint would attach under), not the
   type of the thing being created, and a Workflow can parent either a
   `PainPoint` or an `AutomationOpportunity`, so `parent_content_type` alone is
   ambiguous. There is no field on the frozen schema that unambiguously carries
   "what type of row would this create make," and I cannot add one.
   **Resolution:** `target_content_type` is set for *both* create and update —
   it names which of the four proposable models the action concerns —
   while `target_object_id` stays null for creates (there is no row yet) and is
   set for updates. `ProposedAction.target` (a `GenericForeignKey`) returns
   `None` when `object_id` is null, so this reading needs zero schema change and
   breaks nothing that reads `.target`. **This is now the load-bearing
   convention** for whoever constructs `ProposedAction` rows next —
   `assistant-stream`'s `propose_action` tool, per the brief ("If proposals has
   not merged yet, write the row directly") — must set `target_content_type` on
   every row it creates, including pure creates, or `accept_proposed_action`/
   `reject_proposed_action` cannot resolve a serializer for it. Documented at
   the top of `proposals.py` itself, not just here.

2. **Can you accept/reject a proposal that's already been accepted/rejected?**
   Not addressed by design §6's five-step list. I added a fourth invariant
   (checked right after permission, before concurrency) requiring
   `status == pending`; re-accepting an already-accepted proposal, or rejecting
   an already-rejected one, raises `ProposalNotPending` → 400. Without this, a
   double-click or a retried request could re-run the write/audit steps against
   a target that's already moved past the version the second call still thinks
   is current, or silently re-reject an accepted change. Cheap to add, and it's
   the only reading under which `status` means anything.

3. **`HumanReview`, `PromptVersion`, `Control` etc. are not proposable types** —
   confirmed against design §6's explicit list (`PainPoint`,
   `AutomationOpportunity`, `TestCase`, `ReusablePattern`) and didn't extend it.
   `OpportunityScore`/`EvaluationResult`/`AuditEvent` are correctly excluded too
   (computed / evidence / audit, per the same paragraph).

4. **The "no LLM write backdoor" test is structural, not end-to-end.** The
   brief asks for a test proving no code path reaches a domain write without
   going through acceptance. A true end-to-end version would drive the actual
   hybrid chat loop with `FakeLLMClient`, have it call `propose_action`, and
   assert the *only* subsequent domain write happens via
   `accept_proposed_action`. That loop belongs to `assistant-stream`, which
   hadn't merged when this worktree ran. What I built instead is an AST sweep
   over every file in `assistant` (excluding tests/migrations/the service
   itself) that fails if any of them calls a write method on one of the four
   proposable model classes — which is what "no backdoor" reduces to *given*
   that domain writes are the only way non-`assistant` apps can mutate their
   own data (enforced separately by the existing `common` architecture test's
   dependency-direction rule: nothing outside `assistant` even *imports*
   `assistant`, so nothing outside it could call `accept_proposed_action`
   improperly either — the two tests together cover both directions). **Seam
   for `assistant-stream`:** once the chat service and `propose_action` tool
   land, add a companion integration test that drives one full turn with
   `FakeLLMClient` scripted to call `propose_action`, then asserts the target
   domain table is still empty until a separate call to
   `accept_proposed_action` runs. My structural test would not catch, say, a
   `propose_action` implementation that skipped `ProposedAction` entirely and
   wrote straight to `PainPoint` from inside `assistant-stream`'s own module —
   it only guards the `assistant` app as it exists today.

5. **List/retrieve on `/api/proposals/` wasn't explicitly assigned to anyone.**
   The brief says this worktree owns "the accept/reject endpoints," and design
   §10 only lists the two POST actions. But `frontend-review`'s review queue
   (design §11: "shows the proposed change as a diff against current state...")
   needs *some* way to fetch pending proposals, and nothing else in the briefs
   claims it. I added minimal list/retrieve (open to any authenticated user,
   read-only, no create/update/delete via this serializer — `ProposedAction`
   rows are only ever created by the chat/tool path) rather than leave a gap.
   If `frontend-review` needs richer read shapes (e.g. a pre-computed diff
   against current state, or filtering by status/context), that's a small,
   additive change to `ProposedActionSerializer`/`ProposedActionViewSet.get_queryset`
   — I deliberately didn't build a diff view or status filter now since design
   doesn't call for it and it isn't this worktree's job to guess
   `frontend-review`'s exact needs.

6. **`partial=True` on update-serializer validation.** Design §6 doesn't say
   whether an update payload must be a full or partial representation. I used
   `partial=True` for updates (the proposed payload only needs to carry the
   fields being changed), which is also what `PainPointSerializer.validate()`
   and `AutomationOpportunitySerializer.validate()` are already written to
   expect — both explicitly fall back to `self.instance`'s current
   `workflow`/`pain_points` when those keys are absent from the submitted
   attrs, a pattern that only makes sense under partial semantics (confirmed by
   reading the `api` worktree's serializer code, not just its report).

7. **Fixed two pre-existing, unrelated `mypy` errors** surfaced only because
   `assistant/services/proposals.py` importing `discovery.serializers` pulled
   it into the checked import graph for the first time: `validators = []` on
   `WorkflowStepSerializer.Meta` had no type annotation (`validators: list = []`
   now). This is a one-line typing fix in a file owned by `api`, not a behavior
   change — flagging here rather than silently touching another worktree's file
   without a note. The other two errors were in my own `proposals.py`
   (`ContentType.model_class()` returns `type[Model] | None`) and are fixed by
   narrowing before the dict lookup.

## Seams for other worktrees

- **`assistant-stream`**: must follow the `target_content_type`-set-for-creates
  convention above when building `ProposedAction` rows for `propose_action` (see
  Ambiguity #1). `reject_proposed_action`/`accept_proposed_action` are both
  synchronous, plain functions — no async wrapping needed even though the chat
  service itself is async; call them from wherever the SSE view's terminal
  `proposals` event handling ends up living.
- **`frontend-review`**: `GET /api/proposals/` and `GET /api/proposals/{id}/`
  exist now (see Ambiguity #5) for the review queue's list/detail; `POST
  .../accept/` accepts an optional `{"payload": {...}}` body for "edit then
  accept" and `POST .../reject/` accepts an optional `{"rationale": "..."}`.
  Both return the updated `ProposedActionSerializer` representation, including
  `applied_content_type`/`applied_object_id` so the UI can link to what was
  created/changed. A 409 response body includes `current_updated_at` for the
  conflict-resolution UI design §6 calls for; a 400 from `/accept/` includes
  `errors` shaped like any other DRF validation error (field → message list).
- Nothing here changes models or migrations; `makemigrations --check --dry-run`
  confirmed clean.
