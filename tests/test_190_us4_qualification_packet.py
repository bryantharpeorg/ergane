from __future__ import annotations

from copy import deepcopy
from dataclasses import replace

import pytest

from factory.verify.ladder import next_action
from factory.verify.models import (
    AttemptRecord,
    JudgeOutcome,
    NextAction,
    OverallVerdict,
    VerificationConfig,
)
from factory.workgraph.governance import account_execution_run_refusal
from factory.workgraph.models import ResolvedPersona, WorkNode
from factory.workgraph.workflow import EpicWorkflow, JUDGE_PERSONA, JUDGE_SCORING_BACKEND
from factory.workgraph.qualification import (
    PUBLIC_FIELDS,
    QualificationPacket,
    QualificationStatus,
    evaluate_qualification_packet,
)


PAPERPELICAN = "bryantharpeorg/paperpelican"


def gateway_failure_history() -> list[AttemptRecord]:
    return [
        AttemptRecord(
            attempt=attempt,
            persona="gateway-codex",
            verdict=OverallVerdict.FAIL,
            judge_outcome=JudgeOutcome.RETRY,
        )
        for attempt in range(1, 4)
    ]


def private_execution() -> dict[str, object]:
    return {
        "account": "codex-subscription-approved-account",
        "target": PAPERPELICAN,
        "route": "subscription",
        "halt_after_pass": True,
        "worker": "ergane-worker-7919438",
        "codex_cli": "codex-cli 0.154.0 standalone",
        "model": "declared-codex-model",
        "story": "190-us4-private-pilot-story",
        "attempt": "attempt-1",
        "judge": "independent-gateway-judge",
        "confinement": "host-bwrap-profile",
        "refresh": "durable-generation-refreshed",
        "stop": "PASSED",
        "worktree_removed": True,
        "landing_actions": [],
    }


def matrix() -> list[dict[str, object]]:
    cases = ["startup-refusal", "retry", "auth-refusal", "question", "timeout-cancel", "route-transition"]
    return [
        {"case": case, "attempt": "attempt-1", "outcome": "observed", "residue": "clean"}
        for case in cases
    ]


def ladder() -> dict[str, object]:
    return {
        "selected": True,
        "persona": "codex-subscription",
        "model": "model-subscription",
        "route": "subscription",
        "judge": "independent-gateway-judge",
        "stop": "halt_after_pass",
        "bounds_retained": True,
        "per_use_approval": False,
        "absent_control": "existing-behavior",
        "disabled_control": "existing-behavior",
        "exhausted_control": "existing-behavior",
    }


def event_fixture() -> dict[str, object]:
    return {
        "codex_version": "0.154.0",
        "stdout_path": "docs/qualification/190/codex-events.jsonl",
        "stderr_path": "docs/qualification/190/codex-stderr.log",
        "stdout_stderr_separated": True,
        "decoding_complete": True,
    }


def public_landing() -> dict[str, object]:
    return {
        "separate": True,
        "pr_head": "64af7854ed018b484b35c4ef6599ff94bb7cf5b5",
        "merge_group_check": "test",
        "required_check_conclusion": "success",
        "merged_commit": "96ef1d4cb2ee5b872a0580a1db130d5a441dd541",
        "merged_git_identity": "GitHub <noreply@github.com>",
        "no_account_backed_private_landing": True,
    }


def packet() -> QualificationPacket:
    return QualificationPacket(
        private_execution=private_execution(),
        matrix=matrix(),
        ladder=ladder(),
        event_fixture=event_fixture(),
        public_landing=public_landing(),
        future_default_unchanged=True,
    )


def test_a_complete_redacted_packet_qualifies() -> None:
    evaluation = evaluate_qualification_packet(packet())

    assert evaluation.status is QualificationStatus.PASSED
    assert evaluation.reasons == ()


