# public-repo-hygiene

A read-only, zero-secret composite action that fails when a tracked text file in a public
repo leaks private or homelab details. It reads the files git tracks in the working tree,
needs no network and writes nothing.

## Rules

Each rule runs on every line of each tracked text file. A line gives at most one finding
per rule.

| Rule | Matches |
|------|---------|
| `private-ipv4` | An IPv4 address in `10.0.0.0/8`, `172.16.0.0/12` or `192.168.0.0/16`. |
| `tailscale-ipv4` | An IPv4 address in `100.64.0.0/10`. |
| `internal-hostname` | A hostname ending in `.local`, `.internal` or `.ts.net`. |
| `internal-package-index` | A package index URL whose host is not public. |
| `extra-pattern-<n>` | The n-th non-blank line of `extra-patterns` (1-based). |

Passing by default: RFC 5737 documentation addresses (`192.0.2.0/24`, `198.51.100.0/24`,
`203.0.113.0/24`), loopback (`127.0.0.0/8`) and `0.0.0.0`. A number that is not a valid
IPv4 address (such as `300.1.2.3`) is not matched.

- `internal-hostname` is case-insensitive and skips `host.docker.internal`,
  `gateway.docker.internal`, `host.containers.internal`, names ending in `.cluster.local`,
  and code such as `threading.local()`.
- `internal-package-index` checks a URL on a line naming an index key (`index-url`,
  `index_url`, `extra-index-url`, `EXTRA_INDEX_URL`, ... case-insensitive) or a URL with a
  `/simple` path segment. A host passes when it is `pypi.org`, `test.pypi.org`,
  `files.pythonhosted.org`, `download.pytorch.org`, `localhost`, a loopback address, or an
  RFC 2606 name (`example.com`, `example.net`, `example.org` and their subdomains, or a
  name under `.example`, `.test` or `.invalid`).
- `extra-patterns` uses Python `re` syntax and is case-sensitive (write `(?i)` for
  case-insensitive). An invalid regex is a configuration error (exit 2).

## Inputs and outputs

| Input | Default | Meaning |
|-------|---------|---------|
| `working-directory` | `.` | Repo root to scan. |
| `extra-patterns` | `""` | Newline-separated Python regexes. Blank lines are skipped. |
| `ignore-paths` | `""` | Newline-separated path patterns to skip. |
| `ignore-file` | `.public-hygiene-ignore` | Ignore file, relative to the root. A missing file means no file ignores. |

| Output | Meaning |
|--------|---------|
| `findings` | Number of findings. |

## Ignore format

`ignore-paths` and the ignore file share one format: one pattern per line; blank lines
and lines starting with `#` are skipped; surrounding whitespace is trimmed. Patterns match
repo-relative POSIX paths with `fnmatch.fnmatchcase`:

- a pattern without `/` matches the file name (`*.lock`);
- a pattern with `/` matches the whole path (`docs/*.md`);
- a pattern ending in `/` matches every path under that directory (`vendor/`).

Both sources are merged.

## Report format

For each finding, sorted by path, line and rule:

```text
path/to/file:12: private-ipv4
::error file=path/to/file,line=12,title=public-repo-hygiene::private-ipv4
```

Then one summary line with the count. The matched text and the rest of the line are never
printed. Exit code is 0 with no findings, 1 with findings, 2 on a configuration error (the
root is not a git work tree, or an extra pattern does not compile).

## Usage

```yaml
jobs:
  hygiene:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: shadowsongs-hub/gh-actions-commons/public-repo-hygiene@main
        with:
          extra-patterns: |
            acme-secret
            (?i)homelab
          ignore-paths: |
            *.lock
            vendor/
```

For example, with `ignore-file: .public-hygiene-ignore` (the default) a committed file
`.public-hygiene-ignore` holding:

```text
# generated lockfiles
*.lock
vendor/
```

skips those paths.

## False positives

- **R1** A version string shaped like a private IPv4 address (for example a four-part
  dotted build number) is flagged. Add the path to `ignore-paths` or the ignore file.
- **R2** Code that reads an attribute named `local` or `internal` without a call (for
  example `this.internal = x`) is flagged by `internal-hostname`. The `(` lookahead and the
  allow-list remove the common cases; use `ignore-paths` for the rest.
- **R3** A CIDR block such as a Docker subnet in a private range is flagged, because its
  first address is private. This is intended; skip the path with an ignore if needed.
