"""US2: repository selection, declared reads, bounds and isolated brief files."""

import ast
import base64
import io
import json
import os
import sqlite3
import stat
import sys
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "operator/session-brief.py"
NOW = datetime(2026, 12, 15, 18, tzinfo=timezone.utc)
LANDED_BOUNDS = "# Owner's bounds\nversion: 1\nallowed: observe\n"
# Captured with the unchanged assignment base, before editing session-brief.py.
BASE_BRIEF = """# Ergane operator brief, 12:00 PM CST Dec 15 (SessionStart: startup)
Built just now from live sources by operator/session-brief.py. Where it disagrees with a compaction summary or the packet, this is newer. If the bounds below are unavailable, treat every action as an ask.

## Operators
There is no seat, so every session in this checkout acts within the bounds below. Queued actions are claimed through rows.py, so two sessions never run one.

## Floor
- Workers: ergane-worker@fixture.service running
- ESCALATIONS PENDING: 1. Each expires on its own clock.
  - waiting since 2026-12-15T17:00Z
- Running workflows: 1; 2 total including escalations
  - WorkGraph building since 2026-12-15T16:00Z
- All running workflows: eval "$(scripts/ergane-env.sh)" && ~/.temporalio/bin/temporal workflow list --namespace factory --query "ExecutionStatus='Running'"
- ergane-buildout tip on GitHub: 12345678; main: 12345678 (promotion is Bryan's)
- Operator checkout: fixture-branch at abcdef12, 1 uncommitted path(s)

## Wake daemon (dry-run)
No wake recorded in @TMP@/ops/operator/operator.db yet. Nothing watches the floor until the timer has run once.

## Bounds (operator/bounds.yaml)
As landed on origin/ergane-buildout. Bryan's file; never edit it. Propose changes as asks.
version: 1
allowed: observe

## Open asks
0 open, oldest first.

## Grants
0 active, newest first.

## Queued actions
none pending

## Work in progress
0 open, latest first.

## Unreconciled prompts
0 not reconciled, in 0 session(s), oldest first.

## Peer drops from plate-solver, last 14 days
0 in the last 14 days, newest first; all: ls -lt @TMP@/ops/plate-solver

## Open PRs
0 open; all: gh pr list --state open --limit 1000 --json number,title,isCrossRepository --jq '.[]|select(.isCrossRepository==false)|[.number,.title]|@tsv'. Touched in the last 30 days, newest first:

## Findings
1 open: 1 warning; all: eval "$(scripts/ergane-env.sh)" && uv run ergane findings list
- warning x2 1d fixture

## Specs
Counts: 1 ready, 1 landed; all: eval "$(scripts/ergane-env.sh)" && uv run ergane spec list specs
Ready (the roadmap dispatches these on its own if it runs): 001
"""
BOUNDS_READ = ["gh", "api", "repos/o/plate-solver/contents/operator/bounds.yaml?ref=main", "--jq", ".content"]
BASE_BOUNDS = """As landed on origin/ergane-buildout. Bryan's file; never edit it. Propose changes as asks.
version: 1
allowed: observe"""


def load_source(path):
    ns = {"__name__": "isolated_operator_source"}
    exec(compile(path.read_text(), "<operator source>", "exec"), ns)
    return ns


