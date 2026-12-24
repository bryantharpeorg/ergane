"""Owned status_read_bound counterexamples at both production read boundaries.

The watchdog is independent of the shorter application deadline. It makes a
missing bound fail finitely; it does not supply the expected transport error.
No fixture contacts a Temporal server or claims a real SDK infinite wait.
"""
from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest
from temporalio.client import WorkflowQueryFailedError, WorkflowQueryRejectedError
from temporalio.service import RPCError, RPCStatusCode

import factory.cli.nouns as nouns
import factory.cli.nouns.build as current
import factory.workgraph.cli as retained
from factory.cli.errors import OperatorError
from factory.cli.main import main as ergane_main
from factory.usage.models import UsageSnapshot

EPIC = "owned-status"
WORKFLOW = "epic-owned-status"
RUN = "owned-closed-run"
APPLICATION_SECONDS = 0.04
WATCHDOG_SECONDS = 0.4
UNKNOWN_REVISION = (
    "worker revision is unknown (CLI revision unknown); "
    "the worker predates this check or is not a git checkout"
)
#: What the current surface still says of the owned agent when its heartbeat
#: payload yields no spend. The retained surface drops the agent, as it always
#: did; it is a frozen copy nothing dispatches to.
UNPRICED_AGENT = {"us1": {"state": "STARTED", "activity_attempt": 2}}


def facts(*, completed=False):
    return {
        "epic_state": "COMPLETED" if completed else "RUNNING",
        "nodes": {"us1": {
            "state": "KILLED" if completed else "RUNNING", "attempt": 2,
            "branch": "factory/owned/us1", "persona": "implementer",
            "model_alias": "recorded-model", "terminal_reason": "operator kill" if completed else None,
        }},
    }


class OwnedReads:
    def __init__(self, *, stalled=None, completed=False, faults=None, delays=None, watchdog=None):
        self.stalled = stalled
        self.completed = completed
        self.faults = faults or {}
        self.delays = delays or {}
        self.watchdog = watchdog
        self.document = facts(completed=completed)
        self.calls = []
        self.handles = []
        self.pending = set()
        self.released = []
        self.cancelled = []
        self.entered = asyncio.Event()
        self.describes = 0
        self.data_converter = SimpleNamespace(decode=self.decode)

    async def read(self, name, value):
        self.calls.append(name)
        self.pending.add(name)
        try:
            if name == self.stalled:
                self.entered.set()
                if self.watchdog is None:
                    await asyncio.Event().wait()
                else:
                    await asyncio.wait_for(asyncio.Event().wait(), self.watchdog)
            if name in self.delays:
                await asyncio.sleep(self.delays[name])
            if name in self.faults:
                raise self.faults[name]
            return value
        except asyncio.CancelledError:
            self.cancelled.append(name)
            raise
        finally:
            self.pending.remove(name)
            self.released.append(name)

    async def connect(self):
        return await self.read("connect", self)

    def get_workflow_handle(self, identity, **kwargs):
        assert identity == WORKFLOW
        self.handles.append((identity, kwargs))
        return SimpleNamespace(id=identity, describe=self.describe, query=self.query,
                               result=lambda **options: self.result(kwargs, options))

    async def describe(self):
        self.describes += 1
        name = "describe" if self.describes == 1 else "spend describe"
        activity = SimpleNamespace(
            activity_id="us1", activity_type=SimpleNamespace(name="run_agent_attempt"),
            state=2, attempt=2, heartbeat_details=SimpleNamespace(payloads=["owned-payload"]),
            HasField=lambda field: field in {"activity_type", "heartbeat_details"},
        )
        return await self.read(name, SimpleNamespace(
            id=WORKFLOW, run_id=RUN,
            status=SimpleNamespace(name="COMPLETED" if self.completed else "RUNNING"),
            raw_description=SimpleNamespace(pending_activities=[activity]),
        ))

    async def query(self, name):
        assert name == "epic_status"
        return await self.read("query", self.document)

    async def result(self, binding, options):
        assert binding == {"run_id": RUN}
        assert options == {"follow_runs": False}
        return await self.read("completed result", self.document)

    async def decode(self, payloads, types):
        assert payloads == ["owned-payload"]
        return await self.read("heartbeat decode", [UsageSnapshot(1.25, "owned-capture")])


