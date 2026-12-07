"""Antigravity limits and version reads for worker readiness (275-US5, D-089).

A builder on the `antigravity` runner depends on the worker host's own `agy`
login, which Ergane never reads, copies or refreshes. Readiness confirms it the
only way that spends no model turn: `agy usage --output-format json`. Each
Gemini bucket answers with the fraction it has left and when it resets. An
`agy` that is not installed, too old or logged out answers something else, and
every such answer becomes a refusal that says what kind of answer it was.

A refusal never quotes what `agy` printed. Its text belongs to a binary that
holds a login, and a readiness receipt discards any reason that looks like it
carries a secret. A refusal that quoted "token expired" would reach the
operator as redacted, without the advice it exists to give. So each one names
the shape of the wrong answer, and says what the operator should do.

Nothing here decides what an attempt does. The lease (275-US4) and the builder
check in `worker_readiness` read these results and act on them.
"""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass

from factory.config import ANTIGRAVITY_EXECUTABLE

#: The first `agy` that ran headless to `SUCCESS` on the worker host (D-089).
MINIMUM_AGY_VERSION = (1, 5, 25)

#: What an operator does about every refusal here. `agy` keeps no login file;
#: it reads the desktop keyring, which a worker process cannot unlock.
LOGIN_ADVICE = "run `agy` once interactively on the worker host to log in"

_VERSION_RE = re.compile(r"(\d+)\.(\d+)\.(\d+)")


@dataclass(frozen=True)
class LimitBucket:
    """One window of Gemini use, as `agy usage` reports it."""

    id: str = ""
    window: str = ""
    remaining_fraction: float = 0.0
    reset_time: str = ""


@dataclass(frozen=True)
class AntigravityLimits:
    """The Gemini buckets, or empty with the refusal that says why."""

    buckets: tuple[LimitBucket, ...] = ()
    refusal: str = ""


def _refusal(seen: str) -> AntigravityLimits:
    return AntigravityLimits(refusal=f"agy usage {seen}; {LOGIN_ADVICE}")


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _fraction(value: object) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return 0.0


def parse_antigravity_limits(text: str) -> AntigravityLimits:
    """Read one `agy usage` envelope. Anything but a `SUCCESS` is a refusal."""
    try:
        envelope = json.loads(text)
    except ValueError:
        return _refusal("printed no JSON")
    if not isinstance(envelope, dict):
        return _refusal("printed no JSON object")
    status = envelope.get("status")
    if status != "SUCCESS":
        return _refusal(f"reported status {status!r}")
    groups = ((envelope.get("command") or {}).get("data") or {}).get("groups")
    if not isinstance(groups, list):
        return _refusal("printed no command.data.groups")
    buckets: list[LimitBucket] = []
    for group in groups:
        entries = group.get("buckets") if isinstance(group, dict) else None
        for entry in entries if isinstance(entries, list) else ():
            if not isinstance(entry, dict):
                continue
            bucket_id = entry.get("id")
            if not isinstance(bucket_id, str) or not bucket_id.startswith("gemini-"):
                continue
            buckets.append(
                LimitBucket(
                    id=bucket_id,
                    window=_text(entry.get("window")),
                    # A fraction that is not a number reads as nothing left, so
                    # an unreadable bucket can never admit an attempt.
                    remaining_fraction=_fraction(entry.get("remaining_fraction")),
                    reset_time=_text(entry.get("reset_time")),
                )
            )
    return AntigravityLimits(buckets=tuple(buckets))


def read_antigravity_limits(
    executable: str = ANTIGRAVITY_EXECUTABLE,
    timeout_s: float = 30.0,
) -> AntigravityLimits:
    """Ask the worker host's `agy` what is left of each Gemini bucket."""
    argv = [executable, "usage", "--output-format", "json"]
    try:
        completed = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=timeout_s,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return _refusal(f"gave no answer within {timeout_s:g} seconds")
    except OSError as error:
        return _refusal(f"could not start {executable}: {error.strerror or error}")
    if completed.returncode != 0:
        return _refusal(f"exited {completed.returncode}")
    return parse_antigravity_limits(completed.stdout)


def used_up_bucket(limits: AntigravityLimits) -> LimitBucket | None:
    """Return the first Gemini bucket with nothing left, if there is one."""
    for bucket in limits.buckets:
        if bucket.remaining_fraction <= 0:
            return bucket
    return None


def read_agy_version(
    executable: str = ANTIGRAVITY_EXECUTABLE,
    timeout_s: float = 30.0,
) -> tuple[int, ...] | None:
    """Parse the first `N.N.N` that `agy --version` prints, or `None`."""
    try:
        completed = subprocess.run(
            [executable, "--version"],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=timeout_s,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    match = _VERSION_RE.search(completed.stdout)
    if match is None:
        return None
    return tuple(int(part) for part in match.groups())
