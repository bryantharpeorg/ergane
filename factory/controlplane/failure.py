"""How a failed check tells an operator what went wrong, in one line."""

from __future__ import annotations


def describe_failure(exc: BaseException) -> str:
    """`Type: message`, with the message taken from the cause when `exc` has none.

    A transport library wraps the error it caught, and the wrapper is often
    empty, or only a label with nothing after its colon (`httpx.ConnectError: `).
    What went wrong is then further down the chain — or nowhere, and saying so
    beats a report that stops at a colon.
    """
    label = type(exc).__name__
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        message = str(current).strip()
        if message and not message.endswith(":"):
            return f"{label}: {message}"
        if current is exc and message:
            label = f"{label}: {message.rstrip(':').rstrip()}"
        current = current.__cause__ or (
            None if current.__suppress_context__ else current.__context__
        )
    return f"{label}: no detail given"