@pytest.fixture(params=[current, retained], ids=["registered", "retained"])
def surface(request, monkeypatch):
    module = request.param
    # Declared module-local seam; raising=False lets the pre-fix counterexample
    # reach the real unbounded read rather than fail on a missing test dial.
    monkeypatch.setattr(module, "STATUS_READ_TIMEOUT_S", APPLICATION_SECONDS, raising=False)
    if module is current:
        monkeypatch.setattr(module, "_cli_revision", lambda: None)
        monkeypatch.setattr(module, "_landing_head", lambda document: None)
    return module


def install(monkeypatch, surface, reads):
    monkeypatch.setattr(surface, "_connect", reads.connect)


def assert_released(reads, before):
    assert reads.pending == before
    assert reads.released == reads.calls


@pytest.mark.parametrize("as_json", [False, True], ids=["human", "json"])
@pytest.mark.parametrize("surface,operation", [
    (current, "connect"), (current, "describe"), (current, "query"),
    (current, "completed result"),
    (retained, "connect"), (retained, "describe"), (retained, "query"),
], indirect=["surface"], ids=["current-connect", "current-describe", "current-query",
                             "current-result", "retained-connect", "retained-describe", "retained-query"])
async def test_status_read_bound(surface, monkeypatch, as_json, operation, capsys):
    reads = OwnedReads(stalled=operation, completed=operation == "completed result")
    install(monkeypatch, surface, reads)
    before = set(reads.pending)
    expected_error = OperatorError if surface is current else retained._OperatorError
    started = asyncio.get_running_loop().time()
    try:
        with pytest.raises(expected_error) as failed:
            await asyncio.wait_for(surface._query_status(EPIC, as_json=as_json), WATCHDOG_SECONDS)
        assert failed.value.code == (3 if surface is current else 2)
        assert EPIC in str(failed.value) and operation in str(failed.value)
        assert "deadline" in str(failed.value) and "timed out" in str(failed.value)
        assert asyncio.get_running_loop().time() - started < WATCHDOG_SECONDS
        assert reads.cancelled == [operation]
        assert capsys.readouterr().out == ""
    finally:
        # Retain lifecycle assertions even when the watchdog/transport check fails.
        assert_released(reads, before)


@pytest.mark.parametrize("as_json", [False, True])
async def test_success_preserves_facts_order_and_live_spend(surface, monkeypatch, capsys, as_json):
    reads = OwnedReads()
    install(monkeypatch, surface, reads)
    assert await surface._query_status(EPIC, as_json=as_json) == 0
    output = capsys.readouterr().out
    assert reads.calls == (["connect", "describe", "query"] if surface is current else
                           ["connect", "query", "describe"]) + ["spend describe", "heartbeat decode"]
    if as_json:
        document = json.loads(output)
        assert document["nodes"] == facts()["nodes"]
        assert document["epic_state"] == "RUNNING" and document["execution_status"] == "RUNNING"
        assert document["live_spend"]["us1"]["spend_usd"] == 1.25
        assert "refusal" not in document
    else:
        assert "execution RUNNING" in output and "factory/owned/us1" in output
        assert "$1.25" in output
    assert_released(reads, set())


