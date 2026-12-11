"""US2: prompt metadata survives, and reconciliation is an explicit act."""

import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
ROWS = REPO / "operator" / "rows.py"
HOOK = REPO / "operator" / "session-hook.py"
SESSION = "fixture-session-285"


@pytest.fixture(autouse=True)
def isolated_ops(tmp_path, monkeypatch):
    monkeypatch.setenv("ERGANE_OPS_DIR", str(tmp_path / "ops"))
    monkeypatch.delenv("ERGANE_TURN_DIR", raising=False)
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)


def hook_input(checkout, event="UserPromptSubmit", **extra):
    return {"session_id": SESSION, "hook_event_name": event, "cwd": str(checkout),
            "transcript_path": str(checkout / "transcript.jsonl"), **extra}


def hook_process(tmp_path, payload):
    return subprocess.run(
        [sys.executable, "-I", str(HOOK), "--checkout", str(tmp_path), "--rows-file", str(ROWS)],
        input=json.dumps(payload), text=True, capture_output=True, timeout=20,
        env={"PATH": os.defpath, "ERGANE_OPS_DIR": str(tmp_path / "ops")},
    )


def test_each_prompt_is_recorded_without_its_text(tmp_path):
    payload = hook_input(tmp_path, prompt="--help me\nland #994", prompt_id="prompt-994")
    result = hook_process(tmp_path, payload)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {"hookSpecificOutput": {
        "hookEventName": "UserPromptSubmit",
        "additionalContext": "This prompt is operator prompt #1 in operator.db.",
    }}
    with sqlite3.connect(tmp_path / "ops" / "operator" / "operator.db") as conn:
        assert conn.execute("SELECT session_id, prompt_id, reconciled_at FROM prompts").fetchall() == [
            (SESSION, "prompt-994", None)]
        contents = "\n".join(conn.iterdump())
    assert "--help me" not in contents
    assert "land #994" not in contents
    assert not (tmp_path / "ops" / "away-log.md").exists()
