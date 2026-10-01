"""Independent identity, failure and evidence controls for required CI."""

from __future__ import annotations

import json
import os
import hashlib
import subprocess
from pathlib import Path
from typing import Any, Mapping

import pytest
import yaml

from tests.test_229_planning_only_ci import (
    REAL_UV,
    _event_file,
    _git,
    _merge_into_tested,
    _new_fixture,
    _planning_change,
    _commit,
    _route_env,
)


REPO_ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "test.yml"
UPLOAD_SHA = "ea165f8d65b6e75b540449e92b4886f43607fa02"
ROUTE_TOKEN = "${{ steps.checkout.outputs.commit }}"
TRIO_DIR = REPO_ROOT / "specs" / "230-required-ci-proves-opened-pr-identity-and-keeps-failures"


def _load_workflow() -> dict[str, Any]:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _assert_route_evidence_surface(workflow: dict[str, Any]) -> None:
    job = workflow["jobs"]["test"]
    steps = job["steps"]
    route = next((step for step in steps if step.get("id") == "route"), None)
    upload = next((step for step in steps if step.get("id") == "route-evidence"), None)
    assert route is not None
    assert upload is not None
    assert route["run"].count("--checked-out") == 1
    assert "--checked-out ${{ steps.checkout.outputs.commit }}" in route["run"]
    assert route.get("continue-on-error") is not True
    assert upload.get("if") == "always()"
    assert upload.get("continue-on-error") is not True
    assert upload.get("uses") == f"actions/upload-artifact@{UPLOAD_SHA}"
    assert upload.get("with") == {
        "name": "ergane-route-${{ github.run_id }}-${{ github.run_attempt }}-${{ github.job }}",
        "path": "planning-only-route.json",
        "retention-days": 7,
        "if-no-files-found": "error",
    }


def _render_checked_command(
    tmp_path: Path,
    fixture,
    event_name: str,
    event_file: Path,
    checked_out: str,
) -> list[str]:
    route = next(
        step for step in _load_workflow()["jobs"]["test"]["steps"] if step.get("id") == "route"
    )
    rendered = route["run"].replace("${{ github.event_name }}", event_name)
    rendered = rendered.replace("${{ github.event_path }}", str(event_file))
    if checked_out:
        rendered = rendered.replace(ROUTE_TOKEN, checked_out)
    else:
        rendered = rendered.replace(f"--checked-out {ROUTE_TOKEN}", "--checked-out=")
    argv = rendered.split()
    assert argv[-4:] == ["--repo-root", ".", "--report", "planning-only-route.json"], argv
    argv[-1] = str(tmp_path / "report.json")
    return ["uv", "run", "python", fixture.root.joinpath(argv[3]), *argv[4:]]


def _route_checked(
    tmp_path: Path,
    fixture,
    event_name: str,
    event_file: Path,
    checked_out: str,
    *,
    env: Mapping[str, str],
):
    environment = dict(env)
    environment["PYTHONPATH"] = os.pathsep.join([str(fixture.root), environment.get("PYTHONPATH", "")])
    process = subprocess.run(
        _render_checked_command(tmp_path, fixture, event_name, event_file, checked_out),
        cwd=fixture.root,
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )
    report_path = tmp_path / "report.json"
    report = (
        json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else {}
    )
    return process.returncode, report, process.stdout + process.stderr


def _opened_fixture(tmp_path: Path, metadata: object, *, missing: bool = False):
    fixture = _new_fixture(tmp_path)
    fixture.source = _planning_change(fixture)
    _merge_into_tested(fixture)
    event = _event_file(tmp_path / "event", "pull_request", fixture)
    payload = json.loads(event.read_text(encoding="utf-8"))
    if missing:
        payload["pull_request"].pop("merge_commit_sha")
    else:
        payload["pull_request"]["merge_commit_sha"] = metadata
    event.write_text(json.dumps(payload), encoding="utf-8")
    return fixture, event


@pytest.mark.parametrize("metadata", ["missing", None], ids=["missing", "null"])
def test_opened_pr_missing_metadata_uses_exact_supplied_merge_proof(
    tmp_path: Path, metadata: object
) -> None:
    fixture, event = _opened_fixture(tmp_path, metadata, missing=metadata == "missing")
    result = _route_checked(
        tmp_path,
        fixture,
        "pull_request",
        event,
        fixture.tested,
        env=_route_env(tmp_path),
    )
    status, report, output = result
    assert status == 0, output
    assert report["route"] == "planning_checks"
    assert report["base_commit"] == fixture.base
    assert report["source_commit"] == fixture.source
    assert report["tested_commit"] == fixture.tested
    assert report["checked_commit"] == fixture.tested


