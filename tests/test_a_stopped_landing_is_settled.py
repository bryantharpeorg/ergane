"""A story and its pull request end together, or neither has ended.

The scheduler reads a landing by itself: a REJECTED one gets a recovery whatever
the story's own state says. So a story that was parked or called KILLED beside a
landing still open was not at rest. Its recovery ran anyway, or its landing held
the epic open with nobody left to drive it.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import Any

import pytest
from temporalio.exceptions import ApplicationError
from temporalio.testing import WorkflowEnvironment

from factory.mergequeue.models import LandingConfig, LandingState
from factory.verify.models import EscalationChoice
from factory.workgraph.models import EpicState, InferredEdge, NodeState
from factory.workgraph.workflow import EpicWorkflow

from tests.held_world import RAISED, HeldWorld, patch_markers, replay, without_patches
from tests.test_an_ended_landing_is_withdrawn import WithdrawingWorld
from tests.test_interpreter import (
    KILL_SIGNAL,
    RESUME_SIGNAL,
    SETTLE_S,
    checks_failed_snapshot,
    env,  # noqa: F401 — shared Temporal fixture
    failing,
    make_graph,
    make_node,
    merged_snapshot,
    one_node,
    passing,
    pending_snapshot,
    run_epic,
    signal_parked,
    start_epic,
    states,
    wait_for_status,
)

PARK_PATCH = "a-refused-push-park-ends-its-landing-v1"
SETTLED_PATCH = "a-stopped-landing-is-settled-v1"
TWO_CYCLES = LandingConfig(poll_interval_s=1, max_recovery_cycles=2)
#: What an epic gets when nobody sets it: one recovery.
AS_SHIPPED = LandingConfig(poll_interval_s=1)


def merge_gated() -> Any:
    return make_graph([
        make_node("us1", "US1"), make_node("us2", "US2", depends_on_merged=["us1"]),
    ])


async def finished(env: WorkflowEnvironment, world: Any, **inputs: Any) -> Any:
    inputs = {"graph": merge_gated(), "landing_config": TWO_CYCLES, **inputs}
    return await asyncio.wait_for(run_epic(env, world, **inputs), timeout=60)


# --- PAUSE_EPIC on a refused re-push --------------------------------------------


def refused_push(env: WorkflowEnvironment) -> WithdrawingWorld:
    """us1's recovery passes, its re-push is refused, and the page gets PAUSE_EPIC."""
    return WithdrawingWorld(
        {"us1": [passing(), passing()], "us2": [passing()]},
        client=env.client, press="PAUSE_EPIC", push_conflicts=True,
        poll_answers={"us1": [checks_failed_snapshot()]},
    )


def parked(status: Any) -> bool:
    return (
        status.epic_state == EpicState.PAUSED
        and status.nodes["us1"].state == NodeState.WAITING_OPERATOR
    )


async def test_a_story_parked_on_a_refused_push_is_still_parked_after_a_resume(
    env: WorkflowEnvironment,
) -> None:
    world = refused_push(env)
    async with start_epic(
        env, world, graph=merge_gated(), landing_config=TWO_CYCLES
    ) as handle:
        at_the_park = await wait_for_status(handle, parked, what="the park")
        before = list(world.calls)
        await handle.signal(RESUME_SIGNAL)
        await asyncio.sleep(SETTLE_S)
        resumed = await wait_for_status(handle, parked, what="the park to hold")
        assert world.calls == before
        await handle.signal(KILL_SIGNAL)
        await asyncio.wait_for(handle.result(), timeout=60)

    assert at_the_park.nodes["us1"].landing_state == LandingState.KILLED
    # us2 waits for us1's merge, which only its operator can still bring about.
    assert resumed.nodes["us2"].state == NodeState.PENDING
    assert len(world.escalation_requests) == 1
    await replay(world)


