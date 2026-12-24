#!/usr/bin/env python3
"""Break one line on purpose, run the tests that should notice, and say what that proved.

    uv run python scripts/mutation_check.py --file factory/x.py --old 'a > b' --new 'a < b' \\
        -- tests/test_x.py::test_the_order

The last line is the verdict, and the exit status repeats it:

- 0 KILLED: a named test ran and failed, so it catches this break.
- 1 SURVIVED: every test that passed before still passes with the code broken.
- 2 INVALID: nothing was proved. The tests did not pass before the change, or the broken
  code did not collect or made a test skip, or only a fixture failed, or `--old` is not in
  the file exactly once.

By hand this goes wrong quietly. Python trusts a cached .pyc whose recorded source mtime (in
whole seconds) and size match, so two same-size breaks written in one second run the first
one's bytecode twice. Each run here gets its own empty bytecode directory, and each break
its own source mtime for a test that starts Python without this environment. The file is
changed in place and restored when the run ends or is stopped by anything but a KILL, so
use a checkout that no worker imports.
"""

from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

KILLED, SURVIVED, INVALID = 0, 1, 2
_STOPS = (signal.SIGTERM, signal.SIGHUP)


def _run(pytest_args: list[str]) -> tuple[int, int, int]:
    """Pytest's exit status, and how many tests passed and failed."""
    with tempfile.TemporaryDirectory(prefix="mutation-check-") as private:
        report = Path(private) / "junit.xml"
        status = subprocess.run(
            [sys.executable, "-m", "pytest", *pytest_args, f"--junitxml={report}"],
            env=os.environ | {"PYTHONPYCACHEPREFIX": str(Path(private) / "bytecode")},
        ).returncode
        cases = list(ET.parse(report).iter("testcase")) if report.is_file() else []
    failed = sum(case.find("failure") is not None for case in cases)
    passed = sum(all(case.find(tag) is None for tag in ("failure", "error", "skipped")) for case in cases)
    return status, passed, failed


def check(path: Path, old: str, new: str, pytest_args: list[str]) -> tuple[int, str]:
    original = path.read_bytes()
    matches = original.count(old.encode())
    if matches != 1:
        return INVALID, f"INVALID: --old is in {path} {matches} times; it must be there exactly once"
    if old == new:
        return INVALID, "INVALID: --new is the same as --old"
    status, before, _ = _run(pytest_args)
    if status != 0 or before == 0:
        return INVALID, f"INVALID: before the change, pytest exited {status} with {before} tests passed"
    broken = original.replace(old.encode(), new.encode())
    times = path.stat()
    # Taken from the content, so no two sources share the seconds a .pyc is matched by.
    shift = (1 + zlib.crc32(broken) % 10**7) * 10**9
    try:
        path.write_bytes(broken)
        os.utime(path, ns=(times.st_atime_ns, times.st_mtime_ns + shift))
        status, passed, failed = _run(pytest_args)
    finally:
        path.write_bytes(original)
        os.utime(path, ns=(times.st_atime_ns, times.st_mtime_ns))
    if status == 0 and passed < before:
        return INVALID, f"INVALID: with the change, only {passed} of the {before} tests ran and passed; none failed"
    if status == 0:
        return SURVIVED, f"SURVIVED: {passed} tests still pass with the change"
    if status != 1:
        return INVALID, f"INVALID: with the change, pytest ended with exit status {status}, not a test failure"
    if failed == 0:
        return INVALID, "INVALID: with the change, no test failed; only setup or teardown did"
    return KILLED, f"KILLED: {failed} tests failed with the change"


def _stop(signum: int, frame: object) -> None:
    # A closed terminal often sends HUP twice; the second must not cut the restore short.
    for each in _STOPS:
        signal.signal(each, signal.SIG_IGN)
    sys.exit(128 + signum)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--file", type=Path, required=True, help="the source file to break")
    parser.add_argument("--old", required=True, help="text that is in the file exactly once")
    parser.add_argument("--new", required=True, help="what to put in its place")
    parser.add_argument("pytest_args", nargs="+", metavar="PYTEST_ARG", help="after --: the tests to run")
    args = parser.parse_args()
    # Without this either signal would end the process before the original is written back.
    for each in _STOPS:
        signal.signal(each, _stop)
    code, verdict = check(args.file, args.old, args.new, args.pytest_args)
    print(verdict, flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
