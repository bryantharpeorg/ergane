"""US7: inspect every brief line and its sizes without changing state."""

import ast
import io
import json
import math
import os
import re
import shlex
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 15, 18, tzinfo=timezone.utc)
LIVE = ("floor", "wake_daemon", "bounds", "peer_drops", "pull_requests", "findings", "specs")


@pytest.fixture(autouse=True)
def private_environment(tmp_path, monkeypatch):
    runtime = tmp_path / "run"
    runtime.mkdir(mode=0o700)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
    monkeypatch.setenv("ERGANE_OPS_DIR", str(tmp_path / "ops"))
    for name in ("ERGANE_TURN_DIR", "CLAUDE_PROJECT_DIR", "ERGANE_BRIEF_WINDOW_TOKENS",
                 "ERGANE_BRIEF_WARN_PERCENT", "ERGANE_BRIEF_STALE_ASK_DAYS",
                 "ERGANE_BRIEF_STALE_GRANT_DAYS", "ERGANE_BRIEF_STALE_WORK_DAYS"):
        monkeypatch.delenv(name, raising=False)


def load_brief(tmp_path):
    ns = {"__name__": "landed_brief_285_us7"}
    exec(compile((REPO / "operator/session-brief.py").read_text(), "<landed brief>", "exec"), ns)
    fallback, checkout = tmp_path / "tmp", tmp_path / "checkout"
    fallback.mkdir(mode=0o700, exist_ok=True)
    checkout.mkdir(exist_ok=True)
    ns.update(BRIEF_FALLBACK_ROOT=fallback, CHECKOUT=checkout,
              session_process=lambda: None, clock=lambda: NOW)
    for name in LIVE:
        ns[name] = lambda name=name: f"fixture {name}: " + "full summary " * 20
    ns["run"] = lambda *a, **kw: pytest.fail("live source attempted")
    return ns


@pytest.fixture
def brief(tmp_path):
    return load_brief(tmp_path)