class Fixture:
    def __init__(self, root):
        self.root = root
        self.e, self.p = root / "tools-checkout", root / "target"
        for path in (self.e, self.p, root / "fallback"):
            path.mkdir(mode=0o700, exist_ok=True)
            path.chmod(0o700)
        self.local_bounds = self.e / "operator/bounds.yaml"
        self.local_bounds.parent.mkdir()
        self.local_bounds.write_text(LANDED_BOUNDS)
        self.ns = load_source(SOURCE)
        # The gate's sandbox has no password database, so the brief's own login_home is replaced.
        self.ns.update(CHECKOUT=self.e, clock=lambda: NOW, session_process=lambda: None,
                       BRIEF_FALLBACK_ROOT=root / "fallback", login_home=lambda: root / "login-home")
        self.calls = []
        self.landed = LANDED_BOUNDS
        self.bounds_error = None
        self.pr_merged, self.spec_landed = False, False
        self.ns["run"] = self.run
        self.db = self.ns["WAKE_DB"]
        self.db.parent.mkdir(parents=True)
        tree = ast.parse((ROOT / "operator/rows.py").read_text())
        schema = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
                      and any(isinstance(t, ast.Name) and t.id == "ROWS_SCHEMA" for t in n.targets))
        with sqlite3.connect(self.db) as conn:
            conn.executescript(schema)
            conn.execute("CREATE TABLE wakes (wake_id INTEGER PRIMARY KEY, taken_at TEXT, outcome TEXT)")

    def register(self, slug="plate-solver", checkout=None, branch="main", state="active"):
        with sqlite3.connect(self.db) as conn:
            conn.execute("INSERT OR REPLACE INTO operator_repos VALUES (?, ?, ?, ?, ?, 'fixture', NULL)",
                         (slug, str(checkout or self.p), branch, state, NOW.isoformat()))

    def identify(self, slug="plate-solver", github="o/plate-solver"):
        """Record a repository's GitHub repository with 289's rows.py, before a test changes HOME."""
        rows = load_source(ROOT / "operator/rows.py")
        argv = ["repo", "--id", slug, "--checkout", str(self.p), "--landing-branch", "main",
                "--github", github, "--by", "fixture"]
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err:
            assert rows["main"](argv, now=NOW) == 0, err.getvalue()

    def run(self, argv, timeout=20, env_script=False, **kwargs):
        folder = Path(kwargs.get("cwd", self.ns["CHECKOUT"]))
        self.calls.append((list(argv), folder, env_script, kwargs))
        if argv[:3] == ["git", "show", "origin/ergane-buildout:operator/bounds.yaml"] or (
            argv[:2] == ["git", "show"] and argv[2].endswith(":operator/bounds.yaml")
        ):
            if self.bounds_error:
                raise RuntimeError(self.bounds_error)
            return self.landed
        if argv[:2] == ["systemctl", "--user"]:
            return "ergane-worker@fixture.service loaded active running\n"
        if "workflow" in argv and "list" in argv:
            return json.dumps([{"type": {"name": "EscalationWorkflow"},
                                "execution": {"workflowId": "waiting"}, "startTime": "2026-12-15T17:00"},
                               {"type": {"name": "WorkGraph"},
                                "execution": {"workflowId": "building"}, "startTime": "2026-12-15T16:00"}])
        if argv[:2] == ["gh", "api"] and argv[2].endswith("/contents/operator/bounds.yaml?ref=main"):
            if self.bounds_error:
                raise RuntimeError(self.bounds_error)
            return base64.b64encode(self.landed.encode()).decode()
        if argv[:2] == ["gh", "api"]:
            return "12345678abcdef\n"
        if argv == ["git", "branch", "--show-current"]:
            return "fixture-branch\n" if folder == self.e else "target-branch\n"
        if argv == ["git", "rev-parse", "--short=8", "HEAD"]:
            return "abcdef12\n" if folder == self.e else "deadbeef\n"
        if argv == ["git", "status", "--porcelain"]:
            return " M changed.py\n" + (" M target.py\n" if folder != self.e else "")
        if argv[:3] == ["gh", "pr", "list"]:
            return "[]"
        if argv[:5] == ["uv", "run", "--quiet", "ergane", "findings"]:
            return "KEY SEVERITY STATE COUNT AGE\nfixture warning open 2 1d\n"
        if argv[:6] == ["uv", "run", "--quiet", "ergane", "spec", "list"]:
            return "001-first ready\n002-second landed\n"
        if argv[:3] == ["gh", "pr", "view"]:
            return json.dumps({"state": "MERGED" if folder == self.e or self.pr_merged else "OPEN"})
        if argv[:2] == ["git", "show"] and ":specs/" in argv[2]:
            return "---\nstate: " + ("landed" if self.spec_landed else "ready") + "\n---\n"
        raise AssertionError(f"unexpected live read: {argv}")

    def invoke(self, monkeypatch, *args, hook=None):
        self.calls.clear()
        monkeypatch.setattr(sys, "argv", ["-c", "--checkout", str(self.e), *args])
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(
            hook if hook is not None else {"cwd": str(self.p), "source": "startup"})))
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = self.ns["main"]()
        return code, out.getvalue(), err.getvalue()

    def text(self, monkeypatch, *args, hook=None):
        code, out, err = self.invoke(monkeypatch, *args, hook=hook)
        assert (code, err) == (0, "")
        return json.loads(out)["hookSpecificOutput"]["additionalContext"]

    def scoped_asks(self, repo, count):
        with sqlite3.connect(self.db) as conn:
            conn.executemany("INSERT INTO asks VALUES (?, ?, 'fixture', ?, 'open', NULL, NULL, '')",
                             [(f"{repo}-{i}", "question " * 30, NOW.isoformat()) for i in range(count)])
            conn.executemany("INSERT INTO repo_scope VALUES ('ask', ?, ?)",
                             [(f"{repo}-{i}", repo) for i in range(count)])