@pytest.mark.parametrize("as_json", [False, True])
async def test_exact_completed_result_is_original_fact(monkeypatch, capsys, as_json):
    reads = OwnedReads(completed=True, faults={"query": AssertionError("must not query latest run")})
    install(monkeypatch, current, reads)
    monkeypatch.setattr(current, "_cli_revision", lambda: None)
    assert await current._query_status(EPIC, as_json=as_json) == 0
    output = capsys.readouterr().out
    assert reads.handles == [(WORKFLOW, {}), (WORKFLOW, {"run_id": RUN})]
    assert reads.calls == ["connect", "describe", "completed result"]
    if as_json:
        assert json.loads(output) == {**facts(completed=True), "execution_status": "COMPLETED",
                                     "skew_notice": UNKNOWN_REVISION}
    else:
        assert "recorded-model" in output and "operator kill" in output and "KILLED" in output
    assert_released(reads, set())


@pytest.mark.parametrize("as_json", [False, True])
@pytest.mark.parametrize("error", [WorkflowQueryFailedError("owned refusal"), WorkflowQueryRejectedError(None)])
async def test_true_query_refusal_retains_supported_contract(surface, monkeypatch, capsys, as_json, error):
    reads = OwnedReads(faults={"query": error})
    install(monkeypatch, surface, reads)
    if surface is retained:
        with pytest.raises(type(error)):
            await surface._query_status(EPIC, as_json=as_json)
        assert capsys.readouterr().out == ""
    else:
        assert await surface._query_status(EPIC, as_json=as_json) == 0
        output = capsys.readouterr().out
        refusal = str(error) or type(error).__name__
        if as_json:
            assert json.loads(output) == {"nodes": {}, "execution_status": "RUNNING", "refusal": refusal,
                                         "skew_notice": UNKNOWN_REVISION}
        else:
            assert output.strip() == f"epic {EPIC}  unavailable  ({refusal})"
    assert_released(reads, set())


@pytest.mark.parametrize("error", [ValueError("owned bug"), AssertionError("owned assertion"), TimeoutError("SDK timeout")])
async def test_unknown_read_errors_are_not_local_deadlines_or_refusals(surface, monkeypatch, error):
    reads = OwnedReads(faults={"query": error})
    install(monkeypatch, surface, reads)
    with pytest.raises(type(error)) as raised:
        await surface._query_status(EPIC, as_json=True)
    assert raised.value is error
    assert_released(reads, set())


@pytest.mark.parametrize("status", [RPCStatusCode.NOT_FOUND, RPCStatusCode.UNAVAILABLE])
@pytest.mark.parametrize("operation", ["query", "describe"])
async def test_sdk_transport_controls_keep_existing_codes(surface, monkeypatch, status, operation):
    reads = OwnedReads(faults={operation: RPCError("owned transport", status, b"")})
    install(monkeypatch, surface, reads)
    error_type = OperatorError if surface is current else retained._OperatorError
    with pytest.raises(error_type) as raised:
        await surface._query_status(EPIC, as_json=True)
    missing = status is RPCStatusCode.NOT_FOUND and (surface is current or operation == "query")
    assert raised.value.code == (1 if missing else (3 if surface is current else 2))
    assert ("no epic" if missing else "owned transport") in str(raised.value)
    assert_released(reads, set())


@pytest.mark.parametrize("operation", ["spend describe", "heartbeat decode"])
@pytest.mark.parametrize("as_json", [False, True])
async def test_optional_stalls_keep_spend_unavailable(surface, monkeypatch, operation, as_json, capsys):
    reads = OwnedReads(stalled=operation)
    install(monkeypatch, surface, reads)
    before = set(reads.pending)
    started = asyncio.get_running_loop().time()
    try:
        code = await asyncio.wait_for(surface._query_status(EPIC, as_json=as_json), WATCHDOG_SECONDS)
        assert code == 0
        assert asyncio.get_running_loop().time() - started < WATCHDOG_SECONDS
        output = capsys.readouterr().out
        if as_json:
            document = json.loads(output)
            assert document["nodes"] == facts()["nodes"]
            assert document["execution_status"] == "RUNNING"
            if surface is current and operation == "heartbeat decode":
                # The agent was read before its payload was tried (147 FR-007).
                assert document["live_spend"] == UNPRICED_AGENT
            else:
                assert "live_spend" not in document
        else:
            assert "execution RUNNING" in output and "factory/owned/us1" in output
            assert "$" not in output
        assert reads.cancelled == [operation]
    finally:
        assert_released(reads, before)


