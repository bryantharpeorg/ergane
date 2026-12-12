"""US3: a repository's brief and session writes share its declared scope."""

import contextlib
import io
import json
import os
import re
import runpy
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ROWS = ROOT / "operator/rows.py"
BRIEF = ROOT / "operator/session-brief.py"
HOOK = ROOT / "operator/session-hook.py"
NOW = datetime(2026, 12, 15, 18, tzinfo=timezone.utc)

# These set up the same fixed-clock source in both execution modes. Every live
# command is intercepted, with argv and cwd retained; no factory CLI runs.
BRIEF_SETUP = '''
clock = lambda: datetime(2026, 12, 15, 18, tzinfo=timezone.utc)
session_process = lambda: None
BRIEF_FALLBACK_ROOT = Path(os.environ["HOME"]) / "brief-fallback"
source_calls = []
def fixture_run(argv, timeout=20, env_script=False, cwd=None):
    source_calls.append((argv, CHECKOUT if cwd is None else cwd, env_script))
    if argv[:2] == ["git", "show"] and argv[2].endswith(":operator/bounds.yaml"):
        return "version: 1\\nallowed: observe\\n"
    if argv[:2] == ["systemctl", "--user"]:
        return ""
    if "workflow" in argv and "list" in argv:
        return "[]"
    if argv[:2] == ["gh", "api"]:
        return "12345678abcdef"
    if argv == ["git", "branch", "--show-current"]:
        return "fixture-branch"
    if argv == ["git", "rev-parse", "--short=8", "HEAD"]:
        return "abcdef12"
    if argv == ["git", "status", "--porcelain"]:
        return ""
    if argv[:3] == ["gh", "pr", "list"]:
        return "[]"
    if argv[:4] == ["uv", "run", "--quiet", "ergane"]:
        return ""
    raise AssertionError(f"unexpected live read: {argv}")
run = fixture_run
'''
HOOK_SETUP = '''
from datetime import datetime, timezone
original_load_rows = load_rows
def fixed_load_rows(checkout, rows_file):
    rows = original_load_rows(checkout, rows_file)
    original_main = rows["main"]
    rows["main"] = lambda argv: original_main(argv, now=datetime(2026, 12, 15, 18, tzinfo=timezone.utc))
    return rows
load_rows = fixed_load_rows
'''


def load(path, setup=""):
    namespace = {"__name__": "us3_source"}
    exec(compile(path.read_text() + "\n" + setup, "<operator source>", "exec"), namespace)
    return namespace