@pytest.fixture
def fixture(tmp_path, monkeypatch):
    for name, suffix in (("HOME", "home"), ("ERGANE_OPS_DIR", "ops"),
                         ("ERGANE_STATE_HOME", "state"), ("XDG_STATE_HOME", "xdg-state"),
                         ("XDG_RUNTIME_DIR", "run")):
        path = tmp_path / suffix
        path.mkdir(mode=0o700)
        path.chmod(0o700)
        monkeypatch.setenv(name, str(path))
    for name in tuple(os.environ):
        if name.startswith("ERGANE_BRIEF_") or name in (
            "ERGANE_TURN_DIR", "ERGANE_OPERATOR_REPO", "ERGANE_OPERATOR_EXE", "CLAUDE_PROJECT_DIR"
        ):
            monkeypatch.delenv(name, raising=False)
    return Fixture(tmp_path)


def test_repository_membership_and_session_start_title(fixture, monkeypatch):
    fixture.register()
    code, out, err = fixture.invoke(monkeypatch, "--repo", "plate-solver")
    assert (code, err) == (0, "")
    payload = json.loads(out)
    assert payload["hookSpecificOutput"]["additionalContext"].startswith(
        "# plate-solver operator brief, 12:00 PM CST Dec 15 (SessionStart: startup)\n")
    assert payload["systemMessage"].startswith("plate-solver operator brief loaded (")
    for cwd in (fixture.e, fixture.p / "inside"):
        assert fixture.invoke(monkeypatch, "--repo", "plate-solver", hook={"cwd": str(cwd)}) == (0, "", "")
        assert fixture.calls == []
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(fixture.p))
    text = fixture.text(monkeypatch, "--repo", "plate-solver", hook={
        "cwd": str(fixture.p / "inside"), "hook_event_name": "SessionStart", "source": "resume"})
    assert "(SessionStart: resume)" in text
    for part, heading in (("rows", "part 2 of 3: open rows"), ("summaries", "part 3 of 3: live summaries")):
        assert fixture.text(monkeypatch, "--repo", "plate-solver", "--part", part).startswith(
            f"# plate-solver operator brief, {heading}\n")


@pytest.mark.parametrize("state", [None, "closed"])
@pytest.mark.parametrize("mode,code", [(None, 0), ("--sizes", 2), ("--text", 2)])
def test_inactive_repository_refuses_without_live_reads_or_writes(fixture, monkeypatch, state, mode, code):
    if state:
        fixture.register(state=state)
    before = snapshot(fixture.root)
    result, out, err = fixture.invoke(monkeypatch, "--repo", "plate-solver", *([mode] if mode else []))
    assert (result, out) == (code, "")
    assert err == ("session-brief: plate-solver is not an active operator repository; "
                   "ergane operator install adds one\n")
    assert fixture.calls == [] and snapshot(fixture.root) == before


def test_home_defaults_match_the_pasted_base_even_with_a_misleading_home_row(fixture, monkeypatch):
    expected = BASE_BRIEF.replace("@TMP@", str(fixture.root))
    for registered in (False, True):
        if registered:
            fixture.register("ergane", fixture.root / "wrong", "wrong-branch")
        for args in ((), ("--repo", "ergane")):
            code, out, err = fixture.invoke(monkeypatch, *args, hook={"cwd": str(fixture.e), "source": "startup"})
            assert (code, err) == (0, "")
            payload = json.loads(out)
            assert payload["hookSpecificOutput"]["additionalContext"] == expected
            assert payload["systemMessage"].startswith("Ergane operator brief loaded (")
            assert all(not kwargs for _, _, _, kwargs in fixture.calls)
            for part, heading in (("rows", "part 2 of 3: open rows"), ("summaries", "part 3 of 3: live summaries")):
                assert fixture.text(monkeypatch, *args, "--part", part, hook={"cwd": str(fixture.e)}).startswith(
                    f"# Ergane operator brief, {heading}\n")
            code, report, err = fixture.invoke(monkeypatch, *args, "--sizes")
            assert (code, err) == (0, "")
            assert report.startswith("# Ergane operator brief sizes, 12:00 PM CST Dec 15\n")


@pytest.mark.parametrize("where,slug", [("target", "plate-solver"), ("target/inside", "plate-solver"),
                                         ("target/nested/inside", "nested"), ("tools-checkout/inside", "Ergane"),
                                         ("home-worktree", "Ergane"), ("closed", "Ergane"), ("/", "Ergane")])
