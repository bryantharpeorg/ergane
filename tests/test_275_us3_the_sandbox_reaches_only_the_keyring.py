"""275-US3: the sandbox reaches the keyring and nothing else on the bus.

No test here touches a real bus, keyring or `xdg-dbus-proxy` (plan trap 14).
The proxy is a stand-in script written into `tmp_path` that binds an empty
socket under a bare name and stays up until it is told to stop; `bwrap` is a
stand-in that records the argv it was given and then becomes the agent; `agy`
is `tests/stub_agy.py`.
"""

from __future__ import annotations

import json
import os
import shutil
import stat
import sys
from pathlib import Path
from typing import Any, Callable

import pytest
from temporalio.exceptions import ApplicationError
from temporalio.testing import ActivityEnvironment

from factory.activities import agent_activities
from factory.activities.agent_activities import run_agent_attempt
from factory.config import ANTIGRAVITY_AGENT, ANTIGRAVITY_EXECUTABLE
from factory.usage.models import Termination
from factory.workgraph import adapter as adapter_module
from factory.workgraph import session_bus
from factory.workgraph.adapter import (
    AgentInvocation,
    BwrapBackend,
    HostAgentBackend,
    adapter_for,
    home_path,
    transcript_dir,
)
from factory.workgraph.models import AttemptContext
from factory.workgraph.session_bus import (
    SessionBusError,
    host_bus_address,
    keyring_bus,
    proxy_argv,
    sandbox_bus_path,
)
from tests.stub_agy import install_as, last_invocation, write_control
from tests.test_toolchain_discovery import PlantedHost, _setenv

EPIC = "275-the-sandbox-reaches-only-the-keyring"
NODE = "us3"
ATTEMPT = 1
SESSION_ID = "f8a2c4e6-1b3d-4f5a-9c8e-7b6d5a4c3e2f"
SANDBOX_BUS = f"/run/user/{os.getuid()}/bus"
FALLBACK_BUS = f"unix:path={SANDBOX_BUS}"
DECLARED_BUS = "unix:path=/run/user/1001/bus"
PROXY_TAIL = ["bus", "--filter", "--talk=org.freedesktop.secrets"]
#: The suite's own `PATH` and the real `git`, read once before any test changes them.
HOST_PATH = os.environ["PATH"]
HOST_GIT = shutil.which("git") or "git"

#: The stand-in proxy. It binds an empty socket under the bare name it is
#: given and records what it was started with. A `silent` proxy never creates
#: the socket; a `late` one creates it a second after the deadline has passed;
#: a `stubborn` one ignores the request to stop.
PROXY_SCRIPT = """\
import json, os, signal, socket, sys, time
mode = os.environ.get("STANDIN_PROXY_MODE", "")
signal.signal(signal.SIGTERM, signal.SIG_IGN if mode == "stubborn" else lambda *_: sys.exit(0))
json.dump({"argv": sys.argv[1:], "pid": os.getpid(), "cwd": os.getcwd()},
          open("proxy-record.json", "w"))
if mode == "late":
    time.sleep(1)
if mode != "silent":
    socket.socket(socket.AF_UNIX).bind(sys.argv[2])
while True:
    time.sleep(0.05)
"""

#: The stand-in `bwrap`: record what it was given and whether the socket it is
#: asked to bind is one, then become the agent. The adapter starts it without
#: an environment of its own, so it inherits the worker's, as the real one does.
BWRAP_SCRIPT = """\
import json, os, stat, sys
argv = sys.argv[1:]
bus = f"/run/user/{os.getuid()}/bus"
index = argv.index(bus) if bus in argv else None
source = argv[index - 1] if index else None
json.dump({"argv": argv, "source": source,
           "is_socket": bool(source) and stat.S_ISSOCK(os.stat(source).st_mode)},
          open(os.environ["STANDIN_BWRAP_RECORD"], "w"))
child = argv[argv.index("--") + 1:]
os.execvp(child[0], child)
"""


