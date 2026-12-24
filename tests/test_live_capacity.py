"""The production capacity read against a real Temporal namespace (FR-002).

The roadmap's `count_open_epics` delegates to `_open_epics_provider`, which in
production is `_list_open_epics`. The time-skipping workflow tests replace
that provider with a scripted set (`tests/test_roadmap_scheduler.py`), so they
never exercise the real visibility query. This file closes that gap: it calls
the production read directly against a real namespace, with real workflows
started and stopped, and asserts the query behaves as FR-001 requires.

That namespace is one set aside for this file, and it has to be named in
`ERGANE_LIVE_CAPACITY_NAMESPACE`. The probes carry `epic-` ids, because that
prefix is what the read under test looks for, so on a factory's own namespace a
leaked probe is an open epic that takes a slot from real work. A namespace this
host's factory uses is refused, whether the environment or the control-plane
config names it. The probes also run on a task queue of their own and close
themselves on the server after two minutes, so a killed run leaves nothing
behind.

Like `test_live_judge.py`, this lives in the live tier: it skips with a named
reason when no namespace is set aside or no Temporal server answers, and it does
not make the offline suite red. Mark `live_capacity` selects it;
`-m "not live_capacity"` deselects it.
"""

from __future__ import annotations

import asyncio
import os
import socket
import subprocess
import sys
import time
import uuid
from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from temporalio import workflow
from temporalio.api.workflowservice.v1 import DescribeNamespaceRequest
from temporalio.client import Client
from temporalio.service import RPCError, RPCStatusCode
from temporalio.testing import ActivityEnvironment
from temporalio.worker import UnsandboxedWorkflowRunner, Worker

from factory.activities import roadmap_activities
from factory.controlplane.resolve import resolve_temporal_target
from factory.env import ERGANE_CONFIG_PATH_ENV
from factory.notify.service import (
    DEFAULT_TEMPORAL_ADDRESS,
    DEFAULT_TEMPORAL_NAMESPACE,
    TEMPORAL_ADDRESS_ENV,
    TEMPORAL_NAMESPACE_ENV,
)
from factory.workgraph.workflow import TASK_QUEUE
from tests.test_namespace_one_literal import _write_config

#: Names the namespace set aside for these probes. Nothing else opts the tier in:
#: `TEMPORAL_NAMESPACE` names the factory's own, and an operator's shell has it
#: exported.
LIVE_CAPACITY_NAMESPACE_ENV = "ERGANE_LIVE_CAPACITY_NAMESPACE"

#: What `scripts/ergane-env.sh` calls this repository's own live namespace.
FACTORY_NAMESPACE = "factory"

#: No production worker polls this queue, so a leaked probe reaches none.
PROBE_TASK_QUEUE = "ergane-live-capacity-probes"

#: The server closes a probe, and the whole chain of one that continued as new,
#: once this runs out. A probe lives for seconds; the `finally` blocks below
#: cannot help a run that was killed.
PROBE_EXECUTION_TIMEOUT = timedelta(minutes=2)

#: Maximum time to spend polling visibility until the expected condition holds.
#: Kept short because the local dev-server index is near-real-time; the old fixed
#: 5-second sleep paid the full budget every call and pushed this live test over
#: 15 seconds. Polling moves the common case to milliseconds while keeping a
#: bounded timeout.
_VISIBILITY_POLL_TIMEOUT_SECONDS = 3.0
_VISIBILITY_POLL_INTERVAL_SECONDS = 0.2

#: A trivial workflow we can start under controlled ids to observe the capacity
#: read. It must run long enough to be listed as RUNNING, then complete on cue.
@workflow.defn(name="CapacityProbeWorkflow")
class _CapacityProbeWorkflow:
    def __init__(self) -> None:
        self._release = False

    @workflow.run
    async def run(self) -> str:
        await workflow.wait_condition(lambda: self._release)
        return "released"

    @workflow.signal
    def release(self) -> None:
        self._release = True


