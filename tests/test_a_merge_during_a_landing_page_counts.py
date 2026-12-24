"""A pull request that merges while its node waits on a person has still merged.

A landing's poller stops when the queue rejects it, so a recovery or an open
page used to run against a reading that was already old. On 2026-11-03
plate-solver's pull request 171 merged nine minutes into such a page. The
operator pressed `KILL`, the node was recorded KILLED, and the story behind it
was ended as "us6 did not merge" while the code was on the target branch.

Held here: the pull request is read again before a recovery starts, before a
recovery's work is offered, before any answer tears the landing down, and while
the page is open. A merge always wins, an answer about the *epic* still applies
to the epic, and only a merge counts: a pull request that is still open, or a
forge that does not answer, leaves the operator's answer standing.
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from temporalio import activity
from temporalio.exceptions import ApplicationError
from temporalio.worker import Replayer, UnsandboxedWorkflowRunner

from factory.activities.agent_activities import SalvageWorktreeInput
from factory.activities.attestation_activities import (
    CollectPacketEvidenceInput, FinalizeAttemptPacketInput,
)
from factory.activities.merge_activities import LANDING_REF_CONFLICT, OpenLandingPrInput
from factory.mergequeue.models import LandingConfig, LandingState, PrSnapshot, QueueOutcome
from factory.verify.models import EscalationChoice, PacketPolicy
from factory.workgraph import workflow as wm
from factory.workgraph.models import EpicState, NodeState
from tests.test_interpreter import (
    KILL_SIGNAL, RESUME_SIGNAL, OpenLandingPr, checks_failed_snapshot, env,  # noqa: F401
    failing, make_graph, make_node, merged_snapshot, one_node, passing, start_epic,
    run_epic, signal_parked, wait_for_status,
)
from tests.test_landing_poller_failure_is_visible import (
    PollingWorld, _Refuse, _activity_name, bounded,
)

PATCH = "landing-page-reads-the-merge-v1"
#: No automatic cycle: the first rejection pages at once.
PAGED = LandingConfig(poll_interval_s=1, max_recovery_cycles=0)
ONE_CYCLE = LandingConfig(poll_interval_s=1, max_recovery_cycles=1)
RED = checks_failed_snapshot()


class MergesOnCue(PollingWorld):
    """us1's pull request merges right after the `nth` call to `cue`."""

    def __init__(self, *args: Any, cue: str | None, nth: int = 1,
                 push_conflicts: bool = False, salvage_fails: bool = False,
                 **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.cue, self.nth = cue, nth
        self.push_conflicts, self.salvage_fails = push_conflicts, salvage_fails
        self.seen = 0
        self.packets: list[str] = []
        self.seen_while_publishing: list[str] = []

    def _log(self, name: str, node_id: str | None = None) -> None:
        super()._log(name, node_id)
        self.seen += name == self.cue

    @property
    def merged(self) -> bool:
        return self.cue is not None and self.seen >= self.nth

    def _next_answer(self, node_id: str) -> Any:
        # A cue that is a poll takes effect on the one after it.
        polls_now = self.cue == "poll_landing" and self.seen == self.nth
        if node_id == "us1" and self.merged and not polls_now:
            return merged_snapshot()
        return super()._next_answer(node_id)

    def activities(self) -> list[Any]:
        inherited = {_activity_name(fn): fn for fn in super().activities()}
        world = self

        @activity.defn(name="open_landing_pr")
        async def open_landing_pr(request: OpenLandingPrInput) -> OpenLandingPr:
            if world.push_conflicts and world.landing_requests:
                raise ApplicationError("stale ref on origin (scripted)",
                                       type=LANDING_REF_CONFLICT, non_retryable=True)
            return await inherited["open_landing_pr"](request)

        @activity.defn(name="salvage_worktree")
        async def salvage_worktree(request: SalvageWorktreeInput) -> Any:
            if world.salvage_fails and world.merged:
                raise ApplicationError("disk full (scripted)", non_retryable=True)
            return await inherited["salvage_worktree"](request)

        @activity.defn(name="collect_packet_evidence")
        async def collect(request: CollectPacketEvidenceInput) -> None:
            pass

        @activity.defn(name="finalize_attempt_packet")
        async def finalize(request: FinalizeAttemptPacketInput) -> None:
            if request.node_id == "us1":
                world.packets.append(request.outcome)
                # What the scheduler could already see while the packet was published.
                status = await world.handle.query("epic_status")
                world.seen_while_publishing.append(status["nodes"]["us1"]["state"])

        replaced = {"open_landing_pr", "salvage_worktree"}
        return [fn for name, fn in inherited.items() if name not in replaced] + [
            open_landing_pr, salvage_worktree, collect, finalize]


def world(env: Any, cue: str | None, *, press: str | None = None, answers: Any = (RED,),
          us1: Any = None, **kwargs: Any) -> MergesOnCue:
    return MergesOnCue({"us1": us1 or [passing(), passing()], "us2": [passing()]},
                       client=env.client, press=press, cue=cue,
                       poll_answers={"us1": list(answers)}, **kwargs)


def pair() -> Any:
    return make_graph([
        make_node("us1", "US1"), make_node("us2", "US2", depends_on_merged=["us1"])])


def assert_merged(script: MergesOnCue, status: Any) -> Any:
    node = status.nodes["us1"]
    assert node.state == NodeState.MERGED and node.landing_state == LandingState.MERGED
    assert node.landing_history[-1].outcome == QueueOutcome.MERGED
    assert script.sequence("us1").count("remove_worktree") == 1
    # The merge is the queue's; nothing withdraws it, and its branch is not archived.
    assert not [r for r in script.archive_requests if r.node_id == "us1"]
    assert not script.disable_requests
    return node


# --- the answers ---------------------------------------------------------------


async def test_a_kill_pressed_after_the_merge_leaves_the_node_merged(env):
    script = world(env, "send_escalation", press="KILL")
    status = await bounded(run_epic(env, script, graph=pair(), landing_config=PAGED))

    node = assert_merged(script, status)
    assert "had already merged when KILL was applied" in node.housekeeping_report
    assert script.dispatched == ["us1", "us2"]
    assert status.nodes["us2"].state == NodeState.MERGED


@pytest.mark.parametrize("page,attempts,config", [
    # Every page of a landing that can offer RETRY.
    ("spent, tree still verified", [passing(), passing()], PAGED),
    ("the recovery failed", [passing(), failing(2)], LandingConfig(
        poll_interval_s=1, max_recovery_cycles=2)),
    ("re-enqueueing would be futile", [passing(), passing()], ONE_CYCLE),
])
async def test_a_retry_pressed_after_the_merge_retries_nothing(env, page, attempts, config):
    """RETRY used to go back to a branch and a pull request that were finished with,
    fail there, and end a node whose code was on the target branch."""
    script = world(env, "send_escalation", press="RETRY", us1=attempts)
    script.script_tree_comparison("us1", identical="futile" in page)
    status = await bounded(run_epic(env, script, graph=pair(), landing_config=config))

    assert_merged(script, status)
    assert status.nodes["us2"].state == NodeState.MERGED
    assert len(script.escalation_requests) == 1
    assert ("futile" in script.escalation_requests[0].history_summary) is ("futile" in page)
    assert "RETRY" in [str(c) for c in script.escalation_requests[0].choices]
    after_the_page = script.calls[script.calls.index("send_escalation"):]
    assert "sync_landing_branch" not in after_the_page
    assert [r.node_id for r in script.landing_requests] == ["us1", "us2"]


async def test_kill_epic_pressed_after_the_merge_still_stops_the_epic(env):
    script = world(env, "send_escalation", press="KILL_EPIC")
    status = await bounded(run_epic(env, script, graph=pair(), landing_config=PAGED))
    assert_merged(script, status)
    assert status.epic_state == EpicState.KILLED
    assert script.dispatched == ["us1"]


async def test_pause_pressed_after_the_merge_pauses_the_epic_and_not_the_node(env):
    script = world(env, "send_escalation", press="PAUSE_EPIC")
    async with start_epic(env, script, graph=pair(), landing_config=PAGED) as handle:
        result = asyncio.create_task(handle.result())
        status = await wait_for_status(
            handle, lambda s: s.epic_state == EpicState.PAUSED
            and s.nodes["us1"].state == NodeState.MERGED,
            what="the epic to pause behind a merged node",
        )
        assert status.nodes["us2"].state == NodeState.PENDING
        status = await signal_parked(handle, result, RESUME_SIGNAL)
    assert_merged(script, status)
    assert status.nodes["us2"].state == NodeState.MERGED


async def test_a_merge_answers_the_page_without_waiting_for_anyone(env):
    """Nobody presses. The merge closes the page, and its row, before the hour."""
    script = world(env, "send_escalation", press=None)
    async with start_epic(env, script, graph=pair(), landing_config=PAGED) as handle:
        status = await bounded(handle.result())
        described = await handle.describe()

    node = assert_merged(script, status)
    assert (described.close_time - described.start_time).total_seconds() < 3600
    # Left pending, the row would go on asking a question that has its answer.
    assert script.expirations == script.escalation_ids and len(script.expirations) == 1
    assert "merged while its page was open" in node.housekeeping_report
    assert status.nodes["us2"].state == NodeState.MERGED


async def test_a_press_that_beat_the_merge_reading_is_not_lost(env):
    """The row was already answered KILL_EPIC when the merge closed the page."""
    script = world(env, "send_escalation", press=None,
                   expiry_state=EscalationChoice.KILL_EPIC.value)
    status = await bounded(run_epic(env, script, graph=pair(), landing_config=PAGED))
    assert_merged(script, status)
    assert status.epic_state == EpicState.KILLED


# --- the recovery ----------------------------------------------------------------


async def test_a_merge_before_the_recovery_starts_spends_no_attempt(env):
    script = world(env, "poll_landing")
    status = await bounded(run_epic(env, script, graph=pair(), landing_config=ONE_CYCLE))
    node = assert_merged(script, status)
    assert node.attempt == 1 and node.recovery_cycles == 0
    assert not script.sync_requests and not script.escalation_requests


async def test_a_merge_during_the_recovery_attempt_offers_no_second_pull_request(env):
    script = world(env, "run_agent_attempt", nth=2)
    status = await bounded(run_epic(env, script, graph=pair(), landing_config=ONE_CYCLE))
    node = assert_merged(script, status)
    assert len(script.landing_requests) == 2, "one for each story, none for the recovery"
    assert [r.node_id for r in script.landing_requests] == ["us1", "us2"]
    # The recovery's work landed nowhere, so it is committed before its tree goes.
    calls = script.sequence("us1")
    assert calls[calls.index("remove_worktree") - 1] == "salvage_worktree"
    # The removal that follows renames the node's branch into its archive.
    assert f"archived under archive/{node.branch}/" in node.housekeeping_report


async def test_recovery_work_that_cannot_be_saved_keeps_its_worktree(env):
    script = world(env, "run_agent_attempt", nth=2, salvage_fails=True)
    status = await bounded(run_epic(env, script, graph=one_node(), landing_config=ONE_CYCLE))
    node = status.nodes["us1"]
    assert node.state == NodeState.MERGED
    assert "remove_worktree" not in script.sequence("us1")
    assert "disk full (scripted)" in node.housekeeping_report


@pytest.mark.parametrize("press", ["KILL", None])
async def test_a_merge_under_a_refused_repush_page_counts_too(env, press):
    script = world(env, "send_escalation", press=press, push_conflicts=True)
    status = await bounded(run_epic(env, script, graph=one_node(), landing_config=ONE_CYCLE))
    assert_merged(script, status)


@pytest.mark.parametrize("press", ["KILL", None])
async def test_a_merge_under_a_page_the_ride_raised_counts_too(env, press):
    """The forge stopped answering, a person was asked, and it had merged."""
    script = world(env, "send_escalation", press=press, answers=[_Refuse("down (scripted)")])
    status = await bounded(run_epic(
        env, script, graph=pair(),
        landing_config=LandingConfig(poll_interval_s=1, forge_unavailable_after_s=5)))
    assert_merged(script, status)
    assert status.nodes["us2"].state == NodeState.MERGED


@pytest.mark.parametrize("packets", [False, True])
async def test_kill_epic_on_a_ride_page_releases_nothing_behind_the_merge(env, packets):
    """Publishing the packet yields, so MERGED must not show before the stop does."""
    script = world(env, "send_escalation", press="KILL_EPIC", answers=[_Refuse("down (scripted)")])
    status = await bounded(run_epic(
        env, script, graph=pair(),
        packet_policy=PacketPolicy(enabled=packets, max_evidence_bytes=4096),
        landing_config=LandingConfig(poll_interval_s=1, forge_unavailable_after_s=5)))
    assert_merged(script, status)
    assert status.epic_state == EpicState.KILLED
    assert script.dispatched == ["us1"]
    assert "prepare_worktree" not in script.sequence("us2")
    assert script.packets[-1:] == (["merged"] if packets else [])
    assert "MERGED" not in script.seen_while_publishing


# --- what does not count ----------------------------------------------------------


@pytest.mark.parametrize("press", ["KILL", None])
@pytest.mark.parametrize("later", [RED, _Refuse("forge down (scripted)")])
async def test_an_open_or_unread_pull_request_leaves_the_answer_standing(env, press, later):
    script = world(env, None, press=press, answers=[RED, later])
    status = await bounded(run_epic(env, script, graph=pair(), landing_config=PAGED))
    assert status.nodes["us1"].state == NodeState.KILLED
    assert status.nodes["us2"].terminal_reason == "not dispatched: us1 did not merge"
    assert len(script.escalation_requests) == 1


async def test_a_pull_request_closed_under_the_page_does_not_answer_it(env):
    """Closing it to reopen it is something a page may ask for."""
    script = world(env, None, press=None, answers=[RED, PrSnapshot(
        state="CLOSED", is_draft=False, auto_merge_requested=False, merge_state_status="",
        merged_at=None, closed_at="2026-08-06T10:10:00Z", failing_required_checks=(),
        observed_at="2026-08-06T10:10:00Z")])
    status = await bounded(run_epic(env, script, graph=one_node(), landing_config=PAGED))
    assert status.nodes["us1"].state == NodeState.KILLED
    assert [o.outcome for o in status.nodes["us1"].landing_history] == [
        QueueOutcome.CHECKS_FAILED]


# --- replay ------------------------------------------------------------------------


@pytest.mark.parametrize("patched", [True, False])
@pytest.mark.parametrize("cue,press,config", [
    ("send_escalation", "KILL", PAGED), ("send_escalation", None, PAGED),
    ("run_agent_attempt", None, ONE_CYCLE),
])
async def test_answered_histories_replay_on_both_sides_of_the_patch(
    env, monkeypatch, patched, cue, press, config,
):
    original = wm.workflow.patched
    if not patched:
        monkeypatch.setattr(wm.workflow, "patched",
                            lambda name: False if name == PATCH else original(name))
    script = world(env, cue, press=press, nth=2 if cue == "run_agent_attempt" else 1)
    status = await bounded(run_epic(env, script, graph=one_node(), landing_config=config))
    if cue == "send_escalation":
        assert status.nodes["us1"].state == (NodeState.MERGED if patched else NodeState.KILLED)
    history = await script.handle.fetch_history()
    monkeypatch.setattr(wm.workflow, "patched", original)
    await Replayer(workflows=[wm.EpicWorkflow],
                   workflow_runner=UnsandboxedWorkflowRunner()).replay_workflow(history)