def test_repo_dir_uses_the_nearest_active_checkout_or_home(fixture, monkeypatch, where, slug):
    fixture.register()
    fixture.register("nested", fixture.p / "nested")
    fixture.register("closed", fixture.root / "closed", state="closed")
    # A fake linked worktree outside E is still a home fallback, never inferred as a target.
    worktree = fixture.root / "home-worktree"
    worktree.mkdir()
    (worktree / ".git").write_text("gitdir: tools-checkout/.git/worktrees/example\n")
    folder = Path(where) if where == "/" else fixture.root / where
    code, report, err = fixture.invoke(monkeypatch, "--repo-dir", str(folder), "--sizes")
    assert (code, err) == (0, "")
    assert report.startswith(f"# {slug} operator brief sizes, ")


def snapshot(root):
    return {str(p.relative_to(root)): (p.read_bytes(), p.stat().st_mode, p.stat().st_mtime_ns)
            if p.is_file() else None for p in root.rglob("*")}


def bounds_part(fixture, monkeypatch, repo):
    code, out, err = fixture.invoke(monkeypatch, "--repo", repo, "--text")
    assert (code, err) == (0, "")
    assert "If the bounds below are unavailable, treat every action as an ask." in out
    return out.split("## Bounds (operator/bounds.yaml)\n", 1)[1].split("\n## ", 1)[0].rstrip()


def test_repository_reads_and_all_commands_name_their_folder(fixture, monkeypatch):
    # Since 289 US6 plate-solver's bounds are read through GitHub, from its recorded repository.
    fixture.register()
    fixture.identify()
    real_glob = Path.glob
    def no_peer_reads(path, *args, **kwargs):
        assert path != fixture.ns["PEER_DROPS"]
        return real_glob(path, *args, **kwargs)
    with monkeypatch.context() as guard:
        guard.setattr(Path, "glob", no_peer_reads)
        text = fixture.text(monkeypatch, "--repo", "plate-solver")
    expected = [
        (["systemctl", "--user", "list-units", "ergane-worker@*", "--no-legend", "--plain"], fixture.e, True),
        ([str(fixture.ns["TEMPORAL"]), "workflow", "list", "--namespace", "factory", "--query",
          "ExecutionStatus='Running'", "--limit", "1000", "-o", "json"], fixture.e, True),
        (["gh", "api", "repos/{owner}/{repo}/branches/main", "--jq", ".commit.sha"], fixture.p, False),
        (["git", "branch", "--show-current"], fixture.p, False),
        (["git", "rev-parse", "--short=8", "HEAD"], fixture.p, False),
        (["git", "status", "--porcelain"], fixture.p, False),
        (BOUNDS_READ, fixture.e, False),
        (["gh", "pr", "list", "--state", "open", "--limit", "1000", "--json",
          "number,title,isDraft,mergeStateStatus,updatedAt,isCrossRepository"], fixture.p, False),
        (["uv", "run", "--quiet", "ergane", "findings", "list"], fixture.e, True),
        (["uv", "run", "--quiet", "ergane", "spec", "list", str(fixture.p / "specs")], fixture.e, True),
    ]
    assert [(a, folder, env) for a, folder, env, _ in fixture.calls] == expected
    gh_env = {"PATH": "/usr/bin:/bin", "HOME": str(fixture.root / "login-home"),
              "XDG_RUNTIME_DIR": f"/run/user/{os.getuid()}",
              "DBUS_SESSION_BUS_ADDRESS": f"unix:path=/run/user/{os.getuid()}/bus"}
    assert all(kwargs == ({"cwd": fixture.p} if folder == fixture.p else
                          {"fixed_env": gh_env} if argv == BOUNDS_READ else {})
               for argv, folder, _, kwargs in fixture.calls)
    assert "- Workers (host-wide):" in text and "- ESCALATIONS PENDING (host-wide):" in text
    assert "- Running workflows (host-wide):" in text
    assert "- main tip on GitHub: 12345678\n" in text
    assert "promotion is Bryan's" not in text
    assert "- Operator checkout: target-branch at deadbeef, 2 uncommitted path(s)" in text
    assert "1 open (host-wide): 1 warning" in text
    assert "## Peer drops" not in text
    assert f"all: cd {fixture.p} && {fixture.ns['ALL_PRS']}" in text
    assert f"All running workflows: cd {fixture.e} && {fixture.ns['ALL_WORKFLOWS']}" in text
    assert f"all: cd {fixture.e} && {fixture.ns['ALL_FINDINGS']}" in text
    assert f"all: cd {fixture.e} && " in text
    assert f"uv run ergane spec list {fixture.p / 'specs'}" in text
    assert "As landed on main in o/plate-solver on GitHub. Bryan's file; never edit it. Propose changes as asks." in text
    # A missing landed bounds read never falls back to another repository's working tree.
    local = fixture.p / "operator/bounds.yaml"
    local.parent.mkdir()
    local.write_text("unsafe working copy")
    fixture.bounds_error = "fixture refused landed read"
    body = bounds_part(fixture, monkeypatch, "plate-solver")
    assert body == "unavailable: RuntimeError: fixture refused landed read"
    assert "unsafe working copy" not in body


