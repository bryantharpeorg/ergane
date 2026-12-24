"""`ergane build complete-node-externally` sends only what the epic can still read.

The epic buffers a hand-back for any node and answers nothing, so the command's
refusal is the only thing an operator hears. It is a reading of `epic_status`, and
these tests take that reading off real epics, page by page: what the command says
of a node has to be what the epic then does with it.
"""

from __future__ import annotations

from typing import Any

import pytest
from temporalio import activity
from temporalio.testing import WorkflowEnvironment

from factory.activities.verify_activities import RecordExternalCompletionInput
from factory.cli.nouns.build import hand_back_refusal
from factory.notify.service import EXTERNAL_COMPLETION_SIGNAL, SIGNAL_NAME
from factory.verify.models import EscalationChoice
from factory.workgraph.models import NodeState

from tests.test_315_us2_an_unjudged_story_is_held import RecoveringWorld
from tests.test_interpreter import (
    EPIC_ID,
    KILL_SIGNAL,
    ScriptedWorld,
    env,  # noqa: F401 — pytest fixture
    failing,
    judge_pass,
    one_node,
    passing,
    paused_with,
    questioning,
    scored,
    start_epic,
    states,
    wait_for_status,
)
from tests.test_launch_is_not_an_attempt import LaunchFailingWorld

#: Printed only when the factory has stopped building the node itself.
RECIPE = f"trailer: Rescue: {EPIC_ID}/us1: US1"


def recording(world: type[ScriptedWorld]) -> type[ScriptedWorld]:
    """`world`, with what the epic made of each hand-back kept on `handed_back`."""

    class Recording(world):  # type: ignore[misc, valid-type]
        def activities(self) -> list[Any]:
            self.handed_back: list[tuple[str, bool]] = []

            @activity.defn(name="record_external_completion")
            async def record(request: RecordExternalCompletionInput) -> None:
                self.handed_back.append((request.node_id, request.accepted))

            return [*super().activities(), record]

    return Recording


def stopped_epic(world: type[ScriptedWorld], client: Any, press: str | None) -> Any:
    """`us1` never passes, by its verdicts or by an agent that never starts."""
    script = {"us1": [failing(n) for n in range(1, 6)], "us3": [passing()]}
    return recording(world)(script, client=client, press=press)


async def refusal(handle: Any, node_id: str = "us1") -> str | None:
    """The command's own reading, off the document the command is answered with."""
    return hand_back_refusal(EPIC_ID, node_id, await handle.query("epic_status"))


async def hand_back(handle: Any) -> None:
    await handle.signal(
        EXTERNAL_COMPLETION_SIGNAL, args=["us1", "fix/by-hand", "operator:manual"]
    )


async def page_open(handle: Any, script: Any) -> None:
    await wait_for_status(
        handle,
        lambda status: "us1" in status.nodes
        and status.nodes["us1"].awaiting_operator
        and script.escalation_ids,
        what="us1's page to go out",
    )


async def answer(script: Any, client: Any, choice: EscalationChoice) -> None:
    page = script.escalation_ids[-1]
    await client.get_workflow_handle(page).signal(SIGNAL_NAME, args=[page, choice.value])


@pytest.mark.parametrize("world", [ScriptedWorld, LaunchFailingWorld])
async def test_a_page_that_stopped_the_ladder_refuses_a_hand_back(
    env: WorkflowEnvironment, world: type[ScriptedWorld]  # noqa: F811
) -> None:
    """The likeliest moment to finish the work by hand, and no answer but RETRY
    leads to a ladder that would read it. It was reported as sent."""
    script = stopped_epic(world, env.client, press=None)

    async with start_epic(env, script) as handle:
        await page_open(handle, script)
        said = await refusal(handle)
        pending = await refusal(handle, "us3")

        await hand_back(handle)
        await answer(script, env.client, EscalationChoice.KILL)
        status = await handle.result()

    assert said is not None and "waiting for an answer" in said and RECIPE in said
    # Nothing has stopped the factory building this one itself.
    assert pending is not None and "PENDING" in pending and "Rescue:" not in pending
    # The premise. An epic that took this hand-back would make the refusal wrong.
    assert script.handed_back == [("us1", False)]
    assert states(status)["us1"] == NodeState.KILLED


