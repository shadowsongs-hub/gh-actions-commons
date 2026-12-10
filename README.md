# gh-actions-commons

Shared, generic CI building blocks for GitHub Actions: reusable workflows and composite actions.

## Catalog

| Unit | Kind | Status | Purpose |
|------|------|--------|---------|
| [`pi-pr-review`](.github/workflows/pi-pr-review.yml) | Reusable workflow | ✅ **Current** | AI PR review via [pi.dev](https://pi.dev). Two-job, hardened. |
| [`conductor-review`](.github/workflows/conductor-review.yml) | Reusable workflow | ✅ **Current** | Asks the conductor for a PR review. Request-only: no model, no write token, no checkout. |
| [`release-please-lint`](release-please-lint/) | Composite action | ✅ **Current** | Fails when a release-please setup would skip a release or never trigger a deploy. |
| [`junit-go-dark-guard`](junit-go-dark-guard/) | Composite action | ✅ **Current** | Fails when a test suite ran nothing or skipped everything, which a test step reports as green. |
| [`registry-tag-exists`](registry-tag-exists/) | Composite action | ✅ **Current** | Checks whether an image tag is already in a v2 registry, to publish each version once. |
| [`sops-guard`](sops-guard/) | Composite action | ✅ **Current** | Fails on a committed plain `.env`, a partly encrypted SOPS file, or recipients that drifted from `.sops.yaml`. |
| [`python-db-hygiene-guard`](python-db-hygiene-guard/) | Composite action | ✅ **Current** | Fails when a FastAPI async GET handler makes a sync DB call, `aliased(...)` runs per call, or a Pydantic model is validated twice (DB001-DB003). |
| [`opencode-review`](opencode-review/) | Composite action | ⚠️ **Deprecated** | Former AI PR reviewer. Kept as a historical record — see [why](#opencode-review-deprecated). |

---

## `pi-pr-review` (current)

The automated PR reviewer. Posts a single clearly-marked comment with findings and token
stats, and names the model that actually answered.

**It is a reusable workflow, not a composite action.** The reviewer is fundamentally two
jobs and that split is a security boundary: `review` runs the agent with a **read-only**
token, `post` publishes the comment and runs **no agent**. A composite action can only
contribute steps to a single job, which would force every consumer to hand-maintain that
boundary — and one repo forgetting `permissions:` would hand a write-scoped token to a
bash-capable agent reading attacker-influenceable diff content. Centralizing both jobs
here makes the boundary un-droppable.

### Prerequisites

This is **not** a hosted GitHub App and **cannot run on GitHub-hosted runners**. There is
no org-level install; "installing the bot" means adding the caller workflow below.

- A **self-hosted runner**, online, labelled `self-hosted, Linux, X64`.
- On that runner: **`pi` ≥ 0.80.10** (needs `--exclude-tools` and `--no-approve`),
  **node ≥ 22** (pi 0.80.x crashes on node 20 via undici `cachestorage.js`), plus `git`,
  `jq`, `python3`.
- `pi` authenticated and configured with a model provider, for the **user the runner
  service runs as** — not just your login shell.

Where pi, node and the provider config are installed once on a runner host and shared by
every runner on it, individual repos need no per-repo pi install. Confirm a runner is
available — check repo level, then org:

```bash
gh api /repos/<owner>/<repo>/actions/runners \
  --jq '.total_count, (.runners[] | {name,status,labels:[.labels[].name]})'
```

### Setup

> **Setting this up with an agent?** Point it at
> [`pi-review/AGENT-SETUP.md`](pi-review/AGENT-SETUP.md) — a self-contained, agent-directed
> instruction covering preconditions, wiring, verification and failure triage:
>
> ```
> Read https://github.com/shadowsongs-hub/gh-actions-commons/blob/main/pi-review/AGENT-SETUP.md
> and set up the pi.dev PR reviewer on this repository.
> ```
>
> **`pi-models` is required.** Set it to models your runner's `pi` can actually resolve;
> there is deliberately no default (see [Inputs](#inputs)).

Add **one file** to the consuming repo:

```yaml
# .github/workflows/pi-pr-review.yml
name: pi PR Review

on:
  pull_request:
    types: [opened, synchronize, reopened, ready_for_review]

jobs:
  pi-review:
    uses: shadowsongs-hub/gh-actions-commons/.github/workflows/pi-pr-review.yml@main
    permissions:
      contents: read
      pull-requests: write
      issues: write
    with:
      # Required. Ordered fallback chain; every name must resolve on your runner.
      pi-models: <your-primary-model>,<your-fallback-model>
```

The `permissions:` block on the calling job sets the **ceiling** for the reusable
workflow. It is required when your repo's default `GITHUB_TOKEN` permissions are
read-only, otherwise the `post` job cannot comment. It does **not** weaken the boundary:
the `review` job declares its own read-only `permissions` internally, which further
narrows this ceiling.

That's it — no secrets to wire (the workflow uses only `github.token`), and no files to
copy. The prompt and extractor come from this repo, pinned to the commit of the workflow
version you referenced.

Then, optionally:

- **Repo-specific review rules** — create `.github/opencode-pr-review-prompt.md` in your
  repo with only *additional* rules. It is appended under a "Repository-specific rules"
  heading, and skipped silently when absent. (The filename is inherited from the OpenCode
  reviewer so migrating repos keep their rules without a rename.)
- **Disable an existing OpenCode reviewer** — do not run both. Prefer switching its
  trigger to `on: workflow_dispatch:` over deleting the file, so a revert is cheap.

> **Pushing to `.github/workflows/` needs the `workflow` OAuth scope.** If a `gh`-token
> push is rejected with *"refusing to allow an OAuth App to create or update workflow …"*,
> push over **SSH** (`git@github.com:...`), which is not subject to that restriction.

> **Which workflow file GitHub uses:** for `pull_request` on a same-repo PR, GitHub reads
> the workflow from the **PR's head branch**. So commit the caller onto a PR's head branch
> to have pi review that PR immediately (it will review its own install); merge to the
> default branch to install for future PRs only.

> **Do not add a `concurrency:` block to the caller.** This workflow already cancels
> superseded runs internally. If a caller declares a concurrency group that the called
> workflow also uses, GitHub **deadlocks** — the caller holds the group while the called
> run waits for it, and neither starts. The internal group is namespaced
> (`pi-review-reusable-<repo>-<pr>`) specifically so it cannot collide with the
> `pi-review-<pr>` group the old standalone workflow used, but a caller that invents its
> own group is still the consumer's risk to manage.

### Inputs

`pi-models` is required; everything else has a working default.

| Input | Default | Description |
|-------|---------|-------------|
| `pi-models` | **required** | Ordered fallback chain, tried left to right. Put the model you actually want first. Every name must resolve on your runner. |
| `runs-on` | `self-hosted` | Runner label. Must satisfy the prerequisites above. |
| `timeout-minutes` | `20` | Timeout for the review job. |
| `pi-attempt-timeout-minutes` | `0` | Time limit for one pi model attempt, so a hung model falls through to the next. `0` = `(timeout-minutes - 3) / number of models`, at least 2 minutes. |
| `repo-prompt-file` | `.github/opencode-pr-review-prompt.md` | Path in **your** repo with additive repo-specific rules. Skipped silently if absent. |
| `base-prompt-file` | `""` | Path in **your** repo that *replaces* the shared base prompt wholesale. Prefer `repo-prompt-file`; a declared-but-missing file fails the job loudly. |
| `commons-ref` | `main` | Fallback ref for fetching the shared prompt/extractor. Normally unused — see below. |
| `required-workflows` | `""` | **Cost gate 1** (workflow_run callers only). Comma- or newline-separated CI workflow **names** (a name may contain spaces, so a space does not separate) that must all be green on the reviewed commit. Empty = the workflow that fired the event — correct for a repo with **one** CI workflow. Multi-CI-workflow repos must list them all. See [Cost gates](#cost-gates-opt-in). |
| `skip-paths` | `""` | **Cost gate 2.** Newline/comma-separated globs (`*`, `?`, `**`). When **every** changed file matches, the review is skipped with no model call. Empty = never skip. |
| `skip-comment` | `true` | When a PR is skipped by `skip-paths`, post one upserted note comment so the skip is visible. `false` = skip silently. |
| `pr-number` | `""` | **Rebuttal re-review** (workflow_dispatch callers only). The PR to re-review. Forward your caller's own dispatch input. See [Rebuttal re-review](#rebuttal-re-review-opt-in). |
| `max-rebuttal-reviews` | `1` | How many dispatched re-reviews one head commit may get after its first review. A new commit resets the count. |
| `claude-fallback-model` | `""` | **Claude fallback.** Model for `claude -p` when every `pi-models` entry failed. Empty = off. See [Claude fallback](#claude-fallback-opt-in). |
| `claude-fallback-effort` | `high` | Claude fallback effort level. |
| `claude-code-version` | `2.1.286` | Exact `@anthropic-ai/claude-code` version the fallback installs. Must know `claude-fallback-model`. |
| `claude-first` | `false` | **Claude first.** With `claude-fallback-model` set, Claude reviews first and `pi-models` runs only if Claude gives no usable review. See [Claude first](#claude-first-opt-in). |

Secret: `CLAUDE_CODE_OAUTH_TOKEN` (optional). Needed only with `claude-fallback-model`.

**Model chain semantics.** Prefer entries from *different providers* over retries of one
model: the failure being absorbed is a provider-side quota or outage that can take
minutes-to-hours to clear, which a same-model retry cannot rescue. Crossing API modes is
fine and useful — that is exactly why failover lives in this workflow rather than in an
upstream gateway, which cannot bridge modes mid-failover. The published comment names
**the model that answered**, not the configured first entry.

`pi-models` is **required and has no default**, on purpose. A default would silently apply
one deployment's model names to every consumer, and the failure that produces surfaces as
an opaque quota/auth error rather than as the configuration mistake it is.

**Asset pinning.** The workflow fetches its prompt and extractor from this repo at
`job.workflow_sha` — the exact commit of the workflow file you pinned — so they can't
drift from the logic consuming them. A caller on `@v1` gets `v1`'s prompt. That context
value is attempted rather than trusted (it is unavailable on GitHub Enterprise Server and
on older runners), so the pinned checkout is allowed to fail and `commons-ref` is used
instead; if neither yields the assets, the job fails loudly rather than reviewing with an
empty prompt.

### Cost gates (opt-in)

Each PR review spends a model call (some chains route to metered paid APIs), so two gates
let a repo review **less** without losing coverage. Both are **off by default** — a caller
that changes nothing keeps reviewing every push.

**Gate 1 — review only after CI is green.** The default `pull_request` caller reviews on
every push, including pushes that fail CI, so a flaky integration run gets re-reviewed on
every retry. Instead, trigger the caller on your CI workflow **completing**:

```yaml
# .github/workflows/pi-pr-review.yml
name: pi PR Review

on:
  workflow_run:
    workflows: ["CI"]          # <-- your repo's CI workflow name(s). THIS is the per-repo knob.
    types: [completed]

jobs:
  pi-review:
    uses: shadowsongs-hub/gh-actions-commons/.github/workflows/pi-pr-review.yml@main
    permissions:
      contents: read
      pull-requests: write
      issues: write
      actions: read            # <-- gate reads other workflows' run status
    with:
      pi-models: <your-primary-model>,<your-fallback-model>
      required-workflows: "CI" # optional; defaults to the workflow that fired. Required if you have >1 CI workflow.
      skip-paths: |            # optional; Gate 2, see below
        **/*.md
        docs/**
```

No model call is spent until the required CI workflow(s) concluded `success` on the
commit. A failing run concludes `failure`, so retries never trigger a review; the review
fires once, after the last required workflow turns green.

**Different repos have different CI — how is that handled?** The trigger lives in *your*
caller, not in this shared workflow, so the CI workflow name(s) are named once, per repo,
in `on.workflow_run.workflows` (and, for more than one, in `required-workflows`). This
shared workflow stays CI-agnostic: it is handed the completed run and verifies the named
workflow(s) are all green on that commit. `workflow_run` re-fires as each named workflow
finishes. Only the firing of the last required run to finish reviews; the others skip with
`not-last-required-run`, so a commit gets one review even when a queued gate runs after every
workflow is green. A run that a newer run of the same PR cancels posts no comment.

Notes specific to `workflow_run`:

- The caller must live on the **default branch** to fire, and `workflow_run` always runs
  the workflow from the default branch — so a fix to the reviewer on `main` reaches open
  PRs immediately (unlike the `pull_request` trigger, which runs the PR head's copy).
- Grant the caller `actions: read` (the gate reads other workflows' run status) on top of
  the usual `pull-requests: write` / `issues: write`.
- Do **not** also keep a `pull_request`-triggered copy — that reviews twice.

**Gate 2 — skip trivial docs/ops PRs.** Set `skip-paths` (works under either trigger). When
**every** file changed in the PR matches one of the globs, the review is skipped with no
model call; a PR touching any non-matching file is always reviewed. By default one short
note comment is posted so the skip is visible (`skip-comment: false` to silence it).

### Rebuttal re-review (opt-in)

When the reviewer raises a finding the author can show is wrong, the author posts a
rebuttal comment with evidence and asks for a fresh review of the **same** commit. No new
commit and no trigger comment are needed. The reviewer reads the rebuttal through the prior
review thread and either withdraws the finding or keeps it.

Add a `workflow_dispatch` trigger to the caller and forward the PR number:

```yaml
on:
  workflow_run:
    workflows: ["CI"]
    types: [completed]
  workflow_dispatch:
    inputs:
      pr-number:
        description: PR to re-review after a rebuttal comment
        required: true
        type: string

jobs:
  pi-review:
    uses: shadowsongs-hub/gh-actions-commons/.github/workflows/pi-pr-review.yml@main
    # ... permissions as above ...
    with:
      pi-models: <your-chain>
      pr-number: ${{ inputs.pr-number }}
```

Request it with `gh workflow run pi-pr-review.yml -f pr-number=<n>`.

The gate reviews the PR's current head only when all of these hold. Otherwise it spends no
model call and posts nothing:

- CI is green on the head. With `required-workflows` empty, every `pull_request` workflow
  on the head must pass (`success`, `skipped` or `neutral`) and at least one must succeed.
  The caller's own runs are ignored. A repo with no `pull_request` workflow besides the
  reviewer has no CI to wait for, so the re-review runs.
- The PR is open, not a draft, and not from a fork.
- If the head already has a review, a comment from an `OWNER` / `MEMBER` /
  `COLLABORATOR` is newer than that review (`no-new-rebuttal` otherwise).
- The head has had fewer than `max-rebuttal-reviews` re-reviews
  (`rebuttal-cap-reached` otherwise).

The `workflow_dispatch` trigger, like `workflow_run`, must be on the default branch.

### Claude fallback (opt-in)

When **every** model in `pi-models` fails, a separate `claude-fallback` job reviews the PR
with `claude -p` on a Claude subscription. It reads the exact `prompt.md` and `pr.diff` pi
was given, so both reviewers share one prompt. A usable Claude review replaces pi's failure
body in the normal comment (same `<!-- pi-pr-review -->` marker), names the Claude model, and
leaves the check green. If Claude also fails, pi's failure comment is posted as before.

pi reports a quota outage and an unregistered model the same way, so the fallback fires on
"every pi model failed", not on quota only.

```yaml
jobs:
  pi-review:
    uses: shadowsongs-hub/gh-actions-commons/.github/workflows/pi-pr-review.yml@main
    # ... permissions as above ...
    with:
      pi-models: <your-chain>
      claude-fallback-model: claude-sonnet-5-5
    secrets:
      CLAUDE_CODE_OAUTH_TOKEN: ${{ secrets.CLAUDE_CODE_OAUTH_TOKEN }}
```

Create the secret with `claude setup-token`, then `gh secret set CLAUDE_CODE_OAUTH_TOKEN`.

The Claude agent has the same tool access as pi: Read, Grep, Glob and Bash. Edits, web
and subagents are denied. Bash runs with `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB=1`: each command
runs in a bubblewrap sandbox with its own PID namespace, and the CLI strips its credentials
from the command's environment, so the subscription token is not reachable from Bash. The
runner needs `bubblewrap` and `socat` (`apt-get install -y bubblewrap socat`); the step fails
without them. The runner user must also be able to write `~/.config`: the sandbox mounts
protected paths there (`git`, `pip`, `gh`, `glab-cli`) read-only and creates a missing mount
point itself. When it cannot, every Bash call fails, so the step fails first. As with pi, Bash can still read files the runner user can read and can reach
the network. The agent runs with
`--safe-mode` (no PR-controlled hooks, skills, CLAUDE.md or MCP), and installs the CLI
outside the checkout so a PR `.npmrc` cannot redirect npm. Its output is checked for the
token before it is published. The step unsets `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`
and `ANTHROPIC_BASE_URL`, so a runner-level key or gateway cannot replace the
subscription token.

A pi attempt that hangs is stopped at `pi-attempt-timeout-minutes` and the next model runs.
The review job also writes its `NONE` line before the first attempt, so a job killed by
`timeout-minutes` still hands over to Claude.

### Claude first (opt-in)

Set `claude-first: true` (with `claude-fallback-model`) to flip the order: Claude reviews
first, and the `pi-models` chain is the fallback.

```yaml
    with:
      pi-models: <your-chain>            # now the fallback
      claude-fallback-model: claude-sonnet-5-5
      claude-first: true
    secrets:
      CLAUDE_CODE_OAUTH_TOKEN: ${{ secrets.CLAUDE_CODE_OAUTH_TOKEN }}
```

The `review` job still builds the prompt and diff, but skips pi. The `claude-fallback` job
reviews. If Claude gives no usable review (quota, error, timeout), the `pi-after-claude`
job runs the same pi chain on the same prompt and diff. The comment names whichever model
answered. Every Claude review runs on the subscription, so it shares quota with
interactive Claude Code use.

### Reading the result — the part automation gets wrong

| | |
|-|-|
| Comment marker | `<!-- pi-pr-review -->`, posted by `github-actions[bot]` as an **issue** comment |
| Read it with | `gh api repos/<o>/<r>/issues/<n>/comments` |
| **Not** with | `gh api repos/<o>/<r>/pulls/<n>/reviews` or `gh pr view --json comments` — both return **empty** for a bot poster, and `gh` returns empty rather than erroring, so this fails toward false confidence |
| Comment shape | `## Findings` · `## Open Questions` · `## Notes` · `### Token Usage` |
| Reviewed commit | Stated in the body; compare to `head.sha` to tell a fresh round from a stale re-read |

```bash
# Latest pi review comment on PR <n>
gh api repos/<owner>/<repo>/issues/<n>/comments \
  --jq '[.[] | select(.body|contains("<!-- pi-pr-review -->"))] | last | .body'
```

**A green `review` check means the job ran — never "no findings".** The reviewer is
advisory and is not a required check. The two jobs are separate, so `review` can succeed
while `post` has not yet published; check completion is not "the review is in".

**Polling for a fresh review:** capture the max `github-actions[bot]` comment id **before**
pushing and poll for a newer id. Polling on check status is wrong — immediately after a
push GitHub has not yet created the new run, so a loop keyed on "no check is queued or
in progress" reads the *previous* commit's green checks and exits on iteration 1.
Identical `### Token Usage` counts across "two rounds" means you re-read one comment.

### Failure contract

When the review could not run — pi did not start, quota/auth failure, or a mid-stream
backend crash — the extractor emits `<!-- pi-pr-review-failed -->` with a
`## ⚠️ REVIEW DID NOT RUN` banner and a one-line cause, and the `post` job calls
`core.setFailed(...)` so the check turns **red**.

That red check is the **expected signal, not a wiring error**. A merge gate must treat a
comment containing `<!-- pi-pr-review-failed -->` as a failed review, never a clean pass.
The model chain reduces how often this fires; it does not remove the terminal case.

### Security posture

Preserve all of it:

- **`review` job** — read-only `permissions`; scrubs the persisted checkout credential
  from `.git/config` before invoking the agent; passes `GITHUB_TOKEN: ""` to the pi step.
  It never holds a write-scoped token.
- **`post` job** — write-scoped, runs **no agent**.
- **`--no-approve`** — stops pi trusting PR-controlled project-local `.pi` resources
  (extensions/skills) that would otherwise load before the tool denylist applies.
- **`--exclude-tools edit,write`** — removes pi's mutation tools.
- **Same-repo, non-draft guard** — keeps fork PRs off the private self-hosted runner. Do
  not remove this on public repos.

Never "fix" a permissions error in the `review` job by granting it write scope — the
write-scoped `post` job exists precisely to keep the agent tokenless.

> **⚠️ Known residual (High):** pi keeps its `bash` tool, so a successful prompt injection
> can still run commands on the self-hosted runner (read host secrets, reach any network
> the runner can reach) despite the read-only GitHub token. The complete fix is to sandbox the
> agent step in a container/VM with no host credentials or network — or to restrict tools
> to a read-only allowlist, sacrificing agentic investigation. **Adopting this workflow
> does not close it.** Track per-repo.

---

## `conductor-review` (current)

A thin, **request-only** PR reviewer. It asks the conductor for a review of the pull
request's head and mirrors the result in its own check. It runs **no model**, needs no
model login, and holds **no GitHub write token**: the conductor writes the
`conductor-review` commit status and the PR comment itself. It does not check out the
repository and never reads the PR's code — the only thing it sends is the repo name, the
PR number and the head SHA.

When the conductor cannot be reached at all, the job fails with
**`conductor unreachable`**. That red check is the expected signal that the conductor is
down, not a wiring mistake.

### Result mapping

| Conductor answer | Job result and message |
|---|---|
| record `done`, verdict `none` or `low` | ✅ pass: `conductor review: <verdict>, <n> findings` |
| record `done`, verdict `medium` or `high` | ❌ fail: `conductor review: <verdict>, <n> findings` |
| record `failed` | ❌ fail: `conductor review failed: <failure>` |
| `409 stale_head` | ✅ pass with a notice: a newer head gets its own review |
| `409 pr_not_open` | ✅ pass with a notice: a closed PR has no head to gate |
| `409 consolidation_base_exempt` | ✅ pass with a notice: a consolidation sub-task PR is reviewed at the roll-up PR to main |
| `404 unknown_repo` | ❌ fail: `<repo> is not a conductor-managed repo` |
| conductor unreachable (refused, DNS, timeout, `502`/`503`/`504` with no error code) | ❌ fail: `conductor unreachable: <reason>` |
| no result within 45 minutes | ❌ fail: `conductor review did not finish in 45 minutes (status <s>)` |
| any other error | ❌ fail: `conductor refused the review: <status> <code>: <message>` |

### Inputs

| Input | Default | Description |
|-------|---------|-------------|
| `conductor-url` | **required** | Base URL of the conductor, no trailing slash. Pass it from a repository variable, for example `${{ vars.CONDUCTOR_URL }}`. |
| `runs-on` | `self-hosted` | Runner label. The runner needs `python3` and a network path to the conductor. |
| `pr-number` | `""` | The PR to review, for `workflow_dispatch` callers only. `pull_request` and `workflow_run` events carry their own. |

Secret: `CONDUCTOR_REVIEW_TOKEN` (**required**) — the bearer token the conductor accepts
for `POST /api/v1/review`.

### Setup

1. **Create the secret** with the token the conductor issued for this repo:

   ```bash
   gh secret set CONDUCTOR_REVIEW_TOKEN
   ```

2. **Set the conductor's base URL** as a repository variable (this reads `vars.CONDUCTOR_URL`
   in the caller below):

   ```bash
   gh variable set CONDUCTOR_URL
   ```

3. **Use a self-hosted runner** labelled `self-hosted` (or pass your own label as
   `runs-on`) that has `python3` and can reach the conductor.

4. **Add the caller workflow.** Grant no permissions: this workflow needs none.

   ```yaml
   # .github/workflows/conductor-review.yml
   name: Conductor Review

   on:
     workflow_run:
       workflows: ["CI"]          # your CI workflow name(s)
       types: [completed]
     workflow_dispatch:
       inputs:
         pr-number:
           description: PR to review
           required: true
           type: string

   jobs:
     conductor-review:
       uses: shadowsongs-hub/gh-actions-commons/.github/workflows/conductor-review.yml@main
       permissions: {}
       with:
         conductor-url: ${{ vars.CONDUCTOR_URL }}
         pr-number: ${{ inputs.pr-number }}
       secrets:
         CONDUCTOR_REVIEW_TOKEN: ${{ secrets.CONDUCTOR_REVIEW_TOKEN }}
   ```

   A `workflow_run` caller fires when CI finishes; the workflow skips (green, no call)
   unless that run was triggered by a `pull_request` and concluded `success`. A
   `pull_request` trigger works too, but `workflow_run` avoids asking for a review of a
   commit that failed CI.

   Do **not** add a `concurrency:` block to the caller: this workflow declares its own
   group (`conductor-review-reusable-<repo>-<pr>`), and a shared group deadlocks the
   caller against the called run.

5. **Re-review on demand.** The `workflow_dispatch` trigger re-requests a review of the
   PR's current head. Dispatch on the **PR branch**, so the run's commit is the PR head:

   ```bash
   gh workflow run conductor-review.yml --ref <pr-branch> -f pr-number=<n>
   ```

   If the dispatch ref is not the PR head, the conductor answers `409 stale_head` and the
   job passes with a notice naming `--ref`.

---

## `opencode-review` (deprecated)

⚠️ **Do not wire into new repositories.** Superseded by `pi-pr-review` above. It remains
here as a **historical record**, with its files restored verbatim.

**Why it was retired.** On some gateway-routed model paths OpenCode posts **empty**
reviews: a mid-stream backend `response.failed` leaves the run emitting only a preamble
and token stats — no findings — while the workflow still reports success. A green check
therefore did not mean "no findings", it meant "the reviewer silently died". pi.dev
degrades loudly instead, via the failure contract above.

It also runs the agent and posts the comment **in one job**, so the model-influenced step
shares a job with a write-scoped token — the flaw pi.dev's two-job split exists to fix.

**Why the files are back.** The action was deleted outright in `ef27908`. Repos still
referencing `Shadowsong27/gh-actions-commons/opencode-review@main` did not become cleanly
disabled — they began **failing at action resolution** on every PR. Restoring the
directory makes the history legible and lets those references resolve again while each
repo migrates.

**Migrating off it:** add the pi caller workflow above, keep your existing
`.github/opencode-pr-review-prompt.md` (pi appends it automatically), then switch the old
`opencode-review.yml` to `on: workflow_dispatch:` rather than deleting it.

Usage details and inputs, for the record: [`opencode-review/README.md`](opencode-review/README.md).

---

## Contributing

- **Composite actions** live in their own top-level directory with an `action.yml` and a
  local `README.md`, and are consumed as `shadowsongs-hub/gh-actions-commons/<name>@<ref>`.
- **Reusable workflows** live in `.github/workflows/` with `on: workflow_call`, and are
  consumed as `shadowsongs-hub/gh-actions-commons/.github/workflows/<file>@<ref>`. Any
  supporting assets get a sibling top-level directory with its own `README.md` (see
  [`pi-review/`](pi-review/)).

Reach for a reusable workflow when the unit spans **multiple jobs** — especially when the
job split carries a security boundary, as with `pi-pr-review`. A composite action cannot
express that, and pushing it into consumers is how the boundary drifts.

Changes here affect every consumer pinned to the ref you push to. Prefer additive,
input-gated changes over edits that alter default behaviour for existing repos.

The pi reviewer's shell (model fallback, security posture, model attribution) and the
cost-gate decision logic are tested in [`pi-review/tests/`](pi-review/tests/) — the tests
extract the real steps out of `pi-pr-review.yml` and run them against a stub `pi` and
stubbed GitHub APIs, so they need no self-hosted runner. `CI` (`.github/workflows/ci.yml`)
runs them on every push and PR. Testing a *copy* of the shell would let it drift from the
shipped workflow, which is the failure mode the standalone-reviewer repos kept hitting.
