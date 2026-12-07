"""275-US3: the sandbox reaches the keyring and nothing else on the bus.

A sandboxed `agy` reads its login from the desktop keyring, so it needs the
session bus; the host's bus carries everything else on the desktop too. The
attempt gets a per-attempt `xdg-dbus-proxy` that passes the keyring service
alone, and the sandbox binds only that proxy's socket.

No real bus, keyring or proxy is used here (plan trap 14). The proxy is a
script each test writes into `tmp_path`: it creates a plain file where the
real one would bind a socket, and never touches a bus.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any

import pytest

import factory.workgraph.session_bus as session_bus
from factory.usage.models import Termination
from factory.workgraph.adapter import (
    AdapterError,
    AgentInvocation,
    AntigravityAdapter,
    BwrapBackend,
    HostAgentBackend,
)
from factory.workgraph.models import AttemptContext
from tests.stub_agy import install_as, last_invocation
from tests.test_toolchain_discovery import PlantedHost

EPIC = "275-the-sandbox-reaches-the-keyring"
NODE = "us3"
SESSION_ID = "0d3f5a7c-9e1b-4c6d-8a2f-3b5e7c9d1a4f"
PROXY = "xdg-dbus-proxy"
SECRETS = "org.freedesktop.secrets"
USERS_BUS = f"/run/user/{os.getuid()}/bus"
HOST_BUS = "unix:path=/run/user/1000/bus"
RECORD_ENV = "STAND_IN_PROXY_RECORD"
MODE_ENV = "STAND_IN_PROXY_MODE"
#: What `agy` is invoked with, after its name (275-US1).
AGY_ARGV = ["-p=", "--input-format", "stream-json", "--output-format", "stream-json", "--model",
            "gemini-4-neon", "--dangerously-skip-permissions", "--disable-slash-commands",
            "--print-timeout", "0s"]

#: A stand-in for `xdg-dbus-proxy`. It records its argv and cwd, creates a
#: plain file (never a socket) under the bare name it was given, and waits to
#: be terminated. Mode `never` creates the file not at all.
STAND_IN_PROXY = f'''#!{sys.executable}
import json, os, signal, sys, time
from pathlib import Path

record = Path(os.environ[{RECORD_ENV!r}])
mode = os.environ.get({MODE_ENV!r}, "ready")
with (record / "argv.json").open("a") as log:
    log.write(json.dumps(sys.argv) + "\\n")
(record / "cwd.txt").write_text(str(Path.cwd()))
(record / "pid.txt").write_text(str(os.getpid()))


def stopped(number, frame):
    with (record / "timeline.txt").open("a") as log:
        log.write("proxy stopped\\n")
    sys.exit(0)


signal.signal(signal.SIGTERM, stopped)
with (record / "timeline.txt").open("a") as log:
    log.write("proxy started\\n")
if mode == "ready":
    Path(sys.argv[2]).touch()
while True:
    time.sleep(0.05)
'''


@pytest.fixture
def record(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Where the stand-in proxy writes what happened to it."""
    path = tmp_path / "proxy-record"
    path.mkdir()
    monkeypatch.setenv(RECORD_ENV, str(path))
    monkeypatch.delenv(MODE_ENV, raising=False)
    # The host address is declared by the test, never read off this machine.
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", HOST_BUS)
    return path


def install_proxy(bin_dir: Path, monkeypatch: pytest.MonkeyPatch, mode: str = "ready") -> None:
    bin_dir.mkdir(parents=True, exist_ok=True)
    (bin_dir / PROXY).write_text(STAND_IN_PROXY, encoding="utf-8")
    (bin_dir / PROXY).chmod(0o755)
    monkeypatch.setenv(MODE_ENV, mode)


def mounts(argv: list[str]) -> list[tuple[str, str, str]]:
    """Every `(flag, source, destination)` the assembled argv mounts."""
    return [
        (argv[index], argv[index + 1], argv[index + 2])
        for index, token in enumerate(argv[:-2])
        if token in ("--ro-bind", "--bind")
    ]


def recorded_argv(record: Path) -> list[str]:
    """The proxy's command as it was invoked. The kernel hands a script its
    own resolved path as `argv[0]`, so that one word is read as a name."""
    argv = json.loads((record / "argv.json").read_text())
    return [Path(argv[0]).name, *argv[1:]]


