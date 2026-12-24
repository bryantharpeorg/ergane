r"""046 US1: `ergane status` answers the morning question in one screen.

Five sections, one invocation, nothing written: the roadmap's disposition (US2's
discovery ladder, reused rather than re-derived), every running epic with its
per-story table, the ready queue with each blocked spec's blockers, the drafts
awaiting a flip, and each running epic's measured verification times.

Three things this file is deliberately built to catch, because a status command
is the shape of command a test can accidentally make unable to fail:

- **The join, not the mention.** Asserting "the epic id is in the output" passes
  whether or not anything was joined. Every section assertion here names a value
  that can only appear if the query, the corpus read, or the store read actually
  happened — a node's state *and* its attempt number, a blocker's spec dir, a
  wall-time in minutes and seconds computed from two timestamps.
- **The filter.** The fake client answers an unrecognised list filter with
  *everything*, so a `status` that forgot to ask only for running executions
  would surface the seeded COMPLETED epic and fail
  `test_only_running_epics_are_listed`.
- **The control.** The readiness-basis tests come in pairs: the same corpus, the
  same repo, differing only in whether the dependency's stories were landed.

------------------------------------------------------------------------------
The readiness basis, and the finding this story must not inherit
------------------------------------------------------------------------------

`ergane spec list` computes readiness with no `landed_for` resolver
(`factory/roadmap/cli.py`), so a dependency edge is satisfied only by the
dependency's own frontmatter attestation. `RoadmapWorkflow` injects
`landed_for=self._observed_resolver()` and therefore disagrees: it resolves
landings it has observed. Live on 2026-08-15 that read

    $ ergane spec list specs
    011-agent-sandbox    ready   blocked by: 043-runtime-root-integrity

while every story of the blocker had landed (finding
`interpreter/spec-list-reports-blockers-the-scheduler-does-not-see`). An
operator reading "blocked" plans around a blocker that is not there.

`ergane status` does not inherit that. It injects a `landed_for` resolver that
reads the target repo's own landing history through the existing
`landed_facts` reader, and it *names the basis it used* on the queue header, so
"blocked by" is never mistaken for a fact about the scheduler when it is only a
fact about frontmatter. Both halves are proved below:
`test_a_dependency_whose_stories_landed_is_not_a_blocker` with its control, and
`test_the_queue_header_names_the_readiness_basis`.

------------------------------------------------------------------------------
Verbatim tool output, run in this worktree
------------------------------------------------------------------------------

Red first. With this file committed and `factory/cli/status.py` still a
placeholder — no noun registered, so argparse refuses the verb with exit 2:

    $ uv run pytest -q tests/test_ergane_status.py
    FAILED tests/test_ergane_status.py::test_the_five_sections_render_in_order
    FAILED tests/test_ergane_status.py::test_only_running_epics_are_listed
    FAILED tests/test_ergane_status.py::test_the_epic_table_is_the_queried_document
    FAILED tests/test_ergane_status.py::test_a_schedule_driven_floor_names_the_schedule_its_state_and_its_run
    FAILED tests/test_ergane_status.py::test_an_empty_floor_says_what_it_looked_for
    FAILED tests/test_ergane_status.py::test_pace_reports_measured_attempt_wall_times
    FAILED tests/test_ergane_status.py::test_pace_carries_no_projected_completion_time
    FAILED tests/test_ergane_status.py::test_pace_counts_the_stories_that_remain
    FAILED tests/test_ergane_status.py::test_pace_says_so_when_no_attempt_has_been_recorded
    FAILED tests/test_ergane_status.py::test_a_closed_port_degrades_the_temporal_sections_and_keeps_the_rest
    FAILED tests/test_ergane_status.py::test_the_degraded_exit_code_differs_from_the_clean_one
    FAILED tests/test_ergane_status.py::test_json_carries_every_section_the_human_view_renders
    FAILED tests/test_ergane_status.py::test_json_and_the_human_view_agree_on_the_numbers
    FAILED tests/test_ergane_status.py::test_status_creates_nothing_on_a_checkout_with_no_runtime_root
    FAILED tests/test_ergane_status.py::test_status_does_not_create_an_absent_evidence_store
    FAILED tests/test_ergane_status.py::test_the_evidence_store_is_opened_read_only
    FAILED tests/test_ergane_status.py::test_a_dependency_whose_stories_landed_is_not_a_blocker
    FAILED tests/test_ergane_status.py::test_control_the_same_dependency_with_no_landings_still_blocks
    FAILED tests/test_ergane_status.py::test_the_queue_header_names_the_readiness_basis
    FAILED tests/test_ergane_status.py::test_attestation_only_is_named_as_such_when_no_repo_can_be_read
    20 failed, 1 passed in 1.07s

The one passing test is `test_the_resolver_would_have_created_the_runtime_root`
— the control for the read-only assertion. It is *supposed* to pass before and
after: it proves the mkdir side effect the status command must avoid is real.

Green, with `factory/cli/status.py` and its noun in place:

    $ uv run pytest -q tests/test_ergane_status.py
    21 passed in 1.00s

    $ uv run pytest -q
    2494 passed, 44 skipped, 4 warnings in 281.47s (0:04:41)

And live, in this worktree, against the real floor — the reason the readiness
basis is not left to inherit the finding. Three commands, one after another,
against the same corpus and the same git history:

    $ ergane spec list specs
    011-agent-sandbox                 ready     blocked by: 043-runtime-root-integrity
    033-ergane-install                ready     blocked by: 043-runtime-root-integrity, 011-agent-sandbox
    034-ergane-init                   ready     blocked by: 043-runtime-root-integrity, 033-ergane-install
    041-escalation-workflow           ready     blocked by: 033-ergane-install
    042-supervised-services           ready     blocked by: 033-ergane-install, 041-escalation-workflow
    043-runtime-root-integrity        ready

    $ ergane status          # the same six lines of the queue section
      011-agent-sandbox              ready  dispatchable
      033-ergane-install             ready  dispatchable
      034-ergane-init                ready  blocked by: 033-ergane-install
      041-escalation-workflow        ready  blocked by: 033-ergane-install
      042-supervised-services        ready  blocked by: 033-ergane-install, 041-escalation-workflow
      043-runtime-root-integrity     ready  dispatchable

    $ ergane spec landed specs/043-runtime-root-integrity
    default branch: ergane-buildout
    US1 landed at cc806be3caae (observed)
    US2 landed at 4f6ebda2194a (observed)
    US3 landed at 4eb62382ea7f (observed)
    US4 landed at ca122ad1d556 (observed)

`033-ergane-install` was reported blocked by two specs whose every story has
landed. It is not blocked, and `ergane status` says so. The floor's own control
is on the next line: `034-ergane-init` is *still* blocked by
`033-ergane-install`, because 033 has three stories and only two of them have
landed —

    $ ergane spec landed specs/033-ergane-install
    default branch: ergane-buildout
    US1 landed at 5b4351a63ec6 (observed)
    US2 landed at 2ee4e3bb1440 (observed)
    $ grep -c "^### User Story" specs/033-ergane-install/spec.md
    3

so the resolver discriminates rather than clearing everything.

The whole verb, live, in 0.57s, with a schedule owning the roadmap:

    $ ergane status
    roadmap
      schedule: ergane-roadmap (paused)
      run: roadmap-specs-2026-08-15T09:40:00Z
      next tick: 2026-08-15T20:00:00+00:00
      dispatch: running
      running: -
      parked: 0

    epics
      none running

    queue (readiness: attestation, plus landings on ergane-buildout (b193b01ca424) in <worktree>, read without fetching)
      011-agent-sandbox              ready  dispatchable
      ...

    drafts
      017-peer-channel          draft
      022-validate-calibration  draft
      024-ledger-token-honesty  draft
      032-replay-determinism    draft
      035-operator-completion   draft

    pace
      no epic is running

    real    0m0.574s
    $ ls -a | grep -E "^\.(ergane|factory)"     # after the run
    nothing created

Degraded, against a closed port, in the same worktree:

    $ TEMPORAL_ADDRESS=127.0.0.1:1 ergane status
    note: cannot reach Temporal at 127.0.0.1:1 (namespace 'factory'): Failed client connect: Server connection error: tonic::transport::Error(Transport, ConnectError(ConnectError("tcp connect error", 127.0.0.1:1, Os { code: 111, kind: ConnectionRefused, message: "Connection refused" }))); the roadmap and epics sections could not be read

    roadmap
      unavailable (see note)

    epics
      unavailable (see note)

    queue (readiness: attestation, plus landings on ergane-buildout (b193b01ca424) in <worktree>, read without fetching)
      011-agent-sandbox              ready  dispatchable
      ...
    [exit 3]
------------------------------------------------------------------------------
"""

from __future__ import annotations

import ast
import io
import json
import os
import re
import sqlite3
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any, AsyncIterator, Callable, Iterable, Mapping, NamedTuple

import pytest
import temporalio
import temporalio.client
from temporalio.client import (
    ScheduleActionStartWorkflow,
    ScheduleIntervalSpec,
    ScheduleSpec,
    WorkflowQueryFailedError,
    WorkflowQueryRejectedError,
)
from temporalio.exceptions import TemporalError
from temporalio.service import RPCError, RPCStatusCode

from factory.cli import main as main_module
from factory.cli import status as status_module
from factory.env import (
    ERGANE_ROOT_ENV,
    ERGANE_VERIFICATION_DB_PATH_ENV,
    FACTORY_ROOT_ENV,
    FACTORY_VERIFICATION_DB_PATH_ENV,
)
from factory.mergequeue.models import LandingConfig
from factory.notify.service import TEMPORAL_ADDRESS_ENV
from factory.verify.models import (
    GateResult,
    GateStatus,
    OutputCheck,
    OverallVerdict,
    VerificationForm,
    VerificationResult,
    VerificationConfig,
)
from factory.verify.store import connect as verify_connect, upsert_result
from tests.fake_schedules import SCHEDULE_CREATED_AT, action_results

DEAD_ADDRESS = "127.0.0.1:1"
#: Every fake in this tree supplies a cadence: an unreadable one resolves to
#: `unknown`, a state the reader tolerates by design, so a fake without one
#: makes a schedule-line assertion pass while measuring nothing.
DEFAULT_CADENCE = timedelta(minutes=5)

#: Named by an operator's hand in production; seed data only here, never matched
#: on (the discovery matches the action's workflow id — 046 plan trap 3).
SCHEDULE_ID = "some-operator-named-schedule"

RUNNING_SPEC = "030-running-thing"
BLOCKED_SPEC = "031-blocked-thing"
DRAFT_SPEC = "032-draft-thing"
ATTESTED_SPEC = "029-attested-thing"
FREE_SPEC = "033-free-thing"
STALE_EPIC = "999-finished-thing"


# --- the corpus ---------------------------------------------------------------


def spec_text(title: str, *, state: str | None, deps: Iterable[str] = ()) -> str:
    """One minimal, well-formed spec: frontmatter plus one parseable story."""
    front = ""
    if state is not None:
        depends = ""
        if deps:
            depends = "depends_on_landed: [" + ", ".join(deps) + "]\n"
        front = f"---\nstate: {state}\n{depends}---\n\n"
    return (
        f"{front}# Feature Specification: {title}\n\n"
        "### User Story 1 - The only story (Priority: P1)\n\n"
        "As an operator, I want the thing.\n\n"
        "**Acceptance Scenarios**:\n\n"
        "1. **Given** a floor, **When** status runs, **Then** the thing is true.\n"
    )


def plant(specs_root: Path, spec_dir: str, text: str) -> Path:
    directory = specs_root / spec_dir
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "spec.md").write_text(text, encoding="utf-8")
    return directory


@pytest.fixture
def specs_root(tmp_path: Path) -> Path:
    """The seeded corpus: a running spec, a spec blocked on it, and a draft.

    Plus an attested-landed spec and a ready spec that depends on it, so the
    queue has a dispatchable line as well as a blocked one — a render that
    printed "blocked by" for everything would pass a test that only ever seeded
    blocked specs.
    """
    root = tmp_path / "specs"
    root.mkdir()
    plant(root, RUNNING_SPEC, spec_text("Running", state="ready"))
    plant(root, BLOCKED_SPEC, spec_text("Blocked", state="ready", deps=[RUNNING_SPEC]))
    plant(root, DRAFT_SPEC, spec_text("Draft", state=None))
    plant(root, ATTESTED_SPEC, spec_text("Attested", state="landed"))
    plant(root, FREE_SPEC, spec_text("Free", state="ready", deps=[ATTESTED_SPEC]))
    return root


