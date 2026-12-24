"""A test that hangs ends inside its own process, and says which test it was.

A hang that only the CI worker's or the merge queue's limit stops costs the
whole partition, and its output does not name the test that hung. The known one
is a Temporal worker whose test server died: it retries its polls forever and
never raises. The child session below stands in for it with waits that never end.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree

import pytest

from tests import test_221_activation_patch as activation_patch
from tests.conftest import ASYNC_PHASE_LIMIT_S, PHASE_LIMIT_ENV, SYNC_PHASE_LIMIT_S

REPO_ROOT = Path(__file__).resolve().parents[1]


# --- a test that never ends ---------------------------------------------------

#: One session, because each hang costs a whole limit.
HANGING_SESSION = """\
import asyncio
import signal
import subprocess

import pytest


def _outer_handler(signum, frame):
    raise AssertionError("no alarm belongs to this handler")


signal.signal(signal.SIGALRM, _outer_handler)


class StuckOnTheWayOut:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        await asyncio.Event().wait()


@pytest.fixture
async def stuck_fixture():
    await asyncio.Event().wait()


async def test_waits_forever():
    await asyncio.Event().wait()


async def test_after_a_hang():
    await asyncio.sleep(0)


async def test_cannot_even_leave():
    async with StuckOnTheWayOut():
        await asyncio.Event().wait()


async def test_the_loop_drops_the_first_alarm():
    # The first alarm goes off inside this callback, and asyncio logs and drops
    # whatever a callback raises. Only a second alarm can end the test.
    asyncio.get_running_loop().call_soon(signal.pause)
    await asyncio.Event().wait()


def test_waits_in_an_async_fixture(stuck_fixture):
    pass


@pytest.mark.live_epic
async def test_a_live_tier_sets_its_own_limits():
    assert signal.getitimer(signal.ITIMER_REAL) == (0.0, 0.0)


def test_a_synchronous_wait_never_ends():
    subprocess.run(["sleep", "60"], check=True)


def test_after_a_synchronous_hang():
    pass


# A live tier is not timed, so this one sees what the tests before it left.
@pytest.mark.live_epic
def test_nothing_is_left_armed():
    assert signal.getitimer(signal.ITIMER_REAL) == (0.0, 0.0)
    assert signal.getsignal(signal.SIGALRM) is _outer_handler
"""

#: `{test: the phases that hung}`; every other test in the session passes.
HUNG = {
    "test_waits_forever": ["call"],
    "test_cannot_even_leave": ["call", "teardown"],
    "test_the_loop_drops_the_first_alarm": ["call"],
    "test_waits_in_an_async_fixture": ["setup"],
    "test_a_synchronous_wait_never_ends": ["call"],
}


def test_every_hung_phase_is_a_named_failure_and_the_session_goes_on(tmp_path: Path) -> None:
    module = tmp_path / "test_child.py"
    module.write_text(HANGING_SESSION, encoding="utf-8")
    report = tmp_path / "report.xml"
    done = subprocess.run(
        [
            sys.executable, "-m", "pytest", "-c", str(REPO_ROOT / "pyproject.toml"),
            "-p", "tests.conftest", "-p", "no:cacheprovider",
            f"--junitxml={report}", str(module),
        ],
        cwd=REPO_ROOT,
        env={**os.environ, PHASE_LIMIT_ENV: "2"},
        capture_output=True,
        text=True,
        timeout=120,
    )
    output = done.stdout + done.stderr
    assert done.returncode == 1, output

    failures: dict[str, list[str]] = {}
    ran = set()
    for case in ElementTree.parse(report).iter("testcase"):
        ran.add(case.attrib["name"])
        for problem in [*case.findall("failure"), *case.findall("error")]:
            failures.setdefault(case.attrib["name"], []).append(problem.text or "")
    assert ran == set(re.findall(r"def (test_\w+)", HANGING_SESSION))
    assert failures.keys() == HUNG.keys(), output
    for name, phases in HUNG.items():
        assert len(failures[name]) == len(phases), output
        for phase, text in zip(phases, failures[name]):
            assert f"{name}: its {phase} was still running after 2 s" in text, output
            # Said of async tests only, as the shorter limit is given to them only.
            # The two seconds here stand in for both limits and cannot tell.
            about_async = "A worker whose Temporal test server has died" in text
            assert about_async is (name != "test_a_synchronous_wait_never_ends"), output


# --- the activation fixture's own waits ---------------------------------------


def test_a_stalled_lock_fails_the_fixture_instead_of_hanging_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stalled = tmp_path / "bin" / "uv"
    stalled.parent.mkdir()
    stalled.write_text("#!/bin/sh\nexec sleep 30\n", encoding="utf-8")
    stalled.chmod(0o755)
    monkeypatch.setenv("PATH", f"{stalled.parent}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setattr(activation_patch, "UV_LOCK_TIMEOUT_S", 1)
    with pytest.raises(subprocess.TimeoutExpired):
        activation_patch.activation_repo.__wrapped__(tmp_path)


def test_one_stalled_lock_is_tried_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    limits: list[float] = []

    def run(command: list[str], *, timeout: float, **_: object) -> None:
        limits.append(timeout)
        if len(limits) == 1:
            raise subprocess.TimeoutExpired(command, timeout)

    monkeypatch.setattr(subprocess, "run", run)
    activation_patch._uv_lock(tmp_path)
    assert limits == [activation_patch.UV_LOCK_TIMEOUT_S] * 2


# --- any test, however it stalls ----------------------------------------------


def test_a_stall_is_printed_before_the_ci_worker_is_stopped(
    pytestconfig: pytest.Config,
) -> None:
    """First every thread's stack, then a failure by name, then the CI worker's limit."""
    printed_after = float(pytestconfig.getini("faulthandler_timeout") or 0)
    workflow = (REPO_ROOT / ".github/workflows/test.yml").read_text(encoding="utf-8")
    stopped_after = [int(value) for value in re.findall(r"--timeout-seconds (\d+)", workflow)]
    assert stopped_after and 0 < printed_after < SYNC_PHASE_LIMIT_S < min(stopped_after)
    assert ASYNC_PHASE_LIMIT_S < min(stopped_after)
