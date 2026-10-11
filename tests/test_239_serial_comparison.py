"""US2: complete serial/parallel comparison profiles on corrected source."""

from __future__ import annotations

import copy
from dataclasses import asdict
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import yaml

from scripts.ci_evidence import prepare_activation as activation
from scripts.ci_evidence import pilot_preflight as pilot
from scripts.ci_evidence import parallel_gate as gate
from scripts.ci_evidence import qualification_pair as pair
from factory.verify import diffcheck, git_evidence, judge
from factory.verify.factory_yaml import complete_input_bytes
from factory.verify.models import GateResult
from tests.test_237_parallel_gate import fixture_repo, git
from tests.test_237_qualification_pair import prerequisite_fixture
from tests.test_221_activation_patch import _activation_baseline, _packet
from tests.test_239_prospective_pilot import START, _admit, _declaration


ROOT = Path(__file__).resolve().parents[1]
PARALLEL_TEMPLATE = ROOT / "docs/ci/activation-template.yml"
SERIAL_TEMPLATE = ROOT / "docs/ci/pilot-serial-template.yml"
INHERITED_PARAMETER_TESTS = (
    "test_both_profiles_retain_complete_contracts_and_exact_checkouts",
    "test_rendered_boundaries_refuse_missing_failed_cancelled_and_skipped",
)
INHERITED_PARAMETER_IDS = {
    f"tests/test_239_serial_comparison.py::{name}[{profile}-path{index}]"
    for name in INHERITED_PARAMETER_TESTS
    for index, profile in enumerate(("serial", "parallel"))
}


def _profile_bytes(profile: str) -> bytes:
    return activation.render_comparison_profile(
        profile, PARALLEL_TEMPLATE.read_bytes(),
        SERIAL_TEMPLATE.read_bytes() if profile == "serial" else b"",
    )


def _step(job: dict[str, Any], name: str) -> dict[str, Any]:
    return next(step for step in job["steps"] if step.get("id") == name)


def test_inherited_comparison_parameter_ids_remain_exact():
    collected: list[str] = []

    class Collector:
        def pytest_collection_finish(self, session):
            collected.extend(item.nodeid for item in session.items)

    assert pytest.main(
        ["--collect-only", str(__file__), "-p", "no:cacheprovider"],
        plugins=[Collector()],
    ) == 0
    assert INHERITED_PARAMETER_IDS <= set(collected)


def _git(root: Path, *arguments: str) -> str:
    return subprocess.check_output(["git", "-C", str(root), *arguments], text=True).strip()


def _packet_bytes(packet: dict[str, Any]) -> bytes:
    return json.dumps(packet, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def _comparison_source(destination: Path) -> tuple[Path, str]:
    root = _activation_baseline(
        destination, template_text=PARALLEL_TEMPLATE.read_text(encoding="utf-8")
    )
    (root / activation.WORKFLOW_PATH).write_bytes(PARALLEL_TEMPLATE.read_bytes())
    (root / SERIAL_TEMPLATE.relative_to(ROOT)).write_bytes(SERIAL_TEMPLATE.read_bytes())
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.name", "Comparison Fixture")
    _git(root, "config", "user.email", "comparison@example.invalid")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "corrected parallel source")
    return root, _git(root, "rev-parse", "HEAD")


def _prospective_receipt(
    tmp_path: Path, source_commit: str
) -> tuple[dict[str, Any], bytes, Path]:
    _, _, review_dir, review_packet, review_bytes, _, _ = _admit(tmp_path / "prospective")
    declaration = _declaration(review_dir, review_packet, source_commit)
    receipt = pilot.admit_prospective(declaration, START, review_packet, review_bytes)
    receipt_bytes = _packet_bytes(receipt)
    path = tmp_path / "prospective-receipt.json"
    path.write_bytes(receipt_bytes)
    return receipt, receipt_bytes, path