# --- the floor ----------------------------------------------------------------


def epic_document(nodes: dict[str, tuple[str, int]], *, epic_state: str = "RUNNING") -> dict:
    """The shape `epic_status` decodes to when queried without a result type."""
    return {
        "epic_state": epic_state,
        "nodes": {
            node_id: {
                "state": state,
                "attempt": attempt,
                "branch": f"factory/{RUNNING_SPEC}/{node_id}",
            }
            for node_id, (state, attempt) in nodes.items()
        },
    }


RUNNING_EPIC_NODES = {
    "us1": ("MERGED", 1),
    "us2": ("MERGED", 2),
    "us3": ("RUNNING", 1),
}


def roadmap_document(*, paused: bool = False) -> Any:
    """What `roadmap_status` answers — decoded without a result type, a dict."""
    return {
        "specs": [],
        "running": [RUNNING_SPEC],
        "parked": [],
        "max_concurrent_epics": 1,
        "max_concurrent_nodes": 1,
        "paused": paused,
    }


@dataclass
class FakeSchedule:
    #: The last four dials are the observed half of a description (085/US1) —
    #: what the schedule has actually done, which is what the rendered schedule
    #: line has to be true about.
    id: str
    action_workflow_id: str
    paused: bool = False
    next_action_times: list[datetime] = field(default_factory=list)
    cadence: timedelta = DEFAULT_CADENCE
    skipped_overlap: int = 0
    #: Ticks that actually started, oldest first, as the SDK orders them.
    recent_action_starts: list[datetime] = field(default_factory=list)
    created_at: datetime = SCHEDULE_CREATED_AT


@dataclass
class FakeWorkflow:
    document: Any
    status_name: str = "RUNNING"
    start_time: datetime = datetime(2026, 8, 15, 9, 0, tzinfo=timezone.utc)


class _FakeScheduleHandle:
    def __init__(self, schedule: FakeSchedule) -> None:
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
        if self.id not in self._client.workflows:
            raise RPCError("workflow not found", RPCStatusCode.NOT_FOUND, b"")
        return SimpleNamespace(
            id=self.id,
            status=SimpleNamespace(name=self._client.workflows[self.id].status_name),
        )

    async def query(self, name: str, *args: Any, **kwargs: Any) -> Any:
        self._client.queried.append((self.id, name))
        if self.id not in self._client.workflows:
            raise RPCError("workflow not found", RPCStatusCode.NOT_FOUND, b"")
        document = self._client.workflows[self.id].document
        # A workflow seeded with an exception for its document *raises* it, so a
        # refusal is expressed by seeding the real type the client raises rather
        # than by patching the query out (052 plan trap 2).
        if isinstance(document, BaseException):
            raise document
        return document

    async def signal(self, name: str, *args: Any, **kwargs: Any) -> None:  # pragma: no cover
        raise AssertionError("status must never signal anything (FR-002)")


class _HandleWhoseDescribeRaises:
    def __init__(self, error: Exception) -> None:
        self._error = error

    async def describe(self) -> Any:
        raise self._error


class _AsyncIter:
    def __init__(self, items: Iterable[Any]) -> None:
        self._items = list(items)

    def __aiter__(self) -> AsyncIterator[Any]:
        async def gen() -> AsyncIterator[Any]:
            for item in self._items:
                yield item

        return gen()


class FakeTemporalClient:
    """Just enough Temporal to read a floor — and deliberately permissive.

    An unrecognised list filter yields *every* seeded workflow rather than
    none. A `status` that forgot to narrow to running executions therefore
    surfaces the seeded COMPLETED epic and fails its test, instead of passing
    because the fake happened to hand back only what the assertion wanted.
    """

    def __init__(
        self,
        *,
        workflows: dict[str, FakeWorkflow] | None = None,
        schedules: list[FakeSchedule] | None = None,
    ) -> None:
        self.workflows = dict(workflows or {})
        self.schedules = list(schedules or [])
        self.queried: list[tuple[str, str]] = []
        self.list_queries: list[str | None] = []
        self.schedule_lists = 0

    def get_workflow_handle(self, workflow_id: str, **kwargs: Any) -> _FakeWorkflowHandle:
        return _FakeWorkflowHandle(self, workflow_id)

    def get_schedule_handle(self, schedule_id: str) -> _FakeScheduleHandle:
        for schedule in self.schedules:
            if schedule.id == schedule_id:
                return _FakeScheduleHandle(schedule)
        raise AssertionError(f"no such schedule seeded: {schedule_id}")

    async def list_schedules(self, query: str | None = None, **kwargs: Any) -> _AsyncIter:
        self.schedule_lists += 1
        return _AsyncIter(SimpleNamespace(id=s.id) for s in self.schedules)

    def list_workflows(self, query: str | None = None, **kwargs: Any) -> _AsyncIter:
        self.list_queries.append(query)
        items = [
            SimpleNamespace(
                id=wf_id,
                start_time=wf.start_time,
                status=SimpleNamespace(name=wf.status_name),
            )
            for wf_id, wf in sorted(self.workflows.items())
        ]
        if query and "STARTS_WITH" in query:
            prefix = query.split('"')[1]
            return _AsyncIter(item for item in items if item.id.startswith(prefix))
        if query and "ExecutionStatus" in query:
            wanted = query.split('"')[1].upper()
            return _AsyncIter(item for item in items if item.status.name == wanted)
        # Unrecognised (or absent) filter: everything. See the class docstring.
        return _AsyncIter(items)


@pytest.fixture
def fake_temporal(monkeypatch: pytest.MonkeyPatch) -> Callable[..., FakeTemporalClient]:
    def setup(**kwargs: Any) -> FakeTemporalClient:
        client = FakeTemporalClient(**kwargs)

        async def _connect(target_host: str, **connect_kwargs: Any) -> FakeTemporalClient:
            return client

        monkeypatch.setattr(temporalio.client.Client, "connect", _connect)
        return client

    return setup


def bare_floor(setup: Callable[..., FakeTemporalClient]) -> FakeTemporalClient:
    """A bare `roadmap-specs`, one running epic, and one finished one."""
    return setup(
        workflows={
            "roadmap-specs": FakeWorkflow(roadmap_document()),
            f"epic-{RUNNING_SPEC}": FakeWorkflow(epic_document(RUNNING_EPIC_NODES)),
            f"epic-{STALE_EPIC}": FakeWorkflow(
                epic_document({"us1": ("MERGED", 1)}, epic_state="COMPLETED"),
                status_name="COMPLETED",
            ),
        }
    )


# --- the evidence store -------------------------------------------------------


def _result(
    node_id: str, attempt: int, verdict: OverallVerdict, started: str, finished: str
) -> VerificationResult:
    return VerificationResult(
        epic_id=RUNNING_SPEC,
        node_id=node_id,
        attempt=attempt,
        form=VerificationForm.PHASE,
        gate_results=[
            GateResult(
                name="test",
                command="uv run pytest -q",
                status=GateStatus.PASS,
                exit_code=0,
                duration_s=1.0,
                output_tail="",
            )
        ],
        output_check=OutputCheck(
            write_scope="worktree",
            has_diff=True,
            expected_artifacts=[],
            artifacts_present=None,
            passed=True,
        ),
        judge=None,
        verdict=verdict,
        judge_unavailable=False,
        criteria_drift=False,
        criteria_sha256="0" * 64,
        spec_ref=f"specs/{RUNNING_SPEC}/spec.md#US1",
        started_at=started,
        finished_at=finished,
    )


#: Three attempts with wall-times chosen to exercise all three renderings:
#: 750s → 12m30s, 45s → 45s, 7830s → 2h10m30s.
SEEDED_ATTEMPTS = (
    ("us1", 1, OverallVerdict.PASS, "2026-08-15T10:00:00Z", "2026-08-15T10:12:30Z"),
    ("us2", 1, OverallVerdict.FAIL, "2026-08-15T11:00:00Z", "2026-08-15T11:00:45Z"),
    ("us2", 2, OverallVerdict.PASS, "2026-08-15T12:00:00Z", "2026-08-15T14:10:30Z"),
)


@pytest.fixture
def evidence_store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A real evidence store carrying the three seeded attempts."""
    path = tmp_path / "verification.db"
    monkeypatch.setenv(ERGANE_VERIFICATION_DB_PATH_ENV, str(path))
    monkeypatch.setenv(FACTORY_VERIFICATION_DB_PATH_ENV, str(path))
    conn = verify_connect(path)
    try:
        for node_id, attempt, verdict, started, finished in SEEDED_ATTEMPTS:
            upsert_result(conn, _result(node_id, attempt, verdict, started, finished))
    finally:
        conn.close()
    return path


# --- the CLI ------------------------------------------------------------------


class Run(NamedTuple):
    code: int
    stdout: str
    stderr: str

    @property
    def json(self) -> Any:
        return json.loads(self.stdout)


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


def headers(stdout: str) -> list[str]:
    """The section headers: the unindented, non-note lines of the report."""
    return [
        line.split(" (")[0]
        for line in stdout.splitlines()
        if line and not line.startswith(" ") and not line.startswith("note:")
    ]


def section(stdout: str, name: str) -> str:
    """One section's indented body, by header name."""
    lines = stdout.splitlines()
    for index, line in enumerate(lines):
        if line.split(" (")[0] == name and not line.startswith(" "):
            body: list[str] = []
            for follower in lines[index + 1 :]:
                if follower and not follower.startswith(" "):
                    break
                body.append(follower)
            return "\n".join(body)
    raise AssertionError(f"no section {name!r} in:\n{stdout}")


# ============================================================================
# T009 / US1-S1 — the five sections, against a seeded floor
# ============================================================================


def test_the_five_sections_render_in_order(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
    evidence_store: Path,
) -> None:
    """US1-S1 / SC-001: disposition, epics, queue with blockers, drafts, pace.

    Verbatim stdout of this run:

        roadmap
          run: roadmap-specs
          dispatch: running
          running: 030-running-thing
          parked: 0

        epics
          epic 030-running-thing  RUNNING  execution RUNNING
          us1  MERGED   attempt 1  factory/030-running-thing/us1
          us2  MERGED   attempt 2  factory/030-running-thing/us2
          us3  RUNNING  attempt 1  factory/030-running-thing/us3

        queue (readiness: attestation only — no git repository holds ...)
          031-blocked-thing  ready  blocked by: 030-running-thing [attestation only]
          033-free-thing     ready  dispatchable

        drafts
          032-draft-thing  draft

        pace
          030-running-thing
            us1  attempt 1  PASS  verified in 12m30s
            us2  attempt 1  FAIL  verified in 45s
            us2  attempt 2  PASS  verified in 2h10m30s
            1 of 3 stories remaining
          verification time only (gates and judge); the builder's own run time is not recorded here
    """
    bare_floor(fake_temporal)

    result = invoke("status", str(specs_root))

    assert result.code == 0, result.stderr
    assert headers(result.stdout) == ["roadmap", "epics", "queue", "drafts", "pace"]

    # The disposition came from the roadmap query, not from a constant.
    assert "running: 030-running-thing" in section(result.stdout, "roadmap")

    # The queue names the blocker on the blocked spec's own line, and the
    # unblocked ready spec is not reported blocked.
    queue = section(result.stdout, "queue")
    assert f"{BLOCKED_SPEC}" in queue and f"blocked by: {RUNNING_SPEC}" in queue
    assert re.search(rf"{FREE_SPEC}\s+ready\s+dispatchable", queue)
    # A draft is not in the queue, and a landed spec is in neither.
    assert DRAFT_SPEC not in queue
    assert ATTESTED_SPEC not in queue

    drafts = section(result.stdout, "drafts")
    assert DRAFT_SPEC in drafts
    assert BLOCKED_SPEC not in drafts


def test_only_running_epics_are_listed(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
    evidence_store: Path,
) -> None:
    """The listing is narrowed to running executions, not filtered after the fact.

    The fake answers an unrecognised filter with every seeded workflow, so a
    `status` that listed everything would surface `epic-999-finished-thing`
    here. It also seeds a `roadmap-specs` workflow, which is not an epic and
    must not appear in the epics section.
    """
    client = bare_floor(fake_temporal)

    result = invoke("status", str(specs_root))

    epics = section(result.stdout, "epics")
    assert f"epic {RUNNING_SPEC}" in epics
    assert STALE_EPIC not in epics
    assert "roadmap-specs" not in epics
    assert client.list_queries, "no workflow listing was ever performed"


