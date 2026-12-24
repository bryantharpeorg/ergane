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
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterator

import pytest
import yaml

from scripts.ci_evidence import prepare_activation
from scripts.ci_evidence.test_lanes import nodeid_digest
from tests.test_221_activation_patch import (
    SERIAL_WORKFLOW_SHA256, LEGACY_TEMPLATE, _activation_baseline, _packet,
)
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
EXPECTED_NODEID_DIGEST = "39f9e5f7289edfbd9e1bccd54cc7db02c8d0fc72fc90f6409071bf6df949ebd2"
# Scaled stand-ins for the recorder's old and present deadlines. The native ones are
# pinned below. Only the run that has to time out gets the short one: a run that has to
# finish took more than 5.5 seconds to start on a busy hosted runner.
OLD_CUTOFF_SECONDS = 3.0
ALIGNED_CUTOFF_SECONDS = OLD_CUTOFF_SECONDS * 3300 / 1800
ROOMY_CUTOFF_SECONDS = 180.0


def _load_yaml(path: Path) -> dict[str, Any]:
    value = yaml.safe_load(LEGACY_TEMPLATE if path == TEMPLATE else path.read_text(encoding="utf-8"))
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
    triggers = workflow.get("on", workflow.get(True))
    assert triggers == {"pull_request": None, "merge_group": None, "push": {"branches": ["ergane-buildout", "main"]}}, "active event triggers"
    for name, job in workflow["jobs"].items():
        assert job.get("continue-on-error") is not True, f"{name} job exit masking"
        assert not any(step.get("continue-on-error") is True for step in job["steps"] if step.get("id") != "aggregate"), f"{name} step exit masking"

    route = _job(workflow, "route")
    assert route.get("if") == "always()", "active route job cannot be skipped"
    assert route.get("timeout-minutes") == 60, "active route deadline"
    assert _step(route, "checkout")["with"]["fetch-depth"] == 0, "active checkout depth"
    route_command = _step(route, "route")["run"]
    assert "prepare_activation route" in route_command, "active route command"
    assert "--checked-out '${{ steps.checkout.outputs.commit }}'" in route_command, (
        "active route checkout identity is not bound"
    )
    assert "--event-name ${{ github.event_name }}" in route_command and "--event-file ${{ github.event_path }}" in route_command, "active route event identity"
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
    assert upload_serial["with"].get("if-no-files-found") == "error", "missing serial evidence must fail"
    serial_env = serial.get("env", {})
    for variable in ("SERIAL_REPOSITORY", "SERIAL_CHECKOUT_SHA", "SERIAL_SOURCE_HEAD", "SERIAL_EVENT_SHA", "SERIAL_RUNNER"):
        assert f'"${variable}"' in serial["run"], "protected serial command quoting"
    assert serial_env["SERIAL_CHECKOUT_SHA"] == "${{ steps.checkout.outputs.commit }}", "protected serial checkout identity"
    assert serial_env["SERIAL_SOURCE_HEAD"] == serial_env["SERIAL_EVENT_SHA"] == "${{ github.event.after }}", "protected push source identity"
    upload_aggregate = _optional_step(test, "upload-aggregate")
    assert isinstance(upload_aggregate, dict) and upload_aggregate["if"].startswith("always()"), (
        "mandatory aggregate evidence upload is missing"
    )
    preflight = _step(test, "preflight")["run"]
    assert "skipped|cancelled|missing|failure" in preflight, "dependency failures cannot be masked"
    assert 'skipped|cancelled|missing|failure) echo "required dependency was $state"; exit 1 ;;' in preflight, "dependency failures cannot be masked"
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
    assert strategy.get("fail-fast") is False, "worker failures must not cancel other evidence"
    assert strategy.get("matrix", {}).get("partition") == [0, 1, 2, 3], (
        "worker envelope must be exactly four non-overlapping workers"
    )
    assert strategy.get("max-parallel") == 4, "worker overlap bound must remain four"
    worker_command = _step(worker, "test")["run"]
    assert '--checkout-sha "${{ steps.checkout.outputs.commit }}"' in worker_command, (
        "worker checkout identity is not bound"
    )
    assert '--source-head "$SOURCE_HEAD"' in worker_command, "worker source identity is not event-bound"
    assert _step(worker, "test")["env"]["SOURCE_HEAD"] == "${{ github.event.pull_request.head.sha || github.event.merge_group.head_sha || github.event.after }}", "worker event source identity"
    assert "--timeout-seconds 1800" in worker_command, "active worker deadline must remain 1800"
    assert "-n " not in worker_command, "worker command must remain a single partition execution"
    assert _step(worker, "upload")["if"] == "always()", "worker evidence must upload"

    assert workflow == _load_yaml(TEMPLATE), "activated workflow is not the reviewed hash-bound stage"