def _review(
    tmp_path: Path,
) -> tuple[Path, str, Path, dict[str, Any], bytes, Path]:
    source, source_commit = _comparison_source(tmp_path / "source")
    receipt, receipt_bytes, receipt_path = _prospective_receipt(tmp_path, source_commit)
    proposal = tmp_path / "proposal.json"
    proposal.write_text(json.dumps(_packet(
        workflow_sha256=activation._sha256_file(source / activation.WORKFLOW_PATH),
        policy_sha256=activation._sha256_file(source / "scripts/ci_evidence/test-lanes.json"))))
    review = activation.prepare_comparison(source, proposal, receipt_path, source_commit,
                                           tmp_path / "comparison-review")
    raw = (review / "comparison-review.json").read_bytes()
    return source, source_commit, review, json.loads(raw), raw, receipt_path


@pytest.mark.parametrize("profile,path", [
    ("serial", SERIAL_TEMPLATE),
    ("parallel", PARALLEL_TEMPLATE),
])
def test_both_profiles_retain_complete_contracts_and_exact_checkouts(tmp_path, profile, path):
    source, _ = _comparison_source(tmp_path / f"source-{profile}")
    validated = activation.validate_comparison_templates(source)

    assert validated[profile]["name"] == profile
    workflow = yaml.safe_load(_profile_bytes(profile))
    expected = yaml.safe_load(_profile_bytes("parallel"))
    for name in ("worker", "full"):
        expected["jobs"][name]["strategy"]["max-parallel"] = validated[profile]["max_parallel"]
    assert workflow == expected
    assert workflow.get("on", workflow.get(True)) == {"pull_request": None,
        "merge_group": None, "push": {"branches": ["ergane-buildout", "main"]}}
    required = workflow["jobs"]["test"]
    assert required["if"] == "always()"
    assert required["needs"] == ["route", "collect", "worker", "full"]
    assert all(job["timeout-minutes"] <= 60 and not job.get("continue-on-error", False)
               for job in workflow["jobs"].values())
    assert all(not step.get("continue-on-error", False)
               for job in workflow["jobs"].values() for step in job["steps"])
    assert all(workflow["jobs"][name]["strategy"]["fail-fast"] is False
               for name in ("worker", "full"))
    for name in ("collect", "worker", "full"):
        assert _step(workflow["jobs"][name], "checkout")["with"] == {
            "ref": "${{ github.sha }}", "fetch-depth": 0}
    for name in ("worker", "full"):
        upload = _step(workflow["jobs"][name], "upload")
        assert upload["if"] == "always()"
        assert upload["with"]["if-no-files-found"] == "error"
    for name in ("plan", "full-plan"):
        plan_command = _step(workflow["jobs"]["collect"], name)["run"]
        assert "--profile hosted-8" in plan_command
        assert "--checkout-sha" in plan_command
        assert "${{ steps.checkout.outputs.commit }}" in plan_command
    assert _step(workflow["jobs"]["worker"], "test")["run"] == _step(workflow["jobs"]["full"], "test")["run"]
    assert "--profile hosted-8" in _step(workflow["jobs"]["worker"], "test")["run"]
    assert "uv sync --locked" in workflow["jobs"]["worker"]["steps"][2]["run"]
    assert validated["serial"]["max_parallel"] == 1
    assert validated["parallel"]["max_parallel"] == 8


def test_profile_validator_refuses_drift_missing_and_unsafe_fanout(tmp_path):
    source, _ = _comparison_source(tmp_path / "source")
    activation.validate_comparison_templates(source)

    live = source / activation.WORKFLOW_PATH
    original = live.read_bytes()
    live.write_bytes(original + b"\n")
    with pytest.raises(activation.ActivationError, match="live parallel workflow"):
        activation.validate_comparison_templates(source)

    serial = source / SERIAL_TEMPLATE.relative_to(ROOT)
    serial.write_bytes(serial.read_bytes().replace(b"max-parallel: 1", b"max-parallel: 2"))
    with pytest.raises(activation.ActivationError):
        activation.validate_comparison_templates(source)

    workflow = yaml.safe_load(_profile_bytes("serial"))
    for mutation in (
        lambda job: job["steps"].__setitem__(0, job["steps"][0] | {"with": {"ref": "wrong", "fetch-depth": 1}}),
        lambda job: job["steps"].__setitem__(-1, job["steps"][-1] | {"if": "always()", "with": {"if-no-files-found": "warn"}}),
    ):
        foreign = copy.deepcopy(workflow)
        mutation(foreign["jobs"]["worker"])
        with pytest.raises(activation.ActivationError):
            activation.validate_comparison_document(foreign, "serial")

    with pytest.raises(activation.ActivationError, match="foreign profile"):
        activation.validate_comparison_document(copy.deepcopy(workflow), "hosted-foreign")


