"""065 US2: a wedged scheduler is visible without an operator guessing.

`ergane roadmap status` and `ergane doctor` must both be able to say when a
roadmap workflow task is in failed state -- the silent-stall shape that US1
removes for null child results but that any unhandled workflow exception can
still produce.

The floor is faked at `Client.connect`, the same precedent
`tests/test_roadmap_schedule_discovery.py` and `tests/test_doctor_probes.py`
use, because the time-skipping Temporal server cannot be driven reliably into
the production "Workflow Task in failed state" query error. The *action*
objects are the real SDK `ScheduleActionStartWorkflow`, and the discovery path
under test is the real `factory.roadmap.discovery.resolve_roadmap`, so the fake
only supplies data and errors; it does not fake the ladder.
"""

from __future__ import annotations

import io
import json
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any, AsyncIterator, Callable, Iterable, NamedTuple

import pytest
import temporalio.client
from temporalio.client import (
    ScheduleActionStartWorkflow,
    ScheduleIntervalSpec,
    ScheduleSpec,
    WorkflowExecutionStatus,
    WorkflowQueryFailedError,
)
from temporalio.api.workflow.v1 import PendingWorkflowTaskInfo
from temporalio.api.workflowservice.v1 import DescribeWorkflowExecutionResponse
from temporalio.service import RPCError, RPCStatusCode

import factory.doctor.probes as probes
from factory.cli import main as main_module
from factory.doctor.models import Severity
from factory.doctor.probes import FindingReport, ServiceNotAnswering
from factory.roadmap.discovery import resolve_roadmap
from factory.roadmap.workflow import RoadmapSpecStatus, RoadmapStatus
from factory.roadmap.models import SpecState
from tests.fake_schedules import SCHEDULE_CREATED_AT, action_results

SPECS_ROOT = "/srv/factory/ergane/specs"
#: Every fake in this tree supplies a cadence: an unreadable one resolves to
#: `unknown`, which the reader tolerates by design, so a fake without one would
#: leave a verdict scenario passing while exercising no verdict.
DEFAULT_CADENCE = timedelta(minutes=5)
BARE_ID = "roadmap-specs"
RUN_PREFIX = "roadmap-specs-"
OLDER_RUN = "roadmap-specs-2026-08-15T14:00:00Z"
NEWEST_RUN = "roadmap-specs-2026-08-15T15:00:00Z"
SCHEDULE_ID = "ergane-roadmap"

WEDGED_ERROR = "Unable to query workflow due to Workflow Task in failed state."


# --- the floor (reuses the FakeTemporalClient pattern) -----------------------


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
    #: The last four dials are what the schedule has *done* (085/US1); a
    #: description silent about them cannot say whether it is really running.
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
                action=ScheduleActionStartWorkflow(
                    "RoadmapWorkflow",
                    id=self._schedule.action_workflow_id,
                    task_queue="ergane",
                ),
                state=SimpleNamespace(paused=self._schedule.paused, note=None),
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
            status=WorkflowExecutionStatus.RUNNING,
            raw_description=DescribeWorkflowExecutionResponse(
                pending_workflow_task=PendingWorkflowTaskInfo(
                    attempt=self._client.workflows[self.id].task_attempt
                )
            ),
        )

    async def query(self, name: str, *args: Any, **kwargs: Any) -> Any:
        self._client.queried.append((self.id, name))
        wf = self._client.workflows[self.id]
        if wf.query_error is not None:
            raise wf.query_error
        return wf.status


@dataclass
class FakeWorkflow:
    status: RoadmapStatus
    start_time: datetime
    query_error: Exception | None = None
    task_attempt: int = 0


class _AsyncIter:
    def __init__(self, items: Iterable[Any]) -> None:
        self._items = list(items)

    def __aiter__(self) -> AsyncIterator[Any]:
        async def gen() -> AsyncIterator[Any]:
            for item in self._items:
                yield item

        return gen()


