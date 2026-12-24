"""Cancelling an epic from Temporal ends it the way `ergane build kill` does.

A cancel used to end the workflow where it stood. The agent's key stayed live, its
tree was never salvaged, and an open pull request stayed armed to merge.
"""

from __future__ import annotations

import asyncio

import pytest
from temporalio.api.enums.v1 import EventType
from temporalio.client import WorkflowFailureError
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import UnsandboxedWorkflowRunner, Worker

from factory.mergequeue.models import LandingState
from factory.workgraph.models import EpicState, NodeState, Termination
from factory.workgraph.workflow import (
    EpicInput,
    EpicWorkflow,
    EscalationWorkflow,
    QuestionWorkflow,
)

from tests.held_world import HeldWorld, patch_markers, replay, without_patches
from tests.test_interpreter import (
    PROXY_URL,
    TASK_QUEUE,
    WORKFLOW_ID,
    ScriptedWorld,
    all_passing,
    calls_settled,
    env,  # noqa: F401 — shared Temporal fixture
    make_graph,
    make_node,
    one_node,
    passing,
    pending_snapshot,
    start_epic,
    states,
    wait_for,
    wait_for_status,
)

PATCH_ID = "a-cancel-runs-the-kill-sequence-v1"


async def test_a_cancelled_epic_closes_the_attempt_and_salvages_its_tree(
    env: WorkflowEnvironment,
) -> None:
    # The scripted agent waits to be stopped only once something has steered it, and
    # a resume of an epic that is not paused steers nothing.
    script = ScriptedWorld(
        all_passing(), client=env.client, await_cancel=True,
        signal_during={"us1": "resume_epic"},
    )
    async with start_epic(env, script) as handle:
        await wait_for(lambda: bool(script.attempts), what="us1's attempt to start")
        await handle.cancel()
        status = await asyncio.wait_for(handle.result(), timeout=60)
        await wait_for(lambda: script.cancellations == ["us1"], what="us1's agent to stop")

    assert status.epic_state == EpicState.KILLED
    assert set(states(status).values()) == {NodeState.KILLED}
    sequence = script.sequence("us1")
    assert script.teardown_for("us1", 1).termination == Termination.KILLED
    assert sequence.index("salvage_worktree") < sequence.index("remove_worktree")
    assert script.dispatched == ["us1"]
    await replay(script)


async def test_a_cancelled_epic_withdraws_its_open_landing(env: WorkflowEnvironment) -> None:
    script = ScriptedWorld({"us1": [passing()]}, client=env.client)
    number = script.script_landing("us1", *[pending_snapshot()] * 50)
    async with start_epic(env, script, graph=one_node()) as handle:
        await wait_for_status(
            handle,
            lambda status: "us1" in status.nodes
            and status.nodes["us1"].landing_state == LandingState.ENQUEUED,
            what="us1 to be queued",
        )
        await handle.cancel()
        status = await asyncio.wait_for(handle.result(), timeout=60)

    assert status.epic_state == EpicState.KILLED
    assert status.nodes["us1"].landing_state == LandingState.KILLED
    assert [request.pr_number for request in script.disable_requests] == [number]


async def test_a_cancel_while_a_kill_is_closing_out_lets_it_finish(
    env: WorkflowEnvironment,
) -> None:
    """The second way in: the kill was already waiting on us1's own ending."""
    script = HeldWorld(
        {"us1": [passing()], "us2": [passing()]}, client=env.client,
        await_cancel=True, agent_sleep_s=5, held={("salvage_worktree", "us1")},
    )
    graph = make_graph([make_node("us1", "US1"), make_node("us2", "US2")])
    async with start_epic(env, script, graph=graph) as handle:
        await wait_for(lambda: bool(script.attempts), what="us1's attempt to start")
        await handle.signal("kill_epic")
        await wait_for(lambda: bool(script.holding), what="the kill to reach us1's salvage")
        await handle.cancel()
        script.release()
        status = await asyncio.wait_for(handle.result(), timeout=60)

    assert status.epic_state == EpicState.KILLED
    assert "remove_worktree" in script.sequence("us1")
    assert set(states(status).values()) == {NodeState.KILLED}


