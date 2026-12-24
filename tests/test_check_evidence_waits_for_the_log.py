"""The recovery attempt is given the log of the build that rejected it.

GitHub does not make a job's log downloadable the moment the job ends, and the
recovery prompt is assembled in that same minute. The log was asked for once, so
the agent was told `log unavailable` about a log that could be fetched seconds
later.

A build the merge queue ran is worse off: its checks sit on the queue's own ref
and the pull request's head stays green, so no check is named at all. The agent
was told `CHECKS_FAILED` and nothing else.

A required check that only sums up other jobs is the third way to miss it: its own
log says that a job failed, and that job's log says why.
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
BUILD = "a" * 40
BUILD_RUNS = f"repos/{{owner}}/{{repo}}/actions/runs?head_sha={BUILD}&per_page=100"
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
    """The head's checks. Each is job `<run>1` of its own run, failed there too."""
    gh.expect_json(
        "pr", "view", str(PR), "--json", "statusCheckRollup",
        payload={"statusCheckRollup": [
            {"__typename": "CheckRun", "name": name, "conclusion": conclusion,
             "detailsUrl": f"{RUNS}/{run}/job/{run}1"}
            for name, conclusion, run in checks
        ]},
    )
    for name, conclusion, run in checks:
        if conclusion == "FAILURE":
            script_jobs(gh, run, job(run * 10 + 1, name, "failure", run=run))


def script_jobs(gh: FakeGh, run: int, *jobs: dict[str, Any]) -> None:
    gh.expect_json(
        "api", f"repos/{{owner}}/{{repo}}/actions/runs/{run}/jobs?per_page=100",
        payload={"jobs": list(jobs)},
    )


def script_log(gh: FakeGh, job_id: int, **answer: Any) -> None:
    gh.expect("run", "view", "--job", str(job_id), "--log-failed", **answer)


def job(
    job_id: int, name: str, conclusion: str | None, *, run: int = 700, ended: int = 0
) -> dict[str, Any]:
    return {"id": job_id, "name": name, "conclusion": conclusion,
            "completed_at": f"2026-08-19T10:{ended:02d}:00Z",
            "html_url": f"{RUNS}/{run}/job/{job_id}"}


def added(minute: int) -> dict[str, Any]:
    return {"createdAt": f"2026-08-19T10:{minute:02d}:00Z"}


def removed(minute: int, build: str | None = BUILD) -> dict[str, Any]:
    return {**added(minute), "beforeCommit": None if build is None else {"oid": build}}


def script_queue_events(gh: FakeGh, *events: dict[str, Any]) -> None:
    gh.expect_json(
        "api", "graphql", "-F", "owner={owner}", "-F", "name={repo}", "-F", f"number={PR}",
        payload={"data": {"repository": {"pullRequest": {
            "timelineItems": {"nodes": list(events)},
        }}}},
    )


def script_queue_build(gh: FakeGh, *jobs: dict[str, Any]) -> None:
    """The queue removed the PR over one build, and that build is run 700."""
    script_queue_events(gh, added(1), removed(20))
    gh.expect_json("api", BUILD_RUNS, payload={"workflow_runs": [{"id": 700}]})
    script_jobs(gh, 700, *jobs)


# --- the race ------------------------------------------------------------------


def test_a_log_that_is_not_ready_yet_is_asked_for_again(clock: Clock) -> None:
    gh = FakeGh()
    script_head_checks(gh, ("test", "FAILURE", 101))
    script_log(gh, 1011, returncode=1, stderr="no", times=2)
    script_log(gh, 1011, stdout=LOG)

    evidence = forge(gh, clock).failing_check_evidence(PR, ("test",))

    assert evidence == (CheckFailure("test", f"{RUNS}/101/job/1011", LOG, ""),)
    assert len(clock.slept) == 2


def test_an_empty_log_is_not_evidence(clock: Clock) -> None:
    gh = FakeGh()
    script_head_checks(gh, ("test", "FAILURE", 101))
    script_log(gh, 1011, stdout="")
    script_log(gh, 1011, stdout=LOG)

    [evidence] = forge(gh, clock).failing_check_evidence(PR, ("test",))

    assert (evidence.log_tail, evidence.note) == (LOG, "")


@pytest.mark.parametrize("answer", [{"returncode": 1, "stderr": "no"}, {"stdout": ""}],
                         ids=["refused", "empty"])