class FakeTemporalClient:
    def __init__(
        self,
        *,
        workflows: dict[str, FakeWorkflow] | None = None,
        schedules: list[FakeSchedule] | None = None,
        connect_error: Exception | None = None,
    ) -> None:
        self.workflows = dict(workflows or {})
        self.schedules = list(schedules or [])
        self.connect_error = connect_error
        self.described: list[str] = []
        self.queried: list[tuple[str, str]] = []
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
        return _AsyncIter(SimpleNamespace(id=s.id) for s in self.schedules)

    def list_workflows(self, query: str | None = None, **kwargs: Any) -> _AsyncIter:
        self.workflow_list_queries.append(query)
        prefix = None if query == 'ExecutionStatus = "Running"' else _prefix_from(query)
        return _AsyncIter(
            SimpleNamespace(id=wf_id, start_time=wf.start_time)
            for wf_id, wf in sorted(self.workflows.items())
            if prefix is None or wf_id.startswith(prefix)
        )


def _prefix_from(query: str | None) -> str | None:
    if query is None:
        return None
    assert "STARTS_WITH" in query, f"unexpected list filter: {query}"
    return query.split('"')[1]


@pytest.fixture
def fake_temporal(monkeypatch: pytest.MonkeyPatch) -> Callable[..., FakeTemporalClient]:
    def setup(**kwargs: Any) -> FakeTemporalClient:
        client = FakeTemporalClient(**kwargs)

        async def _connect(target_host: str, **connect_kwargs: Any) -> FakeTemporalClient:
            if client.connect_error is not None:
                raise client.connect_error
            return client

        monkeypatch.setattr(temporalio.client.Client, "connect", _connect)
        return client

    return setup


def _at(hour: int) -> datetime:
    return datetime(2026, 8, 15, hour, 0, 0, tzinfo=timezone.utc)


def scheduled_floor(
    setup: Callable[..., FakeTemporalClient],
    workflows: dict[str, FakeWorkflow] | None = None,
    **kwargs: Any,
) -> FakeTemporalClient:
    """A schedule-driven floor with two timestamped runs and no bare workflow."""
    default_workflows: dict[str, FakeWorkflow] = {
        OLDER_RUN: FakeWorkflow(_status_document(), _at(14)),
        NEWEST_RUN: FakeWorkflow(_status_document(), _at(15)),
    }
    return setup(
        workflows=workflows if workflows is not None else default_workflows,
        schedules=[
            FakeSchedule(
                id=SCHEDULE_ID,
                action_workflow_id=BARE_ID,
                next_action_times=[_at(16)],
            )
        ],
        **kwargs,
    )


# --- CLI helper --------------------------------------------------------------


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
# T011 / US2-S1 — status reports a wedged roadmap and names the run and remedy
# ============================================================================


def test_status_reports_wedged_roadmap_and_names_run_and_remedy(
    fake_temporal: Callable[..., FakeTemporalClient],
) -> None:
    """US2-S1 / FR-007: a failing workflow task is rendered as a wedged roadmap.

    The message must name the failing run and tell the operator the run must be
    terminated, instead of forwarding Temporal's opaque sentence.
    """
    client = scheduled_floor(
        fake_temporal,
        workflows={
            NEWEST_RUN: FakeWorkflow(
                _status_document(),
                _at(15),
                query_error=RPCError(WEDGED_ERROR, RPCStatusCode.INVALID_ARGUMENT, b""),
            ),
        },
    )

    result = invoke("roadmap", "status", SPECS_ROOT)

    assert result.code != 0, result.stdout
    assert "wedged" in result.stderr.lower(), result.stderr
    assert NEWEST_RUN in result.stderr, result.stderr
    assert "terminate" in result.stderr.lower(), result.stderr


# ============================================================================
# The same failure in an epic, which `roadmap status` called running
# ============================================================================

EPIC = "epic-011-agent-sandbox"


def _epic(**dials: Any) -> FakeWorkflow:
    return FakeWorkflow(_status_document(), _at(15), **dials)


