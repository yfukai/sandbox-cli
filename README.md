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

# 4. Add packages
sandbox pixi add scikit-image
sandbox pixi add aicsimageio
sandbox pixi add "llm>=0.19" --pip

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
| `sandbox pixi add <pkg>` | Add conda package |
| `sandbox pixi add <pkg> --pip` | Add pip package |
| `sandbox pixi rm <pkg>` | Remove package |
| `sandbox pixi ls` | List packages |

## Directory Layout (inside container)

```
/workspace     (RW)  Working directory — scripts, pixi env, intermediate files
/output        (RW)  Final deliverables — results, figures, reports
/audit         (RW)  Execution logs — append only
/input/{name}  (RO)  User-defined data mounts
```

## Configuration

All settings live in `sandbox.yaml`. The CLI modifies this file and
regenerates container configuration from it. See the generated file
for all available options.

## Using as a Dev Container

The generated `.devcontainer/devcontainer.json` works with:
- VS Code Remote Containers
- GitHub Codespaces
- Claude Code

Open the project in VS Code and select "Reopen in Container".
