"""US1: prospective cohort freezing and genuine PR binding."""

from __future__ import annotations

import copy
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from scripts.ci_evidence import delivery as delivery_module
from scripts.ci_evidence import evaluate_pilot
from scripts.ci_evidence import pilot_preflight as pilot
from tests.test_221_activation_patch import (
    TEMPLATE,
    _activation_baseline,
    _packet,
)
from tests.test_221_pilot_decision import _threshold_inputs
from tests.test_221_pilot_decision import _sha


TARGET_REPOSITORY = "example/ergane"
LANDING_BRANCH = "ergane-buildout"
START = "2026-10-10T00:00:00Z"
EXPIRY = "2026-10-12T00:00:00Z"


def _document_bytes(document: Any) -> bytes:
    return json.dumps(
        document,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _git(root: Path, *arguments: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(root), *arguments], text=True
    ).strip()


def _source_fixture(root: Path) -> tuple[Path, str]:
    root.mkdir(parents=True)
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.name", "Prospective Fixture")
    _git(root, "config", "user.email", "prospective@example.invalid")
    (root / "source.txt").write_text("frozen cohort root\n", encoding="utf-8")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "frozen source root")
    return root, _git(root, "rev-parse", "HEAD")


def _advance_source(root: Path, label: str) -> str:
    (root / f"{label}.txt").write_text(f"assignment {label}\n", encoding="utf-8")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", label)
    return _git(root, "rev-parse", "HEAD")


def _review(tmp_path: Path) -> tuple[Path, dict[str, Any], bytes]:
    from scripts.ci_evidence import prepare_activation

    baseline = _activation_baseline(
        tmp_path / "review-source", template_text=TEMPLATE.read_text(encoding="utf-8")
    )
    proposal = tmp_path / "proposal.json"
    proposal.write_text(json.dumps(_packet()), encoding="utf-8")
    review_dir = prepare_activation.prepare(
        baseline, proposal, tmp_path / "review"
    )
    raw = (review_dir / "review-packet.json").read_bytes()
    return review_dir, json.loads(raw), raw


def _story(index: int, side: str) -> dict[str, Any]:
    return {
        "story_id": f"239/{side}-{index}",
        "criterion_sha256": hashlib.sha256(
            f"criterion-{side}-{index}".encode("utf-8")
        ).hexdigest(),
        "trio_id": f"239/trio-{side}-{index}",
    }


def _declaration(
    review: Path, review_packet: dict[str, Any], source_root_commit: str
) -> dict[str, Any]:
    return {
        "schema": pilot.PROSPECTIVE_ADMISSION_SCHEMA,
        "target": {
            "repository": TARGET_REPOSITORY,
            "landing_branch": LANDING_BRANCH,
            "protected": True,
        },
        "source": {
            "branch": "main",
            "root_commit": source_root_commit,
            "advancement": "accepted_cohort_heads_only",
        },
        "changes": {
            "baseline_sha256": review_packet["baseline"]["workflow_sha256"],
            "candidate_sha256": review_packet["activation_patch"]["sha256"],
            "rollback_sha256": review_packet["rollback_patch"]["sha256"],
            "merge_group_sha256": "f" * 64,
        },
        "separate_operator_approval": {
            "status": "approved",
            "approver": "operator",
            "expires_at": EXPIRY,
        },
        "protection_snapshot": {
            "workflow_sha256": review_packet["baseline"]["workflow_sha256"],
            "required_check": "test",
            "full_parallel_push_protection": True,
        },
        "quality_contract": {
            "evidence_kind": "actual",
            "min_successful_pairs": 5,
            "thresholds": [
                {"metric": "pr_open_to_merged_at", "limit": 900.0},
                {"metric": "complete_delivery", "limit": 0.70},
                {"metric": "runner_minutes_per_merged_pr", "limit": 1.20},
            ],
        },
        "cohort": {
            "label": "prospective-239-us1",
            "pairs": [
                {
                    "label": str(index),
                    "baseline_story": _story(index, "baseline"),
                    "candidate_story": _story(index, "candidate"),
                }
                for index in range(5)
            ],
            "matching_rules": {"one_to_one": True},
        },
        "activation_review": {
            "path": str(review / "review-packet.json"),
            "review_packet_sha256": _sha256(
                (review / "review-packet.json").read_bytes()
            ),
        },
        "controls": {
            "starts_at": START,
            "expires_at": EXPIRY,
            "max_attempts_per_story": 4,
        },
    }