def _wedged() -> RPCError:
    return RPCError(WEDGED_ERROR, RPCStatusCode.INVALID_ARGUMENT, b"")


def _running_line(client: FakeTemporalClient, **epics: FakeWorkflow) -> str:
    client.workflows.update(epics)
    result = invoke("roadmap", "status", SPECS_ROOT)
    assert result.code == 0, result.stderr
    [line] = [x for x in result.stdout.splitlines() if x.startswith("running: ")]
    return line


def test_status_says_which_running_epic_is_wedged(
    fake_temporal: Callable[..., FakeTemporalClient],
) -> None:
    """101 was `running` for fifteen minutes and had never scheduled an activity.

    The number beside it is Temporal's own retry of one workflow task. Eleven of
    those cost nothing, and "attempt 11" reads as eleven paid agent runs.
    """
    client = scheduled_floor(fake_temporal)

    line = _running_line(client, **{EPIC: _epic(task_attempt=11)})

    assert line.startswith("running: 011-agent-sandbox (WEDGED: ")
    assert "workflow task retry 11, not an agent attempt" in line


@pytest.mark.parametrize("task_attempt", [0, 1, 2])
def test_a_workflow_task_that_is_only_slow_is_not_wedged(
    fake_temporal: Callable[..., FakeTemporalClient], task_attempt: int
) -> None:
    client = scheduled_floor(fake_temporal)

    line = _running_line(client, **{EPIC: _epic(task_attempt=task_attempt)})

    assert line == "running: 011-agent-sandbox"


def test_an_epic_that_cannot_be_described_keeps_its_plain_name(
    fake_temporal: Callable[..., FakeTemporalClient],
) -> None:
    assert _running_line(scheduled_floor(fake_temporal)) == "running: 011-agent-sandbox"


class TestEpicWedgeProbe:
    def test_a_wedged_epic_is_a_critical_finding_and_a_healthy_one_is_not(
        self, fake_temporal: Callable[..., FakeTemporalClient]
    ) -> None:
        fake_temporal(
            workflows={
                EPIC: _epic(query_error=_wedged()),
                "epic-012-healthy": _epic(),
                NEWEST_RUN: _epic(query_error=_wedged()),
            }
        )

        probe = probes.EpicWedgeProbe()
        [finding] = probe.evaluate(probe.gather())

        assert finding.key == f"ops/epic-wedged/{EPIC}"
        assert finding.severity == Severity.CRITICAL
        assert EPIC in finding.summary

    @pytest.mark.parametrize(
        "error",
        [
            RPCError("workflow completed", RPCStatusCode.NOT_FOUND, b""),
            # The workflow itself answered, which a wedged one cannot do.
            WorkflowQueryFailedError("no such query"),
        ],
        ids=["closed since it was listed", "refused"],
    )
    def test_an_epic_that_does_not_answer_for_another_reason_is_silent(
        self, fake_temporal: Callable[..., FakeTemporalClient], error: Exception
    ) -> None:
        fake_temporal(workflows={EPIC: _epic(query_error=error)})

        probe = probes.EpicWedgeProbe()

        assert probe.evaluate(probe.gather()) == []

    def test_an_unread_epic_is_a_skip_unless_another_is_known_to_be_wedged(
        self, fake_temporal: Callable[..., FakeTemporalClient]
    ) -> None:
        unread = RPCError("deadline exceeded", RPCStatusCode.DEADLINE_EXCEEDED, b"")
        client = fake_temporal(workflows={"epic-001-unread": _epic(query_error=unread)})
        probe = probes.EpicWedgeProbe()

        with pytest.raises(ServiceNotAnswering):
            probe.gather()

        client.workflows[EPIC] = _epic(query_error=_wedged())
        assert [f.key for f in probe.evaluate(probe.gather())] == [
            f"ops/epic-wedged/{EPIC}"
        ]

    def test_an_unreachable_server_is_a_skip(
        self, fake_temporal: Callable[..., FakeTemporalClient]
    ) -> None:
        fake_temporal(connect_error=RuntimeError("connection refused"))

        with pytest.raises(ServiceNotAnswering):
            probes.EpicWedgeProbe().gather()

    def test_the_doctor_runs_it(self) -> None:
        assert "epic-wedge" in [probe.name for probe in probes.REGISTRY]


