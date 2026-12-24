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
from factory.workgraph import workflow as workflow_module
from factory.workgraph.models import EpicState, NodeRecord, NodeState, ResolvedNode, WorkGraph
from factory.workgraph.workflow import EpicStatus, EpicWorkflow

from tests.held_world import HeldWorld, patch_markers, replay, without_patches
from tests.test_interpreter import (
    dequeued_snapshot,
    checks_failed_snapshot,
    env,  # noqa: F401 — shared Temporal fixture
    exhausted,
    failing,
    make_graph,
    make_node,
    passing,
    run_epic,
    start_epic,
    stalled_snapshot,
    wait_for_status,
)
from tests.test_landing_poller_failure_is_visible import PollingWorld, node_line
from tests.test_pause_is_not_a_kill import paused_with, resumed_then_killed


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
        status, _ended = await resumed_then_killed(handle, lambda status: True)

    print("parked landing after resume:", status.epic_state.value)
    for node_id in status.nodes:
        print(node_line(status, node_id))
    assert status.epic_state == EpicState.PAUSED
    assert status.nodes["us1"].state == NodeState.WAITING_OPERATOR
    assert status.nodes["us2"].state == NodeState.PENDING
    assert status.nodes["us2"].attempt == 0
    assert status.nodes["us2"].terminal_reason is None
    assert script.sequence("us2") == []
    assert "reason:" not in node_line(status, "us2")


async def _a_dead_landing_with_a_story_still_queued_behind_the_verdict(
    env: WorkflowEnvironment,
) -> tuple[HeldWorld, EpicStatus]:
    """us1 verified and its landing died; us2 waits only for a slot; us3 ends KILLED.

    One slot, and `us3` holds it until `us1`'s landing is dead. Its kill then runs
    the lock-out while `us2` is still PENDING, which is the only moment the two
    readings of `us1` could disagree.
    """
    world = HeldWorld(
        {"us1": [passing()], "us3": [failing(n) for n in (1, 2, 3, 4)], "us2": [passing()]},
        client=env.client, press="KILL",
        held={("run_agent_attempt", "us3")},
    )
    world.script_landing("us1", dequeued_snapshot())
    graph = make_graph([
        make_node("us1", "US1"),
        make_node("us3", "US3"),
        make_node("us2", "US2", depends_on=["us1"]),
    ])
    async with start_epic(
        env, world, graph=graph, landing_config=LandingConfig(poll_interval_s=0),
    ) as handle:
        try:
            dead = await wait_for_status(
                handle,
                lambda status: "us1" in status.nodes
                and status.nodes["us1"].landing_state == LandingState.KILLED,
                what="us1's landing to die while us3 holds the slot",
            )
        finally:
            world.release()
        assert dead.nodes["us1"].verified
        assert dead.nodes["us2"].state == NodeState.PENDING
        return world, await asyncio.wait_for(handle.result(), timeout=60)


async def test_a_verdict_outlives_the_landing_that_followed_it(
    env: WorkflowEnvironment,
) -> None:
    """A `depends_on` edge opens on the verdict, so a dead landing cannot close it."""
    world, status = await _a_dead_landing_with_a_story_still_queued_behind_the_verdict(env)

    assert status.nodes["us1"].state == NodeState.KILLED
    assert status.nodes["us3"].state == NodeState.KILLED
    assert status.nodes["us2"].state == NodeState.MERGED
    assert status.nodes["us2"].terminal_reason is None
    await replay(world)


async def test_a_history_that_closed_the_edge_still_replays(
    env: WorkflowEnvironment, monkeypatch: pytest.MonkeyPatch,
) -> None:
    with monkeypatch.context() as older:
        without_patches(older, "verified-edge-outlives-its-landing")
        world, status = await _a_dead_landing_with_a_story_still_queued_behind_the_verdict(env)
    assert status.nodes["us2"].state == NodeState.KILLED
    assert "verified-edge-outlives-its-landing" not in patch_markers(
        await world.handle.fetch_history()
    )
    await replay(world)


def test_a_dead_landing_still_closes_the_edge_that_waits_for_its_merge(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The two controls: nothing but a verdict opens the edge that waits for one."""
    monkeypatch.setattr(workflow_module.workflow, "patched", lambda name: True)
    interpreter = EpicWorkflow()
    interpreter._nodes = {
        "verified": NodeRecord("verified", "branch", state=NodeState.KILLED, verified=True),
        "unverified": NodeRecord("unverified", "branch", state=NodeState.KILLED),
        "on_verdict": NodeRecord("on_verdict", "branch"),
        "on_no_verdict": NodeRecord("on_no_verdict", "branch"),
        "on_merge": NodeRecord("on_merge", "branch"),
    }

    interpreter._lock_out_dependents([
        ResolvedNode(node, "scripted-alias", ["scripted-alias"], "worktree", 60)
        for node in (
            make_node("on_verdict", "US1", depends_on=["verified"]),
            make_node("on_no_verdict", "US2", depends_on=["unverified"]),
            make_node("on_merge", "US3", depends_on_merged=["verified"]),
        )
    ])

    assert interpreter._nodes["on_verdict"].state == NodeState.PENDING
    assert interpreter._nodes["on_no_verdict"].terminal_reason == (
        "not dispatched: unverified did not verify"
    )
    assert interpreter._nodes["on_merge"].terminal_reason == (
        "not dispatched: verified did not merge"
    )