async def test_a_history_that_recovered_a_parked_story_still_replays(
    env: WorkflowEnvironment, monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = refused_push(env)
    with monkeypatch.context() as older:
        without_patches(older, PARK_PATCH)
        async with start_epic(
            env, world, graph=merge_gated(), landing_config=TWO_CYCLES
        ) as handle:
            await wait_for_status(handle, parked, what="the park")
            await handle.signal(RESUME_SIGNAL)
            status = await asyncio.wait_for(handle.result(), timeout=60)

    assert states(status) == {"us1": NodeState.KILLED, "us2": NodeState.KILLED}
    assert PARK_PATCH not in patch_markers(await world.handle.fetch_history())
    await replay(world)


# --- a coroutine that raises ----------------------------------------------------


def recovery_that_raises(
    env: WorkflowEnvironment, activity: str, call: Any, *, press: str | None = None,
) -> HeldWorld:
    """us1 is rejected, and one activity of its first recovery raises for good."""
    world = HeldWorld(
        {"us1": [passing(), passing(), passing()], "us2": [passing()]},
        client=env.client, press=press, raises_on={(activity, "us1"): call},
    )
    world.script_landing("us1", checks_failed_snapshot(), merged_snapshot())
    world.script_sync("us1", clean=True, base_ref="c0ffee")
    return world


every_step = pytest.mark.parametrize(
    ("activity", "call"),
    [
        ("sync_landing_branch", 1),
        ("fetch_check_failure", 1),
        ("issue_attempt_key", 2),
        ("run_gates", 2),
        ("salvage_worktree", 2),
    ],
)


@every_step
async def test_a_recovery_that_raised_is_tried_again_and_locks_nobody_out(
    env: WorkflowEnvironment, activity: str, call: int,
) -> None:
    world = recovery_that_raises(env, activity, call)

    status = await finished(env, world)

    assert states(status) == {"us1": NodeState.MERGED, "us2": NodeState.MERGED}
    assert status.nodes["us1"].recovery_cycles == 2
    # The failure is not what became of the story.
    assert status.nodes["us1"].terminal_reason is None
    assert not world.escalation_requests
    await replay(world)


async def paused(env: WorkflowEnvironment, world: HeldWorld) -> Any:
    """The epic as nobody answering leaves it; then stopped, so the test can end."""
    async with start_epic(
        env, world, graph=merge_gated(), landing_config=AS_SHIPPED
    ) as handle:
        result = asyncio.create_task(handle.result())
        try:
            status = await wait_for_status(handle, parked, what="the park")
            await signal_parked(handle, result, KILL_SIGNAL)
        finally:
            result.cancel()
    await replay(world)
    return status


@every_step
async def test_a_last_recovery_that_raised_pauses_the_epic_when_nobody_answers(
    env: WorkflowEnvironment, activity: str, call: int,
) -> None:
    """The page used to say the queue had refused the tree again, and silence killed it."""
    world = recovery_that_raises(env, activity, call)

    status = await paused(env, world)

    [page] = world.escalation_requests
    assert [str(choice) for choice in page.choices] == [
        "RETRY", "KILL", "PAUSE_EPIC", "KILL_EPIC",
    ]
    assert page.default_choice == EscalationChoice.PAUSE_EPIC
    assert page.exhausted_bound is None
    assert "stopped part way" in page.history_summary
    assert RAISED in page.history_summary
    assert RAISED in status.nodes["us1"].terminal_reason
    # us2 waits for us1's merge, which its operator can still bring about.
    assert status.nodes["us2"].state == NodeState.PENDING


@every_step
async def test_a_retry_runs_the_last_recovery_again(
    env: WorkflowEnvironment, activity: str, call: int,
) -> None:
    world = recovery_that_raises(env, activity, call, press="RETRY")

    status = await finished(env, world, landing_config=AS_SHIPPED)

    assert states(status) == {"us1": NodeState.MERGED, "us2": NodeState.MERGED}
    assert status.nodes["us1"].terminal_reason is None
    assert len(world.escalation_requests) == 1
    await replay(world)


async def test_a_pause_that_cannot_save_the_tree_is_still_a_pause(
    env: WorkflowEnvironment,
) -> None:
    """A full disk stops the recovery, and then the salvage of the park as well."""
    world = recovery_that_raises(env, "salvage_worktree", range(2, 9))

    status = await paused(env, world)

    assert status.nodes["us1"].landing_state == LandingState.KILLED
    assert RAISED in status.nodes["us1"].terminal_reason
    assert status.nodes["us2"].state == NodeState.PENDING


async def test_a_page_that_could_not_be_sent_is_not_a_recovery_that_stopped(
    env: WorkflowEnvironment,
) -> None:
    """The recovery ran and failed, and the second page still has to say so."""
    world = HeldWorld(
        {"us1": [passing(), failing(2)]},
        client=env.client, press="KILL", raises_on={("send_escalation", "us1"): 1},
    )
    world.script_landing("us1", checks_failed_snapshot())
    world.script_sync("us1", clean=True, base_ref="c0ffee")

    status = await finished(env, world, graph=one_node(), landing_config=AS_SHIPPED)

    [page] = world.escalation_requests
    assert status.nodes["us1"].state == NodeState.KILLED
    assert "RETRY" not in [str(choice) for choice in page.choices]
    assert "max_recovery_cycles = 1" in page.exhausted_bound
    assert "stopped part way" not in page.history_summary


async def test_a_story_that_shares_a_file_waits_for_the_recovery_after_a_raise(
    env: WorkflowEnvironment,
) -> None:
    """The edge holds two stories off one file, and us1 can still land."""
    world = recovery_that_raises(env, "issue_attempt_key", 2)
    graph = replace(
        merge_gated(), inferred_edges=(InferredEdge("us2", "us1", ("shared.py",)),)
    )

    status = await finished(env, world, graph=graph, max_concurrent_nodes=2)

    assert states(status) == {"us1": NodeState.MERGED, "us2": NodeState.MERGED}
    # A merge takes the worktree away, and only then may us2 have one.
    assert world.node_calls.index(("us1", "remove_worktree")) < world.node_calls.index(
        ("us2", "prepare_worktree")
    )


async def test_a_landing_that_never_reached_the_queue_ends_with_its_story(
    env: WorkflowEnvironment,
) -> None:
    """Nothing polls it, so the epic used to stay RUNNING with nothing left to do."""
    world = HeldWorld(
        {"us1": [passing()], "us2": [passing()]},
        client=env.client, raises_on={("enqueue_landing", "us1"): 1},
    )
    world.script_landing("us1", pending_snapshot())

    status = await finished(env, world)

    node = status.nodes["us1"]
    assert status.epic_state == EpicState.COMPLETED
    assert states(status) == {"us1": NodeState.KILLED, "us2": NodeState.KILLED}
    assert node.landing_state == LandingState.KILLED
    assert RAISED in node.terminal_reason
    # Read, withdrawn and put away, in the order of every other killed landing.
    assert world.sequence("us1")[-4:] == [
        "poll_landing", "disable_auto_merge", "remove_worktree",
        "archive_and_clear_remote_branch",
    ]
    await replay(world)


async def test_a_landing_that_merged_behind_a_lost_answer_is_landed(
    env: WorkflowEnvironment,
) -> None:
    """The request to queue it worked, and only its answer was lost."""
    world = HeldWorld(
        {"us1": [passing()], "us2": [passing()]},
        client=env.client, raises_on={("enqueue_landing", "us1"): 1},
    )
    world.script_landing("us1", merged_snapshot())

    status = await finished(env, world)

    node = status.nodes["us1"]
    assert states(status) == {"us1": NodeState.MERGED, "us2": NodeState.MERGED}
    assert node.landing_state == LandingState.MERGED
    assert node.terminal_reason is None
    assert RAISED in node.housekeeping_report
    assert "disable_auto_merge" not in world.sequence("us1")
    await replay(world)


async def test_a_recovery_no_persona_can_run_ends_its_landing(
    env: WorkflowEnvironment, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The story was closed out, and its landing then began the same recovery again."""
    recover = EpicWorkflow._recovery_attempt

    async def unroutable(self: Any, *args: Any, **kwargs: Any) -> Any:
        def refused(*_: Any) -> Any:
            raise ApplicationError("no recorded timeout (scripted)", non_retryable=True)

        self._recorded_routing, self._attempt_limits = True, refused
        return await recover(self, *args, **kwargs)

    monkeypatch.setattr(EpicWorkflow, "_recovery_attempt", unroutable)
    world = recovery_that_raises(env, "issue_attempt_key", 0)

    status = await finished(env, world, graph=one_node())

    assert status.nodes["us1"].state == NodeState.KILLED
    assert status.nodes["us1"].landing_state == LandingState.KILLED
    assert status.nodes["us1"].terminal_reason == "no recorded timeout (scripted)"
    assert not world.escalation_requests
    assert world.sequence("us1").count("archive_and_clear_remote_branch") == 1


@pytest.mark.parametrize("activity", ["issue_attempt_key", "enqueue_landing"])
async def test_a_history_that_split_them_still_replays(
    env: WorkflowEnvironment, monkeypatch: pytest.MonkeyPatch, activity: str,
) -> None:
    """Recorded as it was: us1 KILLED beside an open landing, and us2 locked out."""
    recovers = activity == "issue_attempt_key"
    world = recovery_that_raises(env, activity, 2 if recovers else 1)
    with monkeypatch.context() as older:
        without_patches(older, SETTLED_PATCH)
        async with start_epic(
            env, world, graph=merge_gated(), landing_config=TWO_CYCLES
        ) as handle:
            if not recovers:
                await wait_for_status(
                    handle,
                    lambda status: "us2" in status.nodes
                    and status.nodes["us2"].state == NodeState.KILLED,
                    what="us2 to be locked out",
                )
                await handle.signal(KILL_SIGNAL)
            status = await asyncio.wait_for(handle.result(), timeout=60)

    assert status.nodes["us2"].state == NodeState.KILLED
    assert SETTLED_PATCH not in patch_markers(await world.handle.fetch_history())
    await replay(world)