@pytest.mark.parametrize("step", ["disable_auto_merge", "archive_and_clear_remote_branch"])
async def test_a_cancel_that_arrives_with_a_kill_steps_result_lets_the_kill_finish(
    env: WorkflowEnvironment, step: str,
) -> None:
    """The worker is away, as in a deploy, while one step of the kill finishes and the
    cancel arrives, so it reads both at once. The stories after that step were left."""
    ids = ["us1", "us2", "us3"]
    script = HeldWorld({n: [passing()] for n in ids}, client=env.client, held={(step, "us1")})
    numbers = [script.script_landing(n, *[pending_snapshot()] * 50) for n in ids]

    def workflow_worker() -> Worker:
        return Worker(
            env.client, task_queue=TASK_QUEUE, max_cached_workflows=0,
            workflows=[EpicWorkflow, EscalationWorkflow, QuestionWorkflow],
            workflow_runner=UnsandboxedWorkflowRunner(),
        )

    async def every_story_waits_in_the_queue(handle) -> bool:
        """Read from the history, and one story starts at a time: the time-skipping
        server now and then loses the workflow task of a worker without a cache when a
        query or a second result arrives beside it, and the epic then hangs."""
        tasks = [
            event.event_type for event in (await handle.fetch_history()).events
            if event.event_type in (
                EventType.EVENT_TYPE_WORKFLOW_TASK_SCHEDULED,
                EventType.EVENT_TYPE_WORKFLOW_TASK_STARTED,
                EventType.EVENT_TYPE_WORKFLOW_TASK_COMPLETED,
            )
        ]
        queued = len(script.enqueue_requests) == len(ids)
        await calls_settled(handle)
        return queued and tasks[-1] == EventType.EVENT_TYPE_WORKFLOW_TASK_COMPLETED

    async def finished(handle) -> int:
        return sum(
            event.event_type == EventType.EVENT_TYPE_ACTIVITY_TASK_COMPLETED
            for event in (await handle.fetch_history()).events
        )

    async with Worker(env.client, task_queue=TASK_QUEUE, activities=script.activities()):
        async with workflow_worker():
            handle = script.handle = await env.client.start_workflow(
                EpicWorkflow.run,
                EpicInput(
                    graph=make_graph([make_node(n, n.upper()) for n in ids]),
                    proxy_url=PROXY_URL, max_concurrent_nodes=1,
                ),
                id=WORKFLOW_ID, task_queue=TASK_QUEUE,
            )
            async with asyncio.timeout(30):
                while not await every_story_waits_in_the_queue(handle):
                    await asyncio.sleep(0.05)
            await handle.signal("kill_epic")
            await wait_for(lambda: bool(script.holding), what=f"the kill to reach {step}")
        before = await finished(handle)
        script.release()
        for _ in range(200):
            if await finished(handle) > before:
                break
            await asyncio.sleep(0.05)
        await handle.cancel()
        async with workflow_worker():
            status = await asyncio.wait_for(handle.result(), timeout=60)
            await replay(script)

    assert status.epic_state == EpicState.KILLED
    assert {request.pr_number for request in script.disable_requests} == set(numbers)
    archived = {n for n, call in script.node_calls if call == "archive_and_clear_remote_branch"}
    assert archived == set(ids)


async def test_a_cancelled_paused_epic_ends_killed(env: WorkflowEnvironment) -> None:
    script = ScriptedWorld(all_passing(), client=env.client, signal_during={"us1": "pause_epic"})
    async with start_epic(env, script) as handle:
        await wait_for_status(
            handle, lambda status: status.epic_state == EpicState.PAUSED, what="the pause",
        )
        await handle.cancel()
        status = await asyncio.wait_for(handle.result(), timeout=60)

    assert status.epic_state == EpicState.KILLED
    assert NodeState.PENDING not in states(status).values()


async def test_an_epic_a_cancel_had_already_closed_still_replays(
    env: WorkflowEnvironment, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Asking a closed epic for its status replays it, so its old ending has to hold."""
    script = ScriptedWorld(all_passing(), client=env.client, signal_during={"us1": "pause_epic"})
    with monkeypatch.context() as older:
        without_patches(older, PATCH_ID)
        async with start_epic(env, script) as handle:
            await wait_for_status(
                handle, lambda status: status.epic_state == EpicState.PAUSED, what="the pause",
            )
            await handle.cancel()
            with pytest.raises(WorkflowFailureError):
                await asyncio.wait_for(handle.result(), timeout=60)

    assert PATCH_ID not in patch_markers(await script.handle.fetch_history())
    await replay(script)


async def test_an_epic_cancelled_before_it_has_nodes_is_just_cancelled(
    env: WorkflowEnvironment,
) -> None:
    """Nothing was issued or created yet, so there is nothing to close."""
    script = HeldWorld(all_passing(), client=env.client, held={("validate_target_repo", "")})
    async with start_epic(env, script) as handle:
        await wait_for(lambda: bool(script.holding), what="the onboarding check to start")
        await handle.cancel()
        script.release()
        with pytest.raises(WorkflowFailureError):
            await asyncio.wait_for(handle.result(), timeout=60)
    assert script.dispatched == []