def seed_rows(brief, tmp_path, count=1100):
    tree = ast.parse((REPO / "operator/rows.py").read_text())
    schema = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
                  and any(isinstance(t, ast.Name) and t.id == "ROWS_SCHEMA" for t in n.targets))
    db = brief["WAKE_DB"]
    db.parent.mkdir(parents=True, exist_ok=True)
    transcript = tmp_path / "session.jsonl"
    transcript.write_text("private transcript; the brief never reads it")
    stamp = (NOW - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    with sqlite3.connect(db) as conn:
        conn.executescript(schema)
        conn.executemany("INSERT INTO asks (ask_id, question, asked_by, asked_at, state) "
                         "VALUES (?, ?, 'Bryan', ?, 'open')",
                         [(f"ask-{i:04}", "question " * 30, stamp) for i in range(count)])
        conn.execute("INSERT INTO grants (grant_id, action, scope, source, recorded_by, granted_at, state) "
                     "VALUES ('grant-one', 'inspect', ?, 'Bryan', 'test', ?, 'active')", ("S" * 200, stamp))
        conn.execute("INSERT INTO work (work_id, what, location, next_step, touched_by, touched_at, state) "
                     "VALUES ('work-one', ?, 'checkout', 'review', 'test', ?, 'open')",
                     ("W" * 250, stamp))
        conn.execute("INSERT INTO queue (queue_id, grant_id, when_json, requires, run, env, mode, "
                     "created_by, created_at, updated_at, expires_at, state) VALUES "
                     "('queue-one', 'grant-one', '{}', '[]', '[]', '{}', 'direct', 'test', ?, ?, ?, 'pending')",
                     (stamp, stamp, (NOW + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")))
        conn.execute("INSERT INTO sessions (session_id, first_seen_at, last_seen_at, transcript_path) "
                     "VALUES ('fixture-session', ?, ?, ?)", (stamp, stamp, str(transcript)))
        conn.executemany("INSERT INTO prompts (session_id, submitted_at) VALUES ('fixture-session', ?)",
                         [(stamp,), (stamp,)])
    return db


def invoke(brief, monkeypatch, capsys, *args, stdin=None):
    monkeypatch.setattr(sys, "argv", ["-c", "--checkout", str(brief["CHECKOUT"]), *args])
    monkeypatch.setattr(sys, "stdin", stdin if stdin is not None else io.StringIO(json.dumps({
        "cwd": str(brief["CHECKOUT"]), "hook_event_name": "SessionStart", "source": "fork",
        "session_id": "fixture-session",
    })))
    assert brief["main"]() == 0
    return capsys.readouterr().out


def files_under(path):
    """Capture directories too, and detect writes to or deletion of existing files."""
    return {str(p.relative_to(path)): (p.is_dir(), p.stat().st_mode, p.stat().st_mtime_ns,
                                      None if p.is_dir() else p.read_bytes())
            for p in path.rglob("*")}


def test_sizes_prints_the_table_then_every_line_without_files(brief, tmp_path, monkeypatch, capsys):
    # Since 286, written brief files carry the repository slug.
    seed_rows(brief, tmp_path)
    for folder in brief["brief_dirs"]():
        folder.mkdir(mode=0o700)
        old = folder / "brief.md"
        old.write_text("old brief must stay")
        stamp = (NOW - timedelta(days=2)).timestamp()
        os.utime(old, (stamp, stamp), follow_symlinks=False)
    elsewhere = tmp_path / "anywhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    before = files_under(tmp_path)
    for name in ("open_brief_dir", "write_brief_file", "cleanup_brief_files", "session_process"):
        brief[name] = lambda *a, **kw: pytest.fail("--sizes touched folders or the parent process")
    output = invoke(brief, monkeypatch, capsys, "--sizes")
    assert files_under(tmp_path) == before
    assert "__file__" not in brief
    assert output.splitlines()[0] == "# Ergane operator brief sizes, 12:00 PM CST Dec 15"
    assert "| Section | Characters | Tokens | Items |" in output
    assert "| Total |" in output
    assert "10,000" in output and "9,500" in output
    assert "ERGANE_BRIEF_WINDOW_TOKENS" in output and "ERGANE_BRIEF_WARN_PERCENT" in output
    assert "shortened to ids" in output and "would be listed in " in output
    assert str(tmp_path / "run/ergane-brief/brief-rows.ergane.md") in output
    full = output[output.index("\n\n# Ergane operator brief, ") + 2:].removesuffix("\n")
    assert "SessionStart" not in full and "this session" not in full.lower()
    for name in ("asks_section", "grants_section", "queue_section", "work_section", "prompts_section"):
        for row in brief[name]().items:
            assert row.full.rstrip() in full


def split_report(output):
    index = output.index("\n\n# Ergane operator brief, ") + 2
    return output[:index], output[index:].removesuffix("\n")


def table(report, name):
    body = report.split(f"| {name} | Characters | Tokens | Items |\n", 1)[1].split("\n\n", 1)[0]
    return {cells[0]: tuple(int(v.replace(",", "")) if v else None for v in cells[1:])
            for line in body.splitlines()[1:]
            if (cells := [c.strip() for c in line.strip("|").split("|")])}


def test_section_and_part_counts_include_prompts_and_add_up_exactly(brief, tmp_path, monkeypatch, capsys):
    seed_rows(brief, tmp_path)
    report, full = split_report(invoke(brief, monkeypatch, capsys, "--sizes"))
    sections, parts = table(report, "Section"), table(report, "Part")
    assert set(parts) == {"head", "rows", "summaries"}
    headings = re.findall(r"^## (.+)$", full, re.M)
    assert set(sections) == {"Title and lines under it", "Total", *headings}
    expected_items = {"Open asks": 1100, "Grants": 1, "Queued actions": 1,
                      "Work in progress": 1, "Unreconciled prompts": 1}
    total_items = sum(expected_items.values())
    for heading in headings:
        # Every rendered section ends with a newline; the extra separator
        # between sections is accounted for in the title row.
        body = full.split("## " + heading + "\n", 1)[1].split("\n## ", 1)[0]
        chars = len("## " + heading + "\n" + body.rstrip() + "\n")
        assert sections[heading] == (chars, math.ceil(chars / 3.5), expected_items.get(heading))
    assert sections["Total"] == (len(full), math.ceil(len(full) / 3.5), total_items)
    assert sum(value[0] for name, value in sections.items() if name != "Total") == len(full)
    assert sum(value[2] or 0 for name, value in sections.items() if name != "Total") == total_items
    for name, (chars, tokens, items) in parts.items():
        assert tokens == math.ceil(chars / 3.5)
        assert items == (total_items if name == "rows" else 0)
        assert f"{name} {chars:,} characters" in report
    assert f"Total: {len(full):,} characters, about {math.ceil(len(full) / 3.5):,} tokens" in report
    assert f"Window: {100 * math.ceil(len(full) / 3.5) / 500000:.2f}% of 500,000 tokens" in report
    assert "warning line is 1%" in report
    assert "2 not reconciled, in 1 session(s)" in full


def test_full_output_equals_the_neutral_file_the_whole_hook_writes(brief, tmp_path, monkeypatch, capsys):
    # Since 286, written brief files carry the repository slug.
    seed_rows(brief, tmp_path)
    _, full = split_report(invoke(brief, monkeypatch, capsys, "--sizes"))
    assert not (tmp_path / "run/ergane-brief").exists()
    hook = json.loads(invoke(brief, monkeypatch, capsys))["hookSpecificOutput"]["additionalContext"]
    file = tmp_path / "run/ergane-brief/brief.ergane.md"
    assert file.read_text() == full
    assert full.startswith("# Ergane operator brief, 12:00 PM CST Dec 15\n")
    assert "This session is" not in full and "this session" not in full
    assert "!!" not in full and "Shortened to fit" not in full
    assert "This session is fixture-session" in hook and len(hook) <= 9500
    assert "Shortened to fit" in hook and "more in " + str(file) in hook


@pytest.mark.parametrize("count", [2, 100, 200, 1100])
def test_fit_report_matches_the_three_neutral_hook_strings(brief, tmp_path, monkeypatch, capsys, count):
    seed_rows(brief, tmp_path, count)
    neutral_input = json.dumps({"cwd": str(brief["CHECKOUT"]), "source": "fork"})
    report, full = split_report(invoke(brief, monkeypatch, capsys, "--sizes",
                                      stdin=io.StringIO(neutral_input)))
    for part in ("head", "rows", "summaries", None):
        label = "Whole:" if part is None else part
        prediction = re.search(re.escape(label) + r" ([\d,]+) characters, (.*?) \(([\d,]+) injected\)", report)
        assert prediction
        raw, action, injected = prediction.groups()
        args = ("--part", part) if part else ()
        hook = json.loads(invoke(brief, monkeypatch, capsys, *args, stdin=io.StringIO(neutral_input)))
        text = hook["hookSpecificOutput"]["additionalContext"]
        assert len(text) == int(injected.replace(",", "")) <= 9500
        if action == "fits":
            assert len(text) == int(raw.replace(",", ""))
            assert "Shortened to fit" not in text
        elif "shortened to ids" in action:
            assert "row lines to ids" in text
        elif "shortened to 80 characters" in action:
            assert "row lines to 80 characters" in text
        listed = sum(map(int, re.findall(r"^\+ (\d+) more in ", text, re.M)))
        if listed:
            assert f"{listed} rows would be listed in " in action
        if part == "head" and len(full) > 17500:
            assert "!! BRIEF SIZE WARNING:" in text
        assert "SessionStart" not in full


def test_sizes_reports_moved_summaries_and_oversized_fixed_sections(brief, tmp_path, monkeypatch, capsys):
    # Since 286, written brief files carry the repository slug.
    seed_rows(brief, tmp_path, 100)
    for name in ("peer_drops", "pull_requests", "findings", "specs"):
        brief[name] = lambda: "summary " * 300
    report, full = split_report(invoke(brief, monkeypatch, capsys, "--sizes"))
    assert "sections would move to " + str(tmp_path / "run/ergane-brief/brief.ergane.md") in report
    assert full.count(("summary " * 300).rstrip()) == 4
    assert not (tmp_path / "run/ergane-brief").exists()
    brief["bounds"] = lambda: "B" * 12000
    report, full = split_report(invoke(brief, monkeypatch, capsys, "--sizes"))
    assert "longer than one hook string; Claude Code shows its first 2,000 characters" in report
    assert "B" * 12000 in full


class Terminal(io.StringIO):
    def isatty(self):
        return True

    def read(self, *args):
        pytest.fail("--sizes read a terminal")


@pytest.mark.parametrize("stdin", [Terminal(), io.StringIO("not JSON"), io.StringIO("[]")])
def test_sizes_never_waits_for_terminal_input_and_needs_no_hook(brief, monkeypatch, capsys, stdin):
    output = invoke(brief, monkeypatch, capsys, "--sizes", "--part", "rows", stdin=stdin)
    report, full = split_report(output)
    assert "| head |" in report and "| summaries |" in report
    assert "## Operators" in full and "## Unreconciled prompts" in full


def test_sizes_uses_configured_window_and_knob_notices_without_polluting_full_brief(
    brief, tmp_path, monkeypatch, capsys,
):
    seed_rows(brief, tmp_path, 2)
    monkeypatch.setenv("ERGANE_BRIEF_WINDOW_TOKENS", "1000")
    monkeypatch.setenv("ERGANE_BRIEF_WARN_PERCENT", "2.5")
    report, full = split_report(invoke(brief, monkeypatch, capsys, "--sizes"))
    assert f"Window: {100 * math.ceil(len(full) / 3.5) / 1000:.2f}% of 1,000 tokens" in report
    assert "warning line is 2.5%" in report
    assert "!! BRIEF SIZE WARNING:" not in full
    monkeypatch.setenv("ERGANE_BRIEF_WINDOW_TOKENS", "bad")
    monkeypatch.setenv("ERGANE_BRIEF_WARN_PERCENT", "nan")
    report, full_after = split_report(invoke(brief, monkeypatch, capsys, "--sizes"))
    assert "of 500,000 tokens" in report and "warning line is 1%" in report
    assert full_after == full


COMMAND = ('cd "${ERGANE_OPERATOR_CHECKOUT:-/path/to/ergane}" && '
           's="$(git show origin/ergane-buildout:operator/session-brief.py)" && '
           'python3 -I -c "$s" --checkout "$PWD" --sizes < /dev/null')
SKILL_COMMAND = ('ergane operator run session-brief '
                 '${ERGANE_OPERATOR_CHECKOUT:+--checkout "$ERGANE_OPERATOR_CHECKOUT"} '
                 '--repo-dir "$PWD" --sizes < /dev/null')


def test_skill_names_the_guarded_provider_neutral_command_and_output_contract(tmp_path):
    # Since 286, the skill runs the installed CLI's packaged brief.
    skill = (REPO / "operator/skills/ergane-brief/SKILL.md").read_text()
    frontmatter = skill.split("---", 2)[1]
    assert "\nname: ergane-brief\n" in frontmatter
    for phrase in ("whole operator brief", "each section's size", "read-only", "any provider with a shell"):
        assert phrase in frontmatter
    assert SKILL_COMMAND in skill
    normalized = " ".join(skill.split())
    for phrase in ("add `--checkout <that checkout>` before `--repo-dir`",
                   "When `ERGANE_OPERATOR_CHECKOUT` is unset",
                   "size table unchanged", "everything through the `| Total` row",
                   "output is longer than the tool shows", "run himself", "prefix it with `!`",
                   "Change no row and no file"):
        assert phrase in normalized
    assert not re.search(r"\b(Bash|exec_command|shell_command|Read|Write|mcp__)\b", skill)
    # A failed git show must fail, even on a provider whose shell can run Python.
    checkout = tmp_path / "empty-checkout"
    checkout.mkdir()
    result = subprocess.run(["bash", "-c", COMMAND], cwd=tmp_path,
                            env={"PATH": os.environ["PATH"], "ERGANE_OPS_DIR": str(tmp_path / "ops"),
                                 "ERGANE_OPERATOR_CHECKOUT": str(checkout), "GIT_CONFIG_NOSYSTEM": "1"},
                            capture_output=True, text=True, timeout=10)
    assert result.returncode != 0 and result.stdout == "" and result.stderr


def test_readme_documents_parts_files_knobs_inspection_and_operator_install():
    # Since 286, written brief files carry the repository slug.
    readme = (REPO / "operator/README.md").read_text()
    entries = readme.split("## What stays outside git")[0]
    assert "the operators, the floor" in entries and "unreconciled prompts" in entries
    assert "skills/ergane-brief/SKILL.md" in entries
    hooking = readme.split("## Hooking it up\n", 1)[1].split("\n## ", 1)[0]
    settings = json.loads(hooking.split("```json\n", 1)[1].split("```", 1)[0])
    starts = settings["hooks"]["SessionStart"]
    assert len(starts) == 3
    for entry, part in zip(starts, ("head", "rows", "summaries")):
        assert entry["matcher"] == "startup|resume|clear|compact|fork"
        hook, = entry["hooks"]
        assert hook["timeout"] == 45
        assert 's="$(git show origin/ergane-buildout:operator/session-brief.py)" && exec' in hook["command"]
        assert shlex.split(hook["command"])[-2:] == ["--part", part]
    assert "Operator step" in hooking and "without `--part` still works as one string" in hooking
    assert readme.index("## Session hooks") < readme.index("## The brief's size")
    size = readme.split("## The brief's size\n", 1)[1].split("\n## ", 1)[0]
    for sentence in (
        "Nothing is hidden or dropped because of the warning.",
        "Each string the brief prints holds at most 9,500 characters, under Claude Code's limit of 10,000.",
        "A stale item is closed or kept on Bryan's word.",
        "Installing the skill is an Operator step.",
        "The brief's two files are temporary plumbing from the database to the session, which reads them; Bryan never opens or manages them.",
    ):
        assert sentence in size
    normalized = " ".join(size.split())
    for phrase in ("top of the head string", "does not document which of several strings Claude reads first",
                   "brief.<slug>.md", "brief-rows.<slug>.md", "$XDG_RUNTIME_DIR/ergane-brief", "/tmp/ergane-brief-<uid>",
                   "0700", "0600", "Every session start", "older than 24 hours", "3.5", "rounded up",
                   "ERGANE_BRIEF_WINDOW_TOKENS", "500000", "ERGANE_BRIEF_WARN_PERCENT", "default 1",
                   "ERGANE_BRIEF_STALE_ASK_DAYS` (7)", "ERGANE_BRIEF_STALE_GRANT_DAYS` (14)",
                   "ERGANE_BRIEF_STALE_WORK_DAYS` (3)", "rows.py keep", "Bryan's word", "--sizes",
                   "~/.agents/skills/ergane-brief", "~/.claude/skills/ergane-brief",
                   "../../.agents/skills/ergane-brief"):
        assert phrase in normalized
    assert COMMAND in size
    assert ('exec env ERGANE_BRIEF_WINDOW_TOKENS=500000 ERGANE_BRIEF_WARN_PERCENT=1 '
            'python3 -I -c "$s" --checkout "$PWD" --part head') in size
    assert "asks section falls back to the packet" not in readme
    assert "The brief reads them and never writes them." not in readme
    assert "with counts showing how many fit" not in readme
