"""US1: actual-accounting pilot decisions at frozen rollout boundaries."""

from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DELIVERY = REPO_ROOT / "scripts" / "ci_evidence" / "delivery.py"
EVALUATOR = REPO_ROOT / "scripts" / "ci_evidence" / "evaluate_pilot.py"

REPO = "example/ergane"
SCHEMA = "ergane.ci-evidence.pilot_matches/1"
MERGE_GROUP = "f" * 40
PUSHED = "9" * 40
LOCK = "e" * 64


def _load(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.spec_from_file_location and importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _iso(minute: float, second: int = 0) -> str:
    instant = datetime(2026, 10, 1, tzinfo=timezone.utc) + timedelta(
        seconds=int(round(minute * 60 + second))
    )
    return instant.strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha(prefix: str, number: int) -> str:
    value = f"{prefix}-{number:04d}-"
    return (value + "0" * 40)[:40]


def _job(job_id: str, start: float, end: float, status: str = "success") -> dict:
    return {
        "job_id": job_id,
        "name": "test",
        "started_at": _iso(start),
        "completed_at": _iso(end),
        "conclusion": status,
        "runner": {"labels": ["ubuntu-24.04"], "image": "ubuntu-24.04"},
        "lock_digest": "sha256:" + LOCK,
    }


def _run(run_id: str, attempt: int, event: str, head: str, jobs: list[dict]) -> dict:
    return {
        "run_id": run_id,
        "workflow": "test.yml",
        "attempt": attempt,
        "event": event,
        "head_sha": head,
        "started_at": min(job["started_at"] for job in jobs),
        "completed_at": max(job["completed_at"] for job in jobs),
        "jobs": jobs,
    }


def _verification(head: str, run_id: str, job_id: str, start: int, end: int) -> dict:
    return {
        "schema": "ergane.ci-evidence.serial/1",
        "identity": {
            "schema": "ergane.ci-evidence.identity/1",
            "repository": REPO,
            "checkout_sha": head,
            "source_head": head,
            "event_sha": "d" * 40,
            "workflow": "test.yml",
            "run_id": run_id,
            "attempt": "1",
            "job_id": job_id,
            "runner": "hosted",
            "dependency_lock": {"path": "/uv.lock", "sha256": LOCK},
            "tool_versions": {},
            "run_inputs": {},
        },
        "process": {"status": "completed", "exit_code": 0, "utc_started": _iso(start), "utc_finished": _iso(end), "duration_ms": 1},
        "terminal": {"state": "complete", "reasons": []},
    }


def _ref(run_id: str, job_id: str, head: str) -> dict:
    return {"workflow": "test.yml", "run_id": run_id, "attempt": "1", "job_id": job_id, "checkout_sha": head}


def _inputs(prefix: str, *, complete_seconds: int = 3600, cost_minutes: float = 10.0, count: int = 5):
    prs = []
    runs = []
    events = []
    verifications = []
    for index in range(count):
        pr = 600 + index if prefix == "c" else 100 + index
        run_id = (20 if prefix == "c" else 10) * 10 + index + 1
        head = _sha(prefix, index)
        job_id = run_id * 10 + 1
        merge_minute = 200 + index
        created_minute = merge_minute
        return_minute = merge_minute if complete_seconds is None else merge_minute - complete_seconds / 60
        events.extend(
            [
                {"kind": "pr_created", "pr": pr, "head_sha": head, "at": _iso(created_minute)},
                *(
                    [{"kind": "implementation_return", "pr": pr, "head_sha": head, "at": _iso(return_minute)}]
                    if complete_seconds is not None else []
                ),
                {"kind": "merged", "pr": pr, "merged_sha": _sha("l", index), "at": _iso(merge_minute)},
            ]
        )
        if complete_seconds is not None:
            start_minute = merge_minute - complete_seconds / 60
            end_minute = merge_minute
            verifications.append(_verification(head, str(run_id), str(job_id), start_minute, end_minute))
        prs.append(
            {
                "pr": pr,
                "head_sha": head,
                "merge_sha": None,
                "merge_group_sha": MERGE_GROUP,
                "landed_sha": _sha("l", index),
                "merged": True,
                "merged_at": _iso(merge_minute),
                "verifications": [_ref(str(run_id), str(job_id), head)] if complete_seconds is not None else [],
                "qualification": False,
            }
        )
        runs.append(
            _run(
                str(run_id), 1, "pull_request", head,
                [
                    _job(
                        str(job_id), merge_minute - 5,
                        merge_minute - 5 + cost_minutes,
                    )
                ],
            )
        )
    cohort = {
        "schema": "ergane.ci-evidence.cohort/1",
        "cohort": f"cohort-{prefix}",
        "repository": REPO,
        "prs": prs,
        "merge_groups": [],
        "pushes": [],
        "pagination": {"expected_runs": None, "cutoff": None},
    }
    runs_doc = {"schema": "ergane.ci-evidence.runs/1", "repository": REPO, "exported_at": "2026-10-02T00:00:00Z", "runs": runs}
    events_doc = {"schema": "ergane.ci-evidence.events/1", "repository": REPO, "events": events}
    return cohort, runs_doc, events_doc, verifications


def _threshold_inputs(candidate_pr_seconds: int = 900, candidate_complete_seconds: int = 2520, candidate_cost_minutes: float = 12.0, count: int = 5):
    baseline = _inputs("b", complete_seconds=3600, cost_minutes=10.0, count=count)
    candidate = _inputs("c", complete_seconds=candidate_complete_seconds, cost_minutes=candidate_cost_minutes, count=count)
    candidate_events = candidate[2]["events"]
    for index in range(count):
        pr = 600 + index
        merge_time = _iso(200 + index)
        created_time = _iso(200 + index)
        for event in candidate_events:
            if event["pr"] != pr:
                continue
            if event["kind"] == "pr_created":
                event["at"] = merge_time
            if event["kind"] == "merged":
                event["at"] = merge_time
        created_time = _iso(200 + index - candidate_pr_seconds / 60)
        next(event for event in candidate_events if event["pr"] == pr and event["kind"] == "pr_created")["at"] = created_time
    return baseline, candidate


def _matches(count: int = 5, boundary: str | None = "implementation_return_to_merged_at") -> dict:
    return {
        "schema": SCHEMA,
        "cohort": "frozen-221-pilot",
        "workload": "release-ci",
        "pairs": [
            {
                "label": str(index),
                "baseline_pr": 100 + index,
                "candidate_pr": 600 + index,
                "boundary": boundary or "implementation_return_to_merged_at",
            }
            for index in range(count)
        ],
        "expected_revisions": {
            "baseline": {str(100 + index): _sha("b", index) for index in range(count)},
            "candidate": {str(600 + index): _sha("c", index) for index in range(count)},
        },
        "unsuccessful": {"baseline": [], "candidate": []},
        "one_time_qualification": {"baseline": [], "candidate": []},
        "matching_rules": {"one_to_one": True, "successful_landings_only": True},
    }


def _write(path: Path, document: dict) -> Path:
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def _evaluate(tmp_path: Path, delivery, inputs, matches: dict, evidence_kind: str, out_name: str = "decision.json"):
    baseline = delivery.import_cohort(*inputs[0])
    candidate = delivery.import_cohort(*inputs[1])
    return _evaluate_reports(tmp_path, delivery, (baseline, candidate), matches, evidence_kind, out_name)


def _evaluate_reports(tmp_path: Path, delivery, reports: tuple, matches: dict, evidence_kind: str, out_name: str = "decision.json"):
    tmp_path.mkdir(parents=True, exist_ok=True)
    baseline, candidate = reports
    baseline_path = _write(tmp_path / "baseline.json", baseline)
    candidate_path = _write(tmp_path / "candidate.json", candidate)
    matches_path = _write(tmp_path / "matches.json", matches)
    out = tmp_path / out_name
    module = _load("evaluate_pilot", str(EVALUATOR))
    exit_code = module.main(
        [
            "--baseline", str(baseline_path), "--candidate", str(candidate_path),
            "--matches", str(matches_path), "--evidence-kind", evidence_kind, "--out", str(out),
        ]
    )
    value = json.loads(out.read_text(encoding="utf-8")) if out.exists() else None
    return exit_code, value, (baseline, candidate)


def test_threshold_boundaries_equality_and_exceeded(tmp_path) -> None:
    delivery = _load("delivery_221", str(DELIVERY))
    inputs = _threshold_inputs()
    code, decision, _ = _evaluate(tmp_path, delivery, inputs, _matches(), "actual")
    assert code == 0
    assert decision["decision"] == "PASS" and decision["coverage"]["valid_pairs"] == 5
    assert decision["metrics"]["pr_open_to_merged_at"]["median_seconds"] == 900.0
    assert decision["metrics"]["complete_delivery"]["ratio"] == 0.70
    assert decision["metrics"]["runner_minutes_per_merged_pr"]["ratio"] == 1.20
    assert all(reason["state"] == "PASS" for reason in decision["thresholds"])

    for argument, key, bad_value, bad_state in (
        ({"candidate_pr_seconds": 901}, "pr_open_to_merged_at", 901.0, "FAIL"),
        ({"candidate_complete_seconds": 2592}, "complete_delivery", 0.72, "FAIL"),
        ({"candidate_cost_minutes": 12.1}, "runner_minutes_per_merged_pr", 1.21, "FAIL"),
    ):
        tmp_path_arg = tmp_path / key
        tmp_path_arg.mkdir()
        inputs = _threshold_inputs(**argument)
        code, decision, _ = _evaluate(tmp_path_arg, delivery, inputs, _matches(), "actual")
        assert code == 0 and decision["decision"] == "HOLD"
        target = next(reason for reason in decision["thresholds"] if reason["metric"] == key)
        assert target["state"] == "FAIL" and target["observed"] == bad_value
        assert all(other["state"] == "PASS" for other in decision["thresholds"] if other["metric"] != key)

    for candidate_pr_seconds in (899, 901):
        second_path = tmp_path / f"pr-{candidate_pr_seconds}"
        second_path.mkdir()
        _, decision, _ = _evaluate(
            second_path,
            delivery,
            _threshold_inputs(candidate_pr_seconds=candidate_pr_seconds),
            _matches(),
            "actual",
        )
        target = next(
            threshold for threshold in decision["thresholds"]
            if threshold["metric"] == "pr_open_to_merged_at"
        )
        assert target["state"] == ("PASS" if candidate_pr_seconds <= 900 else "FAIL")

    for argument, blocked_metric in (
        ({"candidate_pr_seconds": 901}, "pr_open_to_merged_at"),
        ({"candidate_complete_seconds": 2592}, "complete_delivery"),
    ):
        inverse_path = tmp_path / f"inverse-{blocked_metric}"
        inverse_path.mkdir()
        _, decision, _ = _evaluate(
            inverse_path, delivery, _threshold_inputs(**argument), _matches(), "actual"
        )
        assert decision["decision"] == "HOLD"
        assert next(
            threshold for threshold in decision["thresholds"]
            if threshold["metric"] == blocked_metric
        )["state"] == "FAIL"


def test_missing_actual_delivery_holds_without_invented_ratio(tmp_path) -> None:
    delivery = _load("delivery_221", str(DELIVERY))
    baseline = _inputs("b", complete_seconds=3600)
    candidate = _inputs("c", complete_seconds=None)
    code, decision, _ = _evaluate(tmp_path, delivery, (baseline, candidate), _matches(), "actual")
    assert code == 0 and decision["decision"] == "HOLD"
    assert decision["coverage"]["valid_pairs"] == 0
    assert decision["metrics"]["complete_delivery"]["ratio"] is None
    assert "coverage:missing-interval:candidate:pr=600:boundary=implementation_return_to_merged_at" in decision["coverage"]["reasons"]


def test_all_work_once_retains_failure_and_separates_qualification(tmp_path) -> None:
    delivery = _load("delivery_221", str(DELIVERY))
    base_inputs = _inputs("b", complete_seconds=3600, cost_minutes=10.0)
    inputs = _inputs("c", complete_seconds=2520, cost_minutes=10.0)
    cohort, runs, events, verifications = inputs
    retry = 301
    rebuild = 302
    failed = 201
    qualifications = 202
    cohort["merge_groups"].append(
        {
            "cohort_prs": [600, 601, 602, 603, 604],
            "verifications": [_ref("900", "9001", _sha("s", 0))],
        }
    )
    runs["runs"].append(_run("900", 1, "push", _sha("s", 0), [_job("9001", 0, 30)]))
    runs["runs"].append(_run("901", 1, "push", PUSHED, [_job("9011", 0, 2, "failure")]))
    runs["runs"].append(_run("902", 1, "push", PUSHED, [_job("9021", 0, 8)]))
    runs["runs"].append(_run("301", 1, "pull_request", _sha("c", 0), [_job("3011", 0, 4, "failure")]))
    runs["runs"].append(_run("302", 1, "pull_request", _sha("c", 1), [_job("3021", 0, 5, "failure")]))
    runs["runs"].append(_run("303", 1, "pull_request", _sha("x", 0), [_job("3031", 0, 5, "failure")]))
    runs["runs"].append(_run("304", 1, "pull_request", _sha("q", 0), [_job("3041", 0, 8, "failure")]))
    verifications.extend(
        [
            _verification(_sha("c", 0), "301", "3011", 0, 3),
            _verification(_sha("c", 1), "302", "3021", 0, 4),
            _verification(_sha("x", 0), "303", "3031", 0, 5),
            _verification(_sha("q", 0), "304", "3041", 0, 8),
        ]
    )
    cohort["prs"][0]["verifications"].append(_ref("301", "3011", _sha("c", 0)))
    cohort["prs"][1]["verifications"].append(_ref("302", "3021", _sha("c", 1)))
    cohort["pushes"].extend(
        [
            {"commit": PUSHED, "complete": True, "workflow": "test.yml", "run_id": "901", "attempt": 1},
            {"commit": PUSHED, "complete": True, "workflow": "test.yml", "run_id": "902", "attempt": 1},
        ]
    )
    cohort["prs"].extend(
        [
            {"pr": failed, "head_sha": _sha("x", 0), "merge_sha": None, "merge_group_sha": MERGE_GROUP, "landed_sha": None, "merged": False, "merged_at": None, "verifications": [_ref("303", "3031", _sha("x", 0))], "qualification": False},
            {"pr": qualifications, "head_sha": _sha("q", 0), "merge_sha": None, "merge_group_sha": MERGE_GROUP, "landed_sha": None, "merged": False, "merged_at": None, "verifications": [_ref("304", "3041", _sha("q", 0))], "qualification": True},
        ]
    )
    events["events"].extend(
        [
            {"kind": "pr_created", "pr": failed, "head_sha": _sha("x", 0), "at": _iso(100)},
            {"kind": "pr_created", "pr": qualifications, "head_sha": _sha("q", 0), "at": _iso(100)},
        ]
    )
    candidate_inputs = (cohort, runs, events, verifications)
    report_delivery = delivery.import_cohort(*candidate_inputs)
    jobs, _ = delivery._collect_jobs(runs)
    packets, _ = delivery._collect_verifications(verifications)
    failed_row = next(row for row in cohort["prs"] if row["pr"] == failed)
    del jobs, packets, failed_row
    assert report_delivery["totals"]["rollout_runner_minutes"] == 104.0
    assert report_delivery["totals"]["unsuccessful_runner_minutes"] == 24.0
    assert sum(row["unsuccessful_runner_minutes"] for row in report_delivery["prs"]) == 14.0
    assert report_delivery["totals"]["one_time_qualification_runner_minutes"] == 8.0
    baseline_run = delivery.import_cohort(base_inputs[0], base_inputs[1], base_inputs[2], base_inputs[3])
    assert baseline_run["totals"]["rollout_runner_minutes"] == 50.0

    matches = _matches()
    matches["unsuccessful"] = {"baseline": [], "candidate": [failed]}
    matches["one_time_qualification"]["candidate"] = [qualifications]
    tmp_cost = tmp_path / "cost"
    tmp_cost.mkdir()
    code, decision, reports = (None, None, None)
    baseline_report = baseline_run
    candidate_report = report_delivery
    baseline_path = _write(tmp_cost / "baseline.json", baseline_report)
    candidate_path = _write(tmp_cost / "candidate.json", candidate_report)
    matches_path = _write(tmp_cost / "matches.json", matches)
    module = _load("evaluate_pilot_cost", str(EVALUATOR))
    out = tmp_cost / "decision.json"
    code = module.main(["--baseline", str(baseline_path), "--candidate", str(candidate_path), "--matches", str(matches_path), "--evidence-kind", "actual", "--out", str(out)])
    decision = json.loads(out.read_text(encoding="utf-8"))
    assert code == 0
    assert decision["cost_detail"]["candidate"]["rollout_runner_minutes"] == 104.0
    assert decision["cost_detail"]["candidate"]["one_time_qualification_runner_minutes"] == 8.0
    assert decision["metrics"]["runner_minutes_per_merged_pr"]["ratio"] == 2.08
    assert decision["decision"] == "HOLD"
    target = next(item for item in decision["thresholds"] if item["metric"] == "runner_minutes_per_merged_pr")
    assert target == {"state": "FAIL", "metric": "runner_minutes_per_merged_pr", "observed": 2.08, "limit": 1.20, "comparison": "ratio <= 1.20"}

    # This is a deliberately slow candidate; cost accounting itself remains usable.
    incomplete = copy.deepcopy(cohort)
    incomplete["pushes"] = [
        {"commit": PUSHED, "complete": False, "workflow": "test.yml", "run_id": "901", "attempt": 1},
        {"commit": PUSHED, "complete": False, "workflow": "test.yml", "run_id": "902", "attempt": 1},
    ]
    sealed = delivery.import_cohort(incomplete, runs, events, verifications)
    assert sealed["sealed"] is False and any(gap.startswith("unfinished-push:") for gap in sealed["gaps"])
    code, decision, _ = (None, None, None)
    base_path = _write(tmp_cost / "sealed-baseline.json", baseline_report)
    cand_path = _write(tmp_cost / "incomplete-candidate.json", sealed)
    out = tmp_cost / "incomplete.json"
    code = module.main(["--baseline", str(base_path), "--candidate", str(cand_path), "--matches", str(matches_path), "--evidence-kind", "actual", "--out", str(out)])
    decision = json.loads(out.read_text(encoding="utf-8"))
    assert code == 0 and decision["decision"] == "HOLD"
    assert "coverage:unsealed-report:candidate:unfinished-push:" + PUSHED in decision["coverage"]["reasons"]
    assert decision["metrics"]["runner_minutes_per_merged_pr"]["ratio"] is None


def test_invalid_match_coverage_names_side_pr_and_holds(tmp_path) -> None:
    delivery = _load("delivery_221", str(DELIVERY))
    inputs = _threshold_inputs(count=6)
    matches = _matches()
    matches["pairs"] = matches["pairs"][:4]
    code, decision, _ = _evaluate(tmp_path, delivery, inputs, matches, "actual")
    assert decision["decision"] == "HOLD"
    assert "coverage:insufficient-valid-pairs:observed=4:required=5" in decision["coverage"]["reasons"]

    missing_b = _matches()
    del missing_b["expected_revisions"]["baseline"]["100"]
    code, decision, _ = _evaluate(tmp_path / "missing_b" if False else tmp_path, delivery, inputs, missing_b, "actual")
    assert "coverage:missing-expected-revision:baseline:pr=100" in decision["coverage"]["reasons"]
    assert decision["metrics"]["complete_delivery"]["ratio"] is None
    assert decision["metrics"]["runner_minutes_per_merged_pr"]["ratio"] is None

    missing_c = _matches(); del missing_c["expected_revisions"]["candidate"]["600"]
    code, decision, _ = _evaluate(tmp_path, delivery, inputs, missing_c, "actual")
    assert "coverage:missing-expected-revision:candidate:pr=600" in decision["coverage"]["reasons"]
    assert decision["metrics"]["complete_delivery"]["ratio"] is None
    assert decision["metrics"]["runner_minutes_per_merged_pr"]["ratio"] is None

    stale_b = _matches(); stale_b["expected_revisions"]["baseline"]["101"] = _sha("stale", 1)
    code, decision, _ = _evaluate(tmp_path, delivery, inputs, stale_b, "actual")
    assert decision["metrics"]["complete_delivery"]["ratio"] is None
    assert "coverage:stale-expected-revision:baseline:pr=101:expected=" + _sha("stale", 1) + ":actual=" + _sha("b", 1) in decision["coverage"]["reasons"]
    assert decision["metrics"]["complete_delivery"]["ratio"] is None
    assert decision["metrics"]["runner_minutes_per_merged_pr"]["ratio"] is None

    stale_c = _matches(); stale_c["expected_revisions"]["candidate"]["601"] = _sha("c999", 1)
    code, decision, _ = _evaluate(tmp_path, delivery, inputs, stale_c, "actual")
    assert "coverage:stale-expected-revision:candidate:pr=601:expected=" + _sha("c999", 1) + ":actual=" + _sha("c", 1) in decision["coverage"]["reasons"]
    assert decision["metrics"]["complete_delivery"]["ratio"] is None
    assert decision["metrics"]["runner_minutes_per_merged_pr"]["ratio"] is None

    mixed = _matches()
    mixed["pairs"][1]["boundary"] = "verification_start_proxy"
    code, decision, _ = _evaluate(tmp_path, delivery, inputs, mixed, "actual")
    assert "coverage:mixed-timing-boundaries" in decision["coverage"]["reasons"]
    assert decision["metrics"]["complete_delivery"]["ratio"] is None

    zero = _threshold_inputs()
    reports = (
        delivery.import_cohort(*zero[0]),
        delivery.import_cohort(*zero[1]),
    )
    zero_baseline = reports[0]
    zero_candidate = reports[1]
    for side in (zero_baseline, zero_candidate):
        for pr in side["prs"]:
            pr["merged"] = False
            pr["merged_at"] = None
            pr["intervals"] = {key: None for key in pr["intervals"]}
    code, decision, _ = _evaluate_reports(tmp_path, delivery, (zero_baseline, zero_candidate), _matches(), "actual")
    assert decision["coverage"]["valid_pairs"] == 0 and decision["decision"] == "HOLD"
    assert decision["metrics"]["pr_open_to_merged_at"]["median_seconds"] is None

    omitted = _matches()
    omitted["unsuccessful"]["baseline"] = [1]
    baseline, candidate = (
        delivery.import_cohort(*inputs[0]),
        delivery.import_cohort(*inputs[1]),
    )
    code, decision, _ = _evaluate_reports(tmp_path, delivery, (baseline, candidate), omitted, "actual")
    assert "coverage:omitted-unsuccessful:baseline:pr=1" in decision["coverage"]["reasons"]

    reused = _matches()
    reused["pairs"][1]["candidate_pr"] = 600
    code, decision, _ = _evaluate(tmp_path, delivery, inputs, reused, "actual")
    assert "coverage:reused-observation:candidate:pr=600" in decision["coverage"]["reasons"]
    assert decision["coverage"]["valid_pairs"] == 4


def test_shadow_and_estimate_evidence_cannot_complete_decision(tmp_path) -> None:
    delivery = _load("delivery_221", str(DELIVERY))
    inputs = _threshold_inputs()
    for kind in ("shadow", "estimate"):
        code, decision, _ = _evaluate(tmp_path / kind, delivery, inputs, _matches(), kind)
        assert decision["decision"] == "HOLD" and decision["mode"] == "plausibility_only"
        assert decision["coverage"]["evidence_kind"] == kind
        assert f"coverage:evidence-kind:{kind}" in decision["coverage"]["reasons"]
        assert all(threshold["state"] == "PLAUSIBLE" for threshold in decision["thresholds"])


def test_missing_or_stale_frozen_pair_cannot_yield_passing_ratios(tmp_path) -> None:
    delivery = _load("delivery_221", str(DELIVERY))
    missing_pair_inputs = _threshold_inputs(count=5)
    six_pair_inputs = _threshold_inputs(count=6)
    for label, matches in (
        ("missing-pair", _matches(6)),
        ("missing-expected-revision", _matches(6)),
        ("stale-pair", _matches(6)),
    ):
        pair_path = tmp_path / label
        pair_path.mkdir()
        if label == "missing-expected-revision":
            del matches["expected_revisions"]["baseline"]["105"]
        elif label == "stale-pair":
            matches["expected_revisions"]["candidate"]["605"] = (
                _sha("c", 5)[:4] + "9" + _sha("c", 5)[5:]
            )
        evaluation_inputs = missing_pair_inputs if label == "missing-pair" else six_pair_inputs
        code, decision, _ = _evaluate(pair_path, delivery, evaluation_inputs, matches, "actual")
        assert code == 0 and decision["decision"] == "HOLD"
        assert decision["coverage"]["valid_pairs"] == 5
        assert all(
            metric is None
            for metric in (
                decision["metrics"]["pr_open_to_merged_at"]["median_seconds"],
                decision["metrics"]["complete_delivery"]["ratio"],
                decision["metrics"]["runner_minutes_per_merged_pr"]["ratio"],
            )
        )
        if label == "missing-pair":
            assert "coverage:unavailable-observation:baseline:pr=105" in decision["coverage"]["reasons"]
            assert "coverage:unavailable-observation:candidate:pr=605" in decision["coverage"]["reasons"]
            assert "coverage:missing-interval:candidate:pr=605:boundary=pr_to_merge" in decision["coverage"]["reasons"]
        elif label == "missing-expected-revision":
            assert "coverage:missing-expected-revision:baseline:pr=105" in decision["coverage"]["reasons"]
        else:
            stale_expected = _sha("c", 5)[:4] + "9" + _sha("c", 5)[5:]
            assert "coverage:stale-expected-revision:candidate:pr=605:expected=" + stale_expected + ":actual=" + _sha("c", 5) in decision["coverage"]["reasons"]


def test_shipped_stdout_and_out_modes_match(tmp_path) -> None:
    delivery = _load("delivery_221", str(DELIVERY))
    inputs = _threshold_inputs()
    baseline_path = _write(tmp_path / "baseline.json", delivery.import_cohort(*inputs[0]))
    candidate_path = _write(tmp_path / "candidate.json", delivery.import_cohort(*inputs[1]))
    matches_path = _write(tmp_path / "matches.json", _matches())
    out_path = tmp_path / "out.json"
    argument_prefix = [
        sys.executable, str(EVALUATOR), "--baseline", str(baseline_path),
        "--candidate", str(candidate_path), "--matches", str(matches_path),
        "--evidence-kind", "actual",
    ]
    stdout_process = subprocess.run(
        argument_prefix, capture_output=True, text=True, check=False
    )
    out_process = subprocess.run(
        argument_prefix + ["--out", str(out_path)],
        capture_output=True, text=True, check=False,
    )
    assert stdout_process.returncode == out_process.returncode == 0
    assert stdout_process.stderr == out_process.stderr == ""
    stdout_report = json.loads(stdout_process.stdout)
    assert stdout_report["decision"] == "PASS"
    assert out_path.read_text(encoding="utf-8") == json.dumps(stdout_report, sort_keys=True, indent=2) + "\n"


def test_shipped_script_entrypoint_emits_output(tmp_path) -> None:
    delivery = _load("delivery_221", str(DELIVERY))
    inputs = _threshold_inputs()
    baseline_path = _write(tmp_path / "baseline.json", delivery.import_cohort(*inputs[0]))
    candidate_path = _write(tmp_path / "candidate.json", delivery.import_cohort(*inputs[1]))
    matches_path = _write(tmp_path / "matches.json", _matches())
    out_path = tmp_path / "decision.json"
    process = subprocess.run(
        [sys.executable, str(EVALUATOR), "--baseline", str(baseline_path),
         "--candidate", str(candidate_path), "--matches", str(matches_path),
         "--evidence-kind", "actual", "--out", str(out_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert process.returncode == 0
    assert process.stderr == ""
    assert out_path.is_file()
    assert json.loads(out_path.read_text(encoding="utf-8"))["decision"] == "PASS"