def _admit(tmp_path: Path) -> tuple[dict[str, Any], bytes, Path, dict[str, Any], bytes, str, Path]:
    review_dir, review_packet, review_bytes = _review(tmp_path / "activation")
    source, root_commit = _source_fixture(tmp_path / "source")
    declaration = _declaration(review_dir, review_packet, root_commit)
    receipt = pilot.admit_prospective(
        declaration, START, review_packet, review_bytes
    )
    return (
        receipt,
        _document_bytes(receipt),
        review_dir,
        review_packet,
        review_bytes,
        root_commit,
        source,
    )


def _observation(
    receipt: dict[str, Any],
    pair_label: str,
    side: str,
    *,
    pr: int,
    assignment_id: str,
    attempt_id: str,
    base_commit: str,
    head_commit: str,
    state: str = "bound",
) -> dict[str, Any]:
    pair_index = int(pair_label)
    return {
        "schema": pilot.PROSPECTIVE_BINDING_SCHEMA,
        "pair_label": pair_label,
        "side": side,
        "story_id": f"239/{side}-{pair_index}",
        "assignment": {
            "id": assignment_id,
            "base_commit": base_commit,
            "head_commit": head_commit,
        },
        "attempt": {
            "id": attempt_id,
            "state": state,
            "evidence_sha256": hashlib.sha256(
                f"evidence-{attempt_id}".encode("utf-8")
            ).hexdigest(),
        },
        "pr": {"number": pr, "head_commit": head_commit},
        "target_repository": receipt["frozen"]["target"]["repository"],
    }


def _complete_receipt(
    tmp_path: Path,
) -> tuple[dict[str, Any], bytes, dict[str, Any], dict[str, Any], bytes, Path, Path]:
    receipt, receipt_bytes, review_dir, review_packet, review_bytes, root, source = _admit(tmp_path)
    current_bytes = receipt_bytes
    current = receipt
    previous_head = root
    for pair_index in range(5):
        for side, offset in (("baseline", 0), ("candidate", 500)):
            for state_index, state in enumerate(("failed", "unfinished", "rejected"), 1):
                observation_head = _advance_source(
                    source, f"{pair_index}-{side}-{state}"
                )
                observation = _observation(
                    current,
                    str(pair_index),
                    side,
                    pr=900 + offset + pair_index * 4 + state_index,
                    assignment_id=f"assignment-{pair_index}-{side}-{state_index}",
                    attempt_id=f"attempt-{pair_index}-{side}-{state_index}",
                    base_commit=previous_head,
                    head_commit=observation_head,
                    state=state,
                )
                current, current_bytes = pilot.bind_prospective(
                    current, current_bytes, observation, START, source
                )
            successful_head = _advance_source(
                source, f"{pair_index}-{side}-success"
            )
            successful = _observation(
                current,
                str(pair_index),
                side,
                pr=100 + offset + pair_index,
                assignment_id=f"assignment-{pair_index}-{side}-4",
                attempt_id=f"attempt-{pair_index}-{side}-4",
                base_commit=previous_head,
                head_commit=successful_head,
                state="bound",
            )
            current, current_bytes = pilot.bind_prospective(
                current, current_bytes, successful, START, source
            )
            previous_head = successful_head
    return current, current_bytes, current, review_packet, review_bytes, review_dir, source


def _replace_identity(value: Any, old: str, new: str) -> Any:
    if value == old:
        return new
    if isinstance(value, dict):
        return {key: _replace_identity(item, old, new) for key, item in value.items()}
    if isinstance(value, list):
        return [_replace_identity(item, old, new) for item in value]
    return value


def _align_fixture_heads(
    inputs: tuple[Any, ...], prefix: str, receipt: dict[str, Any]
) -> tuple[Any, ...]:
    bindings = {
        (binding["pair_label"], binding["side"]): binding
        for binding in receipt["bindings"]
    }
    for index in range(5):
        old = _sha(prefix, index)
        new = bindings[(str(index), "baseline" if prefix == "b" else "candidate")][
            "pr"
        ]["head_commit"]
        inputs = tuple(_replace_identity(item, old, new) for item in inputs)
    return inputs