@pytest.mark.parametrize("profile,path", [
    ("serial", SERIAL_TEMPLATE),
    ("parallel", PARALLEL_TEMPLATE),
])
def test_rendered_boundaries_refuse_missing_failed_cancelled_and_skipped(profile, path):
    workflow = yaml.safe_load(_profile_bytes(profile))
    command = _step(workflow["jobs"]["test"], "preflight")["run"]
    assert "prepare_activation dependencies" in command
    for event, route, required in (
        ("push", "planning_checks", ["route", "collect", "full"]),
        ("pull_request", "active", ["route", "collect", "worker"]),
        ("merge_group", "active", ["route", "collect", "worker"]),
    ):
        states = dict.fromkeys(("route", "collect", "worker", "full"), "skipped")
        states.update(dict.fromkeys(required, "success"))
        def render(values):
            rendered = command.replace("${{ github.event_name }}", event)
            rendered = rendered.replace("${{ needs.route.outputs.route }}", route)
            for name, value in values.items():
                rendered = rendered.replace("${{ needs." + name + ".result }}", value)
            return rendered

        rendered = render(states)
        assert subprocess.run(["bash", "-c", rendered], capture_output=True, text=True).returncode == 0
        for name in required:
            for value in ("failure", "cancelled", "missing", "skipped"):
                broken = render(states | {name: value})
                assert subprocess.run(["bash", "-c", broken], capture_output=True, text=True).returncode != 0


def test_comparison_review_round_trips_and_binds_the_finite_cohort(tmp_path):
    source, source_commit, review, packet, raw, receipt_path = _review(tmp_path)
    receipt = json.loads(receipt_path.read_bytes())
    receipt_bytes = receipt_path.read_bytes()
    bound = pilot.bind_comparison_review(receipt, receipt_bytes, packet, raw, source)
    assert bound == packet
    assert packet["schema"] == activation.COMPARISON_REVIEW_SCHEMA
    assert packet["prospective_receipt_sha256"] == receipt["receipt_sha256"]
    assert packet["source"]["commit"] == source_commit
    assert packet["protection_snapshot"] == {
        "workflow_sha256": packet["baseline"]["workflow_sha256"],
        "required_check": "test",
        "full_parallel_push_protection": True,
    }
    assert packet["qualification"]["status"] == "PENDING"
    assert packet["authority"] == {
        "automatic_application": False,
        "execution_authorized": False,
        "live_file_edited": False,
        "live_rule_edited": False,
        "pilot_authorized": False,
        "hosted_comparison_authorized": False,
    }

    workflow = source / activation.WORKFLOW_PATH
    original = workflow.read_bytes()
    sentinel = source / "owned-unrelated.txt"
    sentinel.write_bytes(b"unrelated production fix\n")
    sentinel_mode = sentinel.stat().st_mode
    for profile in ("serial", "parallel"):
        subprocess.run(["git", "-C", str(source), "apply", "-p0", "--allow-empty",
                        str(review / f"{profile}-forward.patch")], check=True)
        assert workflow.read_bytes() == _profile_bytes(profile)
        subprocess.run(["git", "-C", str(source), "apply", "-p0", "--allow-empty",
                        str(review / f"{profile}-rollback.patch")], check=True)
        assert workflow.read_bytes() == original
        assert sentinel.read_bytes() == b"unrelated production fix\n"
        assert sentinel.stat().st_mode == sentinel_mode

    for field, value, refused in (("source.commit", "0" * 40, "source commit"),
                                  ("profiles.serial.forward_patch.sha256", "0" * 64, "profile patch"),
                                  ("target.repository", "example/foreign", "target")):
        changed = copy.deepcopy(packet)
        section = changed
        keys = field.split(".")
        for key in keys[:-1]:
            section = section[key]
        section[keys[-1]] = value
        with pytest.raises(pilot.Refusal, match=refused):
            pilot.bind_comparison_review(receipt, receipt_bytes, changed, _packet_bytes(changed), source)

    drifted = raw.replace(b'"status": "PENDING"', b'"status": "PASS"')
    with pytest.raises(pilot.Refusal, match="review bytes"):
        pilot.bind_comparison_review(receipt, receipt_bytes, packet, drifted, source)


