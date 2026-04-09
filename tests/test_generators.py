"""Tests for generators.py: Jinja2 template rendering."""

from __future__ import annotations

import json
import re

import pytest

from sandbox_cli.config import MountEntry, SandboxConfig
from sandbox_cli.generators import (
    generate_all,
    render_claude_md,
    render_compose,
    render_devcontainer,
    render_dockerfile,
    render_squid_conf,
)


@pytest.fixture
def cfg_with_router():
    cfg = SandboxConfig(project="router_test")
    cfg.claude.model = "claude-opus-4-5"
    cfg.claude.base_url = "http://localhost:3000"
    return cfg


@pytest.fixture
def cfg_with_skills():
    cfg = SandboxConfig(project="skill_test")
    cfg.claude.skills = ["@anthropic-ai/skill-pdf", "commit"]
    return cfg


@pytest.fixture
def cfg_with_cuda():
    cfg = SandboxConfig(project="cuda_test")
    cfg.container.cuda = True
    return cfg


# ── Dockerfile ──────────────────────────────────────────────

def test_dockerfile_non_cuda_base_image(minimal_cfg):
    out = render_dockerfile(minimal_cfg)
    assert "FROM ubuntu:24.04" in out


def test_dockerfile_cuda_base_image(cfg_with_cuda):
    out = render_dockerfile(cfg_with_cuda)
    assert "FROM nvidia/cuda:" in out


def test_dockerfile_no_npm_without_skills(minimal_cfg):
    out = render_dockerfile(minimal_cfg)
    assert "npm install" not in out
    assert "nodejs" not in out


def test_dockerfile_npm_install_with_skills(cfg_with_skills):
    out = render_dockerfile(cfg_with_skills)
    assert "nodejs" in out
    assert "npm install -g" in out
    assert "@anthropic-ai/skill-pdf" in out
    assert "commit" in out


def test_dockerfile_skills_no_trailing_backslash_on_last(cfg_with_skills):
    out = render_dockerfile(cfg_with_skills)
    lines = out.splitlines()
    # Find the last skill line and ensure it does not end with backslash
    skill_lines = [l for l in lines if "commit" in l or "@anthropic-ai/skill-pdf" in l]
    assert skill_lines, "Expected skill lines in Dockerfile"
    last_skill_line = skill_lines[-1].rstrip()
    assert not last_skill_line.endswith("\\"), f"Last skill line has trailing backslash: {last_skill_line!r}"


# ── docker-compose.yml ──────────────────────────────────────

def test_compose_no_anthropic_vars_by_default(minimal_cfg):
    out = render_compose(minimal_cfg)
    assert "ANTHROPIC_MODEL" not in out
    assert "ANTHROPIC_BASE_URL" not in out


def test_compose_anthropic_model_when_set(cfg_with_router):
    out = render_compose(cfg_with_router)
    assert "ANTHROPIC_MODEL=claude-opus-4-5" in out


def test_compose_anthropic_base_url_when_set(cfg_with_router):
    out = render_compose(cfg_with_router)
    assert "ANTHROPIC_BASE_URL=http://localhost:3000" in out


def test_compose_no_nvidia_without_cuda(minimal_cfg):
    out = render_compose(minimal_cfg)
    assert "nvidia" not in out


def test_compose_nvidia_with_cuda(cfg_with_cuda):
    out = render_compose(cfg_with_cuda)
    assert "nvidia" in out


# ── squid.conf ──────────────────────────────────────────────

def test_squid_contains_all_allowed_domains(minimal_cfg):
    out = render_squid_conf(minimal_cfg)
    for domain in minimal_cfg.network.allow:
        assert domain in out


def test_squid_no_trailing_backslash_after_last_domain(minimal_cfg):
    out = render_squid_conf(minimal_cfg)
    # Find the ACL block lines
    acl_lines = []
    in_acl = False
    for line in out.splitlines():
        if line.startswith("acl allowed_domains"):
            in_acl = True
        if in_acl:
            acl_lines.append(line)
            # ACL block ends at first blank line or non-continuation line
            if in_acl and not line.endswith("\\") and not line.startswith("acl"):
                break
    # Last domain line must not end with backslash
    domain_lines = [l for l in acl_lines if any(d in l for d in minimal_cfg.network.allow)]
    assert domain_lines, "No domain lines found in squid ACL"
    last = domain_lines[-1].rstrip()
    assert not last.endswith("\\"), f"Last ACL line has trailing backslash: {last!r}"


# ── devcontainer.json ───────────────────────────────────────

def test_devcontainer_is_valid_json(minimal_cfg):
    out = render_devcontainer(minimal_cfg)
    # Must parse as valid JSON (no JSONC comments)
    parsed = json.loads(out)
    assert parsed["service"] == "sandbox"


def test_devcontainer_no_jsonc_comments(minimal_cfg):
    out = render_devcontainer(minimal_cfg)
    assert "//" not in out


# ── CLAUDE.md ────────────────────────────────────────────────

def test_claude_md_no_router_section_by_default(minimal_cfg):
    out = render_claude_md(minimal_cfg)
    assert "Claude Code Router" not in out


def test_claude_md_router_section_when_model_set(cfg_with_router):
    out = render_claude_md(cfg_with_router)
    assert "Claude Code Router" in out
    assert "claude-opus-4-5" in out
    assert "http://localhost:3000" in out


def test_claude_md_no_skills_section_by_default(minimal_cfg):
    out = render_claude_md(minimal_cfg)
    assert "Available Skills" not in out


def test_claude_md_skills_section_when_set(cfg_with_skills):
    out = render_claude_md(cfg_with_skills)
    assert "Available Skills" in out
    assert "@anthropic-ai/skill-pdf" in out
    assert "commit" in out


def test_claude_md_lists_network_domains(minimal_cfg):
    out = render_claude_md(minimal_cfg)
    for domain in minimal_cfg.network.allow:
        assert domain in out


# ── generate_all ─────────────────────────────────────────────

def test_generate_all_writes_expected_files(tmp_path, minimal_cfg):
    files = generate_all(minimal_cfg, tmp_path)
    names = {f.name for f in files}
    assert "Dockerfile" in names
    assert "docker-compose.yml" in names
    assert "squid.conf" in names
    assert "devcontainer.json" in names
    assert "CLAUDE.md" in names


def test_generate_all_creates_gitignore_if_absent(tmp_path, minimal_cfg):
    generate_all(minimal_cfg, tmp_path)
    gitignore = tmp_path / ".gitignore"
    assert gitignore.exists()
    content = gitignore.read_text()
    assert ".workspace/" in content
    assert "output/" in content
    assert "audit/" in content


def test_generate_all_does_not_overwrite_existing_gitignore(tmp_path, minimal_cfg):
    gitignore = tmp_path / ".gitignore"
    gitignore.write_text("my custom rules\n")
    generate_all(minimal_cfg, tmp_path)
    assert gitignore.read_text() == "my custom rules\n"


def test_generate_all_creates_host_directories(tmp_path, minimal_cfg):
    generate_all(minimal_cfg, tmp_path)
    assert (tmp_path / ".workspace").is_dir()
    assert (tmp_path / "output").is_dir()
    assert (tmp_path / "audit").is_dir()
    assert (tmp_path / "audit" / "proxy").is_dir()
