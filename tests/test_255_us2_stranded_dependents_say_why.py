"""US2: dead dependency edges end unlaunched nodes with readable reasons."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import timedelta

from temporalio import activity
from temporalio.testing import WorkflowEnvironment

from factory.mergequeue.models import Landing, LandingConfig, LandingState, QueueOutcome
from factory.workgraph.models import EpicState, NodeRecord, NodeState, ResolvedNode, WorkGraph
from factory.workgraph.workflow import EpicWorkflow

from tests.test_interpreter import (
    dequeued_snapshot,
    env,  # noqa: F401 — shared Temporal fixture
    exhausted,
    make_graph,
    make_node,
    passing,
    run_epic,
    stalled_snapshot,
)
from tests.test_landing_poller_failure_is_visible import PollingWorld, node_line


class StalledWorld(PollingWorld):
    """Date the stalled fixture from this poll, beyond its queue wait window."""

    def _next_answer(self, node_id: str):
        snapshot = super()._next_answer(node_id)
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
