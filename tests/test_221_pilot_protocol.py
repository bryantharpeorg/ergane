"""US3: bounded pilot authority, containment and end-of-window transitions."""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from scripts.ci_evidence import evaluate_pilot


REPO_ROOT = Path(__file__).resolve().parent.parent
PROTOCOL_PATH = REPO_ROOT / "scripts" / "ci_evidence" / "pilot_preflight.py"


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


PROTOCOL = _load_module("pilot_preflight_221", PROTOCOL_PATH)
US1 = _load_module("us1_pilot_fixture", REPO_ROOT / "tests/test_221_pilot_decision.py")
US2 = _load_module("us2_activation_fixture", REPO_ROOT / "tests/test_221_activation_patch.py")
DELIVERY = US1._load(
    "us3_delivery_fixture", str(REPO_ROOT / "scripts/ci_evidence/delivery.py")
)


def _sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _document_bytes(document: Any) -> bytes:
    return json.dumps(
        document,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _document_hash(document: Any) -> str:
    return _sha256(_document_bytes(document))


def _write_document(path: Path, document: Any) -> Path:
    path.write_bytes(_document_bytes(document))
    return path


def _review(tmp_path: Path) -> Path:
    return US2._prepare(tmp_path / "activation-review")


def _authority(review: Path) -> dict[str, Any]:
    packet: dict[str, Any] = {
        "schema": "ergane.ci-evidence.pilot-authority/1",
        "target": {
            "repository": "bryantharpeorg/ergane",
            "landing_branch": "ergane-buildout",
            "protected": True,
        },
        "changes": {
            "baseline_sha256": "b" * 64,
            "candidate_sha256": "c" * 64,
            "rollback_sha256": "d" * 64,
        },
        "separate_operator_approval": {
            "status": "approved",
            "approver": "operator",
            "expires_at": "2026-10-03T00:00:00Z",
        },
        "protection_snapshot": {
            "workflow_sha256": "e" * 64,
            "required_check": "test",
            "serial_push_protection": True,
        },
        "cohort": {
            "label": "frozen-us3-cohort",
            "pairs": [
                {
                    "label": f"pair-{index}",
                    "baseline_pr": 100 + index,
                    "candidate_pr": 300 + index,
                }
                for index in range(5)
            ],
            "matching_rules": {
                "one_to_one": True,
                "successful_landings_only": True,
            },
        },
        "observation_limit": {
            "min_successful_pairs": 5,
            "max_attempts": 7,
            "max_queue_response_seconds": 3600,
        },
        "activation_review": {
            "path": str(review / "review-packet.json"),
            "review_packet_sha256": _sha256((review / "review-packet.json").read_bytes()),
        },
        "stop_conditions": {
            "aggregate_must_be_truthful": True,
            "coverage_must_not_be_reduced": True,
            "revision_must_match": True,
            "queue_response_seconds": 3600,
        },
        "expires_at": "2026-10-03T00:00:00Z",
    }
    return packet


def _missing(packet: dict[str, Any], field: str) -> dict[str, Any]:
    value = copy.deepcopy(packet)
    parent: Any = value
    parts = field.split(".")
    for part in parts[:-1]:
        parent = parent[part]
    del parent[parts[-1]]
    return value


def test_authority_requires_exact_bounded_fields_and_refuses_stale(
    tmp_path: Path,
) -> None:
    packet = _authority(_review(tmp_path))
    now = "2026-10-02T00:00:00Z"
    authorized = PROTOCOL.authorize(packet, now)
    assert authorized["status"] == "AUTHORIZED"
    assert authorized["admission"] == "OPEN_UNTIL_EXPIRY"

    required_fields = (
        "schema",
        "target.repository",
        "target.landing_branch",
        "target.protected",
        "changes.baseline_sha256",
        "changes.candidate_sha256",
        "changes.rollback_sha256",
        "separate_operator_approval.status",
        "separate_operator_approval.approver",
        "separate_operator_approval.expires_at",
        "protection_snapshot.workflow_sha256",
        "protection_snapshot.required_check",
        "protection_snapshot.serial_push_protection",
        "cohort.label",
        "cohort.pairs",
        "cohort.matching_rules.one_to_one",
        "observation_limit.min_successful_pairs",
        "observation_limit.max_attempts",
        "observation_limit.max_queue_response_seconds",
        "activation_review.path",
        "activation_review.review_packet_sha256",
        "stop_conditions.queue_response_seconds",
        "expires_at",
    )
    for field in required_fields:
        with pytest.raises(PROTOCOL.Refusal, match="requires|must"):
            PROTOCOL.authorize(_missing(packet, field), now)

    unknown = copy.deepcopy(packet)
    unknown["arbitrary_authority"] = True
    with pytest.raises(PROTOCOL.Refusal, match="unexpected fields"):
        PROTOCOL.authorize(unknown, now)

    wrong_branch = copy.deepcopy(packet)
    wrong_branch["target"]["landing_branch"] = "main"
    with pytest.raises(PROTOCOL.Refusal, match="manifest-declared landing branch"):
        PROTOCOL.authorize(wrong_branch, now)

    widened = copy.deepcopy(packet)
    widened["observation_limit"]["max_queue_response_seconds"] = 7200
    widened["stop_conditions"]["queue_response_seconds"] = 7200
    with pytest.raises(PROTOCOL.Refusal, match="queue response"):
        PROTOCOL.authorize(widened, now)

    stale = copy.deepcopy(packet)
    stale["separate_operator_approval"]["status"] = "pending"
    with pytest.raises(PROTOCOL.Refusal, match="separate Operator approval"):
        PROTOCOL.authorize(stale, now)

    expired = copy.deepcopy(packet)
    expired["expires_at"] = "2026-10-01T00:00:00Z"
    expired["separate_operator_approval"]["expires_at"] = expired["expires_at"]
    with pytest.raises(PROTOCOL.Refusal, match="pilot approval is expired"):
        PROTOCOL.authorize(expired, now)


def test_bounded_reader_refuses_duplicate_nonfinite_unsafe_and_unknown(
    tmp_path: Path,
) -> None:
    duplicate = tmp_path / "duplicate.json"
    duplicate.write_text('{"schema":"a","schema":"a"}', encoding="utf-8")
    with pytest.raises(PROTOCOL.Refusal, match="duplicate JSON key"):
        PROTOCOL.read_document(duplicate, "duplicate input")

    nonfinite = tmp_path / "nonfinite.json"
    nonfinite.write_text('{"value":NaN}', encoding="utf-8")
    with pytest.raises(PROTOCOL.Refusal, match="non-finite JSON"):
        PROTOCOL.read_document(nonfinite, "non-finite input")

    target = tmp_path / "target.json"
    target.write_text("{}", encoding="utf-8")
    linked = tmp_path / "linked.json"
    linked.symlink_to(target)
    with pytest.raises(PROTOCOL.Refusal, match="unsafe traversal or symlink"):
        PROTOCOL.read_document(linked, "symlink input")


def _git(root: Path, *arguments: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(root), *arguments], text=True
    ).strip()


