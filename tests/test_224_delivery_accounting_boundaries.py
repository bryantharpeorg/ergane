"""224-US1: real delivery endpoints and complete recurring cohort cost.

US1 exercises the shipped importer (``import_cohort``) and the actual CLI
(``main``) on frozen literal timelines and job exports, comparing every
result with arithmetic derived independently of ``_pr_intervals`` and
``_cost_of``.  Missing, mismatched, contradictory, duplicated and
incomplete evidence must hold comparisons with named gaps instead of
inventing return times, shortening proxies or omitting push work.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
DELIVERY = REPO_ROOT / "scripts" / "ci_evidence" / "delivery.py"

COHORT_SCHEMA = "ergane.ci-evidence.cohort/1"
RUNS_SCHEMA = "ergane.ci-evidence.runs/1"
EVENTS_SCHEMA = "ergane.ci-evidence.events/1"
SERIAL_SCHEMA = "ergane.ci-evidence.serial/1"
REPORT_SCHEMA = "ergane.ci-evidence.delivery/1"
REPO = "example/ergane"
MERGE_GROUP = "f" * 40
HEAD = "a" * 40
HEAD_2 = "b" * 40
HEAD_3 = "c" * 40
PUSHED = "9" * 40
LANDED = "1" * 40

RETURN_AT = "2026-09-20T09:55:00Z"
VERIFY_START = "2026-09-20T10:00:00Z"
VERIFY_FINISH = "2026-09-20T10:30:00Z"
MERGED_AT = "2026-09-20T12:00:00Z"
CREATED_AT = "2026-09-20T09:00:00Z"
RECOGNIZED_AT = "2026-09-20T12:05:00Z"
PUSH_START = "2026-09-20T12:00:00Z"
PUSH_END = "2026-09-20T12:10:00Z"


def _load_module():
    spec = importlib.util.spec_from_file_location("delivery_224_us1", DELIVERY)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def delivery():
    return _load_module()


def _minutes(start: str, end: str) -> float:
    """Literal arithmetic, deliberately independent of the importer."""
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    delta = datetime.strptime(end, fmt) - datetime.strptime(start, fmt)
    return delta.total_seconds() / 60.0


def _verification(
    checkout_sha: str,
    run_id: str,
    attempt: str,
    job_id: str,
    started: str,
    finished: str,
    workflow: str = "test.yml",
) -> dict:
    return {
        "schema": SERIAL_SCHEMA,
        "identity": {
            "schema": "ergane.ci-evidence.identity/1",
            "repository": REPO,
            "checkout_sha": checkout_sha,
            "source_head": checkout_sha,
            "event_sha": "d" * 40,
            "workflow": workflow,
            "run_id": run_id,
            "attempt": attempt,
            "job_id": job_id,
            "runner": "hosted",
            "dependency_lock": {"path": "/uv.lock", "sha256": "e" * 64},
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
) -> dict:
    return {
        "job_id": job_id,
        "name": "test",
        "started_at": started,
        "completed_at": completed,
        "conclusion": conclusion,
        "runner": {"labels": ["ubuntu-24.04"], "image": "ubuntu-24.04"},
        "lock_digest": "sha256:" + "e" * 64,
    }


def _run(
    run_id: str,
    attempt: int,
    event: str,
    head_sha: str,
    jobs: list[dict],
) -> dict:
    return {
        "run_id": run_id,
        "workflow": "test.yml",
        "attempt": attempt,
        "event": event,
        "head_sha": head_sha,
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
    return {"schema": EVENTS_SCHEMA, "repository": REPO, "events": events}


def _ref(
    run_id: str,
    attempt: str,
    job_id: str,
    checkout_sha: str = HEAD,
) -> dict:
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
    merged_at: str | None = MERGED_AT,
    verifications: list[dict] | None = None,
    qualification: bool = False,
) -> dict:
    return {
        "pr": number,
        "head_sha": head_sha,
        "merge_sha": None,
        "merge_group_sha": MERGE_GROUP,
        "landed_sha": LANDED if merged else None,
        "merged": merged,
        "merged_at": merged_at,
        "verifications": verifications or [],
        "qualification": qualification,
    }


def _cohort(prs: list[dict], **extra) -> dict:
    document = {
        "schema": COHORT_SCHEMA,
        "cohort": "q22-batch-1",
        "repository": REPO,
        "prs": prs,
        "merge_groups": [],
        "pushes": [],
        "pagination": {"expected_runs": None, "cutoff": None},
    }
    document.update(extra)
    return document


def _return_event(source: str = HEAD, at: str = RETURN_AT) -> dict:
    return {
        "kind": "implementation_return",
        "pr": 650,
        "head_sha": source,
        "at": at,
    }


def _timeline(
    with_return: bool = True,
    return_source: str = HEAD,
    return_at: str = RETURN_AT,
):
    verification = _verification(
        HEAD, "101", "1", "9001", VERIFY_START, VERIFY_FINISH
    )
    runs = _runs_doc(
        [
            _run(
                "101",
                1,
                "pull_request",
                HEAD,
                [
                    _job(
                        "9001",
                        "2026-09-20T10:00:30Z",
                        "2026-09-20T10:09:30Z",
                    )
                ],
            )
        ]
    )
    events = [
        {"kind": "pr_created", "pr": 650, "head_sha": HEAD, "at": CREATED_AT},
        {"kind": "merged", "pr": 650, "merged_sha": LANDED, "at": MERGED_AT},
        {
            "kind": "factory_recognized",
            "pr": 650,
            "at": RECOGNIZED_AT,
        },
    ]
    if with_return:
        events.insert(
            1, _return_event(source=return_source, at=return_at)
        )
    cohort = _cohort(
        [_pr(650, HEAD, verifications=[_ref("101", "1", "9001")])]
    )
    return cohort, runs, _events_doc(events), [verification]


def _cost_fixture(
    pushes: list[dict],
    *,
    cutoff: str | None = "2026-09-20T13:00:00Z",
    merge_groups: list[dict] | None = None,
    prs_extra: list[dict] = (),
    runs_extra: list[dict] = (),
    verifications_extra: list[dict] = (),
    expected_runs: int | None = 2,
):
    verification = _verification(
        HEAD,
        "101",
        "1",
        "9001",
        "2026-09-20T10:00:30Z",
        "2026-09-20T10:09:30Z",
    )
    runs = _runs_doc(
        [
            _run(
                "101",
                1,
                "pull_request",
                HEAD,
                [_job("9001", "2026-09-20T10:00:30Z", "2026-09-20T10:09:30Z")],
            ),
            _run("300", 1, "push", PUSHED, [_job("9500", PUSH_START, PUSH_END)]),
            *runs_extra,
        ]
    )
    events = _events_doc(
        [
            {"kind": "pr_created", "pr": 650, "head_sha": HEAD, "at": CREATED_AT},
            {
                "kind": "merged",
                "pr": 650,
                "merged_sha": LANDED,
                "at": "2026-09-20T12:30:00Z",
            },
        ]
    )
    cohort = _cohort(
        [
            _pr(
                650,
                HEAD,
                merged_at="2026-09-20T12:30:00Z",
                verifications=[_ref("101", "1", "9001")],
            ),
            *prs_extra,
        ],
        pushes=pushes,
        merge_groups=merge_groups or [],
        pagination={"expected_runs": expected_runs, "cutoff": cutoff},
    )
    return cohort, runs, events, [verification, *verifications_extra]


def _write_fixtures(tmp_path, cohort, runs, events, verifications) -> dict:
    paths: dict[str, Path] = {}
    for name, document in (
        ("cohort", cohort),
        ("runs", runs),
        ("events", events),
    ):
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps(document), encoding="utf-8")
        paths[name] = path
    for index, packet in enumerate(verifications):
        path = tmp_path / f"packet-{index}.json"
        path.write_text(json.dumps(packet), encoding="utf-8")
        paths[f"verification-{index}"] = path
    return paths


def _cli_argv(paths: dict, out: Path) -> list[str]:
    return [
        "--cohort", str(paths["cohort"]),
        "--runs", str(paths["runs"]),
        "--events", str(paths["events"]),
        "--verifications",
        *[
            str(path)
            for name, path in sorted(paths.items())
            if name.startswith("verification-")
        ],
        "--out", str(out),
    ]


def test_real_return_and_proxy_endpoints_literal(delivery) -> None:
    cohort, runs, events, verifications = _timeline()
    report = delivery.import_cohort(cohort, runs, events, verifications)
    assert report["sealed"] is True
    intervals = report["prs"][0]["intervals"]
    real = intervals["implementation_return_to_merged_at"]
    proxy = intervals["verification_start_proxy"]
    assert real["minutes"] == 125.0 == _minutes(RETURN_AT, MERGED_AT)
    assert real["from"] == RETURN_AT
    assert real["to"] == MERGED_AT
    assert proxy["minutes"] == 120.0 == _minutes(VERIFY_START, MERGED_AT)
    assert proxy["from"] == VERIFY_START
    assert proxy["to"] == MERGED_AT
    assert intervals["pr_to_merge"]["minutes"] == 180.0
    assert intervals["factory_recognition_delay"]["minutes"] == 5.0


def test_cli_reports_the_same_literal_timeline(delivery, tmp_path) -> None:
    cohort, runs, events, verifications = _timeline()
    paths = _write_fixtures(tmp_path, cohort, runs, events, verifications)
    before = {path: path.read_bytes() for path in paths.values()}
    out = tmp_path / "report.json"
    result = subprocess.run(
        [sys.executable, str(DELIVERY), *_cli_argv(paths, out)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == str(out)
    report = json.loads(out.read_text(encoding="utf-8"))
    intervals = report["prs"][0]["intervals"]
    assert intervals["implementation_return_to_merged_at"]["minutes"] == 125.0
    assert intervals["verification_start_proxy"]["minutes"] == 120.0
    assert {path: path.read_bytes() for path in paths.values()} == before


def test_missing_return_stays_unknown_and_proxy_ends_at_merge(delivery) -> None:
    cohort, runs, events, verifications = _timeline(with_return=False)
    report = delivery.import_cohort(cohort, runs, events, verifications)
    intervals = report["prs"][0]["intervals"]
    assert intervals["implementation_return_to_merged_at"] is None
    assert intervals["verification_start_proxy"]["minutes"] == 120.0
    assert intervals["verification_start_proxy"]["to"] == MERGED_AT
    assert report["sealed"] is True


def test_wrong_source_return_cannot_supply(delivery) -> None:
    cohort, runs, events, verifications = _timeline(return_source=HEAD_2)
    report = delivery.import_cohort(cohort, runs, events, verifications)
    intervals = report["prs"][0]["intervals"]
    assert intervals["implementation_return_to_merged_at"] is None
    assert report["sealed"] is True


def test_contradictory_return_endpoints_refuse(delivery, tmp_path) -> None:
    cohort, runs, events, verifications = _timeline()
    contradictory = _events_doc(
        [
            {
                "kind": "pr_created",
                "pr": 650,
                "head_sha": HEAD,
                "at": CREATED_AT,
            },
            _return_event(at=RETURN_AT),
            _return_event(at="2026-09-20T10:15:00Z"),
            {"kind": "merged", "pr": 650, "merged_sha": LANDED, "at": MERGED_AT},
        ]
    )
    with pytest.raises(delivery.ContradictoryDuplicate):
        delivery.import_cohort(cohort, runs, contradictory, verifications)

    malformed = _events_doc(
        [{"kind": "implementation_return", "pr": 650, "head_sha": HEAD}]
    )
    with pytest.raises(delivery.Refusal):
        delivery.import_cohort(cohort, runs, malformed, verifications)

    after_merge = _events_doc([_return_event(at="2026-09-20T12:30:00Z")])
    with pytest.raises(delivery.Refusal):
        delivery.import_cohort(cohort, runs, after_merge, verifications)

    paths = _write_fixtures(
        tmp_path, cohort, runs, contradictory, verifications
    )
    assert delivery.main(_cli_argv(paths, tmp_path / "report.json")) == 2


def test_duplicate_return_is_not_a_second_observation(delivery) -> None:
    cohort, runs, events, verifications = _timeline()
    duplicated = _events_doc([*events["events"], _return_event()])
    report = delivery.import_cohort(cohort, runs, duplicated, verifications)
    assert report["sealed"] is True
    intervals = report["prs"][0]["intervals"]
    assert intervals["implementation_return_to_merged_at"]["minutes"] == 125.0


def test_recurring_cost_includes_completed_push_once(delivery, tmp_path) -> None:
    pushes = [
        {"commit": PUSHED, "complete": True, "run_id": "300", "attempt": 1}
    ]
    cohort, runs, events, verifications = _cost_fixture(pushes)
    report = delivery.import_cohort(cohort, runs, events, verifications)
    assert report["sealed"] is True
    totals = report["totals"]
    assert totals["unit"] == "minutes"
    assert totals["rollout_runner_minutes"] == 19.0 == 9.0 + 10.0
    assert totals["observed_runner_minutes"] == 19.0
    cost = report["cost_per_merged_pr"]
    assert cost["runner_minutes"] == 19.0
    assert cost["merged_prs"] == 1

    paths = _write_fixtures(tmp_path, cohort, runs, events, verifications)
    before = {path: path.read_bytes() for path in paths.values()}
    out = tmp_path / "report.json"
    assert delivery.main(_cli_argv(paths, out)) == 0
    cli = json.loads(out.read_text(encoding="utf-8"))
    assert cli["totals"]["rollout_runner_minutes"] == 19.0
    assert cli["cost_per_merged_pr"]["runner_minutes"] == 19.0
    assert {path: path.read_bytes() for path in paths.values()} == before


def test_duplicate_push_reference_charges_once(delivery) -> None:
    pushes = [
        {"commit": PUSHED, "complete": True},
        {"commit": PUSHED, "complete": True},
    ]
    cohort, runs, events, verifications = _cost_fixture(pushes)
    report = delivery.import_cohort(cohort, runs, events, verifications)
    assert report["totals"]["rollout_runner_minutes"] == 19.0


def test_retries_shared_group_and_qualification_stay_separate(delivery) -> None:
    retry = _verification(
        HEAD, "101", "2", "9003", "2026-09-20T10:15:00Z",
        "2026-09-20T10:20:00Z",
    )
    qualification = _verification(
        HEAD_3, "400", "1", "9800", "2026-09-20T10:00:00Z",
        "2026-09-20T10:07:00Z",
    )
    cohort, runs, events, verifications = _cost_fixture(
        [{"commit": PUSHED, "complete": True}],
        cutoff="2026-09-20T14:00:00Z",
        expected_runs=5,
        merge_groups=[
            {
                "merge_group_sha": MERGE_GROUP,
                "cohort_prs": [651, 652],
                "verifications": [_ref("200", "1", "9500")],
            }
        ],
        prs_extra=[
            _pr(
                651,
                HEAD,
                merged_at="2026-09-20T13:00:00Z",
                verifications=[
                    _ref("101", "1", "9001"),
                    _ref("101", "2", "9003"),
                ],
            ),
            _pr(652, HEAD_2, merged_at="2026-09-20T13:10:00Z"),
            _pr(
                653,
                HEAD_3,
                merged_at="2026-09-20T13:10:00Z",
                verifications=[_ref("400", "1", "9800", checkout_sha=HEAD_3)],
                qualification=True,
            ),
        ],
        runs_extra=[
            _run(
                "101",
                2,
                "pull_request",
                HEAD,
                [
                    _job(
                        "9003",
                        "2026-09-20T10:15:00Z",
                        "2026-09-20T10:20:00Z",
                        "cancelled",
                    )
                ],
            ),
            _run(
                "200",
                1,
                "merge_group",
                MERGE_GROUP,
                [_job("9500", "2026-09-20T11:00:00Z", "2026-09-20T12:00:00Z")],
            ),
            _run(
                "400",
                1,
                "pull_request",
                HEAD_3,
                [_job("9800", "2026-09-20T10:00:00Z", "2026-09-20T10:07:00Z")],
            ),
        ],
        verifications_extra=[retry, qualification],
    )
    report = delivery.import_cohort(cohort, runs, events, verifications)
    assert report["sealed"] is True
    totals = report["totals"]
    assert totals["rollout_runner_minutes"] == 93.0
    assert totals["shared_runner_minutes"] == 60.0
    assert totals["observed_runner_minutes"] == 91.0
    assert totals["unsuccessful_runner_minutes"] == 5.0
    assert totals["one_time_qualification_runner_minutes"] == 7.0
    cost = report["cost_per_merged_pr"]
    assert cost["runner_minutes"] == 31.0
    assert cost["merged_prs"] == 3


def test_missing_evidence_names_gaps_and_holds_comparison(delivery) -> None:
    packet_ok = _verification(
        HEAD, "101", "1", "9001", VERIFY_START, VERIFY_FINISH
    )
    packet_missing = _verification(
        HEAD, "101", "3", "9001", VERIFY_START, VERIFY_FINISH
    )
    runs = _runs_doc(
        [
            _run(
                "101",
                1,
                "pull_request",
                HEAD,
                [_job("9002", "2026-09-20T10:00:00Z", "2026-09-20T10:10:00Z")],
            )
        ]
    )
    events = _events_doc(
        [
            {"kind": "pr_created", "pr": 650, "head_sha": HEAD, "at": CREATED_AT},
            {"kind": "merged", "pr": 650, "merged_sha": LANDED, "at": MERGED_AT},
        ]
    )
    cohort = _cohort(
        [
            _pr(
                650,
                HEAD,
                verifications=[
                    _ref("101", "1", "9001", checkout_sha="8" * 40),
                    _ref("101", "3", "9001"),
                ],
            )
        ],
        pushes=[{"commit": "2" * 40, "complete": True}],
        pagination={"expected_runs": 5, "cutoff": None},
    )
    report = delivery.import_cohort(
        cohort, runs, events, [packet_ok, packet_missing]
    )
    assert report["sealed"] is False
    gaps = report["gaps"]
    assert any(gap.startswith("wrong-revision:") for gap in gaps)
    assert any(gap.startswith("missing-job:") for gap in gaps)
    assert any(gap.startswith("missing-attempt:") for gap in gaps)
    assert any(gap.startswith("missing-push:") for gap in gaps)
    assert any(gap.startswith("missing-page:runs") for gap in gaps)
    assert report["cost_per_merged_pr"] is None
    assert report["comparison"] is None


def test_insufficient_cutoff_and_unfinished_push_hold(delivery) -> None:
    cohort, runs, events, verifications = _cost_fixture(
        [{"commit": PUSHED, "complete": True, "run_id": "300", "attempt": 1}],
        cutoff="2026-09-20T12:05:00Z",
    )
    report = delivery.import_cohort(cohort, runs, events, verifications)
    assert report["sealed"] is False
    assert any(
        gap.startswith("insufficient-cutoff:") for gap in report["gaps"]
    )
    assert report["comparison"] is None

    unfinished = delivery.import_cohort(
        _cohort(
            [_pr(650, HEAD, verifications=[_ref("101", "1", "9001")])],
            pushes=[{"commit": PUSHED, "complete": False}],
        ),
        runs,
        events,
        verifications,
    )
    assert any(
        gap.startswith("unfinished-push:") for gap in unfinished["gaps"]
    )


def test_zero_merge_and_zero_cost_ratios_stay_undefined(delivery) -> None:
    verification = _verification(
        HEAD, "101", "1", "9001", VERIFY_START, VERIFY_FINISH
    )
    runs = _runs_doc(
        [
            _run(
                "101",
                1,
                "pull_request",
                HEAD,
                [_job("9001", "2026-09-20T10:00:00Z", "2026-09-20T10:10:00Z")],
            )
        ]
    )
    report = delivery.import_cohort(
        _cohort(
            [
                _pr(
                    650,
                    HEAD,
                    merged=False,
                    merged_at=None,
                    verifications=[_ref("101", "1", "9001")],
                )
            ]
        ),
        runs,
        _events_doc([]),
        [verification],
    )
    assert report["sealed"] is True
    cost = report["cost_per_merged_pr"]
    assert cost["runner_minutes"] is None
    assert cost["undefined_because"] == "zero merged PRs"
    assert cost["runner_minutes"] != 0.0

    empty = delivery.import_cohort(
        _cohort([_pr(651, HEAD)]),
        _runs_doc([]),
        _events_doc(
            [
                {
                    "kind": "merged",
                    "pr": 651,
                    "merged_sha": LANDED,
                    "at": MERGED_AT,
                }
            ]
        ),
        [],
    )
    cost = empty["cost_per_merged_pr"]
    assert cost["runner_minutes"] is None
    assert cost["undefined_because"] == "zero baseline cost"
    assert empty["comparison"]["state"] == "available"
