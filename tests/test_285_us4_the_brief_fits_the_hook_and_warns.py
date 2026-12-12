"""US4: bounded hook strings, complete overflow, private ephemeral files and wake counts."""

import ast
import io
import json
import math
import os
import sqlite3
import stat
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
BRIEF = REPO / "operator/session-brief.py"
NOW = datetime(2026, 12, 15, 18, tzinfo=timezone.utc)
LIVE = ("floor", "wake_daemon", "bounds", "peer_drops", "pull_requests", "findings", "specs")


@pytest.fixture(autouse=True)
def private_environment(tmp_path, monkeypatch):
    runtime = tmp_path / "run"
    runtime.mkdir(mode=0o700)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
    monkeypatch.setenv("ERGANE_OPS_DIR", str(tmp_path / "ops"))
    for name in ("ERGANE_TURN_DIR", "ERGANE_BRIEF_WINDOW_TOKENS", "ERGANE_BRIEF_WARN_PERCENT"):
        monkeypatch.delenv(name, raising=False)


def load_brief(tmp_path):
    ns = {"__name__": "landed_brief_285_us4"}
    exec(compile(BRIEF.read_text(), "<landed brief>", "exec"), ns)
    fallback = tmp_path / "tmp"
    fallback.mkdir(mode=0o700, exist_ok=True)
    checkout = tmp_path / "checkout"
    checkout.mkdir(exist_ok=True)
    ns.update(BRIEF_FALLBACK_ROOT=fallback, session_process=lambda: None,
              CHECKOUT=checkout, clock=lambda: NOW)
    ns["originals"] = {name: ns[name] for name in (*LIVE, "run")}
    for name in LIVE:
        ns[name] = lambda: "fixture source"
    ns["run"] = lambda *a, **kw: pytest.fail("live source attempted")
    return ns


@pytest.fixture
def brief(tmp_path):
    return load_brief(tmp_path)


def seed_asks(brief, count, question="q" * 200):
    tree = ast.parse((REPO / "operator/rows.py").read_text())
    schema = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
                  and any(isinstance(t, ast.Name) and t.id == "ROWS_SCHEMA" for t in n.targets))
    db = brief["WAKE_DB"]
    db.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db) as conn:
        conn.executescript(schema)
        conn.executemany("INSERT INTO asks (ask_id, question, asked_by, asked_at, state) "
                         "VALUES (?, ?, 'Bryan', ?, 'open')",
                         [(f"ask-{i:04}", question, (NOW - timedelta(hours=1)).isoformat())
                          for i in range(count)])
    return db


def invoke(brief, monkeypatch, capsys, part=None, mode=None, hook=None):
    argv = ["-c", "--checkout", str(brief["CHECKOUT"])]
    if part:
        argv += ["--part", part]
    if mode:
        argv += [mode]
    monkeypatch.setattr(sys, "argv", argv)
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(
        hook if hook is not None else {"cwd": str(brief["CHECKOUT"]), "source": "startup"})))
    assert brief["main"]() == 0
    out = capsys.readouterr().out
    if mode:
        return out.removesuffix("\n"), None
    payload = json.loads(out)
    return payload["hookSpecificOutput"]["additionalContext"], payload["systemMessage"]


def test_fifteen_hundred_asks_fit_rows_with_every_full_line_in_a_private_file(
    brief, tmp_path, monkeypatch, capsys,
):
    # Since 286, written brief files carry the repository slug.
    db = seed_asks(brief, 1500)
    before = db.read_bytes(), db.stat().st_mtime_ns
    text, message = invoke(brief, monkeypatch, capsys, "rows")
    assert len(text) <= 9500
    assert text.startswith("# Ergane operator brief, part 2 of 3: open rows\n")
    file = tmp_path / "run/ergane-brief/brief-rows.ergane.md"
    assert file.is_file()
    assert stat.S_IMODE(file.parent.stat().st_mode) == 0o700
    assert stat.S_IMODE(file.stat().st_mode) == 0o600
    full = file.read_text()
    for row in brief["asks_section"]().items:
        assert row.full in full
    assert "this session" not in full.lower() and "SessionStart" not in full
    assert "row lines to ids" in text
    assert "What is only in that file is not in this context until the file is read." in text
    assert "more in " + str(file) in text
    assert "; part rows" in message and "; shortened" in message
    assert (db.read_bytes(), db.stat().st_mtime_ns) == before
    assert list(brief["CHECKOUT"].iterdir()) == []
    assert sorted(p.name for p in db.parent.iterdir()) == ["operator.db"]


def files_under(path):
    return sorted(str(p.relative_to(path)) for p in path.rglob("*") if p.is_file())