def test_the_epic_table_is_the_queried_document(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
    evidence_store: Path,
) -> None:
    """US1-S1: per-story state *and* attempt, from the epic's own query.

    Every node's state and attempt number is asserted, so a table rendered
    from anything other than the queried document fails: the attempt numbers
    (1, 2, 1) exist nowhere else in the floor.
    """
    client = bare_floor(fake_temporal)

    result = invoke("status", str(specs_root))
    epics = section(result.stdout, "epics")

    assert re.search(r"us1\s+MERGED\s+attempt 1", epics)
    assert re.search(r"us2\s+MERGED\s+attempt 2", epics)
    assert re.search(r"us3\s+RUNNING\s+attempt 1", epics)
    assert (f"epic-{RUNNING_SPEC}", "epic_status") in client.queried


def test_the_epic_section_prints_the_dials_the_epic_answered_with(
    fake_temporal: Callable[..., FakeTemporalClient],
    tmp_path: Path,
    evidence_store: Path,
) -> None:
    """`build status` printed these for the same epic, and this called them unavailable."""
    repo = _repo_with_corpus(tmp_path, land=True)
    head = _git(repo, "rev-parse", "HEAD").strip()
    client = bare_floor(fake_temporal)
    document = client.workflows[f"epic-{RUNNING_SPEC}"].document
    document["nodes"]["us3"]["base_ref"] = "a" * 40
    document |= {
        "landing_config": asdict(LandingConfig(poll_interval_s=77)),
        "landing_overrides": ["poll_interval_s"],
        "ladder_config": asdict(VerificationConfig(max_attempts=6)),
        "target_repo": str(repo),
    }

    epics = section(invoke("status", str(repo / "specs")).stdout, "epics")

    assert re.search(r"--landing-poll-interval-s\s+77\s+set", epics)
    assert re.search(r"max_attempts\s+6$", epics, re.M)
    assert re.search(rf"us3 .*landing head \S+ {head[:12]}", epics)
    assert "dials  unavailable" not in epics


def test_control_an_older_workers_epic_still_says_what_it_cannot_read(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
    evidence_store: Path,
) -> None:
    bare_floor(fake_temporal)

    epics = section(invoke("status", str(specs_root)).stdout, "epics")

    assert "landing dials  unavailable" in epics
    assert "ladder dials  unavailable" in epics


# ============================================================================
# T010 / US1-S2 — the disposition of a schedule-driven roadmap
# ============================================================================


def test_a_schedule_driven_floor_names_the_schedule_its_state_and_its_run(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
) -> None:
    """US1-S2: the disposition rides US2's ladder — schedule, state, newest run.

    No bare `roadmap-specs` exists on this floor, which is exactly the
    2026-08-15 shape: without the ladder the section would read "no roadmap".
    Verbatim roadmap section:

        roadmap
          schedule: some-operator-named-schedule (paused)
          run: roadmap-specs-2026-08-15T15:00:00Z
          next tick: 2026-08-15T16:00:00+00:00
          dispatch: running
          running: 030-running-thing
          parked: 0
    """
    newest = "roadmap-specs-2026-08-15T15:00:00Z"
    older = "roadmap-specs-2026-08-15T14:00:00Z"
    client = fake_temporal(
        workflows={
            older: FakeWorkflow(
                roadmap_document(), start_time=datetime(2026, 8, 15, 14, tzinfo=timezone.utc)
            ),
            newest: FakeWorkflow(
                roadmap_document(), start_time=datetime(2026, 8, 15, 15, tzinfo=timezone.utc)
            ),
        },
        schedules=[
            FakeSchedule(
                id=SCHEDULE_ID,
                action_workflow_id="roadmap-specs",
                paused=True,
                next_action_times=[datetime(2026, 8, 15, 16, tzinfo=timezone.utc)],
            )
        ],
    )

    result = invoke("status", str(specs_root))
    roadmap = section(result.stdout, "roadmap")

    assert result.code == 0, result.stderr
    assert f"schedule: {SCHEDULE_ID} (paused)" in roadmap
    assert f"run: {newest}" in roadmap
    assert older not in roadmap
    assert "next tick: 2026-08-15T16:00:00+00:00" in roadmap
    assert "no roadmap" not in result.stdout
    # It queried the newest run, and it read the schedule rather than guessing.
    assert (newest, "roadmap_status") in client.queried
    assert client.schedule_lists == 1


@pytest.mark.parametrize(
    ("status_name", "expected"),
    [
        ("FAILED", "last run: closed FAILED"),
        ("TERMINATED", "last run: closed TERMINATED"),
        # Started by hand, so no tick starts another.
        ("COMPLETED", "last run: closed COMPLETED"),
        ("RUNNING", None),
    ],
)
def test_the_roadmap_section_says_when_the_run_it_quotes_is_dead(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
    evidence_store: Path,
    status_name: str,
    expected: str | None,
) -> None:
    """A failed run answers its query as readily as a live one does."""
    fake_temporal(
        workflows={
            "roadmap-specs": FakeWorkflow(roadmap_document(), status_name=status_name)
        }
    )

    result = invoke("status", str(specs_root))
    document = json.loads(invoke("status", str(specs_root), "--json").stdout)

    lines = [line.strip() for line in section(result.stdout, "roadmap").splitlines()]
    assert "dispatch: running" in lines
    if expected is None:
        assert "last run" not in result.stdout
        assert document["roadmap"]["last_run_closed"] is None
    else:
        assert lines[lines.index("dispatch: running") - 1] == expected
        assert document["roadmap"]["last_run_closed"] == status_name


@pytest.mark.parametrize(
    "unreadable",
    [
        RPCError("offline", RPCStatusCode.UNAVAILABLE, b""),
        RuntimeError("the client is closed"),
        TimeoutError(),
        ValueError("8 is not a valid WorkflowExecutionStatus"),
    ],
    ids=lambda error: type(error).__name__,
)
async def test_a_run_whose_description_cannot_be_read_costs_only_its_lines(
    unreadable: Exception,
) -> None:
    """The last is a run in a state newer than this client has a name for."""
    handle = _HandleWhoseDescribeRaises(unreadable)

    assert await status_module.run_status_name(handle) is None


async def test_a_defect_behind_a_run_description_is_not_read_as_a_live_run() -> None:
    """FR-004: `None` here prints nothing, which an operator reads as alive."""
    handle = _HandleWhoseDescribeRaises(TypeError("a real defect"))

    with pytest.raises(TypeError, match="a real defect"):
        await status_module.run_status_name(handle)


def test_a_scheduled_run_that_finished_is_not_called_dead(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
    evidence_store: Path,
) -> None:
    """Finished is how a scheduled run ends at almost every tick."""
    fake_temporal(
        workflows={
            "roadmap-specs-2026-08-15T15:00:00Z": FakeWorkflow(
                roadmap_document(), status_name="COMPLETED"
            )
        },
        schedules=[FakeSchedule(id=SCHEDULE_ID, action_workflow_id="roadmap-specs")],
    )

    result = invoke("status", str(specs_root))
    document = json.loads(invoke("status", str(specs_root), "--json").stdout)

    assert "dispatch: running" in result.stdout
    assert "last run" not in result.stdout
    assert document["roadmap"]["last_run_closed"] is None


def test_the_roadmap_section_names_the_epics_holding_every_slot(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
    evidence_store: Path,
) -> None:
    document = {**roadmap_document(), "running": [], "held_by": ["epic-042-old"]}
    fake_temporal(workflows={"roadmap-specs": FakeWorkflow(document)})

    human = invoke("status", str(specs_root))
    payload = json.loads(invoke("status", str(specs_root), "--json").stdout)

    assert "  no free slot: held by epic-042-old\n" in section(human.stdout, "roadmap")
    assert payload["roadmap"]["held_by"] == ["epic-042-old"]


def test_the_roadmap_section_says_nothing_of_slots_when_none_is_wanted(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
    evidence_store: Path,
) -> None:
    """`roadmap_document` has no such key, as a run from an older worker has not."""
    bare_floor(fake_temporal)

    result = invoke("status", str(specs_root))

    assert result.code == 0, result.stderr
    assert "no free slot" not in result.stdout


def test_the_roadmap_section_says_when_the_run_has_other_dials_than_the_manifest(
    fake_temporal: Callable[..., FakeTemporalClient], specs_root: Path
) -> None:
    """`ergane roadmap status` prints the same sentence; its tests hold the rules."""
    manifest = specs_root.parent / "ergane.yaml"
    manifest.write_text(
        "version: 1\nruntime: bwrap\ngates:\n  test: pytest -q\n"
        "roadmap:\n  max_concurrent_epics: 2\n"
    )
    document = {**roadmap_document(), "specs": [_spec_row(RUNNING_SPEC)]}
    fake_temporal(
        workflows={
            "roadmap-specs-2026-08-15T15:00:00Z": FakeWorkflow(
                document, start_time=datetime(2026, 8, 15, 15, tzinfo=timezone.utc)
            )
        },
        schedules=[FakeSchedule(id=SCHEDULE_ID, action_workflow_id="roadmap-specs")],
    )

    roadmap = section(invoke("status", str(specs_root)).stdout, "roadmap")

    assert "ergane.yaml declares 2 epic(s), 1 node(s)" in roadmap
    assert "this run has 1 epic(s), 1 node(s)" in roadmap
    assert f"arguments of schedule {SCHEDULE_ID}" in roadmap


def _wedged() -> RPCError:
    return RPCError(
        "Unable to query workflow due to Workflow Task in failed state.",
        RPCStatusCode.INVALID_ARGUMENT,
        b"",
    )


def test_an_epic_whose_workflow_task_keeps_failing_stays_on_the_report(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
    evidence_store: Path,
) -> None:
    """The query fails as it would for an epic that has just closed, so it vanished."""
    bare_floor(fake_temporal).workflows[f"epic-{RUNNING_SPEC}"].document = _wedged()

    result = invoke("status", str(specs_root))
    epics = section(result.stdout, "epics")

    assert result.code == 0, result.stderr
    assert re.search(rf"{RUNNING_SPEC}\s+unavailable \(WEDGED: ", epics)


def test_a_roadmap_whose_workflow_task_keeps_failing_says_so(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
    evidence_store: Path,
) -> None:
    fake_temporal(workflows={"roadmap-specs": FakeWorkflow(_wedged())})

    roadmap = section(invoke("status", str(specs_root)).stdout, "roadmap")

    assert "dispatch: unavailable (WEDGED: " in roadmap


def _spec_row(spec_dir: str, **dials: Any) -> dict[str, Any]:
    """One spec as `roadmap_status` answers it, decoded without a result type."""
    return {
        "spec_dir": spec_dir, "state": "ready", "dispatchable": True, "blockers": [],
        "landed": False, "landed_kind": None, **dials,
    }


@pytest.mark.parametrize(
    ("status_name", "ended_line"),
    [
        ("RUNNING", "epic ended without landing"),
        # The next run starts without that memory and dispatches the spec again.
        ("COMPLETED", "dispatchable"),
    ],
)
def test_the_queue_does_not_call_a_spec_dispatchable_that_the_roadmap_passes_over(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
    evidence_store: Path,
    status_name: str,
    ended_line: str,
) -> None:
    for spec_dir in ("040-parked", "041-ended", "042-plain"):
        plant(specs_root, spec_dir, spec_text(spec_dir, state="ready"))
    document = {
        **roadmap_document(),
        "specs": [
            _spec_row("040-parked"),
            _spec_row("041-ended", landed_kind="observed"),
            _spec_row("042-plain"),
        ],
        "parked": [{"spec_dir": "040-parked", "check": "derive", "detail": "empty"}],
    }
    fake_temporal(
        workflows={"roadmap-specs": FakeWorkflow(document, status_name=status_name)}
    )

    result = invoke("status", str(specs_root))
    queue = section(result.stdout, "queue")

    assert result.code == 0, result.stderr
    assert re.search(r"040-parked\s+ready\s+parked by the roadmap$", queue, re.M)
    assert re.search(rf"041-ended\s+ready\s+{ended_line}$", queue, re.M)
    assert re.search(r"042-plain\s+ready\s+dispatchable$", queue, re.M)


