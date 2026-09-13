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


def _required_test_job(workflow: dict[str, Any]) -> dict[str, Any]:
    jobs = workflow.get("jobs")
    if not isinstance(jobs, dict) or set(jobs) != {"test"}:
        pytest.fail("required workflow must declare only job id 'test'")
    job = jobs["test"]
    if not isinstance(job, dict):
        pytest.fail("required job 'test' must be a mapping")
    return job


def test_required_test_job_has_sixty_minute_deadline() -> None:
    """FR-001: the required whole-job deadline is 60 minutes, not a default."""
    job = _required_test_job(_load_test_workflow(_read_test_workflow()))

    assert job["timeout-minutes"] == 60


def test_required_test_workflow_preserves_its_protected_surface() -> None:
    """FR-002: the required check's identity, runner, triggers and setup remain."""
    workflow = _load_test_workflow(_read_test_workflow())

    assert workflow["name"] == "test"
    assert _required_test_job(workflow)["runs-on"] == "ubuntu-latest"

    on_key = next((key for key in workflow if key in ("on", True)), None)
    assert on_key is not None, "required workflow must declare its triggers"
    assert workflow[on_key] == {
        "pull_request": None,
        "merge_group": None,
        "push": {"branches": ["ergane-buildout", "main"]},
    }

    assert _required_test_job(workflow)["steps"] == [
        {"uses": "actions/checkout@v4"},
        {"uses": "astral-sh/setup-uv@v5"},
        {"run": "uv sync --locked"},
        {"run": "uv run pytest -q"},
    ]
