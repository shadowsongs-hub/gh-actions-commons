"""Tests for public-repo-hygiene.

Each test builds a throwaway git repo in tmp_path and stages its files with
`git add`, so private addresses exist only inside temp repos at test time.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import hygiene  # noqa: E402


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    return tmp_path


def add(repo: Path, path: str, text: str) -> None:
    dest = repo / path
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text)
    subprocess.run(["git", "-C", str(repo), "add", "-f", path], check=True)


def add_bytes(repo: Path, path: str, data: bytes) -> None:
    dest = repo / path
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    subprocess.run(["git", "-C", str(repo), "add", "-f", path], check=True)


def scan(repo: Path, **kwargs) -> list[tuple[str, int, str]]:
    return hygiene.scan_repo(repo, **kwargs)


@pytest.mark.parametrize(
    ("line", "rules"),
    [
        ("host 10.0.0.1", ["private-ipv4"]),
        ("host 172.16.5.4", ["private-ipv4"]),
        ("host 192.168.1.20", ["private-ipv4"]),
        ("host 100.64.0.1", ["tailscale-ipv4"]),
        ("host 100.127.255.254", ["tailscale-ipv4"]),
        ("host 100.128.0.1", []),
        ("doc 192.0.2.1 198.51.100.7 203.0.113.9", []),
        ("loop 127.0.0.1 and 0.0.0.0", []),
        ("version 300.1.2.3", []),
        ("dotted 1.10.0.0.1", []),
    ],
)
def test_ipv4_rules(repo: Path, line: str, rules: list[str]):
    add(repo, "a.txt", line + "\n")
    assert scan(repo) == [("a.txt", 1, rule) for rule in rules]


def test_private_ipv4_line_numbers(repo: Path):
    add(repo, "a.txt", "ok\n10.1.2.3\n172.20.0.1\n192.168.0.10\n")
    assert scan(repo) == [
        ("a.txt", 2, "private-ipv4"),
        ("a.txt", 3, "private-ipv4"),
        ("a.txt", 4, "private-ipv4"),
    ]


@pytest.mark.parametrize(
    ("line", "rules"),
    [
        ("connect nas.local", ["internal-hostname"]),
        ("https://db.internal/x", ["internal-hostname"]),
        ("ssh box.tail1234.ts.net", ["internal-hostname"]),
        ("host.docker.internal", []),
        ("gateway.docker.internal", []),
        ("host.containers.internal", []),
        ("svc.default.svc.cluster.local", []),
        ("localhost", []),
        ("foo.local.example.com", []),
        ("threading.local()", []),
    ],
)
def test_internal_hostname_rule(repo: Path, line: str, rules: list[str]):
    add(repo, "a.txt", line + "\n")
    assert scan(repo) == [("a.txt", 1, rule) for rule in rules]


@pytest.mark.parametrize(
    ("line", "rules"),
    [
        (
            "--extra-index-url https://pypi.corp.lan/simple",
            ["internal-package-index"],
        ),
        (
            "UV_INDEX_URL=http://pkgs.nas.local/",
            ["internal-hostname", "internal-package-index"],
        ),
        ("--index-url https://pypi.org/simple", []),
        ("--extra-index-url https://download.pytorch.org/whl/cu121", []),
        ("PIP_INDEX_URL=https://test.pypi.org/simple", []),
        ("source https://example.com/simple", []),
        ("address https://example.com/simple/", []),
        ("source https://localhost:8080/simple", []),
        ("see https://pypi.corp.lan/whl", []),
    ],
)
def test_internal_package_index_rule(repo: Path, line: str, rules: list[str]):
    add(repo, "a.txt", line + "\n")
    assert scan(repo) == [("a.txt", 1, rule) for rule in rules]


def test_extra_pattern_rule(repo: Path):
    add(repo, "a.txt", "acme-secret\nHomeLab\nnothing here\n")
    findings = scan(repo, extra_patterns=["acme-secret", "(?i)homelab", "", "  "])
    assert findings == [
        ("a.txt", 1, "extra-pattern-1"),
        ("a.txt", 2, "extra-pattern-2"),
    ]


@pytest.mark.parametrize(
    ("path", "ignore_paths", "ignore_file_text"),
    [
        ("sub/deps.lock", ["*.lock"], ""),
        ("docs/guide.md", ["docs/*.md"], ""),
        ("vendor/pkg/file.txt", ["vendor/"], ""),
        ("cache/a.lock", [], "# generated lockfiles\n\n*.lock\n"),
    ],
)
def test_ignore_patterns(repo: Path, path: str, ignore_paths: list[str], ignore_file_text: str):
    add(repo, path, "host 10.0.0.1\n")
    if ignore_file_text:
        add(repo, ".public-hygiene-ignore", ignore_file_text)
    assert scan(repo, ignore_paths=ignore_paths) == []
    assert scan(repo, ignore_paths=[], ignore_file=None) == [(path, 1, "private-ipv4")]


def test_untracked_binary_and_missing_files_are_skipped(repo: Path):
    (repo / "untracked.txt").write_text("host 10.0.0.1\n")
    add_bytes(repo, "blob.bin", b"\x00\x01host 10.0.0.1\n")
    add(repo, "gone.txt", "host 10.0.0.1\n")
    (repo / "gone.txt").unlink()
    assert scan(repo) == []


def test_main_clean_repo_sets_zero_output(repo: Path, monkeypatch, capsys):
    add(repo, "a.txt", "doc 192.0.2.1 https://example.com/simple\n")
    output = repo / "github-output.txt"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    assert hygiene.main(["--root", str(repo)]) == 0
    captured = capsys.readouterr()
    assert "0 findings" in captured.out
    assert output.read_text() == "findings=0\n"


def test_main_reports_findings_without_leaking_text(repo: Path, monkeypatch, capsys):
    add(repo, "a.txt", "ok\n10.7.0.9 and nas.local\n")
    output = repo / "github-output.txt"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    assert hygiene.main(["--root", str(repo)]) == 1
    captured = capsys.readouterr()
    assert "a.txt:2: private-ipv4" in captured.out
    assert "a.txt:2: internal-hostname" in captured.out
    assert "::error file=a.txt,line=2,title=public-repo-hygiene::private-ipv4" in captured.out
    assert "::error file=a.txt,line=2,title=public-repo-hygiene::internal-hostname" in captured.out
    assert output.read_text() == "findings=2\n"
    combined = captured.out + captured.err
    assert "10.7.0.9" not in combined
    assert "nas.local" not in combined


def test_main_missing_ignore_file_is_not_an_error(repo: Path, monkeypatch, capsys):
    add(repo, "a.txt", "host 10.0.0.1\n")
    output = repo / "github-output.txt"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    code = hygiene.main(
        ["--root", str(repo), "--ignore-file", "does-not-exist-ignore"]
    )
    assert code == 1
    assert "a.txt:1: private-ipv4" in capsys.readouterr().out
    assert output.read_text() == "findings=1\n"


def test_main_configuration_errors(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    assert hygiene.main(["--root", str(repo), "--extra-pattern", "("]) == 2
    assert "extra-pattern 1" in capsys.readouterr().err

    plain = tmp_path / "plain"
    plain.mkdir()
    assert hygiene.main(["--root", str(plain)]) == 2
    assert capsys.readouterr().err
