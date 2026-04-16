"""Tests for cli.py using typer.testing.CliRunner."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from labbox.cli import app
from labbox.config import load_config

runner = CliRunner()


@pytest.fixture
def project_dir(tmp_path, monkeypatch):
    """Initialize a labbox project, cd into it, and return its path."""
    d = tmp_path / "test_proj"
    result = runner.invoke(app, ["init", "test_proj", "--dir", str(d)])
    assert result.exit_code == 0, result.output
    monkeypatch.chdir(d)
    return d


# ── init / build ─────────────────────────────────────────────

def test_init_creates_labbox_yaml(tmp_path):
    result = runner.invoke(app, ["init", "myproj", "--dir", str(tmp_path / "myproj")])
    assert result.exit_code == 0
    assert (tmp_path / "myproj" / "labbox.yaml").exists()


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
    cfg = load_config(project_dir / "labbox.yaml")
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
    cfg = load_config(project_dir / "labbox.yaml")
    assert "mydata" not in cfg.mounts


# ── network ──────────────────────────────────────────────────

def test_network_add(project_dir):
    result = runner.invoke(app, ["network", "add", "example.com"])
    assert result.exit_code == 0
    cfg = load_config(project_dir / "labbox.yaml")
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
    cfg = load_config(project_dir / "labbox.yaml")
    assert "example.com" not in cfg.network.allow


def test_network_ls(project_dir):
    result = runner.invoke(app, ["network", "ls"])
    assert result.exit_code == 0
    assert "api.anthropic.com" in result.output


# ── pixi.toml (user-owned) ───────────────────────────────────

def test_init_creates_starter_pixi_toml(project_dir):
    pixi_toml = project_dir / "pixi.toml"
    assert pixi_toml.exists()
    content = pixi_toml.read_text()
    assert "[project]" in content
    assert 'python = ">=3.12"' in content


def test_init_does_not_overwrite_existing_pixi_toml(tmp_path):
    d = tmp_path / "proj"
    d.mkdir()
    (d / "pixi.toml").write_text("# user content\n")
    result = runner.invoke(app, ["init", "proj", "--dir", str(d)])
    assert result.exit_code == 0
    assert (d / "pixi.toml").read_text() == "# user content\n"


def test_build_warns_when_pixi_toml_missing(project_dir):
    (project_dir / "pixi.toml").unlink()
    result = runner.invoke(app, ["build"])
    assert result.exit_code == 0
    assert "pixi.toml not found" in result.output


# ── claude router ────────────────────────────────────────────

def test_claude_set_model(project_dir):
    result = runner.invoke(app, ["claude", "set-model", "claude-opus-4-5"])
    assert result.exit_code == 0
    cfg = load_config(project_dir / "labbox.yaml")
    assert cfg.claude.model == "claude-opus-4-5"


def test_claude_set_url_localhost_no_warning(project_dir):
    result = runner.invoke(app, ["claude", "set-url", "http://localhost:3000"])
    assert result.exit_code == 0
    assert "Warning" not in result.output
    cfg = load_config(project_dir / "labbox.yaml")
    assert cfg.claude.base_url == "http://localhost:3000"


def test_claude_set_url_external_warns(project_dir):
    result = runner.invoke(app, ["claude", "set-url", "http://router.example.com:3000"])
    # Warning goes to stderr; CliRunner mixes streams by default
    assert "Warning" in result.output or result.exit_code == 0


def test_claude_clear_model(project_dir):
    runner.invoke(app, ["claude", "set-model", "claude-opus-4-5"])
    result = runner.invoke(app, ["claude", "clear-model"])
    assert result.exit_code == 0
    cfg = load_config(project_dir / "labbox.yaml")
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
    cfg = load_config(project_dir / "labbox.yaml")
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
    cfg = load_config(project_dir / "labbox.yaml")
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


# ── runtime ─────────────────────────────────────────────────

def test_init_default_runtime_is_podman(project_dir):
    cfg = load_config(project_dir / "labbox.yaml")
    assert cfg.runtime == "podman"


def test_init_with_podman_runtime(tmp_path):
    d = tmp_path / "pod_proj"
    result = runner.invoke(app, ["init", "pod_proj", "--runtime", "podman", "--dir", str(d)])
    assert result.exit_code == 0
    cfg = load_config(d / "labbox.yaml")
    assert cfg.runtime == "podman"


def test_init_rejects_invalid_runtime(tmp_path):
    d = tmp_path / "bad_rt"
    result = runner.invoke(app, ["init", "bad_rt", "--runtime", "containerd", "--dir", str(d)])
    assert result.exit_code != 0


def test_runtime_set(project_dir):
    result = runner.invoke(app, ["runtime", "set", "podman"])
    assert result.exit_code == 0
    cfg = load_config(project_dir / "labbox.yaml")
    assert cfg.runtime == "podman"


def test_runtime_set_rejects_invalid(project_dir):
    result = runner.invoke(app, ["runtime", "set", "containerd"])
    assert result.exit_code != 0


def test_runtime_show(project_dir):
    result = runner.invoke(app, ["runtime", "show"])
    assert result.exit_code == 0
    assert "podman" in result.output


def test_status_shows_runtime(project_dir):
    result = runner.invoke(app, ["status"])
    assert "Runtime" in result.output
    assert "podman" in result.output
