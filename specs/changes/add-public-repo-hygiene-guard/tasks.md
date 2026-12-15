# Tasks: add-public-repo-hygiene-guard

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
| `gh-actions-commons` | `~/Code/gh-actions-commons` | `feat/harn-4011-public-repo-hygiene` | Code changes — new public-repo-hygiene composite action, its tests, CI smoke steps and the README catalog row |
<!-- opsx:repos-table:end -->


## 1. Scanner script

<!-- opsx:phase-summary:1:begin -->
**Goal**: Build the stdlib-only scanner and its unit tests, which hold all detection and reporting logic.
**Input**: origin/main with no public-repo-hygiene directory.
**Output**: public-repo-hygiene/hygiene.py and tests/test_public_repo_hygiene.py; the tests pass.
**Validation**: python -m pytest --import-mode=importlib -q public-repo-hygiene/tests passes.
<!-- opsx:phase-summary:1:end -->


- [x] 1.1 Create `public-repo-hygiene/hygiene.py` (stdlib only, design D1): list tracked
      files with `git ls-files -z`, apply the ignore patterns (D4), skip binary and missing
      files (D5), and run the rules `private-ipv4`, `tailscale-ipv4`, `internal-hostname`,
      `internal-package-index` and `extra-pattern-<n>` on each line (D3).
<!-- opsx:tdd:1.1:begin -->
  - **Input**: A temp git repo with tracked files; call the scan function with the root, the extra patterns and the ignore patterns.
  - **Expected Output**: A sorted list of (path, line, rule) findings, with no matched text in any finding.
  - **Validation**: Unit tests in public-repo-hygiene/tests/test_public_repo_hygiene.py pass.
  - **Test Cases (behaviours to cover):**
    - TC1: scan of a tracked file with one address from each of 10.0.0.0/8, 172.16.0.0/12 and 192.168.0.0/16 on separate lines → one private-ipv4 finding per line with the right line number
    - TC2: scan of a file with an address in 100.64.0.0/10 → one tailscale-ipv4 finding; an address in 100.128.0.0 → no finding
    - TC3: scan of lines holding nas.local, db.internal and box.tail1234.ts.net → one internal-hostname finding each; host.docker.internal, svc.default.svc.cluster.local, localhost, foo.local.example.com and threading.local() → no finding
    - TC4: scan of `--extra-index-url https://pypi.corp.lan/simple` and `UV_INDEX_URL=http://pkgs.nas.local/` → internal-package-index findings; `--index-url https://pypi.org/simple`, `https://download.pytorch.org/whl/cu121` on an extra-index-url line and `https://example.com/simple` → no internal-package-index finding
    - TC5: scan of RFC 5737 addresses (192.0.2.1, 198.51.100.7, 203.0.113.9), 127.0.0.1, 0.0.0.0 and version-like 300.1.2.3 → no finding
    - TC6: scan with extra patterns [`acme-secret`, `(?i)homelab`] of lines `acme-secret` and `HomeLab` → findings extra-pattern-1 and extra-pattern-2; a line that matches no rule → no finding
    - TC7: a private address in a path matched by an ignore pattern — a name pattern (`*.lock`), a path pattern (`docs/*.md`), a directory pattern (`vendor/`), from the input and from the ignore file with a `#` comment line → no finding; the same file not ignored → a finding
    - TC8: a private address in an untracked file, in a tracked binary file (NUL byte in the first 8192 bytes) and in a tracked file deleted from disk → no finding and no error
<!-- opsx:tdd:1.1:end -->
- [x] 1.2 Add the CLI `main` to `hygiene.py`: arguments `--root`, `--extra-pattern`
      (repeatable), `--ignore-path` (repeatable) and `--ignore-file`; print each finding as
      `<path>:<line>: <rule>` plus the `::error` annotation, then a summary line; write
      `findings=<n>` to `$GITHUB_OUTPUT` when set; exit 0, 1 or 2 (D2, D6). Never print the
      matched text (R4).
<!-- opsx:tdd:1.2:begin -->
  - **Input**: hygiene.main([...]) with --root pointing at a temp git repo, GITHUB_OUTPUT set to a temp file.
  - **Expected Output**: Exit code 0, 1 or 2; stdout lines `<path>:<line>: <rule>` and `::error file=<path>,line=<line>,title=public-repo-hygiene::<rule>`; GITHUB_OUTPUT holds findings=<n>.
  - **Validation**: Unit tests with capsys and monkeypatch pass.
  - **Test Cases (behaviours to cover):**
    - TC1: main on a clean repo → exit 0, stdout summary says 0 findings, GITHUB_OUTPUT holds findings=0
    - TC2: main on a repo whose file a.txt line 2 holds a private address and an internal hostname → exit 1, stdout has `a.txt:2: private-ipv4`, `a.txt:2: internal-hostname` and the matching ::error lines, GITHUB_OUTPUT holds findings=2, and neither the address nor the hostname appears anywhere in stdout or stderr
    - TC3: main with --extra-pattern `(` (invalid regex) → exit 2 and an error naming extra-pattern 1; main with --root on a directory that is not a git work tree → exit 2
    - TC4: main with --ignore-file pointing at a missing file → no error; the scan runs with no file ignores
