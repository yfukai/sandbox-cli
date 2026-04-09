# CLAUDE.md — sandbox-cli developer guide

> This file is for developers working on sandbox-cli itself.
> The generated `CLAUDE.md` that goes *inside* each sandbox project lives in `src/sandbox_cli/templates/CLAUDE.md.j2`.

## What This Project Does

`sandbox-cli` is a CLI tool that scaffolds Docker-based sandbox environments for autonomous research pipelines powered by Claude Code. It generates a locked-down container setup from a single `sandbox.yaml`: Dockerfile, docker-compose.yml, squid proxy config, devcontainer.json, and CLAUDE.md for the sandbox.

Primary use case: biology/bioinformatics labs running Claude Code inside an isolated container with controlled data access and network egress.

## Repository Structure

```
sandbox-cli/
├── pyproject.toml                  # uv/hatch build, entry point: sandbox
├── CLAUDE.md                       # this file
├── README.md
├── plans/                          # implementation plans for upcoming work
│   ├── 01-packaging.md             # DONE
│   ├── 02-tests.md                 # DONE
│   ├── 03-claude-router.md         # DONE
│   ├── 04-skills.md                # DONE
│   └── 05-new-commands.md          # PARTIALLY DONE (sandbox run pending)
├── tests/
│   ├── conftest.py
│   ├── fixtures/minimal.yaml
│   ├── test_config.py
│   ├── test_generators.py
│   └── test_cli.py
└── src/sandbox_cli/
    ├── __init__.py
    ├── cli.py                      # Typer CLI
    ├── config.py                   # Pydantic v2 models for sandbox.yaml
    ├── generators.py               # Jinja2 rendering + file generation
    └── templates/
        ├── Dockerfile.j2
        ├── docker-compose.j2
        ├── squid.conf.j2
        ├── devcontainer.json.j2
        └── CLAUDE.md.j2
```

## Development Setup

```bash
uv venv && uv pip install -e ".[dev]"
sandbox --help
pytest tests/
```

## Architecture

**sandbox.yaml is the single source of truth.** All other files are generated and should never be hand-edited.

```
sandbox.yaml ──(sandbox build)──> Dockerfile
                                  docker-compose.yml
                                  squid.conf
                                  devcontainer.json
                                  CLAUDE.md
                                  pixi.toml
                                  .gitignore  (only if not already present)
```

### 2-Container Security Model

```
sandbox container (Claude Code runs here)
  → proxy:3128 → squid (allowlist filter) → Internet (allowed domains only)

sandbox_internal network: internal: true  (no direct internet)
sandbox_egress network: normal bridge     (proxy only)
```

Key properties: non-root user, `cap_drop: ALL`, `no-new-privileges`, read-only input mounts.

## Key Design Decisions

1. **Mounts unified under `/input/{name}`** — no subdirectory prefixes. Simple and predictable.
2. **Network is allowlist-only** — `network.mode` only accepts `"allowlist"`. Security-first.
3. **Pixi single environment** — no multi-environment support. Packages added via CLI or by Claude Code at runtime.
4. **Minimal default packages** — `python >=3.12`, `numpy`, `pandas` only.
5. **Skills are pre-installed npm packages** — enabled via `sandbox skill enable <pkg>`, installed at image build time using the host network (bypasses squid).
6. **claude-code-router** — `ANTHROPIC_MODEL` / `ANTHROPIC_BASE_URL` injected via `sandbox claude set-model/set-url`, written into docker-compose.yml environment.

## CLI Command Reference

| Command | Description |
|---|---|
| `sandbox init <name> [--cuda]` | Scaffold new project |
| `sandbox build` | Regenerate all files from sandbox.yaml |
| `sandbox up [-d] [--build]` | `docker compose up` wrapper |
| `sandbox down` | `docker compose down` wrapper |
| `sandbox run [task.yaml]` | Run a task.yaml inside the sandbox via Claude Code |
| `sandbox shell` | Open bash inside the running sandbox container |
| `sandbox logs [--proxy] [--audit] [--follow]` | Show proxy/audit logs |
| `sandbox validate` | Pre-flight checks (mounts, Docker, CUDA, router URL) |
| `sandbox status` | Show config summary |
| `sandbox mount add <path> --name <n>` | Add data mount |
| `sandbox mount rm <name>` | Remove data mount |
| `sandbox mount ls` | List mounts |
| `sandbox network add <domain>` | Add to allowlist |
| `sandbox network rm <domain>` | Remove from allowlist |
| `sandbox network ls` | List allowed domains |
| `sandbox pixi add <pkg> [--pip]` | Add conda/pip package |
| `sandbox pixi rm <pkg>` | Remove package |
| `sandbox pixi ls` | List packages |
| `sandbox claude set-model <model>` | Set ANTHROPIC_MODEL env var |
| `sandbox claude set-url <url>` | Set ANTHROPIC_BASE_URL env var |
| `sandbox claude clear-model` | Remove model override |
| `sandbox claude clear-url` | Remove base URL override |
| `sandbox claude show` | Show router settings |
| `sandbox skill enable <pkg>` | Pre-install npm skill in container |
| `sandbox skill disable <pkg>` | Remove skill |
| `sandbox skill ls` | List enabled skills |

## Adding a New Command

1. Add a Typer command (or subcommand group) in [src/sandbox_cli/cli.py](src/sandbox_cli/cli.py)
2. If new config fields are needed, extend the relevant Pydantic model in [src/sandbox_cli/config.py](src/sandbox_cli/config.py)
3. If the new field should appear in generated files, update the relevant template in [src/sandbox_cli/templates/](src/sandbox_cli/templates/)
4. Write tests in `tests/` alongside the implementation

## Coding Conventions

- Python 3.11+, `from __future__ import annotations`
- Pydantic v2 (`model_validate`, `model_dump`)
- Type hints everywhere, `Annotated` for Typer parameters
- Templates use Jinja2 `trim_blocks` and `lstrip_blocks`
- No classes where functions suffice

## Testing

```bash
pytest tests/ -v
ruff check src/
```

64 tests covering config round-trips, all template rendering edge cases, and all CLI commands.

## Ongoing Work

See the `plans/` directory for actionable implementation plans:

- [plans/01-packaging.md](plans/01-packaging.md) — packaging fix (completed)
- [plans/02-tests.md](plans/02-tests.md) — pytest suite (completed)
- [plans/03-claude-router.md](plans/03-claude-router.md) — claude-code-router support (completed)
- [plans/04-skills.md](plans/04-skills.md) — skill management commands (completed)
- [plans/05-new-commands.md](plans/05-new-commands.md) — all commands completed