def _commit_hash_sha256(root: Path) -> str:
    commit = _git(root, "rev-parse", "HEAD")
    return _sha256(commit.encode("utf-8"))


def test_offline_paired_changes_detect_combined_merge_failure(
    tmp_path: Path,
) -> None:
    fixture = tmp_path / "paired-changes"
    fixture.mkdir()
    detector = fixture / "detector.py"
    detector.write_text(
        "from pathlib import Path\n"
        "features = [name for name in ('feature-a', 'feature-b') "
        "if Path(name).exists()]\n"
        "raise SystemExit(0 if len(features) <= 1 else 1)\n",
        encoding="utf-8",
    )
    _git(fixture, "init", "-q", "-b", "main")
    _git(fixture, "config", "user.name", "US3 Fixture")
    _git(fixture, "config", "user.email", "us3@example.invalid")
    _git(fixture, "add", "-A")
    _git(fixture, "commit", "-qm", "base")
    baseline_hash = _commit_hash_sha256(fixture)

    def run_detector() -> int:
        return subprocess.run(
            [sys.executable, str(detector)],
            cwd=fixture,
            capture_output=True,
            check=False,
        ).returncode

    _git(fixture, "checkout", "-q", "-b", "feature-a")
    (fixture / "feature-a").write_text("a\n", encoding="utf-8")
    _git(fixture, "add", "-A")
    _git(fixture, "commit", "-qm", "feature a")
    assert run_detector() == 0

    _git(fixture, "checkout", "-q", "main")
    _git(fixture, "checkout", "-q", "-b", "feature-b")
    (fixture / "feature-b").write_text("b\n", encoding="utf-8")
    _git(fixture, "add", "-A")
    _git(fixture, "commit", "-qm", "feature b")
    assert run_detector() == 0
    candidate_hash = _commit_hash_sha256(fixture)

    _git(fixture, "merge", "--no-ff", "-q", "feature-a")
    combined_exit = run_detector()
    assert combined_exit == 1
    merge_group_hash = _commit_hash_sha256(fixture)
    assert merge_group_hash != candidate_hash

    authority = _authority(_review(tmp_path))
    authority["changes"].update(
        baseline_sha256=baseline_hash,
        candidate_sha256=candidate_hash,
        rollback_sha256=baseline_hash,
    )
    result = {
        "schema": "ergane.ci-evidence.pilot-result/1",
        "event": "merge_group",
        "base_sha256": baseline_hash,
        "candidate_sha256": candidate_hash,
        "merge_group_sha256": merge_group_hash,
        "exit_code": combined_exit,
        "evidence_paths": [".pilot/merge-group-result.json"],
    }
    summary = PROTOCOL.evaluate_speculative_merge(
        authority, result, "2026-10-02T00:00:00Z"
    )
    assert summary["status"] == "SAFETY_STOP"
    assert summary["safety_failures"] == ["speculative_merge:failed"]
    assert summary["admission"] == "STOPPED"
    assert summary["evidence"] == {
        "preserved": True,
        "paths": [".pilot/merge-group-result.json"],
    }
    assert summary["rollback"] == {
        "mode": "normal_protected_change",
        "sha256": baseline_hash,
        "if_gate_fails": "hold_queue_and_request_separately_approved_repair",
    }
    assert summary["automatic"] == {
        "bypass_protection": False,
        "retry_unchanged": False,
        "requeue_unchanged": False,
    }

    pr_head = copy.deepcopy(result)
    pr_head["event"] = "pull_request"
    pr_head["exit_code"] = 0
    with pytest.raises(PROTOCOL.Refusal, match="PR-head result cannot substitute"):
        PROTOCOL.evaluate_speculative_merge(authority, pr_head, "2026-10-02T00:00:00Z")


