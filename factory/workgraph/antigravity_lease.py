"""The worker host's one Antigravity lease (275-US4, D-089).

An Antigravity attempt runs on the worker host's own Google login, and one
Google account must never run two unattended sessions at once (D-089). So each
host holds one lease, and an attempt may start only while it holds that lease.
The lease lives in the state home, outside every worktree and every deployment,
because two epics dispatched by two workers on one host have to see the same
answer.

Admission also asks what is left of each Gemini bucket, and takes no lease while
a bucket is used up: a used-up limit costs a wait, not an attempt. The limits
reader is handed in, so a test can answer from a recorded envelope and no code
path here starts `agy` by name.

A lease expires on its own. One left behind by a worker that died is replaced
after its expiry, and the holder it replaced is appended to a journal, so a
session that outlived its attempt can still be found.

Nothing here decides what a running attempt does. `workflow.py` admits the
lease before an attempt is charged, waits on a busy or used-up answer without
charging one, and releases the lease when the attempt ends.
"""

from __future__ import annotations

import asyncio
import json
import os
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from factory.locking import LockUnavailable, exclusive_lock
from factory.registry import resolve_state_home
from factory.supervision.antigravity import (
    AntigravityLimits,
    read_antigravity_limits,
    used_up_bucket,
)
from temporalio import activity

#: A lease outlives no builder: the longest builder timeout is 14400 seconds.
ANTIGRAVITY_LEASE_EXPIRY_S = 6 * 3600
#: The longest a used-up limit is waited for before the limits are read again.
ANTIGRAVITY_LIMIT_WAIT_MAX_S = 6 * 3600
#: How long a used-up limit whose reset time does not read as a timestamp is
#: waited for, before the limits are read again.
ANTIGRAVITY_LIMIT_WAIT_UNPARSED_S = 3600.0
#: The patch marker an epic consults before it takes the lease. Only an
#: Antigravity persona reaches it, so every history recorded before this story
#: replays exactly as it ran.
ANTIGRAVITY_LEASE_PATCH = "antigravity-lease-v1"

#: How long an admission told to wait asks again (D-089).
BUSY_RETRY_S = 1.0
#: A release may wait this long for a concurrent admission to let go of the lock.
_RELEASE_LOCK_WAIT_S = 5.0

_ACTIVE_NAME = "active-lease.json"
_JOURNAL_NAME = "lease-journal.jsonl"


@dataclass
class AntigravityLeaseInput:
    """What an admission is asked for."""

    epic_id: str = ""
    node_id: str = ""


@dataclass
class AntigravityLease:
    """The host's lease, held by one attempt from admission to release."""

    lease_id: str = ""
    epic_id: str = ""
    node_id: str = ""
    expires_at: str = ""


@dataclass
class AntigravityAdmission:
    """One admission's answer: a lease, a wait, or a refusal.

    A lease is granted, or the host is busy, or a Gemini bucket is used up and
    `limit_reset_time` says when to ask again. Exactly one answer is set.
    """

    lease: AntigravityLease | None = None
    busy_retry_after_s: float = 0.0
    limit_bucket: str = ""
    limit_reset_time: str = ""
    refusal: str = ""


def lease_root() -> Path:
    """The one directory on this host that holds the lease."""
    return resolve_state_home() / "antigravity" / "lease"


def _busy() -> AntigravityAdmission:
    return AntigravityAdmission(busy_retry_after_s=BUSY_RETRY_S)


def _read_active(root: Path) -> AntigravityLease | None:
    """The stored lease, or `None` when there is none an attempt can still hold.

    A file that cannot be read as a lease with an expiry is treated as expired:
    it names no holder that is known to be using the account, and replacing it
    is what an expired lease gets anyway.
    """
    try:
        lease = AntigravityLease(**json.loads((root / _ACTIVE_NAME).read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError, KeyError):
        return None
    return lease


def _write_active(root: Path, lease: AntigravityLease) -> None:
    """Store the lease so a reader sees either the old file or the new one."""
    temporary = root / f".{_ACTIVE_NAME}.{lease.lease_id}.tmp"
    temporary.write_text(json.dumps(asdict(lease)), encoding="utf-8")
    os.replace(temporary, root / _ACTIVE_NAME)


def admit(
    request: AntigravityLeaseInput,
    *,
    now: datetime,
    read_limits: Callable[[], AntigravityLimits],
) -> AntigravityAdmission:
    """Take the host's lease for one attempt, or say why this is not the moment."""
    root = lease_root()
    try:
        with exclusive_lock(root / "transaction", timeout_s=0):
            held = _read_active(root)
            if held is not None and datetime.fromisoformat(held.expires_at) > now:
                return _busy()
            limits = read_limits()
            if limits.refusal:
                return AntigravityAdmission(refusal=limits.refusal)
            used_up = used_up_bucket(limits)
            if used_up is not None:
                return AntigravityAdmission(
                    limit_bucket=used_up.id, limit_reset_time=used_up.reset_time,
                )
            granted = AntigravityLease(
                lease_id=uuid.uuid4().hex,
                epic_id=request.epic_id,
                node_id=request.node_id,
                expires_at=(now + timedelta(seconds=ANTIGRAVITY_LEASE_EXPIRY_S)).isoformat(),
            )
            _write_active(root, granted)
            if held is not None:
                _journal(root, held, now)
            return AntigravityAdmission(lease=granted)
    except LockUnavailable:
        return _busy()


def _journal(root: Path, replaced: AntigravityLease, now: datetime) -> None:
    with (root / _JOURNAL_NAME).open("a", encoding="utf-8") as journal:
        journal.write(json.dumps({**asdict(replaced), "replaced_at": now.isoformat()}) + "\n")


def release(lease: AntigravityLease) -> None:
    """Give up the lease, unless another attempt has already replaced it."""
    if not lease.lease_id:
        return
    root = lease_root()
    with exclusive_lock(root / "transaction", timeout_s=_RELEASE_LOCK_WAIT_S):
        held = _read_active(root)
        if held is not None and held.lease_id == lease.lease_id:
            (root / _ACTIVE_NAME).unlink()


@activity.defn(name="admit_antigravity_lease")
async def admit_antigravity_lease(request: AntigravityLeaseInput) -> AntigravityAdmission:
    """Run one admission on the worker host."""
    return await asyncio.to_thread(
        admit,
        request,
        now=datetime.now(timezone.utc),
        read_limits=read_antigravity_limits,
    )


@activity.defn(name="release_antigravity_lease")
async def release_antigravity_lease(lease: AntigravityLease) -> None:
    """Give up the lease an admission granted."""
    await asyncio.to_thread(release, lease)
