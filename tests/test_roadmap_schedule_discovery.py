"""046 US2: the roadmap verbs can see schedule-driven runs.

`ergane roadmap start` creates a workflow whose id is `roadmap-<root>`. A
Temporal *schedule* never runs under that id — it appends the tick's scheduled
time, so the runs are `roadmap-<root>-<timestamp>` and the bare id resolves to
nothing at all. On 2026-08-15 that made `ergane roadmap status specs` refuse a
roadmap that `temporal workflow list` could see, and the operator fell back to
raw `temporal schedule toggle` because `resume` could not find the roadmap it
was resuming (finding `cli/roadmap-verbs-cannot-see-schedule-driven-runs`).

The verbs now resolve through `factory.roadmap.discovery`: bare workflow →
owning schedule → newest timestamped run, in that order, naming all three when
none of them hits (FR-007). `pause`/`resume` act on the thing that owns
dispatch — the schedule, when one owns it — because pausing the current run of
a scheduled roadmap is a lie: the next tick starts a fresh run and dispatch
continues (plan trap 2). Every schedule assertion here reads the schedule
*back* rather than trusting the verb's own report.

Nothing here needs a Temporal server, and it could not use one: the
time-skipping test server implements neither schedules nor workflow listing,
measured in this worktree before these tests were written --

    $ uv run python -c "... create_schedule / list_workflows on the test env ..."
    SCHEDULE ERROR: RPCError Method temporal.api.workflowservice.v1.WorkflowService/CreateSchedule is unimplemented
    LIST WF ERROR: RPCError Method temporal.api.workflowservice.v1.WorkflowService/ListWorkflowExecutions is unimplemented

so the floor is a fake client installed at `Client.connect`, the precedent
`tests/test_doctor_probes.py::fake_temporal` set. The *action* objects it hands
back are the real SDK `ScheduleActionStartWorkflow`, so the field the discovery
reads (`action.id`) is a genuine one.

------------------------------------------------------------------------------
Verbatim output, run in this worktree (see the per-test docstrings for which
case each block belongs to).

Before the fix -- the 2026-08-15 failure, reproduced by the control test with
the discovery ladder cut back to its bare-workflow rung (SC-004):

    ergane: no roadmap 'specs' is running here (looked for workflow id roadmap-specs)

After the fix -- `ergane roadmap status specs` on the same schedule-driven
floor (stdout, captured by test_status_reports_the_newest_run_and_names_both):

    schedule: ergane-roadmap (running)
    run: roadmap-specs-2026-08-15T15:00:00Z
    next tick: 2026-08-15T16:00:00+00:00
    dispatch: running
    concurrency: 1 epic(s), 1 node(s)
    running: 011-agent-sandbox
    parked: 0
    specs:
      [*] 011-agent-sandbox: ready (landed=False, promoted=False)

`ergane roadmap pause specs`, same floor (stdout):

    paused schedule ergane-roadmap: the schedule owns dispatch, so no further run will start

`ergane roadmap resume specs`, same floor (stdout):

    resumed schedule ergane-roadmap: the schedule owns dispatch, so the next tick will start a run

Nothing at all on the floor -- the refusal names every rung, in the order tried
(stderr):

    ergane: no roadmap 'specs' is running here (looked for workflow id roadmap-specs, then a schedule starting workflows named roadmap-specs*, then runs named roadmap-specs-*)

`uv run pytest -q` in this worktree, with this file and the discovery it drives
in place:

    2398 passed, 44 skipped, 4 warnings in 259.78s (0:04:19)
------------------------------------------------------------------------------
"""

from __future__ import annotations

import asyncio
import io
import json
import os
import sys
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any, AsyncIterator, Callable, Iterable, NamedTuple

import pytest
import temporalio.client
from temporalio.client import (
    ScheduleActionStartWorkflow,
    ScheduleIntervalSpec,
    ScheduleSpec,
    WorkflowExecutionStatus,
)
from temporalio.service import RPCError, RPCStatusCode

from factory.cli import main as main_module
from factory.cli.errors import EXIT_TRANSPORT
from factory.registry import register
from factory.roadmap import discovery
from factory.roadmap.schedule import schedule_id_for
from factory.roadmap.workflow import RoadmapSpecStatus, RoadmapStatus
from factory.roadmap.models import SpecState
from tests.fake_schedules import SCHEDULE_CREATED_AT, action_results

SPECS_ROOT = "/srv/factory/ergane/specs"
#: What a fake schedule ticks at, unless a test says otherwise. Every fake in
#: this tree must supply one: an unreadable cadence resolves to `unknown`, which
#: the reader tolerates by design, so a fake without one exercises nothing.
DEFAULT_CADENCE = timedelta(minutes=5)
BARE_ID = "roadmap-specs"
RUN_PREFIX = "roadmap-specs-"
OLDER_RUN = "roadmap-specs-2026-08-15T14:00:00Z"
NEWEST_RUN = "roadmap-specs-2026-08-15T15:00:00Z"
#: Named by an operator's hand; nothing maps a specs root to it, which is why
#: discovery matches on the action's workflow id and never on this string
#: (plan trap 3). It appears here only as seed data.
SCHEDULE_ID = "ergane-roadmap"


# --- the floor ---------------------------------------------------------------


def _status_document() -> RoadmapStatus:
    return RoadmapStatus(
        specs=[
            RoadmapSpecStatus(
                spec_dir="011-agent-sandbox",
                state=SpecState.READY,
                dispatchable=True,
                blockers=[],
                landed=False,
                unlanded=[],
            )
        ],
        running=["011-agent-sandbox"],
        parked=[],
        max_concurrent_epics=1,
        max_concurrent_nodes=1,
        paused=False,
    )


@dataclass
class FakeSchedule:
    """One schedule, with the paused flag the handle mutates and reads back.

    The last three dials are what it has *done* rather than what it declares
    (085/US1). They default to a schedule created but never ticked, which is a
    real state and the one a fresh `ergane init` is in; a test that means a
    ticking schedule seeds `recent_action_starts` and says so.
    """

    id: str
    action_workflow_id: str
    paused: bool = False
    next_action_times: list[datetime] = field(default_factory=list)
    cadence: timedelta = DEFAULT_CADENCE
    skipped_overlap: int = 0
    #: Ticks that actually started, oldest first, as the SDK orders them.
    recent_action_starts: list[datetime] = field(default_factory=list)
    created_at: datetime = SCHEDULE_CREATED_AT


class _FakeScheduleHandle:
    def __init__(self, client: "FakeTemporalClient", schedule: FakeSchedule) -> None:
        self._client = client
        self._schedule = schedule

    async def describe(self) -> Any:
        return SimpleNamespace(
            id=self._schedule.id,
            schedule=SimpleNamespace(
                # The real SDK action type: `action.id` is the field discovery
                # matches on, not a shape invented for this test.
                action=ScheduleActionStartWorkflow(
                    "RoadmapWorkflow",
                    id=self._schedule.action_workflow_id,
                    task_queue="ergane",
                ),
                state=SimpleNamespace(paused=self._schedule.paused, note=None),
                # The real SDK spec type, for the same reason: the cadence
                # discovery reads is `spec.intervals[0].every`, the field
                # `describe_schedule` already decodes off this same object.
                spec=ScheduleSpec(
                    intervals=[ScheduleIntervalSpec(every=self._schedule.cadence)]
                ),
            ),
            info=SimpleNamespace(
                next_action_times=list(self._schedule.next_action_times),
                num_actions_skipped_overlap=self._schedule.skipped_overlap,
                recent_actions=action_results(self._schedule.recent_action_starts),
                created_at=self._schedule.created_at,
            ),
        )

    async def pause(self, *, note: str | None = None) -> None:
        self._client.schedule_calls.append(("pause", self._schedule.id))
        self._schedule.paused = True

    async def unpause(self, *, note: str | None = None) -> None:
        self._client.schedule_calls.append(("unpause", self._schedule.id))
        self._schedule.paused = False