def test_a_log_that_never_comes_says_how_long_it_was_asked_for(
    answer: dict[str, Any], clock: Clock
) -> None:
    gh = FakeGh()
    script_head_checks(gh, ("test", "FAILURE", 101))
    script_log(gh, 1011, times=4, **answer)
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
    script_log(gh, 1011, returncode=1, times=4)
    script_log(gh, 1021, returncode=1)
    script_log(gh, 1031, stdout=LOG)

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

    def slow_log(_job_id: int) -> str:
        clock.now += GH_TIMEOUT_S
        return LOG

    subject.client.job_failed_log = slow_log  # type: ignore[method-assign]

    slow, late = subject.failing_check_evidence(PR, ("slow", "late"))

    assert slow.log_tail == LOG
    assert late.log_tail == "" and "log unavailable" in late.note


# --- the check's own run ---------------------------------------------------------


def test_a_check_that_sums_up_other_jobs_brings_their_logs(clock: Clock) -> None:
    """This repository's shape: `test` is a job that runs last and only reports."""
    gh = FakeGh()
    gh.expect_json(
        "pr", "view", str(PR), "--json", "statusCheckRollup",
        payload={"statusCheckRollup": [
            {"__typename": "CheckRun", "name": "test", "conclusion": "FAILURE",
             "detailsUrl": f"{RUNS}/101/job/4"},
        ]},
    )
    script_jobs(
        gh, 101, job(4, "test", "failure", run=101, ended=9),
        job(3, "full-7", "failure", run=101, ended=5), job(1, "full-0", "success", run=101),
        job(2, "full-3", "failure", run=101, ended=2), job(5, "e2e", "cancelled", run=101),
    )
    script_log(gh, 2, stdout=LOG)
    script_log(gh, 3, stdout="FAILED tests/test_other.py::test_more\n")
    script_log(gh, 4, stdout="a dependency failed\n")

    evidence = forge(gh, clock).failing_check_evidence(PR, ("test",))

    assert evidence == (
        CheckFailure("full-3 (failed in the same run)", f"{RUNS}/101/job/2", LOG, ""),
        CheckFailure("full-7 (failed in the same run)", f"{RUNS}/101/job/3",
                     "FAILED tests/test_other.py::test_more\n", ""),
        CheckFailure("test", f"{RUNS}/101/job/4", "a dependency failed\n", ""),
    )


def test_two_checks_of_one_run_are_read_once_each(clock: Clock) -> None:
    gh = FakeGh()
    gh.expect_json(
        "pr", "view", str(PR), "--json", "statusCheckRollup",
        payload={"statusCheckRollup": [
            {"__typename": "CheckRun", "name": name, "conclusion": "FAILURE",
             "detailsUrl": f"{RUNS}/101/job/{job_id}"}
            for name, job_id in (("lint", 1), ("test", 2))
        ]},
    )
    script_jobs(gh, 101, job(1, "lint", "failure", run=101), job(2, "test", "failure", run=101))
    script_log(gh, 1, stdout="lint said\n")
    script_log(gh, 2, stdout=LOG)

    evidence = forge(gh, clock).failing_check_evidence(PR, ("lint", "test"))

    assert [(record.name, record.log_tail) for record in evidence] == [
        ("lint", "lint said\n"), ("test", LOG),
    ]


@pytest.mark.parametrize("listing", [
    {"stdout": '{"jobs": []}'}, {"returncode": 1, "stderr": "no"},
], ids=["none", "refused"])
def test_a_check_keeps_its_own_log_when_its_run_lists_nothing(
    listing: dict[str, Any], clock: Clock
) -> None:
    gh = FakeGh()
    gh.expect_json(
        "pr", "view", str(PR), "--json", "statusCheckRollup",
        payload={"statusCheckRollup": [
            {"__typename": "CheckRun", "name": "test", "conclusion": "FAILURE",
             "detailsUrl": f"{RUNS}/101/job/1011"},
        ]},
    )
    gh.expect(
        "api", "repos/{owner}/{repo}/actions/runs/101/jobs?per_page=100", times=4, **listing
    )
    script_log(gh, 1011, stdout=LOG)

    [evidence] = forge(gh, clock).failing_check_evidence(PR, ("test",))

    assert (evidence.name, evidence.log_tail) == ("test", LOG)


