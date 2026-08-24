# Contributing

## Setup

See the [README's Local setup section](README.md#local-setup) — venv, Postgres via Docker,
migrate, `seed_demo`, `make types`, then the two dev servers.

## Before opening a PR: `make check`

```bash
make check
```

runs ruff, mypy over the whole backend, `makemigrations --check --dry-run`, the full pytest
suite, and the frontend typecheck + build.

CI (`.github/workflows/check.yml`) runs the same steps on every push and pull request, so you will
find out either way — but find out locally first. If it's slow, that's still faster than a red
build. The two are meant to stay in step: **if you change one, change the other.**

`makemigrations --check --dry-run` matters more than it looks: it's the one check that would have
caught competing migrations if this project were still being built across parallel branches. Don't
skip it because "I didn't touch models" — if you did touch a model without a migration, this is
how you find out.

## Rules that keep the codebase coherent

- **Business logic lives in `services/`, not in views, not in serializers, not in React
  components.** A view validates, delegates to a service, and serialises the result.
- **Nothing imports `assistant`.** `assistant` may import domain apps (`discovery`,
  `opportunities`, `prototypes`, `patterns`) and `common`; the reverse is never allowed, including a
  string-based lazy FK reference. `common/tests/test_architecture.py` checks this by walking the
  AST of every other app, not just grepping for `import assistant` — a `ForeignKey` with a lazy
  `"assistant.Model"` string target trips it too.
- **`common` depends on nothing above it.** It's the foundation layer; everything else may depend
  on it. A domain app or `assistant` importing something from `common` is fine. `common` importing
  from anywhere else in this repo is not.
- **Migrations are reviewed carefully.** This project locked the schema before any feature work
  started specifically to avoid migration conflicts; a stray migration now is either a real schema
  change (say so in the PR) or a sign something upstream drifted (find out why before merging).
- **Synthetic data only, never real customer data.** Everything seeded or committed here is
  invented for the demo. Don't add real records, real logs, or anything that could be mistaken for
  one, no matter how anonymised it looks.

## Adding a scoring rule

The recommendation rules in `opportunities/services/scoring.py` are a data table, not an
if/else tree — each rule has a priority, a predicate over `(value, feasibility, risk,
data_readiness)`, an id, and a recommendation string. Add a rule by adding a row to that table and
a test asserting it fires (and doesn't fire) where expected; you should not need to touch the
function that walks the table. Bump `ALGORITHM_VERSION` if the change would alter a rule's
behaviour for previously-scored opportunities — that's what lets historic `OpportunityScore` rows
stay honest about which rubric produced them.

## No real API keys

`.env` is gitignored. Never commit `ANTHROPIC_API_KEY` or any other secret — check your diff before
pushing, especially if you've been testing against a real key locally.
