"""A node whose landing ends takes its pull request back from the forge first.

The factory requests a merge once, when a landing opens, and GitHub then holds
that request on its own. A node that ended on a landing page used to leave it
there: `PAUSE_EPIC` marked the landing KILLED without asking GitHub anything,
and the salvage in the same close-out pushed the node's branch, which is the
pull request's head. GitHub could then merge a tree the factory had refused.

Two things are asserted here. Every ending that tears a landing down withdraws
its pull request *before* anything pushes to or removes the branch, and a
withdrawal that did not work is said in the node's record, because the pull
request may still merge. What "withdraw" issues to `gh` is held separately, at
the foot of the file.

An epic kill has its own way to lose one. It stops every ride and then withdraws
the landings one at a time, so a ride that ended itself in between was passed
over with its pull request still armed.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta
from functools import partial
from typing import Any

import pytest
from temporalio import activity
from temporalio.exceptions import ApplicationError
from temporalio.worker import Replayer, UnsandboxedWorkflowRunner

from factory.activities.agent_activities import RemoveWorktreeInput
from factory.activities.attestation_activities import (
    CollectPacketEvidenceInput, FinalizeAttemptPacketInput,
)
from factory.activities.merge_activities import (
    LANDING_REF_CONFLICT, DisableAutoMergeInput, DisableResult, EnqueueLandingInput,
    FetchCheckFailureInput, OpenLandingPrInput, PollLandingInput,
)
from factory.activities.notify_activities import ExpireEscalationInput
from factory.mergequeue.gh import GH_REFUSED, GhClient, GhError
from factory.mergequeue.models import LandingConfig, LandingState, PrSnapshot
from factory.verify.models import PacketPolicy
from factory.workgraph import workflow as wm
from factory.workgraph.models import EpicState, NodeState
from tests.fake_gh import FakeGhResult
from tests.test_interpreter import (
    KILL_SIGNAL, WAIT_TIMEOUT_S, OpenLandingPr, env, make_graph, make_node,  # noqa: F401
    _node_of_pr, calls_settled, checks_failed_snapshot, merged_snapshot, one_node, passing,
    pending_snapshot, signal_parked, start_epic, wait_for_status,
)
from tests.test_landing_poller_failure_is_visible import (
    PollingWorld, _activity_name, bounded,
)

PATCH = "ended-landing-is-withdrawn-v1"
RIDE_PATCH = "a-cancelled-ride-is-not-a-stopped-one-v1"
MERGE_PATCH = "a-merge-outlives-an-epic-kill-v1"
#: No automatic cycle, so the first rejection pages the operator at once.
PAGED = LandingConfig(poll_interval_s=1, max_recovery_cycles=0)
ONE_CYCLE = LandingConfig(poll_interval_s=1, max_recovery_cycles=1)
#: Polls far enough apart that a kill sent between two of them meets neither.
MINUTES = LandingConfig(poll_interval_s=60, stall_after_s=300)
REFUSED = "the forge refused to withdraw it (scripted)"


class WithdrawingWorld(PollingWorld):
    """The scripted world with a withdrawal that can fail and packets it logs."""

    def __init__(self, *args: Any, withdraw_fails: str = "", push_conflicts: bool = False,
                 **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.withdraw_fails = withdraw_fails
        self.push_conflicts = push_conflicts
        self.packets: list[tuple[str, str]] = []

    def activities(self) -> list[Any]:
        inherited = {_activity_name(fn): fn for fn in super().activities()}
        world = self

        @activity.defn(name="disable_auto_merge")
        async def disable_auto_merge(request: DisableAutoMergeInput) -> DisableResult:
            await inherited["disable_auto_merge"](request)
            return DisableResult(failed=bool(world.withdraw_fails), reason=world.withdraw_fails)

        @activity.defn(name="open_landing_pr")
        async def open_landing_pr(request: OpenLandingPrInput) -> OpenLandingPr:
            if world.push_conflicts and world.landing_requests:
                world._log("open_landing_pr", request.node_id)
                raise ApplicationError(
                    "stale ref on origin (scripted)", type=LANDING_REF_CONFLICT,
                    non_retryable=True,
                )
            return await inherited["open_landing_pr"](request)

        @activity.defn(name="collect_packet_evidence")
        async def collect(request: CollectPacketEvidenceInput) -> None:
            world.packets.append(("collect", request.node_id))

        @activity.defn(name="finalize_attempt_packet")
        async def finalize(request: FinalizeAttemptPacketInput) -> None:
            world.packets.append(("finalize", request.node_id))

        replaced = {"disable_auto_merge", "open_landing_pr"}
        return [fn for name, fn in inherited.items() if name not in replaced] + [
            disable_auto_merge, open_landing_pr, collect, finalize,
        ]


def after_the_page(world: PollingWorld, node: str = "us1") -> list[str]:
    """What acting on an answer did, past the read that found nothing had merged."""
    calls = world.sequence(node)
    assert calls[calls.index("send_escalation") + 1] == "poll_landing"
    return calls[calls.index("send_escalation") + 2:]


def withdrawn(world: PollingWorld) -> list[int]:
    return [request.pr_number for request in world.disable_requests]


async def end_it(env: Any, world: PollingWorld, *, parks: bool = False, **overrides: Any) -> Any:
    """Run one epic to its end; a parked one is read, then stopped."""
    async with start_epic(env, world, **overrides) as handle:
        result = asyncio.create_task(handle.result())
        try:
            if parks:
                status = await wait_for_status(
                    handle, lambda s: s.epic_state == EpicState.PAUSED
                    and s.nodes["us1"].state == NodeState.WAITING_OPERATOR,
                    what="the landing page to park the node",
                )
                await signal_parked(handle, result, KILL_SIGNAL)
                return status
            return await bounded(result)
        finally:
            result.cancel()


# --- the pages ---------------------------------------------------------------


async def test_a_pause_withdraws_the_pr_before_it_pushes_the_branch(env):
    world = WithdrawingWorld({"us1": [passing()]}, client=env.client, press="PAUSE_EPIC",
                             poll_answers={"us1": [checks_failed_snapshot()]})
    status = await end_it(env, world, parks=True, graph=one_node(), landing_config=PAGED)

    # Salvage pushes the node branch, which is the pull request's head.
    assert after_the_page(world)[:3] == [
        "disable_auto_merge", "salvage_worktree", "remove_worktree"]
    assert withdrawn(world) == [world._pr_number_for("us1")]
    assert status.nodes["us1"].landing_state == LandingState.KILLED
    assert status.nodes["us1"].housekeeping_report is None


async def test_a_kill_withdraws_the_pr_even_when_the_branch_is_kept(env):
    """Clearing the remote head closes the PR; a kept head would leave it armed."""
    world = WithdrawingWorld({"us1": [passing()]}, client=env.client, press="KILL",
                             poll_answers={"us1": [checks_failed_snapshot()]})
    world.script_archive_report("us1", "kept origin branch factory/demo/us1")
    status = await end_it(env, world, graph=one_node(), landing_config=PAGED)

    assert after_the_page(world) == [
        "disable_auto_merge", "remove_worktree", "archive_and_clear_remote_branch"]
    assert status.nodes["us1"].state == NodeState.KILLED
    assert status.nodes["us1"].housekeeping_report == "kept origin branch factory/demo/us1"


async def test_a_withdrawal_that_failed_is_said_beside_what_was_kept(env):
    world = WithdrawingWorld({"us1": [passing()]}, client=env.client, press="KILL",
                             withdraw_fails=REFUSED,
                             poll_answers={"us1": [checks_failed_snapshot()]})
    world.script_archive_report("us1", "kept origin branch factory/demo/us1")
    status = await end_it(env, world, graph=one_node(), landing_config=PAGED)

    number = world._pr_number_for("us1")
    assert status.nodes["us1"].housekeeping_report == (
        f"PR #{number} could not be withdrawn and may still merge: {REFUSED}; "
        "kept origin branch factory/demo/us1"
    )


@pytest.mark.parametrize("press", ["PAUSE_EPIC", "KILL"])
async def test_a_refused_repush_withdraws_the_pr_it_could_not_update(env, press):
    """The recovery's push was refused, so the PR still offers the older tree."""
    world = WithdrawingWorld({"us1": [passing(), passing()]}, client=env.client, press=press,
                             push_conflicts=True,
                             poll_answers={"us1": [checks_failed_snapshot()]})
    await end_it(env, world, parks=press == "PAUSE_EPIC", graph=one_node(),
                 landing_config=ONE_CYCLE)

    calls = after_the_page(world)
    assert calls[0] == "disable_auto_merge"
    assert calls[1] == ("salvage_worktree" if press == "PAUSE_EPIC" else "remove_worktree")


