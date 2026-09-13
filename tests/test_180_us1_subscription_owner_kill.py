"""US1: a kill during subscription-owner admission stops before dispatch."""

from __future__ import annotations

import asyncio
from dataclasses import asdict
import json
import os
from collections.abc import AsyncIterator
from datetime import timedelta
from pathlib import Path

import pytest
from temporalio import activity
from temporalio.api.enums.v1 import EventType
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import UnsandboxedWorkflowRunner, Worker

from factory.workgraph import codex_credential
from factory.workgraph.codex_credential import (
    CodexOwnerDeclaration,
    CredentialDeclaration,
    CredentialOwnerRoots,
)
from factory.escalation.question import QuestionWorkflow
from factory.escalation.workflow import EscalationWorkflow
from factory.config import Persona
from factory.config import WriteScope
from factory.workgraph.models import NodeState
from factory.workgraph.workflow import EpicInput, EpicWorkflow
from tests.test_interpreter import make_graph, make_node, passing
from tests.test_interpreter import ScriptedWorld
import tests.test_interpreter as interpreter


TASK_QUEUE = "subscription-owner-kill"
OWNER_ID = "codex-owner"
HOST_ID = "test-host"
BUSY_CALLS: list[str] = []
RELEASE_CALLS: list[str] = []
KILL_AFTER_BUSY: set[str] = set()


@activity.defn(name="admit_codex_owner")
async def observed_admit_codex_owner(
    request: codex_credential.CredentialOwnerAdmissionInput,
) -> codex_credential.CredentialOwnerAdmissionResult:
    """Call the real admission activity and expose its BUSY boundary."""
    result = await codex_credential.admit_codex_owner(request)
    if result.busy is not None:
        workflow_id = activity.info().workflow_id
        BUSY_CALLS.append(workflow_id)
        if workflow_id in KILL_AFTER_BUSY:
            handle = activity.client().get_workflow_handle(workflow_id)
            await handle.signal(EpicWorkflow.kill_epic)
    return result


@activity.defn(name="release_codex_owner")
async def observed_release_codex_owner(
    request: codex_credential.CredentialOwnerAdmissionResult,
) -> None:
    """Call the real release activity and record only whether it ran."""
    RELEASE_CALLS.append(activity.info().workflow_id)
    await codex_credential.release_codex_owner(request)


@pytest.fixture
async def environment() -> AsyncIterator[WorkflowEnvironment]:
    started = await WorkflowEnvironment.start_time_skipping()
    try:
        yield started
    finally:
        await started.shutdown()


@pytest.fixture(autouse=True)
def reset_admission_observers() -> None:
    BUSY_CALLS.clear()
    RELEASE_CALLS.clear()
    KILL_AFTER_BUSY.clear()


def owner_state(tmp_path: Path) -> Path:
    return tmp_path / "operator-state"


