"""An outage of the judge holds a story wherever the judge was asked (D-138).

315 held a story whose judge could not score it, on the retry ladder only. In a
landing's recovery the same outage was a failure of the story: the one automatic
recovery cycle was gone, and the page that followed offered no `RETRY` and ended
the node when nobody answered. A branch an operator handed back was killed with
no page at all.

Held here: both wait on the hold the ladder uses. A re-score lands the same work
under the cycle already begun, an ending answer ends the landing with no second
page, a pause keeps the work for the resume, and a pull request that merges
meanwhile ends the hold, whether or not a page reached anybody. A judge that does
score decides as it always did.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import Any

import pytest
from temporalio import activity
from temporalio.exceptions import ApplicationError
from temporalio.worker import Replayer, UnsandboxedWorkflowRunner

from factory.activities.usage_activities import TeardownInput
from factory.activities.verify_activities import (
    RecordExternalCompletionInput, RecordVerificationInput, RunGatesInput, RunJudgeInput,
)
from factory.cli.nouns.build import hand_back_refusal
from factory.mergequeue.models import LandingConfig, LandingState, PrSnapshot
from factory.notify.service import EXTERNAL_COMPLETION_SIGNAL
from factory.verify.models import (
    EscalationChoice, JudgeOutcome, OverallVerdict, VerificationConfig,
)
from factory.workgraph import workflow as wm
from factory.workgraph.models import EpicState, NodeState
from tests.test_315_us2_an_unjudged_story_is_held import (
    CONFIG, REASON, RecoveringWorld, finish_with_finite_time, isolated_state,  # noqa: F401
    paused_status,
)
from tests.test_interpreter import (
    EPIC_ID, KILL_SIGNAL, RESUME_SIGNAL, checks_failed_snapshot, env, gate_fail,  # noqa: F401
    judge_keys, judge_pass, judge_retry, make_graph, make_node, merged_snapshot, one_node,
    run_epic, scored, signal_parked, start_epic, wait_for_status,
)
from tests.test_landing_poller_failure_is_visible import _activity_name, bounded

PATCH = "judge-outage-holds-outside-the-ladder-v1"
#: One automatic cycle, the default, so a cycle lost to an outage is the last one.
ONE_CYCLE = LandingConfig(poll_interval_s=1, max_recovery_cycles=1, max_free_rebases=0)
#: Longer than the beat an open landing page reads its pull request on.
AN_HOUR = VerificationConfig(max_attempts=1, debugger_cycles=0, escalation_timeout_s=3600)
WITH_RETRY = ["RETRY", "KILL", "PAUSE_EPIC", "KILL_EPIC"]
HANDED_BACK = "operator/us1"


class DownInRecovery(RecoveringWorld):
    """The queue rejects attempt 1, and the judge is down when attempt 2 recovers it.

    `merges_under_page` is how many pages have gone out when the pull request merges
    after all, 0 being while the recovery's builder runs. `fails_after_merge` names an
    activity whose next write is refused for good.
    """

    def __init__(self, env: Any, *, rescored: Any = None, merges_under_page: int | None = None,
                 fails_after_merge: str | None = None, **kwargs: Any) -> None:
        super().__init__({"us1": [scored(judge_pass()), scored(rescored or judge_pass())],
                          "us2": [scored(judge_pass(story_key="US2"))]},
                         client=env.client, scenarios=True, **kwargs)
        self.merges_under_page = merges_under_page
        self.fails_after_merge = fails_after_merge
        self.script_landing("us1", checks_failed_snapshot(), merged_snapshot())
        self.script_sync("us1", clean=True, base_ref="c0ffee")

    def _snapshot_for(self, pr_number: int) -> PrSnapshot:
        if (self.merges_under_page is not None and len(self.attempts) >= 2
                and len(self.escalation_requests) >= self.merges_under_page):
            return merged_snapshot()
        return super()._snapshot_for(pr_number)

    def _refuse_after_merge(self, name: str, node_id: str) -> None:
        if (name == self.fails_after_merge and node_id == "us1"
                and ("us1", "remove_worktree") in self.node_calls):
            raise ApplicationError("database is locked (scripted)", non_retryable=True)

    def activities(self) -> list[Any]:
        found = {_activity_name(fn): fn for fn in super().activities()}

        @activity.defn(name="teardown_attempt")
        async def teardown(request: TeardownInput) -> Any:
            self._refuse_after_merge("teardown_attempt", request.lease.node_id)
            return await found["teardown_attempt"](request)

        @activity.defn(name="record_verification")
        async def row(request: RecordVerificationInput) -> Any:
            self._refuse_after_merge("record_verification", request.result.node_id)
            return await found["record_verification"](request)

        @activity.defn(name="run_judge")
        async def score(request: RunJudgeInput) -> Any:
            if ":score:1" in request.invocation_id:
                self.judge_requests.append(request)
                return replace(judge_pass(), model_alias=request.model_alias)
            return await found["run_judge"](request)

        return list(dict(found, run_judge=score, teardown_attempt=teardown,
                         record_verification=row).values())


class DownForAHandBack(RecoveringWorld):
    """The ladder is spent, an operator handed a branch back, and the judge is down."""

    def __init__(self, env: Any, **kwargs: Any) -> None:
        super().__init__({"us1": [scored(judge_pass(), gates=[gate_fail(1)]),
                                  scored(judge_pass())]},
                         client=env.client, scenarios=True, **kwargs)
        self.accepted: list[bool] = []

    def activities(self) -> list[Any]:
        found = {_activity_name(fn): fn for fn in super().activities()}

        @activity.defn(name="run_gates")
        async def gates(request: RunGatesInput) -> Any:
            self._attempt = request.attempt  # No builder runs for a hand-back.
            if request.attempt == 1:
                await self.handle.signal(
                    EXTERNAL_COMPLETION_SIGNAL, args=["us1", HANDED_BACK, "by hand (scripted)"])
            return await found["run_gates"](request)

        @activity.defn(name="record_external_completion")
        async def record(request: RecordExternalCompletionInput) -> int:
            self.accepted.append(request.accepted)
            return len(self.accepted)

        return list(dict(found, run_gates=gates, record_external_completion=record).values())


async def end(env: Any, script: RecoveringWorld, config: VerificationConfig = CONFIG) -> Any:
    return await bounded(run_epic(
        env, script, graph=one_node(), config=config, landing_config=ONE_CYCLE))


def pair() -> Any:
    """us2 waits for us1's merge, so it shows what a settled merge lets go."""
    return make_graph([
        make_node("us1", "US1"), make_node("us2", "US2", depends_on_merged=["us1"])])


