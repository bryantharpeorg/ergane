"""An edge the deriver added to keep two stories off one file dies with its need.

`slice_contention: order` makes the later of two stories that touch one file wait
for the earlier one's merge. Nobody wrote that the later story needs the earlier
one's code. So when the earlier story ends without merging there is nothing left
to collide with, and the later one runs instead of being killed undispatched.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import Any

import pytest
from temporalio.testing import WorkflowEnvironment

from factory.workgraph.models import EpicState, InferredEdge, NodeState, WorkGraph

from tests.held_world import patch_markers, replay, without_patches
from tests.test_interpreter import (
    ScriptedWorld,
    dequeued_snapshot,
    env,  # noqa: F401 — shared Temporal fixture
    failing,
    make_graph,
    make_node,
    passing,
    run_epic,
    start_epic,
    states,
    wait_for_status,
)
from tests.test_pause_is_not_a_kill import paused_with, resumed_then_killed

PATCH_ID = "contention-edge-released-by-dead-predecessor"


def ordered(*, inferred: tuple[str, str] | None = ("us2", "us1")) -> WorkGraph:
    """`us2` waits for `us1`'s merge, `us3` for `us2`'s; the author wrote all but `inferred`."""
    graph = make_graph([
        make_node("us1", "US1"),
        make_node("us2", "US2", depends_on_merged=["us1"]),
        make_node("us3", "US3", depends_on_merged=["us2"]),
    ])
    if inferred is None:
        return graph
    return replace(graph, inferred_edges=[
        InferredEdge(*inferred, ["factory/shared.py"], "both slices name it"),
    ])


def first_story_fails(env: WorkflowEnvironment, press: str) -> ScriptedWorld:
    return ScriptedWorld(
        {"us1": [failing(n) for n in (1, 2, 3, 4)], "us2": [passing()], "us3": [passing()]},
        client=env.client, press=press,
    )


async def finished(env: WorkflowEnvironment, world: ScriptedWorld, graph: WorkGraph) -> Any:
    return await asyncio.wait_for(run_epic(env, world, graph=graph), timeout=60)


async def test_a_killed_story_releases_the_one_it_only_shared_a_file_with(
    env: WorkflowEnvironment,
) -> None:
    world = first_story_fails(env, "KILL")

    status = await finished(env, world, ordered())

    assert states(status) == {
        "us1": NodeState.KILLED, "us2": NodeState.MERGED, "us3": NodeState.MERGED,
    }
    assert status.nodes["us2"].terminal_reason is None
    await replay(world)


async def test_a_dead_landing_releases_it_too(env: WorkflowEnvironment) -> None:
    world = ScriptedWorld(
        {"us1": [passing()], "us2": [passing()], "us3": [passing()]}, client=env.client,
    )
    world.script_landing("us1", dequeued_snapshot())

    status = await finished(env, world, ordered())

    assert states(status) == {
        "us1": NodeState.KILLED, "us2": NodeState.MERGED, "us3": NodeState.MERGED,
    }


async def test_a_story_locked_out_as_the_epic_ends_releases_the_next(
    env: WorkflowEnvironment,
) -> None:
    """`us1`'s landing dies with nothing else running, so the scheduler notices `us2`
    only when it is about to finish. `us3` shared a file with `us2` and nothing more."""
    world = ScriptedWorld(
        {"us1": [passing()], "us2": [passing()], "us3": [passing()]}, client=env.client,
    )
    world.script_landing("us1", dequeued_snapshot())

    status = await finished(env, world, ordered(inferred=("us3", "us2")))

    assert states(status) == {
        "us1": NodeState.KILLED, "us2": NodeState.KILLED, "us3": NodeState.MERGED,
    }
    assert status.nodes["us2"].terminal_reason == "not dispatched: us1 did not merge"
    assert world.dispatched == ["us1", "us3"]
    await replay(world)


async def test_a_merge_still_comes_first(env: WorkflowEnvironment) -> None:
    """The ordering itself is unchanged: `us2` starts only once `us1` has merged."""
    world = ScriptedWorld(
        {"us1": [passing()], "us2": [passing()], "us3": [passing()]}, client=env.client,
    )

    status = await finished(env, world, ordered())

    assert set(states(status).values()) == {NodeState.MERGED}
    agents = [n for n, call in enumerate(world.calls) if call == "run_agent_attempt"]
    assert world.dispatched == ["us1", "us2", "us3"]
    assert world.calls.index("poll_landing") < agents[1]


async def test_an_edge_the_author_wrote_still_locks_out(env: WorkflowEnvironment) -> None:
    world = first_story_fails(env, "KILL")

    status = await finished(env, world, ordered(inferred=None))

    assert set(states(status).values()) == {NodeState.KILLED}
    assert status.nodes["us2"].terminal_reason == "not dispatched: us1 did not merge"
    assert PATCH_ID not in patch_markers(await world.handle.fetch_history())


async def test_a_parked_story_still_holds_the_file(env: WorkflowEnvironment) -> None:
    """A park is not an ending: the operator may yet rebuild `us1` on that file."""
    world = first_story_fails(env, "PAUSE_EPIC")
    async with start_epic(env, world, graph=ordered()) as handle:
        await wait_for_status(
            handle, paused_with("us1", NodeState.WAITING_OPERATOR), what="us1 to park",
        )
        held, _ended = await resumed_then_killed(handle, lambda status: True)

    assert held.epic_state == EpicState.PAUSED
    assert held.nodes["us2"].state == NodeState.PENDING
    assert "us2" not in world.dispatched


async def test_a_history_that_locked_the_story_out_still_replays(
    env: WorkflowEnvironment, monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = first_story_fails(env, "KILL")
    with monkeypatch.context() as older:
        without_patches(older, PATCH_ID)
        status = await finished(env, world, ordered())

    assert set(states(status).values()) == {NodeState.KILLED}
    assert PATCH_ID not in patch_markers(await world.handle.fetch_history())
    await replay(world)