@pytest.mark.parametrize("world", [ScriptedWorld, LaunchFailingWorld])
async def test_a_node_parked_by_its_page_refuses_a_hand_back(
    env: WorkflowEnvironment, world: type[ScriptedWorld]  # noqa: F811
) -> None:
    """PAUSE_EPIC ends the ladder too, and nothing starts it again on a resume."""
    script = stopped_epic(world, env.client, press=EscalationChoice.PAUSE_EPIC.value)

    async with start_epic(env, script) as handle:
        await wait_for_status(
            handle,
            paused_with("us1", NodeState.WAITING_OPERATOR),
            what="us1 to park and the epic to pause",
        )
        said = await refusal(handle)
        await handle.signal(KILL_SIGNAL)
        await handle.result()

    assert said is not None and "parked by its page" in said and RECIPE in said


def test_a_node_that_may_be_built_again_is_not_said_to_be_parked_for_good() -> None:
    """Its question expired unanswered, and the next attempt waits for its lease. A page
    parks a node the same way in an epic that was resumed, so the reading names both."""
    node = {
        "state": NodeState.WAITING_OPERATOR.value, "attempt": 1, "awaiting_operator": False,
        "history": [{"attempt": 1, "verdict": "FAIL", "uncharged_reason": ""}],
    }

    said = {
        state: hand_back_refusal(EPIC_ID, "us1", {"epic_state": state, "nodes": {"us1": node}})
        for state in ("RUNNING", "PAUSED")
    }

    assert "or about to start another attempt" in said["RUNNING"]
    assert "Only if none does, land the branch by hand" in said["RUNNING"]
    assert "about to start" not in said["PAUSED"] and RECIPE in said["PAUSED"]


async def test_the_attempt_a_retry_grants_reads_a_hand_back(
    env: WorkflowEnvironment,  # noqa: F811
) -> None:
    """The way through that docs/cli/build.md gives an operator with a page open."""
    script = stopped_epic(ScriptedWorld, env.client, press=None)

    async with start_epic(env, script) as handle:
        await page_open(handle, script)
        script.blocking_activity = "run_agent_attempt"
        await answer(script, env.client, EscalationChoice.RETRY)
        await script.activity_blocked.wait()
        said = await refusal(handle)

        await hand_back(handle)
        script.release_activity.set()
        status = await handle.result()

    assert said is None
    assert script.handed_back == [("us1", True)]
    assert status.nodes["us1"].provenance == "operator:manual"


async def test_a_page_the_ladder_outlives_refuses_nothing(
    env: WorkflowEnvironment,  # noqa: F811
) -> None:
    """An agent's question parks a node that will be built again once answered."""
    script = questioning(env.client)

    async with start_epic(env, script) as handle:
        await wait_for_status(
            handle,
            paused_with("us1", NodeState.WAITING_OPERATOR),
            what="us1 to park on its question",
        )
        said = await refusal(handle)
        await handle.signal(KILL_SIGNAL)
        await handle.result()

    assert said is None


async def test_a_held_judge_refuses_nothing(
    env: WorkflowEnvironment,  # noqa: F811
) -> None:
    """The attempt has no verdict yet, and the ladder decides once it has one."""
    script = RecoveringWorld(
        {"us1": [scored(judge_pass())]}, client=env.client, scenarios=True
    )

    async with start_epic(env, script, graph=one_node()) as handle:
        await page_open(handle, script)
        said = await refusal(handle)
        await handle.signal(KILL_SIGNAL)
        await handle.result()

    assert said is None