async def page_open(env: Any, handle: Any, script: RecoveringWorld) -> None:
    while not (script.escalation_requests and (
            await handle.query("epic_status"))["nodes"]["us1"]["awaiting_operator"]):
        await env.sleep(1)


async def replays(script: RecoveringWorld) -> None:
    history = await script.handle.fetch_history()
    await Replayer(workflows=[wm.EpicWorkflow],
                   workflow_runner=UnsandboxedWorkflowRunner()).replay_workflow(history)


def assert_held(page: Any, *, default: str = "RETRY") -> None:
    """The judge's page, and not the one a failed recovery raises."""
    assert [str(choice) for choice in page.choices] == WITH_RETRY
    assert page.default_choice == default
    assert "attempt 2 is held" in page.history_summary and REASON in page.history_summary


# --- a landing's recovery -------------------------------------------------------


async def test_a_retry_rescores_the_recovery_and_lands_it_under_the_same_cycle(env):
    script = DownInRecovery(env, press="RETRY")
    status = await end(env, script)
    node = status.nodes["us1"]

    [page] = script.escalation_requests
    assert_held(page)
    assert node.state == NodeState.MERGED and node.recovery_cycles == 1
    # One build and one recovery: the outage bought neither a builder nor a gate run.
    assert [context.attempt for context in script.attempts] == [1, 2]
    assert len(script.gate_requests) == 2
    assert judge_keys(script)[-1].invocation_id.endswith(":score:2:rescore1")
    assert len({request.pr_number for request in script.enqueue_requests}) == 1
    assert len(script.enqueue_requests) == 2
    # The row said FAIL before anybody was asked, and says PASS now that one scored.
    recovery = [row for row in script.records if row.attempt == 2]
    assert [(row.verdict, row.judge_unavailable) for row in recovery] == [
        (OverallVerdict.FAIL, True), (OverallVerdict.PASS, False)]
    assert script.calls.index("send_escalation") > script.calls.index("record_verification")


async def test_silence_goes_on_rescoring_and_ends_nothing(env):
    script = DownInRecovery(env, recovers_at=2)
    status = await end(env, script)
    assert len(script.escalation_requests) == 2
    for page in script.escalation_requests:
        assert_held(page)
    assert status.nodes["us1"].state == NodeState.MERGED
    assert status.nodes["us1"].recovery_cycles == 1


