"""Real activity controls for a gate queued behind the host's limiter."""

import asyncio
import json
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from temporalio import activity
from temporalio.exceptions import ApplicationError
from temporalio.testing import ActivityEnvironment

from factory.activities import verify_activities as activities
from factory.verify import gates
from factory.verify.factory_yaml import MANIFEST_NAME


POLL_S = 0.02


@dataclass
class WaitingRun:
    limiter: gates.GateConcurrencyLimiter
    entered: threading.Event = field(default_factory=threading.Event)
    finished: threading.Event = field(default_factory=threading.Event)
    executed: list[str] = field(default_factory=list)
    parsed: list[Path] = field(default_factory=list)

    def candidate(self, worktree: Path, monkeypatch) -> None:
        """Exercise the real parser's acquire, replacing only its subprocess."""
        path = worktree / "factory/verify/factory_yaml.py"
        path.parent.mkdir(parents=True)
        path.touch()
        config = gates.load_factory_config(worktree / MANIFEST_NAME)
        runner = gates.SubprocessCandidateRunner(limiter=self.limiter, timeout_s=2)

        def parse(worktree, manifest):
            self.parsed.append(worktree)
            return gates.CandidateOutcome(
                0, json.dumps({"gates": config.gates, "timeouts": config.timeouts}), ""
            )

        monkeypatch.setattr(runner, "_run_in_slot", parse)
        monkeypatch.setattr(gates, "_default_candidate_runner", runner)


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


@pytest.mark.parametrize("candidate", [False, True], ids=["gate", "parser"])
async def test_a_queued_activity_heartbeats_on_the_loop_thread(
    node_worktree, waiting_run, monkeypatch, candidate
):
    worktree = node_worktree("passing")
    if candidate:
        waiting_run.candidate(worktree, monkeypatch)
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
    name = "candidate parser" if candidate else "lint"
    assert all(details[0][0:2] == ("queued", name) for details in queued)
    assert all(details[0][3] == 1 for details in queued)
    assert all(isinstance(details[0][2], int) for details in queued)
    assert set(threads) == {loop_thread}
    assert [details[0] for details in beats if isinstance(details[0], str)] == ["lint", "test", "typecheck"]
    assert [result.name for result in results] == ["lint", "test", "typecheck"]
    assert all(result.status == gates.GateStatus.PASS for result in results)


@pytest.mark.parametrize("candidate", [False, True], ids=["gate", "parser"])
async def test_a_cancelled_waiter_never_executes_its_gates(
    node_worktree, waiting_run, monkeypatch, candidate
):
    worktree = node_worktree("passing")
    if candidate:
        waiting_run.candidate(worktree, monkeypatch)
    env = ActivityEnvironment()
    waiting_run.limiter.acquire()
    waiting_run.entered.clear()
    task = asyncio.create_task(env.run(activities.run_gates, activities.RunGatesInput(str(worktree))))
    try:
        await observed(waiting_run.entered)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        # The worker must leave even while the original holder keeps its slot.
        await observed(waiting_run.finished)
        assert waiting_run.limiter._in_flight == 1
    finally:
        waiting_run.limiter.release()
        await observed(waiting_run.finished)
    print(f"gates executed after cancellation: {waiting_run.executed}")
    assert waiting_run.executed == [], "cancelling the activity must also stop its waiting thread"
    assert waiting_run.parsed == []
    assert waiting_run.limiter._in_flight == 0
    assert await asyncio.wait_for(asyncio.to_thread(waiting_run.limiter.acquire), 2) == 0
    waiting_run.limiter.release()