def _observation() -> dict[str, Any]:
    return {
        "schema": "ergane.ci-evidence.pilot-observation/1",
        "candidate_sha256": "c" * 64,
        "observed_candidate_sha256": "c" * 64,
        "collector_artifact": {"present": True},
        "aggregate_result": {"status": "success", "tests_executed": True},
        "coverage_maintained": True,
        "queue_response_seconds": 3600,
        "evidence_paths": [".pilot/collector.json", ".pilot/aggregate.json"],
        "pr_head_attempted": False,
    }


@pytest.mark.parametrize(
    ("mutate", "failure"),
    [
        ("false_green_aggregate", "aggregate:false-green"),
        ("coverage_loss", "coverage:reduced"),
        ("wrong_revision", "revision:wrong"),
        ("missing_collector", "collector:missing"),
        ("late_queue", "queue:over-60-minutes"),
    ],
)
def test_containment_stops_admission_and_requires_protected_rollback(
    mutate: str, failure: str, tmp_path: Path
) -> None:
    packet = _authority(_review(tmp_path))
    observation = _observation()
    if mutate == "false_green_aggregate":
        observation["aggregate_result"]["tests_executed"] = False
    elif mutate == "coverage_loss":
        observation["coverage_maintained"] = False
    elif mutate == "wrong_revision":
        observation["observed_candidate_sha256"] = "1" * 64
    elif mutate == "missing_collector":
        observation["collector_artifact"]["present"] = False
    elif mutate == "late_queue":
        observation["queue_response_seconds"] = 3601

    summary = PROTOCOL.contain_failure(packet, observation)
    assert summary["status"] == "SAFETY_STOP"
    assert failure in summary["safety_failures"]
    assert summary["admission"] == "STOPPED"
    assert summary["evidence"] == {
        "preserved": True,
        "paths": observation["evidence_paths"],
    }
    assert summary["rollback"] == {
        "mode": "normal_protected_change",
        "sha256": packet["changes"]["rollback_sha256"],
        "if_gate_fails": "hold_queue_and_request_separately_approved_repair",
    }
    assert summary["automatic"] == {
        "bypass_protection": False,
        "retry_unchanged": False,
        "requeue_unchanged": False,
    }