def test_non_main_repository_tip_includes_the_promotion_branch(fixture, monkeypatch):
    fixture.register(branch="release")
    text = fixture.text(monkeypatch, "--repo", "plate-solver")
    assert "- release tip on GitHub: 12345678; main: 12345678 (promotion is Bryan's)" in text
    apis = [(a[2], folder) for a, folder, _, _ in fixture.calls if a[:2] == ["gh", "api"]]
    assert apis == [("repos/{owner}/{repo}/branches/release", fixture.p),
                    ("repos/{owner}/{repo}/branches/main", fixture.p)]


@pytest.mark.parametrize("repo", ["ergane", "plate-solver"])
@pytest.mark.parametrize("ops", [None, "", "explicit-ops"])
def test_bounds_fill_both_names_from_the_environment_before_comparison(fixture, monkeypatch, repo, ops):
    # 289 US6: plate-solver's text is served as base64 through its GitHub read.
    fixture.register()
    fixture.identify()
    home = str(fixture.root / "placeholder-home")
    monkeypatch.setenv("HOME", home)
    if ops is None:
        monkeypatch.delenv("ERGANE_OPS_DIR")
    else:
        monkeypatch.setenv("ERGANE_OPS_DIR", str(fixture.root / ops) if ops else "")
    filled_ops = str(fixture.root / ops) if ops else home + "/ergane-ops"
    fixture.landed = "# ${HOME} and ${ERGANE_OPS_DIR}\npaths: ${HOME}/.cache ${ERGANE_OPS_DIR}\n"
    for local in (fixture.landed, f"# {home} and {filled_ops}\npaths: {home}/.cache {filled_ops}\n"):
        fixture.local_bounds.write_text(local)
        body = bounds_part(fixture, monkeypatch, repo)
        assert f"paths: {home}/.cache {filled_ops}" in body
        assert "${" not in body and "This checkout's copy differs" not in body


@pytest.mark.parametrize("repo", ["ergane", "plate-solver"])
@pytest.mark.parametrize("home", [None, ""])
@pytest.mark.parametrize("text,cause", [
    ("# ${NOSUCH}\nallowed: observe", "unknown placeholder ${NOSUCH}"),
    ("${HOME} ${OTHER}", "unknown placeholder ${OTHER}"),
    ("$5 ${HOME}", "a $ that begins no placeholder"),
    ("${FOO} $5", "unknown placeholder ${FOO}"),
    ("$$", "a $ that begins no placeholder"),
    ("$HOME", "a $ that begins no placeholder"),
    ("${}", "a $ that begins no placeholder"),
    ("${X-Y}", "a $ that begins no placeholder"),
    ("${HOME}", "HOME is not set"),
    ("${ERGANE_OPS_DIR}", "HOME is not set"),
])
def test_whole_bounds_validation_precedes_comments_home_and_fallback(
    fixture, monkeypatch, repo, home, text, cause,
):
    # 289 US6: plate-solver's text is served as base64 through its GitHub read.
    fixture.register()
    fixture.identify()
    if home is None:
        monkeypatch.delenv("HOME")
    else:
        monkeypatch.setenv("HOME", home)
    # Even an explicit ops value must not bypass the HOME requirement.
    monkeypatch.setenv("ERGANE_OPS_DIR", str(fixture.root / "explicit"))
    fixture.landed = text
    assert bounds_part(fixture, monkeypatch, repo) == f"unavailable: ValueError: {cause}"


@pytest.mark.parametrize("text,cause", [("# ${UNKNOWN}\nallowed: observe", "unknown placeholder ${UNKNOWN}"),
                                       ("# cost $5\nallowed: observe", "a $ that begins no placeholder")])
def test_invalid_comment_is_unavailable_even_with_home_set(fixture, monkeypatch, text, cause):
    fixture.landed = text
    assert bounds_part(fixture, monkeypatch, "ergane") == f"unavailable: ValueError: {cause}"


