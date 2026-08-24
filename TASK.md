# Your task: the `open-source-packaging` worktree

The app is functionally complete — eleven worktrees merged, 276 tests passing. This worktree makes the repository publishable. **You are writing documentation and capturing screenshots. You are not adding features.**

## 1. Read first

- `docs/plans/2026-08-24-notion-brief-audit.md` — **start here.** It states exactly what is built, what is deliberately absent, and what has never been verified.
- `docs/plans/2026-08-24-discovery-forge-design.md` — the architecture you are describing.
- `docs/plans/2026-08-24-discovery-forge-schema-review.md` — why the schema differs from the original idea. Useful for the "design decisions" part of the README.
- The eleven `*-report.md` files in `docs/plans/` — the known gaps are already documented there. Do not rediscover them; use them.

## 2. Honesty rules — these are not negotiable

This project's entire thesis is that AI work should be verifiable and should not overstate itself. A README that oversells it would undercut the thing it is arguing for.

- **The live chat path has never been run against a real Anthropic API key.** `AnthropicClient` is implemented and unit-tested against mocks; no real call has ever been made. `propose_action` firing mid-chat and arriving as an SSE `proposals` event is implemented and type-checked but never observed. **Say so plainly** in the README's limitations section. Do not write "grounded AI chat" as though it has been demonstrated end to end — describe what is built and state what is unverified.
- No screenshot may show a capability that does not work. If you cannot produce a screenshot of something, do not describe it as though you did.
- Do not claim production readiness, enterprise readiness, or scale. The demo data is synthetic and the app runs locally.
- Do not invent benchmarks, metrics, or adoption numbers.

## 3. `README.md`

The audience is a technical reviewer or a hiring manager who will spend two minutes before deciding whether to keep reading. Structure it so the differentiators land first.

**Lead with the human-in-the-loop guarantee.** That ordering is deliberate — it is the claim that matches the domain and the one least likely to appear in anyone else's portfolio project:

> The assistant can analyse and propose database changes, but no code path exists from a model response to a domain-table write. Every write passes a human reviewer and lands in an audit log. There is a test asserting this.

Then, in order:

1. **What it is** — one paragraph. A Django REST + React app for mapping messy business workflows and evaluating where agentic AI could safely help.
2. **The three things that make it not a CRUD app:**
   - No AI write path (above).
   - **A real evaluation harness** — deterministic assertions are authoritative, an LLM judge is advisory and never overrides them, a human can override both. Explain the precedence.
   - **Grounded chat with detectable hallucinated citations** — the context builder emits stable ref ids, the model must cite them, and any cited id that was never in the context window is dropped and logged. Explain why that makes grounding a mechanism rather than a claim.
3. **Architecture** — a Mermaid diagram (```mermaid fenced block; GitHub renders it). Show the layers and the dependency direction, including that domain apps never import `assistant` and that `common` is the foundation layer. Mention the architecture test that enforces it.
4. **Demo flow** — walk the seeded Claims / FNOL scenario end to end with screenshots: capture the workflow → identify the opportunity → score it → review the score's rationale → review queue with a proposed change → accept it.
5. **Local setup** — Docker Postgres, venv, migrate, `seed_demo`, `make dev`, the three logins (`admin`/`admin`, `demo.analyst`/`demo`, `demo.reviewer`/`demo`). Must be copy-pasteable and actually work. **Test it by following your own instructions from scratch.**
6. **Design decisions worth defending** — short, specific. Good candidates: scores are append-only computed snapshots, not editable fields; null means "not assessed" and propagates to an `insufficient_evidence` recommendation rather than a fabricated number; provenance is an id not a FK because the dependency direction wins; the assistant may propose evidence but never a score, because proposing a score means proposing a conclusion.
7. **Limitations** — honest, per §2. Include: never run against a real API key, no pagination past the first page, no CI, local only, synthetic data only, `TestCase` has no create/edit UI.
8. **Tech stack and test/lint commands.**

Keep it tight. A long README is not a good one. Prose that explains *why* beats a feature list.

## 4. `LICENSE`

MIT. Copyright holder: **Ollie Signorini**, year 2026.

## 5. `CONTRIBUTING.md`

Short and practical:

- Local setup pointer to the README.
- **`make check` before any PR** — ruff, mypy over `services/`, `makemigrations --check --dry-run`, pytest, frontend typecheck and build. There is no CI, so this is the only gate; say that explicitly.
- The rules that keep the codebase coherent: business logic in `services/`; nothing imports `assistant`; `common` depends on nothing above it; migrations are reviewed carefully; synthetic data only, never real customer data.
- How to add a scoring rule (the rules table is data — point at it).

## 6. Screenshots

Use Playwright against your own running stack. Save to `docs/screenshots/`, referenced from the README with relative paths.

Capture at a consistent viewport (1440×900 is fine), **light theme** for the README:

- Dashboard
- Workflow detail — steps, pain points, systems
- Opportunity register with filters
- Opportunity detail with the score card, showing the rationale and every matched rule
- An opportunity showing **insufficient evidence** — the dashed treatment. This is the null-propagation rule made visible and it is worth its own screenshot.
- Review queue — the diff, the rationale, the citations linking back to source objects
- The chat widget open, showing its context indicator
- Evaluation results showing the three scoring layers
- Django admin, one screen

You will need a pending `ProposedAction` for the review queue — create one in a shell (see `docs/plans/`, or write a small script). Also grab **one dark-theme screenshot** to show the toggle exists.

Optimise the PNGs if they are large; a repo full of 2MB screenshots is its own smell.

## 7. Setup

```bash
python -m venv .venv
.venv/Scripts/python.exe -m pip install -e ".[dev]"
cp .env.example .env          # set POSTGRES_PORT=5443 — yours alone
docker compose up -d
cd backend && ../.venv/Scripts/python.exe manage.py migrate && ../.venv/Scripts/python.exe manage.py seed_demo
cd ../frontend && npm install && cd .. && make types
```

Run on **non-default ports** — other stacks hold 8000, 8100, 8200, 8300, 4173, 4200, 4300, 5173:

```bash
cd backend && ../.venv/Scripts/python.exe manage.py runserver 8400
cd frontend && VITE_API_TARGET=http://localhost:8400 npx vite --port 4400 --strictPort
```

## 8. Hard rules

- **Do not change models. Do not generate migrations.** `makemigrations --check --dry-run` must report *no changes*.
- **Do not break the existing 276 tests.** You should not need to touch application code at all; if you think you do, say why in your report first.
- Do not add CI. That is Ollie's decision, still open — mention its absence in the README and CONTRIBUTING, do not resolve it.
- No real API keys anywhere. `.env` is gitignored; never commit a secret, and check you have not.

## 9. Finishing

- **Follow your own README setup instructions from a clean state and confirm they work.** Documentation that has not been executed is a guess.
- Commit as you go.
- Before finishing: ruff, mypy over `services/`, `makemigrations --check --dry-run`, pytest, frontend typecheck and build.
- Write `docs/plans/2026-08-24-open-source-packaging-report.md`: what you wrote, screenshots captured, anything in the README you were unsure was accurate, and anything you found that contradicts the docs.
- Set the worktree comment via `orca worktree set --worktree active --comment "<status>" --json`.
- Work autonomously; record ambiguities and your resolution in the report.