class Fixture:
    def __init__(self, root, env):
        self.root, self.env = root, env
        self.e, self.p = root / "tools-checkout", root / "target"
        self.e.mkdir()
        self.p.mkdir()
        self.rows = load(ROWS)
        self.db = self.rows["DEFAULT_DB"]

    def write(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = self.rows["main"]([*args, "--by", "fixture"], now=NOW)
        assert code == 0, err.getvalue()
        return out.getvalue().strip()

    def register(self, slug="plate-solver"):
        checkout = self.p if slug == "plate-solver" else self.root / slug
        checkout.mkdir(exist_ok=True)
        self.write("repo", "--id", slug, "--checkout", str(checkout), "--landing-branch", "main")

    def query(self, sql, params=()):
        with contextlib.closing(sqlite3.connect(self.db)) as conn, conn:
            return conn.execute(sql, params).fetchall()

    def brief(self, mode, monkeypatch, repo="plate-solver", *args):
        argv = ["--checkout", str(self.e), "--repo", repo, *args]
        payload = {"cwd": str(self.e if repo == "ergane" else self.p),
                   "hook_event_name": "SessionStart", "source": "startup"}
        code, out, err = invoke(BRIEF, BRIEF_SETUP, argv, payload, mode, monkeypatch, self.env)
        assert (code, err) == (0, "")
        return out if "--sizes" in args else json.loads(out)["hookSpecificOutput"]["additionalContext"]

    def hook(self, mode, monkeypatch, event, repo="plate-solver", cwd=None,
             rows_file=ROWS, session="target-session", **extra):
        argv = ["--checkout", str(self.e), "--rows-file", str(rows_file)]
        if repo is not None:
            argv += ["--repo", repo]
        payload = {"cwd": str(cwd or self.p), "hook_event_name": event, "session_id": session,
                   "transcript_path": str(self.root / "transcript.jsonl"), **extra}
        return invoke(HOOK, HOOK_SETUP, argv, payload, mode, monkeypatch, self.env)


def invoke(path, setup, argv, payload, mode, monkeypatch, env):
    if mode == "isolated-source":
        # Execute as source with neither __file__ nor this folder on sys.path.
        source = ("ns = {'__name__': 'us3_source'}\n"
                  f"exec(compile({path.read_text()!r}, '<operator source>', 'exec'), ns)\n"
                  f"exec({setup!r}, ns)\nraise SystemExit(ns['main']())\n")
        result = subprocess.run(
            ["python3", "-I", "-c", source, *argv],
            input=json.dumps(payload), text=True, capture_output=True, timeout=20, env=env,
        )
        return result.returncode, result.stdout, result.stderr
    namespace = load(path, setup)
    monkeypatch.setattr(sys, "argv", ["-c", *argv])
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = namespace["main"]()
    return code, out.getvalue(), err.getvalue()


@pytest.fixture
def fixture(tmp_path, monkeypatch):
    env = {"PATH": os.defpath}
    for name, folder in (("ERGANE_OPS_DIR", "ops"), ("ERGANE_STATE_HOME", "state"),
                         ("XDG_STATE_HOME", "xdg-state"), ("XDG_RUNTIME_DIR", "runtime"),
                         ("HOME", "home")):
        path = tmp_path / folder
        path.mkdir(mode=0o700)
        path.chmod(0o700)
        env[name] = str(path)
        monkeypatch.setenv(name, str(path))
    for name in tuple(os.environ):
        if name.startswith("ERGANE_BRIEF_") or name in (
            "ERGANE_TURN_DIR", "ERGANE_OPERATOR_REPO", "ERGANE_OPERATOR_EXE", "CLAUDE_PROJECT_DIR"
        ):
            monkeypatch.delenv(name, raising=False)
    return Fixture(tmp_path, env)


@pytest.fixture(params=["in-process", "isolated-source"])
def mode(request):
    return request.param


def section(text, title):
    return text.split(f"## {title}\n", 1)[1].split("\n## ", 1)[0].rstrip()


def test_open_asks_are_scoped_before_the_brief_counts_them(fixture, mode, monkeypatch):
    f = fixture
    f.write("ask", "--id", "legacy-ask", "--question", "unscoped question")
    f.query("DELETE FROM repo_scope WHERE kind='ask' AND row_id='legacy-ask'")
    f.register()
    for slug, row in (("ergane", "home-ask"), ("plate-solver", "target-ask")):
        f.write("ask", "--repo", slug, "--id", row, "--question", f"{slug} question")
    body = section(f.brief(mode, monkeypatch), "Open asks")
    assert body.splitlines()[0] == "1 open, oldest first."
    assert "- target-ask (" in body
    assert "home-ask" not in body and "legacy-ask" not in body
    home = section(f.brief(mode, monkeypatch, "ergane"), "Open asks")
    assert home.splitlines()[0] == "2 open, oldest first."
    assert "- home-ask (" in home and "- legacy-ask (" in home
    assert "target-ask" not in home


def other_line(counts):
    return (f"Other repositories' open asks: {counts}. Each repository's brief lists its own; "
            "--sizes --repo <slug> prints one.")


def test_other_repository_counts_exclude_closed_repositories_and_own_rows(fixture, mode, monkeypatch):
    f = fixture
    for slug, count in (("plate-solver", 7), ("old-repo", 2)):
        f.register(slug)
        for i in range(count):
            f.write("ask", "--repo", slug, "--id", f"{slug}-{i}", "--question", "waiting")
    f.write("close-repo", "--id", "old-repo")
    expected = other_line("plate-solver 7")
    for args in ((), ("--part", "head"), ("--sizes",)):
        text = f.brief(mode, monkeypatch, "ergane", *args)
        assert text.count(expected) == 1
        assert "old-repo" not in text
        assert text.index(expected) < text.index("## Floor")
        if "--sizes" in args:
            full = "# Ergane operator brief," + text.split("\n# Ergane operator brief,", 1)[1][:-1]
            assert int(re.search(r"Total: ([\d,]+) characters", text)[1].replace(",", "")) == len(full)
    assert "Other repositories' open asks:" not in f.brief(mode, monkeypatch)
    for part in ("rows", "summaries"):
        assert expected not in f.brief(mode, monkeypatch, "ergane", "--part", part)


def test_other_repository_counts_include_fifteen_unscoped_home_asks(fixture, mode, monkeypatch):
    f = fixture
    for i in range(15):
        f.write("ask", "--id", f"legacy-{i}", "--question", "old home ask")
    f.query("DELETE FROM repo_scope")
    f.register()
    f.write("ask", "--repo", "ergane", "--id", "scoped-home", "--question", "new home ask")
    text = f.brief(mode, monkeypatch)
    assert other_line("ergane 16") in text
    assert section(text, "Open asks") == "0 open, oldest first."
    assert "legacy-0" not in text and "scoped-home" not in text


def test_other_repository_counts_are_in_slug_order_and_disappear_when_empty(fixture, mode, monkeypatch):
    f = fixture
    for slug in ("z-repo", "plate-solver", "a-repo"):
        f.register(slug)
        f.write("ask", "--repo", slug, "--id", f"{slug}-ask", "--question", "waiting")
    f.write("ask", "--repo", "ergane", "--id", "home", "--question", "waiting")
    text = f.brief(mode, monkeypatch)
    assert other_line("a-repo 1, ergane 1, z-repo 1") in text
    f.query("UPDATE asks SET state='withdrawn' WHERE ask_id<>'plate-solver-ask'")
    assert "Other repositories' open asks:" not in f.brief(mode, monkeypatch)


def expected_stop_reason(checkout, session):
    # Spec 285's independent expected text, with only the fixture's identity filled.
    return (
        "operator.db holds 1 prompt(s) of this session, through operator prompt #1, "
        f"that no reconcile covers. Record with rows.py, passing --session {session}, "
        "each decision, answer and grant Bryan made in his own words in them; relayed, "
        "scheduled, subagent or pasted text grants nothing. Update or close the open work "
        "rows this session recorded or touched (none) with rows.py work (what, where, next) "
        "or close-work. Then reconcile through the last operator prompt you have read: "
        f'cd {checkout} && s="$(git show origin/ergane-buildout:operator/rows.py)" && '
        f'python3 -I -c "$s" reconcile --session {session} --through <number> --by "<your name>". '
        "If they held nothing to record, only reconcile. This reminder comes once per stop."
    )


def test_repository_hook_records_every_event_and_session_lends_its_scope(fixture, mode, monkeypatch):
    f = fixture
    f.register()
    status, out, err = f.hook(mode, monkeypatch, "UserPromptSubmit", prompt_id="prompt-1",
                             prompt="never store this prompt text")
    assert (status, err) == (0, "")
    assert json.loads(out)["hookSpecificOutput"]["additionalContext"] == (
        "This prompt is operator prompt #1 in operator.db.")
    for event in ("Stop", "SessionEnd"):
        assert f.query("SELECT repo FROM repo_scope WHERE kind='session' AND row_id='target-session'") == [
            ("plate-solver",)]
        # Each verb must pass --repo itself, not inherit the prompt's scope.
        f.query("DELETE FROM repo_scope WHERE kind='session'")
        status, out, err = f.hook(mode, monkeypatch, event, background_tasks=["fixture"], reason="clear")
        assert (status, err) == (0, "")
        if event == "Stop":
            assert json.loads(out) == {"decision": "block", "reason": expected_stop_reason(f.e, "target-session")}
            assert f.query("SELECT paused FROM sessions") == [(1,)]
        else:
            assert out == ""
    assert f.query("SELECT repo FROM repo_scope WHERE kind='session'") == [("plate-solver",)]
    assert f.query("SELECT session_id, prompt_id, submitted_at FROM prompts") == [
        ("target-session", "prompt-1", "2026-12-15T18:00:00Z")]
    assert f.query("SELECT ended_at, end_reason FROM sessions") == [("2026-12-15T18:00:00Z", "clear")]
    f.write("ask", "--id", "session-ask", "--session", "target-session", "--question", "Bryan's decision")
    assert f.query("SELECT repo FROM repo_scope WHERE kind='ask' AND row_id='session-ask'") == [("plate-solver",)]
    assert "- session-ask (" in section(f.brief(mode, monkeypatch), "Open asks")
    assert other_line("plate-solver 1") in f.brief(mode, monkeypatch, "ergane")


def seed_rows(f):
    """Three owners, with no scope row on the legacy owner's rows or sessions."""
    f.register()
    for prefix, owner in (("legacy", "ergane"), ("home", "ergane"), ("target", "plate-solver")):
        f.write("ask", "--id", prefix + "-ask", "--repo", owner, "--question", "waiting")
        f.write("grant", "--id", prefix + "-grant", "--repo", owner, "--action", prefix + "-action",
                "--scope", "fixture only", "--source", "Bryan said so")
        f.write("work", "--id", prefix + "-work", "--repo", owner, "--what", "fixture work",
                "--where", "here", "--next", "review")
        if owner == "ergane":
            f.write("queue", "--id", prefix + "-queued", "--repo", owner, "--grant", prefix + "-grant",
                    "--when", '{"landing_tip_moved":true}', "--run", '["observe"]',
                    "--expires", "2026-12-16T18:00:00Z")
        else:
            # Decision 9 refuses this write through rows.py. Its grant supplies
            # the scope even for a queued row introduced by an older/future writer.
            f.query("INSERT INTO queue VALUES (?, ?, ?, '[]', ?, '{}', 'model', ?, 'pending', ?, 'fixture', ?)",
                    (prefix + "-queued", prefix + "-grant", '{"landing_tip_moved":true}', '["observe"]',
                     "2026-12-16T18:00:00Z", NOW.isoformat(), NOW.isoformat()))
        f.write("prompt", "--session", prefix + "-session", "--repo", owner, "--pid", "123")
        f.write("session-end", "--session", prefix + "-session", "--repo", owner, "--reason", "clear")
    f.query("DELETE FROM repo_scope WHERE row_id LIKE 'legacy-%'")


def test_every_row_and_session_section_uses_its_own_scope_and_counts(fixture, mode, monkeypatch):
    f = fixture
    seed_rows(f)
    assert not f.query("SELECT * FROM repo_scope WHERE row_id LIKE '%-queued'")
    before = f.db.read_bytes(), f.db.stat().st_mtime_ns
    for repo, prefixes in (("plate-solver", ["target"]), ("ergane", ["home", "legacy"])):
        text = f.brief(mode, monkeypatch, repo)
        n = len(prefixes)
        for title, suffix, count_line in (
            ("Open asks", "ask", f"{n} open, oldest first."),
            ("Grants", "grant", f"{n} active, newest first."),
            ("Queued actions", "queued", f"{n} pending or claimed, soonest expiry first."),
            ("Work in progress", "work", f"{n} open, latest first."),
            ("Unreconciled prompts", "session", f"{n} not reconciled, in {n} session(s), oldest first."),
        ):
            body = section(text, title)
            assert body.splitlines()[0] == count_line
            assert sorted(line.split()[1] for line in body.splitlines() if line.startswith("- ")) == sorted(
                f"{prefix}-{suffix}" for prefix in prefixes)
    assert (f.db.read_bytes(), f.db.stat().st_mtime_ns) == before


@pytest.mark.parametrize("schema", [1, 2])
def test_legacy_schemas_belong_only_to_ergane_without_migration(fixture, mode, monkeypatch, schema):
    f = fixture
    # Each historical DDL has one frozen source, as required by the plan.
    legacy = runpy.run_path(str(ROOT / "tests/test_286_us1_every_row_belongs_to_one_repository.py"))
    f.db.parent.mkdir(parents=True)
    with contextlib.closing(sqlite3.connect(f.db)) as conn, conn:
        conn.executescript(legacy[f"SCHEMA_{schema}_DDL"])
        conn.execute("INSERT INTO rows_schema_version VALUES (?)", (schema,))
        conn.execute("INSERT INTO asks VALUES ('legacy', 'waiting', 'fixture', ?, 'open', NULL, NULL, '')",
                     (NOW.isoformat(),))
        conn.execute("INSERT INTO grants VALUES ('legacy', 'observe', 'fixture', 'Bryan', NULL, ?, "
                     "'fixture', 'active', NULL, NULL, '')", (NOW.isoformat(),))
        conn.execute("INSERT INTO work VALUES ('legacy', 'observe', 'here', 'review', 'open', ?, 'fixture')",
                     (NOW.isoformat(),))
        conn.execute("INSERT INTO queue VALUES ('legacy', 'legacy', '{}', '[]', '[]', '{}', 'model', ?, "
                     "'pending', ?, 'fixture', ?)", ("2026-12-16T18:00:00Z", NOW.isoformat(), NOW.isoformat()))
        if schema == 2:
            conn.execute("INSERT INTO sessions (session_id, first_seen_at, last_seen_at) VALUES ('legacy', ?, ?)",
                         (NOW.isoformat(), NOW.isoformat()))
            conn.execute("INSERT INTO prompts (session_id, submitted_at) VALUES ('legacy', ?)", (NOW.isoformat(),))
    before = f.db.read_bytes(), f.db.stat().st_mtime_ns
    setup = BRIEF_SETUP + '''
def main():
    global REPO
    bodies = {}
    for REPO in ("ergane", "plate-solver"):
        bodies[REPO] = [str(fn()) for fn in (asks_section, grants_section, queue_section, work_section, prompts_section)]
    print(json.dumps({"bodies": bodies, "other": other_repos_line()}))
    return 0
'''
    status, out, err = invoke(BRIEF, setup, [], {}, mode, monkeypatch, f.env)
    assert (status, err) == (0, "")
    result = json.loads(out)
    for body in result["bodies"]["ergane"][:4]:
        assert body.startswith("1 ") and "- legacy " in body
    for body in result["bodies"]["plate-solver"][:4]:
        assert body.startswith("0 ") or body == "none pending"
        assert "- legacy " not in body
    if schema == 2:
        assert result["bodies"]["ergane"][-1].startswith("1 not reconciled, in 1 session(s)")
        assert result["bodies"]["plate-solver"][-1] == "0 not reconciled, in 0 session(s), oldest first."
    assert result["other"] == other_line("ergane 1")
    assert (f.db.read_bytes(), f.db.stat().st_mtime_ns) == before


@pytest.mark.parametrize("case", ["ergane-cwd", "subdirectory", "closed", "unknown"])
def test_rejected_membership_never_loads_rows_or_records_any_event(fixture, mode, monkeypatch, case):
    f = fixture
    f.register()
    repo, cwd = "plate-solver", f.p
    if case == "ergane-cwd":
        cwd = f.e
    elif case == "subdirectory":
        cwd = f.p / "inside"
        cwd.mkdir()
    elif case == "closed":
        f.write("close-repo", "--id", repo)
    else:
        repo = "unknown"
    before = f.db.read_bytes(), f.rows["DEFAULT_AWAY_LOG"].read_bytes()
    for event in ("UserPromptSubmit", "Stop", "SessionEnd"):
        assert f.hook(mode, monkeypatch, event, repo, cwd, rows_file=f.root / "missing.py") == (0, "", "")
    assert (f.db.read_bytes(), f.rows["DEFAULT_AWAY_LOG"].read_bytes()) == before


def test_unregistered_repository_with_no_database_is_silent(fixture, mode, monkeypatch):
    f = fixture
    for event in ("UserPromptSubmit", "Stop", "SessionEnd"):
        assert f.hook(mode, monkeypatch, event, rows_file=f.root / "missing.py") == (0, "", "")
    assert not f.db.exists() and not f.rows["DEFAULT_AWAY_LOG"].exists()


def test_named_project_hook_uses_the_repository_checkout(fixture, mode, monkeypatch):
    f = fixture
    f.register()
    f.env["CLAUDE_PROJECT_DIR"] = str(f.p)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(f.p))
    status, out, err = f.hook(mode, monkeypatch, "UserPromptSubmit", cwd=f.e)
    assert (status, err) == (0, "")
    assert json.loads(out)["hookSpecificOutput"]["additionalContext"] == (
        "This prompt is operator prompt #1 in operator.db.")
    assert f.query("SELECT repo FROM repo_scope WHERE kind='session'") == [("plate-solver",)]