def test_an_empty_floor_says_what_it_looked_for(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
) -> None:
    """Nothing running is a line of the report, never a refusal: the spec
    sections are the half the operator most needs during an outage."""
    fake_temporal()

    result = invoke("status", str(specs_root))

    assert result.code == 0, result.stderr
    assert "roadmap-specs" in section(result.stdout, "roadmap")
    assert headers(result.stdout) == ["roadmap", "epics", "queue", "drafts", "pace"]


# ============================================================================
# T011 / US1-S3 — pace is measurement
# ============================================================================


def test_pace_reports_measured_attempt_wall_times(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
    evidence_store: Path,
) -> None:
    """US1-S3 / FR-003: `started_at`/`finished_at`, subtracted, per attempt.

    The three figures appear nowhere in the seed data — they exist only if the
    two timestamps of each row were read and subtracted.
    """
    bare_floor(fake_temporal)

    result = invoke("status", str(specs_root))
    pace = section(result.stdout, "pace")

    assert re.search(r"us1\s+attempt 1\s+PASS\s+verified in 12m30s", pace)
    assert re.search(r"us2\s+attempt 1\s+FAIL\s+verified in 45s", pace)
    assert re.search(r"us2\s+attempt 2\s+PASS\s+verified in 2h10m30s", pace)


def test_pace_carries_no_projected_completion_time(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
    evidence_store: Path,
) -> None:
    """FR-003 / plan trap 5: measurement, never a promise.

    The moment the output carries an arrival time the operator starts trusting
    a number the store cannot support: it brackets one verification, not one
    story, and neither dispatch nor merge-queue time is in it.
    """
    bare_floor(fake_temporal)

    result = invoke("status", str(specs_root))

    for forbidden in (r"\beta\b", r"estimat", r"project", r"forecast", r"\bwill\b"):
        assert not re.search(forbidden, result.stdout, re.IGNORECASE), forbidden
    # An attempt whose agent ran for minutes reads `verified in 4s`, and the line
    # under it called that the attempt's wall-time.
    pace = section(result.stdout, "pace")
    assert "verification time only (gates and judge)" in pace
    assert "the builder's own run time is not recorded here" in pace
    assert "wall-time" not in pace


def test_pace_counts_the_stories_that_remain(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
    evidence_store: Path,
) -> None:
    """US1-S3: the remaining-story count beside the measured times.

    Two of the epic's three nodes are terminal (`MERGED`); the third is
    `RUNNING`. A count that ignored node state would say 3 or 0.
    """
    bare_floor(fake_temporal)

    result = invoke("status", str(specs_root))

    assert "1 of 3 stories remaining" in section(result.stdout, "pace")


