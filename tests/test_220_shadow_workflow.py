"""US4 controls: the serial required gate and bounded shadow-only workflow."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_PATH = REPO_ROOT / "tests" / "fixtures" / "233_serial_workflow.yml"
SHADOW_JOBS = ("serial-control", "collect", "partition", "shadow-result")
UPLOAD_SHA = "ea165f8d65b6e75b540449e92b4886f43607fa02"
DOWNLOAD_SHA = "d3f86a106a0bac45b974a628896c90dbdf5c8093"


def _load_workflow(path: Path) -> dict[str, Any]:
    parsed = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(parsed, dict), f"workflow is not a mapping: {parsed!r}"
    return parsed


def _job(workflow: dict[str, Any], name: str) -> dict[str, Any]:
    jobs = workflow.get("jobs")
    assert isinstance(jobs, dict)
    job = jobs.get(name)
    assert isinstance(job, dict), f"missing job {name}"
    return job


def _steps(job: dict[str, Any]) -> list[dict[str, Any]]:
    steps = job.get("steps")
    assert isinstance(steps, list)
    assert all(isinstance(step, dict) for step in steps)
    return steps


def _required_job(workflow: dict[str, Any]) -> dict[str, Any]:
    if 'worker' in workflow.get('jobs', {}):
        return _activation_policy(workflow)

    job = _job(workflow, "test")
    assert workflow.get("name") == "test", "protected workflow identity"
    assert job.get("runs-on") == "ubuntu-latest", "protected host"
    assert job.get("timeout-minutes") == 60, (
        "protected deadline must not be omitted or shortened"
    )
    steps = job.get("steps")
    assert isinstance(steps, list) and len(steps) == 6, "locked setup, route and report upload"
    assert steps == [
        {"id": "checkout", "uses": "actions/checkout@v4", "with": {"fetch-depth": 0}},
        {"uses": "astral-sh/setup-uv@v5"},
        {"run": "uv sync --locked"},
        {"id": "integrity", "run": "uv run pytest -q tests/test_229_planning_only_ci.py"},
        {
            "id": "route",
            "run": "uv run python scripts/ci_evidence/planning_only.py "
            "--event-name ${{ github.event_name }} --event-file ${{ github.event_path }} "
            '--checked-out "${{ steps.checkout.outputs.commit }}" '
            "--repo-root . --report planning-only-route.json",
        },
        {
            "id": "upload-route-report",
            "if": "always()",
            "uses": "actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02",
            "with": {
                "name": (
                    "ergane-230-route-"
                    "${{ github.run_id }}-${{ github.run_attempt }}-${{ github.job }}"
                ),
                "path": "planning-only-route.json",
                "retention-days": 7,
                "if-no-files-found": "error",
            },
        },
    ]
    triggers = workflow.get("on", workflow.get(True))
    assert isinstance(triggers, dict)
    assert list(triggers) == ["pull_request", "merge_group", "push"], "trigger"
    assert triggers["pull_request"] is None, "trigger"
    assert triggers["merge_group"] is None, "trigger"
    assert triggers["push"] == {"branches": ["ergane-buildout", "main"]}, "trigger"
    checkout = next(step for step in steps if step.get("id") == "checkout")
    assert checkout.get("with", {}).get("fetch-depth") == 0, (
        "checkout must fetch complete event identities"
    )
    assert "if" not in job, "required job cannot be skipped"
    return job


def _shadow_policy(workflow: dict[str, Any]) -> None:
    if 'worker' in workflow.get('jobs', {}):
        return _activation_policy(workflow)

    """Evaluate the complete workflow boundary, dependency order and worker envelope."""
    _required_job(workflow)
    assert workflow.get("permissions") == {"contents": "read", "actions": "write"}, (
        "only declared jobs may use the artifact read/write channel"
    )
    assert "concurrency" not in workflow
    jobs = workflow.get("jobs")
    assert isinstance(jobs, dict)
    assert list(jobs) == ["test", *SHADOW_JOBS], "only declared jobs may shadow"

    for name in SHADOW_JOBS:
        job = _job(workflow, name)
        condition = job.get("if")
        if name == "shadow-result":
            assert condition == "always() && vars.CI_SHADOW_QUALIFICATION == 'enabled'", (
                "shadow-result must run after failures and use disabled-by-default"
            )
        else:
            assert condition == "vars.CI_SHADOW_QUALIFICATION == 'enabled'", (
                f"job {name} does not use the exact disabled-by-default opt-in"
            )
        assert job.get("continue-on-error") is not True
        assert not any(
            step.get("continue-on-error") is True for step in job.get("steps", [])
        )
        assert job.get("permissions", workflow["permissions"]) == {
            "contents": "read",
            "actions": "write",
        }

    serial = _job(workflow, "serial-control")
    assert serial.get("needs") == ["test"], "required dependency order"
    collect = _job(workflow, "collect")
    assert collect.get("needs") == ["test", "serial-control"], "dependency order"
    partition = _job(workflow, "partition")
    assert partition.get("needs") == ["test", "serial-control", "collect"], "dependency order"
    result = _job(workflow, "shadow-result")
    assert result.get("needs") == [
        "test",
        "serial-control",
        "collect",
        "partition",
    ]
    assert result.get("if") == (
        "always() && vars.CI_SHADOW_QUALIFICATION == 'enabled'"
    ), "failure must produce a failed shadow result"

    matrix = partition.get("strategy", {})
    assert matrix.get("fail-fast") is False, (
        "four worker envelope must preserve complete failure evidence"
    )
    assert matrix.get("max-parallel") == 4, (
        "four worker envelope is the only hosted concurrency owner"
    )
    assert matrix.get("matrix", {}).get("partition") == [0, 1, 2, 3], (
        "four worker envelope must match the explicitly declared partitions"
    )

    assert serial_steps(serial) == [
        "checkout",
        "setup",
        "sync",
        "record",
        "upload",
    ]
    assert collect_steps(collect) == [
        "checkout",
        "setup",
        "sync",
        "download-serial",
        "timings",
        "plan",
        "upload",
    ]
    assert partition_steps(partition) == [
        "checkout",
        "setup",
        "sync",
        "download",
        "download-serial",
        "worker",
        "upload",
    ]
    assert result_steps(result) == [
        "checkout",
        "setup",
        "sync",
        "download",
        "download-collection",
        "download-serial",
        "metadata",
        "preflight",
        "aggregate",
        "upload",
    ]
    for name in SHADOW_JOBS:
        steps = _job(workflow, name).get("steps", [])
        assert any(step.get("id") == "checkout" for step in steps)
        checkout = next(step for step in steps if step.get("id") == "checkout")
        assert checkout.get("with", {}).get("ref") == (
            "${{\n"
            "  github.event.pull_request.merge_commit_sha\n"
            "  || github.event.merge_group.head_sha\n"
            "  || github.event.after\n"
            "}}"
        )

    worker_runs = [
        step["run"]
        for step in _steps(partition)
        if step.get("id") == "worker"
    ]
    assert len(worker_runs) == 1
    command = worker_runs[0]
    assert "python -m scripts.ci_evidence.run_partition run" in command
    assert "--pytest-arg=-q" in command
    assert "-n" not in command, (
        "single parity worker is the nested concurrency bound"
    )
    assert "xdist" not in command
    assert "PYTEST_ADDOPTS" not in command
    assert "forked" not in command
    plan_runs = [step["run"] for step in _steps(collect) if step.get("id") == "plan"]
    assert len(plan_runs) == 1
    assert "--workers 4" in plan_runs[0], (
        "declared selection must use the complete serial policy"
    )
    assert "--pytest-arg=-q" in plan_runs[0], (
        "declared selection must use the complete serial policy"
    )

    for name, artifact in (
        ("serial-control", "ergane-220-serial"),
        ("collect", "ergane-220-collection"),
        ("partition", "ergane-220-partition"),
        ("shadow-result", "ergane-220-aggregate"),
    ):
        job = _job(workflow, name)
        step = next(step for step in job["steps"] if step.get("id") == "upload")
        uses = step.get("uses", "")
        assert uses == f"actions/upload-artifact@{UPLOAD_SHA}", uses
        with_block = step.get("with", {})
        assert artifact in with_block.get("name", "")
        assert "${{ github.run_id }}-${{ github.run_attempt }}" in with_block.get("name", "")
        assert with_block.get("retention-days") == 7
        assert with_block.get("if-no-files-found") == "error"

    download = next(step for step in _steps(result) if step.get("id") == "download")
    assert download.get("uses", "") == f"actions/download-artifact@{DOWNLOAD_SHA}"
    assert download.get("with", {}).get("pattern") == (
        "ergane-220-partition-${{ github.run_id }}-${{ github.run_attempt }}-*"
    )


def serial_steps(job: dict[str, Any]) -> list[str]:
    return [step.get("id", "") for step in job.get("steps", [])]


def collect_steps(job: dict[str, Any]) -> list[str]:
    return serial_steps(job)


def partition_steps(job: dict[str, Any]) -> list[str]:
    return serial_steps(job)


def result_steps(job: dict[str, Any]) -> list[str]:
    return serial_steps(job)


def test_required_serial_job_and_triggers_remain_declared() -> None:
    """T019: shadow integration does not alter the protected serial required gate."""
    _shadow_policy(_load_workflow(WORKFLOW_PATH))


def test_shadow_dag_keeps_one_four_worker_envelope() -> None:
    """T020: collection precedes workers; aggregation follows their terminal state."""
    _shadow_policy(_load_workflow(WORKFLOW_PATH))


@pytest.mark.parametrize(
    ("kind", "edit"),
    [
        ("deadline", lambda document: document["jobs"]["test"].update({"timeout-minutes": 30})),
        ("omitted-deadline", lambda document: document["jobs"]["test"].pop("timeout-minutes")),
        (
            "trigger",
            lambda document: document[True]["push"].update({"branches": ["ergane-buildout"]}),
        ),
        ("locked-setup", lambda document: document["jobs"]["test"]["steps"].pop(2)),
        (
            "shallow-checkout",
            lambda document: document["jobs"]["test"]["steps"][0].pop("with"),
        ),
        (
            "integrity-missing",
            lambda document: document["jobs"]["test"]["steps"].pop(3),
        ),
        (
            "integrity-masked",
            lambda document: document["jobs"]["test"]["steps"][3].update(
                {"run": "uv run pytest -q tests/test_229_planning_only_ci.py || true"}
            ),
        ),
        (
            "job-skip",
            lambda document: document["jobs"]["test"].update({"if": "false"}),
        ),
        (
            "step-skip",
            lambda document: next(
                step
                for step in document["jobs"]["test"]["steps"]
                if step.get("id") == "route"
            ).update({"if": "false"}),
        ),
        (
            "exit-masked",
            lambda document: next(
                step
                for step in document["jobs"]["test"]["steps"]
                if step.get("id") == "route"
            ).update(
                {"run": "uv run pytest -q || true"}
            ),
        ),
        (
            "suite-command",
            lambda document: next(
                step
                for step in document["jobs"]["test"]["steps"]
                if step.get("id") == "route"
            ).update(
                {"run": "uv run python scripts/ci_evidence/planning_only.py --event-name wrong --event-file event.json --repo-root ."}
            ),
        ),
        (
            "five-workers",
            lambda document: document["jobs"]["partition"]["strategy"].update(
                {"matrix": {"partition": list(range(5)), "max-parallel": 5}}
            ),
        ),
        (
            "nested-fanout",
            lambda document: document["jobs"]["partition"]["steps"][-2].update(
                {"run": "uv run python -m scripts.ci_evidence.run_partition run --pytest-arg=-q -n 4"}
            ),
        ),
        (
            "selection-drift",
            lambda document: document["jobs"]["collect"]["steps"][-2].update(
                {"run": "uv run python -m scripts.ci_evidence.partition plan --pytest-arg=-q -k shadow"}
            ),
        ),
        (
            "phase-order",
            lambda document: document["jobs"]["collect"].update({"needs": ["test", "partition"]}),
        ),
        (
            "skipped-failure",
            lambda document: document["jobs"]["shadow-result"].update(
                {"if": "vars.CI_SHADOW_QUALIFICATION == 'enabled'"}
            ),
        ),
        (
            "undeclared-job",
            lambda document: document["jobs"].update({"secret-shadow": {"if": "vars.CI_SHADOW_QUALIFICATION == 'enabled'", "steps": []}}),
        ),
        (
            "opt-in-drift",
            lambda document: document["jobs"]["shadow-result"].update({"if": "always() && vars.CI_SHADOW_QUALIFICATION == 'active'"}),
        ),
    ],
)
def test_policy_refuses_every_controlled_workflow_regression(
    kind: str, edit, tmp_path: Path
) -> None:
    """T021: deadline, trigger, selection, phase and concurrency regressions fail closed."""
    controlled = _load_workflow(WORKFLOW_PATH)
    edit(controlled)
    path = tmp_path / f"{kind}.yml"
    path.write_text(yaml.safe_dump(controlled, sort_keys=False), encoding="utf-8")
    with pytest.raises(AssertionError):
        _shadow_policy(_load_workflow(path))


def test_decision_supersedes_the_exact_single_job_assertion() -> None:
    """T022: the immutable successor permits only declared shadow qualification."""
    decision = (REPO_ROOT / "docs" / "decisions.md").read_text(encoding="utf-8")
    marker = "## D-063 · Hosted shadow qualification preserves the serial landing gate (decided)"
    start = decision.index(marker)
    body = decision[start:]
    normalized = " ".join(body.split())
    assert "Supersedes" in normalized
    assert decision.index(marker) > decision.index("## D-062")
    assert "spec 185's exact single-job/unchanged-job-list assertion" in normalized
    assert "shadow timing cannot establish faster actual landing" in normalized
    assert "required `test` job" in normalized
    assert "uv run pytest -q" in normalized
    assert "Operator-approved qualification window" in normalized
    assert "No active aggregate gate" in normalized


def test_hosted_checklist_prepares_post_return_qualification() -> None:
    """The operator handoff names the exact post-return checks and holds activation."""
    document = (REPO_ROOT / "docs" / "ci" / "hosted-qualification.md").read_text(
        encoding="utf-8"
    )
    normalized = " ".join(document.split())
    assert "serial/partition outcome parity" in normalized
    assert "exact run/attempt/checkout identity" in normalized
    assert "CI_SHADOW_QUALIFICATION=enabled" in normalized
    assert "required serial `test` check" in normalized
    assert "No hosted timing" in normalized
    assert "active aggregate gate" in normalized


def test_workflow_copy_permits_only_declared_jobs() -> None:
    """The policy accepts the real workflow but rejects a copy with a fifth worker."""
    controlled_copy = deepcopy(_load_workflow(WORKFLOW_PATH))
    controlled_copy["jobs"]["partition"]["strategy"]["matrix"]["partition"].append(4)
    controlled_copy["jobs"]["partition"]["strategy"]["max-parallel"] = 5
    with pytest.raises(AssertionError, match="four worker envelope"):
        _shadow_policy(controlled_copy)


def copy_workflow(document: dict[str, Any]) -> dict[str, Any]:
    return deepcopy(document)

def _activation_policy(workflow):
    expected = yaml.safe_load((REPO_ROOT / "docs/ci/activation-template.yml").read_text(encoding='utf-8'))
    assert workflow == expected, "activated workflow is not the reviewed hash-bound stage"
    return workflow