@pytest.mark.parametrize("operation", ["spend describe", "heartbeat decode"])
async def test_standalone_optional_helper_is_also_bounded(surface, operation):
    reads = OwnedReads(stalled=operation)
    reads.describes = 1
    before = set(reads.pending)
    try:
        assert await asyncio.wait_for(
            surface._live_spend(reads, reads.get_workflow_handle(WORKFLOW), reads.document),
            WATCHDOG_SECONDS,
        ) == (
            UNPRICED_AGENT
            if surface is current and operation == "heartbeat decode"
            else {}
        )
        assert reads.cancelled == [operation]
    finally:
        assert_released(reads, before)


@pytest.mark.parametrize("fault", ["transport", "empty-heartbeat", "decode-error"])
@pytest.mark.parametrize("as_json", [False, True])
async def test_unavailable_optional_evidence_never_becomes_zero(surface, monkeypatch, fault, as_json, capsys):
    reads = OwnedReads()
    if fault == "transport":
        reads.faults["spend describe"] = RPCError("optional unavailable", RPCStatusCode.UNAVAILABLE, b"")
    elif fault == "empty-heartbeat":
        async def empty_decode(payloads, types):
            return await reads.read("heartbeat decode", [None])
        reads.data_converter.decode = empty_decode
    else:
        reads.faults["heartbeat decode"] = ValueError("owned malformed heartbeat")
    install(monkeypatch, surface, reads)
    assert await surface._query_status(EPIC, as_json=as_json) == 0
    output = capsys.readouterr().out
    if as_json:
        document = json.loads(output)
        assert document["nodes"] == facts()["nodes"]
        if surface is current and fault in ("empty-heartbeat", "decode-error"):
            assert document["live_spend"] == UNPRICED_AGENT
        else:
            assert "live_spend" not in document
    else:
        assert "execution RUNNING" in output and "$" not in output
    assert_released(reads, set())


async def test_owned_counterexample_detects_missing_containment(surface, monkeypatch):
    # Negative control: retain a finite reproduction of the missing application
    # bound without mutating source or contacting a real provider.
    async def unbounded(self, operation, name, *, optional=False):
        return await operation
    monkeypatch.setattr(retained._StatusDeadline, "read", unbounded)
    reads = OwnedReads(stalled="heartbeat decode")
    install(monkeypatch, surface, reads)
    before = set(reads.pending)
    try:
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(surface._query_status(EPIC, as_json=True), 0.08)
        assert reads.calls[-1] == "heartbeat decode"
        assert reads.cancelled == ["heartbeat decode"]
    finally:
        assert_released(reads, before)


@pytest.mark.parametrize("surface,operation", [
    (current, "connect"), (current, "describe"), (current, "query"),
    (current, "completed result"), (current, "spend describe"), (current, "heartbeat decode"),
    (retained, "connect"), (retained, "describe"), (retained, "query"),
    (retained, "spend describe"), (retained, "heartbeat decode"),
], indirect=["surface"])
async def test_outer_cancellation_releases_owned_read(surface, monkeypatch, operation, capsys):
    reads = OwnedReads(stalled=operation, completed=operation == "completed result")
    install(monkeypatch, surface, reads)
    monkeypatch.setattr(surface, "STATUS_READ_TIMEOUT_S", 1.0)
    before = set(reads.pending)
    task = asyncio.create_task(surface._query_status(EPIC, as_json=True))
    try:
        await asyncio.wait_for(reads.entered.wait(), WATCHDOG_SECONDS)
        assert reads.pending - before == {operation}
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, WATCHDOG_SECONDS)
        assert task.done() and task.cancelled()
        assert reads.cancelled == [operation]
        assert capsys.readouterr().out == ""
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        assert_released(reads, before)