def test_comparison_review_refuses_receipt_drift_and_foreign_source(tmp_path):
    source, _, review, packet, raw, receipt_path = _review(tmp_path)
    receipt_bytes = receipt_path.read_bytes()
    receipt = json.loads(receipt_bytes)
    assert pilot.bind_comparison_review(receipt, receipt_bytes, packet, raw, source) == packet

    modified_receipt = copy.deepcopy(receipt)
    modified_receipt["frozen"]["cohort"]["label"] = "foreign-cohort"
    with pytest.raises(pilot.Refusal, match="receipt bytes"):
        pilot.bind_comparison_review(modified_receipt, receipt_bytes, packet, raw, source)

    foreign_source = tmp_path / "foreign-source"
    foreign_source.mkdir()
    _git(foreign_source, "init", "-q", "-b", "main")
    (foreign_source / "source.txt").write_text("foreign\n")
    _git(foreign_source, "add", "-A")
    _git(foreign_source, "-c", "user.name=Foreign", "-c", "user.email=foreign@example.invalid",
         "commit", "-qm", "foreign")
    with pytest.raises(pilot.Refusal, match="source commit"):
        pilot.bind_comparison_review(receipt, receipt_bytes, packet, raw, foreign_source)


def test_pending_qualification_does_not_invent_success_or_timing(tmp_path):
    _, _, review, packet, _, _ = _review(tmp_path)
    assert packet["qualification"] == {
        "status": "PENDING",
        "required_evidence": [
            "complete_parallel_builder_pass",
            "complete_local_serial_pass",
            "unchanged_native_gate",
            "independent_kimi",
            "remaining_comparison_cells",
            "actual_raw_outcomes",
            "actual_runner_minutes",
        ],
        "unknown_money": "unknown",
    }
    assert not (review / "qualification-result.json").exists()
    assert "seconds" not in json.dumps(packet["qualification"])
    assert '"runner_minutes":' not in json.dumps(packet["qualification"])


def _owned_serial(repo: Path, record: Path, *, cancel: Path | None = None,
                  inner: int = 5400) -> subprocess.CompletedProcess:
    head = git(repo, "rev-parse", "HEAD")
    command = [
        sys.executable, str(repo / "scripts/ci_evidence/record_serial.py"),
        "--record-dir", str(record), "--repo", "fixture", "--source-repo", str(repo),
        "--checkout-sha", head, "--source-head", head,
        "--event-sha", head, "--workflow", "current-local-serial",
        "--run-id", "current-local", "--attempt", "1", "--job-id", "serial",
        "--runner", "owned-runner", "--dependency-lock", str(repo / "uv.lock"),
        "--owned-local-serial", "--timeout-seconds", str(inner),
        "--outer-timeout-seconds", "5760",
    ]
    if cancel is not None:
        command += ["--cancel-file", str(cancel)]
    child_tmp = record.parent / "child-tmp"
    child_tmp.mkdir(exist_ok=True)
    return subprocess.run([*command, "--", "-q"], cwd=repo,
                          env=os.environ | {"TMPDIR": str(child_tmp)},
                          capture_output=True, text=True, timeout=120)


