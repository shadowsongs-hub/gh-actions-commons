# gh-actions-commons

Shared, generic CI building blocks for GitHub Actions: reusable workflows and composite actions.

## Catalog

| Unit | Kind | Status | Purpose |
|------|------|--------|---------|
| [`release-please-lint`](release-please-lint/) | Composite action | ✅ **Current** | Fails when a release-please setup would skip a release or never trigger a deploy. |
| [`junit-go-dark-guard`](junit-go-dark-guard/) | Composite action | ✅ **Current** | Fails when a test suite ran nothing or skipped everything, which a test step reports as green. |
| [`registry-tag-exists`](registry-tag-exists/) | Composite action | ✅ **Current** | Checks whether an image tag is already in a v2 registry, to publish each version once. |
| [`sops-guard`](sops-guard/) | Composite action | ✅ **Current** | Fails on a committed plain `.env`, a partly encrypted SOPS file, or recipients that drifted from `.sops.yaml`. |
| [`public-repo-hygiene`](public-repo-hygiene/) | Composite action | ✅ **Current** | Fails when a tracked file leaks a private IPv4 address, a Tailscale address, an internal hostname, a private package index URL, or a caller-supplied regex. |
| [`db-hygiene`](db-hygiene/) | Composite action | ✅ **Current** | Runs `shadowsongs-kit-py`'s `ss-db-hygiene` AST lint for PostgreSQL/SQLAlchemy/FastAPI anti-patterns (`DB001`–`DB005`). |

---

## Contributing

- **Composite actions** live in their own top-level directory with an `action.yml` and a
  local `README.md`, and are consumed as `shadowsongs-hub/gh-actions-commons/<name>@<ref>`.
- **Reusable workflows** live in `.github/workflows/` with `on: workflow_call`, and are
  consumed as `shadowsongs-hub/gh-actions-commons/.github/workflows/<file>@<ref>`.

Reach for a reusable workflow when the unit spans **multiple jobs** — especially when the
job split carries a security boundary. A composite action cannot express that, and pushing
it into consumers is how the boundary drifts.

Changes here affect every consumer pinned to the ref you push to. Prefer additive,
input-gated changes over edits that alter default behaviour for existing repos.

Each unit's tests live in its own `tests/` directory and `CI` (`.github/workflows/ci.yml`)
runs them on every push and PR.
