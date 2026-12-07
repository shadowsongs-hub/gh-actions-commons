# Tasks: add-conductor-review-workflow

<!-- opsx:tdd-header:begin -->
## TDD WORKFLOW - MANDATORY FOR ALL TASKS

**CRITICAL**: This project follows strict Test-Driven Development (TDD). Before implementing ANY task:

### RED-GREEN-REFACTOR Cycle

1. **RED Phase - Write Failing Tests FIRST**
   - Read the task's TDD Test Cases (TC1-TCN)
   - Create test file in `tests/` directory
   - Write ALL test cases from the task BEFORE any implementation
   - Run tests - they MUST fail (import errors, missing functions, etc.)
   - If tests pass without implementation, you wrote the tests wrong!

2. **GREEN Phase - Implement Minimal Code**
   - Write ONLY enough code to make tests pass
   - Run tests after each implementation
   - All tests must pass before marking task complete

3. **REFACTOR Phase - Improve Code Quality**
   - Clean up implementation
   - Remove duplication
   - Improve naming
   - Tests must still pass after refactoring

### Task Completion Criteria

**A task is NOT complete until:**
- All TDD test cases are written
- All tests pass (or are justifiably skipped with documentation)
- Implementation matches the Expected Output
- Test results documented in tasks.md

**For skipped tests:**
- Add `@pytest.mark.skip(reason="...")` with clear justification
- Document in tasks.md under "Skipped Test Cases" section
- Explain why feature is deferred and when it will be implemented

### Test Organization

```
tests/
├── core/           # Core module tests
├── <module>/       # Module-specific tests
└── conftest.py     # Shared fixtures
```

### Running Tests

```bash
# Activate venv, install dev deps, run tests
source .venv/bin/activate
uv sync --extra dev
pytest tests/ -v --tb=short
```

**See Also:**
- Check project AGENTS.md for unit testing workflow
- Check knowledge base for TDD lessons and standards
<!-- opsx:tdd-header:end -->

<!-- opsx:repos-table:begin -->
## Repositories & Branches

| Repo | Path | Branch | Role |
|------|------|--------|------|
| `gh-actions-commons` | `.` | `feat/add-conductor-review-workflow (from main)` | Code changes — new reusable workflow, its tests, README |
<!-- opsx:repos-table:end -->


## 1. Reusable workflow

<!-- opsx:phase-summary:1:begin -->
**Goal**: conductor-review.yml exists with the operator-approved inputs, secret, permissions and two steps
**Input**: design.md D1 to D9; conductor contract at agentic-conductor 952493d88
**Output**: .github/workflows/conductor-review.yml
**Validation**: Phase 2 tests pass; actionlint passes where installed
<!-- opsx:phase-summary:1:end -->


- [x] 1.1 Add `.github/workflows/conductor-review.yml` with `on: workflow_call`, inputs
      `runs-on` (default `self-hosted`), `conductor-url` (required), `pr-number`
      (optional, default empty), and the required secret `CONDUCTOR_REVIEW_TOKEN`.
      One job `review` with `permissions: {}`, `timeout-minutes: 50`, job `env`
      `CONDUCTOR_POLL_SECONDS: "15"` and `CONDUCTOR_POLL_DEADLINE_SECONDS: "2700"`,
      and the concurrency block of design D8. Add a header comment that states the
      security posture (no checkout, no model, no write token) and links design D1.
- [x] 1.2 Add step 1 `Resolve the pull request` (`id: resolve`, `shell: python3 {0}`)
      per design D2 and D3. It writes `skip`, `pr_number` and `head_sha` to
      `GITHUB_OUTPUT` and prints a notice on a skip.
- [x] 1.3 Add step 2 `Request the conductor review` (`shell: python3 {0}`,
      `if: steps.resolve.outputs.skip != 'true'`) that posts the request, polls the
      record and ends per design D4 to D7. Pass the URL, token, repo, PR and SHA as
      step `env`. Print nothing secret (design D9).

## 2. Tests

<!-- opsx:phase-summary:2:begin -->
**Goal**: The real step scripts are proven against a stub conductor
**Input**: The two step scripts from Phase 1
**Output**: conductor-review/tests/test_conductor_review.py
**Validation**: python -m pytest --import-mode=importlib -q conductor-review/tests
<!-- opsx:phase-summary:2:end -->


- [x] 2.1 Add `conductor-review/tests/test_conductor_review.py`. It loads both step
      scripts from the workflow YAML and runs them with `python3` against a stub HTTP
      server on `127.0.0.1`, with a written event file and short poll values. The
      existing CI glob `*/tests` collects it, so `ci.yml` does not change.
