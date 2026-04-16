"""labbox: Manage Claude Code research sandboxes."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path
from typing import Annotated, Optional

import typer
import yaml

from .config import (
    CONFIG_FILENAME,
    ContainerConfig,
    MountEntry,
    LabboxConfig,
    find_config,
    load_config,
    save_config,
)
from .generators import generate_all
from .task import load_task

app = typer.Typer(
    name="labbox",
    help="Manage Claude Code research sandbox environments.",
    no_args_is_help=True,
)
mount_app = typer.Typer(help="Manage data mount points.")
network_app = typer.Typer(help="Manage network allowlist.")
claude_app = typer.Typer(help="Manage Claude Code router settings.")
skill_app = typer.Typer(help="Manage Claude Code skills (npm packages).")
runtime_app = typer.Typer(help="Manage container runtime (docker/podman).")
app.add_typer(mount_app, name="mount")
app.add_typer(network_app, name="network")
app.add_typer(claude_app, name="claude")
app.add_typer(skill_app, name="skill")
app.add_typer(runtime_app, name="runtime")


# ── Helpers ─────────────────────────────────────────────────


def _cfg_path() -> Path:
    try:
        return find_config()
    except FileNotFoundError:
        typer.echo("Error: labbox.yaml not found. Run 'labbox init' first.", err=True)
        raise typer.Exit(1)


def _load() -> tuple[LabboxConfig, Path]:
    p = _cfg_path()
    return load_config(p), p


def _compose_cmd(runtime: str = "docker") -> list[str]:
    """Return the base command for compose, detecting plugin vs standalone.

    Supports both docker and podman runtimes.
    """
    if runtime == "podman":
        if shutil.which("podman-compose"):
            return ["podman-compose"]
        return ["podman", "compose"]
    # docker runtime
    if shutil.which("docker-compose"):
        return ["docker-compose"]
    return ["docker", "compose"]


def _save_and_echo(cfg: LabboxConfig, path: Path) -> None:
    save_config(cfg, path)
    typer.echo(f"Updated {path}")


def _write_starter_pixi_toml(cfg: LabboxConfig, root: Path) -> Path | None:
    """Write a minimal pixi.toml if one doesn't already exist. Returns the path if written."""
    dest = root / "pixi.toml"
    if dest.exists():
        return None
    content = f"""\
[project]
name = "{cfg.project}"
channels = ["conda-forge"]
platforms = ["linux-64"]

[dependencies]
python = ">=3.12"
"""
    dest.write_text(content)
    return dest


# ── Commands ────────────────────────────────────────────────


@app.command()
def init(
    name: Annotated[str, typer.Argument(help="Project name")],
    cuda: Annotated[bool, typer.Option(help="Enable CUDA support")] = False,
    runtime: Annotated[str, typer.Option(help="Container runtime: docker or podman")] = "podman",
    directory: Annotated[Optional[str], typer.Option("--dir", "-d", help="Target directory (default: ./{name})")] = None,
):
    """Create a new labbox project with default configuration."""
    if runtime not in ("docker", "podman"):
        typer.echo(f"Error: unsupported runtime '{runtime}'. Use 'docker' or 'podman'.", err=True)
        raise typer.Exit(1)
    root = Path(directory or f"./{name}").resolve()
    if root.exists() and (root / CONFIG_FILENAME).exists():
        typer.confirm(f"{root / CONFIG_FILENAME} already exists. Overwrite?", abort=True)

    root.mkdir(parents=True, exist_ok=True)

    cfg = LabboxConfig(
        project=name,
        runtime=runtime,
        container=ContainerConfig(cuda=cuda),
    )
    cfg_path = root / CONFIG_FILENAME
    save_config(cfg, cfg_path)
    files = generate_all(cfg, root)
    starter = _write_starter_pixi_toml(cfg, root)
    if starter:
        files.append(starter)

    typer.echo(f"Initialized labbox '{name}' in {root}")
    typer.echo("Generated files:")
    for f in files:
        typer.echo(f"  {f.relative_to(root)}")
    typer.echo(f"\nNext steps:")
    typer.echo(f"  cd {root}")
    typer.echo(f"  labbox mount add /path/to/data --name my_data")
    typer.echo(f"  labbox build")
    typer.echo(f"  labbox up")


