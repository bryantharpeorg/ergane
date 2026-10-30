"""Real owner contention through the interpreter, measured from Temporal history."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from temporalio import activity, workflow
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Replayer, UnsandboxedWorkflowRunner, Worker

from factory.workgraph.codex_credential import (
    CredentialOwnerAdmissionInput,
    CredentialOwnerAdmissionResult,
    admit_codex_owner,
    release_codex_owner,
)
from factory.workgraph.models import NodeState
from factory.workgraph.workflow import EpicInput, EpicWorkflow
from tests.test_180_us1_stop_before_attempt import (
    OwnerScriptedWorld,
    declaration_for_epic,
    owner_env,
    subscription_registry,
)
from tests.test_interpreter import make_graph, make_node


PATCH = "codex-owner-busy-backoff"
EXPECTED_WAITS = [1, 2, 4, 8, 16, 32, 60, 60, 60, 60]


@asynccontextmanager
async def contended_epic(
    environment: WorkflowEnvironment,
    root: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    forced_off: bool = False,
    release_after: int | None = 10,
):
    """Hold a real lease until the specified BUSY response has been produced."""
    registry = subscription_registry()
    monkeypatch.setattr("factory.config.load_personas", lambda path=None: registry)
    monkeypatch.setattr("tests.test_interpreter.PERSONAS", registry)
    declared = declaration_for_epic(root)
    held = await admit_codex_owner(CredentialOwnerAdmissionInput(
        **declared,
        epic_id="held-by-test",
        node_id="holder",
        target_repo="fixture-repo",
        deployment_shape="test",
    ))
    assert held.lease is not None
    admissions: list[CredentialOwnerAdmissionResult] = []
    releases: list[CredentialOwnerAdmissionResult] = []
    script = OwnerScriptedWorld(
        client=environment.client,
        admission_results=admissions,
        release_results=releases,
    )

    @activity.defn(name="admit_codex_owner")
    async def admit_then_release(
        request: CredentialOwnerAdmissionInput,
    ) -> CredentialOwnerAdmissionResult:
        result = await admit_codex_owner(request)
        admissions.append(result)
        if result.busy is not None and len(admissions) == release_after:
            await release_codex_owner(held)
        return result

    activities = [fn for fn in script.activities()
                  if activity._Definition.from_callable(fn).name != "admit_codex_owner"]
    activities.append(admit_then_release)
    graph = make_graph(
        [make_node("subscription-node", "US1", persona="subscription",
                   requirement_keys=["US1"], timeout_override_s=3600)],
        epic_id="252-owner-backoff",
        feature="252-subscription-builders-run-without-launch-friction",
        specs_root="specs",
        target_repo="fixture-repo",
    )
    request = EpicInput(
        graph=graph,
        proxy_url="https://gateway.invalid",
        codex_owner=declared,
        deployment_shape="test",
        halt_after_pass=True,
    )
    original_patched = workflow.patched
    with monkeypatch.context() as patch:
        if forced_off:
            patch.setattr(workflow, "patched", lambda name: (
                False if name == PATCH else original_patched(name)
            ))
        async with Worker(
            environment.client,
            task_queue="owner-backoff",
            workflows=[EpicWorkflow],
            activities=activities,
            workflow_runner=UnsandboxedWorkflowRunner(),
        ):
            handle = await environment.client.start_workflow(
                EpicWorkflow.run, request,
                id=f"owner-backoff-{root.name}", task_queue="owner-backoff",
            )
            try:
                yield handle, script, admissions, releases
            finally:
                await release_codex_owner(held)


def scheduled(history, name):
    return [event for event in history.events
            if event.HasField("activity_task_scheduled_event_attributes")
            and event.activity_task_scheduled_event_attributes.activity_type.name == name]


def owner_waits(history):
    admissions = scheduled(history, "admit_codex_owner")
    return [event.timer_started_event_attributes.start_to_fire_timeout.ToTimedelta().total_seconds()
            for event in history.events
            if admissions[0].event_id < event.event_id < admissions[-1].event_id
            and event.HasField("timer_started_event_attributes")]


def event_rate(history):
    admissions = scheduled(history, "admit_codex_owner")
    events = sum(admissions[0].event_id <= event.event_id <= admissions[-1].event_id
                 for event in history.events)
    seconds = sum(owner_waits(history))
    return events, seconds, events / (seconds / 60)


async def test_ten_busy_admissions_back_off_and_reduce_history_rate(
    owner_env: WorkflowEnvironment,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    histories = {}
    rates = {}
    for label, forced_off in (("patched", False), ("forced-off", True)):
        async with contended_epic(
            owner_env, tmp_path / label, monkeypatch, forced_off=forced_off,
        ) as run:
            handle, script, admissions, releases = run
            status = await asyncio.wait_for(handle.result(), timeout=20)
            history = await handle.fetch_history()

        waits = owner_waits(history)
        events, seconds, rate = event_rate(history)
        print(f"{label}: timers={waits}; events={events}; simulated_seconds={seconds}; "
              f"events_per_minute={rate:.6f}")
        assert waits == ([1] * 10 if forced_off else EXPECTED_WAITS)
        assert len(scheduled(history, "admit_codex_owner")) == 11
        assert len(admissions) == 11
        assert all(result.busy is not None and result.busy.retry_after_s == 1.0
                   for result in admissions[:10])
        assert admissions[10].lease is not None
        assert len(script.attempts) == 1
        assert script.attempts[0].attempt == 1
        assert status.nodes["subscription-node"].state == NodeState.PASSED
        assert len(releases) == 1
        histories[label] = history
        rates[label] = rate

    assert rates["patched"] <= rates["forced-off"] / 10
    # The patch override has ended: both histories replay against today's code.
    replayer = Replayer(
        workflows=[EpicWorkflow], workflow_runner=UnsandboxedWorkflowRunner(),
    )
    await replayer.replay_workflow(histories["patched"])
    await replayer.replay_workflow(histories["forced-off"])


async def test_kill_cancels_a_long_owner_wait_before_any_attempt(
    owner_env: WorkflowEnvironment,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with contended_epic(
        owner_env, tmp_path / "killed", monkeypatch, release_after=None,
    ) as run:
        handle, script, admissions, releases = run

        async def long_wait():
            # Environment.sleep advances the test clock; polling alone would
            # pay the 1+2+4+8+16 seconds in wall time. Do not await the result
            # until after signalling, so the long timer cannot auto-skip.
            while True:
                await owner_env.sleep(1)
                history = await handle.fetch_history()
                for event in history.events:
                    if (event.HasField("timer_started_event_attributes")
                            and event.timer_started_event_attributes.start_to_fire_timeout.seconds >= 32):
                        return event

        timer = await asyncio.wait_for(long_wait(), timeout=20)
        await handle.signal("kill_epic")
        status = await asyncio.wait_for(handle.result(), timeout=20)
        history = await handle.fetch_history()

    signal = next(event for event in history.events
                  if event.HasField("workflow_execution_signaled_event_attributes")
                  and event.workflow_execution_signaled_event_attributes.signal_name == "kill_epic")
    cancelled = [event for event in history.events
                 if event.HasField("timer_canceled_event_attributes")
                 and event.timer_canceled_event_attributes.started_event_id == timer.event_id]
    assert len(cancelled) == 1
    assert timer.event_id < signal.event_id < cancelled[0].event_id
    assert not any(event.HasField("timer_fired_event_attributes")
                   and event.timer_fired_event_attributes.started_event_id == timer.event_id
                   for event in history.events)
    assert all(event.event_id < signal.event_id
               for event in scheduled(history, "admit_codex_owner"))
    assert len(admissions) == 6
    assert all(result.busy is not None for result in admissions)
    assert not scheduled(history, "issue_attempt_key")
    assert not scheduled(history, "run_agent_attempt")
    assert not script.key_requests
    assert not script.attempts
    assert not releases
    assert status.epic_state.value == "KILLED"
    node = status.nodes["subscription-node"]
    assert node.state == NodeState.KILLED
    assert node.attempt == 0
    assert not node.history
    print("kill: 32-second owner timer cancelled after kill_epic; "
          "6 admissions before signal, none after; no key or attempt; KILLED at attempt 0")
