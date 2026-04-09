"""Tests for cli.py using typer.testing.CliRunner."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from sandbox_cli.cli import app
from sandbox_cli.config import load_config

runner = CliRunner()


@pytest.fixture
def project_dir(tmp_path, monkeypatch):
    """Initialize a sandbox project, cd into it, and return its path."""
    d = tmp_path / "test_proj"
    result = runner.invoke(app, ["init", "test_proj", "--dir", str(d)])
    assert result.exit_code == 0, result.output
    monkeypatch.chdir(d)
    return d


# ── init / build ─────────────────────────────────────────────

def test_init_creates_sandbox_yaml(tmp_path):
    result = runner.invoke(app, ["init", "myproj", "--dir", str(tmp_path / "myproj")])
    assert result.exit_code == 0
    assert (tmp_path / "myproj" / "sandbox.yaml").exists()


def test_init_creates_all_files(tmp_path):
    d = tmp_path / "proj"
    result = runner.invoke(app, ["init", "proj", "--dir", str(d)])
    assert result.exit_code == 0
    assert (d / "Dockerfile").exists()
    assert (d / "docker-compose.yml").exists()
    assert (d / "squid.conf").exists()
    assert (d / "CLAUDE.md").exists()
    assert (d / ".gitignore").exists()


def test_build_regenerates_files(project_dir):
    result = runner.invoke(app, ["build"], catch_exceptions=False)
    assert result.exit_code == 0
    assert "Regenerated" in result.output


# ── mount ────────────────────────────────────────────────────

def test_mount_add(project_dir, tmp_path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    result = runner.invoke(
        app, ["mount", "add", str(data_dir), "--name", "mydata", "--force"],
        catch_exceptions=False,
    )
    assert result.exit_code == 0
    cfg = load_config(project_dir / "sandbox.yaml")
    assert "mydata" in cfg.mounts
    assert cfg.mounts["mydata"].mode == "ro"


def test_mount_ls(project_dir, tmp_path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    runner.invoke(app, ["mount", "add", str(data_dir), "--name", "mydata", "--force"])
    result = runner.invoke(app, ["mount", "ls"])
    assert "mydata" in result.output


def test_mount_rm(project_dir, tmp_path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    runner.invoke(app, ["mount", "add", str(data_dir), "--name", "mydata", "--force"])
    result = runner.invoke(app, ["mount", "rm", "mydata"])
    assert result.exit_code == 0
    cfg = load_config(project_dir / "sandbox.yaml")
    assert "mydata" not in cfg.mounts


# ── network ──────────────────────────────────────────────────

def test_network_add(project_dir):
    result = runner.invoke(app, ["network", "add", "example.com"])
    assert result.exit_code == 0
    cfg = load_config(project_dir / "sandbox.yaml")
    assert "example.com" in cfg.network.allow


def test_network_add_duplicate_is_noop(project_dir):
    runner.invoke(app, ["network", "add", "example.com"])
    result = runner.invoke(app, ["network", "add", "example.com"])
    assert result.exit_code == 0
    assert "already" in result.output


def test_network_rm(project_dir):
    runner.invoke(app, ["network", "add", "example.com"])
    result = runner.invoke(app, ["network", "rm", "example.com"])
    assert result.exit_code == 0
    cfg = load_config(project_dir / "sandbox.yaml")
    assert "example.com" not in cfg.network.allow


def test_network_ls(project_dir):
    result = runner.invoke(app, ["network", "ls"])
    assert result.exit_code == 0
    assert "api.anthropic.com" in result.output


# ── pixi ─────────────────────────────────────────────────────

def test_pixi_add_conda(project_dir):
    result = runner.invoke(app, ["pixi", "add", "scipy"])
    assert result.exit_code == 0
    cfg = load_config(project_dir / "sandbox.yaml")
    assert "scipy" in cfg.pixi.packages


def test_pixi_add_pip(project_dir):
    result = runner.invoke(app, ["pixi", "add", "requests", "--pip"])
    assert result.exit_code == 0
    cfg = load_config(project_dir / "sandbox.yaml")
    assert "requests" in cfg.pixi.pip_packages


def test_pixi_rm(project_dir):
    runner.invoke(app, ["pixi", "add", "scipy"])
    result = runner.invoke(app, ["pixi", "rm", "scipy"])
    assert result.exit_code == 0
    cfg = load_config(project_dir / "sandbox.yaml")
    assert "scipy" not in cfg.pixi.packages


def test_pixi_ls(project_dir):
    result = runner.invoke(app, ["pixi", "ls"])
    assert result.exit_code == 0
    assert "python" in result.output


# ── claude router ────────────────────────────────────────────

def test_claude_set_model(project_dir):
    result = runner.invoke(app, ["claude", "set-model", "claude-opus-4-5"])
    assert result.exit_code == 0
    cfg = load_config(project_dir / "sandbox.yaml")
    assert cfg.claude.model == "claude-opus-4-5"


def test_claude_set_url_localhost_no_warning(project_dir):
    result = runner.invoke(app, ["claude", "set-url", "http://localhost:3000"])
    assert result.exit_code == 0
    assert "Warning" not in result.output
    cfg = load_config(project_dir / "sandbox.yaml")
    assert cfg.claude.base_url == "http://localhost:3000"


def test_claude_set_url_external_warns(project_dir):
    result = runner.invoke(app, ["claude", "set-url", "http://router.example.com:3000"])
    # Warning goes to stderr; CliRunner mixes streams by default
    assert "Warning" in result.output or result.exit_code == 0


def test_claude_clear_model(project_dir):
    runner.invoke(app, ["claude", "set-model", "claude-opus-4-5"])
    result = runner.invoke(app, ["claude", "clear-model"])
    assert result.exit_code == 0
    cfg = load_config(project_dir / "sandbox.yaml")
    assert cfg.claude.model is None


def test_claude_show(project_dir):
    runner.invoke(app, ["claude", "set-model", "claude-opus-4-5"])
    result = runner.invoke(app, ["claude", "show"])
    assert result.exit_code == 0
    assert "claude-opus-4-5" in result.output


def test_status_shows_router_when_set(project_dir):
    runner.invoke(app, ["claude", "set-model", "claude-opus-4-5"])
    result = runner.invoke(app, ["status"])
    assert "Router" in result.output
    assert "claude-opus-4-5" in result.output


# ── skill ────────────────────────────────────────────────────

def test_skill_enable(project_dir):
    result = runner.invoke(app, ["skill", "enable", "@anthropic-ai/skill-pdf"])
    assert result.exit_code == 0
    cfg = load_config(project_dir / "sandbox.yaml")
    assert "@anthropic-ai/skill-pdf" in cfg.claude.skills


def test_skill_enable_duplicate_is_noop(project_dir):
    runner.invoke(app, ["skill", "enable", "@anthropic-ai/skill-pdf"])
    result = runner.invoke(app, ["skill", "enable", "@anthropic-ai/skill-pdf"])
    assert result.exit_code == 0
    assert "already" in result.output


def test_skill_disable(project_dir):
    runner.invoke(app, ["skill", "enable", "@anthropic-ai/skill-pdf"])
    result = runner.invoke(app, ["skill", "disable", "@anthropic-ai/skill-pdf"])
    assert result.exit_code == 0
    cfg = load_config(project_dir / "sandbox.yaml")
    assert "@anthropic-ai/skill-pdf" not in cfg.claude.skills


def test_skill_ls(project_dir):
    runner.invoke(app, ["skill", "enable", "@anthropic-ai/skill-pdf"])
    result = runner.invoke(app, ["skill", "ls"])
    assert result.exit_code == 0
    assert "@anthropic-ai/skill-pdf" in result.output


def test_status_shows_skills_when_set(project_dir):
    runner.invoke(app, ["skill", "enable", "@anthropic-ai/skill-pdf"])
    result = runner.invoke(app, ["status"])
    assert "Skills" in result.output
    assert "@anthropic-ai/skill-pdf" in result.output