@workflow.defn(name="CapacityContinueAsNewProbeWorkflow")
class _ContinueAsNewProbeWorkflow:
    """Probe that continues-as-new once, then waits for a release signal.

    The original run ends with status ``CONTINUED_AS_NEW``; the new run keeps
    the same workflow id and becomes ``RUNNING``. This lets the live test prove
    the capacity read does not count a continued-as-new execution as open once
    the chain finishes.
    """

    def __init__(self) -> None:
        self._release = False

    @workflow.run
    async def run(self, iteration: int = 0) -> str:
        if iteration == 0:
            workflow.continue_as_new(1)
        await workflow.wait_condition(lambda: self._release)
        return "released"

    @workflow.signal
    def release(self) -> None:
        self._release = True


def _parse_address(address: str) -> tuple[str, int]:
    """Split ``host:port``; default to the Temporal dev-server port."""
    if ":" in address:
        host, port_str = address.rsplit(":", 1)
        return host, int(port_str)
    return address, 7233


def _temporal_reachable(address: str) -> bool:
    """Positive reachability probe: open a TCP socket to the gRPC port.

    A guard that enumerates exception types misses the next SDK release.
    A socket probe catches every "no server there" failure mode, including the
    ``RuntimeError`` the Temporal Python SDK raises against a refused port.
    """
    host, port = _parse_address(address)
    try:
        with socket.create_connection((host, port), timeout=2.0):
            return True
    except OSError:
        return False


def _probe_namespace(operator_config: Path) -> str:
    """The namespace set aside for the probes; skip without one, refuse a factory's.

    `operator_config` is the file the host's factory reads. Its namespace is
    refused even when `TEMPORAL_NAMESPACE` names another one, because a factory
    running as a service need not share this shell's environment.
    """
    namespace = os.environ.get(LIVE_CAPACITY_NAMESPACE_ENV)
    if not namespace:
        pytest.skip(
            "live capacity read needs a reachable Temporal namespace set aside for "
            f"it, named in {LIVE_CAPACITY_NAMESPACE_ENV}; make one with `temporal "
            "operator namespace create --retention 1d --namespace <name>`"
        )
    if namespace in {
        resolve_temporal_target(config_path=operator_config).namespace,
        resolve_temporal_target(environ={}, config_path=operator_config).namespace,
        DEFAULT_TEMPORAL_NAMESPACE,
        FACTORY_NAMESPACE,
    }:
        pytest.fail(
            f"{LIVE_CAPACITY_NAMESPACE_ENV}={namespace!r} names a namespace a factory "
            "runs in. The probes carry epic- ids, so a leaked one would count as an "
            "open epic there. Name a namespace set aside for this tier.",
            pytrace=False,
        )
    return namespace


async def _live_client(operator_config: Path) -> Client:
    """Connect to the namespace set aside for this tier, or skip with a named reason.

    `Client.connect` is lazy about the *namespace*: a server that is listening
    hands back a client for a namespace that does not exist, and the
    `NOT_FOUND` arrives at the first call that uses it — inside a test body, as
    a red test rather than here as a skip. Worse, one of them arrives inside the
    SDK's heartbeat loop, where it retries: this file hung a full-suite run
    indefinitely rather than failing it (051-US2).

    So the guard makes one cheap call that touches the namespace before handing
    the client back. That is what turns "this server does not have that
    namespace" into the skip this docstring has always promised, on the same
    footing as "nothing is listening on the port".
    """
    namespace = _probe_namespace(operator_config)
    address = os.environ.get(TEMPORAL_ADDRESS_ENV) or DEFAULT_TEMPORAL_ADDRESS
    if not _temporal_reachable(address):
        pytest.skip(
            f"live capacity read needs a Temporal server at {address} "
            f"(namespace {namespace!r}); the port is unreachable"
        )
    try:
        client = await Client.connect(address, namespace=namespace)
        await client.service_client.workflow_service.describe_namespace(
            DescribeNamespaceRequest(namespace=namespace)
        )
        return client
    except (OSError, RuntimeError) as exc:
        pytest.skip(
            f"live capacity read needs a Temporal server at {address} "
            f"(namespace {namespace!r}); could not connect: {exc}"
        )
    except RPCError as exc:
        pytest.skip(
            f"live capacity read needs a reachable Temporal namespace "
            f"{namespace!r} at {address}; RPC failed: {exc}"
        )