@pytest.mark.parametrize("repo", [None, "ergane"])
def test_home_hook_keeps_285_membership_and_stop_reason(fixture, mode, monkeypatch, repo):
    f = fixture
    # Even an Ergane row naming a different checkout cannot govern membership.
    f.write("repo", "--id", "ergane", "--checkout", str(f.p), "--landing-branch", "wrong")
    session = "home-session"
    status, out, err = f.hook(mode, monkeypatch, "UserPromptSubmit", repo, f.e, session=session)
    assert (status, err) == (0, "") and "operator prompt #1" in out
    status, out, err = f.hook(mode, monkeypatch, "Stop", repo, f.e, session=session)
    assert (status, err) == (0, "")
    assert json.loads(out) == {"decision": "block", "reason": expected_stop_reason(f.e, session)}
    assert f.hook(mode, monkeypatch, "SessionEnd", repo, f.e, session=session, reason="clear") == (0, "", "")
    assert f.query("SELECT ended_at, end_reason FROM sessions") == [("2026-12-15T18:00:00Z", "clear")]
    scopes = [] if repo is None else [("ergane",)]
    assert f.query("SELECT repo FROM repo_scope WHERE kind='session'") == scopes
    before = f.db.read_bytes()
    assert f.hook(mode, monkeypatch, "UserPromptSubmit", repo, f.p, rows_file=f.root / "missing.py") == (0, "", "")
    assert f.db.read_bytes() == before