@pytest.mark.parametrize("press", ["KILL", "KILL_EPIC"])
async def test_an_ending_answer_ends_the_landing_with_one_page(env, press):
    script = DownInRecovery(env, press=press)
    status = await end(env, script)
    node = status.nodes["us1"]
    [page] = script.escalation_requests
    assert_held(page)
    assert node.state == NodeState.KILLED and node.landing_state == LandingState.KILLED
    assert status.epic_state == (
        EpicState.KILLED if press == "KILL_EPIC" else EpicState.COMPLETED)
    # The pull request is still open on the forge, so the ending has to take it out.
    assert len(script.disable_requests) == 1 and len(script.enqueue_requests) == 1
    assert len(judge_keys(script)) == 2, "nothing is scored again after an ending answer"
    assert "re-scores" not in node.attempt_note
    assert len([t for t in script.teardowns if t.lease.persona == "implementer"]) == 2


async def test_an_answer_no_page_offered_is_refused_and_asked_about_again(env):
    """A landing's rule (079-US1), not the ladder's: refused by name, then bounded."""
    script = DownInRecovery(env, expiry_state="STALE_ANSWER")
    node = (await end(env, script)).nodes["us1"]
    assert_held(script.escalation_requests[0])
    assert len(script.escalation_requests) == 3
    assert node.state == NodeState.KILLED
    assert node.terminal_reason.count("STALE_ANSWER") == 3 and "never offered" in node.terminal_reason


async def test_a_pause_keeps_the_recovery_for_the_resume(env):
    script = DownInRecovery(env, presses=["PAUSE_EPIC"])
    with env.auto_time_skipping_disabled():
        async with start_epic(env, script, graph=one_node(), config=CONFIG,
                              landing_config=ONE_CYCLE) as handle:
            result = asyncio.create_task(handle.result())
            try:
                status = await paused_status(env, handle)
                node = status.nodes["us1"]
                assert node.landing_state == LandingState.REJECTED
                assert node.state == NodeState.VERIFYING, "its builder has exited"
                assert "epic is paused" in node.attempt_note
                assert "remove_worktree" not in script.calls
                await handle.signal(RESUME_SIGNAL)
                status = await finish_with_finite_time(env, result)
            finally:
                result.cancel()
    assert status.nodes["us1"].state == NodeState.MERGED
    assert status.nodes["us1"].recovery_cycles == 1
    assert len(script.escalation_requests) == 1 and len(script.attempts) == 2


@pytest.mark.parametrize("paused", [False, True])
async def test_a_stopped_epic_closes_a_held_recovery(env, paused):
    script = DownInRecovery(env, recovers_at=99, presses=["PAUSE_EPIC"] if paused else [])
    with env.auto_time_skipping_disabled():
        async with start_epic(env, script, graph=one_node(), config=AN_HOUR,
                              landing_config=ONE_CYCLE) as handle:
            result = asyncio.create_task(handle.result())
            try:
                await (paused_status(env, handle) if paused
                       else bounded(page_open(env, handle, script)))
                await handle.signal(KILL_SIGNAL)
                status = await finish_with_finite_time(env, result)
            finally:
                result.cancel()
    node = status.nodes["us1"]
    [page] = script.escalation_requests
    assert_held(page)
    assert status.epic_state == EpicState.KILLED
    assert node.state == NodeState.KILLED and node.landing_state == LandingState.KILLED
    assert len(script.disable_requests) == 1
    assert len([t for t in script.teardowns if t.lease.persona == "implementer"]) == 2


async def test_a_judge_that_scores_and_refuses_still_spends_the_cycle(env):
    """Only the outage is forgiven. The verdict behind it is the story's own."""
    refused = replace(judge_retry(), outcome=JudgeOutcome.FAIL)
    script = DownInRecovery(env, rescored=refused, presses=["RETRY", "KILL"])
    status = await end(env, script)
    held, spent = script.escalation_requests
    assert_held(held)
    assert [str(choice) for choice in spent.choices] == WITH_RETRY[1:]
    assert "max_recovery_cycles = 1" in spent.exhausted_bound
    assert status.nodes["us1"].state == NodeState.KILLED


