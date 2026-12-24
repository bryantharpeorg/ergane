"""A landing that waits past its window is asked about, not thrown away.

`classify` has always said a stalled landing "is worth escalating". The ride did
something else: it removed the worktree, archived the branch, which closed the
pull request, and killed the node with no page. Two measured losses:

- 2026-12-05, plate-solver PR 531: every check green, `CLEAN`, armed, and never
  put in the queue by GitHub. After two hours the verified node was killed and
  the whole story rebuilt; queueing the same PR by hand landed it.
- PR 715 of this repository: the workflow file failed to start, so GitHub
  reported a failed run with no jobs and *no check*. The poll reads checks, so
  it saw nothing wrong until the window ran out. GitHub filed that run under
  `push` and named it by its file path, so the fixture here does too.

What is held here: the first shape is re-armed once without asking; anything
still stalled pages with `RETRY`; nothing is torn down before an answer; a
failed run that produced no check is named on the page; an ending answer still
leaves `STALLED` in the landing's history; and what the queue did while the page
was open still counts after `RETRY`.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from typing import Any

import pytest
from temporalio import activity
from temporalio.exceptions import ApplicationError
from temporalio.worker import Replayer, UnsandboxedWorkflowRunner

from factory.activities.merge_activities import (
    DisableAutoMergeInput, DisableResult, EnqueueLandingInput, FetchCheckFailureInput,
    PollLandingInput,
)
from factory.mergequeue.classify import QueueDecision, QueueSignal, classify
from factory.mergequeue.gh import GhClient
from factory.mergequeue.github_forge import GithubForge
from factory.mergequeue.models import (
    CheckFailure, Landing, LandingConfig, LandingState, PrSnapshot, QueueEvent, QueueOutcome,
)
from factory.notify.service import SIGNAL_NAME
from factory.workgraph import workflow as wm
from factory.workgraph.models import EpicState, NodeState
from tests.fake_gh import FakeGhResult
from tests.test_interpreter import (
    KILL_SIGNAL, EnqueueOutcome, env, make_graph, make_node, merged_snapshot,  # noqa: F401
    one_node, passing, pending_snapshot, run_epic, signal_parked, start_epic,
    wait_for, wait_for_status,
)
from tests.test_landing_poller_failure_is_visible import (
    PollingWorld, _activity_name, bounded,
)
from tests.test_temporal_payload_shape import decode_as, payload_missing, payload_of

PATCH = "stalled-landing-pages-v1"
#: Five polls long, and in minutes, so the real time an activity takes is no part of it.
WINDOW = LandingConfig(poll_interval_s=60, stall_after_s=300)
ALL_FOUR = ["RETRY", "KILL", "PAUSE_EPIC", "KILL_EPIC"]
TEARDOWN = {"remove_worktree", "archive_and_clear_remote_branch"}

#: The three standings a landing can wait out its window in.
ARMED = pending_snapshot()
QUEUED = replace(ARMED, auto_merge_requested=False, in_merge_queue=True,
                 queue_entry_state="AWAITING_CHECKS")
BLOCKED = replace(ARMED, merge_state_status="BLOCKED")

NEVER_STARTED = CheckFailure(
    name=".github/workflows/test.yml",
    url="https://github.com/acme/app/actions/runs/36517034165",
    log_tail="",
    note="the workflow run ended as failure with no jobs, so no check was reported",
)


class WaitingWorld(PollingWorld):
    """Each answer is dated by the (skipped) clock its poll was scheduled on."""

    def __init__(self, *args: Any, evidence_fails: bool = False, queued_meanwhile: bool = False,
                 **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.evidence_fails = evidence_fails
        self.queued_meanwhile = queued_meanwhile
        self._refused_enqueue: tuple[int, list[PrSnapshot]] | None = None

    def refuse_enqueue_number(self, number: int, *then: PrSnapshot) -> None:
        """Refuse the `number`th request to merge, and answer the next polls with `then`."""
        self._refused_enqueue = (number, list(then))

    def _next_answer(self, node_id: str) -> Any:
        answer = super()._next_answer(node_id)
        if not isinstance(answer, PrSnapshot):
            return answer
        now = activity.info().current_attempt_scheduled_time
        return replace(answer, observed_at=now.isoformat())

    def activities(self) -> list[Any]:
        inherited = {_activity_name(fn): fn for fn in super().activities()}
        world = self

        @activity.defn(name="fetch_check_failure")
        async def fetch(request: FetchCheckFailureInput) -> tuple[CheckFailure, ...]:
            if world.evidence_fails:
                raise ApplicationError("no reading (scripted)", non_retryable=True)
            return await inherited["fetch_check_failure"](request)

        @activity.defn(name="disable_auto_merge")
        async def disable(request: DisableAutoMergeInput) -> DisableResult:
            await inherited["disable_auto_merge"](request)
            return DisableResult(failed=False, reason="", still_queued=world.queued_meanwhile)

        @activity.defn(name="enqueue_landing")
        async def enqueue(request: EnqueueLandingInput) -> EnqueueOutcome:
            answered = await inherited["enqueue_landing"](request)
            number, then = world._refused_enqueue or (None, [])
            if len(world.enqueue_requests) == number:
                world.poll_answers["us1"] = then
                return EnqueueOutcome(rejected=True, reason="HTTP 502 (scripted)")
            return answered

        replaced = {"fetch_check_failure", "disable_auto_merge", "enqueue_landing"}
        return [fn for name, fn in inherited.items() if name not in replaced] + [
            fetch, disable, enqueue]


def world(env: Any, *answers: PrSnapshot, press: str | None = None, **kwargs: Any) -> WaitingWorld:
    return WaitingWorld({"us1": [passing()], "us2": [passing()]}, client=env.client,
                        press=press, poll_answers={"us1": list(answers)}, **kwargs)


async def replays(history: Any) -> None:
    await Replayer(workflows=[wm.EpicWorkflow],
                   workflow_runner=UnsandboxedWorkflowRunner()).replay_workflow(history)


def riding(script: WaitingWorld) -> list[str]:
    """What the landing did from its first poll on, polls left out."""
    calls = script.sequence("us1")
    return [call for call in calls[calls.index("poll_landing"):] if call != "poll_landing"]


# --- the automatic re-arm -----------------------------------------------------


async def test_an_armed_clean_pr_the_forge_never_queued_is_re_armed_once(env):
    script = world(env, *[ARMED] * 6, merged_snapshot())
    status = await bounded(run_epic(env, script, graph=one_node(), landing_config=WINDOW))

    assert riding(script)[:2] == ["disable_auto_merge", "enqueue_landing"]
    [asked] = script.disable_requests
    assert asked.unless_queued, "a repeated request must not take a queued PR out"
    assert len(script.enqueue_requests) == 2
    assert not script.escalation_requests
    node = status.nodes["us1"]
    assert node.state == NodeState.MERGED
    assert [o.outcome for o in node.landing_history] == [QueueOutcome.MERGED]


@pytest.mark.parametrize("patched", [True, False])
async def test_a_re_arm_the_forge_refused_once_is_sent_again(env, monkeypatch, patched):
    """The factory withdrew the request itself, so a poll that finds none is not
    the queue removing the pull request a second time."""
    original = wm.workflow.patched
    if not patched:
        monkeypatch.setattr(wm.workflow, "patched", lambda name: (
            False if name == "unconfirmed-rearm-is-resent-v1" else original(name)))
    unarmed = replace(ARMED, auto_merge_requested=False, in_merge_queue=False)
    script = world(env, ARMED, press="KILL")
    script.refuse_enqueue_number(2, unarmed, merged_snapshot())
    status = await bounded(run_epic(env, script, graph=one_node(), landing_config=WINDOW))

    if patched:
        assert riding(script)[:3] == ["disable_auto_merge", "enqueue_landing", "enqueue_landing"]
        assert not script.escalation_requests
        assert status.nodes["us1"].state == NodeState.MERGED
    else:
        assert "arm lost again" in script.escalation_requests[0].history_summary
    history = await script.handle.fetch_history()
    monkeypatch.setattr(wm.workflow, "patched", original)
    await replays(history)


async def test_a_pr_still_waiting_after_the_re_arm_pages_before_anything_is_removed(env):
    script = world(env, ARMED, press="KILL")
    await bounded(run_epic(env, script, graph=one_node(), landing_config=WINDOW))

    calls = riding(script)
    page = calls.index("send_escalation")
    assert calls[:page] == ["disable_auto_merge", "enqueue_landing"]
    assert not TEARDOWN & set(calls[:page])
    [request] = script.escalation_requests
    assert [str(choice) for choice in request.choices] == ALL_FOUR
    summary = request.history_summary
    assert f"PR #{script._pr_number_for('us1')}" in summary and "armed" in summary
    assert "CLEAN" in summary


async def test_a_pr_queued_just_before_the_re_arm_keeps_its_place(env):
    """The poll read it as armed. By the time the factory asked, it was queued."""
    script = world(env, *[ARMED] * 6, *[QUEUED] * 3, merged_snapshot(), queued_meanwhile=True)
    status = await bounded(run_epic(env, script, graph=one_node(), landing_config=WINDOW))
    assert len(script.disable_requests) == 1
    # Nothing is asked for twice, and the queue gets a window of its own.
    assert len(script.enqueue_requests) == 1 and not script.escalation_requests
    assert status.nodes["us1"].state == NodeState.MERGED


async def test_a_queued_pr_past_its_window_is_never_taken_out_by_the_factory(env):
    script = world(env, *[QUEUED] * 8, merged_snapshot(), press="RETRY")
    status = await bounded(run_epic(env, script, graph=one_node(), landing_config=WINDOW))

    assert not script.disable_requests and len(script.enqueue_requests) == 1
    [request] = script.escalation_requests
    assert "in the merge queue (AWAITING_CHECKS)" in request.history_summary
    assert status.nodes["us1"].state == NodeState.MERGED


# --- the answers --------------------------------------------------------------


async def test_retry_restarts_the_window_and_keeps_the_same_pull_request(env):
    script = world(env, BLOCKED, press="RETRY")
    async with start_epic(env, script, graph=one_node(), landing_config=WINDOW) as handle:
        result = asyncio.create_task(handle.result())
        try:
            await wait_for(lambda: len(script.escalation_requests) >= 2,
                           what="a second page, one window after the first")
            polls = script.attempts_for("us1")
        finally:
            script.poll_answers["us1"] = [merged_snapshot()]
            status = await bounded(result)

    # Two pages, a whole window of polls apart: RETRY did not page on every beat.
    assert polls >= 2 * WINDOW.stall_after_s / WINDOW.poll_interval_s
    assert len(script.landing_requests) == len(script.enqueue_requests) == 1
    node = status.nodes["us1"]
    assert node.state == NodeState.MERGED and node.recovery_cycles == 0
    assert QueueOutcome.STALLED not in [o.outcome for o in node.landing_history]


class RemovedUnderThePage(WaitingWorld):
    """The queue lets go of us1 while its stall page is open, then `RETRY` is pressed."""

    event = QueueEvent()
    removed_at: str | None = None
    pressed = False

    def _next_answer(self, node_id: str) -> Any:
        if len(self.enqueue_requests) >= 2:
            return merged_snapshot()
        now = activity.info().current_attempt_scheduled_time.isoformat()
        if not self.escalation_requests:
            return replace(QUEUED, observed_at=now)
        self.removed_at = self.removed_at or now
        return replace(
            QUEUED, observed_at=now, in_merge_queue=False, queue_entry_state=None,
            queue_removals=(replace(self.event, at=self.removed_at),))

    def activities(self) -> list[Any]:
        inherited = {_activity_name(fn): fn for fn in super().activities()}
        world, real = self, inherited.pop("poll_landing")

        @activity.defn(name="poll_landing")
        async def poll_landing(request: PollLandingInput) -> PrSnapshot:
            if world.removed_at is not None and not world.pressed:
                world.pressed = True
                page = world.env.client.get_workflow_handle(
                    world.escalation_requests[0].workflow_id)
                await page.signal(SIGNAL_NAME, args=[world.escalation_ids[0], "RETRY"])
            return await real(request)

        return [*inherited.values(), poll_landing]


async def removed(env: Any, event: QueueEvent) -> tuple[RemovedUnderThePage, Any]:
    script = RemovedUnderThePage(
        {"us1": [passing(), passing()]}, client=env.client, press=None)
    script.env, script.event = env, event
    status = await bounded(run_epic(env, script, graph=one_node(), landing_config=WINDOW))
    assert script.pressed and len(script.escalation_requests) == 1
    await replays(await script.handle.fetch_history())
    return script, status.nodes["us1"]


async def test_a_tree_the_queue_rejected_under_the_page_is_not_queued_again(env):
    script, node = await removed(
        env, QueueEvent(kind="RemovedFromMergeQueueEvent", reason="failed_checks"))
    assert node.landing_history[0].outcome == QueueOutcome.CHECKS_FAILED
    # A recovery comes between the rejection and the next offer.
    calls = riding(script)
    assert calls.index("sync_landing_branch") < calls.index("enqueue_landing")
    assert node.recovery_cycles == 1 and node.attempt == 2


async def test_a_person_who_dequeued_it_under_the_page_is_not_overruled(env):
    script, node = await removed(
        env, QueueEvent(kind="RemovedFromMergeQueueEvent", reason="manual"))
    assert len(script.enqueue_requests) == 1
    assert node.state == NodeState.KILLED
    assert [o.outcome for o in node.landing_history] == [QueueOutcome.DEQUEUED_BY_HUMAN]


async def test_a_pr_reopened_as_the_page_asked_is_requested_again(env):
    """Closing it dropped the merge request, so waiting alone would wait forever."""
    script, node = await removed(
        env, QueueEvent(kind="AutoMergeDisabledEvent", reason="closed", reason_code="closed"))
    assert node.state == NodeState.MERGED
    assert len(script.enqueue_requests) == 2 and not script.sync_requests


START, EARLIER, ANSWERED, LATER = (f"2026-10-15T0{hour}:00:00Z" for hour in range(4))


@pytest.mark.parametrize("code,at,answered,expected", [
    ("closed", EARLIER, ANSWERED, QueueSignal.ARM_LOST),
    # Nobody has answered for these, so they read as 258 reads them.
    ("closed", LATER, ANSWERED, None),
    ("closed", EARLIER, None, None),
    ("manually_disabled", EARLIER, ANSWERED, None),
])
def test_only_a_close_that_a_retry_answered_is_requested_again(code, at, answered, expected):
    snapshot = replace(
        ARMED, auto_merge_requested=False, in_merge_queue=False, observed_at=LATER,
        queue_removals=(QueueEvent("AutoMergeDisabledEvent", at, "words", code),))
    landing = Landing("us1", "factory/x/us1", enqueued_at=START, stall_since=answered)
    answer = classify(snapshot, landing, LandingConfig(stall_after_s=86400), now=LATER)
    assert (answer.outcome if isinstance(answer, QueueDecision) else answer) == expected


@pytest.mark.parametrize("since,expected", [
    (None, QueueOutcome.STALLED), (EARLIER, QueueOutcome.STALLED), (ANSWERED, None),
])
def test_the_window_runs_from_the_last_retry(since, expected):
    landing = Landing("us1", "factory/x/us1", enqueued_at=START, stall_since=since)
    assert classify(replace(QUEUED, observed_at=LATER), landing,
                    LandingConfig(stall_after_s=5400), now=LATER) == expected


@pytest.mark.parametrize("press", ["KILL", None])
async def test_an_ending_answer_still_records_the_stall_and_locks_out_dependents(env, press):
    script = world(env, BLOCKED, press=press)
    graph = make_graph([
        make_node("us1", "US1"), make_node("us2", "US2", depends_on_merged=["us1"])])
    status = await bounded(run_epic(env, script, graph=graph, landing_config=WINDOW))

    assert len(script.escalation_requests) == 1
    node = status.nodes["us1"]
    assert node.state == NodeState.KILLED and node.landing_state == LandingState.KILLED
    assert [o.outcome for o in node.landing_history] == [QueueOutcome.STALLED]
    assert status.nodes["us2"].state == NodeState.KILLED
    assert script.dispatched == ["us1"]


async def test_a_pause_parks_the_stalled_node_and_leaves_its_dependents(env):
    script = world(env, BLOCKED, press="PAUSE_EPIC")
    graph = make_graph([
        make_node("us1", "US1"), make_node("us2", "US2", depends_on_merged=["us1"])])
    async with start_epic(env, script, graph=graph, landing_config=WINDOW) as handle:
        result = asyncio.create_task(handle.result())
        status = await wait_for_status(
            handle, lambda s: s.epic_state == EpicState.PAUSED
            and s.nodes["us1"].state == NodeState.WAITING_OPERATOR,
            what="the stall page to park the node",
        )
        assert status.nodes["us2"].state == NodeState.PENDING
        assert "archive_and_clear_remote_branch" not in script.sequence("us1")
        await signal_parked(handle, result, KILL_SIGNAL)


# --- a run that produced no check ---------------------------------------------


async def test_a_workflow_that_never_started_is_named_on_the_page(env):
    script = world(env, *[BLOCKED] * 7, merged_snapshot(), press="RETRY")
    script.script_check_failure("us1", NEVER_STARTED)
    status = await bounded(run_epic(env, script, graph=one_node(), landing_config=WINDOW))

    [asked] = script.check_failure_requests
    assert asked.check_names == () and asked.head_revision == "us1"  # the scripted pushed tip
    [page] = script.escalation_requests
    for part in ("BLOCKED", NEVER_STARTED.name, NEVER_STARTED.url, NEVER_STARTED.note):
        assert part in page.history_summary
    # RETRY alone cannot help: nothing re-runs a workflow for an unchanged head.
    assert "close and reopen" in page.history_summary
    assert not script.archive_requests
    assert status.nodes["us1"].state == NodeState.MERGED


async def test_the_page_goes_out_even_when_the_runs_cannot_be_read(env):
    script = world(env, BLOCKED, press="KILL", evidence_fails=True)
    status = await bounded(run_epic(env, script, graph=one_node(), landing_config=WINDOW))
    [page] = script.escalation_requests
    assert "no reading (scripted)" in page.history_summary
    assert "close and reopen" not in page.history_summary
    assert status.nodes["us1"].state == NodeState.KILLED


class Actions:
    """The two Actions listings a zero-job run is found in."""

    def __init__(self, runs: Any, jobs: dict[int, Any]) -> None:
        self.runs, self.jobs = runs, jobs

    def __call__(self, argv: Any, cwd: str) -> FakeGhResult:
        path = argv[1]
        if "/jobs" in path:
            answer = self.jobs[int(path.split("/runs/")[1].split("/")[0])]
        else:
            assert "actions/runs?head_sha=2a883140" in path, path
            answer = self.runs
        return answer if isinstance(answer, FakeGhResult) else FakeGhResult(json.dumps(answer))


def run(run_id: int, name: str, conclusion: str | None, **fields: Any) -> dict[str, Any]:
    return {"id": run_id, "name": name, "path": f".github/workflows/{name}.yml",
            "event": "pull_request", "conclusion": conclusion,
            "status": "completed" if conclusion else "in_progress",
            "html_url": f"https://github.com/acme/app/actions/runs/{run_id}", **fields}


def never_started(run_id: int, file: str = "test") -> dict[str, Any]:
    """A run GitHub made for a workflow file it could not read, as its API returns it.

    The shape of run 36517034165: under `push` on a pull request's branch,
    named by its path, tied to no pull request, and over with no jobs.
    """
    started = run(run_id, file, "failure", event="push", pull_requests=[])
    return started | {"name": started["path"]}


def evidence_from(runs: Any, jobs: dict[int, Any] | None = None) -> tuple[CheckFailure, ...]:
    forge = GithubForge(GhClient(repo="/declared/clone", runner=Actions(runs, jobs or {})))
    return forge.failing_check_evidence(715, (), head_revision="2a883140")


NO_JOBS = {"jobs": []}
ONE_JOB = {"jobs": [{"name": "test", "conclusion": "failure"}]}


def test_only_a_failed_run_with_no_jobs_is_reported():
    assert evidence_from({"workflow_runs": [
        never_started(36517034165),
        run(2, "ordinary", "failure"),
        run(3, "green", "success"),
        run(4, "skipped", "skipped"),
        run(5, "running", None),
        run(6, "on-push", "failure", event="push"),
        run(7, "refused", "startup_failure"),
    ]}, {36517034165: NO_JOBS, 7: NO_JOBS, 2: ONE_JOB, 6: ONE_JOB}) == (
        CheckFailure("refused", "https://github.com/acme/app/actions/runs/7", "",
                     NEVER_STARTED.note.replace("failure", "startup_failure")),
        NEVER_STARTED,
    )


def test_a_later_run_of_the_same_workflow_replaces_the_one_that_never_started():
    """Once the file can be read, the run has the workflow's name, not its path's."""
    assert evidence_from({"workflow_runs": [
        never_started(7), run(8, "test", "success") | {"name": "Tests"},
    ]}) == ()


@pytest.mark.parametrize("runs,jobs", [
    (FakeGhResult("", "connection refused", 1), {}),
    ({"workflow_runs": [run(1, "test", "failure")]}, {1: FakeGhResult("", "HTTP 502", 1)}),
    ({"workflow_runs": [run(1, "test", "failure") | {"id": None}]}, {}),
])
def test_an_unreadable_listing_degrades_to_a_note(runs, jobs):
    [evidence] = evidence_from(runs, jobs)
    assert evidence.url == "" and "could not" in evidence.note


def test_the_new_input_field_is_optional_on_the_wire():
    request = FetchCheckFailureInput("epic", "us1", 7, (), "/repo", head_revision="abc")
    assert decode_as(payload_of(request), FetchCheckFailureInput) == request
    old = decode_as(payload_missing(request, "head_revision"), FetchCheckFailureInput)
    assert old.head_revision is None


# --- replay --------------------------------------------------------------------


@pytest.mark.parametrize("patched", [True, False])
@pytest.mark.parametrize("standing", [ARMED, BLOCKED, QUEUED])
async def test_stalled_histories_replay_on_both_sides_of_the_patch(
    env, monkeypatch, patched, standing,
):
    original = wm.workflow.patched
    if not patched:
        monkeypatch.setattr(wm.workflow, "patched",
                            lambda name: False if name == PATCH else original(name))
    script = world(env, standing, press="KILL")
    status = await bounded(run_epic(env, script, graph=one_node(), landing_config=WINDOW))
    assert status.nodes["us1"].state == NodeState.KILLED
    assert len(script.escalation_requests) == int(patched)
    history = await script.handle.fetch_history()
    monkeypatch.setattr(wm.workflow, "patched", original)
    await replays(history)
