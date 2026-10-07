"""Real Git, CLI, child-process and workflow controls for opened-PR identity."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Mapping

import pytest
import yaml

from tests.test_229_planning_only_ci import (
    _command_for,
    _event_file,
    _merge_into_tested,
    _new_fixture,
    _planning_change,
    _route,
    _route_env,
    _run_local_git,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = REPO_ROOT / "tests" / "fixtures" / "233_serial_workflow.yml"
UPLOAD_SHA = "ea165f8d65b6e75b540449e92b4886f43607fa02"
CHECKOUT_EXPRESSION = "${{ steps.checkout.outputs.commit }}"


def _planning_fixture(tmp_path: Path, *, update_hash: bool = True):
    fixture = _new_fixture(tmp_path)
    fixture.source = _planning_change(fixture, update_hash=update_hash)
    _merge_into_tested(fixture)
    return fixture


def _event(tmp_path: Path, fixture, event_name: str) -> Path:
    return _event_file(tmp_path / event_name, event_name, fixture)


def _route_checked(
    tmp_path: Path,
    fixture,
    event_name: str,
    *,
    checked_out: str,
    env: Mapping[str, str] | None = None,
):
    event = _event(tmp_path, fixture, event_name)
    return _route(
        tmp_path,
        fixture,
        event_name,
        event,
        checked_out=checked_out,
        env=env or _route_env(tmp_path),
    )


def _omit_checkout_command(
    tmp_path: Path, fixture, event_name: str, event_file: Path
) -> list[str]:
    argv = _command_for(
        tmp_path,
        fixture,
        event_name,
        event_file,
        checked_out=fixture.tested,
    )
    index = argv.index("--checked-out")
    del argv[index : index + 2]
    return argv


def _route_with_omitted_checkout(
    tmp_path: Path,
    fixture,
    event_name: str,
    *,
    env: Mapping[str, str],
):
    event = _event(tmp_path, fixture, event_name)
    command = _omit_checkout_command(tmp_path, fixture, event_name, event)
    environment = dict(env)
    environment["PYTHONPATH"] = os.pathsep.join(
        [str(fixture.root), environment["PYTHONPATH"]]
    )
    process = subprocess.run(
        command,
        cwd=str(fixture.root),
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )
    report_path = tmp_path / "report.json"
    assert report_path.exists(), process.stdout + process.stderr
    report = json.loads(report_path.read_text(encoding="utf-8"))
    return process, report


@pytest.mark.parametrize("metadata", ["missing", "null"])
def test_opened_pr_without_merge_metadata_uses_exact_checkout_proof(
    tmp_path: Path, metadata: str
) -> None:
    fixture = _planning_fixture(tmp_path)
    event = _event(tmp_path, fixture, "pull_request")
    payload = json.loads(event.read_text(encoding="utf-8"))
    if metadata == "missing":
        del payload["pull_request"]["merge_commit_sha"]
    else:
        payload["pull_request"]["merge_commit_sha"] = None
    event.write_text(json.dumps(payload), encoding="utf-8")

    result = _route(
        tmp_path,
        fixture,
        "pull_request",
        event,
        checked_out=fixture.tested,
        env=_route_env(tmp_path),
    )

    assert result.returncode == 0, result.output
    assert result.report["route"] == "planning_checks"
    assert result.report["source_commit"] == fixture.source
    assert result.report["tested_commit"] == fixture.tested
    assert result.report["checked_commit"] == fixture.tested
    assert fixture.source != fixture.tested


def test_present_pr_merge_sha_must_agree_with_exact_checkout_input(
    tmp_path: Path,
) -> None:
    fixture = _planning_fixture(tmp_path)
    result = _route_checked(tmp_path, fixture, "pull_request", checked_out=fixture.tested)

    assert result.returncode == 0, result.output
    assert result.report["route"] == "planning_checks"
    assert result.report["source_commit"] == fixture.source
    assert result.report["tested_commit"] == fixture.tested


@pytest.mark.parametrize("event_name", ["pull_request", "merge_group", "push"])
def test_valid_supplied_checkout_identity_supports_all_event_domains(
    tmp_path: Path, event_name: str
) -> None:
    fixture = _planning_fixture(tmp_path)
    result = _route_checked(tmp_path, fixture, event_name, checked_out=fixture.tested)

    assert result.returncode == 0, result.output
    assert result.report["route"] == "planning_checks"
    assert result.report["tested_commit"] == fixture.tested
    expected_source = fixture.source if event_name == "pull_request" else fixture.tested
    assert result.report["source_commit"] == expected_source


@pytest.mark.parametrize(
    ("event_name", "checked_out"),
    [("pull_request", "source"), ("merge_group", "base"), ("push", "base")],
)
def test_contradictory_checkout_input_is_refused_in_every_event_domain(
    tmp_path: Path, event_name: str, checked_out: str
) -> None:
    fixture = _planning_fixture(tmp_path)
    value = fixture.source if checked_out == "source" else fixture.base
    result = _route_checked(
        tmp_path,
        fixture,
        event_name,
        checked_out=value,
        env=_route_env(tmp_path, pytest_status=9),
    )

    assert result.returncode == 9, result.output
    assert result.report["route"] == "full_pytest"
    assert "checked-out input" in result.report["reason"]
    assert result.report["base_commit"] == fixture.base
    assert result.report["source_commit"] == (
        fixture.source if event_name == "pull_request" else fixture.tested
    )
    assert result.report["tested_commit"] == fixture.tested
    assert result.report["checked_commit"] == fixture.tested
    assert result.report["checkout_input"] == value


@pytest.mark.parametrize(
    ("case", "status"),
    [
        ("malformed-input", 9),
        ("unavailable-input", 9),
        ("wrong-input", 9),
        ("source-input", 9),
        ("reversed-parents", 9),
        ("dirty-worktree", 9),
        ("untracked-input", 9),
        ("stale-head", 9),
    ],
)
def test_incomplete_identity_proof_retains_full_fallback(
    tmp_path: Path, case: str, status: int
) -> None:
    fixture = _planning_fixture(tmp_path)
    checked_out = fixture.tested
    if case == "malformed-input":
        result = _route_checked(
            tmp_path,
            fixture,
            "pull_request",
            checked_out=fixture.tested[:39],
            env=_route_env(tmp_path, pytest_status=status),
        )
        process, report = None, result.report
    elif case == "unavailable-input":
        result = _route_checked(
            tmp_path,
            fixture,
            "pull_request",
            checked_out="0" * 40,
            env=_route_env(tmp_path, pytest_status=status),
        )
        process, report = None, result.report
    elif case in {"wrong-input", "source-input", "reversed-parents"}:
        event = _event(tmp_path, fixture, "pull_request")
        payload = json.loads(event.read_text(encoding="utf-8"))
        if case == "wrong-input":
            checked_out = fixture.base
        elif case == "source-input":
            checked_out = fixture.source
        else:
            payload["pull_request"]["base"] = {"sha": fixture.source}
            payload["pull_request"]["head"] = {"sha": fixture.base}
            event.write_text(json.dumps(payload), encoding="utf-8")
        result = _route(
            tmp_path,
            fixture,
            "pull_request",
            event,
            checked_out=checked_out,
            env=_route_env(tmp_path, pytest_status=status),
        )
        process, report = None, result.report
    elif case in {"dirty-worktree", "untracked-input"}:
        target = fixture.root / "untracked" if case == "untracked-input" else fixture.root / "dirty"
        target.write_text("identity input\n", encoding="utf-8")
        result = _route_checked(
            tmp_path,
            fixture,
            "pull_request",
            checked_out=fixture.tested,
            env=_route_env(tmp_path, pytest_status=status),
        )
        process, report = None, result.report
    else:
        _run_local_git(fixture.root, "checkout", fixture.source)
        result = _route_checked(
            tmp_path,
            fixture,
            "pull_request",
            checked_out=fixture.tested,
            env=_route_env(tmp_path, pytest_status=status),
        )
        process, report = None, result.report

    actual_returncode = process.returncode if process is not None else status
    assert actual_returncode == status
    assert report["route"] == "full_pytest"
    assert report["returncode"] == status
    assert report["command"] == ["uv", "run", "pytest", "-q"]
    assert "identity unavailable" in report["reason"]
    if case not in {"dirty-worktree", "untracked-input", "stale-head"}:
        assert report["checked_commit"] in {fixture.tested, checked_out}


@pytest.mark.parametrize("case", ["missing-input", "empty-input"])
def test_absent_checkout_argument_and_empty_workflow_output_reach_fallback(
    tmp_path: Path, case: str
) -> None:
    fixture = _planning_fixture(tmp_path)
    event = _event(tmp_path, fixture, "pull_request")
    payload = json.loads(event.read_text(encoding="utf-8"))
    del payload["pull_request"]["merge_commit_sha"]
    event.write_text(json.dumps(payload), encoding="utf-8")
    environment = _route_env(tmp_path, pytest_status=9)

    if case == "missing-input":
        process, report = _route_with_omitted_checkout(
            tmp_path, fixture, "pull_request", env=environment
        )
        result = None
    else:
        result = _route(
            tmp_path,
            fixture,
            "pull_request",
            event,
            checked_out="",
            env=environment,
        )
        process = None

    actual_returncode = process.returncode if process is not None else result.returncode
    actual_report = report if process is not None else result.report
    assert actual_returncode == 9
    assert actual_report["route"] == "full_pytest"
    assert actual_report["returncode"] == 9
    assert actual_report["command"] == ["uv", "run", "pytest", "-q"]
    assert "checked-out input" in actual_report["reason"]


def test_planning_refusal_keeps_failed_planning_route(tmp_path: Path) -> None:
    fixture = _planning_fixture(tmp_path, update_hash=False)
    result = _route_checked(tmp_path, fixture, "pull_request", checked_out=fixture.tested)

    assert result.returncode == 2, result.output
    assert result.report["route"] == "planning_checks"
    assert result.report["verdict"] == "fail"
    assert "stale trio hash" in result.report["reason"]


@pytest.mark.parametrize("path", ["factory/runtime_probe.py", "tests/probe.py", "unknown.bin"])
def test_non_planning_content_retains_full_fallback(
    tmp_path: Path, path: str
) -> None:
    fixture = _new_fixture(tmp_path)
    target = fixture.root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("non-planning\n", encoding="utf-8")
    _run_local_git(fixture.root, "add", ".")
    _run_local_git(fixture.root, "commit", "-m", "non-planning")
    fixture.source = _run_local_git(fixture.root, "rev-parse", "HEAD")
    _merge_into_tested(fixture)

    result = _route_checked(
        tmp_path,
        fixture,
        "push",
        checked_out=fixture.tested,
        env=_route_env(tmp_path, pytest_status=11),
    )

    assert result.returncode == 11, result.output
    assert result.report["route"] == "full_pytest"
    assert result.report["reason"] == "mixed/non-planning path"
    assert result.report["command"] == ["uv", "run", "pytest", "-q"]


def _bounded_failure_env(tmp_path: Path) -> Mapping[str, str]:
    environment = dict(_route_env(tmp_path, pytest_status=1))
    fake_uv = Path(environment["PATH"].split(os.pathsep)[0]) / "uv"
    seed = tmp_path / "bounded_failure_test.py"
    seed.write_text(
        "def test_bounded_failure_seed():\n"
        '    assert False, "bounded failure seed reached the parent"\n',
        encoding="utf-8",
    )
    fake_uv.write_text(
        "#!/bin/sh\n"
        'if [ "$1 $2" = "run pytest" ]; then\n'
        '  exec "$REAL_UV" run pytest -q "$BOUNDED_PYTEST"\n'
        "fi\n"
        'exec "$REAL_UV" "$@"\n',
        encoding="utf-8",
    )
    fake_uv.chmod(0o755)
    environment["BOUNDED_PYTEST"] = str(seed)
    environment["REAL_UV"] = shutil.which("uv")
    return environment


def test_failing_fallback_child_streams_and_status_reach_parent(tmp_path: Path) -> None:
    fixture = _planning_fixture(tmp_path)
    event = _event(tmp_path, fixture, "pull_request")
    payload = json.loads(event.read_text(encoding="utf-8"))
    del payload["pull_request"]["merge_commit_sha"]
    event.write_text(json.dumps(payload), encoding="utf-8")
    environment = _bounded_failure_env(tmp_path)
    environment = dict(environment)
    environment["PYTHONPATH"] = os.pathsep.join(
        [str(fixture.root), environment["PYTHONPATH"]]
    )
    command = _command_for(
        tmp_path,
        fixture,
        "pull_request",
        event,
        checked_out="",
    )

    process = subprocess.run(
        command,
        cwd=str(fixture.root),
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )
    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    combined = process.stdout + process.stderr

    assert process.returncode == 1
    assert report["route"] == "full_pytest"
    assert report["returncode"] == 1
    assert report["command"] == ["uv", "run", "pytest", "-q"]
    assert "FAILED" in combined
    assert "test_bounded_failure_seed" in combined
    assert "bounded failure seed reached the parent" in combined


def _step_by_id(steps: list[dict[str, Any]], step_id: str) -> dict[str, Any]:
    matches = [step for step in steps if step.get("id") == step_id]
    assert len(matches) == 1, f"expected one {step_id} step"
    return matches[0]


def _required_surface(workflow: dict[str, Any]) -> None:
    if 'worker' in workflow.get('jobs', {}):
        return _activation_policy(workflow)

    steps = workflow["jobs"]["test"]["steps"]
    route = _step_by_id(steps, "route")
    assert route["run"] == (
        "uv run python scripts/ci_evidence/planning_only.py "
        "--event-name ${{ github.event_name }} "
        "--event-file ${{ github.event_path }} "
        '--checked-out "${{ steps.checkout.outputs.commit }}" '
        "--repo-root . --report planning-only-route.json"
    )
    upload = _step_by_id(steps, "upload-route-report")
    assert upload["if"] == "always()"
    assert upload["uses"] == f"actions/upload-artifact@{UPLOAD_SHA}"
    assert upload["with"] == {
        "name": (
            "ergane-230-route-"
            "${{ github.run_id }}-${{ github.run_attempt }}-${{ github.job }}"
        ),
        "path": "planning-only-route.json",
        "retention-days": 7,
        "if-no-files-found": "error",
    }


def test_route_report_upload_is_always_run_and_exact(tmp_path: Path) -> None:
    _required_surface(yaml.safe_load(WORKFLOW.read_text(encoding="utf-8")))


@pytest.mark.parametrize(
    ("kind", "edit"),
    [
        ("missing-checkout", lambda route: route.update(
            {"run": route["run"].replace(" --checked-out \"${{ steps.checkout.outputs.commit }}\"", "")}
        )),
        ("unquoted-checkout", lambda route: route.update(
            {"run": route["run"].replace(' --checked-out "${{ steps.checkout.outputs.commit }}"', " --checked-out ${{ steps.checkout.outputs.commit }}")}
        )),
        ("wrong-checkout", lambda route: route.update(
            {"run": route["run"].replace(CHECKOUT_EXPRESSION, "${{ github.sha }}")}
        )),
    ],
)
def test_workflow_checkout_binding_mutations_fail(
    tmp_path: Path, kind: str, edit
) -> None:
    workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    route = _step_by_id(workflow["jobs"]["test"]["steps"], "route")
    edit(route)
    path = tmp_path / f"{kind}.yml"
    path.write_text(yaml.safe_dump(workflow, sort_keys=False), encoding="utf-8")
    with pytest.raises(AssertionError):
        _required_surface(yaml.safe_load(path.read_text(encoding="utf-8")))


@pytest.mark.parametrize(
    ("kind", "edit"),
    [
        ("missing-upload", lambda upload: upload.clear()),
        ("conditional-upload", lambda upload: upload.update({"if": "success()"})),
        ("wrong-path", lambda upload: upload["with"].update({"path": "shadow/**"})),
        ("missing-evidence-tolerance", lambda upload: upload["with"].update({"if-no-files-found": "warn"})),
        ("wrong-retention", lambda upload: upload["with"].update({"retention-days": 30})),
        ("job-name-lost", lambda upload: upload["with"].update({"name": "ergane-230-route"})),
        ("unpinned-upload", lambda upload: upload.update({"uses": "actions/upload-artifact@v4"})),
    ],
)
def test_workflow_upload_mutations_fail(tmp_path: Path, kind: str, edit) -> None:
    workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    upload = _step_by_id(workflow["jobs"]["test"]["steps"], "upload-route-report")
    edit(upload)
    path = tmp_path / f"{kind}.yml"
    path.write_text(yaml.safe_dump(workflow, sort_keys=False), encoding="utf-8")
    with pytest.raises(AssertionError):
        _required_surface(yaml.safe_load(path.read_text(encoding="utf-8")))

def _activation_policy(workflow):
    expected = yaml.safe_load((REPO_ROOT / "docs/ci/activation-template.yml").read_text(encoding='utf-8'))
    assert workflow == expected, "activated workflow is not the reviewed hash-bound stage"
    return workflow
