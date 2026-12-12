"""US11: packaged briefs and session hooks need no Ergane checkout."""

import contextlib
import io
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ROWS = ROOT / "operator/rows.py"
BRIEF = ROOT / "operator/session-brief.py"
HOOK = ROOT / "operator/session-hook.py"
NOW = datetime(2026, 12, 15, 18, tzinfo=timezone.utc)


def load(path):
    namespace = {"__name__": "isolated_us11_source"}
    exec(compile(path.read_text(), "<operator source>", "exec"), namespace)
    return namespace


def capture(call):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = call()
    return code, out.getvalue(), err.getvalue()


class Fixture:
    def __init__(self, root, monkeypatch):
        self.root, self.monkeypatch = root, monkeypatch
        self.p, self.e = root / "target", root / "tools-checkout"
        self.p.mkdir()
        self.e.mkdir()
        self.rows = load(ROWS)
        self.db = self.rows["DEFAULT_DB"]
        self.write("repo", "--id", "plate-solver", "--checkout", str(self.p),
                   "--landing-branch", "main")
        self.ns = load(BRIEF)
        self.ns.update(clock=lambda: NOW, session_process=lambda: None,
                       BRIEF_FALLBACK_ROOT=root / "fallback")
        (root / "fallback").mkdir(mode=0o700)
        self.calls = []
        self.ns["run"] = self.run

    def write(self, *args):
        code, out, err = capture(lambda: self.rows["main"]([*args, "--by", "fixture"], now=NOW))
        assert (code, err) == (0, ""), err
        return out.strip()

    def run(self, argv, timeout=20, env_script=False, cwd=None):
        folder = self.ns["CHECKOUT"] if cwd is None else cwd
        self.calls.append((argv, folder, env_script))
        if argv[:2] == ["git", "show"] and argv[2].endswith(":operator/bounds.yaml"):
            return "version: 1\nallowed: observe\n"
        if argv[:2] == ["gh", "api"]:
            return "12345678abcdef"
        if argv == ["git", "branch", "--show-current"]:
            return "target-branch"
        if argv == ["git", "rev-parse", "--short=8", "HEAD"]:
            return "deadbeef"
        if argv == ["git", "status", "--porcelain"]:
            return " M target.py\n"
        if argv[:3] == ["gh", "pr", "list"]:
            return "[]"
        raise AssertionError(f"unexpected live read: {argv}")

    def brief(self, *args, hook=None):
        self.calls.clear()
        self.monkeypatch.setattr(sys, "argv", ["-c", *args])
        self.monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(
            hook if hook is not None else {"cwd": str(self.p), "source": "startup"})))
        return capture(self.ns["main"])


@pytest.fixture
def fixture(tmp_path, monkeypatch):
    for name, folder in (("ERGANE_OPS_DIR", "ops"), ("ERGANE_STATE_HOME", "state"),
                         ("XDG_STATE_HOME", "xdg-state"), ("XDG_RUNTIME_DIR", "runtime"),
                         ("HOME", "home")):
        path = tmp_path / folder
        path.mkdir(mode=0o700)
        path.chmod(0o700)
        monkeypatch.setenv(name, str(path))
    for name in tuple(os.environ):
        if name.startswith("ERGANE_BRIEF_") or name in (
            "ERGANE_TURN_DIR", "ERGANE_OPERATOR_REPO", "ERGANE_OPERATOR_EXE", "CLAUDE_PROJECT_DIR"
        ):
            monkeypatch.delenv(name, raising=False)
    return Fixture(tmp_path, monkeypatch)


def section(text, title):
    return text.split(f"## {title}\n", 1)[1].split("\n## ", 1)[0].rstrip()


def test_a_registered_repository_brief_needs_no_ergane_checkout(fixture):
    f = fixture
    f.write("ask", "--repo", "plate-solver", "--id", "target-ask", "--question", "target question")
    code, out, err = f.brief("--repo", "plate-solver", "--sizes")
    assert (code, err) == (0, "")
    assert "# plate-solver operator brief," in out
    for label in ("Workers (host-wide)", "Escalations pending (host-wide)",
                  "Running workflows (host-wide)"):
        assert f"- {label}: unavailable: no Ergane checkout" in section(out, "Floor")
    assert "- main tip on GitHub: 12345678" in out
    assert "- Operator checkout: target-branch at deadbeef, 1 uncommitted path(s)" in out
    for title in ("Findings", "Specs"):
        assert section(out, title) == "unavailable: no Ergane checkout"
    assert "- target-ask (" in section(out, "Open asks")
    assert "As landed on origin/main." in section(out, "Bounds (operator/bounds.yaml)")
    assert "## Peer drops" not in out
    assert f"No wake recorded in {f.db} yet." not in out  # no wake table was installed
    assert f.calls
    assert all(cwd == f.p and not env and argv[0] != "uv" for argv, cwd, env in f.calls)
