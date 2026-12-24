"""A landing recovery that never ran spends nothing, and somebody is asked.

075/us1's one recovery was over a second after it began: the agent process
exited before its first token, the gates failed on a tree nobody had touched,
and the node's only recovery cycle was gone. The page that followed offered no
`RETRY`, so a verified story could only be ended, for a dead login. A builder
refused at readiness was worse: the node was killed with no page at all. A
recovery can also stop before its agent, when the target cannot be fetched.

The ladder already keeps such an attempt off its count (095-US2, 142-US2). Held
here for a landing's recovery: the cycle comes back, the page says what stopped
the recovery and offers `RETRY`, and silence pauses the epic. A recovery that
ran and failed is still charged.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import Any

import pytest
from temporalio import activity
from temporalio.exceptions import ApplicationError
from temporalio.worker import Replayer, UnsandboxedWorkflowRunner

from factory.activities.agent_activities import AGENT_LAUNCH_FAILED, BUILDER_READINESS_REFUSAL
from factory.activities.merge_activities import SyncLandingBranchResult
from factory.mergequeue.models import LandingConfig, LandingState
from factory.usage.models import Termination
from factory.verify.models import EscalationChoice
from factory.workgraph import workflow as wm
from factory.workgraph.models import AdapterResult, AttemptContext, EpicState, NodeState
from tests.test_142_us2_append_sites import _never_started
from tests.test_interpreter import (
    KILL_SIGNAL, Attempt, ScriptedWorld, checks_failed_snapshot, conflict_snapshot, env,  # noqa: F401
    failing, gate_fail, merged_snapshot, one_node, passing, run_epic, signal_parked, start_epic,
    wait_for_status,
)
from tests.test_landing_poller_failure_is_visible import _activity_name, bounded

PATCH = "recovery-refunds-an-attempt-that-never-ran-v1"
CONFIG = LandingConfig(poll_interval_s=1, max_recovery_cycles=1, max_free_rebases=0)
WITH_RETRY = ["RETRY", "KILL", "PAUSE_EPIC", "KILL_EPIC"]
ENDINGS = WITH_RETRY[1:]

DEAD_LOGIN = "dead login"
NO_LAUNCH = "no launch"
NOT_READY = "not ready"
NO_GATES = "no gates"
#: How a recovery fails to run, and words the page must carry for each.
FAULTS = {
    DEAD_LOGIN: "OAuth session expired (scripted)",
    NO_LAUNCH: "no agent binary (scripted)",
    NOT_READY: "builder readiness refused: identity changed (scripted)",
    NO_GATES: "sandbox backend 'bwrap' not available on this host",
}


class NeverRan(ScriptedWorld):
    """The first recovery (attempt 2) does not run, for the reason in `fault`."""

    def __init__(self, env: Any, fault: str, *, press: str | None, delivered: bool = True) -> None:
        second = Attempt(gates=[_never_started() if fault == NO_GATES else gate_fail(2)])
        if fault == DEAD_LOGIN:
            second = replace(second, termination=Termination.PRE_AGENT_FAILURE)
        self.fault = fault
        super().__init__({"us1": [passing(), second, passing()]}, client=env.client,
                         press=press, delivered=delivered)

    def activities(self) -> list[Any]:
        inherited = {_activity_name(fn): fn for fn in super().activities()}
        world = self

        @activity.defn(name="run_agent_attempt")
        async def run_agent_attempt(context: AttemptContext) -> AdapterResult:
            if context.attempt == 2 and world.fault in (NO_LAUNCH, NOT_READY):
                world._log("run_agent_attempt", context.node_id)
                kind, words = {
                    NO_LAUNCH: (AGENT_LAUNCH_FAILED, "no agent binary (scripted)"),
                    NOT_READY: (BUILDER_READINESS_REFUSAL, "identity changed (scripted)"),
                }[world.fault]
                raise ApplicationError(words, type=kind, non_retryable=True)
            result = await inherited["run_agent_attempt"](context)
            if context.attempt == 2 and world.fault == DEAD_LOGIN:
                return replace(result, detail=FAULTS[DEAD_LOGIN])
            return result

        return [fn for name, fn in inherited.items() if name != "run_agent_attempt"] + [
            run_agent_attempt]


def conflicted(script: ScriptedWorld, *after: Any) -> ScriptedWorld:
    script.script_landing("us1", conflict_snapshot(), *after)
    script.script_sync("us1", clean=False, base_ref="c0ffee", conflicted_files=("src/calc.py",))
    return script


def offer(script: ScriptedWorld) -> list[str]:
    [page] = script.escalation_requests
    return [str(choice) for choice in page.choices]


async def end(env: Any, script: ScriptedWorld) -> Any:
    status = await bounded(run_epic(env, script, graph=one_node(), landing_config=CONFIG))
    return status.nodes["us1"]


async def parked(env: Any, script: ScriptedWorld) -> Any:
    """The epic as it stands once it pauses; then stopped, so the test can end."""
    async with start_epic(env, script, graph=one_node(), landing_config=CONFIG) as handle:
        result = asyncio.create_task(handle.result())
        try:
            status = await wait_for_status(
                handle, lambda s: s.epic_state == EpicState.PAUSED
                and s.nodes["us1"].state == NodeState.WAITING_OPERATOR,
                what="the unanswered page to pause the epic")
            await signal_parked(handle, result, KILL_SIGNAL)
            return status.nodes["us1"]
        finally:
            result.cancel()


@pytest.mark.parametrize("fault", FAULTS)
async def test_the_cycle_comes_back_and_a_retry_runs_the_recovery(env, fault):
    script = conflicted(NeverRan(env, fault, press="RETRY"), merged_snapshot())
    node = await end(env, script)

    [page] = script.escalation_requests
    assert offer(script) == WITH_RETRY
    assert "Recovery cycles" not in page.history_summary, "none has been spent"
    assert FAULTS[fault] in page.history_summary
    assert "did not run" in page.history_summary
    assert page.exhausted_bound is None
    assert page.default_choice == EscalationChoice.PAUSE_EPIC

    # The press bought a recovery, and that one was charged.
    assert node.state == NodeState.MERGED and node.recovery_cycles == 1
    assert [key.persona for key in script.key_requests] == ["implementer", "debugger", "debugger"]


@pytest.mark.parametrize("fault", FAULTS)
async def test_silence_pauses_the_epic_and_kills_nothing(env, fault):
    script = conflicted(NeverRan(env, fault, press=None))
    node = await parked(env, script)
    assert offer(script) == WITH_RETRY
    assert node.recovery_cycles == 0
    assert node.landing_state == LandingState.KILLED
    assert FAULTS[fault] in node.terminal_reason


UNREACHABLE = "could not resolve host (scripted)"


def unfetched(env: Any, *polls: Any, press: str | None, times: int = 1) -> ScriptedWorld:
    """A landing whose recovery cannot fetch the target's head the first `times`."""
    class Unfetched(ScriptedWorld):
        def _log(self, name: str, node_id: str | None = None) -> None:
            super()._log(name, node_id)
            if name == "sync_landing_branch":
                refused = len(self.sync_requests) < times
                self.landing_syncs["us1"] = SyncLandingBranchResult(
                    clean=not refused, base_ref=None if refused else "c0ffee",
                    conflicted_files=(), refused=refused,
                    reason=UNREACHABLE if refused else "", tree_untouched=refused)

    script = Unfetched({"us1": [passing(), passing()]}, client=env.client, press=press)
    script.script_landing("us1", *polls)
    return script