def _copy_repository(destination: Path) -> None:
    ignored = {
        ".git", ".venv", ".cache", ".pytest_cache", ".ruff_cache", "__pycache__",
        ".factory", ".ergane", ".factory-tmp",
    }
    clone = subprocess.run(
        ["git", "clone", "--shared", "--no-checkout", str(REPO_ROOT), str(destination)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert clone.returncode == 0, clone.stdout + clone.stderr
    _git(destination, 'read-tree', 'HEAD')
    shutil.copytree(
        REPO_ROOT,
        destination,
        dirs_exist_ok=True,
        symlinks=True,
        ignore=lambda _directory, names: {name for name in names if name in ignored},
    )
    # Ignored *tracked* history still belongs to the exact source; in particular
    # the old tracked .cache/us1_evidence.py must not become a silent deletion.
    for name in _git(REPO_ROOT, 'ls-files', '-z').stdout.split('\0'):
        source = REPO_ROOT / name
        if name and any(part in ignored for part in Path(name).parts) and source.is_file():
            target = destination / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target, follow_symlinks=False)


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


@contextmanager
def _child_scratch(scratch: Path) -> Iterator[dict[str, str]]:
    """Own only this child's pytest/temp/cache trees, never the live parent's.

    subprocess.run waits for termination before leaving this context. Persist
    command diagnostics outside scratch before removing the owned child data.
    """
    scratch.mkdir()
    temporary = scratch / "tmp"
    temporary.mkdir()
    environment = os.environ | {
        "TMPDIR": str(temporary), "TMP": str(temporary), "TEMP": str(temporary),
        "UV_CACHE_DIR": str(scratch / "uv-cache"),
        "UV_LINK_MODE": "copy", "PYTHONDONTWRITEBYTECODE": "1",
    }
    environment.pop("VIRTUAL_ENV", None)
    try:
        yield environment
    finally:
        shutil.rmtree(scratch)


def _module_process(root: Path, diagnostics: Path, *, collect: bool = False) -> subprocess.CompletedProcess[str]:
    scratch = diagnostics.with_suffix(".scratch")
    with _child_scratch(scratch) as environment:
        command = ["uv", "run", "pytest", "-q", *SEVEN_MODULES,
                   f"--basetemp={scratch / 'pytest'}",
                   "-p", "scripts.ci_evidence.test_lanes"]
        if collect:
            command.append("--collect-only")
            command.append(f"--test-lanes-collection-output={diagnostics.with_suffix('.json')}")
        else:
            command.append(f"--junit-xml={diagnostics.with_suffix('.xml')}")
            command.append(f"--test-lanes-results={diagnostics.with_suffix('.json')}")
        assert str(Path(__file__).relative_to(REPO_ROOT)) not in command
        process = subprocess.run(command, cwd=root, capture_output=True, text=True,
                                 check=False, env=environment)
        diagnostics.write_text(process.stdout + process.stderr, encoding="utf-8")
    assert not scratch.exists(), "terminated child's owned scratch was retained"
    return process


def _collected_ids(root: Path, diagnostics: Path) -> tuple[str, ...]:
    process = _module_process(root, diagnostics, collect=True)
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
    recorded = json.loads(diagnostics.with_suffix('.json').read_text(encoding='utf-8'))
    assert set(ids_tuple) == {node['nodeid'] for node in recorded['nodes']}
    assert all(not node['static_skip_reasons'] for node in recorded['nodes'])
    assert nodeid_digest(ids_tuple) == EXPECTED_NODEID_DIGEST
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
    raw = json.loads(junit_path.with_suffix('.json').read_text(encoding='utf-8'))
    assert raw['closed'] is True and raw['pytest_exit_status'] == 0
    assert raw['collection_sha256'] == EXPECTED_NODEID_DIGEST
    assert set(raw['collected_nodeids']) == set(outcomes)
    assert len(raw['phases']) == EXPECTED_CASES * 3
    for nodeid in outcomes:
        phases = [phase for phase in raw['phases'] if phase['nodeid'] == nodeid]
        assert [phase['phase'] for phase in phases] == ['setup', 'call', 'teardown']
        assert all(phase['outcome'] == 'passed' and phase['wasxfail'] is None for phase in phases)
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
    baseline = _activation_baseline(output_root / "baseline", REPO_ROOT)
    return prepare_activation.prepare(baseline, packet_path, output_root / "review")


@pytest.mark.parametrize("stage", ["source", "active"])
def test_driver_prepares_nonempty_inert_review_from_either_stage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stage: str
) -> None:
    root = _activation_baseline(tmp_path / "checkout")
    packet = tmp_path / "proposal.json"
    packet.write_text(json.dumps(_packet()), encoding="utf-8")
    review = prepare_activation.prepare(root, packet, tmp_path / "first-review")
    originals = {relative: (root / relative).read_bytes() for relative in (
        prepare_activation.WORKFLOW_PATH, *prepare_activation.POLICY_OWNER_PATHS
    )}
    if stage == "active":
        _apply_patch(root, review / "forward.patch")
        for relative in prepare_activation.POLICY_OWNER_PATHS:
            _apply_patch(root, review / "policy-forward" / relative)
        _active_workflow_policy(_load_yaml(root / prepare_activation.WORKFLOW_PATH))
    before = {relative: (root / relative).read_bytes() for relative in originals}
    monkeypatch.setattr(sys.modules[__name__], "REPO_ROOT", root)
    regenerated = _activation_fixture(tmp_path / "regenerated")
    assert (regenerated / "forward.patch").read_bytes() == (review / "forward.patch").read_bytes()
    assert (regenerated / "rollback.patch").read_bytes() == (review / "rollback.patch").read_bytes()
    for relative in prepare_activation.POLICY_OWNER_PATHS:
        for direction in ("policy-forward", "policy-rollback"):
            assert (regenerated / direction / relative).read_bytes() == (review / direction / relative).read_bytes()
    assert {relative: (root / relative).read_bytes() for relative in originals} == before


