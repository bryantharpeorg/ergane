"""US1: a confirmed merge survives exhausted worktree cleanup retries."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from temporalio import activity
from temporalio.exceptions import ApplicationError
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Replayer, UnsandboxedWorkflowRunner

from factory.activities.agent_activities import RemoveWorktreeInput
from factory.cli.nouns.build import render_status
from factory.mergequeue.models import Landing, LandingState, QueueOutcome
from factory.workgraph import workflow as workflow_module
from factory.workgraph.models import EpicState, NodeRecord, NodeState, WorkGraph
from factory.workgraph.workflow import EpicWorkflow

from tests.test_interpreter import (
    ScriptedWorld,
    env,  # noqa: F401 — shared Temporal fixture
    make_graph,
    make_node,
    merged_snapshot,
    passing,
    run_epic,
)
from tests.test_landing_poller_failure_is_visible import (
    _activity_name,
    as_json_document,
    node_line,
)

PATCH_ID = "merged-survives-cleanup"

REFUSAL = (
    "fatal: '/srv/factory/worktrees/us1' is not a working tree; "
    "registered to another clone; remove it from the owning clone"
)


class CleanupWorld(ScriptedWorld):
    """Replace only removal; per-node answers repeat their last result.

    True raises git's ownership refusal; False succeeds. Thus [True] exhausts
    retries, [True, False] recovers, and an unscripted node cleans up normally.
    """

    def __init__(
        self,
        script: dict[str, list[Any]],
        *,
        cleanup_answers: dict[str, list[bool]] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(script, **kwargs)
        self.cleanup_answers = {
            node: list(answers) for node, answers in (cleanup_answers or {}).items()
        }

    def attempts_for(self, node_id: str) -> int:
        return sum(request.node_id == node_id for request in self.removals)

    def activities(self) -> list[Any]:
        world = self
        inherited = [
            fn for fn in super().activities()
            if _activity_name(fn) != "remove_worktree"
        ]

        @activity.defn(name="remove_worktree")
        async def remove_worktree(request: RemoveWorktreeInput) -> None:
            world._log("remove_worktree", request.node_id)
            world.removals.append(request)
            await world._block_if_requested("remove_worktree")
            answers = world.cleanup_answers.get(request.node_id, [False])
            refuse = answers.pop(0) if len(answers) > 1 else answers[0]
            if refuse:
                raise ApplicationError(REFUSAL, type="WORKTREE_FAILED")

        return inherited + [remove_worktree]


def merge_chain() -> WorkGraph:
    return make_graph([
        make_node("us1", "US1"),
        make_node("us2", "US2", depends_on_merged=["us1"]),
    ])


async def test_confirmed_merge_survives_cleanup_failure(
    env: WorkflowEnvironment,
) -> None:
    script = CleanupWorld(
        {"us1": [passing()], "us2": [passing()]},
        client=env.client,
        cleanup_answers={"us1": [True]},
    )
    status = await asyncio.wait_for(
        run_epic(env, script, graph=merge_chain()), timeout=60,
    )
    print("persistent cleanup refusal:")
    for node_id in ("us1", "us2"):
        print(node_line(status, node_id))
    print("us1 landing history:", [o.outcome.value for o in status.nodes["us1"].landing_history])
    print("us1 removal attempts:", script.attempts_for("us1"))
    assert status.nodes["us1"].state == NodeState.MERGED
    assert status.nodes["us1"].landing_state == LandingState.MERGED
    node = status.nodes["us1"]
    assert [o.outcome for o in node.landing_history] == [QueueOutcome.MERGED]
    assert node.terminal_reason is None
    assert script.attempts_for("us1") == workflow_module._RETRIES.maximum_attempts
    assert node.housekeeping_report == (
        f"worktree cleanup after merge failed: WORKTREE_FAILED: {REFUSAL}"
    )
    line = node_line(status, "us1")
    assert "housekeeping:" in line
    assert REFUSAL in line
    assert "reason:" not in line
    rendered = render_status("demo-loans", as_json_document(status), "COMPLETED")
    assert line in rendered

    [bundle_request] = script.observability_requests
    [merged] = [node for node in bundle_request.bundle.nodes if node.node_id == "us1"]
    assert merged.merge_commit_sha == merged_snapshot().merge_commit_sha
    assert merged.merged_at == merged_snapshot().merged_at
    assert status.nodes["us2"].state == NodeState.MERGED
    assert status.nodes["us2"].landing_state == LandingState.MERGED
    assert script.sequence("us2").count("run_agent_attempt") == 1
    assert len([r for r in script.landing_requests if r.node_id == "us1"]) == 1
    assert len([r for r in script.enqueue_requests if r.pr_number == node.pr_number]) == 1
    assert status.epic_state == EpicState.COMPLETED


@pytest.mark.parametrize("answers", [[True, False], [False]], ids=["transient", "ordinary"])
async def test_recovered_and_ordinary_cleanup_leave_no_report(
    env: WorkflowEnvironment, answers: list[bool],
) -> None:
    script = CleanupWorld(
        {"us1": [passing()], "us2": [passing()]},
        client=env.client,
        cleanup_answers={"us1": answers},
    )
    status = await asyncio.wait_for(run_epic(env, script, graph=merge_chain()), timeout=60)
    print("cleanup control:", answers)
    for node_id in ("us1", "us2"):
        print(node_line(status, node_id))
        assert status.nodes[node_id].state == NodeState.MERGED
        assert status.nodes[node_id].landing_state == LandingState.MERGED
        assert status.nodes[node_id].terminal_reason is None
        assert status.nodes[node_id].housekeeping_report is None
        assert "housekeeping:" not in node_line(status, node_id)
    assert script.attempts_for("us1") == len(answers)
    assert status.epic_state == EpicState.COMPLETED


async def test_removal_finishes_before_the_merge_is_recorded(
    env: WorkflowEnvironment,
) -> None:
    script = CleanupWorld(
        {"us1": [passing()], "us2": [passing()]},
        client=env.client,
        cleanup_answers={"us1": [True]},
    )
    script.blocking_activity = "remove_worktree"
    result = asyncio.create_task(run_epic(env, script, graph=merge_chain()))
    try:
        await asyncio.wait_for(script.activity_blocked.wait(), timeout=60)
        status = await script.handle.query(EpicWorkflow.epic_status)
        assert status.epic_state == EpicState.RUNNING
        assert status.nodes["us1"].state == NodeState.ENQUEUED
        assert status.nodes["us1"].landing_state == LandingState.ENQUEUED
        assert status.nodes["us1"].landing_history[-1].outcome == QueueOutcome.MERGED
        assert status.nodes["us2"].state == NodeState.PENDING
        assert status.nodes["us2"].attempt == 0
        assert script.sequence("us2") == []
        assert not result.done()
    finally:
        script.release_activity.set()
        final = await asyncio.wait_for(result, timeout=60)
    assert final.nodes["us1"].state == NodeState.MERGED
    assert final.nodes["us2"].state == NodeState.MERGED


@pytest.mark.parametrize("existing", [None, "earlier housekeeping"])
def test_stopping_a_recorded_merge_preserves_its_terminal_facts(existing: str | None) -> None:
    landing = Landing(
        node_id="us1", branch="factory/demo-loans/us1", pr_number=486,
        state=LandingState.MERGED, merge_commit_sha="merge-commit-sha",
        merged_at=merged_snapshot().merged_at,
    )
    record = NodeRecord(
        "us1", landing.branch, state=NodeState.MERGED,
        landing=landing, housekeeping_report=existing,
    )
    refusal = RuntimeError("outer failure")
    refusal.__cause__ = ApplicationError("packet export refused")

    EpicWorkflow()._stop_landing(record, refusal)

    assert record.state == NodeState.MERGED
    assert record.landing is landing
    assert record.terminal_reason is None
    report = "landing ride stopped after merge: packet export refused"
    assert record.housekeeping_report == (f"{existing}; {report}" if existing else report)


@pytest.mark.parametrize("forced_off", [False, True], ids=["new-history", "pre-fix-history"])
async def test_cleanup_failure_histories_replay(
    env: WorkflowEnvironment, monkeypatch: pytest.MonkeyPatch, forced_off: bool,
) -> None:
    """Generate both histories in-process; replay with the real patch function.

    Only the new id is disabled to produce the pre-fix KILLED path. No us2
    assertion belongs to that control: US2 will change its terminal state.
    """
    script = CleanupWorld(
        {"us1": [passing()], "us2": [passing()]},
        client=env.client,
        cleanup_answers={"us1": [True]},
    )
    real_patched = workflow_module.workflow.patched

    def patched(patch_id: str) -> bool:
        if forced_off and patch_id == PATCH_ID:
            return False
        return real_patched(patch_id)

    with monkeypatch.context() as patch:
        patch.setattr(workflow_module.workflow, "patched", patched)
        status = await asyncio.wait_for(
            run_epic(env, script, graph=merge_chain()), timeout=60,
        )
    assert status.nodes["us1"].state == (NodeState.KILLED if forced_off else NodeState.MERGED)
    history = await script.handle.fetch_history()
    before = list(script.calls)
    await asyncio.wait_for(
        Replayer(
            workflows=[EpicWorkflow], workflow_runner=UnsandboxedWorkflowRunner(),
        ).replay_workflow(history),
        timeout=60,
    )
    assert script.calls == before
    print("replayed:", "pre-fix history (us1 KILLED)" if forced_off else "new history (us1 MERGED)")
