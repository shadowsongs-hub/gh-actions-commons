## Context

The operator approved the shape of this workflow on 2026-12-07 (inbox gate
`b1be2b54`). That answer fixes the inputs, the secret, `permissions: {}`, one job, no
checkout, the request and poll calls, and the failure rules. This design settles only what
the answer leaves open.

The conductor contract, read at agentic-conductor `origin/main` @ `952493d88`:

- `POST /api/v1/review` with `Authorization: Bearer <token>` and
  `{repo, pr_number, head_sha}` (`head_sha` is 40 hex characters, extra keys refused).
  `202` with a new record, `200` with the existing record for that head
  (`src/conductor/server/pr_review.py`, `create_review`).
- `GET /api/v1/review/{id}`, same token. `404 review_not_found` for an unknown id.
- A record has `id`, `status` (`queued`, `running`, `done`, `failed`), `verdict`
  (`none`, `low`, `medium`, `high`, set when `done`), `findings`, `summary`, `failure`.
- Errors are `{"detail": {"code", "message"}}` (`src/conductor/server/hosts.py`, `error`).
  Codes: `401 unauthorized`, `503 review_requests_off`, `404 unknown_repo`,
  `404 pr_not_found`, `409 pr_not_open`, `409 stale_head`, `502 review_github_error`,
  `500 review_store_failed`, `422` request validation.
- The daemon writes the `conductor-review` commit status and the PR comment itself
  (`orchestration/pr_review.py`, `write_status`, `apply_result`). It marks `none` and `low`
  as `success` and `medium` and `high` as `failure`.

The repo is public. The pilot caller, agentic-conductor, is private, so a job token with
no permissions cannot read its pull requests.

## Goals / Non-Goals

**Goals:**
- A reusable workflow that asks the conductor for a review of the PR head and mirrors the
  record's result in its own job result.
- A clear failure, `conductor unreachable`, when the conductor is down.

**Non-Goals:**
- Changing `pi-pr-review.yml` or any caller repo (HARN-3004 does the pilot caller).
- Cost gates (CI green, docs-only skip). The caller decides when to call.
- Writing any GitHub status or comment. The daemon does that.

## Decisions

- **D1 Two inline Python steps, no checkout.** Step 1 `Resolve the pull request` reads
  `GITHUB_EVENT_PATH` and writes `pr_number` and `head_sha` to `GITHUB_OUTPUT`. Step 2
  `Request the conductor review` makes the calls with `urllib` (stdlib only) and polls.
  Both run with `shell: python3 {0}`. A checkout of this repo for a script file is a
  checkout the operator ruled out, so the code lives in the workflow file. Python over
  bash and `curl`: the runner already needs `python3` for `pi-pr-review.yml`
  (README Prerequisites), and JSON handling in bash needs `jq`. [A1, copies the
  inline-script pattern of `pi-pr-review.yml`.]
- **D2 PR resolution per event, from the payload only.**
  - `pull_request`: `pull_request.number` and `pull_request.head.sha`.
  - `workflow_run`: skip with a note unless `workflow_run.event == "pull_request"` and
    `workflow_run.conclusion == "success"`, the same rule as `pi-pr-review.yml` lines
    328-336 @ `3d18ca1`. Then `workflow_run.pull_requests[0].number` and
    `workflow_run.head_sha`. An empty `pull_requests` list (a fork PR) skips with a note.
  - `workflow_dispatch`: see D3.
  - Any other event fails with `unsupported event <name>`.
  - A skip ends the job green and makes no conductor call: step 1 sets `skip=true` and
    step 2 has `if: steps.resolve.outputs.skip != 'true'`.
  [A1, copies the `pi-pr-review.yml` gate rules; no API call because the job has no
  token permissions.]
- **D3 [planner-decided, H3] `workflow_dispatch` takes the head SHA from `GITHUB_SHA`.**
  The `pr-number` input names the PR. The head SHA is the commit the dispatch ran on, so
  the caller dispatches on the PR branch (`gh workflow run <caller> --ref <pr-branch>
  -f pr-number=<n>`). If the SHA is not the PR head, the conductor answers
  `409 stale_head` and D5 applies, with a note that names `--ref`. A `pr-number` that is
  not a positive integer fails the job.
  Rejected: (a) read the PR head with the job token. `permissions: {}` gives no
  `pull-requests: read`, and the pilot repo is private, so the read fails. (b) Add a
  `head-sha` input. It widens the input list the operator fixed, and a human would type
  a SHA. (c) Parse the current head out of the `stale_head` message. The message is
  prose, not a contract.
