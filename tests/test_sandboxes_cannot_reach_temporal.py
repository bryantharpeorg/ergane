"""Nothing Ergane runs in a sandbox can open a connection to Temporal's two ports (D-136).

Temporal asks no caller who it is, and a sandbox shares the host's network, so a
builder or a gate could signal, terminate or reset any factory workflow.

These tests replace `bwrap` with a script that drops its options and runs the
command, so they need no bubblewrap and never skip. The kernel and everything
between it and the launch are real. `test_us3_boundary` has the same check through
the real sandbox. A port is dialled at 127.0.0.2: the kernel refuses by port
number, and a Temporal bound to 127.0.0.1 is never contacted.
"""

from __future__ import annotations

import asyncio
import ctypes
import errno
import logging
import socket
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.test_235_disk_backed_sandbox_temp import _end, disk_state
from tests.test_toolchain_discovery import PlantedHost, planted

from factory.controlplane import verify as verify_module
from factory.verify import gates as gates_module
from factory.verify.gates import BwrapGateExecutor, ExecutionOutcome, GateInvocation
from factory.workgraph import adapter as adapter_module
from factory.workgraph.adapter import AgentInvocation, BwrapBackend

TEMPORAL = (7233, 8233)
DIAL = """\
import socket, sys
for port in sys.argv[1:]:
    with socket.socket() as dialled:
        dialled.settimeout(10)
        print(port, dialled.connect_ex(("127.0.0.2", int(port))))
"""
SYSTEM_PATH = {"PATH": "/usr/local/bin:/usr/bin:/bin"}


def _kernel_can_refuse_a_port() -> bool:
    """Asked of the kernel here, so that the code under test is not its own witness."""
    libc = ctypes.CDLL(None, use_errno=True)
    libc.syscall.restype = ctypes.c_long
    return libc.syscall(444, None, ctypes.c_size_t(0), 1) >= 4


@pytest.fixture
def standin(planted: PlantedHost, monkeypatch: pytest.MonkeyPatch) -> Path:
    binary = planted.bin_dir / "bwrap"
    binary.write_text(
        '#!/bin/sh\nwhile [ "$1" != -- ]; do shift; done\nshift\nexec "$@"\n',
        encoding="utf-8",
    )
    binary.chmod(0o755)
    monkeypatch.setattr(gates_module, "BWRAP_BACKEND_BINARY", binary)
    monkeypatch.setattr(adapter_module, "BWRAP_BACKEND_BINARY", binary)
    return binary


@pytest.fixture
def open_port() -> Iterator[int]:
    """A port something answers on, as a model gateway on this host does."""
    with socket.create_server(("127.0.0.2", 0)) as server:
        yield server.getsockname()[1]


def _run_gate(host: PlantedHost, command: str, env: dict[str, str]) -> ExecutionOutcome:
    return BwrapGateExecutor().run(GateInvocation("test", command, host.worktree, 60, env))


def _run_agent(host: PlantedHost, command: str) -> str:
    log = host.root / "agent.log"

    async def launch() -> None:
        with log.open("wb") as sink:
            invocation = AgentInvocation(
                argv=["/bin/bash", "-c", command], prompt="", worktree=host.worktree,
                env={"HOME": str(host.home)}, log=sink, standards_path=None,
                model_alias="test",
            )
            process = await BwrapBackend().launch(invocation)
            try:
                await asyncio.wait_for(process.communicate(b""), 60)
            finally:
                await _end(process, invocation)

    asyncio.run(launch())
    return log.read_text(encoding="utf-8")


@pytest.mark.parametrize("sandbox", ["agent", "gate"])
def test_a_sandbox_reaches_every_port_but_temporals(
    sandbox: str, planted: PlantedHost, standin: Path, open_port: int
) -> None:
    dial = planted.root / "dial.py"
    dial.write_text(DIAL, encoding="utf-8")
    ports = [*TEMPORAL, open_port]
    command = f"'{sys.executable}' '{dial}' {' '.join(map(str, ports))}"

    if sandbox == "agent":
        output = _run_agent(planted, command)
    else:
        output = _run_gate(planted, command, SYSTEM_PATH).output

    answers = {int(port): int(code) for port, code in map(str.split, output.splitlines())}
    assert answers[open_port] == 0, "the rest of the network must keep working"
    refused = [port for port in TEMPORAL if answers[port] == errno.EACCES]
    # Without the kernel's rules nothing is refused, and the tests below hold the
    # launch and the readiness check to saying so.
    assert refused == (list(TEMPORAL) if _kernel_can_refuse_a_port() else []), output