@app.command()
def build():
    """Regenerate Dockerfile, compose file, devcontainer.json, and CLAUDE.md."""
    cfg, cfg_path = _load()
    root = cfg_path.parent
    files = generate_all(cfg, root)
    if not (root / "pixi.toml").exists():
        typer.echo("Warning: pixi.toml not found — container build will fail.", err=True)
        typer.echo("  Create one manually or run 'pixi init'.", err=True)
    typer.echo("Regenerated:")
    for f in files:
        typer.echo(f"  {f.relative_to(root)}")


@app.command()
def up(
    detach: Annotated[bool, typer.Option("--detach", "-d", help="Run in background")] = False,
    build_flag: Annotated[bool, typer.Option("--build/--no-build", help="Rebuild image before starting")] = True,
):
    """Start the labbox container (wraps docker/podman compose up)."""
    cfg, cfg_path = _load()
    root = cfg_path.parent
    cmd = [*_compose_cmd(cfg.runtime), "-f", str(root / cfg.paths.compose), "up"]
    if build_flag:
        cmd.append("--build")
    if detach:
        cmd.append("-d")
    subprocess.run(cmd, cwd=str(root))


@app.command()
def down():
    """Stop the labbox container (wraps docker/podman compose down)."""
    cfg, cfg_path = _load()
    root = cfg_path.parent
    subprocess.run(
        [*_compose_cmd(cfg.runtime), "-f", str(root / cfg.paths.compose), "down"],
        cwd=str(root),
    )


@app.command()
def status():
    """Show current labbox configuration summary."""
    cfg, cfg_path = _load()
    typer.echo(f"Project:    {cfg.project}")
    typer.echo(f"Config:     {cfg_path}")
    typer.echo(f"Runtime:    {cfg.runtime}")
    typer.echo(f"CUDA:       {cfg.container.cuda_enabled}")
    typer.echo(f"Base image: {cfg.container.effective_base_image}")
    typer.echo(f"Resources:  {cfg.container.resources.memory} RAM, {cfg.container.resources.cpus} CPUs")
    typer.echo(f"Mounts:     {len(cfg.mounts)}")
    for name, entry in cfg.mounts.items():
        typer.echo(f"  {name}: {entry.host} → /input/{name} ({entry.mode})")
    typer.echo(f"Network:    {len(cfg.network.allow)} allowed domains")
    if cfg.claude.model or cfg.claude.base_url:
        typer.echo(f"Router:     model={cfg.claude.model or 'default'}, url={cfg.claude.base_url or 'default'}")
    if cfg.claude.skills:
        typer.echo(f"Skills:     {', '.join(cfg.claude.skills)}")


# ── Mount subcommands ───────────────────────────────────────


@mount_app.command("add")
def mount_add(
    host_path: Annotated[str, typer.Argument(help="Host directory path")],
    name: Annotated[str, typer.Option("--name", "-n", help="Mount name (used as /input/{name})")],
    mode: Annotated[str, typer.Option(help="Mount mode: ro or rw")] = "ro",
    description: Annotated[str, typer.Option("--desc", help="Description")] = "",
    force: Annotated[bool, typer.Option("--force", "-f", help="Skip confirmation prompts")] = False,
):
    """Add a data mount point."""
    cfg, cfg_path = _load()
    host = Path(host_path).resolve()
    if not host.exists() and not force:
        typer.confirm(f"Warning: {host} does not exist yet. Add anyway?", abort=True)
    if name in cfg.mounts and not force:
        typer.confirm(f"Mount '{name}' already exists. Overwrite?", abort=True)

    cfg.mounts[name] = MountEntry(host=str(host), mode=mode, description=description)
    _save_and_echo(cfg, cfg_path)
    typer.echo(f"Added mount: {name} ({host} → /input/{name}, {mode})")
    typer.echo("Run 'labbox build' to regenerate container config.")


@mount_app.command("rm")
def mount_rm(
    name: Annotated[str, typer.Argument(help="Mount name to remove")],
):
    """Remove a data mount point."""
    cfg, cfg_path = _load()
    if name not in cfg.mounts:
        typer.echo(f"Mount '{name}' not found.", err=True)
        raise typer.Exit(1)
    del cfg.mounts[name]
    _save_and_echo(cfg, cfg_path)
    typer.echo(f"Removed mount: {name}")
    typer.echo("Run 'labbox build' to regenerate container config.")