async def test_a_recovery_stopped_before_its_attempt_withdraws_before_it_salvages(env, monkeypatch):
    acquire = wm.EpicWorkflow._acquire_codex_owner

    async def stopped(self, request, graph, node_id, record, persona):
        if record.landing is None:
            return await acquire(self, request, graph, node_id, record, persona)
        self._kill_requested = True
        return wm._OwnerAdmission(killed_before_attempt=True)

    monkeypatch.setattr(wm.EpicWorkflow, "_acquire_codex_owner", stopped)
    world = WithdrawingWorld({"us1": [passing()]}, client=env.client,
                             poll_answers={"us1": [checks_failed_snapshot()]})
    await end_it(env, world, graph=one_node(), landing_config=ONE_CYCLE)

    calls = world.sequence("us1")
    recovery = calls[calls.index("sync_landing_branch") + 1:]
    assert recovery[recovery.index("salvage_worktree") - 1] == "disable_auto_merge"


# --- the epic kill -----------------------------------------------------------


async def both_enqueued(handle: Any) -> None:
    """Both rides are waiting between polls, with no call in flight."""
    await wait_for_status(
        handle, lambda s: len(s.nodes) == 2
        and all(n.state == NodeState.ENQUEUED for n in s.nodes.values()),
        what="both landings to enqueue")
    await calls_settled(handle)


