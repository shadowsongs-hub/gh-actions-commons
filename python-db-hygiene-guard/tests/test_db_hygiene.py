"""Tests for python-db-hygiene-guard (DB001-DB003).

The three rule tests are ported from agentic-conductor
``tests/unit/test_db_perf_guards.py`` @ ``1a3fcd582`` unchanged in substance. The
extra cases cover the D1 CLI and D2 exit codes.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import check_db_hygiene as hygiene  # noqa: E402


# ---------------------------------------------------------------------------
# DB001-DB003 rule behaviour (ported)
# ---------------------------------------------------------------------------


def test_db001_flags_direct_sync_db_in_async_get_route_and_allows_offloaded() -> None:
    bad = """
@app.get("/api/v1/demo")
async def demo():
    return repo.item_runs("HARN-1")
"""
    violations = hygiene.check_source(bad, Path("src/conductor/server/demo.py"))
    assert [v.code for v in violations] == ["DB001"]

    good = """
@app.get("/api/v1/demo")
async def demo():
    def _read(read_repo):
        return read_repo.item_runs("HARN-1")
    return await _run_repo_read(_read)
"""
    assert hygiene.check_source(good, Path("src/conductor/server/demo.py")) == []

    plain_def = """
@router.get("/items")
def list_items():
    return session.execute(stmt)
"""
    assert hygiene.check_source(plain_def, Path("src/conductor_tracker/demo.py")) == []


def test_db002_flags_per_call_aliased_and_allows_hoisted_or_cached() -> None:
    bad = """
def load_rows(session):
    parent = aliased(Item)
    return session.scalars(select(parent))
"""
    violations = hygiene.check_source(bad, Path("src/conductor_tracker/demo.py"))
    assert [v.code for v in violations] == ["DB002"]

    hoisted = """
_PARENT = aliased(Item, name="parent")

def load_rows(session):
    return session.scalars(select(_PARENT))
"""
    assert hygiene.check_source(hoisted, Path("src/conductor_tracker/demo.py")) == []

    cached = """
@functools.cache
def build_expr():
    parent = aliased(Item)
    return parent.id
"""
    assert hygiene.check_source(cached, Path("src/conductor_tracker/demo.py")) == []

    allowed = """
def build_nested():  # db-hygiene: allow-aliased
    parent = aliased(Item)
    return parent.id
"""
    assert hygiene.check_source(allowed, Path("src/conductor_tracker/demo.py")) == []


def test_db003_flags_double_pydantic_validation() -> None:
    bad = """
def serialize(pair):
    return RoadmapFeature.model_validate({**_item(pair).model_dump(), "extra": 1})
"""
    violations = hygiene.check_source(bad, Path("src/conductor_tracker/demo.py"))
    assert [v.code for v in violations] == ["DB003"]

    good = """
def serialize(pair):
    return RoadmapFeature.model_validate({**_item_fields(pair), "extra": 1})
"""
    assert hygiene.check_source(good, Path("src/conductor_tracker/demo.py")) == []


# ---------------------------------------------------------------------------
# D1 receivers and D2 CLI exit codes
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("receivers", "expected"),
    [
        (hygiene.DEFAULT_RECEIVERS, ["DB001"]),
        (frozenset({"session"}), []),
    ],
)
def test_receivers_control_db001(receivers, expected) -> None:
    source = """
@app.get("/api/v1/demo")
async def demo():
    return repo.item_runs("HARN-1")
"""
    violations = hygiene.check_source(
        source, Path("src/demo.py"), receivers=receivers
    )
    assert [v.code for v in violations] == expected


_DB003_ONLY = """
def serialize(pair):
    return Model.model_validate({**_fields(pair).model_dump(), "extra": 1})
"""


def test_ignore_drops_a_rule(tmp_path: Path) -> None:
    target = tmp_path / "app.py"
    target.write_text(_DB003_ONLY, encoding="utf-8")
    assert hygiene.main([str(target)]) == 1
    assert hygiene.main(["--ignore", "DB003", str(target)]) == 0


@pytest.mark.parametrize(
    "argv",
    [
        ["--ignore", "DB009"],
        ["--db-receivers", ""],
    ],
)
def test_usage_errors_exit_2(argv: list[str]) -> None:
    assert hygiene.main(argv) == 2


def test_missing_path_and_syntax_error_exit_2(tmp_path: Path) -> None:
    assert hygiene.main([str(tmp_path / "missing")]) == 2

    broken = tmp_path / "broken.py"
    broken.write_text("def broken(:\n", encoding="utf-8")
    assert hygiene.main([str(broken)]) == 2


def test_annotations_print_error_lines(tmp_path: Path, capsys, monkeypatch) -> None:
    target = tmp_path / "app.py"
    target.write_text(_DB003_ONLY, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert hygiene.main(["--annotations", "app.py"]) == 1
    out = capsys.readouterr().out
    assert "::error file=app.py,line=3::DB003 " in out


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def test_good_fixture_is_clean() -> None:
    fixtures = Path(__file__).resolve().parent / "fixtures"
    assert hygiene.check_paths([fixtures / "good"]) == []


def test_bad_fixture_has_one_of_each_rule() -> None:
    fixtures = Path(__file__).resolve().parent / "fixtures"
    codes = [v.code for v in hygiene.check_paths([fixtures / "bad"])]
    assert codes == ["DB001", "DB002", "DB003"]
