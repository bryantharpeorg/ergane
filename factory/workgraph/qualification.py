"""Qualification packet for the approved private non-landing pilot."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from factory.mergequeue.governance import APPROVED_TARGET


PRIVATE_IDENTITY_FIELDS = (
    "account",
    "target",
    "confinement",
    "refresh",
    "stop",
)

MATRIX_CASES = (
    "startup-refusal",
    "retry",
    "auth-refusal",
    "question",
    "timeout-cancel",
    "route-transition",
)

LADDER_FIELDS = (
    "selected",
    "persona",
    "model",
    "route",
    "judge",
    "stop",
    "bounds_retained",
    "per_use_approval",
    "absent_control",
    "disabled_control",
    "exhausted_control",
)

EVENT_FIELDS = (
    "codex_version",
    "stdout_path",
    "stderr_path",
    "stdout_stderr_separated",
    "decoding_complete",
)

PUBLIC_FIELDS = (
    "separate",
    "pr_head",
    "merge_group_check",
    "required_check_conclusion",
    "merged_commit",
    "merged_git_identity",
    "no_account_backed_private_landing",
)


class QualificationStatus(StrEnum):
    """Rollout decision made from packet evidence only."""

    PASSED = "PASSED"
    HELD = "HELD"


@dataclass(frozen=True)
class QualificationPacket:
    """Redacted private execution and independently derived public landing."""

    private_execution: dict[str, object]
    matrix: list[dict[str, object]]
    ladder: dict[str, object]
    event_fixture: dict[str, object]
    public_landing: dict[str, object]
    future_default_unchanged: bool


@dataclass(frozen=True)
class QualificationEvaluation:
    """The rollout decision and the evidence facts it refused on."""

    status: QualificationStatus
    reasons: tuple[str, ...]


def _missing_values(record: dict[str, object], fields: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(
        field
        for field in fields
        if record.get(field) is None or record.get(field) == ""
    )


def evaluate_qualification_packet(packet: QualificationPacket) -> QualificationEvaluation:
    """Hold rollout unless every required execution and landing fact is present.

    This function reads no process state and has no default-switch path. A
    missing fact is evidence absence, not permission to infer one.
    """
    reasons: list[str] = []
    record = packet.private_execution

    for field in PRIVATE_IDENTITY_FIELDS:
        if record.get(field) in (None, ""):
            reasons.append(f"missing private {field}")
    if record.get("route") != "subscription":
        reasons.append("private route is not subscription")
    if record.get("halt_after_pass") is not True:
        reasons.append("private run is not frozen at halt_after_pass")
    if record.get("worker") in (None, ""):
        reasons.append("missing worker identity")
    if record.get("codex_cli") in (None, ""):
        reasons.append("missing codex CLI identity")
    if record.get("model") in (None, ""):
        reasons.append("missing model identity")
    if record.get("story") in (None, ""):
        reasons.append("missing story identity")
    if record.get("attempt") in (None, ""):
        reasons.append("missing attempt identity")
    if record.get("judge") != "independent-gateway-judge":
        reasons.append("missing independent judge identity")
    if record.get("target") != APPROVED_TARGET:
        reasons.append(f"private target is not {APPROVED_TARGET}")
    if record.get("stop") != "PASSED":
        reasons.append("private run did not stop at PASSED")
    if record.get("worktree_removed") is not True:
        reasons.append("private worktree was not removed")
    if record.get("landing_actions") != []:
        reasons.append("a private landing action was attempted")

    cases = {str(row.get("case")) for row in packet.matrix}
    if tuple(case for case in MATRIX_CASES if case not in cases):
        reasons.append("missing pilot matrix evidence")
    if any(
        row.get("attempt") in (None, "")
        or row.get("outcome") in (None, "")
        or row.get("residue") != "clean"
        for row in packet.matrix
    ):
        reasons.append("pilot matrix is not attempt-attributable or residue-clean")

    if _missing_values(packet.ladder, LADDER_FIELDS):
        reasons.append("missing ladder evidence")
    elif packet.ladder.get("per_use_approval") is not False:
        reasons.append("ladder requires per-use approval")

    event_missing = _missing_values(packet.event_fixture, EVENT_FIELDS)
    if event_missing:
        reasons.append("missing event fixture evidence")
    elif packet.event_fixture.get("decoding_complete") is not True:
        reasons.append("event fixture is not decoding-complete")

    public_missing = _missing_values(packet.public_landing, PUBLIC_FIELDS)
    if public_missing:
        reasons.append("missing public landing evidence")
        reasons.extend(f"missing public landing {field}" for field in public_missing)
    elif packet.public_landing.get("no_account_backed_private_landing") is not True:
        reasons.append("public landing record does not separate private execution")

    if not packet.future_default_unchanged:
        reasons.append("future default changed")

    return QualificationEvaluation(
        status=QualificationStatus.HELD if reasons else QualificationStatus.PASSED,
        reasons=tuple(reasons),
    )
