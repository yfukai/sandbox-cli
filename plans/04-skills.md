# Plan: Claude Code Skill Management

## Status: COMPLETED

## Background

Claude Code skills are npm packages that add slash commands (e.g., `/pdf`, `/commit`). In a locked-down container with no npm registry access, skills must be pre-installed into the container image at build time. Skills are installed using the **host network** during `docker build`, bypassing the squid proxy — no allowlist entry is needed.

Skills are typically published to npm (e.g., `@anthropic-ai/skill-pdf`) and invoked with `npx` by Claude Code.

## What Was Done

### `src/sandbox_cli/config.py`
Added `skills` field to `ClaudeConfig`:
```python
skills: list[str] = Field(default_factory=list)
# e.g. ["@anthropic-ai/skill-pdf", "commit"]
```

### `src/sandbox_cli/templates/Dockerfile.j2`
Added conditional node + npm install block (as root, before `USER` switch):
```jinja2
{% if claude.skills %}
# -- Install Node.js for Claude Code skills ------------------
RUN apt-get update && apt-get install -y --no-install-recommends nodejs npm \
    && rm -rf /var/lib/apt/lists/*

# -- Pre-install Claude Code skills (npm packages) -----------
RUN npm install -g \
{% for skill in claude.skills %}
    {{ skill }}{% if not loop.last %} \{% endif %}

{% endfor %}
{% endif %}
```

### `src/sandbox_cli/templates/CLAUDE.md.j2`
Added optional skills section listing what slash commands are available:
```jinja2
{% if claude.skills %}
## Available Skills
...
{% endif %}
```

### `src/sandbox_cli/cli.py`
Added `skill_app` Typer subgroup with commands:
- `sandbox skill enable <pkg>` — add npm package to `claude.skills`
- `sandbox skill disable <pkg>` — remove from `claude.skills`
- `sandbox skill ls` — list enabled skills

Also updated `sandbox status` to show skills when any are enabled.

## Usage

```bash
# Enable a skill
sandbox skill enable @anthropic-ai/skill-pdf
sandbox skill enable commit

# List enabled skills
sandbox skill ls

# Rebuild the image to install the skill
sandbox build
sandbox up --build

# Disable a skill
sandbox skill disable commit
sandbox build
sandbox up --build
```

## Notes

- Node.js and npm are only installed in the image when at least one skill is enabled (no overhead otherwise).
- Skills are installed globally (`npm install -g`) as root, so they're available to the non-root sandbox user.
- Build-time npm access uses the host network, not the squid proxy. No allowlist changes needed.
