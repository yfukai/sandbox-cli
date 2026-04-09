"""Generate Dockerfile, docker-compose.yml, devcontainer.json, CLAUDE.md from SandboxConfig."""

from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from .config import SandboxConfig

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"


def _env() -> Environment:
    return Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        keep_trailing_newline=True,
        trim_blocks=True,
        lstrip_blocks=True,
    )


def _template_vars(cfg: SandboxConfig) -> dict:
    """Build the common variable dict passed to every template."""
    # Resolve user-defined mount container paths
    mount_list = []
    for name, entry in cfg.mounts.items():
        mount_list.append(
            {
                "name": name,
                "host": entry.host,
                "container": f"/input/{name}",
                "mode": entry.mode,
                "description": entry.description,
            }
        )

    return {
        "project": cfg.project,
        "description": cfg.description,
        "container": cfg.container,
        "base_image": cfg.container.effective_base_image,
        "cuda_enabled": cfg.container.cuda_enabled,
        "pixi": cfg.pixi,
        "mounts": mount_list,
        "network": cfg.network,
        "claude": cfg.claude,
        "paths": cfg.paths,
    }


def render_dockerfile(cfg: SandboxConfig) -> str:
    return _env().get_template("Dockerfile.j2").render(**_template_vars(cfg))


def render_compose(cfg: SandboxConfig) -> str:
    return _env().get_template("docker-compose.j2").render(**_template_vars(cfg))


def render_squid_conf(cfg: SandboxConfig) -> str:
    return _env().get_template("squid.conf.j2").render(**_template_vars(cfg))


def render_devcontainer(cfg: SandboxConfig) -> str:
    return _env().get_template("devcontainer.json.j2").render(**_template_vars(cfg))


def render_claude_md(cfg: SandboxConfig) -> str:
    return _env().get_template("CLAUDE.md.j2").render(**_template_vars(cfg))


def generate_all(cfg: SandboxConfig, root: Path) -> list[Path]:
    """Render all files and write them under *root*. Returns paths written."""
    outputs: list[Path] = []

    pairs = [
        (cfg.paths.dockerfile, render_dockerfile),
        (cfg.paths.compose, render_compose),
        ("squid.conf", render_squid_conf),
        (cfg.paths.devcontainer, render_devcontainer),
        (cfg.paths.claude_md, render_claude_md),
    ]
    for rel, renderer in pairs:
        dest = root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(renderer(cfg))
        outputs.append(dest)

    # .gitignore — only write if it doesn't already exist
    gitignore = root / ".gitignore"
    if not gitignore.exists():
        gitignore.write_text(
            "# sandbox-cli generated directories\n"
            ".workspace/\n"
            "output/\n"
            "audit/\n"
            "__pycache__/\n"
            "*.pyc\n"
            ".pixi/\n"
            "pixi.lock\n"
        )
        outputs.append(gitignore)

    # Ensure host-side directories for built-in mounts exist
    for d in (cfg.paths.workspace_host, cfg.paths.output_host, cfg.paths.audit_host):
        (root / d).mkdir(parents=True, exist_ok=True)
    # Proxy log directory
    (root / cfg.paths.audit_host / "proxy").mkdir(parents=True, exist_ok=True)

    return outputs
