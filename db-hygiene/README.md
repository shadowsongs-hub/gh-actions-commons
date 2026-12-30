# db-hygiene

Thin composite action wrapping [`shadowsongs-kit-py`](https://github.com/shadowsongs-hub/shadowsongs-kit-py)'s stdlib-only AST linter (`ss-db-hygiene`).

All lint rules (`DB001`–`DB005`) live in `shadowsongs-kit-py` so local pre-commit and CI always run the exact same logic with zero duplication.

## CI usage

```yaml
- uses: actions/checkout@v4
- uses: shadowsongs-hub/gh-actions-commons/db-hygiene@main
```

With custom paths or ignored rules:

```yaml
- uses: shadowsongs-hub/gh-actions-commons/db-hygiene@main
  with:
    working-directory: backend
    paths: |
      src
      scripts
    ignore: DB004
    version: ">=0.2.0,<0.3"
```

## Local pre-commit usage

Pair this CI action with the pre-commit hook shipped in `shadowsongs-kit-py` (`.pre-commit-config.yaml`):

```yaml
repos:
  - repo: https://github.com/shadowsongs-hub/shadowsongs-kit-py
    rev: shadowsongs-kit-py-v0.2.0
    hooks:
      - id: ss-db-hygiene
```

Project-specific settings (extra sync session factories, route decorators, ignored paths/codes) live once in `pyproject.toml` under `[tool.shadowsongs-kit.db-hygiene]` and are picked up by both pre-commit and CI automatically.

## Inputs

| Input | Default | Description |
|-------|---------|-------------|
| `working-directory` | `.` | Directory to run `ss-db-hygiene` in. |
| `paths` | `""` | Optional newline/space-separated paths to check (defaults to `./src` if present, else `.`). |
| `config` | `""` | Optional explicit `pyproject.toml` path (defaults to nearest `pyproject.toml`). |
| `ignore` | `""` | Optional newline/comma-separated rule codes to ignore (e.g. `DB004`). |
| `version` | `>=0.2.0,<1.0` | PEP 440 version specifier for `shadowsongs-kit-py` on PyPI. |
| `python-version` | `3.12` | Python version used by `uvx`. |
