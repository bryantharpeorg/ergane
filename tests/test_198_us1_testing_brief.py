from __future__ import annotations

from factory.workgraph.models import WorkNode
from factory.workgraph.prompt import build_attempt_prompt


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


def test_inner_loop_advises_focused_checks_and_complete_handoff_gates() -> None:
    prompt = _build()
    inner_loop = _inner_loop(prompt)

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
    assert "required merge-group checks" in outer_loop
    assert "judge evidence" in outer_loop
    assert "report of success" in outer_loop
    assert "Do not weaken tests" in outer_loop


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
