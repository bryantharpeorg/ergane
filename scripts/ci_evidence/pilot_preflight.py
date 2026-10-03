"""Validate bounded pilot authority and offline failure-containment fixtures.

This module rehearses authority and safety transitions only.  It never activates
a workflow, submits a merge, or performs a rollback; those actions require the
Operator and the normal protected controls described in the runbook.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

AUTHORITY_SCHEMA = "ergane.ci-evidence.pilot-authority/1"
RESULT_SCHEMA = "ergane.ci-evidence.pilot-result/1"
OBSERVATION_SCHEMA = "ergane.ci-evidence.pilot-observation/1"
DECISION_SCHEMA = "ergane.ci-evidence.pilot-decision/1"
AUTHORITY_RESULT_SCHEMA = "ergane.ci-evidence.pilot-authority-result/1"
SUMMARY_SCHEMA = "ergane.ci-evidence.pilot-summary/1"
REFUSAL_EXIT = 2
NO_AUTOMATIC_ACTIONS = {
    "bypass_protection": False,
    "retry_unchanged": False,
    "requeue_unchanged": False,
}


class Refusal(Exception):
    """A pilot declaration cannot be honored without inventing authority."""


def _utc(value: Any, label: str) -> datetime:
    if not isinstance(value, str):
        raise Refusal(f"{label} must be an ISO-8601 string")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise Refusal(f"{label} is not a valid ISO-8601 instant: {error}") from error
    if parsed.tzinfo is None:
        raise Refusal(f"{label} must carry a UTC offset")
    return parsed.astimezone(timezone.utc)


def _digest(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value.lower())
    ):
        raise Refusal(f"{label} must be a lowercase SHA-256 digest")
    return value.lower()


def _object(value: Any, label: str) -> dict:
    if not isinstance(value, dict):
        raise Refusal(f"{label} must be an object")
    return value


def _boolean(value: Any, label: str) -> bool:
    if value is not True:
        raise Refusal(f"{label} must be true")
    return True


def _validate_authority(packet: Any) -> dict:
    packet = _object(packet, "pilot authority")
    if packet.get("schema") != AUTHORITY_SCHEMA:
        raise Refusal(
            f"pilot authority schema {packet.get('schema')!r} is not {AUTHORITY_SCHEMA!r}"
        )
    for field in (
        "target",
        "changes",
        "separate_operator_approval",
        "protection_snapshot",
        "cohort",
        "observation_limit",
        "stop_conditions",
        "expires_at",
    ):
        if field not in packet:
            raise Refusal(f"pilot authority requires {field}")

    target = _object(packet["target"], "pilot target")
    for field in ("repository", "landing_branch"):
        if not isinstance(target.get(field), str) or not target[field].strip():
            raise Refusal(f"pilot target requires an exact {field}")
    _boolean(target.get("protected"), "pilot target protected")

    changes = _object(packet["changes"], "pilot changes")
    for field in ("baseline_sha256", "candidate_sha256", "rollback_sha256"):
        _digest(changes.get(field), f"pilot {field}")

    approval = _object(packet["separate_operator_approval"], "separate Operator approval")
    for field in ("status", "approver", "expires_at"):
        if field not in approval:
            raise Refusal(f"separate Operator approval requires {field}")
    if approval["status"] != "approved":
        raise Refusal("separate Operator approval is missing or stale")
    if not isinstance(approval["approver"], str) or not approval["approver"].strip():
        raise Refusal("separate Operator approval requires an approver identity")
    _utc(approval["expires_at"], "Operator approval expiry")

    protection = _object(packet["protection_snapshot"], "protection snapshot")
    _digest(protection.get("workflow_sha256"), "protection workflow_sha256")
    if protection.get("required_check") != "test":
        raise Refusal("protection snapshot must retain the test required check")
    _boolean(
        protection.get("serial_push_protection"),
        "protection snapshot serial_push_protection",
    )

    cohort = _object(packet["cohort"], "pilot cohort")
    if not isinstance(cohort.get("label"), str) or not cohort["label"].strip():
        raise Refusal("pilot cohort requires an exact frozen label")
    pairs = cohort.get("pairs")
    if not isinstance(pairs, list) or len(pairs) < 5:
        raise Refusal("pilot cohort requires at least five frozen pairs")
    labels: set[str] = set()
    baseline_identities: set[int] = set()
    candidate_identities: set[int] = set()
    for pair in pairs:
        pair = _object(pair, "pilot cohort pair")
        label = pair.get("label")
        if not isinstance(label, str) or not label or label in labels:
            raise Refusal("pilot cohort pair labels must be unique")
        labels.add(label)
        try:
            baseline_pr = int(pair["baseline_pr"])
            candidate_pr = int(pair["candidate_pr"])
        except (KeyError, TypeError, ValueError) as error:
            raise Refusal("pilot cohort pairs require numeric PR identities") from error
        for side, identity, seen in (
            ("baseline", baseline_pr, baseline_identities),
            ("candidate", candidate_pr, candidate_identities),
        ):
            if identity in seen or identity in baseline_identities | candidate_identities:
                raise Refusal(f"pilot cohort {side} PR identities must be one-to-one")
            seen.add(identity)

    matching_rules = _object(cohort.get("matching_rules"), "pilot matching rules")
    _boolean(matching_rules.get("one_to_one"), "pilot matching one_to_one")
    _boolean(
        matching_rules.get("successful_landings_only"),
        "pilot matching successful_landings_only",
    )

    limits = _object(packet["observation_limit"], "pilot observation limit")
    minimum = limits.get("min_successful_pairs")
    maximum = limits.get("max_attempts")
    queue_seconds = limits.get("max_queue_response_seconds")
    if not isinstance(minimum, int) or isinstance(minimum, bool) or minimum < 5:
        raise Refusal("pilot observation minimum must be at least five")
    if not isinstance(maximum, int) or isinstance(maximum, bool) or maximum < 1:
        raise Refusal("pilot maximum attempts must be a finite positive number")
    if not isinstance(queue_seconds, int) or isinstance(queue_seconds, bool) or queue_seconds < 1:
        raise Refusal("pilot queue response limit must be a finite positive number")

    conditions = _object(packet["stop_conditions"], "pilot stop conditions")
    for field in (
        "aggregate_must_be_truthful",
        "coverage_must_not_be_reduced",
        "revision_must_match",
    ):
        _boolean(conditions.get(field), f"pilot stop condition {field}")
    if conditions.get("queue_response_seconds") != queue_seconds:
        raise Refusal("pilot queue stop and observation limit disagree")
    if approval["expires_at"] != packet["expires_at"]:
        raise Refusal("Operator approval and pilot expiry disagree")
    return packet


def authorize(packet: Any, now: Any) -> dict:
    """Authorize a separately approved packet, or refuse without fallback."""
    packet = _validate_authority(packet)
    expires = _utc(packet["expires_at"], "pilot expiry")
    current = _utc(now, "preflight now")
    if expires < current:
        raise Refusal("pilot approval is expired")
    return {
        "schema": AUTHORITY_RESULT_SCHEMA,
        "status": "AUTHORIZED",
        "target": packet["target"],
        "changes": packet["changes"],
        "cohort": packet["cohort"],
        "observation_limit": packet["observation_limit"],
        "expires_at": packet["expires_at"],
    }


def _summary(status: str, safety_failures: list[str], admission: str, actions: list[str], rollback_sha: str, evidence_paths=None, operator_action=None) -> dict:
    summary = {
        "schema": SUMMARY_SCHEMA,
        "status": status,
        "safety_failures": safety_failures,
        "admission": admission,
        "actions": actions,
        "automatic": dict(NO_AUTOMATIC_ACTIONS),
        "rollback": {
            "mode": "normal_protected_change",
            "sha256": rollback_sha,
        },
    }
    if evidence_paths is not None:
        summary["evidence"] = {
            "preserved": True,
            "paths": evidence_paths,
        }
    if operator_action is not None:
        summary["operator_action"] = operator_action
    return summary


def evaluate_speculative_merge(packet: Any, merge_group_result: Any, now: str) -> dict:
    """Require a merge-group result at the packet's exact speculative revision."""
    authority = authorize(packet, now)
    if merge_group_result is None:
        raise Refusal("a pilot PR-head result cannot substitute for merge-group evidence")
    result = _object(merge_group_result, "merge-group result")
    if result.get("schema") != RESULT_SCHEMA:
        raise Refusal(
            f"merge-group result schema {result.get('schema')!r} is not {RESULT_SCHEMA!r}"
        )
    if result.get("event") == "pull_request" or merge_group_result is None:
        raise Refusal("a pilot PR-head result cannot substitute for merge-group evidence")
    if result.get("event") != "merge_group":
        raise Refusal("a pilot speculative merge requires the merge_group event")
    changes = authority["changes"]
    if _digest(result.get("base_sha256"), "observed base_sha256") != changes["baseline_sha256"]:
        raise Refusal("observed base revision does not match the approved pilot packet")
    if _digest(
        result.get("candidate_sha256"), "observed candidate_sha256"
    ) != changes["candidate_sha256"]:
        raise Refusal("declared candidate revision does not match the approved pilot packet")
    if _digest(
        result.get("observed_candidate_sha256"), "observed speculative revision"
    ) != changes["candidate_sha256"]:
        raise Refusal("observed speculative merge revision drifts from the approved packet")
    exit_code = result.get("exit_code")
    if not isinstance(exit_code, int) or isinstance(exit_code, bool):
        raise Refusal("merge-group exit_code must be a number")
    if exit_code == 0:
        return _summary(
            "PASS",
            [],
            "OPEN",
            ["collect_window_evidence"],
            changes["rollback_sha256"],
            [],
        )
    return _summary(
        "SAFETY_STOP",
        ["speculative_merge:failed"],
        "STOPPED",
        [
            "stop_new_pilot_admission",
            "prepare_rollback_under_normal_protection",
        ],
        changes["rollback_sha256"],
        [],
        "RESTORE_SERIAL_VERIFICATION",
    )


