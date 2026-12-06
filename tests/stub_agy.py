#!/usr/bin/env python3
"""An executable standing in for the `agy` CLI (275-US2).

`tests/stub_codex.py` stands in for `codex`; this one stands in for `agy`.
The adapter's launch is only observable from inside the child, so the stand-in
is a real program the adapter really launches. It records argv, env, cwd and
stdin into `.stub-agy/<n>/` under the worktree and honours a control file at
`$HOME/stub-agy-control.json`, with the shapes 275 measured: events are NDJSON
on stdout, diagnostics are text on stderr, and the CLI exits 0 on every
outcome, including a failed result and a missing login.

With no control file it prints the happy path: an `init` event, an
`agent_response` step and a `SUCCESS` result with usage.
"""

from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

STUB_AGY_PATH = Path(__file__).resolve()

#: Read from the claimed per-node HOME — the one test-controlled location in
#: the child env.
CONTROL_FILENAME = "stub-agy-control.json"

#: One directory per launch beneath the worktree, numbered from 1. Never
#: `.stub-agent/` or `.stub-codex/`: the stubs may record into one worktree.
RECORD_DIRNAME = ".stub-agy"

#: What a logged-out `agy` writes to stderr (275 spec, "The login").
AUTH_REQUIRED = "Authentication required. Please visit the URL to log in:"

CONVERSATION_ID = "conv-stub-agy"

USAGE = {
    "input_tokens": 11,
    "output_tokens": 7,
    "thinking_tokens": 5,
    "cache_read_tokens": 3,
    "total_tokens": 26,
}


def init_event() -> dict[str, Any]:
    return {"type": "init", "cwd": "/tmp", "model": "gemini-4-neon", "permission_mode": "bypass"}


def step_event(step_type: str, index: int = 0) -> dict[str, Any]:
    return {"type": "step_update", "step_update": {"step_index": index, "state": "DONE", "step_type": step_type}}


def result_event(
    status: str = "SUCCESS",
    response: str | None = "stub-agy complete",
    usage: dict[str, Any] | None = None,
) -> dict[str, Any]:
    result: dict[str, Any] = {"conversation_id": CONVERSATION_ID, "status": status}
    if response is not None:
        result["response"] = response
    if usage is not None:
        result["usage"] = usage
    return {"type": "result", "result": result}


def default_events() -> list[dict[str, Any]]:
    return [init_event(), step_event("agent_response"), result_event(usage=USAGE)]


@dataclass(frozen=True)
class Control:
    """What the stub does this launch. Defaults are the happy path."""

    events: list[dict[str, Any]] | None = None
    stderr: str = ""
    exit_code: int = 0
    sleep_s: float = 0.0


def write_control(home: Path | str, **overrides: Any) -> Path:
    """Script the next launch under `home`; returns the control file's path."""
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    path = home / CONTROL_FILENAME
    path.write_text(json.dumps(dict(Control(**overrides).__dict__)), encoding="utf-8")
    return path


def install_as(bin_dir: Path | str, name: str = "agy") -> Path:
    """Symlink the stub into `bin_dir` as `agy`, for tests that shim `PATH`."""
    bin_dir = Path(bin_dir)
    bin_dir.mkdir(parents=True, exist_ok=True)
    link = bin_dir / name
    if link.exists() or link.is_symlink():
        link.unlink()
    link.symlink_to(STUB_AGY_PATH)
    return link


def last_invocation(cwd: Path | str) -> dict[str, Any]:
    """The most recent launch's record; raises if the stub never ran there."""
    root = Path(cwd) / RECORD_DIRNAME
    directories = sorted(root.iterdir(), key=lambda item: int(item.name)) if root.is_dir() else []
    if not directories:
        raise LookupError(f"the stub agy never ran in {cwd} (no {RECORD_DIRNAME}/ records)")
    directory = directories[-1]
    return {
        "sequence": int(directory.name),
        "argv": json.loads((directory / "argv.json").read_text(encoding="utf-8")),
        "env": json.loads((directory / "env.json").read_text(encoding="utf-8")),
        "cwd": (directory / "cwd.txt").read_text(encoding="utf-8"),
        "stdin": (directory / "stdin.bin").read_bytes(),
    }


def main(argv: list[str]) -> int:
    cwd = Path.cwd()
    home = Path(os.environ.get("HOME") or cwd)
    control_path = home / CONTROL_FILENAME
    if control_path.exists():
        control = Control(**json.loads(control_path.read_text(encoding="utf-8")))
    else:
        control = Control()

    record_root = cwd / RECORD_DIRNAME
    record_root.mkdir(parents=True, exist_ok=True)
    sequence = 1
    while True:
        directory = record_root / str(sequence)
        try:
            directory.mkdir()
        except FileExistsError:
            sequence += 1
            continue
        break

    (directory / "argv.json").write_text(json.dumps(list(argv)), encoding="utf-8")
    (directory / "env.json").write_text(json.dumps(dict(os.environ), sort_keys=True), encoding="utf-8")
    (directory / "cwd.txt").write_text(str(cwd), encoding="utf-8")
    # Last, and only once stdin has reached its end: a test polling for "the
    # stub is up" waits on the file that proves the prompt arrived in whole.
    (directory / "stdin.bin").write_bytes(sys.stdin.buffer.read())

    events = control.events if control.events is not None else default_events()
    sys.stdout.write("".join(f"{json.dumps(event)}\n" for event in events))
    sys.stdout.flush()
    if control.stderr:
        sys.stderr.write(control.stderr)
        sys.stderr.flush()

    if control.sleep_s:
        time.sleep(control.sleep_s)
    return control.exit_code


if __name__ == "__main__":  # pragma: no cover - exercised as a subprocess
    sys.exit(main(sys.argv))