@pytest.fixture(scope="module")
def activation_stage(tmp_path_factory: pytest.TempPathFactory, request: pytest.FixtureRequest) -> ActivationStage:
    tmp_path = tmp_path_factory.mktemp("activation-stage")
    def release_owned_copies() -> None:
        for name in ("activated", "restored", "generator"):
            owned = tmp_path / name
            if owned.exists():
                shutil.rmtree(owned)
    request.addfinalizer(release_owned_copies)
    review = _activation_fixture(tmp_path / "generator")
    manifest = prepare_activation._read_json(review / "review-packet.json", "review packet")
    shutil.copyfile(review / "review-packet.json", tmp_path / "review-packet.json")
    baseline = review.parent / "baseline"
    original_bytes = {relative: (baseline / relative).read_bytes() for relative in (
        prepare_activation.WORKFLOW_PATH, *prepare_activation.POLICY_OWNER_PATHS
    )}
    activated = tmp_path / "activated"
    _copy_repository(activated)
    # This driver preserves the exact historical 233 generated-active contract.
    # The 237 successor's actual owners/inverse are exercised separately.
    (activated / 'docs/ci/activation-template.yml').write_text(LEGACY_TEMPLATE)
    for relative, original in original_bytes.items():
        (activated / relative).write_bytes(original)
    _git(activated, "config", "user.name", "Activation Stage Control")
    _git(activated, "config", "user.email", "activation-stage@example.invalid")
    _apply_patch(activated, review / "forward.patch")
    for relative in prepare_activation.POLICY_OWNER_PATHS:
        _apply_patch(activated, review / "policy-forward" / relative)
    assert (activated / prepare_activation.WORKFLOW_PATH).read_bytes() == LEGACY_TEMPLATE.encode()
    _git(activated, "add", ".")
    _git(activated, "commit", "-qm", "activated stage")

    source_ids = _collected_ids(REPO_ROOT, tmp_path / "source-collection.log")
    active_ids = _collected_ids(activated, tmp_path / "active-collection.log")
    assert source_ids == active_ids
    junit_path = tmp_path / "active-modules.xml"
    child = _module_process(activated, junit_path.with_suffix(".log"))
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
    assert manifest["candidate"]["template"]["sha256"] == prepare_activation._sha256_bytes(LEGACY_TEMPLATE.encode())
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