@asynccontextmanager
async def _probe_worker(client: Client):
    """Serve the probe workflow so signals complete it against the real server."""
    async with Worker(
        client,
        task_queue=PROBE_TASK_QUEUE,
        workflows=[_CapacityProbeWorkflow, _ContinueAsNewProbeWorkflow],
        workflow_runner=UnsandboxedWorkflowRunner(),
    ):
        yield


def _probe_id(prefix: str) -> str:
    """Unique, human-readable id for a throwaway probe workflow."""
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


async def _start_probe(
    client: Client, workflow_id: str
) -> object:
    """Start a probe workflow and return its handle."""
    return await client.start_workflow(
        _CapacityProbeWorkflow.run,
        id=workflow_id,
        task_queue=PROBE_TASK_QUEUE,
        execution_timeout=PROBE_EXECUTION_TIMEOUT,
    )


async def _start_can_probe(client: Client, workflow_id: str) -> object:
    """Start the continue-as-new probe at iteration 0 and return its handle."""
    return await client.start_workflow(
        _ContinueAsNewProbeWorkflow.run,
        id=workflow_id,
        arg=0,
        task_queue=PROBE_TASK_QUEUE,
        execution_timeout=PROBE_EXECUTION_TIMEOUT,
    )


async def _running_ids(client: Client) -> set[str]:
    """Call the production capacity read in an activity context and return ids."""
    env = ActivityEnvironment(client=client)
    return await env.run(roadmap_activities._list_open_epics)


async def _running_ids_when(
    client: Client,
    predicate: Callable[[set[str]], bool],
    timeout: float = _VISIBILITY_POLL_TIMEOUT_SECONDS,
) -> set[str]:
    """Poll the production capacity read until ``predicate`` is satisfied.

    The local Temporal dev server's advanced-visibility index updates in tens
    to hundreds of milliseconds; a fixed sleep of several seconds is wasteful
    and pushed this live test over the suite's 15-second budget. This helper
    keeps the test deterministic with a bounded timeout while letting the
    common case complete as soon as visibility converges.
    """
    deadline = time.monotonic() + timeout
    while True:
        found = await _running_ids(client)
        if predicate(found):
            return found
        if time.monotonic() >= deadline:
            assert False, (
                f"visibility predicate not satisfied within {timeout}s; "
                f"found {sorted(found)}"
            )
        await asyncio.sleep(_VISIBILITY_POLL_INTERVAL_SECONDS)


async def test_capacity_seam_is_scriptable() -> None:
    """FR-003 / acceptance 4: the capacity read stays behind a scripted seam.

    Removing ``_open_epics_provider`` would make the time-skipping workflow tests
    red, because the time-skipping server cannot answer the production visibility
    query. This test asserts the seam exists, can be replaced and restored, and
    that ``count_open_epics`` routes through it.
    """
    import factory.activities.roadmap_activities as ra

    original = ra._open_epics_provider

    async def scripted_provider() -> set[str]:
        return {"epic-seam-a", "epic-seam-b"}

    ra._open_epics_provider = scripted_provider
    try:
        result = await ActivityEnvironment().run(
            roadmap_activities.count_open_epics, None
        )
        assert result.open_ids == ("epic-seam-a", "epic-seam-b")
    finally:
        ra._open_epics_provider = original


# --- where the probes may go, proven without a server -------------------------


