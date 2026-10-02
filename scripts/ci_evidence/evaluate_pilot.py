#!/usr/bin/env python3
"""Evaluate frozen 224 delivery reports for protected pilot 221."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from datetime import datetime
from pathlib import Path
from typing import Any


INPUT_SCHEMA = "ergane.ci-evidence.pilot-decision-input/1"
OUTPUT_SCHEMA = "ergane.ci-evidence.pilot-decision/1"
ACCOUNTING_SCHEMA = "ergane.ci-evidence.delivery/1"
MIN_MATCHED_PAIRS = 5
PR_OPEN_THRESHOLD_SECONDS = 900
COMPLETE_DELIVERY_THRESHOLD_RATIO = 0.70
COST_THRESHOLD_RATIO = 1.20
BOUNDARIES = {
    "implementation_return_to_merged_at",
    "verification_start_proxy",
}


class Refusal(Exception):
    """A declaration the evaluator cannot responsibly summarize."""


def _rows(report: dict) -> dict[int, dict]:
    rows: dict[int, dict] = {}
    for row in report.get("prs", []):
        try:
            number = int(row["pr"])
        except (KeyError, TypeError, ValueError):
            raise Refusal(f"invalid delivery PR row: {row!r}") from None
        if number in rows:
            raise Refusal(f"delivery report repeats PR {number}")
        rows[number] = row
    return rows


def _paired_rows(
    document: dict,
    baseline_rows: dict[int, dict],
    candidate_rows: dict[int, dict],
) -> tuple[list[tuple], set[str]]:
    matching = document.get("matching")
    if not isinstance(matching, dict) or matching.get("frozen") is not True:
        raise Refusal("matching rules are not frozen")
    rules = matching.get("rules")
    if not isinstance(rules, list) or not rules:
        raise Refusal("matching.rules must be non-empty")

    pairs = document.get("matched_pairs")
    if not isinstance(pairs, list):
        raise Refusal("matched_pairs is not a list")

    reasons: set[str] = set()
    checked: list[tuple] = []
    declared: set[tuple[int, int]] = set()
    observed: dict[str, set[int]] = {"baseline": set(), "candidate": set()}

    for pair in pairs:
        if not isinstance(pair, dict):
            reasons.add("invalid-matched-pair")
            continue
        boundary = pair.get("timing_boundary")
        if boundary not in BOUNDARIES:
            reasons.add("mixed-timing-boundaries")
        if not all(
            isinstance(pair.get(key), str) and pair[key]
            for key in ("workload", "prerequisites", "runner_class")
        ):
            reasons.add("not-like-for-like-matching")
        try:
            baseline_pr = int(pair["baseline_pr"])
            candidate_pr = int(pair["candidate_pr"])
        except (KeyError, TypeError, ValueError):
            reasons.add("invalid-matched-pair")
            continue
        pair_valid = True
        for side, number in (("baseline", baseline_pr), ("candidate", candidate_pr)):
            if number in observed[side]:
                pair_valid = False
                reasons.add(
                    f"duplicate-matched-observation:{side}:{number}"
                )
            else:
                observed[side].add(number)
        pair_identity = (baseline_pr, candidate_pr)
        if pair_identity in declared:
            reasons.add("duplicate-matched-pair")
        declared.add(pair_identity)
        baseline_row = baseline_rows.get(baseline_pr)
        candidate_row = candidate_rows.get(candidate_pr)
        if baseline_row is None:
            reasons.add(f"missing-matched-observation:baseline:{baseline_pr}")
        if candidate_row is None:
            reasons.add(f"missing-matched-observation:candidate:{candidate_pr}")
        expected = {
            "baseline": pair.get("baseline_head_sha"),
            "candidate": pair.get("candidate_head_sha"),
        }
        row = {
            "baseline": baseline_row,
            "candidate": candidate_row,
        }
        for side in ("baseline", "candidate"):
            expected_sha = expected[side]
            actual_sha = None if row[side] is None else row[side].get("head_sha")
            if expected_sha is None:
                reasons.add(f"missing-revision:{side}:{number}")
            elif actual_sha != expected_sha:
                reasons.add(f"stale-revision:{side}:{number}")
        if not (row["baseline"] is not None and row["candidate"] is not None):
            continue
        if not (row["baseline"].get("merged") and row["candidate"].get("merged")):
            reasons.add("unsuccessful-matched-observation")
            continue
        if boundary not in BOUNDARIES:
            continue
        if not pair_valid:
            continue
        checked.append((pair, baseline_row, candidate_row, boundary))
    return checked, reasons


def _parse_utc(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _interval_seconds(
    row: dict,
    name: str,
    reasons: set[str],
    side: str,
    pr: int,
) -> tuple[float | None, dict | None]:
    interval = row.get("intervals", {}).get(name)
    if not isinstance(interval, dict):
        reasons.add(f"unavailable-matched-observation:{side}:{pr}")
        return None, None
    started = _parse_utc(interval.get("from"))
    ended = _parse_utc(interval.get("to"))
    declared = interval.get("minutes")
    if started is None or ended is None:
        elapsed = None
    else:
        elapsed = (ended - started).total_seconds()
    if elapsed is None:
        reasons.add(f"unavailable-matched-observation:{side}:{pr}")
        return None, None
    if not math.isfinite(elapsed) or elapsed < 0:
        reasons.add(f"invalid-matched-observation:{side}:{pr}")
        return None, None
    if isinstance(declared, (int, float)) and math.isfinite(float(declared)):
        if abs(float(declared) * 60.0 - elapsed) > 0.0001:
            reasons.add(f"contradictory-matched-observation:{side}:{pr}")
            return None, None
    return elapsed, interval


def _interval_minutes(
    row: dict,
    name: str,
    reasons: set[str],
    side: str,
    pr: int,
) -> float | None:
    interval = row.get("intervals", {}).get(name)
    if not isinstance(interval, dict):
        reasons.add(f"unavailable-matched-observation:{side}:{pr}")
        return None
    started = _parse_utc(interval.get("from"))
    ended = _parse_utc(interval.get("to"))
    declared = interval.get("minutes")
    if not isinstance(declared, (int, float)) or not math.isfinite(float(declared)):
        reasons.add(f"unavailable-matched-observation:{side}:{pr}")
        return None
    if started is None or ended is None or float(declared) < 0:
        reasons.add(f"unavailable-matched-observation:{side}:{pr}")
        return None
    calculated = (ended - started).total_seconds() / 60.0
    if abs(calculated - float(declared)) > 0.0001:
        reasons.add(f"contradictory-matched-observation:{side}:{pr}")
        return None
    return float(declared)


def _measurements(
    checked: list[tuple], reasons: set[str]
) -> tuple[int, list[float], list[float], list[float], str | None]:
    pr_seconds: list[float] = []
    baseline_delivery: list[float] = []
    candidate_delivery: list[float] = []
    boundaries: set[str] = set()
    valid = 0

    for pair, baseline_row, candidate_row, boundary in checked:
        baseline_pr = int(pair["baseline_pr"])
        candidate_pr = int(pair["candidate_pr"])
        candidate_elapsed, _ = _interval_seconds(
            candidate_row,
            "pr_to_merge",
            reasons,
            "candidate",
            candidate_pr,
        )
        baseline_minutes = _interval_minutes(
            baseline_row,
            boundary,
            reasons,
            "baseline",
            baseline_pr,
        )
        candidate_minutes = _interval_minutes(
            candidate_row,
            boundary,
            reasons,
            "candidate",
            candidate_pr,
        )
        if any(
            value is None
            for value in (candidate_elapsed, baseline_minutes, candidate_minutes)
        ):
            continue
        boundaries.add(boundary)
        valid += 1
        pr_seconds.append(float(candidate_elapsed))
        baseline_delivery.append(float(baseline_minutes))
        candidate_delivery.append(float(candidate_minutes))

    if valid < MIN_MATCHED_PAIRS:
        reasons.add("fewer-than-five-matched-observations")
    if len(boundaries) > 1:
        reasons.add("mixed-timing-boundaries")
    return valid, pr_seconds, baseline_delivery, candidate_delivery, next(iter(boundaries), None)


def _finite(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if not math.isfinite(number) or number < 0:
        return None
    return number


def _cost(report: dict, reasons: set[str], side: str) -> tuple[float | None, int | None]:
    cost = report.get("cost_per_merged_pr")
    if cost is None:
        reasons.add(f"unavailable-{side}-cost")
        return None, None
    merged_count = _finite(cost.get("merged_prs"))
    if merged_count is None:
        reasons.add(f"unavailable-{side}-merged-count")
        return _finite(cost.get("runner_minutes")), None
    count = int(merged_count)
    rows = report.get("prs", [])
    actual_merged = sum(bool(row.get("merged")) for row in rows)
    if actual_merged != count:
        reasons.add(f"contradictory-{side}-merged-count")
        return None, count
    totals = report.get("totals") or {}
    rollout = _finite(totals.get("rollout_runner_minutes"))
    if rollout is None:
        reasons.add(f"unavailable-{side}-cost")
        return None, count
    if count:
        expected = rollout / count
        declared = _finite(cost.get("runner_minutes"))
        if declared is None or abs(expected - declared) > 0.000001:
            reasons.add(f"contradictory-{side}-cost")
            return None, count
        return declared, count
    if cost.get("runner_minutes") is not None:
        reasons.add(f"contradictory-{side}-cost")
        return None, 0
    return None, 0


def evaluate_pilot(document: dict) -> dict:
    """Evaluate frozen pilot evidence without granting activation authority."""
    if not isinstance(document, dict) or document.get("schema") != INPUT_SCHEMA:
        raise Refusal(f"pilot input schema is not {INPUT_SCHEMA!r}")
    evidence_kind = document.get("evidence_kind")
    if evidence_kind not in {"actual", "shadow"}:
        raise Refusal("evidence_kind must be actual or shadow")
    hold_reasons: set[str] = set()
    if document.get("outcomes_complete") is not True:
        hold_reasons.add("declared-outcomes-incomplete")
    for name in ("baseline", "candidate"):
        report = document.get(name)
        if not isinstance(report, dict) or report.get("schema") != ACCOUNTING_SCHEMA:
            raise Refusal(f"{name} report schema is not {ACCOUNTING_SCHEMA!r}")
        if report.get("sealed") is not True or report.get("gaps"):
            hold_reasons.add(f"{name}-accounting-unsealed")
            if any(
                str(gap).startswith("unfinished-push:")
                for gap in report.get("gaps", [])
            ):
                hold_reasons.add("incomplete-push-cost-unavailable")
        if report.get("repository") != document.get("baseline", {}).get(
            "repository"
        ):
            hold_reasons.add("repository-mismatch")

    baseline_rows = _rows(document["baseline"])
    candidate_rows = _rows(document["candidate"])
    checked, reasons = _paired_rows(document, baseline_rows, candidate_rows)
    hold_reasons.update(reasons)
    valid, pr_seconds, baseline_delivery, candidate_delivery, boundary = _measurements(
        checked, hold_reasons
    )
    candidate_pr_median = statistics.median(pr_seconds) if pr_seconds else None
    baseline_median = statistics.median(baseline_delivery) if baseline_delivery else None
    candidate_median = statistics.median(candidate_delivery) if candidate_delivery else None
    delivery_ratio = (
        candidate_median / baseline_median
        if baseline_median and candidate_median is not None
        else None
    )
    if delivery_ratio is None:
        hold_reasons.add("unavailable-complete-delivery-ratio")
    if valid < MIN_MATCHED_PAIRS:
        delivery_ratio = None

    baseline = document["baseline"]
    candidate = document["candidate"]
    baseline_unsealed = "baseline-accounting-unsealed" in hold_reasons
    candidate_unsealed = "candidate-accounting-unsealed" in hold_reasons
    baseline_runner, baseline_merged = (
        (None, None)
        if baseline_unsealed
        else _cost(baseline, hold_reasons, "baseline")
    )
    candidate_runner, candidate_merged = (
        (None, None)
        if candidate_unsealed
        else _cost(candidate, hold_reasons, "candidate")
    )
    baseline_merged_count = (
        sum(bool(row.get("merged")) for row in baseline_rows.values())
        if baseline_unsealed
        else baseline_merged
    )
    candidate_merged_count = (
        sum(bool(row.get("merged")) for row in candidate_rows.values())
        if candidate_unsealed
        else candidate_merged
    )
    cost_ratio = (
        candidate_runner / baseline_runner
        if candidate_runner is not None and baseline_runner
        else None
    )
    if cost_ratio is None:
        hold_reasons.add("unavailable-cost-ratio")
    if valid < MIN_MATCHED_PAIRS:
        cost_ratio = None
    if candidate_merged_count == 0 or baseline_merged_count == 0:
        hold_reasons.add("zero-merged-observations")

    if candidate_pr_median is not None and candidate_pr_median > PR_OPEN_THRESHOLD_SECONDS:
        hold_reasons.add("pr-open-to-merge-above-900s")
    if delivery_ratio is not None and delivery_ratio > COMPLETE_DELIVERY_THRESHOLD_RATIO:
        hold_reasons.add("complete-delivery-ratio-above-0.70")
    if cost_ratio is not None and cost_ratio > COST_THRESHOLD_RATIO:
        hold_reasons.add("runner-minutes-ratio-above-1.20")

    pr_pass = (
        candidate_pr_median is not None
        and candidate_pr_median <= PR_OPEN_THRESHOLD_SECONDS
    )
    delivery_pass = delivery_ratio is not None and delivery_ratio <= 0.70
    cost_pass = cost_ratio is not None and cost_ratio <= 1.20
    pass_thresholds = pr_pass and delivery_pass and cost_pass
    threshold_decision = "PASS" if pass_thresholds and not hold_reasons else "HOLD"
    decision = "SHADOW_ASSESSMENT" if evidence_kind == "shadow" else threshold_decision
    if decision == "HOLD" and evidence_kind == "shadow":
        decision = "SHADOW_ASSESSMENT"

    claimed_value = _finite(document.get("claimed_complete_delivery_minutes"))
    complete_output: dict[str, Any] = {
        "boundary": boundary,
        "threshold_ratio": COMPLETE_DELIVERY_THRESHOLD_RATIO,
        "baseline_median_minutes": baseline_median,
        "candidate_median_minutes": candidate_median,
        "ratio": delivery_ratio,
        "available": delivery_ratio is not None,
        "passes": delivery_pass,
    }

    if claimed_value is not None:
        complete_output.update(
            {
                "claim_source": "claimed_complete_delivery_minutes",
                "claim_minutes": claimed_value,
            }
        )

    candidate_totals = candidate.get("totals") or {}
    return {
        "schema": OUTPUT_SCHEMA,
        "evidence_kind": evidence_kind,
        "decision": decision,
        "threshold_decision": threshold_decision,
        "activation_candidate": decision == "PASS",
        "evidence_capability": (
            "correctness/plausibility-only"
            if evidence_kind == "shadow"
            else "actual-landing"
        ),
        "matched_pair_count": valid,
        "hold_reasons": sorted(hold_reasons),
        "pr_open_to_merged_at": {
            "threshold_seconds": PR_OPEN_THRESHOLD_SECONDS,
            "candidate_median_seconds": candidate_pr_median,
            "available": candidate_pr_median is not None,
            "passes": pr_pass,
        },
        "complete_delivery": complete_output,
        "cost_per_merged_pr": {
            "threshold_ratio": COST_THRESHOLD_RATIO,
            "baseline_runner_minutes": baseline_runner,
            "candidate_runner_minutes": candidate_runner,
            "ratio": cost_ratio,
            "available": cost_ratio is not None,
            "passes": cost_pass,
            "charged_runner_minutes": candidate_totals.get("rollout_runner_minutes"),
            "unsuccessful_runner_minutes": candidate_totals.get(
                "unsuccessful_runner_minutes"
            ),
            "one_time_qualification_runner_minutes": candidate_totals.get(
                "one_time_qualification_runner_minutes"
            ),
        },
    }


def _load_document(path: Path, label: str) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise Refusal(
            f"{label} document {path} is not readable JSON: {error}"
        ) from None


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="evaluate_pilot.py",
        description="Evaluate frozen 224 reports for pilot 221.",
    )
    parser.add_argument("input", type=Path)
    parser.add_argument("--out", type=Path)
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = _parse_args(argv)
    try:
        result = evaluate_pilot(_load_document(args.input, "pilot input"))
        text = json.dumps(result, sort_keys=True, indent=2) + "\n"
        if args.out:
            args.out.write_text(text, encoding="utf-8")
        else:
            sys.stdout.write(text)
    except Refusal as error:
        print(f"evaluate_pilot: refusal: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
