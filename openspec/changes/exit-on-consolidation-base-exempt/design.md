## Context

`conductor-review.yml` (gh-actions-commons `origin/main` @ `fb67dcd`) posts
`/api/v1/review` and maps the answer. Lines 258-273: on `409` it exits 0 with a notice for
detail code `stale_head` or `pr_not_open`, and calls `refused(code, parsed)` for any other
code. `refused()` (lines 218-222) fails the job.

HARN-3451 (conductor review service skips consolidation sub-task PRs) is done and merged
(agentic-conductor `origin/main` @ `188abebfe`, PR #1711). In
`src/conductor/orchestration/pr_review.py` lines 111-121, `ConsolidationBaseExempt` raises
`ReviewRefused(409, "consolidation_base_exempt", "<pr_url> targets <base_ref>; a
consolidation sub-task PR is not reviewed, the roll-up PR to main is")`.
`src/conductor/server/pr_review.py` lines 5-6 document the same `409` and code. The
response body carries the code at `detail.code`, the same place as `stale_head`.

## Goals / Non-Goals

**Goals:**
- `409` with `detail.code == "consolidation_base_exempt"` -> `::notice::` and exit 0.
- Any other unknown response still fails the job.

**Non-Goals:**
- No change to how the workflow decides which events to review. The conductor decides the
  exemption from the PR base; the workflow only reads the answer.
- No change to roll-up PRs to `main`.

## Decisions

**D1 Status and code come from the merged backend.** `409` with
`consolidation_base_exempt`, per agentic-conductor `origin/main` @ `188abebfe`
`src/conductor/orchestration/pr_review.py:111-121`. Not invented.

**D2 Add a third branch beside `stale_head` and `pr_not_open`.** Copies the existing
pattern at `conductor-review.yml:258-272`: `if conflict == "consolidation_base_exempt":
notice(...); sys.exit(0)`, placed before the final `refused(code, parsed)`.

**D3 Notice wording (A5, conventional text).** Follows the existing notices' form:
`conductor skipped this head (consolidation_base_exempt): the pull request targets a
consolidation branch, so it is reviewed once at the roll-up PR to main`. The workflow
does not have the base ref, so the message does not name it.

**D4 Tests extend existing parametrized tests.** Per the repo's few-tests rule: add
`"consolidation_base_exempt"` to `test_tc9_conflict_passes_with_notice`'s parametrize, and
add one `test_tc8_gateway_failure_vs_refusal` case, `409` with an unknown code
(`some_new_code`), expecting a non-zero exit and `conductor refused the review`. No new
test function.

**D5 README row.** Add `| 409 consolidation_base_exempt | ✅ pass with a notice: ... |`
to the result mapping table under `## conductor-review`, after the `409 pr_not_open` row.

## Reuse

- `notice()` and `detail_of()` in the workflow's script: reused as is.
- The `stale_head` / `pr_not_open` branch: extended with one more code (A2, per
  agent-practices DR3, a local pattern in one repo).
- `test_tc9_conflict_passes_with_notice` and `test_tc8_gateway_failure_vs_refusal`:
  extended with parametrize cases.

## Risks / Trade-offs

- **R1** The backend may rename the code later -> the job then fails loudly through
  `refused()` with the new code in the message, which is the safe direction.
