"""What a test may ask about one process it started itself, by pid.

A process can go away between any two looks at it, so both questions here are
asked in one step. Neither scans the host: a test names the pid its own run
recorded.
"""

from __future__ import annotations

import asyncio
from pathlib import Path


def process_is_gone(pid: int) -> bool:
    """Whether `pid` has stopped running: reaped, or dead and waiting to be.

    One read of `/proc/<pid>/stat`, never a look and then a read. A process
    reaped before the open is a `FileNotFoundError`; one reaped between the open
    and the read is a `ProcessLookupError`. Both mean it is gone.
    """
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace")
    except (FileNotFoundError, ProcessLookupError):
        return True
    # The command name is in parentheses and may itself contain one.
    return stat.rpartition(")")[2].split()[0] in ("Z", "X")


async def recorded_pid(path: Path, *, timeout_s: float = 20.0) -> int:
    """The pid a scripted child writes to `path`, once it has been written.

    `write_text` creates the file before it fills it, so a file that merely
    exists can still be empty.
    """
    async with asyncio.timeout(timeout_s):
        while not (path.exists() and path.read_text(encoding="utf-8")):
            await asyncio.sleep(0.01)
    return int(path.read_text(encoding="utf-8"))
