"""A story that becomes ready is started at once, whatever else is running.

A merge or a rejection is read by a landing's own poll task, not by a node that
is finishing. The scheduler used to wait only for a running node to finish, so a
story released by a merge, or a landing waiting for its recovery, sat behind an
unrelated story that could be hours from done.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

import pytest
from temporalio.testing import WorkflowEnvironment

from factory.mergequeue.models import LandingConfig, LandingState
from factory.workgraph.models import EpicState, NodeState
from factory.workgraph.workflow import EpicWorkflow

from tests.held_world import HeldWorld, patch_markers, replay, without_patches
from tests.test_interpreter import (
    ANSWER_TEXT,
    PAUSE_SIGNAL,
    QUESTION_BODY,
    RESUME_SIGNAL,
    SETTLE_S,
    checks_failed_snapshot,
    env,  # noqa: F401 — shared Temporal fixture
    make_graph,
    make_node,
    merged_snapshot,
    passing,
    start_epic,
    states,
    wait_for,
    wait_for_status,
)
from tests.test_subscription_accounting import SUBSCRIPTION_REGISTRY

PATCH_ID = "ready-node-wakes-scheduler-v1"
FAST_POLLS = LandingConfig(poll_interval_s=0)


def release_behind_a_merge() -> Any:
    """`us3` waits for `us2` to merge; `us1` has nothing to do with either."""
    return make_graph([
        make_node("us1", "US1"),
        make_node("us2", "US2"),
        make_node("us3", "US3", depends_on_merged=["us2"]),
    ])


async def started_while_held(
    env: WorkflowEnvironment,
    world: HeldWorld,
    predicate: Callable[[], bool],
    *,
    what: str,
    **inputs: Any,
) -> tuple[Any, Any]:
    """The status when `predicate` came true with the held node still open, and the end."""
    async with start_epic(
        env, world, max_concurrent_nodes=2, landing_config=FAST_POLLS, **inputs
    ) as handle:
        try:
            await wait_for(predicate, what=what)
            during = await handle.query(EpicWorkflow.epic_status)
        finally:
            world.release()
        return during, await asyncio.wait_for(handle.result(), timeout=60)


async def test_a_merge_starts_the_story_behind_it_while_another_is_running(
    env: WorkflowEnvironment,
) -> None:
    world = HeldWorld(
        {"us1": [passing()], "us2": [passing()], "us3": [passing()]},
        client=env.client,
        held={("run_agent_attempt", "us1")},
    )

    during, final = await started_while_held(
        env, world, lambda: "us3" in world.dispatched,
        what="us3 to start behind us2's merge", graph=release_behind_a_merge(),
    )

    assert during.nodes["us1"].state == NodeState.RUNNING
    assert during.nodes["us2"].state == NodeState.MERGED
    assert final.epic_state == EpicState.COMPLETED
    assert set(states(final).values()) == {NodeState.MERGED}
    await replay(world)


async def test_a_rejected_landing_recovers_while_another_story_is_running(
    env: WorkflowEnvironment,
) -> None:
    world = HeldWorld(
        {"us1": [passing()], "us2": [passing(), passing()]},
        client=env.client,
        held={("run_agent_attempt", "us1")},
    )
    world.script_landing("us2", checks_failed_snapshot(), merged_snapshot())
    world.script_sync("us2", clean=True, base_ref="c0ffee")

    during, final = await started_while_held(
        env, world, lambda: world.dispatched.count("us2") == 2,
        what="us2's recovery to start",
        graph=make_graph([make_node("us1", "US1"), make_node("us2", "US2")]),
    )

    assert during.nodes["us1"].state == NodeState.RUNNING
    assert during.nodes["us2"].recovery_cycles == 1
    assert set(states(final).values()) == {NodeState.MERGED}
    # One rejection is one recovery: a landing being recovered is not ready again.
    assert world.dispatched.count("us2") == 2


async def test_a_merge_starts_the_story_behind_it_while_another_landing_is_open(
    env: WorkflowEnvironment,
) -> None:
    """Nothing is running here: the scheduler is waiting on two landings."""
    world = HeldWorld(
        {"us1": [passing()], "us2": [passing()], "us3": [passing()]},
        client=env.client,
        held={("poll_landing", "us1")},
    )

    during, final = await started_while_held(
        env, world, lambda: "us3" in world.dispatched,
        what="us3 to start behind us2's merge", graph=release_behind_a_merge(),
    )

    assert during.nodes["us1"].landing_state == LandingState.ENQUEUED
    assert during.nodes["us2"].state == NodeState.MERGED
    assert set(states(final).values()) == {NodeState.MERGED}


async def test_a_story_its_subscription_limit_holds_back_neither_starts_nor_spins(
    env: WorkflowEnvironment, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A wake the scheduler then declines would loop without yielding."""
    monkeypatch.setattr("factory.config.load_personas", lambda path=None: SUBSCRIPTION_REGISTRY)
    monkeypatch.setattr("tests.test_interpreter.PERSONAS", SUBSCRIPTION_REGISTRY)
    world = HeldWorld(
        {"us1": [passing()], "us2": [passing()], "us3": [passing()]},
        client=env.client,
        held={("run_agent_attempt", "us1")},
    )
    graph = make_graph([
        make_node("us1", "US1", persona="subscription"),
        make_node("us2", "US2"),
        make_node("us3", "US3", persona="subscription", depends_on_merged=["us2"]),
    ])

    async with start_epic(
        env, world, graph=graph, max_concurrent_nodes=3,
        max_concurrent_subscription_nodes=1, landing_config=FAST_POLLS,
    ) as handle:
        await wait_for(lambda: bool(world.poll_requests), what="us2's landing to be read")
        await asyncio.sleep(SETTLE_S)
        held = await handle.query(EpicWorkflow.epic_status)
        assert held.nodes["us2"].state == NodeState.MERGED
        assert held.nodes["us3"].state == NodeState.PENDING
        assert "us3" not in world.dispatched
        world.release()
        final = await asyncio.wait_for(handle.result(), timeout=60)

    assert set(states(final).values()) == {NodeState.MERGED}


