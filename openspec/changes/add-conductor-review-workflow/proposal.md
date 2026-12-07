## Why

The conductor now reviews pull requests itself (`POST /api/v1/review`, agentic-conductor
HARN-3002). Each caller repo still runs the shared `pi-pr-review.yml`, which needs `pi`, a
model login and a write token on the runner. A thin Action that only asks the conductor for
a review removes the model login and the write token from CI. HARN-3004 (agentic-conductor
caller switch, the pilot) waits on this workflow.

## What Changes

- New reusable workflow `.github/workflows/conductor-review.yml` (`on: workflow_call`).
  - Inputs: `runs-on` (default `self-hosted`), `conductor-url` (required), `pr-number`
    (optional). Secret: `CONDUCTOR_REVIEW_TOKEN` (required).
  - One job with `permissions: {}`. No checkout, no model, no GitHub write.
  - Resolves the PR number and head SHA from `pull_request`, `workflow_run` or
    `workflow_dispatch`.
  - Requests a review with `POST <conductor-url>/api/v1/review`, then polls
    `GET /api/v1/review/{id}` until `done` or `failed`.
  - Fails on a `medium` or `high` verdict, on `failed`, and with `conductor unreachable`
    when the conductor cannot be reached. Passes with a note on `409 stale_head`. Fails
    with a clear message on `404 unknown_repo`.
  - Its own concurrency group, keyed on repo and PR.
- New unit tests `conductor-review/tests/test_conductor_review.py` that run the workflow's
  real steps against a stub conductor.
- `README.md`: a Catalog row and a caller setup section.
- `pi-pr-review.yml` is not changed.

## Impact

- Repo: `shadowsongs-hub/gh-actions-commons` only. The repo is public: the workflow and
  README name no address, token or runner.
- Contract consumed: agentic-conductor `src/conductor/server/pr_review.py` and
  `src/conductor/orchestration/pr_review.py` at `origin/main` @ `952493d88`.
- No caller changes. HARN-3004 (agentic-conductor caller) adopts it; HARN-3005 to
  HARN-3007 (the other callers) wait.
