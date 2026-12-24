"""The recovery attempt is given the log of the build that rejected it.

GitHub does not make a job's log downloadable the moment the job ends, and the
recovery prompt is assembled in that same minute. The log was asked for once, so
the agent was told `log unavailable` about a log that could be fetched seconds
later.

A build the merge queue ran is worse off: its checks sit on the queue's own ref
and the pull request's head stays green, so no check is named at all. The agent
was told `CHECKS_FAILED` and nothing else.
"""

from __future__ import annotations

from typing import Any

import pytest
from temporalio.testing import ActivityEnvironment

from factory.activities import merge_activities
from factory.mergequeue.gh import GH_TIMEOUT_S, GhClient, _FAILED_LOG_TOTAL_LIMIT
from factory.mergequeue.github_forge import (
    EVIDENCE_LAST_READ_S,
    GithubForge,
    degraded_path_records,
)
from factory.mergequeue.models import CheckFailure, ObservedOutcome, QueueOutcome
from factory.workgraph import workflow
from factory.workgraph.models import WorkNode
from factory.workgraph.prompt import LandingEvidence, build_attempt_prompt
from tests.fake_gh import FakeGh

PR = 226
TARGET = "/srv/target"
RUNS = "https://github.com/acme/target/actions/runs"
QUEUE_RUNS = "repos/{owner}/{repo}/actions/runs?event=merge_group&status=failure&per_page=100"
LOG = "FAILED tests/test_calc.py::test_add\n"


class Clock:
    def __init__(self) -> None:
        self.now = 0.0
        self.slept: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


@pytest.fixture
def clock() -> Clock:
    return Clock()


def forge(gh: FakeGh, clock: Clock) -> GithubForge:
    return GithubForge(
        GhClient(repo=TARGET, runner=gh), sleep=clock.sleep, clock=lambda: clock.now
    )


def script_head_checks(gh: FakeGh, *checks: tuple[str, str, int]) -> None:
    gh.expect_json(
        "pr", "view", str(PR), "--json", "statusCheckRollup",
        payload={"statusCheckRollup": [
            {"__typename": "CheckRun", "name": name, "conclusion": conclusion,
             "detailsUrl": f"{RUNS}/{run}/job/{run}1"}
            for name, conclusion, run in checks
        ]},
    )


def queue_run(run_id: int, *, pr: int = PR, head: str = "a" * 40) -> dict[str, Any]:
    return {
        "id": run_id, "name": "test", "head_sha": head,
        "head_branch": f"gh-readonly-queue/release/2.0/pr-{pr}-{'9' * 40}",
    }


def job(job_id: int, name: str, conclusion: str | None) -> dict[str, Any]:
    return {"id": job_id, "name": name, "conclusion": conclusion,
            "html_url": f"{RUNS}/700/job/{job_id}"}


# --- the race ------------------------------------------------------------------


def test_a_log_that_is_not_ready_yet_is_asked_for_again(clock: Clock) -> None:
    gh = FakeGh()
    script_head_checks(gh, ("test", "FAILURE", 101))
    gh.expect_error("run", "view", "101", "--log-failed", times=2)
    gh.expect("run", "view", "101", "--log-failed", stdout=LOG)

    evidence = forge(gh, clock).failing_check_evidence(PR, ("test",))

    assert evidence == (CheckFailure("test", f"{RUNS}/101/job/1011", LOG, ""),)
    assert len(clock.slept) == 2


def test_an_empty_log_is_not_evidence(clock: Clock) -> None:
    gh = FakeGh()
    script_head_checks(gh, ("test", "FAILURE", 101))
    gh.expect("run", "view", "101", "--log-failed", stdout="")
    gh.expect("run", "view", "101", "--log-failed", stdout=LOG)

    [evidence] = forge(gh, clock).failing_check_evidence(PR, ("test",))

    assert (evidence.log_tail, evidence.note) == (LOG, "")


@pytest.mark.parametrize("answer", [{"returncode": 1, "stderr": "no"}, {"stdout": ""}],
                         ids=["refused", "empty"])
def test_a_log_that_never_comes_says_how_long_it_was_asked_for(
    answer: dict[str, Any], clock: Clock
) -> None:
    gh = FakeGh()
    script_head_checks(gh, ("test", "FAILURE", 101))
    gh.expect("run", "view", "101", "--log-failed", times=4, **answer)
    before = len(degraded_path_records())

    [evidence] = forge(gh, clock).failing_check_evidence(PR, ("test",))

    assert evidence.log_tail == ""
    assert evidence.note.startswith("log unavailable: could not fetch run log")
    assert "after 4 tries over 45 s" in evidence.note
    assert degraded_path_records()[before:] == (("test", evidence.note),)


