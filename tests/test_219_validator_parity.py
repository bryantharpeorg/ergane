"""US2: independent baseline comparison and measured validator profiles."""

from __future__ import annotations

import shutil
import copy
import json
from pathlib import Path

import pytest

from scripts.ci_evidence.compare_validator import (
    evaluate_qualification,
    compare_execution_results,
    run_comparison,
    run_profiles,
)


REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def baseline_worktree(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Create a separate checkout at the revision immediately before US1."""
    import subprocess

    us1_revision = subprocess.run(
        ["git", "log", "-n", "1", "--format=%H", "--", "factory/roadmap/models.py"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    revision = subprocess.run(
        ["git", "rev-parse", f"{us1_revision}^"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    path = tmp_path_factory.mktemp("validator-parity-baseline")
    subprocess.run(
        [
            "git",
            "worktree",
            "add",
            "--detach",
            str(path),
            revision,
        ],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    try:
        yield path
    finally:
        subprocess.run(
            ["git", "worktree", "remove", "--force", str(path)],
            cwd=REPO_ROOT,
            check=False,
            capture_output=True,
            text=True,
        )


def test_full_corpus_reference_and_candidate_agree(
    baseline_worktree: Path,
) -> None:
    """T007. All corpus members agree in independent processes and trees."""
    specs_root = REPO_ROOT / "specs"
    result = run_comparison(
        REPO_ROOT,
        baseline_worktree,
        candidate_specs_root=specs_root,
        reference_specs_root=baseline_worktree / "specs",
        candidate_target_repo=REPO_ROOT,
        reference_target_repo=REPO_ROOT,
    )
    assert result["differences"] == []
    assert result["inputs_match"] is True
    assert result["locked_environment_matches"] is True
    assert (
        result["public_results_sha256"]["candidate"]
        == result["public_results_sha256"]["reference"]
    )
    assert result["candidate"]["process_id"] != result["reference"]["process_id"]
    assert Path(result["candidate"]["worker_root"]) != Path(
        result["reference"]["worker_root"]
    )
    assert (
        result["findings_store_paths"]["candidate"]
        != result["findings_store_paths"]["reference"]
    )
    assert [member["name"] for member in result["candidate"]["members"]] == sorted(
        path.name for path in specs_root.iterdir() if (path / "spec.md").is_file()
    )


def _write_compact_corpus(specs_root: Path) -> None:
    fixture = REPO_ROOT / "tests" / "fixtures" / "spec_validate" / "clean-specs"
    shutil.copytree(fixture, specs_root, dirs_exist_ok=True)
    refusing = specs_root / "002-parity-refusal"
    refusing.mkdir()
    shutil.copy2(fixture / "001-clean-trio" / "spec.md", refusing / "spec.md")
    (refusing / "plan.md").write_text("# Plan\n\nThe graph compiles.\n")
    (refusing / "tasks.md").write_text("# Tasks\n\nNo declared slice.\n")


def _corrupt(member: dict, *, severity: bool, missing_layer: bool, invented: bool) -> None:
    if severity:
        original = member["library"]["refusals"][0]
        finding = dict(original)
        finding["severity"] = "advisory"
        member["library"]["refusals"].remove(original)
        for run_finding in member["library"]["findings"]:
            if run_finding == original:
                run_finding["severity"] = "advisory"
        member["library"]["advisories"].append(finding)
        member["library"]["verdict"] = "pass"
    if missing_layer:
        member["library"]["checked"].pop()
    if invented:
        invented_finding = {
            "layer": "negative-control",
            "message": "invented by the control",
            "severity": "refusal",
        }
        member["library"]["findings"].append(invented_finding)
        member["library"]["refusals"].append(invented_finding)


def test_negative_controls_fail_the_intended_comparison(
    baseline_worktree: Path,
    tmp_path: Path,
) -> None:
    """T008. Every corruption is visible; both executions remain separate objects."""
    candidate_specs = tmp_path / "candidate" / "specs"
    reference_specs = tmp_path / "reference" / "specs"
    _write_compact_corpus(candidate_specs)
    _write_compact_corpus(reference_specs)
    fixture = REPO_ROOT / "tests" / "fixtures" / "spec_validate" / "target-repo"
    result = run_comparison(
        REPO_ROOT,
        baseline_worktree,
        candidate_specs_root=candidate_specs,
        reference_specs_root=reference_specs,
        candidate_target_repo=fixture,
        reference_target_repo=fixture,
    )
    assert result["differences"] == []
    reference = copy.deepcopy(result["reference"])
    candidate = copy.deepcopy(result["candidate"])
    assert reference is not candidate

    corrupt = copy.deepcopy(reference)
    _corrupt(corrupt["members"][1], severity=True, missing_layer=False, invented=False)
    corrupt["members"][1]["cli"]["document"]["findings"][0]["severity"] = "advisory"
    corrupt["members"][1]["cli"]["stdout"] = json.dumps(
        corrupt["members"][1]["cli"]["document"], indent=2
    )
    corruption = compare_execution_results(corrupt, candidate)
    assert any("library findings:" in difference for difference in corruption)
    assert any("library verdict:" in difference for difference in corruption)

    corrupt = copy.deepcopy(reference)
    _corrupt(corrupt["members"][0], severity=False, missing_layer=True, invented=False)
    corruption = compare_execution_results(corrupt, candidate)
    assert any("library checked:" in difference for difference in corruption)

    corrupt = copy.deepcopy(candidate)
    _corrupt(corrupt["members"][0], severity=False, missing_layer=False, invented=True)
    corruption = compare_execution_results(corrupt, reference)
    assert any("library findings:" in difference for difference in corruption)

    corrupt = copy.deepcopy(candidate)
    corrupt["members"].pop()
    corruption = compare_execution_results(corrupt, reference)
    assert any(difference.startswith("corpus:") for difference in corruption)


def test_profiles_show_selected_parse_work_reduced(
    baseline_worktree: Path,
    tmp_path: Path,
) -> None:
    """T009. Repeated parse counts and timed work fall; no target is claimed."""
    candidate_specs = tmp_path / "candidate" / "specs"
    reference_specs = tmp_path / "reference" / "specs"
    fixture = REPO_ROOT / "tests" / "fixtures" / "spec_validate" / "clean-specs"
    for member_number in range(24):
        destination = candidate_specs / f"{member_number:03d}-parity-member"
        shutil.copytree(fixture / "001-clean-trio", destination)
    shutil.copytree(candidate_specs, reference_specs)
    target = REPO_ROOT / "tests" / "fixtures" / "spec_validate" / "target-repo"
    profiles = run_profiles(
        REPO_ROOT,
        baseline_worktree,
        candidate_specs_root=candidate_specs,
        reference_specs_root=reference_specs,
        candidate_target_repo=target,
        reference_target_repo=target,
        repeats=3,
    )

    assert profiles["repeats"] == 3
    assert profiles["corpus"]["member_count"] == 24
    assert profiles["inputs_match"] is True
    assert profiles["locked_environment_matches"] is True
    assert profiles["candidate"]["summary"]["yaml_parse_count"]["median"] < (
        profiles["reference"]["summary"]["yaml_parse_count"]["median"]
    )
    assert profiles["candidate"]["summary"]["yaml_parse_seconds"]["median"] < (
        profiles["reference"]["summary"]["yaml_parse_seconds"]["median"]
    )
    assert profiles["candidate"]["summary"]["yaml_parse_seconds"]["variance"] >= 0
    assert profiles["candidate"]["summary"]["read_count"] == profiles["reference"]["summary"]["read_count"]
    assert "30 percent" not in profiles


def test_qualification_holds_optimization_until_serial_run_completes() -> None:
    """T010. A focused pass cannot release a failed or incomplete serial gate."""
    record = {
        "focused": {"status": "pass", "command": "uv run pytest -q tests/test_219_validator_parity.py"},
        "serial": {
            "status": "timeout",
            "complete": False,
            "assertion_failures": [
                "tests/test_133_us4_corpus_parity.py::test_both_faces_agree_over_every_corpus_spec",
            ],
            "contention": "three workers were active during the timed phase",
        },
    }
    verdict = evaluate_qualification(record)

    assert verdict["held"] is True
    assert verdict["reasons"] == [
        "the complete serial run did not pass",
        "the complete serial run did not terminate",
        "earlier assertion failures remain visible",
        "contention evidence remains visible",
    ]

    complete = copy.deepcopy(record)
    complete["serial"] = {
        "status": "pass",
        "complete": True,
        "assertion_failures": [],
        "contention": None,
    }
    assert evaluate_qualification(complete)["held"] is False
