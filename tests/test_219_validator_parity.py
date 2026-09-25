"""219-US2: old and new validator executions agree, and the benefit can fail.

The controls are deliberately independent of the 133 library-versus-CLI
parity test.  They run real library and CLI faces in a pinned baseline tree
and the candidate tree, with separate isolated stores and equal inputs, then
make each comparison observable by mutating one result.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BASELINE_REVISION = "787ba8503855dca30a5b67c39feca463d0663666"
FIXTURE_TARGET = REPO_ROOT / "tests" / "fixtures" / "spec_validate" / "target-repo"
FIXTURE_SPECS = REPO_ROOT / "tests" / "fixtures" / "spec_validate" / "clean-specs"
DEFECTIVE_SPECS = (
    REPO_ROOT / "tests" / "fixtures" / "spec_validate" / "defective-specs"
)


def _module():
    path = REPO_ROOT / "scripts" / "ci_evidence" / "compare_validator.py"
    assert path.exists(), "the US2 comparison driver does not exist"
    spec = importlib.util.spec_from_file_location("compare_validator_219", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_scenario_1_all_channels_agree_over_enumerated_corpus(tmp_path):
    """T007 [US2-S1]: every report channel and CLI stream agrees independently."""
    module = _module()
    reference_root = module.prepare_reference_tree(
        REPO_ROOT, BASELINE_REVISION, tmp_path
    )
    outcome = module.compare_roots(
        reference_root,
        REPO_ROOT,
        target_repo=FIXTURE_TARGET,
        specs_root=REPO_ROOT / "specs",
        work_dir=tmp_path / "comparison",
        timeout_seconds=120,
    )
    assert outcome["diffs"] == [], outcome
    expected_members = sorted(
        entry.name
        for entry in (REPO_ROOT / "specs").iterdir()
        if entry.is_dir() and (entry / "spec.md").is_file()
    )
    assert outcome["reference"]["corpus_members"] == expected_members
    assert outcome["candidate"]["corpus_members"] == expected_members
    for side in ("reference", "candidate"):
        for member in outcome[side]["members"]:
            assert set(member["library"]) >= {
                "refusals",
                "advisories",
                "information",
                "skipped",
                "checked",
                "findings",
                "judge_evidence",
            }
            assert set(member["cli"]) >= {
                "stdout",
                "stderr",
                "exit_status",
                "document",
            }


def test_scenario_2_each_intended_mismatch_fails(tmp_path):
    """T008 [US2-S2]: corruption is visible; asymmetric corpora cannot pass."""
    module = _module()
    reference_root = module.prepare_reference_tree(
        REPO_ROOT, BASELINE_REVISION, tmp_path
    )
    healthy = module.compare_roots(
        reference_root,
        REPO_ROOT,
        target_repo=REPO_ROOT,
        specs_root=FIXTURE_SPECS,
        work_dir=tmp_path / "controls",
        timeout_seconds=120,
    )
    assert healthy["diffs"] == [], healthy
    finding_healthy = module.compare_roots(
        reference_root,
        REPO_ROOT,
        target_repo=FIXTURE_TARGET,
        specs_root=DEFECTIVE_SPECS,
        work_dir=tmp_path / "finding-controls",
        timeout_seconds=120,
    )
    assert finding_healthy["diffs"] == [], finding_healthy
    reference_member = copy.deepcopy(finding_healthy["reference"]["members"][0])
    candidate_member = copy.deepcopy(finding_healthy["candidate"]["members"][0])

    severity_member = copy.deepcopy(candidate_member)
    severity_member["library"]["findings"][0]["severity"] = (
        "advisory"
        if severity_member["library"]["findings"][0]["severity"] == "refusal"
        else "refusal"
    )
    severity_diffs = module.compare_members(reference_member, severity_member)
    assert severity_diffs, severity_diffs
    assert any(diff == "findings" for diff in severity_diffs)

    missing_layer = copy.deepcopy(candidate_member)
    missing_layer["library"]["checked"] = missing_layer["library"]["checked"][:-1]
    missing_layer["cli"]["document"]["checked"] = missing_layer["cli"]["document"][
        "checked"
    ][:-1]
    missing_diffs = module.compare_members(reference_member, missing_layer)
    assert missing_diffs
    assert any(diff == "checked" for diff in missing_diffs)

    invented = copy.deepcopy(candidate_member)
    invented_finding = {
        "layer": "parity-negative-control",
        "message": "invented",
        "severity": "refusal",
    }
    invented["library"]["findings"].append(invented_finding)
    invented["library"]["refusals"].append(invented_finding)
    invented["cli"]["document"]["findings"].append(dict(invented_finding))
    invented_diffs = module.compare_members(reference_member, invented)
    assert invented_diffs
    assert any(diff == "findings" for diff in invented_diffs)

    full_corpus = tmp_path / "full-corpus"
    reduced_corpus = tmp_path / "reduced-corpus"
    for source in (FIXTURE_SPECS, DEFECTIVE_SPECS):
        shutil.copytree(source, full_corpus, dirs_exist_ok=True)
    shutil.copytree(
        FIXTURE_SPECS / "001-clean-trio",
        reduced_corpus / "001-clean-trio",
    )
    reduced = module.compare_roots(
        reference_root,
        REPO_ROOT,
        target_repo=FIXTURE_TARGET,
        specs_root=full_corpus,
        candidate_specs_root=reduced_corpus,
        work_dir=tmp_path / "corpus-control",
        timeout_seconds=120,
    )
    assert reduced["diffs"]
    assert any(diff.startswith("corpus:") for diff in reduced["diffs"])


def test_scenario_3_profile_evaluation_requires_counts_and_variance():
    """T009 [US2-S3]: profiles prove selected work without a delivery claim."""
    module = _module()
    baseline_profile = {
        "schema": "ergane.ci-evidence.validator-profile/1",
        "identity": {"checkout_sha": BASELINE_REVISION},
        "environment": {
            "python_version": "3.12.3",
            "python_implementation": "CPython",
            "platform": "fixture",
            "selected_variables": {},
            "variables_sha256": "a" * 64,
        },
        "corpus": {
            "member_count": 2,
            "members": ["alpha", "beta"],
            "source_digest": "corpus",
        },
        "counters": {"raw_file_reads": 20, "yaml_parses": 10},
        "costs": {"yaml_parse_seconds": 2.0, "raw_read_seconds": 1.0},
        "process": {"monotonic_elapsed_seconds": 10.0},
    }
    baseline_profiles = []
    candidate_profiles = []
    baseline_costs = [(2.0, 1.0), (2.1, 0.95), (1.9, 1.05)]
    candidate_costs = [(0.5, 1.0), (0.6, 1.05), (0.4, 0.95)]
    for baseline_cost, candidate_cost in zip(baseline_costs, candidate_costs):
        profile = copy.deepcopy(baseline_profile)
        profile["costs"] = {
            "raw_read_seconds": baseline_cost[1],
            "yaml_parse_seconds": baseline_cost[0],
        }
        profile["process"]["monotonic_elapsed_seconds"] = 10.0 + baseline_cost[0]
        baseline_profiles.append(profile)
        candidate = copy.deepcopy(baseline_profile)
        candidate["identity"]["checkout_sha"] = "b" * 40
        candidate["counters"] = {
            "raw_file_reads": 20,
            "yaml_parses": 2,
        }
        candidate["costs"] = {
            "yaml_parse_seconds": candidate_cost[0],
            "raw_read_seconds": candidate_cost[1],
        }
        candidate["process"]["monotonic_elapsed_seconds"] = 4.0 + candidate_cost[0]
        candidate_profiles.append(candidate)
    evidence = module.evaluate_profile_evidence(
        baseline_profiles,
        candidate_profiles,
        dependency_locks=[{"sha256": "c" * 64}, {"sha256": "c" * 64}],
    )
    assert evidence["matched"]["corpus"] is True
    assert evidence["matched"]["environment"] is True
    assert evidence["selected_work"]["baseline_yaml_parses"] == 10
    assert evidence["selected_work"]["candidate_yaml_parses"] == 2
    assert evidence["selected_work"]["raw_file_reads_unchanged"] is True
    assert evidence["distributions"]["yaml_parse_seconds"]["candidate"]["variance"] > 0
    assert evidence["claim"]["reduction_supported"] is True
    assert evidence["claim"]["delivery_target"] == "30-40 minutes: not measured"
    assert evidence["claim"]["fixture_savings_claim_allowed"] is False

    held = module.evaluate_profile_evidence(
        baseline_profiles,
        candidate_profiles[:2],
        dependency_locks=[{"sha256": "c" * 64}, {"sha256": "c" * 64}],
    )
    assert held["claim"]["reduction_supported"] is False
    assert held["claim"]["reasons"]


def test_scenario_4_incomplete_serial_run_holds_optimization(tmp_path):
    """T010 [US2-S4]: focused timing cannot replace incomplete serial evidence."""
    module = _module()
    suite = tmp_path / "suite"
    suite.mkdir()
    suite.joinpath("test_serial_fixture.py").write_text(
        "def test_earlier_failure():\n"
        "    assert 1 == 2\n"
        "\n"
        "\n"
        "def test_hangs():\n"
        "    import time\n"
        "    time.sleep(300)\n",
        encoding="utf-8",
    )
    command = [
        sys.executable,
        str(REPO_ROOT / "scripts" / "ci_evidence" / "record_serial.py"),
        "--record-dir",
        str(tmp_path / "record"),
        "--repo",
        "ergane",
        "--checkout-sha",
        "a" * 40,
        "--source-head",
        "b" * 40,
        "--event-sha",
        "c" * 40,
        "--workflow",
        "test.yml",
        "--run-id",
        "1",
        "--attempt",
        "1",
        "--job-id",
        "1",
        "--runner",
        "local",
        "--dependency-lock",
        str(REPO_ROOT / "uv.lock"),
        "--timeout-seconds",
        "2",
        "-q",
        str(suite),
    ]
    subprocess.run(command, capture_output=True, text=True, timeout=30)
    packet = json.loads((tmp_path / "record" / "packet.json").read_text())
    qualification = module.evaluate_qualification_evidence(
        {"focused_pass": True}, packet
    )
    assert qualification["optimization_held"] is True
    assert qualification["serial"]["terminal_state"] == "incomplete"
    assert qualification["serial"]["timeout_evidence"]["status"] == "timeout"
    assert qualification["earlier_assertion_failures"]
    assert any(
        "test_earlier_failure" in failure["test"]
        for failure in qualification["earlier_assertion_failures"]
    )


def test_missing_baseline_object_is_fetched_from_declared_origin(tmp_path):
    """A one-commit shallow checkout still finds only the pinned baseline."""
    module = _module()
    origin = tmp_path / "origin.git"
    shallow = tmp_path / "shallow"
    subprocess.run(["git", "clone", "--bare", str(REPO_ROOT), str(origin)], check=True)
    tree = subprocess.run(
        ["git", "-C", str(origin), "rev-parse", "HEAD^{tree}"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    child = subprocess.run(
        [
            "git",
            "-C",
            str(origin),
            "commit-tree",
            tree,
            "-m",
            "219 shallow-clone control",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    subprocess.run(
        ["git", "clone", "--depth", "1", f"file://{origin}", str(shallow)], check=True
    )
    absent = subprocess.run(
        ["git", "-C", str(shallow), "cat-file", "-e", f"{BASELINE_REVISION}^{{commit}}"]
    )
    assert absent.returncode != 0
    reference = module.prepare_reference_tree(shallow, BASELINE_REVISION, tmp_path)
    assert subprocess.run(
        ["git", "-C", str(reference), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
    ).stdout.strip() == BASELINE_REVISION
