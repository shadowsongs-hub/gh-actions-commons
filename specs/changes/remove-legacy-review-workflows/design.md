## Context

gh-actions-commons ships three legacy PR reviewers that other repos call at `@main`:

- `.github/workflows/pi-pr-review.yml` (reusable workflow). At run time it checks out
  this repo and copies `pi-review/pi-review-prompt.md` and `pi-review/pi-extract-review.py`
  (`pi-pr-review.yml` lines 625-652 at `origin/main` @ `610ed82`).
- `.github/workflows/conductor-review.yml` (reusable workflow, request-only).
- `opencode-review/` (composite action, deprecated in `README.md`).

Native conductor review replaced all three (epic HARN-3591). Phase 3 (HARN-3594) filed
one caller-removal task per repo. This task deletes the shared files last.

Verified facts (2026-12-15):

- Every blocker of this item is closed with outcome `done`: HARN-3641 (chat-engine-py),
  HARN-3642 (ui), HARN-3643 (project-dot), HARN-3644 (conductor-sandbox), HARN-3680
  (agentic-beacon), HARN-3681 (agentic-librarian), HARN-3682 (watchlist-pulse-backend),
  HARN-3683 (asp-trader), HARN-3684 (hl-prod-registra), HARN-3685 (hl-stacks), HARN-3686
  (dot-orchestrator). Source: `list_blockers` on HARN-3645.
- The `.github/workflows/` listing on the default branch of agentic-beacon,
  agentic-librarian, asp-trader, watchlist-pulse-backend, hl-prod-registra, hl-stacks and
  dot-orchestrator holds no `pi-pr-review.yml`, `opencode-review.yml` or
  `conductor-review.yml` (GitHub contents API). A GitHub code search for
  `gh-actions-commons` over the three owners finds only `repo-guards.yml` files, which
  call `release-please-lint@main` (kept), and the siblings' own planning records.
- agentic-conductor `main` @ `3e8f7f1` still has `.github/workflows/conductor-review.yml`.
  Its roll-up branch `consolidation/HARN-3761-1` @ `03d1108` has only `ci.yml`,
  `release-please.yml` and `repo-guards.yml`, and its `repo-guards.yml` calls only
  `release-please-lint@main`. The lead note on this item (2026-12-15) accepts this: the
  roll-up lands on `main` after this change, and the window stays short.
- `main` of gh-actions-commons has no branch protection and no rulesets (GitHub API), so
  renaming a CI job breaks no required check.
- No test outside `pi-review/tests/` runs `node` (`git grep -w node` over `*/tests`).
  `sops-guard/tests` imports `yaml`, so `pyyaml` stays in the CI install step.

## Goals / Non-Goals

**Goals:**
- Delete the three shared reviewers and everything that exists only for them.
- After the change, `git grep` in gh-actions-commons for the removed names finds nothing
  outside `specs/`.
- CI stays green.

**Non-Goals:**
- Changing any other repo. Each caller removal was its own task.
- Changing `release-please-lint`, `junit-go-dark-guard`, `registry-tag-exists` or
  `sops-guard`.
- Deleting repo secrets or variables (`CONDUCTOR_REVIEW_TOKEN`, `CONDUCTOR_URL`) in other
  repos. The wave-flip tasks of the epic own that.

## Decisions

- **D1 The delete set** (A3, answered by `git grep` at `origin/main` @ `610ed82`). Delete:
  `.github/workflows/pi-pr-review.yml`, `.github/workflows/conductor-review.yml`,
  `opencode-review/` (3 files), `pi-review/` (5 files: only `pi-pr-review.yml` reads its
  prompt and extractor), `conductor-review/` (1 test file), and
  `openspec/changes/add-conductor-review-workflow/` and
  `openspec/changes/exit-on-consolidation-base-exempt/` (3 files each). Those two are the
  only contents of `openspec/`, and both describe `conductor-review.yml` only. The ticket
  names "reviewer assets and docs", and its done-when grep would match them.

- **D2 Edit, not delete, the shared files that mention the reviewers** (A3, same grep):
  - `README.md`: remove the catalog rows for `pi-pr-review`, `conductor-review` and
    `opencode-review`; remove the sections `## pi-pr-review (current)`,
    `## conductor-review (current)` and `## opencode-review (deprecated)`; in
    `## Contributing`, keep the rules for composite actions and reusable workflows, but
    drop the `pi-review/` example link, the "as with `pi-pr-review`" clause and the
    paragraph about the pi reviewer's tests. Replace that paragraph with one sentence:
    each unit's tests live in its own `tests/` directory and `CI` runs them on every push
    and PR.
  - `.github/workflows/ci.yml`: rewrite the header comment so it no longer names
    `pi-pr-review.yml`. It keeps the facts about the `*/tests` glob and `action-smoke`.
  - `.github/actionlint.yaml`: remove the `paths:` entry for `pi-pr-review.yml`. It is the
    file's only entry, so the file is deleted. actionlint uses its defaults without it.

- **D3 [planner-decided, H3] Rename the CI job `reviewer-tests` to `unit-tests` and drop
  its "Show node" step.** The job now runs only the unit tests of the kept actions, and
  the node step existed for the reviewer's github-script steps (its own name says so).
  No branch protection or ruleset requires the old job name (Context).
  Rejected: keep the name and the step. A wrong name and a dead step mislead the next
  reader, and the rename costs nothing here. Rejected: also drop `pyyaml` from the
  install step. `sops-guard/tests` still imports it.

- **D4 The done-when grep excludes `specs/`** (A1, per the cdc-propose rule that a change
  directory stays at `specs/changes/<id>/` permanently). This change's own planning record
  names the removed files. The check is:
  `git grep -n -i -E 'pi-pr-review|conductor-review|opencode-review|pi-review|opencode-pr-review' -- . ':!specs'`
  and it must print nothing.

- **D5 Merge gate: recheck the callers before merge** (A2, per the lead note on this item,
  2026-12-15). Before the pull request merges, the build reruns the cross-repo check of
  task 3.1. If any repo's default branch, or agentic-conductor's
  `consolidation/HARN-3761-1`, calls a removed file again, the build stops and does not
  merge.

## Reuse

Search: `git grep -n -i -E 'pi-pr-review|conductor-review|opencode|pi-review'` at
`origin/main` @ `610ed82`. This change adds no element. It removes the reviewers and the
files that serve only them (D1), and edits the three shared files that mention them (D2).
`ci.yml`'s `*/tests` glob already collects the remaining units, so it is kept as it is.

## Risks / Trade-offs

- **R1** agentic-conductor `main` still calls `conductor-review.yml@main` until roll-up
  HARN-3761 lands, so its PR checks fail in that window -> the lead accepted the window
  (note of 2026-12-15); the roll-up branch is clean; task 3.1 confirms it again just
  before merge.
- **R2** A repo outside the checked set still calls a removed file -> task 3.1 runs a
  GitHub code search over all three owners, not only the listed repos.
- **R3** Removing `.github/actionlint.yaml` changes nothing for CI: no workflow in this
  repo runs actionlint (`ci.yml` has no actionlint step) -> none needed.
