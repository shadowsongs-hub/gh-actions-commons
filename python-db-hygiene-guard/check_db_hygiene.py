#!/usr/bin/env python3
"""Stdlib-only AST lint for PostgreSQL / SQLAlchemy / FastAPI performance hygiene.

Runs in pre-commit and CI ``lint``; zero cost in ``CI/unit``.

Checks:
  DB001  Sync DB call (``session.*`` / ``db.*`` / ``repo.*`` and any other configured
         receiver) directly on the event loop inside a FastAPI ``async def`` GET route
         handler. Receivers default to ``session,db,repo,read_repo`` and are set with
         ``--db-receivers``. Offload via ``run_in_threadpool`` / ``asyncio.to_thread``
         with a per-request session or make the route plain ``def``.
         Suppress with ``# db-hygiene: allow-async-db``.
  DB002  ``aliased(...)`` called inside a function body (not module-level and not under
         ``@functools.cache`` / ``@lru_cache``). Calling ``aliased(Item)`` per request clones
         every column proxy and busts SQLAlchemy's statement compile cache. Hoist to a
         module-level ``aliased(Model, name="...")`` constant or annotate cached-only
         expression builders with ``# db-hygiene: allow-aliased``.
  DB003  Multi-pass Pydantic validation: ``*.model_validate({**...model_dump()...})``.
         Extract ORM attributes once into a dict helper and validate a single time.
         Suppress with ``# db-hygiene: allow-double-validate``.
"""

from __future__ import annotations

import argparse
import ast
import sys
from dataclasses import dataclass
from pathlib import Path

DEFAULT_RECEIVERS = frozenset({"session", "db", "repo", "read_repo"})
_DEFAULT_RECEIVERS_ARG = "session,db,repo,read_repo"
_VALID_CODES = frozenset({"DB001", "DB002", "DB003"})
_CACHE_DECORATORS = frozenset({"cache", "lru_cache"})


@dataclass(frozen=True)
class Violation:
    path: Path
    lineno: int
    code: str
    message: str

    def format(self, root: Path | None = None) -> str:
        rel = (
            self.path.relative_to(root)
            if root and self.path.is_relative_to(root)
            else self.path
        )
        return f"{rel}:{self.lineno}: {self.code} {self.message}"


def _has_marker(lines: list[str], lineno: int, marker: str) -> bool:
    if 1 <= lineno <= len(lines):
        return marker in lines[lineno - 1]
    return False


def _decorator_is_cache(dec: ast.expr) -> bool:
    target = dec.func if isinstance(dec, ast.Call) else dec
    if isinstance(target, ast.Name):
        return target.id in _CACHE_DECORATORS
    if isinstance(target, ast.Attribute):
        return target.attr in _CACHE_DECORATORS
    return False


def _decorator_is_fastapi_get(dec: ast.expr) -> bool:
    return (
        isinstance(dec, ast.Call)
        and isinstance(dec.func, ast.Attribute)
        and dec.func.attr == "get"
    )


def _check_async_get_db(
    path: Path,
    node: ast.AsyncFunctionDef,
    lines: list[str],
    receivers: frozenset[str],
) -> list[Violation]:
    if _has_marker(lines, node.lineno, "db-hygiene: allow-async-db"):
        return []
    violations: list[Violation] = []

    def _visit(cur: ast.AST) -> None:
        # Nested defs are offloaded helpers (e.g. passed to run_in_threadpool), not direct calls.
        if cur is not node and isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return
        if (
            isinstance(cur, ast.Call)
            and isinstance(cur.func, ast.Attribute)
            and isinstance(cur.func.value, ast.Name)
            and cur.func.value.id in receivers
            and not _has_marker(lines, cur.lineno, "db-hygiene: allow-async-db")
        ):
            violations.append(
                Violation(
                    path=path,
                    lineno=cur.lineno,
                    code="DB001",
                    message=(
                        f"sync DB call `{cur.func.value.id}.{cur.func.attr}()` directly inside "
                        f"async GET route `{node.name}()`; offload via run_in_threadpool or use plain def"
                    ),
                )
            )
        for child in ast.iter_child_nodes(cur):
            _visit(child)

    _visit(node)
    return violations


def _check_per_call_aliased(
    path: Path, node: ast.FunctionDef | ast.AsyncFunctionDef, lines: list[str]
) -> list[Violation]:
    if any(_decorator_is_cache(d) for d in node.decorator_list):
        return []
    if _has_marker(lines, node.lineno, "db-hygiene: allow-aliased"):
        return []
    violations: list[Violation] = []

    def _visit(cur: ast.AST) -> None:
        if cur is not node and isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return
        if (
            isinstance(cur, ast.Call)
            and isinstance(cur.func, ast.Name)
            and cur.func.id == "aliased"
            and not _has_marker(lines, cur.lineno, "db-hygiene: allow-aliased")
        ):
            violations.append(
                Violation(
                    path=path,
                    lineno=cur.lineno,
                    code="DB002",
                    message=(
                        f"`aliased(...)` called inside `{node.name}()`; hoist to module-level "
                        f"`aliased(Model, name=...)` to avoid per-call proxy cloning & compile-cache misses"
                    ),
                )
            )
        for child in ast.iter_child_nodes(cur):
            _visit(child)

    _visit(node)
    return violations


