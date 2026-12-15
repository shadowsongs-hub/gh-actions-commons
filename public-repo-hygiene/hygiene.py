"""Scan tracked text files for private or homelab details.

Checks every text file git tracks under the root:

* an RFC 1918 IPv4 address (`private-ipv4`);
* a Tailscale CGNAT IPv4 address, 100.64.0.0/10 (`tailscale-ipv4`);
* a hostname under .local, .internal or .ts.net (`internal-hostname`);
* a package index URL whose host is not public (`internal-package-index`);
* an extra regex supplied by the caller (`extra-pattern-<n>`).

Paths can be skipped with ignore patterns from the input or an ignore file.
A finding prints the file path, line number and rule name, never the text.

Usage: python hygiene.py [--root DIR] [--extra-pattern PATTERN ...]
                         [--ignore-path PATTERN ...] [--ignore-file FILE]
Exit code 0 with no findings, 1 with findings, 2 on a configuration error.
"""

from __future__ import annotations

import argparse
import fnmatch
import ipaddress
import os
import re
import subprocess
import sys
from pathlib import Path

DEFAULT_IGNORE_FILE = ".public-hygiene-ignore"

PRIVATE_NETWORKS = (
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
)
TAILSCALE_NETWORK = ipaddress.ip_network("100.64.0.0/10")

# Four dotted 1-3 digit groups, not touching another digit or a `.digit`.
IPV4_RE = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d{1,3}){3})(?!\d|\.\d)")

# One or more DNS labels before an internal suffix. The lookahead rejects a
# following label, a call such as `threading.local()`, and `foo.local.example.com`.
HOSTNAME_RE = re.compile(
    r"(?<![A-Za-z0-9_.-])"
    r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?\.)+"
    r"(?:local|internal|ts\.net)"
    r"(?![A-Za-z0-9-])(?!\.[A-Za-z0-9])(?!\()",
    re.IGNORECASE,
)
HOSTNAME_ALLOW_LIST = {
    "host.docker.internal",
    "gateway.docker.internal",
    "host.containers.internal",
}

URL_RE = re.compile(r"https?://([^/?#\s\"'<>)]+)([^\s\"'<>)]*)", re.IGNORECASE)
INDEX_KEY_RE = re.compile(r"index[-_]url", re.IGNORECASE)
PUBLIC_INDEX_HOSTS = {
    "pypi.org",
    "test.pypi.org",
    "files.pythonhosted.org",
    "download.pytorch.org",
    "localhost",
}
RFC2606_DOMAINS = ("example.com", "example.net", "example.org")
RFC2606_SUFFIXES = (".example", ".test", ".invalid")


class ConfigError(Exception):
    """The scan cannot run: not a git work tree, or a bad extra pattern."""


def tracked_files(root: Path) -> list[str]:
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z"],
            capture_output=True,
            text=True,
        )
    except OSError as exc:
        raise ConfigError(f"cannot run git: {exc}") from None
    if proc.returncode != 0:
        raise ConfigError(f"{root}: not a git work tree")
    return [p for p in proc.stdout.split("\0") if p]


def compile_extra_patterns(patterns) -> list[re.Pattern[str]]:
    compiled: list[re.Pattern[str]] = []
    n = 0
    for raw in patterns or ():
        for line in str(raw).splitlines():
            line = line.rstrip("\r")
            if not line.strip():
                continue
            n += 1
            try:
                compiled.append(re.compile(line))
            except re.error as exc:
                message = getattr(exc, "msg", "invalid regex")
                raise ConfigError(
                    f"extra-pattern {n} (extra-pattern-{n}): invalid regex: {message}"
                ) from None
    return compiled


def parse_ignore_lines(lines) -> list[str]:
    patterns: list[str] = []
    for raw in lines or ():
        for line in str(raw).splitlines():
            pattern = line.strip()
            if pattern and not pattern.startswith("#"):
                patterns.append(pattern)
    return patterns


def load_ignore_patterns(root: Path, ignore_paths, ignore_file: str | None) -> list[str]:
    patterns = parse_ignore_lines(ignore_paths)
    if ignore_file:
        path = root / ignore_file
        if path.is_file():
            patterns += parse_ignore_lines(
                [path.read_text(encoding="utf-8", errors="replace")]
            )
    return patterns


