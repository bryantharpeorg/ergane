"""US11: packaged briefs and session hooks need no Ergane checkout."""

import base64
import contextlib
import io
import json
import os
import shlex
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
BOUNDS_READ = ["gh", "api", "repos/o/plate-solver/contents/operator/bounds.yaml?ref=main", "--jq", ".content"]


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
        with contextlib.closing(sqlite3.connect(self.db)) as conn, conn:
            conn.executescript(load(ROOT / "operator/wake.py")["SCHEMA"])
            conn.execute("INSERT INTO wakes (taken_at, outcome) VALUES (?, 'ok')", (NOW.isoformat(),))
            conn.execute("INSERT INTO events VALUES ('target-event', 1, 'needs_judgment', "
                         "'node_failed', 'target-node', 'plate-solver', '{}', 'start an ordinary turn')")
        self.ns = load(BRIEF)
        # The gate's sandbox has no password database, so the brief's own login_home is replaced.
        self.ns.update(clock=lambda: NOW, session_process=lambda: None,
                       BRIEF_FALLBACK_ROOT=root / "fallback", login_home=lambda: root / "login-home")
        (root / "fallback").mkdir(mode=0o700)
        self.calls, self.fixed = [], []
        self.ns["run"] = self.run
        self.hook_ns = load(HOOK)
        original = self.hook_ns["load_rows"]

        def fixed_rows(checkout, rows_file):
            namespace = original(checkout, rows_file)
            main = namespace["main"]
            namespace["main"] = lambda argv: main(argv, now=NOW)
            return namespace

        self.hook_ns.update(load_rows=fixed_rows, process_start=lambda pid: "fixture-start")
        self.hook_calls = []

        def hook_run(argv, cwd):
            self.hook_calls.append((argv, cwd))
            pytest.fail("the hook must load the named rows file, not git show")

        self.hook_ns["run"] = hook_run

    def write(self, *args):
        code, out, err = capture(lambda: self.rows["main"]([*args, "--by", "fixture"], now=NOW))
        assert (code, err) == (0, ""), err
        return out.strip()

    def query(self, sql, params=()):
        with contextlib.closing(sqlite3.connect(self.db)) as conn, conn:
            return conn.execute(sql, params).fetchall()

    def run(self, argv, timeout=20, env_script=False, cwd=None, fixed_env=None):
        folder = self.ns["CHECKOUT"] if cwd is None else cwd
        self.calls.append((argv, folder, env_script))
        if fixed_env is not None:
            self.fixed.append((argv, fixed_env))
        if argv == BOUNDS_READ:
            return base64.b64encode(b"version: 1\nallowed: observe\n").decode()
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
            return json.dumps([dict(number=12, title="target PR", isDraft=False,
                                    mergeStateStatus="CLEAN", updatedAt=NOW.isoformat(),
                                    isCrossRepository=False)])
        if argv[:3] == ["gh", "pr", "view"]:
            return '{"state":"MERGED"}'
        if argv[:2] == ["git", "show"] and ":specs/" in argv[2]:
            return "---\nstate: landed\n---\n"
        if argv[:2] == ["systemctl", "--user"] or argv[0] == "uv":
            return ""
        if "workflow" in argv:
            return "[]"
        raise AssertionError(f"unexpected live read: {argv}")

    def brief(self, *args, hook=None):
        self.calls.clear()
        self.monkeypatch.setattr(sys, "argv", ["-c", *args])
        self.monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(
            hook if hook is not None else {"cwd": str(self.p), "source": "startup"})))
        return capture(self.ns["main"])

    def hook(self, event, *, checkout=None, repo="plate-solver", cwd=None, **extra):
        args = ["--rows-file", str(ROWS)]
        if checkout is not None:
            args += ["--checkout", str(checkout)]
        if repo is not None:
            args += ["--repo", repo]
        payload = dict(cwd=str(cwd or self.p), session_id="target-session",
                       hook_event_name=event, transcript_path=str(self.root / "session.jsonl"), **extra)
        self.monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
        return capture(lambda: self.hook_ns["main"](args))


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


