"""sandbox-cli: Manage Claude Code research sandboxes."""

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
    PixiConfig,
    SandboxConfig,
    find_config,
    load_config,
    save_config,
)
from .generators import generate_all

app = typer.Typer(
    name="sandbox",
    help="Manage Claude Code research sandbox environments.",
    no_args_is_help=True,
)
mount_app = typer.Typer(help="Manage data mount points.")
network_app = typer.Typer(help="Manage network allowlist.")
pixi_app = typer.Typer(help="Manage pixi packages in sandbox.yaml.")
app.add_typer(mount_app, name="mount")
app.add_typer(network_app, name="network")
app.add_typer(pixi_app, name="pixi")


# ── Helpers ─────────────────────────────────────────────────


def _cfg_path() -> Path:
    try:
        return find_config()
    except FileNotFoundError:
        typer.echo("Error: sandbox.yaml not found. Run 'sandbox init' first.", err=True)
        raise typer.Exit(1)


def _load() -> tuple[SandboxConfig, Path]:
    p = _cfg_path()
    return load_config(p), p


def _save_and_echo(cfg: SandboxConfig, path: Path) -> None:
    save_config(cfg, path)
    typer.echo(f"Updated {path}")


def _parse_pixi_spec(spec: str) -> tuple[str, str]:
    """Parse 'package >=1.0' into ('package', '">=1.0"') or ('package', '"*"')."""
    import re
    match = re.match(r'^([a-zA-Z0-9_-]+)\s*(.*)', spec)
    if not match:
        return spec.strip(), '"*"'
    name = match.group(1)
    version = match.group(2).strip()
    if version:
        return name, f'"{version}"'
    return name, '"*"'


def _generate_pixi_toml(cfg: SandboxConfig, root: Path) -> Path:
    """Generate pixi.toml from sandbox.yaml pixi section."""
    channels = "\n".join(f'  "{ch}",' for ch in cfg.pixi.channels)
    deps = "\n".join(
        f'{name} = {ver}' for name, ver in
        (_parse_pixi_spec(pkg) for pkg in cfg.pixi.packages)
    )
    pip_deps = ""
    if cfg.pixi.pip_packages:
        pip_deps = "\n[pypi-dependencies]\n" + "\n".join(
            f'{name} = {ver}' for name, ver in
            (_parse_pixi_spec(pkg) for pkg in cfg.pixi.pip_packages)
        )

    content = f"""\
[project]
name = "{cfg.project}"
channels = [
{channels}
]
platforms = ["linux-64"]

[dependencies]
{deps}
{pip_deps}
"""
    dest = root / "pixi.toml"
    dest.write_text(content)
    return dest


# ── Commands ────────────────────────────────────────────────


@app.command()
def init(
    name: Annotated[str, typer.Argument(help="Project name")],
    cuda: Annotated[bool, typer.Option(help="Enable CUDA support")] = False,
    directory: Annotated[Optional[str], typer.Option("--dir", "-d", help="Target directory (default: ./{name})")] = None,
):
    """Create a new sandbox project with default configuration."""
    root = Path(directory or f"./{name}").resolve()
    if root.exists() and (root / CONFIG_FILENAME).exists():
        typer.confirm(f"{root / CONFIG_FILENAME} already exists. Overwrite?", abort=True)

    root.mkdir(parents=True, exist_ok=True)

    cfg = SandboxConfig(
        project=name,
        container=ContainerConfig(cuda=cuda),
        pixi=PixiConfig(),
    )
    cfg_path = root / CONFIG_FILENAME
    save_config(cfg, cfg_path)
    _generate_pixi_toml(cfg, root)
    files = generate_all(cfg, root)

    typer.echo(f"Initialized sandbox '{name}' in {root}")
    typer.echo("Generated files:")
    for f in files:
        typer.echo(f"  {f.relative_to(root)}")
    typer.echo(f"\nNext steps:")
    typer.echo(f"  cd {root}")
    typer.echo(f"  sandbox mount add /path/to/data --name my_data")
    typer.echo(f"  sandbox build")
    typer.echo(f"  sandbox up")


