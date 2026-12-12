"""US2: a turn's settings, brief and row paths stay within declared bounds."""

import io
import json
import os
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest


REPO = Path(__file__).resolve().parents[1]
OPERATOR = REPO / "operator"


def rendered_settings(tmp_path):
    template = (OPERATOR / "turn-settings.json").read_text()
    paths = {name: str(tmp_path / name) for name in ("tree", "checkout", "ops", "repo_checkout")}
    paths["repo"] = "ergane"
    for name, path in paths.items():
        template = template.replace("{" + name + "}", path)
    return json.loads(template), paths


def test_the_template_renders_as_json(tmp_path):
    # Since 286, the checkout read names the turn's repository checkout.
    settings, paths = rendered_settings(tmp_path)
    assert set(settings) == {"permissions", "enableAllProjectMcpServers", "hooks"}
    assert set(settings["permissions"]) == {"defaultMode", "allow", "deny"}
    assert settings["permissions"]["defaultMode"] == "dontAsk"
    expected = [
        *[f"Bash(python3 -I {paths['tree']}/operator/act.py {verb} *)" for verb in
          ("press", "answer", "run-row", "defer", "status", "pending", "show")],
        *[f"Bash(python3 -I {paths['tree']}/operator/rows.py {verb} *)" for verb in
          ("ask", "work", "close-work")],
        f"Read(/{paths['ops']}/away-log.md)",
        f"Read(/{paths['ops']}/operator/**)",
        f"Read(/{paths['ops']}/turns/**)",
        f"Read(/{paths['repo_checkout']}/**)",
    ]
    allowed = settings["permissions"]["allow"]
    assert set(allowed) == set(expected)
    assert len(allowed) == len(expected)
    reads = [rule for rule in allowed if rule.startswith("Read(")]
    assert len(reads) == 4
    assert all(rule.startswith("Read(//") for rule in reads)


def test_every_bash_rule_is_a_fixed_prefix_and_forbidden_tools_are_denied(tmp_path):
    # Since 286, turns cannot register or close repositories.
    settings, paths = rendered_settings(tmp_path)
    allowed = settings["permissions"]["allow"]
    for rule in allowed:
        if rule.startswith("Bash("):
            assert re.fullmatch(
                r"Bash\(python3 -I " + re.escape(paths["tree"])
                + r"/operator/(act|rows)\.py [a-z-]+ \*\)", rule,
            )
    tools = {"Write", "Edit", "NotebookEdit", "Agent", "Skill", "WebFetch", "WebSearch",
             "EnterWorktree", "ExitWorktree"}
    shells = {f"Bash({verb} *)" for verb in
              ("bash", "sh", "uv", "git", "gh", "temporal", "systemctl", "systemd-run")}
    rows = {f"Bash(python3 -I {paths['tree']}/operator/rows.py {verb} *)" for verb in
            ("grant", "close-grant", "answer", "import-packet", "queue", "claim", "finish", "expire", "repo", "close-repo")}
    expected = tools | shells | rows
    denied = settings["permissions"]["deny"]
    assert set(denied) == expected
    assert len(denied) == len(expected)
    assert not set(allowed) & expected
    assert not any("mcp" in rule.lower() for rule in [*allowed, *denied])
    assert settings["enableAllProjectMcpServers"] is False


def test_only_the_brief_session_start_hook_and_three_placeholders_exist(tmp_path):
    # Since 286, five placeholders render a repository-specific brief hook.
    template = (OPERATOR / "turn-settings.json").read_text()
    raw = json.loads(template)
    strings = [*raw["permissions"]["allow"], *raw["permissions"]["deny"],
               raw["hooks"]["SessionStart"][0]["hooks"][0]["command"]]
    assert {match for value in strings for match in re.findall(r"\{([^{}]*)\}", value)} == {
        "tree", "checkout", "ops", "repo", "repo_checkout",
    }
    settings, paths = rendered_settings(tmp_path)
    assert settings["hooks"] == {
        "SessionStart": [{
            "matcher": "startup",
            "hooks": [{
                "type": "command",
                "command": f"python3 -I {paths['tree']}/operator/session-brief.py --repo {paths['repo']} --checkout {paths['checkout']}",
                "timeout": 45,
            }],
        }],
    }


def test_the_prompt_carries_the_seven_points_in_order_within_6000_characters():
    # Since 287, commands use their verbs in prose and their whole deployed forms in the list.
    prompt = (OPERATOR / "turn.md").read_text()
    assert len(prompt) <= 6000
    text = " ".join(prompt.split())
    points = (
        "You are an Ergane operator turn",
        "You act on the floor only through `act.py`.",
        "A deadline turn presses or answers first, and reasons after.",
        "An ordinary turn",
        "You never record a grant.",
        "The wake claimed your event or queued row before starting you",
        "Stop when your event is handled.",
    )
    positions = [text.index(point) for point in points]
    assert positions == sorted(positions)
    for phrase in (
        "started by the wake for one event, with nobody watching.",
        "Act only through the allowed commands. Everything else is denied.",
        "A denial means you stop and record an ask, not that you try another way.",
        "half-done work with the `work` command",
        "run the `show` command, then the `press` command with `RETRY` if it is offered, else with `KILL`.",
        "answer it with the `answer` command if it is about what the spec means.",
        'act.py defer <id> --reason "<ask_id>" --by "<your name>"',
        "For anything beyond the bounds, record an ask with the `ask` command, then run the `defer` command",
        "Grants come only from Bryan's words in a session he is in.",
        'act.py run-row <queue_id> --by "<your name>"',
        "under the name in your prompt.",
        "in the foreground, and wait for it. Do not claim anything else.",
        "Your last message says, in one or two lines, what you did and what is left.",
    ):
        assert phrase in text


