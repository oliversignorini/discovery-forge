# Open-source packaging — report

What I wrote, what I verified, and what I'm not fully sure of.

## What I wrote

- `README.md` — architecture (Mermaid), demo flow with screenshots, local setup, design
  decisions, limitations, tech stack, commands. Leads with the human-in-the-loop guarantee per
  TASK.md.
- `LICENSE` — MIT, Ollie Signorini, 2026.
- `CONTRIBUTING.md` — setup pointer, `make check` as the only gate (no CI, stated explicitly),
  the dependency/service-layer rules, how to add a scoring rule, no-secrets reminder.
- `docs/screenshots/` — 10 PNGs, 1440×900, light theme except one dark. 844 KB total, no
  optimisation needed.

## Setup verified from a clean state

Followed the README's own instructions end to end in this worktree: fresh `.venv`, `pip install
-e ".[dev]"`, `.env` from `.env.example` with `POSTGRES_PORT=5443`, `docker compose up -d`,
migrate, `seed_demo`, `createsuperuser` for the admin login, `npm install`, `make types`, both dev
servers on 8400/4400. All of it worked as written. Before finishing: `ruff check backend` (clean),
`mypy` over the four `services/` dirs + `assistant/llm` (clean), `makemigrations --check
--dry-run` (no changes), `pytest backend` (276 passed), frontend `typecheck` and `build` (clean).
No application code touched; no migrations generated.

One environment note, not a code issue: `make` itself isn't installed on this Windows machine (git
bash, no chocolatey/scoop make package), so I ran each `make check` target's underlying command
directly rather than through `make`. The Makefile is correct and portable; this is a
local-machine gap, not something to fix here.

## Ambiguities and how I resolved them

1. **TASK.md says the three logins are `admin`/`admin`, `demo.analyst`/`demo`,
   `demo.reviewer`/`demo`.** I verified `seed_demo` only creates `demo.analyst` and
   `demo.reviewer` — there's no code path that creates an `admin` superuser. I added a
   `createsuperuser` step to the README's setup instructions rather than silently assuming
   `admin`/`admin` exists; a reader following the docs literally would otherwise get a login
   failure at the one demo step that's supposed to prove the RBAC story. Whether `seed_demo`
   *should* create the superuser too is a product call outside this worktree's scope (TASK.md:
   don't touch application code), so I left `seed_demo.py` alone and documented the extra step
   instead.
2. **"Evaluation results showing the three scoring layers" screenshot.** There's no prototype-lab
   or evaluation-results screen anywhere in the React frontend — confirmed by listing
   `frontend/src/routes/` (dashboard, workflow, opportunity, review queue, auth; nothing for
   prototypes or evaluations). I created one real `EvaluationRun` via
   `prototypes.services.runner.run_evaluation` against the seeded FNOL prototype and its two test
   cases (using `FakeLLMClient`, since that's what's configured — see honesty note below), set a
   `human_verdict` override on one result to make the three-layer precedence visible, and
   screenshotted the Django admin change view for that result. The README says explicitly this is
   admin, not a dedicated screen, in both the demo-flow caption and the limitations section.
3. **Pending `ProposedAction` for the review queue screenshot.** TASK.md pointed at "a shell
   script" per the docs. I wrote one (`make_proposal.py`, not committed, run via `manage.py shell
   <`), which creates a `ChatSession`/`ChatMessage`/`ChatCitation` trail and a `create`-type
   `ProposedAction` for a new `PainPoint` on the FNOL workflow's step 1, citing that step. This
   matches the shape `frontend-review`'s worktree report used for its own manual QA.
4. **Insufficient-evidence opportunity.** The seeded `AutomationOpportunity` "Auto-match invoices
   to POs" had no `OpportunityScore` row at all (never computed), not a null-readiness one. I ran
   `compute_and_save_score` on it once — its data-readiness inputs are all seeded as `unknown`, so
   this correctly produced `R0_insufficient` / `gather_evidence` or the dashed UI. No opportunity
   fields were edited, only a score computed via the existing service, which is exactly the
   `POST /api/opportunities/{id}/score/` action a user could trigger from the UI (there's no
   "recompute" button in the current UI, so I called the service directly — same effect, no code
   path exercised that a user couldn't reach through the API).

## Honesty checks I made against my own draft

- Removed any phrasing that implied the live chat or `propose_action`-via-SSE path had been
  observed against a real model — every chat/evaluation screenshot uses `FakeLLMClient`, and the
  limitations section says so.
- Did not claim a prototype-lab or pattern-library UI exists; called out its absence explicitly
  rather than only implying it via a missing screenshot.
- Did not claim `make dev` starts the frontend — it only starts Postgres + the backend
  (`Makefile`), so the README's local-setup section runs backend and frontend as two explicit
  commands rather than repeating TASK.md's "`make dev`" framing.
- Confirmed `.env` is gitignored and not present in `git status`; confirmed no `ANTHROPIC_API_KEY`
  or other secret is committed anywhere in the new files.

## Contradictions found vs. the docs I was pointed at

- TASK.md's setup section implies `admin`/`admin` works out of the `seed_demo` step alone; it
  doesn't (see ambiguity 1 above). Documented, not silently fixed.
- TASK.md's step 7 shows `make dev` as if it brings up the whole stack; the actual `Makefile`
  target only runs Postgres + the Django dev server, no frontend. README documents the real
  two-command flow instead.
- Nothing else in the read docs (`notion-brief-audit`, `discovery-forge-design`,
  `discovery-forge-schema-review`, the eleven worktree reports) contradicted what I found in the
  running app; the notion-brief-audit's "known gaps" list matched what I could reproduce.

## Not done / left for a human call

- No CI added, per TASK.md's explicit instruction to mention its absence, not resolve it.
- Did not attempt to run the live chat path against a real Anthropic key — TASK.md scoped this
  worktree to documentation, and the notion-brief-audit already names "prove the live chat path
  once, with a real key and a hard spend cap" as separate follow-up work.
