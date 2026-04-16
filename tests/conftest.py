"""Shared fixtures for labbox tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from labbox.config import ClaudeConfig, LabboxConfig


FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture
def minimal_cfg() -> LabboxConfig:
    return LabboxConfig(project="test_minimal")


@pytest.fixture
def minimal_yaml() -> Path:
    return FIXTURES_DIR / "minimal.yaml"