@pytest.mark.parametrize("candidate", [False, True], ids=["gate", "parser"])
async def test_an_uncontended_activity_adds_no_queue_beats(
    node_worktree, waiting_run, monkeypatch, candidate
):
    worktree = node_worktree("passing")
    if candidate:
        waiting_run.candidate(worktree, monkeypatch)
    env = ActivityEnvironment()
    beats = []
    env.on_heartbeat = lambda *details: beats.append(details)
    results = await env.run(activities.run_gates, activities.RunGatesInput(str(worktree)))
    assert beats == [("lint",), ("test",), ("typecheck",)]
    assert [r.status for r in results] == [gates.GateStatus.PASS] * 3


@pytest.mark.parametrize("candidate", [False, True], ids=["gate", "parser"])
@pytest.mark.parametrize("queued", [False, True], ids=["already-unfittable", "wait-exhausted"])
async def test_an_unfittable_gate_raises_instead_of_returning_a_verdict(
    node_worktree, waiting_run, monkeypatch, candidate, queued
):
    worktree = node_worktree("passing")
    if candidate:
        waiting_run.candidate(worktree, monkeypatch)
    env = ActivityEnvironment()
    # The queued case initially fits, but only has 0.15 seconds to win a slot.
    env.info = replace(
        env.info,
        started_time=datetime.now(timezone.utc),
        start_to_close_timeout=timedelta(seconds=62.15 if queued else 1),
    )
    if queued:
        waiting_run.limiter.acquire()
    try:
        with pytest.raises(ApplicationError) as raised:
            await asyncio.wait_for(
                env.run(
                    activities.run_gates,
                    activities.RunGatesInput(
                        str(worktree), timeout_overrides=dict.fromkeys(["lint", "test", "typecheck"], 2)
                    ),
                ),
                3,
            )
    finally:
        if queued:
            waiting_run.limiter.release()
    error = raised.value
    assert error.type == activities.GATE_SLOT_UNAVAILABLE
    assert not error.non_retryable
    detail = error.__cause__
    assert isinstance(detail, gates.GateSlotUnavailable)
    assert detail.gate == ("candidate parser" if candidate else "lint")
    assert detail.ahead == int(queued)
    assert detail.waited_s >= (0.05 if queued else 0)
    assert detail.waited_s < 1
    assert "never ran" in error.message
    assert "minutes" in error.message and f"{detail.ahead} gate(s) ahead" in error.message
    assert waiting_run.executed == waiting_run.parsed == []
    assert waiting_run.limiter._in_flight == 0


@pytest.mark.parametrize("candidate", [False, True], ids=["gate", "parser"])
async def test_each_gate_gets_its_own_latest_start(
    node_worktree, waiting_run, monkeypatch, candidate
):
    worktree = node_worktree("passing")
    if candidate:
        waiting_run.candidate(worktree, monkeypatch)
    now = datetime.now(timezone.utc)
    clock = [now.timestamp()]
    monkeypatch.setattr(gates, "time", SimpleNamespace(time=lambda: clock[0], monotonic=time.monotonic))

    class FirstGate:
        def run(self, invocation):
            waiting_run.executed.append(invocation.name)
            clock[0] += 2
            return gates.ExecutionOutcome(0, "passed", 2, False)

    monkeypatch.setattr(gates, "resolve_gate_executor", lambda *a, **kw: FirstGate())
    env = ActivityEnvironment()
    env.info = replace(env.info, started_time=now, start_to_close_timeout=timedelta(seconds=63))
    with pytest.raises(ApplicationError, match="'test' never ran"):
        await env.run(
            activities.run_gates,
            activities.RunGatesInput(str(worktree), timeout_overrides={"lint": 2, "test": 2}),
        )
    assert waiting_run.executed == ["lint"]
    assert waiting_run.limiter._in_flight == 0