async def test_a_recovery_that_could_not_fetch_the_target_never_began(env):
    script = unfetched(env, checks_failed_snapshot(), merged_snapshot(), press="RETRY")
    node = await end(env, script)
    [page] = script.escalation_requests
    assert offer(script) == WITH_RETRY and page.default_choice == EscalationChoice.PAUSE_EPIC
    assert UNREACHABLE in page.history_summary and "Recovery cycles" not in page.history_summary
    assert node.state == NodeState.MERGED and node.recovery_cycles == 1 and node.attempt == 2


async def test_silence_after_a_failed_fetch_pauses_the_epic(env):
    script = unfetched(env, checks_failed_snapshot(), press=None)
    node = await parked(env, script)
    assert node.recovery_cycles == 0 and UNREACHABLE in node.terminal_reason


async def test_a_free_rebase_that_could_not_fetch_stays_free(env):
    """`RETRY` starts what the landing was entitled to, not a charged attempt."""
    moved = replace(checks_failed_snapshot(), base_sha="5" * 40)
    script = unfetched(env, moved, merged_snapshot(), press="RETRY", times=2)
    status = await bounded(run_epic(
        env, script, graph=one_node(), landing_config=replace(CONFIG, max_free_rebases=1)))
    node = status.nodes["us1"]
    assert len(script.escalation_requests) == 2 and len(script.sync_requests) == 3
    assert node.state == NodeState.MERGED and node.recovery_cycles == 0 and node.attempt == 1