@pytest.mark.parametrize("selector", ["--repo", "--repo-dir"])
@pytest.mark.parametrize("mode", ["--sizes", "--text", "hook"])
def test_a_registered_repository_brief_needs_no_ergane_checkout(fixture, selector, mode):
    f = fixture
    # 289 US6: with a GitHub repository recorded, the Bounds read goes through GitHub, in / without a checkout.
    f.write("repo", "--id", "plate-solver", "--checkout", str(f.p), "--landing-branch", "main",
            "--github", "o/plate-solver")
    f.write("ask", "--repo", "plate-solver", "--id", "target-ask", "--question", "target question")
    f.write("grant", "--repo", "plate-solver", "--id", "target-grant", "--action", "observe",
            "--scope", "target scope", "--source", "Bryan")
    f.write("work", "--repo", "plate-solver", "--id", "target-work", "--what", "target work",
            "--where", str(f.p), "--next", "review")
    assert f.hook("UserPromptSubmit", prompt_id="prompt-one")[0] == 0
    args = [selector, "plate-solver" if selector == "--repo" else str(f.p / "nested")]
    code, out, err = f.brief(*args, *([] if mode == "hook" else [mode]))
    assert (code, err) == (0, "")
    if mode == "hook":
        out = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert "# plate-solver operator brief," in out
    for label in ("Workers (host-wide)", "Escalations pending (host-wide)",
                  "Running workflows (host-wide)"):
        assert f"- {label}: unavailable: no Ergane checkout" in section(out, "Floor")
    assert "- main tip on GitHub: 12345678" in out
    assert "- Operator checkout: target-branch at deadbeef, 1 uncommitted path(s)" in out
    for title in ("Findings", "Specs"):
        assert section(out, title) == "unavailable: no Ergane checkout"
    assert "- target-ask (" in section(out, "Open asks")
    assert "target-grant" in section(out, "Grants")
    assert "target-work" in section(out, "Work in progress")
    assert section(out, "Queued actions") == "none pending"
    assert "target-session" in section(out, "Unreconciled prompts")
    assert "#12 CLEAN" in section(out, "Open PRs")
    assert "There is no seat" in section(out, "Operators")
    assert section(out, "Bounds (operator/bounds.yaml)").startswith(
        "As landed on main in o/plate-solver on GitHub. Bryan's file; never edit it.")
    assert "## Peer drops" not in out
    assert "needs_judgment 1" in section(out, "Wake daemon (dry-run)")
    assert "target-node" in section(out, "Wake daemon (dry-run)")
    assert f.calls
    gh_env = {"PATH": "/usr/bin:/bin", "HOME": str(f.root / "login-home"),
              "XDG_RUNTIME_DIR": f"/run/user/{os.getuid()}",
              "DBUS_SESSION_BUS_ADDRESS": f"unix:path=/run/user/{os.getuid()}/bus"}
    assert [(cwd, env) for argv, cwd, env in f.calls if argv == BOUNDS_READ] == [(Path("/"), False)]
    assert f.fixed == [(BOUNDS_READ, gh_env)]
    assert all(cwd == f.p and not env and argv[0] != "uv" for argv, cwd, env in f.calls if argv != BOUNDS_READ)


@pytest.mark.parametrize("selection", ["home", "fallback", "neither"])
def test_the_home_brief_still_refuses_without_a_checkout(fixture, selection):
    f = fixture
    args = {"home": ["--repo", "ergane"], "fallback": ["--repo-dir", str(f.root)], "neither": []}
    code, out, err = f.brief(*args[selection])
    assert code == 2 and out == "" and "--checkout" in err
    assert f.calls == []