@mount_app.command("ls")
def mount_ls():
    """List all data mount points."""
    cfg, _ = _load()
    if not cfg.mounts:
        typer.echo("No user-defined mounts. Use 'labbox mount add' to add one.")
        return
    typer.echo(f"{'Name':<20} {'Host Path':<40} {'Container':<25} {'Mode':<4}")
    typer.echo("─" * 90)
    for name, entry in cfg.mounts.items():
        typer.echo(f"{name:<20} {entry.host:<40} /input/{name:<17} {entry.mode:<4}")


# ── Network subcommands ────────────────────────────────────


@network_app.command("add")
def network_add(
    domain: Annotated[str, typer.Argument(help="Domain to add to allowlist")],
):
    """Add a domain to the network allowlist."""
    cfg, cfg_path = _load()
    if domain in cfg.network.allow:
        typer.echo(f"'{domain}' is already in the allowlist.")
        return
    cfg.network.allow.append(domain)
    _save_and_echo(cfg, cfg_path)
    typer.echo(f"Added '{domain}' to allowlist.")
    typer.echo("Run 'labbox build' to regenerate container config.")


@network_app.command("rm")
def network_rm(
    domain: Annotated[str, typer.Argument(help="Domain to remove from allowlist")],
):
    """Remove a domain from the network allowlist."""
    cfg, cfg_path = _load()
    if domain not in cfg.network.allow:
        typer.echo(f"'{domain}' is not in the allowlist.", err=True)
        raise typer.Exit(1)
    cfg.network.allow.remove(domain)
    _save_and_echo(cfg, cfg_path)
    typer.echo(f"Removed '{domain}' from allowlist.")


@network_app.command("ls")
def network_ls():
    """List allowed domains."""
    cfg, _ = _load()
    typer.echo("Allowed domains:")
    for d in sorted(cfg.network.allow):
        typer.echo(f"  {d}")


# ── run ────────────────────────────────────────────────────


@app.command()
def run(
    task_file: Annotated[str, typer.Argument(help="Path to task.yaml")] = "task.yaml",
):
    """Run a task.yaml inside the running labbox container via Claude Code."""
    cfg, cfg_path = _load()
    root = cfg_path.parent
    task_path = Path(task_file)
    if not task_path.is_absolute():
        task_path = root / task_path
    if not task_path.exists():
        typer.echo(f"Error: task file not found: {task_path}", err=True)
        raise typer.Exit(1)

    task = load_task(task_path)

    # Validate required input mounts exist in labbox config
    missing = [inp for inp in task.inputs if inp not in cfg.mounts]
    if missing:
        typer.echo(f"Error: required input mounts not defined in labbox.yaml: {missing}", err=True)
        raise typer.Exit(1)

    timeout_min = task.max_runtime_min or cfg.claude.max_runtime_min
    typer.echo(f"Running task '{task.task_id}' (timeout: {timeout_min}m)...")

    result = subprocess.run(
        [
            *_compose_cmd(cfg.runtime),
            "-f", str(root / cfg.paths.compose),
            "exec", "labbox",
            "claude",
            "--dangerously-skip-permissions",
            "--print",
            task.prompt,
        ],
        cwd=str(root),
        timeout=timeout_min * 60,
    )

    if result.returncode != 0:
        typer.echo(f"Task '{task.task_id}' exited with code {result.returncode}.", err=True)
        raise typer.Exit(result.returncode)

    # Check expected outputs exist inside /output
    if task.outputs:
        missing_outputs = []
        for rel in task.outputs:
            host_path = root / cfg.paths.output_host / rel
            if not host_path.exists():
                missing_outputs.append(rel)
        if missing_outputs:
            typer.echo(f"Warning: expected outputs not found: {missing_outputs}", err=True)
        else:
            typer.echo(f"All {len(task.outputs)} expected output(s) present.")

    typer.echo(f"Task '{task.task_id}' completed.")


# ── Shell / logs / validate ────────────────────────────────