@pytest.mark.parametrize("reason", ["cancel", "deadline"])
def test_a_slot_won_at_cancellation_or_expiry_is_returned(monkeypatch, reason):
    limiter = gates.GateConcurrencyLimiter(1)
    cancelled = threading.Event()
    now = [100.0]
    monkeypatch.setattr(gates, "time", SimpleNamespace(time=lambda: now[0], monotonic=time.monotonic))
    acquire = limiter._slots.acquire

    def racing_acquire(*args, **kwargs):
        won = acquire(*args, **kwargs)
        if reason == "cancel":
            cancelled.set()
        else:
            now[0] = 102.0
        return won

    monkeypatch.setattr(limiter._slots, "acquire", racing_acquire)
    wait = gates.SlotWait(lambda *args: pytest.fail("uncontended wait beat"), cancelled, start_by=101)
    error = gates.GateWaitCancelled if reason == "cancel" else gates.GateSlotUnavailable
    with pytest.raises(error):
        limiter.acquire("lint", wait=wait)
    assert limiter._in_flight == 0
    assert limiter.acquire() == 0  # The next waiter can really take the same slot.
    limiter.release()


async def test_the_error_counts_running_and_preceding_waiters():
    limiter = gates.GateConcurrencyLimiter(1)
    limiter.acquire()
    first_waiting = threading.Event()
    cancelled = threading.Event()
    first = asyncio.create_task(asyncio.to_thread(
        limiter.acquire, "first",
        wait=gates.SlotWait(lambda *args: first_waiting.set(), cancelled, poll_s=POLL_S),
    ))
    try:
        await observed(first_waiting)
        with pytest.raises(gates.GateSlotUnavailable) as raised:
            await asyncio.to_thread(
                limiter.acquire, "second",
                wait=gates.SlotWait(lambda *args: None, threading.Event(), start_by=time.time() - 1),
            )
        assert raised.value.ahead == 2
    finally:
        cancelled.set()
        limiter.release()
        with pytest.raises(gates.GateWaitCancelled):
            await first
    assert limiter._in_flight == 0


# --- the slot is the host's, not one process's --------------------------------


#: What a worker does from its first line until it reaches Temporal, then one try
#: at the gate slot, giving up after the seconds it was told.
SECOND_WORKER = """
import asyncio, sys, threading, time
from types import SimpleNamespace
from factory import worker
from factory.verify import gates

async def connect(*_, **__):
    wait = gates.SlotWait(lambda *a: None, threading.Event(), start_by=time.time() + float(sys.argv[1]))
    try:
        gates._default_limiter.acquire("test", wait=wait)
    except gates.GateSlotUnavailable as refused:
        print("refused with", refused.ahead, "ahead")
    else:
        print("ran")
    raise SystemExit(0)

worker.Client = SimpleNamespace(connect=connect)
asyncio.run(worker.main())
"""


async def test_two_workers_on_one_host_do_not_run_gates_at_once(monkeypatch):
    """A rolling deploy leaves a draining worker beside the current one (082).

    Each had a slot of its own, so two suites ran at once in one memory budget
    while the bound said one. Real processes, because that is the whole claim.
    """
    from factory import worker

    monkeypatch.setattr(gates, "_default_limiter", gates.GateConcurrencyLimiter(1))

    def second(patience: float) -> str:
        done = subprocess.run(
            [sys.executable, "-c", SECOND_WORKER, str(patience)],
            cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, timeout=90,
        )
        return done.stdout.strip() or done.stderr

    async def connect(*_, **__):
        gates._default_limiter.acquire("test")
        try:
            assert second(0.3) == "refused with 1 ahead"
        finally:
            gates._default_limiter.release()
        assert second(60) == "ran"
        raise ConnectionError("far enough")

    monkeypatch.setattr(worker, "Client", SimpleNamespace(connect=connect))
    with pytest.raises(ConnectionError, match="far enough"):
        await worker.main()


@pytest.fixture
def two_workers(tmp_path, monkeypatch):
    """Two limiters standing in for two worker processes on one host."""
    monkeypatch.setattr(gates, "_HOST_SLOT_RETRY_S", POLL_S)
    pair = gates.GateConcurrencyLimiter(1), gates.GateConcurrencyLimiter(1)
    for limiter in pair:
        limiter.use_host_slots(tmp_path / "not-made-yet" / "gate-slots")
    return pair