def assert_merged(script: DownInRecovery, status: Any) -> None:
    node = status.nodes["us1"]
    assert node.state == NodeState.MERGED and node.landing_state == LandingState.MERGED
    assert "merged" in node.attempt_note
    assert not script.disable_requests and script.sequence("us1").count("remove_worktree") == 1


async def paused_behind_the_merge(handle: Any) -> Any:
    return await wait_for_status(
        handle, lambda s: "us1" in s.nodes and s.nodes["us1"].state == NodeState.MERGED
        and s.epic_state == EpicState.PAUSED, what="the epic to pause behind the merged node")


@pytest.mark.parametrize("answered", [None, "KILL_EPIC", "PAUSE_EPIC"])
async def test_a_merge_under_the_page_answers_it(env, answered):
    """The rejected pull request can still merge, and then there is nothing to score.
    A press that reached the row first still says what happens to the epic, and says it
    before the merge lets go of the story behind this one."""
    script = DownInRecovery(env, merges_under_page=1, recovers_at=99,
                            **({"expiry_state": answered} if answered else {}))
    async with start_epic(env, script, graph=pair(), config=AN_HOUR,
                          landing_config=ONE_CYCLE, max_concurrent_nodes=2) as handle:
        result = asyncio.create_task(handle.result())
        try:
            if answered == "PAUSE_EPIC":
                status = await paused_behind_the_merge(handle)
                assert status.nodes["us2"].state == NodeState.PENDING
                assert not script.sequence("us2")
                status = await signal_parked(handle, result, RESUME_SIGNAL)
            else:
                status = await bounded(result)
        finally:
            result.cancel()
    [page] = script.escalation_requests
    assert_held(page)
    assert_merged(script, status)
    assert len([key for key in judge_keys(script) if key.node_id == "us1"]) == 2
    if answered == "KILL_EPIC":
        assert status.epic_state == EpicState.KILLED and not script.sequence("us2")
    else:
        assert status.nodes["us2"].state == NodeState.MERGED


@pytest.mark.parametrize("merges_under_page,delivered", [(0, True), (1, False), (4, False), (4, True)])
async def test_a_merge_no_open_page_can_see_ends_the_hold(env, merges_under_page, delivered):
    """It merged before a page went out, under one nobody received, or too late for the
    page to read. Silence is what decides then, and it pauses nothing for a landed story."""
    script = DownInRecovery(env, merges_under_page=merges_under_page, recovers_at=99,
                            delivered=delivered)
    status = await bounded(run_epic(
        env, script, graph=pair(), config=CONFIG, landing_config=ONE_CYCLE))
    assert_merged(script, status)
    assert len(script.escalation_requests) == merges_under_page
    # The two attempts' own scores, one re-score behind each page but the last, and none
    # of work that has landed.
    assert len([key for key in judge_keys(script) if key.node_id == "us1"]) == (
        2 + max(0, merges_under_page - 1))
    assert status.epic_state == EpicState.COMPLETED
    assert status.nodes["us2"].state == NodeState.MERGED
    await replays(script)


async def test_a_pause_pressed_after_the_merge_pauses_the_epic_and_not_the_story(env):
    script = DownInRecovery(env, merges_under_page=1, recovers_at=99, press="PAUSE_EPIC")
    async with start_epic(env, script, graph=pair(), config=AN_HOUR,
                          landing_config=ONE_CYCLE, max_concurrent_nodes=2) as handle:
        result = asyncio.create_task(handle.result())
        try:
            status = await paused_behind_the_merge(handle)
            assert not script.sequence("us2")
            status = await signal_parked(handle, result, RESUME_SIGNAL)
        finally:
            result.cancel()
    assert_merged(script, status)
    assert "had already merged when PAUSE_EPIC was applied" in status.nodes["us1"].housekeeping_report
    assert len(script.escalation_requests) == 1 and status.nodes["us2"].state == NodeState.MERGED


@pytest.mark.parametrize("fails", ["teardown_attempt", "record_verification"])
async def test_a_write_that_fails_after_the_merge_does_not_undo_it(env, fails):
    """The hold settles the merge with its attempt still to be closed. The story used to
    end KILLED above a landing that said MERGED, and took the one behind it along."""
    script = DownInRecovery(env, merges_under_page=1, recovers_at=99, fails_after_merge=fails)
    status = await bounded(run_epic(
        env, script, graph=pair(), config=AN_HOUR, landing_config=ONE_CYCLE))
    assert_merged(script, status)
    assert "database is locked (scripted)" in status.nodes["us1"].housekeeping_report
    assert status.nodes["us2"].state == NodeState.MERGED