def test_every_check_in_one_reading_shares_the_same_wait(clock: Clock) -> None:
    """Three checks do not get three waits: the activity has one time limit."""
    gh = FakeGh()
    script_head_checks(gh, ("a", "FAILURE", 101), ("b", "FAILURE", 102), ("c", "FAILURE", 103))
    gh.expect_error("run", "view", "101", "--log-failed", times=4)
    gh.expect_error("run", "view", "102", "--log-failed")
    gh.expect("run", "view", "103", "--log-failed", stdout=LOG)

    evidence = forge(gh, clock).failing_check_evidence(PR, ("a", "b", "c"))

    assert [bool(record.log_tail) for record in evidence] == [False, False, True]
    assert sum(clock.slept) == 45


def test_a_reading_ends_inside_the_activitys_allowance(clock: Clock) -> None:
    """A read that hangs is ended after `GH_TIMEOUT_S`, so none starts too late."""
    allowance = workflow._FAST["start_to_close_timeout"].total_seconds()
    assert EVIDENCE_LAST_READ_S + GH_TIMEOUT_S < allowance

    gh = FakeGh()
    script_head_checks(gh, ("slow", "FAILURE", 101), ("late", "FAILURE", 102))
    subject = forge(gh, clock)

    def slow_log(_run_id: str) -> str:
        clock.now += GH_TIMEOUT_S
        return LOG

    subject.client.run_failed_log = slow_log  # type: ignore[method-assign]

    slow, late = subject.failing_check_evidence(PR, ("slow", "late"))

    assert slow.log_tail == LOG
    assert late.log_tail == "" and "log unavailable" in late.note


# --- the queue's own build -------------------------------------------------------


def test_a_queue_rejection_carries_the_failed_jobs_of_the_queues_build(
    clock: Clock,
) -> None:
    """The head is green and no check is named. The queue's build is the evidence."""
    gh = FakeGh()
    gh.expect_json("api", QUEUE_RUNS, payload={"workflow_runs": [queue_run(700)]})
    gh.expect_json(
        "api", "repos/{owner}/{repo}/actions/runs/700/jobs?per_page=100",
        payload={"jobs": [
            job(1, "full-0", "success"), job(2, "full-1", "failure"),
            job(3, "skipped", "skipped"), job(4, "test", "failure"),
        ]},
    )
    gh.expect("run", "view", "--job", "2", "--log-failed", stdout=LOG)
    gh.expect("run", "view", "--job", "4", "--log-failed", stdout="full-1 failed\n")

    evidence = forge(gh, clock).failing_check_evidence(PR, ())

    assert evidence == (
        CheckFailure("full-1 (merge queue build)", f"{RUNS}/700/job/2", LOG, ""),
        CheckFailure("test (merge queue build)", f"{RUNS}/700/job/4", "full-1 failed\n", ""),
    )


def test_only_this_proposals_newest_build_is_read(clock: Clock) -> None:
    """PR 26 and PR 2260 are other people's; 698 is this one's previous ejection."""
    gh = FakeGh()
    gh.expect_json("api", QUEUE_RUNS, payload={"workflow_runs": [
        queue_run(710, pr=26), queue_run(709, pr=2260),
        queue_run(698, head="b" * 40), queue_run(700), queue_run(701),
    ]})
    for run_id in (701, 700):
        gh.expect_json(
            "api", f"repos/{{owner}}/{{repo}}/actions/runs/{run_id}/jobs?per_page=100",
            payload={"jobs": [job(run_id, f"job-{run_id}", "failure")]},
        )
        gh.expect("run", "view", "--job", str(run_id), "--log-failed", stdout=LOG)

    evidence = forge(gh, clock).failing_check_evidence(PR, ())

    assert [record.name for record in evidence] == [
        "job-701 (merge queue build)", "job-700 (merge queue build)",
    ]


def test_a_queue_build_that_is_not_listed_yet_is_asked_for_again(clock: Clock) -> None:
    gh = FakeGh()
    gh.expect_json("api", QUEUE_RUNS, payload={"workflow_runs": []})
    gh.expect_json("api", QUEUE_RUNS, payload={"workflow_runs": [queue_run(700)]})
    gh.expect_json(
        "api", "repos/{owner}/{repo}/actions/runs/700/jobs?per_page=100",
        payload={"jobs": [job(2, "test", "failure")]},
    )
    gh.expect("run", "view", "--job", "2", "--log-failed", stdout=LOG)

    [evidence] = forge(gh, clock).failing_check_evidence(PR, ())

    assert evidence.log_tail == LOG


@pytest.mark.parametrize("listing", [
    {"stdout": '{"workflow_runs": []}'}, {"returncode": 1, "stderr": "no"},
], ids=["none", "refused"])
def test_a_queue_build_nobody_can_find_is_stated_and_never_raised(
    listing: dict[str, Any], clock: Clock
) -> None:
    gh = FakeGh()
    gh.expect("api", QUEUE_RUNS, times=4, **listing)

    [evidence] = forge(gh, clock).failing_check_evidence(PR, ())

    assert evidence.name == "merge queue build"
    assert evidence.log_tail == ""
    assert "log unavailable" in evidence.note and "after 4 tries" in evidence.note