@pytest.mark.parametrize("order", [("FAILURE", "SUCCESS"), ("SUCCESS", "FAILURE")])
def test_of_two_checks_with_one_name_the_failed_one_is_read(
    order: tuple[str, str], clock: Clock
) -> None:
    gh = FakeGh()
    script_head_checks(gh, *(("test", conclusion, 101 + n) for n, conclusion in enumerate(order)))
    failed = 101 + order.index("FAILURE")
    script_log(gh, failed * 10 + 1, stdout=LOG)

    [evidence] = forge(gh, clock).failing_check_evidence(PR, ("test",))

    assert (evidence.url, evidence.log_tail) == (f"{RUNS}/{failed}/job/{failed}1", LOG)


def test_a_named_check_that_passes_now_is_said_to(clock: Clock) -> None:
    """Its run has no failing step, so its log would be waited for in vain, and
    the queue's last removal, if it had one, was over some other build."""
    gh = FakeGh()
    script_head_checks(gh, ("test", "SUCCESS", 101))

    [evidence] = forge(gh, clock).failing_check_evidence(PR, ("test",))

    assert (evidence.name, evidence.log_tail) == ("test", "")
    assert "passes on the pull request's head now" in evidence.note
    assert clock.slept == []


# --- the queue's own build -------------------------------------------------------


def test_a_queue_rejection_carries_the_failed_jobs_of_the_queues_build(
    clock: Clock,
) -> None:
    """The head is green and no check is named. The queue's build is the evidence."""
    gh = FakeGh()
    script_queue_build(
        gh, job(1, "full-0", "success"), job(2, "full-1", "failure"),
        job(3, "skipped", "skipped"), job(4, "test", "failure", ended=5),
    )
    script_log(gh, 2, stdout=LOG)
    script_log(gh, 4, stdout="full-1 failed\n")

    evidence = forge(gh, clock).failing_check_evidence(PR, ())

    assert evidence == (
        CheckFailure("full-1 (merge queue build)", f"{RUNS}/700/job/2", LOG, ""),
        CheckFailure("test (merge queue build)", f"{RUNS}/700/job/4", "full-1 failed\n", ""),
    )


def test_the_build_read_is_the_one_the_latest_removal_names(clock: Clock) -> None:
    """The connection's order is not a clock, and both workflows of the build count."""
    gh = FakeGh()
    script_queue_events(
        gh, removed(40), added(1), added(30), removed(20, build="b" * 40)
    )
    gh.expect_json("api", BUILD_RUNS, payload={"workflow_runs": [{"id": 700}, {"id": 701}]})
    for run_id in (700, 701):
        script_jobs(gh, run_id, job(run_id, f"job-{run_id}", "failure", run=run_id))
        script_log(gh, run_id, stdout=LOG)

    evidence = forge(gh, clock).failing_check_evidence(PR, ())

    assert [record.name for record in evidence] == [
        "job-700 (merge queue build)", "job-701 (merge queue build)",
    ]


def test_an_earlier_rejections_build_never_stands_in_for_this_one(clock: Clock) -> None:
    """The second rejection's build has no failed job listed yet. The first one's
    has, and quoting it would send the agent after a failure it has repaired."""
    gh = FakeGh()
    script_queue_events(gh, added(1), removed(20, build="b" * 40), added(30), removed(40))
    gh.expect_json("api", BUILD_RUNS, payload={"workflow_runs": [{"id": 700}]}, times=2)
    script_jobs(gh, 700, job(2, "test", None))
    script_jobs(gh, 700, job(2, "test", "failure"))
    script_log(gh, 2, stdout=LOG)

    [evidence] = forge(gh, clock).failing_check_evidence(PR, ())

    assert (evidence.url, evidence.log_tail) == (f"{RUNS}/700/job/2", LOG)
    assert len(clock.slept) == 1


@pytest.mark.parametrize("not_yet", [
    [added(1), removed(20, build="b" * 40), added(30)], [added(1), removed(20, build=None)], [],
], ids=["queued-again", "names-no-build", "no-events"])
def test_a_removal_that_is_not_published_yet_is_asked_for_again(
    not_yet: list[dict[str, Any]], clock: Clock
) -> None:
    gh = FakeGh()
    script_queue_events(gh, *not_yet)
    script_queue_build(gh, job(2, "test", "failure"))
    script_log(gh, 2, stdout=LOG)

    [evidence] = forge(gh, clock).failing_check_evidence(PR, ())

    assert evidence.log_tail == LOG
    assert len(clock.slept) == 1


