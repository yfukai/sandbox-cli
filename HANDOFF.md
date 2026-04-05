# Claude Code Handoff: sandbox-cli

> This document is a handoff from a Claude.ai design session to Claude Code for implementation continuation.
> Read this document fully before taking any action.

## Project Summary

`sandbox-cli` is a CLI tool that manages Docker-based sandbox environments for autonomous research pipelines powered by Claude Code. It uses a single `sandbox.yaml` as the source of truth and generates all container configuration (Dockerfile, docker-compose.yml, squid.conf, devcontainer.json, CLAUDE.md) from it via Jinja2 templates.

The primary use case is **automated paper/data analysis pipelines** in a biology/bioinformatics lab setting, where Claude Code runs inside a locked-down container with controlled data access and network egress.

## Repository Structure

```
claude-sandbox/
├── pyproject.toml                  # Hatch-based build, entry point: sandbox
├── README.md
├── src/sandbox_cli/
│   ├── __init__.py
│   ├── cli.py                      # Typer CLI (~350 lines)
│   ├── config.py                   # Pydantic v2 models for sandbox.yaml
│   └── generators.py               # Jinja2 rendering + file generation
├── templates/
│   ├── Dockerfile.j2               # CUDA-aware, pixi, non-root, tini
│   ├── docker-compose.j2           # 2-container: sandbox + squid proxy
│   ├── squid.conf.j2               # Network allowlist enforcement
│   ├── devcontainer.json.j2        # VS Code / Claude Code devcontainer
│   └── CLAUDE.md.j2                # Behavioral rules for Claude Code inside sandbox
└── example_output/                 # Pre-generated example (hp1_analysis project)
    ├── sandbox.yaml
    ├── Dockerfile
    ├── docker-compose.yml
    ├── squid.conf
    ├── pixi.toml
    ├── CLAUDE.md
    └── .devcontainer/devcontainer.json
```

## Architecture

### Core Design Principle

**sandbox.yaml is the single source of truth.** Humans edit sandbox.yaml (directly or via CLI). All other files are generated and should never be hand-edited.

```
sandbox.yaml ──(CLI)──> Dockerfile
                       docker-compose.yml
                       squid.conf
                       devcontainer.json
                       CLAUDE.md
                       pixi.toml
```

### Container Architecture (2-container model)

```
┌──────────────────────────────────────────────────────┐
│  sandbox_internal network (internal: true)            │
│                                                       │
│  ┌─────────────────────┐    ┌──────────────────────┐ │
│  │  sandbox container   │    │  squid proxy         │ │
│  │  (Claude Code runs   │───>│  (allowlist filter)  │─┼──> Internet
│  │   here)              │    │                      │ │    (allowed domains only)
│  │                      │    │  Logs → audit/proxy/ │ │
│  │  /workspace (RW)     │    └──────────────────────┘ │
│  │  /output   (RW)      │                             │
│  │  /audit    (RW)      │    sandbox_egress network   │
│  │  /input/*  (RO)      │                             │
│  └─────────────────────┘                              │
└──────────────────────────────────────────────────────┘
```

Key security properties:
- Sandbox container is on `internal: true` network — **no direct internet access**
- All HTTP/HTTPS routed through squid proxy via env vars (HTTP_PROXY, HTTPS_PROXY)
- Squid enforces domain allowlist; blocks everything else
- Proxy access logs persist in `audit/proxy/` on host
- Container runs as non-root user with `cap_drop: ALL` and `no-new-privileges`
- Input data mounts are read-only by default

### CLI Commands (all implemented and tested)

| Command | Status | Description |
|---|---|---|
| `sandbox init <name> [--cuda]` | ✅ Done | Scaffold project + generate all files |
| `sandbox build` | ✅ Done | Regenerate all files from sandbox.yaml |
| `sandbox up [-d] [--build]` | ✅ Done | `docker compose up` wrapper |
| `sandbox down` | ✅ Done | `docker compose down` wrapper |
| `sandbox status` | ✅ Done | Show config summary |
| `sandbox mount add <path> --name <n> [-f]` | ✅ Done | Add data mount to sandbox.yaml |
| `sandbox mount rm <name>` | ✅ Done | Remove data mount |
| `sandbox mount ls` | ✅ Done | List mounts |
| `sandbox network add <domain>` | ✅ Done | Add to allowlist |
| `sandbox network rm <domain>` | ✅ Done | Remove from allowlist |
| `sandbox network ls` | ✅ Done | List allowed domains |
| `sandbox pixi add <pkg> [--pip]` | ✅ Done | Add conda/pip package |
| `sandbox pixi rm <pkg>` | ✅ Done | Remove package |
| `sandbox pixi ls` | ✅ Done | List packages |

### Pydantic Schema (config.py)

```
SandboxConfig
├── project: str
├── description: str
├── container: ContainerConfig
│   ├── cuda: bool | str          # True, False, or "12.6.3"
│   ├── base_image: str | None    # Override auto-selection
│   ├── gpu: GpuConfig
│   │   ├── count: int | "all"
│   │   └── device_ids: list[str] | None
│   ├── user/uid/gid: str/int/int
│   └── resources: ResourceConfig
│       ├── memory/cpus/shm_size: str
├── pixi: PixiConfig
│   ├── channels: list[str]
│   ├── packages: list[str]       # conda deps
│   └── pip_packages: list[str]   # pypi deps
├── mounts: dict[str, MountEntry]
│   └── MountEntry: host, mode(ro|rw), description
├── network: NetworkConfig
│   ├── mode: "allowlist"         # Only allowlist mode (by design)
│   └── allow: list[str]
├── claude: ClaudeConfig
│   ├── max_runtime_min: int
│   ├── allow_pip_install/allow_pixi_add: bool
│   └── forbidden_commands: list[str]
└── paths: PathsConfig
    ├── compose/dockerfile/devcontainer/claude_md: str
    └── workspace_host/output_host/audit_host: str
```

