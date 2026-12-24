"""Keep everything a sandbox runs off Temporal's two TCP ports (D-136).

Temporal asks no caller who it is, and a sandbox shares the host's network because
the agent needs its model and a gate needs its packages. So a builder, or a test it
wrote, could signal, terminate or reset any factory workflow by opening a connection.

Landlock, the kernel's own way for a process to give up access, refuses a connection
by port number. It needs no root, and everything a process starts inherits it. The
sandbox is therefore started by a small program, this file run as a script, which
gives up the two ports and then becomes `bwrap` in the same process: the process id,
the open files and the exit status are the ones the caller would have had anyway.

It stops Temporal's clients, not a process that sets out to get round it. A login on
Temporal is what would do that.

It is never a reason not to launch. Where the kernel has no such rules the sandbox
starts as it did before, and the log and the readiness check both say so.

As a script it imports the standard library only: it runs without site packages, and
with the agent's worktree as its working directory.
"""

from __future__ import annotations

import ctypes
import logging
import os
import signal
import sys
from collections.abc import Sequence
from typing import Any

#: Where Temporal's development server answers its clients and shows its web page. A
#: Temporal declared on other ports is not covered.
TEMPORAL_PORTS = (7233, 8233)

#: Landlock's system calls, by the numbers x86-64 and arm64 share, and the constants
#: used here from <linux/landlock.h>.
_CREATE_RULESET, _ADD_RULE, _RESTRICT_SELF = 444, 445, 446
_ASK_VERSION = 1
_RULE_NET_PORT = 2
_ACCESS_NET_CONNECT_TCP = 2
#: The first version with network rules, in Linux 6.7.
_FIRST_WITH_PORTS = 4
#: From <linux/prctl.h>. Landlock requires it, and bwrap sets it on itself anyway.
_PR_SET_NO_NEW_PRIVS = 38

logger = logging.getLogger(__name__)


class _Ruleset(ctypes.Structure):
    _fields_ = [("filesystem", ctypes.c_uint64), ("network", ctypes.c_uint64)]


class _PortRule(ctypes.Structure):
    _fields_ = [("allowed", ctypes.c_uint64), ("port", ctypes.c_uint64)]


_libc = ctypes.CDLL(None, use_errno=True)
_libc.syscall.restype = ctypes.c_long


def _landlock(call: int, *arguments: Any) -> int:
    result = _libc.syscall(call, *arguments)
    if result < 0:
        raise OSError(ctypes.get_errno(), "Landlock refused")
    return result


def port_block_missing() -> str | None:
    """Why sandboxes on this host can reach Temporal, or None when they cannot."""
    try:
        version = _landlock(_CREATE_RULESET, None, ctypes.c_size_t(0), _ASK_VERSION)
    except OSError as error:
        return f"Landlock is missing from this kernel or turned off (errno={error.errno})"
    if version < _FIRST_WITH_PORTS:
        return (
            f"this kernel's Landlock is version {version}, and refusing a port needs "
            f"version {_FIRST_WITH_PORTS}, which came with Linux 6.7"
        )
    return None


def _open_to_a_sandbox(reason: str) -> str:
    ports = " and ".join(map(str, TEMPORAL_PORTS))
    return (
        f"a sandbox on this host can reach Temporal on ports {ports}, so what runs in "
        f"it can signal or stop any factory workflow: {reason}"
    )


def port_block_notice() -> str:
    """What the readiness check says about this host, or nothing when all is well."""
    reason = port_block_missing()
    return _open_to_a_sandbox(reason) if reason else ""


def without_temporal(argv: Sequence[str]) -> list[str]:
    """The command that runs `argv` with Temporal's ports refused to all it starts."""
    notice = port_block_notice()
    if notice:
        logger.warning("SANDBOX_PORTS_OPEN: %s", notice)
        return list(argv)
    if not os.access(argv[0], os.X_OK):
        # The caller's own spawn has to be what fails, because that is what it
        # reports as a command that never started.
        return list(argv)
    # Isolated and without site: neither the environment nor the working directory,
    # which an agent can write, chooses any code this runs.
    return [sys.executable, "-I", "-S", os.path.abspath(__file__), *argv]


def _refuse_ports() -> None:
    """Give up connecting to Temporal's ports, for this process and all it starts."""
    rules = _Ruleset(network=_ACCESS_NET_CONNECT_TCP)
    ruleset = _landlock(
        _CREATE_RULESET, ctypes.byref(rules), ctypes.c_size_t(ctypes.sizeof(rules)), 0
    )
    try:
        # A ruleset refuses what no rule allows, and a rule names one port.
        rule = _PortRule(allowed=_ACCESS_NET_CONNECT_TCP)
        reference = ctypes.byref(rule)
        for port in range(65536):
            if port not in TEMPORAL_PORTS:
                rule.port = port
                _landlock(_ADD_RULE, ruleset, _RULE_NET_PORT, reference, 0)
        if _libc.prctl(_PR_SET_NO_NEW_PRIVS, *map(ctypes.c_ulong, (1, 0, 0, 0))):
            raise OSError(ctypes.get_errno(), "no_new_privs refused")
        _landlock(_RESTRICT_SELF, ruleset, 0)
    finally:
        os.close(ruleset)


def _main(argv: Sequence[str]) -> None:
    """Refuse the ports, then become `argv` with nothing else about it changed."""
    try:
        _refuse_ports()
    except OSError as error:
        notice = _open_to_a_sandbox(f"the kernel refused the block (errno={error.errno})")
        print(f"SANDBOX_PORTS_OPEN: {notice}", file=sys.stderr, flush=True)
    # Python ignores these two, and an ignored signal stays ignored in what follows.
    for ignored in (signal.SIGPIPE, signal.SIGXFSZ):
        signal.signal(ignored, signal.SIG_DFL)
    # The environment as it was given: Python adds a locale to its own copy.
    with open("/proc/self/environ", "rb") as given:
        entries = [entry.partition(b"=") for entry in given.read().split(b"\0")]
    os.execve(argv[0], list(argv), {name: value for name, _, value in entries if name})


if __name__ == "__main__":
    _main(sys.argv[1:])