def contain_failure(packet: dict, observation: Any) -> dict:
    """Translate a failure observation into bounded safety actions only."""
    authority = _validate_authority(packet)
    result = _object(observation, "pilot observation")
    if result.get("schema") != OBSERVATION_SCHEMA:
        raise Refusal(
            f"pilot observation schema {result.get('schema')!r} "
            f"is not {OBSERVATION_SCHEMA!r}"
        )
    failures: list[str] = []
    changes = authority["changes"]
    observed = result.get("observed_candidate_sha256")
    if _digest(result.get("candidate_sha256"), "pilot candidate_sha256") != changes["candidate_sha256"]:
        failures.append("revision:packet-drift")
    if observed != changes["candidate_sha256"]:
        failures.append("revision:wrong")
    elif _digest(observed, "observed candidate_sha256") is None:
        failures.append("revision:malformed")
    collector = _object(result.get("collector_artifact"), "collector artifact")
    if collector.get("present") is not True:
        failures.append("collector:missing")
    aggregate = _object(result.get("aggregate_result"), "aggregate result")
    if aggregate.get("status") == "success" and aggregate.get("tests_executed") is not True:
        failures.append("aggregate:false-green")
    if aggregate.get("status") != "success":
        failures.append("aggregate:not-success")
    if result.get("coverage_maintained") is not True:
        failures.append("coverage:reduced")
    try:
        queue_seconds = int(result["queue_response_seconds"])
    except (KeyError, TypeError, ValueError) as error:
        raise Refusal("pilot queue_response_seconds must be a number") from error
    limit = authority["observation_limit"]["max_queue_response_seconds"]
    if queue_seconds > limit:
        failures.append(f"queue:over-{limit // 60}-minutes")
    if result.get("pr_head_attempted") is True:
        failures.append("evidence:pr-head-not-merge-group")
    evidence_paths = result.get("evidence_paths")
    if not isinstance(evidence_paths, list) or not all(
        isinstance(path, str) and path.strip() for path in evidence_paths
    ):
        failures.append("evidence:missing")
        evidence_paths = []
    failure_paths = list(evidence_paths)
    rollback_sha = changes["rollback_sha256"]
    if failures:
        return _summary(
            "SAFETY_STOP",
            failures,
            "STOPPED",
            [
                "stop_new_pilot_admission",
                "prepare_rollback_under_normal_protection",
            ],
            rollback_sha,
            failure_paths,
            "RESTORE_SERIAL_VERIFICATION",
        )
    return _summary("PASS", [], "OPEN", ["continue_bounded_observation"], rollback_sha, evidence_paths)