def matches_ignore(path: str, patterns: list[str]) -> bool:
    name = path.rsplit("/", 1)[-1]
    for pattern in patterns:
        if pattern.endswith("/"):
            if path.startswith(pattern) or fnmatch.fnmatchcase(path, pattern + "*"):
                return True
        elif "/" in pattern:
            if fnmatch.fnmatchcase(path, pattern):
                return True
        elif fnmatch.fnmatchcase(name, pattern):
            return True
    return False


def _extract_host(authority: str) -> str:
    host = authority.rsplit("@", 1)[-1]
    if host.startswith("["):
        host = host[1:].split("]", 1)[0]
    else:
        host = host.split(":", 1)[0]
    return host.rstrip(".").lower()


def is_public_index_host(host: str) -> bool:
    host = host.lower().rstrip(".")
    if host in PUBLIC_INDEX_HOSTS:
        return True
    for domain in RFC2606_DOMAINS:
        if host == domain or host.endswith("." + domain):
            return True
    if any(host.endswith(suffix) for suffix in RFC2606_SUFFIXES):
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return address.is_loopback


def has_internal_package_index(line: str) -> bool:
    names_index = bool(INDEX_KEY_RE.search(line))
    for match in URL_RE.finditer(line):
        host = _extract_host(match.group(1))
        if not host:
            continue
        path = re.split(r"[?#]", match.group(2), maxsplit=1)[0]
        simple_segment = "simple" in [s for s in path.lower().split("/") if s]
        if not (names_index or simple_segment):
            continue
        if not is_public_index_host(host):
            return True
    return False


def line_rules(line: str, extra_compiled: list[re.Pattern[str]]) -> set[str]:
    rules: set[str] = set()
    for match in IPV4_RE.finditer(line):
        try:
            address = ipaddress.IPv4Address(match.group(1))
        except ValueError:
            continue
        if any(address in network for network in PRIVATE_NETWORKS):
            rules.add("private-ipv4")
        elif address in TAILSCALE_NETWORK:
            rules.add("tailscale-ipv4")

    for match in HOSTNAME_RE.finditer(line):
        host = match.group(0).lower()
        if host in HOSTNAME_ALLOW_LIST or host.endswith(".cluster.local"):
            continue
        rules.add("internal-hostname")

    if has_internal_package_index(line):
        rules.add("internal-package-index")

    for number, pattern in enumerate(extra_compiled, 1):
        if pattern.search(line):
            rules.add(f"extra-pattern-{number}")
    return rules


def scan_repo(
    root: Path,
    extra_patterns=(),
    ignore_paths=(),
    ignore_file: str | None = DEFAULT_IGNORE_FILE,
) -> list[tuple[str, int, str]]:
    """Return sorted (path, line, rule) findings for the tracked files under root."""
    root = Path(root)
    extra_compiled = compile_extra_patterns(extra_patterns)
    ignored = load_ignore_patterns(root, ignore_paths, ignore_file)
    findings: list[tuple[str, int, str]] = []
    for path in tracked_files(root):
        if matches_ignore(path, ignored):
            continue
        full = root / path
        if not full.is_file():
            continue
        try:
            data = full.read_bytes()
        except OSError:
            continue
        if b"\0" in data[:8192]:
            continue
        text = data.decode("utf-8", errors="replace")
        for line_number, line in enumerate(text.splitlines(), 1):
            for rule in line_rules(line, extra_compiled):
                findings.append((path, line_number, rule))
    findings.sort()
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default=".")
    parser.add_argument("--extra-pattern", action="append", default=[])
    parser.add_argument("--ignore-path", action="append", default=[])
    parser.add_argument("--ignore-file", default=DEFAULT_IGNORE_FILE)
    args = parser.parse_args(argv)

    try:
        findings = scan_repo(
            Path(args.root).resolve(),
            args.extra_pattern,
            args.ignore_path,
            args.ignore_file,
        )
    except ConfigError as exc:
        print(f"public-repo-hygiene: error: {exc}", file=sys.stderr)
        return 2

    for path, line, rule in findings:
        print(f"{path}:{line}: {rule}")
        print(f"::error file={path},line={line},title=public-repo-hygiene::{rule}")

    count = len(findings)
    github_output = os.environ.get("GITHUB_OUTPUT")
    if github_output:
        with open(github_output, "a", encoding="utf-8") as handle:
            handle.write(f"findings={count}\n")
    word = "finding" if count == 1 else "findings"
    print(f"public-repo-hygiene: {count} {word}")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
