"""An attempt a spent usage window stopped is waited for, and nobody is charged.

The epic runs for real over a clock the test owns, so a five-hour wait is five
hours of the workflow's time and none of the suite's.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest
from temporalio import activity
from temporalio.worker import Replayer, UnsandboxedWorkflowRunner

from factory.activities.usage_activities import TeardownInput
from factory.usage.models import Termination
from factory.verify.ladder import (
    DEBUGGER_PERSONA,
    MAX_USAGE_WINDOW_STOPS,
    exhausted_bound,
    grant_produces_work,
    next_action,
)
from factory.verify.models import (
    UNCHARGED_USAGE_WINDOW,
    AttemptRecord,
    EscalationChoice,
    NextAction,
    OverallVerdict,
    VerificationConfig,
)
from factory.workgraph import workflow as workflow_module
from factory.workgraph.models import AdapterResult, AttemptContext, EpicState, NodeState
from tests.test_interpreter import (
    ANSWER_TEXT,
    QUESTION_BODY,
    ScriptedWorld,
    checks_failed_snapshot,
    env,  # noqa: F401 — pytest fixture, re-exported for this module
    failing,
    merged_snapshot,
    one_node,
    passing,
    run_epic,
    start_epic,
    states,
    wait_for_status,
)

RESETS_IN = timedelta(hours=5)
REFUSAL = "You've hit your 5-hour limit · resets 4:07am"
WINDOW_LENGTH_UNKNOWN = timedelta(hours=1)


class LimitedWorld(ScriptedWorld):
    """A world whose provider stops the attempts named in `stopped`."""

    def __init__(self, script: Any, *, env: Any, stopped: set[int], resets: bool = True,
                 termination: Termination = Termination.AGENT_ERROR, **kwargs: Any) -> None:
        super().__init__(script, client=env.client, **kwargs)
        self._env = env
        self._stopped = stopped
        self._resets = resets
        self._termination = termination
        self.launched_at: dict[int, datetime] = {}
        self.keys_closed_at: list[datetime] = []

    def activities(self) -> list[Any]:
        functions = {
            activity._Definition.must_from_callable(function).name: function
            for function in super().activities()
        }
        original = functions["run_agent_attempt"]

        @activity.defn(name="run_agent_attempt")
        async def launch(context: AttemptContext) -> AdapterResult:
            now = await self._env.get_current_time()
            self.launched_at[context.attempt] = now
            result = await original(context)
            if context.attempt not in self._stopped:
                return result
            return replace(
                result,
                termination=self._termination,
                detail=REFUSAL,
                usage_window_spent=True,
                limit_reset_time=(now + RESETS_IN).isoformat() if self._resets else "",
            )

        close_key = functions["teardown_attempt"]

        @activity.defn(name="teardown_attempt")
        async def teardown(request: TeardownInput) -> Any:
            self.keys_closed_at.append(await self._env.get_current_time())
            return await close_key(request)

        functions["run_agent_attempt"] = launch
        functions["teardown_attempt"] = teardown
        return list(functions.values())


@pytest.mark.parametrize(
    "termination", [Termination.AGENT_ERROR, Termination.PRE_AGENT_FAILURE],
    ids=["mid-attempt", "at-launch"],
)
async def test_the_next_attempt_starts_when_the_window_resets(
    env: Any, termination: Termination
) -> None:
    script = LimitedWorld(
        {"us1": [passing(), passing()]}, env=env, stopped={1}, termination=termination
    )

    status = await run_epic(env, script, graph=one_node(), halt_after_pass=True)

    node = status.nodes["us1"]
    assert node.state == NodeState.PASSED
    assert script.launched_at[2] - script.launched_at[1] >= RESETS_IN

    stopped, passed = node.history
    assert (stopped.attempt, stopped.verdict) == (1, OverallVerdict.FAIL)
    assert stopped.uncharged_reason == UNCHARGED_USAGE_WINDOW
    assert stopped.pre_agent is False
    assert passed.verdict == OverallVerdict.PASS
    assert node.ladder_ordinal == 1

    # Nothing graded the unfinished tree; its work was kept, and its key was
    # closed before the wait rather than after it.
    assert len(script.gate_requests) == 1
    assert [salvage.attempt for salvage in script.salvages][:1] == [1]
    assert script.keys_closed_at[0] - script.launched_at[1] < RESETS_IN
    # The note describes a wait, and the wait is over.
    assert node.attempt_note is None
    # The next agent finds the kept work, and is told why it stops where it does.
    assert "usage window ran out" in script.prompts_for("us1")[1]


async def test_the_status_says_what_is_waited_for_and_a_kill_ends_the_wait(env: Any) -> None:
    script = LimitedWorld({"us1": [passing()]}, env=env, stopped={1})

    async with start_epic(env, script, graph=one_node()) as handle:
        waiting = await wait_for_status(
            handle,
            lambda status: "us1" in status.nodes
            and "next attempt starts at" in (status.nodes["us1"].attempt_note or ""),
            what="the wait",
        )
        assert REFUSAL in waiting.nodes["us1"].attempt_note
        await handle.signal("kill_epic")
        status = await handle.result()

    assert states(status) == {"us1": NodeState.KILLED}
    assert list(script.launched_at) == [1]


async def test_a_limit_with_no_reset_time_is_tried_again_after_an_hour(env: Any) -> None:
    script = LimitedWorld(
        {"us1": [passing(), passing()]}, env=env, stopped={1}, resets=False
    )

    await run_epic(env, script, graph=one_node(), halt_after_pass=True)

    assert script.launched_at[2] - script.launched_at[1] >= WINDOW_LENGTH_UNKNOWN


async def test_stops_in_a_row_reach_the_operator_and_silence_pauses(env: Any) -> None:
    """Uncharged and unbounded would relaunch forever on a refusal that is not
    really a window."""
    attempts = set(range(1, MAX_USAGE_WINDOW_STOPS + 1))
    script = LimitedWorld(
        {"us1": [passing() for _ in attempts]}, env=env, stopped=attempts, press="KILL"
    )

    status = await run_epic(env, script, graph=one_node())

    assert set(script.launched_at) == attempts
    assert script.gate_requests == []
    [escalation] = script.escalation_requests
    assert escalation.default_choice == EscalationChoice.PAUSE_EPIC
    assert "usage window" in escalation.exhausted_bound
    # No gate ran, so the history has nothing to say about what stopped them.
    assert REFUSAL in escalation.history_summary
    assert "the window resets at" in escalation.history_summary
    assert EscalationChoice.RETRY in escalation.choices
    assert status.nodes["us1"].ladder_ordinal == 0


async def test_the_debugger_gets_its_turn_back(env: Any) -> None:
    """The last rung runs once. A stop that counted as that once would end the
    node on a debugger that never finished."""
    failures = VerificationConfig().max_attempts
    script = LimitedWorld(
        {"us1": [*(failing(n) for n in range(1, failures + 1)), passing(), passing()]},
        env=env, stopped={failures + 1},
    )

    status = await run_epic(env, script, graph=one_node(), halt_after_pass=True)

    history = status.nodes["us1"].history
    assert [record.persona for record in history[failures:]] == [DEBUGGER_PERSONA] * 2
    assert status.nodes["us1"].state == NodeState.PASSED


async def test_an_operators_answer_is_given_again(env: Any) -> None:
    """The agent it was given to was stopped before it could use it."""
    script = LimitedWorld(
        {"us1": [passing(), passing(), passing()]}, env=env, stopped={2}
    )
    script.question_bodies["us1"] = QUESTION_BODY
    script.question_answer = ANSWER_TEXT

    await run_epic(env, script, graph=one_node(), halt_after_pass=True)

    prompts = {context.attempt: context.prompt for context in script.attempts}
    assert ANSWER_TEXT in prompts[2]
    assert ANSWER_TEXT in prompts[3]


async def test_a_stopped_recovery_starts_again_in_the_same_cycle(env: Any) -> None:
    """A recovery cycle is bounded too, and a stop is not a failed one. Its tree
    may hold a conflict half resolved, which a commit would call finished."""
    script = LimitedWorld(
        {"us1": [passing(), passing(), passing()]}, env=env, stopped={2}
    )
    script.script_landing("us1", checks_failed_snapshot(), merged_snapshot())
    script.script_sync("us1", clean=True, base_ref="c0ffee")

    status = await run_epic(env, script, graph=one_node())

    assert states(status) == {"us1": NodeState.MERGED}
    assert script.launched_at[3] - script.launched_at[2] >= RESETS_IN
    assert script.escalation_requests == []
    assert [r.uncharged_reason for r in status.nodes["us1"].history] == [
        "", UNCHARGED_USAGE_WINDOW, "",
    ]
    assert 2 not in [salvage.attempt for salvage in script.salvages]
    # The usage record says why that attempt ended, as one on the ladder does.
    assert script.teardown_for("us1", 2).launch_reason == REFUSAL
    assert script.teardown_for("us1", 3).launch_reason is None


#: Attempt 1 passes and the queue rejects it, so the recovery starts at 2.
STOPPED_IN_RECOVERY = set(range(2, 2 + MAX_USAGE_WINDOW_STOPS))


def rejected_then_stopped(env: Any, stopped: set[int], **kwargs: Any) -> LimitedWorld:
    script = LimitedWorld(
        {"us1": [passing() for _ in range(max(stopped) + 1)]},
        env=env, stopped=stopped, **kwargs,
    )
    script.script_landing("us1", checks_failed_snapshot(), merged_snapshot())
    script.script_sync("us1", clean=True, base_ref="c0ffee")
    return script


@pytest.mark.parametrize("delivered", [True, False], ids=["silence", "nobody-was-reached"])
async def test_stops_in_a_row_in_a_recovery_pause_the_epic_and_say_why(
    env: Any, delivered: bool
) -> None:
    """The story is verified, and its account is what stopped. The page used to say
    that the queue had rejected it again, and nobody answering killed it."""
    script = rejected_then_stopped(env, STOPPED_IN_RECOVERY, delivered=delivered)

    async with start_epic(env, script, graph=one_node()) as handle:
        await env.sleep(MAX_USAGE_WINDOW_STOPS * RESETS_IN)
        paused = await wait_for_status(
            handle, lambda status: status.epic_state == EpicState.PAUSED, what="the pause"
        )
        assert states(paused) == {"us1": NodeState.WAITING_OPERATOR}
        await handle.signal("kill_epic")
        await handle.result()

    assert set(script.launched_at) == {1, *STOPPED_IN_RECOVERY}
    [page] = script.escalation_requests
    assert page.default_choice == EscalationChoice.PAUSE_EPIC
    assert EscalationChoice.RETRY in page.choices
    assert "usage window" in page.exhausted_bound
    assert "max_recovery_cycles" not in page.exhausted_bound
    assert REFUSAL in page.history_summary
    assert "the window resets at" in page.history_summary


async def test_an_operators_retry_starts_the_stopped_recovery_again_at_once(env: Any) -> None:
    """They have topped the account up. One press is one more attempt, so an account
    that still has nothing left asks again."""
    after_the_first_press = max(STOPPED_IN_RECOVERY) + 1
    script = rejected_then_stopped(
        env, STOPPED_IN_RECOVERY | {after_the_first_press}, press="RETRY"
    )

    status = await run_epic(env, script, graph=one_node())

    node = status.nodes["us1"]
    assert states(status) == {"us1": NodeState.MERGED}
    assert len(script.escalation_requests) == 2
    assert node.recovery_cycles == 1
    assert node.attempt_note is None
    launched = script.launched_at
    assert launched[after_the_first_press] - launched[after_the_first_press - 1] < RESETS_IN


async def test_an_operators_retry_on_the_ladder_takes_the_note_away(env: Any) -> None:
    stopped = set(range(1, 1 + MAX_USAGE_WINDOW_STOPS))
    script = LimitedWorld(
        {"us1": [passing() for _ in range(len(stopped) + 1)]},
        env=env, stopped=stopped, press="RETRY",
    )

    status = await run_epic(env, script, graph=one_node(), halt_after_pass=True)

    assert states(status) == {"us1": NodeState.PASSED}
    assert len(script.escalation_requests) == 1
    assert status.nodes["us1"].attempt_note is None


async def test_a_pull_request_that_merged_during_the_wait_is_not_recovered_again(
    env: Any,
) -> None:
    """The wait can last hours, and somebody may merge the request by hand."""
    script = rejected_then_stopped(env, {2})
    script.script_landing("us1", checks_failed_snapshot())

    async with start_epic(env, script, graph=one_node()) as handle:
        # Long enough for the queue to be polled, and well short of the reset.
        await env.sleep(RESETS_IN / 2)
        await wait_for_status(
            handle,
            lambda status: "us1" in status.nodes
            and "next attempt starts" in (status.nodes["us1"].attempt_note or ""),
            what="the wait",
        )
        # The world repeats a rejection until the next offer. A merge outranks it.
        script._rejections.clear()
        script.script_landing("us1", merged_snapshot())
        await env.sleep(RESETS_IN)
        status = await handle.result()

    assert states(status) == {"us1": NodeState.MERGED}
    assert set(script.launched_at) == {1, 2}


@pytest.mark.parametrize("in_recovery", [False, True], ids=["ladder", "recovery"])
@pytest.mark.parametrize("waits", [True, False], ids=["waited", "recorded-before-the-wait"])
async def test_both_kinds_of_history_replay(
    env: Any, monkeypatch: pytest.MonkeyPatch, waits: bool, in_recovery: bool
) -> None:
    real_patched = workflow_module.workflow.patched
    if not waits:
        monkeypatch.setattr(
            workflow_module.workflow, "patched",
            lambda name: name != workflow_module.USAGE_WINDOW_WAIT_PATCH and real_patched(name),
        )
    if in_recovery:
        script = rejected_then_stopped(env, STOPPED_IN_RECOVERY, press="RETRY")
    else:
        script = LimitedWorld({"us1": [failing(1), passing()]}, env=env, stopped={1})
    async with start_epic(
        env, script, graph=one_node(), halt_after_pass=not in_recovery
    ) as handle:
        await handle.result()
        history = await handle.fetch_history()
    # A recovery is verified too: once for the landing, and once for the attempt
    # that ends the cycle. Without the wait that is the first one stopped.
    assert len(script.gate_requests) == (2 if in_recovery or not waits else 1)
    assert len(script.escalation_requests) == (1 if in_recovery and waits else 0)

    monkeypatch.setattr(workflow_module.workflow, "patched", real_patched)
    await Replayer(
        workflows=[workflow_module.EpicWorkflow],
        workflow_runner=UnsandboxedWorkflowRunner(),
    ).replay_workflow(history)


def test_a_reset_time_without_a_zone_is_read_as_utc() -> None:
    now = datetime(2026, 12, 24, 8, 0, tzinfo=timezone.utc)
    assert workflow_module._antigravity_limit_wait_s("2026-12-24T10:00:00", now) == 7200


# --- the bound, on the ladder alone -------------------------------------------


def _stop(attempt: int, persona: str = "implementer") -> AttemptRecord:
    return AttemptRecord(
        attempt=attempt, persona=persona, verdict=OverallVerdict.FAIL,
        uncharged_reason=UNCHARGED_USAGE_WINDOW,
    )


def _fail(attempt: int, **fields: Any) -> AttemptRecord:
    return AttemptRecord(
        attempt=attempt, persona="implementer", verdict=OverallVerdict.FAIL, **fields
    )


def test_a_grant_buys_one_more_attempt_past_the_bound() -> None:
    config = VerificationConfig()
    history = [_stop(n) for n in range(1, MAX_USAGE_WINDOW_STOPS + 1)]

    assert next_action(history[:-1], config) == NextAction.RETRY
    assert next_action(history, config) == NextAction.ESCALATE
    assert exhausted_bound(history, config).value == MAX_USAGE_WINDOW_STOPS
    assert grant_produces_work(history, config)
    assert next_action(history, config, escalations=["RETRY"]) == NextAction.RETRY


def test_other_uncharged_endings_do_not_hide_a_run_and_a_real_attempt_ends_it() -> None:
    config = VerificationConfig()
    mixed = []
    for n in range(MAX_USAGE_WINDOW_STOPS):
        mixed += [_stop(2 * n + 1), _fail(2 * n + 2, pre_agent=True)]
    assert next_action(mixed, config) == NextAction.ESCALATE

    broken = [_stop(1), _stop(2), _fail(3), _stop(4), _stop(5)]
    assert next_action(broken, config) == NextAction.RETRY
