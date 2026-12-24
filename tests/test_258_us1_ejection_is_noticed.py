"""258-US1: queue removal evidence drives the existing landing routes."""
from __future__ import annotations

import json
from dataclasses import replace

import pytest
from temporalio.worker import Replayer, UnsandboxedWorkflowRunner

from factory.mergequeue.classify import QueueDecision, QueueSignal, classify
from factory.mergequeue.gh import GH_NOT_FOUND, GH_REFUSED, GhClient, GhError
from factory.mergequeue.models import (
    Landing, LandingConfig, ObservedOutcome, PrSnapshot, QueueOutcome,
    RequiredCheckFailure,
)
from factory.workgraph import workflow as wm
from factory.workgraph.models import NodeState
from tests.fake_gh import FakeGhResult
from tests.test_interpreter import env, merged_snapshot, one_node, passing, run_epic
from tests.test_landing_poller_failure_is_visible import PollingWorld, _Refuse, bounded
from tests.test_temporal_payload_shape import decode_as, payload_missing, payload_of

START = "2026-10-15T00:00:00Z"
REMOVED = "2026-10-15T00:00:01Z"
AT = "2026-10-15T00:00:02Z"
LATE = "2026-10-15T02:00:00Z"
PATCH = "queue-ejection-is-noticed"
CONFIG = LandingConfig(poll_interval_s=1)
LANDING = Landing("us1", "factory/258/us1", enqueued_at=START)

# Recorded production response shapes. Reasons are opaque GitHub strings;
# the synthetic unknown/disable variants exercise the refusal-to-guess path.
VIEW = {
    "state": "OPEN", "isDraft": False, "mergedAt": None, "closedAt": None,
    "mergeStateStatus": "CLEAN", "autoMergeRequest": None, "statusCheckRollup": [],
}


def removal(reason, *, at=REMOVED):
    return {"__typename": "RemovedFromMergeQueueEvent", "createdAt": at, "reason": reason}


def disabled(code, *, reason="GitHub disabled auto-merge", at=REMOVED):
    return {"__typename": "AutoMergeDisabledEvent", "createdAt": at,
            "reason": reason, "reasonCode": code}


def queue_payload(*events, queued=False):
    return {"data": {"repository": {"pullRequest": {
        "isInMergeQueue": queued,
        "mergeQueueEntry": {"state": "AWAITING_CHECKS"} if queued else None,
        "timelineItems": {"nodes": list(events)},
    }}}}


class RecordedGh:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, argv, cwd):
        self.calls.append((argv, cwd))
        assert self.responses, f"unscripted call: {argv}"
        response = self.responses.pop(0)
        return response if isinstance(response, FakeGhResult) else FakeGhResult(json.dumps(response))


def read_queue(*events, queued=False, view=None, response=None):
    runner = RecordedGh(VIEW if view is None else view,
                        queue_payload(*events, queued=queued) if response is None else response)
    snapshot = GhClient(repo="/declared/clone", runner=runner).poll_pr(7)
    return replace(snapshot, observed_at=AT), runner


def test_ejected_landing_is_not_waited_out():
    snapshot, _ = read_queue(removal("failed_checks"))
    readings = [classify(replace(snapshot, observed_at=at), LANDING, CONFIG, now=at).outcome
                for at in (AT, LATE)]
    print(f"one second after ejection: {readings[0]}")
    print(f"two hours after enqueue: {readings[1]}")
    assert readings == [QueueOutcome.CHECKS_FAILED, QueueOutcome.CHECKS_FAILED]