def test_gateway_failures_select_subscription_without_new_approval() -> None:
    history = gateway_failure_history()
    configured = VerificationConfig(
        max_attempts=3,
        debugger_cycles=0,
        promotion_persona="codex-subscription",
        promotion_cycles=1,
    )
    absent = replace(configured, promotion_persona=None)
    disabled = replace(configured, promotion_cycles=0)
    exhausted = [
        *history,
        AttemptRecord(
            attempt=4,
            persona="codex-subscription",
            verdict=OverallVerdict.FAIL,
        ),
    ]

    assert next_action(history, configured) is NextAction.PROMOTE
    assert next_action(history, absent) is NextAction.ESCALATE
    assert next_action(history, disabled) is NextAction.ESCALATE
    assert next_action(exhausted, configured) is NextAction.ESCALATE

    workflow = EpicWorkflow()
    workflow._personas = {
        "gateway-codex": ResolvedPersona(
            persona="gateway-codex",
            model_alias="model-gateway",
            models=["model-gateway"],
            agent="codex",
            route="gateway",
        ),
        "codex-subscription": ResolvedPersona(
            persona="codex-subscription",
            model_alias="model-subscription",
            models=["model-subscription"],
            agent="codex",
            route="subscription",
        ),
    }
    node = WorkNode(
        id="node-a",
        story_key="US1",
        persona="gateway-codex",
        spec_ref="190-the-codex-deployment-continuation-finishes-qualification/us4",
        requirement_keys=["US4"],
        depends_on=[],
    )
    assert workflow._rung_selection(NextAction.PROMOTE, node, configured) == (
        "codex-subscription",
        "promotion rung",
    )
    routing = workflow._routing_for("codex-subscription", rung="promotion rung")
    assert (routing.agent, routing.route, routing.model_alias) == (
        "codex",
        "subscription",
        "model-subscription",
    )
    assert JUDGE_PERSONA == "judge"
    assert JUDGE_SCORING_BACKEND == "litellm-chat-completions"
    assert account_execution_run_refusal(True, halt_after_pass=False) is not None
    assert account_execution_run_refusal(True, halt_after_pass=True) is None


@pytest.mark.parametrize(
    ("field", "missing_identity"),
    [
        ("account", "account"),
        ("target", "target"),
        ("confinement", "confinement"),
        ("refresh", "refresh"),
        ("stop", "stop"),
    ],
)
def test_missing_private_identity_holds_rollout(field: str, missing_identity: str) -> None:
    record = deepcopy(private_execution())
    del record[field]

    evaluation = evaluate_qualification_packet(
        QualificationPacket(
            private_execution=record,
            matrix=matrix(),
            ladder=ladder(),
            event_fixture=event_fixture(),
            public_landing=public_landing(),
            future_default_unchanged=True,
        )
    )

    assert evaluation.status is QualificationStatus.HELD
    assert any(f"missing private {missing_identity}" in reason for reason in evaluation.reasons)


def test_missing_public_landing_identity_holds_rollout() -> None:
    record = deepcopy(public_landing())
    del record["pr_head"]

    evaluation = evaluate_qualification_packet(
        QualificationPacket(
            private_execution=private_execution(),
            matrix=matrix(),
            ladder=ladder(),
            event_fixture=event_fixture(),
            public_landing=record,
            future_default_unchanged=True,
        )
    )

    assert evaluation.status is QualificationStatus.HELD
    assert "missing public landing pr_head" in evaluation.reasons


def test_missing_contradictory_or_incomplete_evidence_holds_rollout() -> None:
    incomplete = replace(
        packet(),
        matrix=[],
        ladder={"selected": True},
        event_fixture={"stdout_path": "events.jsonl"},
        public_landing={},
        future_default_unchanged=False,
    )

    evaluation = evaluate_qualification_packet(incomplete)

    assert evaluation.status is QualificationStatus.HELD
    assert "missing pilot matrix evidence" in evaluation.reasons
    assert "missing ladder evidence" in evaluation.reasons
    assert "missing event fixture evidence" in evaluation.reasons
    assert "missing public landing evidence" in evaluation.reasons
    assert all(
        f"missing public landing {field}" in evaluation.reasons for field in PUBLIC_FIELDS
    )
    assert evaluation.reasons[-1] == "future default changed"