def test_parts_cover_every_section_once_and_whole_keeps_the_order(brief, tmp_path, monkeypatch, capsys):
    seed_asks(brief, 2, "A fresh question?")
    titles = []
    for name in ("head", "rows", "summaries"):
        text, message = invoke(brief, monkeypatch, capsys, name)
        assert len(text) <= 9500 and f"; part {name}" in message
        headings = [line[3:] for line in text.splitlines() if line.startswith("## ")]
        titles.extend(headings)
        for prefix in brief["PARTS"][name]:
            assert any(h.startswith(prefix) for h in headings)
        assert (brief["PART_INTRO"] in text) == (name == "head")
        if name == "head":
            assert "## Bounds (operator/bounds.yaml)\nfixture source" in text
            assert text.index(brief["PART_INTRO"]) < text.index("## Operators")
    whole, _ = invoke(brief, monkeypatch, capsys)
    assert len(whole) <= 9500 and brief["PART_INTRO"] not in whole
    headings = [line[3:] for line in whole.splitlines() if line.startswith("## ")]
    assert all(title in headings for title in titles)
    positions = [headings.index(title) for title in titles]
    assert positions == sorted(positions) and len(headings) == len(set(headings))
    assert headings[0] == "Operators"
    assert files_under(tmp_path / "run") == [] and files_under(brief["BRIEF_FALLBACK_ROOT"]) == []


@pytest.mark.parametrize("part", ["rows", "summaries", "head"])
def test_a_part_builds_only_the_sources_it_needs(brief, monkeypatch, capsys, part):
    calls = []
    for name in (*LIVE, "asks_section", "grants_section", "queue_section", "work_section"):
        brief[name] = lambda name=name: calls.append(name) or "fixture"
    invoke(brief, monkeypatch, capsys, part)
    row_names = {"asks_section", "grants_section", "queue_section", "work_section"}
    summary_names = {"peer_drops", "pull_requests", "findings", "specs"}
    if part == "rows":
        assert set(calls) == row_names
    elif part == "summaries":
        assert set(calls) == summary_names
    else:
        assert row_names | summary_names | {"floor", "wake_daemon", "bounds"} <= set(calls)


@pytest.mark.parametrize("count,tier", [(60, "full"), (100, "short"), (200, "tiny")])
def test_row_tiers_keep_every_row_before_any_file(brief, tmp_path, monkeypatch, capsys, count, tier):
    seed_asks(brief, count)
    rows = brief["asks_section"]()
    text, _ = invoke(brief, monkeypatch, capsys, "rows")
    assert len(text) <= 9500
    lines = [line for line in text.splitlines() if line.startswith("- ask-")]
    assert lines == [getattr(row, tier) for row in rows.items]
    assert ("Shortened to fit" in text) == (tier != "full")
    assert not (tmp_path / "run/ergane-brief").exists()
    assert not (brief["BRIEF_FALLBACK_ROOT"] / f"ergane-brief-{os.getuid()}").exists()


def test_whole_moves_summaries_in_order_after_ids_and_keeps_bounds(brief, monkeypatch, capsys):
    # Since 286, written brief files carry the repository slug.
    seed_asks(brief, 100)
    brief["bounds"] = lambda: "B" * 2400
    for name in ("peer_drops", "pull_requests", "findings", "specs"):
        brief[name] = lambda: "summary " * 300
    seen = []
    writer = brief["write_brief_file"]

    def write(*args):
        seen.append("write")
        return writer(*args)

    brief["write_brief_file"] = write
    text, _ = invoke(brief, monkeypatch, capsys)
    assert len(text) <= 9500 and seen == ["write"]
    assert "row lines to ids" in text
    assert "## Bounds (operator/bounds.yaml)\n" + "B" * 2400 in text
    moved = [prefix for prefix in brief["MOVABLE"]
             if text.split("## " + prefix, 1)[1].split("\n", 2)[1].startswith("In ")]
    assert moved and moved == list(brief["MOVABLE"][:len(moved)])
    assert "sections moved: " + ", ".join(
        "Peer drops from plate-solver, last 14 days" if n == "Peer drops" else n for n in moved) in text
    file = Path(brief["brief_dirs"]()[0]) / "brief.ergane.md"
    full = file.read_text()
    assert "SessionStart" not in full and "This session is" not in full
    for row in brief["asks_section"]().items:
        assert row.full in full
    assert full.count(("summary " * 300).rstrip()) == 4
    assert stat.S_IMODE(file.stat().st_mode) == 0o600


