"""Tests for task.py and the sandbox run CLI command."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from sandbox_cli.cli import app
from sandbox_cli.task import TaskConfig, load_task

runner = CliRunner()

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture
def project_dir(tmp_path, monkeypatch):
    d = tmp_path / "test_proj"
    result = runner.invoke(app, ["init", "test_proj", "--dir", str(d)])
    assert result.exit_code == 0, result.output
    monkeypatch.chdir(d)
    return d


# ── TaskConfig loading ───────────────────────────────────────

def test_load_task_minimal():
    cfg = TaskConfig(task_id="foo", prompt="do something")
    assert cfg.task_id == "foo"
    assert cfg.inputs == []
    assert cfg.outputs == []
    assert cfg.max_runtime_min is None


def test_load_task_from_yaml():
    task = load_task(FIXTURES_DIR / "sample_task.yaml")
    assert task.task_id == "test_task"
    assert task.inputs == ["mydata"]
    assert task.outputs == ["test_task/result.csv"]
    assert task.max_runtime_min == 5


def test_load_task_prompt_required():
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        TaskConfig(task_id="missing_prompt")


# ── sandbox run CLI ──────────────────────────────────────────

def test_run_missing_task_file(project_dir):
    result = runner.invoke(app, ["run", "nonexistent.yaml"])
    assert result.exit_code == 1
    assert "not found" in result.output


def test_run_missing_input_mount(project_dir, tmp_path):
    task_file = project_dir / "task.yaml"
    task_file.write_text("task_id: t\nprompt: hello\ninputs:\n  - nonexistent_mount\n")
    result = runner.invoke(app, ["run", "task.yaml"])
    assert result.exit_code == 1
    assert "nonexistent_mount" in result.output


def test_run_invokes_docker_compose_exec(project_dir, tmp_path):
    """Run succeeds when docker compose exec returns 0 and outputs exist."""
    task_file = project_dir / "task.yaml"
    task_file.write_text("task_id: t\nprompt: hello\n")

    # Create expected output so the output-check passes
    output_dir = project_dir / ".workspace"
    output_dir.mkdir(exist_ok=True)

    with patch("subprocess.run") as mock_run:
        mock_run.return_value.returncode = 0
        result = runner.invoke(app, ["run", "task.yaml"])

    assert result.exit_code == 0
    assert "completed" in result.output
    # Verify claude was invoked via docker compose exec
    call_args = mock_run.call_args[0][0]
    assert any("docker" in arg for arg in call_args)
    assert "exec" in call_args
    assert "claude" in call_args
    assert "--dangerously-skip-permissions" in call_args


def test_run_warns_on_missing_outputs(project_dir):
    task_file = project_dir / "task.yaml"
    task_file.write_text(
        "task_id: t\nprompt: hello\noutputs:\n  - t/result.csv\n"
    )
    with patch("subprocess.run") as mock_run:
        mock_run.return_value.returncode = 0
        result = runner.invoke(app, ["run", "task.yaml"])

    assert result.exit_code == 0
    assert "Warning" in result.output or "not found" in result.output


def test_run_propagates_nonzero_exit(project_dir):
    task_file = project_dir / "task.yaml"
    task_file.write_text("task_id: t\nprompt: hello\n")
    with patch("subprocess.run") as mock_run:
        mock_run.return_value.returncode = 1
        result = runner.invoke(app, ["run", "task.yaml"])
    assert result.exit_code == 1
