"""The wake gives each turn whole commands matching its deployed allowlist."""

import argparse
import json
import re
from pathlib import Path

import pytest

from tests.test_282_us3_the_wake_runs_turns_in_two_lanes import NOW, Rig, load


REPO = Path(__file__).resolve().parents[1]


def render(text, rig):
    for name, value in (("tree", REPO), ("checkout", rig.checkout), ("ops", rig.root)):
        text = text.replace("{" + name + "}", str(value))
    return text


def prompt_commands(text):
    prefix = f"python3 -I {REPO}/operator/"
    return [span for span in re.findall(r"`([^`\n]+)`", text) if span.startswith(prefix)]


def bash_prefixes(rules):
    prefixes = []
    for rule in rules:
        if rule.startswith("Bash("):
            # Claude Code documents this shape as also allowing the bare prefix.
            assert re.fullmatch(r"Bash\([^*]+ \*\)", rule), rule
            assert rule.count("*") == 1, rule
            prefixes.append(rule[len("Bash("):-len(" *)")])
    return prefixes


def matches(command, prefix):
    return command == prefix or command.startswith(prefix + " ")


def command_pair(command):
    match = re.match(
        r"python3 -I " + re.escape(str(REPO)) + r"/operator/(act|rows)\.py ([a-z-]+)(?: |$)",
        command,
    )
    assert match, command
    return match.groups()


@pytest.fixture
def started_turn(tmp_path, monkeypatch):
    monkeypatch.setenv("ERGANE_OPS_DIR", str(tmp_path))
    monkeypatch.delenv("ERGANE_TURN_DIR", raising=False)
    rig = Rig(tmp_path)
    event = rig.event()
    rig.act(("deadline",), now=NOW)
    turn, = rig.turns()
    assert (turn["claim_id"], turn["lane"], turn["outcome"]) == (event, "deadline", "running")
    directory = rig.root / "turns" / str(turn["turn_id"])
    return rig, directory


@pytest.fixture
def rendered_turn(started_turn):
    rig, directory = started_turn
    # Read the template directly so S2–S4 also detect 282's bare forms before
    # the wake learns to write a rendered turn.md (the T007 negative control).
    text = render((REPO / "operator/turn.md").read_text(), rig)
    settings = json.loads((directory / "settings.json").read_text())
    return text, settings


def test_the_started_argv_appends_the_turns_own_rendered_prompt(started_turn):
    rig, directory = started_turn
    argv = next(call[0] for call in rig.calls if call[0][0] == "systemd-run")
    prompt_file = directory / "turn.md"
    assert argv[argv.index("--append-system-prompt-file") + 1] == str(prompt_file)
    assert prompt_file.is_file()


def test_every_script_verb_is_preceded_by_the_whole_deployed_command(rendered_turn):
    text, _ = rendered_turn
    verbs = {}
    for script in ("act", "rows"):
        parser = load(script).parser()
        subparsers, = [action for action in parser._actions
                      if isinstance(action, argparse._SubParsersAction)]
        verbs[script] = set(subparsers.choices)
    bare = [match.group() for match in re.finditer(r"(act|rows)\.py ([a-z][a-z-]*)", text)
            if match[2] in verbs[match[1]]
            and not text[:match.start()].endswith(f"python3 -I {REPO}/operator/")]
    assert not bare, f"{len(bare)} bare script verbs: {bare}"


def test_each_command_matches_one_allow_and_no_deny_and_has_no_shell_operator(rendered_turn):
    text, settings = rendered_turn
    allowed = bash_prefixes(settings["permissions"]["allow"])
    denied = bash_prefixes(settings["permissions"]["deny"])
    commands = prompt_commands(text)
    assert len(commands) == 12
    for command in commands:
        assert sum(matches(command, prefix) for prefix in allowed) == 1, command
        assert not any(matches(command, prefix) for prefix in denied), command
        without_placeholders = re.sub(r"<[^<>]+>", "X", command)
        assert not any(token in without_placeholders
                       for token in ("&&", "||", ";", "|", "&", "$(", "`", ">", "<")), command
    for command in (
        "act.py show 0123456789ab",
        "operator/act.py show 0123456789ab",
        "python3 operator/act.py show 0123456789ab",
        "uv run python operator/act.py show 0123456789ab",
        "act.py pending",
    ):
        assert not any(matches(command, prefix) for prefix in allowed), command


def test_the_commands_cover_exactly_the_allowlisted_script_verbs(rendered_turn):
    text, settings = rendered_turn
    actual = {command_pair(command) for command in prompt_commands(text)}
    expected = {command_pair(prefix) for prefix in bash_prefixes(settings["permissions"]["allow"])}
    assert actual == expected
