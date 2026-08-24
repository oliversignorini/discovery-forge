# frontend-review report

Scope: the review queue (the flagship screen), the context-aware chat panel, and the
pre-existing `OpportunityRegister` sentinel bug flagged by `frontend-authoring`.

## Environment

- `.venv` + `pip install -e ".[dev]"` clean. `.env` from `.env.example`, `POSTGRES_PORT=5441`.
  `docker compose up -d`, `migrate`, `seed_demo` all clean.
- Backend run on port 8200, frontend on 4200 with `VITE_API_TARGET=http://localhost:8200`.
- **Hit the same "demo login suddenly doesn't work" symptom `frontend-authoring` flagged**:
  `demo.analyst`/`demo.reviewer` password hashes were blank in this worktree's fresh DB after
  `seed_demo` (`check_password('demo')` returned `False` for both). Reset both via
  `manage.py shell` (`set_password('demo')`) before browser testing — not caused by anything in
  this branch; `seed_demo` itself looked correct on inspection. Worth someone eventually
  root-causing in `seed_demo`/`UserFactory` since two independent worktrees hit it now.
- `make types` regenerated the client twice: once against the merged schema, once more after
  adding `filterset_fields` and the new serializer fields below (schema-affecting, non-model
  changes — `manage.py spectacular` output changes, `makemigrations` does not).

## What was built

### Review queue (`frontend/src/routes/ReviewQueue.tsx`)

- Status-tabbed list (`pending` / `accepted` / `edited_accepted` / `rejected` / `all`) over
  `GET /api/proposals/`.
- **`ProposalDiff.tsx`** — field-by-field before/after table, not a JSON blob. For an update,
  fetches the target's *current* state (`fetchCurrentObject` in `api/proposals.ts`, one GET per
  proposable type — `pain-points`/`opportunities`/`test-cases`/`patterns`) and diffs only the
  fields the proposal's `payload` actually touches against it. For a create, every payload field
  renders as new. Enum fields render their label (`Data quality`, not `data_quality`) via
  `lib/proposal-format.ts`.
- **`CitationList.tsx` / `ChatMessageBody.tsx`** — citations render as clickable pills/inline
  badges. **`use-ref-link.ts`** resolves a citation's `target_content_type_name` +
  `target_object_id` (added to the backend serializers — see below) to a route in this app:
  workflow and opportunity link directly; a workflow-step citation parses the workflow id out of
  its own `ref_id` (`wf:12:step:3`) rather than a second fetch, since the step's own object id
  doesn't carry it; a pain-point citation does need one extra GET (`pain-points/{id}/`) to find
  its workflow, cached by React Query. Prototype/evaluation/pattern targets render as a labelled
  (non-linking) badge — there are no frontend screens for them in this app (no prototype-lab or
  pattern-library worktree scope reached this frontend), so a link would 404.
- **Accept / Edit-then-accept / Reject** (`ProposalCard.tsx`, `use-proposals.ts`). Edit opens
  `ProposalPayloadEditor.tsx` — see "Ambiguities" below for why this is one generic
  field-name-keyed editor rather than four bespoke forms.
- **`analyst` 403**: verified live (see "Manual verification"). The service's 403 is caught and
  rendered as a specific, non-generic banner ("Refused: reviewer or admin required...") rather
  than a toast or a crash; a proactive amber notice also tells an analyst up front that they can
  view but not act, using the new `GET /api/auth/me/` roles.
- **409 concurrency conflict**: caught and rendered with the conflicting record's
  `current_updated_at` from the error body, and the proposal is *not* silently retried or
  auto-resolved — the reviewer sees the message and decides (accept the now-stale diff will fail
  again until the payload is reconciled or the proposal is rejected). Verified live by bumping a
  pain point's `updated_at` out from under a pending proposal (see below).
- **Invalidation** (`use-proposals.ts`): accept success invalidates `['pain-points']` /
  `['pain-points-typed']` or `['opportunities']` by *prefix* (matches `frontend-authoring`'s
  invalidation convention), so `WorkflowDetail`/`OpportunityRegister`/`OpportunityDetail` all
  update without a reload — verified live.

