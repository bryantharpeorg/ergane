"""US3: bounded pilot authority, containment and window transitions."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parent.parent
PROTOCOL = REPO_ROOT / "scripts" / "ci_evidence" / "pilot_preflight.py"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_PROTOCOL_MODULE = _load("pilot_preflight_221", PROTOCOL)
Refusal = _PROTOCOL_MODULE.Refusal


def _authority() -> dict:
    pairs = [
        {"label": f"pair-{index}", "baseline_pr": 100 + index, "candidate_pr": 300 + index}
        for index in range(5)
    ]
    return {
        "schema": "ergane.ci-evidence.pilot-authority/1",
        "target": {
            "repository": "bryantharpeorg/ergane-buildout",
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
            "expires_at": "2026-10-03T00:00:00+00:00",
        },
        "protection_snapshot": {
            "workflow_sha256": "e" * 64,
            "required_check": "test",
            "serial_push_protection": True,
        },
        "cohort": {
            "label": "frozen-us3-cohort",
            "pairs": pairs,
            "matching_rules": {"one_to_one": True, "successful_landings_only": True},
        },
        "observation_limit": {
            "min_successful_pairs": 5,
            "max_attempts": 7,
            "max_queue_response_seconds": 3600,
        },
        "expires_at": "2026-10-03T00:00:00+00:00",
        "stop_conditions": {
            "aggregate_must_be_truthful": True,
            "coverage_must_not_be_reduced": True,
            "revision_must_match": True,
            "queue_response_seconds": 3600,
        },
    }


def test_authority_requires_exact_fields_and_refuses_missing_or_stale() -> None:
    now = "2026-10-02T00:00:00+00:00"
    authorized = _PROTOCOL_MODULE.authorize(_authority(), now)
    assert authorized["status"] == "AUTHORIZED"
    assert authorized["changes"] == _authority()["changes"]

    missing_field = {
        "schema",
        "target",
        "changes.baseline_sha256",
        "changes.candidate_sha256",
        "changes.rollback_sha256",
        "separate_operator_approval",
        "protection_snapshot",
        "cohort",
        "observation_limit",
        "expires_at",
    }
    for field in missing_field:
        packet = _authority()
        parent = packet
        parts = field.split(".")
        for part in parts[:-1]:
            parent = parent[part]
        del parent[parts[-1]]
        with pytest.raises(Refusal):
            _PROTOCOL_MODULE.authorize(packet, now)

    stale = _authority()
    stale["separate_operator_approval"]["status"] = "pending"
    with pytest.raises(Refusal, match="separate Operator approval is missing or stale"):
        _PROTOCOL_MODULE.authorize(stale, now)
    stale = _authority()
    stale["expires_at"] = "2026-10-01T23:59:59+00:00"
    stale["separate_operator_approval"]["expires_at"] = stale["expires_at"]
    with pytest.raises(Refusal, match="pilot approval is expired"):
        _PROTOCOL_MODULE.authorize(stale, now)


def test_integration_fixture_detects_combined_failure_and_rejects_pr_head(
    tmp_path: Path,
) -> None:
    fixture = tmp_path / "paired-change-fixture"
    fixture.mkdir()
    (fixture / "detector.py").write_text(
        "from pathlib import Path\n"
        "active = [name for name in ('feature-a', 'feature-b') if Path(name).exists()]\n"
        "raise SystemExit(0 if len(active) <= 1 else 1)\n",
        encoding="utf-8",
    )
    base = subprocess.run(
        [sys.executable, str(fixture / "detector.py")],
        cwd=fixture,
        capture_output=True,
        text=True,
        check=False,
    )
    (fixture / "feature-a").write_text("1\n", encoding="utf-8")
    change_a = subprocess.run(
        [sys.executable, str(fixture / "detector.py")],
        cwd=fixture,
        capture_output=True,
        text=True,
        check=False,
    )
    (fixture / "feature-a").unlink()
    (fixture / "feature-b").write_text("1\n", encoding="utf-8")
    change_b = subprocess.run(
        [sys.executable, str(fixture / "detector.py")],
        cwd=fixture,
        capture_output=True,
        text=True,
        check=False,
    )
    (fixture / "feature-a").write_text("1\n", encoding="utf-8")
    combined = subprocess.run(
        [sys.executable, str(fixture / "detector.py")],
        cwd=fixture,
        capture_output=True,
        text=True,
        check=False,
    )
    assert (base.returncode, change_a.returncode, change_b.returncode, combined.returncode) == (
        0,
        0,
        0,
        1,
    )

    authority = _authority()
    now = "2026-10-02T00:00:00+00:00"
    merge_group = {
        "schema": "ergane.ci-evidence.pilot-result/1",
        "event": "merge_group",
        "base_sha256": "b" * 64,
        "candidate_sha256": "c" * 64,
        "observed_candidate_sha256": "c" * 64,
        "exit_code": 1,
    }
    summary = _PROTOCOL_MODULE.evaluate_speculative_merge(authority, merge_group, now)
    assert summary["status"] == "SAFETY_STOP"
    assert summary["safety_failures"] == ["speculative_merge:failed"]
    assert summary["actions"] == [
        "stop_new_pilot_admission",
        "prepare_rollback_under_normal_protection",
    ]
    assert summary["automatic"] == {
        "bypass_protection": False,
        "retry_unchanged": False,
        "requeue_unchanged": False,
    }
    assert summary["rollback"] == {
        "mode": "normal_protected_change",
        "sha256": "d" * 64,
    }

    pr_head = {
        "schema": "ergane.ci-evidence.pilot-result/1",
        "event": "pull_request",
        "candidate_sha256": "c" * 64,
        "observed_candidate_sha256": "c" * 64,
        "exit_code": 0,
    }
    with pytest.raises(Refusal, match="merge-group evidence"):
        _PROTOCOL_MODULE.evaluate_speculative_merge(authority, pr_head, now)
    with pytest.raises(Refusal, match="merge-group evidence"):
        _PROTOCOL_MODULE.evaluate_speculative_merge(authority, None, now)


@pytest.mark.parametrize(
    "mutate",
    [
        "false_green_aggregate",
        "coverage_loss",
        "wrong_revision",
        "missing_collector",
        "late_queue",
    ],
)
def test_containment_stops_and_requires_ordinary_rollback(mutate: str) -> None:
    authority = _authority()
    observation = {
        "schema": "ergane.ci-evidence.pilot-observation/1",
        "candidate_sha256": "c" * 64,
        "observed_candidate_sha256": "c" * 64,
        "collector_artifact": {"present": True},
        "aggregate_result": {"status": "success", "tests_executed": True},
        "coverage_maintained": True,
        "queue_response_seconds": 60,
        "evidence_paths": [".activation/current", ".activation/baseline"],
        "pr_head_attempted": False,
    }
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

    summary = _PROTOCOL_MODULE.contain_failure(authority, observation)
    assert summary["status"] == "SAFETY_STOP"
    assert summary["admission"] == "STOPPED"
    assert summary["evidence"]["preserved"] is True
    assert summary["evidence"]["paths"] == observation["evidence_paths"]
    assert summary["rollback"] == {
        "mode": "normal_protected_change",
        "sha256": "d" * 64,
    }
    assert summary["automatic"] == {
        "bypass_protection": False,
        "retry_unchanged": False,
        "requeue_unchanged": False,
    }
    expected = {
        "false_green_aggregate": "aggregate:false-green",
        "coverage_loss": "coverage:reduced",
        "wrong_revision": "revision:wrong",
        "missing_collector": "collector:missing",
        "late_queue": "queue:over-60-minutes",
    }
    assert expected[mutate] in summary["safety_failures"]


def test_window_uses_thresholds_and_explicit_keep_active_decision() -> None:
    decision = {
        "schema": "ergane.ci-evidence.pilot-decision/1",
        "decision": "PASS",
        "evidence_kind": "actual",
        "coverage": {"observed": 5},
        "thresholds": [
            {"metric": "any", "state": "PASS"},
            {"metric": "all", "state": "PASS"},
        ],
    }
    evidence = {
        "reports_sha256": {
            "baseline": "b" * 64,
            "candidate": "c" * 64,
            "matches": "2" * 64,
            "decision": "3" * 64,
        }
    }
    authority = _authority()
    now = authority["expires_at"]
    summary = _PROTOCOL_MODULE.evaluate_window(authority, decision, evidence, now)
    assert summary["status"] == "KEEP_ACTIVE_REQUESTED"
    assert summary["operator_action"] == "KEEP_ACTIVE_DECISION_REQUIRED"
    assert summary["prohibited"] == ["automatic_renewal", "promote", "publish", "tag"]
    assert summary["next_window_status"] == "UNAUTHORIZED_WITHOUT_NEW_APPROVAL"

    failed = dict(decision)
    failed["decision"] = "HOLD"
    failed_summary = _PROTOCOL_MODULE.evaluate_window(authority, failed, evidence, now)
    assert failed_summary["status"] == "HOLD"
    assert failed_summary["operator_action"] == "RESTORE_SERIAL_VERIFICATION"
    missing_summary = _PROTOCOL_MODULE.evaluate_window(authority, decision, {}, now)
    assert missing_summary["status"] == "HOLD"
    assert missing_summary["safety_failures"] == ["evidence:missing"]
    assert missing_summary["operator_action"] == "RESTORE_SERIAL_VERIFICATION"
    with pytest.raises(Refusal, match="pilot approval is expired"):
        _PROTOCOL_MODULE.evaluate_window(
            authority,
            decision,
            evidence,
            "2026-10-04T00:00:00+00:00",
        )


def test_real_cli_entrypoint_refuses_and_writes_to_stdout(tmp_path: Path) -> None:
    packet_path = tmp_path / "packet.json"
    packet_path.write_text(json.dumps(_authority()), encoding="utf-8")
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.ci_evidence.pilot_preflight",
            "authorize",
            "--packet",
            str(packet_path),
            "--now",
            "2026-10-02T00:00:00+00:00",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert json.loads(result.stdout)["status"] == "AUTHORIZED"

    stale_path = tmp_path / "stale.json"
    stale = _authority()
    stale["expires_at"] = "2026-10-01T00:00:00+00:00"
    stale["separate_operator_approval"]["expires_at"] = stale["expires_at"]
    stale_path.write_text(json.dumps(stale), encoding="utf-8")
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.ci_evidence.pilot_preflight",
            "authorize",
            "--packet",
            str(stale_path),
            "--now",
            "2026-10-02T00:00:00+00:00",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 2
    assert result.stdout == ""
    assert "pilot approval is expired" in result.stderr
