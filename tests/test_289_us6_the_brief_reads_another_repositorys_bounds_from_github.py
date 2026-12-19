"""US6: another repository's brief reads its bounds from the GitHub repository the operator recorded.

The brief is exec'd as spec 285's and 286's modules exec it, with `run` and `login_home` replaced by this
module's recording stubs, since the gate's sandbox has no password database. `rows.py` records identities
in-process on a temporary `operator.db`. No test runs `gh` or `git`, reaches the password database, or
touches the network.
"""

from __future__ import annotations

import base64
import contextlib
import importlib.util
import inspect
import io
import os
import pwd
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 15, 18, tzinfo=timezone.utc)
ORIGIN = "As landed on main in o/plate-solver on GitHub. Bryan's file; never edit it. Propose changes as asks."
TEXT = "# a comment line\nversion: 1\nallowed_unattended:\n  - action: escalation_retry\n"
SHOWN = ORIGIN + "\nversion: 1\nallowed_unattended:\n  - action: escalation_retry"
NO_RECORD = ("RuntimeError: plate-solver has no recorded GitHub repository; "
             "the Operator records it with rows.py repo --github")
IDENTITY_OUTCOME = ("unavailable: identity: ergane has no recorded target; no repository's turn starts or is "
                    "reaped until the Operator records it with rows.py repo --target")
SKIPPED = ("Skipped (all repositories, last 24 h): {} changes of epics at a path no repository records, "
           "recorded as no event.")


def load(path):
    namespace = {"__name__": "isolated_289_us6_source"}
    exec(compile(path.read_text(), "<operator source>", "exec"), namespace)
    return namespace