def test_pace_says_so_when_no_attempt_has_been_recorded(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An epic with no rows yet is reported as such, not omitted or crashed.

    The line names the store it read: an empty store in the wrong directory and
    an epic that has finished no attempt are otherwise the same sentence.
    """
    empty = tmp_path / "empty.db"
    verify_connect(empty).close()
    monkeypatch.setenv(ERGANE_VERIFICATION_DB_PATH_ENV, str(empty))
    monkeypatch.setenv(FACTORY_VERIFICATION_DB_PATH_ENV, str(empty))
    bare_floor(fake_temporal)

    result = invoke("status", str(specs_root))

    assert result.code == 0, result.stderr
    pace = section(result.stdout, "pace")
    assert f"no attempt recorded for this epic yet (read {empty})" in pace


def test_pace_does_not_call_an_absent_store_an_epic_with_no_attempts(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Nothing was read, so nothing is claimed: the note names the path instead."""
    monkeypatch.delenv(ERGANE_VERIFICATION_DB_PATH_ENV, raising=False)
    monkeypatch.delenv(FACTORY_VERIFICATION_DB_PATH_ENV, raising=False)
    elsewhere = tmp_path / "some-worktree"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    bare_floor(fake_temporal)

    human = invoke("status", str(specs_root))
    machine = invoke("status", str(specs_root), "--json").json

    absent = elsewhere / ".factory" / "verification.db"
    assert human.code == 0, human.stderr
    note = next(line for line in human.stdout.splitlines() if str(absent) in line)
    assert note.startswith("note: ")
    pace = section(human.stdout, "pace")
    assert "no attempt recorded" not in pace
    assert "attempts not read" in pace
    assert "1 of 3 stories remaining" in pace, "the half Temporal answers survives"
    assert machine["pace"][0]["attempts"] == []
    assert machine["pace"][0]["attempts_read"] is False
    assert any(str(absent) in text for text in machine["notes"])
    assert not absent.parent.exists()


# ============================================================================
# T012 / US1-S4 — degraded is a mode, not an error
# ============================================================================


def test_a_closed_port_degrades_the_temporal_sections_and_keeps_the_rest(
    specs_root: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """US1-S4 / FR-004: the file-derived half still renders, the note names the address.

    Against a genuinely closed port (`127.0.0.1:1`, the 043-US3 precedent), not
    a patched client: the operator reaching for `ergane status` during an outage
    is the operator who most needs the queue and the drafts.
    """
    monkeypatch.setenv(TEMPORAL_ADDRESS_ENV, DEAD_ADDRESS)

    result = invoke("status", str(specs_root))

    assert DEAD_ADDRESS in result.stdout
    assert result.stdout.splitlines()[0].startswith("note: ")
    # One note, not one per section.
    assert result.stdout.count("note: ") == 1
    # The Temporal half degrades...
    assert "unavailable" in section(result.stdout, "roadmap")
    assert "unavailable" in section(result.stdout, "epics")
    # ...and the file-derived half is untouched.
    queue = section(result.stdout, "queue")
    assert f"blocked by: {RUNNING_SPEC}" in queue
    assert DRAFT_SPEC in section(result.stdout, "drafts")


def test_the_degraded_exit_code_differs_from_the_clean_one(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
    evidence_store: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """US1-S4: the exit code distinguishes degraded from clean, in one test.

    Both invocations run against the same corpus; only Temporal's reachability
    differs, so the codes cannot both be an accident of the environment.
    """
    bare_floor(fake_temporal)
    clean = invoke("status", str(specs_root))

    monkeypatch.setattr(
        temporalio.client.Client,
        "connect",
        _refuse_to_connect,
    )
    monkeypatch.setenv(TEMPORAL_ADDRESS_ENV, DEAD_ADDRESS)
    degraded = invoke("status", str(specs_root))

    assert clean.code == 0, clean.stderr
    assert degraded.code == 3
    assert clean.code != degraded.code


async def _refuse_to_connect(target_host: str, **kwargs: Any) -> Any:
    raise OSError(f"connection refused: {target_host}")


# ============================================================================
# T013 / US1-S5 — one machine-readable document
# ============================================================================


def test_json_carries_every_section_the_human_view_renders(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
    evidence_store: Path,
) -> None:
    """US1-S5 / FR-005: one document, every section, with the values in it."""
    bare_floor(fake_temporal)

    result = invoke("status", str(specs_root), "--json")

    assert result.code == 0, result.stderr
    document = result.json
    assert set(document) >= {
        "roadmap",
        "epics",
        "queue",
        "drafts",
        "pace",
        "readiness_basis",
        "degraded",
        "notes",
    }
    assert document["roadmap"]["workflow_id"] == "roadmap-specs"
    assert [epic["epic_id"] for epic in document["epics"]] == [RUNNING_SPEC]
    assert document["epics"][0]["nodes"]["us2"]["attempt"] == 2
    blocked = [entry for entry in document["queue"] if entry["spec_dir"] == BLOCKED_SPEC]
    assert blocked and blocked[0]["blockers"] == [RUNNING_SPEC]
    assert [entry["spec_dir"] for entry in document["drafts"]] == [DRAFT_SPEC]
    assert document["degraded"] is False


def test_json_and_the_human_view_agree_on_the_numbers(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
    evidence_store: Path,
) -> None:
    """FR-005: the same document the human view renders from, not a second read."""
    bare_floor(fake_temporal)

    human = invoke("status", str(specs_root))
    machine = invoke("status", str(specs_root), "--json").json

    pace = machine["pace"][0]
    assert pace["epic_id"] == RUNNING_SPEC
    assert pace["stories_remaining"] == 1
    assert pace["stories_total"] == 3
    # `seconds` is the name existing readers have; the other says what it measures.
    for name in ("seconds", "verification_seconds"):
        assert [attempt[name] for attempt in pace["attempts"]] == [750, 45, 7830]
    assert "1 of 3 stories remaining" in section(human.stdout, "pace")
    assert "verified in 12m30s" in section(human.stdout, "pace")


# ============================================================================
# T014 / US1-S6 — status is read-only
# ============================================================================


def _tree(root: Path) -> set[str]:
    return {str(path.relative_to(root)) for path in root.rglob("*")}


def test_status_creates_nothing_on_a_checkout_with_no_runtime_root(
    fake_temporal: Callable[..., FakeTemporalClient],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """US1-S6 / SC-003 / FR-002: nothing on disk, asserted on the filesystem.

    The resolver at `factory/workgraph/worktree.py` creates the runtime root as
    a side effect when neither root exists, so every path that reaches it must
    be kept off. Both root variables are cleared (the session fixture sets them)
    and the working directory is a scratch tree, 043's discipline.
    """
    checkout = tmp_path / "checkout"
    (checkout / "specs").mkdir(parents=True)
    plant(checkout / "specs", RUNNING_SPEC, spec_text("Running", state="ready"))
    plant(checkout / "specs", DRAFT_SPEC, spec_text("Draft", state=None))
    for name in (
        ERGANE_ROOT_ENV,
        FACTORY_ROOT_ENV,
        ERGANE_VERIFICATION_DB_PATH_ENV,
        FACTORY_VERIFICATION_DB_PATH_ENV,
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(checkout)
    bare_floor(fake_temporal)

    before = _tree(checkout)
    result = invoke("status")
    after = _tree(checkout)

    # It ran, and it rendered — a command that fell over early would also have
    # created nothing.
    assert result.code == 0, result.stderr
    assert headers(result.stdout) == ["roadmap", "epics", "queue", "drafts", "pace"]
    assert after == before, f"status created {sorted(after - before)}"
    assert not (checkout / ".ergane").exists()
    assert not (checkout / ".factory").exists()


def test_the_resolver_would_have_created_the_runtime_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The control for the test above: the mkdir it avoids is real and live.

    Without this, "nothing was created" is a claim about a side effect nobody
    proved exists in the first place.
    """
    from factory.workgraph.worktree import resolve_factory_root

    checkout = tmp_path / "control"
    checkout.mkdir()
    for name in (ERGANE_ROOT_ENV, FACTORY_ROOT_ENV):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(checkout)

    assert not (checkout / ".ergane").exists()
    resolve_factory_root()
    assert (checkout / ".ergane").is_dir()


def test_status_does_not_create_an_absent_evidence_store(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """FR-002: a store that does not exist is not opened into existence.

    `factory.verify.store.connect` creates the parent directory and the file;
    the read path must check first.
    """
    absent = tmp_path / "nowhere" / "verification.db"
    monkeypatch.setenv(ERGANE_VERIFICATION_DB_PATH_ENV, str(absent))
    monkeypatch.setenv(FACTORY_VERIFICATION_DB_PATH_ENV, str(absent))
    bare_floor(fake_temporal)

    result = invoke("status", str(specs_root))

    assert result.code == 0, result.stderr
    assert not absent.exists()
    assert not absent.parent.exists()


def test_the_evidence_store_is_opened_read_only(evidence_store: Path) -> None:
    """FR-002: "no store opened for write" is a property of the connection.

    Proven by trying to write through the very connection the status reader
    uses. Verbatim, from a scratch reproduction of this assertion:

        write refused: OperationalError attempt to write a readonly database
    """
    conn = status_module.open_store_readonly(evidence_store)
    assert conn is not None
    try:
        with pytest.raises(sqlite3.OperationalError) as raised:
            conn.execute("CREATE TABLE intruder (a int)")
    finally:
        conn.close()
    assert "readonly" in str(raised.value)


# ============================================================================
# The readiness basis — the finding this story must not inherit
# ============================================================================


GIT_IDENTITY = {
    "GIT_AUTHOR_NAME": "Ergane Fixture",
    "GIT_AUTHOR_EMAIL": "fixture@ergane.invalid",
    "GIT_COMMITTER_NAME": "Ergane Fixture",
    "GIT_COMMITTER_EMAIL": "fixture@ergane.invalid",
    "GIT_AUTHOR_DATE": "2026-01-01T00:00:00+00:00",
    "GIT_COMMITTER_DATE": "2026-01-01T00:00:00+00:00",
}


def _git(repo: Path, *args: str) -> str:
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": os.devnull,
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
        **GIT_IDENTITY,
    }
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    ).stdout


def _repo_with_corpus(tmp_path: Path, *, land: bool) -> Path:
    """A repo whose `specs/` holds a blocked spec and its one dependency.

    `land` is the single difference between the pair of tests below: whether
    the dependency's only story has a landing commit on the default branch.
    """
    repo = tmp_path / ("landed-repo" if land else "unlanded-repo")
    (repo / "specs").mkdir(parents=True)
    _git(repo, "init", "-b", "main", "--quiet")
    plant(repo / "specs", RUNNING_SPEC, spec_text("Dependency", state="ready"))
    plant(
        repo / "specs",
        BLOCKED_SPEC,
        spec_text("Dependent", state="ready", deps=[RUNNING_SPEC]),
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "--quiet", "-m", "the corpus")
    if land:
        # The merge queue's own attribution grammar (`factory/mergequeue/messages.py`).
        _git(repo, "commit", "--quiet", "--allow-empty", "-m", f"{RUNNING_SPEC}/us1: US1 (#12)")
    return repo


def test_a_dependency_whose_stories_landed_is_not_a_blocker(
    fake_temporal: Callable[..., FakeTemporalClient],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The finding, not inherited: the scheduler resolves observed landings, so does this.

    `031-blocked-thing` waits on `030-running-thing`, whose frontmatter says
    `ready`, not `landed` — attestation alone therefore calls it blocked, which
    is exactly what `ergane spec list` printed on 2026-08-15 for a dependency
    whose every story had landed. Here the landing commit exists, and the queue
    reports the spec dispatchable.
    """
    repo = _repo_with_corpus(tmp_path, land=True)
    monkeypatch.chdir(repo)
    fake_temporal()

    result = invoke("status", "specs")
    queue = section(result.stdout, "queue")

    assert result.code == 0, result.stderr
    assert re.search(rf"{BLOCKED_SPEC}\s+ready\s+dispatchable", queue)
    assert "blocked by" not in queue


#: The epic of the report: three stories merged, one given up on, and the epic
#: paused over it — while that story's work landed some other way.
SETTLED_NODES = {"us1": ("MERGED", 1), "us2": ("FAILED", 4)}


@pytest.mark.parametrize(
    ("nodes", "state", "amended", "expected"),
    [
        (SETTLED_NODES, "ready", False, True),
        (SETTLED_NODES, "landed", False, True),
        # A story is still being worked, so ending the epic would lose it.
        ({**SETTLED_NODES, "us3": ("RUNNING", 1)}, "landed", False, False),
        # The epic is rebuilding a spec that was changed after it landed.
        (SETTLED_NODES, "ready", True, False),
        (SETTLED_NODES, "landed", True, False),
    ],
)
def test_an_epic_that_outlived_its_spec_is_named_as_holding_a_slot(
    fake_temporal: Callable[..., FakeTemporalClient],
    tmp_path: Path,
    evidence_store: Path,
    nodes: dict[str, tuple[str, int]],
    state: str,
    amended: bool,
    expected: bool,
) -> None:
    repo = _repo_with_corpus(tmp_path, land=True)
    text = spec_text("Dependency", state=state)
    if amended:
        text = text.replace("the thing is true", "a different thing is true")
    plant(repo / "specs", RUNNING_SPEC, text)
    fake_temporal(
        workflows={
            f"epic-{RUNNING_SPEC}": FakeWorkflow(
                epic_document(nodes, epic_state="PAUSED")
            )
        }
    )

    human = section(invoke("status", str(repo / "specs")).stdout, "epics")
    payload = json.loads(invoke("status", str(repo / "specs"), "--json").stdout)

    assert (f"ergane build kill {RUNNING_SPEC}" in human) is expected
    assert payload["epics"][0]["only_holds_a_slot"] is expected


def test_an_epic_whose_spec_has_not_landed_is_never_called_finished(
    fake_temporal: Callable[..., FakeTemporalClient],
    tmp_path: Path,
    evidence_store: Path,
) -> None:
    """Every node is done and the spec is not: that is work to look at, not to end."""
    repo = _repo_with_corpus(tmp_path, land=False)
    fake_temporal(
        workflows={
            f"epic-{RUNNING_SPEC}": FakeWorkflow(
                epic_document(SETTLED_NODES, epic_state="PAUSED")
            )
        }
    )

    result = invoke("status", str(repo / "specs"))

    assert result.code == 0, result.stderr
    assert "ergane build kill" not in result.stdout


def test_control_the_same_dependency_with_no_landings_still_blocks(
    fake_temporal: Callable[..., FakeTemporalClient],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The control: identical corpus, identical repo, no landing commit.

    Without this the test above proves only that the queue can print
    "dispatchable" — not that the landing is what made it so.
    """
    repo = _repo_with_corpus(tmp_path, land=False)
    monkeypatch.chdir(repo)
    fake_temporal()

    result = invoke("status", "specs")
    queue = section(result.stdout, "queue")

    assert result.code == 0, result.stderr
    assert f"blocked by: {RUNNING_SPEC}" in queue


def test_the_queue_header_names_the_readiness_basis(
    fake_temporal: Callable[..., FakeTemporalClient],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """"blocked by" must never read as a fact about the scheduler unqualified.

    The header says which basis produced the answer — here, the repo, the
    branch, and that it was read without fetching.
    """
    repo = _repo_with_corpus(tmp_path, land=True)
    monkeypatch.chdir(repo)
    fake_temporal()

    result = invoke("status", "specs")
    header = next(
        line for line in result.stdout.splitlines() if line.startswith("queue")
    )

    assert "readiness:" in header
    assert "main" in header
    assert "without fetching" in header


def test_the_queue_header_says_how_far_behind_the_checkout_is(
    fake_temporal: Callable[..., FakeTemporalClient],
    tmp_path: Path,
) -> None:
    """The landings are read from the branch and the states from the files.

    A checkout nobody pulled answers with old states under a current commit, so
    the header has to say that the two are not the same tree.
    """
    repo = _repo_with_corpus(tmp_path, land=True)
    clone = tmp_path / "clone"
    _git(tmp_path, "clone", "--quiet", str(repo), str(clone))
    bare_floor(fake_temporal)

    def header() -> str:
        lines = invoke("status", str(clone / "specs")).stdout.splitlines()
        return next(line for line in lines if line.startswith("queue"))

    assert header().endswith("read without fetching)")

    for number in (13, 14):
        _git(repo, "commit", "--quiet", "--allow-empty", "-m", f"later (#{number})")
    _git(clone, "fetch", "--quiet", "origin")

    assert header().endswith(
        "read without fetching; this checkout is 2 commit(s) behind it)"
    )


def test_attestation_only_is_named_as_such_when_no_repo_can_be_read(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
) -> None:
    """No repo above the corpus: the basis degrades, and says so on every line.

    The degraded basis is the one that reproduces the finding's reading, so it
    is the one that must be labelled — both in the header and beside each
    blocker, because a blocked line read on its own is what misleads.
    """
    fake_temporal()

    result = invoke("status", str(specs_root))
    header = next(
        line for line in result.stdout.splitlines() if line.startswith("queue")
    )
    queue = section(result.stdout, "queue")

    assert "attestation only" in header
    assert f"blocked by: {RUNNING_SPEC} [attestation only]" in queue


def test_an_empty_git_directory_is_not_a_repository(
    fake_temporal: Callable[..., FakeTemporalClient],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An ancestor marker that Git does not recognize degrades, not crashes.

    The corpus sits below an empty `.git` directory: it has the same name and
    path as a repository marker, but Git refuses it as a repository. Status must
    therefore report attestation-only readiness and must make no filesystem
    residue while deciding that.
    """
    checkout = tmp_path / "lookalike"
    checkout.mkdir()
    (checkout / ".git").mkdir()
    specs_root = checkout / "specs"
    specs_root.mkdir()
    plant(specs_root, RUNNING_SPEC, spec_text("Running", state="ready"))
    plant(
        specs_root,
        BLOCKED_SPEC,
        spec_text("Blocked", state="ready", deps=[RUNNING_SPEC]),
    )
    for name in (
        ERGANE_ROOT_ENV,
        FACTORY_ROOT_ENV,
        ERGANE_VERIFICATION_DB_PATH_ENV,
        FACTORY_VERIFICATION_DB_PATH_ENV,
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(checkout)
    bare_floor(fake_temporal)

    before = _tree(checkout)
    result = invoke("status", str(specs_root))
    after = _tree(checkout)

    assert result.code == 0, result.stderr
    assert "attestation only" in next(
        line for line in result.stdout.splitlines() if line.startswith("queue")
    )
    assert f"blocked by: {RUNNING_SPEC} [attestation only]" in section(
        result.stdout, "queue"
    )
    assert after == before, f"status created {sorted(after - before)}"


def test_discovery_continues_past_an_invalid_marker_to_a_valid_repository(
    fake_temporal: Callable[..., FakeTemporalClient],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An invalid nearer marker cannot hide a valid outer repository.

    The `.git` directory in `specs/` is not a repository, but the corpus still
    belongs to the repository above it. Discovery must skip only the invalid
    candidate and read that outer landing branch.
    """
    repo = _repo_with_corpus(tmp_path, land=True)
    (repo / "specs" / ".git").mkdir()
    monkeypatch.chdir(repo)
    bare_floor(fake_temporal)

    result = invoke("status", "specs")
    header = next(
        line for line in result.stdout.splitlines() if line.startswith("queue")
    )

    assert result.code == 0, result.stderr
    assert "attestation, plus landings on main" in header
    assert f"in {repo}," in header
    assert "read without fetching" in header


def test_ordinary_checkout_reads_the_declared_landing_branch(
    fake_temporal: Callable[..., FakeTemporalClient],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A normal `.git` directory still gets observed-landing evidence.

    The manifest declares the branch; the landing commit proves the evidence
    reader was actually used, and the header names the no-fetch read.
    """
    repo = _repo_with_corpus(tmp_path, land=True)
    (repo / "ergane.yaml").write_text(
        "version: 1\n"
        "runtime: x\n"
        "gates:\n"
        "  test: x\n"
        "landing_branch: landing\n",
        encoding="utf-8",
    )
    _git(repo, "add", "ergane.yaml")
    _git(repo, "commit", "--quiet", "-m", "declare the landing branch")
    _git(
        repo,
        "commit",
        "--quiet",
        "--allow-empty",
        "-m",
        f"{RUNNING_SPEC}/us1: US1 (#12)",
    )
    monkeypatch.chdir(repo)
    bare_floor(fake_temporal)

    result = invoke("status", "specs")
    header = next(
        line for line in result.stdout.splitlines() if line.startswith("queue")
    )

    assert result.code == 0, result.stderr
    assert (repo / ".git").is_dir()
    assert f"landings on main ({_git(repo, 'rev-parse', 'main')[:12]})" in header
    assert f"in {repo}," in header
    assert "read without fetching" in header


def test_linked_worktree_reads_the_declared_landing_branch_without_fetching(
    fake_temporal: Callable[..., FakeTemporalClient],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A linked worktree's `.git` file is still a repository marker.

    The worktree checks out the landing commit itself, so observed landing
    evidence must work there too — and no `git fetch` may run on the way.
    """
    from factory.workgraph import landed as landed_module

    repo = _repo_with_corpus(tmp_path, land=True)
    (repo / "ergane.yaml").write_text(
        "version: 1\n"
        "runtime: x\n"
        "gates:\n"
        "  test: x\n"
        "landing_branch: main\n",
        encoding="utf-8",
    )
    _git(repo, "add", "ergane.yaml")
    _git(repo, "commit", "--quiet", "-m", "declare the landing branch")
    _git(
        repo,
        "commit",
        "--quiet",
        "--allow-empty",
        "-m",
        f"{RUNNING_SPEC}/us1: US1 (#12)",
    )
    worktree = tmp_path / "linked-worktree"
    _git(repo, "worktree", "add", "--quiet", "-b", "landing", str(worktree), "main")
    _git(
        worktree,
        "commit",
        "--quiet",
        "--allow-empty",
        "-m",
        f"{RUNNING_SPEC}/us1: US1 (#12)",
    )
    assert (worktree / ".git").is_file()
    monkeypatch.chdir(worktree)
    bare_floor(fake_temporal)

    real_git = landed_module._git

    def no_fetch(repo_path: Path, *args: str) -> str:
        assert "fetch" not in args, f"status fetched in {repo_path}: {args}"
        return real_git(repo_path, *args)

    monkeypatch.setattr(landed_module, "_git", no_fetch)

    result = invoke("status", "specs")
    header = next(
        line for line in result.stdout.splitlines() if line.startswith("queue")
    )

    assert result.code == 0, result.stderr
    assert (
        f"landings on landing ({_git(worktree, 'rev-parse', 'landing')[:12]})"
        in header
    )
    assert f"in {worktree}," in header
    assert "read without fetching" in header


def test_a_valid_repository_with_an_unreadable_branch_degrades_visibly(
    fake_temporal: Callable[..., FakeTemporalClient],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed branch read is conservative evidence, not a command failure.

    The repository itself is valid, so discovery has done its job. What cannot
    be read is the branch declaration; the basis must say so and must not call
    any landings observed.
    """
    repo = _repo_with_corpus(tmp_path, land=True)
    monkeypatch.chdir(repo)
    monkeypatch.setattr(
        status_module,
        "landing_branch",
        lambda repo_path: (_ for _ in ()).throw(
            OSError("cannot read symbolic ref HEAD")
        ),
    )
    bare_floor(fake_temporal)

    result = invoke("status", "specs")
    header = next(
        line for line in result.stdout.splitlines() if line.startswith("queue")
    )

    assert result.code == 0, result.stderr
    assert "attestation only — cannot read landing branch:" in header
    assert "cannot read symbolic ref HEAD" in header
    assert "landings on" not in header
    assert f"blocked by: {RUNNING_SPEC} [attestation only]" in section(
        result.stdout, "queue"
    )


def test_a_valid_repository_with_an_unreadable_head_degrades_visibly(
    fake_temporal: Callable[..., FakeTemporalClient],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed head read is conservative evidence, not a command failure.

    The branch can be named, but its landing head cannot. The basis stays
    attestation-only and names the read failure instead of inventing a landing.
    """
    repo = _repo_with_corpus(tmp_path, land=True)
    monkeypatch.chdir(repo)
    monkeypatch.setattr(
        status_module,
        "_landing_head",
        lambda repo_path, branch, fetch: (_ for _ in ()).throw(
            RuntimeError("cannot resolve landing head")
        ),
    )
    bare_floor(fake_temporal)

    result = invoke("status", "specs")
    header = next(
        line for line in result.stdout.splitlines() if line.startswith("queue")
    )

    assert result.code == 0, result.stderr
    assert "attestation only — cannot read branch main:" in header
    assert "cannot resolve landing head" in header
    assert "landings on" not in header
    assert f"blocked by: {RUNNING_SPEC} [attestation only]" in section(
        result.stdout, "queue"
    )


def test_a_shallow_clone_degrades_the_basis_and_says_why(
    fake_temporal: Callable[..., FakeTemporalClient],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A history that stops partway cannot say what landed, so the header may
    not claim landings were read from it."""
    source = _repo_with_corpus(tmp_path, land=True)
    repo = tmp_path / "shallow"
    _git(source, "clone", "--quiet", "--depth", "1", f"file://{source}", str(repo))
    monkeypatch.chdir(repo)
    bare_floor(fake_temporal)

    result = invoke("status", "specs")
    header = next(
        line for line in result.stdout.splitlines() if line.startswith("queue")
    )

    assert result.code == 0, result.stderr
    assert "attestation only" in header
    assert "git fetch --unshallow" in header
    assert "landings on" not in header
    assert f"blocked by: {RUNNING_SPEC} [attestation only]" in section(
        result.stdout, "queue"
    )


# ============================================================================
# 052 T001 / US1-S1 — a query the workflow refuses degrades one reading
# ============================================================================
#
# `issubclass(WorkflowQueryFailedError, RPCError)` is `False`: they are siblings
# under `TemporalError`, so the `except RPCError` that guarded the roadmap query
# could never fire for the case its own comment described. One refused query
# therefore escaped to the CLI's boundary handler and killed the whole command:
#
#     $ ergane status specs
#     ergane: unexpected error (RoadmapStatus.__init__() missing 1 required
#     positional argument: 'max_concurrent_nodes'); re-run with --debug
#     [exit 1]
#
# Every test below raises the type `temporalio` itself raises. A locally defined
# `class FakeQueryFailed(RPCError)` would inherit from the class the broken code
# already caught and would pass against the defect (052 plan trap 2).

#: The refusal the live control plane actually produced, quoted verbatim so the
#: test carries the measurement rather than a paraphrase of it.
REFUSAL_MESSAGE = (
    "RoadmapStatus.__init__() missing 1 required positional argument: "
    "'max_concurrent_nodes'"
)


def refusing_floor(
    setup: Callable[..., FakeTemporalClient], refusal: BaseException
) -> FakeTemporalClient:
    """`bare_floor`, except the roadmap run will not answer `roadmap_status`."""
    return setup(
        workflows={
            "roadmap-specs": FakeWorkflow(refusal),
            f"epic-{RUNNING_SPEC}": FakeWorkflow(epic_document(RUNNING_EPIC_NODES)),
        }
    )


def test_a_refused_roadmap_query_leaves_the_command_alive_at_exit_zero(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
    evidence_store: Path,
) -> None:
    """US1-S1 / FR-001: the command completes and exits 0, it does not die.

    Raising `temporalio.client.WorkflowQueryFailedError` — the real type, from
    the real module — against the guard that named only `RPCError`.
    """
    refusing_floor(fake_temporal, WorkflowQueryFailedError(REFUSAL_MESSAGE))

    result = invoke("status", str(specs_root))

    assert result.code == 0, result.stderr
    assert "unexpected error" not in result.stderr
    assert result.stderr == ""


def test_a_refused_roadmap_query_is_reported_in_the_roadmap_section_with_its_cause(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
    evidence_store: Path,
) -> None:
    """US1-S1 / FR-002: unavailable, named, and in the section that asked.

    The disposition around it is still real and still printed — the run id came
    from the discovery ladder, not from the query — so the refusal costs the
    dispatch reading and nothing else.
    """
    refusing_floor(fake_temporal, WorkflowQueryFailedError(REFUSAL_MESSAGE))

    result = invoke("status", str(specs_root))
    roadmap = section(result.stdout, "roadmap")

    assert result.code == 0, result.stderr
    assert "run: roadmap-specs" in roadmap
    assert "unavailable" in roadmap
    assert REFUSAL_MESSAGE in roadmap


def test_a_refused_query_does_not_replace_the_rest_of_the_report(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
    evidence_store: Path,
) -> None:
    """US1-S1 / FR-002: one reading is missing, not the report.

    The epics, queue, drafts and pace sections are all still answered, and the
    document still says it is not degraded — the server answered, so this is not
    the outage case and must not borrow its exit code.
    """
    refusing_floor(fake_temporal, WorkflowQueryFailedError(REFUSAL_MESSAGE))

    result = invoke("status", str(specs_root))
    machine = invoke("status", str(specs_root), "--json")

    assert headers(result.stdout) == ["roadmap", "epics", "queue", "drafts", "pace"]
    assert RUNNING_SPEC in section(result.stdout, "epics")
    assert f"blocked by: {RUNNING_SPEC}" in section(result.stdout, "queue")
    assert DRAFT_SPEC in section(result.stdout, "drafts")
    assert "verified in 12m30s" in section(result.stdout, "pace")

    document = machine.json
    assert machine.code == 0, machine.stderr
    assert document["degraded"] is False
    assert document["roadmap"]["workflow_id"] == "roadmap-specs"
    assert REFUSAL_MESSAGE in str(document["roadmap"]["dispatch_unavailable"])


def test_an_epic_that_refuses_its_query_is_named_rather_than_dropped(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
    evidence_store: Path,
) -> None:
    """US1-S1 / FR-001 at the other query: the epic table has the same guard.

    An epic that closed between the listing and the query answers `RPCError` and
    is correctly dropped. An open epic that *refuses* is a different event: it is
    still running, so dropping it would under-report the floor.
    """
    fake_temporal(
        workflows={
            "roadmap-specs": FakeWorkflow(roadmap_document()),
            f"epic-{RUNNING_SPEC}": FakeWorkflow(
                WorkflowQueryFailedError(REFUSAL_MESSAGE)
            ),
        }
    )

    result = invoke("status", str(specs_root))
    epics = section(result.stdout, "epics")

    assert result.code == 0, result.stderr
    assert RUNNING_SPEC in epics
    assert "unavailable" in epics
    assert REFUSAL_MESSAGE in epics


def test_a_rejected_query_is_guarded_by_the_same_pair(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
    evidence_store: Path,
) -> None:
    """FR-003: `WorkflowQueryRejectedError` is the other type this call raises.

    `temporalio/client/_impl.py` raises it beside `WorkflowQueryFailedError`, it
    is a `TemporalError` too, and it would escape an `RPCError`-only guard for
    exactly the same reason. Guarded here so the pair is proven, not assumed.
    """
    refusing_floor(fake_temporal, WorkflowQueryRejectedError(None))

    result = invoke("status", str(specs_root))

    assert result.code == 0, result.stderr
    assert "unavailable" in section(result.stdout, "roadmap")


# ============================================================================
# 052 T002 / US1-S2 — the transport path is not what changed
# ============================================================================


def test_an_rpcerror_from_the_roadmap_query_renders_exactly_what_it_rendered_before(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
    evidence_store: Path,
) -> None:
    """US1-S2 / FR-005: byte-identical, asserted as bytes rather than described.

    The roadmap section is the whole surface the `roadmap_status` guard can
    move, so it is pinned verbatim: the disposition the discovery ladder found,
    no dispatch reading, and — this is the half that would break if the repair
    leaked — *no* refusal line, because a transport failure at this call site
    has never printed one and this story does not give it one.

    Written before the repair and green before it. Said plainly rather than
    dressed up as red-first: a test that pins existing behaviour is supposed to
    pass on both sides, and that is exactly what makes it evidence the transport
    path did not move.
    """
    refusing_floor(
        fake_temporal, RPCError("the run will not answer", RPCStatusCode.UNKNOWN, b"")
    )

    result = invoke("status", str(specs_root))

    assert result.code == 0, result.stderr
    assert section(result.stdout, "roadmap") == "  run: roadmap-specs\n"


def test_an_rpcerror_from_the_roadmap_query_is_still_not_a_degraded_report(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
    evidence_store: Path,
) -> None:
    """US1-S2 / FR-005: the exit code, the notes and the flag are all unmoved.

    Paired with the outage tests above, which keep the *other* direction honest:
    a closed port still degrades and still exits 3. If the repair had widened
    the outage band to swallow query refusals, or narrowed it, one of the two
    pairs would move.
    """
    refusing_floor(
        fake_temporal, RPCError("the run will not answer", RPCStatusCode.UNKNOWN, b"")
    )

    machine = invoke("status", str(specs_root), "--json").json

    assert machine["degraded"] is False
    assert machine["notes"] == []
    assert machine["roadmap"]["workflow_id"] == "roadmap-specs"
    assert machine["roadmap"]["dispatch_paused"] is None
    assert machine["roadmap"]["running"] == []
    assert machine["roadmap"]["parked"] is None


def test_an_rpcerror_from_an_epic_query_still_drops_that_epic(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
    evidence_store: Path,
) -> None:
    """US1-S2 / FR-005 at the other call site: the closed-epic path is unmoved.

    An epic that closed between the listing and the query answers `RPCError` and
    is dropped, exactly as before — the control for
    `test_an_epic_that_refuses_its_query_is_named_rather_than_dropped`, which
    seeds the same floor and differs only in the type raised. Both cannot be an
    accident of the fixture.
    """
    fake_temporal(
        workflows={
            "roadmap-specs": FakeWorkflow(roadmap_document()),
            f"epic-{RUNNING_SPEC}": FakeWorkflow(
                RPCError("workflow not found", RPCStatusCode.NOT_FOUND, b"")
            ),
        }
    )

    result = invoke("status", str(specs_root))

    assert result.code == 0, result.stderr
    assert section(result.stdout, "epics") == "  none running\n"


# ============================================================================
# 052 T003 / US1-S3, SC-002, SC-003 — the guards, asserted by name
# ============================================================================
#
# The defect was not a missing guard. It was a guard naming the wrong class, in
# a file where nothing checked which classes were named — so the mistake was
# invisible to a reader and invisible to the suite at the same time. These tests
# make the naming itself the thing under test, and they derive the list of call
# sites from the module rather than hard-coding it, so the *next* Temporal call
# added to this file cannot be guarded wrongly in silence: it will not be in
# `EXPECTED_GUARDS`, and the sweep will say so.

#: Every function across the CLI package that awaits something in a module that
#: touches Temporal, keyed by module. US2 generalizes the 052 sweep from one
#: module to the whole CLI package, while keeping the existing
#: `factory/cli/status.py` entries exactly as 052 wrote them.
EXPECTED_GUARDS: dict[str, dict[str, set[tuple[str, ...]]]] = {
    "factory/cli/status.py": {
        "collect_floor": {("OperatorError",), ("TRANSPORT_FAILED",), ("QUERY_REFUSED",)},
        "_disposition": {("TRANSPORT_FAILED",), ("QUERY_REFUSED",)},
        # Asked only once the run has answered its query; two lines of the report
        # depend on it, so a description nobody can read costs those and nothing
        # else. `ValueError` is a run status this client has no name for.
        "run_status_name": {("RPCError", "RuntimeError", "OSError", "ValueError")},
        "_running_epics": {("TRANSPORT_FAILED",), ("QUERY_REFUSED",)},
    },
    "factory/cli/nouns/__init__.py": {
        "_open_client": {("RPCError", "RuntimeError", "OSError")},
    },
    "factory/cli/nouns/build.py": {
        "_connect": set(),
        "_run_preflight": set(),
        "_live_spend": {("TRANSPORT_FAILED",), ("QUERY_REFUSED",), ("Exception",)},
        # Completed status also reads the exact run result; a failed completion
        # is unavailable result evidence, with query/transport guards retained.
        "_query_status": {("TRANSPORT_FAILED",), ("QUERY_REFUSED",), ("WorkflowFailureError",)},
        # 127-US3: `why` reads the same `epic_status` query, under the same
        # pair of guards — a refused query is a degraded reading, a transport
        # failure with NOT_FOUND is the refusal US5 will split in two.
        "_query_why": {("TRANSPORT_FAILED",), ("QUERY_REFUSED",)},
        "_send_signal": {("RPCError",)},
        "_send_signal_with_args": {("RPCError",)},
        "_answer": {("RPCError",)},
        # Awaits the bridge, which guards its own signal and reports an outcome.
        "_settle_ferried_question": set(),
        # 068-US2: reset's precondition queries the epic, so it guards both.
        "_reset_epic": {("RPCError",), ("QUERY_REFUSED",)},
        # A finished epic is asked where it was built, which is only a check on a
        # guess, and a hand-back asks whether its node can still take one. Every
        # way the epic cannot answer leaves the guess, or the signal, standing.
        "_epic_document": {("TRANSPORT_FAILED",), ("QUERY_REFUSED",)},
        "_hand_back": set(),
        "_resolve": {("RPCError",)},
        # The version a new epic would run on. A server that will not say, or a
        # client that cannot ask, falls back to the advertisement read below.
        "_current_deployed_revision": {("TRANSPORT_FAILED",), ("AttributeError",)},
        # 156-US1: the worker-advertisement read before dispatch. One query,
        # guarded by the pair `_query_status` uses (its spelled constants,
        # `TRANSPORT_FAILED`/`QUERY_REFUSED`) plus `AttributeError` for a
        # client that cannot be asked at all — every failure degrades to
        # "unreadable", which refuses nothing.
        "_worker_advertisement": {
            ("TRANSPORT_FAILED",),
            ("QUERY_REFUSED",),
            ("AttributeError",),
        },
        "_start_epic": {("ConfigError",), ("WorkflowAlreadyStartedError",)},
    },
    "factory/cli/repo.py": {
        # `ValueError` is what the client raises for an address it cannot parse.
        "_open_client": {("RPCError", "RuntimeError", "OSError", "ValueError")},
        "_running_epic_ids": set(),
    },
    "factory/cli/roadmap.py": {
        "_connect": {("RPCError", "RuntimeError", "OSError")},
        "roadmap_start_command": {("WorkflowAlreadyStartedError",)},
        "_locate": {("RPCError",)},
        # A signal to a closed run is answered with NOT_FOUND, which on a
        # scheduled roadmap is the ordinary state between two ticks.
        "_signal_run": {("RPCError",)},
        "roadmap_pause_command": set(),
        "roadmap_resume_command": set(),
        "roadmap_promote_command": set(),
        "roadmap_unpark_command": set(),
        "roadmap_rescan_command": set(),
        "roadmap_status_command": {
            ("RPCError",),
            ("QUERY_REFUSED",),
            ("RPCError", "RuntimeError", "OSError", "ValueError"),
        },
        # A describe, which only decorates a name the run already gave.
        "_wedged_epics": {("RPCError", "RuntimeError", "OSError", "ValueError")},
    },
    # 083-US3: `ergane uninstall` resolves what owns dispatch before it pauses
    # anything, so it reaches Temporal through `factory.roadmap.discovery`. The
    # sweep found this module the moment it was written, which is the behaviour
    # this table exists to have; the guard it names is the one the read carries.
    "factory/cli/uninstall.py": {
        "_locate_dispatch": {("RPCError",)},
        "_read_dispatch": {("RPCError",)},
    },
}


CLI_ROOT = Path(status_module.__file__).parent
REPO_ROOT = CLI_ROOT.parent.parent

#: A call that can fail because of Temporal: client connection, queries, signals,
#: workflow starts, and the helper reads (`resolve_roadmap`, `open_escalations`,
#: `handle_relay`) that wrap them. `count_open_epics` is an activity read that
#: reaches Temporal through the test activity environment.
_TEMPORAL_CALL_MARKERS = (
    "Client.connect",
    "query(",
    "start_workflow(",
    "signal(",
    "describe(",
    "list_workflows(",
    "get_schedule_handle",
    "resolve_roadmap",
    "open_escalations",
    "handle_relay",
    "count_open_epics",
)


def _cli_python_modules() -> list[Path]:
    """Every module under `factory/cli` that imports or mentions Temporal."""
    modules: list[Path] = []
    for path in sorted(CLI_ROOT.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        if "await " not in text:
            continue
        if not (
            "temporalio" in text
            or "RPCError" in text
            or "WorkflowQuery" in text
            or "WorkflowAlreadyStartedError" in text
        ):
            continue
        modules.append(path)
    return modules


def _module_id(path: Path) -> str:
    return path.relative_to(REPO_ROOT).as_posix()


def _source_tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"))


def _parent_map(tree: ast.Module) -> dict[ast.AST, ast.AST]:
    parents: dict[ast.AST, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[child] = parent
    return parents


def _caught_names(handler: ast.ExceptHandler) -> tuple[str, ...]:
    """The classes one `except` clause names, as the source writes them."""
    if handler.type is None:
        return ("<bare except>",)
    caught = (
        handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
    )
    return tuple(ast.unparse(node) for node in caught)


def _is_temporal_await(await_node: ast.Await) -> bool:
    call_text = ast.unparse(await_node.value)
    return any(marker in call_text for marker in _TEMPORAL_CALL_MARKERS)


def _nearest_try_ancestor(await_node: ast.AST, function: ast.AST, parents: dict[ast.AST, ast.AST]) -> ast.Try | None:
    cur: ast.AST | None = await_node
    while cur is not function and cur is not None:
        cur = parents.get(cur)
        if isinstance(cur, ast.Try):
            return cur
    return None


def _waits(node: ast.AST) -> bool:
    """An `await`, an `async for`, or an `async for` inside a comprehension."""
    if isinstance(node, ast.comprehension):
        return bool(node.is_async)
    return isinstance(node, (ast.Await, ast.AsyncFor))


def _awaiting_functions(path: Path) -> dict[str, ast.AST]:
    """Every function in the module that awaits or async-iterates something.

    Derived, not listed: in this module the only things awaited are Temporal
    calls and the helpers that make them, so this is the set of functions that
    can see a Temporal failure. A new one shows up here the moment it is
    written, which is what stops the next guard being wrong quietly.
    """
    tree = _source_tree(path)
    parents = _parent_map(tree)
    found: dict[str, ast.AST] = {}
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if any(_waits(sub) for sub in ast.walk(node)):
            found[node.name] = node
    # Attach parent maps so helper functions can walk from awaits to tries.
    found["__parents__"] = parents  # type: ignore[assignment]
    return found


def _try_groups(function: ast.AST, parents: dict[ast.AST, ast.AST]) -> set[tuple[str, ...]]:
    """Every guard clause of the nearest `try` around each await or `async for`.

    Returns the set of handler tuples as the source spells them, flattened
    across the distinct try statements that guard awaits in this function.
    This reuses the same shape 052 established for `factory/cli/status.py`.
    """
    clauses: set[tuple[str, ...]] = set()
    seen_try_ids: set[int] = set()
    for sub in ast.walk(function):
        if not _waits(sub):
            continue
        try_node = _nearest_try_ancestor(sub, function, parents)
        if try_node is None or id(try_node) in seen_try_ids:
            continue
        seen_try_ids.add(id(try_node))
        clauses.update(_caught_names(handler) for handler in try_node.handlers)
    return clauses


def _discovered_guard_modules() -> dict[str, dict[str, set[tuple[str, ...]]]]:
    """The discovered set: for every CLI module that awaits Temporal, the guard
    set of each function that does so."""
    discovered: dict[str, dict[str, set[tuple[str, ...]]]] = {}
    for path in _cli_python_modules():
        functions = _awaiting_functions(path)
        parents = functions.pop("__parents__")  # type: ignore[assignment]
        if not functions:
            continue
        module_id = _module_id(path)
        discovered[module_id] = {
            name: _try_groups(function, parents)
            for name, function in functions.items()
        }
    return discovered


def test_the_guard_sweep_discovers_every_cli_module_that_awaits_temporal(
    specs_root: Path,
) -> None:
    """US2-S1 / FR-007: the sweep reads every CLI module, not one by name.

    A module chosen by hand is the shape that let the `build.py` query guard
    stay wrong in silence. This assertion derives the module set from the tree,
    then checks every Temporal-awaiting function's guard clauses against the
    exact names the source is allowed to carry.
    """
    discovered = _discovered_guard_modules()

    assert discovered, "sweep found no CLI modules that await Temporal"
    assert set(discovered) == set(EXPECTED_GUARDS), (
        f"discovered modules differ from expected: "
        f"discovered={sorted(discovered)}, expected={sorted(EXPECTED_GUARDS)}"
    )
    for module_id, expected_functions in EXPECTED_GUARDS.items():
        actual_functions = discovered[module_id]
        assert set(actual_functions) == set(expected_functions), (
            f"{module_id}: functions differ from expected: "
            f"discovered={sorted(actual_functions)}, expected={sorted(expected_functions)}"
        )
        for name, expected in expected_functions.items():
            groups = actual_functions[name]
            assert groups == expected, (
                f"{module_id}:{name} guards something other than {sorted(expected)}: "
                f"got {sorted(groups)}"
            )


def test_the_discovered_module_set_contains_status_and_build(
    specs_root: Path,
) -> None:
    """US2-S2: anti-vacuity — a sweep that finds nothing passes forever."""
    discovered = _discovered_guard_modules()

    assert {
        "factory/cli/status.py",
        "factory/cli/nouns/build.py",
    } <= set(discovered), (
        f"discovered set missing required modules: {sorted(discovered)}"
    )


def test_a_guard_that_names_a_class_temporalio_cannot_raise_is_reported(
    specs_root: Path,
) -> None:
    """US2-S3: the negative case names module, function and class."""
    sources = "\n".join(
        path.read_text(encoding="utf-8")
        for path in Path(temporalio.__file__).parent.rglob("*.py")
    )
    offenders: list[tuple[str, str, str]] = []
    for module_id, functions in _discovered_guard_modules().items():
        for name, clauses in functions.items():
            for clause in clauses:
                for class_name in clause:
                    # Named constants and local non-Temporal exceptions are checked elsewhere.
                    if class_name in {
                        "TRANSPORT_FAILED",
                        "QUERY_REFUSED",
                        "OperatorError",
                        "WorkflowAlreadyStartedError",
                        "ConfigError",
                        "Exception",
                        "RuntimeError",
                        "OSError",
                    }:
                        continue
                    if f"raise {class_name}(" not in sources:
                        offenders.append((module_id, name, class_name))

    assert not offenders, f"guards name classes temporalio cannot raise: {offenders}"
    # Anti-vacuity: a class that is never raised must be caught.
    assert "raise NotAClassTemporalioRaises(" not in sources


def test_the_two_guard_names_resolve_to_the_classes_the_client_raises(
    specs_root: Path,
) -> None:
    """US1-S3 / FR-003: what the names above are, checked by identity.

    Asserting the source says `TRANSPORT_FAILED` proves nothing on its own — the
    constant could name anything. This is the other half.
    """
    assert status_module.TRANSPORT_FAILED == (RPCError,)
    assert status_module.QUERY_REFUSED == (
        WorkflowQueryFailedError,
        WorkflowQueryRejectedError,
    )


def test_the_refusal_classes_are_not_transport_failures(specs_root: Path) -> None:
    """US1-S3: the fact that makes two names necessary instead of one.

    Siblings under `TemporalError`, not parent and child. This is the whole
    diagnosis, pinned so that a future `temporalio` that reparents them turns
    this test red rather than making the second guard quietly redundant.
    """
    assert not issubclass(WorkflowQueryFailedError, RPCError)
    assert not issubclass(WorkflowQueryRejectedError, RPCError)
    assert issubclass(WorkflowQueryFailedError, TemporalError)
    assert issubclass(RPCError, TemporalError)


def test_no_temporal_call_site_catches_the_transport_failure_alone(
    specs_root: Path,
) -> None:
    """SC-002: the count of sites guarding only transport is zero.

    Counted from the source, not asserted about it: every `try` that names the
    transport failure must name the refusal in the same statement. That is the
    exact shape of the defect — a `try` around a query with one clause on it —
    so this is the test that would have failed at `46c50f5`.

    Generalized to the whole CLI package: a site that guards only transport is
    still a bug, whether the query is in `status.py` or in another module.
    """
    guards_transport: list[tuple[str, str]] = []
    transport_alone: list[tuple[str, str, tuple[str, ...]]] = []
    for module_id, functions in _discovered_guard_modules().items():
        for name, clauses in functions.items():
            clause_names = {clause for names in clauses for clause in names}
            if not clause_names & {"TRANSPORT_FAILED", "RPCError"}:
                continue
            guards_transport.append((module_id, name))
            # A query call guarded by transport alone is the defect shape. Signal
            # and connect calls that catch RPCError are not queries, so they are
            # not required to name QUERY_REFUSED.
            if "QUERY_REFUSED" not in clause_names and any(
                "query(" in ast.unparse(sub.value)
                for sub in ast.walk(_awaiting_functions(CLI_ROOT.parent.parent / module_id)[name])
                if isinstance(sub, ast.Await)
            ):
                transport_alone.append((module_id, name, tuple(sorted(clause_names))))

    # Anti-vacuity: a sweep that found no transport guard at all would report
    # zero lone ones forever.
    assert sorted(guards_transport) == [
        ("factory/cli/nouns/__init__.py", "_open_client"),
        ("factory/cli/nouns/build.py", "_answer"),
        ("factory/cli/nouns/build.py", "_current_deployed_revision"),
        ("factory/cli/nouns/build.py", "_epic_document"),
        ("factory/cli/nouns/build.py", "_live_spend"),
        ("factory/cli/nouns/build.py", "_query_status"),
        ("factory/cli/nouns/build.py", "_query_why"),
        ("factory/cli/nouns/build.py", "_reset_epic"),
        ("factory/cli/nouns/build.py", "_resolve"),
        ("factory/cli/nouns/build.py", "_send_signal"),
        ("factory/cli/nouns/build.py", "_send_signal_with_args"),
        # 156-US1: the advertisement read queries `epic_status`, so it names the
        # refusal alongside the transport failure.
        ("factory/cli/nouns/build.py", "_worker_advertisement"),
        ("factory/cli/repo.py", "_open_client"),
        ("factory/cli/roadmap.py", "_connect"),
        ("factory/cli/roadmap.py", "_locate"),
        ("factory/cli/roadmap.py", "_signal_run"),
        ("factory/cli/roadmap.py", "_wedged_epics"),
        ("factory/cli/roadmap.py", "roadmap_status_command"),
        ("factory/cli/status.py", "_disposition"),
        ("factory/cli/status.py", "_running_epics"),
        ("factory/cli/status.py", "collect_floor"),
        ("factory/cli/status.py", "run_status_name"),
        # 083-US3: teardown's dispatch read. Neither is a query — the ladder
        # describes, lists and signals nothing — so neither is required to name
        # QUERY_REFUSED, and `transport_alone` below is unchanged by them.
        ("factory/cli/uninstall.py", "_locate_dispatch"),
        ("factory/cli/uninstall.py", "_read_dispatch"),
    ]
    # 268-US2 closed the last transport-only query in roadmap_status_command.
    # Every query guarding transport now also names QUERY_REFUSED (SC-002).
    assert transport_alone == []


def test_no_guard_names_a_class_temporalio_cannot_raise(specs_root: Path) -> None:
    """FR-003 / SC-003: every guarded class is one the installed client raises.

    Grepped out of the installed `temporalio` sources rather than assumed. The
    control is the last assertion: a name nothing raises must not be found, or
    the search answers yes to everything and proves nothing.
    """
    sources = "\n".join(
        path.read_text(encoding="utf-8")
        for path in Path(temporalio.__file__).parent.rglob("*.py")
    )
    guarded = status_module.TRANSPORT_FAILED + status_module.QUERY_REFUSED

    assert len(guarded) == 3
    for guarded_class in guarded:
        assert f"raise {guarded_class.__name__}(" in sources, guarded_class
    assert "raise NotAClassTemporalioRaises(" not in sources


# ============================================================================
# 052 T004 / US1-S4, FR-004 — the repair that would have been worse
# ============================================================================
#
# `except Exception` around the query makes every test above pass and is the
# wrong fix. The command would stop dying and start lying: a genuine defect
# behind a query — the wrong argument, a decode failure, a bug in the renderer
# reached through the result — would render as a blank section with a plausible
# note, which is the same silence one layer along. These two tests exist to be
# in the way of that repair, so both were written before it.

#: Nothing may guard a Temporal call with these.
BLANKET_GUARDS = frozenset({"Exception", "BaseException", "<bare except>"})


#: Sites the sweep reports that do not guard a Temporal call, each with the
#: reason it stands. Compared whole, so an entry whose site is gone fails too.
BLANKET_GUARDS_ALLOWED: dict[tuple[str, str, tuple[str, ...]], str] = {
    ("factory/cli/nouns/build.py", "_live_spend", ("Exception",)): (
        "guards decoding a heartbeat payload already in hand; "
        "test_the_allowed_blanket_guard_is_around_the_decode_alone holds it there"
    ),
}


def _blanket_offenders(
    discovered: Mapping[str, Mapping[str, set[tuple[str, ...]]]],
) -> set[tuple[str, str, tuple[str, ...]]]:
    """Every `except` clause that names a blanket class, by module and function.

    A clause is a tuple of class *names*, and it is the names that are compared:
    this once compared the characters of each name, which match nothing.
    """
    return {
        (module_id, name, clause)
        for module_id, functions in discovered.items()
        for name, clauses in functions.items()
        for clause in clauses
        if BLANKET_GUARDS & set(clause)
    }


def test_no_temporal_call_site_is_guarded_by_a_blanket_except(
    specs_root: Path,
) -> None:
    """FR-004: not `Exception`, not `BaseException`, not a bare `except`.

    The anti-vacuity assertion is the same derived call-site list the sweep
    above uses, so this cannot pass by finding nothing to check, and
    `test_the_blanket_guard_check_reports_each_blanket_class` shows the
    comparison itself can report something.
    """
    discovered = _discovered_guard_modules()
    assert {
        "factory/cli/status.py",
        "factory/cli/nouns/build.py",
    } <= set(discovered), (
        f"discovered set missing required modules: {sorted(discovered)}"
    )

    assert _blanket_offenders(discovered) == set(BLANKET_GUARDS_ALLOWED)


def _blanket_guarded_awaits(function: ast.AST, parents: dict[ast.AST, ast.AST]) -> list[str]:
    """What is awaited under a blanket clause, as the source spells it."""
    guarded = []
    for sub in ast.walk(function):
        if not isinstance(sub, ast.Await):
            continue
        try_node = _nearest_try_ancestor(sub, function, parents)
        if try_node is not None and any(
            BLANKET_GUARDS & set(_caught_names(handler)) for handler in try_node.handlers
        ):
            guarded.append(ast.unparse(sub.value))
    return guarded


def test_the_allowed_blanket_guard_is_around_the_decode_alone(specs_root: Path) -> None:
    """The allowance names a function, and the function also describes the epic. A
    blanket clause added beside the two that guard that call would be allowed too."""
    functions = _awaiting_functions(CLI_ROOT / "nouns" / "build.py")
    parents = functions.pop("__parents__")

    guarded = _blanket_guarded_awaits(functions["_live_spend"], parents)  # type: ignore[arg-type]

    assert guarded
    for awaited in guarded:
        assert "converter.decode(" in awaited and "handle." not in awaited


@pytest.mark.parametrize(
    "loop",
    ["async for run in client.list_workflows(): pass", "[run async for run in client.list_workflows()]"],
)
def test_the_sweep_sees_the_guard_around_an_async_loop(loop: str, tmp_path: Path) -> None:
    """A listing is read by iterating it, and nothing there is awaited by name."""
    module = tmp_path / "module.py"
    module.write_text(
        f"async def reads(client):\n    try:\n        {loop}\n    except Exception:\n        pass\n",
        encoding="utf-8",
    )
    functions = _awaiting_functions(module)
    parents = functions.pop("__parents__")

    assert _try_groups(functions["reads"], parents) == {("Exception",)}  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "clause",
    [
        ("Exception",),
        ("BaseException",),
        ("<bare except>",),
        ("RPCError", "BaseException"),
    ],
)
def test_the_blanket_guard_check_reports_each_blanket_class(
    clause: tuple[str, ...],
) -> None:
    """The control: a blanket class is reported, alone or beside a named one."""
    discovered = {"module.py": {"reads": {clause, ("RPCError",), ("QUERY_REFUSED",)}}}

    assert _blanket_offenders(discovered) == {("module.py", "reads", clause)}


def test_a_query_failure_that_is_neither_transport_nor_refusal_still_escapes(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
    evidence_store: Path,
) -> None:
    """US1-S4: the exception still escapes, and the operator still hears about it.

    The runtime half of FR-004. A `ValueError` out of the roadmap query is a
    real defect, not a degradation, and it must reach the CLI's boundary
    handler exactly as it does today — exit 1, named on stderr, nothing
    swallowed into a note. This is the assertion a blanket `except` breaks.
    """
    refusing_floor(fake_temporal, ValueError("a real defect, not a refusal"))

    result = invoke("status", str(specs_root))

    assert result.code == 1
    assert "unexpected error" in result.stderr
    assert "a real defect, not a refusal" in result.stderr
    assert result.stdout == ""


def test_an_epic_with_no_table_is_not_paced_as_a_finished_one(
    fake_temporal: Callable[..., FakeTemporalClient],
    specs_root: Path,
    evidence_store: Path,
) -> None:
    """The pace section must not turn "would not answer" into "nothing left".

    Written because a mutation survived: removing `_pace`'s skip left the whole
    suite green. An epic that refused its query has an empty node table, so it
    would be measured as `0 of 0 stories remaining` — which renders identically
    to an epic that has finished every story, in the one section an operator
    reads to judge how much work is left. The two readings must not collide.
    """
    fake_temporal(
        workflows={
            "roadmap-specs": FakeWorkflow(roadmap_document()),
            f"epic-{RUNNING_SPEC}": FakeWorkflow(
                WorkflowQueryFailedError(REFUSAL_MESSAGE)
            ),
        }
    )

    result = invoke("status", str(specs_root))
    machine = invoke("status", str(specs_root), "--json").json
    pace = section(result.stdout, "pace")

    assert result.code == 0, result.stderr
    assert "0 of 0 stories remaining" not in pace
    assert "no running epic answered with a story table" in pace
    assert machine["pace"] == []
    # ...and the epic is still on the report, in the section that can say why.
    assert "unavailable" in section(result.stdout, "epics")
