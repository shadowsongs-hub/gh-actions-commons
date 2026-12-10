# Design: add-python-db-hygiene-guard

## Context

Facts verified on gh-actions-commons `origin/main` @ `610ed82` and agentic-conductor
@ `1a3fcd582`.

- Source script: agentic-conductor `bin/check_db_hygiene.py` @ `1a3fcd582`. Stdlib only
  (`ast`, `dataclasses`, `pathlib`, `sys`). Public functions: `check_source(source, path)`,
  `check_paths(paths)`, `main(argv)`. Receivers are hardcoded as
  `_ASYNC_DB_RECEIVERS = {"repo", "session", "read_repo"}`. `main()` resolves the default
  target as `Path(__file__).parents[1] / "src"`, which is wrong once the script lives in
  another repo. The failure footer names `contexts/backend-db-design.md`, an agentic-conductor
  path.
- Source tests: agentic-conductor `tests/unit/test_db_perf_guards.py` @ `1a3fcd582`, the three
  functions `test_db001_*`, `test_db002_*`, `test_db003_*` (lines 69-139). The rest of that file
  tests agentic-conductor's repository and is not ported.
- agentic-conductor runs the script in pre-commit as a `language: system` hook with
  `pass_filenames: true` and `files: ^src/.*\.py$` (`.pre-commit-config.yaml`, hook
  `check-db-hygiene`).
- Unit layout to copy: `sops-guard/` and `release-please-lint/`. Each has `action.yml`
  (composite, one bash step that builds an args array from inputs and runs
  `"$GITHUB_ACTION_PATH/<script>.py"`), the script, `README.md`, and `tests/` with
  `test_*.py` that imports the script by `sys.path.insert(0, parents[1])`.
- CI: `.github/workflows/ci.yml` job `reviewer-tests` runs
  `python -m pytest --import-mode=importlib -q */tests`, so a new `tests/` dir needs no CI edit.
  Job `action-smoke` runs each composite action with `uses: ./<unit>` on good and bad
  fixtures and asserts the bad run's `outcome` is `failure`.
- The repo has no `.pre-commit-hooks.yaml` and no `pyproject.toml` / `setup.py` at the root.

## Goals / Non-Goals

**Goals:**
- One shared copy of DB001-DB003, usable as a composite action and as a pre-commit hook.
- The inputs the ticket names: `paths`, `db-receivers`, `ignore`.
- DB001-DB003 behaviour identical to the source for the default receivers plus `db`.

**Non-Goals:**
- Wiring any consumer repo, or removing agentic-conductor's local copy (separate ticket).
- The template-repo rollout (later follow-up, per the ticket).
- New rules, or changes to what DB001-DB003 detect.

## Reuse

Searched gh-actions-commons `origin/main` for `hygiene`, `pre-commit`, `aliased`,
`model_validate`, `ast.parse`: no overlapping unit. None found to extend.

- `sops-guard/action.yml` and `release-please-lint/action.yml`: their composite shape is
  copied (one bash step, env-mapped inputs, args array, `$GITHUB_ACTION_PATH`). Left as they
  are. A2, per agent-practices DR3 (minor local pattern, one repo).
- agentic-conductor `bin/check_db_hygiene.py`: moved here and extended (D1-D4). The source copy
  stays until the consumer-wiring ticket replaces it.

## Decisions

**D1 [planner-decided, H3] CLI shape.** The script uses `argparse`:

```
check_db_hygiene.py [--db-receivers session,db,repo,read_repo] [--ignore DB003,...]
                    [--annotations] [PATH ...]
```

- `PATH ...` positional, zero or more files or directories. Default `src`, relative to the
  current directory. Directories are walked for `*.py` (sorted); `.py` files are checked;
  other files are skipped. Positional paths are what pre-commit passes (`pass_filenames`).
- `--db-receivers`: comma-separated names. Default `session,db,repo,read_repo` (the ticket's
  default; the source set plus `db`). Whitespace around items is stripped; empty items are
  dropped. An empty result is a usage error.
- `--ignore`: comma-separated rule codes. Each must be one of `DB001`, `DB002`, `DB003`;
  any other code is a usage error, so a typo cannot silently disable nothing.
- `check_source(source, path, receivers=DEFAULT_RECEIVERS)` and
  `check_paths(paths, receivers=DEFAULT_RECEIVERS)` keep their source signatures, with the
  new keyword last, so the ported tests call them unchanged. `--ignore` is applied in `main()`
  as a filter on the result.
- Rejected: repeated flags (`--db-receiver x --db-receiver y`, the sops-guard style). The
  ticket fixes comma-separated values for the action inputs, and one comma string maps to one
  flag with no bash loop. Rejected: newline-separated inputs; same reason.

**D2 [planner-decided, H3] Exit codes and messages.**
- `0` no violation (after `--ignore`); `1` one or more violations; `2` usage error.
- Usage errors (exit 2): an unknown `--ignore` code, an empty receiver list, a `PATH` that
  does not exist, a file that does not parse (`SyntaxError`). A missing path is an error
  because a guard pointed at a wrong directory would otherwise pass with nothing checked.
