# Plan: sandbox run / shell / logs / validate Commands

## Status: COMPLETED

## sandbox shell

Shorthand for `docker compose exec sandbox bash`.

```python
@app.command()
def shell():
    """Open an interactive shell inside the running sandbox container."""
    cfg, cfg_path = _load()
    subprocess.run(
        ["docker", "compose", "-f", str(cfg_path.parent / cfg.paths.compose),
         "exec", "sandbox", "bash"],
        cwd=str(cfg_path.parent),
    )
```

No config changes needed.

## sandbox logs

Show proxy access logs and audit logs.

```bash
sandbox logs             # show both
sandbox logs --proxy     # proxy access log only
sandbox logs --audit     # audit/ directory only
sandbox logs --follow    # tail -f
```

Implementation: `docker compose exec proxy tail /var/log/squid/access.log` for proxy logs, `tail` on `audit/` files for audit logs.

## sandbox run \<task_yaml\>

Execute a task definition inside the running container.

### TaskConfig Pydantic model (new file: `src/sandbox_cli/task.py`)

```python
class TaskConfig(BaseModel):
    task_id: str
    description: str = ""
    inputs: list[str] = []           # required mount names
    outputs: list[str] = []          # expected output paths
    prompt: str                      # task description for Claude Code
    max_runtime_min: int | None = None  # override sandbox default
```

### Implementation
1. Load and validate `task.yaml`
2. Check all `inputs` mount names exist in `sandbox.yaml`
3. `docker compose exec sandbox claude --prompt "..."` with timeout from `max_runtime_min`
4. Verify expected `outputs` exist after completion

## sandbox validate

Pre-flight checks before running.

```bash
sandbox validate
```

Checks:
- `sandbox.yaml` parses cleanly (already done by `_load()`)
- All `mounts[*].host` paths exist on the host filesystem
- Docker daemon is running (`docker info`)
- If `cuda: true` → `nvidia-smi` is available
- If `claude.base_url` is set → check connectivity to the router URL

## .gitignore generation

Add to `generate_all()` or emit during `sandbox init`:

```gitignore
# sandbox-cli generated
.workspace/
output/
audit/
__pycache__/
*.pyc
.pixi/
pixi.lock
```

## Implementation Notes

- `sandbox shell` and `sandbox logs` require the containers to be running; add a helpful error if not.
- `sandbox run` needs a decision on how to pass the Claude Code prompt — likely `claude --print` or `claude --dangerously-skip-permissions` depending on use case. Discuss with user before implementing.
