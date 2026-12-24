"""A test that hangs ends inside its own process, and says which test it was.

A hang that only the CI worker's or the merge queue's limit stops costs the
whole partition, and its output does not name the test that hung.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

from tests import test_221_activation_patch as activation_patch

REPO_ROOT = Path(__file__).resolve().parents[1]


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
    """pytest prints every thread's stack at this limit and lets the test go on."""
    printed_after = float(pytestconfig.getini("faulthandler_timeout") or 0)
    workflow = (REPO_ROOT / ".github/workflows/test.yml").read_text(encoding="utf-8")
    stopped_after = [int(value) for value in re.findall(r"--timeout-seconds (\d+)", workflow)]
    assert stopped_after and 0 < printed_after < min(stopped_after)