def test_prospective_freeze_is_hashed_closed_and_has_no_real_pr_claims(
    tmp_path: Path,
) -> None:
    review_dir, review_packet, review_bytes = _review(tmp_path / "activation")
    source, root_commit = _source_fixture(tmp_path / "source")
    declaration = _declaration(review_dir, review_packet, root_commit)

    receipt = pilot.admit_prospective(
        declaration, START, review_packet, review_bytes
    )
    replay = pilot.admit_prospective(
        declaration, START, review_packet, review_bytes
    )

    assert receipt == replay
    assert receipt["schema"] == pilot.PROSPECTIVE_RECEIPT_SCHEMA
    assert receipt["status"] == "AWAITING_ASSIGNMENT"
    assert len(receipt["frozen"]["cohort"]["pairs"]) == 5
    assert receipt["attempts"] == []
    assert receipt["bindings"] == []
    assert len(receipt["receipt_sha256"]) == 64
    assert receipt["automatic"] == pilot.NO_AUTOMATIC_ACTIONS

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            assert not any(key.endswith("_pr") for key in value)
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)

    walk(receipt["frozen"])

    changed = copy.deepcopy(declaration)
    changed["cohort"]["pairs"][0]["baseline_story"]["story_id"] = "changed"
    changed_receipt = pilot.admit_prospective(
        changed, START, review_packet, review_bytes
    )
    assert changed_receipt["receipt_sha256"] != receipt["receipt_sha256"]

    before_start = pilot.admit_prospective(
        declaration, "2026-10-09T23:59:59Z", review_packet, review_bytes
    )
    assert before_start["status"] == "AWAITING_START"

    with pytest.raises(pilot.Refusal, match="prospective control has expired"):
        pilot.admit_prospective(
            declaration, EXPIRY, review_packet, review_bytes
        )


def test_binding_is_append_only_and_retains_failures_and_source_chain(
    tmp_path: Path,
) -> None:
    receipt, receipt_bytes, *_ = _admit(tmp_path)
    source = tmp_path / "source"
    root = receipt["frozen"]["source"]["root_commit"]
    first_failed_head = _advance_source(source, "0-baseline-failed")
    first_failed = _observation(
        receipt,
        "0",
        "baseline",
        pr=100,
        assignment_id="assignment-0-baseline-1",
        attempt_id="attempt-0-baseline-1",
        base_commit=root,
        head_commit=first_failed_head,
        state="failed",
    )
    receipt_one, receipt_one_bytes = pilot.bind_prospective(
        receipt, receipt_bytes, first_failed, START, source
    )
    assert receipt_one["attempts"][0]["attempt"]["id"] == "attempt-0-baseline-1"
    assert receipt_one["attempts"][0]["attempt"]["state"] == "failed"
    assert receipt_one["bindings"] == []

    first_success_head = _advance_source(source, "0-baseline-success")
    first_success = _observation(
        receipt_one,
        "0",
        "baseline",
        pr=101,
        assignment_id="assignment-0-baseline-2",
        attempt_id="attempt-0-baseline-2",
        base_commit=root,
        head_commit=first_success_head,
    )
    receipt_two, receipt_two_bytes = pilot.bind_prospective(
        receipt_one, receipt_one_bytes, first_success, START, source
    )
    assert [attempt["attempt"]["id"] for attempt in receipt_two["attempts"]] == [
        "attempt-0-baseline-1",
        "attempt-0-baseline-2",
    ]
    assert receipt_two["bindings"][0]["pr"]["number"] == 101
    assert receipt_two["bindings"][0]["attempt_ids"] == [
        "attempt-0-baseline-1",
        "attempt-0-baseline-2",
    ]

    descendant_head = _advance_source(source, "0-candidate-success")
    chained = _observation(
        receipt_two,
        "0",
        "candidate",
        pr=600,
        assignment_id="assignment-0-candidate-1",
        attempt_id="attempt-0-candidate-1",
        base_commit=first_success_head,
        head_commit=descendant_head,
    )
    chained_receipt, chained_bytes = pilot.bind_prospective(
        receipt_two, receipt_two_bytes, chained, START, source
    )
    assert chained_receipt["bindings"][-1]["assignment"]["base_commit"] == first_success_head

    replay = pilot.bind_prospective(
        receipt_two,
        receipt_two_bytes,
        first_success,
        START,
        source,
    )
    assert replay["status"] == "REFUSED"
    assert replay["safety_failures"] == ["attempt:replay"]

    unrelated = _advance_source(source, "unrelated")
    foreign_base = _observation(
        chained_receipt,
        "1",
        "baseline",
        pr=102,
        assignment_id="assignment-1-baseline-1",
        attempt_id="attempt-1-baseline-1",
        base_commit=unrelated,
        head_commit=_advance_source(source, "foreign-head"),
    )
    refused = pilot.bind_prospective(
        chained_receipt, chained_bytes, foreign_base, START, source
    )
    assert refused["status"] == "REFUSED"
    assert "source:base-not-allowed" in refused["safety_failures"]

    modified = copy.deepcopy(chained_receipt)
    modified["frozen"]["cohort"]["label"] = "changed"
    modified_result = pilot.bind_prospective(
        modified, chained_bytes, foreign_base, START, source
    )
    assert modified_result["safety_failures"] == ["receipt:bytes-mismatch"]

    reformatted = json.dumps(chained_receipt, sort_keys=True) + "\n"
    reformatted_result = pilot.bind_prospective(
        chained_receipt, reformatted.encode("utf-8"), foreign_base, START, source
    )
    assert reformatted_result["safety_failures"] == ["receipt:bytes-mismatch"]