# --- a branch an operator handed back ---------------------------------------------


async def test_a_handed_back_branch_is_held_and_its_rescore_lands_it(env):
    script = DownForAHandBack(env, press="RETRY")
    status = await end(env, script)
    node = status.nodes["us1"]
    [page] = script.escalation_requests
    assert_held(page)
    assert node.state == NodeState.MERGED and node.branch == HANDED_BACK
    assert len(script.attempts) == 1 and script.accepted == [True]
    assert judge_keys(script)[-1].invocation_id.endswith(":score:2:rescore1")
    assert all(row.provenance for row in script.records if row.attempt == 2)


@pytest.mark.parametrize("press", ["KILL", "KILL_EPIC"])
async def test_an_ending_answer_ends_a_handed_back_branch_with_one_page(env, press):
    script = DownForAHandBack(env, press=press)
    status = await end(env, script)
    [page] = script.escalation_requests
    assert_held(page)
    assert status.nodes["us1"].state == NodeState.KILLED
    assert (status.epic_state == EpicState.KILLED) is (press == "KILL_EPIC")
    assert not script.landing_requests


@pytest.mark.parametrize("paused", [False, True])
async def test_a_second_hand_back_is_refused_while_the_first_is_held(env, paused):
    """Nothing reads another one: the answer to the hold decides the branch it is about."""
    script = DownForAHandBack(env, recovers_at=99, presses=["PAUSE_EPIC"] if paused else [])
    with env.auto_time_skipping_disabled():
        async with start_epic(env, script, graph=one_node(), config=AN_HOUR,
                              landing_config=ONE_CYCLE) as handle:
            result = asyncio.create_task(handle.result())
            try:
                await (paused_status(env, handle) if paused
                       else bounded(page_open(env, handle, script)))
                document = await handle.query("epic_status")
                await handle.signal(
                    EXTERNAL_COMPLETION_SIGNAL, args=["us1", "operator/second", "again"])
                await handle.signal(KILL_SIGNAL)
                status = await finish_with_finite_time(env, result)
            finally:
                result.cancel()
    refusal = hand_back_refusal(EPIC_ID, "us1", document)
    assert refusal is not None and "already handed back" in refusal
    # The factory may still land the first branch, so no recipe for landing by hand.
    assert "nothing was sent" in refusal and "Rescue:" not in refusal
    # The premise: the epic dropped the second one.
    assert script.accepted == [True, False] and status.nodes["us1"].branch == HANDED_BACK
    # A later ladder of the same node keeps the provenance and does read a hand-back.
    rebuilt = dict(document["nodes"]["us1"], model_alias="routed", attempt=3)
    assert hand_back_refusal(EPIC_ID, "us1", dict(document, nodes={"us1": rebuilt})) is None


# --- replay -------------------------------------------------------------------------


async def test_a_recovery_whose_judge_answered_never_reads_the_marker(env, monkeypatch):
    """A run already in flight gains the hold if its first outage comes later."""
    asked: set[str] = set()
    original = wm.workflow.patched
    monkeypatch.setattr(wm.workflow, "patched",
                        lambda name: (asked.add(name), original(name))[1])
    script = DownInRecovery(env, recovers_at=0)
    status = await end(env, script)
    assert status.nodes["us1"].state == NodeState.MERGED and not script.escalation_requests
    assert "judge-outage-holds-the-attempt" in asked and PATCH not in asked


@pytest.mark.parametrize("patched", [True, False])
@pytest.mark.parametrize("world", [DownInRecovery, DownForAHandBack])
async def test_histories_replay_on_both_sides_of_the_marker(env, monkeypatch, patched, world):
    original = wm.workflow.patched
    if not patched:
        monkeypatch.setattr(wm.workflow, "patched",
                            lambda name: False if name == PATCH else original(name))
    script = world(env, recovers_at=99, press="KILL")
    status = await end(env, script)
    assert status.nodes["us1"].state == NodeState.KILLED
    offers = [[str(choice) for choice in page.choices] for page in script.escalation_requests]
    if patched:
        assert offers == [WITH_RETRY]
    else:
        # What the finding reported: a spent cycle's page, and no page at all.
        assert offers == ([WITH_RETRY[1:]] if world is DownInRecovery else [])
    monkeypatch.setattr(wm.workflow, "patched", original)
    await replays(script)
