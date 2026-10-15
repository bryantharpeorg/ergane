"""Real activity controls for a gate queued behind the host's limiter."""

import asyncio
import threading
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from temporalio.testing import ActivityEnvironment

from factory.activities import verify_activities as activities
from factory.verify import gates


POLL_S = 0.02


@dataclass
class WaitingRun:
    limiter: gates.GateConcurrencyLimiter
    entered: threading.Event = field(default_factory=threading.Event)
    finished: threading.Event = field(default_factory=threading.Event)
    executed: list[str] = field(default_factory=list)


@pytest.fixture
def waiting_run(monkeypatch):
    run = WaitingRun(gates.GateConcurrencyLimiter(1))
    monkeypatch.setattr(gates, "_default_limiter", run.limiter)
    # This injection also lets the unchanged-base controls run before the dial exists.
    monkeypatch.setattr(activities, "_GATE_SLOT_POLL_S", POLL_S, raising=False)
    acquire = run.limiter.acquire

    def observed_acquire(*args, **kwargs):
        run.entered.set()
        return acquire(*args, **kwargs)

    monkeypatch.setattr(run.limiter, "acquire", observed_acquire)
    backend = gates.SubprocessGateExecutor()

    class SpyExecutor:
        def run(self, invocation):
            run.executed.append(invocation.name)
            return backend.run(invocation)

    monkeypatch.setattr(gates, "resolve_gate_executor", lambda *a, **kw: SpyExecutor())
    library_run = gates.run_gates

    def observed_run(*args, **kwargs):
        try:
            return library_run(*args, **kwargs)
        finally:
            run.finished.set()

    monkeypatch.setattr(gates, "run_gates", observed_run)
    return run


async def observed(event: threading.Event):
    assert await asyncio.to_thread(event.wait, 5), "worker did not reach the expected seam"


async def test_a_queued_activity_heartbeats_on_the_loop_thread(node_worktree, waiting_run):
    worktree = node_worktree("passing")
    env = ActivityEnvironment()
    beats = []
    threads = []
    loop_thread = threading.current_thread()

    def heartbeat(*details):
        beats.append(details)
        threads.append(threading.current_thread())

    env.on_heartbeat = heartbeat
    waiting_run.limiter.acquire()
    waiting_run.entered.clear()
    task = asyncio.create_task(env.run(activities.run_gates, activities.RunGatesInput(str(worktree))))
    try:
        await observed(waiting_run.entered)
        await asyncio.sleep(POLL_S * 5)
        queued = list(beats)
    finally:
        waiting_run.limiter.release()
        results = await asyncio.wait_for(task, 5)
    print(f"queued heartbeat count: {len(queued)}; executed: {waiting_run.executed}")
    assert len(queued) >= 2, "a blocked gate must heartbeat each queue poll"
    assert all(details[0][0:2] == ("queued", "lint") for details in queued)
    assert all(details[0][3] == 1 for details in queued)
    assert set(threads) == {loop_thread}
    assert [result.name for result in results] == ["lint", "test", "typecheck"]
    assert all(result.status == gates.GateStatus.PASS for result in results)


async def test_a_cancelled_waiter_never_executes_its_gates(node_worktree, waiting_run):
    worktree = node_worktree("passing")
    env = ActivityEnvironment()
    waiting_run.limiter.acquire()
    waiting_run.entered.clear()
    task = asyncio.create_task(env.run(activities.run_gates, activities.RunGatesInput(str(worktree))))
    try:
        await observed(waiting_run.entered)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    finally:
        waiting_run.limiter.release()
        await observed(waiting_run.finished)
    print(f"gates executed after cancellation: {waiting_run.executed}")
    assert waiting_run.executed == [], "cancelling the activity must also stop its waiting thread"
    assert waiting_run.limiter._in_flight == 0
    assert await asyncio.wait_for(asyncio.to_thread(waiting_run.limiter.acquire), 2) == 0
    waiting_run.limiter.release()
