## Context

gh-actions-commons holds shared composite actions. Each unit is a top-level directory with
`action.yml`, a Python script, `README.md` and `tests/`. Facts at `origin/main` @ `72a7c32`:

- `sops-guard/sops_guard.py` lists tracked files with `git -C <root> ls-files -z` (line 99)
  and matches path patterns with `fnmatch.fnmatchcase`: a pattern without `/` matches the
  file name, one with `/` matches the path (line 106).
- `junit-go-dark-guard/action.yml` runs a stdlib-only script with `python3` and no venv,
  and exposes outputs. `guard.py` writes them to `$GITHUB_OUTPUT` (line 78) and prints
  `::error title=...::` annotations (line 96).
- Every input name in the repo is kebab-case (`working-directory`, `ignore-tag-patterns`,
  `encrypted-files`).
- `ci.yml` job `unit-tests` runs `python -m pytest --import-mode=importlib -q */tests`, so
  a new `tests/` directory needs no CI edit. Job `action-smoke` runs each action through its
  `action.yml` against fixtures. The sops-guard smoke builds fixture git repos in
  `$RUNNER_TEMP`.

The ticket (HARN-4011) leaves to the planner: input names and defaults, the ignore-file
format, the rule names and the scan implementation. These are decided below as H3.

No UI change, no browser behaviour, no ops work. The action is read-only.

## Goals / Non-Goals

**Goals:**
- A composite action `public-repo-hygiene` that fails when a tracked text file holds a
  private IPv4 address, a Tailscale address, an internal hostname, a private package index
  URL, or a match of a caller-supplied regex.
- Each finding is reported as path, line and rule name. The matched text never appears in
  the log, the annotation or the output.
- Callers can skip paths.

**Non-Goals:**
- Adopting the action in any consumer repo. Each repo opts in on its own.
- Scanning git history, untracked files or binary files.
- IPv6 private ranges (ULA `fc00::/7`). The ticket names IPv4 ranges only.
- A per-line suppression comment. The ticket asks for path ignores only.
- Running the guard on gh-actions-commons itself.

## Decisions

- **D1 [planner-decided, H3] Unit layout and runtime.** New directory
  `public-repo-hygiene/` with `action.yml`, `hygiene.py`, `README.md` and
  `tests/test_public_repo_hygiene.py`. `hygiene.py` uses the Python 3 standard library only
  (`argparse`, `fnmatch`, `ipaddress`, `re`, `subprocess`), and `action.yml` runs it with
  `python3` and no venv, as `junit-go-dark-guard/action.yml` does.
  Rejected: a bash and `git grep` scan. It cannot tell `10.1.2.3` from `10.300.1.1`, cannot
  check an address against a CIDR block, and makes "never print the value" harder to hold.
  Rejected: reusing `sops_guard.py` by import. Callers consume each unit alone at
  `<name>@<ref>`, so units do not import each other.