@pytest.mark.parametrize("choice", ["unset", "relative", "public", "ops"])
def test_fallback_is_exact_and_ignores_tmpdir(brief, tmp_path, monkeypatch, capsys, choice):
    # Since 286, written brief files carry the repository slug.
    seed_asks(brief, 1500)
    if choice == "unset":
        monkeypatch.delenv("XDG_RUNTIME_DIR")
    elif choice == "relative":
        monkeypatch.setenv("XDG_RUNTIME_DIR", "relative")
    elif choice == "public":
        (tmp_path / "run").chmod(0o755)
    else:
        runtime = brief["OPS"] / "runtime"
        runtime.mkdir(mode=0o700)
        monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
    other = tmp_path / "TMPDIR-is-irrelevant"
    monkeypatch.setenv("TMPDIR", str(other))
    text, _ = invoke(brief, monkeypatch, capsys, "rows")
    folder = brief["BRIEF_FALLBACK_ROOT"] / f"ergane-brief-{os.getuid()}"
    assert (folder / "brief-rows.ergane.md").is_file() and str(folder / "brief-rows.ergane.md") in text
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    assert not other.exists()
    assert not files_under(tmp_path / "run")
    assert not files_under(brief["OPS"] / "runtime")


@pytest.mark.parametrize("bad", ["symlink", "owner", "public", "ops", "checkout"])
def test_both_unusable_folders_are_unchanged_and_report_reasons(
    brief, tmp_path, monkeypatch, capsys, bad,
):
    seed_asks(brief, 1500)
    if bad in ("ops", "checkout"):
        root = brief["OPS"] if bad == "ops" else brief["CHECKOUT"]
        runtime, fallback = root / "run", root / "tmp"
        runtime.mkdir(mode=0o700)
        fallback.mkdir(mode=0o700)
        monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
        brief["BRIEF_FALLBACK_ROOT"] = fallback
    paths = brief["brief_dirs"]()
    for i, folder in enumerate(paths):
        if bad == "symlink":
            target = tmp_path / f"target-{i}"
            target.mkdir(mode=0o700)
            (target / "brief.md").write_text("leave it")
            folder.symlink_to(target, target_is_directory=True)
        else:
            folder.mkdir(mode=0o755 if bad == "public" else 0o700)
            (folder / "brief.md").write_text("leave it")
    if bad == "owner":
        private = brief["private_folder"]
        brief["private_folder"] = lambda info: ("owned by uid 4242" if info.st_ino in
            {p.stat().st_ino for p in paths} else private(info))
    before = {str(p): (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.rglob("*") if p.is_file()}
    text, _ = invoke(brief, monkeypatch, capsys, "rows")
    assert len(text) <= 9500 and "No brief file was written:" in text
    for folder in paths:
        assert str(folder) + ": " in text
    reason = {"owner": "owned by uid 4242", "public": "mode 0755",
              "ops": "under ", "checkout": "under ", "symlink": "Not a directory"}[bad]
    assert reason in text
    assert "rows and 0 sections are not in this string." in text and "--sizes < /dev/null" in text
    assert "more, not in this string; --sizes prints them." in text
    assert before == {str(p): (p.read_bytes(), p.stat().st_mtime_ns)
                      for p in tmp_path.rglob("*") if p.is_file()}


def test_private_folder_refuses_a_different_owner_without_chown(brief, tmp_path):
    info = list(tmp_path.stat())
    info[4] = 4242 if os.getuid() != 4242 else 4243
    assert brief["private_folder"](os.stat_result(info)) == f"owned by uid {info[4]}"


@pytest.mark.parametrize("failure", ["open", "replace", "write", "existing-temp"])
def test_failed_atomic_write_names_error_and_counts_and_preserves_other_entries(
    brief, tmp_path, monkeypatch, capsys, failure,
):
    # Since 286, written brief files carry the repository slug.
    seed_asks(brief, 1500)
    folder = brief["brief_dirs"]()[0]
    folder.mkdir(mode=0o700)
    old = folder / "brief-rows.ergane.md"
    old.write_text("old content")
    temp = folder / f".brief-rows.ergane.md.{os.getpid()}.tmp"
    os_module = brief["os"]
    if failure == "existing-temp":
        temp.write_text("another writer")
        fresh = NOW.timestamp()
        os.utime(temp, (fresh, fresh))
    elif failure == "replace":
        def fail_replace(*a, **kw):
            raise PermissionError("fixture replace denied")
        monkeypatch.setattr(os_module, "replace", fail_replace)
    elif failure == "open":
        original = os_module.open
        def fail_open(name, flags, *a, **kw):
            if flags & os.O_WRONLY:
                raise PermissionError("fixture open denied")
            return original(name, flags, *a, **kw)
        monkeypatch.setattr(os_module, "open", fail_open)
    else:
        class BrokenStream:
            def __init__(self, stream):
                self.stream = stream
            def __enter__(self):
                return self
            def __exit__(self, *args):
                self.stream.close()
            def fileno(self):
                return self.stream.fileno()
            def write(self, text):
                raise OSError("fixture disk full")
        original = os.fdopen
        monkeypatch.setattr(os_module, "fdopen", lambda *a, **kw: BrokenStream(original(*a, **kw)))
    # Keep the old file outside the cleanup age so the failed write is what we measure.
    os.utime(old, (NOW.timestamp(), NOW.timestamp()))
    text, _ = invoke(brief, monkeypatch, capsys, "rows")
    assert len(text) <= 9500 and "could not be written:" in text
    assert "rows and 0 sections are not in this string" in text and "--sizes < /dev/null" in text
    assert "more, not in this string; --sizes prints them." in text
    assert old.read_text() == "old content"
    assert temp.exists() == (failure == "existing-temp")
    if temp.exists():
        assert temp.read_text() == "another writer"


@pytest.mark.parametrize("mode", ["turn", "--text", "failed-write", "no-folders"])
def test_unwritten_whole_sections_are_explicit_and_include_counts(brief, monkeypatch, capsys, mode):
    seed_asks(brief, 1500)
    for name in ("peer_drops", "pull_requests", "findings", "specs"):
        brief[name] = lambda: "s" * 3000
    if mode == "turn":
        monkeypatch.setenv("ERGANE_TURN_DIR", "fixture-turn")
    elif mode == "failed-write":
        def denied(*a, **kw):
            raise PermissionError("fixture denied")
        monkeypatch.setattr(os, "replace", denied)
    elif mode == "no-folders":
        brief["open_brief_dir"] = lambda *a, **kw: (None, "fixture unusable")
    text, _ = invoke(brief, monkeypatch, capsys, mode="--text" if mode == "--text" else None)
    assert len(text) <= 9500
    expected = {"turn": "not written inside a turn", "--text": "not written by --text",
                "failed-write": "could not be written:", "no-folders": "No brief file was written:"}
    assert expected[mode] in text
    assert "4 sections moved:" in text and "rows and 4 sections are not in this string" in text
    assert text.count("Not in this string; --sizes prints it.") == 4
    assert "more, not in this string; --sizes prints them." in text
    assert not files_under(brief["BRIEF_FALLBACK_ROOT"])
    assert not files_under(Path(os.environ["XDG_RUNTIME_DIR"]))


@pytest.mark.parametrize("window,percent", [(1000, 1), (500000, 0.1)])
def test_warning_measures_full_brief_and_never_changes_what_follows_it(
    brief, monkeypatch, capsys, window, percent,
):
    seed_asks(brief, 200)
    monkeypatch.setenv("ERGANE_BRIEF_WINDOW_TOKENS", str(window))
    monkeypatch.setenv("ERGANE_BRIEF_WARN_PERCENT", str(percent))
    measured = []
    measure = brief["measure_brief"]
    def capture(*args):
        result = measure(*args)
        measured.append(result)
        return result
    brief["measure_brief"] = capture
    high, message = invoke(brief, monkeypatch, capsys, "head")
    warning = "\n".join(line for line in high.splitlines() if line.startswith("!!"))
    assert high.splitlines()[1].startswith("!! BRIEF SIZE WARNING:")
    assert len(warning) <= 800 and "; SIZE WARNING" in message and len(high) <= 9500
    assert "characters" in warning and "tokens" in warning
    # Full measurement, not the smaller head string, determines the warning.
    full = measured[-1]["full"]
    assert f"{len(full):,} characters, about {math.ceil(len(full) / 3.5):,} tokens" in warning
    for name in ("200 asks", "0 grants", "0 queued", "0 work"):
        assert name in warning
    assert "Open asks" in warning and "Largest sections:" in warning
    monkeypatch.setenv("ERGANE_BRIEF_WINDOW_TOKENS", "10000000")
    monkeypatch.setenv("ERGANE_BRIEF_WARN_PERCENT", "100")
    low, _ = invoke(brief, monkeypatch, capsys, "head")
    assert "!!" not in low
    assert "\n".join(line for line in high.splitlines() if not line.startswith("!!")) + "\n" == low


def test_over_one_string_but_under_percent_does_not_warn(brief, monkeypatch, capsys):
    seed_asks(brief, 100)
    text, message = invoke(brief, monkeypatch, capsys)
    full, _ = invoke(brief, monkeypatch, capsys, mode="--sizes")
    assert 9500 < len(full) < 17500
    assert "!!" not in text and "SIZE WARNING" not in message and len(text) <= 8700


@pytest.mark.parametrize("name,raw,default", [
    ("ERGANE_BRIEF_WINDOW_TOKENS", "999", "500000"),
    ("ERGANE_BRIEF_WINDOW_TOKENS", "10000001", "500000"),
    ("ERGANE_BRIEF_WINDOW_TOKENS", "1.5", "500000"),
    ("ERGANE_BRIEF_WARN_PERCENT", "0", "1"),
    ("ERGANE_BRIEF_WARN_PERCENT", "101", "1"),
    ("ERGANE_BRIEF_WARN_PERCENT", "nan", "1"),
    ("ERGANE_BRIEF_WARN_PERCENT", "inf", "1"),
])
def test_invalid_knobs_are_notices_only(brief, monkeypatch, capsys, name, raw, default):
    monkeypatch.setenv(name, raw)
    text, _ = invoke(brief, monkeypatch, capsys, "head")
    assert f"Ignored {name}={raw}:" in text and f"using {default}." in text
    full, _ = invoke(brief, monkeypatch, capsys, mode="--sizes")
    assert "Ignored " not in full and "SessionStart" not in full


def test_unavoidably_long_bounds_are_kept_and_explained(brief, monkeypatch, capsys):
    brief["bounds"] = lambda: "B" * 10000
    text, _ = invoke(brief, monkeypatch, capsys, "head")
    assert "B" * 10000 in text
    assert "Operators, Floor, Wake and Bounds alone are longer than one hook string" in text
    assert "first 2,000 characters" in text


def old_files(brief):
    """Every timestamp is relative to the injected clock, including symlinks."""
    folders = brief["brief_dirs"]()
    for folder in folders:
        folder.mkdir(mode=0o700)
    names = ("brief.md", ".brief.md.4242.tmp", ".brief-rows.md.4243.tmp", "notes.txt", "brief.md\n")
    kept, removed = [], []
    for name in names:
        file = folders[0] / name
        file.write_text("original " + name)
        age = 23 if name == ".brief-rows.md.4243.tmp" else 25
        modified = (NOW - timedelta(hours=age)).timestamp()
        os.utime(file, (modified, modified), follow_symlinks=False)
        (kept if age == 23 or name in ("notes.txt", "brief.md\n") else removed).append(file)
    link = folders[0] / ".brief.md.4244.tmp"
    link.symlink_to(folders[0] / "notes.txt")
    old = (NOW - timedelta(hours=25)).timestamp()
    os.utime(link, (old, old), follow_symlinks=False)
    kept.append(link)
    other = folders[1] / "brief-rows.md"
    other.write_text("old other folder brief")
    os.utime(other, (old, old))
    removed.append(other)
    ops = brief["OPS"] / "operator/brief.md"
    ops.parent.mkdir(parents=True, exist_ok=True)
    ops.write_text("never touch ops")
    os.utime(ops, (old, old))
    kept.append(ops)
    return kept, removed


@pytest.mark.parametrize("kind", ["head", "rows-fit", "rows-write", "whole", "turn"])
def test_cleanup_only_removes_expired_regular_brief_names_in_both_folders(
    brief, monkeypatch, capsys, kind,
):
    # Since 286, written brief files carry the repository slug.
    if kind == "rows-write":
        seed_asks(brief, 1500)
    kept, removed = old_files(brief)
    before = {p: (p.lstat().st_mtime_ns, p.read_bytes(), p.is_symlink()) for p in kept}
    if kind == "turn":
        monkeypatch.setenv("ERGANE_TURN_DIR", "fixture-turn")
        seed_asks(brief, 1500)
    part = "head" if kind == "head" else "rows" if kind.startswith("rows") else None
    operations = []
    original_replace, original_unlink = os.replace, os.unlink
    original_print = print

    def replace(*a, **kw):
        operations.append(("replace", a, kw))
        result = original_replace(*a, **kw)
        # Simulate a write under a clock more than 24 hours ahead of file time.
        old = (NOW - timedelta(hours=48)).timestamp()
        os.utime(a[1], (old, old), dir_fd=kw["dst_dir_fd"])
        return result

    def unlink(*a, **kw):
        operations.append(("unlink", a, kw))
        return original_unlink(*a, **kw)

    def flushed_print(*a, **kw):
        operations.append(("print", (), kw))
        return original_print(*a, **kw)

    monkeypatch.setattr(os, "replace", replace)
    monkeypatch.setattr(os, "unlink", unlink)
    brief["print"] = flushed_print
    invoke(brief, monkeypatch, capsys, part)
    assert all(not p.exists() for p in removed)
    assert before == {p: (p.lstat().st_mtime_ns, p.read_bytes(), p.is_symlink()) for p in kept}
    writes = [args for kind, args, _ in operations if kind == "replace"]
    assert len(writes) == (kind == "rows-write")
    if writes:
        assert writes[0][1] == "brief-rows.ergane.md"
        file = brief["brief_dirs"]()[0] / "brief-rows.ergane.md"
        assert file.exists() and "ask-1499" in file.read_text()
        # The just-written file survives even though its mtime is old to the brief's clock.
        assert file.stat().st_mtime < (NOW - timedelta(hours=24)).timestamp()
    printed = next(i for i, (op, _, _) in enumerate(operations) if op == "print")
    assert operations[printed][2]["flush"]
    assert all(i > printed and "dir_fd" in kwargs
               for i, (op, _, kwargs) in enumerate(operations) if op == "unlink")


@pytest.mark.parametrize("part,mode", [("head", None), ("rows", None), (None, None)])
def test_cleanup_never_creates_a_missing_folder(brief, monkeypatch, capsys, part, mode):
    def no_mkdir(*a, **kw):
        pytest.fail("cleanup tried to create a directory")
    monkeypatch.setattr(os, "mkdir", no_mkdir)
    invoke(brief, monkeypatch, capsys, part, mode)
    assert all(not p.exists() for p in brief["brief_dirs"]())


@pytest.mark.parametrize("part,mode", [(None, "--text"), (None, "--sizes"), ("summaries", None)])
def test_read_only_modes_do_not_open_create_write_or_remove_brief_folders(
    brief, monkeypatch, capsys, part, mode,
):
    # Since 286, written brief files carry the repository slug.
    seed_asks(brief, 1500)
    kept, removed = old_files(brief)
    before = {p: (p.read_bytes(), p.lstat().st_mtime_ns) for p in [*kept, *removed]}
    brief["open_brief_dir"] = lambda *a, **kw: pytest.fail("read-only run opened brief folder")
    invoke(brief, monkeypatch, capsys, part, mode)
    assert before == {p: (p.read_bytes(), p.lstat().st_mtime_ns) for p in [*kept, *removed]}
    assert not (brief["brief_dirs"]()[0] / "brief-rows.ergane.md").exists()


@pytest.mark.parametrize("part", [None, "head", "rows", "summaries"])
def test_nonmember_injects_nothing_and_never_opens_folders(brief, monkeypatch, capsys, part):
    brief["brief_dirs"] = lambda: pytest.fail("nonmember resolved a folder")
    argv = ["-c", "--checkout", str(brief["CHECKOUT"])]
    if part:
        argv += ["--part", part]
    monkeypatch.setattr(sys, "argv", argv)
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"cwd": str(brief["CHECKOUT"] / "child")})))
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)
    assert brief["main"]() == 0 and capsys.readouterr().out == ""