@pytest.mark.parametrize("hook", [{"session_id": "fixture-session"},
                                  {"session_id": "another-owner"}, {}])
def test_the_landed_brief_has_operators_for_every_session_without_reading_ownership(
    tmp_path, monkeypatch, capsys, hook,
):
    monkeypatch.setenv("ERGANE_OPS_DIR", str(tmp_path))
    packet = tmp_path / "operator" / "operator-packet.json"
    packet.parent.mkdir()
    packet.write_text(json.dumps({
        "ownership": {"owner_task_id": "another-owner", "owner_status": "appointed"},
        "authorizations": {"approval_required": [{"action": "land", "scope": "fixture PR"}]},
    }))
    source = (OPERATOR / "session-brief.py").read_text()
    assert "ownership" not in source
    namespace = {"__name__": "landed_brief_282_us2"}
    exec(compile(source, "<landed brief>", "exec"), namespace)
    assert "__file__" not in namespace
    for name in ("floor", "wake_daemon", "bounds", "peer_drops", "pull_requests",
                 "findings", "specs", "away_log"):
        namespace[name] = lambda: "fixture source"

    def no_live_read(*args, **kwargs):
        pytest.fail("the brief attempted a live command")

    namespace["run"] = no_live_read
    monkeypatch.setattr(sys, "argv", ["-c", "--text", "--checkout", str(tmp_path)])
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(hook)))
    assert namespace["main"]() == 0
    output = capsys.readouterr().out
    assert (
        "## Operators\nThere is no seat, so every session in this checkout acts within the bounds below. "
        "Queued actions are claimed through rows.py, so two sessions never run one.\n"
    ) in output
    assert output.index("## Operators") == output.index("## ")
    assert output.index("## Operators") < output.index("## Floor")
    for forbidden in ("## Seat", "NOT the seat", "Stay read-only", "appoints you", "identity is unchecked"):
        assert forbidden.lower() not in output.lower()
    # Since 285, missing rows never fall back to the packet.
    assert "- ask land: fixture PR" not in output
    assert "## Open asks\nno rows yet" in output
    # Since 285, the brief fits each injected string.
    assert namespace["INJECT_LIMIT_CHARS"] == 9500


# These are valid invocations for the existing verbs, so a refusal must happen
# before a state transition rather than because required arguments are missing.
ROW_ARGUMENTS = (
    ("ask", ["--question", "A fixture question?"]),
    ("answer", ["--state", "declined"]),
    ("grant", ["--action", "observe", "--scope", "fixture", "--source", "Bryan's words"]),
    ("close-grant", ["--state", "revoked"]),
    ("work", ["--what", "fixture work", "--where", "fixture", "--next", "review"]),
    ("close-work", ["--state", "done"]),
    ("import-packet", []),
    ("queue", ["--grant", "fixture", "--when", '{"ready":true}', "--run", '["never-run"]',
               "--expires", "2099-01-01T00:00:00Z"]),
    ("claim", []),
    ("finish", ["--outcome", "done"]),
)


def row_env(tmp_path):
    env = os.environ.copy()
    env["ERGANE_OPS_DIR"] = str(tmp_path)
    env.pop("ERGANE_TURN_DIR", None)
    return env


def run_rows(tmp_path, env, *args):
    return subprocess.run(
        [sys.executable, "-I", str(OPERATOR / "rows.py"), *args],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=10,
    )


def files_under(root):
    return {str(path.relative_to(root)): path.read_bytes() if path.is_file() else None
            for path in root.rglob("*")}


def path_flags(tmp_path):
    for option, path in (
        ("--db", tmp_path / "requested" / "operator" / "operator.db"),
        ("--away-log", tmp_path / "requested" / "away-log.md"),
    ):
        for length in range(3, len(option) + 1):
            prefix = option[:length]
            for args in ([prefix, str(path)], [f"{prefix}={path}"]):
                yield option, prefix, args