- **D2 [planner-decided, H3] Inputs, defaults and outputs.** Kebab-case, per the repo's
  existing inputs (not the ticket's `extra_patterns` / `ignore_paths` spelling):

  | Input | Default | Meaning |
  |---|---|---|
  | `working-directory` | `.` | Repo root to scan. |
  | `extra-patterns` | `""` | Newline-separated Python regexes. Blank lines skipped. |
  | `ignore-paths` | `""` | Newline-separated path patterns to skip (format in D4). |
  | `ignore-file` | `.public-hygiene-ignore` | Ignore file, relative to the root. A missing file means no ignores. |

  Output `findings`: the number of findings, written to `$GITHUB_OUTPUT` when it is set.
  Rejected: an `enabled-rules` input to switch built-in rules off. Path ignores cover the
  false-positive cases, and a smaller contract is easier to keep stable for every consumer.

- **D3 [planner-decided, H3] Rule names and matching.** Each rule runs on each line. A line
  gives at most one finding per rule.

  | Rule | Matches |
  |---|---|
  | `private-ipv4` | An IPv4 address in `10.0.0.0/8`, `172.16.0.0/12` or `192.168.0.0/16`. |
  | `tailscale-ipv4` | An IPv4 address in `100.64.0.0/10`. |
  | `internal-hostname` | A hostname whose last labels are `.local`, `.internal` or `.ts.net`. |
  | `internal-package-index` | A package index URL whose host is not public (below). |
  | `extra-pattern-<n>` | The n-th non-blank line of `extra-patterns`, 1-based. |

  - IPv4 candidates: four dot-separated groups of 1-3 digits, not touching another digit or
    a `.digit` on either side. Each candidate is parsed with `ipaddress.IPv4Address`; one
    that does not parse is not an address. Only the blocks above are forbidden, so RFC 5737
    (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`), loopback (`127.0.0.0/8`) and
    `0.0.0.0` pass with no extra allow-list.
  - `internal-hostname`: case-insensitive, one or more DNS labels before the suffix. The
    match must not be followed by a letter, digit, `-`, `.<letter or digit>` or `(`. The
    lookahead keeps out `localhost`, `foo.local.example.com` and code calls such as
    `threading.local()`. Built-in allow-list of generic, non-private names:
    `host.docker.internal`, `gateway.docker.internal`, `host.containers.internal`, and any
    name ending in `.cluster.local` (Kubernetes service DNS).
  - `internal-package-index`: a URL `https?://<host>...` on a line that names an index key
    (`index-url`, `index_url`, `extra-index-url`, `INDEX_URL`, case-insensitive, which
    covers pip, uv and `PIP_*` / `UV_*` variables), or any URL whose path has a `/simple`
    segment (the PEP 503 index layout). The host passes when it is `pypi.org`,
    `test.pypi.org`, `files.pythonhosted.org`, `download.pytorch.org`, `localhost`, a
    loopback address, or an RFC 2606 name (`example.com`, `example.net`, `example.org` and
    their subdomains, or a name under `.example`, `.test` or `.invalid`).
  - `extra-patterns`: Python `re` syntax, case-sensitive (callers may write `(?i)`). An
    invalid regex is a configuration error (D6). The error names its index only.
  Rejected: naming extras as `name=regex`. A regex can hold `=`, so the split is ambiguous.
  Rejected: one combined `private-ip` rule. Separate names tell the reader which range hit.

- **D4 [planner-decided, H3] Ignore format.** `ignore-paths` and the ignore file share one
  format: one pattern per line; blank lines and lines starting with `#` are skipped;
  surrounding whitespace is trimmed. Patterns match repo-relative POSIX paths with
  `fnmatch.fnmatchcase`. A pattern without `/` matches the file name, one with `/` matches
  the whole path, as in `sops-guard/sops_guard.py` line 106. A pattern ending in `/`
  matches every path under that directory. The two sources are merged.
  Rejected: full `.gitignore` syntax (negation, `**`). It needs a parser or a dependency,
  and the sops-guard convention already exists in this repo.

- **D5 [planner-decided, H3] What is scanned.** Files from `git -C <root> ls-files -z`, as
  sops-guard lists them, minus ignored paths. A file is binary and skipped when its first
  8192 bytes hold a NUL byte. Text is decoded as UTF-8 with `errors="replace"`. Lines are
  numbered from 1. A tracked path that is missing on disk (a deleted, unstaged file) is
  skipped. No size cap: lock files are where index URLs leak.

- **D6 [planner-decided, H3] Report and exit codes.** For each finding, sorted by path,
  line and rule, print `<path>:<line>: <rule>` and the annotation
  `::error file=<path>,line=<line>,title=public-repo-hygiene::<rule>`. Then print one
  summary line with the count. The matched text, and any part of the line, is never
  printed. Exit 0 with no findings, 1 with findings, 2 on a configuration error (the root
  is not a git work tree, or an `extra-patterns` regex does not compile).
  `release-please-lint` and `sops-guard` use the `::error file=...::` form the same way.

- **D7 Tests** (per gh-actions-commons convention, `sops-guard/tests/test_sops_guard.py`).
  Unit tests build a throwaway git repo in `tmp_path`, write files, `git add` them, and
  call the scan function and `main`. They are unit tests, collected by the existing
  `unit-tests` job. No integration test. The smoke steps in `action-smoke` build a good and
  a bad fixture repo in `$RUNNER_TEMP`, as the sops-guard smoke does, so no private
  address is committed as a fixture file.

## Reuse

Searched `origin/main` @ `72a7c32` with `git grep` for `hygiene`, `rfc1918`, `ipaddress`,
`ts.net`, `ls-files`, `fnmatch`, `GITHUB_OUTPUT` and `::error`.

- `sops-guard/sops_guard.py` file listing (`git ls-files -z`) and pattern matching: the
  convention is copied, not imported (D1, D4). Left as it is. Per agent-practices DR3, a
  minor reuse of a local pattern inside one repo.
- `junit-go-dark-guard` stdlib-only composite step, `$GITHUB_OUTPUT` output and `::error`
  annotation: the pattern is copied (D1, D2, D6). Left as it is.
- No existing scanner for IPs or hostnames was found.

## Risks / Trade-offs

- **R1** Version strings shaped like a private address (for example a `10.x.y.z` build
  number) are flagged -> the caller adds the path to `ignore-paths`; the README says so.
- **R2** Code that reads an attribute named `local` or `internal` without a call (for
  example `this.internal = x`) is flagged by `internal-hostname` -> the `(` lookahead and
  the allow-list remove the common cases; the README names `ignore-paths` as the fix.
- **R3** A CIDR such as a Docker subnet `172.20.0.0/16` in a compose file is flagged, as
  its first address is private -> intended: it is a homelab detail; skip with an ignore.
- **R4** A finding that printed the line would leak the value it exists to stop -> D6
  prints only path, line and rule, and a unit test asserts the matched text is absent from
  stdout.
- **R5** The tests need private addresses as input -> they are written into temp repos at
  test time (D7); no fixture file in the repo holds one.
