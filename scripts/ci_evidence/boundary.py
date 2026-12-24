"""Run the sandbox tests on a host that has bwrap, and refuse the skips that hide them.

These modules skip where bwrap is missing, which keeps the suite usable on such a host and
also let every hosted run pass without starting one sandbox. The required workflow runs this
in a job that installs bwrap, so there a skip about the sandbox means nothing was checked.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

#: `tests/test_boundary_job.py` finds every module with a sandbox skip guard and compares.
MODULES = (
    "tests/test_155_us4_codex_toolchain.py",
    "tests/test_160_us2_codex_attempt_evidence.py",
    "tests/test_164_us2_sandbox_launch.py",
    "tests/test_190_us2_confinement.py",
    "tests/test_235_disk_backed_sandbox_temp.py",
    "tests/test_259_gate_sees_host_profile.py",
    "tests/test_291_us1_a_nodes_sandboxes_cannot_change_the_targets_git_configuration.py",
    "tests/test_a_gate_that_writes_does_not_pass.py",
    "tests/test_codex_declared_runtime_wiring.py",
    "tests/test_controlplane_verify_bwrap_us1.py",
    "tests/test_us3_boundary.py",
    "tests/test_us4_boundary.py",
    "tests/test_us5_gates.py",
)
#: Every sandbox guard's reason names one of these; a missing agent runner, uv or gh names neither.
SANDBOX_SKIP = re.compile(r"bwrap|overlay", re.IGNORECASE)


def sandbox_skips(junit: Path) -> list[str]:
    """Each test that skipped because the sandbox was missing or unusable."""
    found = []
    for case in ET.parse(junit).iter("testcase"):
        skipped = case.find("skipped")
        if skipped is not None and SANDBOX_SKIP.search(skipped.get("message") or ""):
            found.append(f"{case.get('classname')}::{case.get('name')}: {skipped.get('message')}")
    return found


def run(junit: Path, modules: tuple[str, ...] = MODULES) -> int:
    junit = junit.resolve()
    junit.parent.mkdir(parents=True, exist_ok=True)
    # A repair agent sees only the end of this log. pytest prints these in the order given and
    # prints whole messages on a hosted runner, so skips go first and messages stay short.
    status = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-rsEf", "--force-short-summary",
         f"--junitxml={junit}", *modules]).returncode
    if status:
        return status
    skipped = sandbox_skips(junit)
    for test in skipped:
        print(f"boundary test did not run: {test}", file=sys.stderr)
    return 1 if skipped else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--junit", type=Path, required=True)
    return run(parser.parse_args().junit)


if __name__ == "__main__":
    raise SystemExit(main())
