"""256-US1: failed forge reads preserve verified work and replay safely."""
from __future__ import annotations

import asyncio
import re
from dataclasses import replace

import pytest
from temporalio import activity
from temporalio.worker import Replayer, UnsandboxedWorkflowRunner

from factory.activities.merge_activities import PollLandingInput
from factory.activities.notify_activities import SendEscalationInput, SentEscalation
from factory.cli.landing import landing_config_from_args
from factory.mergequeue.models import (
    LandingConfig, LandingState, PrSnapshot, QueueOutcome, RequiredCheckFailure,
)
from factory.verify.models import VerificationConfig
from factory.workgraph import workflow as wm
from factory.workgraph.models import EpicState, NodeState
from tests.test_interpreter import (
    KILL_SIGNAL, env, make_graph, make_node, merged_snapshot, one_node, passing,
    pending_snapshot, run_epic, start_epic, wait_for_status,
)
from tests.test_landing_dials_reach_the_epic import _build_start_parser
from tests.test_landing_poller_failure_is_visible import (
    PollingWorld, _Refuse, _activity_name, bounded, node_line,
)

CONNECTION = "error connecting to api.github.com: connection refused (scripted)"
UNAVAILABLE = _Refuse(CONNECTION)


def two_nodes():
    return make_graph([
        make_node("us1", "US1"),
        make_node("us2", "US2", depends_on_merged=["us1"]),
    ])


async def test_a_merge_during_an_outage_unlocks_its_dependent_once(env):
    script = PollingWorld(
        {"us1": [passing()], "us2": [passing()]}, client=env.client,
        poll_answers={"us1": [UNAVAILABLE] * 3 + [merged_snapshot()]},
    )
    status = await bounded(run_epic(
        env, script, graph=two_nodes(),
        landing_config=LandingConfig(poll_interval_s=1),
    ))
    print(f"us1 reads: {script.attempts_for('us1')}")
    print(node_line(status, "us1"))
    print(node_line(status, "us2"))
    assert status.nodes["us1"].state == NodeState.MERGED
    assert status.nodes["us1"].landing_state == LandingState.MERGED
    assert status.nodes["us2"].state == NodeState.MERGED
    assert script.dispatched == ["us1", "us2"]
    assert script.attempts_for("us1") == 4
    assert not script.escalation_requests
    assert [r.node_id for r in script.landing_requests].count("us1") == 1
    assert len([r for r in script.enqueue_requests
                if r.pr_number == script._pr_number_for("us1")]) == 1


PATCH = "forge-failure-is-unknown"
SMALL = LandingConfig(poll_interval_s=1, forge_unavailable_after_s=5)


