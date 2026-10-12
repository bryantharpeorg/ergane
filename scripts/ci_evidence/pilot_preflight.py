"""Validate bounded pilot authority and offline containment transitions."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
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
PROSPECTIVE_ADMISSION_SCHEMA = "ergane.ci-evidence.prospective-pilot-admission/1"
PROSPECTIVE_RECEIPT_SCHEMA = "ergane.ci-evidence.prospective-pilot-receipt/1"
PROSPECTIVE_BINDING_SCHEMA = "ergane.ci-evidence.prospective-pilot-binding/1"
PROSPECTIVE_BINDING_RESULT_SCHEMA = "ergane.ci-evidence.prospective-pilot-binding-result/1"
PROSPECTIVE_DERIVED_AUTHORITY_SCHEMA = "ergane.ci-evidence.prospective-derived-pilot/1"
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
COMPARISON_AUTHORITY = {
    "automatic_application": False,
    "execution_authorized": False,
    "live_file_edited": False,
    "live_rule_edited": False,
    "pilot_authorized": False,
    "hosted_comparison_authorized": False,
}
PENDING_COMPARISON_QUALIFICATION = {
    "status": "PENDING",
    "required_evidence": [
        "complete_parallel_builder_pass",
        "complete_local_serial_pass",
        "unchanged_native_gate",
        "independent_kimi",
        "remaining_comparison_cells",
        "actual_raw_outcomes",
        "actual_runner_minutes",
    ],
    "unknown_money": "unknown",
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


def _canonical_bytes(document: Any) -> bytes:
    return json.dumps(
        document,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _commit(value: Any, label: str) -> str:
    if not isinstance(value, str) or len(value) not in (40, 64):
        raise Refusal(f"{label} must be a Git object identity")
    if any(character not in "0123456789abcdef" for character in value):
        raise Refusal(f"{label} must be a lowercase Git object identity")
    return value


def _validate_prospective_declaration(packet: Any) -> dict[str, Any]:
    packet = _fields(
        packet,
        {
            "schema",
            "target",
            "source",
            "changes",
            "separate_operator_approval",
            "protection_snapshot",
            "quality_contract",
            "cohort",
            "activation_review",
            "controls",
        },
        "prospective admission",
    )
    if packet["schema"] != PROSPECTIVE_ADMISSION_SCHEMA:
        raise Refusal(
            f"prospective admission schema {packet['schema']!r} "
            f"is not {PROSPECTIVE_ADMISSION_SCHEMA!r}"
        )

    target = _fields(
        packet["target"],
        {"repository", "landing_branch", "protected"},
        "prospective target",
    )
    _string(target["repository"], "prospective target repository")
    _string(target["landing_branch"], "prospective target landing_branch")
    _boolean(target["protected"], "prospective target protected")
    if target["landing_branch"] != _declared_landing_branch():
        raise Refusal(
            "prospective target landing_branch must equal the "
            "manifest-declared landing branch"
        )

    source = _fields(
        packet["source"],
        {"branch", "root_commit", "advancement"},
        "prospective source",
    )
    _string(source["branch"], "prospective source branch")
    _commit(source["root_commit"], "prospective source root_commit")
    if source["advancement"] != "accepted_cohort_heads_only":
        raise Refusal("prospective source advancement rule is not supported")

    changes = _fields(
        packet["changes"],
        {
            "baseline_sha256",
            "candidate_sha256",
            "rollback_sha256",
            "merge_group_sha256",
        },
        "prospective changes",
    )
    for field in changes:
        _digest(changes[field], f"prospective {field}")
    if changes["baseline_sha256"] == changes["candidate_sha256"]:
        raise Refusal("prospective baseline and candidate revisions must differ")
    if changes["rollback_sha256"] == changes["candidate_sha256"]:
        raise Refusal("prospective rollback must not restore the candidate revision")

    approval = _fields(
        packet["separate_operator_approval"],
        {"status", "approver", "expires_at"},
        "prospective separate Operator approval",
    )
    if approval["status"] != "approved":
        raise Refusal("prospective separate Operator approval is missing or stale")
    _string(approval["approver"], "prospective approval approver")
    _utc(approval["expires_at"], "prospective approval expiry")

    protection = _fields(
        packet["protection_snapshot"],
        {"workflow_sha256", "required_check", "full_parallel_push_protection"},
        "prospective protection snapshot",
    )
    _digest(protection["workflow_sha256"], "prospective workflow_sha256")
    if protection["required_check"] != "test":
        raise Refusal("prospective protection must retain the test required check")
    _boolean(
        protection["full_parallel_push_protection"],
        "prospective full_parallel_push_protection",
    )

    quality = _fields(
        packet["quality_contract"],
        {"evidence_kind", "min_successful_pairs", "thresholds"},
        "prospective quality contract",
    )
    if quality["evidence_kind"] != "actual":
        raise Refusal("prospective quality contract must require actual evidence")
    minimum = _integer(
        quality["min_successful_pairs"], "prospective minimum successful pairs", 5
    )
    thresholds = quality["thresholds"]
    expected_thresholds = (
        ("pr_open_to_merged_at", 900.0),
        ("complete_delivery", 0.70),
        ("runner_minutes_per_merged_pr", 1.20),
    )
    if not isinstance(thresholds, list) or len(thresholds) != len(expected_thresholds):
        raise Refusal("prospective quality contract has incomplete thresholds")
    for item, (metric, limit) in zip(thresholds, expected_thresholds, strict=True):
        item = _fields(item, {"metric", "limit"}, "prospective threshold")
        if item["metric"] != metric or item["limit"] != limit:
            raise Refusal("prospective quality contract changes a pilot threshold")

    cohort = _fields(
        packet["cohort"], {"label", "pairs", "matching_rules"}, "prospective cohort"
    )
    _string(cohort["label"], "prospective cohort label")
    matching_rules = _fields(
        cohort["matching_rules"], {"one_to_one"}, "prospective matching rules"
    )
    _boolean(matching_rules["one_to_one"], "prospective matching one_to_one")
    pairs = cohort["pairs"]
    if not isinstance(pairs, list) or len(pairs) < minimum:
        raise Refusal("prospective cohort requires the declared five story pairs")
    labels: set[str] = set()
    story_ids: set[str] = set()
    for pair in pairs:
        pair = _fields(
            pair,
            {"label", "baseline_story", "candidate_story"},
            "prospective cohort pair",
        )
        label = _string(pair["label"], "prospective cohort pair label")
        if label in labels:
            raise Refusal("prospective cohort pair labels must be unique")
        labels.add(label)
        for side in ("baseline_story", "candidate_story"):
            story = _fields(
                pair[side],
                {"story_id", "criterion_sha256", "trio_id"},
                f"prospective {side}",
            )
            story_id = _string(story["story_id"], f"prospective {side} story_id")
            if story_id in story_ids:
                raise Refusal("prospective story identities must be one-to-one")
            story_ids.add(story_id)
            _digest(story["criterion_sha256"], f"prospective {side} criterion_sha256")
            _string(story["trio_id"], f"prospective {side} trio_id")

    review = _fields(
        packet["activation_review"],
        {"path", "review_packet_sha256"},
        "prospective activation review",
    )
    _bounded_path(review["path"], "prospective activation review path")
    _digest(review["review_packet_sha256"], "prospective review_packet_sha256")

    controls = _fields(
        packet["controls"],
        {"starts_at", "expires_at", "max_attempts_per_story"},
        "prospective controls",
    )
    starts = _utc(controls["starts_at"], "prospective control start")
    expires = _utc(controls["expires_at"], "prospective control expiry")
    if starts >= expires:
        raise Refusal("prospective control start must precede expiry")
    _integer(
        controls["max_attempts_per_story"],
        "prospective maximum attempts per story",
        1,
    )
    if approval["expires_at"] != controls["expires_at"]:
        raise Refusal("prospective approval and control expiry disagree")
    return packet


def admit_prospective(
    packet: Any,
    now: str,
    review_packet: Any,
    review_bytes: bytes,
) -> dict[str, Any]:
    """Freeze an assignment cohort before any real PR can exist."""
    packet = _validate_prospective_declaration(packet)
    _bind_review(
        {
            "schema": PARALLEL_AUTHORITY_SCHEMA,
            "target": packet["target"],
            "changes": packet["changes"],
            "protection_snapshot": packet["protection_snapshot"],
            "activation_review": packet["activation_review"],
        },
        review_packet,
        review_bytes,
    )
    controls = packet["controls"]
    current = _utc(now, "prospective admission now")
    starts = _utc(controls["starts_at"], "prospective control start")
    expires = _utc(controls["expires_at"], "prospective control expiry")
    if current >= expires:
        raise Refusal("prospective control has expired")
    return {
        "schema": PROSPECTIVE_RECEIPT_SCHEMA,
        "status": "AWAITING_START" if current < starts else "AWAITING_ASSIGNMENT",
        "receipt_sha256": hashlib.sha256(_canonical_bytes(packet)).hexdigest(),
        "evidence_sha256": hashlib.sha256(
            _canonical_bytes({"attempts": [], "bindings": []})
        ).hexdigest(),
        "frozen": packet,
        "attempts": [],
        "bindings": [],
        "automatic": dict(NO_AUTOMATIC_ACTIONS),
    }


def _validate_prospective_receipt(value: Any) -> dict[str, Any]:
    receipt = _fields(
        value,
        {
            "schema",
            "status",
            "receipt_sha256",
            "evidence_sha256",
            "frozen",
            "attempts",
            "bindings",
            "automatic",
        },
        "prospective receipt",
    )
    if receipt["schema"] != PROSPECTIVE_RECEIPT_SCHEMA:
        raise Refusal(
            f"prospective receipt schema {receipt['schema']!r} "
            f"is not {PROSPECTIVE_RECEIPT_SCHEMA!r}"
        )
    frozen = _validate_prospective_declaration(receipt["frozen"])
    expected = hashlib.sha256(_canonical_bytes(frozen)).hexdigest()
    if receipt["receipt_sha256"] != expected:
        raise Refusal("prospective receipt hash does not match its frozen cohort")
    if receipt["status"] not in {"AWAITING_START", "AWAITING_ASSIGNMENT", "COMPLETE"}:
        raise Refusal("prospective receipt status is unsupported")
    if receipt["automatic"] != NO_AUTOMATIC_ACTIONS:
        raise Refusal("prospective receipt grants an automatic action")
    attempts = receipt["attempts"]
    bindings = receipt["bindings"]
    if not isinstance(attempts, list) or not isinstance(bindings, list):
        raise Refusal("prospective receipt evidence must be lists")
    _digest(receipt["evidence_sha256"], "prospective receipt evidence_sha256")
    expected_evidence_hash = hashlib.sha256(
        _canonical_bytes({"attempts": attempts, "bindings": bindings})
    ).hexdigest()
    if receipt["evidence_sha256"] != expected_evidence_hash:
        raise Refusal("prospective receipt evidence hash does not match its records")
    attempt_ids: set[str] = set()
    evidence_ids: set[str] = set()
    prs: set[int] = set()
    for attempt in attempts:
        attempt = _fields(
            attempt,
            {
                "pair_label",
                "side",
                "story_id",
                "assignment",
                "attempt",
                "pr",
                "target_repository",
                "observation_sha256",
            },
        "prospective attempt",
        )
        try:
            story = _prospective_story(frozen, attempt["pair_label"], attempt["side"])
        except Refusal as error:
            raise Refusal("prospective attempt names a foreign story") from error
        if attempt["story_id"] != story["story_id"]:
            raise Refusal("prospective attempt changes a frozen story identity")
        _string(attempt["pair_label"], "prospective attempt pair_label")
        if attempt["side"] not in {"baseline", "candidate"}:
            raise Refusal("prospective attempt side is unsupported")
        _string(attempt["story_id"], "prospective attempt story_id")
        assignment = _fields(
            attempt["assignment"], {"id", "base_commit", "head_commit"},
            "prospective attempt assignment",
        )
        _string(assignment["id"], "prospective assignment id")
        _commit(assignment["base_commit"], "prospective assignment base_commit")
        _commit(assignment["head_commit"], "prospective assignment head_commit")
        attempt_record = _fields(
            attempt["attempt"], {"id", "state", "evidence_sha256"},
            "prospective attempt record",
        )
        attempt_id = _string(attempt_record["id"], "prospective attempt id")
        if attempt_id in attempt_ids:
            raise Refusal("prospective attempt identities are not append-only")
        attempt_ids.add(attempt_id)
        if attempt_record["state"] not in {"failed", "unfinished", "rejected", "bound"}:
            raise Refusal("prospective attempt state is unsupported")
        evidence = _digest(
            attempt_record["evidence_sha256"], "prospective attempt evidence_sha256"
        )
        if evidence in evidence_ids:
            raise Refusal("prospective attempt evidence identities are not one-to-one")
        evidence_ids.add(evidence)
        pr = _fields(attempt["pr"], {"number", "head_commit"}, "prospective attempt PR")
        pr_number = _integer(pr["number"], "prospective attempt PR number", 1)
        if pr_number in prs:
            raise Refusal("prospective attempt PR identities are not one-to-one")
        prs.add(pr_number)
        _commit(pr["head_commit"], "prospective attempt PR head_commit")
        if pr["head_commit"] != assignment["head_commit"]:
            raise Refusal("prospective attempt PR and assignment heads disagree")
        if attempt["target_repository"] != frozen["target"]["repository"]:
            raise Refusal("prospective attempt names a foreign target")
        expected_observation_hash = hashlib.sha256(
            _canonical_bytes(
                {
                    key: value
                    for key, value in attempt.items()
                    if key != "observation_sha256"
                }
            )
        ).hexdigest()
        if attempt["observation_sha256"] != expected_observation_hash:
            raise Refusal("prospective attempt observation hash does not match")
    bound_stories: set[tuple[str, str]] = set()
    for binding in bindings:
        binding = _fields(
            binding,
            {
                "pair_label",
                "side",
                "story_id",
                "assignment",
                "attempt",
                "pr",
                "target_repository",
                "attempt_ids",
                "evidence_ids",
            },
            "prospective binding",
        )
        key = (binding["pair_label"], binding["side"])
        if key in bound_stories:
            raise Refusal("prospective story is bound more than once")
        bound_stories.add(key)
        if not isinstance(binding["attempt_ids"], list) or not isinstance(
            binding["evidence_ids"], list
        ):
            raise Refusal("prospective binding provenance is malformed")
        try:
            story = _prospective_story(frozen, binding["pair_label"], binding["side"])
        except Refusal as error:
            raise Refusal("prospective binding names a foreign story") from error
        if binding["story_id"] != story["story_id"]:
            raise Refusal("prospective binding changes a frozen story identity")
        binding_assignment = _fields(
            binding["assignment"], {"id", "base_commit", "head_commit"},
            "prospective binding assignment",
        )
        _string(binding_assignment["id"], "prospective binding assignment id")
        _commit(
            binding_assignment["base_commit"],
            "prospective binding base_commit",
        )
        _commit(
            binding_assignment["head_commit"],
            "prospective binding head_commit",
        )
        binding_attempt = _fields(
            binding["attempt"], {"id", "state", "evidence_sha256"},
            "prospective binding attempt",
        )
        _string(binding_attempt["id"], "prospective binding attempt id")
        if binding_attempt["state"] != "bound":
            raise Refusal("prospective binding does not identify a bound attempt")
        _digest(
            binding_attempt["evidence_sha256"],
            "prospective binding evidence_sha256",
        )
        binding_pr = _fields(binding["pr"], {"number", "head_commit"}, "prospective binding PR")
        _integer(binding_pr["number"], "prospective binding PR number", 1)
        _commit(binding_pr["head_commit"], "prospective binding PR head_commit")
        if binding_pr["head_commit"] != binding_assignment["head_commit"]:
            raise Refusal("prospective binding PR and assignment heads disagree")
        if binding["target_repository"] != frozen["target"]["repository"]:
            raise Refusal("prospective binding names a foreign target")
        story_attempts = [
            attempt
            for attempt in attempts
            if attempt["pair_label"] == binding["pair_label"]
            and attempt["side"] == binding["side"]
        ]
        if binding["attempt_ids"] != [
            item["attempt"]["id"] for item in story_attempts
        ] or binding["evidence_ids"] != [
            item["attempt"]["evidence_sha256"] for item in story_attempts
        ]:
            raise Refusal("prospective binding omits retained attempt provenance")
        latest_attempt = story_attempts[-1]
        expected_binding = {
            key: value
            for key, value in latest_attempt.items()
            if key != "observation_sha256"
        }
        if any(binding.get(key) != value for key, value in expected_binding.items()):
            raise Refusal("prospective binding does not match its bound attempt")
    expected_stories = {
        (pair["label"], side)
        for pair in frozen["cohort"]["pairs"]
        for side in ("baseline", "candidate")
    }
    expected_status = "COMPLETE" if bound_stories == expected_stories else "AWAITING_ASSIGNMENT"
    if receipt["status"] != expected_status:
        raise Refusal("prospective receipt status disagrees with its bindings")
    return receipt


def _prospective_story(
    declaration: dict[str, Any], pair_label: str, side: str
) -> dict[str, Any]:
    for pair in declaration["cohort"]["pairs"]:
        if pair["label"] == pair_label:
            return pair[f"{side}_story"]
    raise Refusal("prospective observation names a foreign pair")


def _source_identity_exists(source_repository: Path, commit: str) -> bool:
    result = subprocess.run(
        ["git", "-C", str(source_repository), "rev-parse", "--verify", f"{commit}^{{commit}}"],
        capture_output=True,
        check=False,
    )
    return result.returncode == 0


def _source_is_ancestor(source_repository: Path, ancestor: str, descendant: str) -> bool:
    result = subprocess.run(
        ["git", "-C", str(source_repository), "merge-base", "--is-ancestor", ancestor, descendant],
        capture_output=True,
        check=False,
    )
    return result.returncode == 0


def _binding_failures(
    receipt: dict[str, Any],
    observation: dict[str, Any],
    now: str,
    source_repository: Path,
) -> list[str]:
    failures: list[str] = []
    frozen = receipt["frozen"]
    if observation["target_repository"] != frozen["target"]["repository"]:
        failures.append("target:mismatch")
    try:
        story = _prospective_story(
            receipt["frozen"], observation["pair_label"], observation["side"]
        )
    except Refusal:
        return ["story:fingerprint-mismatch"]
    if observation["story_id"] != story["story_id"]:
        failures.append("story:fingerprint-mismatch")
    if not observation["assignment"]["id"]:
        failures.append("assignment:missing-id")

    current = _utc(now, "prospective binding now")
    controls = frozen["controls"]
    if current < _utc(controls["starts_at"], "prospective control start"):
        failures.append("control:not-started")
    if current >= _utc(controls["expires_at"], "prospective control expiry"):
        failures.append("control:expired")

    base = observation["assignment"]["base_commit"]
    head = observation["assignment"]["head_commit"]
    allowed_bases = {frozen["source"]["root_commit"]} | {
        binding["assignment"]["head_commit"] for binding in receipt["bindings"]
    }
    if base not in allowed_bases:
        failures.append("source:base-not-allowed")
    if not _source_identity_exists(source_repository, head):
        failures.append("source:head-missing")
    elif not _source_is_ancestor(source_repository, base, head):
        failures.append("source:head-not-descendant")

    observation_hash = hashlib.sha256(
        _canonical_bytes(
            {key: value for key, value in observation.items() if key != "schema"}
        )
    ).hexdigest()
    if any(
        attempt["observation_sha256"] == observation_hash
        for attempt in receipt["attempts"]
    ):
        return ["attempt:replay"]
    pr_number = observation["pr"]["number"]
    if any(attempt["pr"]["number"] == pr_number for attempt in receipt["attempts"]):
        return ["pr:duplicate"]

    story_attempts = [
        attempt
        for attempt in receipt["attempts"]
        if attempt["pair_label"] == observation["pair_label"]
        and attempt["side"] == observation["side"]
    ]
    if len(story_attempts) >= controls["max_attempts_per_story"]:
        failures.append("attempt:allowance-exhausted")
    if any(
        binding["pair_label"] == observation["pair_label"]
        and binding["side"] == observation["side"]
        for binding in receipt["bindings"]
    ):
        failures.append("binding:already-bound")
    return failures


def _binding_refused(failures: list[str]) -> dict[str, Any]:
    return {
        "schema": PROSPECTIVE_BINDING_RESULT_SCHEMA,
        "status": "REFUSED",
        "safety_failures": sorted(set(failures)),
        "automatic": dict(NO_AUTOMATIC_ACTIONS),
    }


def bind_prospective(
    receipt: Any,
    receipt_bytes: bytes,
    observation: Any,
    now: str,
    source_repository: Path,
) -> tuple[dict[str, Any], bytes] | dict[str, Any]:
    """Append one genuine observation without replacing a frozen story."""
    if not isinstance(receipt_bytes, bytes) or (
        _canonical_bytes(receipt) != receipt_bytes
    ):
        return _binding_refused(["receipt:bytes-mismatch"])
    try:
        receipt = _validate_prospective_receipt(receipt)
        observation = _fields(
            observation,
            {
                "schema",
                "pair_label",
                "side",
                "story_id",
                "assignment",
                "attempt",
                "pr",
                "target_repository",
            },
            "prospective binding observation",
        )
        if observation["schema"] != PROSPECTIVE_BINDING_SCHEMA:
            raise Refusal("prospective binding observation schema is foreign")
        if observation["side"] not in {"baseline", "candidate"}:
            raise Refusal("prospective binding observation side is unsupported")
        assignment = _fields(
            observation["assignment"], {"id", "base_commit", "head_commit"},
            "prospective binding assignment",
        )
        if not isinstance(assignment["id"], str):
            raise Refusal("prospective binding assignment id must be a string")
        _commit(assignment["base_commit"], "prospective binding base_commit")
        _commit(assignment["head_commit"], "prospective binding head_commit")
        attempt = _fields(
            observation["attempt"], {"id", "state", "evidence_sha256"},
            "prospective binding attempt",
        )
        _string(attempt["id"], "prospective binding attempt id")
        if attempt["state"] not in {"failed", "unfinished", "rejected", "bound"}:
            raise Refusal("prospective binding attempt state is unsupported")
        _digest(attempt["evidence_sha256"], "prospective binding evidence_sha256")
        pr = _fields(observation["pr"], {"number", "head_commit"}, "prospective binding PR")
        _integer(pr["number"], "prospective binding PR number", 1)
        _commit(pr["head_commit"], "prospective binding PR head_commit")
        _string(observation["target_repository"], "prospective binding target repository")
    except (Refusal, ValueError, TypeError, json.JSONDecodeError):
        return _binding_refused(["observation:invalid"])

    failures = _binding_failures(receipt, observation, now, source_repository)
    if failures:
        return _binding_refused(failures)

    observation_without_schema = {
        key: value for key, value in observation.items() if key != "schema"
    }
    observation_hash = hashlib.sha256(
        _canonical_bytes(observation_without_schema)
    ).hexdigest()
    attempt_record = {
        **observation_without_schema,
        "observation_sha256": observation_hash,
    }
    attempts = [*receipt["attempts"], attempt_record]
    story_attempts = [
        attempt
        for attempt in attempts
        if attempt["pair_label"] == observation["pair_label"]
        and attempt["side"] == observation["side"]
    ]
    bindings = list(receipt["bindings"])
    if observation["attempt"]["state"] == "bound":
        binding = {
            key: value for key, value in observation.items() if key != "schema"
        }
        binding["attempt_ids"] = [item["attempt"]["id"] for item in story_attempts]
        binding["evidence_ids"] = [
            item["attempt"]["evidence_sha256"] for item in story_attempts
        ]
        bindings.append(binding)
    expected_count = len(receipt["frozen"]["cohort"]["pairs"]) * 2
    status = "COMPLETE" if len(bindings) == expected_count else "AWAITING_ASSIGNMENT"
    updated = {
        "schema": PROSPECTIVE_RECEIPT_SCHEMA,
        "status": status,
        "receipt_sha256": receipt["receipt_sha256"],
        "evidence_sha256": hashlib.sha256(
            _canonical_bytes({"attempts": attempts, "bindings": bindings})
        ).hexdigest(),
        "frozen": receipt["frozen"],
        "attempts": attempts,
        "bindings": bindings,
        "automatic": dict(NO_AUTOMATIC_ACTIONS),
    }
    return updated, _canonical_bytes(updated)


def _complete_prospective_bindings(receipt: dict[str, Any]) -> bool:
    expected = {
        (pair["label"], side)
        for pair in receipt["frozen"]["cohort"]["pairs"]
        for side in ("baseline", "candidate")
    }
    actual = {
        (binding["pair_label"], binding["side"]) for binding in receipt["bindings"]
    }
    return actual == expected


def derive_pilot_authority(
    receipt: Any,
    receipt_bytes: bytes,
    review_packet: Any,
    review_bytes: bytes,
) -> dict[str, Any]:
    """Derive the unchanged schema2 contract only from complete real bindings."""
    if not isinstance(receipt_bytes, bytes) or (
        _canonical_bytes(receipt) != receipt_bytes
    ):
        raise Refusal("prospective receipt bytes do not match the supplied packet")
    receipt = _validate_prospective_receipt(receipt)
    if receipt["status"] != "COMPLETE" or not _complete_prospective_bindings(receipt):
        raise Refusal("prospective cohort is incomplete")
    frozen = receipt["frozen"]
    pairs: list[dict[str, Any]] = []
    expected_revisions = {"baseline": {}, "candidate": {}}
    bindings = {
        (binding["pair_label"], binding["side"]): binding
        for binding in receipt["bindings"]
    }
    for pair in frozen["cohort"]["pairs"]:
        baseline = bindings[(pair["label"], "baseline")]
        candidate = bindings[(pair["label"], "candidate")]
        pairs.append(
            {
                "label": pair["label"],
                "baseline_pr": baseline["pr"]["number"],
                "candidate_pr": candidate["pr"]["number"],
            }
        )
        expected_revisions["baseline"][str(baseline["pr"]["number"])] = baseline["pr"]["head_commit"]
        expected_revisions["candidate"][str(candidate["pr"]["number"])] = candidate["pr"]["head_commit"]
    authority = {
        "schema": PARALLEL_AUTHORITY_SCHEMA,
        "target": frozen["target"],
        "changes": frozen["changes"],
        "separate_operator_approval": frozen["separate_operator_approval"],
        "protection_snapshot": frozen["protection_snapshot"],
        "cohort": {
            "label": frozen["cohort"]["label"],
            "pairs": pairs,
            "matching_rules": {
                "one_to_one": True,
                "successful_landings_only": True,
            },
        },
        "observation_limit": {
            "min_successful_pairs": frozen["quality_contract"]["min_successful_pairs"],
            "max_attempts": (
                frozen["controls"]["max_attempts_per_story"]
                * len(frozen["cohort"]["pairs"])
                * 2
            ),
            "max_queue_response_seconds": QUEUE_LIMIT_SECONDS,
        },
        "activation_review": frozen["activation_review"],
        "stop_conditions": {
            "aggregate_must_be_truthful": True,
            "coverage_must_not_be_reduced": True,
            "revision_must_match": True,
            "queue_response_seconds": QUEUE_LIMIT_SECONDS,
        },
        "expires_at": frozen["controls"]["expires_at"],
    }
    _bind_review(authority, review_packet, review_bytes)
    _validate_authority(authority)
    matches = {
        "schema": evaluate_pilot.MATCHES_SCHEMA,
        "cohort": frozen["cohort"]["label"],
        "workload": frozen["cohort"]["label"],
        "pairs": [
            dict(pair, boundary="implementation_return_to_merged_at") for pair in pairs
        ],
        "expected_revisions": expected_revisions,
        "unsuccessful": {"baseline": [], "candidate": []},
        "one_time_qualification": {"baseline": [], "candidate": []},
        "matching_rules": {
            "one_to_one": True,
            "successful_landings_only": True,
        },
    }
    return {
        "schema": PROSPECTIVE_DERIVED_AUTHORITY_SCHEMA,
        "prospective_receipt_sha256": receipt["receipt_sha256"],
        "receipt": receipt,
        "authority": authority,
        "matches": matches,
    }


QUALIFICATION_SELECTION_SCHEMA = "ergane.ci-evidence.qualification-selection/1"
QUALIFICATION_REVIEW_SCHEMA = "ergane.ci-evidence.pilot-comparison-review/2"
SELECTED_STORIES = ["240-findings-credential-boundaries/US1", "246-bounded-build-status/US1", "249-size-refusal-base/US1"]


def _comparison_reference(reference, expected, reference_root, label):
    reference = _fields(reference, {"path", "sha256", "origin"}, label + " reference")
    if reference != expected:
        raise Refusal(f"{label} reference differs from the independent pin")
    _digest(reference["sha256"], label + " reference digest")
    origin = _string(reference["origin"], label + " reference origin")
    if not Path(origin).is_absolute():
        raise Refusal(f"{label} reference origin is absent")
    path = Path(_bounded_path(reference["path"], label + " reference path"))
    if not path.is_absolute():
        path = Path(reference_root) / path
    if not path.resolve().is_relative_to(Path(reference_root).resolve()):
        raise Refusal(f"{label} reference escapes the declared input root")
    raw, document = read_document_bytes(path, label + " reference")
    if _document_hash(raw) != reference["sha256"]:
        raise Refusal(f"{label} reference digest differs from actual bytes")
    return _object(document, label + " reference document")


def qualification_selection(packet: Any, *, reference_root=None,
                            expected_references=None) -> dict[str, Any]:
    """Validate the independently pinned original selection and owner succession."""
    packet = _fields(packet, {"schema", "target", "source", "stories", "authority_references",
        "owner_task_id", "approval_owner_task_id", "protection_snapshot", "controls",
        "qualification_only", "automatic"}, "qualification selection")
    if packet["schema"] != QUALIFICATION_SELECTION_SCHEMA or packet["stories"] != SELECTED_STORIES:
        raise Refusal("qualification selection is foreign")
    target = _fields(packet["target"], {"repository", "landing_branch", "protected"}, "selection target")
    if target != {"repository": "bryantharpeorg/ergane", "landing_branch": _declared_landing_branch(), "protected": True}:
        raise Refusal("qualification selection target differs")
    source = _fields(packet["source"], {"branch", "root_commit", "advancement"}, "selection source")
    _commit(source["root_commit"], "selection source root")
    if source["branch"] != target["landing_branch"] or source["advancement"] != "accepted_cohort_heads_only":
        raise Refusal("qualification selection source chain differs")
    controls = _fields(packet["controls"], {"starts_at", "expires_at", "max_attempts_per_story"}, "qualification controls")
    inert = _fields(packet["automatic"], set(COMPARISON_AUTHORITY), "qualification inert authority")
    if any(value is not False for value in inert.values()):
        raise Refusal("qualification inert authority grants an action")
    if (_utc(controls["starts_at"], "qualification start") >= _utc(controls["expires_at"], "qualification expiry")
            or type(controls["max_attempts_per_story"]) is not int or controls["max_attempts_per_story"] != 1
            or packet["qualification_only"] is not True or packet["automatic"] != COMPARISON_AUTHORITY):
        raise Refusal("qualification controls or inert authority differ")
    _comparison_protection(packet["protection_snapshot"], "qualification protection")
    original = _string(packet["approval_owner_task_id"], "qualification approval owner")
    current = _string(packet["owner_task_id"], "qualification current owner")
    references = _fields(packet["authority_references"], {"selection", "size_override", "successor"}, "qualification references")
    if reference_root is None or expected_references is None:
        raise Refusal("independently pinned qualification references are required")
    expected_references = _fields(expected_references, set(references), "independent qualification references")
    documents = {name: _comparison_reference(ref, expected_references[name], reference_root, name)
                 for name, ref in references.items()}
    selection, override, successor = (documents[name] for name in ("selection", "size_override", "successor"))
    if selection.get("owner_task_id") != original or override.get("owner_task_id") != original:
        raise Refusal("selection or size override approval owner differs")
    if (selection.get("state") != "USER_SELECTED_THREE_KNOWN_FIXES_FOR_DIRECTIONAL_PILOT"
            or selection.get("stories") != SELECTED_STORIES):
        raise Refusal("original three-story selection differs")
    if selection.get("assignment_clock_started") is not False or selection.get("source_or_criteria_frozen") is not False:
        raise Refusal("selection clock or freeze boundary already started")
    if selection.get("all_required_tests_judgment_and_protected_acceptance_preserved") is not True:
        raise Refusal("selection changes required protected acceptance")
    if selection.get("size_override") != {"path": references["size_override"]["origin"], "sha256": references["size_override"]["sha256"]}:
        raise Refusal("selection size override chain differs")
    if (override.get("state") != "USER_REQUESTED_THREE_FIX_DIRECTIONAL_PILOT_DEFERRED_TO_CONVENIENT_PILOT_PREPARATION_BOUNDARY"
            or type(override.get("pilot_story_count")) is not int or override["pilot_story_count"] != 3
            or override.get("previous_story_count") != 10):
        raise Refusal("original three-story size override differs")
    if (override.get("production_or_CI_changes") is not False
            or type(override.get("current_native_dispatches")) is not int or override["current_native_dispatches"] != 0
            or override.get("broader_0_7_resume_or_publication_authorized") is not False):
        raise Refusal("size override grants broader authority")
    if (successor.get("schema") != "ergane.operator.transfer-acceptance/1" or successor.get("state") != "ACCEPTED"
            or successor.get("owner_task_id") != current or successor.get("predecessor_task_id") != original):
        raise Refusal("successor owner chain differs")
    if successor.get("scope_unchanged") is not True or successor.get("approval_receipts_changed") is not False:
        raise Refusal("successor changes original approval scope")
    return dict(packet, receipt_sha256=hashlib.sha256(_canonical_bytes(packet)).hexdigest())


def _comparison_protection(value, label):
    value = _fields(value, {"workflow_sha256", "required_check", "full_parallel_push_protection"}, label)
    _digest(value["workflow_sha256"], label + " workflow digest")
    if value["required_check"] != "test" or value["full_parallel_push_protection"] is not True:
        raise Refusal(label + " must retain sole test context and full protected push")
    return value


def _comparison_pins(pins, now):
    if pins is None or now is None:
        raise Refusal("independent comparison pins and explicit clock are required")
    pins = _fields(pins, {"schema", "receipt_sha256", "proposal_sha256", "source", "target",
        "owner_task_id", "approval_owner_task_id", "controls", "references",
        "protection_snapshot", "receipt_protection_snapshot"}, "comparison pins")
    if pins["schema"] != "ergane.ci-evidence.comparison-pins/1":
        raise Refusal("comparison pins schema is foreign")
    for name in ("receipt_sha256", "proposal_sha256"):
        _digest(pins[name], "comparison pins " + name)
    _fields(pins["source"], {"branch", "root_commit", "advancement", "commit", "tree"}, "pinned comparison source")
    for key in ("root_commit", "commit", "tree"):
        _commit(pins["source"][key], "pinned comparison source " + key)
    target = _fields(pins["target"], {"repository", "landing_branch", "protected"}, "pinned comparison target")
    _string(target["repository"], "pinned comparison repository")
    if target["landing_branch"] != _declared_landing_branch() or target["protected"] is not True:
        raise Refusal("pinned comparison target is foreign")
    for key in ("owner_task_id", "approval_owner_task_id"):
        _string(pins[key], "pinned comparison " + key)
    _comparison_protection(pins["protection_snapshot"], "pinned comparison protection")
    _comparison_protection(pins["receipt_protection_snapshot"], "pinned receipt protection")
    controls = _fields(pins["controls"], {"starts_at", "expires_at", "max_attempts_per_story"}, "pinned comparison controls")
    starts, expires, current = (_utc(controls["starts_at"], "comparison start"),
        _utc(controls["expires_at"], "comparison expiry"), _utc(now, "comparison clock"))
    _integer(controls["max_attempts_per_story"], "comparison maximum attempts", 1)
    if starts >= expires or current < starts:
        raise Refusal("comparison clock is before its finite start")
    if current >= expires:
        raise Refusal("comparison authority has expired")
    return pins


def comparison_frozen(receipt: Any, receipt_bytes: bytes, *, pins=None, now=None,
                      reference_root=None) -> dict:
    pins = _comparison_pins(pins, now)
    if not isinstance(receipt_bytes, bytes):
        raise Refusal("comparison receipt bytes are required")
    try:
        decoded = partition._decode_json(receipt_bytes, "comparison receipt bytes")
    except partition.PartitionError as error:
        raise Refusal(str(error)) from error
    if decoded != receipt or _document_hash(receipt_bytes) != pins["receipt_sha256"]:
        raise Refusal("comparison receipt bytes do not match the independent pin or joined receipt")
    receipt = _object(receipt, "comparison receipt")
    if reference_root is None:
        raise Refusal("comparison reference root is required")
    if receipt.get("schema") == PROSPECTIVE_RECEIPT_SCHEMA:
        frozen = _validate_prospective_receipt(receipt)["frozen"]
        reference = frozen["activation_review"]
        references = _fields(pins["references"], {"activation_review"}, "legacy authority references")
        ref = references["activation_review"]
        if ref.get("origin") != reference["path"] or ref.get("sha256") != reference["review_packet_sha256"]:
            raise Refusal("legacy activation review reference changes original provenance")
        review = _comparison_reference(ref, references["activation_review"], reference_root, "legacy activation review")
        accessible = Path(ref["path"])
        if not accessible.is_absolute():
            accessible = Path(reference_root) / accessible
        raw = partition._read_bytes(accessible, "legacy activation review")
        _bind_review({"schema": PARALLEL_AUTHORITY_SCHEMA, **{key: frozen[key] for key in
            ("target", "changes", "protection_snapshot")},
            "activation_review": {**reference, "path": str(accessible)}}, review, raw)
        if (frozen["separate_operator_approval"]["approver"] != pins["approval_owner_task_id"]
                or pins["owner_task_id"] != pins["approval_owner_task_id"]):
            raise Refusal("legacy prospective approval owner differs")
    else:
        body = {k: v for k, v in receipt.items() if k != "receipt_sha256"}
        if qualification_selection(body, reference_root=reference_root,
                                   expected_references=pins["references"]) != receipt:
            raise Refusal("qualification receipt digest differs from actual selection bytes")
        frozen = receipt
        if any(frozen[key] != pins[key] for key in ("owner_task_id", "approval_owner_task_id")):
            raise Refusal("qualification receipt owner differs from independent pin")
    for key in ("target", "controls"):
        if frozen[key] != pins[key]:
            raise Refusal("comparison receipt " + key + " differs from independent pin")
    if frozen["source"] != {k: pins["source"][k] for k in ("branch", "root_commit", "advancement")}:
        raise Refusal("comparison receipt source differs from independent pin")
    if frozen["protection_snapshot"] != pins["receipt_protection_snapshot"]:
        raise Refusal("comparison receipt protection differs from independent pin")
    return frozen


def _comparison_blob(
    source_repository: Path, commit: str, path: str
) -> bytes:
    process = subprocess.run(
        ["git", "-C", str(source_repository), "show", f"{commit}:{path}"],
        capture_output=True,
    )
    if process.returncode != 0:
        raise Refusal(f"source commit does not contain {path}")
    return process.stdout


def bind_comparison_review(receipt: Any, receipt_bytes: bytes, review_packet: Any,
                           review_bytes: bytes, source_repository: Path, *,
                           pins=None, now=None, reference_root=None) -> dict[str, Any]:
    """Rebuild exact review material from pinned authority and immutable source."""
    try:
        decoded = partition._decode_json(review_bytes, "comparison review bytes")
    except (partition.PartitionError, TypeError) as error:
        raise Refusal("comparison review bytes do not decode") from error
    if decoded != review_packet:
        raise Refusal("comparison review bytes do not decode to the joined packet")
    frozen = comparison_frozen(receipt, receipt_bytes, pins=pins, now=now,
                               reference_root=reference_root)
    review_packet = _object(review_packet, "comparison review")
    if review_packet.get("source") != pins["source"]:
        raise Refusal("comparison source commit, root or branch is foreign")
    if review_packet.get("target") != frozen["target"]:
        raise Refusal("comparison target is foreign")
    try:
        expected, _ = prepare_activation._comparison_material(
            source_repository, receipt, receipt_bytes, frozen, pins)
    except prepare_activation.ActivationError as error:
        raise Refusal(str(error)) from error
    if review_packet.get("profiles") != expected["profiles"]:
        raise Refusal("comparison profile patch or template hash is foreign")
    if review_packet != expected:
        raise Refusal("comparison review receipt, owner, protection or inert contract differs")
    return review_packet


def evaluate_prospective_window(
    envelope: Any,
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
    """Evaluate a prospective cohort through the unchanged final gate."""
    envelope = _fields(
        envelope,
        {
            "schema",
            "prospective_receipt_sha256",
            "receipt",
            "authority",
            "matches",
        },
        "prospective derived pilot",
    )
    if envelope["schema"] != PROSPECTIVE_DERIVED_AUTHORITY_SCHEMA:
        raise Refusal("prospective derived pilot schema is foreign")
    _digest(
        envelope["prospective_receipt_sha256"],
        "prospective derived receipt_sha256",
    )
    receipt = _validate_prospective_receipt(envelope["receipt"])
    if receipt["receipt_sha256"] != envelope["prospective_receipt_sha256"]:
        raise Refusal("prospective derived authority is not linked to its receipt")
    if receipt["status"] != "COMPLETE" or not _complete_prospective_bindings(receipt):
        raise Refusal("prospective derived authority has incomplete bindings")
    _validate_authority(envelope["authority"])
    review_bytes = None if report_bytes is None else report_bytes.get("review")
    if isinstance(review_bytes, bytes):
        expected_envelope = derive_pilot_authority(
            receipt,
            _canonical_bytes(receipt),
            review_packet,
            review_bytes,
        )
        if envelope != expected_envelope:
            raise Refusal("prospective derived authority was substituted")
    if matches != envelope["matches"]:
        raise Refusal("prospective matching manifest was substituted")
    return evaluate_window(
        envelope["authority"],
        reported_decision,
        evidence,
        baseline,
        candidate,
        matches,
        review_packet,
        now,
        report_bytes=report_bytes,
    )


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
