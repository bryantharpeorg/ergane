"""`process_is_gone` answers for a process at every moment it can go away."""

from __future__ import annotations

import asyncio
import subprocess
import sys
from pathlib import Path

import pytest

from tests.process_state import process_is_gone, recorded_pid


@pytest.fixture
def child():
    process = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(60)"],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        yield process
    finally:
        process.kill()
        process.wait()


def test_a_running_process_is_not_gone(child):
    assert not process_is_gone(child.pid)


def test_a_reaped_process_is_gone(child):
    child.kill()
    child.wait()
    assert process_is_gone(child.pid)


def test_a_process_reaped_between_the_open_and_the_read_is_gone(child, monkeypatch):
    """The kernel answers that read with ESRCH, which is not `FileNotFoundError`."""
    refusals = []

    def reaped_after_the_open(path, *args, **kwargs):
        with path.open() as stat:
            child.kill()
            child.wait()
            try:
                return stat.read()
            except ProcessLookupError as refusal:
                refusals.append(refusal)
                raise

    monkeypatch.setattr(Path, "read_text", reaped_after_the_open)
    assert process_is_gone(child.pid)
    assert len(refusals) == 1


async def test_a_pid_file_that_is_still_empty_is_not_read_yet(tmp_path):
    path = tmp_path / "child.pid"
    path.touch()
    reading = asyncio.create_task(recorded_pid(path))
    await asyncio.sleep(0.05)
    assert not reading.done()
    path.write_text("4321")
    assert await reading == 4321
