"""Shared fixtures for sandbox-cli tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from sandbox_cli.config import ClaudeConfig, SandboxConfig


FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture
def minimal_cfg() -> SandboxConfig:
    return SandboxConfig(project="test_minimal")


@pytest.fixture
def minimal_yaml() -> Path:
    return FIXTURES_DIR / "minimal.yaml"