def test_non_null_opened_merge_metadata_must_agree_with_supplied_checkout(
    tmp_path: Path,
) -> None:
    fixture, event = _opened_fixture(tmp_path, "present")
    payload = json.loads(event.read_text(encoding="utf-8"))
    payload["pull_request"]["merge_commit_sha"] = fixture.tested
    event.write_text(json.dumps(payload), encoding="utf-8")
    status, report, output = _route_checked(
        tmp_path,
        fixture,
        "pull_request",
        event,
        fixture.tested,
        env=_route_env(tmp_path),
    )
    assert status == 0, output
    assert report["route"] == "planning_checks"


@pytest.mark.parametrize(
    ("event_name", "shape"),
    [
        ("pull_request", "pull_request"),
        ("merge_group", "merge_group"),
        ("push", "push"),
    ],
)
def test_contradictory_checkout_input_is_refused_in_every_event_domain(
    tmp_path: Path, event_name: str, shape: str
) -> None:
    fixture = _new_fixture(tmp_path)
    fixture.source = _planning_change(fixture)
    _merge_into_tested(fixture)
    event = _event_file(tmp_path / "event", shape, fixture)
    status, report, output = _route_checked(
        tmp_path,
        fixture,
        event_name,
        event,
        fixture.source,
        env=_route_env(tmp_path, pytest_status=7),
    )
    assert status == 7, output
    assert report["route"] == "full_pytest"
    assert "contradicts" in report["reason"]


@pytest.mark.parametrize(
    ("kind", "checked_out"),
    [
        ("missing", ""),
        ("malformed", "not-a-commit"),
        ("source", "source"),
        ("unavailable", "f" * 40),
    ],
)
def test_incomplete_checkout_proof_keeps_full_fallback(
    tmp_path: Path, kind: str, checked_out: str
) -> None:
    fixture, event = _opened_fixture(tmp_path, "missing", missing=True)
    checked_out = fixture.source if checked_out == "source" else checked_out
    status, report, output = _route_checked(
        tmp_path,
        fixture,
        "pull_request",
        event,
        checked_out,
        env=_route_env(tmp_path, pytest_status=9),
    )
    assert status == 9, output
    assert report["route"] == "full_pytest"
    assert report["reason"].startswith("identity unavailable:")


def test_wrong_or_reversed_merge_parents_are_refused(tmp_path: Path) -> None:
    fixture, event = _opened_fixture(tmp_path, "missing", missing=True)
    tree = _git(fixture.root, "rev-parse", f"{fixture.tested}^{{tree}}")
    env = {
        "GIT_AUTHOR_NAME": "Fixture",
        "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
        "GIT_COMMITTER_NAME": "Fixture",
        "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
    }
    for kind, parents in (
        ("wrong", [fixture.base, fixture.base]),
        ("reversed", [fixture.source, fixture.base]),
    ):
        (tmp_path / kind).mkdir()
        arguments = ["git", "-C", str(fixture.root), "commit-tree", tree]
        for parent in parents:
            arguments.extend(["-p", parent])
        arguments.extend(["-m", f"wrong-{kind}"])
        tested = subprocess.run(arguments, check=True, capture_output=True, text=True, env={**os.environ, **env}).stdout.strip()
        _git(fixture.root, "checkout", tested)
        status, report, output = _route_checked(
            tmp_path / kind,
            fixture,
            "pull_request",
            event,
            tested,
            env=_route_env(tmp_path / kind, pytest_status=11),
        )
        assert status == 11, output
        assert report["route"] == "full_pytest"
        assert "parent" in report["reason"]


def test_dirty_untracked_or_stale_head_input_falls_back(tmp_path: Path) -> None:
    for kind in ("dirty", "untracked"):
        directory = tmp_path / kind
        directory.mkdir()
        fixture, event = _opened_fixture(directory, "missing", missing=True)
        path = fixture.root / ("dirty.txt" if kind == "dirty" else "untracked.txt")
        path.write_text("uncommitted\n", encoding="utf-8")
        (directory / "route").mkdir()
        status, report, output = _route_checked(
            directory / "route",
            fixture,
            "pull_request",
            event,
            fixture.tested,
            env=_route_env(directory / "route", pytest_status=12),
        )
        assert status == 12, output
        assert report["route"] == "full_pytest"
        assert "dirty or has untracked input" in report["reason"]


