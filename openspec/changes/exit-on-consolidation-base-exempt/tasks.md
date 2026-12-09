# Tasks: exit-on-consolidation-base-exempt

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
| `gh-actions-commons` | `.` | `feat/exit-on-consolidation-base-exempt` | Code changes — conductor-review workflow, its unit tests and README |
<!-- opsx:repos-table:end -->


## 1. Workflow

<!-- opsx:phase-summary:1:begin -->
**Goal**: The workflow exits 0 with a notice on 409 consolidation_base_exempt
**Input**: conductor-review.yml at origin/main; backend code from agentic-conductor 188abebfe (design D1)
**Output**: A third clean 409 branch beside stale_head and pr_not_open
**Validation**: Phase 2 tests
<!-- opsx:phase-summary:1:end -->


- [x] 1.1 In `.github/workflows/conductor-review.yml`, in the `elif code == 409:` branch,
      add a `consolidation_base_exempt` case that prints the D3 notice and calls
      `sys.exit(0)`, before the final `refused(code, parsed)` (design D1, D2, D3)
<!-- opsx:tdd:1.1:begin -->
  - **Input**: POST /api/v1/review answers 409 with detail.code consolidation_base_exempt
  - **Expected Output**: ::notice:: line naming consolidation_base_exempt and the roll-up to main; exit code 0
  - **Validation**: test_tc9_conflict_passes_with_notice[consolidation_base_exempt] passes
  - **Test Cases (behaviours to cover):**
    - TC1: request step against a stub conductor answering 409 {detail:{code:consolidation_base_exempt}} → exit 0 and a ::notice:: line
    - TC2: request step against a stub conductor answering 409 {detail:{code:some_new_code}} → non-zero exit and 'conductor refused the review' in stdout
    - TC3: 409 stale_head and pr_not_open → covered by test_tc9_conflict_passes_with_notice
<!-- opsx:tdd:1.1:end -->

## 2. Tests

<!-- opsx:phase-summary:2:begin -->
**Goal**: Cover the new clean exit and keep unknown 409 codes failing
**Input**: conductor-review/tests/test_conductor_review.py
**Output**: Two new parametrize cases, no new test function
**Validation**: python -m pytest --import-mode=importlib -q */tests and actionlint pass
<!-- opsx:phase-summary:2:end -->


- [x] 2.1 In `conductor-review/tests/test_conductor_review.py`, add
      `"consolidation_base_exempt"` to the parametrize of
      `test_tc9_conflict_passes_with_notice`, and add a `409` unknown-code case to
      `test_tc8_gateway_failure_vs_refusal` (design D4)
- [x] 2.2 Run `python -m pytest --import-mode=importlib -q */tests` and `actionlint`
      (config `.github/actionlint.yaml`) from the repo root; both pass

## 3. Docs

<!-- opsx:phase-summary:3:begin -->
**Goal**: The README result mapping lists the new code
**Input**: README.md conductor-review section
**Output**: One new table row
**Validation**: The row is present after 409 pr_not_open
<!-- opsx:phase-summary:3:end -->


- [x] 3.1 In `README.md`, add the `409 consolidation_base_exempt` row to the
      `conductor-review` result mapping table, after the `409 pr_not_open` row (design D5)

<!-- opsx:metadata:begin -->
---

## Enhancement Metadata

**Enhanced**: 2026-12-09
**Methodology**: Spec-Driven Development + TDD
**Enhancements Applied**:
- TDD Workflow Header
- Repositories & Branches table
- Phase summaries (Goal/Input/Output/Validation)
- Task-level TDD criteria on 1 task(s)
- 3 test case(s) across complex tasks
- 0 task(s) flagged [MANUAL] (blocking pause)
- 0 task(s) flagged [MANUAL-DEFER] (non-blocking)
- 0 task(s) flagged [OPS]
- 0 task(s) routed to Cross-Repo Follow-ups

**Status**: Ready for implementation.
<!-- opsx:metadata:end -->
