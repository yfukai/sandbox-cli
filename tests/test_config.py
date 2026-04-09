"""Tests for config.py: Pydantic models and YAML I/O."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from sandbox_cli.config import (
    ClaudeConfig,
    SandboxConfig,
    load_config,
    save_config,
)


def test_minimal_config_loads_with_defaults(minimal_yaml):
    cfg = load_config(minimal_yaml)
    assert cfg.project == "test_minimal"
    assert cfg.container.cuda is False
    assert cfg.container.effective_base_image == "ubuntu:24.04"
    assert cfg.network.mode == "allowlist"
    assert "api.anthropic.com" in cfg.network.allow
    assert cfg.pixi.packages == ["python >=3.12", "numpy", "pandas"]
    assert cfg.claude.max_runtime_min == 30


def test_config_round_trip(tmp_path, minimal_cfg):
    p = tmp_path / "sandbox.yaml"
    save_config(minimal_cfg, p)
    loaded = load_config(p)
    assert loaded.project == minimal_cfg.project
    assert loaded.container.cuda == minimal_cfg.container.cuda
    assert loaded.network.allow == minimal_cfg.network.allow
    assert loaded.pixi.packages == minimal_cfg.pixi.packages


def test_cuda_true_selects_nvidia_image():
    cfg = SandboxConfig(project="gpu_project")
    cfg.container.cuda = True
    assert cfg.container.cuda_enabled is True
    assert "nvidia/cuda" in cfg.container.effective_base_image
    assert "ubuntu24.04" in cfg.container.effective_base_image


def test_cuda_version_string():
    cfg = SandboxConfig(project="gpu_project")
    cfg.container.cuda = "12.4.1"
    assert "12.4.1" in cfg.container.effective_base_image


def test_cuda_false_selects_ubuntu():
    cfg = SandboxConfig(project="cpu_project")
    assert cfg.container.cuda_enabled is False
    assert cfg.container.effective_base_image == "ubuntu:24.04"


def test_claude_model_defaults_to_none():
    cfg = ClaudeConfig()
    assert cfg.model is None
    assert cfg.base_url is None


def test_claude_skills_defaults_to_empty():
    cfg = ClaudeConfig()
    assert cfg.skills == []


def test_model_base_url_skills_round_trip(tmp_path):
    cfg = SandboxConfig(project="router_project")
    cfg.claude.model = "claude-opus-4-5"
    cfg.claude.base_url = "http://localhost:3000"
    cfg.claude.skills = ["@anthropic-ai/skill-pdf", "commit"]
    p = tmp_path / "sandbox.yaml"
    save_config(cfg, p)
    loaded = load_config(p)
    assert loaded.claude.model == "claude-opus-4-5"
    assert loaded.claude.base_url == "http://localhost:3000"
    assert loaded.claude.skills == ["@anthropic-ai/skill-pdf", "commit"]
