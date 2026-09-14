"""Regression coverage for the required full-suite CI job's headroom.

These tests inspect the repository's real workflow rather than a copy of its
intent, so a change to the protected GitHub surface is visible to the suite.
"""

from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
REQUIRED_WORKFLOW = REPO_ROOT / ".github" / "workflows" / "test.yml"


def _load_workflow(path: Path) -> dict[str, Any]:
    parsed = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(parsed, dict), f"workflow is not a mapping: {parsed!r}"
    return parsed


def _protected_workflow_surface(workflow: dict[str, Any]) -> None:
    """Assert the protected workflow identity and its unchanged full-suite step."""
    triggers = workflow.get("on", workflow.get(True))
    assert triggers is not None, "workflow declares no triggers"
    assert workflow.get("name") == "test"
    jobs = workflow.get("jobs")
    assert isinstance(jobs, dict) and list(jobs) == ["test"], f"jobs changed: {jobs!r}"
    job = jobs["test"]
    assert job.get("runs-on") == "ubuntu-latest"
    assert job.get("timeout-minutes") == 60, (
        "jobs.test.timeout-minutes must be exactly 60"
    )

    assert isinstance(triggers, dict)
    assert list(triggers) == ["pull_request", "merge_group", "push"]
    assert triggers["pull_request"] is None
    assert triggers["merge_group"] is None
    assert triggers["push"] == {"branches": ["ergane-buildout", "main"]}
    assert job.get("steps") == [
        {"uses": "actions/checkout@v4"},
        {"uses": "astral-sh/setup-uv@v5"},
        {"run": "uv sync --locked"},
        {"run": "uv run pytest -q"},
    ]


def _protected_workflow_surface(workflow: dict[str, Any]) -> None:
    """Assert the workflow surface whose identity GitHub uses to protect the buildout branch."""
    triggers = workflow.get("on", workflow.get(True))
    assert triggers is not None, "workflow declares no triggers"
    assert workflow.get("name") == "test"
    jobs = workflow.get("jobs")
    assert isinstance(jobs, dict) and list(jobs) == ["test"], f"jobs changed: {jobs!r}"
    job = jobs["test"]
    assert job.get("runs-on") == "ubuntu-latest"
    assert job.get("timeout-minutes") == 60, (
        "jobs.test.timeout-minutes must be exactly 60"
    )

    assert isinstance(triggers, dict)
    assert list(triggers) == ["pull_request", "merge_group", "push"]
    assert triggers["pull_request"] is None
    assert triggers["merge_group"] is None
    assert triggers["push"] == {"branches": ["ergane-buildout", "main"]}
    assert job.get("steps") == [
        {"uses": "actions/checkout@v4"},
        {"uses": "astral-sh/setup-uv@v5"},
        {"run": "uv sync --locked"},
        {"run": "uv run pytest -q"},
    ]

def test_required_test_job_declares_sixty_minute_whole_job_deadline() -> None:
    """T001: the protected suite gets a 60-minute whole-job GitHub deadline."""
    workflow = _load_workflow(REQUIRED_WORKFLOW)
    _protected_workflow_surface(workflow)
