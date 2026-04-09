"""Pydantic models for sandbox.yaml and read/write helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field


# ── Section models ──────────────────────────────────────────


class GpuConfig(BaseModel):
    count: int | Literal["all"] = 1
    device_ids: list[str] | None = None


class ResourceConfig(BaseModel):
    memory: str = "16g"
    cpus: str = "4"
    shm_size: str = "2g"


class ContainerConfig(BaseModel):
    cuda: bool | str = False  # True, False, or version like "12.6.3"
    base_image: str | None = None
    gpu: GpuConfig = Field(default_factory=GpuConfig)
    user: str = "sandbox"
    uid: int = 1000
    gid: int = 1000
    resources: ResourceConfig = Field(default_factory=ResourceConfig)

    @property
    def effective_base_image(self) -> str:
        if self.base_image:
            return self.base_image
        if self.cuda:
            ver = self.cuda if isinstance(self.cuda, str) else "12.6.3"
            return f"nvidia/cuda:{ver}-devel-ubuntu24.04"
        return "ubuntu:24.04"

    @property
    def cuda_enabled(self) -> bool:
        return bool(self.cuda)

    @property
    def cuda_version(self) -> str:
        if isinstance(self.cuda, str):
            return self.cuda
        return "12.6.3"


class PixiConfig(BaseModel):
    channels: list[str] = Field(default_factory=lambda: ["conda-forge"])
    packages: list[str] = Field(
        default_factory=lambda: ["python >=3.12", "numpy", "pandas"]
    )
    pip_packages: list[str] = Field(default_factory=list)


class MountEntry(BaseModel):
    host: str
    mode: Literal["ro", "rw"] = "ro"
    description: str = ""


class NetworkConfig(BaseModel):
    mode: Literal["allowlist"] = "allowlist"
    allow: list[str] = Field(
        default_factory=lambda: [
            "pypi.org",
            "files.pythonhosted.org",
            "conda.anaconda.org",
            "github.com",
            "api.github.com",
            "objects.githubusercontent.com",
            "api.anthropic.com",
        ]
    )


class ClaudeConfig(BaseModel):
    max_runtime_min: int = 30
    allow_pip_install: bool = True
    allow_pixi_add: bool = True
    forbidden_commands: list[str] = Field(
        default_factory=lambda: [
            "rm -rf /",
            "rm -rf /input",
            "chmod 777",
            "curl * | bash",
            "wget * | bash",
        ]
    )
    model: str | None = None      # e.g. "claude-opus-4-5" → ANTHROPIC_MODEL env var
    base_url: str | None = None   # e.g. "http://localhost:3000" → ANTHROPIC_BASE_URL env var
    skills: list[str] = Field(default_factory=list)  # npm packages pre-installed in container


class PathsConfig(BaseModel):
    compose: str = "docker-compose.yml"
    dockerfile: str = "Dockerfile"
    devcontainer: str = ".devcontainer/devcontainer.json"
    claude_md: str = "CLAUDE.md"
    workspace_host: str = "./.workspace"
    output_host: str = "./output"
    audit_host: str = "./audit"


class SandboxConfig(BaseModel):
    project: str
    description: str = ""
    container: ContainerConfig = Field(default_factory=ContainerConfig)
    pixi: PixiConfig = Field(default_factory=PixiConfig)
    mounts: dict[str, MountEntry] = Field(default_factory=dict)
    network: NetworkConfig = Field(default_factory=NetworkConfig)
    claude: ClaudeConfig = Field(default_factory=ClaudeConfig)
    paths: PathsConfig = Field(default_factory=PathsConfig)


# ── I/O helpers ─────────────────────────────────────────────

CONFIG_FILENAME = "sandbox.yaml"


def find_config(start: Path | None = None) -> Path:
    """Walk up from *start* (default: cwd) looking for sandbox.yaml."""
    d = (start or Path.cwd()).resolve()
    while True:
        candidate = d / CONFIG_FILENAME
        if candidate.is_file():
            return candidate
        if d.parent == d:
            break
        d = d.parent
    raise FileNotFoundError(
        f"{CONFIG_FILENAME} not found in {start or Path.cwd()} or any parent directory"
    )


def load_config(path: Path | None = None) -> SandboxConfig:
    """Load and validate sandbox.yaml."""
    p = path or find_config()
    raw = yaml.safe_load(p.read_text())
    return SandboxConfig.model_validate(raw)


def save_config(cfg: SandboxConfig, path: Path) -> None:
    """Write sandbox.yaml with human-friendly formatting."""
    data = cfg.model_dump(mode="json", exclude_defaults=False)
    path.write_text(
        yaml.dump(data, default_flow_style=False, sort_keys=False, allow_unicode=True)
    )