def load_module(name):
    spec = importlib.util.spec_from_file_location(f"us6_289_{name}", ROOT / "operator" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def encoded(text):
    return base64.b64encode(text.encode()).decode()


def gh_env_of(home):
    uid = os.getuid()
    return {"PATH": "/usr/bin:/bin", "HOME": str(home), "XDG_RUNTIME_DIR": f"/run/user/{uid}",
            "DBUS_SESSION_BUS_ADDRESS": f"unix:path=/run/user/{uid}/bus"}


@pytest.fixture(autouse=True)
def isolated_environment(tmp_path, monkeypatch):
    for variable, folder in (("HOME", "home"), ("ERGANE_OPS_DIR", "ops"), ("ERGANE_STATE_HOME", "state"),
                             ("XDG_STATE_HOME", "xdg-state"), ("XDG_RUNTIME_DIR", "runtime")):
        path = tmp_path / folder
        path.mkdir(mode=0o700)
        monkeypatch.setenv(variable, str(path))
    for variable in tuple(os.environ):
        if variable.startswith("ERGANE_BRIEF_") or variable in (
                "ERGANE_TURN_DIR", "ERGANE_OPERATOR_REPO", "ERGANE_OPERATOR_EXE", "CLAUDE_PROJECT_DIR"):
            monkeypatch.delenv(variable, raising=False)


class Stage:
    """The brief, an operator database and a stub of its `run` that answers the bounds read."""

    def __init__(self, root, own_login_home=False):
        self.root = root
        self.e, self.p = root / "tools-checkout", root / "target"
        self.e.mkdir()
        self.p.mkdir()
        (root / "fallback").mkdir(mode=0o700)
        self.login = root / "login-home"  # never the environment's HOME
        self.rows = load(ROOT / "operator/rows.py")
        self.ns = load(ROOT / "operator/session-brief.py")
        self.ns.update(clock=lambda: NOW, session_process=lambda: None, run=self.run,
                       BRIEF_FALLBACK_ROOT=root / "fallback")
        if not own_login_home:
            self.ns["login_home"] = self.login_home
        self.calls, self.login_calls = [], []
        self.reply, self.error, self.git_text = encoded(TEXT), None, "git show text\n"

    def login_home(self):
        self.login_calls.append(True)
        return self.login

    def record(self, slug="plate-solver", *flags, checkout=None, branch="main"):
        argv = ["repo", "--id", slug, "--checkout", str(checkout or self.p), "--landing-branch", branch,
                *flags, "--by", "fixture"]
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            code = self.rows["main"](argv, now=NOW)
        assert code == 0, err.getvalue()

    def run(self, argv, timeout=20, env_script=False, **kwargs):
        self.calls.append(SimpleNamespace(argv=list(argv), timeout=timeout, kwargs=kwargs))
        if argv[:2] == ["gh", "api"] and "/contents/" in argv[2]:
            if self.error:
                raise RuntimeError(self.error)
            return self.reply
        if argv[:2] == ["git", "show"]:
            return self.git_text
        return ""

    def reads(self):
        return [c for c in self.calls if c.argv[:2] == ["gh", "api"] and "/contents/" in c.argv[2]]

    def part(self, repo="plate-solver", checkout=True):
        """Build one Bounds section the way `main` builds it, and nothing else."""
        self.calls.clear()
        self.ns.update(REPO=repo, REPO_BRANCH="main", REPO_CHECKOUT=self.p, HAS_CHECKOUT=checkout,
                       CHECKOUT=self.e if checkout else Path("."))
        return self.ns["section"](f"Bounds ({self.ns['BOUNDS']})", self.ns["bounds"]).body

    def brief(self, monkeypatch, *args):
        self.calls.clear()
        monkeypatch.setattr(sys, "argv", ["-c", *args, "--text"])
        monkeypatch.setattr(sys, "stdin", io.StringIO("{}"))
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = self.ns["main"]()
        assert (code, err.getvalue()) == (0, "")
        return out.getvalue()


@pytest.fixture
def stage(tmp_path):
    stage = Stage(tmp_path)
    stage.record("plate-solver", "--github", "o/plate-solver")
    return stage


def bounds_of(brief):
    return brief.split("## Bounds (operator/bounds.yaml)\n", 1)[1].split("\n## ", 1)[0].rstrip()


def test_the_bounds_come_from_the_recorded_github_repository_in_the_ergane_checkout(stage):
    body = stage.part()
    [read] = stage.calls  # one call for the section
    assert read.argv == ["gh", "api", "repos/o/plate-solver/contents/operator/bounds.yaml?ref=main",
                         "--jq", ".content"]
    assert read.kwargs == {"fixed_env": gh_env_of(stage.login)}  # no cwd: it runs in the Ergane checkout
    assert body == SHOWN and "${" not in body


def test_the_read_runs_in_the_filesystem_root_when_there_is_no_ergane_checkout(stage):
    assert stage.part(checkout=False) == SHOWN
    [read] = stage.calls
    assert read.argv[2] == "repos/o/plate-solver/contents/operator/bounds.yaml?ref=main"
    assert read.kwargs == {"cwd": Path("/"), "fixed_env": gh_env_of(stage.login)}


@pytest.mark.parametrize("checkout", [True, False])
@pytest.mark.parametrize("selector", ["--repo", "--repo-dir"])
def test_the_whole_brief_carries_that_section(stage, monkeypatch, checkout, selector):
    where = "plate-solver" if selector == "--repo" else str(stage.p / "nested")
    brief = stage.brief(monkeypatch, *(["--checkout", str(stage.e)] if checkout else []), selector, where)
    assert bounds_of(brief) == SHOWN
    [read] = stage.reads()
    assert ("cwd" in read.kwargs) is (not checkout)


def test_no_local_ref_working_copy_or_git_command_is_read(stage):
    local = stage.p / "operator/bounds.yaml"
    local.parent.mkdir()
    local.write_text("unsafe working copy")
    (stage.e / "operator").mkdir()
    (stage.e / "operator/bounds.yaml").write_text("the checkout's copy")
    body = stage.part()
    assert body == SHOWN and "unsafe" not in body and "git show text" not in body
    assert [c.argv[0] for c in stage.calls] == ["gh"]


def test_a_home_placeholder_fills_as_spec_286_fills_it(stage, monkeypatch):
    home = os.environ["HOME"]
    stage.reply = encoded("# ${HOME} in a comment\nversion: 1\npaths: ${HOME}/.cache ${ERGANE_OPS_DIR}\n")
    ops = os.environ["ERGANE_OPS_DIR"]
    assert stage.part() == f"{ORIGIN}\nversion: 1\npaths: {home}/.cache {ops}"
    # 286 fills an empty ops folder from HOME, and refuses every placeholder without one.
    monkeypatch.setenv("ERGANE_OPS_DIR", "")
    assert stage.part().endswith(f"paths: {home}/.cache {home}/ergane-ops")
    monkeypatch.delenv("HOME")
    assert stage.part() == "unavailable: ValueError: HOME is not set"


def test_content_wrapped_as_github_serves_it_decodes(stage):
    stage.reply = base64.encodebytes((TEXT * 20).encode()).decode()
    wrapped = "\n" in stage.reply.strip()
    assert wrapped and stage.part().count("escalation_retry") == 20


def sql(statement):
    def change(stage):
        with contextlib.closing(sqlite3.connect(stage.rows["DEFAULT_DB"])) as conn, conn:
            conn.execute(statement)
    return change


def no_database(stage):
    stage.rows["DEFAULT_DB"].unlink()


def fails(error):
    return lambda stage: setattr(stage, "error", error)


def serves(text):
    return lambda stage: setattr(stage, "reply", text)


def with_stray(text, stray):
    middle = len(text) // 2
    return text[:middle] + stray + text[middle:]


@pytest.mark.parametrize("setup,cause,made", [
    (sql("DROP TABLE repo_identity"), NO_RECORD, 0),
    (no_database, NO_RECORD, 0),
    (sql("DELETE FROM repo_identity WHERE slug = 'plate-solver'"), NO_RECORD, 0),
    (sql("UPDATE repo_identity SET github = NULL WHERE slug = 'plate-solver'"), NO_RECORD, 0),
    (fails("gh refused the read"), "RuntimeError: gh refused the read", 1),
    (serves("abcde"), "RuntimeError: unreadable landed bounds", 1),
    (serves(base64.b64encode(b"\xff\xfe\xfd").decode()), "RuntimeError: unreadable landed bounds", 1),
    # A valid encoding with one character outside the base64 alphabet is not base64; none may be dropped.
    (serves(with_stray(encoded(TEXT), "!")), "RuntimeError: unreadable landed bounds", 1),
    (serves(with_stray(encoded(TEXT), "@")), "RuntimeError: unreadable landed bounds", 1),
    (serves(with_stray(base64.encodebytes(TEXT.encode() * 4).decode(), "!")),
     "RuntimeError: unreadable landed bounds", 1),
    (serves(encoded("version: 1\nallowed: ${NOSUCH}\n")), "ValueError: unknown placeholder ${NOSUCH}", 1),
    (serves(encoded("version: 1\nallowed: $5\n")), "ValueError: a $ that begins no placeholder", 1),
], ids=["no-table", "no-database", "no-row", "no-github", "read-raises", "not-base64", "not-utf8",
        "stray-bang", "stray-at", "stray-in-wrapped", "unknown-placeholder", "bare-dollar"])
@pytest.mark.parametrize("checkout", [True, False])
def test_an_unavailable_section_names_the_cause_and_shows_no_bounds_line(stage, setup, cause, made, checkout):
    setup(stage)
    stage.p.joinpath("operator").mkdir()
    stage.p.joinpath("operator/bounds.yaml").write_text("allowed: a working copy")
    body = stage.part(checkout=checkout)
    assert body == f"unavailable: {cause}"
    assert len(stage.reads()) == made and len(stage.calls) == made
    for line in ("version: 1", "allowed", "escalation_retry", "working copy", "As landed"):
        assert line not in body
    # The environment is built only after a GitHub repository is read, so none was without one.
    assert len(stage.login_calls) == made


def test_the_briefs_own_login_home_fails_closed_and_never_falls_back_to_home(tmp_path, monkeypatch):
    stage = Stage(tmp_path, own_login_home=True)
    stage.record("plate-solver", "--github", "o/plate-solver")

    def missing(uid):
        raise KeyError(uid)

    monkeypatch.setattr(pwd, "getpwuid", missing)
    assert stage.part() == "unavailable: RuntimeError: the account has no home in the password database"
    assert stage.calls == []  # HOME is set under tmp_path, and was not used
    asked = []
    monkeypatch.setattr(pwd, "getpwuid", lambda uid: asked.append(uid) or SimpleNamespace(pw_dir=str(stage.login)))
    assert stage.ns["login_home"]() == stage.login and asked == [os.getuid()]
    assert stage.ns["gh_env"]() == gh_env_of(stage.login)
    assert stage.part() == SHOWN and stage.reads()[0].kwargs == {"fixed_env": gh_env_of(stage.login)}


def test_ergane_builds_its_bounds_as_spec_286_left_them(stage, monkeypatch):
    stage.record("ergane", "--github", "o/ergane", checkout=stage.e, branch="ergane-buildout")
    stage.git_text = "version: 1\nallowed: observe\n"
    brief = stage.brief(monkeypatch, "--checkout", str(stage.e))
    assert bounds_of(brief) == ("As landed on origin/ergane-buildout. Bryan's file; never edit it. "
                                "Propose changes as asks.\nversion: 1\nallowed: observe")
    assert stage.calls and all("fixed_env" not in c.kwargs for c in stage.calls)
    assert [c.argv for c in stage.calls if c.argv[:2] == ["git", "show"]] == [
        ["git", "show", "origin/ergane-buildout:operator/bounds.yaml"]]
    assert stage.reads() == [] and stage.login_calls == []


def test_bounds_keeps_its_zero_argument_signature(stage):
    assert list(inspect.signature(stage.ns["bounds"]).parameters) == []


class Recorder:
    def __init__(self):
        self.calls = []

    def __call__(self, argv, **kwargs):
        self.calls.append((argv, kwargs))
        return SimpleNamespace(returncode=0, stdout="out", stderr="")


def test_run_given_fixed_env_passes_it_and_the_safe_git_settings_and_nothing_from_the_environment(
        tmp_path, monkeypatch):
    ns = load(ROOT / "operator/session-brief.py")
    ns.update(CHECKOUT=tmp_path)
    recorder = Recorder()
    monkeypatch.setattr(subprocess, "run", recorder)
    monkeypatch.setenv("ERGANE_US6_MARK", "from the process")
    fixed = {"PATH": "/usr/bin:/bin", "HOME": "/fixed/home", "GIT_CONFIG_COUNT": "9"}
    assert ns["run"](["gh", "api", "x"], fixed_env=fixed) == "out"
    assert ns["run"](["git", "status"]) == "out"
    (_, with_fixed), (_, without) = recorder.calls
    assert with_fixed["env"] == {**fixed, **ns["SAFE_GIT_ENV"]}
    assert with_fixed["env"]["GIT_CONFIG_COUNT"] == "2" and "ERGANE_US6_MARK" not in with_fixed["env"]
    assert without["env"] == {**os.environ, **ns["SAFE_GIT_ENV"]} and "ERGANE_US6_MARK" in without["env"]
    assert fixed["GIT_CONFIG_COUNT"] == "9"  # the caller's mapping is not changed


# ---- the Wake section ---------------------------------------------------------------------------------


def stamp(moment):
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def wake_database(path, *, recent=(2, 1), old=5, outcome="ok", hold=None, events=0, column=True):
    """A wake database; `recent` is each wake of the last 24 hours' `skipped_other`, the last one the newest."""
    schema = load_module("wake").SCHEMA
    if not column:
        schema = schema.replace(",\n    skipped_other INTEGER NOT NULL DEFAULT 0", "")
    path.parent.mkdir(parents=True, exist_ok=True)
    with contextlib.closing(sqlite3.connect(path)) as conn, conn:
        conn.executescript(schema + load_module("turns").SCHEMA)
        assert any(r[1] == "skipped_other" for r in conn.execute("PRAGMA table_info(wakes)")) is column
        wakes = [(NOW - timedelta(hours=30), old)]
        wakes += [(NOW - timedelta(hours=3 * (len(recent) - 1 - i), minutes=2), n) for i, n in enumerate(recent)]
        for i, (taken, count) in enumerate(wakes):
            last = i == len(wakes) - 1
            conn.execute(f"INSERT INTO wakes (taken_at, outcome{', skipped_other' if column else ''}) "
                         f"VALUES (?, ?{', ?' if column else ''})",
                         (stamp(taken), outcome if last else "ok", *((count,) if column else ())))
        for i in range(events):
            conn.execute("INSERT INTO events VALUES (?, ?, 'needs_judgment', 'node_failed', ?, 'unknown', '{}', "
                         "'start an ordinary turn')", (f"event-{i}", len(wakes), f"node-{i}"))
        if hold:
            conn.execute("INSERT INTO holds VALUES ('subject', ?, ?, ?)", (hold, NOW.isoformat(), NOW.isoformat()))
    return path


def wake_section(tmp_path, repo, **options):
    ns = load(ROOT / "operator/session-brief.py")
    ns.update(REPO=repo)
    return ns["wake_daemon"](wake_database(tmp_path / f"{repo}.db", **options), NOW)


@pytest.mark.parametrize("repo", ["ergane", "plate-solver"])
def test_the_skipped_line_sums_the_last_24_hours_after_the_turns_line_and_before_the_events(tmp_path, repo):
    lines = wake_section(tmp_path, repo, events=2).splitlines()
    at = next(i for i, line in enumerate(lines) if line.startswith("Last 24 h:"))
    assert lines[at + 1].startswith("Turns:")
    assert lines[at + 2] == SKIPPED.format(3)  # 2 and 1; the older wake's 5 is not counted
    assert [line.startswith("- ") for line in lines[at + 3:]] == [True, True]
    assert sum(line.startswith("Skipped") for line in lines) == 1


@pytest.mark.parametrize("repo", ["ergane", "plate-solver"])
def test_no_skipped_line_when_the_last_24_hours_skipped_nothing_or_the_column_is_missing(tmp_path, repo):
    shown = wake_section(tmp_path, repo, events=2).splitlines()
    shown.remove(SKIPPED.format(3))
    for name, options in (("zero", dict(recent=(0, 0))), ("column", dict(column=False))):
        lines = wake_section(tmp_path / name, repo, events=2, **options).splitlines()
        assert not any(line.startswith("Skipped") for line in lines)
        assert lines == shown  # every other line is as spec 286 left it
    assert shown[1] == "Last 24 h: milestone 0, deadline 0, needs_judgment 2."
    assert shown[2] == "Turns: 0 running." and shown[3].startswith("- needs_judgment node_failed node-")


@pytest.mark.parametrize("repo", ["ergane", "plate-solver"])
def test_the_identity_outcome_is_shown_whole_on_the_last_wake_line(tmp_path, repo):
    lines = wake_section(tmp_path, repo, outcome=IDENTITY_OUTCOME, events=2).splitlines()
    assert lines[0].endswith(f"(2 min ago): {IDENTITY_OUTCOME}.") and len(IDENTITY_OUTCOME) == 151
    assert SKIPPED.format(3) in lines


@pytest.mark.parametrize("repo", ["ergane", "plate-solver"])
def test_a_skipped_line_is_dropped_whole_before_the_last_wake_or_turns_line_is_cut(tmp_path, repo):
    ns = load(ROOT / "operator/session-brief.py")
    ns.update(REPO=repo)
    # The folder name lengthens the all-events command, so every machine's temporary folder overflows alike.
    options = dict(outcome=IDENTITY_OUTCOME, hold="h" * 400, events=5)
    path = wake_database(tmp_path / ("w" * 40) / "with" / "operator.db", recent=(2, 1), **options)
    with contextlib.closing(sqlite3.connect(path)) as conn:
        lines = ns["wake_lines"](conn, stamp(NOW - timedelta(minutes=2)), IDENTITY_OUTCOME, NOW)
    turns = next(line for line in lines if line.startswith("Turns:"))
    assert len(turns) == 300 and SKIPPED.format(3) in lines and sum(line.startswith("- ") for line in lines) == 5
    assert lines[0].endswith(IDENTITY_OUTCOME + ".")
    with_skipped = ns["wake_daemon"](path, NOW)
    zero = ns["wake_daemon"](wake_database(tmp_path / ("w" * 40) / "zero" / "operator.db",
                                           recent=(0, 0), **options), NOW)
    assert "Skipped" not in with_skipped and "- needs_judgment" not in with_skipped
    assert len(zero) <= ns["WAKE_MAX_CHARS"] and "+ 5 more events" in zero
    assert "…" in zero  # even without the Skipped line, nothing fits and the Last wake outcome is cut
    # Dropping it whole means it cost neither line a character: the same database at 0 gives this section.
    assert with_skipped.replace(str(path), "@") == zero.replace(str(tmp_path / ("w" * 40) / "zero" / "operator.db"), "@")
