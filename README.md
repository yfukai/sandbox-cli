# sandbox-cli

Manage Claude Code research sandbox environments with declarative YAML configuration.

## Install

```bash
# Install globally with pipx (recommended)
pipx install .

# Or install in current environment
pip install -e .
```

## Quick Start

```bash
# 1. Create a new project (--cuda for GPU support)
sandbox init my_analysis --cuda

# 2. Add data directories
cd my_analysis
sandbox mount add /data/microscopy/emsa --name emsa_gels --desc "EMSA gel images"
sandbox mount add /mnt/nas/shared       --name nas_shared --mode ro

# 3. Add network access for research APIs
sandbox network add eutils.ncbi.nlm.nih.gov
sandbox network add rest.uniprot.org

# 4. Edit pixi.toml to add packages (user-owned, not managed by sandbox-cli)
#    A minimal starter is created by `sandbox init`. Add deps with the pixi CLI
#    or by editing pixi.toml directly — the full pixi.toml format is supported,
#    including git dependencies, URL sources, and feature flags.
pixi add scikit-image aicsimageio
pixi add --pypi "llm>=0.19"

# 5. Regenerate container config
sandbox build

# 6. Start the sandbox
sandbox up -d
```

## Commands

| Command | Description |
|---|---|
| `sandbox init <name>` | Create new sandbox project |
| `sandbox build` | Regenerate Dockerfile, compose, devcontainer, CLAUDE.md |
| `sandbox up` | Start container (`docker compose up`) |
| `sandbox down` | Stop container |
| `sandbox status` | Show current configuration |
| `sandbox mount add <path>` | Add a data mount |
| `sandbox mount rm <name>` | Remove a data mount |
| `sandbox mount ls` | List data mounts |
| `sandbox network add <domain>` | Add domain to allowlist |
| `sandbox network rm <domain>` | Remove domain from allowlist |
| `sandbox network ls` | List allowed domains |
| `sandbox shell` | Open a shell inside the running container |
| `sandbox run <task.yaml>` | Run a task via Claude Code inside the container |
| `sandbox logs [--proxy|--audit]` | Show proxy/audit logs |

Python packages are managed via `pixi.toml` directly (or with the `pixi` CLI).
`sandbox init` writes a minimal starter; `sandbox build` never overwrites it.

## Directory Layout (inside container)

```
/workspace     (RW)  Working directory — scripts, pixi env, intermediate files
/output        (RW)  Final deliverables — results, figures, reports
/audit         (RW)  Execution logs — append only
/input/{name}  (RO)  User-defined data mounts
```

## Configuration

Container settings (mounts, network allowlist, CUDA, skills, router) live in
`sandbox.yaml` and are managed via the CLI. Python dependencies live in
`pixi.toml` and are managed with `pixi` directly — the full pixi.toml format
is supported (conda deps, PyPI deps, git sources, feature flags, etc.).

`sandbox build` regenerates the Dockerfile, docker-compose.yml,
devcontainer.json, and CLAUDE.md from `sandbox.yaml`. It does **not** touch
`pixi.toml`; your edits there are preserved across rebuilds.

## Using as a Dev Container

The generated `.devcontainer/devcontainer.json` works with:
- VS Code Remote Containers
- GitHub Codespaces
- Claude Code

Open the project in VS Code and select "Reopen in Container".
