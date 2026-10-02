"""Evaluate frozen matched 224 delivery-accounting evidence for pilot 221.

The evaluator consumes two immutable ``ergane.ci-evidence.delivery/1``
reports and an operator-predeclared pairing.  It never discovers or
mutates a cohort.  Actual-landing PASS requires complete evidence, five
successful matched pairs, and all three thresholds.  Shadow evidence can
remain a bounded correctness/plausibility assessment, but never activates.
Only the standard library is used.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from pathlib import Path


INPUT_SCHEMA = "ergane.ci-evidence.pilot-decision-input/1"
OUTPUT_SCHEMA = "ergane.ci-evidence.pilot-decision/1"
ACCOUNTING_SCHEMA = "ergane.ci-evidence.delivery/1"
MIN_MATCHED_PAIRS = 5
PR_OPEN_THRESHOLD_SECONDS = 900
COMPLETE_DELIVERY_THRESHOLD_RATIO = 0.70
COST_THRESHOLD_RATIO = 1.20
EVIDENCE_KINDS = {"actual", "shadow"}
VALID_BOUNDARIES = {
    "implementation_return_to_merged_at",
    "verification_start_proxy",
}


class Refusal(Exception):
    """A declaration the evaluator cannot responsibly summarize."""


def _finite(value) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise Refusal(f"numeric metric {value!r} is not a number")
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise Refusal(f"numeric metric {value!r} is not finite and non-negative")
    return number


def _rows(report: dict) -> dict[int, dict]:
    rows: dict[int, dict] = {}
    for row in report.get("prs", []):
        try:
            number = int(row["pr"])
        except (KeyError, TypeError, ValueError) as error:
            raise Refusal(f"delivery report has an invalid PR row: {row!r}") from error
        if number in rows:
            raise Refusal(f"delivery report repeats PR {number}")
        rows[number] = row
    return rows


def _validate_reports(document: dict) -> tuple[dict, dict, bool]:
    baseline = document.get("baseline")
    candidate = document.get("candidate")
    if not isinstance(baseline, dict) or baseline.get("schema") != ACCOUNTING_SCHEMA:
        raise Refusal(f"baseline report schema is not {ACCOUNTING_SCHEMA!r}")
    if not isinstance(candidate, dict) or candidate.get("schema") != ACCOUNTING_SCHEMA:
        raise Refusal(f"candidate report schema is not {ACCOUNTING_SCHEMA!r}")
    return (
        baseline,
        candidate,
        bool(
            baseline.get("sealed")
            and not baseline.get("gaps")
            and candidate.get("sealed")
            and not candidate.get("gaps")
        ),
    )


def _validate_pairs(document: dict, baseline_rows: dict, candidate_rows: dict):
    matching = document.get("matching")
    if not isinstance(matching, dict) or matching.get("frozen") is not True:
        raise Refusal("matching rules are not frozen")
    if not isinstance(matching.get("rules"), list) or not matching["rules"]:
        raise Refusal("matching.rules must be a non-empty frozen declaration")

    pairs = document.get("matched_pairs")
    if not isinstance(pairs, list):
        raise Refusal("matched_pairs is not a list")
    boundaries = {
        pair.get("timing_boundary")
        for pair in pairs
        if isinstance(pair, dict)
    }
    boundaries.discard(None)
    mixed = bool(boundaries - VALID_BOUNDARIES) or len(boundaries) > 1

    checked = []
    seen_refs = set()
    reasons = set()
    if mixed:
        reasons.add("mixed-timing-boundaries")
    for pair in pairs:
        if not isinstance(pair, dict):
            reasons.add("invalid-matched-pair")
            continue
        pair_id = (str(pair.get("baseline_pr")), str(pair.get("candidate_pr")))
        if pair_id in seen_refs:
            reasons.add("duplicate-matched-pair")
            continue
        seen_refs.add(pair_id)
        if any(not pair.get(key) for key in ("workload", "prerequisites", "runner_class")):
            reasons.add("not-like-for-like-matching")
            pair_valid = False
        boundary = pair.get("timing_boundary")
        pair_valid = not mixed
        if boundary not in VALID_BOUNDARIES:
            reasons.add("mixed-timing-boundaries")
            pair_valid = False
        try:
            baseline_pr = int(pair["baseline_pr"])
            candidate_pr = int(pair["candidate_pr"])
        except (KeyError, TypeError, ValueError):
            reasons.add("invalid-matched-pair")
            pair_valid = False
            continue
        baseline_row = baseline_rows.get(baseline_pr)
        candidate_row = candidate_rows.get(candidate_pr)
        if baseline_row is None:
            reasons.add(f"missing-matched-observation:baseline:{baseline_pr}")
            pair_valid = False
        if candidate_row is None:
            reasons.add(f"missing-matched-observation:candidate:{candidate_pr}")
            pair_valid = False
        if pair.get("baseline_head_sha") is not None and (
            baseline_row is None
            or baseline_row.get("head_sha") != pair["baseline_head_sha"]
        ):
            reasons.add(f"stale-revision:baseline:{baseline_pr}")
            pair_valid = False
        if pair.get("candidate_head_sha") is not None and (
            candidate_row is None
            or candidate_row.get("head_sha") != pair["candidate_head_sha"]
        ):
            reasons.add(f"stale-revision:candidate:{candidate_pr}")
            pair_valid = False
        checked.append((pair, baseline_row, candidate_row, pair_valid))
    return checked, reasons


def _measurements(checked, baseline_rows, candidate_rows, reasons):
    pr_seconds = []
    baseline_delivery = []
    candidate_delivery = []
    boundaries = []
    valid = 0
    for pair, baseline_row, candidate_row, pair_valid in checked:
        if not pair_valid:
            continue
        if baseline_row is None or candidate_row is None:
            continue
        if not baseline_row.get("merged"):
            continue
        if not candidate_row.get("merged"):
            continue
        boundary = pair["timing_boundary"]
        baseline_interval = baseline_row.get("intervals", {}).get(boundary)
        candidate_interval = candidate_row.get("intervals", {}).get(boundary)
        pr_interval = candidate_row.get("intervals", {}).get("pr_to_merge")
        baseline_value = (
            baseline_interval.get("minutes") if isinstance(baseline_interval, dict) else None
        )
        delivery_minutes = (
            candidate_interval.get("minutes") if isinstance(candidate_interval, dict) else None
        )
        pr_value = pr_interval.get("seconds") if isinstance(pr_interval, dict) else None
        try:
            baseline_value = float(baseline_value)
            delivery_minutes = float(delivery_minutes)
            pr_value = float(pr_value)
        except (TypeError, ValueError):
            reasons.add(
                f"unavailable-matched-observation:candidate:{candidate_row['pr']}"
            )
            continue
        if not all(math.isfinite(value) for value in (baseline_value, delivery_minutes, pr_value)):
            reasons.add(f"unavailable-matched-observation:candidate:{candidate_row['pr']}")
            continue
        valid += 1
        boundaries.append(boundary)
        pr_seconds.append(pr_value)
        baseline_delivery.append(baseline_value)
        candidate_delivery.append(delivery_minutes)
    if valid < MIN_MATCHED_PAIRS:
        reasons.add("fewer-than-five-matched-observations")
    return valid, pr_seconds, baseline_delivery, candidate_delivery, boundaries


def _ratio(candidate_value, baseline_value):
    if candidate_value is None or baseline_value is None:
        return None
    if baseline_value == 0:
        return None
    return candidate_value / baseline_value


def _median(values):
    return statistics.median(values) if values else None


def evaluate_pilot(document: dict) -> dict:
    """Evaluate the frozen pilot packet without granting execution authority."""
    if not isinstance(document, dict) or document.get("schema") != INPUT_SCHEMA:
        raise Refusal(f"pilot input schema is not {INPUT_SCHEMA!r}")
    evidence_kind = document.get("evidence_kind")
    if evidence_kind not in EVIDENCE_KINDS:
        raise Refusal(f"evidence_kind {evidence_kind!r} is not actual or shadow")
    if document.get("outcomes_complete") is not True:
        hold_reasons = {"declared-outcomes-incomplete"}
    else:
        hold_reasons = set()
    baseline, candidate, sealed = _validate_reports(document)
    baseline_rows = _rows(baseline)
    candidate_rows = _rows(candidate)
    baseline_gaps = baseline.get("gaps") or []
    candidate_gaps = candidate.get("gaps") or []
    if not sealed:
        if not baseline.get("sealed"):
            hold_reasons.add("baseline-accounting-unsealed")
        if not candidate.get("sealed"):
            hold_reasons.add("candidate-accounting-unsealed")
    if any(str(gap).startswith("unfinished-push:") for gap in baseline_gaps):
        hold_reasons.add("incomplete-push-cost-unavailable")
    if any(str(gap).startswith("unfinished-push:") for gap in candidate_gaps):
        hold_reasons.add("incomplete-push-cost-unavailable")

    checked, reason_set = _validate_pairs(document, baseline_rows, candidate_rows)
    hold_reasons.update(reason_set)
    valid, pr_seconds, baseline_delivery, candidate_delivery, boundaries = _measurements(
        checked, baseline_rows, candidate_rows, hold_reasons
    )
    candidate_merged_count = sum(1 for row in candidate_rows.values() if row.get("merged"))
    baseline_merged_count = sum(1 for row in baseline_rows.values() if row.get("merged"))
    if candidate_merged_count == 0 or baseline_merged_count == 0:
        hold_reasons.add("zero-merged-observations")

    candidate_pr_median = _median(pr_seconds)
    candidate_delivery_median = _median(candidate_delivery)
    baseline_delivery_median = _median(baseline_delivery)
    delivery_ratio_available = (
        len(candidate_delivery)
        == len(baseline_delivery)
        and len(candidate_delivery) == valid
        and len(set(boundaries)) == 1
    )
    delivery_ratio = (
        _ratio(candidate_delivery_median, baseline_delivery_median)
        if delivery_ratio_available
        else None
    )
    if delivery_ratio is None and candidate_delivery_median is not None:
        hold_reasons.add("unavailable-complete-delivery-ratio")

    candidate_cost = candidate.get("cost_per_merged_pr") or {}
    baseline_cost = baseline.get("cost_per_merged_pr") or {}
    if not sealed:
        candidate_cost = {}
        baseline_cost = {}
    candidate_runner = _finite(candidate_cost.get("runner_minutes"))
    baseline_runner = _finite(baseline_cost.get("runner_minutes"))
    cost_ratio = _ratio(candidate_runner, baseline_runner)
    if cost_ratio is None:
        if candidate.get("sealed") and candidate_runner is None:
            reason = candidate_cost.get("undefined_because") or "unavailable cost"
            hold_reasons.add(f"unavailable-candidate-cost:{reason}")
        if candidate.get("sealed") and baseline.get("sealed") and baseline_runner is None:
            reason = baseline_cost.get("undefined_because") or "unavailable cost"
            hold_reasons.add(f"unavailable-baseline-cost:{reason}")
        hold_reasons.add("unavailable-cost-ratio")

    pr_open_pass = candidate_pr_median is not None and candidate_pr_median <= PR_OPEN_THRESHOLD_SECONDS
    delivery_pass = (
        delivery_ratio is not None
        and delivery_ratio <= COMPLETE_DELIVERY_THRESHOLD_RATIO
    )
    cost_pass = cost_ratio is not None and cost_ratio <= COST_THRESHOLD_RATIO
    threshold_decision = (
        "PASS"
        if pr_open_pass and delivery_pass and cost_pass and hold_reasons == set()
        else "HOLD"
    )
    if candidate_pr_median is not None and candidate_pr_median > PR_OPEN_THRESHOLD_SECONDS:
        hold_reasons.add("pr-open-to-merge-above-900s")
    if delivery_ratio is not None and delivery_ratio > COMPLETE_DELIVERY_THRESHOLD_RATIO:
        hold_reasons.add("complete-delivery-ratio-above-0.70")
    if cost_ratio is not None and cost_ratio > COST_THRESHOLD_RATIO:
        hold_reasons.add("runner-minutes-ratio-above-1.20")
    coverage_unreliable = any(
        reason
        in {
            "fewer-than-five-matched-observations",
            "mixed-timing-boundaries",
            "not-like-for-like-matching",
            "invalid-matched-pair",
            "duplicate-matched-pair",
            "zero-merged-observations",
            "declared-outcomes-incomplete",
            "baseline-accounting-unsealed",
            "candidate-accounting-unsealed",
        }
        or reason.startswith(
            (
                "missing-matched-observation:",
                "stale-revision:",
                "unavailable-matched-observation:",
            )
        )
        for reason in hold_reasons
    )
    if coverage_unreliable:
        delivery_ratio = None
        cost_ratio = None
    if evidence_kind == "shadow":
        decision = "SHADOW_ASSESSMENT"
    elif threshold_decision == "PASS":
        decision = "PASS"
    else:
        decision = "HOLD"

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
            "passes": pr_open_pass,
        },
        "complete_delivery": {
            "boundary": boundaries[0] if len(set(boundaries)) == 1 else None,
            "threshold_ratio": COMPLETE_DELIVERY_THRESHOLD_RATIO,
            "baseline_median_minutes": baseline_delivery_median,
            "candidate_median_minutes": candidate_delivery_median,
            "ratio": delivery_ratio,
            "available": delivery_ratio is not None,
            "passes": delivery_pass,
        },
        "cost_per_merged_pr": {
            "threshold_ratio": COST_THRESHOLD_RATIO,
            "baseline_runner_minutes": baseline_runner,
            "candidate_runner_minutes": candidate_runner,
            "ratio": cost_ratio,
            "available": cost_ratio is not None,
            "passes": cost_pass,
            "charged_runner_minutes": candidate.get("totals", {}).get(
                "rollout_runner_minutes"
            ),
            "rollout_runner_minutes_excluded_for_qualification": (
                candidate.get("totals", {}).get(
                    "one_time_qualification_runner_minutes"
                )
            ),
            "unsuccessful_runner_minutes": candidate.get("totals", {}).get(
                "unsuccessful_runner_minutes"
            ),
            "one_time_qualification_runner_minutes": (
                candidate.get("totals", {}).get(
                    "one_time_qualification_runner_minutes"
                )
            ),
        },
    }


def _load_document(path: Path, label: str) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise Refusal(f"{label} document {path} is not readable JSON: {error}") from error


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="evaluate_pilot.py",
        description=(
            "Evaluate frozen baseline/candidate delivery evidence against "
            "the protected pilot thresholds; never activate anything."
        ),
    )
    parser.add_argument("input", type=Path, help="frozen pilot decision input")
    parser.add_argument("--out", type=Path, help="decision output path")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = _parse_args(argv)
    try:
        document = _load_document(args.input, "pilot input")
        result = evaluate_pilot(document)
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