def test_home_bounds_keep_the_pinned_text_and_compare_filled_copies(fixture, monkeypatch):
    assert bounds_part(fixture, monkeypatch, "ergane") == BASE_BOUNDS.replace("@TMP@", str(fixture.root))
    monkeypatch.setenv("ERGANE_OPS_DIR", "")
    fixture.landed = "path: ${ERGANE_OPS_DIR}\n"
    for local in (fixture.landed, f"path: {os.environ['HOME']}/ergane-ops\n"):
        fixture.local_bounds.write_text(local)
        assert "This checkout's copy differs" not in bounds_part(fixture, monkeypatch, "ergane")
    for local in ("path: ${NOSUCH}\n", "path: something-else\n"):
        fixture.local_bounds.write_text(local)
        assert "This checkout's copy differs; the landed one binds." in bounds_part(fixture, monkeypatch, "ergane")
    fixture.bounds_error = "fixture missing landed file"
    fixture.local_bounds.write_text("path: ${ERGANE_OPS_DIR}\n")
    body = bounds_part(fixture, monkeypatch, "ergane")
    assert body.startswith("Not on origin/ergane-buildout yet; showing this checkout's copy.")
    assert f"path: {os.environ['HOME']}/ergane-ops" in body


def test_pr_and_spec_done_checks_use_the_repository_but_epics_use_the_host(fixture, monkeypatch):
    fixture.register()
    rows = load_source(ROOT / "operator/rows.py")
    for row_id, condition in (("target-pr", {"pr": 12, "state": "MERGED"}),
                              ("target-spec", {"spec": "012-target", "state": "landed"})):
        assert rows["main"](["work", "--id", row_id, "--repo", "plate-solver", "--by", "fixture",
                             "--what", "target work", "--where", "PR12", "--next", "wait",
                             "--done-when", json.dumps(condition)], now=NOW) == 0
    text = fixture.text(monkeypatch, "--repo", "plate-solver")
    assert "- target-pr" in text and "- target-spec" in text
    assert "DONE — close it" not in text and "done checks could not be read" not in text
    assert (["gh", "pr", "view", "12", "--json", "state"], fixture.p, False, {"cwd": fixture.p}) in fixture.calls
    assert (["git", "show", "origin/main:specs/012-target/spec.md"], fixture.p, False,
            {"cwd": fixture.p}) in fixture.calls
    # The negative control's merged answer belongs to E and must not complete P's row.
    assert json.loads(fixture.run(["gh", "pr", "view", "12", "--json", "state"], cwd=fixture.e))["state"] == "MERGED"
    fixture.pr_merged, fixture.spec_landed = True, True
    completed = fixture.text(monkeypatch, "--repo", "plate-solver")
    assert "- target-pr DONE — close it" in completed and "- target-spec DONE — close it" in completed
    original = fixture.ns["run"]
    def epic_read(argv, timeout=20, env_script=False, **kwargs):
        fixture.calls.append((argv, Path(kwargs.get("cwd", fixture.e)), env_script, kwargs))
        if "describe" in argv:
            return json.dumps({"workflowExecutionInfo": {"status": "WORKFLOW_EXECUTION_STATUS_COMPLETED"}})
        if "result" in argv:
            return json.dumps({"result": {"epic_state": "COMPLETED"}})
        return original(argv, timeout, env_script, **kwargs)
    fixture.ns["run"] = epic_read
    fixture.calls.clear()
    assert fixture.ns["done_condition"]({"epic": "host-workflow", "status": "COMPLETED"})
    assert all(folder == fixture.e and env and not kwargs for _, folder, env, kwargs in fixture.calls)


def test_sizes_from_any_folder_is_read_only_and_names_the_repository(fixture, monkeypatch):
    fixture.register()
    unrelated = fixture.root / "unrelated"
    unrelated.mkdir()
    monkeypatch.chdir(unrelated)
    before = snapshot(fixture.root)
    code, report, err = fixture.invoke(monkeypatch, "--sizes", "--repo", "plate-solver", hook={"cwd": "/"})
    assert (code, err) == (0, "")
    assert report.startswith("# plate-solver operator brief sizes, 12:00 PM CST Dec 15\n")
    assert "| Section | Characters | Tokens | Items |" in report
    assert "\n\n# plate-solver operator brief, 12:00 PM CST Dec 15\n" in report
    assert snapshot(fixture.root) == before


