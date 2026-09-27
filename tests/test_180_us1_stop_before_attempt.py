"""US1: a kill while a subscription node waits for its credential owner."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any, AsyncIterator

import pytest
from temporalio import activity
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Replayer, UnsandboxedWorkflowRunner, Worker

from factory.config import SUBSCRIPTION_AGENT, Persona, WriteScope
from factory.workgraph.codex_credential import (
    CredentialDeclaration,
    CredentialOwnerAdmissionInput,
    CredentialOwnerAdmissionResult,
    CredentialOwnerRoots,
    admit_codex_owner,
    release_codex_owner,
)
from factory.workgraph.models import NodeState
from factory.workgraph.workflow import EpicWorkflow
from factory.workgraph.workflow import EpicInput
from tests.test_interpreter import (
    PERSONAS,
    merged_snapshot,
    ScriptedWorld,
    passing,
    wait_for_status,
    make_graph,
    make_node,
)
from tests.test_interpreter import wait_for


OWNER = "codex-production"
HOST = "test-host"
WORKFLOW_QUEUE = "owner-kill"


@pytest.fixture
async def owner_env() -> AsyncIterator[WorkflowEnvironment]:
    environment = await WorkflowEnvironment.start_time_skipping()
    try:
        yield environment
    finally:
        await environment.shutdown()


def subscription_registry() -> dict[str, Persona]:
    subscription = Persona(
        name="subscription",
        agent=SUBSCRIPTION_AGENT,
        model="subscription-alias",
        fallback=None,
        skills=(),
        write_scope=WriteScope.WORKTREE,
        needs_worktree=True,
        route="subscription",
    )
    return {**PERSONAS, "subscription": subscription}


def declaration(root: Path) -> CredentialDeclaration:
    return CredentialDeclaration(
        owner_id=OWNER,
        source_path=root / "source-auth.json",
        generation=1,
    )


def owner_bytes(owner: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(owner)): path.read_bytes()
        for path in sorted(owner.rglob("*"))
        if path.is_file()
    }


def private_state_bytes(root: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(root)): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def declaration_for_epic(root: Path) -> dict[str, object]:
    operator_root = root / "operator-state"
    declaration = declaration_for_root(operator_root=operator_root)
    return {
        "owner_id": declaration.owner_id,
        "source_path": str(declaration.source_path),
        "host_id": HOST,
        "operator_state_root": str(operator_root),
        "operator_uid": _operator_uid(),
        "generation": declaration.generation,
    }


def declaration_for_root(*, operator_root: Path) -> CredentialDeclaration:
    return declaration(operator_root)


def _operator_uid() -> int:
    import os

    return os.getuid()


class OwnerScriptedWorld(ScriptedWorld):
    """The interpreter harness with the real owner admission activities attached."""

    def __init__(
        self,
        *,
        client: Any,
        admission_results: list[CredentialOwnerAdmissionResult],
        release_results: list[CredentialOwnerAdmissionResult],
    ) -> None:
        super().__init__({"subscription-node": [passing()]}, client=client)
        self._admission_results = admission_results
        self._release_results = release_results

    def activities(self) -> list[Any]:
        @activity.defn(name="admit_codex_owner")
        async def observed_admit(
            request: CredentialOwnerAdmissionInput,
        ) -> CredentialOwnerAdmissionResult:
            result = await admit_codex_owner(request)
            self._admission_results.append(result)
            return result

        @activity.defn(name="release_codex_owner")
        async def observed_release(
            request: CredentialOwnerAdmissionResult,
        ) -> None:
            self._release_results.append(request)
            await release_codex_owner(request)

        return [
            *super().activities(),
            observed_admit,
            observed_release,
        ]


async def run_owner_kill(
    environment: WorkflowEnvironment,
    tmp_path: Path,
    *,
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
) -> Any:
    registry = subscription_registry()
    monkeypatch.setattr("factory.config.load_personas", lambda path=None: registry)
    monkeypatch.setattr("tests.test_interpreter.PERSONAS", registry)

    operator_root = tmp_path / "operator-state"
    roots = CredentialOwnerRoots(
        root=operator_root,
        host_id=HOST,
        operator_uid=_operator_uid(),
    )
    owner = roots.owner_directory(declaration(operator_root))
    await roots.admit(owner, declaration(operator_root))
    before = owner_bytes(owner)
    before_private_state = private_state_bytes(operator_root)

    admission_results: list[CredentialOwnerAdmissionResult] = []
    release_results: list[CredentialOwnerAdmissionResult] = []
    script = OwnerScriptedWorld(
        client=environment.client,
        admission_results=admission_results,
        release_results=release_results,
    )
    graph = make_graph(
        [
            make_node(
                "subscription-node",
                "US1",
                persona="subscription",
                requirement_keys=["US1"],
                timeout_override_s=3600,
            )
        ],
        epic_id="180-subscription-ownership",
        feature="180-subscription-ownership",
        specs_root="specs",
        target_repo="fixture-repo",
    )
    input_data = EpicInput(
        graph=graph,
        proxy_url="https://gateway.invalid",
        codex_owner=declaration_for_epic(tmp_path),  # type: ignore[arg-type]
        deployment_shape="test",
    )
    worker = Worker(
        environment.client,
        task_queue=WORKFLOW_QUEUE,
        workflows=[EpicWorkflow],
        activities=script.activities(),
        workflow_runner=UnsandboxedWorkflowRunner(),
    )
    if mode == "before-admission":
        handle = await environment.client.start_workflow(
            EpicWorkflow.run,
            input_data,
            id="owner-kill",
            task_queue=WORKFLOW_QUEUE,
        )
        await handle.signal("kill_epic")
        async with worker:
            status = await asyncio.wait_for(handle.result(), timeout=10.0)
    else:
        async with worker:
            handle = await environment.client.start_workflow(
                EpicWorkflow.run,
                input_data,
                id="owner-kill",
                task_queue=WORKFLOW_QUEUE,
            )
            await wait_for(
                lambda: any(result.busy is not None for result in admission_results),
                what="the first BUSY admission result",
            )
            await handle.signal("kill_epic")
            status = await asyncio.wait_for(handle.result(), timeout=10.0)

    assert not release_results
    assert not script.key_requests
    assert not script.attempts
    node = status.nodes["subscription-node"]
    assert node.state.value == "KILLED"
    assert node.attempt == 0
    assert not node.history
    assert owner_bytes(owner) == before
    assert private_state_bytes(operator_root) == before_private_state
    history = await handle.fetch_history()
    return status, history


async def test_kill_before_first_admission_opens_no_attempt(
    owner_env: WorkflowEnvironment,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Kill recorded before admission stops before charging the node."""
    status, history = await run_owner_kill(
        owner_env,
        tmp_path,
        monkeypatch=monkeypatch,
        mode="before-admission",
    )

    assert status.epic_state.value == "KILLED"
    scheduled = [
        event.activity_task_scheduled_event_attributes.activity_type.name
        for event in history.events
        if event.HasField("activity_task_scheduled_event_attributes")
    ]
    assert "admit_codex_owner" not in scheduled
    assert "issue_attempt_key" not in scheduled
    assert "run_agent_attempt" not in scheduled
    assert "release_codex_owner" not in scheduled

    await Replayer(
        workflows=[EpicWorkflow],
        workflow_runner=UnsandboxedWorkflowRunner(),
    ).replay_workflow(history)


