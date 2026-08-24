# ui-polish worktree report

## Summary

Made the merged app presentable and fixed real defects found by using it: human-readable labels
everywhere a choice field was rendering raw, a slate + amber colour system with a semantic
recommendation palette, dark mode with a toggle (light default), a floating context-aware chat
widget replacing the page-embedded panel, new filters, and an idempotent `seed_demo`. Also fixed
two real bugs unrelated to the brief that surfaced while walking the screens (see §7).

## 1. Display fields (backend)

Added `*_display` (via `get_<field>_display`) and nested name fields to every serializer with a
choice field or an FK the UI needs to label, additive and read-only, no model/migration changes:

- `discovery/serializers.py`: `Workflow.status_display`, `business_unit_name`, `owner_username`;
  `PainPoint.category_display`; `Control.control_type_display`.
- `opportunities/serializers.py`: `AutomationOpportunity.status_display`, `ai_role_display`,
  `workflow_name`, and `dr_*_display` for all four data-readiness fields; `OpportunityScore
  .primary_recommendation_display` **and** `primary_recommendation_meaning` (a `RECOMMENDATION_MEANINGS`
  dict sourced from design §9's rule table — the "when" each rule fires, not a guess);
  `HumanReview.verdict_display`.
- `prototypes/serializers.py`: `AgentPrototype.status_display`; `EvaluationResult
  .human_verdict_display`.
- `assistant/serializers.py`: `ProposedAction.action_type_display`, `status_display`.

**Deviation**: TASK.md §2 lists prototype `agent_type` as a choice field needing a label. It
isn't — `AgentPrototype.agent_type` is a free-text `CharField` with no `choices=` (verified against
`prototypes/models.py`). Adding `choices=` now would require a migration, which is out of scope.
Left as-is with a comment explaining why; `status` (a real `PrototypeStatus` choice) got its
`_display` field instead.

Tests: `discovery/tests/test_api.py`, `opportunities/tests/test_api.py` — 7 new tests covering the
new display fields and the recommendation filter. Full backend suite: **276 passed** (269 baseline
+ 7 new), `ruff check backend` clean, `mypy` over `services/`+`assistant/llm` clean,
`makemigrations --check --dry-run` reports no changes.

## 2. Filters

- Workflows: added a Filters card to `WorkflowList.tsx` (business unit, status) — the backend
  filter (`WorkflowFilter`) already supported both; only the UI was missing.
- Opportunities: added `recommendation` to `AutomationOpportunityFilter` (targets the same
  `latest_recommendation` subquery annotation as `value`/`risk`/`data_readiness`, since
  recommendation lives only on the latest `OpportunityScore`, never on the opportunity itself) and
  a matching filter Select in `OpportunityRegister.tsx`.
- Fixed a live defect while touching this file: the status filter's `STATUS_OPTIONS` was a
  hand-rolled string array (`proposed`, `evaluating`, `prototyping`, `piloting`, `adopted`, …) that
  **did not match** `OpportunityStatus`'s real choices (`identified`, `scored`, `approved`,
  `in_progress`, `parked`, `rejected`) — filtering by status was silently broken. Replaced with
  `OPPORTUNITY_STATUS_OPTIONS` from `lib/enums.ts`, which is correct.
- All filter `Select`s now render human labels via the render-prop pattern (see §3) instead of
  the raw filter value.

## 3. Select sentinel bug

Audited every `<Select>` in the frontend (`form-fields.tsx`'s `ScaleSelect`/`ChoiceSelect`/
`OptionalSelect`, `OpportunityRegister.tsx`, `WorkflowList.tsx` (new)). One live instance of the bug
survived from a prior pass: `OpportunityRegister`'s status filter rendered the raw selected value
(`v === ANY ? 'All statuses' : v`) instead of looking up a label — fixed as part of the filter
fix above. No other instances found.

## 4. Chat becomes a floating widget

- New `ChatWidget.tsx`: fixed circular launcher, bottom-right, on every authenticated screen
  (mounted once in `AppShell.tsx`). Opens a right-side drawer (`w-full sm:w-96`, full-width under
  the `sm` breakpoint) that overlays the page via `position: fixed` — never reflows content.
