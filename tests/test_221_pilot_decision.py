"""221-US1: frozen matched evidence gates a real-landing pilot decision."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest


SCRIPT = Path(__file__).parents[1] / "scripts" / "ci_evidence" / "evaluate_pilot.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("pilot_decision_221_us1", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def evaluator():
    return _load_module()


def _row(
    pr: int,
    head_sha: str,
    *,
    merged: bool = True,
    pr_seconds: float = 900.0,
    delivery_minutes: float = 70.0,
) -> dict:
    return {
        "pr": pr,
        "head_sha": head_sha,
        "merged": merged,
        "merged_at": "2026-09-22T00:15:00Z" if merged else None,
        "attempt_keys": [f"r{pr}/1/j{pr}"],
        "jobs": [],
        "runner_minutes": 10.0,
        "wall_minutes": 10.0,
        "unsuccessful_runner_minutes": 0.0,
        "allocated_shared_minutes": 0.0,
        "intervals": {
            "implementation_return_to_merged_at": {
                "minutes": delivery_minutes,
            },
            "verification_start_proxy": {
                "minutes": delivery_minutes,
            },
            "pr_to_merge": {"seconds": pr_seconds},
        },
        "cost": None,
    }


def _report(
    rows: list[dict],
    *,
    sealed: bool = True,
    gaps: list[str] | None = None,
    rollout_minutes: float | None = None,
    unsuccessful_minutes: float = 0.0,
    qualification_minutes: float = 0.0,
    merged_count: int,
) -> dict:
    total = sum(row["runner_minutes"] for row in rows)
    if rollout_minutes is not None:
        total = rollout_minutes
    cost = None
    if sealed and gaps is None:
        if merged_count == 0:
            cost = {"runner_minutes": None, "undefined_because": "zero merged PRs"}
        elif total == 0:
            cost = {"runner_minutes": None, "undefined_because": "zero baseline cost"}
        else:
            cost = {"runner_minutes": total / merged_count}
    return {
        "schema": "ergane.ci-evidence.delivery/1",
        "cohort": "pilot",
        "repository": "owner/repo",
        "sealed": sealed,
        "gaps": gaps or [],
        "dedupe": {"run_transport_copies": [], "verification_transport_copies": []},
        "totals": {
            "unit": "minutes",
            "rollout_runner_minutes": total,
            "unsuccessful_runner_minutes": unsuccessful_minutes,
            "one_time_qualification_runner_minutes": qualification_minutes,
        },
        "prs": rows,
        "one_time_qualification": {
            "runner_minutes": qualification_minutes,
            "unsuccessful_runner_minutes": 0.0,
            "prs": [],
        },
        "comparison": None if cost is None else {"cost_per_merged_pr": cost},
        "cost_per_merged_pr": None if cost is None else cost,
        "pushes": [],
    }


def _pair(index: int, boundary: str = "implementation_return_to_merged_at") -> dict:
    return {
        "baseline_pr": index,
        "candidate_pr": 100 + index,
        "baseline_head_sha": f"b{index:012x}",
        "candidate_head_sha": f"c{index:012x}",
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
        _row(index, f"b{index:012x}", pr_seconds=600, delivery_minutes=100)
        for index in range(1, 6)
    ]
    candidate_rows = candidate_rows or [
        _row(100 + index, f"c{index:012x}", pr_seconds=900, delivery_minutes=70)
        for index in range(1, 6)
    ]
    pairs = pairs or [_pair(index) for index in range(1, 6)]
    baseline = baseline or _report(
        baseline_rows,
        rollout_minutes=50.0,
        merged_count=len(baseline_rows),
    )
    candidate = candidate or _report(
        candidate_rows,
        rollout_minutes=50.0,
        merged_count=len(candidate_rows),
    )
    return {
        "schema": "ergane.ci-evidence.pilot-decision-input/1",
        "evidence_kind": evidence_kind,
        "outcomes_complete": outcomes_complete,
        "matching": {
            "frozen": True,
            "rules": ["same workload", "same boundary"],
        },
        "matched_pairs": pairs,
        "baseline": baseline,
        "candidate": candidate,
    }


def _decision_reasons(result: dict) -> set[str]:
    return set(result["hold_reasons"])


@pytest.mark.parametrize(
    "pr_seconds, decision",
    [(899, "PASS"), (900, "PASS"), (901, "HOLD")],
)
def test_pr_open_boundary_is_authoritative_and_independent_of_other_clocks(
    evaluator, pr_seconds, decision
) -> None:
    rows = [
        _row(
            100 + index,
            f"c{index:012x}",
            pr_seconds=pr_seconds,
            delivery_minutes=60,
        )
        for index in range(1, 6)
    ]
    baseline = _report(
        [
            _row(index, f"b{index:012x}", pr_seconds=600, delivery_minutes=100)
            for index in range(1, 6)
        ],
        rollout_minutes=50.0,
        merged_count=5,
    )
    candidate = _report(rows, rollout_minutes=50.0, merged_count=5)
    result = evaluator.evaluate_pilot(
        _input(baseline=baseline, candidate=candidate)
    )

    assert result["decision"] == decision
    assert result["pr_open_to_merged_at"]["candidate_median_seconds"] == pr_seconds
    assert result["pr_open_to_merged_at"]["threshold_seconds"] == 900
    if decision == "HOLD":
        assert _decision_reasons(result) == {"pr-open-to-merge-above-900s"}


@pytest.mark.parametrize(
    "delivery_ratio, decision",
    [(70.0 / 100.0, "PASS"), (70.1 / 100.0, "HOLD")],
)
def test_complete_delivery_boundary_and_independence(evaluator, delivery_ratio, decision) -> None:
    candidate_minutes = 100.0 * delivery_ratio
    candidate = _report(
        [
            _row(
                100 + index,
                f"c{index:012x}",
                pr_seconds=600,
                delivery_minutes=candidate_minutes,
            )
            for index in range(1, 6)
        ],
        rollout_minutes=50.0,
        merged_count=5,
    )
    result = evaluator.evaluate_pilot(_input(candidate=candidate))

    assert result["decision"] == decision
    assert result["complete_delivery"]["candidate_median_minutes"] == pytest.approx(
        candidate_minutes
    )
    assert result["complete_delivery"]["threshold_ratio"] == 0.70
    if decision == "HOLD":
        assert _decision_reasons(result) == {"complete-delivery-ratio-above-0.70"}


@pytest.mark.parametrize(
    "candidate_rollout, decision",
    [(60.0, "PASS"), (60.1, "HOLD")],
)
def test_cost_boundary_and_independence(evaluator, candidate_rollout, decision) -> None:
    candidate = _report(
        [
            _row(100 + index, f"c{index:012x}", pr_seconds=600)
            for index in range(1, 6)
        ],
        rollout_minutes=candidate_rollout,
        merged_count=5,
    )
    candidate["cost_per_merged_pr"]["runner_minutes"] = candidate_rollout / 5
    candidate["comparison"]["cost_per_merged_pr"] = candidate["cost_per_merged_pr"]
    result = evaluator.evaluate_pilot(_input(candidate=candidate))

    assert result["decision"] == decision
    assert result["cost_per_merged_pr"]["candidate_runner_minutes"] == pytest.approx(
        candidate_rollout / 5
    )
    assert result["cost_per_merged_pr"]["threshold_ratio"] == 1.20
    if decision == "HOLD":
        assert _decision_reasons(result) == {"runner-minutes-ratio-above-1.20"}


def test_each_threshold_failure_independently_holds(evaluator) -> None:
    result = evaluator.evaluate_pilot(
        _input(
            candidate=_report(
                [
                    _row(
                        100 + index,
                        f"c{index:012x}",
                        pr_seconds=901,
                        delivery_minutes=71,
                    )
                    for index in range(1, 6)
                ],
                rollout_minutes=61,
                merged_count=5,
            ),
        )
    )

    assert result["decision"] == "HOLD"
    assert _decision_reasons(result) == {
        "pr-open-to-merge-above-900s",
        "complete-delivery-ratio-above-0.70",
        "runner-minutes-ratio-above-1.20",
    }
    assert result["complete_delivery"]["ratio"] == pytest.approx(0.71)
    assert result["cost_per_merged_pr"]["ratio"] == pytest.approx(1.22)


def test_incomplete_or_unmatched_timing_evidence_holds_without_ratios(evaluator) -> None:
    baseline_rows = [
        _row(index, f"b{index:012x}", pr_seconds=600, delivery_minutes=100)
        for index in range(1, 6)
    ]
    candidate_rows = [
        _row(100 + index, f"c{index:012x}", pr_seconds=600, delivery_minutes=60)
        for index in range(1, 6)
    ]
    candidate_rows[0]["intervals"]["implementation_return_to_merged_at"] = None
    candidate_rows[0]["intervals"]["verification_start_proxy"] = None
    candidate = _report(
        candidate_rows,
        sealed=False,
        gaps=["unfinished-push:push-sha"],
        rollout_minutes=10.0,
        merged_count=5,
    )
    result = evaluator.evaluate_pilot(_input(candidate=candidate))

    assert result["decision"] == "HOLD"
    assert _decision_reasons(result) == {
        "candidate-accounting-unsealed",
        "incomplete-push-cost-unavailable",
        "unavailable-matched-observation:candidate:101",
        "fewer-than-five-matched-observations",
        "unavailable-cost-ratio",
    }
    assert result["complete_delivery"]["ratio"] is None
    assert result["cost_per_merged_pr"]["ratio"] is None


def test_accounting_charges_all_attempted_work_once_and_keeps_costs_separate(
    evaluator,
) -> None:
    failed_row = _row(101, "c000000000001")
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
    failed_row["unsuccessful_runner_minutes"] = 3.0
    candidate = _report(
        [failed_row, *[_row(100 + index, f"c{index:012x}") for index in range(2, 6)]],
        rollout_minutes=10.0,
        unsuccessful_minutes=3.0,
        qualification_minutes=20.0,
        merged_count=5,
    )
    candidate["cost_per_merged_pr"] = {"runner_minutes": 2.0}
    candidate["comparison"] = {"cost_per_merged_pr": candidate["cost_per_merged_pr"]}
    result = evaluator.evaluate_pilot(_input(candidate=candidate))

    assert result["decision"] == "PASS"
    assert result["cost_per_merged_pr"]["candidate_runner_minutes"] == 2.0
    assert result["cost_per_merged_pr"]["baseline_runner_minutes"] == 10.0
    assert result["cost_per_merged_pr"]["ratio"] == pytest.approx(0.20)
    assert result["cost_per_merged_pr"]["charged_runner_minutes"] == 10.0
    assert result["cost_per_merged_pr"]["one_time_qualification_runner_minutes"] == 20.0
    assert result["cost_per_merged_pr"]["unsuccessful_runner_minutes"] == 3.0
    assert result["cost_per_merged_pr"]["rollout_runner_minutes_excluded_for_qualification"] == 20.0


@pytest.mark.parametrize(
    "mutate, reasons",
    [
        (
            lambda document: document.__setitem__(
                "matched_pairs", [_pair(index) for index in range(1, 5)]
            ),
            {"fewer-than-five-matched-observations", },
        ),
        (
            lambda document: document["matched_pairs"][0].__setitem__(
                "timing_boundary", "verification_start_proxy"
            ),
            {
                "mixed-timing-boundaries",
                "fewer-than-five-matched-observations",
            },
        ),
        (
            lambda document: document["matched_pairs"][0].__setitem__(
                "candidate_head_sha", "stale"
            ),
            {
                "stale-revision:candidate:101",
                "fewer-than-five-matched-observations",
            },
        ),
        (
            lambda document: document.__setitem__("outcomes_complete", False),
            {"declared-outcomes-incomplete"},
        ),
        (
            lambda document: document["candidate"].update(
                {
                    "gaps": ["omitted-failed-work"],
                    "sealed": False,
                    "cost_per_merged_pr": None,
                    "comparison": None,
                }
            ),
            {
                "candidate-accounting-unsealed",
                "unavailable-cost-ratio",
            },
        ),
    ],
)
def test_coverage_failures_hold_with_exact_reasons_and_no_invented_ratios(
    evaluator, mutate, reasons
) -> None:
    document = _input()
    mutate(document)
    result = evaluator.evaluate_pilot(document)

    assert result["decision"] == "HOLD"
    assert _decision_reasons(result) == reasons
    assert result["complete_delivery"]["ratio"] is None
    assert result["cost_per_merged_pr"]["ratio"] is None


def test_zero_merges_hold_and_leave_all_medians_undefined(evaluator) -> None:
    baseline_rows = [
        _row(index, f"b{index:012x}", merged=False, pr_seconds=600, delivery_minutes=100)
        or None
        for index in range(1, 6)
    ]
    candidate_rows = [
        _row(100 + index, f"c{index:012x}", merged=False, pr_seconds=600, delivery_minutes=60)
        or None
        for index in range(1, 6)
    ]
    for row in baseline_rows + candidate_rows:
        row["intervals"] = {
            key: None
            for key in (
                "implementation_return_to_merged_at",
                "verification_start_proxy",
                "pr_to_merge",
            )
        }
        row["merged_at"] = None
    result = evaluator.evaluate_pilot(
        _input(
            baseline_rows=baseline_rows,
            candidate_rows=candidate_rows,
            baseline=_report(baseline_rows, merged_count=0),
            candidate=_report(candidate_rows, merged_count=0),
        )
    )

    assert result["decision"] == "HOLD"
    assert _decision_reasons(result) == {
        "zero-merged-observations",
        "fewer-than-five-matched-observations",
        "unavailable-candidate-cost:zero merged PRs",
        "unavailable-baseline-cost:zero merged PRs",
        "unavailable-cost-ratio",
    }
    assert result["matched_pair_count"] == 0
    assert result["pr_open_to_merged_at"]["candidate_median_seconds"] is None
    assert result["complete_delivery"]["ratio"] is None
    assert result["cost_per_merged_pr"]["ratio"] is None


def test_shadow_evidence_is_never_a_threshold_pass(evaluator) -> None:
    result = evaluator.evaluate_pilot(_input(evidence_kind="shadow"))

    assert result["decision"] == "SHADOW_ASSESSMENT"
    assert result["threshold_decision"] == "PASS"
    assert result["activation_candidate"] is False
    assert result["evidence_capability"] == "correctness/plausibility-only"
    assert result["hold_reasons"] == []


def test_shadow_assessment_cannot_waive_a_failed_actual_threshold(evaluator) -> None:
    candidate = _report(
        [
            _row(100 + index, f"c{index:012x}", pr_seconds=900, delivery_minutes=40)
            for index in range(1, 6)
        ],
        rollout_minutes=200.0,
        merged_count=5,
    )
    result = evaluator.evaluate_pilot(
        _input(evidence_kind="shadow", candidate=candidate)
    )

    assert result["decision"] == "SHADOW_ASSESSMENT"
    assert result["threshold_decision"] == "HOLD"
    assert result["activation_candidate"] is False
    assert _decision_reasons(result) == {"runner-minutes-ratio-above-1.20"}
