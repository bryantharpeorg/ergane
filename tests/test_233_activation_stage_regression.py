"""Real activation application, active-stage policy, and rollback controls."""

from __future__ import annotations

import copy
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import pytest
import yaml

from scripts.ci_evidence import prepare_activation
from tests.test_221_activation_patch import _activation_baseline, _packet
from tests.test_227_hosted_shadow_execution import _fixture as shadow_fixture


REPO_ROOT = Path(__file__).resolve().parents[1]
SERIAL_WORKFLOW = REPO_ROOT / "tests/fixtures/233_serial_workflow.yml"
TEMPLATE = REPO_ROOT / "docs/ci/activation-template.yml"
SEVEN_MODULES = (
    "tests/test_185_required_ci_headroom.py",
    "tests/test_220_shadow_workflow.py",
    "tests/test_221_activation_patch.py",
    "tests/test_221_pilot_protocol.py",
    "tests/test_227_hosted_shadow_execution.py",
    "tests/test_229_planning_only_ci.py",
    "tests/test_230_required_ci_evidence.py",
)
EXPECTED_CASES = 160
OLD_CUTOFF_SECONDS = 1.0
ALIGNED_CUTOFF_SECONDS = 2.0


def _load_yaml(path: Path) -> dict[str, Any]:
    value = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(value, dict)
    return value


def _step(job: dict[str, Any], step_id: str) -> dict[str, Any]:
    step = next((entry for entry in job.get("steps", []) if entry.get("id") == step_id), None)
    assert isinstance(step, dict), f"missing step {step_id}"
    return step


def _optional_step(job: dict[str, Any], step_id: str) -> dict[str, Any] | None:
    return next((entry for entry in job.get("steps", []) if entry.get("id") == step_id), None)


def _job(workflow: dict[str, Any], name: str) -> dict[str, Any]:
    job = workflow.get("jobs", {}).get(name)
    assert isinstance(job, dict), f"missing job {name}"
    return job


