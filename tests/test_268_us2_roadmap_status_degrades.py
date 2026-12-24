"""268 US2: a refused roadmap query still leaves an operator-readable answer."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, Callable

import pytest
from temporalio.client import (
    WorkflowExecutionStatus,
    WorkflowQueryFailedError,
    WorkflowQueryRejectedError,
)
from temporalio.service import RPCError, RPCStatusCode

from factory.cli.errors import EXIT_OK, EXIT_TRANSPORT
from tests.test_roadmap_wedge_visibility import (
    BARE_ID,
    NEWEST_RUN,
    SPECS_ROOT,
    WEDGED_ERROR,
    FakeTemporalClient,
    FakeWorkflow,
    _at,
    _status_document,
    fake_temporal,
    invoke,
    scheduled_floor,
)


REFUSAL = (
    "[TMPRL1100] Nondeterminism error: Activity machine does not handle this event: "
    "HistoryEvent(id: 67, StartChildWorkflowExecutionInitiated)"
)
DISPOSITION = (
    "schedule: ergane-roadmap (starved: no tick has ever started, 0 ticks skipped)\n"
    f"run: {NEWEST_RUN}\n"
    "next tick: 2026-08-15T16:00:00+00:00\n"
)
# Captured from the unchanged base, including whitespace and field order.
#: The run answers and is open, so it is what holds this schedule back.
HEALTHY_HUMAN = DISPOSITION.replace(
    "(starved: no tick has ever started, 0 ticks skipped)",
    "(held: by a run working on 011-agent-sandbox; ticks are skipped until it ends)",
) + (
    "dispatch: running\n"
    "concurrency: 1 epic(s), 1 node(s)\n"
    "running: 011-agent-sandbox\n"
    "parked: 0\n"
    "specs:\n"
    "  [*] 011-agent-sandbox: ready (landed=False, promoted=False)\n"
)
HEALTHY_JSON = '''{
  "specs": [
    {
      "spec_dir": "011-agent-sandbox",
      "state": "ready",
      "dispatchable": true,
      "blockers": [],
      "landed": false,
      "unlanded": [],
      "rendered_state": "",
      "landed_kind": null,
      "satisfied_as": {},
      "promoted": false,
      "drifted": false
    }
  ],
  "running": [
    "011-agent-sandbox"
  ],
  "parked": [],
  "max_concurrent_epics": 1,
  "max_concurrent_nodes": 1,
  "paused": false,
  "held_by": []
}
'''
WEDGED_STDERR = (
    f"ergane: roadmap 'specs' is wedged (run {NEWEST_RUN} has a failing workflow task). "
    "Terminate the run and let the schedule start a fresh one.\n"
)


def refused_floor(
    fake_temporal: Callable[..., FakeTemporalClient],
    monkeypatch: pytest.MonkeyPatch,
    *,
    status: WorkflowExecutionStatus | None = WorkflowExecutionStatus.FAILED,
    query_error: Exception | None = None,
    describe_error: Exception | None = None,
) -> FakeTemporalClient:
    client = scheduled_floor(fake_temporal)
    client.workflows[NEWEST_RUN].query_error = (
        WorkflowQueryFailedError(REFUSAL) if query_error is None else query_error
    )
    original_get_handle = client.get_workflow_handle

    def get_handle(workflow_id: str, **kwargs: Any) -> Any:
        handle = original_get_handle(workflow_id, **kwargs)
        if workflow_id == NEWEST_RUN:
            async def describe() -> Any:
                client.described.append(workflow_id)
                if describe_error is not None:
                    raise describe_error
                return SimpleNamespace(status=status)

            handle.describe = describe
        return handle

    monkeypatch.setattr(client, "get_workflow_handle", get_handle)
    return client


def test_closed_refused_run_reports_disposition_and_failure(
    fake_temporal: Callable[..., FakeTemporalClient],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = refused_floor(fake_temporal, monkeypatch)

    result = invoke("roadmap", "status", SPECS_ROOT)

    assert result.code == EXIT_OK, result
    assert result.stderr == ""
    assert result.stdout == (
        DISPOSITION + f"last run: closed FAILED\nstatus unavailable: {REFUSAL}\n"
    )
    assert "Traceback" not in result.stdout + result.stderr
    assert "unexpected error" not in result.stdout + result.stderr
    assert client.queried == [(NEWEST_RUN, "roadmap_status")]
    assert client.described == [BARE_ID, NEWEST_RUN]


@pytest.mark.parametrize("as_json", [False, True])
def test_open_refused_run_names_history_and_terminate_remedy(
    fake_temporal: Callable[..., FakeTemporalClient],
    monkeypatch: pytest.MonkeyPatch,
    as_json: bool,
) -> None:
    refused_floor(
        fake_temporal,
        monkeypatch,
        status=WorkflowExecutionStatus.RUNNING,
        query_error=WorkflowQueryFailedError(REFUSAL + "\nprivate payload details"),
    )

    result = invoke("roadmap", "status", SPECS_ROOT, *(["--json"] if as_json else []))

    assert result.code == EXIT_TRANSPORT
    assert result.stdout == ""
    assert result.stderr == (
        f"ergane: roadmap run {NEWEST_RUN} (RUNNING): "
        f"its history does not replay on this worker: '{REFUSAL}'. "
        "Terminate the run and let the schedule start a fresh one.\n"
    )
    assert len(result.stderr.splitlines()) == 1
    assert "private payload details" not in result.stderr
    assert "Traceback" not in result.stdout + result.stderr
    assert "unexpected error" not in result.stdout + result.stderr


@pytest.mark.parametrize(
    "status", [WorkflowExecutionStatus.FAILED, WorkflowExecutionStatus.COMPLETED]
)
def test_closed_refused_json_has_no_document(
    fake_temporal: Callable[..., FakeTemporalClient],
    monkeypatch: pytest.MonkeyPatch,
    status: WorkflowExecutionStatus,
) -> None:
    refused_floor(fake_temporal, monkeypatch, status=status)

    result = invoke("roadmap", "status", SPECS_ROOT, "--json")

    assert result.code == EXIT_TRANSPORT
    assert result.stdout == ""
    assert result.stderr == (
        f"ergane: roadmap run {NEWEST_RUN} (closed {status.name}): "
        f"status unavailable: {REFUSAL}\n"
    )
    assert len(result.stderr.splitlines()) == 1
    assert "Traceback" not in result.stdout + result.stderr
    assert "unexpected error" not in result.stdout + result.stderr


@pytest.mark.parametrize("as_json", [False, True])
@pytest.mark.parametrize(
    "describe_error",
    [
        None,
        RuntimeError("describe failed"),
        RPCError("offline", RPCStatusCode.UNAVAILABLE, b""),
        # What the client raises for a run in a state it has no name for.
        ValueError("describe failed: 8 is not a valid WorkflowExecutionStatus"),
    ],
    ids=[
        "status-is-None",
        "describe-runtime-error",
        "describe-rpc-error",
        "describe-names-an-unknown-status",
    ],
)
def test_unreadable_close_status_is_unknown(
    fake_temporal: Callable[..., FakeTemporalClient],
    monkeypatch: pytest.MonkeyPatch,
    as_json: bool,
    describe_error: Exception | None,
) -> None:
    refused_floor(fake_temporal, monkeypatch, status=None, describe_error=describe_error)

    result = invoke("roadmap", "status", SPECS_ROOT, *(["--json"] if as_json else []))

    if as_json:
        assert result.code == EXIT_TRANSPORT
        assert result.stdout == ""
        assert result.stderr == (
            f"ergane: roadmap run {NEWEST_RUN} (closed unknown): "
            f"status unavailable: {REFUSAL}\n"
        )
        assert len(result.stderr.splitlines()) == 1
    else:
        assert result.code == EXIT_OK
        assert result.stderr == ""
        assert result.stdout == (
            DISPOSITION + f"last run: closed unknown\nstatus unavailable: {REFUSAL}\n"
        )
    assert "Traceback" not in result.stdout + result.stderr
    assert "unexpected error" not in result.stdout + result.stderr
    assert "describe failed" not in result.stdout + result.stderr


@pytest.mark.parametrize("as_json", [False, True])
@pytest.mark.parametrize(
    "error,first_line",
    [
        (WorkflowQueryFailedError(REFUSAL + "\nprivate payload details"), REFUSAL),
        (WorkflowQueryFailedError(""), "WorkflowQueryFailedError"),
        (
            WorkflowQueryRejectedError(WorkflowExecutionStatus.FAILED),
            str(WorkflowQueryRejectedError(WorkflowExecutionStatus.FAILED)),
        ),
    ],
    ids=["multiline", "empty", "query-rejected"],
)
def test_refusal_uses_only_first_line_or_exception_type(
    fake_temporal: Callable[..., FakeTemporalClient],
    monkeypatch: pytest.MonkeyPatch,
    as_json: bool,
    error: Exception,
    first_line: str,
) -> None:
    refused_floor(fake_temporal, monkeypatch, query_error=error)

    result = invoke("roadmap", "status", SPECS_ROOT, *(["--json"] if as_json else []))

    if as_json:
        assert result.code == EXIT_TRANSPORT
        assert result.stdout == ""
        assert result.stderr == (
            f"ergane: roadmap run {NEWEST_RUN} (closed FAILED): "
            f"status unavailable: {first_line}\n"
        )
        assert len(result.stderr.splitlines()) == 1
    else:
        assert result.code == EXIT_OK
        assert result.stderr == ""
        assert result.stdout == (
            DISPOSITION + f"last run: closed FAILED\nstatus unavailable: {first_line}\n"
        )
    assert "private payload details" not in result.stdout + result.stderr
    assert "Traceback" not in result.stdout + result.stderr
    assert "unexpected error" not in result.stdout + result.stderr


@pytest.mark.parametrize("as_json", [False, True])
def test_healthy_output_is_byte_identical(
    fake_temporal: Callable[..., FakeTemporalClient], as_json: bool
) -> None:
    """What a healthy run prints has not moved.

    The human view describes the run it quotes, once, to learn whether it is
    still alive, and each epic that run calls running, to learn whether it moves;
    for healthy ones the answers add nothing to the page.
    """
    client = scheduled_floor(fake_temporal)

    result = invoke("roadmap", "status", SPECS_ROOT, *(["--json"] if as_json else []))

    assert result.code == EXIT_OK
    assert result.stdout == (HEALTHY_JSON if as_json else HEALTHY_HUMAN)
    assert result.stderr == ""
    assert client.queried == [(NEWEST_RUN, "roadmap_status")]
    assert client.described == [
        BARE_ID,
        *([] if as_json else [NEWEST_RUN, "epic-011-agent-sandbox"]),
    ]


@pytest.mark.parametrize("as_json", [False, True])
def test_wedged_rpc_output_is_byte_identical_without_describing_located_run(
    fake_temporal: Callable[..., FakeTemporalClient], as_json: bool
) -> None:
    client = scheduled_floor(
        fake_temporal,
        workflows={
            NEWEST_RUN: FakeWorkflow(
                _status_document(),
                _at(15),
                query_error=RPCError(WEDGED_ERROR, RPCStatusCode.INVALID_ARGUMENT, b""),
            )
        },
    )

    result = invoke("roadmap", "status", SPECS_ROOT, *(["--json"] if as_json else []))

    assert result.code == EXIT_TRANSPORT
    assert result.stdout == ""
    assert result.stderr == WEDGED_STDERR
    assert client.queried == [(NEWEST_RUN, "roadmap_status")]
    assert client.described == [BARE_ID]