def test_real_boundary_refuses_duplicate_foreign_drift_expiry_and_exhaustion(
    tmp_path: Path,
) -> None:
    receipt, receipt_bytes, *_ = _admit(tmp_path)
    source = tmp_path / "source"
    root = receipt["frozen"]["source"]["root_commit"]
    head = _advance_source(source, "story-head")

    foreign = _observation(
        receipt, "0", "baseline", pr=100,
        assignment_id="assignment", attempt_id="attempt",
        base_commit=root, head_commit=head,
    )
    foreign["target_repository"] = "foreign/repository"
    assert pilot.bind_prospective(
        receipt, receipt_bytes, foreign, START, source
    )["safety_failures"] == ["target:mismatch"]

    drift = _observation(
        receipt, "0", "candidate", pr=100,
        assignment_id="assignment", attempt_id="attempt",
        base_commit=root, head_commit=head,
    )
    drift["story_id"] = "239/baseline-0"
    assert pilot.bind_prospective(
        receipt, receipt_bytes, drift, START, source
    )["safety_failures"] == ["story:fingerprint-mismatch"]

    missing = _observation(
        receipt, "0", "baseline", pr=100,
        assignment_id="", attempt_id="attempt",
        base_commit=root, head_commit=head,
    )
    assert pilot.bind_prospective(
        receipt, receipt_bytes, missing, START, source
    )["safety_failures"] == ["assignment:missing-id"]

    duplicate_pr = _observation(
        receipt, "0", "baseline", pr=100,
        assignment_id="assignment", attempt_id="attempt",
        base_commit=root, head_commit=head,
    )
    bound, bound_bytes = pilot.bind_prospective(
        receipt, receipt_bytes, duplicate_pr, START, source
    )
    duplicate_head = _advance_source(source, "duplicate-head")
    duplicate = _observation(
        bound, "1", "baseline", pr=100,
        assignment_id="assignment-2", attempt_id="attempt-2",
        base_commit=root, head_commit=duplicate_head,
    )
    assert pilot.bind_prospective(
        bound, bound_bytes, duplicate, START, source
    )["safety_failures"] == ["pr:duplicate"]

    expired = _observation(
        bound, "1", "candidate", pr=600,
        assignment_id="assignment-3", attempt_id="attempt-3",
        base_commit=root, head_commit=duplicate_head,
    )
    assert pilot.bind_prospective(
        bound, bound_bytes, expired, EXPIRY, source
    )["safety_failures"] == ["control:expired"]

    allowance_receipt, allowance_bytes = bound, bound_bytes
    for attempt_number in (1, 2, 3, 4):
        allowance_head = _advance_source(source, f"allowance-{attempt_number}")
        allowance_attempt = _observation(
            allowance_receipt, "1", "candidate", pr=600 + attempt_number,
            assignment_id=f"assignment-allowance-{attempt_number}",
            attempt_id=f"attempt-allowance-{attempt_number}",
            base_commit=root, head_commit=allowance_head,
            state="unfinished",
        )
        allowance_receipt, allowance_bytes = pilot.bind_prospective(
            allowance_receipt, allowance_bytes, allowance_attempt, START, source
        )
    exhausted_head = _advance_source(source, "allowance-exhausted")
    exhausted = _observation(
        allowance_receipt, "1", "candidate", pr=610,
        assignment_id="assignment-allowance-3", attempt_id="attempt-allowance-3",
        base_commit=root, head_commit=exhausted_head,
        state="unfinished",
    )
    assert pilot.bind_prospective(
        allowance_receipt, allowance_bytes, exhausted, START, source
    )["safety_failures"] == ["attempt:allowance-exhausted"]