def _active_workflow_policy(workflow: dict[str, Any]) -> None:
    assert workflow.get("name") == "test", "active workflow identity"
    assert list(workflow.get("jobs", {})) == ["route", "test", "collect", "worker"], (
        "active job layout must remain route, test, collect, worker"
    )
    assert workflow.get("permissions") == {"contents": "read", "actions": "write"}, (
        "active workflow permissions"
    )
    assert "concurrency" not in workflow, "active workflow must not add queue concurrency"

    route = _job(workflow, "route")
    assert route.get("if") == "always()", "active route job cannot be skipped"
    assert route.get("timeout-minutes") == 60, "active route deadline"
    assert _step(route, "checkout")["with"]["fetch-depth"] == 0, "active checkout depth"
    route_command = _step(route, "route")["run"]
    assert "prepare_activation route" in route_command, "active route command"
    assert "--checked-out '${{ steps.checkout.outputs.commit }}'" in route_command, (
        "active route checkout identity is not bound"
    )
    assert _step(route, "upload-route-report")["if"] == "always()", "route evidence must upload"

    test = _job(workflow, "test")
    assert test.get("if") == "always()", "required test job cannot be skipped"
    assert test.get("needs") == ["route", "collect", "worker"], "active dependency layout"
    assert test.get("timeout-minutes") == 60, "required test deadline must remain 60 minutes"
    serial = _step(test, "serial")
    assert serial["if"] == "github.event_name == 'push' && needs.route.outputs.route == 'full_pytest'", (
        "protected serial step cannot be skipped"
    )
    assert "--timeout-seconds 3300" in serial["run"], "protected serial recorder deadline must be 3300"
    assert "--timeout-seconds 1800" not in serial["run"], "protected serial recorder deadline drift"
    upload_serial = _optional_step(test, "upload-serial")
    assert isinstance(upload_serial, dict) and upload_serial["if"].startswith("always()"), (
        "mandatory serial evidence upload is missing"
    )
    upload_aggregate = _optional_step(test, "upload-aggregate")
    assert isinstance(upload_aggregate, dict) and upload_aggregate["if"].startswith("always()"), (
        "mandatory aggregate evidence upload is missing"
    )
    preflight = _step(test, "preflight")["run"]
    assert "skipped|cancelled|missing|failure" in preflight, "dependency failures cannot be masked"
    aggregate = _step(test, "aggregate")
    assert aggregate.get("continue-on-error") is not True, "exit masking is prohibited"
    assert aggregate["run"].endswith("--output .activation/aggregate.json"), "aggregate command"

    collect = _job(workflow, "collect")
    assert collect.get("needs") == ["route"], "collection dependency"
    assert collect.get("timeout-minutes") == 15, "collection deadline"
    assert _step(collect, "source-checkout")["with"]["ref"] == "${{ github.event.pull_request.head.sha }}", (
        "pull-request source identity drift"
    )
    assert _step(collect, "source-checkout-merge-group")["with"]["ref"] == "${{ github.event.merge_group.head_sha }}", (
        "merge-group source identity drift"
    )
    plan = _step(collect, "plan")["run"]
    assert '--checkout-sha "${{ steps.checkout.outputs.commit }}"' in plan, (
        "collection checkout identity is not bound"
    )
    assert _step(collect, "upload")["if"] == "always()", "collection evidence must upload"

    worker = _job(workflow, "worker")
    assert worker.get("needs") == ["collect"], "worker dependency"
    assert worker.get("timeout-minutes") == 60, "active worker whole-job deadline"
    strategy = worker.get("strategy", {})
    assert strategy.get("matrix", {}).get("partition") == [0, 1, 2, 3], (
        "worker envelope must be exactly four non-overlapping workers"
    )
    assert strategy.get("max-parallel") == 4, "worker overlap bound must remain four"
    worker_command = _step(worker, "test")["run"]
    assert '--checkout-sha "${{ steps.checkout.outputs.commit }}"' in worker_command, (
        "worker checkout identity is not bound"
    )
    assert '--source-head "$SOURCE_HEAD"' in worker_command, "worker source identity is not event-bound"
    assert "--timeout-seconds 1800" in worker_command, "active worker deadline must remain 1800"
    assert "-n " not in worker_command, "worker command must remain a single partition execution"
    assert _step(worker, "upload")["if"] == "always()", "worker evidence must upload"

    assert workflow == _load_yaml(TEMPLATE), "activated workflow is not the reviewed hash-bound stage"