def test_owned_serial_wrapper_exports_and_binds_inventory_before_execution(tmp_path):
    repo = fixture_repo(tmp_path / "repo")
    source = gate.source_identity(repo)
    record = tmp_path / "record"
    result = _owned_serial(repo, record)
    assert result.returncode == 0, result.stdout + result.stderr

    inventory = json.loads((record / "inventory.json").read_text())
    packet = json.loads((record / "packet.json").read_text())
    observed = json.loads((record / "observed.json").read_text())
    assert inventory["schema"] == "ergane.local-serial-inventory/1"
    assert inventory["source"] == source and not inventory["inventory"]["deselected"]
    assert {entry["nodeid"] for entry in inventory["inventory"]["selected"]} == {
        f"tests/test_{index}.py::test_owned" for index in range(4)
    }
    assert packet["identity"]["run_inputs"]["local_inventory_sha256"] == hashlib.sha256(
        (record / "inventory.json").read_bytes()
    ).hexdigest()
    assert observed["exit_code"] == 0
    assert observed["source_before"] == observed["source_after"] == source
    assert observed["bounds"] == {"inner_seconds": 5400, "outer_seconds": 5760}
    assert observed["process"]["pid"] > 0
    assert observed["process"]["process_group_id"] == observed["process"]["pid"]
    assert observed["process"]["session_id"] == observed["process"]["pid"]
    assert observed["process"]["start_ticks"] > 0
    assert observed["cleanup"] == {
        "before_process_group_present": True,
        "after_process_group_present": False,
        "owned_process_group_id": observed["process"]["pid"],
        "termination": "exited",
    }

    refused = _owned_serial(repo, tmp_path / "wrong-inner", inner=5399)
    assert refused.returncode == 2
    assert "owned local serial requires inner timeout 5400" in refused.stderr



def test_owned_serial_interruption_preserves_raw_evidence_before_cleanup(tmp_path):
    repo = fixture_repo(tmp_path / "repo")
    cancel = tmp_path / "cancel"
    cancel.write_text("")
    record = tmp_path / "record"
    result = _owned_serial(repo, record, cancel=cancel)
    assert result.returncode == 125
    packet = json.loads((record / "packet.json").read_text())
    observed = json.loads((record / "observed.json").read_text())
    assert "seal" not in packet
    assert packet["terminal"]["state"] == "incomplete"
    assert observed["exit_code"] == 125
    assert observed["cleanup"]["after_process_group_present"] is False
    assert observed["cleanup"]["termination"] == "cancelled"
    assert (record / "inventory.json").is_file()
    assert (record / "artifacts/child-output.txt").is_file()


def _current_source(tmp_path: Path) -> tuple[Path, dict, Path, str]:
    repo = fixture_repo(tmp_path / "repo")
    feature = ROOT / "specs/239-recovery-pilot-admission"
    historical = ROOT / "specs/237-combined-pipeline-verification/spec.md"
    target_root = repo / "specs" / feature.name
    target_root.mkdir(parents=True)
    for name in ("spec.md", "plan.md", "tasks.md"):
        target = target_root / name
        target.write_bytes((feature / name).read_bytes())
    historical_target = repo / historical.relative_to(ROOT)
    historical_target.parent.mkdir(parents=True)
    historical_target.write_bytes(historical.read_bytes())
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "current base")
    (repo / "candidate.txt").write_text("current candidate\n")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "current candidate")
    source = gate.source_identity(repo)
    record = tmp_path / "local-serial"
    result = _owned_serial(repo, record)
    assert result.returncode == 0, result.stdout + result.stderr
    return repo, source, record, git(repo, "rev-parse", "HEAD^")