@pytest.mark.parametrize("event,expected", [
    (removal("failed_checks"), QueueOutcome.CHECKS_FAILED),
    (removal("manual"), QueueOutcome.DEQUEUED_BY_HUMAN),
    (removal("merged"), QueueSignal.EJECTED_UNKNOWN),
    (removal("failed_checks_new_reason\nVerbatim"), QueueSignal.EJECTED_UNKNOWN),
    (disabled("checks_changed", reason="Check policy changed: EXACT"), QueueSignal.EJECTED_UNKNOWN),
    (disabled("manually_disabled"), None),
    (disabled("closed"), None),
    (None, QueueSignal.ARM_LOST),
])
def test_poll_and_classify_each_reason(event, expected):
    snapshot, runner = read_queue(*([event] if event else []))
    assert snapshot.in_merge_queue is False and snapshot.queue_entry_state is None
    assert len(runner.calls) == 2 and not runner.responses
    view, graph = [call[0] for call in runner.calls]
    assert view[:4] == ["pr", "view", "7", "--json"]
    assert "isInMergeQueue" not in view[4]
    assert graph[:2] == ["api", "graphql"]
    assert {"owner={owner}", "name={repo}", "number=7"} <= set(graph)
    query = next(arg for arg in graph if arg.startswith("query="))
    for field in ("isInMergeQueue", "mergeQueueEntry { state }", "timelineItems(last: 20",
                  "REMOVED_FROM_MERGE_QUEUE_EVENT", "AUTO_MERGE_DISABLED_EVENT", "reasonCode"):
        assert field in query
    assert all(cwd == "/declared/clone" for _, cwd in runner.calls)
    answer = classify(snapshot, LANDING, CONFIG, now=AT)
    assert (answer.outcome if isinstance(answer, QueueDecision) else answer) == expected
    if expected is not None:
        assert isinstance(answer, QueueDecision)
        assert answer.detail == (
            f"queue removed this PR: {event['reason']}" if event
            else "queue removed this PR: no removal event since enqueue; arm lost again"
        )
    print(f"{event['reasonCode'] if event and 'reasonCode' in event else event['reason'] if event else 'no event'} -> {expected}")


@pytest.mark.parametrize("view,expected", [
    ({**VIEW, "autoMergeRequest": {"enabledAt": START}}, None),
    ({**VIEW, "mergedAt": AT, "state": "MERGED"}, QueueOutcome.MERGED),
    ({**VIEW, "state": "CLOSED"}, QueueOutcome.DEQUEUED_BY_HUMAN),
])
def test_armed_and_terminal_prs_issue_no_queue_read(view, expected):
    runner = RecordedGh(view)
    snapshot = GhClient(repo="/declared/clone", runner=runner).poll_pr(7)
    assert len(runner.calls) == 1
    assert snapshot.in_merge_queue is None and not snapshot.queue_removals
    assert classify(replace(snapshot, observed_at=AT), LANDING, CONFIG, now=AT) == expected


def test_a_queued_unarmed_pr_keeps_the_same_wait_and_stall():
    snapshot, runner = read_queue(removal("manual"), queued=True)
    assert len(runner.calls) == 2  # membership cannot be known from gh pr view
    assert snapshot.queue_entry_state == "AWAITING_CHECKS"
    assert classify(snapshot, LANDING, CONFIG, now=AT) is None
    assert classify(replace(snapshot, observed_at=LATE), LANDING, CONFIG, now=LATE) == QueueOutcome.STALLED


def test_only_the_latest_event_newer_than_this_enqueue_counts():
    old = removal("failed_checks", at=START)
    snapshot, _ = read_queue(old, removal("manual", at="2026-10-14T23:59:59Z"))
    assert classify(snapshot, LANDING, CONFIG, now=AT).outcome == QueueSignal.ARM_LOST
    # Deliberately reverse connection order; choose by timestamp.
    snapshot, _ = read_queue(removal("manual", at=AT), removal("failed_checks"))
    assert classify(snapshot, LANDING, CONFIG, now=AT).outcome == QueueOutcome.DEQUEUED_BY_HUMAN
    snapshot, _ = read_queue(disabled("new_reason", at=AT), removal("manual"))
    assert classify(snapshot, LANDING, CONFIG, now=AT).outcome == QueueSignal.EJECTED_UNKNOWN


@pytest.mark.parametrize("conflict", [False, True])
def test_positive_rejections_keep_precedence_and_queue_evidence(conflict):
    snapshot, _ = read_queue(removal("manual"))
    snapshot = replace(snapshot, in_conflict=conflict, failing_required_checks=("test",))
    answer = classify(snapshot, LANDING, CONFIG, now=AT)
    assert answer.outcome == (QueueOutcome.CONFLICT if conflict else QueueOutcome.CHECKS_FAILED)
    assert answer.detail == "queue removed this PR: manual"
    assert not answer.needs_rearm