def _write_script(path: Path, body: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!{sys.executable}\n{body}", encoding="utf-8")
    path.chmod(0o755)
    return path


def _record(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def _first_on_path(directory: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", f"{directory}{os.pathsep}{os.environ['PATH']}")


def _offer_proxy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str = "") -> None:
    """Put a stand-in `xdg-dbus-proxy` first on `PATH`. It records itself in its
    working directory, as `proxy-record.json`."""
    script = _write_script(tmp_path / "standin-proxy.py", PROXY_SCRIPT)
    link = tmp_path / "proxy-bin" / "xdg-dbus-proxy"
    link.parent.mkdir()
    link.symlink_to(script)
    _first_on_path(link.parent, monkeypatch)
    monkeypatch.setenv("STANDIN_PROXY_MODE", mode)


@pytest.fixture
def planted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> PlantedHost:
    """A toolchain of this file's own, with `agy` on it and nothing else real.

    `PATH` is the planted directory first and the suite's `PATH` after it. A
    test that must prove something is *absent* narrows it to the planted
    directory alone, which carries `python3` for the stub's shebang."""
    host = PlantedHost(tmp_path)
    for name in ("uv", "node"):
        host.plant(name)
    host.plant("git").unlink()
    (host.bin_dir / "git").symlink_to(HOST_GIT)
    (host.bin_dir / "python3").symlink_to(sys.executable)
    install_as(host.bin_dir, ANTIGRAVITY_EXECUTABLE)
    host.activate(monkeypatch)
    monkeypatch.setenv("PATH", f"{host.bin_dir}{os.pathsep}{HOST_PATH}")
    return host


# --- US3-S1, US3-S6: the address and the argv -----------------------------------


def test_the_proxy_argv_is_exactly_the_declared_list() -> None:
    assert proxy_argv("xdg-dbus-proxy", DECLARED_BUS) == [
        "xdg-dbus-proxy", DECLARED_BUS, *PROXY_TAIL
    ]


@pytest.mark.parametrize(
    "declared, expected",
    [
        ("unix:path=/run/user/1001/bus", "unix:path=/run/user/1001/bus"),
        ("tcp:host=127.0.0.1,port=0", FALLBACK_BUS),
        ("", FALLBACK_BUS),
        (None, FALLBACK_BUS),
    ],
)
def test_the_host_bus_is_the_declared_one_or_the_users_own(
    monkeypatch: pytest.MonkeyPatch, declared: str | None, expected: str
) -> None:
    if declared is None:
        monkeypatch.delenv("DBUS_SESSION_BUS_ADDRESS", raising=False)
    else:
        monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", declared)
    assert host_bus_address(dict(os.environ)) == expected


def test_the_sandbox_is_given_the_bus_at_the_users_own_path() -> None:
    assert sandbox_bus_path() == SANDBOX_BUS


# --- US3-S1, US3-S2: the proxy's life is the attempt's --------------------------


def _hold(folder: Path, address: str, end: type[BaseException] | None) -> None:
    """Stand where the child runs, then end in the way the case names."""
    with keyring_bus(folder, env={"DBUS_SESSION_BUS_ADDRESS": address}) as path:
        assert path == folder / "bus"
        assert stat.S_ISSOCK(path.stat().st_mode)
        assert _alive(_record(folder / "proxy-record.json")["pid"])
        if end is not None:
            raise end("the body ended")


def _assert_stopped(folder: Path, address: str) -> None:
    record = _record(folder / "proxy-record.json")
    assert record["argv"] == [address, *PROXY_TAIL]
    assert record["cwd"] == str(folder)
    assert (folder / "proxy.log").is_file()
    assert not _alive(record["pid"])
    assert not (folder / "bus").exists()


@pytest.mark.parametrize("end", [None, RuntimeError, KeyboardInterrupt])
def test_the_proxy_is_stopped_and_its_socket_removed_however_the_body_ends(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, end: type[BaseException] | None
) -> None:
    _offer_proxy(tmp_path, monkeypatch)
    folder = tmp_path / "attempt" / "keyring-bus"

    if end is None:
        _hold(folder, DECLARED_BUS, end)
    else:
        with pytest.raises(end):
            _hold(folder, DECLARED_BUS, end)

    _assert_stopped(folder, DECLARED_BUS)


def test_without_a_declared_address_the_proxy_is_offered_the_users_own_bus(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _offer_proxy(tmp_path, monkeypatch)
    folder = tmp_path / "keyring-bus"
    with keyring_bus(folder, env={}):
        pass
    _assert_stopped(folder, FALLBACK_BUS)


# --- US3-S3: a proxy that cannot serve the keyring refuses before the agent ---


def test_a_missing_proxy_executable_is_refused_by_name(tmp_path: Path) -> None:
    """The executable tried here does not carry the name, so the refusal's own
    words have to."""
    folder = tmp_path / "keyring-bus"
    with pytest.raises(SessionBusError, match="xdg-dbus-proxy"):
        with keyring_bus(folder, env={}, executable=str(tmp_path / "absent" / "proxy")):
            pass
    assert not (folder / "bus").exists()


@pytest.mark.parametrize("mode", ["silent", "late"])
def test_a_socket_that_does_not_appear_in_time_is_refused_by_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    _offer_proxy(tmp_path, monkeypatch, mode)
    folder = tmp_path / "keyring-bus"
    with pytest.raises(SessionBusError, match="xdg-dbus-proxy"):
        with keyring_bus(folder, env={}, ready_s=0.3):
            pass
    assert _record(folder / "proxy-record.json")["cwd"] == str(folder)
    assert not _alive(_record(folder / "proxy-record.json")["pid"])
    assert not (folder / "bus").exists()


def test_a_proxy_that_ignores_the_request_to_stop_is_killed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _offer_proxy(tmp_path, monkeypatch, "stubborn")
    monkeypatch.setattr(session_bus, "PROXY_STOP_S", 0.2)
    folder = tmp_path / "keyring-bus"
    with keyring_bus(folder, env={}):
        pass
    assert not _alive(_record(folder / "proxy-record.json")["pid"])
    assert not (folder / "bus").exists()


# --- US3-S1, US3-S4: the sandbox binds the socket, and nothing else changes ----


def _sandbox_argv(planted: PlantedHost, runner: str, socket: Path | None = None) -> list[str]:
    argv = {"claude": ["claude", "-p"], "codex": ["codex", "exec", "-"],
            ANTIGRAVITY_AGENT: [ANTIGRAVITY_EXECUTABLE, "-p="]}[runner]
    return BwrapBackend(executable=runner)._build_argv(
        AgentInvocation(
            argv=argv,
            prompt="implement the story",
            worktree=planted.worktree,
            env={"PATH": os.environ["PATH"], "HOME": str(planted.home)},
            log=None,
            standards_path=None,
            model_alias="gemini-4-neon",
            session_bus=socket,
        )
    )


@pytest.mark.parametrize("runner", ["claude", "codex", ANTIGRAVITY_AGENT])
def test_the_bus_is_bound_read_only_at_the_users_path_only_when_a_socket_is_handed_over(
    planted: PlantedHost, tmp_path: Path, runner: str
) -> None:
    """US3-S4 for claude and codex, whose argv this story must not change."""
    planted.plant("claude")
    planted.plant("codex")
    without = _sandbox_argv(planted, runner)
    assert SANDBOX_BUS not in without

    socket = tmp_path / "keyring-bus" / "bus"
    socket.parent.mkdir()
    socket.touch()
    bound = _sandbox_argv(planted, runner, socket)
    bind = bound[bound.index(SANDBOX_BUS) - 2 : bound.index(SANDBOX_BUS) + 1]
    assert bind == ["--ro-bind", str(socket), SANDBOX_BUS]
    assert bound.count(SANDBOX_BUS) == 1
    index = bound.index(SANDBOX_BUS) - 2
    assert bound[:index] + bound[index + 3 :] == without
    assert _setenv(bound, "DBUS_SESSION_BUS_ADDRESS") is None


# --- the lifecycle, through the function production calls -----------------------


async def test_the_host_backend_launches_the_agent_alone(
    planted: PlantedHost, tmp_path: Path
) -> None:
    """FR-011: a socket handed to the host launch changes nothing it does."""
    invocation = AgentInvocation(
        argv=[ANTIGRAVITY_EXECUTABLE, "-p="],
        prompt="implement the story",
        worktree=planted.worktree,
        env={"PATH": os.environ["PATH"], "HOME": str(planted.home)},
        log=(tmp_path / "stdout.log").open("wb"),
        standards_path=None,
        model_alias="gemini-4-neon",
        session_bus=tmp_path / "not-a-socket",
    )
    process = await HostAgentBackend(executable=ANTIGRAVITY_EXECUTABLE).launch(invocation)
    process.stdin.close()
    await process.wait()
    launched = last_invocation(planted.worktree)["argv"]
    assert Path(launched[0]).name == ANTIGRAVITY_EXECUTABLE and launched[1:] == invocation.argv[1:]


@pytest.fixture
def factory_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / ".ergane"
    monkeypatch.setenv("ERGANE_ROOT", str(root))
    return root


@pytest.fixture
def node_home(factory_root: Path) -> Path:
    return home_path(factory_root, EPIC, NODE)


@pytest.fixture
def worktree(tmp_path: Path) -> Path:
    path = tmp_path / "worktrees" / EPIC / NODE
    path.mkdir(parents=True)
    return path


@pytest.fixture
def context(worktree: Path, node_home: Path, target_repo: Callable[..., Path]) -> AttemptContext:
    return AttemptContext(
        epic_id=EPIC,
        node_id=NODE,
        attempt=ATTEMPT,
        prompt="You are the implementer persona.\n\n## Scope\n\nImplement US3.\n",
        worktree_path=str(worktree),
        home_path=str(node_home),
        proxy_url="http://litellm.test:4000",
        virtual_key="sk-virtual-275-us3",
        model_alias="gemini-4-neon",
        session_id=SESSION_ID,
        timeout_s=60,
        target_repo=str(target_repo("passing")),
        agent=ANTIGRAVITY_AGENT,
        route="subscription",
    )


def keyring_folder() -> Path:
    return transcript_dir(Path(os.environ["ERGANE_ROOT"]), EPIC, NODE, ATTEMPT) / "keyring-bus"


def _standin_bwrap(planted: PlantedHost, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Replace `bwrap` with the stand-in; returns where its record lands."""
    record = tmp_path / "bwrap-record.json"
    binary = _write_script(planted.bin_dir / "bwrap", BWRAP_SCRIPT)
    monkeypatch.setattr(adapter_module, "BWRAP_BACKEND_BINARY", binary)
    monkeypatch.setenv("STANDIN_BWRAP_RECORD", str(record))
    return record


@pytest.mark.parametrize("outcome", ["completed", "agent-error"])
async def test_a_sandboxed_attempt_holds_the_proxy_for_exactly_the_childs_life(
    planted: PlantedHost,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    factory_root: Path,
    node_home: Path,
    context: AttemptContext,
    worktree: Path,
    outcome: str,
) -> None:
    """US3-S1, US3-S2 and US3-S6: the real bwrap backend, stand-in programs."""
    monkeypatch.setattr(agent_activities, "adapter_for", adapter_for)
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", DECLARED_BUS)
    _offer_proxy(tmp_path, monkeypatch)
    launch = _standin_bwrap(planted, tmp_path, monkeypatch)
    monkeypatch.setenv("PATH", f"{planted.bin_dir}{os.pathsep}{os.environ['PATH']}")
    if outcome == "agent-error":
        write_control(planted.home, events=[{"type": "result", "result": {"status": "ERROR"}}])

    result = await ActivityEnvironment().run(run_agent_attempt, context)

    expected = Termination.COMPLETED if outcome == "completed" else Termination.AGENT_ERROR
    assert result.termination is expected
    assert Path(last_invocation(worktree)["argv"][0]).name == ANTIGRAVITY_EXECUTABLE
    recorded = _record(launch)
    assert recorded["source"] == str(keyring_folder() / "bus")
    assert recorded["is_socket"] is True
    bound = recorded["argv"]
    index = bound.index(SANDBOX_BUS)
    assert bound.count(SANDBOX_BUS) == 1
    assert bound[index - 2 : index + 1] == ["--ro-bind", recorded["source"], SANDBOX_BUS]
    assert index < bound.index("--")  # a mount, not part of the agent's own argv
    _assert_stopped(keyring_folder(), DECLARED_BUS)


async def test_a_proxy_that_cannot_be_started_refuses_the_attempt_before_agy(
    planted: PlantedHost, monkeypatch: pytest.MonkeyPatch, factory_root: Path,
    context: AttemptContext, worktree: Path,
) -> None:
    """US3-S3: `agy` never starts, and the refusal names the proxy."""
    monkeypatch.setattr(agent_activities, "adapter_for", adapter_for)
    monkeypatch.setenv("PATH", str(planted.bin_dir))  # carries no xdg-dbus-proxy

    with pytest.raises(ApplicationError) as refused:
        await ActivityEnvironment().run(run_agent_attempt, context)

    assert refused.value.type == "AGENT_LAUNCH_FAILED"
    assert "xdg-dbus-proxy" in str(refused.value)
    assert not (worktree / ".stub-agy").exists()
    assert not (keyring_folder() / "bus").exists()


async def test_an_attempt_on_the_host_backend_starts_no_proxy(
    planted: PlantedHost, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    context: AttemptContext, worktree: Path
) -> None:
    """US3-S5 (FR-011): the suite's host launch, with a proxy waiting on `PATH`."""
    _offer_proxy(tmp_path, monkeypatch)

    result = await ActivityEnvironment().run(run_agent_attempt, context)

    assert result.termination is Termination.COMPLETED
    assert Path(last_invocation(worktree)["argv"][0]).name == ANTIGRAVITY_EXECUTABLE
    assert not keyring_folder().exists()
    assert not (worktree / "proxy-record.json").exists()  # the proxy's record lands in its cwd
