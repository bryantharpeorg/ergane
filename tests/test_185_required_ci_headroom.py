"""Regression coverage for the required full-suite CI job's release headroom."""

from __future__ import annotations

import re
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


def _enforce_required_test_policy(workflow_text: str) -> dict[str, Any]:
    """Apply the regression policy to any controlled copy of the workflow."""
    workflow = _load_test_workflow(workflow_text)

    if workflow.get("name") != "test":
        raise ValueError("workflow name must remain 'test'")

    on_key = next((key for key in workflow if key in ("on", True)), None)
    if on_key is None:
        raise ValueError("required workflow must declare its triggers")
    if workflow[on_key] != {
        "pull_request": None,
        "merge_group": None,
        "push": {"branches": ["ergane-buildout", "main"]},
    }:
        raise ValueError("required landing triggers must remain exact")

    job = _required_test_job(workflow)
    if job.get("runs-on") != "ubuntu-latest":
        raise ValueError("required job runner must remain 'ubuntu-latest'")
    if job.get("steps") != [
        {"uses": "actions/checkout@v4"},
        {"uses": "astral-sh/setup-uv@v5"},
        {"run": "uv sync --locked"},
        {"run": "uv run pytest -q"},
    ]:
        raise ValueError("required job identity and setup steps must remain exact")
    if job.get("timeout-minutes") != 60:
        raise ValueError("required job deadline must be exactly 60 minutes")

    return workflow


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
    job = _enforce_required_test_policy(_read_test_workflow())["jobs"]["test"]

    assert job["timeout-minutes"] == 60


def test_required_test_workflow_preserves_its_protected_surface() -> None:
    """FR-002: the required check's identity, runner, triggers and setup remain."""
    workflow = _enforce_required_test_policy(_read_test_workflow())

    assert workflow["name"] == "test"


def test_policy_refuses_thirty_minute_and_missing_deadlines() -> None:
    """FR-004: regression controls fail without relying on a job timeout."""
    canonical_text = _read_test_workflow()
    thirty_minute_text = re.sub(
        r"^    timeout-minutes: [^\n]*$",
        "    timeout-minutes: 30",
        canonical_text,
        count=1,
        flags=re.MULTILINE,
    )
    omitted_text = re.sub(
        r"^    timeout-minutes: [^\n]*\n",
        "",
        canonical_text,
        count=1,
        flags=re.MULTILINE,
    )

    for controlled_text in (thirty_minute_text, omitted_text):
        with pytest.raises(ValueError, match="exactly 60 minutes"):
            _enforce_required_test_policy(controlled_text)