- Violation lines keep the source format `<path>:<line>: <CODE> <message>`, path relative to
  the current directory when it is under it. Printed to stderr, then the footer
  `db-hygiene: <n> violation(s) found.` The agentic-conductor context path is removed from the
  footer; the README explains each rule and its suppression marker instead.
- `--annotations` additionally prints `::error file=<path>,line=<line>::<CODE> <message>` to
  stdout for each violation. The action passes it; the pre-commit hook does not, so a local
  commit gets plain lines. Rejected: always printing annotations (the sops-guard style), which
  puts `::error` noise in local pre-commit output; rejected: detecting `GITHUB_ACTIONS`, which
  also fires for pre-commit run inside a consumer's CI and doubles the output there.

**D3 [planner-decided, H3] Ship `.pre-commit-hooks.yaml`, `language: script`.**

```yaml
- id: python-db-hygiene
  name: python db hygiene (DB001-DB003)
  entry: python-db-hygiene-guard/check_db_hygiene.py
  language: script
  types: [python]
```

- `language: script` runs the file from the hook repo with no install step. The script must
  have the shebang `#!/usr/bin/env python3` and the git executable bit (`git update-index
  --chmod=+x`). Consumers narrow scope with `files:` and pass `args:` (for example
  `[--db-receivers, "session,repo"]`) in their own config.
- Rejected: `language: python`. pre-commit then runs `pip install .` on this repo, which needs
  a root `pyproject.toml` that packages a workflows repo. Rejected: not shipping the hook. Each
  consumer would then copy the script, which is the drift this change removes. Rejected:
  `language: system`; it cannot reference a file inside the hook repo.
- The README tells consumers to pin `rev:` to a commit SHA of this repo; it has no release tags.

**D4 Script location and name.** `python-db-hygiene-guard/check_db_hygiene.py`, the source
file name kept so the port is traceable. The docstring drops agentic-conductor specifics (the
"44 column proxies" figure, the "~0.2 s across `src/`" timing) and names `--db-receivers` in
the DB001 text. A2: copies the `sops-guard/sops_guard.py` placement (script beside
`action.yml`).

**D5 Action.** `action.yml`, composite, one bash step, inputs:

| Input | Default | Maps to |
|---|---|---|
| `paths` | `src` | positional paths, split on whitespace (spaces or newlines) |
| `db-receivers` | `session,db,repo,read_repo` | `--db-receivers` |
| `ignore` | `""` | `--ignore` when non-empty |

Always passes `--annotations`. Runs `python3 "$GITHUB_ACTION_PATH/check_db_hygiene.py"` from
the workspace (the caller's checkout). No dependency install: the script is stdlib only.
Inputs go through `env:`, never inline `${{ }}` in `run:`, as in sops-guard. `paths` is split
with `read -ra`, so a path with a space is not supported; README says so. A2, per the
sops-guard pattern.

**D6 Tests.** `python-db-hygiene-guard/tests/test_db_hygiene.py`, importing the script the way
`release-please-lint/tests` imports `lint`. Port the three source tests unchanged in substance
(their snippets and asserts). Add parametrize cases, not new behaviours per function, for:
`db.*` flagged by default; a custom `--db-receivers` that excludes `repo` stops flagging
`repo.*`; `--ignore DB003` drops DB003 and exits 0; unknown `--ignore` code exits 2; a missing
path exits 2; `--annotations` emits `::error file=...,line=...`. Unit tests only; no
integration tier (operator ruling 2026-11-17).

**D7 Smoke fixtures.** `tests/fixtures/good/app.py` (offloaded read, hoisted `aliased`,
single validation) and `tests/fixtures/bad/app.py` (one violation each of DB001-DB003). Names
are not `test_*`, so pytest does not collect them. Two `action-smoke` steps: good passes;
bad, with `continue-on-error: true`, then an assert step `test "$OUTCOME" = failure`. A1, per
the `release-please-lint` good/bad fixtures and the sops-guard assert step.

**D8 Merge mode: autonomous.** HARN is a designated auto-merge board. No contract another
repo depends on yet: no consumer is wired.

## Risks / Trade-offs

- **R1** The executable bit is lost on some checkouts or edits -> the hook then fails with
  "permission denied". Set it with `git update-index --chmod=+x` and verify with
  `git ls-files -s` showing mode `100755` (task 1.1 validation).
- **R2** Adding `db` to the default receivers flags `db.*` calls agentic-conductor did not
  flag -> only matters when a consumer is wired (separate ticket); README documents the
  default and `--db-receivers`.
- **R3** The script skips the AST walk when cheap substring prefilters miss (`"async def "`
  and `".get("`, `"aliased("`, `"model_validate"` and `"model_dump"`) -> kept from the source
  for speed; behaviour is unchanged.
- **R4** A `rev:` pinned to `main` in a consumer is mutable -> README says pin a SHA.

## Open Questions

None.