class _FakeWorkflowHandle:
    def __init__(self, client: "FakeTemporalClient", workflow_id: str) -> None:
        self._client = client
        self.id = workflow_id

    async def describe(self) -> Any:
        self._client.described.append(self.id)
        if self.id not in self._client.workflows:
            raise RPCError("workflow not found", RPCStatusCode.NOT_FOUND, b"")
        return SimpleNamespace(
            id=self.id,
            workflow_type="RoadmapWorkflow",
            status=self._client.workflows[self.id].close_status,
            start_time=self._client.workflows[self.id].start_time,
        )

    async def query(self, name: str, *args: Any, **kwargs: Any) -> Any:
        self._client.queried.append((self.id, name))
        return self._client.workflows[self.id].status

    async def signal(self, name: str, *args: Any, **kwargs: Any) -> None:
        workflow = self._client.workflows.get(self.id)
        if (
            workflow is not None
            and workflow.close_status is not WorkflowExecutionStatus.RUNNING
        ):
            # What the server answers for a signal to a closed run.
            raise RPCError(
                "workflow execution already completed", RPCStatusCode.NOT_FOUND, b""
            )
        self._client.signals.append((self.id, name))


@dataclass
class FakeWorkflow:
    status: RoadmapStatus
    start_time: datetime
    close_status: WorkflowExecutionStatus = WorkflowExecutionStatus.RUNNING


class _AsyncIter:
    def __init__(self, items: Iterable[Any]) -> None:
        self._items = list(items)

    def __aiter__(self) -> AsyncIterator[Any]:
        async def gen() -> AsyncIterator[Any]:
            for item in self._items:
                yield item

        return gen()


class FakeTemporalClient:
    """Just enough Temporal to resolve a roadmap and act on what owns it."""

    def __init__(
        self,
        *,
        workflows: dict[str, FakeWorkflow] | None = None,
        schedules: list[FakeSchedule] | None = None,
        schedules_unimplemented: bool = False,
        listing_unimplemented: bool = False,
    ) -> None:
        self.workflows = dict(workflows or {})
        self.schedules = list(schedules or [])
        self._schedules_unimplemented = schedules_unimplemented
        self._listing_unimplemented = listing_unimplemented
        self.described: list[str] = []
        self.queried: list[tuple[str, str]] = []
        self.signals: list[tuple[str, str]] = []
        self.schedule_calls: list[tuple[str, str]] = []
        self.schedule_lists = 0
        self.workflow_list_queries: list[str | None] = []

    def get_workflow_handle(self, workflow_id: str, **kwargs: Any) -> _FakeWorkflowHandle:
        return _FakeWorkflowHandle(self, workflow_id)

    def get_schedule_handle(self, schedule_id: str) -> _FakeScheduleHandle:
        for schedule in self.schedules:
            if schedule.id == schedule_id:
                return _FakeScheduleHandle(self, schedule)
        raise AssertionError(f"no such schedule seeded: {schedule_id}")

    async def list_schedules(self, query: str | None = None, **kwargs: Any) -> _AsyncIter:
        self.schedule_lists += 1
        if self._schedules_unimplemented:
            raise RPCError(
                "Method temporal.api.workflowservice.v1.WorkflowService/ListSchedules "
                "is unimplemented",
                RPCStatusCode.UNIMPLEMENTED,
                b"",
            )
        return _AsyncIter(SimpleNamespace(id=s.id) for s in self.schedules)

    def list_workflows(self, query: str | None = None, **kwargs: Any) -> _AsyncIter:
        self.workflow_list_queries.append(query)
        if self._listing_unimplemented:
            raise RPCError(
                "Method temporal.api.workflowservice.v1.WorkflowService/"
                "ListWorkflowExecutions is unimplemented",
                RPCStatusCode.UNIMPLEMENTED,
                b"",
            )
        prefix = _prefix_from(query)
        return _AsyncIter(
            SimpleNamespace(
                id=wf_id, start_time=wf.start_time, status=wf.close_status
            )
            for wf_id, wf in sorted(self.workflows.items())
            if prefix is None or wf_id.startswith(prefix)
        )


def _prefix_from(query: str | None) -> str | None:
    """Honour a `WorkflowId STARTS_WITH "..."` filter, the only one sent."""
    if query is None:
        return None
    assert "STARTS_WITH" in query, f"unexpected list filter: {query}"
    return query.split('"')[1]


@pytest.fixture
def fake_temporal(monkeypatch: pytest.MonkeyPatch) -> Callable[..., FakeTemporalClient]:
    def setup(**kwargs: Any) -> FakeTemporalClient:
        client = FakeTemporalClient(**kwargs)

        async def _connect(target_host: str, **connect_kwargs: Any) -> FakeTemporalClient:
            return client

        monkeypatch.setattr(temporalio.client.Client, "connect", _connect)
        return client

    return setup


def _at(hour: int) -> datetime:
    return datetime(2026, 8, 15, hour, 0, 0, tzinfo=timezone.utc)


def _just_ticked() -> list[datetime]:
    """A tick that actually started a moment ago, as `recent_actions` carries it.

    Relative to the wall clock, unlike every other stamp in this module, and
    deliberately: 085 made the schedule's rendered state a judgement about *how
    long since a tick started*, so a fixed last-start would read `running` the
    day it was written and `starved` every day after. The floor around it stays
    2026-08-15 — those are ids and next-tick times, which are data — while this
    is the one fact whose age is the point.
    """
    return [datetime.now(timezone.utc) - timedelta(seconds=30)]


def scheduled_floor(
    setup: Callable[..., FakeTemporalClient], **kwargs: Any
) -> FakeTemporalClient:
    """The 2026-08-15 floor: two timestamped runs, a schedule, no bare workflow.

    The schedule is *ticking*: it started a run half a minute ago, so it renders
    `(running)` on its own merits rather than because nothing paused it. A
    schedule seeded with no starts at all is a different floor — and, once its
    creation is more than a grace window old, a starved one.
    """
    return setup(
        workflows={
            OLDER_RUN: FakeWorkflow(_status_document(), _at(14)),
            NEWEST_RUN: FakeWorkflow(_status_document(), _at(15)),
        },
        schedules=[
            FakeSchedule(
                id=SCHEDULE_ID,
                action_workflow_id=BARE_ID,
                next_action_times=[_at(16)],
                recent_action_starts=_just_ticked(),
            )
        ],
        **kwargs,
    )


# --- the CLI -----------------------------------------------------------------


class Run(NamedTuple):
    code: int
    stdout: str
    stderr: str