async def test_an_epic_kill_accounts_for_each_landing_under_its_own_node(env):
    world = WithdrawingWorld(
        {"us1": [passing()], "us2": [passing()]}, client=env.client,
        withdraw_fails=REFUSED,
        poll_answers={"us1": [pending_snapshot()], "us2": [pending_snapshot()]},
    )
    graph = make_graph([make_node("us1", "US1"), make_node("us2", "US2")])
    async with start_epic(
        env, world, graph=graph, landing_config=MINUTES,
        max_concurrent_nodes=2,
        packet_policy=PacketPolicy(enabled=True, max_evidence_bytes=4096),
    ) as handle:
        await both_enqueued(handle)
        world.packets.clear()
        await handle.signal(KILL_SIGNAL)
        status = await bounded(handle.result())

    assert [entry for entry in world.packets if entry[1] in ("us1", "us2")] == [
        ("collect", "us1"), ("finalize", "us1"), ("collect", "us2"), ("finalize", "us2")]
    for node in ("us1", "us2"):
        assert status.nodes[node].housekeeping_report == (
            f"PR #{world._pr_number_for(node)} could not be withdrawn and may still merge: "
            f"{REFUSED}")


#: us2 past its window, in each standing that puts a different call in flight.
ARMED = pending_snapshot()
BLOCKED = replace(ARMED, merge_state_status="BLOCKED")
ARM_LOST = replace(ARMED, auto_merge_requested=False, in_merge_queue=False)

HELD_CALLS = {
    "page read": (BLOCKED, "poll_landing", lambda w: bool(w.escalation_requests)),
    "page evidence": (BLOCKED, "fetch_check_failure", lambda w: True),
    "re-arm": (ARMED, "disable_auto_merge", lambda w: True),
    "resend": (ARM_LOST, "enqueue_landing", lambda w: len(w.enqueue_requests) >= 2),
}
INPUTS = {
    "poll_landing": PollLandingInput, "fetch_check_failure": FetchCheckFailureInput,
    "disable_auto_merge": DisableAutoMergeInput, "enqueue_landing": EnqueueLandingInput,
    "expire_escalation": ExpireEscalationInput,
}


