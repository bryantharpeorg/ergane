"""Frozen pilot decisions for US1 of spec 221.

The fixtures consume the literal report shape emitted by the accepted
224 delivery-accounting importer: every interval is in minutes and has
authoritative ``from``/``to`` endpoints.
"""

from __future__ import annotations

import importlib.machinery
import importlib.util
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from types import ModuleType

import pytest


ACCOUNTING_SCHEMA = "ergane.ci-evidence.delivery/1"
INPUT_SCHEMA = "ergane.ci-evidence.pilot-decision-input/1"
OUTPUT_SCHEMA = "ergane.ci-evidence.pilot-decision/1"
BOUNDARY = "implementation_return_to_merged_at"
DELIVERY = (
    Path(__file__).parent.parent
    / "scripts"
    / "ci_evidence"
    / "delivery.py"
)
DELIVERY_TEST_224 = (
    Path(__file__).parent
    / "test_224_delivery_accounting_boundaries.py"
)


def _load_delivery():
    loader = importlib.machinery.SourceFileLoader(
        "delivery_221_us1", str(DELIVERY)
    )
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def _load_delivery_224():
    loader = importlib.machinery.SourceFileLoader(
        "delivery_224_us1_helpers", str(DELIVERY_TEST_224)
    )
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def _load_evaluate_module() -> ModuleType:
    path = (
        Path(__file__).parent.parent
        / "scripts"
        / "ci_evidence"
        / "evaluate_pilot.py"
    )
    loader = importlib.machinery.SourceFileLoader("evaluate_pilot_us1", str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def _load_evaluator() -> ModuleType:
    return _load_evaluate_module().evaluate_pilot


def _iso(offset_minutes: int) -> str:
    instant = datetime(2026, 10, 2, tzinfo=timezone.utc) + timedelta(
        minutes=offset_minutes
    )
    return instant.isoformat().replace("+00:00", "Z")


def _interval(start: str | None, end: str | None) -> dict | None:
    if start is None or end is None:
        return None
    started = datetime.fromisoformat(start.replace("Z", "+00:00"))
    ended = datetime.fromisoformat(end.replace("Z", "+00:00"))
    return {
        "from": start,
        "to": end,
        "minutes": (ended - started).total_seconds() / 60.0,
    }


def _row(
    pr: int,
    head_sha: str,
    *,
    merged: bool = True,
    pr_seconds: float = 900.0,
    delivery_minutes: float = 70.0,
) -> dict:
    merged_at = _iso(pr * 10) if merged else None
    created_at = (
        datetime.fromisoformat(merged_at.replace("Z", "+00:00"))
        - timedelta(seconds=pr_seconds)
    ).isoformat().replace("+00:00", "Z") if merged else None
    delivery_start = (
        datetime.fromisoformat(merged_at.replace("Z", "+00:00"))
        - timedelta(minutes=delivery_minutes)
    ).isoformat().replace("+00:00", "Z") if merged else None
    return {
        "pr": pr,
        "head_sha": head_sha,
        "merged": merged,
        "merged_at": merged_at,
        "runner_minutes": 10.0,
        "allocated_shared_minutes": 0.0,
        "jobs": [],
        "attempt_keys": [],
        "intervals": {
            BOUNDARY: _interval(delivery_start, merged_at),
            "verification_start_proxy": _interval(delivery_start, merged_at),
            "pr_to_merge": _interval(created_at, merged_at),
        },
    }


def _report(
    rows: list[dict],
    *,
    rollout_minutes: float | None = None,
    unsuccessful_minutes: float = 0.0,
    qualification_minutes: float = 0.0,
) -> dict:
    merged = [row for row in rows if row["merged"]]
    cost = {
        "runner_minutes": None,
        "undefined_because": "zero merged PRs",
        "merged_prs": len(merged),
    }
    if merged:
        cost = {
            "runner_minutes": rollout_minutes / len(merged),
            "merged_prs": len(merged),
        }
    return {
        "schema": ACCOUNTING_SCHEMA,
        "cohort": "frozen-cohort",
        "repository": "owner/repo",
        "sealed": True,
        "gaps": [],
        "totals": {
            "unit": "minutes",
            "observed_runner_minutes": rollout_minutes + qualification_minutes,
            "unsuccessful_runner_minutes": unsuccessful_minutes,
            "rollout_runner_minutes": rollout_minutes,
            "one_time_qualification_runner_minutes": qualification_minutes,
        },
        "prs": rows,
        "one_time_qualification": {
            "runner_minutes": qualification_minutes,
            "unsuccessful_runner_minutes": 0.0,
            "prs": [],
        },
        "cost_per_merged_pr": cost,
        "comparison": {"state": "available", "cost_per_merged_pr": cost},
        "pushes": [],
    }


def _pair(
    index: int,
    boundary: str = BOUNDARY,
    *,
    candidate_sha: str | None = None,
    baseline_sha: str | None = None,
    candidate_pr: int | None = None,
) -> dict:
    return {
        "baseline_pr": index,
        "candidate_pr": candidate_pr or 100 + index,
        "baseline_head_sha": baseline_sha or f"b{index:012x}",
        "candidate_head_sha": candidate_sha or f"c{index:012x}",
        "workload": "same-tree",
        "prerequisites": "same",
        "runner_class": "ubuntu-24.04",
        "timing_boundary": boundary,
    }


def _input(
    baseline_rows: list[dict] | None = None,
    candidate_rows: list[dict] | None = None,
    *,
    pairs: list[dict] | None = None,
    evidence_kind: str = "actual",
    baseline: dict | None = None,
    candidate: dict | None = None,
    outcomes_complete: bool = True,
) -> dict:
    baseline_rows = baseline_rows or [
        _row(index, f"b{index:012x}", delivery_minutes=100.0)
        for index in range(1, 6)
    ]
    candidate_rows = candidate_rows or [
        _row(100 + index, f"c{index:012x}", delivery_minutes=70.0)
        for index in range(1, 6)
    ]
    pairs = pairs or [_pair(index) for index in range(1, 6)]
    baseline = baseline or _report(baseline_rows, rollout_minutes=50.0)
    candidate = candidate or _report(candidate_rows, rollout_minutes=50.0)
    return {
        "schema": INPUT_SCHEMA,
        "evidence_kind": evidence_kind,
        "outcomes_complete": outcomes_complete,
        "matching": {"frozen": True, "rules": ["same workload", "same boundary"]},
        "matched_pairs": pairs,
        "baseline": baseline,
        "candidate": candidate,
    }


@pytest.mark.parametrize(
    ("pr_seconds", "decision"),
    [(899, "PASS"), (900, "PASS"), (901, "HOLD")],
)
def test_pr_open_boundary_is_measured_from_224_endpoints(
    pr_seconds, decision
) -> None:
    evaluate_pilot = _load_evaluator()
    rows = [
        _row(
            100 + index,
            f"c{index:012x}",
            pr_seconds=pr_seconds,
            delivery_minutes=70.0,
        )
        for index in range(1, 6)
    ]
    baseline_rows = [
        _row(index, f"b{index:012x}", delivery_minutes=100.0)
        for index in range(1, 6)
    ]
    result = evaluate_pilot(
        _input(
            baseline_rows=baseline_rows,
            candidate_rows=rows,
            baseline=_report(baseline_rows, rollout_minutes=50.0),
            candidate=_report(rows, rollout_minutes=50.0),
        )
    )

    assert result["schema"] == OUTPUT_SCHEMA
    assert result["pr_open_to_merged_at"]["threshold_seconds"] == 900
    assert (
        result["pr_open_to_merged_at"]["candidate_median_seconds"]
        == pr_seconds
    )
    assert result["decision"] == decision


def test_accounting_uses_all_work_once_and_keeps_qualification_separate() -> None:
    evaluate_pilot = _load_evaluator()
    failed_row = _row(101, "c000000000001", delivery_minutes=70.0)
    failed_row["jobs"] = [
        {
            "attempt_key": "r101/1/j1",
            "conclusion": "failure",
            "runner_minutes": 3.0,
        },
        {
            "attempt_key": "r101/2/j2",
            "conclusion": "success",
            "runner_minutes": 7.0,
        },
    ]
    failed_row["runner_minutes"] = 10.0
    candidate_rows = [
        failed_row,
        *[
            _row(100 + index, f"c{index:012x}", delivery_minutes=70.0)
            for index in range(2, 6)
        ],
    ]
    candidate = _report(
        candidate_rows,
        rollout_minutes=50.0,
        unsuccessful_minutes=3.0,
        qualification_minutes=20.0,
    )
    result = evaluate_pilot(_input(candidate=candidate))

    assert result["decision"] == "PASS", result
    assert result["cost_per_merged_pr"]["charged_runner_minutes"] == 50.0
    assert result["cost_per_merged_pr"]["unsuccessful_runner_minutes"] == 3.0
    assert (
        result["cost_per_merged_pr"]["one_time_qualification_runner_minutes"]
        == 20.0
    )


def test_incomplete_push_cost_prevents_a_completed_decision() -> None:
    evaluate_pilot = _load_evaluator()
    candidate = _report(
        [
            _row(100 + index, f"c{index:012x}", delivery_minutes=70.0)
            for index in range(1, 6)
        ],
        rollout_minutes=50.0,
    )
    candidate["sealed"] = False
    candidate["gaps"] = ["unfinished-push:" + "9" * 40]
    result = evaluate_pilot(_input(candidate=candidate))

    assert result["decision"] == "HOLD"
    assert result["threshold_decision"] == "HOLD"
    assert "candidate-accounting-unsealed" in result["hold_reasons"]
    assert "incomplete-push-cost-unavailable" in result["hold_reasons"]
    assert result["cost_per_merged_pr"]["ratio"] is None


def test_one_distinct_observation_cannot_be_reused_five_times() -> None:
    evaluate_pilot = _load_evaluator()
    candidate_rows = [_row(101, "c000000000001", delivery_minutes=70.0)]
    candidate = _report(candidate_rows, rollout_minutes=10.0)
    pairs = [
        _pair(index, candidate_pr=101)
        for index in range(1, 6)
    ]
    outcomes = _input(
        candidate=candidate,
        pairs=pairs,
        outcomes_complete=False,
    )
    outcomes_result = evaluate_pilot(outcomes)
    assert outcomes_result["decision"] == "HOLD"
    assert "declared-outcomes-incomplete" in outcomes_result["hold_reasons"]
    assert outcomes_result["complete_delivery"]["ratio"] is None

    result = evaluate_pilot(
        _input(
            candidate_rows=candidate_rows,
            candidate=candidate,
            pairs=pairs,
        )
    )

    assert result["decision"] == "HOLD"
    assert result["matched_pair_count"] == 1
    assert result["hold_reasons"] == [
        "duplicate-matched-observation:candidate:101",
        "fewer-than-five-matched-observations",
        "stale-revision:candidate:101",
    ]
    assert result["complete_delivery"]["ratio"] is None


def test_missing_timestamp_stale_revision_and_zero_merges_hold() -> None:
    evaluate_pilot = _load_evaluator()
    missing_timing = [
        _row(100 + index, f"c{index:012x}", delivery_minutes=70.0)
        for index in range(1, 6)
    ]
    for row in missing_timing:
        row["intervals"]["pr_to_merge"] = None
    missing_result = evaluate_pilot(_input(candidate_rows=missing_timing))

    assert missing_result["decision"] == "HOLD"
    assert missing_result["hold_reasons"] == [
        "fewer-than-five-matched-observations",
        "unavailable-complete-delivery-ratio",
        *[
            f"unavailable-matched-observation:candidate:{100 + index}"
            for index in range(1, 6)
        ],
    ]
    assert (
        missing_result["pr_open_to_merged_at"]["candidate_median_seconds"]
        is None
    )
    assert missing_result["complete_delivery"]["ratio"] is None

    stale_pair = _pair(1, candidate_sha="different-sha")
    stale_result = evaluate_pilot(_input(pairs=[stale_pair]))
    assert stale_result["decision"] == "HOLD"
    assert stale_result["hold_reasons"] == [
        "fewer-than-five-matched-observations",
        "stale-revision:candidate:101",
    ]

    unmerged = [
        _row(
            100 + index,
            f"c{index:012x}",
            merged=False,
            delivery_minutes=70.0,
        )
        for index in range(1, 6)
    ]
    baseline = _report(
        [
            _row(index, f"b{index:012x}", delivery_minutes=100.0)
            for index in range(1, 6)
        ],
        rollout_minutes=50.0,
    )
    candidate = _report(unmerged, rollout_minutes=50.0)
    zero_result = evaluate_pilot(
        _input(
            candidate_rows=unmerged,
            baseline=baseline,
            candidate=candidate,
        )
    )

    assert zero_result["decision"] == "HOLD"
    assert zero_result["hold_reasons"] == [
        "fewer-than-five-matched-observations",
        "unavailable-complete-delivery-ratio",
        "unavailable-cost-ratio",
        "unsuccessful-matched-observation",
        "zero-merged-observations",
    ]
    assert zero_result["complete_delivery"]["ratio"] is None


@pytest.mark.parametrize(
    ("candidate_minutes", "decision"),
    [(70.0, "PASS"), (70.0001, "HOLD")],
)
def test_complete_delivery_boundary(
    candidate_minutes: float, decision: str
) -> None:
    evaluate_pilot = _load_evaluator()
    candidate_rows = [
        _row(
            100 + index,
            f"c{index:012x}",
            delivery_minutes=candidate_minutes,
        )
        for index in range(1, 6)
    ]
    result = evaluate_pilot(_input(candidate_rows=candidate_rows))
    assert result["decision"] == decision
    if decision == "HOLD":
        assert "complete-delivery-ratio-above-0.70" in result["hold_reasons"]


@pytest.mark.parametrize(
("rollout_minutes", "decision"),
    [(60.0, "PASS"), (60.0001, "HOLD")],
)
def test_runner_minute_boundary(
    rollout_minutes: float, decision: str
) -> None:
    evaluate_pilot = _load_evaluator()
    candidate_rows = [
        _row(100 + index, f"c{index:012x}", delivery_minutes=70.0)
        for index in range(1, 6)
    ]
    candidate = _report(candidate_rows, rollout_minutes=rollout_minutes)
    result = evaluate_pilot(_input(candidate=candidate))
    assert result["decision"] == decision
    if decision == "HOLD":
        assert "runner-minutes-ratio-above-1.20" in result["hold_reasons"]


@pytest.mark.parametrize(
    ("pr_seconds", "delivery_minutes", "rollout_minutes", "reason"),
    [
        (901.0, 70.0, 60.0, "pr-open-to-merge-above-900s"),
        (900.0, 71.0, 60.0, "complete-delivery-ratio-above-0.70"),
        (900.0, 70.0, 61.0, "runner-minutes-ratio-above-1.20"),
    ],
)
def test_one_failing_threshold_does_not_hide_the_others(
    pr_seconds: float,
    delivery_minutes: float,
    rollout_minutes: float,
    reason: str,
) -> None:
    evaluate_pilot = _load_evaluator()
    candidate_rows = [
        _row(
            100 + index,
            f"c{index:012x}",
            pr_seconds=pr_seconds,
            delivery_minutes=delivery_minutes,
        )
        for index in range(1, 6)
    ]
    candidate = _report(candidate_rows, rollout_minutes=rollout_minutes)
    result = evaluate_pilot(_input(candidate=candidate))

    assert result["decision"] == "HOLD"
    assert result["hold_reasons"] == [reason]



def test_shadow_evidence_is_assessment_only_and_never_activates() -> None:
    evaluate_pilot = _load_evaluator()
    result = evaluate_pilot(_input(evidence_kind="shadow"))

    assert result["decision"] != "PASS"
    assert result["activation_candidate"] is False
    assert result["evidence_capability"] == "correctness/plausibility-only"
    assert result["complete_delivery"]["ratio"] == 0.70


def test_shadow_estimate_cannot_waive_a_failed_actual_threshold() -> None:
    evaluate_pilot = _load_evaluator()
    document = _input(evidence_kind="shadow")
    document["claimed_complete_delivery_minutes"] = 40.0
    for row in document["candidate"]["prs"]:
        row["intervals"][BOUNDARY] = None
    result = evaluate_pilot(document)

    assert result["decision"] != "PASS"
    assert result["activation_candidate"] is False
    assert result["evidence_capability"] == "correctness/plausibility-only"
    assert "unavailable-complete-delivery-ratio" in result["hold_reasons"]
    assert result["complete_delivery"]["claim_source"] == (
        "claimed_complete_delivery_minutes"
    )
    assert result["complete_delivery"]["claim_minutes"] == 40.0


def test_accepted_importer_output_decides_the_pilot(tmp_path) -> None:
    evaluate_pilot = _load_evaluator()
    delivery = _load_delivery()
    helpers = _load_delivery_224()
    documents = {}

    for side, delivery_minutes in (("baseline", 100.0), ("candidate", 70.0)):
        prs = []
        runs = []
        events = []
        packets = []
        merged_base = datetime(
            2026, 9, 20, 12, tzinfo=timezone.utc
        )
        for index in range(1, 6):
            number = index if side == "baseline" else 100 + index
            merged_at = merged_base.isoformat().replace("+00:00", "Z")
            created_at = (
                merged_base - timedelta(seconds=899)
            ).isoformat().replace("+00:00", "Z")
            return_at = (
                merged_base - timedelta(minutes=delivery_minutes)
            ).isoformat().replace("+00:00", "Z")
            verification_start = (
                merged_base - timedelta(minutes=delivery_minutes + 1)
            ).isoformat().replace("+00:00", "Z")
            verification_finish = (
                merged_base - timedelta(minutes=delivery_minutes)
            ).isoformat().replace("+00:00", "Z")
            head = f"{side[0]}{index:012x}"
            event = {
                "kind": "pr_created",
                "pr": number,
                "head_sha": head,
                "at": created_at,
            }
            events.extend(
                [
                    event,
                    {
                        "kind": "implementation_return",
                        "pr": number,
                        "head_sha": head,
                        "at": return_at,
                    },
                    {
                        "kind": "merged",
                        "pr": number,
                        "merged_sha": head,
                        "at": merged_at,
                    },
                ]
            )
            runs.append(
                helpers._run(
                    str(number),
                    1,
                    "pull_request",
                    head,
                    [
                        helpers._job(
                            f"{number}",
                            verification_start,
                            verification_finish,
                        )
                    ],
                )
            )
            packets.append(
                helpers._verification(
                    head,
                    str(number),
                    "1",
                    f"{number}",
                    verification_start,
                    verification_finish,
                )
            )
            prs.append(
                helpers._pr(
                    number,
                    head,
                    merged_at=merged_at,
                    verifications=[
                        helpers._ref(
                            str(number), "1", f"{number}", checkout_sha=head
                        )
                    ],
                )
            )
        cohort = helpers._cohort(prs)
        report = delivery.import_cohort(
            cohort,
            helpers._runs_doc(runs),
            helpers._events_doc(events),
            packets,
        )
        assert report["sealed"] is True
        documents[side] = report

    pairs = [
        {
            "baseline_pr": index,
            "candidate_pr": 100 + index,
            "baseline_head_sha": f"b{index:012x}",
            "candidate_head_sha": f"c{index:012x}",
            "workload": "same-tree",
            "prerequisites": "same",
            "runner_class": "ubuntu-24.04",
            "timing_boundary": BOUNDARY,
        }
        for index in range(1, 6)
    ]
    input_document = {
        "schema": INPUT_SCHEMA,
        "evidence_kind": "actual",
        "outcomes_complete": True,
        "matching": {"frozen": True, "rules": ["same workload"]},
        "matched_pairs": pairs,
        "baseline": documents["baseline"],
        "candidate": documents["candidate"],
    }
    result = evaluate_pilot(input_document)

    assert result["decision"] == "PASS", result["hold_reasons"]
    assert result["matched_pair_count"] == 5
    assert result["pr_open_to_merged_at"]["candidate_median_seconds"] == 899.0
    assert result["complete_delivery"]["ratio"] == pytest.approx(0.70)
    assert result["cost_per_merged_pr"]["ratio"] == 1.0

    input_path = tmp_path / "input.json"
    output_path = tmp_path / "decision.json"
    input_path.write_text(json.dumps(input_document), encoding="utf-8")
    evaluate_module = _load_evaluate_module()
    assert evaluate_module.main(
        [str(input_path), "--out", str(output_path)]
    ) == 0
    assert json.loads(output_path.read_text(encoding="utf-8"))["decision"] == "PASS"
