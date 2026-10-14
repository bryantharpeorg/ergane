"""US2: dead dependency edges end unlaunched nodes with readable reasons."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import timedelta

import pytest
from temporalio import activity
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Replayer, UnsandboxedWorkflowRunner

from factory.mergequeue.models import Landing, LandingConfig, LandingState, PrSnapshot, QueueOutcome
from factory.workgraph.models import EpicState, NodeRecord, NodeState, ResolvedNode, WorkGraph
from factory.workgraph.workflow import EpicWorkflow

from tests.test_interpreter import (
    dequeued_snapshot,
    checks_failed_snapshot,
    env,  # noqa: F401 — shared Temporal fixture
    exhausted,
    make_graph,
    make_node,
    passing,
    run_epic,
    start_epic,
    stalled_snapshot,
    wait_for_status,
)
from tests.test_landing_poller_failure_is_visible import PollingWorld, node_line
from tests.test_pause_is_not_a_kill import paused_with


class StalledWorld(PollingWorld):
    """Date the stalled fixture from this poll, beyond its queue wait window."""

    def _next_answer(self, node_id: str) -> PrSnapshot:
        snapshot = super()._next_answer(node_id)
        assert isinstance(snapshot, PrSnapshot)
        if node_id == "us1":
            observed = activity.info().current_attempt_scheduled_time + timedelta(
                seconds=LandingConfig().stall_after_s,
            )
            return replace(snapshot, observed_at=observed.isoformat())
        return snapshot


def merge_chain(*, three_nodes: bool = False) -> WorkGraph:
    nodes = [
        make_node("us1", "US1"),
        make_node("us2", "US2", depends_on_merged=["us1"]),
    ]
    if three_nodes:
        nodes.append(make_node("us3", "US3", depends_on_merged=["us2"]))
    return make_graph(nodes)


async def test_dequeued_landing_ends_its_unlaunched_dependent(
    env: WorkflowEnvironment,
) -> None:
    script = PollingWorld(
        {"us1": [passing()], "us2": [passing()]},
        client=env.client,
        poll_answers={"us1": [dequeued_snapshot()]},
    )
    status = await asyncio.wait_for(run_epic(env, script, graph=merge_chain()), timeout=60)
    print("dequeued landing:", status.epic_state.value)
    for node_id in status.nodes:
        print(node_line(status, node_id))
    print("us2 dispatched activities:", script.sequence("us2"))

    assert status.epic_state == EpicState.COMPLETED
    assert status.nodes["us1"].state == NodeState.KILLED
    assert status.nodes["us1"].landing_state == LandingState.KILLED
    assert status.nodes["us1"].landing_history[-1].outcome == QueueOutcome.DEQUEUED_BY_HUMAN
    dependent = status.nodes["us2"]
    assert dependent.state == NodeState.KILLED
    assert dependent.attempt == 0
    assert script.sequence("us2") == []
    assert dependent.terminal_reason == "not dispatched: us1 did not merge"
    assert "reason: not dispatched: us1 did not merge" in node_line(status, "us2")

    history = await script.handle.fetch_history()
    calls = list(script.calls)
    await asyncio.wait_for(
        Replayer(
            workflows=[EpicWorkflow], workflow_runner=UnsandboxedWorkflowRunner(),
        ).replay_workflow(history), timeout=60,
    )
    assert script.calls == calls
    print("replayed: dequeued landing history without activity dispatch")


async def test_stalled_landing_locks_out_a_merge_chain_transitively(
    env: WorkflowEnvironment,
) -> None:
    script = StalledWorld(
        {"us1": [passing()], "us2": [passing()], "us3": [passing()]},
        client=env.client,
        poll_answers={"us1": [stalled_snapshot()]},
    )
    status = await asyncio.wait_for(
        run_epic(env, script, graph=merge_chain(three_nodes=True)), timeout=60,
    )
    print("stalled landing:", status.epic_state.value)
    for node_id in status.nodes:
        print(node_line(status, node_id))

    assert status.epic_state == EpicState.COMPLETED
    assert status.nodes["us1"].landing_history[-1].outcome == QueueOutcome.STALLED
    for node_id, dependency in (("us2", "us1"), ("us3", "us2")):
        dependent = status.nodes[node_id]
        assert dependent.state == NodeState.KILLED
        assert dependent.attempt == 0
        assert script.sequence(node_id) == []
        assert dependent.terminal_reason == f"not dispatched: {dependency} did not merge"
        assert f"reason: {dependent.terminal_reason}" in node_line(status, node_id)


async def test_failed_ladder_gives_its_reap_path_dependent_a_reason(
    env: WorkflowEnvironment,
) -> None:
    script = exhausted("KILL", env.client)
    graph = make_graph([
        make_node("us1", "US1"),
        make_node("us2", "US2", depends_on=["us1"]),
    ])
    status = await asyncio.wait_for(run_epic(env, script, graph=graph), timeout=60)
    print("failed ladder:", status.epic_state.value)
    for node_id in status.nodes:
        print(node_line(status, node_id))

    assert status.nodes["us1"].state == NodeState.KILLED
    assert status.nodes["us1"].attempt == 4
    assert status.nodes["us2"].state == NodeState.KILLED
    assert status.nodes["us2"].attempt == 0
    assert script.sequence("us2") == []
    assert status.nodes["us2"].terminal_reason == "not dispatched: us1 did not verify"
    assert "reason: not dispatched: us1 did not verify" in node_line(status, "us2")
    assert status.epic_state == EpicState.COMPLETED


def test_lock_out_names_only_dead_edges_in_declaration_order() -> None:
    """Mixed edge kinds retain authored order and exclude parked/waiting edges."""
    interpreter = EpicWorkflow()
    interpreter._nodes = {
        node_id: NodeRecord(node_id, "branch", state=state)
        for node_id, state in (
            ("verify_b", NodeState.FAILED), ("verify_a", NodeState.KILLED),
            ("merge_b", NodeState.KILLED), ("merge_a", NodeState.PASSED),
            ("parked", NodeState.WAITING_OPERATOR), ("waiting", NodeState.PASSED),
            ("merged", NodeState.MERGED), ("dependent", NodeState.PENDING),
        )
    }
    for node_id in ("merge_a", "parked"):
        interpreter._nodes[node_id].landing = Landing(
            node_id, "branch", 1, state=LandingState.KILLED,
        )
    node = make_node(
        "dependent", "US2",
        depends_on=["verify_b", "merged", "verify_a"],
        depends_on_merged=["merge_b", "parked", "merge_a", "waiting", "merged"],
    )
    resolved = ResolvedNode(node, "scripted-alias", ["scripted-alias"], "worktree", 60)

    interpreter._lock_out_dependents([resolved])

    dependent = interpreter._nodes["dependent"]
    assert dependent.state == NodeState.KILLED
    assert dependent.attempt == 0
    assert dependent.terminal_reason == (
        "not dispatched: verify_b did not verify; verify_a did not verify; "
        "merge_b did not merge; merge_a did not merge"
    )
    assert interpreter._nodes["parked"].state == NodeState.WAITING_OPERATOR
    assert interpreter._nodes["waiting"].state == NodeState.PASSED


@pytest.mark.parametrize("halt_after_pass", [True, False], ids=["halted", "all-merged"])
async def test_waiting_and_merged_nodes_have_no_terminal_reason(
    env: WorkflowEnvironment, halt_after_pass: bool,
) -> None:
    script = PollingWorld(
        {"us1": [passing()], "us2": [passing()]}, client=env.client,
    )
    status = await asyncio.wait_for(
        run_epic(env, script, graph=merge_chain(), halt_after_pass=halt_after_pass),
        timeout=60,
    )
    print("halt-after-pass:" if halt_after_pass else "all merged:", status.epic_state.value)
    for node_id, node in status.nodes.items():
        line = node_line(status, node_id)
        print(line)
        assert node.terminal_reason is None
        assert "reason:" not in line
    assert status.epic_state == EpicState.COMPLETED
    if halt_after_pass:
        assert status.nodes["us1"].state == NodeState.PASSED
        assert status.nodes["us2"].state == NodeState.PENDING
        assert status.nodes["us2"].attempt == 0
        assert script.sequence("us2") == []
        assert script.landing_requests == []
        assert script.enqueue_requests == []
    else:
        assert all(node.state == NodeState.MERGED for node in status.nodes.values())
        assert script.sequence("us2").count("run_agent_attempt") == 1


async def test_parked_landing_leaves_its_dependent_pending_without_a_reason(
    env: WorkflowEnvironment,
) -> None:
    script = PollingWorld(
        {"us1": [passing(), passing()], "us2": [passing()]},
        client=env.client, press="PAUSE_EPIC",
        poll_answers={"us1": [checks_failed_snapshot()]},
    )
    script.script_sync("us1", clean=True, base_ref="c0ffee")
    async with start_epic(
        env, script, graph=merge_chain(),
        landing_config=LandingConfig(max_recovery_cycles=1, poll_interval_s=0),
    ) as handle:
        parked = await asyncio.wait_for(
            wait_for_status(
                handle, paused_with("us1", NodeState.WAITING_OPERATOR),
                what="us1's landing escalation to park the epic",
            ), timeout=60,
        )
        assert parked.nodes["us1"].landing_state == LandingState.KILLED
        await handle.signal("resume_epic")
        status = await asyncio.wait_for(handle.result(), timeout=60)

    print("parked landing after resume:", status.epic_state.value)
    for node_id in status.nodes:
        print(node_line(status, node_id))
    assert status.epic_state == EpicState.COMPLETED
    assert status.nodes["us1"].state == NodeState.WAITING_OPERATOR
    assert status.nodes["us2"].state == NodeState.PENDING
    assert status.nodes["us2"].attempt == 0
    assert status.nodes["us2"].terminal_reason is None
    assert script.sequence("us2") == []
    assert "reason:" not in node_line(status, "us2")