def invoke(*argv: str) -> Run:
    old_stdout, old_stderr = sys.stdout, sys.stderr
    buf_out, buf_err = io.StringIO(), io.StringIO()
    try:
        sys.stdout, sys.stderr = buf_out, buf_err
        try:
            code = main_module.main(list(argv))
        except SystemExit as exit_request:
            code = 0 if exit_request.code is None else int(exit_request.code)
    finally:
        sys.stdout, sys.stderr = old_stdout, old_stderr
    return Run(code, buf_out.getvalue(), buf_err.getvalue())


# ============================================================================
# T001 / US2-S1 — status finds the schedule-driven run
# ============================================================================


def test_status_reports_the_newest_run_and_names_both(
    fake_temporal: Callable[..., FakeTemporalClient],
) -> None:
    """US2-S1: the newest run's status, naming the run id and the schedule.

    Two timestamped runs are seeded; the 15:00 one is newer, and it is the one
    queried. Verbatim stdout of this run:

        schedule: ergane-roadmap (running)
        run: roadmap-specs-2026-08-15T15:00:00Z
        next tick: 2026-08-15T16:00:00+00:00
        dispatch: running
        concurrency: 1 epic(s), 1 node(s)
        running: 011-agent-sandbox
        parked: 0
        specs:
          [*] 011-agent-sandbox: ready (landed=False, promoted=False)
    """
    client = scheduled_floor(fake_temporal)

    result = invoke("roadmap", "status", SPECS_ROOT)

    assert result.code == 0, result.stderr
    assert f"run: {NEWEST_RUN}" in result.stdout
    assert f"schedule: {SCHEDULE_ID}" in result.stdout
    # The status document itself, not merely the disposition.
    assert "running: 011-agent-sandbox" in result.stdout
    # It queried the newest run and nothing else.
    assert client.queried == [(NEWEST_RUN, "roadmap_status")]
    # And it did not invent the schedule id: it read the action's workflow id.
    assert client.schedule_lists == 1


@pytest.mark.parametrize(
    "close_status",
    [
        WorkflowExecutionStatus.FAILED,
        WorkflowExecutionStatus.TERMINATED,
        WorkflowExecutionStatus.TIMED_OUT,
        WorkflowExecutionStatus.CANCELED,
    ],
)
def test_status_says_when_the_run_it_quotes_is_dead(
    fake_temporal: Callable[..., FakeTemporalClient],
    close_status: WorkflowExecutionStatus,
) -> None:
    """A closed run still answers its query, with the last thing it knew.

    Printed alone, `dispatch: running` told an operator that a roadmap which had
    failed four hours earlier was healthy.
    """
    client = scheduled_floor(fake_temporal)
    client.workflows[NEWEST_RUN].close_status = close_status

    result = invoke("roadmap", "status", SPECS_ROOT)

    assert result.code == 0, result.stderr
    lines = result.stdout.splitlines()
    assert lines[lines.index("dispatch: running") - 1] == (
        f"last run: closed {close_status.name}"
    )


@pytest.mark.parametrize(
    "close_status",
    [
        WorkflowExecutionStatus.RUNNING,
        WorkflowExecutionStatus.COMPLETED,
        WorkflowExecutionStatus.CONTINUED_AS_NEW,
    ],
)
def test_status_adds_nothing_about_a_run_that_is_open_or_finished(
    fake_temporal: Callable[..., FakeTemporalClient],
    close_status: WorkflowExecutionStatus,
) -> None:
    """Finished is the ordinary state of a scheduled run between two ticks."""
    client = scheduled_floor(fake_temporal)
    client.workflows[NEWEST_RUN].close_status = close_status

    result = invoke("roadmap", "status", SPECS_ROOT)

    assert result.code == 0, result.stderr
    assert "last run" not in result.stdout


def test_status_names_the_schedules_paused_state_and_next_tick(
    fake_temporal: Callable[..., FakeTemporalClient],
) -> None:
    """US2-S1: paused/running belongs to the schedule when the schedule owns dispatch.

    Verbatim first line of stdout with the schedule paused:

        schedule: ergane-roadmap (paused)
    """
    client = scheduled_floor(fake_temporal)
    client.schedules[0].paused = True

    result = invoke("roadmap", "status", SPECS_ROOT)

    assert result.code == 0, result.stderr
    assert f"schedule: {SCHEDULE_ID} (paused)" in result.stdout
    assert "next tick: 2026-08-15T16:00:00+00:00" in result.stdout


# ============================================================================
# T002 / US2-S2 — pause pauses the schedule, read back
# ============================================================================


def test_pause_pauses_the_schedule_not_the_run(
    fake_temporal: Callable[..., FakeTemporalClient],
) -> None:
    """US2-S2 and plan trap 2: the schedule owns dispatch, so the schedule is paused.

    The proof is the schedule read back, never the verb's own report — a verb
    that signalled the run would print success while the next tick started a
    fresh run and dispatch continued. Verbatim stdout:

        paused schedule ergane-roadmap: the schedule owns dispatch, so no further run will start
    """
    client = scheduled_floor(fake_temporal)
    assert client.schedules[0].paused is False

    result = invoke("roadmap", "pause", SPECS_ROOT)

    assert result.code == 0, result.stderr
    # Read the schedule back.
    assert client.schedules[0].paused is True
    assert client.schedule_calls == [("pause", SCHEDULE_ID)]
    # The run was not signalled: pausing it would have been the lie.
    assert client.signals == []
    # The human output says the schedule, not merely the run, was paused.
    assert "schedule" in result.stdout
    assert SCHEDULE_ID in result.stdout


# ============================================================================
# T003 / US2-S3 — resume unpauses the schedule, read back
# ============================================================================


def test_resume_unpauses_the_schedule_symmetrically(
    fake_temporal: Callable[..., FakeTemporalClient],
) -> None:
    """US2-S3: the symmetric unpause, read back off the schedule.

    Verbatim stdout:

        resumed schedule ergane-roadmap: the schedule owns dispatch, so the next tick will start a run
    """
    client = scheduled_floor(fake_temporal)
    client.schedules[0].paused = True

    result = invoke("roadmap", "resume", SPECS_ROOT)

    assert result.code == 0, result.stderr
    assert client.schedules[0].paused is False
    assert client.schedule_calls == [("unpause", SCHEDULE_ID)]
    assert client.signals == []
    assert SCHEDULE_ID in result.stdout


def test_pause_then_resume_round_trips_the_schedules_paused_state(
    fake_temporal: Callable[..., FakeTemporalClient],
) -> None:
    """SC-002's round trip: pause, read back paused; resume, read back running."""
    client = scheduled_floor(fake_temporal)

    assert invoke("roadmap", "pause", SPECS_ROOT).code == 0
    assert client.schedules[0].paused is True
    assert invoke("roadmap", "resume", SPECS_ROOT).code == 0
    assert client.schedules[0].paused is False


# ============================================================================
# T004 / US2-S4 — the bare-workflow floor is byte-identical to today
# ============================================================================


def bare_floor(setup: Callable[..., FakeTemporalClient]) -> FakeTemporalClient:
    """A `roadmap start` workflow and no schedule at all."""
    return setup(workflows={BARE_ID: FakeWorkflow(_status_document(), _at(9))})