def test_current_checkout_is_checked_on_its_actual_stage() -> None:
    from tests.test_185_required_ci_headroom import _protected_workflow_surface
    from tests.test_220_shadow_workflow import _required_job, _shadow_policy
    from tests.test_230_required_ci_evidence import _required_surface

    workflow = _load_yaml(REPO_ROOT / prepare_activation.WORKFLOW_PATH)
    if "full" in workflow["jobs"]:
        from tests.test_237_combined_pipeline import parallel_policy
        parallel_policy(workflow)
    elif "worker" in workflow["jobs"]:
        _active_workflow_policy(workflow)
    _protected_workflow_surface(workflow)
    _required_job(workflow)
    _shadow_policy(workflow)
    _required_surface(workflow)


def test_pinned_serial_bytes_and_excluded_ceilings_remain_exact() -> None:
    assert prepare_activation._sha256_file(SERIAL_WORKFLOW) == SERIAL_WORKFLOW_SHA256
    reviewed = subprocess.run(
        ["git", "show", "3f0bc0583864ae4c8b969a17586a82bb02de2baf:.github/workflows/test.yml"],
        cwd=REPO_ROOT, capture_output=True, check=False,
    )
    assert reviewed.returncode == 0, reviewed.stderr
    assert reviewed.stdout == SERIAL_WORKFLOW.read_bytes()
    # Preserve the pre-237 serial declaration as an explicit historical fixture.
    manifest = yaml.safe_load(subprocess.check_output([
        "git", "show", "0662a44e82760b81196c4e90d4cd3514a4dd7964:ergane.yaml"
    ], cwd=REPO_ROOT))
    assert manifest["gates"] == {"test": "uv run pytest -q"}
    assert manifest["timeouts"]["test"] == 2700
    active = _load_yaml(TEMPLATE)
    _active_workflow_policy(active)
    assert 60 * active["jobs"]["test"]["timeout-minutes"] - 3300 == 300
    assert "concurrency" not in active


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
        ("dependency-failure", lambda value: _step(_job(value, "test"), "preflight").update({"run": _step(_job(value, "test"), "preflight")["run"].replace("exit 1", "exit 0")}), "dependency failures cannot be masked"),
        ("serial-deadline", lambda value: _step(_job(value, "test"), "serial").update({"run": _step(_job(value, "test"), "serial")["run"].replace("--timeout-seconds 3300", "--timeout-seconds 1800")}), "protected serial recorder deadline must be 3300"),
        ("worker-deadline", lambda value: _step(_job(value, "worker"), "test").update({"run": _step(_job(value, "worker"), "test")["run"].replace("--timeout-seconds 1800", "--timeout-seconds 1900")}), "active worker deadline must remain 1800"),
        ("trigger-drift", lambda value: value[True].pop("merge_group"), "active event triggers"),
        ("queue-concurrency", lambda value: value.update({"concurrency": "queue"}), "active workflow must not add queue concurrency"),
        ("event-identity", lambda value: _step(_job(value, "route"), "route").update({"run": _step(_job(value, "route"), "route")["run"].replace("--event-file ${{ github.event_path }}", "--event-file foreign.json")}), "active route event identity"),
        ("unquoted-producer", lambda value: _step(_job(value, "test"), "serial").update({"run": _step(_job(value, "test"), "serial")["run"].replace('"$SERIAL_RUNNER"', '$SERIAL_RUNNER')}), "protected serial command quoting"),
        ("source-context", lambda value: _step(_job(value, "worker"), "test")["env"].update({"SOURCE_HEAD": "${{ github.sha }}"}), "worker event source identity"),
        ("missing-evidence-accepted", lambda value: _step(_job(value, "test"), "upload-serial")["with"].update({"if-no-files-found": "ignore"}), "missing serial evidence must fail"),
        ("worker-cancellation", lambda value: _job(value, "worker")["strategy"].update({"fail-fast": True}), "worker failures must not cancel other evidence"),
    ],
)
def test_active_protection_mutations_reach_owner_diagnostics(
    activation_stage: ActivationStage,
    kind: str, edit: Callable[[dict[str, Any]], None], message: str
) -> None:
    controlled = _load_yaml(activation_stage.activated / prepare_activation.WORKFLOW_PATH)
    _active_workflow_policy(controlled)
    controlled = copy.deepcopy(controlled)
    edit(controlled)
    with pytest.raises(AssertionError, match=re.escape(message)):
        _active_workflow_policy(controlled)


