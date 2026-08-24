# Audit against the original Notion brief

Checking the built app against *DiscoveryForge — Agentic Discovery Analyst portfolio build* before going public. Verified against the codebase and the running app, not from memory.

**Verdict: functionally complete. Every module, chat mode and MVP in the brief is built. What is missing is the open-source packaging the brief itself asked for — and it asked for it explicitly.**

---

## Product modules

| Brief | Status |
|---|---|
| **1. Workflow Discovery** — `BusinessUnit`, `Workflow`, `WorkflowStep`, `System`, `PainPoint`, `Control`, `DataSource` | Built. `DataSource` deliberately cut (review A4 — `System` + `category=data_quality` covers it). `Control` specified and built. |
| **2. AI Opportunity Register** — `AutomationOpportunity`, `OpportunityScore`, `HumanReview`, `Decision` | Built. `Decision` deliberately cut (review A2 — duplicated `HumanReview` + `status`). |
| **3. Agent Prototype Lab** — `AgentPrototype`, `Tool`, `PromptVersion`, `TestCase`, `EvaluationRun`, `EvaluationResult` | Built, all six. |
| **4. Reusable Pattern Library** — `ReusablePattern`, `PatternExample`, `BestPractice`, `AntiPattern` | Built as one model with `polarity` (review A3). All six canonical patterns seeded. |
| **AI chat** — `ChatSession`, `ChatMessage`, `ChatCitation` | Built, plus `ProposedAction` and `LLMCall`. |

## Chat modes

The brief names four. All four exist, and `build_context` implements five context types:

- `_build_workflow_context` — workflow chat
- `_build_opportunity_context` — opportunity chat
- `_build_evaluation_context` — evaluation chat
- `_build_global_context` — pattern chat, cross-workspace
- `_build_prototype_context` — extra, not in the brief

## Assistant capability phases

| Brief | Status |
|---|---|
| Phase 1 — read-only analyst | Built. Hybrid: pre-stuffed anchor context plus read-only tools. |
| Phase 2 — proposed writes | Built. `ProposedAction` for pain points, opportunities, test cases, patterns. |
| Phase 3 — verified write-back | Built. Accept / edit-then-accept / reject, reviewer-only, `AuditEvent` logged. |

**One deliberate deviation.** The brief lists "update score" as a proposable action. Scores are computed, append-only outputs of the rubric — letting the assistant propose one would mean proposing a *conclusion* rather than the evidence behind it. The assistant can propose the inputs (pain points, data-readiness answers) and the score recomputes. Worth stating in the README as a design position, not hiding.

## MVP sequence

All six are done, though not in the brief's order — the MVP phasing was dropped in favour of a frozen schema plus parallel worktrees.

| MVP | Status |
|---|---|
| 1 — Discovery database | Models, admin, seeded sample data |
| 2 — Opportunity scoring | Rules-table service, append-only scores, `rationale` explaining every component |
| 3 — REST API layer | DRF, serializers, filters, permissions, API tests, OpenAPI |
| 4 — React frontend | Dashboard, workflow, register, score cards, review queue, authoring forms. **Correction:** there are no prototype-lab, evaluation or pattern-library React screens — this row originally claimed them. Those three are modelled, API-backed and tested, but reachable only through Django admin. Caught by the packaging worktree, not by this audit. |
| 5 — AI chat, read-only | SSE streaming, grounded, citations resolved against the context window |
| 6 — Proposed actions | Accept/reject, audit log, reviewer-only |

## Open-source quality signals

The brief lists these explicitly. This is the whole gap:

| Signal | Status |
|---|---|
| `README.md` with architecture, demo flow, screenshots, local setup | **Missing** |
| `CONTRIBUTING.md` | **Missing** |
| `LICENSE` (MIT) | **Missing** |
| Screenshots | **Missing** |
| `.env.example` | Present |
| `pyproject.toml` | Present |
| Type hints in service-layer code | Present — mypy clean over 20 service modules |
| Tests for models, services, serializers, API | Present — 276 passing |
| Synthetic demo data only | Present |
| Validation around proposed actions before write-back | Present — accept-time, through the public serializer |
| Clear Django / React separation | Present — enforced by an architecture test |

## Known gaps beyond the brief

1. **The live chat path has never been proven end to end.** `AnthropicClient` is implemented and unit-tested with mocks, but no real key has ever been used. `propose_action` firing mid-chat and arriving as an SSE `proposals` event is implemented and type-checked, never observed. This is the single largest untested claim in the project and the README must not overstate it until it is run once.
2. **No pagination beyond the first page** in chat history and the review queue (25 rows). Fine for the demo, not for scale.
3. **No CI.** A deliberate choice; `make check` is the merge gate. Worth reconsidering before going public, since contributors will not know to run it.
4. **`TestCase` has no create/edit UI** — proposals for test cases fall back to a JSON editor.

## Recommendation

Two pieces of work stand between this and a public repo:

1. **Prove the live chat path once**, with a real key and a hard spend cap, then screenshot it. Everything else in the README is already demonstrable; this is the one claim that would be embarrassing to have wrong.
2. **Write the open-source packaging** — README with architecture diagram, demo flow and screenshots, LICENSE, CONTRIBUTING. The brief asked for all of it.

Nothing else in the Notion page is unbuilt.