- **The drawer stays mounted at all times**; only its visibility is toggled with a
  `translate-x-full` transition. This was the simplest way to satisfy "keep everything
  `frontend-review` built" — `ChatPanel`'s internal state (`input`, `draftReply`,
  `pendingUserText`, `notice`, `error`, `proposals`, the abort controller) survives closing and
  reopening the drawer instead of being lost on unmount. It's keyed by
  `${contextType}:${contextId}` so it *does* reset when the page's scope changes — switching from
  one workflow to another correctly starts a fresh conversation view rather than leaking state
  across contexts.
- Open/closed state persists in `sessionStorage` (`discovery-forge:chat-open`) — "remembers ...
  across navigation within a session" reads as tab-session scoped, not permanent, so
  `sessionStorage` over `localStorage`.
- **Context follows the page** via `lib/chat-scope.ts`: `/workflows/:id` and `/opportunities/:id`
  scope to that object; every other route (dashboard, list pages, review queue, new/edit forms)
  falls back to `global` with `contextId: null`. The header always shows "Context: <scope>" so the
  user is never unsure what the assistant can see.
- **Global scope required backend plumbing that didn't exist**: `ChatSession.context_id` is
  nullable (design §4.5), but `useChatSession`/`api/chat.ts` only accepted `number`. Widened to
  `number | null` throughout; `listChatSessions` omits `context_id` from the query when null
  (`context_type=global` sessions are never created with a non-null id, so filtering on type alone
  is correct — confirmed against `assistant/views.py`'s `filterset_fields`).
- Preserved without rewriting: SSE streaming (`api/chat.ts`'s hand-written parser, untouched),
  citations rendering (`ChatMessageBody`, untouched), the `context_truncated` indicator (kept,
  retokenised — see §5), and the proposal banner (kept, retokenised, now uses an amber dot per the
  semantic colour table instead of a `bg-primary/5` tint).
- **Bug found and fixed while building this**: the launcher button and the drawer's `Send` button
  both anchor bottom-right, so with the drawer always mounted the always-visible launcher sat on
  top of `Send` at `z-40`, blocking it. Fixed by hiding the launcher entirely while the drawer is
  open (the drawer's own header close button takes over) — caught via the user flagging it visually
  mid-build, confirmed by screenshot, verified fixed by screenshot.
- **Bug found and fixed**: the closed drawer (a `fixed`, `translate-x-full` element) was
  contributing to the viewport's horizontal scrollable area — a known cross-browser quirk with
  transformed fixed-position elements — producing a phantom horizontal scrollbar and an
  auto-scrolled page on mobile widths (confirmed via `document.documentElement.scrollWidth` vs
  `clientWidth`, and a Playwright click failing with "element is outside of the viewport" because
  the whole page had scrolled). Fixed with `overflow-x: clip` on `html` in `index.css` — a
  page-level guarantee ("the body must never scroll horizontally"), not a drawer-specific patch.

## 5. Colour system

All tokens defined once in `index.css`'s `@theme inline` block, light values on `:root`, dark
values on `.dark`:

- Base repainted from achromatic grey to **slate**: `--background`/`--foreground`/`--border` etc.
  now resolve to slate-50/900/200 (light) and slate-950/100/800 (dark) instead of `oklch(x 0 0)`.
- `--primary` and `--ring` repainted to **amber-500** (amber-400 for the dark-mode ring, for
  contrast) — the single accent, used for primary actions and focus rings per TASK §5.
- New semantic recommendation tokens (`--color-rec-build`, `-neutral`, `-caution`, `-remediate`,
  `-evidence`, each with a `-bg`/`-border` pair): emerald for `build_prototype`; slate for `park`,
  `feasibility_spike`, `manual_triage` (no strong verdict — design §9 doesn't specify a colour for
  the latter two, so they were grouped with `park`'s slate rather than invented a new hue; noted
  here as the resolved ambiguity); amber for `narrow_scope_or_add_controls`; sky for
  `data_remediation_first`; slate-dashed for `gather_evidence`.
- `lib/recommendations.ts` + `components/domain/RecommendationBadge.tsx`: the only place colour
  logic lives. `RecommendationBadge` takes the raw value (for colour) and the API's `_display`
  label (never a hand-maintained label) and renders a dashed badge for `gather_evidence`/no score.
  Used in `OpportunityDetail.tsx` and `OpportunityRegister.tsx`.
- **Null-propagation is visually distinct, not just recoloured**: a `null` score component
  (`ScoreComponent` in `OpportunityDetail.tsx`) gets the same dashed-slate treatment as the
  `gather_evidence` badge — confirmed visually by seeding a score with `risk=None,
  data_readiness=None` and screenshotting both light and dark.
- **Risk ramp does not reward high risk**: `riskClasses()` only applies the amber caution colour
  at risk ≥ 4; anything below renders as a plain tile identical to value/feasibility/readiness
  (confirmed by screenshot: risk=2 renders plain, risk=5 renders solid amber). Initially it also
  tinted risk 1–3 with the neutral slate token, which made every risk tile look "flagged" even at
  low risk for no reason — caught on inspection and simplified to no styling below the threshold.
- Hardcoded `text-amber-700 dark:text-amber-500` classes (the pre-existing analyst-forbidden
  notices in `ProposalCard.tsx` and `ReviewQueue.tsx`, and the chat panel's truncated-context
  notice) replaced with `text-rec-caution` — same visual colour, now tokenised.

## 6. Dark mode

- `lib/theme.ts` + `components/ThemeToggle.tsx`: toggle in `AppShell`'s header. Persists to
  `localStorage` (`discovery-forge:theme`), light is the default (no `prefers-color-scheme`
  fallback — TASK §6 asks for an explicit default, not an OS-derived one).
  An inline script in `index.html` applies the stored class before first paint to avoid a flash.
- Walked every screen (Dashboard, Workflow list/detail/edit/create, Opportunity register/detail/
  edit/create, Review queue, chat widget open and closed, login) in both themes as both
  `demo.analyst` and `demo.reviewer`. Contrast checked by eye against the slate/amber tokens at
  every stop; no remaining achromatic-grey leftovers found via `grep -rn "oklch(.* 0 0)"`.

## 7. Other real defects found and fixed while walking screens

Not called out in TASK.md, found by actually using the app:

1. **`Workflow.systems` type/shape mismatch.** The backend serializer's `systems` field is (and,
   per its own test, is meant to be) a list of system **ids** — `WorkflowSerializer.get_systems`
   returns `list[int]`. But the hand-written `types/domain.ts` declared it as `DomainSystem[]`
   (nested objects), and `WorkflowDetail.tsx` rendered `workflow.data.systems.map(s => s.name)`,
   which silently produced `", , ,"` for every workflow with systems. Fixed by correcting the type
   to `number[]` (with a comment explaining the real shape) and resolving names client-side via
   the existing `useSystems()` hook. Confirmed via screenshot: was `", , ,"`, now
   "ClaimsCore, ContactHub CRM, DocVault, Shared claims mailbox".
2. **`seed_demo` blank-password bug, root-caused.** TASK §7 asked for idempotency; while making it
   idempotent I found and fixed the actual cause of a bug three prior worktrees independently hit
   and none tracked down (`demo.analyst`/`demo.reviewer` login failing after seed). Root cause:
   `User.objects.get_or_create()` calls the base manager's `.create()`, not `.create_user()`, so a
   freshly created row gets `password=""` (`CharField`'s implicit default), not `None`. Django's
   `has_usable_password()` only treats `None` or an `!`-prefixed value as unusable — an empty
   string reads as "usable" — so the old `if not user.has_usable_password(): set_password(...)`
   guard silently skipped exactly the row that needed a password set, every single run. Fixed by
   checking `user.password` directly first. Regression test added
   (`test_seed_demo_users_can_actually_log_in_after_repeated_runs`).

## 8. seed_demo idempotency

`seed_demo` previously used `Workflow.objects.create()` (not `get_or_create`) for every workflow,
so a re-seed duplicated all six every run. `_reset_seeded_data()` now clears `PatternExample` (its
`GenericForeignKey` doesn't cascade-delete when the target is removed, so stale rows would
otherwise dangle) and all `Workflow`s (cascades steps/pain points/opportunities/scores/prototypes)
at the start of `handle()`, before recreating everything. `BusinessUnit`, `System`, `ReusablePattern`
and the two demo users are left alone — already idempotent via `get_or_create`. Verified: three
consecutive `seed_demo` runs produce exactly 6 workflows, 3 business units, 6 seeded patterns, 4
pattern examples (`test_seed_demo_is_idempotent_on_repeated_runs`).

**Stray rows**: could not inspect master's database (no access from this worktree, and the rule is
not to touch a database this worktree didn't create). The reported `Test Automation Workflow` row
is consistent with the pre-fix duplication bug above (an agent's port-collision retry would have
each produced a new duplicate `Workflow` row under the old `.create()`-only seeding) — worth a
`Workflow.objects.filter(name="Test Automation Workflow")` check against master once this merges,
but not something this worktree can safely do itself.

## 9. Screens touched

Dashboard, WorkflowList (new filters), WorkflowDetail (status/category labels, systems bug,
chat removed), WorkflowEdit/Create (unaffected — already correct), OpportunityRegister (status
filter fix, recommendation filter/badge), OpportunityDetail (recommendation badge, null-score
tiles, dr_* labels, chat removed), ReviewQueue (colour token), ProposalCard (colour token,
action_type/status labels), AppShell (theme toggle, chat widget mount), login (unaffected).

## 10. Things still inconsistent / not addressed

- **Mobile nav overflow**: at narrow widths (~390px) the top nav (`Dashboard · Workflows ·
  Opportunities · Review queue`) overflows its header rather than collapsing into a menu. This is
  `frontend-shell`'s `AppShell` nav, pre-existing, and out of this task's explicit scope (which
  only asked for the chat drawer to go full-width on mobile, which it now does correctly). Flagging
  for whoever picks up responsive nav.
- **`enums.ts` / `proposal-format.ts` residual duplication**: TASK §2 says not to hand-maintain
  label maps, but filter/form option *lists* (which need the raw value to build a query string or
  POST body) still require a `{value, label}` array somewhere — the API's `_display` fields are
  read-only and only exist on already-fetched objects, not as a "give me all valid options"
  endpoint. Kept `enums.ts` for option lists (business unit/status/category/etc. filter and form
  dropdowns) and used `_display` fields for rendering already-fetched data. This is the correct
  split, not an oversight, but the two sources of truth (schema `choices=` vs. hand-typed
  `enums.ts`) can still drift if a choice is added/renamed in Django without updating `enums.ts` —
  noting it since it's the one place this worktree didn't fully eliminate the duplication TASK §2
  warns about.
- **Two-cache-key split for steps/pain points** (`use-domain-queries.ts` vs. `api/authoring.ts`'s
  typed hooks, documented by `frontend-authoring`) was left as-is — collapsing it would mean
  deleting `types/domain.ts` and migrating every hand-rolled-type consumer to the generated client,
  which is a larger refactor than "polish" and risks regressing working authoring forms this late.
  Noted, not touched.
- **Rule id badges** (`R1_build`, `R3_narrow`, etc. in the score card's "Matched rules" list) still
  render the raw rule id, not a label — TASK.md's display-field list didn't call these out
  specifically (only `primary_recommendation` needed a label+meaning), and they're closer to an
  internal trace id than a user-facing enum, so left alone.

## 11. Verification

- Backend: `ruff check backend` clean · `mypy` over `services/` + `assistant/llm` clean ·
  `makemigrations --check --dry-run` → no changes · `pytest` → **276 passed**, 0 failed.
- Frontend: `npm run typecheck` clean · `npm run build` succeeds.
- Manual: walked Dashboard, Workflows (list/detail/edit/create), Opportunities
  (register/detail/edit/create), Review queue, chat widget (open/closed, workflow-scoped,
  opportunity-scoped, global-scoped), in both themes, as both `demo.analyst` (confirmed the
  reviewer-required notice still shows and accept/reject is refused server-side — did not restyle
  it away) and `demo.reviewer` (confirmed a real accept goes through end-to-end: proposal moved
  out of Pending, `PainPoint` created). Mobile width (390px) checked for the chat drawer and the
  horizontal-scroll bug above.