def _pilot_evidence(
    tmp_path: Path,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any], Path]:
    baseline_inputs, candidate_inputs = US1._threshold_inputs()
    baseline = DELIVERY.import_cohort(*baseline_inputs)
    candidate = DELIVERY.import_cohort(*candidate_inputs)
    matches = US1._matches()
    decision = evaluate_pilot.evaluate_pilot(baseline, candidate, matches, "actual")
    review = _review(tmp_path)
    return baseline, candidate, matches, decision, review


def _window_evidence(
    baseline: dict[str, Any],
    candidate: dict[str, Any],
    matches: dict[str, Any],
    decision: dict[str, Any],
    review: Path,
    evidence_root: Path,
) -> tuple[dict[str, Any], dict[str, bytes]]:
    review_path = review / "review-packet.json"
    evidence_root.mkdir(parents=True, exist_ok=True)
    baseline_path = _write_document(evidence_root / "baseline.json", baseline)
    candidate_path = _write_document(evidence_root / "candidate.json", candidate)
    matches_path = _write_document(evidence_root / "matches.json", matches)
    report_bytes = {
        "baseline": baseline_path.read_bytes(),
        "candidate": candidate_path.read_bytes(),
        "matches": matches_path.read_bytes(),
        "decision": _document_bytes(decision),
        "review": review_path.read_bytes(),
    }
    evidence = {
        "schema": "ergane.ci-evidence.pilot-window-evidence/1",
        "reports_sha256": {
            "baseline": _sha256(report_bytes["baseline"]),
            "candidate": _sha256(report_bytes["candidate"]),
            "matches": _sha256(report_bytes["matches"]),
            "decision": _sha256(report_bytes["decision"]),
            "review": _sha256(report_bytes["review"]),
        },
        "paths": {
            "baseline": str(baseline_path),
            "candidate": str(candidate_path),
            "matches": str(matches_path),
            "review": str(review_path),
        },
    }
    return evidence, report_bytes


