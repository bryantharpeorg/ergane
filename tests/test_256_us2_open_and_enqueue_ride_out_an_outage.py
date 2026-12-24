"""256-US2: opening and unconfirmed enqueues share the forge outage bound."""
from __future__ import annotations

import asyncio
import re
from dataclasses import replace
from datetime import datetime

import pytest
from temporalio import activity
from temporalio.exceptions import ApplicationError

from factory.activities.merge_activities import (
    LANDING_PUSH_REFUSED, LANDING_REF_CONFLICT, EnqueueLandingInput,
    EnqueueResult, OpenLandingPrInput, PollLandingInput,
)
from factory.mergequeue.models import LandingConfig, LandingState, PrSnapshot, QueueOutcome
from factory.verify.models import VerificationConfig
from factory.workgraph.workflow import EpicWorkflow
from factory.workgraph.models import NodeState
from tests.test_interpreter import (
    ScriptedWorld, _node_of_pr, checks_failed_snapshot, env, merged_snapshot,
    one_node, passing, pending_snapshot, run_epic,
)
from tests.test_landing_poller_failure_is_visible import _activity_name, node_line

CONNECTION = "error connecting to api.github.com: connection refused (scripted)"
LATEST = CONNECTION + "\nlast request"
SMALL = LandingConfig(poll_interval_s=1, forge_unavailable_after_s=5)
MOVED = "5" * 40
#: A history from before the markers here cannot hold this later one either.
SETTLED = "a-stopped-landing-is-settled-v1"


def failure(reason=CONNECTION, *, kind="GH_REFUSED", non_retryable=False):
    return ApplicationError(reason, type=kind, non_retryable=non_retryable)