@pytest.mark.parametrize("live", [True, False], ids=["heartbeating", "plain"])
async def test_a_gate_waits_for_the_other_workers_slot_and_says_so(two_workers, live):
    held, waiting = two_workers
    held.acquire()
    beats = []
    beaten = threading.Event()

    def on_wait(*details):
        beats.append(details)
        beaten.set()

    wait = gates.SlotWait(on_wait, threading.Event(), poll_s=POLL_S) if live else None
    task = asyncio.create_task(asyncio.to_thread(waiting.acquire, "test", wait=wait))
    try:
        if live:
            await observed(beaten)
        else:
            await asyncio.sleep(POLL_S * 5)
        assert not task.done(), "two workers held the one slot at the same time"
    finally:
        held.release()
    assert await asyncio.wait_for(task, 5) == 0
    assert [(gate, ahead) for gate, _, ahead in beats] == [("test", 1)] * len(beats)
    waiting.release()
    assert held.acquire() == 0, "the slot was not given back"
    held.release()


@pytest.mark.parametrize("reason", ["cancel", "deadline"])
async def test_giving_up_on_the_other_worker_leaves_nothing_held(two_workers, reason):
    held, waiting = two_workers
    held.acquire()
    cancelled = threading.Event()
    wait = gates.SlotWait(
        lambda *_: cancelled.set() if reason == "cancel" else None,
        cancelled,
        poll_s=POLL_S,
        start_by=None if reason == "cancel" else time.time() + POLL_S * 5,
    )
    error = gates.GateWaitCancelled if reason == "cancel" else gates.GateSlotUnavailable
    try:
        with pytest.raises(error) as raised:
            await asyncio.wait_for(
                asyncio.to_thread(waiting.acquire, "test", wait=wait), 5
            )
        if reason == "deadline":
            assert raised.value.ahead == 1
    finally:
        held.release()
    assert await asyncio.wait_for(asyncio.to_thread(waiting.acquire), 5) == 0
    waiting.release()


async def test_a_worker_with_a_queue_lets_the_other_worker_in(two_workers):
    """Workers take turns, however quickly the busy one asks for its slot again.

    Its next gate asks the moment its last one ends, and the other worker looks
    once a second. That one waited until the queue was empty, and a gate that
    waits too long has its story killed.
    """
    busy, other = two_workers
    looked, look_again = threading.Event(), threading.Event()

    class BetweenLooks(threading.Event):
        """The other worker's pause, held until the busy one has asked again."""

        def wait(self, timeout=None):
            looked.set()
            look_again.wait(5)
            return super().wait(timeout)

    class OneLook(threading.Event):
        """A gate that gives up the first time it is told to wait."""

        def wait(self, timeout=None):
            self.set()
            return True

    def one_look():
        return gates.SlotWait(lambda *_: None, OneLook())

    busy.acquire()
    waiting = asyncio.create_task(asyncio.to_thread(
        other.acquire, "test",
        wait=gates.SlotWait(lambda *_: None, BetweenLooks(), start_by=time.time() + 30),
    ))
    try:
        await observed(looked)
        busy.release()
        with pytest.raises(gates.GateWaitCancelled):
            busy.acquire("test", wait=one_look())
    finally:
        look_again.set()
    assert await asyncio.wait_for(waiting, 5) == 0
    # The turn passes back the same way: nobody is next now, so the busy worker is.
    with pytest.raises(gates.GateWaitCancelled):
        busy.acquire("test", wait=one_look())
    other.release()
    assert busy.acquire("test", wait=one_look()) == 0
    busy.release()


