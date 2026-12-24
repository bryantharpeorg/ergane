"""A pytest session removes the temp base it made for itself, and only that.

`tests/conftest.py` gives every session without a `--basetemp` a unique
`pytest-ergane-*` base. Nothing removed it, and every nested session made its
own, so whole repositories and venvs piled up in the system temp directory until
it ran out of inodes. These tests run real child sessions with the system temp
directory pointed at an empty folder and look at what is left in it afterwards.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests.conftest import KEEP_SESSION_BASE_ENV, SESSION_BASE_PREFIX

REPO_ROOT = Path(__file__).resolve().parents[1]

GREEN = "def test_green(tmp_path):\n    (tmp_path / 'left').write_text('x')\n"
RED = GREEN + "\n\ndef test_red(tmp_path):\n    assert False\n"
#: A fixture that made a directory read-only leaves its children undeletable
#: until somebody restores the write bit.
READ_ONLY = """\
def test_leaves_a_read_only_directory(tmp_path):
    outer = tmp_path / "outer"
    inner = outer / "inner"
    inner.mkdir(parents=True)
    (inner / "file").write_text("x")
    inner.chmod(0o500)
    outer.chmod(0o500)
"""
#: The child session is itself a parent here: its own base has to outlive the
#: whole of the session it launches.
NESTED = """\
import os, subprocess, sys

def test_my_base_survives_a_nested_session(tmp_path, tmp_path_factory):
    base = tmp_path_factory.getbasetemp()
    before = set(base.parent.iterdir())
    assert base in before
    inner = tmp_path / "test_inner.py"
    inner.write_text("def test_inner(tmp_path):\\n    pass\\n")
    done = subprocess.run(
        [sys.executable, "-m", "pytest", *os.environ["CHILD_ARGS"].split(), str(inner)],
        cwd=os.environ["CHILD_CWD"], capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stdout + done.stderr
    assert tmp_path.is_dir()
    assert set(base.parent.iterdir()) == before
"""

CHILD_ARGS = ("-p", "tests.conftest", "-p", "no:cacheprovider", "-q")


def _session(
    tmp_path: Path, body: str, *arguments: str, **variables: str
) -> tuple[subprocess.CompletedProcess[str], list[Path]]:
    """Run one child session; return it and what it left in the temp directory."""
    scratch, system_tmp = tmp_path / "scratch", tmp_path / "system-tmp"
    scratch.mkdir()
    system_tmp.mkdir()
    module = scratch / "test_child.py"
    module.write_text(body, encoding="utf-8")
    env = {name: value for name, value in os.environ.items() if name != KEEP_SESSION_BASE_ENV}
    env.update({name: str(system_tmp) for name in ("TMPDIR", "TMP", "TEMP")})
    env.update(CHILD_ARGS=" ".join(CHILD_ARGS), CHILD_CWD=str(REPO_ROOT), **variables)
    done = subprocess.run(
        [sys.executable, "-m", "pytest", *CHILD_ARGS, *arguments, str(module)],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    return done, sorted(system_tmp.glob(f"{SESSION_BASE_PREFIX}*"))


@pytest.mark.parametrize(
    ("body", "status"),
    [(GREEN, 0), (RED, 1), (READ_ONLY, 0), (NESTED, 0)],
    ids=["passing", "failing", "read-only-directory", "nested"],
)
def test_a_session_removes_the_base_it_made(tmp_path: Path, body: str, status: int) -> None:
    done, left = _session(tmp_path, body)
    assert done.returncode == status, done.stdout + done.stderr
    assert left == []


def test_a_base_the_caller_named_is_kept(tmp_path: Path) -> None:
    named = tmp_path / "named"
    done, left = _session(tmp_path, GREEN, f"--basetemp={named}")
    assert done.returncode == 0, done.stdout + done.stderr
    assert left == []
    assert list(named.rglob("left")), "the caller's own base was emptied"


def test_the_opt_out_keeps_the_base_and_says_where(tmp_path: Path) -> None:
    done, left = _session(tmp_path, GREEN, **{KEEP_SESSION_BASE_ENV: "1"})
    assert done.returncode == 0, done.stdout + done.stderr
    assert len(left) == 1
    assert list(left[0].rglob("left"))
    assert str(left[0]) in done.stdout + done.stderr


def test_a_forked_child_never_removes_its_parents_base(tmp_path: Path) -> None:
    from tests.conftest import _remove_session_base

    base = tmp_path / "base"
    base.mkdir()
    _remove_session_base(base, os.getpid() + 1)
    assert base.is_dir()
    _remove_session_base(base, os.getpid())
    assert not base.exists()
