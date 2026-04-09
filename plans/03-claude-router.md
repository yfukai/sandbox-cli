# Plan: claude-code-router Support

## Status: COMPLETED

## Background

[claude-code-router](https://github.com/musistudio/claude-code-router) is a local proxy for Claude Code that enables model switching. It intercepts Claude Code API calls and routes them to different models. Two env vars control it:

- `ANTHROPIC_BASE_URL` — point Claude Code at the router (e.g., `http://localhost:3000`)
- `ANTHROPIC_MODEL` — specify which model to use (e.g., `claude-opus-4-5`, `claude-sonnet-4-6`)

## What Was Done

### `src/sandbox_cli/config.py`
Added two optional fields to `ClaudeConfig`:
```python
model: str | None = None      # → ANTHROPIC_MODEL env var
base_url: str | None = None   # → ANTHROPIC_BASE_URL env var
```
Both default to `None` and are fully backward compatible with existing `sandbox.yaml` files.

### `src/sandbox_cli/templates/docker-compose.j2`
Added conditional env vars after `NO_PROXY`:
```jinja2
{% if claude.base_url %}
  - ANTHROPIC_BASE_URL={{ claude.base_url }}
{% endif %}
{% if claude.model %}
  - ANTHROPIC_MODEL={{ claude.model }}
{% endif %}
```

### `src/sandbox_cli/templates/CLAUDE.md.j2`
Added optional router info section after the project description:
```jinja2
{% if claude.model or claude.base_url %}
## Claude Code Router
...
{% endif %}
```

### `src/sandbox_cli/cli.py`
Added `claude_app` Typer subgroup with commands:
- `sandbox claude set-model <model>` — set ANTHROPIC_MODEL
- `sandbox claude set-url <url>` — set ANTHROPIC_BASE_URL (warns if hostname not in allowlist)
- `sandbox claude clear-model` — remove model override
- `sandbox claude clear-url` — remove base URL override
- `sandbox claude show` — display current settings

Also updated `sandbox status` to show router info when either field is set.

## Usage

```bash
# Point sandbox at a local claude-code-router instance
sandbox claude set-url http://localhost:3000
sandbox claude set-model claude-opus-4-5
sandbox build
sandbox up

# Check settings
sandbox claude show

# Reset to defaults
sandbox claude clear-model
sandbox claude clear-url
sandbox build
```

## Notes

- For `localhost`/`127.0.0.1` URLs, no network allowlist entry is needed (`NO_PROXY` covers it).
- For external router hosts, `sandbox claude set-url` will warn and suggest `sandbox network add <host>`.
