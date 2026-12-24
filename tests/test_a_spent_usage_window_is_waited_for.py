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
from factory.workgraph.models import AdapterResult, AttemptContext, NodeState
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


@pytest.mark.parametrize("waits", [True, False], ids=["waited", "recorded-before-the-wait"])
async def test_both_kinds_of_history_replay(
    env: Any, monkeypatch: pytest.MonkeyPatch, waits: bool
) -> None:
    real_patched = workflow_module.workflow.patched
    if not waits:
        monkeypatch.setattr(
            workflow_module.workflow, "patched",
            lambda name: name != workflow_module.USAGE_WINDOW_WAIT_PATCH and real_patched(name),
        )
    script = LimitedWorld({"us1": [failing(1), passing()]}, env=env, stopped={1})
    async with start_epic(env, script, graph=one_node(), halt_after_pass=True) as handle:
        await handle.result()
        history = await handle.fetch_history()
    assert len(script.gate_requests) == (1 if waits else 2)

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