def test_slugged_files_keep_both_repositories_apart(fixture, monkeypatch):
    fixture.register()
    for repo in ("plate-solver", "ergane"):
        fixture.scoped_asks(repo, 1100)
    folder = fixture.root / "run/ergane-brief"
    original = fixture.ns["write_brief_file"]
    def write_with_fixed_mtime(*args):
        spill = original(*args)
        if spill.written:
            os.utime(spill.path, (NOW.timestamp(), NOW.timestamp()))
        return spill
    monkeypatch.setitem(fixture.ns, "write_brief_file", write_with_fixed_mtime)
    for repo in ("plate-solver", "ergane", "plate-solver"):
        others = [p for p in folder.glob("*.md") if f".{repo}." not in p.name]
        before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in others}
        # Guard content opens and descriptor mutations, while permitting cleanup's metadata reads.
        with monkeypatch.context() as guard:
            real_open, path_open = os.open, Path.open
            unlink, replace = os.unlink, os.replace
            def check(name):
                assert Path(name).name not in {p.name for p in others}
            def checked_open(name, *args, **kwargs):
                check(name)
                return real_open(name, *args, **kwargs)
            def checked_path_open(path, *args, **kwargs):
                check(path)
                return path_open(path, *args, **kwargs)
            def checked_unlink(name, *args, **kwargs):
                check(name)
                return unlink(name, *args, **kwargs)
            def checked_replace(src, dest, *args, **kwargs):
                check(src)
                check(dest)
                return replace(src, dest, *args, **kwargs)
            guard.setattr(os, "open", checked_open)
            guard.setattr(Path, "open", checked_path_open)
            guard.setattr(os, "unlink", checked_unlink)
            guard.setattr(os, "replace", checked_replace)
            for part in ("rows", None):
                args = ("--part", part) if part else ()
                text = fixture.text(monkeypatch, "--repo", repo, *args, hook={"cwd": str(
                    fixture.e if repo == "ergane" else fixture.p), "source": "startup"})
                name = f"brief-rows.{repo}.md" if part else f"brief.{repo}.md"
                assert "more in " + str(folder / name) in text
                expected_repo = " --repo plate-solver" if repo == "plate-solver" else ""
                assert f'--checkout "$PWD"{expected_repo} --sizes < /dev/null' in text
        assert {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in others} == before
        for prefix in ("brief", "brief-rows"):
            file = folder / f"{prefix}.{repo}.md"
            assert stat.S_IMODE(file.stat().st_mode) == 0o600
            assert f"- {repo}-1099 " in file.read_text()
        assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    assert sorted(p.name for p in folder.iterdir()) == [
        "brief-rows.ergane.md", "brief-rows.plate-solver.md", "brief.ergane.md", "brief.plate-solver.md"]


@pytest.mark.parametrize("repo", ["ergane", "plate-solver"])
@pytest.mark.parametrize("mode", ["no-folder", "failed-write", "turn", "text"])
def test_every_fallback_notice_prints_its_own_sizes_command(fixture, monkeypatch, repo, mode):
    fixture.register()
    fixture.scoped_asks(repo, 1100)
    folder = fixture.root / "run/ergane-brief"
    if mode == "no-folder":
        (fixture.root / "run").chmod(0o755)
        (fixture.root / "fallback").chmod(0o777)  # no sticky bit; unusable fallback parent
    elif mode == "failed-write":
        folder.mkdir(mode=0o700)
        folder.chmod(0o700)
        (folder / f".brief-rows.{repo}.md.{os.getpid()}.tmp").mkdir()
    elif mode == "turn":
        monkeypatch.setenv("ERGANE_TURN_DIR", str(fixture.root / "turn"))
    before = snapshot(fixture.root)
    args = ("--text",) if mode == "text" else ()
    code, out, err = fixture.invoke(monkeypatch, "--repo", repo, "--part", "rows", *args,
                                    hook={"cwd": str(fixture.e if repo == "ergane" else fixture.p)})
    assert (code, err) == (0, "")
    text = out if mode == "text" else json.loads(out)["hookSpecificOutput"]["additionalContext"]
    expected_repo = " --repo plate-solver" if repo == "plate-solver" else ""
    assert f'--checkout "$PWD"{expected_repo} --sizes < /dev/null' in text
    assert "--repo ergane" not in text
    assert f"brief-rows.{repo}.md" in text or mode == "no-folder"
    assert snapshot(fixture.root) == before