### Chat panel (`components/chat/ChatPanel.tsx`, `api/chat.ts`, `hooks/use-chat.ts`)

- Embedded on `WorkflowDetail` and `OpportunityDetail` (context `workflow`/`opportunity`).
  **Not embedded on a prototype page** — no prototype screens exist anywhere in this frontend
  (out of every prior worktree's scope), so there is nothing to embed it into. Noted as a
  deviation below.
- `api/chat.ts` hand-writes the SSE POST to `/api/chat/sessions/{id}/messages/` per the
  assistant-stream report (absent from the generated client). It parses `delta`/`proposals`/
  `notice`/`error`/`done` — deliberately **not** `citations`: rather than hand-parsing that
  event's separate shape (`{ref_id, content_type: "app_label.model", object_id, field}`,
  different from the schema-typed `ChatCitation`), the panel re-fetches the persisted
  `ChatMessage` via the generated client once `done` fires (`GET /api/chat/messages/?session=`),
  which already carries resolved, schema-typed citations *and* `context_truncated`. Live text
  still streams token-by-token via `delta` for the "thinking" UX; the final render swaps to the
  canonical persisted message.
- **Citations are clickable**; a ref id in the text that isn't backed by a citation (dropped by
  `resolve_citations` as hallucinated, per design §5) renders as a visibly flagged "unverified"
  badge instead of silently becoming plain text. Verified live by hand-inserting a message with
  one real and one hallucinated ref id.
- **`context_truncated`** renders as a plain amber note under the message it applies to.
  Verified live the same way (real fake-LLM responses never trigger truncation against the small
  seed dataset — the 6000-token workflow budget is nowhere close to exceeded — so this needed a
  hand-crafted message to exercise; the underlying flag and its display are otherwise identical
  code paths to the citation flag).
