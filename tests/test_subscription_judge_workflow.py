"""191: real scoring activities connected through the actual interpreter."""

import asyncio
from dataclasses import replace
from datetime import timedelta
import os
import sys

import pytest
from temporalio import activity
from temporalio.api.enums.v1 import EventType
from temporalio.client import WorkflowFailureError
from temporalio.worker import Replayer

from factory.activities.agent_activities import ResolvePersonaInput, resolve_persona
from factory.activities.usage_activities import (
    IssueKeyInput, TeardownInput, issue_attempt_key, teardown_attempt,
)
from factory.activities.verify_activities import RunJudgeInput, run_judge
from factory.attestation import read_launches, read_scoring_evaluations
from factory.workgraph.models import EpicState, NodeState
from factory.workgraph.workflow import EpicWorkflow
from factory.verify.models import OverallVerdict, VerificationConfig
from tests.process_state import process_is_gone, recorded_pid
from tests.test_codex_judge import fake_codex
from tests.test_interpreter import (
    ScriptedWorld, env, judge_pass, one_node, run_epic, scored, start_epic,
)


class SubscriptionWorld(ScriptedWorld):
    def activities(self):
        original = {activity._Definition.must_from_callable(fn).name: fn
                    for fn in super().activities()}

        @activity.defn(name="resolve_persona")
        async def resolve(request: ResolvePersonaInput):
            if request.persona == "judge":
                return await resolve_persona(request)
            return await original["resolve_persona"](request)

        @activity.defn(name="issue_attempt_key")
        async def issue(request: IssueKeyInput):
            if request.persona == "judge":
                self.key_requests.append(request)
                return await issue_attempt_key(request)
            return await original["issue_attempt_key"](request)

        @activity.defn(name="teardown_attempt")
        async def teardown(request: TeardownInput):
            if request.lease.persona == "judge":
                self.teardowns.append(request)
                return await teardown_attempt(request)
            return await original["teardown_attempt"](request)

        @activity.defn(name="run_judge")
        async def score(request: RunJudgeInput):
            self.judge_requests.append(request)
            return await run_judge(request)

        selected = dict(original, resolve_persona=resolve, issue_attempt_key=issue,
                        teardown_attempt=teardown, run_judge=score)
        return list(selected.values())


@pytest.mark.parametrize("exit_code", (0, 1), ids=("judged", "unavailable"))
@pytest.mark.parametrize("visibility", ("PRIVATE", "PUBLIC"))
async def test_native_workflow_scores_without_a_gateway_key(
    env, tmp_path, monkeypatch, exit_code, visibility,
):
    fake_codex(tmp_path, monkeypatch, exit_code=exit_code)
    registry = tmp_path / "personas.yaml"
    registry.write_text("""judge:
  agent: codex
  route: subscription
  model: synthetic-sol
  fallback: null
  write_scope: read
  needs_worktree: false
  timeout: 60
  reasoning_effort: high
""")
    journal = tmp_path / "scoring.db"
    monkeypatch.setenv("ERGANE_PERSONAS_PATH", str(registry))
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(journal))
    monkeypatch.setenv("ERGANE_LEDGER_PATH", str(tmp_path / "usage.db"))
    world = SubscriptionWorld({"us1": [scored(judge_pass())]}, client=env.client,
                              scenarios=True, delivered=bool(exit_code),
                              press="KILL" if exit_code else None)
    world.onboard_profile = replace(world.onboard_profile, visibility=visibility)
    status = await run_epic(env, world, graph=one_node(), halt_after_pass=True,
                           config=VerificationConfig(max_attempts=1, debugger_cycles=0))
    await Replayer(workflows=[EpicWorkflow]).replay_workflow(await world.handle.fetch_history())
    if exit_code:
        assert status.nodes["us1"].state == NodeState.KILLED
        *_, record = world.records
        assert len(world.records) == 2
        assert world.records[0].verdict == OverallVerdict.FAIL
        assert record.verdict == OverallVerdict.FAIL and record.judge_unavailable
        assert len(world.judge_requests) == 1
        assert all(row.status == "unavailable" for row in read_scoring_evaluations(journal))
        assert not any("open_landing_pr" in call for call in world.calls)
        return
    assert status.nodes["us1"].state == NodeState.PASSED
    request, = world.judge_requests
    assert request.virtual_key == ""
    assert (request.backend, request.route, request.reasoning_effort, request.timeout_s) == (
        "codex-subscription", "subscription", "high", 60,
    )
    launch, = read_launches(journal)
    evaluation, = read_scoring_evaluations(journal)
    assert launch.actual_rung.runner == evaluation.backend == "codex-subscription"
    assert launch.actual_rung.route == evaluation.route == "subscription"
    assert launch.invocation_id == evaluation.invocation_id == request.invocation_id
    assert evaluation.tested_revision == request.tested_revision
    assert evaluation.criteria_fingerprint == request.criteria.source_sha256
    assert not any("open_landing_pr" in call for call in world.calls)