def test_bare_workflow_status_output_is_unchanged(
    fake_temporal: Callable[..., FakeTemporalClient],
) -> None:
    """US2-S4: no schedule, so no disposition — the pre-046 rendering, byte for byte.

    085/US3 renamed the first line: it said `roadmap: running` while the block
    below it said `running: …` about the epic list and, on a schedule-driven
    floor, `schedule: … (running)` above it said it about the schedule. It names
    dispatch now, the word `ergane status` already used for that fact (FR-012).
    The assertion stays an equality — that is what this control is worth, and
    weakening it to a containment to absorb the rename would be a regression
    dressed as a fix (085 plan, trap 14).

    Verbatim stdout:

        dispatch: running
        concurrency: 1 epic(s), 1 node(s)
        running: 011-agent-sandbox
        parked: 0
        specs:
          [*] 011-agent-sandbox: ready (landed=False, promoted=False)
    """
    client = bare_floor(fake_temporal)

    result = invoke("roadmap", "status", SPECS_ROOT)

    assert result.code == 0, result.stderr
    assert result.stdout == (
        "dispatch: running\n"
        "concurrency: 1 epic(s), 1 node(s)\n"
        "running: 011-agent-sandbox\n"
        "parked: 0\n"
        "specs:\n"
        "  [*] 011-agent-sandbox: ready (landed=False, promoted=False)\n"
    )
    assert "schedule" not in result.stdout
    assert client.queried == [(BARE_ID, "roadmap_status")]
    # The bare rung hit, so the ladder never climbed: no schedule was listed.
    assert client.schedule_lists == 0
    assert client.workflow_list_queries == []