@app.command()
def build():
    """Regenerate Dockerfile, docker-compose.yml, devcontainer.json, and CLAUDE.md."""
    cfg, cfg_path = _load()
    root = cfg_path.parent
    _generate_pixi_toml(cfg, root)
    files = generate_all(cfg, root)
    typer.echo("Regenerated:")
    for f in files:
        typer.echo(f"  {f.relative_to(root)}")


@app.command()
def up(
    detach: Annotated[bool, typer.Option("--detach", "-d", help="Run in background")] = False,
    build_flag: Annotated[bool, typer.Option("--build", help="Rebuild image before starting")] = True,
):
    """Start the sandbox container (wraps docker compose up)."""
    cfg, cfg_path = _load()
    root = cfg_path.parent
    cmd = ["docker", "compose", "-f", str(root / cfg.paths.compose), "up"]
    if build_flag:
        cmd.append("--build")
    if detach:
        cmd.append("-d")
    subprocess.run(cmd, cwd=str(root))


@app.command()
def down():
    """Stop the sandbox container (wraps docker compose down)."""
    cfg, cfg_path = _load()
    root = cfg_path.parent
    subprocess.run(
        ["docker", "compose", "-f", str(root / cfg.paths.compose), "down"],
        cwd=str(root),
    )


@app.command()
def status():
    """Show current sandbox configuration summary."""
    cfg, cfg_path = _load()
    typer.echo(f"Project:    {cfg.project}")
    typer.echo(f"Config:     {cfg_path}")
    typer.echo(f"CUDA:       {cfg.container.cuda_enabled}")
    typer.echo(f"Base image: {cfg.container.effective_base_image}")
    typer.echo(f"Resources:  {cfg.container.resources.memory} RAM, {cfg.container.resources.cpus} CPUs")
    typer.echo(f"Mounts:     {len(cfg.mounts)}")
    for name, entry in cfg.mounts.items():
        typer.echo(f"  {name}: {entry.host} → /input/{name} ({entry.mode})")
    typer.echo(f"Network:    {len(cfg.network.allow)} allowed domains")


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
    typer.echo("Run 'sandbox build' to regenerate container config.")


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
    typer.echo("Run 'sandbox build' to regenerate container config.")


@mount_app.command("ls")
def mount_ls():
    """List all data mount points."""
    cfg, _ = _load()
    if not cfg.mounts:
        typer.echo("No user-defined mounts. Use 'sandbox mount add' to add one.")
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
    typer.echo("Run 'sandbox build' to regenerate container config.")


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


# ── Pixi subcommands ───────────────────────────────────────


@pixi_app.command("add")
def pixi_add(
    package: Annotated[str, typer.Argument(help="Package spec to add (e.g. 'scikit-image' or 'pytorch >=2.0')")],
    pip: Annotated[bool, typer.Option("--pip", help="Add as pip/pypi dependency")] = False,
):
    """Add a package to the pixi configuration."""
    cfg, cfg_path = _load()
    target = cfg.pixi.pip_packages if pip else cfg.pixi.packages
    if package in target:
        typer.echo(f"'{package}' is already listed.")
        return
    target.append(package)
    _save_and_echo(cfg, cfg_path)
    typer.echo(f"Added '{package}' to {'pip' if pip else 'conda'} packages.")
    typer.echo("Run 'sandbox build' to regenerate container config.")


@pixi_app.command("rm")
def pixi_rm(
    package: Annotated[str, typer.Argument(help="Package to remove")],
):
    """Remove a package from pixi configuration."""
    cfg, cfg_path = _load()
    removed = False
    if package in cfg.pixi.packages:
        cfg.pixi.packages.remove(package)
        removed = True
    if package in cfg.pixi.pip_packages:
        cfg.pixi.pip_packages.remove(package)
        removed = True
    if not removed:
        typer.echo(f"'{package}' not found in packages.", err=True)
        raise typer.Exit(1)
    _save_and_echo(cfg, cfg_path)
    typer.echo(f"Removed '{package}'.")


@pixi_app.command("ls")
def pixi_ls():
    """List configured packages."""
    cfg, _ = _load()
    typer.echo("Conda packages:")
    for p in cfg.pixi.packages:
        typer.echo(f"  {p}")
    if cfg.pixi.pip_packages:
        typer.echo("Pip packages:")
        for p in cfg.pixi.pip_packages:
            typer.echo(f"  {p}")


# ── Entry point ─────────────────────────────────────────────

def main():
    app()