async def test_a_page_nobody_received_pauses_too(env):
    script = conflicted(NeverRan(env, DEAD_LOGIN, press=None, delivered=False))
    node = await parked(env, script)
    assert node.state == NodeState.WAITING_OPERATOR


async def test_a_clean_resync_whose_agent_never_started_is_not_charged_either(env):
    script = NeverRan(env, DEAD_LOGIN, press="KILL")
    script.script_landing("us1", checks_failed_snapshot())
    script.script_sync("us1", clean=True, base_ref="c0ffee")
    node = await end(env, script)
    assert offer(script) == WITH_RETRY and node.recovery_cycles == 0
    assert node.state == NodeState.KILLED


async def test_the_record_says_the_agent_never_started(env):
    script = conflicted(NeverRan(env, DEAD_LOGIN, press="KILL"))
    node = await end(env, script)
    assert [(r.attempt, r.pre_agent) for r in node.history] == [(1, False), (2, True)]


async def test_a_tree_that_passes_with_no_agent_still_passed(env):
    """The merged-in head can be all the recovery needed."""
    script = NeverRan(env, DEAD_LOGIN, press=None)
    script._script["us1"][1] = Attempt(termination=Termination.PRE_AGENT_FAILURE)
    script.script_landing("us1", checks_failed_snapshot(), merged_snapshot())
    script.script_sync("us1", clean=True, base_ref="c0ffee")
    node = await end(env, script)
    assert node.state == NodeState.MERGED and node.recovery_cycles == 1
    assert not script.escalation_requests


async def test_a_recovery_that_ran_and_failed_is_still_charged(env):
    script = conflicted(ScriptedWorld({"us1": [passing(), failing(2)]},
                                      client=env.client, press="KILL"))
    node = await end(env, script)
    [page] = script.escalation_requests
    assert offer(script) == ENDINGS and node.recovery_cycles == 1
    assert "max_recovery_cycles = 1" in page.exhausted_bound
    assert page.default_choice is None


@pytest.mark.parametrize("patched", [True, False])
@pytest.mark.parametrize("fault", FAULTS)
async def test_never_ran_histories_replay_on_both_sides_of_the_patch(
    env, monkeypatch, patched, fault,
):
    original = wm.workflow.patched
    if not patched:
        monkeypatch.setattr(wm.workflow, "patched",
                            lambda name: False if name == PATCH else original(name))
    script = conflicted(NeverRan(env, fault, press="KILL"))
    node = await end(env, script)
    assert node.state == NodeState.KILLED
    assert node.recovery_cycles == (0 if patched else 1)
    history = await script.handle.fetch_history()
    monkeypatch.setattr(wm.workflow, "patched", original)
    await Replayer(workflows=[wm.EpicWorkflow],
                   workflow_runner=UnsandboxedWorkflowRunner()).replay_workflow(history)


@pytest.mark.parametrize("patched", [True, False])
async def test_failed_fetch_histories_replay_on_both_sides_of_the_patch(env, monkeypatch, patched):
    original = wm.workflow.patched
    if not patched:
        monkeypatch.setattr(wm.workflow, "patched",
                            lambda name: False if name == PATCH else original(name))
    script = unfetched(env, checks_failed_snapshot(), press="KILL")
    node = await end(env, script)
    assert node.state == NodeState.KILLED
    assert offer(script) == (WITH_RETRY if patched else ENDINGS)
    history = await script.handle.fetch_history()
    monkeypatch.setattr(wm.workflow, "patched", original)
    await Replayer(workflows=[wm.EpicWorkflow],
                   workflow_runner=UnsandboxedWorkflowRunner()).replay_workflow(history)
