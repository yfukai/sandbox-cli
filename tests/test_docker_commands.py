"""Tests for docker/podman-executing CLI commands: up, down, shell, logs."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from labbox.cli import app

runner = CliRunner()


@pytest.fixture
def project_dir(tmp_path, monkeypatch):
    """Initialize a labbox project (default: podman), cd into it, and return its path."""
    d = tmp_path / "test_proj"
    result = runner.invoke(app, ["init", "test_proj", "--dir", str(d)])
    assert result.exit_code == 0, result.output
    monkeypatch.chdir(d)
    return d


@pytest.fixture
def docker_project_dir(tmp_path, monkeypatch):
    """Initialize a labbox project with docker runtime."""
    d = tmp_path / "test_proj_docker"
    result = runner.invoke(app, ["init", "test_proj_docker", "--runtime", "docker", "--dir", str(d)])
    assert result.exit_code == 0, result.output
    monkeypatch.chdir(d)
    return d


def _assert_compose_prefix(cmd: list[str]) -> None:
    """Assert cmd starts with a valid compose invocation and uses -f."""
    # docker-compose, docker compose, podman-compose, or podman compose
    if cmd[0] in ("docker-compose", "podman-compose"):
        assert cmd[1] == "-f"
    elif cmd[:2] == ["docker", "compose"] or cmd[:2] == ["podman", "compose"]:
        assert cmd[2] == "-f"
    else:
        pytest.fail(f"Unexpected compose prefix: {cmd[:3]}")


def _compose_file_path(cmd: list[str]) -> str:
    """Extract the compose file path from the command."""
    f_idx = cmd.index("-f")
    return cmd[f_idx + 1]


# ── up ───────────────────────────────────────────────────────


def test_up_invokes_docker_compose_up(docker_project_dir):
    with patch("subprocess.run") as mock_run:
        result = runner.invoke(app, ["up"])
    assert result.exit_code == 0
    cmd = mock_run.call_args[0][0]
    _assert_compose_prefix(cmd)
    assert "up" in cmd
    assert "--build" in cmd


def test_up_detach_appends_d_flag(docker_project_dir):
    with patch("subprocess.run") as mock_run:
        result = runner.invoke(app, ["up", "--detach"])
    assert result.exit_code == 0
    cmd = mock_run.call_args[0][0]
    assert "-d" in cmd
    up_idx = cmd.index("up")
    d_idx = cmd.index("-d")
    assert d_idx > up_idx


def test_up_no_build_omits_build_flag(docker_project_dir):
    with patch("subprocess.run") as mock_run:
        result = runner.invoke(app, ["up", "--no-build"])
    assert result.exit_code == 0
    cmd = mock_run.call_args[0][0]
    assert "--build" not in cmd


def test_up_compose_file_path_is_absolute(docker_project_dir):
    with patch("subprocess.run") as mock_run:
        runner.invoke(app, ["up"])
    cmd = mock_run.call_args[0][0]
    assert Path(_compose_file_path(cmd)).is_absolute()


# ── down ─────────────────────────────────────────────────────


def test_down_invokes_docker_compose_down(docker_project_dir):
    with patch("subprocess.run") as mock_run:
        result = runner.invoke(app, ["down"])
    assert result.exit_code == 0
    cmd = mock_run.call_args[0][0]
    _assert_compose_prefix(cmd)
    assert "down" in cmd


def test_down_compose_file_path_is_absolute(docker_project_dir):
    with patch("subprocess.run") as mock_run:
        runner.invoke(app, ["down"])
    cmd = mock_run.call_args[0][0]
    assert Path(_compose_file_path(cmd)).is_absolute()


# ── shell ────────────────────────────────────────────────────


def test_shell_invokes_docker_compose_exec_bash(docker_project_dir):
    with patch("subprocess.run") as mock_run:
        result = runner.invoke(app, ["shell"])
    assert result.exit_code == 0
    cmd = mock_run.call_args[0][0]
    _assert_compose_prefix(cmd)
    assert "exec" in cmd
    assert "labbox" in cmd
    assert "bash" in cmd


# ── _compose_cmd detection ───────────────────────────────────


def test_compose_cmd_prefers_standalone(docker_project_dir):
    """When docker-compose exists on PATH, it should be used."""
    with patch("shutil.which", return_value="/usr/bin/docker-compose"):
        with patch("subprocess.run") as mock_run:
            runner.invoke(app, ["up"])
        cmd = mock_run.call_args[0][0]
        assert cmd[0] == "docker-compose"


def test_compose_cmd_falls_back_to_plugin(docker_project_dir):
    """When docker-compose is not on PATH, fall back to docker compose."""
    with patch("shutil.which", return_value=None):
        with patch("subprocess.run") as mock_run:
            runner.invoke(app, ["up"])
        cmd = mock_run.call_args[0][0]
        assert cmd[:2] == ["docker", "compose"]


# ── logs ─────────────────────────────────────────────────────


def test_logs_proxy_flag_tails_proxy_log(project_dir):
    proxy_log = project_dir / "audit" / "proxy" / "access.log"
    proxy_log.parent.mkdir(parents=True, exist_ok=True)
    proxy_log.write_text("proxy log content")

    with patch("subprocess.run") as mock_run:
        result = runner.invoke(app, ["logs", "--proxy"])

    assert result.exit_code == 0
    cmd = mock_run.call_args[0][0]
    assert "tail" in cmd
    assert str(proxy_log) in cmd


def test_logs_proxy_missing_prints_error(project_dir):
    result = runner.invoke(app, ["logs", "--proxy"])
    assert result.exit_code == 0
    assert "not found" in result.output


def test_logs_audit_flag_tails_audit_logs(project_dir):
    audit_log = project_dir / "audit" / "session.log"
    audit_log.parent.mkdir(parents=True, exist_ok=True)
    audit_log.write_text("audit content")

    with patch("subprocess.run") as mock_run:
        result = runner.invoke(app, ["logs", "--audit"])

    assert result.exit_code == 0
    mock_run.assert_called()
    cmd = mock_run.call_args[0][0]
    assert "tail" in cmd


def test_logs_no_audit_files_prints_message(project_dir):
    result = runner.invoke(app, ["logs", "--audit"])
    assert result.exit_code == 0
    assert "No audit log files found" in result.output


def test_logs_follow_uses_tail_f(project_dir):
    proxy_log = project_dir / "audit" / "proxy" / "access.log"
    proxy_log.parent.mkdir(parents=True, exist_ok=True)
    proxy_log.write_text("content")

    with patch("subprocess.run") as mock_run:
        runner.invoke(app, ["logs", "--proxy", "--follow"])

    cmd = mock_run.call_args[0][0]
    assert "-f" in cmd


# ── podman runtime ──────────────────────────────────────────


def test_podman_up_invokes_podman_compose(project_dir):
    with patch("shutil.which", return_value=None):
        with patch("subprocess.run") as mock_run:
            result = runner.invoke(app, ["up"])
    assert result.exit_code == 0
    cmd = mock_run.call_args[0][0]
    assert cmd[:2] == ["podman", "compose"]
    assert "up" in cmd


def test_podman_down_invokes_podman_compose(project_dir):
    with patch("shutil.which", return_value=None):
        with patch("subprocess.run") as mock_run:
            result = runner.invoke(app, ["down"])
    assert result.exit_code == 0
    cmd = mock_run.call_args[0][0]
    assert cmd[:2] == ["podman", "compose"]
    assert "down" in cmd


def test_podman_compose_prefers_standalone(project_dir):
    """When podman-compose exists on PATH, it should be used."""
    with patch("shutil.which", return_value="/usr/bin/podman-compose"):
        with patch("subprocess.run") as mock_run:
            runner.invoke(app, ["up"])
        cmd = mock_run.call_args[0][0]
        assert cmd[0] == "podman-compose"


def test_podman_compose_falls_back_to_plugin(project_dir):
    """When podman-compose is not on PATH, fall back to podman compose."""
    with patch("shutil.which", return_value=None):
        with patch("subprocess.run") as mock_run:
            runner.invoke(app, ["up"])
        cmd = mock_run.call_args[0][0]
        assert cmd[:2] == ["podman", "compose"]


def test_podman_shell_invokes_podman_compose_exec(project_dir):
    with patch("shutil.which", return_value=None):
        with patch("subprocess.run") as mock_run:
            result = runner.invoke(app, ["shell"])
    assert result.exit_code == 0
    cmd = mock_run.call_args[0][0]
    assert cmd[:2] == ["podman", "compose"]
    assert "exec" in cmd
    assert "bash" in cmd
