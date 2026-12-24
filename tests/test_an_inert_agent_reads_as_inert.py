"""An agent that is doing nothing says so, and nothing ends it for that.

The activity beats while the agent's process exists, so a hung agent read as
running and healthy for the whole of its time limit. The readings here are of real
processes; how long a wait counts as inert is scripted, so no test waits for one.
"""

from __future__ import annotations

import asyncio
import logging
import os
import signal
import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from temporalio.api.common.v1 import ActivityType, Payload, Payloads
from temporalio.api.enums.v1 import PendingActivityState
from temporalio.api.workflow.v1 import PendingActivityInfo
from temporalio.converter import DataConverter
from temporalio.exceptions import TimeoutError as ActivityTimeoutError
from temporalio.exceptions import TimeoutType

from factory.activities import agent_activities, notify_activities
from factory.cli.nouns import build
from factory.usage.models import Termination, UsageSnapshot
from factory.workgraph import adapter as adapter_module
from factory.workgraph import cli as workgraph_cli
from factory.workgraph import progress as progress_module
from factory.workgraph import workflow as workflow_module
from factory.workgraph.adapter import ClaudeCodeAdapter, HostAgentBackend, home_path
from factory.workgraph.models import AttemptContext
from factory.workgraph.progress import AttemptProgress, ProgressWatch
from tests.stub_agent import (
    FERRY_ANSWER_FILE,
    FERRY_DIRNAME,
    STUB_AGENT_PATH,
    session_transcript_path,
    write_control,
)
from tests.test_no_worker_accepted_attempt import _activity_error, _record

EPIC = "207-progress"
NODE = "us1"
SESSION_ID = "7a1f5d4e-3a2c-4f80-9c1a-7e6d5b4a3c21"
SNAPSHOT = UsageSnapshot(spend_usd=6.25, captured_at="2026-08-05T09:31:00Z")

#: Long enough for a busy host, and only ever spent by a failing test.
PATIENCE_S = 30.0


def quiet_for(minutes: int) -> AttemptProgress:
    seen = datetime(2026, 12, 24, 9, 0, tzinfo=timezone.utc)
    return AttemptProgress(
        last_progress_at=(seen - timedelta(minutes=minutes)).isoformat(),
        observed_at=seen.isoformat(),
    )


# --- one reading against the next ----------------------------------------------


@pytest.fixture
def started() -> Iterator[Callable[..., subprocess.Popen[str]]]:
    """Real processes, each ended with everything it started."""
    running: list[subprocess.Popen[str]] = []

    def start(*argv: str) -> subprocess.Popen[str]:
        process = subprocess.Popen(
            argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
            start_new_session=True,
        )
        running.append(process)
        return process

    yield start
    for process in running:
        process.kill()
        process.communicate()


def until(watch: ProgressWatch, wanted: Callable[[AttemptProgress], bool]) -> AttemptProgress:
    """Read until a reading is as wanted; the last one either way."""
    deadline = time.monotonic() + PATIENCE_S
    while True:
        time.sleep(0.05)
        reading = watch.read()
        if wanted(reading) or time.monotonic() > deadline:
            return reading


def moved(reading: AttemptProgress) -> bool:
    return reading.last_progress_at == reading.observed_at


def test_an_agent_that_is_blocked_stops_moving_until_it_prints(
    tmp_path: Path, started: Callable[..., Any]
) -> None:
    log = tmp_path / "stdout.log"
    log.write_text("started\n", encoding="utf-8")
    watch = ProgressWatch(started("cat").pid, lambda: [log])
    assert moved(watch.read())

    still = until(watch, lambda reading: not moved(reading))
    assert not moved(still)

    with log.open("a", encoding="utf-8") as output:
        output.write("a line\n")
    assert moved(watch.read())


def test_an_agent_whose_tool_works_in_silence_keeps_moving(
    started: Callable[..., Any],
) -> None:
    """A build prints nothing for minutes and runs in a session of its own, where
    a sum over the agent's process group would miss it."""
    agent = started(
        "bash", "-c", "setsid timeout 60 bash -c 'while :; do :; done' & echo $!; wait"
    )
    tool = int(agent.stdout.readline())
    try:
        watch = ProgressWatch(agent.pid, list)
        watch.read()
        for _ in range(3):
            assert moved(until(watch, moved))
    finally:
        os.killpg(tool, signal.SIGKILL)


def test_what_cannot_be_read_is_not_progress(started: Callable[..., Any]) -> None:
    process = started("cat")

    def unreadable() -> list[Path]:
        raise OSError("the disk is gone")

    watch = ProgressWatch(process.pid, unreadable)
    watch.read()
    assert not moved(until(watch, lambda reading: not moved(reading)))

    process.kill()
    process.wait()
    assert not moved(watch.read())


