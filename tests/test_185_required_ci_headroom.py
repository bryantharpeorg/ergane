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
UPLOAD_SHA = "ea165f8d65b6e75b540449e92b4886f43607fa02"
ROUTE_COMMAND = (
    "uv run python scripts/ci_evidence/planning_only.py "
    "--event-name ${{ github.event_name }} --event-file ${{ github.event_path }} "
    "--checked-out ${{ steps.checkout.outputs.commit }} "
    "--repo-root . --report planning-only-route.json"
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
    steps = job.get("steps")
    assert isinstance(steps, list), "locked setup, route and evidence upload"
    checkout = next(step for step in steps if step.get("id") == "checkout")
    assert checkout.get("with", {}).get("fetch-depth") == 0, (
        "checkout must fetch complete event identities"
    )
    integrity = next(
        (step for step in steps if step.get("id") == "integrity"), None
    )
    assert integrity is not None, (
        "required integrity phase cannot be missing, masked, or replaced"
    )
    assert integrity.get("run") == (
        "uv run pytest -q tests/test_229_planning_only_ci.py"
    ), "required integrity phase cannot be missing, masked, or replaced"
    route_step = next((step for step in steps if step.get("id") == "route"), None)
    assert route_step is not None, "required route step exists"
    assert route_step.get("id") == "route", "required route step exists"
    assert route_step.get("if") is None, "required route step cannot be skipped"
    assert route_step.get("continue-on-error") is not True, "exit masking refused"
    assert route_step.get("run") == ROUTE_COMMAND, "exact two-route command"
    upload_step = next(
        (step for step in steps if step.get("id") == "route-evidence"), None
    )
    assert upload_step is not None, "required route evidence upload exists"
    assert len(steps) == 6, "locked setup, route and evidence upload"
    assert upload_step.get("if") == "always()", "route evidence upload must always run"
    assert upload_step.get("uses") == f"actions/upload-artifact@{UPLOAD_SHA}", (
        "route evidence upload action must remain pinned"
    )
    assert upload_step.get("with") == {
        "name": "ergane-route-${{ github.run_id }}-${{ github.run_attempt }}-${{ github.job }}",
        "path": "planning-only-route.json",
        "retention-days": 7,
        "if-no-files-found": "error",
    }, "route evidence upload must be exact, durable, and fail on missing evidence"
    assert steps == [
        {"id": "checkout", "uses": "actions/checkout@v4", "with": {"fetch-depth": 0}},
        {"uses": "astral-sh/setup-uv@v5"},
        {"run": "uv sync --locked"},
        {"id": "integrity", "run": "uv run pytest -q tests/test_229_planning_only_ci.py"},
        {"id": "route", "run": ROUTE_COMMAND},
        {
            "id": "route-evidence",
            "if": "always()",
            "uses": f"actions/upload-artifact@{UPLOAD_SHA}",
            "with": {
                "name": "ergane-route-${{ github.run_id }}-${{ github.run_attempt }}-${{ github.job }}",
                "path": "planning-only-route.json",
                "retention-days": 7,
                "if-no-files-found": "error",
            },
        },
    ], "locked setup, route and evidence upload"
    assert "if" not in job, "job-level skip is prohibited"
    assert workflow.get("permissions") == {"contents": "read", "actions": "write"}, (
        "workflow permissions"
    )
    for shadow_job_name in SHADOW_JOBS:
        shadow = jobs[shadow_job_name]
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


@pytest.mark.parametrize(
    ("kind", "edit", "message"),
    [
        (
            "job-skip",
            lambda document: document["jobs"]["test"].update({"if": "false"}),
            "job-level skip is prohibited",
        ),
        (
            "step-skip",
            lambda document: next(
                step for step in document["jobs"]["test"]["steps"] if step.get("id") == "route"
            ).update(
                {"if": "false"}
            ),
            "required route step cannot be skipped",
        ),
        (
            "route-missing",
            lambda document: document["jobs"]["test"]["steps"].pop(
                next(
                    index
                    for index, step in enumerate(document["jobs"]["test"]["steps"])
                    if step.get("id") == "route"
                )
            ),
            "required route step exists",
        ),
        (
            "command-replaced",
            lambda document: next(
                step for step in document["jobs"]["test"]["steps"] if step.get("id") == "route"
            ).update(
                {"run": "uv run pytest -q"}
            ),
            "exact two-route command",
        ),
        (
            "exit-masked",
            lambda document: next(
                step for step in document["jobs"]["test"]["steps"] if step.get("id") == "route"
            ).update(
                {"run": ROUTE_COMMAND + " || true"}
            ),
            "exact two-route command",
        ),
        (
            "lock-removed",
            lambda document: document["jobs"]["test"]["steps"].pop(2),
            "locked setup, route and evidence upload",
        ),
        (
            "integrity-missing",
            lambda document: document["jobs"]["test"]["steps"].pop(3),
            "required integrity phase cannot be missing, masked, or replaced",
        ),
        (
            "integrity-masked",
            lambda document: document["jobs"]["test"]["steps"][3].update(
                {"run": "uv run pytest -q tests/test_229_planning_only_ci.py || true"}
            ),
            "required integrity phase cannot be missing, masked, or replaced",
        ),
        (
            "shallow-checkout",
            lambda document: document["jobs"]["test"]["steps"][0].pop("with"),
            "checkout must fetch complete event identities",
        ),
        (
            "permissions-lost",
            lambda document: document.pop("permissions"),
            "workflow permissions",
        ),
    ],
)
def test_required_route_policy_refuses_controlled_mutations(
    tmp_path: Path, kind: str, edit, message: str
) -> None:
    controlled = _load_workflow(REQUIRED_WORKFLOW)
    edit(controlled)
    workflow_path = tmp_path / f"{kind}.yml"
    workflow_path.write_text(yaml.safe_dump(controlled, sort_keys=False), encoding="utf-8")
    with pytest.raises(AssertionError, match=__import__("re").escape(message)):
        _protected_workflow_surface(_load_workflow(workflow_path))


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