@pytest.mark.parametrize("late", [False, True])
def test_deadline_names_binding_timeout_and_other_sections_still_print(
    brief, monkeypatch, capsys, late,
):
    run = brief["originals"]["run"]
    calls = []
    ticks = iter([1000.0, 1036.0 if late else 1034.0])
    monkeypatch.setattr(brief["time"], "monotonic", lambda: next(ticks))

    def timeout(argv, **kwargs):
        calls.append(kwargs["timeout"])
        raise brief["subprocess"].TimeoutExpired(argv, kwargs["timeout"])

    monkeypatch.setattr(brief["subprocess"], "run", timeout)
    brief["floor"] = lambda: run(["fake-read"], timeout=20)
    text, _ = invoke(brief, monkeypatch, capsys)
    assert "## Floor\nunavailable: TimeoutError: the brief's 35-second deadline passed" in text
    assert calls == ([] if late else [1.0])
    for prefix in ("Operators", "Wake daemon", "Bounds", "Open asks", "Grants", "Peer drops", "Specs"):
        assert "## " + prefix in text


def test_source_timeout_before_deadline_remains_a_source_timeout(brief, monkeypatch):
    brief["DEADLINE"] = 1035
    monkeypatch.setattr(brief["time"], "monotonic", lambda: 1000)
    def timeout(argv, **kwargs):
        assert kwargs["timeout"] == 5
        raise brief["subprocess"].TimeoutExpired(argv, 5)
    monkeypatch.setattr(brief["subprocess"], "run", timeout)
    with pytest.raises(brief["subprocess"].TimeoutExpired):
        brief["originals"]["run"](["fake-read"], timeout=5)


