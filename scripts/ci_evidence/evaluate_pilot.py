"""Evaluate frozen matched pilot evidence against actual-landing gates."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from datetime import datetime
from pathlib import Path

REPORT_SCHEMA = "ergane.ci-evidence.delivery/1"
MATCHES_SCHEMA = "ergane.ci-evidence.pilot_matches/1"
DECISION_SCHEMA = "ergane.ci-evidence.pilot-decision/1"
VALID_BOUNDARIES = {
    "implementation_return_to_merged_at",
    "verification_start_proxy",
}
REFUSAL_EXIT = 2


class Refusal(Exception):
    """Input that cannot be interpreted without inventing evidence."""


def _number(value, label: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise Refusal(f"{label} must be a number")
    number = float(value)
    if not math.isfinite(number):
        raise Refusal(f"{label} must be finite")
    return number


def _load_document(path: Path, label: str) -> dict:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise Refusal(f"{label} document {path} does not exist") from error
    except json.JSONDecodeError as error:
        raise Refusal(f"{label} document {path} is not valid JSON: {error}") from error
    if not isinstance(document, dict):
        raise Refusal(f"{label} document {path} must be an object")
    return document


def _report_row_index(report: dict, label: str) -> tuple[dict[int, dict], dict[str, list[str]]]:
    rows: dict[int, dict] = {}
    duplicate_reasons: list[str] = []
    for row in report["prs"]:
        try:
            pr_number = int(row["pr"])
        except (KeyError, TypeError, ValueError) as error:
            raise Refusal(f"{label} report has an invalid PR row") from error
        if pr_number in rows:
            duplicate_reasons.append(f"coverage:duplicate-pr:{label}:pr={pr_number}")
        rows[pr_number] = row
    return rows, duplicate_reasons


def _interval_seconds(interval: dict, label: str) -> tuple[float | None, str | None]:
    if interval is None:
        return None, f"coverage:missing-interval:{label}"
    if not isinstance(interval, dict):
        raise Refusal(f"{label} interval must be an object or null")
    minutes = _number(interval.get("minutes"), f"{label} interval minutes")
    if minutes is None or minutes < 0:
        return None, f"coverage:malformed-interval:{label}"
    endpoints = interval.get("from"), interval.get("to")
    if any(not isinstance(endpoint, str) for endpoint in endpoints):
        raise Refusal(f"{label} interval endpoints must be ISO-8601 strings")
    try:
        start = datetime.fromisoformat(endpoints[0].replace("Z", "+00:00"))
        end = datetime.fromisoformat(endpoints[1].replace("Z", "+00:00"))
    except ValueError as error:
        raise Refusal(f"{label} interval endpoint is not valid: {error}") from error
    actual = (end - start).total_seconds()
    expected_minutes = round(actual / 60.0, 6)
    if actual < 0 or not math.isclose(
        minutes, expected_minutes, abs_tol=0.000001
    ):
        raise Refusal(f"{label} interval minutes contradict its endpoints")
    return round(actual, 6), None


def _validate_report(report: dict, label: str) -> None:
    if report.get("schema") != REPORT_SCHEMA:
        raise Refusal(f"{label} report schema {report.get('schema')!r} is not {REPORT_SCHEMA!r}")
    for section in ("prs", "totals", "one_time_qualification"):
        if not isinstance(report.get(section), (dict, list)):
            raise Refusal(f"{label} report lacks {section}")
    if not isinstance(report.get("sealed"), bool):
        raise Refusal(f"{label} report lacks a boolean seal")


def _validate_matches(matches: dict) -> tuple[list[dict], set[str]]:
    if matches.get("schema") != MATCHES_SCHEMA:
        raise Refusal(
            f"matching manifest schema {matches.get('schema')!r} "
            f"is not {MATCHES_SCHEMA!r}"
        )
    pairs = matches.get("pairs")
    if not isinstance(pairs, list):
        raise Refusal("matching manifest pairs must be a list")
    rules = matches.get("matching_rules") or {}
    if rules.get("one_to_one") is not True:
        raise Refusal("the pilot match declaration requires one_to_one=true")
    if rules.get("successful_landings_only") is not True:
        raise Refusal(
            "the pilot match declaration requires successful_landings_only=true"
        )
    normalized: list[dict] = []
    for pair in pairs:
        try:
            normalized.append(
                {
                    "label": str(pair["label"]),
                    "baseline_pr": int(pair["baseline_pr"]),
                    "candidate_pr": int(pair["candidate_pr"]),
                    "boundary": pair.get("boundary"),
                }
            )
        except (KeyError, TypeError, ValueError) as error:
            raise Refusal(f"invalid matching pair {pair!r}") from error
        if normalized[-1]["boundary"] not in VALID_BOUNDARIES:
            raise Refusal(
                f"matching pair {normalized[-1]['label']} has an unsupported "
                f"boundary {normalized[-1]['boundary']!r}"
            )
    revisions = matches.get("expected_revisions")
    side_keys = ("baseline", "candidate")
    if not isinstance(revisions, dict) or any(
        not isinstance(revisions.get(side), dict) for side in side_keys
    ):
        raise Refusal("expected_revisions must map baseline and candidate PRs")
    return normalized, set(side_keys)


def _reason_set(values: list[str]) -> list[str]:
    return sorted(set(values))


def evaluate_pilot(
    baseline: dict,
    candidate: dict,
    matches: dict,
    evidence_kind: str,
) -> dict:
    """Return a deterministic PASS/HOLD decision, never a passing fallback."""
    _validate_report(baseline, "baseline")
    _validate_report(candidate, "candidate")
    pairs, sides = _validate_matches(matches)
    baseline_rows, reasons = _report_row_index(baseline, "baseline")
    candidate_rows, duplicate_reasons = _report_row_index(candidate, "candidate")
    reasons.extend(duplicate_reasons)
    if evidence_kind not in {"actual", "shadow", "estimate"}:
        raise Refusal(
            f"evidence kind {evidence_kind!r} must be actual, shadow or estimate"
        )

    boundaries = [pair["boundary"] for pair in pairs]
    if len(set(boundaries)) > 1:
        reasons.append("coverage:mixed-timing-boundaries")

    unsuccessful = matches.get("unsuccessful") or {}
    qualifications = matches.get("one_time_qualification") or {}
    for side, rows, report in (
        ("baseline", baseline_rows, baseline),
        ("candidate", candidate_rows, candidate),
    ):
        expected_failed = unsuccessful.get(side, [])
        expected_qualification = qualifications.get(side, [])
        if not isinstance(expected_failed, list) or not isinstance(
            expected_qualification, list
        ):
            raise Refusal(f"{side} evidence declarations must be PR lists")
        try:
            expected_failed = [int(value) for value in expected_failed]
            expected_qualification = [int(value) for value in expected_qualification]
        except (TypeError, ValueError) as error:
            raise Refusal(f"{side} evidence declarations must be PR numbers") from error
        for pr in sorted(expected_failed):
            row = rows.get(pr)
            if row is None:
                reasons.append(f"coverage:omitted-unsuccessful:{side}:pr={pr}")
            elif row.get("merged") is not False:
                reasons.append(f"coverage:not-unsuccessful:{side}:pr={pr}")
        qualification_rows = {
            int(row["pr"]) for row in report["one_time_qualification"]["prs"]
        }
        for pr in sorted(expected_qualification):
            if pr not in qualification_rows:
                reasons.append(
                    f"coverage:misclassified-qualification:{side}:pr={pr}"
                )
        for row in report["prs"]:
            if row.get("merged") is True:
                continue
            try:
                pr = int(row["pr"])
            except (KeyError, TypeError, ValueError):
                continue
            if pr not in expected_failed and pr not in expected_qualification:
                reasons.append(
                    f"coverage:omitted-unsuccessful:{side}:pr={pr}"
                )
        for report_side, report in (("baseline", baseline), ("candidate", candidate)):
            if report.get("sealed") is not True:
                for gap in report["gaps"]:
                    reasons.append(f"coverage:unsealed-report:{report_side}:{gap}")

    valid_pairs: list[dict] = []
    seen = {"baseline": set(), "candidate": set()}
    for pair in pairs:
        side_prs = {
            "baseline": pair["baseline_pr"],
            "candidate": pair["candidate_pr"],
        }
        valid = True
        for side in sides:
            pr = side_prs[side]
            if pr in seen[side]:
                reasons.append(f"coverage:reused-observation:{side}:pr={pr}")
                valid = False
            seen[side].add(pr)
            row = (baseline_rows if side == "baseline" else candidate_rows).get(pr)
            expected = matches["expected_revisions"][side].get(str(pr))
            if expected is None or not isinstance(expected, str):
                reasons.append(f"coverage:missing-expected-revision:{side}:pr={pr}")
                valid = False
            if row is None:
                reasons.append(f"coverage:unavailable-observation:{side}:pr={pr}")
                valid = False
                continue
            actual = row.get("head_sha")
            if actual is None:
                reasons.append(f"coverage:missing-source-revision:{side}:pr={pr}")
                valid = False
            elif actual != expected:
                reasons.append(
                    f"coverage:stale-expected-revision:{side}:pr={pr}:"
                    f"expected={expected}:actual={actual}"
                )
                valid = False
            if row.get("merged") is not True:
                reasons.append(f"coverage:not-successful-landing:{side}:pr={pr}")
                valid = False
            boundary = pair["boundary"]
            _, reason = _interval_seconds(
                row["intervals"].get(boundary),
                f"{side}:pr={pr}:boundary={boundary}",
            )
            if reason:
                reasons.append(reason)
                valid = False
        _, pr_reason = _interval_seconds(
            candidate_rows.get(pair["candidate_pr"], {}).get("intervals", {}).get(
                "pr_to_merge"
            ),
            f"candidate:pr={pair['candidate_pr']}:boundary=pr_to_merge",
        )
        if pr_reason:
            reasons.append(pr_reason)
            valid = False
        if valid:
            valid_pairs.append(pair)

    pr_seconds = []
    delivery_pairs = []
    if not ({"coverage:mixed-timing-boundaries"} & set(reasons)):
        for pair in valid_pairs:
            candidate_row = candidate_rows[pair["candidate_pr"]]
            baseline_row = baseline_rows[pair["baseline_pr"]]
            candidate_pr, _ = _interval_seconds(
                candidate_row["intervals"].get("pr_to_merge"),
                f"candidate:pr={pair['candidate_pr']}:boundary=pr_to_merge",
            )
            if candidate_pr is None:
                continue
            pr_seconds.append(candidate_pr)
            boundary = pair["boundary"]
            baseline_delivery, _ = _interval_seconds(
                baseline_row["intervals"].get(boundary),
                f"baseline:pr={pair['baseline_pr']}:boundary={boundary}",
            )
            candidate_delivery, _ = _interval_seconds(
                candidate_row["intervals"].get(boundary),
                f"candidate:pr={pair['candidate_pr']}:boundary={boundary}",
            )
            if baseline_delivery is None or candidate_delivery is None:
                continue
            delivery_pairs.append((baseline_delivery, candidate_delivery))

    cohort_complete = len(valid_pairs) == len(pairs)
    if not cohort_complete:
        pr_seconds.clear()
        delivery_pairs.clear()
    pr_median = statistics.median(pr_seconds) if pr_seconds else None
    baseline_median = (
        statistics.median(value for value, _ in delivery_pairs)
        if delivery_pairs
        else None
    )
    delivery_median = (
        statistics.median(value for _, value in delivery_pairs)
        if delivery_pairs
        else None
    )
    delivery_ratio = (
        delivery_median / baseline_median
        if delivery_median is not None and baseline_median
        else None
    )

    cost_reports = {}
    for side, report in (("baseline", baseline), ("candidate", candidate)):
        totals = report["totals"]
        cost_reports[side] = {
            "rollout_runner_minutes": totals["rollout_runner_minutes"],
            "unsuccessful_runner_minutes": totals["unsuccessful_runner_minutes"],
            "shared_runner_minutes": totals["shared_runner_minutes"],
            "one_time_qualification_runner_minutes": totals[
                "one_time_qualification_runner_minutes"
            ],
            "cost_per_merged_pr": report["cost_per_merged_pr"],
        }
    baseline_cost = baseline["cost_per_merged_pr"]
    candidate_cost = candidate["cost_per_merged_pr"]
    base_minutes = None if baseline_cost is None else _number(
        baseline_cost["runner_minutes"], "baseline runner minutes"
    )
    candidate_minutes = None if candidate_cost is None else _number(
        candidate_cost["runner_minutes"], "candidate runner minutes"
    )
    cost_ratio = (
        candidate_minutes / base_minutes
        if candidate_minutes is not None and base_minutes
        else None
    )
    if not cohort_complete or "coverage:mixed-timing-boundaries" in reasons:
        delivery_ratio = None
        cost_ratio = None
    if any(report["gaps"] for report in (baseline, candidate)):
        cost_ratio = None
    metrics = {
        "pr_open_to_merged_at": {"median_seconds": pr_median, "unit": "seconds"},
        "complete_delivery": {
            "baseline_median_seconds": baseline_median,
            "candidate_median_seconds": delivery_median,
            "ratio": delivery_ratio,
            "boundary": "matched",
        },
        "runner_minutes_per_merged_pr": {
            "baseline_minutes": base_minutes,
            "candidate_minutes": candidate_minutes,
            "ratio": cost_ratio,
        },
    }
    threshold_specs = [
        ("pr_open_to_merged_at", pr_median, 900.0, "median_seconds <= 900"),
        ("complete_delivery", delivery_ratio, 0.70, "ratio <= 0.70"),
        ("runner_minutes_per_merged_pr", cost_ratio, 1.20, "ratio <= 1.20"),
    ]
    thresholds = []
    missing_metrics = any(value is None for value in (pr_median, delivery_ratio, cost_ratio)) or len(valid_pairs) < 5
    for metric, observed, limit, comparison in threshold_specs:
        state = "UNAVAILABLE" if observed is None else (
            "PASS" if observed <= limit else "FAIL"
        )
        if evidence_kind != "actual":
            state = "PLAUSIBLE" if state in {"PASS"} else (
                "NOT_PROVEN" if state in {"FAIL", "UNAVAILABLE"} else state
            )
        thresholds.append(
            {
                "metric": metric,
                "observed": observed,
                "limit": limit,
                "comparison": comparison,
                "state": state,
            }
        )
    required = 5
    if len(valid_pairs) < required:
        reasons.append(
            f"coverage:insufficient-valid-pairs:observed={len(valid_pairs)}:required={required}"
        )
    if evidence_kind != "actual":
        reasons.append(f"coverage:evidence-kind:{evidence_kind}")
    all_complete = (
        len(valid_pairs) >= required
        and not missing_metrics
        and evidence_kind == "actual"
        and all(item["state"] == "PASS" for item in thresholds)
        and all(
            report["gaps"] == [] and report["sealed"] is True
            for report in (baseline, candidate)
        )
        and not reasons
    )
    reasons = _reason_set(reasons)
    return {
        "schema": DECISION_SCHEMA,
        "decision": "PASS" if all_complete else "HOLD",
        "mode": "actual_landing" if evidence_kind == "actual" else "plausibility_only",
        "evidence_kind": evidence_kind,
        "coverage": {
            "required": required,
            "observed": len(valid_pairs),
            "valid_pairs": len(valid_pairs),
            "evidence_kind": evidence_kind,
            "reasons": reasons,
        },
        "thresholds": thresholds,
        "metrics": metrics,
        "cost_detail": {
            "baseline": cost_reports["baseline"],
            "candidate": cost_reports["candidate"],
        },
    }


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--matches", required=True)
    parser.add_argument("--evidence-kind", required=True, choices=("actual", "shadow", "estimate"))
    parser.add_argument("--out")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = _parse_args(argv)
    try:
        baseline = _load_document(Path(args.baseline), "baseline")
        candidate = _load_document(Path(args.candidate), "candidate")
        matches = _load_document(Path(args.matches), "matching")
        decision = evaluate_pilot(baseline, candidate, matches, args.evidence_kind)
    except Refusal as error:
        print(f"refusal: {error}", file=sys.stderr)
        return REFUSAL_EXIT
    body = json.dumps(decision, sort_keys=True, indent=2) + "\n"
    if args.out:
        Path(args.out).write_text(body, encoding="utf-8")
    else:
        print(body, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