def test_actual_preflight_refuses_each_failed_dependency(activation_stage: ActivationStage) -> None:
    workflow = _load_yaml(activation_stage.activated / prepare_activation.WORKFLOW_PATH)
    _active_workflow_policy(workflow)
    preflight = _step(_job(workflow, "test"), "preflight")["run"]
    for collect, worker in (("success", "success"), ("failure", "success"), ("success", "failure")):
        rendered = preflight.replace("${{ needs.collect.result }}", collect).replace("${{ needs.worker.result }}", worker)
        process = subprocess.run(["bash", "-c", rendered], capture_output=True, text=True, check=False)
        assert process.returncode == (0 if collect == worker == "success" else 1), process.stdout + process.stderr
        if "failure" in (collect, worker):
            assert "required dependency was failure" in process.stdout
            masked = subprocess.run(["bash", "-c", rendered.replace("exit 1", "exit 0")], capture_output=True, text=True, check=False)
            assert masked.returncode == 0, masked.stdout + masked.stderr
    controlled = copy.deepcopy(workflow)
    _step(_job(controlled, "test"), "preflight")["run"] = preflight.replace("exit 1", "exit 0")
    with pytest.raises(AssertionError, match="dependency failures cannot be masked"):
        _active_workflow_policy(controlled)


def test_exact_inverse_restores_every_patch_owned_byte(
    activation_stage: ActivationStage, tmp_path: Path
) -> None:
    restored = tmp_path / "inverse"
    for relative in activation_stage.original_bytes:
        destination = restored / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(activation_stage.activated / relative, destination)
    _apply_patch(restored, activation_stage.review / "rollback.patch")
    for relative in prepare_activation.POLICY_OWNER_PATHS:
        _apply_patch(restored, activation_stage.review / "policy-rollback" / relative)
    for relative, original in activation_stage.original_bytes.items():
        assert (restored / relative).read_bytes() == original
    assert set(activation_stage.original_bytes) == {
        prepare_activation.WORKFLOW_PATH, *prepare_activation.POLICY_OWNER_PATHS
    }
    for relative in prepare_activation.POLICY_OWNER_PATHS:
        assert activation_stage.manifest["policy_owners"][relative.as_posix()] == prepare_activation._sha256_bytes(
            activation_stage.original_bytes[relative]
        )
        for direction in ("forward", "rollback"):
            assert activation_stage.manifest["policy_patches"][direction][relative.as_posix()] == prepare_activation._sha256_file(
                activation_stage.review / f"policy-{direction}" / relative
            )
    assert (activation_stage.activated / "scripts/ci_evidence/test-lanes.json").read_bytes() == (
        REPO_ROOT / "scripts/ci_evidence/test-lanes.json"
    ).read_bytes()