def test_the_command_starts_as_it_did_without_the_port_block(
    planted: PlantedHost, standin: Path
) -> None:
    """Python leaves marks on a process it replaces, and reads code from its folder.

    It ignores SIGPIPE, which makes `yes | head` an error for every program started
    after it. It adds `LC_CTYPE` to an environment that names no locale. And the
    worktree is the agent's to write, so a module there must not be imported.
    """
    (planted.worktree / "ctypes.py").write_text("raise SystemExit('imported')\n")
    command = "env | sort; grep -E '^Sig(Ign|Blk|Cgt)' /proc/$$/status; pwd; exit 7"
    env = {**SYSTEM_PATH, "PYTHONPATH": str(planted.worktree)}
    direct = subprocess.run(
        [str(standin), "--", "bash", "-c", command], cwd=planted.worktree, env=env,
        capture_output=True, text=True, check=False,
    )

    outcome = _run_gate(planted, command, env)

    assert (outcome.output, outcome.exit_code) == (direct.stdout, 7)
    assert "SigIgn" in outcome.output and "LC_CTYPE" not in outcome.output


def test_a_sandbox_that_cannot_be_executed_is_still_a_command_that_never_started(
    planted: PlantedHost, standin: Path
) -> None:
    """Not a gate that ran and failed, which would be held against the story."""
    standin.chmod(0o644)

    outcome = _run_gate(planted, "true", SYSTEM_PATH)

    assert (outcome.never_started, outcome.exit_code) == (True, 127)
    with pytest.raises(adapter_module.AdapterError):
        _run_agent(planted, "true")


# --- where the kernel has no such rules ---------------------------------------


@pytest.mark.parametrize("answer", [OSError(errno.ENOSYS, ""), OSError(errno.EOPNOTSUPP, ""), 3])
def test_a_kernel_without_the_rules_is_recognised(
    answer: OSError | int, monkeypatch: pytest.MonkeyPatch
) -> None:
    from factory import sandbox_ports

    def landlock(*_: object) -> int:
        if isinstance(answer, OSError):
            raise answer
        return answer

    monkeypatch.setattr(sandbox_ports, "_landlock", landlock)
    assert sandbox_ports.port_block_missing()
    monkeypatch.setattr(sandbox_ports, "_landlock", lambda *_: 4)
    assert sandbox_ports.port_block_missing() is None


@pytest.fixture
def old_kernel(monkeypatch: pytest.MonkeyPatch) -> str:
    from factory import sandbox_ports

    monkeypatch.setattr(sandbox_ports, "_landlock", lambda *_: 3)
    reason = sandbox_ports.port_block_missing()
    assert reason
    return reason


@pytest.mark.parametrize("sandbox", ["agent", "gate"])
def test_on_an_old_kernel_the_launch_goes_ahead_and_the_log_says_what_is_open(
    sandbox: str, planted: PlantedHost, standin: Path, old_kernel: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.WARNING):
        if sandbox == "agent":
            output = _run_agent(planted, "echo started")
        else:
            output = _run_gate(planted, "echo started", SYSTEM_PATH).output

    assert output == "started\n"
    said = [record.getMessage() for record in caplog.records if old_kernel in record.getMessage()]
    assert len(said) == 1 and "7233" in said[0] and "8233" in said[0]


@pytest.mark.parametrize("old", [True, False])
def test_the_readiness_check_says_when_temporal_is_open_to_a_sandbox(
    old: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    from factory import sandbox_ports

    monkeypatch.setattr(sandbox_ports, "_landlock", lambda *_: 3 if old else 4)
    monkeypatch.setattr(verify_module.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(Path, "is_file", lambda self: True)
    ran = subprocess.CompletedProcess([], 0, "", "")
    monkeypatch.setattr(verify_module.subprocess, "run", lambda *_, **__: ran)
    monkeypatch.setattr(verify_module, "_run_bwrap_probe", lambda argv: ran)

    probe = verify_module.HostProbe(host_seam=verify_module._host_seam_factory)
    finding = probe.evaluate(asyncio.run(probe.gather(None)))  # type: ignore[arg-type]

    assert finding.passed, "it is a notice: agents and gates can still start"
    assert ("7233" in finding.detail) is old
    assert ("8233" in finding.detail) is old


def test_a_block_the_kernel_refuses_after_all_is_said_and_not_fatal(tmp_path: Path) -> None:
    """For example on a host out of kernel memory. The command's own stderr carries it."""
    program = (
        "from factory import sandbox_ports as ports\n"
        "def refuse(*_): raise OSError(12, '')\n"
        "ports._landlock = refuse\n"
        "ports._main(['/bin/sh', '-c', 'echo started'])\n"
    )
    ran = subprocess.run([sys.executable, "-c", program], capture_output=True, text=True,
                         cwd=Path(__file__).resolve().parents[1], check=False)

    assert (ran.returncode, ran.stdout) == (0, "started\n"), ran.stderr
    assert "7233" in ran.stderr and "errno=12" in ran.stderr
