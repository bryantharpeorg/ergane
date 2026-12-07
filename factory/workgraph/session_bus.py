"""The one bus a sandboxed Antigravity attempt may reach (275-US3, D-089).

`agy` reads its login from the desktop keyring, which is a service on the
user's session bus. That bus carries everything else on the desktop as well,
the user service manager that runs the worker among it, so its socket is never
bound into a sandbox. Each attempt starts its own `xdg-dbus-proxy` instead,
which serves the keyring service alone, and the sandbox binds that proxy's
socket where `agy` looks for the bus.

The proxy is started with the attempt's own folder as its working directory
and is handed the bare socket name. A Unix socket address is at most 108 bytes,
and the absolute path of a socket inside an attempt's archive is longer, so
the real proxy refused it as "Address already in use".
"""

from __future__ import annotations

import contextlib
import os
import subprocess
import time
from collections.abc import Iterator, Mapping
from pathlib import Path

from factory.config import ANTIGRAVITY_BUS_PROXY

#: The desktop keyring, the only bus name the proxy lets through.
SECRETS_SERVICE = "org.freedesktop.secrets"

#: The socket's name inside the attempt's folder, and where `agy` finds the bus.
BUS_SOCKET_NAME = "bus"

#: How long the proxy has to create its socket before the attempt is refused.
PROXY_READY_S = 10.0

#: The proxy's output, kept beside its socket for whoever reads the attempt.
PROXY_LOG_NAME = "proxy.log"

_POLL_S = 0.05
_STOP_S = 5.0

_UNIX_PATH = "unix:path="


class SessionBusError(RuntimeError):
    """The keyring's bus could not be provided to an attempt."""


def host_bus_address(env: Mapping[str, str]) -> str:
    """The host's session bus, as the proxy is told to serve it.

    The address is the one the session declares. A `DBUS_SESSION_BUS_ADDRESS`
    that names a Unix path is taken as it stands; anything else, including no
    variable at all, is the bus the user's session keeps by convention."""
    declared = env.get("DBUS_SESSION_BUS_ADDRESS", "")
    if declared.startswith(_UNIX_PATH):
        return declared
    return f"{_UNIX_PATH}/run/user/{os.getuid()}/bus"


def sandbox_bus_path() -> str:
    """Where the sandbox sees the bus, which is where it looks for one."""
    return f"/run/user/{os.getuid()}/bus"


def proxy_argv(executable: str, host_address: str) -> list[str]:
    """The proxy's whole command: the host's bus, served for the keyring only."""
    return [executable, host_address, BUS_SOCKET_NAME, "--filter", f"--talk={SECRETS_SERVICE}"]


def _stop(proxy: subprocess.Popen[bytes]) -> None:
    """End the proxy, waiting briefly for it to leave before it is made to."""
    proxy.terminate()
    try:
        proxy.wait(timeout=_STOP_S)
    except subprocess.TimeoutExpired:
        proxy.kill()
        proxy.wait()


@contextlib.contextmanager
def keyring_bus(
    folder: Path,
    *,
    env: Mapping[str, str],
    executable: str = ANTIGRAVITY_BUS_PROXY,
    ready_s: float = PROXY_READY_S,
) -> Iterator[Path]:
    """Run one attempt's keyring proxy, and yield the socket it serves.

    The proxy lives exactly as long as the `with` block, however the block
    ends. On the way out it is stopped and its socket file is removed.

    Two failures are named after the proxy, since it is what is missing: no
    executable to start, or no socket within `ready_s`. A proxy that made no
    socket is stopped before the failure is raised, so nothing outlives the
    attempt that could not use it.
    """
    folder.mkdir(parents=True, exist_ok=True)
    socket = folder / BUS_SOCKET_NAME
    try:
        with (folder / PROXY_LOG_NAME).open("ab") as log:
            proxy = subprocess.Popen(
                proxy_argv(executable, host_bus_address(env)),
                cwd=folder,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=log,
            )
    except OSError as error:
        raise SessionBusError(
            f"could not start '{executable}' for the keyring's bus: {error}"
        ) from error
    try:
        deadline = time.monotonic() + ready_s
        while not socket.exists():
            if time.monotonic() >= deadline:
                raise SessionBusError(
                    f"'{executable}' did not create its socket within {ready_s} seconds"
                )
            time.sleep(_POLL_S)
        yield socket
    finally:
        # Also the stop before a refusal: the socket that never came ends
        # here like any other exit, with the proxy dead and nothing left.
        _stop(proxy)
        with contextlib.suppress(OSError):
            socket.unlink()
