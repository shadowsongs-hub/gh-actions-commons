## Why

HARN-3451 (conductor review service skips consolidation sub-task PRs, merged as
agentic-conductor PR #1711) makes `POST /api/v1/review` answer `409` with code
`consolidation_base_exempt` when the PR's base is `consolidation/*`. The shared
`conductor-review.yml` workflow treats every 409 code except `stale_head` and
`pr_not_open` as a refusal and fails the job. Sub-task PRs would turn red instead of quiet.

## What Changes

- `.github/workflows/conductor-review.yml`: on `409 consolidation_base_exempt`, print a
  `::notice::` that the PR targets a consolidation branch and is reviewed at the roll-up
  to main, then exit 0.
- Other unknown responses still fail through `refused()`. Roll-up PRs to `main` are
  unchanged: the conductor reviews them as today.
- Unit tests in `conductor-review/tests/test_conductor_review.py` cover the new code and
  an unknown 409 code.
- `README.md` result mapping table gets one row for the new code.

## Impact

- Repo: `shadowsongs-hub/gh-actions-commons` only.
- Files: `.github/workflows/conductor-review.yml`, `conductor-review/tests/test_conductor_review.py`,
  `README.md`.
- Callers use the workflow at `@main`, so they get the change on merge. No deploy.
