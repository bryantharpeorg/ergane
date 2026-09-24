"""218-US2: delivery and hosted cost are reconstructed without dropping work.

US2 consumes the landed US1 execution-identity packet through the explicit
merge edge: exported GitHub runs/jobs, PR/queue events and bounded local
verification records are joined by exact identity and evaluated with interval
and cost arithmetic that is asserted independently of the importer's own
summaries.

Every fixture here is a literal dictionary with known timelines; nothing is
scraped, mutated or asserted on ambient host state (constitution II).  The
importer is exercised through its import function for the arithmetic and once
through the CLI for the read-only, write-only-to-`--out` contract.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
DELIVERY = REPO_ROOT / "scripts" / "ci_evidence" / "delivery.py"

COHORT_SCHEMA = "ergane.ci-evidence.cohort/1"
RUNS_SCHEMA = "ergane.ci-evidence.runs/1"
EVENTS_SCHEMA = "ergane.ci-evidence.events/1"
SERIAL_SCHEMA = "ergane.ci-evidence.serial/1"
REPORT_SCHEMA = "ergane.ci-evidence.delivery/1"
REPO = "bryantharpeorg/ergane"
MERGE_GROUP = "f" * 40
HEAD = "a" * 40
HEAD_2 = "b" * 40
LANDED = "1" * 40


def _load_module():
    spec = importlib.util.spec_from_file_location("delivery_218_us2", DELIVERY)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def delivery():
    return _load_module()


def _verification(
    checkout_sha: str,
    run_id: str,
    attempt: str,
    job_id: str,
    started: str,
    finished: str,
) -> dict:
    return {
        "schema": SERIAL_SCHEMA,
        "identity": {
            "schema": "ergane.ci-evidence.identity/1",
            "repository": REPO,
            "checkout_sha": checkout_sha,
            "source_head": checkout_sha,
            "event_sha": "c" * 40,
            "workflow": "test.yml",
            "run_id": run_id,
            "attempt": attempt,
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
            "utc_finished": finished,
            "duration_ms": 1_800_000.0,
        },
        "terminal": {"state": "complete", "reasons": []},
    }


def _job(
    job_id: str,
    started: str,
    completed: str,
    conclusion: str = "success",
    *,
    labels: list[str] | None = None,
    image: str = "ubuntu-24.04",
    lock_digest: str = "sha256:" + "e" * 64,
) -> dict:
    return {
        "job_id": job_id,
        "name": "test",
        "started_at": started,
        "completed_at": completed,
        "conclusion": conclusion,
        "runner": {"labels": labels or ["ubuntu-24.04"], "image": image},
        "lock_digest": lock_digest,
    }


def _run(run_id: str, attempt: int, jobs: list[dict]) -> dict:
    return {
        "run_id": run_id,
        "workflow": "test.yml",
        "attempt": attempt,
        "event": "pull_request",
        "head_sha": HEAD,
        "started_at": min(job["started_at"] for job in jobs),
        "completed_at": max(job["completed_at"] for job in jobs),
        "jobs": jobs,
    }


def _runs_doc(runs: list[dict]) -> dict:
    return {
        "schema": RUNS_SCHEMA,
        "repository": REPO,
        "exported_at": "2026-09-22T00:00:00Z",
        "runs": runs,
    }


def _events_doc(events: list[dict]) -> dict:
    return {
        "schema": EVENTS_SCHEMA,
        "repository": REPO,
        "events": events,
    }


def _ref(run_id: str, attempt: str, job_id: str, checkout_sha: str = HEAD) -> dict:
    return {
        "workflow": "test.yml",
        "run_id": run_id,
        "attempt": attempt,
        "job_id": job_id,
        "checkout_sha": checkout_sha,
    }


def _pr(
    number: int,
    head_sha: str,
    *,
    merged: bool | None = True,
    merged_at: str | None = "2026-09-20T12:00:00Z",
    verifications: list[dict] | None = None,
    qualification: bool = False,
    merge_group_sha: str | None = MERGE_GROUP,
) -> dict:
    return {
        "pr": number,
        "head_sha": head_sha,
        "merge_sha": None,
        "merge_group_sha": merge_group_sha,
        "landed_sha": LANDED if merged else None,
        "merged": merged,
        "merged_at": merged_at,
        "verifications": verifications or [],
        "qualification": qualification,
    }


def _cohort(prs: list[dict], **extra) -> dict:
    document = {
        "schema": COHORT_SCHEMA,
        "cohort": "q07-batch-1",
        "repository": REPO,
        "prs": prs,
        "merge_groups": [],
        "pushes": [],
        "pagination": {"expected_runs": None, "cutoff": None},
    }
    document.update(extra)
    return document


def _minutes(seconds: float) -> float:
    return round(seconds / 60.0, 6)


def _scenario1_fixtures() -> tuple[dict, dict, dict, list[dict]]:
    verification = _verification(
        HEAD,
        "101",
        "1",
        "9001",
        "2026-09-20T10:00:00Z",
        "2026-09-20T10:30:00Z",
    )
    runs = _runs_doc(
        [
            _run(
                "101",
                1,
                [_job("9001", "2026-09-20T10:00:30Z", "2026-09-20T10:09:30Z")],
            )
        ]
    )
    events = _events_doc(
        [
            {"kind": "pr_created", "pr": 650, "head_sha": HEAD, "at": "2026-09-20T09:00:00Z"},
            {"kind": "enqueue", "pr": 650, "merge_group_sha": MERGE_GROUP, "at": "2026-09-20T11:00:00Z"},
            {"kind": "merge_group_completed", "merge_group_sha": MERGE_GROUP, "cohort_prs": [650], "at": "2026-09-20T11:30:00Z"},
            {"kind": "merged", "pr": 650, "merged_sha": LANDED, "at": "2026-09-20T12:00:00Z"},
            {"kind": "factory_recognized", "pr": 650, "at": "2026-09-20T12:05:00Z"},
        ]
    )
    cohort = _cohort(
        [
            _pr(
                650,
                HEAD,
                verifications=[_ref("101", "1", "9001")],
            )
        ]
    )
    return cohort, runs, events, [verification]


def test_scenario_1_delivery_intervals_are_distinct_and_unknown_stays_unknown(
    delivery,
) -> None:
    cohort, runs, events, verifications = _scenario1_fixtures()
    report = delivery.import_cohort(cohort, runs, events, verifications)

    assert report["schema"] == REPORT_SCHEMA
    assert report["sealed"] is True
    entry = report["prs"][0]
    intervals = entry["intervals"]
    values = {
        intervals["implementation_return_to_merged_at"]["minutes"],
        intervals["verification_start_proxy"]["minutes"],
        intervals["pr_to_merge"]["minutes"],
        intervals["factory_recognition_delay"]["minutes"],
    }
    assert values == {90.0, 30.0, 180.0, 5.0}
    assert len(values) == 4

    unknown = delivery.import_cohort(
        _cohort([_pr(651, HEAD_2, merged_at=None, merged=None)]),
        runs,
        _events_doc(
            [
                {
                    "kind": "pr_created",
                    "pr": 651,
                    "head_sha": HEAD_2,
                    "at": "2026-09-20T09:00:00Z",
                }
            ]
        ),
        verifications,
    )
    unknown_intervals = unknown["prs"][0]["intervals"]
    assert unknown_intervals["implementation_return_to_merged_at"] is None
    assert unknown_intervals["pr_to_merge"] is None
    assert unknown_intervals["factory_recognition_delay"] is None
    assert unknown_intervals["implementation_return_to_merged_at"] != 0.0


def test_scenario_2_cost_counts_every_attempt_once_and_allocates_shared_once(
    delivery,
) -> None:
    verification = _verification(
        HEAD,
        "101",
        "1",
        "9001",
        "2026-09-20T10:00:30Z",
        "2026-09-20T10:09:30Z",
    )
    retry = _verification(
        HEAD,
        "101",
        "2",
        "9003",
        "2026-09-20T10:15:30Z",
        "2026-09-20T10:29:30Z",
    )
    rebuild = _verification(
        HEAD,
        "102",
        "1",
        "9100",
        "2026-09-20T11:00:30Z",
        "2026-09-20T11:09:30Z",
    )
    runs = _runs_doc(
        [
            _run(
                "101",
                1,
                [
                    _job("9001", "2026-09-20T10:00:00Z", "2026-09-20T10:10:00Z"),
                    _job("9002", "2026-09-20T10:05:00Z", "2026-09-20T10:20:00Z"),
                ],
            ),
            _run(
                "101",
                2,
                [
                    _job(
                        "9003",
                        "2026-09-20T10:15:00Z",
                        "2026-09-20T10:30:00Z",
                        "cancelled",
                    )
                ],
            ),
            _run("102", 1, [_job("9100", "2026-09-20T11:00:00Z", "2026-09-20T11:10:00Z")]),
            _run("200", 1, [_job("9500", "2026-09-20T12:00:00Z", "2026-09-20T13:00:00Z")]),
        ]
    )
    events = _events_doc(
        [
            {"kind": "pr_created", "pr": 651, "head_sha": HEAD, "at": "2026-09-20T09:00:00Z"},
            {"kind": "merged", "pr": 651, "merged_sha": LANDED, "at": "2026-09-20T13:00:00Z"},
            {"kind": "merged", "pr": 652, "merged_sha": "2" * 40, "at": "2026-09-20T13:10:00Z"},
        ]
    )
    cohort = _cohort(
        [
            _pr(
                651,
                HEAD,
                merged_at="2026-09-20T13:00:00Z",
                verifications=[
                    _ref("101", "1", "9001"),
                    _ref("101", "2", "9003"),
                    _ref("102", "1", "9100"),
                ],
            ),
            _pr(652, HEAD_2, merged_at="2026-09-20T13:10:00Z"),
        ],
        merge_groups=[
            {
                "merge_group_sha": MERGE_GROUP,
                "cohort_prs": [651, 652],
                "verifications": [_ref("200", "1", "9500")],
            }
        ],
    )
    report = delivery.import_cohort(
        cohort, runs, events, [verification, retry, rebuild]
    )

    assert report["sealed"] is True
    totals = report["totals"]
    assert totals["unit"] == "minutes"
    assert round(totals["rollout_runner_minutes"], 6) == 110.0
    assert round(totals["wall_minutes"], 6) == 100.0
    assert round(totals["unsuccessful_runner_minutes"], 6) == 15.0
    assert round(totals["shared_runner_minutes"], 6) == 60.0
    assert round(totals["observed_runner_minutes"], 6) == 110.0

    pr_entry = next(row for row in report["prs"] if row["pr"] == 651)
    assert round(pr_entry["runner_minutes"], 6) == 50.0
    assert round(pr_entry["allocated_shared_minutes"], 6) == 30.0
    assert pr_entry["job_attempts"] == 4
    assert len(pr_entry["attempt_keys"]) == 4

    cost = report["cost_per_merged_pr"]
    assert round(cost["runner_minutes"], 6) == 55.0
    assert cost["merged_prs"] == 2

    shared_job = delivery.import_cohort(
        cohort, runs, events, [verification, verification]
    )
    assert len(shared_job["dedupe"]["verification_transport_copies"]) == 1


def test_scenario_3_incomplete_cohort_names_gaps_and_refuses_contradictions(
    delivery, tmp_path
) -> None:
    verification = _verification(
        "9" * 40,
        "101",
        "1",
        "9001",
        "2026-09-20T10:00:00Z",
        "2026-09-20T10:30:00Z",
    )
    runs = _runs_doc([_run("101", 1, [_job("9001", "2026-09-20T10:00:00Z", "2026-09-20T10:10:00Z")])])
    events = _events_doc(
        [
            {"kind": "pr_created", "pr": 650, "head_sha": HEAD, "at": "2026-09-20T09:00:00Z"},
            {"kind": "merged", "pr": 650, "merged_sha": LANDED, "at": "2026-09-20T12:00:00Z"},
        ]
    )
    cohort = _cohort(
        [_pr(650, HEAD, verifications=[_ref("101", "1", "9001")])],
        pushes=[{"commit": "2" * 40, "complete": False}],
        pagination={"expected_runs": 2, "cutoff": None},
    )
    report = delivery.import_cohort(cohort, runs, events, [verification])

    assert report["sealed"] is False
    assert any(gap.startswith("missing-page:runs") for gap in report["gaps"])
    assert any(gap.startswith("wrong-revision:") for gap in report["gaps"])
    assert any(gap.startswith("unfinished-push:") for gap in report["gaps"])
    assert report["cost_per_merged_pr"] is None
    assert report["comparison"] is None
    assert report["totals"]["observed_runner_minutes"] is not None
    assert report["totals"]["coverage"]["declared_runs"] == 2
    assert report["totals"]["coverage"]["observed_runs"] == 1

    contradictory_runs = _runs_doc(
        [
            _run("101", 1, [_job("9001", "2026-09-20T10:00:00Z", "2026-09-20T10:10:00Z")]),
            _run("101", 1, [_job("9001", "2026-09-20T10:00:00Z", "2026-09-20T10:12:00Z")]),
        ]
    )
    with pytest.raises(delivery.ContradictoryDuplicate):
        delivery.import_cohort(cohort, contradictory_runs, events, [verification])

    identical_runs = _runs_doc(
        [
            _run("101", 1, [_job("9001", "2026-09-20T10:00:00Z", "2026-09-20T10:10:00Z")]),
            _run("101", 1, [_job("9001", "2026-09-20T10:00:00Z", "2026-09-20T10:10:00Z")]),
        ]
    )
    deduped = delivery.import_cohort(cohort, identical_runs, events, [verification])
    assert len(deduped["dedupe"]["run_transport_copies"]) == 1


def test_scenario_4_zero_merge_and_qualification_are_reported_separately(
    delivery,
) -> None:
    verification = _verification(
        HEAD,
        "101",
        "1",
        "9001",
        "2026-09-20T10:00:00Z",
        "2026-09-20T10:30:00Z",
    )
    cancelled = _verification(
        HEAD_2,
        "103",
        "1",
        "9300",
        "2026-09-20T10:00:00Z",
        "2026-09-20T10:30:00Z",
    )
    runs = _runs_doc(
        [
            _run("101", 1, [_job("9001", "2026-09-20T10:00:00Z", "2026-09-20T10:10:00Z")]),
            _run(
                "103",
                1,
                [_job("9300", "2026-09-20T10:00:00Z", "2026-09-20T10:25:00Z", "cancelled")],
            ),
        ]
    )
    events = _events_doc([])
    cohort = _cohort(
        [
            _pr(651, HEAD, merged=False, merged_at=None, verifications=[_ref("101", "1", "9001")]),
            _pr(652, HEAD_2, merged=False, merged_at=None, verifications=[_ref("103", "1", "9300", HEAD_2)], qualification=True),
        ]
    )
    report = delivery.import_cohort(cohort, runs, events, [verification, cancelled])

    assert report["sealed"] is True
    cost = report["cost_per_merged_pr"]
    assert cost["runner_minutes"] is None
    assert cost["undefined_because"] == "zero merged PRs"
    assert cost["runner_minutes"] != 0.0

    qualification = report["one_time_qualification"]
    assert round(qualification["runner_minutes"], 6) == 25.0
    assert round(qualification["unsuccessful_runner_minutes"], 6) == 25.0
    assert round(report["totals"]["rollout_runner_minutes"], 6) == 10.0
    assert round(report["totals"]["observed_runner_minutes"], 6) == 35.0


def test_cli_is_read_only_and_writes_only_to_out(delivery, tmp_path) -> None:
    cohort, runs, events, verifications = _scenario1_fixtures()
    inputs = {}
    for name, document in (
        ("cohort", cohort),
        ("runs", runs),
        ("events", events),
        ("verifications", verifications),
    ):
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps(document), encoding="utf-8")
        inputs[name] = path
    before = {path: path.read_bytes() for path in inputs.values()}
    verification_paths = []
    for index, packet in enumerate(verifications):
        path = tmp_path / f"packet-{index}.json"
        path.write_text(json.dumps(packet), encoding="utf-8")
        verification_paths.append(path)
    out = tmp_path / "report.json"

    result = subprocess.run(
        [
            sys.executable,
            str(DELIVERY),
            "--cohort",
            str(inputs["cohort"]),
            "--runs",
            str(inputs["runs"]),
            "--events",
            str(inputs["events"]),
            "--verifications",
            *[str(path) for path in verification_paths],
            "--out",
            str(out),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert result.returncode == 0, result.stderr
    assert out.is_file()
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["schema"] == REPORT_SCHEMA
    assert report["sealed"] is True
    assert {path: path.read_bytes() for path in inputs.values()} == before