def test_a_bare_run_in_a_state_this_client_cannot_name_is_still_found(
    fake_temporal: Callable[..., FakeTemporalClient], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A newer server can pause a run, and the client then fails to describe it.
    The run is open all the same, and it answers its query."""
    client = bare_floor(fake_temporal)

    async def describe(self: _FakeWorkflowHandle) -> Any:
        raise ValueError("8 is not a valid WorkflowExecutionStatus")

    monkeypatch.setattr(_FakeWorkflowHandle, "describe", describe)

    result = invoke("roadmap", "status", SPECS_ROOT)

    assert result.code == 0, result.stderr
    assert "running: 011-agent-sandbox" in result.stdout
    assert client.queried == [(BARE_ID, "roadmap_status")]


def test_bare_workflow_status_json_is_the_query_result_verbatim(
    fake_temporal: Callable[..., FakeTemporalClient],
) -> None:
    """US2-S4: `--json` still prints the query result verbatim, as its help says."""
    bare_floor(fake_temporal)

    result = invoke("roadmap", "status", SPECS_ROOT, "--json")

    assert result.code == 0, result.stderr
    assert result.stdout == json.dumps(asdict(_status_document()), indent=2) + "\n"


def test_bare_workflow_pause_and_resume_signal_the_workflow_silently(
    fake_temporal: Callable[..., FakeTemporalClient],
) -> None:
    """US2-S4: the signals, the silence, and the exit codes are today's."""
    client = bare_floor(fake_temporal)

    pause = invoke("roadmap", "pause", SPECS_ROOT)
    resume = invoke("roadmap", "resume", SPECS_ROOT)

    assert (pause.code, pause.stdout, pause.stderr) == (0, "", "")
    assert (resume.code, resume.stdout, resume.stderr) == (0, "", "")
    assert client.signals == [
        (BARE_ID, "pause_roadmap"),
        (BARE_ID, "resume_roadmap"),
    ]
    assert client.schedule_calls == []


def test_bare_workflow_promote_signals_the_workflow(
    fake_temporal: Callable[..., FakeTemporalClient],
) -> None:
    """US2-S4: `promote` rides the same resolution and is unchanged on a bare floor."""
    client = bare_floor(fake_temporal)

    result = invoke("roadmap", "promote", SPECS_ROOT, "--spec", "011-agent-sandbox")

    assert (result.code, result.stdout, result.stderr) == (0, "", "")
    assert client.signals == [(BARE_ID, "promote_spec")]


# ============================================================================
# The board is what the run read, and the files may have moved since
# ============================================================================


def _corpus(tmp_path: Path, **states: str) -> str:
    root = tmp_path / "specs"
    for spec_dir, state in states.items():
        directory = root / spec_dir
        directory.mkdir(parents=True)
        (directory / "spec.md").write_text(f"---\nstate: {state}\n---\n\n# A spec\n")
    return str(root)


def _read_as(spec_dir: str, state: SpecState, **dials: Any) -> RoadmapSpecStatus:
    return RoadmapSpecStatus(
        spec_dir=spec_dir,
        state=state,
        dispatchable=state is SpecState.READY,
        blockers=[],
        landed=False,
        unlanded=[],
        **dials,
    )


def _status_after(
    setup: Callable[..., FakeTemporalClient],
    specs_root: str,
    specs: list[RoadmapSpecStatus],
    *,
    floor: Callable[..., FakeTemporalClient] = scheduled_floor,
    run_id: str = NEWEST_RUN,
    close_status: WorkflowExecutionStatus = WorkflowExecutionStatus.RUNNING,
) -> list[str]:
    client = floor(setup)
    client.workflows[run_id].status = replace(_status_document(), specs=specs)
    client.workflows[run_id].close_status = close_status
    result = invoke("roadmap", "status", specs_root)
    assert result.code == 0, result.stderr
    lines = result.stdout.splitlines()
    return lines[lines.index("specs:") + 1 :]


def test_status_says_when_the_file_has_changed_since_the_run_read_it(
    fake_temporal: Callable[..., FakeTemporalClient], tmp_path: Path
) -> None:
    """133 was flipped to ready and landed, and the board went on saying draft.

    The operator took the edit for a failed one. The run was right about what it
    would do and gave the wrong reason.
    """
    root = _corpus(tmp_path, **{"132-same": "ready", "133-flipped": "ready"})

    lines = _status_after(
        fake_temporal,
        root,
        [_read_as("132-same", SpecState.READY), _read_as("133-flipped", SpecState.DRAFT)],
    )

    assert lines[:2] == [
        "  [*] 132-same: ready (landed=False, promoted=False)",
        "  [ ] 133-flipped: draft (landed=False, promoted=False)"
        " — the file says ready, this run read draft",
    ]
    assert len(lines) == 3
    assert "when one of its epics ends" in lines[2]
    assert "ergane roadmap rescan" in lines[2]


@pytest.mark.parametrize(
    ("floor", "run_id", "named"),
    [(scheduled_floor, NEWEST_RUN, SCHEDULE_ID), (bare_floor, BARE_ID, "roadmap start")],
)
def test_a_run_that_has_ended_is_not_said_to_read_again(
    fake_temporal: Callable[..., FakeTemporalClient],
    tmp_path: Path,
    floor: Callable[..., FakeTemporalClient],
    run_id: str,
    named: str,
) -> None:
    lines = _status_after(
        fake_temporal,
        _corpus(tmp_path, **{"133-flipped": "ready"}),
        [_read_as("133-flipped", SpecState.DRAFT)],
        floor=floor,
        run_id=run_id,
        close_status=WorkflowExecutionStatus.COMPLETED,
    )

    assert named in lines[-1]
    assert "rescan" not in lines[-1]


@pytest.mark.parametrize(
    ("floor", "run_id", "running", "named"),
    [
        (bare_floor, BARE_ID, [], "only after `ergane roadmap resume`"),
        (bare_floor, BARE_ID, ["011-x"], "when one of its epics ends, or after `ergane"),
        # Under a schedule the verb releases the schedule, and not this run.
        (scheduled_floor, NEWEST_RUN, [], "only after it is resumed"),
    ],
    ids=["idle", "an epic running", "scheduled"],
)
def test_a_paused_run_is_not_said_to_read_again_on_a_rescan(
    fake_temporal: Callable[..., FakeTemporalClient],
    tmp_path: Path,
    floor: Callable[..., FakeTemporalClient],
    run_id: str,
    running: list[str],
    named: str,
) -> None:
    """A rescan does not wake one, so the operator would see nothing change."""
    root = _corpus(tmp_path, **{"133-flipped": "ready"})
    floor(fake_temporal).workflows[run_id].status = replace(
        _status_document(),
        specs=[_read_as("133-flipped", SpecState.DRAFT)],
        running=running,
        paused=True,
    )

    last = invoke("roadmap", "status", root).stdout.splitlines()[-1]

    assert named in last
    assert "rescan" not in last


def test_status_names_the_ready_specs_the_run_has_not_read(
    fake_temporal: Callable[..., FakeTemporalClient], tmp_path: Path
) -> None:
    root = _corpus(
        tmp_path,
        **{"132-same": "ready", "140-new": "ready", "141-idea": "draft", "142-old": "landed"},
    )

    lines = _status_after(
        fake_temporal, root, [_read_as("132-same", SpecState.READY)]
    )

    assert lines[1] == "not yet read by this run: 140-new, and 2 that are not ready"


@pytest.mark.parametrize(
    ("files", "spec"),
    [
        ({"133-x": "ready"}, _read_as("133-x", SpecState.READY)),
        # A promotion is held by the run, and the file is meant to say draft.
        ({"133-x": "draft"}, _read_as("133-x", SpecState.READY, promoted=True)),
        ({}, _read_as("133-x", SpecState.READY)),
    ],
    ids=["same", "promoted", "no tree"],
)
def test_status_adds_nothing_when_the_tree_has_nothing_to_say(
    fake_temporal: Callable[..., FakeTemporalClient],
    tmp_path: Path,
    files: dict[str, str],
    spec: RoadmapSpecStatus,
) -> None:
    lines = _status_after(fake_temporal, _corpus(tmp_path, **files), [spec])

    assert lines == [f"  [*] 133-x: ready (landed=False, promoted={spec.promoted})"]


def test_another_repositorys_corpus_gets_one_line_and_no_comparison(
    fake_temporal: Callable[..., FakeTemporalClient], tmp_path: Path
) -> None:
    """Every `specs/` folder has the same roadmap id, whichever repository it is in."""
    root = _corpus(tmp_path, **{"001-theirs": "ready", "002-theirs": "draft"})

    lines = _status_after(fake_temporal, root, [_read_as("133-ours", SpecState.READY)])

    assert lines[1:] == [f"this run reads another specs tree than {root}"]


def test_a_corpus_that_will_not_parse_costs_the_comparison_only(
    fake_temporal: Callable[..., FakeTemporalClient], tmp_path: Path
) -> None:
    root = _corpus(tmp_path, **{"133-x": "no-such-state"})

    lines = _status_after(fake_temporal, root, [_read_as("133-x", SpecState.READY)])

    assert lines[0] == "  [*] 133-x: ready (landed=False, promoted=False)"
    assert len(lines) == 2 and root in lines[1]


# ============================================================================
# The dials in the manifest are not the dials a schedule passes to its runs
# ============================================================================


def _repo(tmp_path: Path, manifest_tail: str, *, spec: str = "011-agent-sandbox") -> Path:
    repo = Path(_corpus(tmp_path, **{spec: "ready"})).parent
    (repo / "ergane.yaml").write_text(
        "version: 1\nruntime: bwrap\ngates:\n  test: pytest -q\n" + manifest_tail
    )
    return repo


def _dial_lines(repo: Path) -> list[str]:
    result = invoke("roadmap", "status", str(repo / "specs"))
    assert "dispatch: running" in result.stdout, result.stderr
    return [line for line in result.stdout.splitlines() if "ergane.yaml" in line]


TWO_BY_THREE = "roadmap:\n  max_concurrent_epics: 2\n  max_concurrent_nodes: 3\n"
ONE_BY_ONE = "roadmap:\n  max_concurrent_epics: 1\n  max_concurrent_nodes: 1\n"


def test_status_says_when_the_run_and_the_manifest_hold_different_dials(
    fake_temporal: Callable[..., FakeTemporalClient], tmp_path: Path
) -> None:
    """The edit was made, committed and read back, and the roadmap kept building
    one epic at a time, because only `ergane init` moves it onto the schedule."""
    repo = _repo(tmp_path, TWO_BY_THREE)
    register("ours", repo)
    client = scheduled_floor(fake_temporal)
    client.schedules[0].id = schedule_id_for("ours")

    [line] = _dial_lines(repo)

    assert "2 epic(s), 3 node(s)" in line
    assert "1 epic(s), 1 node(s)" in line
    # The run that is open keeps its dials after `init` too, so the line stands.
    assert f"`ergane init` in {repo}, unless that is done already, and the next run" in line


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file permission bits")
def test_a_specs_folder_nobody_can_read_costs_the_dials_line_only(
    fake_temporal: Callable[..., FakeTemporalClient], tmp_path: Path
) -> None:
    repo = _repo(tmp_path, TWO_BY_THREE)
    scheduled_floor(fake_temporal)
    (repo / "specs").chmod(0)
    try:
        assert _dial_lines(repo) == []
    finally:
        (repo / "specs").chmod(0o755)


def test_init_in_another_checkout_is_said_to_need_the_edit_first(
    fake_temporal: Callable[..., FakeTemporalClient], tmp_path: Path
) -> None:
    """`init` there copies that checkout's manifest, which may still say the old dials."""
    typed = _repo(tmp_path / "typed", TWO_BY_THREE)
    managed = _repo(tmp_path / "managed", ONE_BY_ONE)
    register("ours", managed)
    client = scheduled_floor(fake_temporal)
    client.schedules[0].id = schedule_id_for("ours")

    [line] = _dial_lines(typed)

    assert f"`ergane init` in {managed} once its ergane.yaml says the same" in line


def test_a_schedule_ergane_did_not_make_is_not_sent_to_init(
    fake_temporal: Callable[..., FakeTemporalClient], tmp_path: Path
) -> None:
    """`init` would create a second schedule beside a hand-named one."""
    repo = _repo(tmp_path, TWO_BY_THREE)
    register("ours", repo)
    scheduled_floor(fake_temporal)

    [line] = _dial_lines(repo)

    assert "ergane init" not in line
    assert f"arguments of schedule {SCHEDULE_ID}" in line


@pytest.mark.parametrize(
    ("floor", "manifest", "spec"),
    [
        # `roadmap start --max-concurrent-epics` differs on purpose.
        (bare_floor, TWO_BY_THREE, "011-agent-sandbox"),
        (scheduled_floor, ONE_BY_ONE, "011-agent-sandbox"),
        (scheduled_floor, "", "011-agent-sandbox"),
        (scheduled_floor, "roadmap: 7\n", "011-agent-sandbox"),
        # The run reads another repository's specs, so these are not its dials.
        (scheduled_floor, TWO_BY_THREE, "001-another-repository"),
    ],
    ids=["started by hand", "same", "undeclared", "unreadable", "another tree"],
)
def test_nothing_is_said_of_dials_that_have_not_drifted(
    fake_temporal: Callable[..., FakeTemporalClient],
    tmp_path: Path,
    floor: Callable[..., FakeTemporalClient],
    manifest: str,
    spec: str,
) -> None:
    repo = _repo(tmp_path, manifest, spec=spec)
    floor(fake_temporal)

    assert _dial_lines(repo) == []


# ============================================================================
# T005 / US2-S5 — the refusal names every rung, in the order tried
# ============================================================================


@pytest.mark.parametrize(
    ("floor", "run_id"), [(scheduled_floor, NEWEST_RUN), (bare_floor, BARE_ID)]
)
def test_rescan_signals_the_open_run_and_says_nothing(
    fake_temporal: Callable[..., FakeTemporalClient],
    floor: Callable[..., FakeTemporalClient],
    run_id: str,
) -> None:
    client = floor(fake_temporal)

    result = invoke("roadmap", "rescan", SPECS_ROOT)

    assert result.code == 0, result.stderr
    assert client.signals == [(run_id, "rescan")]
    assert result.stdout == result.stderr == ""


@pytest.mark.parametrize("paused", [False, True])
def test_rescan_with_no_open_run_says_the_schedule_will_read_the_corpus(
    fake_temporal: Callable[..., FakeTemporalClient], paused: bool
) -> None:
    """Between two ticks there is no run to wake, and none is needed."""
    client = scheduled_floor(fake_temporal)
    client.workflows[NEWEST_RUN].close_status = WorkflowExecutionStatus.COMPLETED
    client.schedules[0].paused = paused

    result = invoke("roadmap", "rescan", SPECS_ROOT)

    assert result.code == 0, result.stderr
    assert result.stderr == ""
    assert SCHEDULE_ID in result.stdout
    assert ("ergane roadmap resume" in result.stdout) is paused
    assert client.signals == []


def test_rescan_before_the_first_tick_gives_the_same_answer(
    fake_temporal: Callable[..., FakeTemporalClient],
) -> None:
    fake_temporal(
        schedules=[FakeSchedule(id=SCHEDULE_ID, action_workflow_id=BARE_ID)]
    )

    result = invoke("roadmap", "rescan", SPECS_ROOT)

    assert result.code == 0, result.stderr
    assert SCHEDULE_ID in result.stdout


def test_rescan_of_a_finished_bare_roadmap_names_the_verb_that_starts_one(
    fake_temporal: Callable[..., FakeTemporalClient],
) -> None:
    client = bare_floor(fake_temporal)
    client.workflows[BARE_ID].close_status = WorkflowExecutionStatus.COMPLETED

    result = invoke("roadmap", "rescan", SPECS_ROOT)

    assert result.code != 0
    assert result.stdout == ""
    assert "ergane roadmap start" in result.stderr
    assert "unexpected error" not in result.stderr


NEXT_TICK = "2026-08-15T16:00:00+00:00"


def between_ticks(setup: Callable[..., FakeTemporalClient]) -> FakeTemporalClient:
    """A scheduled roadmap as it is most of the time: its last run has finished."""
    client = scheduled_floor(setup)
    client.workflows[NEWEST_RUN].close_status = WorkflowExecutionStatus.COMPLETED
    return client


def test_promote_between_two_ticks_names_the_edit_that_does_the_same_thing(
    fake_temporal: Callable[..., FakeTemporalClient],
) -> None:
    """A run holds a promotion, and between ticks there is none to hold it."""
    client = between_ticks(fake_temporal)

    result = invoke("roadmap", "promote", SPECS_ROOT, "--spec", "011-agent-sandbox")

    assert result.code == 1
    assert "unexpected error" not in result.stderr
    assert NEWEST_RUN in result.stderr
    assert "`state: ready` in 011-agent-sandbox/spec.md" in result.stderr
    assert SCHEDULE_ID in result.stderr and NEXT_TICK in result.stderr
    assert (result.stdout, client.signals) == ("", [])


def test_promote_before_the_first_tick_names_the_same_edit(
    fake_temporal: Callable[..., FakeTemporalClient],
) -> None:
    fake_temporal(
        schedules=[FakeSchedule(id=SCHEDULE_ID, action_workflow_id=BARE_ID)]
    )

    result = invoke("roadmap", "promote", SPECS_ROOT, "--spec", "011-agent-sandbox")

    assert result.code == 1
    assert "`state: ready` in 011-agent-sandbox/spec.md" in result.stderr


def test_promote_on_a_scheduled_run_says_how_long_it_lasts(
    fake_temporal: Callable[..., FakeTemporalClient],
) -> None:
    """The next run starts with no promotions, so a spec still blocked loses it."""
    client = scheduled_floor(fake_temporal)

    result = invoke("roadmap", "promote", SPECS_ROOT, "--spec", "011-agent-sandbox")

    assert result.code == 0, result.stderr
    assert client.signals == [(NEWEST_RUN, "promote_spec")]
    assert NEWEST_RUN in result.stdout
    assert "`state: ready` in 011-agent-sandbox/spec.md" in result.stdout


def test_unpark_between_two_ticks_says_the_park_is_already_gone(
    fake_temporal: Callable[..., FakeTemporalClient],
) -> None:
    """Every scheduled run starts with no parks, so there is nothing to clear."""
    client = between_ticks(fake_temporal)

    result = invoke("roadmap", "unpark", SPECS_ROOT, "--spec", "011-agent-sandbox")

    assert result.code == 0, result.stderr
    assert result.stderr == ""
    for named in (NEWEST_RUN, SCHEDULE_ID, NEXT_TICK, "011-agent-sandbox"):
        assert named in result.stdout
    assert client.signals == []


def test_unpark_after_a_hand_started_run_ended_promises_no_tick(
    fake_temporal: Callable[..., FakeTemporalClient],
) -> None:
    client = bare_floor(fake_temporal)
    client.workflows[BARE_ID].close_status = WorkflowExecutionStatus.FAILED

    result = invoke("roadmap", "unpark", SPECS_ROOT, "--spec", "011-agent-sandbox")

    assert result.code == 0, result.stderr
    assert BARE_ID in result.stdout
    assert "ergane roadmap start" in result.stdout
    assert "tick" not in result.stdout


def test_unpark_before_the_first_tick_is_still_refused(
    fake_temporal: Callable[..., FakeTemporalClient],
) -> None:
    """Nothing has run, so nothing can have been parked."""
    fake_temporal(
        schedules=[FakeSchedule(id=SCHEDULE_ID, action_workflow_id=BARE_ID)]
    )

    result = invoke("roadmap", "unpark", SPECS_ROOT, "--spec", "011-agent-sandbox")

    assert result.code == 1
    assert "has started no run yet" in result.stderr


@pytest.mark.parametrize("verb", ["promote", "unpark"])
def test_a_paused_schedule_is_named_as_the_thing_to_release_first(
    fake_temporal: Callable[..., FakeTemporalClient], verb: str
) -> None:
    """A paused schedule has a next tick time and will not keep it."""
    client = between_ticks(fake_temporal)
    client.schedules[0].paused = True

    result = invoke("roadmap", verb, SPECS_ROOT, "--spec", "011-agent-sandbox")

    said = result.stdout + result.stderr
    assert "ergane roadmap resume" in said
    assert NEXT_TICK not in said


@pytest.mark.parametrize("verb", ["pause", "resume"])
def test_pausing_a_roadmap_that_has_ended_says_so(
    fake_temporal: Callable[..., FakeTemporalClient], verb: str
) -> None:
    client = bare_floor(fake_temporal)
    client.workflows[BARE_ID].close_status = WorkflowExecutionStatus.COMPLETED

    result = invoke("roadmap", verb, SPECS_ROOT)

    assert result.code == 1
    assert "unexpected error" not in result.stderr
    assert f"run {BARE_ID} has ended" in result.stderr


@pytest.mark.parametrize("verb", ["promote", "unpark"])
def test_a_signal_the_server_refuses_for_another_reason_is_a_transport_failure(
    fake_temporal: Callable[..., FakeTemporalClient],
    monkeypatch: pytest.MonkeyPatch,
    verb: str,
) -> None:
    scheduled_floor(fake_temporal)

    async def _down(_handle: Any, _name: str, *_args: Any) -> None:
        raise RPCError("connection lost", RPCStatusCode.UNAVAILABLE, b"")

    monkeypatch.setattr(_FakeWorkflowHandle, "signal", _down)

    result = invoke("roadmap", verb, SPECS_ROOT, "--spec", "011-agent-sandbox")

    assert result.code == EXIT_TRANSPORT
    assert "connection lost" in result.stderr
    assert "state: ready" not in result.stderr
    assert "unexpected error" not in result.stderr


def test_nothing_found_names_the_bare_id_the_schedule_and_the_run_prefix(
    fake_temporal: Callable[..., FakeTemporalClient],
) -> None:
    """US2-S5 / FR-007: an empty floor refuses by naming all three lookups.

    Verbatim stderr:

        ergane: no roadmap 'specs' is running here (looked for workflow id roadmap-specs, then a schedule starting workflows named roadmap-specs*, then runs named roadmap-specs-*)
    """
    client = fake_temporal()

    result = invoke("roadmap", "status", SPECS_ROOT)

    assert result.code == 1
    assert result.stderr == (
        "ergane: no roadmap 'specs' is running here (looked for workflow id "
        "roadmap-specs, then a schedule starting workflows named "
        "roadmap-specs*, then runs named roadmap-specs-*)\n"
    )
    # In the order tried: the bare id, then the schedule, then the runs.
    order = [
        result.stderr.index("workflow id roadmap-specs"),
        result.stderr.index("a schedule starting"),
        result.stderr.index("runs named"),
    ]
    assert order == sorted(order)
    assert client.described == [BARE_ID]
    assert client.schedule_lists == 1
    assert client.workflow_list_queries == [f'WorkflowId STARTS_WITH "{RUN_PREFIX}"']


def test_a_schedule_that_starts_another_roadmap_is_not_this_roadmap(
    fake_temporal: Callable[..., FakeTemporalClient],
) -> None:
    """Discovery matches the action's workflow id, so a neighbour's schedule misses."""
    fake_temporal(
        schedules=[FakeSchedule(id="ergane-roadmap", action_workflow_id="roadmap-other")]
    )

    result = invoke("roadmap", "status", SPECS_ROOT)

    assert result.code == 1
    assert "no roadmap 'specs' is running here" in result.stderr


# ============================================================================
# A bare run that has closed owns nothing
# ============================================================================


CLOSED = (
    WorkflowExecutionStatus.COMPLETED,
    WorkflowExecutionStatus.FAILED,
    WorkflowExecutionStatus.CANCELED,
    WorkflowExecutionStatus.TERMINATED,
    WorkflowExecutionStatus.TIMED_OUT,
)


def shadowed_floor(
    setup: Callable[..., FakeTemporalClient], close_status: Any
) -> FakeTemporalClient:
    """The 2026-08-21 floor: a hand-started run, and the schedule that dispatches."""
    client = scheduled_floor(setup)
    client.workflows[BARE_ID] = FakeWorkflow(
        _status_document(), _at(9), close_status=close_status
    )
    return client


@pytest.mark.parametrize("close_status", CLOSED)
def test_a_closed_bare_run_does_not_shadow_the_owning_schedule(
    fake_temporal: Callable[..., FakeTemporalClient],
    close_status: WorkflowExecutionStatus,
) -> None:
    """`resume` signalled a run that had failed the day before, and the schedule
    stayed paused."""
    client = shadowed_floor(fake_temporal, close_status)
    client.schedules[0].paused = True

    result = invoke("roadmap", "resume", SPECS_ROOT)

    assert result.code == 0, result.stderr
    assert client.schedules[0].paused is False
    assert client.schedule_calls == [("unpause", SCHEDULE_ID)]
    assert client.signals == []


@pytest.mark.parametrize(
    "status",
    [
        WorkflowExecutionStatus.RUNNING,
        None,
        SimpleNamespace(name="A_STATUS_FROM_A_LATER_SERVER"),
    ],
    ids=["running", "no status", "unknown status"],
)
def test_only_a_run_known_to_be_closed_is_climbed_past(
    fake_temporal: Callable[..., FakeTemporalClient], status: Any
) -> None:
    client = shadowed_floor(fake_temporal, status)

    location = asyncio.run(discovery.resolve_roadmap(client, SPECS_ROOT))

    assert location.owner is discovery.RoadmapOwner.WORKFLOW
    assert location.workflow_id == BARE_ID
    assert location.closed_as is None
    assert client.schedule_lists == 0


def test_a_describe_that_fails_for_another_reason_is_not_a_closed_run(
    fake_temporal: Callable[..., FakeTemporalClient],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = shadowed_floor(fake_temporal, WorkflowExecutionStatus.FAILED)

    async def _denied(_handle: Any) -> Any:
        raise RPCError("denied", RPCStatusCode.PERMISSION_DENIED, b"")

    monkeypatch.setattr(_FakeWorkflowHandle, "describe", _denied)

    with pytest.raises(RPCError):
        asyncio.run(discovery.resolve_roadmap(client, SPECS_ROOT))


def test_a_closed_bare_run_is_still_readable_when_nothing_else_is_there(
    fake_temporal: Callable[..., FakeTemporalClient],
) -> None:
    """A roadmap started by hand drains and exits; its last state is its report."""
    client = bare_floor(fake_temporal)
    client.workflows[BARE_ID].close_status = WorkflowExecutionStatus.FAILED

    location = asyncio.run(discovery.resolve_roadmap(client, SPECS_ROOT))
    result = invoke("roadmap", "status", SPECS_ROOT)

    assert location.workflow_id == BARE_ID
    assert location.closed_as == "FAILED"
    assert location.looked_for[0] == f"workflow id {BARE_ID} (closed: FAILED)"
    assert result.code == 0, result.stderr
    assert result.stdout.startswith("last run: closed FAILED\n")


@pytest.mark.parametrize(
    ("bare_started", "expected"), [(9, NEWEST_RUN), (17, BARE_ID)]
)
def test_with_no_schedule_the_later_of_two_finished_runs_is_the_one_read(
    fake_temporal: Callable[..., FakeTemporalClient], bare_started: int, expected: str
) -> None:
    """Runs of a schedule that is gone stay listed until the server forgets them."""
    client = shadowed_floor(fake_temporal, WorkflowExecutionStatus.COMPLETED)
    client.workflows[BARE_ID].start_time = _at(bare_started)
    client.workflows[NEWEST_RUN].close_status = WorkflowExecutionStatus.COMPLETED
    client.schedules.clear()

    location = asyncio.run(discovery.resolve_roadmap(client, SPECS_ROOT))

    assert location.workflow_id == expected
    # Either way a tick started that run, and what ticks was not found.
    assert location.unowned_run == NEWEST_RUN


@pytest.mark.parametrize("listed", [WorkflowExecutionStatus.RUNNING, None])
def test_a_finished_hand_started_run_does_not_hide_an_older_run_that_is_still_open(
    fake_temporal: Callable[..., FakeTemporalClient], listed: Any
) -> None:
    """The schedule went while its last run was building, or could not be listed. A
    hand start then ended at once, with every slot taken, and `pause` said there was
    nothing to pause."""
    client = shadowed_floor(fake_temporal, WorkflowExecutionStatus.COMPLETED)
    client.workflows[BARE_ID].start_time = _at(17)
    client.schedules.clear()
    client.workflows[NEWEST_RUN].close_status = listed

    location = asyncio.run(discovery.resolve_roadmap(client, SPECS_ROOT))

    assert location.owner is discovery.RoadmapOwner.RUN
    assert (location.workflow_id, location.closed_as) == (NEWEST_RUN, None)

    client.workflows[NEWEST_RUN].close_status = WorkflowExecutionStatus.RUNNING
    paused = invoke("roadmap", "pause", SPECS_ROOT)
    unparked = invoke("roadmap", "unpark", SPECS_ROOT, "--spec", "011-agent-sandbox")

    assert (paused.code, unparked.code, unparked.stdout) == (0, 0, "")
    assert client.signals == [
        (NEWEST_RUN, "pause_roadmap"),
        (NEWEST_RUN, "unpark_spec"),
    ]


def test_a_hand_started_roadmap_that_finished_is_said_to_have_ended(
    fake_temporal: Callable[..., FakeTemporalClient],
) -> None:
    """It went on reading `dispatch: running` with an epic under it."""
    bare_floor(fake_temporal).workflows[
        BARE_ID
    ].close_status = WorkflowExecutionStatus.COMPLETED

    result = invoke("roadmap", "status", SPECS_ROOT)

    assert result.stdout.startswith("last run: closed COMPLETED\ndispatch: running\n")


# ============================================================================
# T006 / SC-004 — the control: the fix changed an outcome
# ============================================================================


def test_control_the_bare_rung_alone_reproduces_the_2026_08_15_refusal(
    fake_temporal: Callable[..., FakeTemporalClient],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """SC-004: with the discovery seam cut back to its pre-046 rung, the same
    schedule-driven floor that `test_status_reports_the_newest_run_and_names_both`
    reads reproduces the historical refusal — verbatim.

    This is the control the whole story turns on. The floor is identical; only
    the ladder differs. Verbatim stderr with the seam disabled:

        ergane: no roadmap 'specs' is running here (looked for workflow id roadmap-specs)

    which is exactly what the operator saw on 2026-08-15 with a run visible in
    `temporal workflow list`.
    """
    scheduled_floor(fake_temporal)
    monkeypatch.setattr(discovery, "LOOKUPS", (discovery.BARE_WORKFLOW_LOOKUP,))

    result = invoke("roadmap", "status", SPECS_ROOT)

    assert result.code == 1
    assert result.stderr == (
        "ergane: no roadmap 'specs' is running here "
        "(looked for workflow id roadmap-specs)\n"
    )


# ============================================================================
# Degrading honestly — the spec's Assumptions, plan trap 3
# ============================================================================


def test_status_falls_through_to_the_newest_run_when_schedules_cannot_be_listed(
    fake_temporal: Callable[..., FakeTemporalClient],
) -> None:
    """A server that does not implement ListSchedules still gets an answer.

    The spec's Assumptions: "If the Temporal server predates schedule listing,
    the verbs degrade per FR-007." Degrading means falling through to the run,
    not aborting — the run is real and the operator can read it — and saying
    which half could not be established. Verbatim stdout:

        schedule: none found (no schedule starts roadmap-specs*)
        run: roadmap-specs-2026-08-15T15:00:00Z
        dispatch: running
        concurrency: 1 epic(s), 1 node(s)
        running: 011-agent-sandbox
        parked: 0
        specs:
          [*] 011-agent-sandbox: ready (landed=False, promoted=False)
    """
    client = scheduled_floor(fake_temporal, schedules_unimplemented=True)

    result = invoke("roadmap", "status", SPECS_ROOT)

    assert result.code == 0, result.stderr
    assert f"run: {NEWEST_RUN}" in result.stdout
    assert "schedule: none found (no schedule starts roadmap-specs*)" in result.stdout
    assert client.queried == [(NEWEST_RUN, "roadmap_status")]


def test_pause_without_a_discoverable_schedule_says_what_it_could_not_do(
    fake_temporal: Callable[..., FakeTemporalClient],
) -> None:
    """Signalling a run is all that is left when no schedule can be found — and the
    operator is told, because a tick may start a fresh run (plan trap 2).

    Verbatim stderr:

        ergane: warning: no owning schedule was found for roadmap-specs, so only run roadmap-specs-2026-08-15T15:00:00Z was paused; a schedule tick would start a fresh run
    """
    client = scheduled_floor(fake_temporal, schedules_unimplemented=True)

    result = invoke("roadmap", "pause", SPECS_ROOT)

    assert result.code == 0
    assert client.signals == [(NEWEST_RUN, "pause_roadmap")]
    assert client.schedule_calls == []
    assert "no owning schedule was found" in result.stderr


def test_a_schedule_that_has_not_ticked_yet_still_reports_its_disposition(
    fake_temporal: Callable[..., FakeTemporalClient],
) -> None:
    """A schedule owns dispatch before its first tick; there is simply no run to query.

    Created just now, so it is inside its first cadence intervals and running
    rather than starved: `_find_owning_schedule` promises a never-ticked
    schedule is reported, and a `ergane init` that answered `starved` thirty
    seconds after creating a schedule would look broken to every new user (085,
    trap 10). Its creation time is therefore the wall clock's, not this module's
    fixed default — the same reason `_just_ticked` exists.

    Verbatim stdout:

        schedule: ergane-roadmap (running)
        next tick: 2026-08-15T16:00:00+00:00
        no run has started yet
    """
    fake_temporal(
        schedules=[
            FakeSchedule(
                id=SCHEDULE_ID,
                action_workflow_id=BARE_ID,
                next_action_times=[_at(16)],
                created_at=datetime.now(timezone.utc),
            )
        ]
    )

    result = invoke("roadmap", "status", SPECS_ROOT)

    assert result.code == 0, result.stderr
    assert result.stdout == (
        f"schedule: {SCHEDULE_ID} (running)\n"
        "next tick: 2026-08-15T16:00:00+00:00\n"
        "no run has started yet\n"
    )