<!-- opsx:tdd:2.1:begin -->
  - **Input**: An event file, the step env, and a stub HTTP server that answers the POST and GET routes with scripted bodies
  - **Expected Output**: The step exit code, its GITHUB_OUTPUT lines and its printed message match design D2 and D4
  - **Validation**: python -m pytest --import-mode=importlib -q conductor-review/tests
  - **Note**: Copy the YAML step-extraction pattern of pi-review/tests/test_pi_review_fallback.py
  - **Note**: Use http.server in a thread; no new test dependency beyond pytest and pyyaml
  - **TDD Test Cases (write these first):**
    - TC1: resolve step, pull_request event with number 7 and a head SHA -> exit 0, outputs skip=false, pr_number=7, head_sha=<sha>
    - TC2: resolve step, workflow_run event with conclusion failure, or event push, or empty pull_requests -> exit 0, skip=true (parametrize the three)
    - TC3: resolve step, workflow_dispatch with pr-number 12 and GITHUB_SHA set -> pr_number=12, head_sha=GITHUB_SHA; pr-number abc -> exit non-zero
    - TC4: request step, POST 202 then GET running then GET done with verdict low -> exit 0; with verdict medium or high -> exit non-zero (parametrize verdicts none, low, medium, high)
    - TC5: request step, POST 200 with a record already done -> no poll needed, result mapped as TC4
    - TC6: request step, GET answers status failed with failure text -> exit non-zero, output contains 'conductor review failed' and the text
    - TC7: request step, conductor-url points at a closed 127.0.0.1 port -> exit non-zero, output contains 'conductor unreachable'
    - TC8: request step, POST answers 502 with a non-JSON body -> 'conductor unreachable'; POST answers 503 review_requests_off -> 'conductor refused the review' (parametrize)
    - TC9: request step, POST 409 stale_head or 409 pr_not_open -> exit 0 with a notice (parametrize)
    - TC10: request step, POST 404 unknown_repo -> exit non-zero, output names the repo and 'not a conductor-managed repo'
    - TC11: request step, GET always running with a 2 second deadline -> exit non-zero, output contains 'did not finish'
    - TC12: request step, the stub records the request -> Authorization is 'Bearer <token>', the body is exactly {repo, pr_number, head_sha}, and the token does not appear in the step output
<!-- opsx:tdd:2.1:end -->

## 3. README

<!-- opsx:phase-summary:3:begin -->
**Goal**: Callers can find and set up conductor-review
**Input**: design.md D3, D4, D9
**Output**: README.md Catalog row and conductor-review section
**Validation**: The section names no address, token or runner
<!-- opsx:phase-summary:3:end -->


- [x] 3.1 Add a Catalog row for `conductor-review` (reusable workflow, current) and a
      `conductor-review` section: what it does, the result table of design D4, and caller
      setup (the `CONDUCTOR_REVIEW_TOKEN` secret, a `CONDUCTOR_URL` variable, a
      self-hosted runner with `python3` that can reach the conductor, and a caller
      example on `workflow_run` with `workflow_dispatch` and the `--ref` command of
      design D3). Use placeholders only: no address, token or runner name.

## 4. Verification

<!-- opsx:phase-summary:4:begin -->
**Goal**: The whole repo suite passes and pi-pr-review.yml is unchanged
**Input**: Phases 1 to 3
**Output**: A green local run
**Validation**: Commands in task 4.1 exit 0; the pi-pr-review.yml diff is empty
<!-- opsx:phase-summary:4:end -->


- [x] 4.1 Run `python -m pytest --import-mode=importlib -q */tests` from the repo root
      and `actionlint .github/workflows/conductor-review.yml` (when actionlint is on the
      runner); both pass, and `git diff origin/main -- .github/workflows/pi-pr-review.yml`
      is empty.

<!-- opsx:metadata:begin -->
---

## Enhancement Metadata

**Enhanced**: 2026-12-07
**Methodology**: Spec-Driven Development + TDD
**Enhancements Applied**:
- TDD Workflow Header
- Repositories & Branches table
- Phase summaries (Goal/Input/Output/Validation)
- Task-level TDD criteria on 1 task(s)
- 12 test case(s) across complex tasks
- 0 task(s) flagged [MANUAL] (blocking pause)
- 0 task(s) flagged [MANUAL-DEFER] (non-blocking)
- 0 task(s) flagged [OPS]
- 0 task(s) routed to Cross-Repo Follow-ups

**Status**: Ready for implementation.
<!-- opsx:metadata:end -->