@pytest.fixture
def no_dialing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Any attempt to reach a server is the failure."""

    def dialed(*_: object, **__: object) -> None:
        raise AssertionError("the live tier tried to reach a Temporal server")

    monkeypatch.setitem(globals(), "_temporal_reachable", dialed)
    monkeypatch.setattr(Client, "connect", dialed)


async def test_an_operator_shell_does_not_opt_the_live_tier_in(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_dialing: None
) -> None:
    monkeypatch.setenv(TEMPORAL_NAMESPACE_ENV, FACTORY_NAMESPACE)
    monkeypatch.delenv(LIVE_CAPACITY_NAMESPACE_ENV, raising=False)
    with pytest.raises(pytest.skip.Exception, match=LIVE_CAPACITY_NAMESPACE_ENV):
        await _live_client(tmp_path / "no-config.toml")


@pytest.mark.parametrize(
    "namespace", [FACTORY_NAMESPACE, DEFAULT_TEMPORAL_NAMESPACE, "another-live-factory"]
)
async def test_the_live_tier_refuses_a_factorys_own_namespace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_dialing: None, namespace: str
) -> None:
    monkeypatch.setenv(TEMPORAL_NAMESPACE_ENV, "another-live-factory")
    monkeypatch.setenv(LIVE_CAPACITY_NAMESPACE_ENV, namespace)
    with pytest.raises(pytest.fail.Exception, match="set aside"):
        await _live_client(tmp_path / "no-config.toml")


@pytest.mark.parametrize("exported", [None, "another-live-factory"])
def test_the_live_tier_refuses_the_namespace_the_hosts_config_declares(
    tmp_path: Path, exported: str | None
) -> None:
    """In a session of its own, because the suite hides that file from every test."""
    env = {
        **os.environ,
        ERGANE_CONFIG_PATH_ENV: str(
            _write_config(tmp_path, namespace="declared-live-factory")
        ),
        LIVE_CAPACITY_NAMESPACE_ENV: "declared-live-factory",
        # Nothing listens here, so a refusal that is missing shows up as a skip.
        TEMPORAL_ADDRESS_ENV: "127.0.0.1:1",
    }
    env.pop(TEMPORAL_NAMESPACE_ENV, None)
    if exported is not None:
        env[TEMPORAL_NAMESPACE_ENV] = exported
    live = "test_capacity_read_finds_open_epic_workflows_and_excludes_others"
    done = subprocess.run(
        [
            sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-q",
            f"--basetemp={tmp_path / 'base'}", f"{__file__}::{live}",
        ],
        cwd=Path(__file__).resolve().parents[1],
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert done.returncode == 1, done.stdout + done.stderr
    assert "'declared-live-factory' names a namespace a factory runs in" in done.stdout


@pytest.mark.parametrize("start", [_start_probe, _start_can_probe])
async def test_a_leaked_probe_closes_itself_and_reaches_no_production_worker(
    start: Callable[..., Any],
) -> None:
    started: list[dict[str, Any]] = []

    class RecordingClient:
        async def start_workflow(self, *_: object, **options: Any) -> None:
            started.append(options)

    await start(RecordingClient(), "epic-capacity-probe")
    [options] = started
    assert options["task_queue"] != TASK_QUEUE
    assert timedelta(0) < options["execution_timeout"] <= timedelta(minutes=5)


@pytest.mark.live_capacity
async def test_capacity_read_finds_open_epic_workflows_and_excludes_others(
    operator_config_path: Path,
) -> None:
    """FR-001 / acceptance 1: the production read returns open `epic-*` ids.

    Starts one RUNNING workflow under an `epic-` id and one under a non-epic
    id; the capacity read must include the epic-prefixed id and exclude the
    other. A closed workflow is started under an `epic-` id and released, and
    the next capacity read must not include it.
    """
    client = await _live_client(operator_config_path)

    async with _probe_worker(client):
        epic_open_id = _probe_id("epic-capacity-open")
        non_epic_id = _probe_id("capacity-non-epic")
        epic_closed_id = _probe_id("epic-capacity-closed")

        open_handle = await _start_probe(client, epic_open_id)
        non_epic_handle = await _start_probe(client, non_epic_id)
        closed_handle = await _start_probe(client, epic_closed_id)

        try:
            # Wait until visibility indexes all three RUNNING executions.
            found = await _running_ids_when(
                client,
                lambda f: epic_open_id in f
                and non_epic_id not in f
                and epic_closed_id in f,
            )
            assert epic_open_id in found, (
                f"capacity read did not find the open epic workflow {epic_open_id!r}; "
                f"found {sorted(found)}"
            )
            assert non_epic_id not in found, (
                f"capacity read included non-epic workflow {non_epic_id!r}; "
                f"found {sorted(found)}"
            )
            assert epic_closed_id in found, (
                f"closed workflow {epic_closed_id!r} should appear as RUNNING before "
                f"it is released; found {sorted(found)}"
            )

            # Complete the closed probe and confirm it drops out.
            await closed_handle.signal(_CapacityProbeWorkflow.release)
            await closed_handle.result()

            found_after_close = await _running_ids_when(
                client,
                lambda f: epic_open_id in f
                and epic_closed_id not in f
                and non_epic_id not in f,
            )
            assert epic_open_id in found_after_close, (
                f"capacity read lost the still-open epic workflow {epic_open_id!r} "
                f"after closing another; found {sorted(found_after_close)}"
            )
            assert epic_closed_id not in found_after_close, (
                f"completed epic workflow {epic_closed_id!r} still counted as open; "
                f"found {sorted(found_after_close)}"
            )
            assert non_epic_id not in found_after_close, (
                f"non-epic workflow {non_epic_id!r} included in read; "
                f"found {sorted(found_after_close)}"
            )
        finally:
            # Clean up the deliberately held-open probes.
            await open_handle.signal(_CapacityProbeWorkflow.release)
            await open_handle.result()
            await non_epic_handle.signal(_CapacityProbeWorkflow.release)
            await non_epic_handle.result()


@pytest.mark.live_capacity
async def test_capacity_read_excludes_continued_as_new_chain(
    operator_config_path: Path,
) -> None:
    """Acceptance 5: a continued-as-new execution is not counted as open.

    A workflow run that calls ``continue_as_new`` ends with status
    ``CONTINUED_AS_NEW``; the new run keeps the same workflow id. The capacity
    read must not count the finished original run once the new run also
    completes.
    """
    client = await _live_client(operator_config_path)

    async with _probe_worker(client):
        can_id = _probe_id("epic-capacity-can")
        can_handle = await _start_can_probe(client, can_id)

        try:
            # The first run continues as new; the second run is RUNNING and
            # waiting on the release signal. Poll until visibility converges.
            found_while_running = await _running_ids_when(
                client, lambda f: can_id in f
            )
            assert can_id in found_while_running, (
                f"capacity read did not find the continued-as-new chain's active "
                f"run {can_id!r}; found {sorted(found_while_running)}"
            )

            # Release the second run and let it complete.
            await can_handle.signal(_ContinueAsNewProbeWorkflow.release)
            await can_handle.result()

            found_after_chain = await _running_ids_when(
                client, lambda f: can_id not in f
            )
            assert can_id not in found_after_chain, (
                f"continued-as-new workflow {can_id!r} still counted as open after "
                f"the chain completed; found {sorted(found_after_chain)}"
            )
        finally:
            # Best-effort cleanup if the test failed mid-chain.
            try:
                await can_handle.signal(_ContinueAsNewProbeWorkflow.release)
                await can_handle.result()
            except Exception:
                pass


@pytest.mark.live_capacity
async def test_capacity_read_fails_under_shipped_uppercase_spelling(
    operator_config_path: Path,
) -> None:
    """Acceptance 2: the live test fails when the query is reverted.

    This is the regression guard. If the visibility query is changed back to
    the uppercase `ExecutionStatus = "RUNNING"` that shipped, the read must
    raise. A test that passes under both spellings has not covered the defect.
    """
    client = await _live_client(operator_config_path)

    # Temporarily patch the production provider to use the shipped, broken query.
    original_provider = roadmap_activities._open_epics_provider

    async def _reverted_read() -> set[str]:
        open_ids: set[str] = set()
        async for execution in client.list_workflows(
            'ExecutionStatus = "RUNNING"'
        ):
            if execution.id.startswith("epic-"):
                open_ids.add(execution.id)
        return open_ids

    roadmap_activities._open_epics_provider = _reverted_read
    try:
        env = ActivityEnvironment(client=client)
        with pytest.raises(RPCError) as refused:
            await env.run(roadmap_activities.count_open_epics, None)
        # The server's documented code for a query it will not run, not the
        # sentence it words that refusal with (D-098).
        assert refused.value.status is RPCStatusCode.INVALID_ARGUMENT
    finally:
        roadmap_activities._open_epics_provider = original_provider
