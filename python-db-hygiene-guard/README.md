# python-db-hygiene-guard

A composite action (and matching pre-commit hook) that fails when a Python service makes
one of three common PostgreSQL / SQLAlchemy / FastAPI performance mistakes. It is a
stdlib-only AST lint: no dependencies, no network, no database.

| Rule | What it catches | The fix | Suppression marker |
|------|-----------------|---------|--------------------|
| `DB001` | A sync DB call (`session.*`, `db.*`, `repo.*`, or any configured receiver) made directly on the event loop inside a FastAPI `async def` GET route handler. It blocks the loop while the query runs. | Offload via `run_in_threadpool` / `asyncio.to_thread` with a per-request session, or make the route a plain `def`. | `# db-hygiene: allow-async-db` |
| `DB002` | `aliased(...)` called inside a function body. Each call clones every column proxy and busts SQLAlchemy's statement compile cache. | Hoist to a module-level `aliased(Model, name="...")` constant, or decorate a cached-only expression builder with `@functools.cache` / `@lru_cache`. | `# db-hygiene: allow-aliased` |
| `DB003` | Multi-pass Pydantic validation: `*.model_validate({**...model_dump()...})`. Serialising then re-validating costs a second pass over every field. | Extract the ORM attributes once into a dict helper and validate a single time. | `# db-hygiene: allow-double-validate` |

A suppression marker goes on the reported line (for `DB001`/`DB002`/`DB003`) or on the
handler's `def` line (`DB001`). Rules are skipped with `--ignore` on the CLI or the
`ignore` input.

## Usage

As a composite action:

```yaml
on:
  pull_request:

jobs:
  db-hygiene:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: shadowsongs-hub/gh-actions-commons/python-db-hygiene-guard@main
        with:
          paths: src
```

As a pre-commit hook, pinned to a commit SHA (this repo has no release tags):

```yaml
repos:
  - repo: https://github.com/shadowsongs-hub/gh-actions-commons
    rev: <commit-sha>
    hooks:
      - id: python-db-hygiene
        files: ^src/.*\.py$
        args: [--db-receivers, "session,repo"]
```

`pre-commit` passes file names as positional paths, which is exactly what the script
takes. Set `files:` to narrow the scope and `args:` to tune the receivers or `--ignore`.

## Inputs

| Input | Default | Purpose |
|-------|---------|---------|
| `paths` | `src` | Whitespace-separated files or directories. Directories are walked for `*.py`; other files are skipped. |
| `db-receivers` | `session,db,repo,read_repo` | Comma-separated receiver names that `DB001` treats as a DB handle. |
| `ignore` | empty | Comma-separated rule codes to skip, for example `DB003`. |

`paths` is split on whitespace, so a path containing a space is not supported.

## Exit codes

| Code | Meaning |
|------|---------|
| `0` | No violation remains after `ignore`. |
| `1` | One or more violations. Each prints as `<path>:<line>: <CODE> <message>` on stderr, then `db-hygiene: <n> violation(s) found.` The action also emits `::error file=...,line=...` annotations on stdout. |
| `2` | Usage error: an unknown `ignore` code, an empty receivers list, a path that does not exist, or a file that does not parse. |

## Run it locally

```bash
python3 python-db-hygiene-guard/check_db_hygiene.py src
```

## Requirements

Python 3 on the runner. The script is stdlib only; nothing is installed.
