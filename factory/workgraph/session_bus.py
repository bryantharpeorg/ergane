"""The desktop keyring's bus, and nothing else on it (275-US3, D-089).

`agy` reads its login from the desktop keyring, which is a service on the
user's session bus — the same bus that carries the user service manager running
this worker. A sandbox bound to that bus could reach all of it, so a sandboxed
Antigravity attempt gets a bus of its own instead: `xdg-dbus-proxy` listens on
one socket, forwards `org.freedesktop.secrets` to the host bus and answers
nothing else. The socket is bound read-only into the sandbox at the path a
desktop session's bus has, which is where `agy` looks.

The proxy lives exactly as long as the body of `keyring_bus`, however that body
ends. The socket is created under its bare name in the attempt's own folder,
with that folder as the working directory: a unix socket path is limited to
108 bytes, and an absolute path under a long archive folder is longer.

No bus, keyring or proxy is reached by a test. The live proof is the
qualification run after deploy.
"""

from __future__ import annotations

import contextlib
import os
import subprocess
import time
from collections.abc import Iterator, Mapping
from pathlib import Path

from factory.config import ANTIGRAVITY_BUS_PROXY

#: The keyring's well-known name: the only service the proxy lets through.
SECRETS_SERVICE = "org.freedesktop.secrets"
#: The socket's name, bare, inside the attempt's own folder (see the module).
BUS_SOCKET_NAME = "bus"
#: How long the proxy has to create its socket before the attempt is refused.
PROXY_READY_S = 10.0
#: How long a proxy told to stop has to stop before it is killed.
PROXY_STOP_S = 5.0
_POLL_S = 0.05


class SessionBusError(RuntimeError):
    """The keyring's bus could not be given to an attempt."""


def host_bus_address(env: Mapping[str, str]) -> str:
    """Where the host's session bus is: the declared address, or the user's own.

    `DBUS_SESSION_BUS_ADDRESS` is honoured only when it names a file, which is
    the one kind of address the proxy is started with.
    """
    declared = env.get("DBUS_SESSION_BUS_ADDRESS", "")
    if declared.startswith("unix:path="):
        return declared
    return f"unix:path={sandbox_bus_path()}"


def sandbox_bus_path() -> str:
    """Where the sandbox sees the bus: the path a desktop session gives its user."""
    return f"/run/user/{os.getuid()}/bus"


def proxy_argv(executable: str, host_address: str) -> list[str]:
    """The one way the proxy is started: the host bus, a socket, one service."""
    return [executable, host_address, BUS_SOCKET_NAME, "--filter", f"--talk={SECRETS_SERVICE}"]


@contextlib.contextmanager
def keyring_bus(
    folder: Path,
    *,
    env: Mapping[str, str],
    executable: str = ANTIGRAVITY_BUS_PROXY,
    ready_s: float = PROXY_READY_S,
) -> Iterator[Path]:
    """Yield the socket of an attempt's own bus, and stop the proxy afterwards.

    `folder` is the attempt's own. The proxy is started in it and finds the
    executable on the path of the process starting it. A proxy that cannot be
    started, or that does not create its socket within `ready_s` seconds, is
    refused by name: the caller has not started its agent yet and must not.
    """
    folder.mkdir(parents=True, exist_ok=True)
    socket = folder / BUS_SOCKET_NAME
    try:
        with (folder / "proxy.log").open("ab") as log:
            proxy = subprocess.Popen(
                proxy_argv(executable, host_bus_address(env)),
                cwd=folder,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
    except FileNotFoundError as error:
        raise SessionBusError(
            f"cannot start xdg-dbus-proxy for the desktop keyring: {error}"
        ) from error

    try:
        deadline = time.monotonic() + ready_s
        while not socket.exists():
            if time.monotonic() >= deadline:
                raise SessionBusError(
                    f"xdg-dbus-proxy did not create the keyring's bus socket within "
                    f"{ready_s:g} seconds"
                )
            time.sleep(_POLL_S)
        yield socket
    finally:
        _stop(proxy, socket)


def _stop(proxy: subprocess.Popen[bytes], socket: Path) -> None:
    """End the proxy, however long it takes to notice, and take its socket with it."""
    proxy.terminate()
    try:
        proxy.wait(timeout=PROXY_STOP_S)
    except subprocess.TimeoutExpired:
        proxy.kill()
        proxy.wait()
    socket.unlink(missing_ok=True)
