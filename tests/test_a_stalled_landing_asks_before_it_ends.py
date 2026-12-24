"""A landing that waits past its window is asked about, not thrown away.

`classify` has always said a stalled landing "is worth escalating". The ride did
something else: it removed the worktree, archived the branch, which closed the
pull request, and killed the node with no page. Two measured losses:

- 2026-12-05, plate-solver PR 531: every check green, `CLEAN`, armed, and never
  put in the queue by GitHub. After two hours the verified node was killed and
  the whole story rebuilt; queueing the same PR by hand landed it.
- PR 715 of this repository: the workflow file failed to start, so GitHub
  reported a failed run with no jobs and *no check*. The poll reads checks, so
  it saw nothing wrong until the window ran out.

What is held here: the first shape is re-armed once without asking; anything
still stalled pages with `RETRY`; nothing is torn down before an answer; a
failed run that produced no check is named on the page; and an ending answer
still leaves `STALLED` in the landing's history.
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

from factory.activities.merge_activities import FetchCheckFailureInput
from factory.mergequeue.gh import GhClient
from factory.mergequeue.github_forge import GithubForge
from factory.mergequeue.models import (
    CheckFailure, LandingConfig, LandingState, PrSnapshot, QueueOutcome,
)
from factory.workgraph import workflow as wm
from factory.workgraph.models import EpicState, NodeState
from tests.fake_gh import FakeGhResult
from tests.test_interpreter import (
    KILL_SIGNAL, env, make_graph, make_node, merged_snapshot, one_node,  # noqa: F401
    passing, pending_snapshot, run_epic, start_epic, wait_for, wait_for_status,
)
from tests.test_landing_poller_failure_is_visible import (
    PollingWorld, _activity_name, bounded,
)
from tests.test_temporal_payload_shape import decode_as, payload_missing, payload_of

PATCH = "stalled-landing-pages-v1"
WINDOW = LandingConfig(poll_interval_s=1, stall_after_s=5)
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

    def __init__(self, *args: Any, evidence_fails: bool = False, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.evidence_fails = evidence_fails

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

        return [fn for name, fn in inherited.items() if name != "fetch_check_failure"] + [fetch]


def world(env: Any, *answers: PrSnapshot, press: str | None = None, **kwargs: Any) -> WaitingWorld:
    return WaitingWorld({"us1": [passing()], "us2": [passing()]}, client=env.client,
                        press=press, poll_answers={"us1": list(answers)}, **kwargs)


def riding(script: WaitingWorld) -> list[str]:
    """What the landing did from its first poll on, polls left out."""
    calls = script.sequence("us1")
    return [call for call in calls[calls.index("poll_landing"):] if call != "poll_landing"]


# --- the automatic re-arm -----------------------------------------------------


async def test_an_armed_clean_pr_the_forge_never_queued_is_re_armed_once(env):
    script = world(env, *[ARMED] * 6, merged_snapshot())
    status = await bounded(run_epic(env, script, graph=one_node(), landing_config=WINDOW))

    assert riding(script)[:2] == ["disable_auto_merge", "enqueue_landing"]
    assert len(script.disable_requests) == 1 and len(script.enqueue_requests) == 2
    assert not script.escalation_requests
    node = status.nodes["us1"]
    assert node.state == NodeState.MERGED
    assert [o.outcome for o in node.landing_history] == [QueueOutcome.MERGED]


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
    assert polls >= 2 * WINDOW.stall_after_s
    assert len(script.landing_requests) == len(script.enqueue_requests) == 1
    node = status.nodes["us1"]
    assert node.state == NodeState.MERGED and node.recovery_cycles == 0
    assert QueueOutcome.STALLED not in [o.outcome for o in node.landing_history]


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
        await handle.signal(KILL_SIGNAL)
        await bounded(result)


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
    return {"id": run_id, "name": name, "event": "pull_request", "conclusion": conclusion,
            "status": "completed" if conclusion else "in_progress",
            "html_url": f"https://github.com/acme/app/actions/runs/{run_id}", **fields}


def evidence_from(runs: Any, jobs: dict[int, Any] | None = None) -> tuple[CheckFailure, ...]:
    forge = GithubForge(GhClient(repo="/declared/clone", runner=Actions(runs, jobs or {})))
    return forge.failing_check_evidence(715, (), head_revision="2a883140")


def test_only_a_failed_run_with_no_jobs_is_reported():
    assert evidence_from({"workflow_runs": [
        run(1, "never started", "failure"),
        run(2, "ordinary failure", "failure"),
        run(3, "green", "success"),
        run(4, "skipped", "skipped"),
        run(5, "still running", None),
        run(6, "another event", "failure", event="push"),
    ]}, {1: {"jobs": []}, 2: {"jobs": [{"name": "test", "conclusion": "failure"}]}}) == (
        CheckFailure("never started", "https://github.com/acme/app/actions/runs/1", "",
                     NEVER_STARTED.note),
    )


def test_a_later_run_of_the_same_workflow_replaces_the_one_that_never_started():
    assert evidence_from({"workflow_runs": [
        run(7, "test", "startup_failure"), run(8, "test", "success"),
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
    await Replayer(workflows=[wm.EpicWorkflow],
                   workflow_runner=UnsandboxedWorkflowRunner()).replay_workflow(history)
