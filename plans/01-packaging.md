# Plan: Fix src Layout + pip Packaging

## Status: COMPLETED

## What Was Done

- Created `src/sandbox_cli/` package with `__init__.py`
- Moved `cli.py`, `config.py`, `generators.py` → `src/sandbox_cli/`
- Created `src/sandbox_cli/templates/` and moved all `*.j2` files into it
- Fixed `TEMPLATES_DIR` in `generators.py`: `Path(__file__).resolve().parent / "templates"`
  (was `parent.parent.parent / "templates"`, which was wrong for an installed package)
- Added `[project.optional-dependencies] dev = [pytest>=8.0, ruff>=0.4]` to `pyproject.toml`
- Deleted root-level source and template files
- Hatchling includes all non-`.py` files under `src/sandbox_cli/` automatically — no extra config needed for templates

## Verification

```bash
uv venv && uv pip install -e ".[dev]"
sandbox --help
sandbox init test_project
cd test_project && sandbox build
```