class OutageWorld(ScriptedWorld):
    """Only the three landing activities differ from the interpreter's world.

    Each node's script repeats its last answer. Open can fail *after* the PR
    exists, modelling an unacknowledged forge response. The inherited activity
    reuses the branch's PR identity; every attempt and its result is retained.
    Status is queried inside these activities while failures are still ongoing.
    """

    def __init__(self, *args, opens=None, enqueues=None, polls=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.answers = {"open": opens or {}, "enqueue": enqueues or {}, "poll": polls or {}}
        self.events = []
        self.open_results = []
        self.views = []

    def answer(self, seam, node, default=None):
        answers = self.answers[seam].get(node)
        if not answers:
            return default
        return answers.pop(0) if len(answers) > 1 else answers[0]

    async def observe(self):
        self.views.append(await self.handle.query(EpicWorkflow.epic_status))

    def activities(self):
        inherited = super().activities()
        names = {"open_landing_pr", "enqueue_landing", "poll_landing"}
        real = {_activity_name(fn): fn for fn in inherited}
        world = self

        @activity.defn(name="open_landing_pr")
        async def open_(request: OpenLandingPrInput) -> object:
            await world.observe()
            result = await real["open_landing_pr"](request)
            world.open_results.append((request.branch, result.number))
            answer = world.answer("open", request.node_id)
            world.events.append(("open", request.node_id, activity.info().scheduled_time))
            if isinstance(answer, ApplicationError):
                raise answer
            return result

        @activity.defn(name="enqueue_landing")
        async def enqueue_(request: EnqueueLandingInput) -> EnqueueResult:
            await world.observe()
            node = _node_of_pr(request.pr_number)
            world._log("enqueue_landing", node)
            world.enqueue_requests.append(request)
            answer = world.answer("enqueue", node)
            world.events.append(("enqueue", node, answer))
            return EnqueueResult(rejected=answer is not None, reason=answer or "")

        @activity.defn(name="poll_landing")
        async def poll_(request: PollLandingInput) -> PrSnapshot:
            await world.observe()
            node = _node_of_pr(request.pr_number)
            world._log("poll_landing", node)
            world.poll_requests.append(request)
            answer = world.answer("poll", node, merged_snapshot())
            world.events.append(("poll", node, answer))
            if isinstance(answer, ApplicationError):
                raise answer
            world._observed_outcomes.append(answer)
            return answer

        return [fn for fn in inherited if _activity_name(fn) not in names] + [open_, enqueue_, poll_]


def world_for(env, *, seam, requeue=False, forever=False, press=None):
    initial = [None] if requeue else []
    opens = enqueues = None
    if seam == "open":
        opens = {"us1": initial + [failure()] * 3 + ([failure(LATEST)] if forever else [None])}
    else:
        enqueues = {"us1": initial + ([LATEST] if forever else [CONNECTION, LATEST, None])}
    polls = ([replace(checks_failed_snapshot(), base_sha=MOVED)] if requeue else [])
    # GitHub also clears this flag for a queued PR; its absence cannot settle
    # whether the refused request reached the queue (plan trap 14).
    pending = replace(pending_snapshot(), auto_merge_requested=False)
    polls += [pending] if forever else [pending] * 3 + [merged_snapshot()]
    world = OutageWorld(
        {"us1": [passing()]}, client=env.client, opens=opens, enqueues=enqueues,
        polls={"us1": polls}, press=press,
    )
    if requeue:
        world.script_sync("us1", clean=True, base_ref=MOVED)
    return world


async def run(env, world, config=SMALL):
    status = await asyncio.wait_for(run_epic(
        env, world, graph=one_node(), landing_config=config,
        config=VerificationConfig(escalation_timeout_s=7),
    ), timeout=60)
    print(node_line(status))
    print(f"requests: open={len(world.landing_requests)} enqueue={len(world.enqueue_requests)} "
          f"poll={len(world.poll_requests)} pages={len(world.escalation_requests)}")
    return status


def assert_no_dequeue(node):
    assert QueueOutcome.DEQUEUED_BY_HUMAN not in [o.outcome for o in node.landing_history]


def assert_window(world, reason):
    views = [s for s in world.views if s.nodes["us1"].forge_unavailable_since]
    assert views, "no status reading exposed the ongoing forge outage"
    assert len({s.nodes["us1"].forge_unavailable_since for s in views}) == 1
    line = node_line(views[-1])
    assert "forge unavailable since " in line
    assert reason.replace("\n", " ") in line
    assert "\n" not in line
    print(line)


@pytest.mark.parametrize("requeue", [False, True], ids=["first", "requeue"])
async def test_open_retries_the_same_branch_pr_then_merges(env, requeue):
    world = world_for(env, seam="open", requeue=requeue)
    status = await run(env, world)
    node = status.nodes["us1"]
    assert node.state == NodeState.MERGED
    assert len(world.landing_requests) == (5 if requeue else 4)
    assert len({branch for branch, number in world.open_results}) == 1
    assert {number for branch, number in world.open_results} == {world._pr_number_for("us1")}
    assert len(world.enqueue_requests) == (2 if requeue else 1)
    assert not world.escalation_requests
    assert node.forge_unavailable_since is node.forge_unavailable_reason is None
    assert_window(world, CONNECTION)
    retry = next(view.nodes["us1"] for view in world.views
                 if view.nodes["us1"].forge_unavailable_since)
    since = datetime.fromisoformat(retry.forge_unavailable_since.replace("Z", "+00:00"))
    opens = [event for event in world.events if event[0] == "open"]
    assert (opens[-1][2] - since).total_seconds() >= SMALL.poll_interval_s
    assert_no_dequeue(node)
    print(f"open results: {world.open_results}")
    print(node_line(status))


@pytest.mark.parametrize("requeue", [False, True], ids=["first", "requeue"])
async def test_rejected_enqueue_retries_after_reads_without_spending_recovery(env, requeue):
    world = world_for(env, seam="enqueue", requeue=requeue)
    status = await run(env, world)
    node = status.nodes["us1"]
    assert node.state == NodeState.MERGED
    assert node.landing_state == LandingState.MERGED
    assert len(world.enqueue_requests) == (4 if requeue else 3)
    assert len(world.landing_requests) == (2 if requeue else 1)
    assert node.free_rebases == int(requeue)
    assert node.recovery_cycles == 0
    assert not world.escalation_requests
    assert_window(world, LATEST)
    assert_no_dequeue(node)
    assert node.forge_unavailable_since is node.forge_unavailable_reason is None
    events = [event[0] for event in world.events]
    for index, event in enumerate(world.events):
        if event[0] == "enqueue" and index and world.events[index - 1][0] != "open":
            assert events[index - 1] == "poll", "each retry must first observe the PR"
    print(node_line(status))


@pytest.mark.parametrize("requeue", [False, True], ids=["first", "requeue"])
async def test_merged_read_ends_an_unconfirmed_enqueue_without_another_request(env, requeue):
    world = world_for(env, seam="enqueue", requeue=requeue, forever=True)
    world.answers["poll"]["us1"] = (
        # Read by the ride, then by the recovery before it rebases.
        [replace(checks_failed_snapshot(), base_sha=MOVED)] * 2 if requeue else []
    ) + [merged_snapshot()]
    status = await run(env, world)
    assert status.nodes["us1"].state == NodeState.MERGED
    assert len(world.enqueue_requests) == (2 if requeue else 1)
    assert world.events[-1][0] == "poll"
    assert world.events[-1][2].state == "MERGED"
    assert not world.escalation_requests
    assert_no_dequeue(status.nodes["us1"])


@pytest.mark.parametrize("seam", ["open", "enqueue"])
@pytest.mark.parametrize("requeue", [False, True], ids=["first", "requeue"])
async def test_bound_pages_once_and_expiry_keeps_the_forge_reason(env, seam, requeue):
    world = world_for(env, seam=seam, requeue=requeue, forever=True)
    status = await run(env, world)
    [page] = world.escalation_requests
    reason = LATEST
    assert page.node_id == "us1"
    assert reason in page.history_summary
    span = int(re.search(r"for (\d+)s since", page.history_summary)[1])
    assert SMALL.forge_unavailable_after_s <= span < SMALL.forge_unavailable_after_s + 5
    assert page.timeout_s == 7
    assert [str(c) for c in page.choices] == ["RETRY", "KILL", "PAUSE_EPIC", "KILL_EPIC"]
    node = status.nodes["us1"]
    assert node.state == NodeState.KILLED
    assert node.terminal_reason == page.history_summary
    assert world.expirations == world.escalation_ids
    assert len(world.removals) == len(world.archive_requests) == 1
    assert_no_dequeue(node)
    # Activity-side queries precede that activity's failure being handled. If
    # this call crosses the bound, there is no next call to query its updated
    # reason; the page and final query must expose that latest failure instead.
    assert_window(world, CONNECTION if seam == "open" else reason)
    assert node.forge_unavailable_reason.endswith(reason)
    assert reason.replace("\n", " ") in node_line(status)
    print(f"page: {page.history_summary}")
    print(node_line(status))


@pytest.mark.parametrize("kind", [LANDING_REF_CONFLICT, LANDING_PUSH_REFUSED])
async def test_deterministic_push_refusals_keep_their_routes(env, kind):
    reason = "stale origin ref (scripted)" if kind == LANDING_REF_CONFLICT else "worktree belongs to another repository (scripted)"
    world = OutageWorld(
        {"us1": [passing()]}, client=env.client, press="KILL",
        opens={"us1": [failure(reason, kind=kind, non_retryable=True)]},
    )
    status = await run(env, world)
    assert status.nodes["us1"].state == NodeState.KILLED
    assert len(world.landing_requests) == 1
    assert not world.enqueue_requests
    assert status.nodes["us1"].forge_unavailable_since is None
    assert reason in status.nodes["us1"].terminal_reason
    if kind == LANDING_REF_CONFLICT:
        [page] = world.escalation_requests
        assert reason in page.history_summary
        assert world.calls.count("ref_conflict_facts") == 1
    else:
        assert not world.escalation_requests


@pytest.mark.parametrize("seam", ["open", "enqueue"])
async def test_retry_grants_a_new_window_in_place(env, seam):
    # The outage outlasts the page: rounds keep failing after the RETRY, past the
    # original bound but inside a fresh one, so a RETRY that left the old start
    # instant in place would page again.
    #
    # Real time spent in activities adds to the skipped clock, so no round may
    # fall near the bound; SMALL leaves about 1 s, which a loaded host spends.
    world = world_for(env, seam=seam, press="RETRY")
    if seam == "open":
        # Three attempts and about 3 s of backoff to a round: failures near 0, 63
        # and 126 s, which pages, then one 63 s into the new window.
        world.answers["open"]["us1"] = [failure()] * 12 + [None]
        bound = 100
    else:
        # One attempt to a round: failures every 60 s to 300 s, which pages, then
        # two more, the last of them 120 s into the new window.
        world.answers["enqueue"]["us1"] = [CONNECTION] * 8 + [None]
        world.answers["poll"]["us1"] = [pending_snapshot()] * 9 + [merged_snapshot()]
        bound = 280
    status = await run(
        env, world, replace(SMALL, poll_interval_s=60, forge_unavailable_after_s=bound)
    )
    assert status.nodes["us1"].state == NodeState.MERGED
    assert status.nodes["us1"].recovery_cycles == 0
    assert len(world.escalation_requests) == 1
    assert len(world.landing_requests) == (13 if seam == "open" else 1)
    assert len(world.enqueue_requests) == (1 if seam == "open" else 9)
    assert len({number for branch, number in world.open_results}) == 1
    assert_no_dequeue(status.nodes["us1"])


@pytest.mark.parametrize("seam", ["open", "enqueue"])
@pytest.mark.parametrize("requeue", [False, True], ids=["first", "requeue"])
async def test_open_and_enqueue_histories_replay_on_both_sides_of_patch(env, monkeypatch, seam, requeue):
    from temporalio import workflow
    from temporalio.worker import Replayer, UnsandboxedWorkflowRunner

    patched = workflow.patched
    for legacy in (False, True):
        if legacy:
            monkeypatch.setattr(workflow, "patched", lambda name: (
                False if name in ("forge-failure-is-unknown", SETTLED) else patched(name)
            ))
        world = world_for(env, seam=seam, requeue=requeue, forever=legacy)
        status = await run(env, world)
        assert status.nodes["us1"].state == (NodeState.KILLED if legacy else NodeState.MERGED)
        history = await world.handle.fetch_history()
        monkeypatch.setattr(workflow, "patched", patched)
        await Replayer(
            workflows=[EpicWorkflow], workflow_runner=UnsandboxedWorkflowRunner(),
        ).replay_workflow(history)
        print(f"replayed {seam} {'requeue' if requeue else 'first'} "
              f"{'legacy' if legacy else 'recovered'} history")


async def test_failed_read_during_unconfirmed_enqueue_never_sends_a_blind_retry(env):
    world = OutageWorld(
        {"us1": [passing()]}, client=env.client,
        enqueues={"us1": [CONNECTION, None]},
        polls={"us1": [failure()] * 3 + [pending_snapshot(), merged_snapshot()]},
    )
    # The bound is not under test here, and real time spent in activities adds
    # to the skipped clock: under hosted load three failed reads crossed SMALL's
    # 5 s, paged, and the unanswered page killed the node.
    status = await run(env, world, replace(SMALL, forge_unavailable_after_s=60))
    assert status.nodes["us1"].state == NodeState.MERGED
    assert len(world.landing_requests) == 1
    assert len(world.enqueue_requests) == 2
    assert [event[0] for event in world.events] == [
        "open", "enqueue", "poll", "poll", "poll", "poll", "enqueue", "poll",
    ]
    assert_window(world, CONNECTION)
    assert not world.escalation_requests
    assert_no_dequeue(status.nodes["us1"])


@pytest.mark.parametrize("seam", ["open", "enqueue"])
async def test_us1_histories_with_the_shared_patch_already_recorded_replay(env, monkeypatch, seam):
    """US1 could ride out a failed read before its old requeue failure route.

    The shared marker is already present in that history, so it alone cannot
    distinguish a US1 requeue from the new US2 retry commands.
    """
    from temporalio import workflow
    from temporalio.worker import Replayer, UnsandboxedWorkflowRunner

    patched = workflow.patched
    shared_calls = 0

    def us1_only(name):
        nonlocal shared_calls
        if name in ("forge-open-enqueue-failure-is-unknown", SETTLED):
            return False
        if name == "forge-failure-is-unknown":
            shared_calls += 1
            if shared_calls > 1:
                return False  # US1 had no patch check at the open/enqueue seam.
        return patched(name)

    world = world_for(env, seam=seam, requeue=True, forever=True)
    world.answers["poll"]["us1"][0:0] = [failure()] * 3
    monkeypatch.setattr(workflow, "patched", us1_only)
    status = await run(env, world)
    assert status.nodes["us1"].state == NodeState.KILLED
    assert shared_calls >= 2
    history = await world.handle.fetch_history()
    monkeypatch.setattr(workflow, "patched", patched)
    await Replayer(
        workflows=[EpicWorkflow], workflow_runner=UnsandboxedWorkflowRunner(),
    ).replay_workflow(history)
    print(f"replayed US1 history with prior shared marker and {seam} requeue failure")