def test_only_pr_and_spec_done_conditions_read_the_repository_without_a_checkout(fixture):
    f = fixture
    for name, condition in (("epic", {"epic": "target-epic", "status": "COMPLETED"}),
                            ("pr", {"pr": 12, "state": "MERGED"}),
                            ("spec", {"spec": "001-example", "state": "landed"})):
        f.write("work", "--repo", "plate-solver", "--id", name, "--what", name,
                "--where", str(f.p), "--next", "review", "--done-when", json.dumps(condition))
    code, out, err = f.brief("--repo", "plate-solver", "--sizes")
    assert (code, err) == (0, "")
    body = section(out, "Work in progress")
    assert "- pr DONE" in body and "- spec DONE" in body
    assert "- epic DONE" not in body and "1 done checks could not be read." in body
    assert any(argv[:3] == ["gh", "pr", "view"] for argv, _, _ in f.calls)
    assert any(argv[:3] == ["git", "show", "origin/main:specs/001-example/spec.md"]
               for argv, _, _ in f.calls)
    assert all(cwd == f.p and not env and argv[0] != "uv" for argv, cwd, env in f.calls)


def test_no_checkout_never_uses_its_ambient_default_for_a_command_or_folder(fixture, monkeypatch):
    f = fixture
    assert f.brief("--repo", "plate-solver", "--sizes")[0] == 0
    monkeypatch.setattr(f.ns["subprocess"], "run", lambda *a, **kw: pytest.fail("ambient command"))
    source_run = load(BRIEF)["run"]
    # Exercise the real runner with the no-checkout state main established.
    source_run.__globals__.update(HAS_CHECKOUT=False)
    with pytest.raises(RuntimeError, match="no Ergane checkout"):
        source_run(["git", "status"])
    with pytest.raises(RuntimeError, match="no Ergane checkout"):
        source_run(["uv", "run", "ergane"], cwd=f.p, env_script=True)
    f.ns["CHECKOUT"] = f.root
    folder = f.root / "brief-folder"
    fd, reason = f.ns["open_brief_dir"](folder, create=True)
    assert fd is not None, reason
    os.close(fd)


@pytest.mark.parametrize("repo", [None, "ergane"])
def test_the_home_hook_still_refuses_without_recording(fixture, repo):
    before = fixture.db.read_bytes()
    for event in ("UserPromptSubmit", "Stop", "SessionEnd"):
        code, out, err = fixture.hook(event, repo=repo)
        assert code == 0 and out == "" and err
    assert fixture.db.read_bytes() == before
    assert fixture.hook_calls == []


def test_checkout_free_hook_membership_is_resolved_before_loading_rows(fixture):
    f = fixture
    f.hook_ns["load_rows"] = lambda *a: pytest.fail("nonmember loaded rows")
    assert f.hook("UserPromptSubmit", cwd=f.e) == (0, "", "")
    assert f.hook("UserPromptSubmit", repo="missing") == (0, "", "")
    f.write("close-repo", "--id", "plate-solver")
    assert f.hook("UserPromptSubmit") == (0, "", "")


