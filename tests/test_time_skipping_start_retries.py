"""The suite's Temporal server starts survive a lost port race or a slow bind.

`tests/conftest.py` wraps `WorkflowEnvironment.start_time_skipping` so that the
SDK's "Failed starting test server" (a free port taken before the Java server
bound it) is retried with a fresh port, and every other failure is not. It wraps
`WorkflowEnvironment.start_local` the same way for the SDK's "Failed starting
Temporal dev server", which a busy hosted runner produces by being slow to bind.

A try of either start that never answers is retried too, after
`TEST_SERVER_START_LIMIT_S`. A try that ends without an environment leaves no
server running and no unfinished download behind.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import signal
import socket
import subprocess
import time
from pathlib import Path
from typing import Any, Callable, Iterator

import pytest
from temporalio.testing import WorkflowEnvironment

from tests import conftest
from tests.conftest import (
    DEV_SERVER_START_FAILED,
    TEST_SERVER_START_ATTEMPTS,
    TEST_SERVER_START_FAILED,
    retrying_start_local,
    retrying_start_time_skipping,
)

LOST_RACE = (
    f"{TEST_SERVER_START_FAILED}: Failed connecting to test server after 5 seconds"
    " (bind(..) failed: Address already in use)"
)
SLOW_BIND = f"{DEV_SERVER_START_FAILED}: Failed connecting to test server after 5 seconds"

#: Each wrapped start: the SDK method, its wrapper, and the failure it retries.
STARTS = [
    pytest.param("start_time_skipping", retrying_start_time_skipping, LOST_RACE, id="time-skipping"),
    pytest.param("start_local", retrying_start_local, SLOW_BIND, id="local"),
]


class _Scripted:
    """A start whose tries take the given steps in order, then succeed.

    A step is an error to raise, or a coroutine function that is the whole try.
    """

    def __init__(self, *steps: BaseException | Callable[[], Any]) -> None:
        self.steps = list(steps)
        self.calls = 0

    async def __call__(self, cls: type, *args: Any, **kwargs: Any) -> str:
        self.calls += 1
        if self.steps:
            step = self.steps.pop(0)
            if isinstance(step, BaseException):
                raise step
            return await step()
        return "environment"


def _wrapped(wrap: Any, start: _Scripted) -> Any:
    return wrap(start).__get__(None, WorkflowEnvironment)


@pytest.mark.parametrize(("method", "wrap", "failure"), STARTS)
def test_the_suite_installs_the_retry_on_the_sdk_class(
    method: str, wrap: Any, failure: str
) -> None:
    assert getattr(getattr(WorkflowEnvironment, method), "retries_lost_port_race", False)


@pytest.mark.asyncio
@pytest.mark.parametrize(("method", "wrap", "failure"), STARTS)
async def test_a_failed_start_is_retried_with_a_fresh_start(
    method: str, wrap: Any, failure: str
) -> None:
    start = _Scripted(RuntimeError(failure), RuntimeError(failure))
    assert await _wrapped(wrap, start)() == "environment"
    assert start.calls == 3


@pytest.mark.asyncio
@pytest.mark.parametrize(("method", "wrap", "failure"), STARTS)
async def test_the_last_failed_start_is_the_tests_failure(
    method: str, wrap: Any, failure: str
) -> None:
    failures = [RuntimeError(failure) for _ in range(TEST_SERVER_START_ATTEMPTS)]
    start = _Scripted(*failures)
    with pytest.raises(RuntimeError) as raised:
        await _wrapped(wrap, start)()
    assert raised.value is failures[-1]
    assert start.calls == TEST_SERVER_START_ATTEMPTS


@pytest.mark.asyncio
@pytest.mark.parametrize(("method", "wrap", "failure"), STARTS)
async def test_any_other_failure_is_raised_at_once(
    method: str, wrap: Any, failure: str
) -> None:
    start = _Scripted(RuntimeError("the client could not connect"))
    with pytest.raises(RuntimeError, match="could not connect"):
        await _wrapped(wrap, start)()
    assert start.calls == 1


@pytest.mark.asyncio
async def test_a_real_test_server_still_starts_and_stops() -> None:
    environment = await WorkflowEnvironment.start_time_skipping()
    try:
        assert environment.client is not None
    finally:
        await environment.shutdown()


# --- a try that never answers (321 US1) ---------------------------------------

#: One try's limit for a stand-in: long enough to begin, short enough to wait out.
SHORT_LIMIT_S = 0.05

#: For the tests that look at processes: without `/proc` none is stopped.
NEEDS_PROC = pytest.mark.skipif(not Path("/proc/self/stat").exists(), reason="no /proc")


async def _hang() -> str:
    await asyncio.Event().wait()
    raise AssertionError("unreachable")


@pytest.fixture
def own_tmpdir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A `TMPDIR` of the test's own, so a given-up try deletes nothing of the host's."""
    monkeypatch.setenv("TMPDIR", str(tmp_path))


