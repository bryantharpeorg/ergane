"""Regression coverage for the required full-suite CI job's release headroom."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml


REPO_ROOT = Path(__file__).resolve().parents[1]
TEST_WORKFLOW = REPO_ROOT / ".github" / "workflows" / "test.yml"


def _read_test_workflow() -> str:
    if not TEST_WORKFLOW.is_file():
        pytest.fail(f"required workflow not found at {TEST_WORKFLOW}")
    return TEST_WORKFLOW.read_text(encoding="utf-8")


def _load_test_workflow(workflow_text: str) -> dict[str, Any]:
    parsed = yaml.safe_load(workflow_text)
    if not isinstance(parsed, dict):
        pytest.fail("required workflow must parse as a mapping")
    return parsed


def test_required_test_job_has_sixty_minute_deadline() -> None:
    """FR-001: the required whole-job deadline is 60 minutes, not a default."""
    job = _load_test_workflow(_read_test_workflow())["jobs"]["test"]

    assert job["timeout-minutes"] == 60