def install_subscription_registry(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    registry = tmp_path / "personas.yaml"
    registry.write_text(
        "implementer:\n"
        "  agent: claude-code\n"
        "  model: test-subscription-alias\n"
        "  fallback: null\n"
        "  skills: []\n"
        "  write_scope: worktree\n"
        "  needs_worktree: true\n"
        "  timeout: 60\n"
        "  route: subscription\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("ERGANE_PERSONAS_PATH", str(registry))


def install_mixed_registry(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    registry = tmp_path / "mixed-personas.yaml"
    registry.write_text(
        "implementer:\n"
        "  agent: claude-code\n"
        "  model: test-subscription-alias\n"
        "  fallback: null\n"
        "  skills: []\n"
        "  write_scope: worktree\n"
        "  needs_worktree: true\n"
        "  timeout: 60\n"
        "  route: subscription\n"
        "gateway:\n"
        "  agent: claude-code\n"
        "  model: test-gateway-alias\n"
        "  fallback: null\n"
        "  skills: []\n"
        "  write_scope: worktree\n"
        "  needs_worktree: true\n"
        "  timeout: 60\n"
        "  route: gateway\n",
        encoding="utf-8",
    )
    interpreter.PERSONAS.update(
        {
            "gateway": Persona(
                name="gateway",
                agent="claude-code",
                model="test-gateway-alias",
                fallback=None,
                skills=(),
                write_scope=WriteScope.WORKTREE,
                needs_worktree=True,
                timeout_s=60,
                route="gateway",
            ),
        }
    )
    monkeypatch.setenv("ERGANE_PERSONAS_PATH", str(registry))


def declaration(
    root: Path,
) -> tuple[CredentialOwnerRoots, CredentialDeclaration, Path]:
    roots = CredentialOwnerRoots(
        root=root,
        host_id=HOST_ID,
        operator_uid=os.getuid(),
    )
    owned = CredentialDeclaration(
        owner_id=OWNER_ID,
        source_path=root / "source-auth.json",
        generation=1,
    )
    owner = roots.owner_directory(owned)
    return roots, owned, owner


def owner_input(
    tmp_path: Path,
    graph_epic_id: str,
) -> CodexOwnerDeclaration:
    return CodexOwnerDeclaration(
        owner_id=OWNER_ID,
        source_path=str(owner_state(tmp_path) / "source-auth.json"),
        host_id=HOST_ID,
        operator_state_root=str(owner_state(tmp_path)),
        operator_uid=os.getuid(),
    )


async def hold_owner(
    roots: CredentialOwnerRoots,
    owned: CredentialDeclaration,
    owner: Path,
) -> codex_credential.CredentialLease:
    lease = await roots.admit(owner, owned)
    active = owner / "active-lease.json"
    assert active.exists()
    return lease


def subscription_graph(graph_epic_id: str):
    return make_graph(
        nodes=[make_node("codex-node", "US1")],
        epic_id=graph_epic_id,
    )


def mixed_graph(graph_epic_id: str):
    return make_graph(
        nodes=[
            make_node("subscription-node", "US1"),
            make_node("gateway-node", "US1", persona="gateway"),
        ],
        epic_id=graph_epic_id,
    )


async def start_held_subscription_epic(
    environment: WorkflowEnvironment,
    tmp_path: Path,
    graph_epic_id: str,
    *,
    workflow_id: str,
):
    script = ScriptedWorld(
        {"codex-node": [passing()]},
        client=environment.client,
    )
    roots, owned, owner = declaration(owner_state(tmp_path))
    held = await hold_owner(roots, owned, owner)
    worker = Worker(
        environment.client,
        task_queue=TASK_QUEUE,
        workflows=[EpicWorkflow, EscalationWorkflow, QuestionWorkflow],
        activities=[*script.activities(), observed_admit_codex_owner, observed_release_codex_owner],
        workflow_runner=UnsandboxedWorkflowRunner(),
        max_heartbeat_throttle_interval=timedelta(seconds=5),
        default_heartbeat_throttle_interval=timedelta(seconds=5),
    )
    handle = await environment.client.start_workflow(
        EpicWorkflow.run,
        EpicInput(
            graph=subscription_graph(graph_epic_id),
            proxy_url="http://gateway.test",
            halt_after_pass=True,
            codex_owner=owner_input(tmp_path, graph_epic_id),
            deployment_shape="test-shape",
        ),
        id=workflow_id,
        task_queue=TASK_QUEUE,
    )
    return handle, worker, roots, held, owner


async def wait_for_one_busy_call(handle) -> None:
    for _ in range(200):
        if BUSY_CALLS:
            return
        await asyncio.sleep(0.01)
    status = await handle.query(EpicWorkflow.epic_status)
    raise AssertionError(f"admission never observed BUSY; status={status}")


async def test_kill_during_busy_wait_never_reaches_the_attempt(
    environment: WorkflowEnvironment,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_subscription_registry(monkeypatch, tmp_path)
    graph_epic_id = "epic-180-busy-kill"
    handle, worker, roots, held, owner = await start_held_subscription_epic(
        environment,
        tmp_path,
        graph_epic_id,
        workflow_id="epic-180-busy-kill",
    )
    active = owner / "active-lease.json"
    original_lease = active.read_bytes()
    candidates = owner / "candidates"
    try:
        async with worker:
            await wait_for_one_busy_call(handle)
            await handle.signal(EpicWorkflow.kill_epic)
            status = await handle.result()

        node = status.nodes["codex-node"]
        assert node.state == NodeState.KILLED
        assert node.attempt == 0
        assert node.history == ()
        assert BUSY_CALLS == [handle.id]
        assert RELEASE_CALLS == []
        assert active.read_bytes() == original_lease
        assert not candidates.exists()

        history = await environment.client.get_workflow_handle(handle.id).fetch_history()
        assert not any(
            event.event_type == EventType.EVENT_TYPE_START_CHILD_WORKFLOW_EXECUTION
            for event in history.events
        )
    finally:
        await roots.release(held, owner_directory=owner)


async def test_kill_before_first_admission_never_tries_to_release(
    environment: WorkflowEnvironment,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_subscription_registry(monkeypatch, tmp_path)
    graph_epic_id = "epic-180-pre-kill"
    handle, worker, roots, held, owner = await start_held_subscription_epic(
        environment,
        tmp_path,
        graph_epic_id,
        workflow_id="epic-180-pre-kill",
    )
    active = owner / "active-lease.json"
    original_lease = active.read_bytes()
    try:
        async with worker:
            await handle.signal(EpicWorkflow.kill_epic)
            status = await handle.result()

        node = status.nodes["codex-node"]
        assert node.state == NodeState.KILLED
        assert node.attempt == 0
        assert node.history == ()
        assert BUSY_CALLS == []
        assert RELEASE_CALLS == []
        assert active.read_bytes() == original_lease
    finally:
        await roots.release(held, owner_directory=owner)


async def test_kill_immediately_after_busy_has_the_same_pre_attempt_stop(
    environment: WorkflowEnvironment,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_subscription_registry(monkeypatch, tmp_path)
    graph_epic_id = "epic-180-post-busy-kill"
    KILL_AFTER_BUSY.add(graph_epic_id)
    handle, worker, roots, held, owner = await start_held_subscription_epic(
        environment,
        tmp_path,
        graph_epic_id,
        workflow_id=graph_epic_id,
    )
    active = owner / "active-lease.json"
    original_lease = active.read_bytes()
    try:
        async with worker:
            status = await handle.result()

        node = status.nodes["codex-node"]
        assert node.state == NodeState.KILLED
        assert node.attempt == 0
        assert node.history == ()
        assert BUSY_CALLS == [graph_epic_id]
        assert RELEASE_CALLS == []
        assert active.read_bytes() == original_lease
    finally:
        await roots.release(held, owner_directory=owner)


async def test_gateway_work_continues_while_subscription_owner_is_busy(
    environment: WorkflowEnvironment,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_mixed_registry(monkeypatch, tmp_path)
    graph_epic_id = "epic-180-mixed-progress"
    script = ScriptedWorld(
        {
            "subscription-node": [passing()],
            "gateway-node": [passing()],
        },
        client=environment.client,
    )
    roots, owned, owner = declaration(owner_state(tmp_path))
    held = await hold_owner(roots, owned, owner)
    active = owner / "active-lease.json"
    original_lease = active.read_bytes()
    handle = await environment.client.start_workflow(
        EpicWorkflow.run,
        EpicInput(
            graph=mixed_graph(graph_epic_id),
            proxy_url="http://gateway.test",
            halt_after_pass=True,
            max_concurrent_nodes=2,
            codex_owner=owner_input(tmp_path, graph_epic_id),
            deployment_shape="test-shape",
        ),
        id=graph_epic_id,
        task_queue=TASK_QUEUE,
    )
    worker = Worker(
        environment.client,
        task_queue=TASK_QUEUE,
        workflows=[EpicWorkflow, EscalationWorkflow, QuestionWorkflow],
        activities=[*script.activities(), observed_admit_codex_owner, observed_release_codex_owner],
        workflow_runner=UnsandboxedWorkflowRunner(),
        max_heartbeat_throttle_interval=timedelta(seconds=5),
        default_heartbeat_throttle_interval=timedelta(seconds=5),
    )
    try:
        async with worker:
            for _ in range(200):
                status = await handle.query(EpicWorkflow.epic_status)
                if (
                    "gateway-node" in status.nodes
                    and status.nodes["gateway-node"].state == NodeState.PASSED
                ):
                    break
                await asyncio.sleep(0.01)
            else:
                raise AssertionError(f"gateway never passed; status={status}")
            gateway_before_kill = status
            await handle.signal(EpicWorkflow.kill_epic)
            final_status = await handle.result()

        assert gateway_before_kill.nodes["gateway-node"].state == NodeState.PASSED
        assert final_status.nodes["subscription-node"].state == NodeState.KILLED
        assert BUSY_CALLS
        assert RELEASE_CALLS == []
        assert active.read_bytes() == original_lease
        assert not (owner / "candidates").exists()
        for key_request in script.key_requests:
            if key_request.node_id != "gateway-node":
                continue
            payload = json.dumps(asdict(key_request), default=str)
            assert key_request.route == "gateway"
            assert OWNER_ID not in payload
            assert str(owner) not in payload
            assert "candidates" not in payload
        for attempt in script.attempts:
            if attempt.node_id != "gateway-node":
                continue
            payload = json.dumps(asdict(attempt), default=str)
            assert attempt.route == "gateway"
            assert OWNER_ID not in payload
            assert str(owner) not in payload
            assert "candidates" not in payload
    finally:
        await roots.release(held, owner_directory=owner)
