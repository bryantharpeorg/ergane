"""`ergane operator run`: run the session scripts this ergane carries.

The wheel force-includes ``operator/rows.py``, ``operator/session-brief.py`` and
``operator/session-hook.py`` as data under ``factory/operator-scripts/``. An
editable install has no such folder, so the source tree's ``operator/`` beside
the package is the fallback, the same shape ``factory.cli.skills`` uses for its
payload. The folder is data: its name holds a hyphen so nothing can import it.

Each script runs as ``-I -c`` source under the CLI's own interpreter, exactly as
the landed ``git show`` copies did. That keeps the scripts standard-library-only
with no ``__file__`` and no script folder on ``sys.path``. ``ERGANE_OPERATOR_EXE``
tells the script which executable ran it, so a hook's printed commands can name
the same ergane.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Sequence

import factory
from factory.cli.errors import EXIT_USER, OperatorError

SCRIPTS = ("rows", "session-brief", "session-hook")


def operator_scripts_root() -> Path:
    """The folder holding the three scripts: packaged, or the editable source.

    A wheel puts them in ``factory/operator-scripts/``. An editable install runs
    the source tree, where ``factory/`` sits beside ``operator/``. A package with
    neither is a broken install, and the message names both folders looked in.
    """
    package = Path(factory.__file__).parent
    packaged = package / "operator-scripts"
    if packaged.is_dir():
        return packaged
    source = package.parent / "operator"
    if source.is_dir():
        return source
    raise OperatorError(
        f"this ergane carries no operator scripts at {packaged} or {source}"
    )


def running_executable() -> Path:
    """The executable the hooks should run, with symlinks kept.

    ``absolute`` rather than ``resolve``: a hook recorded through a stable link
    keeps following whatever that link names later.
    """
    return Path(sys.argv[0]).absolute()


def _child_stdin():
    """The CLI's stdin when it has a descriptor, else the inherited descriptor.

    A test harness replaces ``sys.stdin`` with a pseudo-file whose ``fileno``
    raises, and ``subprocess`` would fail on it. ``None`` means the child
    inherits the parent's descriptor 0, which is the same stdin.
    """
    stream = sys.stdin
    try:
        stream.fileno()
    except (AttributeError, OSError, ValueError):
        return None
    return stream


_DEFAULT_RUNNER = subprocess.run


def run_script(
    name: str,
    args: Sequence[str],
    *,
    runner=_DEFAULT_RUNNER,
    capture: bool = False,
):
    """Run one packaged script as ``-I -c`` source and return its process.

    ``runner`` defaults to ``subprocess.run``; the default is re-read at call
    time, so a caller can supply a recording runner and a test can patch
    ``subprocess.run``. ``stdin`` is the CLI's own stdin stream when it has a
    descriptor, so the child reads what the caller piped; under a test harness
    the stream may be a pseudo-file with no descriptor, and ``None`` gives the
    child the parent's descriptor 0 instead. Output is inherited unless
    ``capture`` asks for it, which the install and uninstall verbs do.
    """
    root = operator_scripts_root()
    if name not in SCRIPTS:
        raise OperatorError(
            f"ergane operator run: {name!r} is not one of {', '.join(SCRIPTS)}"
        )
    source = (root / f"{name}.py").read_text(encoding="utf-8")
    argv = [sys.executable, "-I", "-c", source, *args]
    if name == "session-hook" and not any(
        arg == "--rows-file" or arg.startswith("--rows-file=") for arg in args
    ):
        argv.extend(["--rows-file", str(root / "rows.py")])
    env = os.environ.copy()
    env["ERGANE_OPERATOR_EXE"] = str(running_executable())
    if runner is _DEFAULT_RUNNER:
        runner = subprocess.run
    stdin = _child_stdin()
    if capture:
        return runner(
            argv,
            stdin=stdin,
            env=env,
            capture_output=True,
            text=True,
        )
    return runner(argv, stdin=stdin, env=env)


def run_command(args) -> int:
    """`ergane operator run <script> [args...]`: exit with the script's status."""
    name = args.script
    if name not in SCRIPTS:
        print(
            f"ergane operator run: {name!r} is not one of {', '.join(SCRIPTS)}",
            file=sys.stderr,
        )
        return EXIT_USER
    try:
        completed = run_script(name, list(getattr(args, "script_args", ())))
    except OperatorError as error:
        print(f"ergane: {error}", file=sys.stderr)
        return EXIT_USER
    return int(completed.returncode)