@pytest.mark.parametrize("operation", ["query", "spend describe", "heartbeat decode"])
async def test_nested_reads_share_total_budget(surface, monkeypatch, operation, capsys):
    # Two earlier reads consume most of the budget. A reset at the stalled
    # primary or optional read would take >=0.38s and fail the 0.28s watchdog.
    monkeypatch.setattr(surface, "STATUS_READ_TIMEOUT_S", 0.20)
    earlier = {"connect": 0.09, "describe" if surface is current else "query": 0.09}
    if operation == "query" and surface is retained:
        operation = "describe"
    reads = OwnedReads(stalled=operation, delays=earlier)
    install(monkeypatch, surface, reads)
    before = set(reads.pending)
    try:
        if operation in {"query", "describe"}:
            error_type = OperatorError if surface is current else retained._OperatorError
            with pytest.raises(error_type) as raised:
                await asyncio.wait_for(surface._query_status(EPIC, as_json=True), 0.28)
            assert raised.value.code == (3 if surface is current else 2)
            assert operation in str(raised.value)
        else:
            assert await asyncio.wait_for(surface._query_status(EPIC, as_json=True), 0.28) == 0
            live = json.loads(capsys.readouterr().out).get("live_spend")
            listed = surface is current and operation == "heartbeat decode"
            assert live == (UNPRICED_AGENT if listed else None)
        assert reads.cancelled == [operation]
    finally:
        assert_released(reads, before)


@pytest.mark.parametrize("as_json", [False, True])
@pytest.mark.parametrize("operation", ["connect", "describe", "query", "completed result"])
def test_registered_cli_returns_transport_exit_and_names_read(monkeypatch, capsys, operation, as_json):
    reads = OwnedReads(stalled=operation, completed=operation == "completed result", watchdog=WATCHDOG_SECONDS)
    monkeypatch.setattr(nouns, "_open_client", reads.connect)
    # Discovery imports this value into the actual newly loaded noun module.
    monkeypatch.setattr(retained, "STATUS_READ_TIMEOUT_S", APPLICATION_SECONDS)
    args = ["build", "status", EPIC] + (["--json"] if as_json else [])
    before = set(reads.pending)
    try:
        assert ergane_main(args) == 3
        output = capsys.readouterr()
        assert output.out == ""
        assert EPIC in output.err and operation in output.err and "timed out" in output.err
        assert reads.cancelled == [operation]
    finally:
        assert_released(reads, before)


@pytest.mark.parametrize("fault", ["missing-run", "foreign-result", "failed-result"])
@pytest.mark.parametrize("as_json", [False, True])
async def test_completion_unavailable_keeps_legacy_query_fallback(monkeypatch, capsys, fault, as_json):
    from temporalio.client import WorkflowFailureError

    reads = OwnedReads(completed=True, faults={"query": WorkflowQueryFailedError("legacy refusal")})
    if fault == "missing-run":
        original = reads.describe
        async def missing_run():
            result = await original()
            result.run_id = None
            return result
        reads.describe = missing_run
    elif fault == "foreign-result":
        reads.document["run_id"] = "another-run"
    else:
        reads.faults["completed result"] = WorkflowFailureError(cause=ValueError("owned failure"))
    install(monkeypatch, current, reads)
    monkeypatch.setattr(current, "_cli_revision", lambda: None)
    assert await current._query_status(EPIC, as_json=as_json) == 0
    output = capsys.readouterr().out
    assert "legacy refusal" in output and "completion result unavailable" in output
    if as_json:
        document = json.loads(output)
        assert document["nodes"] == {} and document["execution_status"] == "COMPLETED"
    assert ("completed result" in reads.calls) == (fault != "missing-run")
    assert reads.handles[-1] == (WORKFLOW, {} if fault == "missing-run" else {"run_id": RUN})
    assert_released(reads, set())