def test_cleanup_fullmatches_only_expired_slugged_or_legacy_brief_files(fixture, monkeypatch):
    fixture.register()
    folders = fixture.ns["brief_dirs"]()
    expired = ("brief.md", "brief-rows.md", ".brief.md.1.tmp", ".brief-rows.md.2.tmp",
               "brief.ergane.md", "brief-rows.plate-solver.md", ".brief.plate-solver.md.5.tmp",
               ".brief-rows.a_b.c-d.md.6.tmp")
    keep = (".brief.ergane.md", "brief.ergane.md.5.tmp", "brief.UPPER.md", "brief..md",
            "brief.md\n", "notes", "brief." + "a" * 65 + ".md")
    before_files = []
    for folder in folders:
        folder.mkdir(mode=0o700)
        folder.chmod(0o700)
        for name in (*expired, *keep, "brief.young.md", "brief.boundary.md"):
            file = folder / name
            file.write_text("fixture")
            age = 23 * 3600 if name == "brief.young.md" else 86400 if name == "brief.boundary.md" else 90000
            os.utime(file, (NOW.timestamp() - age, NOW.timestamp() - age))
            before_files.append((file, file.read_bytes(), file.stat().st_mtime_ns))
        target = folder / "notes"
        (folder / "brief.symlink.md").symlink_to(target)
        (folder / "brief.directory.md").mkdir()
    fixture.text(monkeypatch, "--repo", "plate-solver")
    for file, content, mtime in before_files:
        if file.name in expired:
            assert not file.exists()
        else:
            assert (file.read_bytes(), file.stat().st_mtime_ns) == (content, mtime)
    for folder in folders:
        assert (folder / "brief.symlink.md").is_symlink()
        assert (folder / "brief.directory.md").is_dir()
    assert "brief.<slug>.md" in (ROOT / "operator/README.md").read_text()
    assert "brief-rows.<slug>.md" in (ROOT / "operator/README.md").read_text()


def test_run_uses_the_explicit_checkout_and_evaluates_its_env_script(fixture, monkeypatch):
    ns = load_source(SOURCE)
    ns["CHECKOUT"] = fixture.e
    calls = []
    def process(argv, **kwargs):
        calls.append((argv, kwargs))
        return SimpleNamespace(returncode=0, stdout="fixture output", stderr="")
    monkeypatch.setattr(ns["subprocess"], "run", process)
    assert ns["run"](["git", "status", "--porcelain"], cwd=fixture.p) == "fixture output"
    assert calls[-1][1]["cwd"] == fixture.p
    assert calls[-1][0] == ["git", "status", "--porcelain"]
    ns["run"](["uv", "run", "ergane", "findings", "list"], env_script=True)
    assert calls[-1][1]["cwd"] == fixture.e
    assert calls[-1][0] == ["bash", "-c", 'eval "$(scripts/ergane-env.sh)" >/dev/null 2>&1 && exec "$@"',
                             "_", "uv", "run", "ergane", "findings", "list"]


def test_repository_selection_reads_old_or_missing_stores_without_creating_them(fixture, monkeypatch):
    with sqlite3.connect(fixture.db) as conn:
        conn.execute("DROP TABLE operator_repos")
    for exists in (True, False):
        if not exists:
            fixture.db.unlink()
        before = snapshot(fixture.root)
        assert fixture.invoke(monkeypatch, "--repo", "plate-solver")[0:2] == (0, "")
        assert fixture.invoke(monkeypatch, "--repo-dir", str(fixture.p), "--sizes")[1].startswith(
            "# Ergane operator brief sizes, ")
        assert snapshot(fixture.root) == before


@pytest.mark.parametrize("repo", ["ergane", "plate-solver"])
@pytest.mark.parametrize("home", [None, ""])
@pytest.mark.parametrize("ops", [None, ""])
def test_missing_home_prevents_the_ops_fallback(fixture, monkeypatch, repo, home, ops):
    # 289 US6: plate-solver's text is served as base64 through its GitHub read.
    fixture.register()
    fixture.identify()
    for name, value in (("HOME", home), ("ERGANE_OPS_DIR", ops)):
        if value is None:
            monkeypatch.delenv(name)
        else:
            monkeypatch.setenv(name, value)
    fixture.landed = "path: ${ERGANE_OPS_DIR}\n"
    assert bounds_part(fixture, monkeypatch, repo) == "unavailable: ValueError: HOME is not set"


@pytest.mark.parametrize("repo", ["ergane", "plate-solver"])
def test_wake_overflow_all_events_command_names_its_folder(fixture, monkeypatch, repo):
    fixture.register()
    fixture.invoke(monkeypatch, "--repo", repo, "--sizes")
    lines = ["Last wake: fixture.", *("- event " + "x" * 300 for _ in range(20))]
    text = fixture.ns["fit_wake"](lines, 20, fixture.db)
    prefix = f"cd {fixture.e} && " if repo != "ergane" else ""
    assert f'all: {prefix}sqlite3 -readonly {fixture.db} "SELECT * FROM events ORDER BY rowid DESC"' in text
    assert len(text) <= fixture.ns["WAKE_MAX_CHARS"]