@app.command()
def shell():
    """Open an interactive shell inside the running labbox container."""
    cfg, cfg_path = _load()
    subprocess.run(
        [*_compose_cmd(cfg.runtime), "-f", str(cfg_path.parent / cfg.paths.compose),
         "exec", "labbox", "bash"],
        cwd=str(cfg_path.parent),
    )


@app.command()
def logs(
    proxy: Annotated[bool, typer.Option("--proxy", help="Show squid proxy access log")] = False,
    audit: Annotated[bool, typer.Option("--audit", help="Show audit log files")] = False,
    follow: Annotated[bool, typer.Option("--follow", "-f", help="Follow log output (tail -f)")] = False,
):
    """Show proxy and/or audit logs. Defaults to both if neither flag is given."""
    cfg, cfg_path = _load()
    root = cfg_path.parent
    show_proxy = proxy or (not proxy and not audit)
    show_audit = audit or (not proxy and not audit)

    if show_proxy:
        proxy_log = root / cfg.paths.audit_host / "proxy" / "access.log"
        if proxy_log.exists():
            if follow:
                subprocess.run(["tail", "-f", str(proxy_log)])
            else:
                subprocess.run(["tail", "-n", "100", str(proxy_log)])
        else:
            typer.echo(f"Proxy log not found: {proxy_log}", err=True)

    if show_audit:
        audit_dir = root / cfg.paths.audit_host
        log_files = [f for f in audit_dir.rglob("*.log") if "proxy" not in f.parts]
        if not log_files:
            typer.echo("No audit log files found.")
        else:
            for lf in sorted(log_files):
                typer.echo(f"\n─── {lf.relative_to(root)} ───")
                if follow:
                    subprocess.run(["tail", "-f", str(lf)])
                else:
                    subprocess.run(["tail", "-n", "50", str(lf)])


@app.command()
def validate():
    """Run pre-flight checks: config, mount paths, container runtime, CUDA, router URL."""
    cfg, _ = _load()
    ok = True

    # Mount host paths
    for name, entry in cfg.mounts.items():
        p = Path(entry.host)
        if not p.exists():
            typer.echo(f"  [FAIL] Mount '{name}': host path does not exist: {p}", err=True)
            ok = False
        else:
            typer.echo(f"  [ OK ] Mount '{name}': {p}")

    # Container runtime daemon
    runtime = cfg.runtime
    result = subprocess.run([runtime, "info"], capture_output=True)
    if result.returncode != 0:
        typer.echo(f"  [FAIL] {runtime} daemon is not running.", err=True)
        ok = False
    else:
        typer.echo(f"  [ OK ] {runtime} daemon is running.")

    # CUDA availability
    if cfg.container.cuda_enabled:
        result = subprocess.run(["nvidia-smi"], capture_output=True)
        if result.returncode != 0:
            typer.echo("  [FAIL] CUDA requested but nvidia-smi not available.", err=True)
            ok = False
        else:
            typer.echo("  [ OK ] nvidia-smi available.")

    # Router URL connectivity
    if cfg.claude.base_url:
        from urllib.request import urlopen
        from urllib.error import URLError
        try:
            urlopen(cfg.claude.base_url, timeout=3)
            typer.echo(f"  [ OK ] Router URL reachable: {cfg.claude.base_url}")
        except URLError:
            typer.echo(f"  [WARN] Router URL unreachable: {cfg.claude.base_url}", err=True)

    if ok:
        typer.echo("\nAll checks passed.")
    else:
        typer.echo("\nSome checks failed.", err=True)
        raise typer.Exit(1)


# ── Claude router subcommands ───────────────────────────────


@claude_app.command("set-model")
def claude_set_model(
    model: Annotated[str, typer.Argument(help="Model ID, e.g. claude-opus-4-5")],
):
    """Set the Claude model (writes ANTHROPIC_MODEL into the container environment)."""
    cfg, cfg_path = _load()
    cfg.claude.model = model
    _save_and_echo(cfg, cfg_path)
    typer.echo(f"Set model: {model}")
    typer.echo("Run 'labbox build' to regenerate container config.")