def evaluate_window(packet: Any, decision: Any, evidence: Any, now: str) -> dict:
    """Evaluate a window decision and return only the next bounded transition."""
    authority = authorize(packet, now)
    changes = authority["changes"]
    rollback_sha = changes["rollback_sha256"]
    hold = _summary(
        "HOLD",
        [],
        "STOPPED",
        ["stop_new_pilot_admission"],
        rollback_sha,
        [],
        "RESTORE_SERIAL_VERIFICATION",
    )

    document = _object(decision, "window decision")
    if (
        document.get("schema") != DECISION_SCHEMA
        or document.get("evidence_kind") != "actual"
        or document.get("decision") not in {"PASS", "HOLD"}
    ):
        return dict(hold, safety_failures=["evidence:invalid-or-missing"])
    if document["decision"] == "HOLD":
        return dict(hold, safety_failures=["decision:HOLD"])
    coverage = _object(document.get("coverage"), "window coverage")
    observed = coverage.get("observed")
    expected_pairs = len(authority["cohort"]["pairs"])
    if observed != expected_pairs:
        return dict(
            hold,
            safety_failures=[f"coverage:observed={observed}:expected={expected_pairs}"],
        )
    thresholds = document.get("thresholds")
    if not isinstance(thresholds, list) or not thresholds or not all(
        isinstance(threshold, dict) and threshold.get("state") == "PASS"
        for threshold in thresholds
    ):
        return dict(hold, safety_failures=["thresholds:not-met"])

    if not isinstance(evidence, dict):
        return dict(hold, safety_failures=["evidence:missing"])
    reports = evidence.get("reports_sha256")
    if not isinstance(reports, dict):
        return dict(hold, safety_failures=["evidence:missing"])
    required_hashes = {"baseline", "candidate", "matches", "decision"}
    if not required_hashes.issubset(reports) or any(
        _digest(reports[key], f"window evidence {key}_sha256") is None for key in required_hashes
    ):
        return dict(hold, safety_failures=["evidence:missing"])
    return {
        "schema": SUMMARY_SCHEMA,
        "status": "KEEP_ACTIVE_REQUESTED",
        "operator_action": "KEEP_ACTIVE_DECISION_REQUIRED",
        "next_window_status": "UNAUTHORIZED_WITHOUT_NEW_APPROVAL",
        "prohibited": ["automatic_renewal", "promote", "publish", "tag"],
        "rollback": {
            "mode": "normal_protected_change",
            "sha256": rollback_sha,
        },
        "automatic": dict(NO_AUTOMATIC_ACTIONS),
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    authorize_parser = commands.add_parser("authorize")
    authorize_parser.add_argument("--packet", required=True)
    authorize_parser.add_argument("--now", required=True)
    integration = commands.add_parser("integration")
    integration.add_argument("--packet", required=True)
    integration.add_argument("--merge-group-result", required=True)
    integration.add_argument("--now", required=True)
    containment = commands.add_parser("containment")
    containment.add_argument("--packet", required=True)
    containment.add_argument("--observation", required=True)
    observation = commands.add_parser("observation")
    observation.add_argument("--packet", required=True)
    observation.add_argument("--decision", required=True)
    observation.add_argument("--evidence", required=True)
    observation.add_argument("--now", required=True)
    return parser


def _read_json(path: str, label: str) -> dict:
    try:
        document = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise Refusal(f"cannot read {label} {path}: {error}") from error
    if not isinstance(document, dict):
        raise Refusal(f"{label} {path} is not a JSON object")
    return document


def _emit(value: dict) -> int:
    print(json.dumps(value, sort_keys=True, indent=2))
    return 0


def main(argv=None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "authorize":
            return _emit(authorize(_read_json(args.packet, "pilot packet"), args.now))
        if args.command == "integration":
            return _emit(
                evaluate_speculative_merge(
                    _read_json(args.packet, "pilot packet"),
                    _read_json(args.merge_group_result, "merge-group result"),
                    args.now,
                )
            )
        if args.command == "containment":
            return _emit(
                contain_failure(
                    _validate_authority(_read_json(args.packet, "pilot packet")),
                    _read_json(args.observation, "failure observation"),
                )
            )
        return _emit(
            evaluate_window(
                _read_json(args.packet, "pilot packet"),
                _read_json(args.decision, "window decision"),
                _read_json(args.evidence, "window evidence"),
                args.now,
            )
        )
    except Refusal as error:
        print(f"refusal: {error}", file=sys.stderr)
        return REFUSAL_EXIT


if __name__ == "__main__":
    raise SystemExit(main())
