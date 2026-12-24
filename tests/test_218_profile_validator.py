"""218-US3: profile the real validator without sampling its corpus."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
PROFILE = REPO_ROOT / "scripts" / "ci_evidence" / "profile_validator.py"
DELIVERY = REPO_ROOT / "scripts" / "ci_evidence" / "delivery.py"
PROFILE_SCHEMA = "ergane.ci-evidence.validator-profile/1"
BASELINE_SCHEMA = "ergane.ci-evidence.validator-baseline/1"
EXPECTED_CORPUS_SIZE = 263


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def profile_module():
    return _load("profile_validator_218_us3", PROFILE)


@pytest.fixture()
def delivery_module():
    return _load("delivery_218_us2", DELIVERY)


def _write_spec(corpus: Path, name: str) -> None:
    directory = corpus / name
    directory.mkdir()
    (directory / "spec.md").write_text(
        "---\nstate: draft\n---\n\n# fixture\n\n## Scenarios\n"
        "1. Given a fixture, When validation runs, Then profiling observes it.\n",
        encoding="utf-8",
    )


def _profile_args(tmp_path: Path, revision: str = "r" * 40) -> list[str]:
    return [
        "--target",
        str(REPO_ROOT),
        "--specs-root",
        str(tmp_path / "specs"),
        "--revision",
        revision,
        "--output",
        str(tmp_path / "profile-output"),
    ]


@pytest.mark.extended_regression
def test_scenario_1_profile_names_named_work_and_actual_identity(
    profile_module, tmp_path, monkeypatch
):
    corpus = REPO_ROOT / "specs"
    expected_members = [
        entry.name
        for entry in sorted(corpus.iterdir())
        if entry.is_dir() and (entry / "spec.md").is_file()
    ]
    assert len(expected_members) == EXPECTED_CORPUS_SIZE
    revision = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], text=True, cwd=REPO_ROOT
    ).strip()

    original_now = profile_module._utc_now

    def counted_now():
        value = original_now()
        profile_module._utc_now.calls += 1
        return value

    monkeypatch.setattr(profile_module, "_utc_now", counted_now)

    result = subprocess.run(
        [
            sys.executable,
            str(PROFILE),
            "--target",
            str(REPO_ROOT),
            "--specs-root",
            str(corpus),
            "--revision",
            revision,
            "--output",
            str(tmp_path / "profile-output"),
        ],
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert result.returncode == 0, result.stderr
    report_path = tmp_path / "profile-output" / "profile.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))

    assert report["schema"] == PROFILE_SCHEMA
    assert report["corpus"]["member_count"] == EXPECTED_CORPUS_SIZE
    assert report["corpus"]["members"] == expected_members
    symbols = {
        (entry["file"], entry["function"]): entry
        for entry in report["profile"]["symbols"]
    }
    frontmatter = symbols[("factory/spec/layers.py", "_check_frontmatter")]
    roadmap = symbols[("factory/roadmap/models.py", "read_roadmap")]
    assert frontmatter["call_count"] >= EXPECTED_CORPUS_SIZE
    assert roadmap["call_count"] >= EXPECTED_CORPUS_SIZE
    assert frontmatter["cumulative_seconds"] > 0
    assert roadmap["cumulative_seconds"] > 0
    assert report["counters"]["raw_file_reads"] > 0
    assert report["counters"]["yaml_parses"] > 0
    assert report["costs"]["raw_read_seconds"] != report["costs"]["yaml_parse_seconds"]
    assert set(report["profile"]["controls"]) == {
        "089-corpus-fixes",
        "102-corpus-verdict",
        "133-corpus-parity",
    }
    assert report["profile"]["phase_outcomes"]["frontmatter"]["pass"] >= 0
    for outcome in report["profile"]["phase_outcomes"].values():
        assert outcome.get("pass", 0) >= 0
        assert outcome.get("fail", 0) >= 0
        assert outcome.get("skipped", 0) >= 0
    frontmatter_outcome = report["profile"]["phase_outcomes"]["frontmatter"]
    assert (
        frontmatter_outcome["pass"] + frontmatter_outcome["fail"]
        == EXPECTED_CORPUS_SIZE
    )
    assert (
        report["outcomes"]["pass"] + report["outcomes"]["fail"]
        == EXPECTED_CORPUS_SIZE
    )

    identity = report["identity"]
    assert identity["checkout_sha"] == revision
    assert identity["source_head"] == revision
    assert identity["event_sha"].startswith("unavailable: event_sha")
    assert identity["workflow"].startswith("unavailable: workflow")
    assert identity["run_id"].startswith("unavailable: run_id")
    assert identity["attempt"].startswith("unavailable: attempt")
    assert identity["job_id"].startswith("unavailable: job_id")
    assert identity["runner"].startswith("unavailable: runner")
    assert report["command"]["argv"][-2:] == ["--output", str(tmp_path / "profile-output")]
    assert report["environment"]["python_version"]
    assert report["environment"]["platform"]
    assert report["provenance"]["source_hashes"]["docs/ci/measurement.md"]
    assert report["process"]["monotonic_elapsed_seconds"] < 3600


def test_scenario_2_fresh_enumeration_keeps_costs_separate(
    profile_module, tmp_path
):
    corpus = tmp_path / "specs"
    corpus.mkdir()
    _write_spec(corpus, "001-first")
    profile = profile_module.profile_corpus(corpus, REPO_ROOT)
    repeated = profile_module.profile_corpus(corpus, REPO_ROOT)
    assert profile["corpus"]["members"] == repeated["corpus"]["members"] == [
        "001-first"
    ]

    _write_spec(corpus, "003-added")
    grown = profile_module.profile_corpus(corpus, REPO_ROOT)
    assert grown["corpus"]["members"] == ["001-first", "003-added"]
    assert grown["counters"]["raw_file_reads"] > profile["counters"]["raw_file_reads"]
    assert grown["counters"]["yaml_parses"] > profile["counters"]["yaml_parses"]
    assert grown["costs"]["raw_read_seconds"] >= 0
    assert grown["costs"]["yaml_parse_seconds"] >= 0
    assert (
        grown["profile"]["counter_separation"]["raw_read_seconds"]
        != grown["profile"]["counter_separation"]["yaml_parse_seconds"]
    )


def _five_profiles(profile_module, tmp_path) -> list[dict]:
    corpus = tmp_path / "specs"
    corpus.mkdir(exist_ok=True)
    _write_spec(corpus, "001-first")
    return [
        profile_module.profile_corpus(
            corpus,
            REPO_ROOT,
            repository="bryantharpeorg/ergane",
            revision="a" * 40,
            source_head="a" * 40,
            event_sha="c" * 40,
            workflow="test.yml",
            run_id=str(101 + index),
            attempt="1",
            job_id=str(9001 + index),
            runner="hosted",
        )
        for index in range(5)
    ]


def test_scenario_3_baseline_report_preserves_delivery_and_source_hashes(
    profile_module, delivery_module, tmp_path
):
    profiles = _five_profiles(profile_module, tmp_path)
    profile_paths = []
    for index, document in enumerate(profiles):
        path = tmp_path / f"profile-{index}.json"
        path.write_text(json.dumps(document), encoding="utf-8")
        profile_paths.append(path)

    repository = "bryantharpeorg/ergane"
    revision = "a" * 40
    landed = "1" * 40
    verifications = []
    jobs = []
    for index in range(5):
        run_id = str(101 + index)
        job_id = str(9001 + index)
        started = f"2026-09-20T10:0{index}:00Z"
        completed = f"2026-09-20T10:1{index}:00Z"
        verifications.append(
            {
                "schema": "ergane.ci-evidence.serial/1",
                "identity": {
                    "schema": "ergane.ci-evidence.identity/1",
                    "repository": repository,
                    "checkout_sha": revision,
                    "source_head": revision,
                    "event_sha": "c" * 40,
                    "workflow": "test.yml",
                    "run_id": run_id,
                    "attempt": "1",
                    "job_id": job_id,
                    "runner": "hosted",
                    "dependency_lock": {"path": "/uv.lock", "sha256": "d" * 64},
                    "tool_versions": {"pytest": "9.1.1", "python": "3.12.3"},
                    "run_inputs": {},
                },
                "process": {
                    "status": "completed",
                    "exit_code": 0,
                    "utc_started": started,
                    "utc_finished": completed,
                    "duration_ms": 600_000.0,
                },
                "terminal": {"state": "complete", "reasons": []},
            }
        )
        jobs.append(
            {
                "run_id": run_id,
                "workflow": "test.yml",
                "attempt": 1,
                "event": "pull_request",
                "head_sha": revision,
                "started_at": started,
                "completed_at": completed,
                "jobs": [
                    {
                        "job_id": job_id,
                        "started_at": started,
                        "completed_at": completed,
                        "conclusion": "success",
                        "runner": {"labels": ["ubuntu-24.04"]},
                        "lock_digest": "sha256:" + "e" * 64,
                    }
                ],
            }
        )
    runs = {
        "schema": "ergane.ci-evidence.runs/1",
        "repository": repository,
        "runs": jobs,
    }
    events = {
        "schema": "ergane.ci-evidence.events/1",
        "repository": repository,
        "events": [
            {
                "kind": "pr_created",
                "pr": 650,
                "head_sha": revision,
                "at": "2026-09-20T09:00:00Z",
            },
            {
                "kind": "merged",
                "pr": 650,
                "merged_sha": landed,
                "at": "2026-09-20T12:00:00Z",
            },
        ],
    }
    cohort = {
        "schema": "ergane.ci-evidence.cohort/1",
        "cohort": "218-us3-frozen-baseline",
        "repository": repository,
        "prs": [
            {
                "pr": 650,
                "head_sha": revision,
                "merge_sha": None,
                "merge_group_sha": None,
                "landed_sha": landed,
                "merged": True,
                "merged_at": "2026-09-20T12:00:00Z",
                "verifications": [
                    {
                        "workflow": "test.yml",
                        "run_id": str(101 + index),
                        "attempt": "1",
                        "job_id": str(9001 + index),
                        "checkout_sha": revision,
                    }
                    for index in range(5)
                ],
                "qualification": False,
            }
        ],
        "merge_groups": [],
        "pushes": [],
        "pagination": {"expected_runs": None, "cutoff": None},
    }
    delivery_report = delivery_module.import_cohort(
        cohort, runs, events, verifications
    )
    delivery_path = tmp_path / "delivery.json"
    delivery_path.write_text(json.dumps(delivery_report), encoding="utf-8")

    selection = {
        "schema": BASELINE_SCHEMA,
        "source": "authentic_hosted",
        "command": "profile_validator --report",
        "delivery_command": "delivery --cohort",
        "observations": [
            {"profile_sha256": profiles[index]["profile_sha256"], "outcome": "pass"}
            | {
                "delivery_ref": {
                    "pr": 650,
                    "run_id": str(101 + index),
                    "attempt": "1",
                    "job_id": str(9001 + index),
                }
            }
            for index in range(5)
        ],
    }
    selection_path = tmp_path / "selection.json"
    selection_path.write_text(json.dumps(selection), encoding="utf-8")
    report_path = tmp_path / "baseline.json"

    result = subprocess.run(
        [
            sys.executable,
            str(PROFILE),
            "--report",
            "--selection",
            str(selection_path),
            "--profiles",
            *[str(path) for path in profile_paths],
            "--delivery",
            str(delivery_path),
            "--output",
            str(report_path),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(report_path.read_text(encoding="utf-8"))

    assert report["schema"] == BASELINE_SCHEMA
    assert report["sample_counts"] == {"profiles": 5, "matched": 5}
    assert report["outcomes"] == {"fail": 5}
    assert report["delivery_metrics"]["median_runner_minutes"] == 10.0
    assert report["delivery_metrics"]["range_runner_minutes"] == 0.0
    assert report["queue_effects"]["pr_to_merge_minutes"] == 180.0
    assert report["queue_effects"]["pr_to_merge_range_minutes"] == 0.0
    assert report["queue_effects"]["wall_minutes"] == 14.0
    assert report["queue_effects"]["unsuccessful_runner_minutes"] == 0.0
    assert report["queue_effects"]["rebuild_or_retry_job_attempts"] == 0
    assert report["delivery_outcomes"] == {"success": 5}
    assert report["unknown_intervals"] == [
        "implementation_return_to_merged_at",
        "factory_recognition_delay",
    ]
    assert report["one_time_cost"]["runner_minutes"] == 0.0
    assert report["rollout_comparison"]["state"] == "baseline_only"
    assert report["rollout_comparison"]["measured_savings"] is None
    assert report["source_hashes"]["selection.json"]
    assert report["source_hashes"]["delivery.json"]
    assert report["source_hashes"]["profiles"] == [
        document["profile_sha256"] for document in profiles
    ]


def test_scenario_4_missing_hosted_observations_cannot_claim_savings(
    profile_module, tmp_path
):
    corpus = tmp_path / "specs"
    corpus.mkdir()
    _write_spec(corpus, "001-first")
    profiles = [
        profile_module.profile_corpus(corpus, REPO_ROOT) for _ in range(2)
    ]
    profile_paths = []
    for index, document in enumerate(profiles):
        path = tmp_path / f"profile-{index}.json"
        path.write_text(json.dumps(document), encoding="utf-8")
        profile_paths.append(path)
    selection = {
        "schema": BASELINE_SCHEMA,
        "source": "local_fixture",
        "command": "profile_validator --report",
        "observations": [
            {"profile_sha256": document["profile_sha256"], "outcome": "pass"}
            for document in profiles
        ],
    }
    selection_path = tmp_path / "selection.json"
    selection_path.write_text(json.dumps(selection), encoding="utf-8")
    report_path = tmp_path / "baseline.json"

    result = subprocess.run(
        [
            sys.executable,
            str(PROFILE),
            "--report",
            "--selection",
            str(selection_path),
            "--profiles",
            *[str(path) for path in profile_paths],
            "--output",
            str(report_path),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(report_path.read_text(encoding="utf-8"))

    assert report["evidence_required"] == [
        "at_least_five_authentic_hosted_matched_observations",
        "complete_delivery_inputs",
        "candidate_observations",
    ]
    assert report["rollout_comparison"]["eligible"] is False
    assert report["rollout_comparison"]["measured_savings"] is None
    assert report["rollout_comparison"]["target"] == "30-40 minutes: not measured"
    assert "target_minutes" not in report