@pytest.mark.parametrize("has_checkout", [False, True])
@pytest.mark.parametrize("packaged", [False, True])
def test_prompt_stop_and_end_use_the_same_rows_and_print_the_running_copy(
    fixture, monkeypatch, has_checkout, packaged
):
    f = fixture
    executable = str(f.root / "a tool's bin/ergane")
    if packaged:
        monkeypatch.setenv("ERGANE_OPERATOR_EXE", executable)
    checkout = f.e if has_checkout else None
    code, out, err = f.hook("UserPromptSubmit", checkout=checkout, prompt_id="prompt-one")
    assert (code, err) == (0, "")
    assert json.loads(out)["hookSpecificOutput"]["additionalContext"] == (
        "This prompt is operator prompt #1 in operator.db.")
    assert f.query("SELECT session_id, prompt_id, submitted_at FROM prompts") == [
        ("target-session", "prompt-one", "2026-12-15T18:00:00Z")]
    code, out, err = f.hook("Stop", checkout=checkout, background_tasks=["fixture-task"])
    assert (code, err) == (0, "")
    stop = json.loads(out)
    assert stop["decision"] == "block"
    prefix = (f"{shlex.quote(executable if packaged else 'ergane')} operator run rows"
              if packaged or not has_checkout else
              f'cd {shlex.quote(str(f.e))} && '
              's="$(git show origin/ergane-buildout:operator/rows.py)" && python3 -I -c "$s"')
    assert f'you have read: {prefix} reconcile --session target-session --through <number> --by "<your name>". ' in stop["reason"]
    assert "--checkout" not in stop["reason"]
    assert f.query("SELECT paused, last_seen_at, ended_at FROM sessions") == [
        (1, "2026-12-15T18:00:00Z", None)]
    assert f.hook("SessionEnd", checkout=checkout, reason="prompt_input_exit") == (0, "", "")
    assert f.query("SELECT ended_at, end_reason FROM sessions") == [
        ("2026-12-15T18:00:00Z", "prompt_input_exit")]
    assert f.query("SELECT repo FROM repo_scope WHERE kind='session'") == [("plate-solver",)]
    assert f.hook_calls == []


def expected_sizes(f, packaged, has_checkout, repo="plate-solver"):
    suffix = f" --repo {repo}" if repo != "ergane" else ""
    if packaged or not has_checkout:
        executable = str(f.root / "a tool's bin/ergane") if packaged else "ergane"
        checkout = f" --checkout {shlex.quote(str(f.e))}" if has_checkout else ""
        return f"{shlex.quote(executable)} operator run session-brief{checkout}{suffix} --sizes < /dev/null"
    return (f'cd {shlex.quote(str(f.e))} && '
            's="$(git show origin/ergane-buildout:operator/session-brief.py)" && '
            f'python3 -I -c "$s" --checkout "$PWD"{suffix} --sizes < /dev/null')


@pytest.mark.parametrize("has_checkout", [False, True])
@pytest.mark.parametrize("packaged", [False, True])
@pytest.mark.parametrize("notice", ["written", "failed-write", "no-folder", "turn", "text"])
def test_every_overflow_notice_names_the_running_copy(fixture, monkeypatch, has_checkout, packaged, notice):
    f = fixture
    if packaged:
        monkeypatch.setenv("ERGANE_OPERATOR_EXE", str(f.root / "a tool's bin/ergane"))
    with contextlib.closing(sqlite3.connect(f.db)) as conn, conn:
        ids = [f"overflow-{i:04}" for i in range(1000)]
        conn.executemany("INSERT INTO asks (ask_id, question, asked_by, asked_at, state) "
                         "VALUES (?, ?, 'fixture', ?, 'open')",
                         [(key, "long question " * 20, NOW.isoformat()) for key in ids])
        conn.executemany("INSERT INTO repo_scope VALUES ('ask', ?, 'plate-solver')", [(key,) for key in ids])
    args = ["--repo", "plate-solver", "--part", "rows"]
    if has_checkout:
        args += ["--checkout", str(f.e)]
    if notice == "text":
        args += ["--text"]
    if notice == "turn":
        monkeypatch.setenv("ERGANE_TURN_DIR", str(f.root / "turn"))
    if notice == "no-folder":
        f.ns["brief_dirs"] = lambda: [f.root / "absent" / "brief", f.root / "also-absent" / "brief"]
    if notice == "failed-write":
        def refuse_replace(*args, **kwargs):
            raise OSError("fixture write refusal")
        monkeypatch.setattr(f.ns["os"], "replace", refuse_replace)
    code, out, err = f.brief(*args)
    assert (code, err) == (0, "")
    body = out if notice == "text" else json.loads(out)["hookSpecificOutput"]["additionalContext"]
    command = expected_sizes(f, packaged, has_checkout)
    assert f"--sizes prints it: {command}" in body
    assert body.count("--sizes prints it:") == 1
    if packaged or not has_checkout:
        assert "git show" not in body
        argv = shlex.split(command.removesuffix(" < /dev/null"))
        assert argv[-3:] == ["--repo", "plate-solver", "--sizes"]
        assert ("--checkout" in argv) == has_checkout
    if notice == "written":
        assert (f.ns["brief_dirs"]()[0] / "brief-rows.plate-solver.md").is_file()
        assert "which holds every line in full" in body
    else:
        assert {"failed-write": "fixture write refusal", "no-folder": "No brief file was written",
                "turn": "not written inside a turn", "text": "not written by --text"}[notice] in body
    assert f.ns["HAS_CHECKOUT"] is has_checkout


