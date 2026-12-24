"""US2: post-admission/pre-agent failures close the credential owner bracket."""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from pathlib import Path
from typing import Any, AsyncIterator

import pytest
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker, UnsandboxedWorkflowRunner
from temporalio.worker import Replayer


from factory.config import ROUTE_SUBSCRIPTION, SUBSCRIPTION_AGENT, Persona
from factory.escalation.question import QuestionWorkflow
from factory.escalation.workflow import EscalationWorkflow
from factory.mergequeue.models import LandingConfig
from factory.workgraph.codex_credential import (
    CredentialOwnerRoots,
    CredentialOwnerBusy,
)
from factory.workgraph.models import WorkGraph
from factory.workgraph.workflow import EpicInput, EpicWorkflow
from factory.workgraph.workflow import build_attempt_prompt
from tests.test_180_us1_stop_before_attempt import (
    HOST,
    OWNER,
    OwnerScriptedWorld,
    declaration,
    declaration_for_epic,
    declaration_for_root,
    owner_bytes,
    private_state_bytes,
    subscription_registry,
    _operator_uid,
)
from tests.test_interpreter import (
    conflict_snapshot,
    checks_failed_snapshot,
    make_graph,
    make_node,
    merged_snapshot,
    without_collision_rerun,
)

WORKFLOW_QUEUE = "owner-bracket"
_ORIGINAL_ROUTING = EpicWorkflow._routing_for
_ORIGINAL_PROMPT = build_attempt_prompt


class OwnerWorker:
    """A real worker carrying the owner activities on a private task queue."""

    def __init__(self, environment: Any, script: OwnerScriptedWorld) -> None:
        self._environment = environment
        self._script = script

    async def __aenter__(self) -> Any:
        self._worker = Worker(
            self._environment.client,
            task_queue=WORKFLOW_QUEUE,
            workflows=[EpicWorkflow, EscalationWorkflow, QuestionWorkflow],
            activities=self._script.activities(),
            workflow_runner=UnsandboxedWorkflowRunner(),
        )
        await self._worker.__aenter__()
        return self._worker

    async def __aexit__(self, *args: Any) -> None:
        await self._worker.__aexit__(*args)




@pytest.fixture
async def owner_env() -> AsyncIterator[WorkflowEnvironment]:
    environment = await WorkflowEnvironment.start_time_skipping()
    try:
        yield environment
    finally:
        await environment.shutdown()


def subscription_and_debugger_registry() -> dict[str, Persona]:
    registry = subscription_registry()
    debugger = replace(
        registry["debugger"],
        route=ROUTE_SUBSCRIPTION,
        agent=SUBSCRIPTION_AGENT,
    )
    return {**registry, "debugger": debugger}


async def run_bracket_case(
    environment: WorkflowEnvironment,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    failure_point: str,
    recovery_mode: str | None = None,
    blocking_activity: str | None = None,
    owner_retained: bool = False,
) -> Any:
    history: Any = None
    registry = subscription_and_debugger_registry()
    monkeypatch.setattr("factory.config.load_personas", lambda path=None: registry)
    monkeypatch.setattr("tests.test_interpreter.PERSONAS", registry)

    operator_root = tmp_path / "operator-state"
    roots = CredentialOwnerRoots(
        root=operator_root,
        host_id=HOST,
        operator_uid=_operator_uid(),
    )
    declaration = declaration_for_root(operator_root=operator_root)
    owner = roots.owner_directory(declaration)
    before = owner_bytes(owner)

    admission_results: list[Any] = []
    release_results: list[Any] = []
    script = OwnerScriptedWorld(
        client=environment.client,
        admission_results=admission_results,
        release_results=release_results,
    )
    # A recovery that stops on its last cycle asks, and nobody here would answer.
    script._press = "KILL"
    script.failure_points = frozenset({failure_point})
    script.failure_attempt = 1 if recovery_mode is None else 2
    script.blocking_activity = blocking_activity
    script.owner_retained = owner_retained
    script.activity_blocked.clear()
    script.release_activity.clear()
    recovery_landing = (
        conflict_snapshot()
        if recovery_mode == "conflicted"
        else checks_failed_snapshot()
    )
    if recovery_mode is not None:
        script.script_landing("subscription-node", recovery_landing, merged_snapshot())
        script.script_sync(
            "subscription-node",
            clean=recovery_mode != "conflicted",
            base_ref="c0ffee",
            conflicted_files=("source.py",) if recovery_mode == "conflicted" else (),
        )

    original_routing = _ORIGINAL_ROUTING
    original_prompt = _ORIGINAL_PROMPT

    def fail_routing(self: Any, persona_name: str, *, rung: str) -> Any:
        if (
            failure_point == "routing"
            and script.failure_attempt == 1
            or failure_point == "routing"
            and "recovery" in rung
        ):
            raise RuntimeError("forced routing failure")
        return original_routing(self, persona_name, rung=rung)

    def fail_prompt(*args: Any, **kwargs: Any) -> str:
        is_recovery = kwargs.get("landing_evidence") is not None
        if failure_point == "prompt" and (
            script.failure_attempt == 1
            or is_recovery
        ):
            raise RuntimeError("forced prompt construction failure")
        return original_prompt(*args, **kwargs)

    monkeypatch.setattr(EpicWorkflow, "_routing_for", fail_routing)
    monkeypatch.setattr(
        "factory.workgraph.workflow.build_attempt_prompt", fail_prompt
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
        codex_owner=declaration_for_epic(tmp_path),
        deployment_shape="test",
        landing_config=LandingConfig(max_recovery_cycles=1),
    )

    async with OwnerWorker(environment, script):
        handle = await environment.client.start_workflow(
            EpicWorkflow.run,
            input_data,
            id=graph.epic_id,
            task_queue=WORKFLOW_QUEUE,
        )
        if blocking_activity is None:
            status = await handle.result()
        else:
            await asyncio.wait_for(script.activity_blocked.wait(), timeout=10.0)
            await handle.cancel()
            script.release_activity.set()
            status = await asyncio.wait_for(handle.result(), timeout=30.0)
            history = await handle.fetch_history()

    return {
        "admission_results": admission_results,
        "release_results": release_results,
        "roots": roots,
        "owner": owner,
        "owner_before": before,
        "script": script,
        "status": status,
        "history": history if blocking_activity is not None else None,
    }