def _check_double_validate(
    path: Path, tree: ast.Module, lines: list[str]
) -> list[Violation]:
    violations: list[Violation] = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "model_validate"
            and not _has_marker(lines, node.lineno, "db-hygiene: allow-double-validate")
        ):
            for child in ast.walk(node):
                if (
                    isinstance(child, ast.Call)
                    and isinstance(child.func, ast.Attribute)
                    and child.func.attr == "model_dump"
                    and not _has_marker(
                        lines, child.lineno, "db-hygiene: allow-double-validate"
                    )
                ):
                    violations.append(
                        Violation(
                            path=path,
                            lineno=node.lineno,
                            code="DB003",
                            message=(
                                "`model_validate(...)` wraps a `model_dump()` call; extract fields "
                                "directly and validate once"
                            ),
                        )
                    )
                    break
    return violations


def check_source(
    source: str,
    path: Path,
    receivers: frozenset[str] = DEFAULT_RECEIVERS,
) -> list[Violation]:
    """Inspect a single Python source string and return all DB hygiene violations."""
    # Always parse, so an unparseable file is a usage error (exit 2). The substring
    # prefilters below then skip the rule walk when no rule can match.
    tree = ast.parse(source, filename=str(path))
    check_async_db = "async def " in source and ".get(" in source
    check_aliased = "aliased(" in source
    check_double_val = "model_validate" in source and "model_dump" in source
    if not (check_async_db or check_aliased or check_double_val):
        return []
    lines = source.splitlines()
    violations: list[Violation] = []

    if check_async_db or check_aliased:
        for node in ast.walk(tree):
            if isinstance(node, ast.AsyncFunctionDef):
                if check_async_db and any(
                    _decorator_is_fastapi_get(d) for d in node.decorator_list
                ):
                    violations.extend(
                        _check_async_get_db(path, node, lines, receivers)
                    )
                if check_aliased:
                    violations.extend(_check_per_call_aliased(path, node, lines))
            elif check_aliased and isinstance(node, ast.FunctionDef):
                violations.extend(_check_per_call_aliased(path, node, lines))

    if check_double_val:
        violations.extend(_check_double_validate(path, tree, lines))
    violations.sort(key=lambda v: (v.lineno, v.code))
    return violations


def check_paths(
    paths: list[Path],
    receivers: frozenset[str] = DEFAULT_RECEIVERS,
) -> list[Violation]:
    violations: list[Violation] = []
    files: list[Path] = []
    for raw in paths:
        if raw.is_dir():
            files.extend(sorted(raw.rglob("*.py")))
        elif raw.suffix == ".py" and raw.is_file():
            files.append(raw)
    for file_path in files:
        violations.extend(
            check_source(
                file_path.read_text(encoding="utf-8"), file_path, receivers
            )
        )
    return violations


def _split_list(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="check_db_hygiene",
        description="Lint Python sources for DB001-DB003 DB hygiene violations.",
    )
    parser.add_argument(
        "--db-receivers",
        default=_DEFAULT_RECEIVERS_ARG,
        metavar="NAMES",
        help=(
            "comma-separated receiver names DB001 treats as a DB handle "
            f"(default: {_DEFAULT_RECEIVERS_ARG})"
        ),
    )
    parser.add_argument(
        "--ignore",
        default="",
        metavar="CODES",
        help="comma-separated rule codes to skip, e.g. DB003",
    )
    parser.add_argument(
        "--annotations",
        action="store_true",
        help="also print GitHub Actions ::error annotations on stdout",
    )
    parser.add_argument(
        "paths",
        nargs="*",
        metavar="PATH",
        help="files or directories to check (default: src)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)

    receivers = frozenset(_split_list(args.db_receivers))
    if not receivers:
        print("db-hygiene: --db-receivers must name at least one receiver.", file=sys.stderr)
        return 2

    ignored = _split_list(args.ignore)
    unknown = [code for code in ignored if code not in _VALID_CODES]
    if unknown:
        print(
            "db-hygiene: unknown rule code(s) in --ignore: "
            f"{', '.join(unknown)}. Valid codes: DB001, DB002, DB003.",
            file=sys.stderr,
        )
        return 2

    targets = [Path(p) for p in args.paths] if args.paths else [Path("src")]
    missing = [target for target in targets if not target.exists()]
    if missing:
        print(f"db-hygiene: path does not exist: {missing[0]}", file=sys.stderr)
        return 2

    try:
        violations = check_paths(targets, receivers)
    except SyntaxError as exc:
        print(f"db-hygiene: cannot parse {exc.filename}: {exc}", file=sys.stderr)
        return 2

    ignored_set = set(ignored)
    violations = [v for v in violations if v.code not in ignored_set]
    if violations:
        cwd = Path.cwd()
        for v in violations:
            display = (
                v.path.relative_to(cwd) if v.path.is_relative_to(cwd) else v.path
            )
            print(f"{display}:{v.lineno}: {v.code} {v.message}", file=sys.stderr)
            if args.annotations:
                print(f"::error file={display},line={v.lineno}::{v.code} {v.message}")
        print(
            f"db-hygiene: {len(violations)} violation(s) found.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