def ask_first(world: HeldWorld, node: str) -> None:
    world.question_bodies[node] = QUESTION_BODY
    world.question_answer = ANSWER_TEXT


async def pause_and_resume(handle: Any) -> None:
    await handle.signal(PAUSE_SIGNAL)
    await handle.signal(RESUME_SIGNAL)


@pytest.mark.parametrize("stop", ["answered-question", "pause-and-resume"])
async def test_a_story_is_started_after_a_pause_that_is_over(
    env: WorkflowEnvironment, stop: str,
) -> None:
    """The pause waited for every running story, and went on waiting once it was over."""
    world = HeldWorld(
        {"us1": [passing()], "us2": [passing(), passing()], "us3": [passing()]},
        client=env.client,
        held={("run_agent_attempt", "us1")},
    )
    if stop == "answered-question":
        ask_first(world, "us2")

    async with start_epic(
        env, world, graph=release_behind_a_merge(), max_concurrent_nodes=2,
        landing_config=FAST_POLLS,
    ) as handle:
        try:
            if stop == "pause-and-resume":
                await wait_for(lambda: bool(world.holding), what="us1 to run")
                await pause_and_resume(handle)
            await wait_for(
                lambda: "us3" in world.dispatched, what="us3 to start behind us2's merge"
            )
            during = await handle.query(EpicWorkflow.epic_status)
        finally:
            world.release()
        final = await asyncio.wait_for(handle.result(), timeout=60)

    assert during.epic_state == EpicState.RUNNING
    assert during.nodes["us1"].state == NodeState.RUNNING
    assert set(states(final).values()) == {NodeState.MERGED}
    await replay(world)


async def test_a_pause_still_dispatches_nothing(env: WorkflowEnvironment) -> None:
    world = HeldWorld(
        {"us1": [passing()], "us2": [passing()], "us3": [passing()]},
        client=env.client,
        held={("run_agent_attempt", "us1"), ("run_gates", "us2")},
    )

    async with start_epic(
        env, world, graph=release_behind_a_merge(), max_concurrent_nodes=2,
        landing_config=FAST_POLLS,
    ) as handle:
        await wait_for(lambda: len(world.holding) == 2, what="us1 and us2 to run")
        await handle.signal(PAUSE_SIGNAL)
        world.release()
        await wait_for_status(
            handle, lambda status: status.nodes["us2"].state == NodeState.MERGED, what="the merge"
        )
        await asyncio.sleep(SETTLE_S)
        assert "us3" not in world.dispatched
        await handle.signal(RESUME_SIGNAL)
        final = await asyncio.wait_for(handle.result(), timeout=60)

    assert set(states(final).values()) == {NodeState.MERGED}


@pytest.mark.parametrize("asks", [False, True], ids=["merge", "answered-question"])
async def test_a_history_older_than_the_wake_still_replays(
    env: WorkflowEnvironment, monkeypatch: pytest.MonkeyPatch, asks: bool,
) -> None:
    """Recorded without the marker, `us3` waited for `us1`; the replay must too."""
    world = HeldWorld(
        {"us1": [passing()], "us2": [passing(), passing()], "us3": [passing()]},
        client=env.client,
        held={("run_agent_attempt", "us1")},
    )
    if asks:
        ask_first(world, "us2")
    with monkeypatch.context() as older:
        without_patches(older, PATCH_ID)
        async with start_epic(
            env, world, graph=release_behind_a_merge(), max_concurrent_nodes=2,
            landing_config=FAST_POLLS,
        ) as handle:
            await wait_for(lambda: bool(world.poll_requests), what="us2's landing to be read")
            await asyncio.sleep(SETTLE_S)
            assert "us3" not in world.dispatched
            world.release()
            await asyncio.wait_for(handle.result(), timeout=60)

    assert PATCH_ID not in patch_markers(await world.handle.fetch_history())
    await replay(world)