class KilledMidCall(PollingWorld):
    """us1 rides quietly. The epic is killed while us2's ride is inside one call.

    That call never answers, so all the ride ever hears about it is the kill.
    """

    def __init__(self, *args: Any, call: str, when: Callable[[Any], bool], **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.call, self.when, self.killed = call, when, False
        self.us1_read_at: Any = None

    def _next_answer(self, node_id: str) -> Any:
        answer = super()._next_answer(node_id)
        now = activity.info().current_attempt_scheduled_time
        if node_id == "us1":
            self.us1_read_at = now
        if node_id != "us2" or not isinstance(answer, PrSnapshot):
            return answer
        # Only us2 is dated by the clock, so only us2 ever outwaits its window.
        return replace(answer, observed_at=now.isoformat())

    async def us1_is_quiet(self) -> None:
        """Both rides wake together, so wait until us1's read of this minute is over."""
        due = activity.info().current_attempt_scheduled_time - timedelta(
            seconds=MINUTES.poll_interval_s / 2)
        async with asyncio.timeout(WAIT_TIMEOUT_S):
            while self.us1_read_at is None or self.us1_read_at < due:
                await asyncio.sleep(0.01)
        await calls_settled(self.handle, held=1)

    def activities(self) -> list[Any]:
        inherited = {_activity_name(fn): fn for fn in super().activities()}
        world, real = self, inherited.pop(self.call)

        async def call(request: Any) -> Any:
            mine = (_node_of_pr(request.pr_number) == "us2"
                    if hasattr(request, "pr_number") else True)
            if mine and world.when(world) and not world.killed:
                world.killed = True
                await world.us1_is_quiet()
                await world.handle.signal(KILL_SIGNAL)
                await asyncio.Event().wait()
            return await real(request)

        call.__annotations__ = {"request": INPUTS[self.call]}
        return [*inherited.values(), activity.defn(name=self.call)(call)]


class SettlesMeanwhile(KilledMidCall):
    """us2's merge is recorded while the kill is withdrawing `behind`'s landing."""

    def __init__(self, *args: Any, behind: str, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.behind, self.withdrawing = behind, asyncio.Event()

    def activities(self) -> list[Any]:
        inherited = {_activity_name(fn): fn for fn in super().activities()}
        world, withdraw = self, inherited.pop("disable_auto_merge")
        remove = inherited.pop("remove_worktree")

        @activity.defn(name="disable_auto_merge")
        async def disable_auto_merge(request: DisableAutoMergeInput) -> Any:
            if _node_of_pr(request.pr_number) == world.behind:
                world.withdrawing.set()
                await wait_for_status(
                    world.handle, lambda s: s.nodes["us2"].state == NodeState.MERGED,
                    what="us2's merge to be recorded")
            return await withdraw(request)

        @activity.defn(name="remove_worktree")
        async def remove_worktree(request: RemoveWorktreeInput) -> None:
            if request.node_id == "us2":
                await asyncio.wait_for(world.withdrawing.wait(), 30)
            await remove(request)

        return [*inherited.values(), disable_auto_merge, remove_worktree]


async def killed_mid_call(
    env: Any, answers: list[Any], call: str, when: Any, kind: Callable[..., KilledMidCall] = KilledMidCall,
) -> tuple[Any, Any]:
    world = kind({"us1": [passing()], "us2": [passing()]}, client=env.client,
                 press=None, call=call, when=when,
                 poll_answers={"us1": [pending_snapshot()], "us2": answers})
    graph = make_graph([make_node("us1", "US1"), make_node("us2", "US2")])
    async with start_epic(env, world, graph=graph, max_concurrent_nodes=2,
                          landing_config=MINUTES) as handle:
        status = await bounded(handle.result())
        world.withdrawn_by_the_end = withdrawn(world)
    assert world.killed
    return world, status


@pytest.mark.parametrize("held", HELD_CALLS)
async def test_a_kill_withdraws_a_landing_whose_ride_was_mid_call(env, held):
    standing_, call, when = HELD_CALLS[held]
    world, status = await killed_mid_call(env, [standing_], call, when)

    assert world.withdrawn_by_the_end == [
        world._pr_number_for("us1"), world._pr_number_for("us2")]
    node = status.nodes["us2"]
    assert node.state == NodeState.KILLED and node.landing_state == LandingState.KILLED
    # The kill ended it. Its poller did not break, and the record does not say so.
    assert "landing poll stopped" not in (node.terminal_reason or "")


async def merge_read_then_killed(env: Any, behind: str) -> tuple[Any, Any]:
    """The kill arrives as us2's page is being closed by the merge it read."""
    return await killed_mid_call(
        env, [*[BLOCKED] * 6, merged_snapshot()], "expire_escalation", lambda w: True,
        partial(SettlesMeanwhile, behind=behind))


@pytest.mark.parametrize("behind", ["us1", "us2"])
async def test_a_kill_does_not_undo_a_merge_the_page_had_just_read(env, behind):
    _, status = await merge_read_then_killed(env, behind)
    node = status.nodes["us2"]
    assert node.state == NodeState.MERGED and node.landing_state == LandingState.MERGED
    assert status.nodes["us1"].state == NodeState.KILLED


class CancelledMidKill(PollingWorld):
    """Temporal cancels the epic while its kill is withdrawing the first landing."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.went_on = asyncio.Event()

    def activities(self) -> list[Any]:
        inherited = {_activity_name(fn): fn for fn in super().activities()}
        world, real = self, inherited.pop("disable_auto_merge")

        @activity.defn(name="disable_auto_merge")
        async def disable_auto_merge(request: DisableAutoMergeInput) -> Any:
            if world.disable_requests:
                world.went_on.set()
                return await real(request)
            answer = await real(request)
            await world.handle.cancel()
            await asyncio.wait_for(world.went_on.wait(), 30)
            return answer

        return [*inherited.values(), disable_auto_merge]


async def test_a_cancel_during_the_kill_still_withdraws_the_other_landing(env):
    """No marker guards this: it is what the kill did before it reported anything."""
    world = CancelledMidKill(
        {"us1": [passing()], "us2": [passing()]}, client=env.client,
        poll_answers={"us1": [pending_snapshot()], "us2": [pending_snapshot()]})
    graph = make_graph([make_node("us1", "US1"), make_node("us2", "US2")])
    async with start_epic(env, world, graph=graph, max_concurrent_nodes=2,
                          landing_config=MINUTES) as handle:
        await both_enqueued(handle)
        await handle.signal(KILL_SIGNAL)
        status = await bounded(handle.result())
    assert withdrawn(world) == [world._pr_number_for("us1"), world._pr_number_for("us2")]
    assert "may still merge" in status.nodes["us1"].housekeeping_report
    assert status.nodes["us2"].housekeeping_report is None
    await replays(await world.handle.fetch_history())


# --- replay ------------------------------------------------------------------


async def replays(history: Any) -> None:
    await Replayer(workflows=[wm.EpicWorkflow],
                   workflow_runner=UnsandboxedWorkflowRunner()).replay_workflow(history)


@pytest.mark.parametrize("patched", [True, False])
@pytest.mark.parametrize("held", HELD_CALLS)
async def test_killed_ride_histories_replay_on_both_sides_of_the_patch(
    env, monkeypatch, patched, held,
):
    original = wm.workflow.patched
    if not patched:
        monkeypatch.setattr(wm.workflow, "patched",
                            lambda name: False if name == RIDE_PATCH else original(name))
    standing_, call, when = HELD_CALLS[held]
    world, _ = await killed_mid_call(env, [standing_], call, when)
    assert (world._pr_number_for("us2") in world.withdrawn_by_the_end) is patched
    history = await world.handle.fetch_history()
    monkeypatch.setattr(wm.workflow, "patched", original)
    await replays(history)


@pytest.mark.parametrize("patched", [True, False])
async def test_a_merge_under_a_kill_replays_on_both_sides_of_the_patch(env, monkeypatch, patched):
    original = wm.workflow.patched
    if not patched:
        monkeypatch.setattr(wm.workflow, "patched",
                            lambda name: False if name == MERGE_PATCH else original(name))
    world, status = await merge_read_then_killed(env, "us2")
    assert (status.nodes["us2"].landing_state == LandingState.MERGED) is patched
    history = await world.handle.fetch_history()
    monkeypatch.setattr(wm.workflow, "patched", original)
    await replays(history)


@pytest.mark.parametrize("patched", [True, False])
@pytest.mark.parametrize("press", ["KILL", "PAUSE_EPIC"])
async def test_ended_landing_histories_replay_on_both_sides_of_the_patch(
    env, monkeypatch, patched, press,
):
    original = wm.workflow.patched
    if not patched:
        monkeypatch.setattr(wm.workflow, "patched",
                            lambda name: False if name == PATCH else original(name))
    world = WithdrawingWorld({"us1": [passing()]}, client=env.client, press=press,
                             poll_answers={"us1": [checks_failed_snapshot()]})
    await end_it(env, world, parks=press == "PAUSE_EPIC", graph=one_node(), landing_config=PAGED)
    assert bool(world.disable_requests) is patched
    history = await world.handle.fetch_history()
    monkeypatch.setattr(wm.workflow, "patched", original)
    await replays(history)


# --- what a withdrawal asks of `gh` ------------------------------------------


class ScriptedGh:
    """Answers in order, and keeps every argv."""

    def __init__(self, *answers: Any) -> None:
        self.answers = list(answers)
        self.calls: list[list[str]] = []

    def __call__(self, argv: Any, cwd: str) -> FakeGhResult:
        self.calls.append(list(argv))
        assert self.answers, f"unscripted call: {argv}"
        answer = self.answers.pop(0)
        return answer if isinstance(answer, FakeGhResult) else FakeGhResult(json.dumps(answer))

    @property
    def disarmed(self) -> list[list[str]]:
        return [call for call in self.calls if "--disable-auto" in call]

    @property
    def dequeued(self) -> list[list[str]]:
        return [call for call in self.calls if any("dequeuePullRequest" in arg for arg in call)]


def standing(*, queued: bool = False, armed: bool = False, state: str = "OPEN") -> dict[str, Any]:
    return {"data": {"repository": {"pullRequest": {
        "id": "PR_node7", "state": state, "isInMergeQueue": queued,
        "autoMergeRequest": {"enabledAt": "2026-10-15T00:00:00Z"} if armed else None,
    }}}}


DEQUEUED = {"data": {"dequeuePullRequest": {"clientMutationId": None}}}
OK = FakeGhResult()


def withdraw(*answers: Any) -> ScriptedGh:
    gh = ScriptedGh(*answers)
    assert GhClient(repo="/declared/clone", runner=gh).withdraw_pr(7) is False
    assert not gh.answers
    return gh


def test_a_queued_pr_is_dequeued_and_never_merely_disarmed():
    """`gh pr merge --disable-auto` exits 0 on a queued PR and leaves it queued."""
    gh = withdraw(standing(queued=True), DEQUEUED)
    assert gh.disarmed == []
    [call] = gh.dequeued
    assert "id=PR_node7" in call


def test_an_armed_pr_is_disarmed():
    gh = withdraw(standing(armed=True), OK, standing())
    assert gh.disarmed == [["pr", "merge", "7", "--disable-auto"]]
    assert gh.dequeued == []


def test_a_pr_that_joined_the_queue_while_being_disarmed_is_dequeued():
    gh = withdraw(standing(armed=True), OK, standing(queued=True), DEQUEUED)
    assert len(gh.disarmed) == len(gh.dequeued) == 1


@pytest.mark.parametrize("answers,queued,disarms", [
    ([standing(queued=True)], True, 0),
    ([standing(armed=True), OK, standing(queued=True)], True, 1),
    ([standing(armed=True), OK, standing()], False, 1),
])
def test_a_request_that_is_only_being_repeated_never_costs_a_place_in_the_queue(
    answers, queued, disarms,
):
    gh = ScriptedGh(*answers)
    client = GhClient(repo="/declared/clone", runner=gh)
    assert client.withdraw_pr(7, unless_queued=True) is queued
    assert len(gh.disarmed) == disarms and gh.dequeued == [] and not gh.answers


@pytest.mark.parametrize("answer", [
    standing(), standing(state="MERGED"), standing(state="CLOSED", armed=True),
])
def test_a_pr_the_forge_is_not_going_to_merge_is_left_alone(answer):
    assert len(withdraw(answer).calls) == 1


@pytest.mark.parametrize("answers", [
    [{"errors": [{"message": "unavailable"}]}],
    [{"data": {"repository": {"pullRequest": None}}}],
    [{"data": {"repository": {"pullRequest": {"id": "PR_node7", "state": "OPEN"}}}}],
    [FakeGhResult("", "connection refused", 1)],
    [standing(queued=True), {"errors": [{"message": "not permitted"}]}],
    [standing(queued=True), FakeGhResult("", "not permitted", 1)],
])
def test_an_unread_or_refused_withdrawal_is_a_failure(answers):
    with pytest.raises(GhError) as error:
        withdraw(*answers)
    assert error.value.kind in {GH_REFUSED, "GH_NOT_FOUND"}