- **D4 Result mapping.** Step 2 ends as follows:

  | Conductor answer | Job result and message |
  |---|---|
  | record `done`, verdict `none` or `low` | pass: `conductor review: <verdict>, <n> findings` |
  | record `done`, verdict `medium` or `high` | fail: `conductor review: <verdict>, <n> findings` |
  | record `failed` | fail: `conductor review failed: <failure>` |
  | `409 stale_head` | pass with a notice: the newer head gets its own review |
  | `404 unknown_repo` | fail: `<repo> is not a conductor-managed repo` and the message |
  | connect failure, see D6 | fail: `conductor unreachable: <reason>` |
  | poll deadline passed, see D7 | fail: `conductor review did not finish in 45 minutes (status <s>)` |
  | any other error | fail: `conductor refused the review: <status> <code>: <message>` |

  The rows for `done`, `failed`, `stale_head`, `unknown_repo` and unreachable are the
  operator's rules. The pass on `none` and `low` matches the daemon's own status mapping
  (`apply_result`, `success` for `none` and `low`). [A1, per the inbox answer and the
  daemon's mapping.]
- **D5 [planner-decided, H3] `409 pr_not_open` passes with a notice, like `stale_head`.**
  A closed PR has no head to gate. Rejected: fail. A red check on a closed PR blocks
  nothing and reads as a review failure.
- **D6 Unreachable means no conductor answered.** Step 2 reports
  `conductor unreachable` when the request raises `URLError` (refused, DNS failure,
  timeout) or gets a `502`, `503` or `504` whose body has no `detail.code`. A proxy in
  front of a stopped daemon answers that way. A `503 review_requests_off` has a code, so
  it is a refusal (D4 last row). During the poll, up to 3 transport failures in a row are
  retried before the job fails as unreachable. Each call has a 10 second timeout.
  [A4, harness values; the 502/503/504 rule follows from the `error` body shape.]
- **D7 Poll every 15 seconds for up to 45 minutes. Job `timeout-minutes: 50`.** The pi
  review this replaces defaults to 20 minutes per job (`pi-pr-review.yml` input
  `timeout-minutes`), and a conductor review can also wait in its queue. A bounded job
  stops a self-hosted runner slot being held for GitHub's 360 minute default. The step
  reads `CONDUCTOR_POLL_SECONDS` and `CONDUCTOR_POLL_DEADLINE_SECONDS` from job `env`
  so the tests can shorten them; they are not inputs. [A4, harness values.]
- **D8 Concurrency group `conductor-review-reusable-<repo>-<pr>`, `cancel-in-progress:
  true`.** The PR key falls back as
  `github.event.pull_request.number || github.event.workflow_run.head_branch ||
  inputs.pr-number`. A distinct name avoids the caller and callee deadlock that
  `pi-pr-review.yml` documents (lines 242-247). A cancelled poll does not cancel the
  conductor review. [A1, copies `pi-pr-review.yml` lines 248-250.]
- **D9 Secrets and public repo.** The token goes to step 2 as env
  `CONDUCTOR_REVIEW_TOKEN` and is never printed. The step prints the PR, the short head
  SHA and the review id, never the URL or the token. The README uses placeholders
  (`vars.CONDUCTOR_URL`, a runner that can reach the conductor) and names no address or
  runner. [A2, per the operator's "Repo is PUBLIC" rule.]

## Reuse

- `pi-pr-review.yml` gate job overlaps PR resolution. Left as is: the operator said do not
  change it, and its gate needs a read token this job does not have. D2 copies its rules,
  not its code.
- `pi-pr-review.yml` concurrency block. Pattern copied (D8).
- `pi-review/tests/test_pi_review_fallback.py` extracts real steps out of the workflow
  YAML and runs them. The new test copies that pattern. [A2, per agent-practices DR3]
- Searched `conductor`, `review`, `urllib`, `workflow_call` with `git grep` at
  `origin/main` @ `3d18ca1`: no other overlap.

## Risks / Trade-offs

- **R1** A `workflow_dispatch` on the wrong ref reviews nothing -> D3: the stale-head
  notice names `--ref <pr-branch>`, and the README caller section shows the command.
- **R2** The live "conductor stopped" check needs a caller, and this repo has none ->
  the unit tests run the real step against a closed local port and assert the
  `conductor unreachable` message. The live check runs on the HARN-3004 pilot caller once
  it calls `@main` (see hand-off).
- **R3** Fork PRs give an empty `workflow_run.pull_requests` -> skip with a note (D2).
  The pilot repos take no fork PRs.
- **R4** `shell: python3 {0}` needs `python3` on the runner -> README states it, as it
  does for `pi-pr-review.yml`.