@pytest.mark.parametrize("verb,arguments", ROW_ARGUMENTS, ids=[row[0] for row in ROW_ARGUMENTS])
def test_every_rows_verb_refuses_full_equals_and_abbreviated_path_flags_without_writes(
    tmp_path, verb, arguments,
):
    env = row_env(tmp_path)
    env["ERGANE_TURN_DIR"] = str(tmp_path / "turns" / "1")
    argv = [verb, "--by", "daemon turn 1", *arguments]
    if verb != "import-packet":
        argv += ["--id", "fixture"]
    before = files_under(tmp_path)
    for option, prefix, flags in path_flags(tmp_path):
        result = run_rows(tmp_path, env, *argv, *flags)
        assert result.returncode == 2, (verb, flags, result.stderr)
        if prefix == option:
            assert result.stderr.strip() == "rows: refused: no path flags inside a turn"
        else:
            assert "unrecognized arguments" in result.stderr
        assert result.stdout == ""
        assert files_under(tmp_path) == before


@pytest.mark.parametrize("turn", ["", "fixture-turn"])
def test_refused_paths_leave_an_existing_database_and_log_unchanged(tmp_path, turn):
    env = row_env(tmp_path)
    result = run_rows(tmp_path, env, "ask", "--id", "existing", "--question", "Keep this?", "--by", "fixture")
    assert result.returncode == 0, result.stderr
    before = files_under(tmp_path)
    env["ERGANE_TURN_DIR"] = turn
    for option, path in (("--db", tmp_path / "operator" / "operator.db"),
                         ("--away-log", tmp_path / "away-log.md")):
        result = run_rows(tmp_path, env, "ask", "--id", "new", "--question", "Another?",
                          "--by", "fixture", f"{option}={path}")
        assert result.returncode == 2
        assert result.stderr.strip() == "rows: refused: no path flags inside a turn"
        assert files_under(tmp_path) == before


@pytest.mark.parametrize("equals", [False, True], ids=["separate", "equals"])
def test_path_flags_outside_a_turn_still_write_the_named_paths(tmp_path, equals):
    env = row_env(tmp_path / "default-ops")
    db, log = tmp_path / "operator" / "operator.db", tmp_path / "away-log.md"
    flags = []
    for option, path in (("--db", db), ("--away-log", log)):
        flags.extend([f"{option}={path}"] if equals else [option, str(path)])
    result = run_rows(tmp_path, env, "ask", "--id", "fixture", "--question", "Proceed?",
                      "--by", "fixture session", *flags)
    assert result.returncode == 0, result.stderr
    with sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True) as conn:
        assert conn.execute("SELECT question, asked_by, state FROM asks WHERE ask_id='fixture'").fetchone() == (
            "Proceed?", "fixture session", "open",
        )
    assert "rows ask fixture: Proceed?" in log.read_text()
    assert not (tmp_path / "default-ops").exists()


@pytest.mark.parametrize("inside_turn", [False, True], ids=["session", "turn"])
def test_default_paths_and_allowed_work_verbs_still_work(tmp_path, inside_turn):
    env = row_env(tmp_path)
    if inside_turn:
        env["ERGANE_TURN_DIR"] = str(tmp_path / "turns" / "1")
    commands = (
        ("ask", "--id", "fixture-ask", "--question", "Proceed?"),
        ("work", "--id", "fixture-work", "--what", "Review", "--where", "fixture", "--next", "finish"),
        ("close-work", "--id", "fixture-work", "--state", "done"),
    )
    for command in commands:
        result = run_rows(tmp_path, env, *command, "--by", "fixture")
        assert result.returncode == 0, result.stderr
    db = tmp_path / "operator" / "operator.db"
    with sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True) as conn:
        assert conn.execute("SELECT state FROM asks WHERE ask_id='fixture-ask'").fetchone() == ("open",)
        assert conn.execute("SELECT state FROM work WHERE work_id='fixture-work'").fetchone() == ("done",)
    lines = (tmp_path / "away-log.md").read_text().splitlines()
    assert [line.split("rows ")[1].split()[0] for line in lines] == ["ask", "work", "close-work"]


def test_readme_names_the_files_and_reserves_lane_installation_for_the_operator():
    readme = (OPERATOR / "README.md").read_text()
    entries = readme.split("## What stays outside git", 1)[0]
    for name in ("act.py", "turn-settings.json", "turn.md"):
        assert f"- `{name}`" in entries
    assert "These files are for an operator session:" in readme
    assert "the operators, the floor" in entries
    assert "The seat check still reads" not in readme
    assert "There is no seat: every operator session acts within the bounds." in readme
    assert "the plate-solver seat's drops" in readme
    turns = " ".join(readme.split("## Turns\n", 1)[1].split("\n## ", 1)[0].split())
    for phrase in (
        "The seat check is gone.",
        "`deadline`: press a bounded escalation choice or answer a question near expiry",
        "`judgment`: handle events that need judgment within the bounds.",
        "`queue`: run a due, granted queued row through `act.py run-row`.",
        "Installing the turn lanes and enabling a lane is an Operator step on Bryan's word.",
        "The `run_granted_queued_row` bound must land in `bounds.yaml` before the `queue` lane can run anything.",
        "The installed launcher is a copy",
        "`wake-current.sh` has been copied again and `ERGANE_OPERATOR_LANES` is set in the service",
    ):
        assert phrase in turns
