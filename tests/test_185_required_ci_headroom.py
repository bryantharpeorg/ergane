"""Regression coverage for the required full-suite CI job and declared shadow jobs.

These tests inspect the repository's real workflow rather than a copy of its
intent, so a change to the protected GitHub surface is visible to the suite.
"""

from pathlib import Path
from typing import Any

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
REQUIRED_WORKFLOW = REPO_ROOT / ".github" / "workflows" / "test.yml"
SHADOW_JOBS = ("serial-control", "collect", "partition", "shadow-result")
PLANNING_ROUTE_STEPS = [
    {"id": "checkout", "uses": "actions/checkout@v4", "with": {"fetch-depth": 0}},
    {"uses": "astral-sh/setup-uv@v5"},
    {"run": "uv sync --locked"},
]
PLANNING_ROUTE_COMMAND = (
    "uv run python scripts/ci_evidence/planning_only.py --repo . "
    '--event-name "${{ github.event_name }}" '
    '--event-file "${{ github.event_path }}" '
    '--base "${{\n  github.event.pull_request.base.sha\n  || '
    'github.event.merge_group.base_sha\n  || github.event.before\n  || '
    "'0000000000000000000000000000000000000000'\n}}\" "
    '--candidate "${{ steps.checkout.outputs.commit }}" '
    '--checkout "${{ steps.checkout.outputs.commit }}" '
    '--source-head "${{\n  github.event.pull_request.head.sha\n  || '
    'github.event.merge_group.head_sha\n  || github.event.after\n  || '
    "'0000000000000000000000000000000000000000'\n}}\" "
    '--report "${{ runner.temp }}/planning-only.json"'
)


def _load_workflow(path: Path) -> dict[str, Any]:
    parsed = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(parsed, dict), f"workflow is not a mapping: {parsed!r}"
    return parsed


def _protected_workflow_surface(workflow: dict[str, Any]) -> None:
    """Assert the protected serial job and the exact opt-in shadow job set."""
    triggers = workflow.get("on", workflow.get(True))
    assert triggers is not None, "workflow declares no triggers"
    assert workflow.get("name") == "test"
    jobs = workflow.get("jobs")
    assert isinstance(jobs, dict) and list(jobs) == ["test", *SHADOW_JOBS], (
        f"jobs changed: {jobs!r}"
    )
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
    steps = job.get("steps", [])
    assert steps[:3] == PLANNING_ROUTE_STEPS, "locked setup was replaced"
    route = steps[3] if len(steps) >= 4 else None
    assert isinstance(route, dict) and route.get("id") == "planning-route", (
        "the route command is absent"
    )
    assert route.get("run") == PLANNING_ROUTE_COMMAND
    assert not any(
        step.get("continue-on-error") is True for step in steps
    ), "a route cannot mask failure"
    for name in SHADOW_JOBS:
        shadow = jobs[name]
        assert shadow.get("continue-on-error") is not True


def test_required_test_job_declares_sixty_minute_whole_job_deadline() -> None:
    """T001: the protected suite gets a 60-minute whole-job GitHub deadline."""
    workflow = _load_workflow(REQUIRED_WORKFLOW)
    _protected_workflow_surface(workflow)


def test_policy_refuses_a_thirty_minute_controlled_workflow(tmp_path: Path) -> None:
    """T003: a regression to 30 minutes is refused, not accepted as a default."""
    controlled = tmp_path / "test-30-minutes.yml"
    controlled.write_text(
        REQUIRED_WORKFLOW.read_text(encoding="utf-8").replace(
            "timeout-minutes: 60", "timeout-minutes: 30"
        ),
        encoding="utf-8",
    )

    with pytest.raises(
        AssertionError,
        match="jobs\\.test\\.timeout-minutes must be exactly 60",
    ):
        _protected_workflow_surface(_load_workflow(controlled))

    controlled.unlink()


def test_policy_refuses_an_omitted_deadline_controlled_workflow(tmp_path: Path) -> None:
    """T003: a missing deadline gets no implicit whole-job allowance."""
    controlled = tmp_path / "test-no-deadline.yml"
    workflow = _load_workflow(REQUIRED_WORKFLOW)
    workflow["jobs"]["test"].pop("timeout-minutes")
    controlled.write_text(yaml.safe_dump(workflow, sort_keys=False), encoding="utf-8")
    assert _load_workflow(controlled)["jobs"]["test"].get("timeout-minutes") is None

    with pytest.raises(
        AssertionError,
        match="jobs\\.test\\.timeout-minutes must be exactly 60",
    ):
        _protected_workflow_surface(_load_workflow(controlled))

    controlled.unlink()
