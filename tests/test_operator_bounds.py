"""The operator seat's bounds file and session brief, under `operator/`.

Both are operator tooling, not factory code. The bounds bind operator sessions,
and the brief hands them to a Claude Code session at start. These tests check
the shape of each file, not the policy inside it, so a bounds change Bryan
approves never needs a test edit.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
BOUNDS = REPO / "operator" / "bounds.yaml"
BRIEF = REPO / "operator" / "session-brief.py"


def _brief(argv: list[str], hook: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", *argv],
        input=json.dumps(hook),
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_the_bounds_parse_with_every_section() -> None:
    bounds = yaml.safe_load(BOUNDS.read_text(encoding="utf-8"))
    assert {"version", "premise", "allowed_unattended", "always_ask", "how_to_ask", "candidates"} <= set(bounds)
    for grant in bounds["allowed_unattended"]:
        assert grant.get("action") and grant.get("scope"), f"a grant without an action or scope: {grant}"
    actions = [grant["action"] for grant in bounds["allowed_unattended"]]
    assert len(actions) == len(set(actions)), "an action is granted twice"
    assert bounds["always_ask"], "always_ask is empty, so nothing is ever an ask"
    assert all(isinstance(item, str) for item in bounds["always_ask"])


def test_the_brief_injects_nothing_outside_the_operator_checkout(tmp_path: Path) -> None:
    result = _brief([str(BRIEF)], {"cwd": str(tmp_path), "session_id": "s", "source": "startup"})
    assert result.returncode == 0, result.stderr
    assert result.stdout == ""


def test_the_landed_copy_run_without_a_file_needs_the_checkout_named() -> None:
    result = _brief(["-c", BRIEF.read_text(encoding="utf-8")], {})
    assert result.returncode == 2
    assert "--checkout" in result.stderr


def test_the_landed_copy_honours_the_named_checkout(tmp_path: Path) -> None:
    script = BRIEF.read_text(encoding="utf-8")
    result = _brief(["-c", script, "--checkout", str(REPO)], {"cwd": str(tmp_path), "source": "startup"})
    assert result.returncode == 0, result.stderr
    assert result.stdout == ""
