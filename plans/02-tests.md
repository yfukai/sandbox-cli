# Plan: pytest Suite

## Status: COMPLETED

## File Structure

```
tests/
├── __init__.py
├── conftest.py               # shared fixtures (tmp_path, minimal SandboxConfig)
├── fixtures/
│   └── minimal.yaml          # minimal sandbox.yaml for testing
├── test_config.py
├── test_generators.py
└── test_cli.py
```

## Test Cases

### test_config.py
- [ ] Minimal config (project name only) loads with all defaults
- [ ] Config round-trip: create → `save_config` → `load_config` → assert equal
- [ ] `CUDA=True` selects `nvidia/cuda:*` base image; `CUDA=False` selects `ubuntu:24.04`
- [ ] `ClaudeConfig.model` and `base_url` default to `None`
- [ ] `ClaudeConfig.skills` defaults to empty list
- [ ] `model`/`base_url`/`skills` survive YAML round-trip

### test_generators.py
- [ ] Dockerfile renders with correct base image (CUDA vs non-CUDA)
- [ ] Dockerfile: `npm install` block absent when `claude.skills` is empty
- [ ] Dockerfile: `npm install -g <pkg>` present when skills are set
- [ ] `docker-compose.yml`: `ANTHROPIC_MODEL` absent when `claude.model` is `None`
- [ ] `docker-compose.yml`: `ANTHROPIC_MODEL` present with correct value when set
- [ ] `docker-compose.yml`: `ANTHROPIC_BASE_URL` present with correct value when set
- [ ] `squid.conf`: all `network.allow` domains appear in ACL
- [ ] `squid.conf`: no trailing backslash after last domain (known bug)
- [ ] `CLAUDE.md`: router section absent when `model` and `base_url` are both `None`
- [ ] `CLAUDE.md`: router section rendered correctly when either is set
- [ ] `CLAUDE.md`: skills section absent when `claude.skills` is empty
- [ ] `CLAUDE.md`: skills section lists all enabled skills
- [ ] `generate_all()` writes all expected files to disk

### test_cli.py (using `typer.testing.CliRunner`)
- [ ] `sandbox init` creates `sandbox.yaml` and all generated files
- [ ] `sandbox build` regenerates files
- [ ] `sandbox mount add/rm/ls`
- [ ] `sandbox network add/rm/ls`
- [ ] `sandbox pixi add/rm/ls`
- [ ] `sandbox claude set-model` writes model to YAML
- [ ] `sandbox claude set-url` warns when hostname not in allowlist
- [ ] `sandbox claude set-url localhost` does NOT warn (local router)
- [ ] `sandbox claude clear-model` sets model to None in YAML
- [ ] `sandbox claude show` displays model and base_url
- [ ] `sandbox skill enable` adds package to YAML
- [ ] `sandbox skill disable` removes package from YAML
- [ ] `sandbox skill ls` lists enabled skills
- [ ] `sandbox status` shows router info when model/url set

## Known Bugs to Cover

- `squid.conf.j2` may produce a trailing `\` after the last domain in the ACL. Test that the last line does NOT end in `\`.
- `devcontainer.json.j2` uses `//` comments (JSONC, not valid JSON). Test that `json.loads()` fails, or switch template to strip comments and test it passes.

## Running Tests

```bash
uv pip install -e ".[dev]"
pytest tests/ -v
ruff check src/
```
