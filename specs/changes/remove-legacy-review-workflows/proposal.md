## Why

Epic HARN-3591 (native conductor review) moved every onboarded repo off the shared
legacy reviewers. Phase 3 (HARN-3594) removed each repo's caller. This change is the
last step: it deletes the shared reviewers from gh-actions-commons, so nobody can wire
them in again and nobody maintains them.

All eleven caller-removal tasks are done (HARN-3641..3644 and HARN-3680..3686).
agentic-conductor's caller is removed on `consolidation/HARN-3761-1` (HARN-3640, roll-up
HARN-3761), which lands on its `main` after this change.

## What Changes

- **BREAKING** Delete the reusable workflow `.github/workflows/pi-pr-review.yml`.
- **BREAKING** Delete the reusable workflow `.github/workflows/conductor-review.yml`.
- **BREAKING** Delete the composite action `opencode-review/` (already deprecated).
- Delete the reviewer assets and tests: `pi-review/` (prompt, extractor, setup guide,
  tests) and `conductor-review/` (tests).
- Delete the two legacy planning records under `openspec/changes/` that describe
  `conductor-review.yml`. After this, `openspec/` is empty and goes away.
- Edit `README.md`: drop the three catalog rows and the three reviewer sections, and
  rewrite the Contributing text that uses the pi reviewer as its example.
- Edit `.github/workflows/ci.yml`: rewrite the header comment, rename the job
  `reviewer-tests` to `unit-tests`, and drop the node step that only the reviewer's
  github-script steps needed.
- Edit `.github/actionlint.yaml`: drop the ignore that names `pi-pr-review.yml`.
- Keep `ci.yml` and every other unit (`release-please-lint`, `junit-go-dark-guard`,
  `registry-tag-exists`, `sops-guard`) unchanged.

## Impact

- Any repo that still calls `shadowsongs-hub/gh-actions-commons/.github/workflows/pi-pr-review.yml@main`,
  `.../conductor-review.yml@main` or `.../opencode-review@main` fails CI at once. On
  2026-12-15 no onboarded repo's default branch calls them, except agentic-conductor
  `main`, whose call is already removed on its roll-up branch (design R1).
- Only gh-actions-commons changes. No new contract.