async def test_a_worker_killed_mid_gate_gives_its_slot_back(two_workers, tmp_path):
    """The kernel holds the lock, so no file is left for anybody to clean up."""
    _, waiting = two_workers
    holder = subprocess.Popen(
        [
            sys.executable, "-c",
            "import sys, time; from pathlib import Path; from factory.verify import gates\n"
            "limiter = gates.GateConcurrencyLimiter(1)\n"
            "limiter.use_host_slots(Path(sys.argv[1])); limiter.acquire()\n"
            "print('held', flush=True); time.sleep(600)",
            str(tmp_path / "not-made-yet" / "gate-slots"),
        ],
        cwd=Path(__file__).resolve().parents[1], stdout=subprocess.PIPE, text=True,
    )
    try:
        assert holder.stdout.readline().strip() == "held"
        wait = gates.SlotWait(lambda *_: holder.kill(), threading.Event(), poll_s=POLL_S)
        assert await asyncio.wait_for(
            asyncio.to_thread(waiting.acquire, "test", wait=wait), 10
        ) == 0
        assert holder.wait(5) < 0, "the slot was free before its holder died"
    finally:
        holder.kill()
        holder.wait()
        holder.stdout.close()


def test_the_worktrees_parser_waits_for_the_same_slot(two_workers, node_worktree):
    held, waiting = two_workers
    worktree = node_worktree("passing")
    runner = gates.SubprocessCandidateRunner(limiter=waiting, timeout_s=2)
    held.acquire()
    try:
        with pytest.raises(gates.GateSlotUnavailable, match="candidate parser"):
            runner.run(
                worktree,
                worktree / MANIFEST_NAME,
                slot_wait=gates.SlotWait(
                    lambda *_: None, threading.Event(), start_by=time.time() + POLL_S
                ),
            )
    finally:
        held.release()


def test_only_a_worker_takes_the_hosts_slots(tmp_path, monkeypatch, node_worktree):
    """A gate that runs this suite must not queue behind the gate it is part of."""
    monkeypatch.setenv("ERGANE_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setattr(gates, "_default_limiter", gates.GateConcurrencyLimiter(1))

    results = gates.run_gates(
        node_worktree("passing"), executor=gates.SubprocessGateExecutor()
    )

    assert [result.status for result in results] == [gates.GateStatus.PASS] * 3
    assert not list((tmp_path / "state").rglob("gate-slot*"))


async def test_retry_exhaustion_kills_without_spending_a_ladder_attempt(monkeypatch):
    from temporalio.testing import WorkflowEnvironment
    from factory import config
    from factory.workgraph.models import NodeState
    from factory.workgraph.workflow import _RETRIES
    from tests.test_interpreter import ScriptedWorld, one_node, passing, run_epic

    # Never let an operator's live registry arm this scripted epic with an allowance.
    monkeypatch.setenv(
        config.ERGANE_PERSONAS_PATH_ENV,
        str(Path(__file__).resolve().parents[1] / "personas.example.yaml"),
    )
    attempts = []
    reason = str(gates.GateSlotUnavailable("test", 125, 2))

    @activity.defn(name="run_gates")
    async def unavailable(request: activities.RunGatesInput) -> list[gates.GateResult]:
        attempts.append(activity.info().attempt)
        raise ApplicationError(reason, type=activities.GATE_SLOT_UNAVAILABLE)

    env = await WorkflowEnvironment.start_time_skipping()
    try:
        script = ScriptedWorld({"us1": [passing()]}, client=env.client)
        original = script.activities

        def with_unavailable():
            return [
                unavailable if activity._Definition.must_from_callable(fn).name == "run_gates" else fn
                for fn in original()
            ]

        monkeypatch.setattr(script, "activities", with_unavailable)
        status = await asyncio.wait_for(run_epic(env, script, graph=one_node()), 30)
        record = status.nodes["us1"]
        assert record.state == NodeState.KILLED
        assert reason in record.terminal_reason
        assert len(record.history) == 0
        assert attempts == list(range(1, _RETRIES.maximum_attempts + 1))
    finally:
        await env.shutdown()