- **Mid-chat proposals**: the `proposals` SSE event drives a banner ("The assistant proposed N
  actions — review them") linking to `/review`. **Not exercised live against a real proposal**:
  `FakeLLMClient` with no scripted response just returns `"This is a fake LLM response."` and no
  tool calls, and there's no live Anthropic key in this environment (by design — `.env` ships
  empty per the design's spend-cap rule). Verified by code review and the SSE event contract
  documented in the assistant-stream report, not by driving an actual `propose_action` tool call
  through the UI. This is the single largest thing I could not verify end-to-end.

### Backend additions (all additive; `makemigrations --check --dry-run` stayed clean throughout)

- **`common/views.py` + `common/urls.py`**: `GET /api/auth/me/` — `{id, username, roles,
  is_superuser}`. Nobody else's brief claimed this and the review queue needs to know the
  signed-in user's role to gate the accept/reject UI without waiting for a doomed 403.
- **`assistant/serializers.py`**: `ChatCitationSerializer` and `ProposedActionSerializer` gained
  `*_content_type_name` (`"app_label.model"`) SerializerMethodFields alongside the existing
  numeric `*_content_type` id, and `ProposedActionSerializer.citations` now nests
  `ChatCitationSerializer` instead of the default PK list. Both changes are additive to a
  response body — no field removed, no request shape touched.
- **`assistant/views.py`**: `ProposedActionViewSet.filterset_fields = ["status"]` (the review
  queue's status tabs) and `ChatSessionViewSet.filterset_fields = ["context_type",
  "context_id"]` (so the chat panel can find-or-create the one session for a page instead of
  spawning a new session per visit).

## The `OpportunityRegister` bug (flagged by `frontend-authoring`)

Same root cause as the one `frontend-authoring` fixed in its own `form-fields.tsx` components:
Base UI's `Select.Value` renders the raw value verbatim (`__any__`) unless given a
value→label render function. Fixed all five filter selects in `OpportunityRegister.tsx` the same
way — a `<SelectValue>{(v) => ...}</SelectValue>` render prop mapping the sentinel and each real
value back to its label. Verified live: the trigger now reads "All business units" / "All
statuses" / "Any value" / "Any risk" / "Any data readiness" instead of the sentinel.

## Ambiguities and the calls I made

1. **"Edit opens the payload in a form" — one generic editor, not four bespoke forms.** The four
   proposable types (`PainPoint`, `AutomationOpportunity`, `TestCase`, `ReusablePattern`) each
   have different fields, and `frontend-authoring`'s existing forms (`PainPointForm`,
   `OpportunityForm`) are wired directly to their own create/update mutations — they call the
   real API themselves, they don't expose a "give me the edited payload" callback, so they
   couldn't be reused as-is for edit-then-accept without a refactor across another worktree's
   files. Building four more bespoke forms just for this flow felt like the wrong tradeoff given
   the four types don't share a build surface elsewhere in the app either (no `TestCase` or
   `ReusablePattern` forms exist anywhere). Instead, `ProposalPayloadEditor.tsx` is one
   dispatcher keyed by **field name** (`category` → the same `ChoiceSelect` + options
   `PainPointForm` uses, `frequency`/`impact`/`confidence` → `ScaleSelect`, `human_in_loop_required`
   → checkbox, etc.), reusing `form-fields.tsx` for every recognized field and falling back to a
   plain text/JSON input for anything it doesn't recognize (so no field is ever silently
   dropped from an edit). This covers all four types because none of them define conflicting
   meanings for the same field name. If a fifth proposable type is ever added with a field that
   collides in meaning, this stops being safe — worth flagging if that happens.
2. **Where do prototype/evaluation citations link?** They don't — there is no frontend screen for
   `AgentPrototype`/`EvaluationRun`/`EvaluationResult`/`TestCase` anywhere in this app (no
   worktree built a prototype-lab UI). `useRefLink` returns a labelled badge with `href: null`
   for those content types rather than guessing at a route that doesn't exist. Same for
   `ReusablePattern` (no pattern-library UI). This means citations/proposals touching those
   types are visible and correctly labelled, just not clickable — an honest gap, not a bug.
3. **Cursor pagination reorders chat messages.** `common.pagination.DefaultCursorPagination`
   forces `-created_at` on every list endpoint (a project-wide default, not something I could
   change without touching another worktree's file for a chat-specific need). A conversation
   needs oldest-first. Fixed by reversing the one fetched page client-side in
   `listChatMessages` rather than touching the shared pagination class — correct for any
   single page, doesn't handle a very long conversation spanning multiple pages (not seeded,
   not expected in a demo).
4. **`ChatSessionViewSet` had no way to find an existing session for a page's context** (its
   `filterset_fields` were unset, so query params were silently ignored). Added
   `filterset_fields = ["context_type", "context_id"]` — a one-line addition to a file
   `assistant-stream` owns, but the alternative was a new `ChatSession` row every time a reviewer
   opens a workflow page, defeating "rebuilt every turn... from *this* context" for a session
   that should persist. Flagging per the "touch other worktrees' files minimally" rule rather
   than silently doing it.
5. **`analyst` sees Accept/Edit/Reject buttons at all, rather than them being hidden.** TASK.md
   asks to "confirm the 403 surfaces as a clear message, not a silent failure or a crash" — I
   read that as wanting the real backend permission path exercised and visibly handled, not
   just pre-emptively hidden by a client-side role check (which would make the 403 path
   unreachable from the UI and untestable by a human clicking through it). So the buttons stay
   visible for every role, a proactive amber notice tells an analyst up front what will happen,
   and clicking still round-trips to the real `IsReviewerOrAdmin` check and renders its 403
   clearly. Defense in depth over hiding — matches the project's own "no privileged back door"
   argument about the AI path applied to the human one.
6. **Fixture data for manual testing.** TASK.md says a shell fixture is fine instead of driving
   real chat. I used ad hoc `manage.py shell` scripts (not committed — deleted before finishing)
   to create two realistic `ProposedAction`s (one create, one update) with citations against
   seeded `Workflow`/`WorkflowStep`/`PainPoint` rows, plus a couple more to exercise the 403 and
   409 paths deliberately. This worktree's local DB (port 5441) now has that pain point/workflow
   data from the accepted proposals as a side effect (workflow 2 gained one new pain point and
   one recategorized one) — harmless, same spirit as `frontend-authoring`'s leftover
   `Fraud Triage` workflow note.

## What was not built / known gaps

- **No live end-to-end test of `propose_action` firing mid-chat and the SSE `proposals` event
  actually arriving from a real tool-use turn** — needs either a live Anthropic key (none
  configured, by design) or a `FakeLLMClient.script_tool_use(...)` wired into a throwaway test,
  which I didn't add since it would live outside this worktree's `assistant` test ownership.
  The event handling itself (parsing, banner, link to `/review`) is implemented and type-checked;
  only the trigger path is unverified live.
- **No dedicated integration test added in this worktree** — TASK.md's brief for
  `frontend-review` doesn't ask for new backend tests (the `269` baseline is unchanged; my only
  backend edits are additive serializer fields and `filterset_fields`, already covered
  incidentally by existing `assistant` tests that exercise those endpoints). If this feels
  thin, the seam is `assistant/tests/test_proposals_api.py` and
  `test_session_api.py`/`test_chat_view.py` for `filterset_fields` and the new serializer fields.
- **`ProposalPayloadEditor`'s JSON fallback** (for `TestCase.input`/`assertions` and any
  unrecognized object-valued field) parses on blur and silently keeps the last valid value on a
  parse error, rather than surfacing a validation message inline — acceptable given `TestCase`
  has no create/edit UI anywhere else in the app either, but worth tightening if `TestCase`
  proposals become common in a real demo.
- **Long conversations**: chat history and the review queue both fetch one page (25 rows) with
  no "load more" — fine for the seeded dataset and a demo, not fine at scale.

## Manual verification (Playwright, both roles)

- `demo.reviewer`: reviewed and **accepted** a create proposal (new `PainPoint` under workflow
  2) and **edit-then-accepted** an update proposal (recategorized an existing pain point,
  changing a field before accepting) — both diffs, citations, and the resulting change on
  `WorkflowDetail` verified visually, confirming query invalidation.
- `demo.analyst`: opened the review queue, saw the proactive "you can view but not act" notice,
  clicked **Accept** anyway, and got the clear 403 banner ("Refused: reviewer or admin
  required...") — no crash, no silent failure, proposal stayed pending.
- **409 conflict**: created a proposal against a pain point, then updated that pain point's
  `updated_at` out from under it, then clicked **Accept** as `demo.reviewer` — got the clear
  conflict banner with the current record's last-updated time; **rejected** the stale proposal
  afterward to confirm reject still works from that state.
- **Chat**: sent a live message on the workflow page against `FakeLLMClient` (unscripted, so the
  default `"This is a fake LLM response."`), confirmed correct message ordering after fixing the
  pagination-ordering bug above, and confirmed the citation/hallucination/truncation rendering
  by hand-inserting a message with one real ref id, one fabricated one, and
  `context_truncated=True`.
- **`OpportunityRegister` filters**: confirmed all five selects show real labels, not `__any__`.
- Both roles: confirmed `demo.analyst` and `demo.reviewer` see the same review-queue *content*
  but different available actions, per TASK.md's "confirm they see different things."
- Hit and fixed the same broken-demo-password symptom `frontend-authoring` flagged (see
  Environment) before any of the above was possible.

## Checks run

- `ruff check backend` — clean.
- `mypy backend/discovery/services backend/opportunities/services backend/prototypes/services
  backend/assistant/services backend/assistant/llm` — clean.
- `manage.py makemigrations --check --dry-run` — "No changes detected" (checked after every
  backend edit, not just once at the end).
- `manage.py spectacular` — clean.
- `pytest backend` — 269 passed (the full baseline; no backend tests added or removed).
- `npm run typecheck` — clean.
- `npm run build` — clean.
- `npm run lint` (oxlint, not part of `make check` but run anyway) — only pre-existing-pattern
  warnings (`only-export-components` on files that already mixed exports before this worktree)
  plus one `set-state-in-effect` warning on the new roles-fetch effect in `auth-context.tsx`,
  which is a legitimate fetch-on-mount and not fixable by "deriving during render" since it's
  async — left as a warning, not an error.

## Nothing still broken

Every check above is green and every flow in "Manual verification" was exercised live and
worked. The known gaps are documented above as things not built (prototype-page chat embedding,
live tool-use trigger for mid-chat proposals) rather than things that are broken.
