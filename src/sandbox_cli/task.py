"""Pydantic model for task.yaml — defines a unit of work to run inside the sandbox."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, Field


class TaskConfig(BaseModel):
    task_id: str
    description: str = ""
    inputs: list[str] = Field(default_factory=list)   # required mount names from sandbox.yaml
    outputs: list[str] = Field(default_factory=list)  # expected output paths (relative to /output)
    prompt: str                                        # task instructions for Claude Code
    max_runtime_min: int | None = None                 # override sandbox claude.max_runtime_min


TASK_FILENAME = "task.yaml"


def load_task(path: Path) -> TaskConfig:
    """Load and validate a task.yaml file."""
    raw = yaml.safe_load(path.read_text())
    return TaskConfig.model_validate(raw)