@pytest.mark.parametrize("answer", [
    {"stdout": '{"data": {"repository": {"pullRequest": {"timelineItems": {"nodes": []}}}}}'},
    {"stdout": '{"data": {"repository": {"pullRequest": null}}}'},
    {"stdout": '{"errors": [{"message": "no"}]}'},
    {"returncode": 1, "stderr": "no"},
], ids=["no-events", "no-pull-request", "graphql-error", "refused"])
def test_a_queue_build_nobody_can_find_is_stated_and_never_raised(
    answer: dict[str, Any], clock: Clock
) -> None:
    gh = FakeGh()
    gh.expect("api", "graphql", times=4, **answer)

    [evidence] = forge(gh, clock).failing_check_evidence(PR, ())

    assert evidence.name == "merge queue build"
    assert evidence.log_tail == ""
    assert "log unavailable" in evidence.note and "after 4 tries" in evidence.note


def test_a_build_whose_jobs_cannot_be_read_is_stated_and_never_raised(clock: Clock) -> None:
    gh = FakeGh()
    script_queue_events(gh, added(1), removed(20))
    gh.expect_json("api", BUILD_RUNS, payload={"workflow_runs": [{"id": 700}]}, times=4)
    gh.expect_error(
        "api", "repos/{owner}/{repo}/actions/runs/700/jobs?per_page=100", times=4
    )

    [evidence] = forge(gh, clock).failing_check_evidence(PR, ())

    assert (evidence.name, evidence.log_tail) == ("merge queue build", "")
    assert "log unavailable" in evidence.note and BUILD in evidence.note


async def test_the_recovery_prompt_quotes_the_queues_failing_log(
    clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """End to end from the activity the workflow calls to what the agent reads."""
    gh = FakeGh()
    script_queue_build(gh, job(2, "test", "failure"))
    script_log(gh, 2, stdout=LOG)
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


def test_a_later_steps_own_error_does_not_move_the_cut() -> None:
    """The upload that finds no file fails because the tests did, and says so in
    the runner's own error form. Every sampled run here ended that way."""
    gh = FakeGh()
    gh.expect(
        "run", "view",
        stdout=LOG + "##[error]Process completed with exit code 2.\n"
        + "Uploading\n" * 600 + "##[error]No files were found with the provided path.\n",
    )

    tail = GhClient(repo=TARGET, runner=gh).job_failed_log(2)

    assert LOG in tail
    assert "No files were found" not in tail


def test_an_action_that_failed_without_an_exit_code_still_marks_the_cut() -> None:
    gh = FakeGh()
    gh.expect(
        "run", "view", stdout="##[error]The operation timed out.\n" + "Cleaning up\n" * 600
    )

    tail = GhClient(repo=TARGET, runner=gh).job_failed_log(2)

    assert tail == "##[error]The operation timed out.\n"


def test_the_job_and_step_named_on_every_line_do_not_fill_the_tail() -> None:
    """A step with no name of its own is named by its whole command: 500 bytes
    before every line here, so eight lines filled the limit."""
    origin = "worker-2\tRun " + "python -m a.very.long --command " * 16 + "\t"
    lines = [f"line {n}\n" for n in range(60)] + ["a\ttabbed\tline\n", LOG]
    gh = FakeGh()
    gh.expect("run", "view", stdout="".join(origin + line for line in lines))

    assert GhClient(repo=TARGET, runner=gh).job_failed_log(2) == "".join(lines)


def test_a_log_with_no_error_marker_keeps_its_end() -> None:
    gh = FakeGh()
    gh.expect("run", "view", stdout="line\n" * 4000 + LOG)

    assert GhClient(repo=TARGET, runner=gh).run_failed_log("101").endswith(LOG)


def test_the_logs_of_many_checks_share_the_total(clock: Clock) -> None:
    """A long log leaves the ones after it their part, and a short one more."""
    gh = FakeGh()
    script_head_checks(gh, *((name, "FAILURE", 101 + n) for n, name in enumerate("abcd")))
    for job_id, size in ((1011, 10_000), (1021, 100), (1031, 10_000), (1041, 10_000)):
        script_log(gh, job_id, stdout="x" * size)

    evidence = forge(gh, clock).failing_check_evidence(PR, tuple("abcd"))

    a, b, c, d = (len(record.log_tail) for record in evidence)
    assert (a, b) == (_FAILED_LOG_TOTAL_LIMIT // 4, 100)
    assert c > a and d > a
    assert a + b + c + d == _FAILED_LOG_TOTAL_LIMIT