async def test_gateway_continues_while_subscription_owner_is_busy(
    owner_env: WorkflowEnvironment,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An unrelated gateway node keeps its full ladder during owner BUSY."""
    registry = subscription_registry()
    monkeypatch.setattr("factory.config.load_personas", lambda path=None: registry)
    monkeypatch.setattr("tests.test_interpreter.PERSONAS", registry)

    operator_root = tmp_path / "operator-state"
    roots = CredentialOwnerRoots(
        root=operator_root,
        host_id=HOST,
        operator_uid=_operator_uid(),
    )
    owner = roots.owner_directory(declaration(operator_root))
    await roots.admit(owner, declaration(operator_root))
    before = owner_bytes(owner)
    before_private_state = private_state_bytes(operator_root)
    admission_results: list[CredentialOwnerAdmissionResult] = []
    release_results: list[CredentialOwnerAdmissionResult] = []
    script = OwnerScriptedWorld(
        client=owner_env.client,
        admission_results=admission_results,
        release_results=release_results,
    )
    script.landing_snapshots = {20: [merged_snapshot()]}
    graph = make_graph(
        [
            make_node(
                "gateway-node",
                "US1",
                persona="implementer",
                requirement_keys=["US1"],
                timeout_override_s=3600,
            ),
            make_node(
                "subscription-node",
                "US1",
                persona="subscription",
                requirement_keys=["US1"],
                timeout_override_s=3600,
            ),
        ],
        epic_id="180-subscription-ownership",
        feature="180-subscription-ownership",
        specs_root="specs",
        target_repo="fixture-repo",
    )
    input_data = EpicInput(
        graph=graph,
        proxy_url="https://gateway.invalid",
        codex_owner=declaration_for_epic(tmp_path),  # type: ignore[arg-type]
        deployment_shape="test",
    )
    async with Worker(
        owner_env.client,
        task_queue=WORKFLOW_QUEUE,
        workflows=[EpicWorkflow],
        activities=script.activities(),
        workflow_runner=UnsandboxedWorkflowRunner(),
    ):
        handle = await owner_env.client.start_workflow(
            EpicWorkflow.run,
            input_data,
            id="mixed-owner-progress",
            task_queue=WORKFLOW_QUEUE,
        )

        async def kill_after_gateway_merge() -> None:
            await wait_for_status(
                handle,
                lambda status: status.nodes.get("gateway-node")
                and status.nodes["gateway-node"].state == NodeState.MERGED,
                what="the gateway node's merge",
            )
            await handle.signal("kill_epic")

        status = (
            await asyncio.wait_for(
                asyncio.gather(handle.result(), kill_after_gateway_merge()),
                timeout=10.0,
            )
        )[0]

    gateway_context = next(
        context for context in script.attempts if context.node_id == "gateway-node"
    )
    gateway_payload = json.dumps(gateway_context.__dict__, sort_keys=True)
    assert gateway_context.route == "gateway"
    for forbidden in ("operator-state", "source-auth.json", "candidates"):
        assert forbidden not in gateway_payload
    # Bounded subscription attempts now transport a redacted owner handle;
    # the additive optional field must carry no authority on this gateway path.
    assert gateway_context.codex_owner is None
    assert not script.key_requests or {
        request.persona for request in script.key_requests
    } == {"implementer"}
    assert not release_results
    assert status.nodes["gateway-node"].state in {NodeState.PASSED, NodeState.MERGED}
    assert status.nodes["subscription-node"].state == NodeState.KILLED
    assert status.nodes["subscription-node"].attempt == 0
    assert owner_bytes(owner) == before
    assert private_state_bytes(operator_root) == before_private_state


async def test_kill_after_busy_redelivery_opens_no_attempt(
    owner_env: WorkflowEnvironment,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A kill delivered while BUSY waiting settles the same as an earlier kill."""
    status, history = await run_owner_kill(
        owner_env,
        tmp_path,
        monkeypatch=monkeypatch,
        mode="post-busy",
    )

    assert status.epic_state.value == "KILLED"
    scheduled = [
        event.activity_task_scheduled_event_attributes.activity_type.name
        for event in history.events
        if event.HasField("activity_task_scheduled_event_attributes")
    ]
    assert scheduled.count("admit_codex_owner") == 1
    assert "issue_attempt_key" not in scheduled
    assert "run_agent_attempt" not in scheduled
    assert "release_codex_owner" not in scheduled

    await Replayer(
        workflows=[EpicWorkflow],
        workflow_runner=UnsandboxedWorkflowRunner(),
    ).replay_workflow(history)