@pytest.mark.parametrize("response,kind", [
    ({"errors": [{"message": "queue observation unavailable"}]}, GH_REFUSED),
    ({"data": {"repository": {"pullRequest": None}}}, GH_NOT_FOUND),
    ({"data": {}}, GH_REFUSED),
    ([], GH_REFUSED),
    (FakeGhResult("", "connection refused", 1), GH_REFUSED),
    (FakeGhResult("not JSON"), GH_REFUSED),
])
def test_a_failed_queue_read_is_a_forge_failure(response, kind):
    with pytest.raises(GhError) as error:
        read_queue(response=response)
    assert error.value.kind == kind


@pytest.mark.parametrize("change", ["membership", "entry", "events", "event", "time", "reason", "code"])
def test_partial_queue_observations_refuse(change):
    response = queue_payload(disabled("new_reason"))
    pr = response["data"]["repository"]["pullRequest"]
    event = pr["timelineItems"]["nodes"][0]
    if change == "membership":
        pr["isInMergeQueue"] = None
    elif change == "entry":
        pr["mergeQueueEntry"] = {}
    elif change == "events":
        pr["timelineItems"]["nodes"] = None
    elif change == "event":
        pr["timelineItems"]["nodes"] = [None]
    else:
        event[{"time": "createdAt", "reason": "reason", "code": "reasonCode"}[change]] = None
    with pytest.raises(GhError, match="queue observation"):
        read_queue(response=response)


def world_snapshot(event=None):
    # The interpreter enqueues on its own clock. Put this fixture's removal
    # after that instant; old/equal event filtering is covered with fixed clocks.
    event = {**event, "createdAt": "2099-01-01T00:00:00Z"} if event else None
    snapshot, _ = read_queue(*([event] if event else []))
    return replace(snapshot, observed_at="2099-01-01T00:00:01Z")


class PerOffer(PollingWorld):
    """One answer per offer of the PR, repeated to whoever reads until the next."""

    def _next_answer(self, node_id):
        offers = sum(self._pr_number_for(node_id) == r.pr_number for r in self.enqueue_requests)
        answers = self.poll_answers[node_id]
        return answers[min(offers, len(answers)) - 1]


@pytest.mark.parametrize("reason", ["failed_checks", "manual"])
async def test_known_ejection_takes_the_existing_route(env, reason):
    world = PerOffer({"us1": [passing(), passing()]}, client=env.client,
                         poll_answers={"us1": [world_snapshot(removal(reason)), merged_snapshot()]})
    status = await bounded(run_epic(env, world, graph=one_node(), landing_config=CONFIG))
    node = status.nodes["us1"]
    expected = QueueOutcome.CHECKS_FAILED if reason == "failed_checks" else QueueOutcome.DEQUEUED_BY_HUMAN
    assert node.landing_history[0].outcome == expected
    assert node.landing_history[0].detail == f"queue removed this PR: {reason}"
    assert QueueOutcome.STALLED not in [o.outcome for o in node.landing_history]
    assert not world.escalation_requests
    if reason == "failed_checks":
        assert node.state == NodeState.MERGED and node.recovery_cycles == 1
        assert len(world.sync_requests) == 1 and len(world.enqueue_requests) == 2
        assert reason in world.prompts_for("us1")[1]
    else:
        assert node.state == NodeState.KILLED and not world.sync_requests
    print(f"{reason}: {node.state}; history={[o.outcome.value for o in node.landing_history]}")


@pytest.mark.parametrize("event", [removal("unknown reason\nEXACT"),
                                       disabled("changed", reason="Auto-merge policy: EXACT")])