def _copy_repository(destination: Path) -> None:
    ignored = {".git", ".venv", ".cache", ".pytest_cache", ".ruff_cache", "__pycache__"}
    clone = subprocess.run(
        ["git", "clone", "--no-hardlinks", str(REPO_ROOT), str(destination)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert clone.returncode == 0, clone.stdout + clone.stderr
    shutil.copytree(
        REPO_ROOT,
        destination,
        dirs_exist_ok=True,
        ignore=lambda _directory, names: {name for name in names if name in ignored},
    )


def _git(root: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    process = subprocess.run(
        ["git", "-C", str(root), *arguments],
        capture_output=True,
        text=True,
        check=False,
    )
    assert process.returncode == 0, process.stdout + process.stderr
    return process


def _apply_patch(root: Path, patch_path: Path) -> None:
    process = subprocess.run(
        ["git", "-C", str(root), "apply", "-p0", str(patch_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert process.returncode == 0, process.stdout + process.stderr


def _collected_ids(root: Path) -> tuple[str, ...]:
    environment = os.environ.copy()
    environment.pop("VIRTUAL_ENV", None)
    environment["UV_LINK_MODE"] = "copy"
    process = subprocess.run(
        ["uv", "run", "pytest", "--collect-only", "-q", *SEVEN_MODULES],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
        env=environment,
    )
    assert process.returncode == 0, process.stdout + process.stderr
    module = ""
    ids = []
    for line in process.stdout.splitlines():
        module_match = re.search(r"<Module (.+)>$", line)
        function_match = re.search(r"<Function (.+)>$", line)
        if module_match:
            module = module_match.group(1)
        elif function_match:
            ids.append(f"tests/{module}::{function_match.group(1)}")
    ids_tuple = tuple(ids)
    assert len(ids_tuple) == EXPECTED_CASES, process.stdout
    assert len(set(ids_tuple)) == len(ids_tuple), process.stdout
    return ids_tuple


def _child_outcomes(junit_path: Path) -> dict[str, str]:
    cases = ET.parse(junit_path).getroot().findall(".//testcase")
    outcomes: dict[str, str] = {}
    for case in cases:
        classname = case.attrib.get("classname", "").replace(".", "/") + ".py"
        name = classname + "::" + case.attrib.get("name", "")
        if any(case.find(tag) is not None for tag in ("failure", "error", "skipped")):
            outcomes[name] = "not-passed"
        else:
            outcomes[name] = "passed"
    assert len(outcomes) == EXPECTED_CASES, f"collected {len(outcomes)} child cases"
    return outcomes


@dataclass
class ActivationStage:
    review: Path
    activated: Path
    original_bytes: dict[Path, bytes]
    manifest: dict[str, Any]
    source_ids: tuple[str, ...]
    active_ids: tuple[str, ...]
    child: subprocess.CompletedProcess[str]
    child_outcomes: dict[str, str]


def _activation_fixture(output_root: Path) -> Path:
    output_root.mkdir(parents=True)
    packet_path = output_root / "proposal.json"
    packet_path.write_text(json.dumps(_packet()), encoding="utf-8")
    return prepare_activation.prepare(REPO_ROOT, packet_path, output_root / "review")


@pytest.fixture(scope="module")
def activation_stage(tmp_path_factory: pytest.TempPathFactory) -> ActivationStage:
    tmp_path = tmp_path_factory.mktemp("activation-stage")
    review = _activation_fixture(tmp_path / "generator")
    manifest = prepare_activation._read_json(review / "review-packet.json", "review packet")
    original_bytes = {
        REPO_ROOT / prepare_activation.WORKFLOW_PATH: (
            REPO_ROOT / prepare_activation.WORKFLOW_PATH
        ).read_bytes(),
        **{
            REPO_ROOT / relative: (REPO_ROOT / relative).read_bytes()
            for relative in prepare_activation.POLICY_OWNER_PATHS
        },
    }
    activated = tmp_path / "activated"
    _copy_repository(activated)
    _git(activated, "config", "user.name", "Activation Stage Control")
    _git(activated, "config", "user.email", "activation-stage@example.invalid")
    _apply_patch(activated, review / "forward.patch")
    for relative in prepare_activation.POLICY_OWNER_PATHS:
        _apply_patch(activated, review / "policy-forward" / relative)
    assert (activated / prepare_activation.WORKFLOW_PATH).read_bytes() == TEMPLATE.read_bytes()
    _git(activated, "add", ".")
    _git(activated, "commit", "-qm", "activated stage")

    source_ids = _collected_ids(REPO_ROOT)
    active_ids = _collected_ids(activated)
    assert source_ids == active_ids
    junit_path = tmp_path / "active-modules.xml"
    command = ["uv", "run", "pytest", "-q", *SEVEN_MODULES, f"--junit-xml={junit_path}"]
    assert Path(__file__).name not in command
    child_environment = os.environ | {
        "VIRTUAL_ENV": str(activated / ".venv"),
        "UV_LINK_MODE": "copy",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    child = subprocess.run(
        command,
        cwd=activated,
        capture_output=True,
        text=True,
        check=False,
        env=child_environment,
    )
    assert child.returncode == 0, child.stdout + child.stderr
    outcomes = _child_outcomes(junit_path)
    assert set(outcomes) == set(source_ids)
    assert set(outcomes.values()) == {"passed"}, child.stdout + child.stderr
    return ActivationStage(
        review=review,
        activated=activated,
        original_bytes=original_bytes,
        manifest=manifest,
        source_ids=source_ids,
        active_ids=active_ids,
        child=child,
        child_outcomes=outcomes,
    )


def test_real_generator_executes_all_original_cases_on_active_stage(
    activation_stage: ActivationStage,
) -> None:
    manifest = activation_stage.manifest
    assert manifest["baseline"]["workflow_sha256"] == prepare_activation._sha256_file(SERIAL_WORKFLOW)
    assert manifest["candidate"]["template"]["sha256"] == prepare_activation._sha256_file(TEMPLATE)
    assert manifest["activation_patch"]["sha256"] == prepare_activation._sha256_file(
        activation_stage.review / "forward.patch"
    )
    assert set(manifest["policy_patches"]["forward"]) == {
        path.as_posix() for path in prepare_activation.POLICY_OWNER_PATHS
    }
    assert activation_stage.source_ids == activation_stage.active_ids
    assert len(activation_stage.source_ids) == EXPECTED_CASES
    assert activation_stage.child.returncode == 0
    assert len(activation_stage.child_outcomes) == EXPECTED_CASES
    assert set(activation_stage.child_outcomes) == set(activation_stage.source_ids)
    assert set(activation_stage.child_outcomes.values()) == {"passed"}


def test_active_baseline_is_valid() -> None:
    _active_workflow_policy(_load_yaml(TEMPLATE))


@pytest.mark.parametrize(
    ("kind", "edit", "message"),
    [
        ("job-skip", lambda value: value["jobs"]["route"].update({"if": "false"}), "active route job cannot be skipped"),
        ("step-skip", lambda value: _step(_job(value, "test"), "serial").update({"if": "false"}), "protected serial step cannot be skipped"),
        ("exit-masked", lambda value: _step(_job(value, "test"), "aggregate").update({"continue-on-error": True}), "exit masking is prohibited"),
        ("identity-drift", lambda value: _step(_job(value, "worker"), "test").update({"run": _step(_job(value, "worker"), "test")["run"].replace('${{ steps.checkout.outputs.commit }}', '${{ github.event.after }}')}), "worker checkout identity is not bound"),
        ("missing-evidence", lambda value: _job(value, "test")["steps"].remove(_step(_job(value, "test"), "upload-serial")), "mandatory serial evidence upload is missing"),
        ("five-workers", lambda value: _job(value, "worker")["strategy"].update({"matrix": {"partition": [0, 1, 2, 3, 4]}, "max-parallel": 5}), "worker envelope must be exactly four non-overlapping workers"),
        ("nested-fanout", lambda value: _step(_job(value, "worker"), "test").update({"run": _step(_job(value, "worker"), "test")["run"] + " -n 4"}), "worker command must remain a single partition execution"),
        ("dependency-failure", lambda value: _step(_job(value, "test"), "preflight").update({"run": _step(_job(value, "test"), "preflight")["run"].replace("skipped|cancelled|missing|failure", "skipped|cancelled|missing")}), "dependency failures cannot be masked"),
        ("serial-deadline", lambda value: _step(_job(value, "test"), "serial").update({"run": _step(_job(value, "test"), "serial")["run"].replace("--timeout-seconds 3300", "--timeout-seconds 1800")}), "protected serial recorder deadline must be 3300"),
        ("worker-deadline", lambda value: _step(_job(value, "worker"), "test").update({"run": _step(_job(value, "worker"), "test")["run"].replace("--timeout-seconds 1800", "--timeout-seconds 1900")}), "active worker deadline must remain 1800"),
    ],
)
def test_active_protection_mutations_reach_owner_diagnostics(
    kind: str, edit: Callable[[dict[str, Any]], None], message: str
) -> None:
    controlled = copy.deepcopy(_load_yaml(TEMPLATE))
    edit(controlled)
    with pytest.raises(AssertionError, match=re.escape(message)):
        _active_workflow_policy(controlled)


def test_exact_inverse_restores_every_patch_owned_byte(activation_stage: ActivationStage) -> None:
    _apply_patch(activation_stage.activated, activation_stage.review / "rollback.patch")
    for relative in prepare_activation.POLICY_OWNER_PATHS:
        _apply_patch(activation_stage.activated, activation_stage.review / "policy-rollback" / relative)
    for path, original in activation_stage.original_bytes.items():
        relative = path.relative_to(REPO_ROOT)
        assert (activation_stage.activated / relative).read_bytes() == original


def test_real_generator_executes_all_original_cases_on_restored_stage(
    activation_stage: ActivationStage,
) -> None:
    restored = activation_stage.activated.parent / "restored"
    _copy_repository(restored)
    _apply_patch(restored, activation_stage.review / "forward.patch")
    for relative in prepare_activation.POLICY_OWNER_PATHS:
        _apply_patch(restored, activation_stage.review / "policy-forward" / relative)
    _apply_patch(restored, activation_stage.review / "rollback.patch")
    for relative in prepare_activation.POLICY_OWNER_PATHS:
        _apply_patch(restored, activation_stage.review / "policy-rollback" / relative)
    for path, original in activation_stage.original_bytes.items():
        relative = path.relative_to(REPO_ROOT)
        assert (restored / relative).read_bytes() == original

    restored_ids = _collected_ids(restored)
    assert restored_ids == activation_stage.source_ids
    assert restored_ids == activation_stage.active_ids
    junit_path = restored.parent / "restored-modules.xml"
    command = ["uv", "run", "pytest", "-q", *SEVEN_MODULES, f"--junit-xml={junit_path}"]
    assert Path(__file__).name not in command
    child_environment = os.environ | {
        "VIRTUAL_ENV": str(restored / ".venv"),
        "UV_LINK_MODE": "copy",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    child = subprocess.run(
        command,
        cwd=restored,
        capture_output=True,
        text=True,
        check=False,
        env=child_environment,
    )
    assert child.returncode == 0, child.stdout + child.stderr
    outcomes = _child_outcomes(junit_path)
    assert set(outcomes) == set(restored_ids)
    assert set(outcomes.values()) == {"passed"}, child.stdout + child.stderr


@pytest.mark.parametrize(
    ("kind", "message"),
    [
        ("empty-activation", "nonempty hash-bound activation patch is required"),
        ("missing-approval", "approval is missing or not authorized"),
        ("missing-evidence", "correctness evidence identity is incomplete"),
        ("workflow-hash-drift", "workflow hash drift"),
        ("policy-hash-drift", "policy hash drift"),
        ("anchor-drift", "policy owner anchor is missing"),
    ],
)
def test_real_generator_refuses_empty_and_unauthorized_or_drifted_input(
    tmp_path: Path, kind: str, message: str
) -> None:
    baseline = _activation_baseline(tmp_path / "baseline")
    packet = _packet()
    if kind == "empty-activation":
        shutil.copyfile(TEMPLATE, baseline / prepare_activation.WORKFLOW_PATH)
        packet["workflow_sha256"] = prepare_activation._sha256_file(TEMPLATE)
    elif kind == "missing-approval":
        packet["approval"] = {"status": "pending", "approved_by": "Operator"}
    elif kind == "missing-evidence":
        packet["correctness"].pop("evidence_sha256")
    elif kind == "workflow-hash-drift":
        packet["workflow_sha256"] = "0" * 64
    elif kind == "policy-hash-drift":
        packet["policy_sha256"] = "0" * 64
    else:
        owner = baseline / "tests/test_185_required_ci_headroom.py"
        marker = prepare_activation.POLICY_OWNERS[Path("tests/test_185_required_ci_headroom.py")][0]
        owner.write_text(owner.read_text(encoding="utf-8").replace(marker, ""), encoding="utf-8")
    packet_path = tmp_path / "proposal.json"
    packet_path.write_text(json.dumps(packet), encoding="utf-8")
    with pytest.raises(prepare_activation.ActivationError, match=message):
        prepare_activation.prepare(baseline, packet_path, tmp_path / "unused-review")


def _rendered_serial_process(
    repo_root: Path, checkout: str, timeout_seconds: float
) -> subprocess.CompletedProcess[str]:
    serial = _step(_job(_load_yaml(TEMPLATE), "test"), "serial")
    replacements = {
        "${{ github.workspace }}": str(repo_root),
        "${{ steps.checkout.outputs.commit }}": checkout,
        "${{ github.event.after }}": checkout,
        "${{ github.run_id }}": "run-233",
        "${{ github.run_attempt }}": "1",
        "${{ runner.name || runner.os }}": "scaled-recorder",
        "--timeout-seconds 3300": f"--timeout-seconds {timeout_seconds}",
    }
    command = serial["run"]
    for placeholder, value in replacements.items():
        command = command.replace(placeholder, value)
    uv_shim = _uv_runner_shim(repo_root.parent / "uv-bin")
    environment = os.environ | {
        "PATH": str(uv_shim) + os.pathsep + os.environ.get("PATH", ""),
        "PYTHONPATH": str(REPO_ROOT) + os.pathsep + os.environ.get("PYTHONPATH", ""),
        "UV_LINK_MODE": "copy",
    }
    for key, value in serial.get("env", {}).items():
        environment[key] = replacements.get(value, value)
    started = time.monotonic()
    process = subprocess.run(
        ["bash", "-c", command],
        cwd=repo_root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    process.elapsed = time.monotonic() - started
    return process


def _uv_runner_shim(directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    real_uv = shutil.which("uv")
    assert real_uv is not None
    shim = directory / "uv"
    shim.write_text(
        f'#!/bin/sh\nif [ "$1 $2" = "run python" ]; then\n  shift 2\n  exec {shlex.quote(sys.executable)} "$@"\nfi\nexec {shlex.quote(real_uv)} "$@"\n',
        encoding="utf-8",
    )
    shim.chmod(0o755)
    return directory


def _change_serial_case(repo_root: Path, source: str) -> None:
    (repo_root / "test_group0_0.py").write_text(source, encoding="utf-8")
    _git(repo_root, "add", ".")
    environment = os.environ | {
        "GIT_AUTHOR_NAME": "activation-stage",
        "GIT_COMMITTER_NAME": "activation-stage",
        "GIT_AUTHOR_EMAIL": "activation-stage@example.invalid",
        "GIT_COMMITTER_EMAIL": "activation-stage@example.invalid",
    }
    process = subprocess.run(
        ["git", "-C", str(repo_root), "commit", "-qm", "scaled serial case"],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert process.returncode == 0, process.stdout + process.stderr


def test_scaled_protected_recorder_preserves_success_failure_and_timeout_evidence(
    tmp_path: Path,
) -> None:
    success_root, _, github = shadow_fixture(tmp_path / "success")
    _change_serial_case(success_root, f"import time\n\n\ndef test_slow():\n    time.sleep({OLD_CUTOFF_SECONDS + 0.05})\n")
    success = _rendered_serial_process(success_root, github.checkout, ALIGNED_CUTOFF_SECONDS)
    assert success.returncode == 0, success.stdout + success.stderr
    assert success.elapsed > OLD_CUTOFF_SECONDS
    success_packet = json.loads((success_root / ".activation/serial/packet.json").read_text(encoding="utf-8"))
    assert success_packet["terminal"]["state"] == "complete"
    assert success_packet["seal"]["kind"] == "complete"
    assert success_packet["summary"] == {
        "call_absent": {},
        "collected": 8,
        "collection_errors": 0,
        "failed": 0,
        "passed": 8,
        "setup_failed": 0,
        "skipped": 0,
        "teardown_failed": 0,
        "xfailed": 0,
        "xpassed": 0,
    }

    timeout_root, _, github = shadow_fixture(tmp_path / "timeout")
    _change_serial_case(timeout_root, f"import time\n\n\ndef test_hangs():\n    time.sleep({ALIGNED_CUTOFF_SECONDS})\n")
    timed_out = _rendered_serial_process(timeout_root, github.checkout, OLD_CUTOFF_SECONDS)
    assert timed_out.returncode != 0, timed_out.stdout + timed_out.stderr
    timeout_packet = json.loads((timeout_root / ".activation/serial/packet.json").read_text(encoding="utf-8"))
    assert timeout_packet["process"]["status"] == "timeout"
    assert timeout_packet["terminal"]["state"] == "incomplete"
    assert "seal" not in timeout_packet

    failure_root, _, github = shadow_fixture(tmp_path / "failure")
    _change_serial_case(failure_root, "def test_fails():\n    assert False\n")
    failure = _rendered_serial_process(failure_root, github.checkout, ALIGNED_CUTOFF_SECONDS)
    assert failure.returncode != 0, failure.stdout + failure.stderr
    failure_packet = json.loads((failure_root / ".activation/serial/packet.json").read_text(encoding="utf-8"))
    assert failure_packet["terminal"]["state"] == "failed"
    assert "seal" not in failure_packet