def timeline(record: Path) -> list[str]:
    path = record / "timeline.txt"
    return path.read_text().splitlines() if path.exists() else []


def proxy_pid(record: Path) -> int:
    return int((record / "pid.txt").read_text())


def is_running(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


# --- US3-S1, US3-S6: the proxy's address and argv ----------------------------


def test_the_proxy_argv_is_exactly_the_keyring_filter() -> None:
    assert session_bus.proxy_argv(PROXY, HOST_BUS) == [
        PROXY, HOST_BUS, "bus", "--filter", f"--talk={SECRETS}",
    ]


@pytest.mark.parametrize(
    ("declared", "expected"),
    [
        (HOST_BUS, HOST_BUS),
        (None, f"unix:path={USERS_BUS}"),
        ("tcp:host=127.0.0.1,port=0", f"unix:path={USERS_BUS}"),
        ("unix:abstract=/tmp/dbus-X", f"unix:path={USERS_BUS}"),
    ],
)
def test_the_host_bus_address_is_the_declared_unix_path_or_the_users_bus(
    monkeypatch: pytest.MonkeyPatch, declared: str | None, expected: str
) -> None:
    monkeypatch.delenv("DBUS_SESSION_BUS_ADDRESS", raising=False)
    env: dict[str, str] = {}
    if declared is not None:
        env["DBUS_SESSION_BUS_ADDRESS"] = declared

    assert session_bus.host_bus_address(env) == expected


def test_the_sandbox_bus_path_is_the_users_bus() -> None:
    assert session_bus.sandbox_bus_path() == USERS_BUS


# --- US3-S1, US3-S2: the proxy's life, in a folder of the attempt's own -------

#: Long enough to be past the 108-byte socket limit once made absolute, the
#: shape that failed as "Address already in use" (plan trap 7).
LONG_FOLDER = Path("transcripts") / EPIC / NODE / ("attempt-3-" + "k" * 90) / "keyring-bus"


def assert_proxy_stopped(folder: Path, record: Path) -> None:
    assert not (folder / "bus").exists(), "the socket file was left behind"
    assert not is_running(proxy_pid(record)), "the proxy outlived its attempt"
    assert timeline(record)[-1] == "proxy stopped"


def test_keyring_bus_starts_the_proxy_in_its_own_folder_and_stops_it(
    tmp_path: Path, record: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("DBUS_SESSION_BUS_ADDRESS", raising=False)
    install_proxy(tmp_path / "bin", monkeypatch)
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    folder = tmp_path / LONG_FOLDER
    assert not folder.exists(), "the attempt's folder is the proxy's to create"

    with session_bus.keyring_bus(folder, env={}) as socket:
        assert socket == folder / "bus" and socket.exists()
        assert (folder / "proxy.log").exists()
        assert recorded_argv(record) == [PROXY, f"unix:path={USERS_BUS}", "bus", "--filter", f"--talk={SECRETS}"]
        assert (record / "cwd.txt").read_text() == str(folder)

    assert_proxy_stopped(folder, record)


def test_an_exception_inside_the_scope_stops_the_proxy_too(
    tmp_path: Path, record: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install_proxy(tmp_path / "bin", monkeypatch)
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    folder = tmp_path / "attempt" / "keyring-bus"

    with pytest.raises(RuntimeError, match="the child ended badly"), session_bus.keyring_bus(
        folder, env={}
    ):
        raise RuntimeError("the child ended badly")

    assert_proxy_stopped(folder, record)


# --- US3-S3: a proxy that cannot serve the attempt ---------------------------


def test_a_proxy_missing_from_the_path_is_a_named_failure(
    tmp_path: Path, record: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    empty = tmp_path / "no-proxy-here"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    folder = tmp_path / "attempt" / "keyring-bus"

    with pytest.raises(session_bus.SessionBusError, match=PROXY):
        with session_bus.keyring_bus(folder, env={}):
            pytest.fail("no proxy was started, so nothing can run inside")

    assert timeline(record) == [], "a proxy that is not on PATH cannot have started"


def test_a_proxy_that_never_makes_its_socket_is_stopped_and_named(
    tmp_path: Path, record: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install_proxy(tmp_path / "bin", monkeypatch, mode="never")
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    folder = tmp_path / "attempt" / "keyring-bus"

    with pytest.raises(session_bus.SessionBusError, match=PROXY):
        with session_bus.keyring_bus(folder, env={}, ready_s=0.3):
            pytest.fail("the socket never appeared, so nothing can run inside")

    assert_proxy_stopped(folder, record)


# --- US3-S1, US3-S4: the sandbox's bind ---------------------------------------


def planted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> PlantedHost:
    host = PlantedHost(tmp_path / "host")
    for name in ("uv", "node", "git", "claude", "codex"):
        host.plant(name)
    install_as(host.bin_dir, "agy")
    host.activate(monkeypatch)
    return host


def invocation(host: PlantedHost, argv: list[str], **extra: Any) -> AgentInvocation:
    return AgentInvocation(
        argv=argv,
        prompt="implement the story",
        worktree=host.worktree,
        env={"PATH": os.environ["PATH"], "HOME": str(host.home)},
        log=None,
        standards_path=None,
        model_alias="gemini-4-neon",
        **extra,
    )


def sandbox_argv(host: PlantedHost, runner: str, argv: list[str], **extra: Any) -> list[str]:
    return BwrapBackend(executable=runner, system_root=Path("/"))._build_argv(
        invocation(host, argv, **extra)
    )


def test_the_sandbox_binds_the_socket_read_only_at_the_users_bus(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    host = planted(tmp_path, monkeypatch)
    socket = tmp_path / "attempt" / "keyring-bus" / "bus"
    socket.parent.mkdir(parents=True)
    socket.touch()

    without = sandbox_argv(host, "agy", ["agy", "-p="])
    with_bus = sandbox_argv(host, "agy", ["agy", "-p="], session_bus=socket)

    assert USERS_BUS not in without
    assert not [mount for mount in mounts(without) if mount[2] == USERS_BUS]
    # One entry, and read-only: the sandbox talks to the proxy, and rebinds nothing.
    assert [mount for mount in mounts(with_bus) if mount[2] == USERS_BUS] == [
        ("--ro-bind", str(socket), USERS_BUS)
    ]
    # `agy` finds the bus itself; nothing tells it where the bus is (trap 8).
    assert "DBUS_SESSION_BUS_ADDRESS" not in with_bus
    # The one bind is the whole difference between the two argv.
    position = with_bus.index(str(socket))
    assert with_bus[position - 1 : position + 2] == ["--ro-bind", str(socket), USERS_BUS]
    assert with_bus[: position - 1] + with_bus[position + 2 :] == without


@pytest.mark.parametrize("runner", ["claude", "codex"])
def test_claude_code_and_codex_sandboxes_get_no_bus_bind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, runner: str
) -> None:
    host = planted(tmp_path, monkeypatch)
    argv = sandbox_argv(host, runner, [runner, "-p"])

    assert USERS_BUS not in argv
    assert not [mount for mount in mounts(argv) if mount[2].startswith("/run/user/")]
    assert not [mount for mount in mounts(argv) if mount[1].endswith("/bus")]
    assert "--talk" not in argv


# --- US3-S1, US3-S2, US3-S3, US3-S5: the attempt's lifecycle -----------------


class RecordingBwrap(BwrapBackend):
    """The bwrap backend's real argv, with the sandbox's spawn left out.

    The host has no bus for the proxy to serve, so the child is launched as
    the host backend launches it. Everything asked of the backend is kept:
    the assembled argv, and whether the proxy was alive while the child ran.
    """

    def __init__(self, record: Path) -> None:
        super().__init__(executable="agy")
        self.record = record

    async def launch(self, invocation: AgentInvocation) -> Any:
        self.argv = self._build_argv(invocation)
        self.socket = invocation.session_bus
        with (self.record / "launch.json").open("w") as log:
            json.dump({"proxy_alive": is_running(proxy_pid(self.record))}, log)
        process = await HostAgentBackend(executable="agy").launch(invocation)
        # Observed from beside the launch, never awaited here: the runner
        # reads its prompt from stdin after this returns.
        self.ended = asyncio.ensure_future(self._note_the_end(process))
        return process

    async def _note_the_end(self, process: Any) -> None:
        await process.wait()
        with (self.record / "timeline.txt").open("a") as log:
            log.write("child ended\n")


@pytest.fixture
def bin_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The only directory on `PATH`: a toolchain, `agy` and the interpreter the
    stand-ins run on, plus whatever proxy a test adds. No real
    `xdg-dbus-proxy` is reachable from an attempt."""
    host = PlantedHost(tmp_path / "host")
    for name in ("uv", "node", "git"):
        host.plant(name)
    install_as(host.bin_dir, "agy")
    (host.bin_dir / "python3").symlink_to(sys.executable)
    monkeypatch.setenv("PATH", str(host.bin_dir))
    return host.bin_dir


@pytest.fixture
def factory_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / ".ergane"
    monkeypatch.setenv("ERGANE_ROOT", str(root))
    return root


@pytest.fixture
def attempt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, factory_root: Path) -> AttemptContext:
    from factory.workgraph.adapter import home_path

    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    worktree = tmp_path / "worktrees" / EPIC / NODE
    worktree.mkdir(parents=True)
    return AttemptContext(
        epic_id=EPIC,
        node_id=NODE,
        attempt=3,
        prompt="You are the implementer persona.\n\nImplement US3.\n",
        worktree_path=str(worktree),
        home_path=str(home_path(factory_root, EPIC, NODE)),
        proxy_url="http://litellm.test:4000",
        virtual_key="sk-virtual-275-us3",
        model_alias="gemini-4-neon",
        session_id=SESSION_ID,
        timeout_s=60,
        agent="antigravity",
        route="subscription",
    )


def archive(factory_root: Path) -> Path:
    from factory.workgraph.adapter import transcript_dir

    return transcript_dir(factory_root, EPIC, NODE, 3)


async def test_a_sandboxed_antigravity_attempt_runs_behind_its_own_proxy(
    record: Path, monkeypatch: pytest.MonkeyPatch,
    bin_dir: Path, factory_root: Path, attempt: AttemptContext,
) -> None:
    install_proxy(bin_dir, monkeypatch)
    backend = RecordingBwrap(record)

    result = await AntigravityAdapter(backend=backend).run_attempt(attempt, factory_root=factory_root)

    folder = archive(factory_root) / "keyring-bus"
    assert result.termination == Termination.COMPLETED
    assert backend.socket == folder / "bus"
    assert ("--ro-bind", str(folder / "bus"), USERS_BUS) in mounts(backend.argv)
    assert recorded_argv(record) == [PROXY, HOST_BUS, "bus", "--filter", f"--talk={SECRETS}"]
    assert (record / "cwd.txt").read_text() == str(folder)
    assert (folder / "proxy.log").exists()
    assert json.loads((record / "launch.json").read_text()) == {"proxy_alive": True}
    assert timeline(record) == ["proxy started", "child ended", "proxy stopped"]
    assert last_invocation(Path(attempt.worktree_path))["argv"][1:] == AGY_ARGV
    assert_proxy_stopped(folder, record)


async def test_an_antigravity_attempt_on_the_host_backend_starts_no_proxy(
    record: Path, bin_dir: Path, factory_root: Path, attempt: AttemptContext
) -> None:
    # No `xdg-dbus-proxy` is on PATH: a proxy start here would fail by name.
    result = await AntigravityAdapter(backend=HostAgentBackend()).run_attempt(
        attempt, factory_root=factory_root
    )

    assert result.termination == Termination.COMPLETED, result.detail
    assert not (archive(factory_root) / "keyring-bus").exists()
    assert timeline(record) == []
    assert last_invocation(Path(attempt.worktree_path))["argv"][1:] == AGY_ARGV


@pytest.mark.parametrize("mode", ["missing", "never"])
async def test_a_proxy_that_cannot_serve_stops_the_attempt_before_agy_starts(
    record: Path, monkeypatch: pytest.MonkeyPatch, bin_dir: Path,
    factory_root: Path, attempt: AttemptContext, mode: str,
) -> None:
    if mode == "never":
        install_proxy(bin_dir, monkeypatch, mode="never")

    with pytest.raises(AdapterError, match=PROXY):
        await AntigravityAdapter(backend=RecordingBwrap(record)).run_attempt(
            attempt, factory_root=factory_root
        )

    assert not (Path(attempt.worktree_path) / ".stub-agy").exists(), "`agy` was started"
    assert not (archive(factory_root) / "keyring-bus" / "bus").exists()
    if mode == "never":
        assert_proxy_stopped(archive(factory_root) / "keyring-bus", record)
    else:
        assert timeline(record) == []
