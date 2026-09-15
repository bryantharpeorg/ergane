from __future__ import annotations

import json
from pathlib import Path

from factory.workgraph.qualification import (
    QualificationPacket,
    QualificationStatus,
    evaluate_qualification_packet,
)


ROOT = Path(__file__).resolve().parents[1]
PACKET_PATH = ROOT / "docs" / "qualification" / "190" / "composite-packet.json"


def test_redacted_external_composite_packet_qualifies() -> None:
    raw = json.loads(PACKET_PATH.read_text())
    packet = QualificationPacket(
        private_execution=raw["private_execution"],
        matrix=raw["matrix"],
        ladder=raw["ladder"],
        event_fixture=raw["event_fixture"],
        public_landing=raw["public_landing"],
        future_default_unchanged=raw["future_default_unchanged"],
    )
    evaluation = evaluate_qualification_packet(packet)

    private = raw["private_execution"]
    assert evaluation.status is QualificationStatus.PASSED
    assert evaluation.reasons == ()
    assert private == {
        "evidence_status": "redacted_external_record",
        "account": "codex-production",
        "target": "bryantharpeorg/paperpelican",
        "observed_target": "organization-owned private; checked outside this node",
        "route": "subscription",
        "halt_after_pass": True,
        "worker": "ergane-worker:7919438",
        "worker_state": "unchanged",
        "successful_harness_candidate_source": "96ef1d4cb2ee5b872a0580a1db130d5a441dd541",
        "codex_cli": "codex 0.154.0 standalone",
        "model": "gpt-5.6-sol",
        "thread_id": "01a0a532-1f26-72c0-9f7b-bebcb6069047",
        "story": "create one tracked PILOT_PROOF.md containing only the approved proof marker",
        "attempt": "external-attempt-3",
        "judge": "independent-gateway-judge",
        "confinement": (
            "Bubblewrap; complete installed standalone toolchain root read-only; "
            "isolated clone is the only writable repository; durable owner state negatively mounted"
        ),
        "refresh": (
            "codex-production managed-ChatGPT credential generation 4 committed and released; "
            "no active lease; refresh validation succeeded; committed bytes unchanged from bootstrap"
        ),
        "base_commit": "5641864ab74e1b016728d77fa1cbcb30697d341a",
        "pilot_commit": "36244c741aed8ba87695d876df8a78dd1695af9c",
        "git_identity": "Ergane Factory <factory@ergane.invalid>",
        "observed_actions": {
            "searched": True,
            "edited_files": ["PILOT_PROOF.md"],
            "local_diff_verified": True,
            "committed": True,
            "archived": True,
            "refresh_validated": True,
        },
        "stop": "PASSED",
        "worktree_removed": True,
        "landing_actions": [],
        "landing_action_checks": {
            "proposal": False,
            "push": False,
            "pr": False,
            "queue": False,
            "landing": False,
        },
        "residue": {
            "target_clone_at_base_and_clean": True,
            "pilot_commit_retained_by_ref": False,
            "staged_home_removed": True,
            "staged_worktree_removed": True,
            "push_url_disabled": True,
            "forge_operations": [],
        },
    }

    assert raw["matrix"] == [
        {
            "case": "startup-refusal",
            "attempt": "external-attempt-1",
            "outcome": "refused: legacy leaf-only Codex bind omitted codex-code-mode-host",
            "residue": "clean",
        },
        {
            "case": "retry",
            "attempt": "external-attempt-3",
            "outcome": "passed after using the landed whole-toolchain layout",
            "residue": "clean",
        },
        {
            "case": "auth-refusal",
            "attempt": "auth-control-1",
            "outcome": "synthetic API-key-shaped credential refused before child launch",
            "residue": "clean",
        },
        {
            "case": "question",
            "attempt": "external-attempt-5",
            "outcome": (
                "operator-question marker (redacted); no commands or changes; complete decoding"
            ),
            "residue": "clean",
        },
        {
            "case": "timeout-cancel",
            "attempt": "external-attempt-6",
            "outcome": (
                "three-second timeout fenced the child before a model turn; "
                "no turn or usage was claimed"
            ),
            "residue": "clean",
        },
        {
            "case": "route-transition",
            "attempt": "candidate-control",
            "outcome": (
                "gateway failures selected the Codex subscription promotion rung; "
                "absent, disabled, and exhausted controls escalated"
            ),
            "residue": "clean",
        },
    ]

    assert raw["event_fixture"] == {
        "codex_version": "0.154.0",
        "stdout_path": "docs/qualification/190/codex-events.jsonl",
        "stderr_path": "docs/qualification/190/codex-stderr.log",
        "stdout_stderr_separated": True,
        "decoding_complete": True,
        "redaction": "bounded redacted fixture; raw stream remains in authorized store",
        "raw_stdout_bytes": 4294,
        "raw_stderr_bytes": 0,
        "thread_id": "01a0a532-1f26-72c0-9f7b-bebcb6069047",
        "agent_message_count": 4,
        "command_count": 6,
        "file_change_count": 2,
        "fatal_event_count": 0,
        "decoded_failure_reason_count": 0,
        "usage": {
            "input_tokens": 74363,
            "cached_input_tokens": 69376,
            "output_tokens": 739,
            "reasoning_output_tokens": 70,
        },
        "subscription_dollar_cost": "unknown",
    }

    assert raw["ladder"] == {
        "selected": True,
        "persona": "codex-subscription",
        "model": "gpt-5.6-sol",
        "route": "subscription",
        "judge": "litellm-chat-completions",
        "independent_judge_retained": True,
        "stop": "halt_after_pass",
        "bounds_retained": True,
        "per_use_approval": False,
        "absent_control": "escalated",
        "disabled_control": "escalated",
        "exhausted_control": "escalated",
    }

    assert raw["judge_boundary"] == {
        "private_pilot_identity": "independent-gateway-judge",
        "configuration": "litellm-chat-completions",
        "current_epicworkflow_result_claimed": False,
    }

    assert raw["public_landing"]["separate"] is True
    assert raw["public_landing"]["no_account_backed_private_landing"] is True
    assert raw["future_default_unchanged"] is True