@pytest.mark.parametrize("press", ["KILL", "RETRY", None, "KILL_EPIC"])
async def test_unknown_reason_pages_once_verbatim_and_retry_resends(env, event, press):
    world = PerOffer({"us1": [passing()]}, client=env.client, press=press,
                         poll_answers={"us1": [world_snapshot(event), merged_snapshot()]})
    status = await bounded(run_epic(env, world, graph=one_node(), landing_config=CONFIG))
    [page] = world.escalation_requests
    assert page.history_summary == f"queue removed this PR: {event['reason']}"
    assert [str(c) for c in page.choices] == ["RETRY", "KILL", "PAUSE_EPIC", "KILL_EPIC"]
    node = status.nodes["us1"]
    assert node.state == (NodeState.MERGED if press == "RETRY" else NodeState.KILLED)
    assert node.recovery_cycles == 0 and not world.sync_requests
    assert len(world.enqueue_requests) == (2 if press == "RETRY" else 1)
    assert all(o.outcome == QueueOutcome.MERGED for o in node.landing_history)
    print(f"unknown: page={page.history_summary!r}; {press} -> {node.state}")


@pytest.mark.parametrize("second_lost", [False, True])
async def test_lost_arm_uses_one_resend_then_pages_on_recurrence(env, second_lost):
    lost = world_snapshot()
    answers = [lost, lost] if second_lost else [lost, merged_snapshot()]
    world = PollingWorld({"us1": [passing()]}, client=env.client, press="KILL",
                         poll_answers={"us1": answers})
    status = await bounded(run_epic(env, world, graph=one_node(), landing_config=CONFIG))
    assert len(world.enqueue_requests) == 2
    assert world.enqueue_requests[0] == world.enqueue_requests[1]
    # The ending answer reads the PR once more before it acts on it.
    assert world.attempts_for("us1") == 2 + int(second_lost)
    assert len(world.escalation_requests) == int(second_lost)
    assert status.nodes["us1"].state == (NodeState.KILLED if second_lost else NodeState.MERGED)
    assert status.nodes["us1"].recovery_cycles == 0 and not world.sync_requests
    assert all(o.outcome != QueueOutcome.STALLED for o in status.nodes["us1"].landing_history)
    if second_lost:
        assert "no removal event since enqueue" in world.escalation_requests[0].history_summary
    print(f"ARM_LOST: 1 resend; second occurrence={second_lost}; pages={len(world.escalation_requests)}")


async def test_failed_graphql_read_uses_the_existing_unavailable_window(env):
    with pytest.raises(GhError) as error:
        read_queue(response={"errors": [{"message": "queue observation unavailable"}]})
    world = PollingWorld({"us1": [passing()]}, client=env.client, press="KILL",
                         poll_answers={"us1": [_Refuse(str(error.value))]})
    status = await bounded(run_epic(env, world, graph=one_node(),
                                  landing_config=replace(CONFIG, forge_unavailable_after_s=5)))
    [page] = world.escalation_requests
    assert "forge unavailable" in page.history_summary and "queue observation" in page.history_summary
    assert world.attempts_for("us1") > wm._RETRIES.maximum_attempts
    assert not status.nodes["us1"].landing_history
    assert len(world.enqueue_requests) == 1
    print(f"failed queue read: {page.history_summary}; no queue outcome")


@pytest.mark.parametrize("patched", [True, False])
@pytest.mark.parametrize("event", [None, removal("unknown"), removal("manual")])
async def test_histories_replay_on_both_sides_of_the_patch(env, monkeypatch, patched, event):
    original = wm.workflow.patched
    if not patched:
        monkeypatch.setattr(wm.workflow, "patched", lambda name: False if name == PATCH else original(name))
    snapshot = replace(world_snapshot(event), observed_at=AT)  # old path remains pending
    world = PollingWorld({"us1": [passing()]}, client=env.client, press="KILL",
                         poll_answers={"us1": [snapshot, merged_snapshot()]})
    status = await bounded(run_epic(env, world, graph=one_node(), landing_config=CONFIG))
    if not patched:
        assert status.nodes["us1"].state == NodeState.MERGED
        assert not world.escalation_requests and len(world.enqueue_requests) == 1
    history = await world.handle.fetch_history()
    monkeypatch.setattr(wm.workflow, "patched", original)
    await Replayer(workflows=[wm.EpicWorkflow],
                   workflow_runner=UnsandboxedWorkflowRunner()).replay_workflow(history)