def test_a_build_whose_jobs_cannot_be_read_is_stated_and_never_raised(clock: Clock) -> None:
    gh = FakeGh()
    gh.expect_json("api", QUEUE_RUNS, payload={"workflow_runs": [queue_run(700)]})
    gh.expect_error(
        "api", "repos/{owner}/{repo}/actions/runs/700/jobs?per_page=100", times=4
    )

    [evidence] = forge(gh, clock).failing_check_evidence(PR, ())

    assert (evidence.name, evidence.log_tail) == ("merge queue build", "")
    assert "log unavailable" in evidence.note


def test_a_named_check_that_passes_now_sends_the_reader_to_the_queue(clock: Clock) -> None:
    """Its own run has no failing step, so its log would be waited for in vain."""
    gh = FakeGh()
    script_head_checks(gh, ("test", "SUCCESS", 101))
    gh.expect_json("api", QUEUE_RUNS, payload={"workflow_runs": [queue_run(700)]})
    gh.expect_json(
        "api", "repos/{owner}/{repo}/actions/runs/700/jobs?per_page=100",
        payload={"jobs": [job(2, "test", "failure")]},
    )
    gh.expect("run", "view", "--job", "2", "--log-failed", stdout=LOG)

    named, queued = forge(gh, clock).failing_check_evidence(PR, ("test",))

    assert (named.name, named.log_tail) == ("test", "")
    assert "passes on the pull request's own head" in named.note
    assert queued.log_tail == LOG
    assert clock.slept == []


async def test_the_recovery_prompt_quotes_the_queues_failing_log(
    clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """End to end from the activity the workflow calls to what the agent reads."""
    gh = FakeGh()
    gh.expect_json("api", QUEUE_RUNS, payload={"workflow_runs": [queue_run(700)]})
    gh.expect_json(
        "api", "repos/{owner}/{repo}/actions/runs/700/jobs?per_page=100",
        payload={"jobs": [job(2, "test", "failure")]},
    )
    gh.expect("run", "view", "--job", "2", "--log-failed", stdout=LOG)
    monkeypatch.setattr(
        merge_activities, "_client_factory", lambda *, repo_path: forge(gh, clock)
    )

    checks = await ActivityEnvironment().run(
        merge_activities.fetch_check_failure,
        merge_activities.FetchCheckFailureInput(
            epic_id="071-x", node_id="us1", pr_number=PR, check_names=(), target_repo=TARGET
        ),
    )
    prompt = build_attempt_prompt(
        node=WorkNode(
            id="us1", story_key="US1", persona="implementer", spec_ref="specs/071-x/spec.md",
            requirement_keys=["US1"], depends_on=[],
        ),
        epic_id="071-x",
        spec_text="### User Story 1 - A story\nBody.\n",
        plan_text="## Plan\nPlan.\n",
        tasks_text="## Phase 1: User Story 1 - A story\nTasks.\n",
        landing_evidence=LandingEvidence(
            outcome=QueueOutcome.CHECKS_FAILED,
            queue_history=(ObservedOutcome(
                at="2026-08-19T10:00:00Z", outcome=QueueOutcome.CHECKS_FAILED
            ),),
            failing_checks=checks,
        ),
    )

    assert "test (merge queue build)" in prompt
    assert f"{RUNS}/700/job/2" in prompt
    assert LOG.strip() in prompt


# --- what is kept of a log --------------------------------------------------------


@pytest.mark.parametrize("read", [
    lambda client: client.run_failed_log("101"), lambda client: client.job_failed_log(2),
], ids=["run", "job"])
def test_what_ran_after_the_failure_does_not_push_it_out_of_the_tail(read: Any) -> None:
    """The runner's clean-up steps print more than the tail holds (measured on
    this repository: 5,286 bytes after the failure, against 4,096 kept)."""
    gh = FakeGh()
    gh.expect(
        "run", "view",
        stdout="setup\n" + LOG + "##[error]Process completed with exit code 1.\n"
        + "Cleaning up orphan processes\n" * 400,
    )

    tail = read(GhClient(repo=TARGET, runner=gh))

    assert LOG in tail
    assert "Cleaning up" not in tail


def test_a_log_with_no_error_marker_keeps_its_end() -> None:
    gh = FakeGh()
    gh.expect("run", "view", stdout="line\n" * 4000 + LOG)

    assert GhClient(repo=TARGET, runner=gh).run_failed_log("101").endswith(LOG)


def test_the_logs_of_many_checks_stay_inside_the_total(clock: Clock) -> None:
    """A check past the total is named and linked, and its log is not fetched."""
    gh = FakeGh()
    script_head_checks(gh, *((name, "FAILURE", 101 + n) for n, name in enumerate("abc")))
    for run_id in ("101", "102"):
        gh.expect("run", "view", run_id, "--log-failed", stdout="x" * 10_000)

    evidence = forge(gh, clock).failing_check_evidence(PR, ("a", "b", "c"))

    assert sum(len(record.log_tail) for record in evidence) <= _FAILED_LOG_TOTAL_LIMIT
    assert evidence[2].url == f"{RUNS}/103/job/1031"
    assert evidence[2].log_tail == "" and "log not quoted" in evidence[2].note