@claude_app.command("set-url")
def claude_set_url(
    url: Annotated[str, typer.Argument(help="Router base URL, e.g. http://localhost:3000")],
):
    """Set the Claude base URL (writes ANTHROPIC_BASE_URL into the container environment)."""
    from urllib.parse import urlparse
    cfg, cfg_path = _load()
    cfg.claude.base_url = url
    _save_and_echo(cfg, cfg_path)
    typer.echo(f"Set base URL: {url}")
    host = urlparse(url).hostname
    if host and host not in ("localhost", "127.0.0.1") and host not in cfg.network.allow:
        typer.echo(
            f"Warning: '{host}' is not in the network allowlist. "
            f"Run: labbox network add {host}",
            err=True,
        )
    typer.echo("Run 'labbox build' to regenerate container config.")


@claude_app.command("clear-model")
def claude_clear_model():
    """Remove the custom model override (revert to Claude Code default)."""
    cfg, cfg_path = _load()
    cfg.claude.model = None
    _save_and_echo(cfg, cfg_path)
    typer.echo("Cleared model override.")


@claude_app.command("clear-url")
def claude_clear_url():
    """Remove the custom base URL override (revert to default Anthropic API)."""
    cfg, cfg_path = _load()
    cfg.claude.base_url = None
    _save_and_echo(cfg, cfg_path)
    typer.echo("Cleared base URL override.")


@claude_app.command("show")
def claude_show():
    """Show current Claude router settings."""
    cfg, _ = _load()
    typer.echo(f"Model:    {cfg.claude.model or '(default)'}")
    typer.echo(f"Base URL: {cfg.claude.base_url or '(default: api.anthropic.com)'}")


# ── Skill subcommands ───────────────────────────────────────


@skill_app.command("enable")
def skill_enable(
    package: Annotated[str, typer.Argument(help="npm package name, e.g. @anthropic-ai/skill-pdf")],
):
    """Enable a Claude Code skill (pre-installs npm package in the container image)."""
    cfg, cfg_path = _load()
    if package in cfg.claude.skills:
        typer.echo(f"'{package}' is already enabled.")
        return
    cfg.claude.skills.append(package)
    _save_and_echo(cfg, cfg_path)
    typer.echo(f"Enabled skill: {package}")
    typer.echo("Note: skills are installed during image build using the host network — no labbox allowlist entry needed.")
    typer.echo("Run 'labbox build' to regenerate Dockerfile, then rebuild the image.")


@skill_app.command("disable")
def skill_disable(
    package: Annotated[str, typer.Argument(help="npm package name to disable")],
):
    """Disable a Claude Code skill."""
    cfg, cfg_path = _load()
    if package not in cfg.claude.skills:
        typer.echo(f"'{package}' is not enabled.", err=True)
        raise typer.Exit(1)
    cfg.claude.skills.remove(package)
    _save_and_echo(cfg, cfg_path)
    typer.echo(f"Disabled skill: {package}")
    typer.echo("Run 'labbox build' to regenerate Dockerfile, then rebuild the image.")


@skill_app.command("ls")
def skill_ls():
    """List enabled Claude Code skills."""
    cfg, _ = _load()
    if not cfg.claude.skills:
        typer.echo("No skills enabled. Use 'labbox skill enable <package>' to add one.")
        return
    typer.echo("Enabled skills:")
    for s in cfg.claude.skills:
        typer.echo(f"  {s}")


# ── Runtime subcommands ────────────────────────────────────


@runtime_app.command("set")
def runtime_set(
    runtime: Annotated[str, typer.Argument(help="Container runtime: docker or podman")],
):
    """Switch the container runtime between docker and podman."""
    if runtime not in ("docker", "podman"):
        typer.echo(f"Error: unsupported runtime '{runtime}'. Use 'docker' or 'podman'.", err=True)
        raise typer.Exit(1)
    cfg, cfg_path = _load()
    cfg.runtime = runtime
    _save_and_echo(cfg, cfg_path)
    typer.echo(f"Runtime set to: {runtime}")
    typer.echo("Run 'labbox build' to regenerate container config.")


@runtime_app.command("show")
def runtime_show():
    """Show the current container runtime."""
    cfg, _ = _load()
    typer.echo(f"Runtime: {cfg.runtime}")


# ── Entry point ─────────────────────────────────────────────

def main():
    app()