@pytest.mark.parametrize(
    ("failure_point", "expected_key_count", "expected_teardown_count"),
    [
        ("routing", 0, 0),
        ("standards", 0, 0),
        ("prompt", 0, 0),
        ("key", 1, 0),
    ],
)
async def test_ordinary_post_admission_failure_releases_exact_lease(
    owner_env: WorkflowEnvironment,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure_point: str,
    expected_key_count: int,
    expected_teardown_count: int,
) -> None:
    observed = await run_bracket_case(
        owner_env,
        tmp_path,
        monkeypatch,
        failure_point=failure_point,
    )

    node = observed["status"].nodes["subscription-node"]
    [admission] = observed["admission_results"]
    [release] = observed["release_results"]

    assert "forced" in node.terminal_reason
    assert "forced" not in str(observed["owner_before"])
    assert len(observed["script"].key_requests) == expected_key_count
    assert len(observed["script"].teardowns) == expected_teardown_count
    assert observed["script"].attempts == []
    assert release.lease == admission.lease
    assert release.owner_directory == str(observed["owner"])
    assert not (observed["owner"] / "active-lease.json").exists()

    fresh_admission = await observed["roots"].admit(
        observed["owner"],
            declaration_for_root(operator_root=observed["roots"].root),
    )
    assert fresh_admission.lease_id != admission.lease.lease_id
    await observed["roots"].release(
        fresh_admission,
        owner_directory=observed["owner"],
    )


@pytest.mark.parametrize("recovery_mode", ["clean", "conflicted"])
async def test_recovery_post_admission_failure_releases_exact_lease(
    owner_env: WorkflowEnvironment,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    recovery_mode: str,
    request: pytest.FixtureRequest,
) -> None:
    """FR-017 keeps this debugger route for histories without collision-rerun-v1."""
    if recovery_mode == "conflicted":
        request.getfixturevalue("without_collision_rerun")
    for failure_point, key_count, teardown_count in (
        ("routing", 0, 0),
        ("standards", 0, 0),
        ("prompt", 0, 0),
        ("key", 1, 0),
    ):
        observed = await run_bracket_case(
            owner_env,
            tmp_path,
            monkeypatch,
            failure_point=failure_point,
            recovery_mode=recovery_mode,
        )

        node = observed["status"].nodes["subscription-node"]
        recovery_key_count = len(
            [request for request in observed["script"].key_requests if request.attempt == 2]
        )
        recovery_teardown_count = len(
            [request for request in observed["script"].teardowns if request.lease.attempt == 2]
        )
        assert "forced" in node.terminal_reason
        assert recovery_key_count == key_count
        assert recovery_teardown_count == teardown_count
        assert not [attempt for attempt in observed["script"].attempts if attempt.attempt == 2]
        assert len(observed["release_results"]) == 2
        recovery_release = observed["release_results"][-1]
        recovery_admission = observed["admission_results"][-1]
        assert recovery_release.lease == recovery_admission.lease
        assert not (observed["owner"] / "active-lease.json").exists()


async def test_unproved_fence_retains_lease_for_recovery(
    owner_env: WorkflowEnvironment,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    observed = await run_bracket_case(
        owner_env,
        tmp_path,
        monkeypatch,
        failure_point="",
        owner_retained=True,
    )

    node = observed["status"].nodes["subscription-node"]
    [admission] = observed["admission_results"]
    [attempt] = observed["script"].attempts

    assert node.attempt_note == "codex owner retained: child fence unproved"
    assert attempt.attempt == 1
    assert observed["release_results"] == []
    assert (observed["owner"] / "active-lease.json").exists()
    active = json.loads((observed["owner"] / "active-lease.json").read_text())
    assert active["lease_id"] == admission.lease.lease_id


@pytest.mark.parametrize(
    "blocking_activity",
    ["resolve_standards", "issue_attempt_key", "run_agent_attempt"],
)
async def test_cancellation_releases_the_owner_once_and_redelivery_is_harmless(
    owner_env: WorkflowEnvironment,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    blocking_activity: str,
) -> None:
    observed = await run_bracket_case(
        owner_env,
        tmp_path,
        monkeypatch,
        failure_point="",
        blocking_activity=blocking_activity,
    )

    [admission] = observed["admission_results"]
    assert observed["status"].epic_state.value == "KILLED"
    assert len(observed["release_results"]) == 1
    assert not (observed["owner"] / "active-lease.json").exists()
    await Replayer(
        workflows=[EpicWorkflow],
        workflow_runner=UnsandboxedWorkflowRunner(),
    ).replay_workflow(observed["history"])

    for _ in range(2):
        await observed["roots"].release(
            admission.lease,
            owner_directory=observed["owner"],
        )
    assert not (observed["owner"] / "active-lease.json").exists()
    fresh_admission = await observed["roots"].admit(
        observed["owner"],
        declaration_for_root(operator_root=observed["roots"].root),
    )
    assert fresh_admission.lease_id != admission.lease.lease_id
    await observed["roots"].release(
        fresh_admission,
        owner_directory=observed["owner"],
    )