def test_complete_bindings_derive_schema2_authority_and_preserve_final_gate(
    tmp_path: Path,
) -> None:
    receipt, receipt_bytes, completed, review_packet, review_bytes, review_dir, source = _complete_receipt(
        tmp_path
    )
    envelope = pilot.derive_pilot_authority(
        completed, receipt_bytes, review_packet, review_bytes
    )

    incomplete = copy.deepcopy(completed)
    incomplete["bindings"].pop()
    incomplete["status"] = "AWAITING_ASSIGNMENT"
    incomplete["evidence_sha256"] = _sha256(
        _document_bytes(
            {
                "attempts": incomplete["attempts"],
                "bindings": incomplete["bindings"],
            }
        )
    )
    with pytest.raises(pilot.Refusal, match="prospective cohort is incomplete"):
        pilot.derive_pilot_authority(
            incomplete, _document_bytes(incomplete), review_packet, review_bytes
        )

    assert envelope["schema"] == pilot.PROSPECTIVE_DERIVED_AUTHORITY_SCHEMA
    assert envelope["prospective_receipt_sha256"] == receipt["receipt_sha256"]
    assert envelope["authority"]["schema"] == pilot.PARALLEL_AUTHORITY_SCHEMA
    assert pilot._validate_authority(envelope["authority"]) == envelope["authority"]
    assert len(envelope["matches"]["pairs"]) == 5
    assert len(completed["attempts"]) == 40
    assert {attempt["attempt"]["state"] for attempt in completed["attempts"]} == {
        "failed",
        "unfinished",
        "rejected",
        "bound",
    }

    delivery = delivery_module
    baseline, candidate = _threshold_inputs()
    baseline = _align_fixture_heads(baseline, "b", completed)
    candidate = _align_fixture_heads(candidate, "c", completed)
    baseline_report = delivery.import_cohort(*baseline)
    candidate_report = delivery.import_cohort(*candidate)
    reported_decision = evaluate_pilot.evaluate_pilot(
        baseline_report, candidate_report, envelope["matches"], "actual"
    )
    evidence = {
        "schema": pilot.WINDOW_EVIDENCE_SCHEMA,
        "reports_sha256": {
            "baseline": pilot._document_hash(_document_bytes(baseline_report)),
            "candidate": pilot._document_hash(_document_bytes(candidate_report)),
            "matches": pilot._document_hash(_document_bytes(envelope["matches"])),
            "decision": pilot._document_hash(_document_bytes(reported_decision)),
            "review": pilot._document_hash(review_bytes),
        },
        "paths": {
            "baseline": "baseline.json",
            "candidate": "candidate.json",
            "matches": "matches.json",
            "review": str(review_dir / "review-packet.json"),
        },
    }
    report_bytes = {
        "baseline": _document_bytes(baseline_report),
        "candidate": _document_bytes(candidate_report),
        "matches": _document_bytes(envelope["matches"]),
        "decision": _document_bytes(reported_decision),
        "review": review_bytes,
    }

    substituted = copy.deepcopy(envelope)
    substituted["authority"]["cohort"]["pairs"][0]["baseline_pr"] = 999
    with pytest.raises(pilot.Refusal, match="derived authority was substituted"):
        pilot.evaluate_prospective_window(
            substituted,
            reported_decision,
            evidence,
            baseline_report,
            candidate_report,
            envelope["matches"],
            review_packet,
            EXPIRY,
            report_bytes=report_bytes,
        )

    result = pilot.evaluate_prospective_window(
        envelope,
        reported_decision,
        evidence,
        baseline_report,
        candidate_report,
        envelope["matches"],
        review_packet,
        EXPIRY,
        report_bytes=report_bytes,
    )
    assert result["status"] == "KEEP_ACTIVE_REQUESTED"
    assert result["window_expired"] is True
    assert result["prohibited"] == ["automatic_renewal", "promote", "publish", "tag"]
    assert reported_decision["decision"] == "PASS"

    missing = dict(report_bytes)
    missing["decision"] = None
    missing_result = pilot.evaluate_prospective_window(
        envelope,
        reported_decision,
        evidence,
        baseline_report,
        candidate_report,
        envelope["matches"],
        review_packet,
        EXPIRY,
        report_bytes=missing,
    )
    assert missing_result["status"] == "HOLD"
    assert "evidence:missing:bytes" in missing_result["safety_failures"]
