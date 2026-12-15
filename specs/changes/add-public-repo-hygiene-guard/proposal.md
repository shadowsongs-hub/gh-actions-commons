## Why

Public repos can leak private homelab details: a LAN or tailnet IP address, an internal
hostname, or the URL of a private PyPI index. Nothing in CI checks for this today. A
shared, read-only guard lets every public repo block such a leak before it merges
(feature HARN-4010, public-repo hygiene CI guard).

## What Changes

- New composite action `public-repo-hygiene/` in gh-actions-commons, beside
  `release-please-lint/`. It needs no secret and no network, and writes nothing.
- It scans every text file git tracks for:
  - RFC 1918 IPv4 addresses (`private-ipv4`);
  - Tailscale CGNAT IPv4 addresses, `100.64.0.0/10` (`tailscale-ipv4`);
  - hostnames under `.local`, `.internal` or `.ts.net` (`internal-hostname`);
  - package index URLs that are not public PyPI (`internal-package-index`);
  - extra regexes from the `extra-patterns` input (`extra-pattern-<n>`).
- RFC 5737 documentation addresses, loopback and RFC 2606 example domains pass.
- Paths can be skipped with the `ignore-paths` input or a `.public-hygiene-ignore` file.
- A failure prints the file path, line number and rule name, never the matched text.
- Unit tests and `action-smoke` steps in CI cover the failing and the passing cases.
- The root `README.md` catalog gets one row.

No existing unit changes. No consumer repo changes.

## Impact

- New files: `public-repo-hygiene/action.yml`, `public-repo-hygiene/hygiene.py`,
  `public-repo-hygiene/README.md`, `public-repo-hygiene/tests/test_public_repo_hygiene.py`.
- Edited files: `.github/workflows/ci.yml` (smoke steps), `README.md` (catalog row).
- Python 3 standard library only. No new CI dependency.
