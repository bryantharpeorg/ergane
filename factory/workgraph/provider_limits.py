"""What a builder's own CLI records when its provider refuses for a limit.

A provider that has had enough of an account answers 429, and the CLI then exits
non-zero, exactly as it does for a story it could not finish. The sentence it
prints changes with the release, the plan and the time zone, and an agent can
quote it, so no sentence is matched here. Both CLIs also write the refusal into
their session file as data. Measured on 2026-12-24 against a local stand-in for
the provider, with Claude Code 2.1.358 and Codex 0.160.0:

- Claude Code ends its session transcript with an assistant entry it wrote
  itself: `isApiErrorMessage`, `apiErrorStatus` 429, model `<synthetic>`. When
  the account's usage window is spent, `quotaLimits` says `rejected` and when the
  window resets.
  A reply cut off at the output size it was given, after the CLI has asked for
  the rest and been cut off again, ends the same way with `error`
  `max_output_tokens`. That is no refusal, and `claude_output_limit` reads it.
- Codex closes its rollout's turn with an `error` whose `codex_error_info` is
  `usage_limit_exceeded` when the account's window is spent, and otherwise an
  object that carries the HTTP status. The last `token_count` before it says how
  much of each window is used and when it resets.

The agent can write its own session files, so what they say is data to be
checked: a record of an unexpected shape is read as no limit at all.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

#: The model name Claude Code gives an entry no model wrote.
_CLAUDE_SYNTHETIC_MODEL = "<synthetic>"

_TOO_MANY_REQUESTS = 429

#: The kind Claude Code gives an ending on a reply that outgrew its setting.
_OUTPUT_CUT_OFF = "max_output_tokens"


@dataclass(frozen=True)
class ProviderLimit:
    """An attempt that ended because the provider refused it for a limit."""

    #: The CLI's own sentence, for the operator and for no decision.
    line: str
    #: Whether a model answered at least once before the refusal.
    answered: bool
    #: Whether the account's own usage window is spent, so that the same request
    #: works once the window resets. A plain 429 is no such claim.
    window_spent: bool = False
    #: When it resets, as an ISO time, or `""` where the CLI recorded no time.
    resets_at: str = ""


def claude_limit(transcript: Path) -> ProviderLimit | None:
    """The limit that ended a Claude Code session, or None."""
    last, answered = _claude_ending(transcript)
    if last.get("apiErrorStatus") != _TOO_MANY_REQUESTS:
        return None
    window = _mapping(last.get("quotaLimits"))
    window_spent = window.get("status") == "rejected"
    return ProviderLimit(
        line=_claude_text(last),
        answered=answered,
        window_spent=window_spent,
        resets_at=_iso_time(window.get("resetsAt")) if window_spent else "",
    )


def claude_output_limit(transcript: Path) -> str:
    """The CLI's sentence when a reply longer than its setting ended the session."""
    last, _ = _claude_ending(transcript)
    return _claude_text(last) if last.get("error") == _OUTPUT_CUT_OFF else ""


def _claude_ending(transcript: Path) -> tuple[dict[str, Any], bool]:
    """The error entry the CLI closed the session with, and whether a model answered.

    The entry is empty when the session's last word was not the CLI's own error.
    """
    answered = False
    last: dict[str, Any] = {}
    for record in _records(transcript, containing=b'"assistant"'):
        if record.get("type") != "assistant" or record.get("isSidechain") is True:
            continue
        last = record
        if (
            record.get("isApiErrorMessage") is not True
            and _mapping(record.get("message")).get("model") != _CLAUDE_SYNTHETIC_MODEL
        ):
            answered = True
    return (last if last.get("isApiErrorMessage") is True else {}), answered


def _claude_text(record: dict[str, Any]) -> str:
    content = _mapping(record.get("message")).get("content")
    texts = [
        block["text"]
        for block in (content if isinstance(content, list) else [])
        if isinstance(block, dict) and isinstance(block.get("text"), str)
    ]
    return " ".join(" ".join(texts).split())


def codex_limit(rollout: Path, *, answered: bool) -> ProviderLimit | None:
    """The limit that ended a Codex thread, or None.

    `answered` is the caller's, because it already decodes the event stream that
    shows what the agent did.
    """
    error: dict[str, Any] = {}
    windows: dict[str, Any] = {}
    for record in _records(rollout, containing=b'"event_msg"'):
        payload = _mapping(record.get("payload"))
        if payload.get("type") == "task_complete":
            error = _mapping(payload.get("error"))
        elif payload.get("type") == "token_count":
            windows = _mapping(payload.get("rate_limits"))
    info = error.get("codex_error_info")
    window_spent = isinstance(info, str) and info.startswith("usage_limit")
    refused = window_spent or any(
        _mapping(detail).get("http_status_code") == _TOO_MANY_REQUESTS
        for detail in _mapping(info).values()
    )
    if not refused:
        return None
    resets = [
        window["resets_at"]
        for window in map(_mapping, (windows.get("primary"), windows.get("secondary")))
        if _is_number(window.get("used_percent"))
        and window["used_percent"] >= 100
        and _is_number(window.get("resets_at"))
    ]
    return ProviderLimit(
        line=" ".join(str(error.get("message", "")).split()),
        answered=answered,
        window_spent=window_spent,
        # The account works again only once every spent window has reset.
        resets_at=_iso_time(max(resets)) if window_spent and resets else "",
    )


def _records(path: Path, *, containing: bytes) -> Iterator[dict[str, Any]]:
    """Each JSON object of a session file whose line contains the given bytes.

    The filter keeps a long session's file from being parsed whole. A file that
    cannot be read, and a line cut short by a dying process, are no evidence.
    """
    try:
        with path.open("rb") as lines:
            for line in lines:
                if containing not in line:
                    continue
                try:
                    record = json.loads(line)
                except ValueError:
                    continue
                if isinstance(record, dict):
                    yield record
    except OSError:
        return


def _iso_time(epoch: object) -> str:
    """A time the CLI recorded as seconds since the epoch, or `""`."""
    if not _is_number(epoch):
        return ""
    try:
        return datetime.fromtimestamp(epoch, timezone.utc).isoformat()
    except (OSError, OverflowError, ValueError):
        return ""


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _mapping(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}