def _current_admission(repo: Path, source: dict, record: Path, directory: Path, base: str) -> dict:
    admission = prerequisite_fixture(repo, source, record, directory)
    criteria = pair._current_criteria(repo)
    scenarios = [scenario.scenario_id for item in criteria.requirements
                 for scenario in item.scenarios]
    gate_rows = [asdict(GateResult(name="test", status="PASS", exit_code=0,
                                   command=pair.GATE, duration_s=1, output_tail="fixture"))]
    gate_objects = [GateResult(**row) for row in gate_rows]
    patch = diffcheck.judge_input(repo, base, strict=True)
    sizes = judge.complete_review_preflight(criteria, patch, SimpleNamespace(
        output_bytes=98304, review_bytes=98304, provider_input_bytes=2**31 - 1), gate_objects)
    prompt = judge.build_prompt(criteria, patch, gate_results=gate_objects)
    tested = git_evidence._tree_or_commit(repo, "worktree")
    output = diffcheck.check_output(repo, "worktree", base_ref=base, strict=True,
                                    diff_size_limit=98304)
    digest = lambda value: hashlib.sha256(value).hexdigest()
    proof = {"tested_revision": tested, "candidate_sha256": digest(patch.encode()),
             "criteria_sha256": digest(complete_input_bytes(asdict(criteria))),
             "gates_sha256": digest(complete_input_bytes(gate_rows)),
             "output_bytes": sizes[0], "review_bytes": sizes[0] + sizes[1],
             "gate_bytes": sizes[1], "provider_input_bytes": sizes[2],
             "prompt_sha256": digest(complete_input_bytes(prompt.messages))}
    native = pair._read(directory / "native_result.json")
    native.update(feature="239-recovery-pilot-admission", node_id="us2", story="US2",
                  spec_ref="239-recovery-pilot-admission:US2", dispatch="native-current",
                  native_git_head=source["head"], criteria_sha256=criteria.source_sha256,
                  gate_results=gate_rows)
    native["output_check"] = {"passed": True, "hygiene_violations": [],
                             "size_refusal": None, "abridgement": asdict(output.abridgement),
                             "ordinary_input": proof}
    native["judge"] = {"outcome": "PASS", "truncated_input": False, "gates_shown": True,
                       "model_alias": "independent/fixture",
                       "findings": [{"scenario": scenario, "passed": True}
                                    for scenario in scenarios]}
    authority = {"schema": "ergane.current-ordinary-authority/1",
                 "owner_task_id": admission["owner_task_id"],
                 "consolidated_approval": "APPROVED_BOUNDED_RECOVERY_ONLY",
                 "standing_delegation": "APPROVED_STANDING_OPERATIONAL_DELEGATION",
                 "recovery_budget_override": {
                     "aggregate_measured_executor_hour_ceiling": None,
                     "replacement_hour_ceiling": None,
                     "aggregate_executor_hour_approval_required": False},
                 "comparison_review": {
                     "schema": activation.COMPARISON_REVIEW_SCHEMA,
                     "prospective_receipt_sha256": "a" * 64,
                     "source": {"commit": base},
                     "qualification": {"status": "PENDING"},
                     "authority": {"automatic_application": False,
                                   "execution_authorized": False,
                                   "hosted_comparison_authorized": False,
                                   "pilot_authorized": False}},
                 "permitted_base_refs": [base]}
    subject = {"schema": "ergane.current-ordinary-subject/1",
               "native_git_head": source["head"], "files": source["files"],
               "source_sha256": source["sha256"],
               "dependency_lock_sha256": source["files"]["uv.lock"][1],
               "landing_branch": "ergane-buildout", "native_tested_tree": tested,
               "actual_pr_head": source["head"], "landing_commit": source["head"],
               "hosted_checkout": {"head": source["head"], "files": source["files"],
                                   "source_sha256": source["sha256"]}}
    for name, document in {"native_result": native, "native_criteria": asdict(criteria),
                           "authority": authority, "subject": subject}.items():
        path = directory / f"{name}.json"
        gate.write(path, document)
        admission[name] = {"path": path.name, "sha256": pair._hash(path)}
    admission.update(schema=pair.CURRENT_SCHEMA, base_ref=base,
                     target={"repository": "bryantharpeorg/ergane",
                             "landing_branch": "ergane-buildout", "protected": True},
                     node={"id": "us2", "story": "US2",
                           "feature": "239-recovery-pilot-admission"},
                     native_dispatch="native-current", criteria_sha256=criteria.source_sha256,
                     scenario_ids=scenarios, judge_model="independent/fixture",
                     hosted_comparison_authorized=False, admission_id="current-ordinary-fixture",
                     attempt=1, replay_nonce="current-once")
    for name in ("native_source", "consolidated_approval", "standing_delegation",
                 "recovery_budget_override"):
        admission.pop(name, None)
    admission.pop("environment_policy", None)
    admission["ledger"]["other_consumed_cells"] = ["C07", "C08", "C09", "C10"]
    gate.write(directory / "admission.json", admission)
    return admission