def test_window_recomputes_real_evidence_and_requests_explicit_keep_active(
    tmp_path: Path,
) -> None:
    baseline, candidate, matches, decision, review = _pilot_evidence(tmp_path / "direct")
    packet = _authority(review)
    evidence, report_bytes = _window_evidence(
        baseline, candidate, matches, decision, review, tmp_path / "evidence"
    )
    review_packet = json.loads(
        (review / "review-packet.json").read_text(encoding="utf-8")
    )
    assert decision["decision"] == "PASS"
    assert [item["metric"] for item in decision["thresholds"]] == [
        "pr_open_to_merged_at",
        "complete_delivery",
        "runner_minutes_per_merged_pr",
    ]

    passing = PROTOCOL.evaluate_window(
        packet,
        decision,
        evidence,
        baseline,
        candidate,
        matches,
        review_packet,
        "2026-10-03T00:00:00Z",
        report_bytes=report_bytes,
    )
    assert passing["status"] == "KEEP_ACTIVE_REQUESTED"
    assert passing["operator_action"] == "KEEP_ACTIVE_DECISION_REQUIRED"
    assert passing["admission"] == "STOPPED"
    assert passing["next_window_status"] == "UNAUTHORIZED_WITHOUT_NEW_APPROVAL"
    assert passing["prohibited"] == [
        "automatic_renewal",
        "promote",
        "publish",
        "tag",
    ]
    assert passing["automatic"] == {
        "bypass_protection": False,
        "retry_unchanged": False,
        "requeue_unchanged": False,
    }

    for metric in ("pr_open_to_merged_at", "complete_delivery"):
        altered = copy.deepcopy(decision)
        altered["thresholds"] = [
            item for item in altered["thresholds"] if item["metric"] != metric
        ]
        altered_evidence = copy.deepcopy(evidence)
        altered_evidence["reports_sha256"]["decision"] = _document_hash(altered)
        altered_bytes = dict(report_bytes)
        altered_bytes["decision"] = _document_bytes(altered)
        summary = PROTOCOL.evaluate_window(
            packet, altered, altered_evidence, baseline, candidate, matches,
            review_packet,
            "2026-10-03T00:00:00Z",
            report_bytes=altered_bytes,
        )
        assert summary["status"] == "HOLD"
        assert "decision:not-reproduced" in summary["safety_failures"]

    unknown_metric = copy.deepcopy(decision)
    unknown_metric["thresholds"][0]["metric"] = "unrelated"
    unknown_evidence = copy.deepcopy(evidence)
    unknown_evidence["reports_sha256"]["decision"] = _document_hash(unknown_metric)
    unknown_bytes = dict(report_bytes)
    unknown_bytes["decision"] = _document_bytes(unknown_metric)
    summary = PROTOCOL.evaluate_window(
        packet, unknown_metric, unknown_evidence, baseline, candidate, matches,
        review_packet,
        "2026-10-03T00:00:00Z",
        report_bytes=unknown_bytes,
    )
    assert summary["status"] == "HOLD"
    assert "decision:not-reproduced" in summary["safety_failures"]

    widened_limit = copy.deepcopy(decision)
    widened_limit["thresholds"][0]["limit"] = 901.0
    widened_evidence = copy.deepcopy(evidence)
    widened_evidence["reports_sha256"]["decision"] = _document_hash(widened_limit)
    widened_bytes = dict(report_bytes)
    widened_bytes["decision"] = _document_bytes(widened_limit)
    summary = PROTOCOL.evaluate_window(
        packet, widened_limit, widened_evidence, baseline, candidate, matches,
        review_packet,
        "2026-10-03T00:00:00Z",
        report_bytes=widened_bytes,
    )
    assert summary["status"] == "HOLD"
    assert "decision:not-reproduced" in summary["safety_failures"]

    unrelated_digest = copy.deepcopy(evidence)
    unrelated_digest["reports_sha256"]["decision"] = "0" * 64
    summary = PROTOCOL.evaluate_window(
        packet, decision, unrelated_digest, baseline, candidate, matches,
        review_packet,
        "2026-10-03T00:00:00Z",
        report_bytes=report_bytes,
    )
    assert summary["status"] == "HOLD"
    assert "decision:hash-mismatch" in summary["safety_failures"]

    missing = PROTOCOL.evaluate_window(
        packet, decision, None, None, candidate, matches, None, "2026-10-04T00:00:00Z"
    )
    assert missing["status"] == "HOLD"
    assert "evidence:missing" in missing["safety_failures"]
    assert "window:expired" in missing["safety_failures"]
    assert missing["operator_action"] == "RESTORE_SERIAL_VERIFICATION"
    assert missing["admission"] == "STOPPED"