@pytest.fixture
def short_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(conftest, "TEST_SERVER_START_LIMIT_S", SHORT_LIMIT_S, raising=False)


@pytest.fixture
def begin() -> Iterator[Callable[[], subprocess.Popen[bytes]]]:
    """Begin a process that does not end by itself; all are ended after the test."""
    processes: list[subprocess.Popen[bytes]] = []

    def begin_one() -> subprocess.Popen[bytes]:
        processes.append(subprocess.Popen(["sleep", "60"]))
        return processes[-1]

    yield begin_one
    for process in processes:
        process.kill()
        process.wait()


def _runs(pid: int) -> bool:
    """Whether `pid` is a process that has not ended; a zombie has."""
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


def _assert_never_answered(error: TimeoutError, method: str, limit: float) -> None:
    for part in (
        f"WorkflowEnvironment.{method}",
        "never answered",
        f"{TEST_SERVER_START_ATTEMPTS} tries",
        f"{limit:g} s",
    ):
        assert part in str(error)
    assert not isinstance(error, RuntimeError)


async def _cancel_during_first_try(
    wrap: Any, before: Callable[[], object] = lambda: None, **options: str
) -> None:
    """Start, cancel from outside while the first try runs, and see the start end."""
    running = asyncio.Event()

    async def first() -> str:
        before()
        running.set()
        return await _hang()

    start = _Scripted(first)
    task = asyncio.create_task(_wrapped(wrap, start)(**options))
    await asyncio.wait_for(running.wait(), 2)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(task, 2)
    assert start.calls == 1


@pytest.mark.asyncio
@pytest.mark.usefixtures("own_tmpdir", "short_limit")
@pytest.mark.parametrize(("method", "wrap", "failure"), STARTS)
async def test_us1_s1_a_hung_try_and_a_failed_one_are_tried_again(
    method: str, wrap: Any, failure: str
) -> None:
    start = _Scripted(_hang, RuntimeError(failure))
    assert await _wrapped(wrap, start)() == "environment"
    assert start.calls == 3


@pytest.mark.asyncio
@pytest.mark.usefixtures("own_tmpdir", "short_limit")
@pytest.mark.parametrize(("method", "wrap", "failure"), STARTS)
async def test_us1_s2_the_last_hung_try_is_a_named_timeout(
    method: str, wrap: Any, failure: str
) -> None:
    start = _Scripted(_hang, _hang, _hang)
    with pytest.raises(TimeoutError) as raised:
        await _wrapped(wrap, start)()
    _assert_never_answered(raised.value, method, SHORT_LIMIT_S)
    assert start.calls == 3


@pytest.mark.asyncio
@pytest.mark.usefixtures("own_tmpdir", "short_limit")
@pytest.mark.parametrize(("method", "wrap", "failure"), STARTS)
async def test_us1_s3_the_last_trys_own_failure_is_raised(
    method: str, wrap: Any, failure: str
) -> None:
    last = RuntimeError(failure)
    start = _Scripted(_hang, _hang, last)
    with pytest.raises(RuntimeError) as raised:
        await _wrapped(wrap, start)()
    assert raised.value is last
    assert start.calls == 3