<!-- opsx:tdd:1.2:end -->
- [x] 1.3 Create `public-repo-hygiene/tests/test_public_repo_hygiene.py` with unit tests
      that build a temp git repo, as `sops-guard/tests/test_sops_guard.py` does (D7, R5).
      Cover the failing cases (each private block, a Tailscale address, internal hostnames,
      an internal index URL, an extra pattern), the passing cases (RFC 5737 addresses,
      loopback, `example.com`, public PyPI, the hostname allow-list, `threading.local()`),
      ignores from the input and from the file, and the exit codes.
<!-- opsx:tdd:1.3:begin -->
  - **Input**: python -m pytest --import-mode=importlib -q public-repo-hygiene/tests
  - **Expected Output**: All tests pass. The test cases of tasks 1.1 and 1.2 are implemented, using pytest.mark.parametrize for the variants of one rule rather than one function per case.
  - **Validation**: pytest exit code 0; no fixture file holding a private address is committed (git ls-files public-repo-hygiene/tests lists only the test module).
  - **Note**: This task implements the TCs listed under 1.1 and 1.2; it adds no behaviour of its own.
<!-- opsx:tdd:1.3:end -->

## 2. Composite action and docs

<!-- opsx:phase-summary:2:begin -->
**Goal**: Expose the scanner as a composite action with the inputs and output of design D2, and document it.
**Input**: Phase 1 scanner with a working CLI.
**Output**: public-repo-hygiene/action.yml, public-repo-hygiene/README.md, and a catalog row in the root README.md.
**Validation**: action.yml parses as YAML with the four inputs and the findings output; the README names every rule of design D3.
<!-- opsx:phase-summary:2:end -->


- [x] 2.1 Create `public-repo-hygiene/action.yml` with the inputs `working-directory`,
      `extra-patterns`, `ignore-paths` and `ignore-file` and the output `findings` (D2). The
      step passes inputs through `env`, splits the newline lists into repeated arguments as
      `sops-guard/action.yml` does, and runs `python3 "$GITHUB_ACTION_PATH/hygiene.py"`.
- [x] 2.2 Create `public-repo-hygiene/README.md`: purpose, the rule table (D3), inputs and
      output (D2), ignore format (D4), report format (D6), a usage example pinned to
      `shadowsongs-hub/gh-actions-commons/public-repo-hygiene@main`, and the false-positive
      notes R1 to R3. Use only RFC 5737 addresses and RFC 2606 names in examples.
- [x] 2.3 Add a `public-repo-hygiene` row to the catalog table in the root `README.md`.

## 3. CI smoke

<!-- opsx:phase-summary:3:begin -->
**Goal**: Run the action through its real action.yml on a good and a bad fixture repo in CI.
**Input**: Phases 1 and 2.
**Output**: New action-smoke steps in .github/workflows/ci.yml.
**Validation**: The CI workflow passes on the PR: the good repo step succeeds with findings 0, the bad repo step fails and the assert step passes; unit tests pass.
<!-- opsx:phase-summary:3:end -->


- [x] 3.1 In `.github/workflows/ci.yml` job `action-smoke`, add steps after the sops-guard
      steps (D7): build a good and a bad fixture git repo in `$RUNNER_TEMP`; run the action
      on the good repo (RFC 5737 address, `example.com` index URL, and a private address in a
      path skipped through `.public-hygiene-ignore`) and expect success with `findings` 0;
      run it with `continue-on-error: true` on the bad repo (a private LAN address, an
      internal URL, and a line matched by an `extra-patterns` regex) and assert the outcome
      is `failure` and `findings` is 3 or more.
<!-- opsx:tdd:3.1:begin -->
  - **Input**: Push the branch; the CI workflow runs job action-smoke.
  - **Expected Output**: The good-repo step succeeds with outputs.findings == 0; the bad-repo step outcome is failure with outputs.findings >= 3; the assert step passes.
  - **Validation**: gh run view on the PR's CI run shows action-smoke green.
<!-- opsx:tdd:3.1:end -->
- [x] 3.2 From the repo root run `python -m pytest --import-mode=importlib -q */tests` and
      confirm it passes.

<!-- opsx:metadata:begin -->
---

## Enhancement Metadata

**Enhanced**: 2026-12-15
**Methodology**: Spec-Driven Development + TDD
**Enhancements Applied**:
- TDD Workflow Header
- Repositories & Branches table
- Phase summaries (Goal/Input/Output/Validation)
- Task-level TDD criteria on 4 task(s)
- 12 test case(s) across complex tasks
- 0 task(s) flagged [MANUAL] (blocking pause)
- 0 task(s) flagged [MANUAL-DEFER] (non-blocking)
- 0 task(s) flagged [OPS]
- 0 task(s) routed to Cross-Repo Follow-ups

**Status**: Ready for implementation.
<!-- opsx:metadata:end -->