def test_real_generator_executes_all_original_cases_on_restored_stage(
    activation_stage: ActivationStage,
) -> None:
    restored = activation_stage.activated.parent / "restored"
    _copy_repository(restored)
    for relative, original in activation_stage.original_bytes.items():
        (restored / relative).write_bytes(original)
    _apply_patch(restored, activation_stage.review / "forward.patch")
    for relative in prepare_activation.POLICY_OWNER_PATHS:
        _apply_patch(restored, activation_stage.review / "policy-forward" / relative)
    _apply_patch(restored, activation_stage.review / "rollback.patch")
    for relative in prepare_activation.POLICY_OWNER_PATHS:
        _apply_patch(restored, activation_stage.review / "policy-rollback" / relative)
    for relative, original in activation_stage.original_bytes.items():
        assert (restored / relative).read_bytes() == original

    restored_ids = _collected_ids(restored, restored.parent / "restored-collection.log")
    assert restored_ids == activation_stage.source_ids
    assert restored_ids == activation_stage.active_ids
    junit_path = restored.parent / "restored-modules.xml"
    child = _module_process(restored, junit_path.with_suffix(".log"))
    assert child.returncode == 0, child.stdout + child.stderr
    outcomes = _child_outcomes(junit_path)
    assert set(outcomes) == set(restored_ids)
    assert set(outcomes.values()) == {"passed"}, child.stdout + child.stderr
    shutil.rmtree(restored)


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
        (baseline / prepare_activation.WORKFLOW_PATH).write_text(LEGACY_TEMPLATE)
        packet["workflow_sha256"] = prepare_activation._sha256_bytes(LEGACY_TEMPLATE.encode())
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
    success = _rendered_serial_process(success_root, github.checkout, ROOMY_CUTOFF_SECONDS)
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
    _change_serial_case(timeout_root, f"import time\n\n\ndef test_hangs():\n    time.sleep({ALIGNED_CUTOFF_SECONDS + 1})\n")
    timed_out = _rendered_serial_process(timeout_root, github.checkout, ALIGNED_CUTOFF_SECONDS)
    assert timed_out.returncode == 124, timed_out.stdout + timed_out.stderr
    timeout_packet = json.loads((timeout_root / ".activation/serial/packet.json").read_text(encoding="utf-8"))
    assert timeout_packet["process"]["status"] == "timeout"
    assert timeout_packet["process"]["exit_code"] is None
    assert timeout_packet["terminal"]["state"] == "incomplete"
    assert "seal" not in timeout_packet

    failure_root, _, github = shadow_fixture(tmp_path / "failure")
    _change_serial_case(failure_root, "def test_fails():\n    assert False\n")
    failure = _rendered_serial_process(failure_root, github.checkout, ROOMY_CUTOFF_SECONDS)
    assert failure.returncode == 1, failure.stdout + failure.stderr
    failure_packet = json.loads((failure_root / ".activation/serial/packet.json").read_text(encoding="utf-8"))
    assert failure_packet["terminal"]["state"] == "failed"
    assert failure_packet["process"]["exit_code"] == 1
    assert "seal" not in failure_packet