def wake_database(path, events=9, outcome="ok", turns=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as conn:
        conn.executescript("CREATE TABLE wakes (wake_id INTEGER PRIMARY KEY, taken_at TEXT, outcome TEXT);"
                           "CREATE TABLE events (wake_id INTEGER, class TEXT, kind TEXT, subject TEXT, would TEXT);")
        conn.execute("INSERT INTO wakes VALUES (1, ?, ?)",
                     ((NOW - timedelta(minutes=20)).isoformat(), outcome))
        conn.executemany("INSERT INTO events VALUES (1, ?, ?, ?, ?)",
                         [("deadline" if i % 2 else "needs_judgment", f"event-{i}", "epic", "act")
                          for i in range(events)])
        conn.execute("INSERT INTO events VALUES (1, 'milestone', 'not-counted', 'epic', 'observe')")
        if turns:
            conn.executescript("CREATE TABLE turns (outcome TEXT, lane TEXT, started_at TEXT);"
                               "CREATE TABLE holds (reason TEXT, last_at TEXT);")
            conn.execute("INSERT INTO turns VALUES ('running', 'judgment', ?)", (NOW.isoformat(),))
            conn.execute("INSERT INTO holds VALUES (?, ?)", ("h" * 400, NOW.isoformat()))


@pytest.mark.parametrize("long_path", [False, True])
def test_wake_keeps_status_lines_and_counts_all_events_with_computed_cuts(
    brief, tmp_path, monkeypatch, long_path,
):
    monkeypatch.chdir(tmp_path)
    path = Path("p" * 200) / "wake.db" if long_path else Path("wake.db")
    wake_database(path, outcome="x" * 200, turns=True)
    body = brief["originals"]["wake_daemon"](path, NOW)
    lines = body.splitlines()
    assert len(body) <= 700
    assert lines[0].startswith("STALE:") and lines[1].startswith("Last wake ")
    assert lines[2].startswith("Last 24 h:") and lines[3].startswith("Turns:")
    count = f'+ 9 more events; all: sqlite3 -readonly {path} "SELECT * FROM events ORDER BY rowid DESC"'
    assert lines[-1] == count and not any(line.startswith("- ") for line in lines)
    assert lines[1].endswith("…")
    if long_path:
        assert lines[1].endswith(": …")
        assert lines[3].endswith("…") and len(lines[3]) < 300
    else:
        assert 1 < len(lines[1].split(": ", 1)[1]) < 200
        assert len(lines[3]) == 300


def test_wake_counts_every_unlisted_event_and_keeps_newest_first(brief, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path = Path("wake.db")
    wake_database(path, events=12)
    body = brief["originals"]["wake_daemon"](path, NOW)
    lines = body.splitlines()
    events = [line for line in lines if line.startswith("- ")]
    assert 0 < len(events) <= 5
    assert [line.split()[2] for line in events] == [f"event-{i}" for i in range(11, 11 - len(events), -1)]
    assert lines[-1] == (f'+ {12 - len(events)} more events; all: sqlite3 -readonly wake.db '
                         '"SELECT * FROM events ORDER BY rowid DESC"')
    assert len(body) <= 700


def test_wake_never_cuts_the_count_line_even_when_it_alone_is_too_long(brief):
    lines = ["STALE: no wake", "Last wake 12:00 PM (20 min ago): " + "x" * 200,
             "Last 24 h: deadline 9.", "Turns: " + "t" * 293]
    body = brief["fit_wake"](lines, 9, "p/" * 400 + "wake.db")
    assert len(body) > 700
    assert body.splitlines()[1].endswith(": …") and body.splitlines()[3] == "…"
    assert body.endswith('"SELECT * FROM events ORDER BY rowid DESC"')


def test_public_runtime_equal_to_fallback_root_still_requires_private_runtime_parent(
    brief, monkeypatch, capsys,
):
    # Since 286, written brief files carry the repository slug.
    seed_asks(brief, 1500)
    root = brief["BRIEF_FALLBACK_ROOT"]
    root.chmod(0o1777)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(root))
    text, _ = invoke(brief, monkeypatch, capsys, "rows")
    assert not (root / "ergane-brief").exists()
    assert (root / f"ergane-brief-{os.getuid()}" / "brief-rows.ergane.md").exists()
    assert len(text) <= 9500


def test_fallback_parent_without_sticky_bit_is_not_used(brief, tmp_path, monkeypatch, capsys):
    seed_asks(brief, 1500)
    (tmp_path / "run").chmod(0o755)
    brief["BRIEF_FALLBACK_ROOT"].chmod(0o777)
    text, _ = invoke(brief, monkeypatch, capsys, "rows")
    assert "parent writable without sticky bit" in text
    assert "No brief file was written:" in text
    assert not list(brief["BRIEF_FALLBACK_ROOT"].iterdir())


@pytest.mark.parametrize("part", [None, "rows"])
def test_files_never_include_the_hook_session(brief, monkeypatch, capsys, part):
    # Since 286, written brief files carry the repository slug.
    seed_asks(brief, 1500)
    text, _ = invoke(brief, monkeypatch, capsys, part, hook={
        "cwd": str(brief["CHECKOUT"]), "source": "resume", "session_id": "private-session-id"})
    name = "brief-rows.ergane.md" if part == "rows" else "brief.ergane.md"
    content = (brief["brief_dirs"]()[0] / name).read_text()
    assert "private-session-id" not in content and "this session" not in content.lower()
    assert "SessionStart" not in content and "!!" not in content and "Shortened to fit" not in content
    assert len(text) <= 9500


def test_a_written_folder_is_opened_once_and_all_file_io_uses_its_descriptor(
    brief, monkeypatch, capsys,
):
    # Since 286, written brief files carry the repository slug.
    seed_asks(brief, 1500)
    directory_opens, writes, replaces = [], [], []
    real_open, real_replace = os.open, os.replace
    def opened(name, flags, *args, **kwargs):
        fd = real_open(name, flags, *args, **kwargs)
        if flags & os.O_NOFOLLOW and flags & os.O_DIRECTORY:
            directory_opens.append((name, fd, kwargs))
        if flags & os.O_WRONLY:
            writes.append((name, flags, args, kwargs))
        return fd
    def replaced(*args, **kwargs):
        replaces.append((args, kwargs))
        return real_replace(*args, **kwargs)
    monkeypatch.setattr(os, "open", opened)
    monkeypatch.setattr(os, "replace", replaced)
    invoke(brief, monkeypatch, capsys, "rows")
    assert len(directory_opens) == 1 and directory_opens[0][0] == "ergane-brief"
    fd = directory_opens[0][1]
    assert len(writes) == 1
    name, flags, modes, kwargs = writes[0]
    assert name == f".brief-rows.ergane.md.{os.getpid()}.tmp"
    assert flags & os.O_EXCL and flags & os.O_NOFOLLOW and modes == (0o600,)
    assert kwargs["dir_fd"] == fd
    assert replaces == [((name, "brief-rows.ergane.md"), {"src_dir_fd": fd, "dst_dir_fd": fd})]
    with pytest.raises(OSError):
        os.fstat(fd)  # the retained descriptor is closed after cleanup


def test_rows_leave_from_the_last_section_first_with_accurate_counts(brief):
    Part, Rows, make_item = brief["Part"], brief["Rows"], brief["item"]
    parts = [Part("Open asks", Rows("2 asks", [make_item(f"a{i}", "- " + "a" * 120) for i in range(2)])),
             Part("Work in progress", Rows("1500 work", [make_item(f"w{i:04}", "- " + "w" * 200)
                                                       for i in range(1500)]))]
    spill = brief["Spill"](Path("/private/brief-rows.md"), True, "", 300000)
    fit = brief["fit_brief"]("# Rows", parts, 9500, (), spill=lambda: spill)
    assert len(fit.text) <= 9500 and fit.listed > 0
    assert "- a0\n- a1\n" in fit.text
    assert f"+ {fit.listed} more in /private/brief-rows.md" in fit.text
    assert "- w1499" not in fit.text


@pytest.mark.parametrize("part", [None, "head"])
def test_whole_and_head_reserve_warning_space_even_when_warning_is_absent(
    brief, monkeypatch, capsys, part,
):
    seed_asks(brief, 200)
    monkeypatch.setenv("ERGANE_BRIEF_WINDOW_TOKENS", "1000")
    high, _ = invoke(brief, monkeypatch, capsys, part)
    below = high.splitlines()
    without = "\n".join(line for line in below if not line.startswith("!!")) + "\n"
    assert len(high) <= 9500 and len(without) <= 8700
    monkeypatch.setenv("ERGANE_BRIEF_WINDOW_TOKENS", "10000000")
    monkeypatch.setenv("ERGANE_BRIEF_WARN_PERCENT", "100")
    low, _ = invoke(brief, monkeypatch, capsys, part)
    assert without == low and "!!" not in low


def test_warning_trigger_is_strict_and_lists_five_largest_sections_and_all_row_sizes(brief):
    sections = [(f"section {i}", 1000 - 10 * i) for i in range(7)]
    rows = [("asks", 2, 120), ("grants", 3, 210), ("queued", 4, 340), ("work", 5, 500)]
    measure = {"chars": 350, "tokens": 100, "sections": sections, "rows": rows}
    assert brief["size_warning"](measure, 1000, 10) == ""
    measure.update(chars=351, tokens=101)
    warning = brief["size_warning"](measure, 1000, 10)
    assert len(warning) <= 800 and all(line.startswith("!!") for line in warning.splitlines())
    for name, size in sections[:5]:
        assert f"{name} {size:,} characters (~{math.ceil(size / 3.5):,} tokens)" in warning
    for name, count, size in rows:
        assert f"{count} {name} {size:,} characters (~{math.ceil(size / 3.5):,} tokens)" in warning
    assert "section 5" not in warning