def test_new_fields_round_trip_and_old_payloads_keep_defaults():
    snapshot, _ = read_queue(disabled("changed"))
    assert decode_as(payload_of(snapshot), PrSnapshot) == snapshot
    old = decode_as(payload_missing(snapshot, "in_merge_queue", "queue_entry_state", "queue_removals"), PrSnapshot)
    assert old.in_merge_queue is None and old.queue_entry_state is None and old.queue_removals == ()
    landing = replace(LANDING, rearmed_once=True)
    assert decode_as(payload_of(landing), Landing) == landing
    assert decode_as(payload_missing(landing, "rearmed_once"), Landing).rearmed_once is False
    outcome = ObservedOutcome(AT, QueueOutcome.CHECKS_FAILED, detail="queue removed this PR: failed_checks")
    assert decode_as(payload_of(outcome), ObservedOutcome) == outcome
    assert decode_as(payload_missing(outcome, "detail"), ObservedOutcome).detail == ""
    assert len(QueueOutcome) == 5


QUEUED_PATCH = "queued-checks-defer-to-the-queue-v1"


def queued_red():
    """A PR riding the merge queue whose own `test` check went red."""
    snapshot, _ = read_queue(queued=True)
    assert snapshot.in_merge_queue is True
    return replace(snapshot, observed_at=AT, failing_required_checks=("test",),
                   required_check_failures=(RequiredCheckFailure("test", "FAILURE"),))


async def test_a_queued_pr_with_a_red_check_rides_to_its_merge(env):
    """The queue merged it, so no recovery ran, no second PR request, no page."""
    world = PollingWorld({"us1": [passing()]}, client=env.client,
                         poll_answers={"us1": [queued_red(), merged_snapshot()]})
    status = await bounded(run_epic(env, world, graph=one_node(), landing_config=CONFIG))
    node = status.nodes["us1"]
    assert node.state == NodeState.MERGED
    assert [o.outcome for o in node.landing_history] == [QueueOutcome.MERGED]
    assert node.recovery_cycles == 0 and not world.sync_requests
    assert len(world.enqueue_requests) == 1 and not world.escalation_requests


async def test_a_queued_pr_the_queue_then_ejects_recovers_as_before(env):
    """The deferral costs nothing when the red was real: the ejection says so."""
    world = PollingWorld({"us1": [passing(), passing()]}, client=env.client,
                         poll_answers={"us1": [
                             # The ejection stands until the PR is offered again: the
                             # ride reads it, then the recovery before and after its attempt.
                             queued_red(), *[world_snapshot(removal("failed_checks"))] * 3,
                             merged_snapshot()]})
    status = await bounded(run_epic(env, world, graph=one_node(), landing_config=CONFIG))
    node = status.nodes["us1"]
    assert [o.outcome for o in node.landing_history] == [
        QueueOutcome.CHECKS_FAILED, QueueOutcome.MERGED]
    assert node.landing_history[0].detail == "queue removed this PR: failed_checks"
    assert node.state == NodeState.MERGED and node.recovery_cycles == 1


@pytest.mark.parametrize("patched", [True, False])
async def test_queued_red_histories_replay_on_both_sides_of_the_patch(env, monkeypatch, patched):
    original = wm.workflow.patched
    if not patched:
        monkeypatch.setattr(wm.workflow, "patched",
                            lambda name: False if name == QUEUED_PATCH else original(name))
    # Read as a rejection, the red stands until the PR is offered again.
    world = (PollingWorld if patched else PerOffer)(
        {"us1": [passing(), passing()]}, client=env.client,
        poll_answers={"us1": [queued_red(), merged_snapshot()]})
    status = await bounded(run_epic(env, world, graph=one_node(), landing_config=CONFIG))
    # Before the change this shape was a rejection and spent a recovery cycle.
    assert status.nodes["us1"].recovery_cycles == (0 if patched else 1)
    history = await world.handle.fetch_history()
    monkeypatch.setattr(wm.workflow, "patched", original)
    await Replayer(workflows=[wm.EpicWorkflow],
                   workflow_runner=UnsandboxedWorkflowRunner()).replay_workflow(history)