@pytest.mark.parametrize(
    ("kind", "route", "reason"),
    [
        ("mixed", "full_pytest", "mixed/non-planning path"),
        ("code", "full_pytest", "mixed/non-planning path"),
        ("unknown", "full_pytest", "mixed/non-planning path"),
        ("refused", "planning_checks", "planning validation refused"),
    ],
)
def test_conservative_content_routing_is_independent_of_opened_identity(
    tmp_path: Path, kind: str, route: str, reason: str
) -> None:
    fixture, event = _opened_fixture(tmp_path, "missing", missing=True)
    if kind == "refused":
        (fixture.root / "specs" / "229-planning-only-changes-run-planning-checks" / "plan.md").unlink()
    else:
        relative = {"mixed": "docs/readme.md", "code": "factory/probe.py", "unknown": "unknown.bin"}[kind]
        path = fixture.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("probe\n", encoding="utf-8")
    fixture.source = _commit(fixture.root, kind)
    _merge_into_tested(fixture)
    event = _event_file(tmp_path / "changed-event", "push", fixture)
    status, report, output = _route_checked(
        tmp_path,
        fixture,
        "push",
        event,
        fixture.tested,
        env=_route_env(tmp_path, pytest_status=13),
    )
    expected_status = 13 if route == "full_pytest" else 2
    assert status == expected_status, output
    assert report["route"] == route
    assert reason in report["reason"]


def test_real_failing_pytest_child_reaches_router_streams_and_report(tmp_path: Path) -> None:
    fixture, event = _opened_fixture(tmp_path, "missing", missing=True)
    event.write_text(json.dumps({"not": "an exact event"}), encoding="utf-8")
    seed = tmp_path / "seed_test.py"
    seed.write_text(
        "def test_bounded_required_route_failure():\n"
        "    assert 1 == 2, 'bounded required-route failure'\n",
        encoding="utf-8",
    )
    fake_bin = tmp_path / "bounded-bin"
    fake_bin.mkdir()
    (fake_bin / "uv").write_text(
        f"""#!/bin/sh\nif [ "$1 $2" = 'run pytest' ]; then\n  exec {REAL_UV} run pytest -q {seed}\nfi\nexec {REAL_UV} "$@"\n""",
        encoding="utf-8",
    )
    (fake_bin / "uv").chmod(0o755)
    environment = dict(os.environ)
    environment["PATH"] = f"{fake_bin}{os.pathsep}{environment.get('PATH', '')}"
    status, report, output = _route_checked(
        tmp_path,
        fixture,
        "pull_request",
        event,
        fixture.tested,
        env=environment,
    )
    assert status == 1, output
    assert report["route"] == "full_pytest"
    assert report["verdict"] == "fail"
    assert report["returncode"] == 1
    assert report["command"] == ["uv", "run", "pytest", "-q"]
    assert "seed_test.py::test_bounded_required_route_failure" in output
    assert "bounded required-route failure" in output


@pytest.mark.parametrize(
    ("kind", "edit"),
    [
        ("checkout-binding", lambda route: route.update({"run": route["run"].replace(f"--checked-out {ROUTE_TOKEN}", "")})),
        ("upload-missing", lambda workflow: workflow["jobs"]["test"]["steps"].pop(-1)),
        ("upload-skip", lambda upload: upload.pop("if")),
        ("upload-action", lambda upload: upload.update({"uses": "actions/upload-artifact@v4"})),
        ("upload-name", lambda upload: upload["with"].update({"name": "ergane-route"})),
        ("upload-path", lambda upload: upload["with"].update({"path": "event.json"})),
        ("upload-retention", lambda upload: upload["with"].update({"retention-days": 30})),
        ("upload-missing-files", lambda upload: upload["with"].update({"if-no-files-found": "warn"})),
        ("upload-masking", lambda upload: upload.update({"continue-on-error": True})),
    ],
)
def test_route_evidence_bindings_are_independently_controlled(
    tmp_path: Path, kind: str, edit
) -> None:
    document = _load_workflow()
    if kind == "checkout-binding":
        edit(next(step for step in document["jobs"]["test"]["steps"] if step.get("id") == "route"))
    elif kind == "upload-missing":
        edit(document)
    else:
        edit(next(step for step in document["jobs"]["test"]["steps"] if step.get("id") == "route-evidence"))
    path = tmp_path / f"{kind}.yml"
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
    with pytest.raises(AssertionError):
        _assert_route_evidence_surface(yaml.safe_load(path.read_text(encoding="utf-8")))


def test_actual_required_route_and_upload_surface_is_declared() -> None:
    _assert_route_evidence_surface(_load_workflow())


@pytest.mark.parametrize(
    ("name", "sha256"),
    [
        ("spec.md", "f5dcebe5399e2a30cf898319fef6fff29647f5b17018c0c7e485d11494ef8131"),
        ("plan.md", "30758965a25d2ec66afc815e609a5d11357d8f67a6e46255952dd92090d5de65"),
        ("tasks.md", "23c73e0204099bfb9e81e0df66437e126c7ea1e8cecb954b662ee122fccb1998"),
    ],
)
def test_approved_trio_is_exact(name: str, sha256: str) -> None:
    assert hashlib.sha256((TRIO_DIR / name).read_bytes()).hexdigest() == sha256
