from __future__ import annotations

import asyncio

from factory.activities.agent_activities import run_agent_attempt
from factory.workgraph.models import WorkNode
from factory.verify.models import (
    GateResult,
    GateStatus,
    OverallVerdict,
    OutputCheck,
    VerificationForm,
    VerificationResult,
)
from factory.usage.models import Termination
from factory.workgraph.models import AdapterResult, AttemptContext
from factory.workgraph.prompt import (
    AttemptEvidence,
    OperatorAnswer,
    build_attempt_prompt,
)


PLAN_TEXT = """# Implementation Plan

## Focused development checks

Edit against the focused checks named by each task. Run the complete declared
handoff gates only when the slice is ready.
"""

CONTRACT_PLAN_TEXT = PLAN_TEXT.replace(
    "Run the complete declared",
    "## Checkpoint contract\n\nCommit at the milestones the plan declares.\n\nRun the complete declared",
)

SPEC_TEXT = "# Feature\n\n### User Story 1\n\nDoes the work.\n"

TASKS_TEXT = "## Phase 1: User Story 1\n\n- [ ] T001 Do the work\n"

SOURCE_ANSWER = "SOURCE-ANSWER-MUST-TRAVEL-VERBATIM"

SOURCE_EVIDENCE = "SOURCE-EVIDENCE-TAIL-MUST-TRAVEL-VERBATIM"


def _node() -> WorkNode:
    return WorkNode(
        id="us1",
        story_key="US1",
        persona="implementer",
        spec_ref="demo/US1",
        requirement_keys=["US1"],
        depends_on=[],
    )


def _build() -> str:
    return build_attempt_prompt(
        node=_node(),
        epic_id="demo",
        spec_text=SPEC_TEXT,
        plan_text=PLAN_TEXT,
        tasks_text=TASKS_TEXT,
    )


def _inner_loop(prompt: str) -> str:
    start = prompt.index("## The inner loop (advisory)")
    end = prompt.find("\n## ", start + 1)
    return prompt[start:end]


def _collapsed(text: str) -> str:
    return " ".join(text.split())


def test_inner_loop_advises_focused_checks_and_complete_handoff_gates() -> None:
    prompt = _build()
    inner_loop = _inner_loop(prompt)

    inner_loop = _collapsed(inner_loop).lower()
    assert "ergane.yaml" in inner_loop
    assert "focused development checks" in inner_loop
    assert "complete declared handoff gates" in inner_loop
    assert "rerun relevant checks" in inner_loop
    assert "after subsequent changes or failures" in inner_loop
    assert "full gate" not in inner_loop.lower()
    assert "after every task" not in inner_loop.lower()


def test_outer_loop_retains_independent_verdict_and_evidence_dependencies() -> None:
    prompt = _build()
    start = prompt.index("## The outer loop (authoritative)")
    end = prompt.find("\n## ", start + 1)
    outer_loop = prompt[start:end]

    assert "authoritative" in outer_loop
    assert "deterministic gates" in outer_loop
    assert "judge scores that diff" in outer_loop
    outer_loop = _collapsed(outer_loop).lower()
    assert "required merge-group checks" in outer_loop
    assert "judge evidence" in outer_loop
    assert "report of success" in outer_loop
    assert "do not weaken tests" in outer_loop


def test_checkpoint_advice_follows_a_declared_contract() -> None:
    inner_loop = _inner_loop(
        build_attempt_prompt(
            node=_node(),
            epic_id="demo",
            spec_text=SPEC_TEXT,
            plan_text=CONTRACT_PLAN_TEXT,
            tasks_text=TASKS_TEXT,
        )
    )

    assert "checkpoint contract" in inner_loop
    assert "the milestones the plan declares" not in inner_loop
    assert "one commit per task" not in inner_loop.lower()
    assert "one commit per story" not in inner_loop.lower()


def test_default_checkpoint_advice_keeps_incremental_useful_work() -> None:
    inner_loop = _inner_loop(_build())

    assert "useful incremental checkpoints" in inner_loop
    assert "risky or long work" in inner_loop
    assert "one commit per task" not in inner_loop.lower()
    assert "one commit per story" not in inner_loop.lower()


def test_real_caller_passes_complete_prompt_to_a_fake_adapter() -> None:
    prior_result = VerificationResult(
        epic_id="demo",
        node_id="us1",
        attempt=1,
        form=VerificationForm.PHASE,
        gate_results=[
            GateResult(
                name="test",
                command="uv run pytest -q",
                status=GateStatus.FAIL,
                exit_code=1,
                duration_s=1.0,
                output_tail=SOURCE_EVIDENCE,
            )
        ],
        output_check=OutputCheck(
            write_scope="worktree",
            has_diff=True,
            expected_artifacts=[],
            artifacts_present=None,
            passed=True,
        ),
        judge=None,
        verdict=OverallVerdict.FAIL,
        judge_unavailable=False,
        criteria_drift=False,
        criteria_sha256="a" * 64,
        spec_ref="demo/US1",
        started_at="2026-09-20T00:00:00Z",
        finished_at="2026-09-20T00:01:00Z",
    )
    prompt = build_attempt_prompt(
        node=_node(),
        epic_id="demo",
        spec_text=SPEC_TEXT + f"\n{SOURCE_ANSWER}\n",
        plan_text=PLAN_TEXT,
        tasks_text=TASKS_TEXT,
        operator_answer=OperatorAnswer(
            question_text=SOURCE_ANSWER,
            answer_text="Use the declared milestones.",
        ),
        prior_attempts=(AttemptEvidence(Termination.TIMEOUT, prior_result),),
    )
    context = AttemptContext(
        epic_id="demo",
        node_id="us1",
        attempt=2,
        prompt=prompt,
        worktree_path="/tmp/demo-worktree",
        home_path="/tmp/demo-home",
        proxy_url="",
        virtual_key="",
        model_alias="fixture-model",
        session_id="00000000-0000-0000-0000-000000000000",
        timeout_s=1,
        agent="fake-agent",
    )
    captured = []

    class FakeAdapter:
        async def run_attempt(self, received, **_):
            captured.append(received)
            return AdapterResult(termination=Termination.COMPLETED)

    import factory.activities.agent_activities as agent_activities

    original = agent_activities.adapter_for
    agent_activities.adapter_for = lambda agent: FakeAdapter()
    try:
        result = asyncio.run(run_agent_attempt(context))
    finally:
        agent_activities.adapter_for = original

    assert result.termination is Termination.COMPLETED
    assert captured == [context]
    assert SOURCE_ANSWER in captured[0].prompt
    assert SOURCE_EVIDENCE in captured[0].prompt
    assert "## Your task slice" in captured[0].prompt
    assert "T001 Do the work" in captured[0].prompt
    assert "## Operator answer" in captured[0].prompt
    assert "## Prior attempt evidence" in captured[0].prompt
