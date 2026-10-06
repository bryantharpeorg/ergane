"""Validate bounded pilot authority and offline containment transitions."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from scripts.ci_evidence import evaluate_pilot
from scripts.ci_evidence import partition
from scripts.ci_evidence import prepare_activation


AUTHORITY_SCHEMA = "ergane.ci-evidence.pilot-authority/1"
PARALLEL_AUTHORITY_SCHEMA = "ergane.ci-evidence.pilot-authority/2"
RESULT_SCHEMA = "ergane.ci-evidence.pilot-result/1"
OBSERVATION_SCHEMA = "ergane.ci-evidence.pilot-observation/1"
DECISION_SCHEMA = "ergane.ci-evidence.pilot-decision/1"
WINDOW_EVIDENCE_SCHEMA = "ergane.ci-evidence.pilot-window-evidence/1"
AUTHORITY_RESULT_SCHEMA = "ergane.ci-evidence.pilot-authority-result/1"
SUMMARY_SCHEMA = "ergane.ci-evidence.pilot-summary/1"
QUEUE_LIMIT_SECONDS = 3600
REFUSAL_EXIT = 2
NO_AUTOMATIC_ACTIONS = {
    "bypass_protection": False,
    "retry_unchanged": False,
    "requeue_unchanged": False,
}
REVIEW_AUTHORITY = {
    "automatic_application": False,
    "execution_authorized": False,
    "live_file_edited": False,
    "live_rule_edited": False,
    "pilot_authorized": False,
}
REPO_ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = REPO_ROOT / "ergane.yaml"


class Refusal(Exception):
    """A pilot declaration cannot be honored without inventing authority."""


class ReviewBindingError(Refusal):
    """An approved declaration does not identify the inert review artifact."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _object(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise Refusal(f"{label} must be an object")
    return value


def _fields(
    value: Any,
    required: set[str],
    label: str,
    optional: set[str] | None = None,
) -> dict[str, Any]:
    document = _object(value, label)
    optional = optional or set()
    missing = required - document.keys()
    unknown = document.keys() - required - optional
    if missing:
        raise Refusal(f"{label} requires {sorted(missing)}")
    if unknown:
        raise Refusal(f"{label} has unexpected fields {sorted(unknown)}")
    try:
        return partition._closed(document, required, optional, label)
    except partition.PartitionError as error:
        raise Refusal(str(error)) from error


