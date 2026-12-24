"""Whether a running attempt is visibly doing anything.

The agent activity beats for as long as the agent's process exists, so a beat
says nothing about work: on 2026-09-07 an agent blocked on a dead network read as
running and healthy until somebody looked. What told it apart was CPU time. It
used 0.87% of a core for 36 minutes, where its healthy sibling used 3.7%. Log size
alone does not tell them apart, because a healthy agent can print nothing for a
long time.

So about once a minute this reads three things that move when an agent works: the
attempt's archived output, the CLI's session files, and the CPU time of every
process under the agent. It draws no conclusion and ends nothing. It says when
one of them last moved, and an operator decides.
"""

from __future__ import annotations

import asyncio
import os
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

#: How often a reading is taken. The CPU share below is measured over it.
PROGRESS_INTERVAL_S = 60.0

#: How long nothing has to move before `ergane build status` says so.
INERT_SHOWN_AFTER_S = 15 * 60

#: How long nothing has to move before the operator is told, once per attempt.
INERT_NOTICE_AFTER_S = 30 * 60

#: The share of one core that counts as work. It lies between the two measured
#: shares above, because an idle CLI's own timers use a little CPU for ever.
_WORKING_CPU_SHARE = 0.02


@dataclass(frozen=True)
class AttemptProgress:
    """When an attempt last moved, as of its newest reading.

    It rides the heartbeat as a second detail beside the spend snapshot, so a
    reader that knows only the first is unchanged.
    """

    last_progress_at: str
    observed_at: str

    def quiet_s(self) -> int:
        """How long nothing had moved when the reading was taken."""
        try:
            quiet = datetime.fromisoformat(self.observed_at) - datetime.fromisoformat(
                self.last_progress_at
            )
        except (TypeError, ValueError):
            return 0
        return max(0, int(quiet.total_seconds()))


class ProgressWatch:
    """Compares one reading of an attempt with the reading before it."""

    def __init__(self, pid: int, files: Callable[[], Iterable[Path]]) -> None:
        self._pid = pid
        self._files = files
        self._marks: list[tuple[str, int, int]] | None = None
        self._cpu: tuple[float, float] | None = None
        self._progress: AttemptProgress | None = None
        self._pending: asyncio.Future[AttemptProgress | None] | None = None
        self._next = time.monotonic() + PROGRESS_INTERVAL_S

    def latest(self) -> AttemptProgress | None:
        """The newest finished reading, starting the next one when it is due.

        It never waits: a reading runs in a thread, and one that hangs on a dead
        file system costs readings and never a beat.
        """
        if self._pending is not None and self._pending.done():
            self._pending = None
        if self._pending is None and time.monotonic() >= self._next:
            self._next = time.monotonic() + PROGRESS_INTERVAL_S
            self._pending = asyncio.ensure_future(asyncio.to_thread(self.read))
        return self._progress

    def read(self) -> AttemptProgress | None:
        """Take one reading. What cannot be read counts as nothing having moved."""
        now = datetime.now(timezone.utc).isoformat()
        moved = self._progress is None
        try:
            marks = _file_marks(self._files())
        except (OSError, ValueError):
            marks = self._marks
        moved = moved or marks != self._marks
        self._marks = marks

        clock = time.monotonic()
        cpu = _cpu_seconds(self._pid)
        if cpu is not None:
            if self._cpu is not None:
                used, since = self._cpu
                moved = moved or cpu - used >= _WORKING_CPU_SHARE * (clock - since)
            self._cpu = (cpu, clock)

        last = now if moved or self._progress is None else self._progress.last_progress_at
        self._progress = AttemptProgress(last_progress_at=last, observed_at=now)
        return self._progress


def _file_marks(files: Iterable[Path]) -> list[tuple[str, int, int]]:
    marks = []
    for path in files:
        try:
            stat = path.stat()
        except OSError:
            continue
        marks.append((str(path), stat.st_size, stat.st_mtime_ns))
    return sorted(marks)


def _cpu_seconds(pid: int) -> float | None:
    """CPU time of a process and everything under it, or None where unreadable.

    Found by parent and not by process group: an agent's tools may start sessions
    of their own, and the sandbox's processes are ordinary children seen from
    here. The time of children that have ended is in their parent's own figures,
    so a tree that starts many short commands still adds up.
    """
    children: dict[int, list[int]] = {}
    ticks: dict[int, int] = {}
    try:
        entries = os.listdir("/proc")
    except OSError:
        return None
    for entry in entries:
        if not entry.isdigit():
            continue
        try:
            with open(f"/proc/{entry}/stat", encoding="utf-8", errors="replace") as stat:
                # The name is in parentheses and may contain any character.
                fields = stat.read().rpartition(")")[2].split()
            parent = int(fields[1])
            spent = sum(int(value) for value in fields[11:15])
        except (OSError, ValueError, IndexError):
            continue
        children.setdefault(parent, []).append(int(entry))
        ticks[int(entry)] = spent
    if pid not in ticks:
        return None
    total, queue = 0, [pid]
    while queue:
        current = queue.pop()
        total += ticks.get(current, 0)
        queue.extend(children.get(current, ()))
    return total / os.sysconf("SC_CLK_TCK")