def _admit_current(repo: Path, directory: Path, base: str, store: Path) -> dict:
    return pair.admit_current(repo, directory, branch=pair.CURRENT_BRANCH,
                               base_ref=base, admissions=store)


def test_current_ordinary_admission_binds_complete_native_subject(tmp_path):
    repo, source, record, base = _current_source(tmp_path)
    directory = tmp_path / "prerequisites"
    _current_admission(repo, source, record, directory, base)
    store = tmp_path / "admissions.json"
    result = _admit_current(repo, directory, base, store)
    assert result["status"] == "ADMITTED"
    assert result["schema"] == "ergane.qualification-pair.current-ordinary/1"
    assert result["ordinary_input"]["output_bytes"] <= 98304
    assert result["budget"]["remaining_cells"] == 8
    assert result["qualification_status"] == "PENDING"
    assert not result["live_activation"] and not result["hosted_comparison_authorized"]
    with pytest.raises(pair.Hold, match="replay"):
        _admit_current(repo, directory, base, store)

    cli_store = tmp_path / "cli-admissions.json"
    output = tmp_path / "current-admission.json"
    assert pair.main(["admit-current", "--repo", str(repo), "--prerequisites", str(directory),
                      "--branch", "factory/239-recovery-pilot-admission/us2",
                      "--base-ref", base,
                      "--admissions", str(cli_store), "--admission-id", "current-ordinary-fixture",
                      "--output", str(output)]) == 0
    assert json.loads(output.read_text())["status"] == "ADMITTED"


@pytest.mark.parametrize("defect", [
    "subject", "criteria", "source", "head", "tree", "prompt", "capacity",
    "owner", "receipt", "expiry", "raw",
])
def test_current_admission_refuses_independent_substitutions(tmp_path, defect):
    repo, source, record, base = _current_source(tmp_path)
    directory = tmp_path / "prerequisites"
    admission = _current_admission(repo, source, record, directory, base)

    def reseal(name, document):
        path = directory / f"{name}.json"
        gate.write(path, document)
        admission[name]["sha256"] = pair._hash(path)

    if defect == "subject":
        subject = pair._read(directory / "subject.json")
        reseal("subject", subject | {"actual_pr_head": "d" * 40})
    elif defect == "criteria":
        admission["scenario_ids"] = admission["scenario_ids"][:-1]
    elif defect == "source":
        admission["source"] = source | {"head": "d" * 40}
    elif defect == "head":
        subject = pair._read(directory / "subject.json")
        reseal("subject", subject | {"native_git_head": "d" * 40})
    elif defect == "tree":
        native = pair._read(directory / "native_result.json")
        native["output_check"]["ordinary_input"]["tested_revision"] = "d" * 40
        reseal("native_result", native)
    elif defect == "prompt":
        native = pair._read(directory / "native_result.json")
        native["output_check"]["ordinary_input"]["prompt_sha256"] = "d" * 64
        reseal("native_result", native)
    elif defect == "capacity":
        native = pair._read(directory / "native_result.json")
        native["output_check"]["ordinary_input"]["review_bytes"] += 1
        reseal("native_result", native)
    elif defect == "owner":
        authority = pair._read(directory / "authority.json")
        reseal("authority", authority | {"owner_task_id": "foreign-owner"})
    elif defect == "receipt":
        authority = pair._read(directory / "authority.json")
        reseal("authority", authority | {"comparison_review": {
            **authority["comparison_review"], "prospective_receipt_sha256": "d" * 64}})
    elif defect == "expiry":
        admission["expires_at"] = 0
    elif defect == "raw":
        observed = pair._read(directory / "local-serial/observed.json")
        gate.write(directory / "local-serial/observed.json", observed | {"exit_code": 1})
        admission["local_serial_evidence"]["observed.json"]["sha256"] = pair._hash(
            directory / "local-serial/observed.json")
    gate.write(directory / "admission.json", admission)
    with pytest.raises(pair.Hold):
        _admit_current(repo, directory, base, tmp_path / "admissions.json")