@NEEDS_PROC
@pytest.mark.asyncio
@pytest.mark.usefixtures("own_tmpdir")
@pytest.mark.parametrize(
    ("method", "program"),
    [
        pytest.param("start_local", "dev_server_existing_path", id="local"),
        pytest.param("start_time_skipping", "test_server_existing_path", id="time-skipping"),
    ],
)
async def test_us1_s4_a_real_start_on_a_held_port_leaves_no_server(
    method: str, program: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(conftest, "TEST_SERVER_START_LIMIT_S", 1.0, raising=False)
    record = tmp_path / "pids"
    server = tmp_path / "server"
    server.write_text(f'#!/bin/sh\necho "$$" >> "{record}"\nexec sleep 60\n')
    server.chmod(0o755)

    def recorded() -> list[int]:
        return [int(line) for line in record.read_text().split()] if record.exists() else []

    try:
        with socket.create_server(("127.0.0.1", 0)) as held:
            options = {"port": held.getsockname()[1], program: str(server)}
            with pytest.raises(TimeoutError) as raised:
                await getattr(WorkflowEnvironment, method)(**options)
        _assert_never_answered(raised.value, method, 1.0)
        assert recorded()
        deadline = time.monotonic() + 2
        while any(map(_runs, recorded())) and time.monotonic() < deadline:
            await asyncio.sleep(0.02)
        assert not any(map(_runs, recorded()))
    finally:
        for pid in filter(_runs, recorded()):
            with contextlib.suppress(ProcessLookupError):
                os.kill(pid, signal.SIGKILL)


@NEEDS_PROC
@pytest.mark.asyncio
@pytest.mark.usefixtures("own_tmpdir")
@pytest.mark.parametrize(("method", "wrap", "failure"), STARTS)
@pytest.mark.parametrize("ending", ["never-returns", "sdk-words"])
async def test_us1_s5_a_trys_process_is_killed_before_the_second_try(
    method: str,
    wrap: Any,
    failure: str,
    ending: str,
    begin: Callable[[], subprocess.Popen[bytes]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    if ending == "never-returns":
        monkeypatch.setattr(conftest, "TEST_SERVER_START_LIMIT_S", SHORT_LIMIT_S, raising=False)
    tried: list[subprocess.Popen[bytes]] = []
    ended_with: list[int] = []

    async def first() -> str:
        tried.append(begin())
        if ending == "sdk-words":
            raise RuntimeError(failure)
        return await _hang()

    async def second() -> str:
        ended_with.append(tried[0].wait(timeout=2))
        return "environment"

    assert await _wrapped(wrap, _Scripted(first, second))() == "environment"
    assert ended_with == [-signal.SIGKILL]


@NEEDS_PROC
@pytest.mark.asyncio
@pytest.mark.usefixtures("own_tmpdir")
@pytest.mark.parametrize(("method", "wrap", "failure"), STARTS)
@pytest.mark.parametrize("ending", ["other-failure", "cancelled"])
async def test_us1_s5_a_trys_process_is_killed_when_the_start_ends(
    method: str,
    wrap: Any,
    failure: str,
    ending: str,
    begin: Callable[[], subprocess.Popen[bytes]],
) -> None:
    tried: list[subprocess.Popen[bytes]] = []

    if ending == "cancelled":
        await _cancel_during_first_try(wrap, lambda: tried.append(begin()))
    else:

        async def first() -> str:
            tried.append(begin())
            raise RuntimeError("the client could not connect")

        with pytest.raises(RuntimeError, match="could not connect"):
            await _wrapped(wrap, _Scripted(first))()

    assert tried[0].wait(timeout=2) == -signal.SIGKILL


@NEEDS_PROC
@pytest.mark.asyncio
@pytest.mark.usefixtures("own_tmpdir", "short_limit")
@pytest.mark.parametrize(("method", "wrap", "failure"), STARTS)
async def test_us1_s6_no_other_process_is_signalled(
    method: str, wrap: Any, failure: str, begin: Callable[[], subprocess.Popen[bytes]]
) -> None:
    earlier = begin()
    # Begins a child that is not the test's when told to, and stays its parent.
    helper = subprocess.Popen(
        ["sh", "-c", "read go; sleep 60 & echo $!; read stop; kill $! 2>/dev/null; wait"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    began: list[subprocess.Popen[bytes]] = []
    others: list[int] = []

    async def first() -> str:
        began.append(begin())
        assert helper.stdin is not None and helper.stdout is not None
        helper.stdin.write("go\n")
        helper.stdin.flush()
        others.append(int(helper.stdout.readline()))
        return await _hang()

    async def second() -> str:
        began.append(begin())
        return "environment"

    try:
        assert await _wrapped(wrap, _Scripted(first, second))() == "environment"
        tried, server = began
        assert tried.wait(timeout=2) == -signal.SIGKILL
        # A moment each, because a process just killed can still look alive.
        for spared in (server, earlier):
            with pytest.raises(subprocess.TimeoutExpired):
                spared.wait(timeout=0.2)
        assert _runs(others[0])
    finally:
        for pid in filter(_runs, others):
            os.kill(pid, signal.SIGKILL)
        helper.communicate(timeout=2)


@pytest.mark.asyncio
@pytest.mark.usefixtures("own_tmpdir", "short_limit")
@pytest.mark.parametrize(("method", "wrap", "failure"), STARTS)
@pytest.mark.parametrize(
    "own",
    [
        pytest.param(RuntimeError("the client could not connect"), id="other-words"),
        pytest.param(TimeoutError("the client gave up"), id="own-timeout"),
        pytest.param(pytest.fail.Exception("the phase limit"), id="pytest-fail"),
    ],
)
async def test_us1_s7_any_other_failure_is_raised_after_one_try(
    method: str, wrap: Any, failure: str, own: BaseException
) -> None:
    start = _Scripted(own)
    with pytest.raises(type(own)) as raised:
        await _wrapped(wrap, start)()
    assert raised.value is own
    assert start.calls == 1


@pytest.mark.asyncio
@pytest.mark.usefixtures("own_tmpdir")
@pytest.mark.parametrize(("method", "wrap", "failure"), STARTS)
async def test_us1_s7_a_cancelled_start_ends_cancelled_after_one_try(
    method: str, wrap: Any, failure: str
) -> None:
    await _cancel_during_first_try(wrap)


def test_us1_s8_every_try_fits_inside_the_phase_limit() -> None:
    assert conftest.TEST_SERVER_START_LIMIT_S == 60
    assert (
        TEST_SERVER_START_ATTEMPTS * conftest.TEST_SERVER_START_LIMIT_S
        < conftest.ASYNC_PHASE_LIMIT_S
    )


@pytest.fixture(params=["download_dest_dir", "TMPDIR"])
def downloads(
    request: pytest.FixtureRequest,
    own_tmpdir: None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[Path, dict[str, str]]:
    """A download folder with one unfinished download, and how a start learns of it."""
    folder = tmp_path / "downloads"
    folder.mkdir()
    (folder / "temporal-older.downloading").touch()
    if request.param == "TMPDIR":
        monkeypatch.setenv("TMPDIR", str(folder))
        return folder, {}
    return folder, {"download_dest_dir": str(folder)}


@pytest.mark.asyncio
@pytest.mark.usefixtures("short_limit")
@pytest.mark.parametrize(("method", "wrap", "failure"), STARTS)
async def test_us1_s9_a_given_up_trys_download_is_deleted(
    method: str, wrap: Any, failure: str, downloads: tuple[Path, dict[str, str]]
) -> None:
    folder, options = downloads
    seen: list[set[str]] = []

    async def first() -> str:
        (folder / "temporal-added.downloading").touch()
        (folder / "temporal-complete").touch()
        return await _hang()

    async def second() -> str:
        seen.append(set(os.listdir(folder)))
        (folder / "temporal-in-use.downloading").touch()
        return "environment"

    assert await _wrapped(wrap, _Scripted(first, second))(**options) == "environment"
    assert seen == [{"temporal-older.downloading", "temporal-complete"}]
    # The try that returned an environment keeps its own.
    assert (folder / "temporal-in-use.downloading").exists()


@pytest.mark.asyncio
@pytest.mark.parametrize(("method", "wrap", "failure"), STARTS)
async def test_us1_s9_a_cancelled_trys_download_is_deleted(
    method: str, wrap: Any, failure: str, downloads: tuple[Path, dict[str, str]]
) -> None:
    folder, options = downloads

    await _cancel_during_first_try(
        wrap, (folder / "temporal-added.downloading").touch, **options
    )

    assert os.listdir(folder) == ["temporal-older.downloading"]