def test_unmet_threshold_ends_with_hold_and_restoration(tmp_path: Path) -> None:
    baseline_inputs, candidate_inputs = US1._threshold_inputs(candidate_pr_seconds=901)
    baseline = DELIVERY.import_cohort(*baseline_inputs)
    candidate = DELIVERY.import_cohort(*candidate_inputs)
    matches = US1._matches()
    decision = evaluate_pilot.evaluate_pilot(baseline, candidate, matches, "actual")
    review = _review(tmp_path)
    packet = _authority(review)
    evidence, report_bytes = _window_evidence(
        baseline, candidate, matches, decision, review, tmp_path / "evidence"
    )
    review_packet = json.loads(
        (review / "review-packet.json").read_text(encoding="utf-8")
    )
    summary = PROTOCOL.evaluate_window(
        packet,
        decision,
        evidence,
        baseline,
        candidate,
        matches,
        review_packet,
        "2026-10-03T00:00:00Z",
        report_bytes=report_bytes,
    )
    assert decision["decision"] == "HOLD"
    assert summary["status"] == "HOLD"
    assert summary["operator_action"] == "RESTORE_SERIAL_VERIFICATION"
    assert summary["admission"] == "STOPPED"


def _run_cli(tmp_path: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "scripts.ci_evidence.pilot_preflight", *arguments],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_real_cli_refuses_authority_and_emits_failed_dispositions(
    tmp_path: Path,
) -> None:
    review = _review(tmp_path)
    packet = _authority(review)
    packet_path = _write_document(tmp_path / "packet.json", packet)
    authorized = _run_cli(
        tmp_path,
        "authorize",
        "--packet",
        str(packet_path),
        "--now",
        "2026-10-02T00:00:00Z",
    )
    assert authorized.returncode == 0
    assert json.loads(authorized.stdout)["status"] == "AUTHORIZED"

    duplicate = tmp_path / "duplicate-packet.json"
    duplicate.write_text(
        '{"schema":"ergane.ci-evidence.pilot-authority/1",'
        '"schema":"ergane.ci-evidence.pilot-authority/1"}',
        encoding="utf-8",
    )
    refused = _run_cli(
        tmp_path,
        "authorize",
        "--packet",
        str(duplicate),
        "--now",
        "2026-10-02T00:00:00Z",
    )
    assert refused.returncode == 2
    assert refused.stdout == ""
    assert "duplicate JSON key" in refused.stderr

    observation = _observation()
    observation["queue_response_seconds"] = 3601
    observation_path = _write_document(tmp_path / "observation.json", observation)
    contained = _run_cli(
        tmp_path,
        "containment",
        "--packet",
        str(packet_path),
        "--observation",
        str(observation_path),
    )
    assert contained.returncode == 1
    contained_summary = json.loads(contained.stdout)
    assert contained_summary["status"] == "SAFETY_STOP"
    assert contained_summary["operator_action"] == "RESTORE_SERIAL_VERIFICATION"

    baseline, candidate, matches, decision, window_review = _pilot_evidence(tmp_path / "cli")
    authority = _authority(window_review)
    authority_path = _write_document(tmp_path / "window-packet.json", authority)
    evidence, _ = _window_evidence(
        baseline, candidate, matches, decision, window_review, tmp_path / "evidence"
    )
    evidence_path = _write_document(tmp_path / "window-evidence.json", evidence)
    decision_path = _write_document(tmp_path / "decision.json", decision)
    hold = _run_cli(
        tmp_path,
        "observation",
        "--packet",
        str(authority_path),
        "--decision",
        str(decision_path),
        "--evidence",
        str(evidence_path),
        "--now",
        "2026-10-04T00:00:00Z",
    )
    assert hold.returncode == 0
    assert json.loads(hold.stdout)["status"] == "KEEP_ACTIVE_REQUESTED"