# ============================================================================
# T012 / US2-S2 — the doctor probe reports a finding naming the wedged run
# ============================================================================


class TestRoadmapWedgeProbe:
    """US2-S2/S3/S4/S5 and Edge Cases — the wedge probe's judgment."""

    def test_wedged_roadmap_files_finding_naming_run(
        self, fake_temporal: Callable[..., FakeTemporalClient]
    ) -> None:
        """US2-S2 / FR-008: a failing workflow task becomes a doctor finding."""
        scheduled_floor(
            fake_temporal,
            workflows={
                NEWEST_RUN: FakeWorkflow(
                    _status_document(),
                    _at(15),
                    query_error=RPCError(
                        WEDGED_ERROR, RPCStatusCode.INVALID_ARGUMENT, b""
                    ),
                ),
            },
        )

        snapshot = probes.RoadmapWedgeProbe().gather()
        findings = probes.RoadmapWedgeProbe().evaluate(snapshot)

        assert len(findings) == 1
        f = findings[0]
        assert f.key == f"ops/roadmap-wedged/{NEWEST_RUN}"
        assert f.category == "ops"
        assert f.severity == Severity.CRITICAL
        assert NEWEST_RUN in f.summary
        assert "terminate" in f.summary.lower()
        assert any(NEWEST_RUN in ref for ref in f.refs)

    def test_healthy_roadmap_is_silent(
        self, fake_temporal: Callable[..., FakeTemporalClient]
    ) -> None:
        """US2-S3: a normally-running roadmap raises no finding."""
        scheduled_floor(fake_temporal)

        snapshot = probes.RoadmapWedgeProbe().gather()
        findings = probes.RoadmapWedgeProbe().evaluate(snapshot)

        assert findings == []

    def test_idle_roadmap_at_epic_cap_is_silent(
        self, fake_temporal: Callable[..., FakeTemporalClient]
    ) -> None:
        """US2-S4: idle (nothing dispatched yet because of the epic cap) is not wedged."""
        idle_status = RoadmapStatus(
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
            running=[],
            parked=[],
            max_concurrent_epics=1,
            max_concurrent_nodes=1,
            paused=False,
        )
        scheduled_floor(
            fake_temporal,
            workflows={NEWEST_RUN: FakeWorkflow(idle_status, _at(15))},
        )

        snapshot = probes.RoadmapWedgeProbe().gather()
        findings = probes.RoadmapWedgeProbe().evaluate(snapshot)

        assert findings == []

    def test_unreachable_temporal_is_service_not_answering(
        self, fake_temporal: Callable[..., FakeTemporalClient]
    ) -> None:
        """US2-S5 / FR-009: cannot reach Temporal => skipped probe, not a wedge."""
        fake_temporal(connect_error=RuntimeError("connection refused"))

        with pytest.raises(ServiceNotAnswering) as caught:
            probes.RoadmapWedgeProbe().gather()
        assert caught.value.service == "temporal"

    def test_completed_run_is_silent(
        self, fake_temporal: Callable[..., FakeTemporalClient]
    ) -> None:
        """Edge Case: a completed schedule run draining away is not a wedge."""
        scheduled_floor(
            fake_temporal,
            workflows={
                NEWEST_RUN: FakeWorkflow(
                    _status_document(), _at(15), query_error=RPCError(
                        "workflow completed", RPCStatusCode.NOT_FOUND, b""
                    )
                ),
            },
        )

        snapshot = probes.RoadmapWedgeProbe().gather()
        findings = probes.RoadmapWedgeProbe().evaluate(snapshot)

        assert findings == []