@pytest.mark.parametrize("repo", ["ergane", "plate-solver"])
def test_fit_without_main_keeps_the_exact_landed_command_by_default(fixture, repo):
    f = fixture
    f.ns.update(CHECKOUT=f.e, REPO=repo)
    assert f.ns["HAS_CHECKOUT"] is True
    rows = f.ns["Rows"]("1000 open", [f.ns["item"](f"ask-{i:04}", f"- ask-{i:04} " + "x" * 200)
                                      for i in range(1000)])
    fit = f.ns["fit_brief"]("fixture", [f.ns["Part"]("Open asks", rows)], 3000, ())
    assert f"--sizes prints it: {expected_sizes(f, False, True, repo)}" in fit.notice


def test_repeated_main_resets_checkout_presence_and_keeps_packaged_home_arguments(fixture, monkeypatch):
    f = fixture
    monkeypatch.setenv("ERGANE_OPERATOR_EXE", str(f.root / "a tool's bin/ergane"))
    assert f.brief("--repo", "ergane", "--checkout", str(f.e), "--sizes")[0] == 0
    assert f.ns["sizes_command"]() == expected_sizes(f, True, True, "ergane")
    assert f.brief("--repo", "plate-solver", "--sizes")[0] == 0
    assert f.ns["sizes_command"]() == expected_sizes(f, True, False)
    assert f.ns["HAS_CHECKOUT"] is False


def test_skill_describes_the_packaged_command_and_explicit_checkout_word_for_word():
    skill = (ROOT / "operator/skills/ergane-brief/SKILL.md").read_text()
    assert ('ergane operator run session-brief '
            '${ERGANE_OPERATOR_CHECKOUT:+--checkout "$ERGANE_OPERATOR_CHECKOUT"} '
            '--repo-dir "$PWD" --sizes < /dev/null') in skill
    normalized = " ".join(skill.split())
    for sentence in (
        "Run the brief packaged with the installed `ergane`, from the folder you are in:",
        "Where `ergane` is not on `PATH`, run the executable this repository's hooks run; "
        "`ergane operator status` names it.",
        "When `ERGANE_OPERATOR_CHECKOUT` is unset and this host has an Ergane checkout, add "
        "`--checkout <that checkout>` before `--repo-dir`: in the Ergane checkout it is the "
        "folder you are in, and in another repository it is the folder the `--checkout` in "
        "its `SessionStart` hook command names, in `.claude/settings.local.json`. Without it, "
        "the Ergane brief refuses with a message naming `--checkout`, and another repository's "
        "brief shows its floor, findings and specs as unavailable.",
        "`ergane operator run` runs the brief packaged with that `ergane`, with no `git show` "
        "of its source, and fails the command when that `ergane` carries no brief, naming the "
        "folders it looked in; an `ergane` too old to have `operator run` fails it with "
        "argparse's `invalid choice`.",
    ):
        assert sentence in normalized
    assert "Run the landed brief from the operator checkout:" not in skill
    assert "`s=… &&` guard" not in skill and "/path/to/ergane" not in skill