class ObservedWorld(PollingWorld):
    def __init__(self, *args, recover_on_page=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.readings = []
        self.page_readings = []
        self.recover_on_page = recover_on_page

    def activities(self):
        inherited = super().activities()
        poll = next(fn for fn in inherited if _activity_name(fn) == "poll_landing")
        send = next(fn for fn in inherited if _activity_name(fn) == "send_escalation")
        world = self

        @activity.defn(name="poll_landing")
        async def observe_poll(request: PollLandingInput) -> PrSnapshot:
            world.readings.append(await world.handle.query(wm.EpicWorkflow.epic_status))
            return await poll(request)

        @activity.defn(name="send_escalation")
        async def observe_page(request: SendEscalationInput) -> SentEscalation:
            world.page_readings.append(
                await world.handle.query(wm.EpicWorkflow.epic_status)
            )
            if world.recover_on_page:
                world.poll_answers[request.node_id] = [merged_snapshot()]
            return await send(request)

        return [fn for fn in inherited if _activity_name(fn) not in
                {"poll_landing", "send_escalation"}] + [observe_poll, observe_page]


def assert_no_dequeue(node):
    assert QueueOutcome.DEQUEUED_BY_HUMAN not in [o.outcome for o in node.landing_history]


def page_span(page):
    return int(re.search(r"for (\d+)s since", page.history_summary)[1])


def assert_one_page(script, config):
    [page] = script.escalation_requests
    assert page.node_id == "us1"
    assert f"PR #{script._pr_number_for('us1')}" in page.history_summary
    assert CONNECTION in page.history_summary
    assert config.forge_unavailable_after_s <= page_span(page)
    # The bound is observed on the next poll, including that call's retry budget.
    assert page_span(page) < config.forge_unavailable_after_s + config.poll_interval_s + 5
    assert [str(choice) for choice in page.choices] == [
        "RETRY", "KILL", "PAUSE_EPIC", "KILL_EPIC",
    ]
    assert page.timeout_s == 7, "use the epic's escalation timeout, not a literal"
    reading = script.page_readings[0].nodes["us1"]
    assert reading.state == NodeState.ENQUEUED
    assert reading.landing_state == LandingState.ENQUEUED
    assert reading.terminal_reason == page.history_summary
    print(f"page: {page.history_summary}")
    print(f"choices: {', '.join(str(c) for c in page.choices)}; timeout_s={page.timeout_s}")
    print(node_line(script.page_readings[0]))
    return page


async def test_status_shows_the_continuous_window_and_latest_reason_then_clears(env):
    latest = CONNECTION + "\nlast observation"
    script = ObservedWorld(
        {"us1": [passing()]}, client=env.client,
        poll_answers={"us1": [UNAVAILABLE] * 3 + [_Refuse(latest)] * 3 + [merged_snapshot()]},
    )
    status = await bounded(run_epic(
        env, script, graph=one_node(),
        landing_config=replace(SMALL, forge_unavailable_after_s=100),
    ))
    unavailable = [s for s in script.readings if s.nodes['us1'].forge_unavailable_since]
    assert len(unavailable) == 4
    assert len({s.nodes['us1'].forge_unavailable_since for s in unavailable}) == 1
    for reading in unavailable:
        node = reading.nodes["us1"]
        assert node.state == NodeState.ENQUEUED
        assert node.landing_state == LandingState.ENQUEUED
        assert not node.landing_history, "failed reads are not queue outcomes"
        assert node.terminal_reason is None
        line = node_line(reading)
        assert f"forge unavailable since {node.forge_unavailable_since}: " in line
        assert CONNECTION in line
    assert unavailable[-1].nodes["us1"].forge_unavailable_reason == latest
    assert "last observation" in node_line(unavailable[-1])
    assert "\n" not in node_line(unavailable[-1])
    print(node_line(unavailable[-1]))
    node = status.nodes["us1"]
    assert node.state == NodeState.MERGED
    assert node.forge_unavailable_since is None
    assert node.forge_unavailable_reason is None
    assert "forge unavailable since" not in node_line(status)
    assert not script.escalation_requests
    print(node_line(status))


async def test_a_successful_pending_read_breaks_the_continuous_outage(env):
    script = ObservedWorld(
        {"us1": [passing()]}, client=env.client,
        poll_answers={"us1": [UNAVAILABLE] * 3 + [pending_snapshot()]
                      + [UNAVAILABLE] * 3 + [merged_snapshot()]},
    )
    status = await bounded(run_epic(
        env, script, graph=one_node(), landing_config=SMALL,
    ))
    first = script.readings[3].nodes["us1"]
    assert first.forge_unavailable_since is not None
    for reading in script.readings[4:7]:
        assert reading.nodes["us1"].forge_unavailable_since is None
        assert reading.nodes["us1"].forge_unavailable_reason is None
    second = script.readings[7].nodes["us1"]
    assert second.forge_unavailable_since is not None
    assert second.forge_unavailable_since != first.forge_unavailable_since
    assert status.nodes["us1"].state == NodeState.MERGED
    assert status.nodes["us1"].forge_unavailable_since is None
    assert status.nodes["us1"].forge_unavailable_reason is None
    assert not script.escalation_requests
    assert len(script.landing_requests) == len(script.enqueue_requests) == 1


@pytest.mark.parametrize("press,delivered", [("KILL", True), (None, True), ("KILL", False)])
async def test_an_outage_past_the_bound_pages_once_and_ends_with_its_reason(env, press, delivered):
    script = ObservedWorld(
        {"us1": [passing()], "us2": [passing()]}, client=env.client,
        poll_answers={"us1": [UNAVAILABLE]}, press=press, delivered=delivered,
    )
    args = _build_start_parser().parse_args([
        "build", "start", "scripted.json", "--forge-unavailable-after-s", "5",
        "--landing-poll-interval-s", "1",
    ])
    config = landing_config_from_args(args)
    status = await bounded(run_epic(
        env, script, graph=two_nodes(), landing_config=config,
        config=VerificationConfig(escalation_timeout_s=7),
    ))
    page = assert_one_page(script, config)
    node = status.nodes["us1"]
    assert status.epic_state == EpicState.COMPLETED
    assert node.state == NodeState.KILLED
    assert node.landing_state == LandingState.KILLED
    assert node.terminal_reason == page.history_summary
    assert_no_dequeue(node)
    assert status.nodes["us2"].state == NodeState.KILLED
    assert status.nodes["us2"].attempt == 0
    assert status.nodes["us2"].terminal_reason == "not dispatched: us1 did not merge"
    assert script.dispatched == ["us1"]
    assert len(script.landing_requests) == len(script.enqueue_requests) == 1
    assert len(script.removals) == len(script.archive_requests) == 1
    # Killed, not merged: the archive activity beside it clears this branch.
    assert script.removals[0].retire_branch is False
    assert script.expirations == (script.escalation_ids if press is None or not delivered else [])
    print(node_line(status))
    print(node_line(status, "us2"))


async def test_retry_keeps_the_same_pr_and_enqueue_then_observes_the_merge(env):
    script = ObservedWorld(
        {"us1": [passing()], "us2": [passing()]}, client=env.client,
        poll_answers={"us1": [UNAVAILABLE]}, press="RETRY", recover_on_page=True,
    )
    status = await bounded(run_epic(
        env, script, graph=two_nodes(), landing_config=SMALL,
        config=VerificationConfig(escalation_timeout_s=7),
    ))
    page = assert_one_page(script, SMALL)
    assert script.dispatched == ["us1", "us2"]
    assert status.nodes["us1"].state == status.nodes["us2"].state == NodeState.MERGED
    assert status.nodes["us1"].terminal_reason == page.history_summary
    assert status.nodes["us1"].recovery_cycles == 0
    assert len(script.landing_requests) == len(script.enqueue_requests) == 2
    assert not script.sync_requests
    assert_no_dequeue(status.nodes["us1"])
    after_page = script.readings[-2].nodes['us1']
    assert after_page.forge_unavailable_since != script.page_readings[0].nodes['us1'].forge_unavailable_since
    assert status.nodes["us1"].forge_unavailable_since is None
    assert status.nodes["us1"].forge_unavailable_reason is None


async def test_retry_restarts_the_bound_without_resending_work(env):
    # The second window lasts beyond the original bound but below a fresh one.
    # A code path that keeps the old start instant would page a second time.
    #
    # Real time spent in activities adds to the skipped clock, so no round may
    # fall near the bound. A failed poll costs about 3 s of backoff, which puts
    # the rounds near 0, 63 and 126 s, and the third one pages. RETRY restarts
    # the clock and the fourth round reads about 63 s. SMALL leaves 1 s there,
    # and a loaded host that spent it paged a second time.
    config = replace(SMALL, poll_interval_s=60, forge_unavailable_after_s=100)
    script = ObservedWorld(
        {"us1": [passing()]}, client=env.client, press="RETRY",
        poll_answers={"us1": [UNAVAILABLE] * 12 + [merged_snapshot()]},
    )
    status = await bounded(run_epic(
        env, script, graph=one_node(), landing_config=config,
        config=VerificationConfig(escalation_timeout_s=7),
    ))
    assert_one_page(script, config)
    assert status.nodes['us1'].state == NodeState.MERGED
    assert script.attempts_for('us1') == 13
    assert len(script.landing_requests) == len(script.enqueue_requests) == 1


async def test_the_default_bound_is_reached_at_1800_workflow_seconds(env):
    config = LandingConfig()  # Deliberately exercise the real 1800s/60s defaults.
    script = ObservedWorld(
        {"us1": [passing()]}, client=env.client,
        poll_answers={"us1": [UNAVAILABLE]}, press="KILL",
    )
    status = await bounded(run_epic(
        env, script, graph=one_node(), landing_config=config,
        config=VerificationConfig(escalation_timeout_s=7),
    ))
    assert config.forge_unavailable_after_s == 1800
    assert_one_page(script, config)
    assert status.nodes["us1"].state == NodeState.KILLED
    assert script.attempts_for("us1") >= 30 * wm._RETRIES.maximum_attempts


async def test_kill_epic_finishes_this_rides_teardown_before_cancelling_rides(env, monkeypatch):
    real_finalize = wm.EpicWorkflow._finalize_node_packet

    async def slow_finalize(self, graph, node_id, record, *, outcome):
        if outcome == "killed":
            # Packet publication can yield. Do not expose a terminal landing
            # and let the scheduler return before this ride finishes teardown.
            await wm.workflow.sleep(1)
        await real_finalize(self, graph, node_id, record, outcome=outcome)

    monkeypatch.setattr(wm.EpicWorkflow, '_finalize_node_packet', slow_finalize)
    script = ObservedWorld(
        {"us1": [passing()], "us2": [passing()]}, client=env.client,
        poll_answers={"us1": [UNAVAILABLE]}, press="KILL_EPIC",
    )
    status = await bounded(run_epic(
        env, script, graph=two_nodes(), landing_config=SMALL,
        config=VerificationConfig(escalation_timeout_s=7),
    ))
    assert_one_page(script, SMALL)
    assert status.epic_state == EpicState.KILLED
    assert status.nodes['us1'].state == NodeState.KILLED
    assert status.nodes['us1'].landing_state == LandingState.KILLED
    assert len(script.removals) == len(script.archive_requests) == 1
    assert script.dispatched == ['us1']
    assert len(script.disable_requests) == 1, "the page withdrew it; _kill_landings had nothing left"


async def test_pause_parks_without_locking_out_merge_gated_dependents(env):
    script = ObservedWorld(
        {"us1": [passing()], "us2": [passing()]}, client=env.client,
        poll_answers={"us1": [UNAVAILABLE]}, press="PAUSE_EPIC",
    )
    async with start_epic(
        env, script, graph=two_nodes(), landing_config=SMALL,
        config=VerificationConfig(escalation_timeout_s=7),
    ) as handle:
        # Awaiting the result enables time skipping until the pause is reached.
        result = asyncio.create_task(handle.result())
        try:
            status = await wait_for_status(
                handle, lambda s: s.epic_state == EpicState.PAUSED and
                s.nodes['us1'].state == NodeState.WAITING_OPERATOR,
                what="the forge page to park the landing",
            )
            assert_one_page(script, SMALL)
            assert status.nodes['us1'].landing_state == LandingState.KILLED
            assert status.nodes['us2'].state == NodeState.PENDING
            assert status.nodes['us2'].attempt == 0
            assert len(script.removals) == len(script.salvages) - 1 == 1
            await handle.signal(KILL_SIGNAL)
            await bounded(result)
        finally:
            result.cancel()


@pytest.mark.parametrize("resolution", ["STALE_BUTTON", "REQUEUE"])
async def test_unoffered_answers_are_refused_before_the_fail_safe(env, resolution):
    script = ObservedWorld(
        {"us1": [passing()]}, client=env.client,
        # A stale store result can bypass the child's signal-offer check.
        poll_answers={"us1": [UNAVAILABLE]}, expiry_state=resolution,
    )
    status = await bounded(run_epic(
        env, script, graph=one_node(), landing_config=SMALL,
        config=VerificationConfig(escalation_timeout_s=7),
    ))
    assert len(script.escalation_requests) == wm._REFUSALS_BEFORE_FAILSAFE
    assert status.nodes['us1'].state == NodeState.KILLED
    assert resolution in status.nodes['us1'].terminal_reason
    assert 'never offered' in status.nodes['us1'].terminal_reason
    assert len(script.enqueue_requests) == 1


async def test_required_check_observation_failure_is_unknown_but_execution_failure_is_terminal(env):
    unknown = _Refuse('GH_REFUSED: required check observation: partial GraphQL response')
    snapshot = replace(
        pending_snapshot(),
        required_check_failures=(RequiredCheckFailure('test', 'TIMED_OUT'),),
    )
    script = ObservedWorld(
        {"us1": [passing()]}, client=env.client,
        poll_answers={"us1": [unknown] * 3 + [snapshot]},
    )
    status = await bounded(run_epic(env, script, graph=one_node(), landing_config=SMALL))
    node = status.nodes['us1']
    assert script.attempts_for('us1') == 4
    assert script.readings[-1].nodes['us1'].state == NodeState.ENQUEUED
    assert 'required check observation' in node_line(script.readings[-1])
    assert node.state == NodeState.KILLED
    assert 'required check execution failed: test=TIMED_OUT' == node.terminal_reason
    assert not script.escalation_requests
    assert node.forge_unavailable_since is None
    assert node.forge_unavailable_reason is None
    assert_no_dequeue(node)


async def test_one_failed_attempt_leaves_no_unavailable_note_or_page(env):
    script = ObservedWorld(
        {'us1': [passing()]}, client=env.client,
        poll_answers={'us1': [UNAVAILABLE, merged_snapshot()]},
    )
    status = await bounded(run_epic(env, script, graph=one_node(), landing_config=SMALL))
    assert script.attempts_for('us1') == 2
    assert status.nodes['us1'].state == NodeState.MERGED
    assert status.nodes['us1'].terminal_reason is None
    assert not script.escalation_requests
    for reading in script.readings + [status]:
        assert reading.nodes['us1'].forge_unavailable_since is None
        assert reading.nodes['us1'].forge_unavailable_reason is None
        assert 'forge unavailable' not in node_line(reading)


@pytest.mark.parametrize('patched', [True, False], ids=['outage-recovered', 'pre-fix'])
async def test_outage_and_pre_change_histories_replay_without_nondeterminism(env, monkeypatch, patched):
    real_patched = wm.workflow.patched
    if not patched:
        monkeypatch.setattr(wm.workflow, 'patched',
                            lambda name: False if name == PATCH else real_patched(name))
    script = PollingWorld(
        {'us1': [passing()], 'us2': [passing()]}, client=env.client,
        poll_answers={'us1': [UNAVAILABLE] * 3 + [merged_snapshot()]},
    )
    status = await bounded(run_epic(env, script, graph=two_nodes(), landing_config=SMALL))
    history = await script.handle.fetch_history()
    assert status.nodes['us1'].state == (NodeState.MERGED if patched else NodeState.KILLED)
    assert script.attempts_for('us1') == (4 if patched else 3)
    assert script.dispatched == (['us1', 'us2'] if patched else ['us1'])
    monkeypatch.setattr(wm.workflow, 'patched', real_patched)
    await Replayer(workflows=[wm.EpicWorkflow],
                   workflow_runner=UnsandboxedWorkflowRunner()).replay_workflow(history)
    print(f"replayed {'recovered' if patched else 'pre-fix'} history without nondeterminism")