## Design Decisions Made

These decisions were made explicitly during the design session. Do not change without discussing with the human.

1. **Mounts unified under `/input/{name}`** — no subdirectory prefixes like `/data/` or `/reference/`. Simple and predictable.

2. **Network is allowlist-only** — no "unrestricted" mode. The `network.mode` field only accepts `"allowlist"`. Security-first.

3. **Pixi single environment** — no multi-environment support for now. Packages added via CLI or by Claude Code inside the container at runtime.

4. **Minimal default packages** — `python >=3.12`, `numpy`, `pandas` only. Analysis-specific packages added per-project by the human or by Claude Code.

5. **Comments in English** — all generated files, templates, and code use English.

6. **CLIツール over cookiecutter** — because sandbox.yaml needs ongoing mutation (adding mounts, domains, packages mid-project). Cookiecutter is generate-once.

7. **Squid proxy sidecar** — chosen over iptables (needs CAP_NET_ADMIN) or host-level proxy (less portable). Self-contained in docker-compose.

## Known Issues & Gaps

### Must Fix

- [ ] **No tests** — add pytest suite covering config round-trip, template rendering, CLI commands
- [ ] **pixi.toml generation is simplistic** — `_generate_pixi_toml()` in cli.py does naive version parsing. Complex specs like `pytorch[cuda12.1]` or multi-constraint specs may break. Consider using a proper TOML library to generate pixi.toml instead of string formatting.
- [ ] **squid.conf trailing backslash** — the Jinja2 loop in squid.conf.j2 produces a trailing `\` after the last domain in the ACL. Squid may or may not tolerate this. Verify with an actual squid container.
- [ ] **devcontainer.json has JSON comments** — `//` comments are technically JSONC, not JSON. Some tools may choke. Consider switching to json5 or removing comments.

### Should Add

- [ ] **`sandbox run <task.yaml>`** — a command to execute a task definition inside the running container. Design:
  - Read task.yaml (inputs, outputs, constraints, allowed_apis)
  - Validate that required input mounts exist
  - `docker compose exec sandbox ...` to run inside the container
  - Enforce timeout from `max_runtime_min`
- [ ] **`sandbox shell`** — shorthand for `docker compose exec sandbox bash`
- [ ] **`sandbox logs`** — show proxy access logs and audit logs
- [ ] **Audit logging inside container** — CLAUDE.md tells Claude Code to log to `/audit/`, but there's no enforcement or structured format. Consider a wrapper script or shell hook.
- [ ] **`.gitignore` generation** — add `.workspace/`, `audit/`, `output/`, `__pycache__/` etc.
- [ ] **task.yaml schema** — Pydantic model for task definitions (inputs, outputs, constraints, allowed_apis per task)

### Nice to Have

- [ ] **`sandbox validate`** — verify sandbox.yaml, check host paths exist, check Docker/CUDA availability
- [ ] **pixi.lock handling** — should the lock file be committed? Copied into the container?
- [ ] **Multi-GPU selection** — `device_ids` field exists in schema but untested in templates
- [ ] **Notification hooks** — Slack/webhook on task completion (for human-in-the-loop workflows)
- [ ] **Template override** — let users provide custom Jinja2 templates in `.sandbox/templates/`

## Development Setup

```bash
cd claude-sandbox
pip install -e ".[dev]"    # once dev dependencies are added to pyproject.toml

# Run the CLI
sandbox --help
sandbox init test_project --cuda
cd test_project
sandbox status
```

Dependencies: `typer>=0.12`, `pydantic>=2.0`, `pyyaml>=6.0`, `jinja2>=3.1`

For dev, add: `pytest`, `pytest-tmp-files` (or similar), `ruff`

## Testing Strategy

Suggested test structure:

```
tests/
├── test_config.py          # Round-trip: create SandboxConfig → save YAML → load → assert equal
├── test_generators.py      # Render each template, assert key strings present
├── test_cli.py             # Use typer.testing.CliRunner to test all commands
└── fixtures/
    └── minimal.yaml        # Minimal sandbox.yaml for testing
```

Key test cases:
- Config with only `project` field loads with all defaults
- Adding/removing mounts updates YAML correctly
- CUDA=true vs false produces different base images in Dockerfile
- Network allowlist appears in both squid.conf and CLAUDE.md
- Version constraints in pixi packages survive round-trip (`python >=3.12` → pixi.toml → `">=3.12"`)

## Coding Conventions

- Python 3.11+, `from __future__ import annotations`
- Pydantic v2 (`model_validate`, `model_dump`)
- Type hints everywhere, `Annotated` for typer parameters
- No classes where functions suffice
- Templates use Jinja2 `trim_blocks` and `lstrip_blocks`

## How to Continue

1. Read this document and the existing source code
2. Pick a task from "Must Fix" or "Should Add" above
3. Ask the human which priority to tackle first if unclear
4. Write tests alongside implementation
5. Run `sandbox init test --cuda && cd test && sandbox build` to verify generated output after changes