def _string(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise Refusal(f"{label} must be a nonempty string")
    return value


def _boolean(value: Any, label: str) -> bool:
    if value is not True:
        raise Refusal(f"{label} must be true")
    return True


def _integer(value: Any, label: str, minimum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise Refusal(f"{label} must be an integer")
    if minimum is not None and value < minimum:
        raise Refusal(f"{label} must be at least {minimum}")
    return value


def _digest(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise Refusal(f"{label} must be a lowercase SHA-256 digest")
    return value


def _utc(value: Any, label: str) -> datetime:
    if not isinstance(value, str):
        raise Refusal(f"{label} must be an ISO-8601 string")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise Refusal(f"{label} is not a valid ISO-8601 instant") from error
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise Refusal(f"{label} must carry a UTC offset")
    if parsed.utcoffset().total_seconds() != 0:
        raise Refusal(f"{label} must be UTC")
    return parsed.astimezone(timezone.utc)


def _path_string(value: Any, label: str) -> str:
    path_text = _string(value, label)
    if "\x00" in path_text or "\\" in path_text:
        raise Refusal(f"{label} must be a safe path")
    path = Path(path_text)
    if path.is_absolute() or ".." in path.parts:
        raise Refusal(f"{label} must be a safe relative path")
    return path_text


def _bounded_path(value: Any, label: str) -> str:
    path_text = _string(value, label)
    if "\x00" in path_text:
        raise Refusal(f"{label} must be a safe path")
    path = Path(path_text)
    try:
        partition._no_symlinks(path)
    except partition.PartitionError as error:
        raise Refusal(str(error)) from error
    return path_text


def read_document(path: Path | str, label: str, inputs: partition._Inputs | None = None) -> Any:
    _, document = read_document_bytes(path, label, inputs)
    return document


def read_document_bytes(
    path: Path | str, label: str, inputs: partition._Inputs | None = None
) -> tuple[bytes, Any]:
    path = Path(path)
    try:
        raw = inputs.read(path, label) if inputs is not None else partition._read_bytes(path, label)
        return raw, partition._decode_json(raw, label)
    except partition.PartitionError as error:
        raise Refusal(str(error)) from error


def _try_read_document(
    path: Path | str, label: str, inputs: partition._Inputs
) -> Any:
    _, document = _try_read_document_bytes(path, label, inputs)
    return document


def _try_read_document_bytes(
    path: Path | str, label: str, inputs: partition._Inputs
) -> tuple[bytes | None, Any]:
    if path is None:
        return None, None
    candidate = Path(path)
    try:
        return read_document_bytes(candidate, label, inputs)
    except Refusal:
        if not candidate.exists() and not candidate.is_symlink():
            return None, None
        raise


def _unavailable_document_bytes(
    path: Path | str | None, label: str, inputs: partition._Inputs
) -> tuple[bytes | None, Any]:
    if path is None:
        return None, None
    try:
        return read_document_bytes(path, label, inputs)
    except Refusal:
        return None, None


def _declared_landing_branch() -> str:
    try:
        raw = partition._read_bytes(MANIFEST_PATH, "ergane manifest")
        manifest = yaml.safe_load(raw)
    except yaml.YAMLError as error:
        raise Refusal(f"ergane manifest is not valid YAML: {error}") from error
    if not isinstance(manifest, dict):
        raise Refusal("ergane manifest must declare landing_branch")
    landing_branch = manifest.get("landing_branch")
    if not isinstance(landing_branch, str) or not landing_branch:
        raise Refusal("ergane manifest must declare landing_branch")
    return landing_branch


def _validate_authority(packet: Any) -> dict[str, Any]:
    packet = _fields(
        packet,
        {
            "schema",
            "target",
            "changes",
            "separate_operator_approval",
            "protection_snapshot",
            "cohort",
            "observation_limit",
            "activation_review",
            "stop_conditions",
            "expires_at",
        },
        "pilot authority",
    )
    if packet["schema"] not in (AUTHORITY_SCHEMA, PARALLEL_AUTHORITY_SCHEMA):
        raise Refusal(
            f"pilot authority schema {packet['schema']!r} is not {AUTHORITY_SCHEMA!r}"
        )

    target = _fields(
        packet["target"],
        {"repository", "landing_branch", "protected"},
        "pilot target",
    )
    _string(target["repository"], "pilot target repository")
    _string(target["landing_branch"], "pilot target landing_branch")
    _boolean(target["protected"], "pilot target protected")
    declared_branch = _declared_landing_branch()
    if target["landing_branch"] != declared_branch:
        raise Refusal(
            "pilot target landing_branch must equal the "
            f"manifest-declared landing branch {declared_branch!r}"
        )

    changes = _fields(
        packet["changes"],
        {
            "baseline_sha256",
            "candidate_sha256",
            "rollback_sha256",
            "merge_group_sha256",
        },
        "pilot changes",
    )
    for field in (
        "baseline_sha256",
        "candidate_sha256",
        "rollback_sha256",
        "merge_group_sha256",
    ):
        _digest(changes[field], f"pilot {field}")
    if changes["baseline_sha256"] == changes["candidate_sha256"]:
        raise Refusal("pilot baseline and candidate revisions must differ")
    if changes["rollback_sha256"] == changes["candidate_sha256"]:
        raise Refusal("pilot rollback must not restore the candidate revision")

    approval = _fields(
        packet["separate_operator_approval"],
        {"status", "approver", "expires_at"},
        "separate Operator approval",
    )
    if approval["status"] != "approved":
        raise Refusal("separate Operator approval is missing or stale")
    _string(approval["approver"], "separate Operator approval approver")
    _utc(approval["expires_at"], "separate Operator approval expiry")

    push_protection = ("full_parallel_push_protection" if packet["schema"] == PARALLEL_AUTHORITY_SCHEMA
                       else "serial_push_protection")
    protection = _fields(
        packet["protection_snapshot"],
        {"workflow_sha256", "required_check", push_protection},
        "protection snapshot",
    )
    _digest(protection["workflow_sha256"], "protection workflow_sha256")
    if protection["required_check"] != "test":
        raise Refusal("protection snapshot must retain the test required check")
    _boolean(
        protection[push_protection],
        f"protection snapshot {push_protection}",
    )

    cohort = _fields(
        packet["cohort"], {"label", "pairs", "matching_rules"}, "pilot cohort"
    )
    _string(cohort["label"], "pilot cohort label")
    pairs = cohort["pairs"]
    if not isinstance(pairs, list) or len(pairs) < 5:
        raise Refusal("pilot cohort requires at least five frozen pairs")
    labels: set[str] = set()
    identities: set[int] = set()
    for pair in pairs:
        pair = _fields(pair, {"label", "baseline_pr", "candidate_pr"}, "pilot cohort pair")
        label = _string(pair["label"], "pilot cohort pair label")
        if label in labels:
            raise Refusal("pilot cohort pair labels must be unique")
        labels.add(label)
        baseline_pr = _integer(pair["baseline_pr"], "pilot cohort baseline_pr", 1)
        candidate_pr = _integer(pair["candidate_pr"], "pilot cohort candidate_pr", 1)
        if baseline_pr in identities or candidate_pr in identities:
            raise Refusal("pilot cohort PR identities must be one-to-one")
        identities.update((baseline_pr, candidate_pr))
    matching_rules = _fields(
        cohort["matching_rules"],
        {"one_to_one", "successful_landings_only"},
        "pilot matching rules",
    )
    _boolean(matching_rules["one_to_one"], "pilot matching one_to_one")
    _boolean(
        matching_rules["successful_landings_only"],
        "pilot matching successful_landings_only",
    )

    limits = _fields(
        packet["observation_limit"],
        {"min_successful_pairs", "max_attempts", "max_queue_response_seconds"},
        "pilot observation limit",
    )
    minimum = _integer(
        limits["min_successful_pairs"], "pilot observation minimum", 5
    )
    _integer(limits["max_attempts"], "pilot maximum attempts", 1)
    queue_limit = _integer(
        limits["max_queue_response_seconds"], "pilot queue response limit", 1
    )
    if queue_limit != QUEUE_LIMIT_SECONDS:
        raise Refusal(
            "pilot queue response cannot widen the declared "
            f"{QUEUE_LIMIT_SECONDS}-second allowance"
        )
    if minimum != len(pairs):
        raise Refusal("pilot observation minimum must equal the frozen cohort size")

    review = _fields(
        packet["activation_review"],
        {"path", "review_packet_sha256"},
        "pilot activation review",
    )
    _bounded_path(review["path"], "pilot activation review path")
    _digest(review["review_packet_sha256"], "pilot review packet_sha256")

    conditions = _fields(
        packet["stop_conditions"],
        {
            "aggregate_must_be_truthful",
            "coverage_must_not_be_reduced",
            "revision_must_match",
            "queue_response_seconds",
        },
        "pilot stop conditions",
    )
    for field in (
        "aggregate_must_be_truthful",
        "coverage_must_not_be_reduced",
        "revision_must_match",
    ):
        _boolean(conditions[field], f"pilot stop condition {field}")
    if conditions["queue_response_seconds"] != queue_limit:
        raise Refusal("pilot queue stop and observation limit disagree")

    _utc(packet["expires_at"], "pilot expiry")
    if approval["expires_at"] != packet["expires_at"]:
        raise Refusal("separate Operator approval and pilot expiry disagree")
    return packet


def _review_member(value: Any, label: str) -> dict[str, Any]:
    return _fields(value, {"path", "sha256"}, label)


def _bind_review(
    authority: dict[str, Any], review_packet: Any, review_bytes: Any
) -> dict[str, Any]:
    if review_packet is None or review_bytes is None:
        raise Refusal("activation review is required")
    if not isinstance(review_bytes, bytes):
        raise Refusal("activation review bytes are required")
    try:
        actual_bytes = partition._read_bytes(
            Path(authority["activation_review"]["path"]),
            "activation review packet",
        )
    except partition.PartitionError as error:
        raise Refusal(str(error)) from error
    if actual_bytes != review_bytes:
        raise Refusal("activation review path does not contain the joined bytes")
    try:
        decoded = partition._decode_json(review_bytes, "activation review packet")
    except partition.PartitionError as error:
        raise Refusal(str(error)) from error
    if decoded != review_packet:
        raise Refusal("activation review bytes do not decode to the joined packet")

    review = _fields(
        review_packet,
        {
            "schema",
            "activation_patch",
            "rollback_patch",
            "policy_patches",
            "candidate",
            "policy_owners",
            "baseline",
            "approval",
            "correctness",
            "plausibility",
            "authority",
        },
        "activation review packet",
    )
    if review["schema"] != prepare_activation.PROPOSAL_SCHEMA:
        raise ReviewBindingError(
            "not-inert-proposal",
            "activation review is not an inert proposal",
        )
    if review["authority"] != REVIEW_AUTHORITY:
        raise ReviewBindingError(
            "execution-authority", "activation review grants an unauthorized action"
        )
    successor = review['candidate'].get('verification_contract') == 'full-parallel-237'
    if successor != (authority['schema'] == PARALLEL_AUTHORITY_SCHEMA):
        raise ReviewBindingError('protection-contract-mismatch',
                                'pilot approval and reviewed full parallel policy disagree')
    activation = _review_member(review["activation_patch"], "activation patch")
    rollback = _review_member(review["rollback_patch"], "rollback patch")
    baseline = _fields(
        review["baseline"], {"workflow_sha256", "policy_sha256"}, "review baseline"
    )
    _path_string(activation["path"], "activation patch path")
    _path_string(rollback["path"], "rollback patch path")
    _digest(activation["sha256"], "activation patch sha256")
    _digest(rollback["sha256"], "rollback patch sha256")
    _digest(baseline["workflow_sha256"], "review baseline workflow_sha256")

    expected_hash = _document_hash(review_bytes)
    if authority["activation_review"]["review_packet_sha256"] != expected_hash:
        raise ReviewBindingError(
            "packet-hash-mismatch",
            "activation review packet hash does not match the approved bytes",
        )
    changes = authority["changes"]
    protection = authority["protection_snapshot"]
    if changes["baseline_sha256"] != baseline["workflow_sha256"]:
        raise ReviewBindingError(
            "baseline-mismatch",
            "baseline revision does not match the activation review",
        )
    if protection["workflow_sha256"] != baseline["workflow_sha256"]:
        raise ReviewBindingError(
            "protection-mismatch",
            "protection snapshot does not match the reviewed serial workflow",
        )
    if changes["candidate_sha256"] != activation["sha256"]:
        raise ReviewBindingError(
            "candidate-mismatch",
            "candidate revision does not match the activation review",
        )
    if changes["rollback_sha256"] != rollback["sha256"]:
        raise ReviewBindingError(
            "rollback-mismatch",
            "rollback revision does not match the activation review",
        )
    return review


def authorize(
    packet: Any,
    now: str,
    review_packet: Any = None,
    review_bytes: bytes | None = None,
) -> dict[str, Any]:
    """Authorize admission, or refuse without an ambient fallback."""
    packet = _validate_authority(packet)
    _bind_review(packet, review_packet, review_bytes)
    expires = _utc(packet["expires_at"], "pilot expiry")
    current = _utc(now, "preflight now")
    if expires <= current:
        raise Refusal("pilot approval is expired")
    return {
        "schema": AUTHORITY_RESULT_SCHEMA,
        "status": "AUTHORIZED",
        "admission": "OPEN_UNTIL_EXPIRY",
        "target": packet["target"],
        "changes": packet["changes"],
        "cohort": packet["cohort"],
        "observation_limit": packet["observation_limit"],
        "activation_review": packet["activation_review"],
        "expires_at": packet["expires_at"],
    }


def _evidence_paths(value: Any) -> list[str]:
    if not isinstance(value, list) or not value:
        raise Refusal("pilot evidence paths are required")
    return [_path_string(path, "pilot evidence path") for path in value]


def _summary(
    status: str,
    safety_failures: list[str],
    admission: str,
    actions: list[str],
    rollback_sha: str,
    evidence_paths: list[str],
    operator_action: str | None = None,
) -> dict[str, Any]:
    summary: dict[str, Any] = {
        "schema": SUMMARY_SCHEMA,
        "status": status,
        "safety_failures": safety_failures,
        "admission": admission,
        "actions": actions,
        "automatic": dict(NO_AUTOMATIC_ACTIONS),
        "rollback": {
            "mode": "normal_protected_change",
            "sha256": rollback_sha,
            "if_gate_fails": "hold_queue_and_request_separately_approved_repair",
        },
        "evidence": {"preserved": True, "paths": evidence_paths},
    }
    if operator_action is not None:
        summary["operator_action"] = operator_action
    return summary


def evaluate_speculative_merge(
    packet: Any,
    merge_group_result: Any,
    now: str,
    *,
    review_packet: Any = None,
    review_bytes: bytes | None = None,
) -> dict[str, Any]:
    """Require native merge-group evidence at the packet's exact revision."""
    authority = authorize(packet, now, review_packet, review_bytes)
    if merge_group_result is None:
        raise Refusal("a pilot PR-head result cannot substitute for merge-group evidence")
    result = _fields(
        merge_group_result,
        {
            "schema",
            "event",
            "base_sha256",
            "candidate_sha256",
            "merge_group_sha256",
            "exit_code",
            "evidence_paths",
        },
        "merge-group result",
    )
    if result["schema"] != RESULT_SCHEMA:
        raise Refusal(
            f"merge-group result schema {result['schema']!r} is not {RESULT_SCHEMA!r}"
        )
    if result["event"] == "pull_request":
        raise Refusal("a pilot PR-head result cannot substitute for merge-group evidence")
    if result["event"] != "merge_group":
        raise Refusal("pilot speculative evidence requires the merge_group event")
    changes = authority["changes"]
    if _digest(result["base_sha256"], "observed base_sha256") != changes["baseline_sha256"]:
        raise Refusal("observed base revision does not match the approved pilot packet")
    if _digest(result["candidate_sha256"], "observed candidate_sha256") != changes["candidate_sha256"]:
        raise Refusal("observed candidate revision does not match the approved pilot packet")
    merge_group_sha = _digest(result["merge_group_sha256"], "merge-group revision")
    if merge_group_sha != changes["merge_group_sha256"]:
        raise Refusal(
            "observed merge-group revision does not match the declared "
            "merge-group revision"
        )
    if merge_group_sha in {
        changes["baseline_sha256"],
        changes["candidate_sha256"],
    }:
        raise Refusal("the speculative merge must be its own revision")
    exit_code = _integer(result["exit_code"], "merge-group exit_code")
    evidence_paths = _evidence_paths(result["evidence_paths"])
    if exit_code == 0:
        return _summary(
            "PASS", [], "OPEN", ["collect_window_evidence"],
            changes["rollback_sha256"], evidence_paths,
        )
    return _summary(
        "SAFETY_STOP",
        ["speculative_merge:failed"],
        "STOPPED",
        ["stop_new_pilot_admission", "prepare_rollback_under_normal_protection"],
        changes["rollback_sha256"],
        evidence_paths,
        "RESTORE_SERIAL_VERIFICATION",
    )


def contain_failure(packet: Any, observation: Any) -> dict[str, Any]:
    """Translate a failure observation into bounded operator actions only."""
    authority = _validate_authority(packet)
    observation = _fields(
        observation,
        {
            "schema",
            "candidate_sha256",
            "observed_candidate_sha256",
            "collector_artifact",
            "aggregate_result",
            "coverage_maintained",
            "queue_response_seconds",
            "evidence_paths",
            "pr_head_attempted",
        },
        "pilot observation",
    )
    if observation["schema"] != OBSERVATION_SCHEMA:
        raise Refusal(
            f"pilot observation schema {observation['schema']!r} "
            f"is not {OBSERVATION_SCHEMA!r}"
        )
    changes = authority["changes"]
    failures: list[str] = []
    if _digest(observation["candidate_sha256"], "pilot candidate_sha256") != changes["candidate_sha256"]:
        failures.append("revision:packet-drift")
    observed = _digest(
        observation["observed_candidate_sha256"], "observed candidate_sha256"
    )
    if observed != changes["candidate_sha256"]:
        failures.append("revision:wrong")
    collector = _fields(observation["collector_artifact"], {"present"}, "collector artifact")
    if collector["present"] is not True:
        failures.append("collector:missing")
    aggregate = _fields(
        observation["aggregate_result"],
        {"status", "tests_executed"},
        "aggregate result",
    )
    if aggregate["status"] == "success" and aggregate["tests_executed"] is not True:
        failures.append("aggregate:false-green")
    if aggregate["status"] != "success":
        failures.append("aggregate:not-success")
    if observation["coverage_maintained"] is not True:
        failures.append("coverage:reduced")
    queue_seconds = _integer(
        observation["queue_response_seconds"], "pilot queue_response_seconds", 0
    )
    if queue_seconds > QUEUE_LIMIT_SECONDS:
        failures.append("queue:over-60-minutes")
    if not isinstance(observation["pr_head_attempted"], bool):
        raise Refusal("pilot pr_head_attempted must be a boolean")
    if observation["pr_head_attempted"]:
        failures.append("evidence:pr-head-not-merge-group")
    evidence_paths = _evidence_paths(observation["evidence_paths"])
    if failures:
        return _summary(
            "SAFETY_STOP",
            failures,
            "STOPPED",
            ["stop_new_pilot_admission", "prepare_rollback_under_normal_protection"],
            changes["rollback_sha256"],
            evidence_paths,
            "RESTORE_SERIAL_VERIFICATION",
        )
    return _summary(
        "PASS", [], "OPEN", ["continue_bounded_observation"],
        changes["rollback_sha256"], evidence_paths,
    )


def _document_hash(document: Any) -> str:
    return hashlib.sha256(document).hexdigest()


def _window_paths(evidence: Any, authority: dict[str, Any]) -> list[str]:
    if not isinstance(evidence, dict) or not isinstance(evidence.get("paths"), dict):
        return [authority["activation_review"]["path"]]
    paths = evidence["paths"]
    if set(paths) != {"baseline", "candidate", "matches", "review"}:
        return [authority["activation_review"]["path"]]
    return [
        _bounded_path(paths[name], f"window evidence path {name}")
        for name in ("baseline", "candidate", "matches", "review")
    ]


def _validate_window_evidence(
    evidence: Any, authority: dict[str, Any]
) -> dict[str, Any]:
    evidence = _fields(
        evidence,
        {"schema", "reports_sha256", "paths"},
        "pilot window evidence",
    )
    if evidence["schema"] != WINDOW_EVIDENCE_SCHEMA:
        raise Refusal(
            f"pilot window evidence schema {evidence['schema']!r} "
            f"is not {WINDOW_EVIDENCE_SCHEMA!r}"
        )
    reports = _fields(
        evidence["reports_sha256"],
        {"baseline", "candidate", "matches", "decision", "review"},
        "pilot report hashes",
    )
    for name in ("baseline", "candidate", "matches", "decision", "review"):
        _digest(reports[name], f"pilot {name} sha256")
    paths = _fields(
        evidence["paths"],
        {"baseline", "candidate", "matches", "review"},
        "pilot evidence paths",
    )
    for name in ("baseline", "candidate", "matches", "review"):
        _bounded_path(paths[name], f"pilot evidence path {name}")
    if paths["review"] != authority["activation_review"]["path"]:
        raise Refusal("pilot evidence review path does not match the approved packet")
    if reports["review"] != authority["activation_review"]["review_packet_sha256"]:
        raise Refusal("pilot evidence review hash does not match the approved packet")
    return evidence


def _bind_cohort(authority: dict[str, Any], matches: Any) -> None:
    if not isinstance(matches, dict):
        raise Refusal("matching manifest is not an object")
    if matches.get("cohort") != authority["cohort"]["label"]:
        raise Refusal("matching manifest names a different cohort")
    observed_pairs = matches.get("pairs")
    approved_pairs = authority["cohort"]["pairs"]
    if not isinstance(observed_pairs, list) or len(observed_pairs) != len(approved_pairs):
        raise Refusal("matching manifest does not contain the approved cohort")
    for approved, observed in zip(approved_pairs, observed_pairs, strict=True):
        if (
            not isinstance(observed, dict)
            or observed.get("label") != approved["label"]
            or observed.get("baseline_pr") != approved["baseline_pr"]
            or observed.get("candidate_pr") != approved["candidate_pr"]
        ):
            raise Refusal("matching manifest substitutes a cohort member")
    expected = matches.get("expected_revisions")
    if not isinstance(expected, dict):
        raise Refusal("matching manifest has no expected revisions")
    for side in ("baseline", "candidate"):
        side_expected = expected.get(side)
        approved_prs = {str(pair[f"{side}_pr"]) for pair in approved_pairs}
        if not isinstance(side_expected, dict) or set(side_expected) != approved_prs:
            raise Refusal("matching manifest expected revisions omit a cohort member")
    if matches.get("matching_rules") != authority["cohort"]["matching_rules"]:
        raise Refusal("matching manifest changes the approved matching rules")


def evaluate_window(
    packet: Any,
    reported_decision: Any,
    evidence: Any,
    baseline: Any,
    candidate: Any,
    matches: Any,
    review_packet: Any,
    now: str,
    *,
    report_bytes: dict[str, bytes | None] | None = None,
) -> dict[str, Any]:
    """Recompute the accepted evaluator and return only a bounded transition."""
    authority = _validate_authority(packet)
    expires = _utc(authority["expires_at"], "pilot expiry")
    current = _utc(now, "window evaluation now")
    expired = current >= expires
    rollback_sha = authority["changes"]["rollback_sha256"]
    evidence_paths = _window_paths(evidence, authority)
    hold = _summary(
        "HOLD",
        [],
        "STOPPED",
        ["stop_new_pilot_admission", "preserve_evidence", "prepare_rollback_under_normal_protection"],
        rollback_sha,
        evidence_paths,
        "RESTORE_SERIAL_VERIFICATION",
    )
    failures: list[str] = []
    if expired:
        failures.append("window:expired")
    if evidence is None:
        failures.append("evidence:missing")
    for name, value in (
        ("baseline", baseline),
        ("candidate", candidate),
        ("matches", matches),
        ("review", review_packet),
        ("decision", reported_decision),
    ):
        if value is None:
            failures.append(f"evidence:missing:{name}")
    if any(failure.startswith("evidence:missing") for failure in failures):
        return dict(hold, safety_failures=sorted(set(failures)))

    required_bytes = ("baseline", "candidate", "matches", "decision", "review")
    if report_bytes is None or any(
        report_bytes.get(name) is None for name in required_bytes
    ):
        failures.append("evidence:missing:bytes")
        return dict(hold, safety_failures=sorted(set(failures)))

    try:
        evidence = _validate_window_evidence(evidence, authority)
    except (Refusal, evaluate_pilot.Refusal) as error:
        return dict(
            hold,
            safety_failures=sorted(
                set(failures + [f"evidence:invalid:{str(error)}"])
            ),
        )

    try:
        _bind_review(
            authority,
            review_packet,
            report_bytes.get("review") if report_bytes is not None else None,
        )
    except ReviewBindingError as error:
        return dict(
            hold,
            safety_failures=sorted(set(failures + [f"review:{error.code}"])),
        )

    try:
        _bind_cohort(authority, matches)
    except Refusal:
        return dict(
            hold,
            safety_failures=sorted(set(failures + ["cohort:matching-manifest"])),
        )

    try:
        reports = evidence["reports_sha256"]
        actual_bytes = report_bytes
        expected_hashes = {
            name: _document_hash(actual_bytes[name])
            for name in ("baseline", "candidate", "matches", "decision", "review")
        }
        for name, expected in expected_hashes.items():
            if reports[name] != expected:
                failures.append(f"{name}:hash-mismatch")
        recomputed = evaluate_pilot.evaluate_pilot(baseline, candidate, matches, "actual")
    except (Refusal, evaluate_pilot.Refusal) as error:
        return dict(
            hold,
            safety_failures=sorted(
                set(failures + [f"evidence:invalid:{str(error)}"])
            ),
        )

    if reported_decision != recomputed:
        failures.append("decision:not-reproduced")
    if recomputed.get("decision") != "PASS":
        failures.append("decision:HOLD")
    if recomputed.get("evidence_kind") != "actual":
        failures.append("evidence:not-actual")
    thresholds = recomputed.get("thresholds")
    expected_thresholds = [
        ("pr_open_to_merged_at", 900.0),
        ("complete_delivery", 0.70),
        ("runner_minutes_per_merged_pr", 1.20),
    ]
    if not isinstance(thresholds, list) or len(thresholds) != len(expected_thresholds):
        failures.append("thresholds:incomplete")
    else:
        for item, (metric, limit) in zip(thresholds, expected_thresholds, strict=True):
            if item.get("metric") != metric or item.get("limit") != limit:
                failures.append("thresholds:wrong-boundary")
            if item.get("state") != "PASS":
                failures.append("thresholds:not-met")
    coverage = recomputed.get("coverage")
    if not isinstance(coverage, dict) or coverage.get("valid_pairs") != len(
        authority["cohort"]["pairs"]
    ):
        failures.append("coverage:cohort-incomplete")
    substantive_failures = [failure for failure in failures if failure != "window:expired"]
    if substantive_failures:
        return dict(hold, safety_failures=sorted(set(failures)))

    return {
        "schema": SUMMARY_SCHEMA,
        "status": "KEEP_ACTIVE_REQUESTED",
        "window_expired": expired,
        "admission": "STOPPED",
        "operator_action": "KEEP_ACTIVE_DECISION_REQUIRED",
        "next_window_status": "UNAUTHORIZED_WITHOUT_NEW_APPROVAL",
        "prohibited": ["automatic_renewal", "promote", "publish", "tag"],
        "actions": ["request_separate_keep_active_decision"],
        "automatic": dict(NO_AUTOMATIC_ACTIONS),
        "rollback": {
            "mode": "normal_protected_change",
            "sha256": rollback_sha,
            "if_gate_fails": "hold_queue_and_request_separately_approved_repair",
        },
        "evidence": {"preserved": True, "paths": evidence_paths},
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


def _emit(value: dict[str, Any]) -> int:
    print(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False))
    return 1 if value.get("status") in {"SAFETY_STOP", "HOLD"} else 0


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        inputs = partition._Inputs()
        if args.command == "authorize":
            packet = read_document(args.packet, "pilot packet", inputs)
            review_raw, review = read_document_bytes(
                packet["activation_review"]["path"],
                "activation review packet",
                inputs,
            )
            return _emit(authorize(packet, args.now, review, review_raw))
        if args.command == "integration":
            packet = read_document(args.packet, "pilot packet", inputs)
            result = read_document(args.merge_group_result, "merge-group result", inputs)
            review_raw, review = read_document_bytes(
                packet["activation_review"]["path"],
                "activation review packet",
                inputs,
            )
            return _emit(
                evaluate_speculative_merge(
                    packet,
                    result,
                    args.now,
                    review_packet=review,
                    review_bytes=review_raw,
                )
            )
        if args.command == "containment":
            packet = read_document(args.packet, "pilot packet", inputs)
            observation = read_document(args.observation, "pilot observation", inputs)
            return _emit(contain_failure(packet, observation))

        packet = read_document(args.packet, "pilot packet", inputs)
        decision_raw, decision = _unavailable_document_bytes(
            args.decision, "window decision", inputs
        )
        evidence_raw, evidence = _unavailable_document_bytes(
            args.evidence, "window evidence", inputs
        )

        def member_path(name: str) -> Path | None:
            if not isinstance(evidence, dict) or not isinstance(evidence.get("paths"), dict):
                return None
            value = evidence["paths"].get(name)
            return Path(value) if isinstance(value, str) else None

        baseline_raw, baseline = _unavailable_document_bytes(
            member_path("baseline"), "baseline report", inputs
        )
        candidate_raw, candidate = _unavailable_document_bytes(
            member_path("candidate"), "candidate report", inputs
        )
        matches_raw, matches = _unavailable_document_bytes(
            member_path("matches"), "matching manifest", inputs
        )
        review_raw, review = _unavailable_document_bytes(
            packet["activation_review"]["path"], "activation review packet", inputs
        )
        report_bytes = {
            "baseline": baseline_raw,
            "candidate": candidate_raw,
            "matches": matches_raw,
            "decision": decision_raw,
            "review": review_raw,
        }
        summary = evaluate_window(
            packet,
            decision,
            evidence,
            baseline,
            candidate,
            matches,
            review,
            args.now,
            report_bytes=report_bytes,
        )
        preserved_paths = list(summary["evidence"]["paths"])
        for input_path in (
            args.packet,
            args.decision,
            args.evidence,
            member_path("baseline"),
            member_path("candidate"),
            member_path("matches"),
            packet["activation_review"]["path"],
        ):
            if input_path is not None and str(input_path) not in preserved_paths:
                preserved_paths.append(str(input_path))
        summary["evidence"]["paths"] = preserved_paths
        return _emit(summary)
    except Refusal as error:
        print(f"refusal: {error}", file=sys.stderr)
        return REFUSAL_EXIT


if __name__ == "__main__":
    raise SystemExit(main())