async def test_a_reading_that_hangs_costs_no_beat(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(progress_module, "PROGRESS_INTERVAL_S", 0.0)
    entered, release = threading.Event(), threading.Event()
    readings: list[int] = []

    def hangs() -> list[Path]:
        readings.append(1)
        entered.set()
        release.wait(PATIENCE_S)
        return []

    watch = ProgressWatch(os.getpid(), hangs)
    try:
        assert watch.latest() is None
        assert await asyncio.to_thread(entered.wait, PATIENCE_S)
        assert [watch.latest() for _ in range(5)] == [None] * 5
        assert len(readings) == 1
    finally:
        release.set()


# --- the attempt: what the beats carry, and the one notice ------------------------


@pytest.fixture
def run_attempt(tmp_path: Path) -> Callable[..., Any]:
    root = tmp_path / ".ergane"
    home = home_path(root, EPIC, NODE)
    worktree = root / "worktrees" / EPIC / NODE
    worktree.mkdir(parents=True)

    archive = root / "transcripts" / EPIC / NODE / "attempt-1"

    async def run(**options: Any) -> Any:
        """One attempt that lasts until the test calls `run.finish`."""
        write_control(home, ferry_question="wait", ferry_window_s=PATIENCE_S)
        return await ClaudeCodeAdapter(
            executable=str(STUB_AGENT_PATH),
            backend=HostAgentBackend(executable=str(STUB_AGENT_PATH)),
        ).run_attempt(
            AttemptContext(
                epic_id=EPIC, node_id=NODE, attempt=1, prompt="Implement US1.",
                worktree_path=str(worktree), home_path=str(home),
                proxy_url="http://litellm.test:4000", virtual_key="sk-virtual-1",
                model_alias="some-model", session_id=SESSION_ID, timeout_s=60,
                agent="claude-code",
            ),
            factory_root=root, heartbeat_interval_s=0.02, **options,
        )

    def finish() -> None:
        written = archive / FERRY_DIRNAME / "written"
        written.write_text("go on", encoding="utf-8")
        written.rename(archive / FERRY_DIRNAME / FERRY_ANSWER_FILE)

    run.finish = finish
    run.watched = {
        archive / "stdout.log", session_transcript_path(home, worktree, SESSION_ID),
    }
    return run


async def test_the_beats_say_when_the_agent_last_moved(
    run_attempt: Callable[..., Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The snapshot stays the first detail: the workflow reads it by position."""
    monkeypatch.setattr(progress_module, "PROGRESS_INTERVAL_S", 0.0)
    beats: list[tuple[Any, ...]] = []
    watched: list[set[Path]] = [set()]
    real_marks = progress_module._file_marks
    monkeypatch.setattr(
        progress_module, "_file_marks",
        lambda files: real_marks(watched.append(set(files)) or watched[-1]),
    )

    def beat(*details: Any) -> None:
        beats.append(details)
        if len(details) == 2 and run_attempt.watched <= watched[-1]:
            run_attempt.finish()

    result = await run_attempt(heartbeat=beat)

    assert result.termination == Termination.COMPLETED
    assert run_attempt.watched <= watched[-1]
    assert {details[0] for details in beats} == {None}
    assert isinstance(beats[-1][1], AttemptProgress)


@pytest.mark.parametrize("delivery_fails", [False, True])
async def test_the_operator_is_told_once_and_the_agent_is_left_alone(
    run_attempt: Callable[..., Any], monkeypatch: pytest.MonkeyPatch, delivery_fails: bool
) -> None:
    class Quiet:
        def __init__(self, *_: Any) -> None:
            self._minutes = 0

        def latest(self) -> AttemptProgress:
            self._minutes += 10
            return quiet_for(self._minutes)

    monkeypatch.setattr(adapter_module, "ProgressWatch", Quiet)
    beats: list[AttemptProgress] = []
    told: list[tuple[int, int]] = []

    async def tell(progress: AttemptProgress, pid: int) -> None:
        told.append((progress.quiet_s(), pid))
        if delivery_fails:
            raise RuntimeError("no transport")

    def beat(_snapshot: UsageSnapshot | None, progress: AttemptProgress) -> None:
        beats.append(progress)
        if progress.quiet_s() == 60 * 60:
            run_attempt.finish()

    result = await run_attempt(heartbeat=beat, tell_inert=tell)

    assert result.termination == Termination.COMPLETED
    assert beats[-1].quiet_s() >= 60 * 60, "the beats stopped at the notice"
    assert [quiet for quiet, _ in told] == [30 * 60]


@pytest.mark.parametrize("delivered", [True, False])
async def test_the_notice_says_what_is_quiet_and_what_can_be_done(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, delivered: bool
) -> None:
    sent: list[str] = []

    async def deliver(message: Any, _reference: str) -> Any:
        sent.append(message.text)
        return SimpleNamespace(delivered=delivered)

    monkeypatch.setattr(notify_activities, "_deliver", deliver)
    tell = agent_activities._inert_notifier(
        AttemptContext(
            epic_id=EPIC, node_id=NODE, attempt=3, prompt="", worktree_path="/w",
            home_path="/h", proxy_url="", virtual_key="", model_alias="",
            session_id=SESSION_ID, timeout_s=14400,
        )
    )

    with caplog.at_level(logging.WARNING):
        await tell(quiet_for(31), 4321)

    [text] = sent
    for part in (f"{EPIC}/{NODE}", "attempt 3", "31m", "4321", f"ergane build kill {EPIC}"):
        assert part in text
    assert text in caplog.text


# --- what the operator reads -----------------------------------------------------


async def _status(*details: Any) -> tuple[dict[str, Any], str]:
    """One agent's entry and its words, from the beat the server would hold."""
    activity = PendingActivityInfo(
        activity_id=NODE, activity_type=ActivityType(name="run_agent_attempt"),
        state=PendingActivityState.PENDING_ACTIVITY_STATE_STARTED, attempt=1,
        heartbeat_details=Payloads(payloads=[
            detail if isinstance(detail, Payload)
            else (await DataConverter.default.encode([detail]))[0]
            for detail in details
        ]),
    )
    live = await build._live_spend(*_server(activity))
    return live[NODE], build._live_agent_token(live[NODE])


def _server(activity: PendingActivityInfo) -> tuple[Any, Any, dict[str, Any]]:
    async def describe() -> Any:
        return SimpleNamespace(
            raw_description=SimpleNamespace(pending_activities=[activity])
        )

    return (
        SimpleNamespace(data_converter=DataConverter.default),
        SimpleNamespace(describe=describe),
        {"nodes": {NODE: {}}},
    )


async def test_a_quiet_agent_reads_as_quiet() -> None:
    entry, token = await _status(None, quiet_for(36))

    assert entry["inactive_s"] == 36 * 60
    assert token.startswith("  agent STARTED")
    assert "no output, transcript or CPU activity for 36m" in token
    assert "spend" not in token


@pytest.mark.parametrize(
    "details",
    [
        pytest.param([SNAPSHOT], id="a-worker-that-sends-no-progress"),
        pytest.param([SNAPSHOT, quiet_for(14)], id="quiet-for-less-than-that"),
        pytest.param(
            [SNAPSHOT, Payload(metadata={"encoding": b"json/plain"}, data=b"{no")],
            id="a-detail-that-does-not-decode",
        ),
    ],
)
async def test_every_other_agent_reads_as_it_did(details: list[Any]) -> None:
    entry, token = await _status(*details)
    _, unchanged = await _status(SNAPSHOT)

    assert token == unchanged
    assert entry["spend_usd"] == SNAPSHOT.spend_usd


async def test_a_reader_that_knows_one_detail_still_reads_it() -> None:
    """The older status command decodes the whole beat against one type."""
    payloads = await DataConverter.default.encode([SNAPSHOT, quiet_for(36)])
    activity = PendingActivityInfo(
        activity_id=NODE, activity_type=ActivityType(name="run_agent_attempt"),
        heartbeat_details=Payloads(payloads=payloads),
    )

    live = await workgraph_cli._live_spend(*_server(activity))

    assert live[NODE]["spend_usd"] == SNAPSHOT.spend_usd


# --- a worker that died ------------------------------------------------------------


@pytest.mark.parametrize(
    ("details", "spend"),
    [
        ([None, {"last_progress_at": "x", "observed_at": "y"}], None),
        ([{"spend_usd": 6.25, "captured_at": "t"}, {"last_progress_at": "x"}], 6.25),
    ],
    ids=["never-measured", "measured"],
)
def test_a_dead_workers_last_beat_still_gives_its_spend(
    details: list[Any], spend: float | None
) -> None:
    timeout = ActivityTimeoutError(
        "heartbeat timeout", type=TimeoutType.HEARTBEAT, last_heartbeat_details=details
    )

    result = workflow_module.EpicWorkflow()._attempt_timeout(
        _record(), _activity_error(timeout)
    )

    assert result.termination == Termination.TIMEOUT
    snapshot = result.last_snapshot
    assert (None if snapshot is None else snapshot.spend_usd) == spend
