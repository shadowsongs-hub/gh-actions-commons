# Proposal: add-python-db-hygiene-guard

## Why

agentic-conductor has a stdlib-only AST lint, `bin/check_db_hygiene.py` (rules DB001-DB003),
that catches three SQLAlchemy / FastAPI / Pydantic performance mistakes. It lives in one repo
only. Other Python services repeat the same mistakes and have no guard. This change moves the
lint into gh-actions-commons as a shared composite action and a pre-commit hook, so every
Python repo runs one copy of it.

## What Changes

- New unit `python-db-hygiene-guard/` with `action.yml` (composite), the script
  `check_db_hygiene.py`, a `README.md`, and `tests/` with good and bad fixtures.
- The script is ported from agentic-conductor at `1a3fcd582` (PR #1742), with three changes:
  configurable DB receivers (`--db-receivers`), rule suppression (`--ignore`), and paths taken
  from the command line or the current directory instead of the script's own repo root.
- Action inputs: `paths` (default `src`), `db-receivers` (default `session,db,repo,read_repo`),
  `ignore` (default empty).
- New `.pre-commit-hooks.yaml` at the repo root with one hook, `python-db-hygiene`.
- `.github/workflows/ci.yml`: `action-smoke` runs the action on a good and a bad fixture.
- `README.md`: one catalog row.

## Impact

- Repo: `shadowsongs-hub/gh-actions-commons` only.
- No consumer changes. Wiring agentic-conductor (and deleting its local copy) is a separate
  ticket. The template-repo rollout is a later follow-up. Both are named out of scope by the
  ticket.
- No breaking change: all files are new, except one CI step block, one README row and the new
  root `.pre-commit-hooks.yaml`.
