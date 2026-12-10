# Tasks: add-python-db-hygiene-guard

<!-- opsx:tdd-header:begin -->
## Test rule for this change

A test case (TC) in this file names a behaviour that must hold. It is not a request for a new test function.

1. Before you write a test, find the tests that already drive the same code. Extend one, or add a parametrize row.
2. Write a new test function only for a behaviour that no existing test fails on.
3. See each new test fail without your change. A test that passes before the change proves nothing.
4. Cover every TC: with a new test, with an extended test, or with a note under the task, `covered by <test name>`.
5. State two numbers in the pull request: new unit test functions and added source lines. Above 5 new tests and above 1 test for each 10 added source lines, state the reason.
6. A task on a Makefile, a prompt, a document, a preset or a migration gets no unit test. Its proof is the command in its Validation line, run and quoted in the pull request.

The `testing` context has the full rules. It wins over any other test instruction in this file.
<!-- opsx:tdd-header:end -->

<!-- opsx:repos-table:begin -->
## Repositories & Branches

| Repo | Path | Branch | Role |
|------|------|--------|------|
| `gh-actions-commons` | `.` | `feat/add-python-db-hygiene-guard` | Code changes — new python-db-hygiene-guard unit, root .pre-commit-hooks.yaml, CI smoke steps, README catalog row |
<!-- opsx:repos-table:end -->


## 1. Script

<!-- opsx:phase-summary:1:begin -->
**Goal**: Port the DB001-DB003 lint with the D1 CLI and D2 exit codes
**Input**: agentic-conductor bin/check_db_hygiene.py and tests/unit/test_db_perf_guards.py @ 1a3fcd582
**Output**: check_db_hygiene.py (mode 100755), its unit tests, good and bad fixtures
**Validation**: python -m pytest --import-mode=importlib -q */tests passes; git ls-files -s shows 100755 for the script
<!-- opsx:phase-summary:1:end -->


- [x] 1.1 Create `python-db-hygiene-guard/check_db_hygiene.py` from agentic-conductor
      `bin/check_db_hygiene.py` @ `1a3fcd582`, with the D1 argparse CLI (`PATH ...`,
      `--db-receivers`, `--ignore`, `--annotations`), the D2 exit codes and messages, the
      `receivers` keyword on `check_source` / `check_paths`, and the D4 docstring edits. Shebang
      `#!/usr/bin/env python3`; set the executable bit with `git update-index --chmod=+x` (R1)
<!-- opsx:tdd:1.1:begin -->
  - **Input**: Python sources and the CLI flags of design D1
  - **Expected Output**: Violation lines and exit codes per design D2
  - **Validation**: Task 1.2 tests pass
  - **Test Cases (behaviours to cover):**
    - TC1: check_source on the three ported snippets (bad/good per rule) → DB001, DB002, DB003 flagged on bad, nothing on good (covered by the ported tests in 1.2)
    - TC2: check_source on an async GET handler calling db.query(), with default receivers → one DB001
    - TC3: check_source on an async GET handler calling repo.get(), with receivers={'session'} → no violation
    - TC4: main(['--ignore', 'DB003', <file with only DB003>]) → exit 0; main(['--ignore', 'DB009', <file>]) → exit 2
    - TC5: main([<path that does not exist>]) → exit 2; main([<file with a syntax error>]) → exit 2
    - TC6: main(['--annotations', <bad file>]) → exit 1 and stdout has '::error file=<path>,line=<n>::DB00x'
<!-- opsx:tdd:1.1:end -->
- [x] 1.2 Add `python-db-hygiene-guard/tests/test_db_hygiene.py`: port the three DB001-DB003
      tests from agentic-conductor `tests/unit/test_db_perf_guards.py` @ `1a3fcd582`, and add
      the D6 cases as parametrize rows
- [x] 1.3 Add `python-db-hygiene-guard/tests/fixtures/good/app.py` and
      `python-db-hygiene-guard/tests/fixtures/bad/app.py` (D7)

## 2. Action and hook

<!-- opsx:phase-summary:2:begin -->
**Goal**: Expose the script as a composite action and a pre-commit hook
**Input**: Phase 1 script; sops-guard/action.yml pattern; ci.yml action-smoke job
**Output**: action.yml, .pre-commit-hooks.yaml, two smoke steps plus an assert step
**Validation**: actionlint passes; action-smoke passes on good and records failure on bad
<!-- opsx:phase-summary:2:end -->


- [x] 2.1 Add `python-db-hygiene-guard/action.yml`: composite, inputs `paths`, `db-receivers`,
      `ignore`, mapped as in D5, always passing `--annotations`
- [x] 2.2 Add `.pre-commit-hooks.yaml` at the repo root with the D3 hook `python-db-hygiene`
- [x] 2.3 In `.github/workflows/ci.yml` job `action-smoke`, add the D7 steps: the action passes
      on `python-db-hygiene-guard/tests/fixtures/good`, fails on
      `python-db-hygiene-guard/tests/fixtures/bad`, and an assert step checks the failure outcome
<!-- opsx:tdd:2.3:begin -->
  - **Input**: uses: ./python-db-hygiene-guard with paths set to the good and the bad fixture dir
  - **Expected Output**: good step succeeds; bad step outcome is failure; assert step passes
  - **Validation**: action-smoke job green on the PR
<!-- opsx:tdd:2.3:end -->

## 3. Docs

<!-- opsx:phase-summary:3:begin -->
**Goal**: Document the unit and list it in the catalog
**Input**: design D1-D7, R4
**Output**: python-db-hygiene-guard/README.md and one catalog row
**Validation**: Task 3.3 commands pass and their output is quoted in the PR
<!-- opsx:phase-summary:3:end -->


- [x] 3.1 Add `python-db-hygiene-guard/README.md` in the `sops-guard/README.md` shape: one
      table row per rule (what it catches, the fix, the suppression marker), Usage for the
      action and for pre-commit (`rev:` pinned to a SHA, R4), the Inputs table, exit codes
      (D2), and the whitespace-split note on `paths` (D5)
- [x] 3.2 Add a `python-db-hygiene-guard` row to the Catalog table in `README.md`, kind
      `Composite action`, status Current
- [x] 3.3 Run `python -m pytest --import-mode=importlib -q */tests`, `actionlint` (config
      `.github/actionlint.yaml`), and
      `pre-commit try-repo . python-db-hygiene --files python-db-hygiene-guard/tests/fixtures/bad/app.py`
      (expect a failure listing DB001-DB003) from the repo root; quote the output in the PR

<!-- opsx:metadata:begin -->
---

## Enhancement Metadata

**Enhanced**: 2026-12-10
**Methodology**: Spec-Driven Development + TDD
**Enhancements Applied**:
- TDD Workflow Header
- Repositories & Branches table
- Phase summaries (Goal/Input/Output/Validation)
- Task-level TDD criteria on 2 task(s)
- 6 test case(s) across complex tasks
- 0 task(s) flagged [MANUAL] (blocking pause)
- 0 task(s) flagged [MANUAL-DEFER] (non-blocking)
- 0 task(s) flagged [OPS]
- 0 task(s) routed to Cross-Repo Follow-ups

**Status**: Ready for implementation.
<!-- opsx:metadata:end -->
