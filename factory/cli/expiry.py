"""How much of a deadline is left, for every listing that prints one.

An instant alone can only be read against a clock, and the reader who most needs
it often has none: on 2026-08-30 an operator session read `expires
2026-08-30T22:51:10Z`, took sixty minutes for three, and pressed RETRY on an
escalation that had already expired. Two stories were killed for it.

Pure, with the clock passed in, so a renderer that calls this still reads none.
"""

from __future__ import annotations

from datetime import datetime


def seconds_left(expires_at: str, now: datetime) -> int | None:
    """Whole seconds until `expires_at`, negative once it has passed.

    `None` for a value that is not an instant, or that names no time zone:
    comparing one by guessing its zone would be hours wrong and look measured.
    """
    try:
        expiry = datetime.fromisoformat(expires_at)
    except (TypeError, ValueError):
        return None
    if expiry.tzinfo is None:
        return None
    return int((expiry - now).total_seconds())


def expiry_phrase(expires_at: str, now: datetime) -> str:
    """`2026-08-30T22:51:10Z (in 59m)`, or `(passed 4m ago)`, or the bare value."""
    left = seconds_left(expires_at, now)
    if left is None:
        return expires_at
    if left > 0:
        return f"{expires_at} (in {_span(left)})"
    return f"{expires_at} (passed {_span(-left)} ago)"


def _span(seconds: int) -> str:
    """The two largest units, rounded down: a window is never overstated."""
    minutes, _ = divmod(seconds, 60)
    hours, minutes_over = divmod(minutes, 60)
    days, hours_over = divmod(hours, 24)
    if days:
        return f"{days}d{hours_over:02d}h"
    if hours:
        return f"{hours}h{minutes_over:02d}m"
    if minutes:
        return f"{minutes}m"
    return f"{seconds}s"
