# Tasks: remove-legacy-review-workflows

## 1. Delete the legacy reviewers

- [x] 1.1 Delete `.github/workflows/pi-pr-review.yml`, `.github/workflows/conductor-review.yml`
      and the `opencode-review/` directory (design D1).
- [x] 1.2 Delete the reviewer assets and tests: the `pi-review/` directory and the
      `conductor-review/` directory (design D1).
- [x] 1.3 Delete `openspec/changes/add-conductor-review-workflow/` and
      `openspec/changes/exit-on-consolidation-base-exempt/`, which leaves no `openspec/`
      directory (design D1).

## 2. Fix the shared files that name the reviewers

- [x] 2.1 Edit `README.md` as design D2 says: drop the three catalog rows and the three
      reviewer sections, and rewrite `## Contributing` so it names no removed unit.
- [x] 2.2 Edit `.github/workflows/ci.yml`: rewrite the header comment (design D2), rename
      the job `reviewer-tests` to `unit-tests` and remove its "Show node" step (design D3).
      Keep `pyyaml` in the install step.
- [x] 2.3 Delete `.github/actionlint.yaml`; its only entry names `pi-pr-review.yml`
      (design D2, R3).
- [x] 2.4 From the repo root, run
      `git grep -n -i -E 'pi-pr-review|conductor-review|opencode-review|pi-review|opencode-pr-review' -- . ':!specs'`
      and confirm it prints nothing (design D4). Then run
      `python -m pytest --import-mode=importlib -q */tests` and confirm it passes.

## 3. Merge gate

- [ ] 3.1 Before merge, confirm no caller is left (design D5, R1, R2): run
      `gh search code "gh-actions-commons" --owner Shadowsong27 --owner shadowsongs-hub --owner advance-stock-picker --json repository,path`
      and check that no hit outside `specs/` or `openspec/` planning records names
      `pi-pr-review.yml`, `conductor-review.yml` or `opencode-review`; and list
      `.github/workflows` of Shadowsong27/agentic-conductor at `consolidation/HARN-3761-1`
      and confirm no `conductor-review.yml`. Write the result in the PR body. If any
      caller is found, stop and do not merge.
- [ ] 3.2 Confirm the PR's `CI` run is green (both `unit-tests` and `action-smoke`).