#: How long a killed scorer may take to go. A busy hosted runner has needed 1.4 s.
#: It stays below everything else that could end the scorer: its own 30 s of sleep,
#: the 15 s heartbeat timeout and the 60 s scoring timeout.
REAPING_LIMIT_S = 5


async def _scorer_reaping_elapsed(pid, started, limit_s=REAPING_LIMIT_S):
    """Observe the real child, independently of workflow result delivery."""
    loop = asyncio.get_running_loop()
    while True:
        stopped = process_is_gone(pid)
        elapsed = loop.time() - started
        assert elapsed < limit_s, f"subscription scorer survived epic kill for {elapsed:.3f}s"
        if stopped:
            return elapsed
        await asyncio.sleep(0.005)


async def test_scorer_reaping_deadline_rejects_a_still_running_process():
    """The independent observer cannot certify a live child as promptly reaped."""
    process = await asyncio.create_subprocess_exec(
        sys.executable, "-c", "import time; time.sleep(60)",
    )
    try:
        async with asyncio.timeout(2):
            with pytest.raises(AssertionError, match="scorer survived epic kill"):
                await _scorer_reaping_elapsed(
                    process.pid, asyncio.get_running_loop().time(), limit_s=0.5,
                )
        assert process.returncode is None
    finally:
        process.kill()
        await process.wait()


@pytest.mark.parametrize(
    "result_delivery_delay_s", (0, REAPING_LIMIT_S + 0.1), ids=("immediate", "delayed-result")
)
async def test_epic_kill_reaches_and_reaps_an_in_flight_subscription_scorer(
    env, tmp_path, monkeypatch, result_delivery_delay_s,
):
    scorer_pid = tmp_path / "scorer.pid"
    fake_codex(
        tmp_path,
        monkeypatch,
        extra_script=(
            f"Path({str(scorer_pid)!r}).write_text(str(os.getpid()))\n"
            "import time\ntime.sleep(30)\n"
        ),
    )
    registry = tmp_path / "personas.yaml"
    registry.write_text("""judge:
  agent: codex
  route: subscription
  model: synthetic-sol
  fallback: null
  write_scope: read
  needs_worktree: false
  timeout: 60
  reasoning_effort: high
""")
    monkeypatch.setenv("ERGANE_PERSONAS_PATH", str(registry))
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(tmp_path / "scoring.db"))
    monkeypatch.setenv("ERGANE_LEDGER_PATH", str(tmp_path / "usage.db"))
    world = SubscriptionWorld({"us1": [scored(judge_pass())]}, client=env.client,
                              scenarios=True, delivered=False)
    world.onboard_profile = replace(world.onboard_profile, visibility="PRIVATE")

    async with start_epic(
        env, world, graph=one_node(), halt_after_pass=True,
        config=VerificationConfig(max_attempts=1, debugger_cycles=0),
        heartbeat_throttle_s=0.05,
    ) as handle:
        pid = await recorded_pid(scorer_pid)
        started = asyncio.get_running_loop().time()
        reaping = asyncio.create_task(_scorer_reaping_elapsed(pid, started))

        async def delivered_status():
            status = await handle.result()
            # Client delivery is allowed to lag after the actual workflow result.
            # It must not be mistaken for time the scorer process remained alive.
            await asyncio.sleep(result_delivery_delay_s)
            return status

        try:
            await handle.signal(EpicWorkflow.kill_epic)
            # Together, so a scorer that is never stopped fails here at its limit
            # and not after a result that may never come.
            status, elapsed = await asyncio.gather(delivered_status(), reaping)
            history = await handle.fetch_history()
        finally:
            reaping.cancel()
            await asyncio.gather(reaping, return_exceptions=True)
        assert process_is_gone(pid), (
            "epic completed before the subscription scorer was reaped"
        )

    assert status.epic_state == EpicState.KILLED
    assert status.nodes["us1"].state == NodeState.KILLED
    assert elapsed < REAPING_LIMIT_S, f"subscription scorer survived epic kill for {elapsed:.3f}s"
    scheduled = [
        event.activity_task_scheduled_event_attributes
        for event in history.events
        if event.event_type == EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED
        and event.activity_task_scheduled_event_attributes.activity_type.name == "run_judge"
    ]
    assert len(scheduled) == 1
    assert scheduled[0].heartbeat_timeout.ToTimedelta() == timedelta(seconds=15)
