"""The judge is shown what the factory measured, and nothing else changes.

116-US1. `judge_required(gate_results, output_check, criteria)` is the guard the
workflow puts immediately in front of the judge: it takes the gate results, uses
them to decide whether a verdict is still open, and then the caller assembles a
prompt that has no room for them. The gate results are in the caller's hand on
the line before, and they are thrown away — so a scenario whose Then-clause is a
runtime outcome ("Then the suite passes") is handed to a model told that if the
evidence is not in the diff, the scenario does not pass. It fails, correctly,
forever: no patch can contain a test run.

Five claims are asserted here, and four of them are about restraint rather than
about the new section:

- **The section carries the measurement** (US1-S1, FR-001): every gate's name,
  its recorded status and its exit code, because those three are what a
  Then-clause can name.
- **A failing gate carries its output tail, bounded** (US1-S2, FR-002). No
  failing gate can reach the judge today — `judge_required` returns True only
  when every gate passed — but the assembler may not be written as though that
  guarantee were load-bearing, and an unbounded 32 KiB tail would spend on one
  gate what the diff needs.
- **Absent gate results mean today's prompt, byte for byte** (US1-S3, FR-003,
  plan trap 3). The whole existing judge corpus compares assembled prompts; a
  section rendered unconditionally would rewrite all of it and bury the change.
  The control below is a golden assembly, so "identical" is a fact about bytes
  rather than about the absence of a heading.
- **Gates and diff share the evidence allowance** (225): both arrive whole
  within `JUDGE_EVIDENCE_LIMIT`, independently of the legacy abridger default.
- **Order is not cosmetic** (US1-S5, FR-005): the standard is established before
  the evidence measured against it, so the gate results sit after the scenarios
  and before the diff.

And one claim about the instruction, which is the difference between this story
working and this story being mechanical (plan trap 1): a prompt that carries the
gate results while still saying "if the evidence is not in the diff, the
scenario does not pass" produces a judge that reads the measurement and then
explains why it may not use it. The widening is to *named measurements* and to
nothing else — the looks-reasonable prohibition stays (plan trap 2).
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from factory.verify.diffbounds import assembled, review_evidence_size
from factory.verify.judge import (
    DIFF_INPUT_LIMIT,
    GATE_OUTPUT_TAIL_LIMIT,
    GATE_SECTION_HEADING,
    SYSTEM_PROMPT,
    _gate_blocks,
    build_prompt,
)
from factory.verify.models import (
    CriteriaSet,
    GateResult,
    GateStatus,
    Requirement,
    RequirementKind,
    Scenario,
)

# --- the criteria under judgment ---------------------------------------------
#
# Deliberately small, and hand-built: the control below quotes the whole
# assembled user message literally, and a golden nobody can read is a golden
# nobody maintains.

SCENARIO = Scenario(
    scenario_id="US1-S1",
    steps=[
        "**Given** a set of gate results and a criteria set",
        "**When** the judge prompt is assembled",
        "**Then** the prompt carries each gate's name, status and exit code",
    ],
    raw_text=(
        "1. **Given** a set of gate results and a criteria set, **When** the "
        "judge prompt is assembled, **Then** the prompt carries each gate's "
        "name, status and exit code."
    ),
)

STORY = Requirement(
    key="US1",
    kind=RequirementKind.STORY,
    title="The judge is shown the gate results",
    priority="P1",
    body=(
        "As an operator, the judge scores a scenario whose Then-clause is a "
        "runtime outcome using the factory's own measurement of that outcome."
    ),
    scenarios=[SCENARIO],
)

FUNCTIONAL = Requirement(
    key="FR-001",
    kind=RequirementKind.FUNCTIONAL,
    title=None,
    priority=None,
    body=(
        "The judge prompt MUST carry each gate's name, status and exit code for "
        "the attempt being scored."
    ),
    scenarios=[],
)

CRITERIA = CriteriaSet(
    feature="116-the-judge-scores-against-what-the-factory-measured",
    spec_ref="judge-sees-gates/shown-the-measurement",
    requirements=[STORY, FUNCTIONAL],
    source_path="specs/116-the-judge-scores-against-what-the-factory-measured/spec.md",
    source_sha256="c0ffee" + "0" * 58,
    snapshotted_at="2026-08-28T10:00:00Z",
)

SMALL_DIFF = (
    "diff --git a/factory/verify/judge.py b/factory/verify/judge.py\n"
    "index 1111111..2222222 100644\n"
    "--- a/factory/verify/judge.py\n"
    "+++ b/factory/verify/judge.py\n"
    "@@ -248,1 +248,1 @@ def build_prompt(\n"
    "-def build_prompt(criteria, diff_text, *, prior_feedback=None):\n"
    "+def build_prompt(criteria, diff_text, *, prior_feedback=None, gate_results=None):\n"
)

#: What `prepare_diff` puts in front of the judge for `SMALL_DIFF`: under the
#: limit the diff is passed through untouched behind its always-complete file
#: listing, so the golden can state it exactly.
SMALL_DIFF_PREPARED = (
    "Changed files (1):\n  factory/verify/judge.py | +1 -1\n\n" + SMALL_DIFF
)

SCENARIOS_HEADING = "# Acceptance scenarios"
DIFF_HEADING = "# Diff produced by the node"


# --- gate fixtures ------------------------------------------------------------


def gate(
    name: str,
    status: GateStatus = GateStatus.PASS,
    *,
    exit_code: int | None = 0,
    command: str | None = None,
    output_tail: str = "",
) -> GateResult:
    return GateResult(
        name=name,
        command=command if command is not None else f"uv run {name}",
        status=status,
        exit_code=exit_code,
        duration_s=1.5,
        output_tail=output_tail,
    )


GREEN_GATES = [
    gate("test", command="uv run pytest -q", output_tail="12 passed in 0.14s\n"),
    gate("lint", command="uv run ruff check", output_tail="All checks passed!\n"),
]


def user_message(**kwargs: Any) -> str:
    return build_prompt(CRITERIA, SMALL_DIFF, **kwargs).messages[1]["content"]


# --- T001 (US1-S1, FR-001) ----------------------------------------------------


def test_the_prompt_carries_each_gates_name_status_and_exit_code() -> None:
    """The three facts a Then-clause can name, for every gate that ran."""
    content = user_message(gate_results=GREEN_GATES)

    assert GATE_SECTION_HEADING in content, (
        "the assembled prompt has no gate-results section; the judge is still "
        "guessing at outcomes this factory already measured (FR-001)"
    )
    for measured in GREEN_GATES:
        assert measured.name in content, f"gate {measured.name!r} is not named"
        assert measured.command in content, (
            f"gate {measured.name!r} is named without the command it ran; a "
            "gate name alone does not say what was measured"
        )

    section = content[content.index(GATE_SECTION_HEADING) :]
    for measured in GREEN_GATES:
        heading = next(
            line
            for line in section.splitlines()
            if line.startswith("## ") and measured.name in line
        )
        assert "PASS" in heading, (
            f"gate {measured.name!r} is carried without its recorded status: {heading!r}"
        )
        assert "0" in heading, (
            f"gate {measured.name!r} is carried without its exit code: {heading!r}"
        )


def test_a_gate_that_never_exited_says_so_rather_than_reading_as_zero() -> None:
    """`exit_code` is None exactly when there was no exit to read — a timeout, or
    a `factory.yaml` the config gate could not use. Rendering that as `0` would
    put the one word a judge reads as success next to a gate that never ran."""
    content = user_message(
        gate_results=[gate("test", GateStatus.TIMEOUT, exit_code=None)]
    )

    section = content[content.index(GATE_SECTION_HEADING) :]
    heading = next(
        line for line in section.splitlines() if line.startswith("## ") and "test" in line
    )
    assert "TIMEOUT" in heading
    assert "0" not in heading, (
        f"a gate with no exit code reads as having exited 0: {heading!r}"
    )


# --- T002 (US1-S2, FR-002) ----------------------------------------------------


def test_a_failing_gate_carries_its_output_tail_bounded_to_a_stated_length() -> None:
    """A failing gate cannot reach the judge today — `judge_required` returns
    True only when every gate passed — and the assembler must not be written as
    though that guarantee were load-bearing (US1-S2). `output_tail` is up to
    32 KiB, so it is carried bounded and the bound is said out loud."""
    ending = "E   assert 1 == 2\nFAILED tests/test_thing.py::test_it\n"
    long_tail = "noise that scrolled past\n" * 4_000 + ending
    assert len(long_tail) > GATE_OUTPUT_TAIL_LIMIT

    content = user_message(
        gate_results=[
            gate("test", GateStatus.FAIL, exit_code=1, output_tail=long_tail)
        ]
    )
    section = content[content.index(GATE_SECTION_HEADING) :]

    assert ending in section, (
        "the bound kept the head of the recorded output; a failure is at the "
        "end, which is why this is a tail"
    )
    assert long_tail not in section, "the 32 KiB tail was carried whole"
    assert str(GATE_OUTPUT_TAIL_LIMIT) in section, (
        "the tail is bounded without stating the length it was bounded to "
        "(FR-002); an unstated elision reads as an agent that produced nothing"
    )

    noise = "noise that scrolled past\n"
    assert content.count(noise) * len(noise) <= GATE_OUTPUT_TAIL_LIMIT, (
        "more of the recorded output reached the prompt than the stated bound "
        "allows"
    )


def test_the_bound_is_enforced_on_a_tail_longer_than_it() -> None:
    """The carried tail is never longer than the stated length, and the elision
    is marked — an unmarked cut is indistinguishable from output that stopped."""
    long_tail = "x" * (GATE_OUTPUT_TAIL_LIMIT * 3)
    content = user_message(
        gate_results=[
            gate("test", GateStatus.FAIL, exit_code=1, output_tail=long_tail)
        ]
    )

    assert "x" * (GATE_OUTPUT_TAIL_LIMIT + 1) not in content, (
        f"more than {GATE_OUTPUT_TAIL_LIMIT} characters of the recorded tail "
        "reached the prompt; the bound does not hold"
    )
    assert "x" * GATE_OUTPUT_TAIL_LIMIT in content, (
        "the bound cut more than it was declared to"
    )
    assert "elided" in content or "truncated" in content, (
        "the tail was cut without a marker saying so"
    )


def test_a_passing_gate_carries_no_output_tail() -> None:
    """FR-002 bounds the tail to gates that did not pass. A green suite's
    output proves nothing a recorded PASS does not already prove, and every
    byte of it is a byte the diff does not get."""
    content = user_message(gate_results=GREEN_GATES)

    assert "12 passed in 0.14s" not in content, (
        "a passing gate's output tail is carried; PASS is the measurement, and "
        "the transcript behind it is not"
    )


# --- T003 (US1-S3, FR-003) — the control, plan trap 3 -------------------------


def golden_user_message() -> str:
    """Today's assembled user message, stated rather than computed.

    This is the control FR-003 asks for: byte-identity with the prompt the
    current code path produces, written out so that a section rendered
    unconditionally — or a stray blank line — fails here instead of quietly
    rewriting every prompt comparison in the judge's existing test corpus.
    """
    return (
        "# Requirements under verification\n"
        "\n"
        f"Feature: {CRITERIA.feature}\n"
        f"Spec ref: {CRITERIA.spec_ref}\n"
        "\n"
        f"## {STORY.key} — {STORY.title} (Priority: {STORY.priority})\n"
        "\n"
        f"{STORY.body}\n"
        "\n"
        f"## {FUNCTIONAL.key}\n"
        "\n"
        f"{FUNCTIONAL.body}\n"
        "\n"
        f"{SCENARIOS_HEADING}\n"
        "\n"
        "Score each of these on its own and echo its id exactly as written here.\n"
        "\n"
        f"## {SCENARIO.scenario_id}\n"
        "\n"
        f"{SCENARIO.raw_text}\n"
        "\n"
        f"{DIFF_HEADING}\n"
        "\n"
        f"{SMALL_DIFF_PREPARED}"
    )


def test_with_no_gate_results_the_prompt_is_byte_identical_to_todays() -> None:
    """The section is additive, and its absence is the current behaviour."""
    assert user_message() == golden_user_message()


@pytest.mark.parametrize("absent", [None, [], ()])
def test_every_spelling_of_no_gate_results_assembles_todays_prompt(
    absent: object,
) -> None:
    """`None` and an empty sequence are the same fact — nothing was measured to
    show — and neither may grow a heading over an empty list."""
    assert user_message(gate_results=absent) == golden_user_message()
    assert GATE_SECTION_HEADING not in user_message(gate_results=absent)


def test_the_system_message_is_unchanged_by_the_presence_of_gate_results() -> None:
    """The instruction is one constant, sent every time. A system prompt that
    varied with the gate results would be a second place the judge's standard is
    decided."""
    with_gates = build_prompt(CRITERIA, SMALL_DIFF, gate_results=GREEN_GATES)
    without = build_prompt(CRITERIA, SMALL_DIFF)

    assert with_gates.messages[0] == without.messages[0]
    assert with_gates.messages[0] == {"role": "system", "content": SYSTEM_PROMPT}


# --- T004 (US1-S4, FR-004, plan trap 4) ---------------------------------------


def diff_assembling_to(target: int) -> str:
    """A one-file diff whose assembly measures exactly `target` bytes.

    Measured with `diffbounds.assembled` — the same measurement `prepare_diff`
    compares against the limit — so a test about the accounting does not invent
    a second way of counting.
    """
    header = (
        "diff --git a/big.py b/big.py\n"
        "index 1111111..2222222 100644\n"
        "--- a/big.py\n"
        "+++ b/big.py\n"
        "@@ -0,0 +1,2001 @@\n"
    )
    body = "".join(f"+line {index:06d}\n" for index in range(2_000))
    stem = header + body + "+\n"

    pad = target - assembled(stem)[0]
    assert pad >= 0, f"the stem alone already measures more than {target}"
    # Padding an existing line changes no line count, so the file listing — and
    # therefore the assembly — grows by exactly `pad` bytes.
    return header + body + "+" + "x" * pad + "\n"


def test_the_gate_section_and_maximum_diff_are_carried_whole() -> None:
    """225: gates share an independent evidence allowance, without abridging."""
    at_the_limit = diff_assembling_to(DIFF_INPUT_LIMIT)
    assert assembled(at_the_limit)[0] == DIFF_INPUT_LIMIT

    alone = build_prompt(CRITERIA, at_the_limit)
    assert alone.truncated_input is False, (
        "the control diff was already over the limit; this test proves nothing"
    )

    beside_gates = build_prompt(CRITERIA, at_the_limit, gate_results=GREEN_GATES)
    assert beside_gates.truncated_input is False
    assert at_the_limit in beside_gates.messages[-1]["content"]
    for gate in GREEN_GATES:
        assert gate.command in beside_gates.messages[-1]["content"]


def test_the_gate_section_and_the_diff_together_stay_under_the_input_limit() -> None:
    """Whole gates and diff fit the separately named judge evidence limit."""
    from factory.verify.diffbounds import JUDGE_EVIDENCE_LIMIT
    content = build_prompt(
        CRITERIA, diff_assembling_to(DIFF_INPUT_LIMIT), gate_results=GREEN_GATES
    ).messages[1]["content"]

    evidence = content[content.index(GATE_SECTION_HEADING) :]
    assert len(evidence.encode("utf-8")) <= JUDGE_EVIDENCE_LIMIT, (
        "the gate section plus the diff run past the judge's input limit; the "
        "section escaped the accounting the diff is held to (FR-004)"
    )


# --- T005 (US1-S5, FR-005) ----------------------------------------------------


def test_the_gate_results_appear_after_the_scenarios_and_before_the_diff() -> None:
    """The order is not cosmetic: the standard is established before the
    evidence measured against it, and the diff stays last because it is the only
    part that may have been cut."""
    content = user_message(gate_results=GREEN_GATES)

    scenarios = content.index(SCENARIOS_HEADING)
    gates = content.index(GATE_SECTION_HEADING)
    diff = content.index(DIFF_HEADING)

    assert scenarios < gates < diff, (
        "the assembled sections run scenarios/gates/diff in the wrong order: "
        f"{scenarios}, {gates}, {diff} (FR-005)"
    )


def test_prior_feedback_still_precedes_the_diff_when_gates_are_carried() -> None:
    """FR-006 of 002 put the previous attempt's feedback ahead of the diff, and
    US1 may not reorder it out from under that claim."""
    content = build_prompt(
        CRITERIA,
        SMALL_DIFF,
        prior_feedback="US1-S1 fails: the section is never rendered.",
        gate_results=GREEN_GATES,
    ).messages[1]["content"]

    feedback = content.index("# Feedback on the previous attempt")
    assert content.index(SCENARIOS_HEADING) < feedback < content.index(DIFF_HEADING)
    assert content.index(GATE_SECTION_HEADING) < content.index(DIFF_HEADING)


# --- T006 (FR-001, plan traps 1 and 2) ----------------------------------------


def flattened_prompt() -> str:
    """`SYSTEM_PROMPT` with its line wrapping removed, so an assertion about a
    phrase is not an assertion about where the author broke the line."""
    return " ".join(SYSTEM_PROMPT.split())


def test_the_instruction_names_the_gate_results_as_this_factorys_measurement() -> None:
    """Plan trap 1. A section added while the instruction still says "if the
    evidence is not in the diff, the scenario does not pass" produces a judge
    that reads the measurement and then explains why it may not use it."""
    flat = flattened_prompt().lower()

    assert "gate result" in flat, (
        "the judge's instructions never mention the gate results; a section the "
        "instruction does not authorise is a section the judge will discount"
    )
    assert "measurement" in flat, (
        "the instructions do not say what the gate results are — this factory's "
        "own measurement of this attempt, not a summary of the diff"
    )
    assert "predict" in flat or "speculat" in flat or "guess" in flat, (
        "the instructions never forbid scoring a gate against what the judge "
        "predicts that gate would do, which is the failure this story exists for"
    )


def test_the_instruction_scores_a_then_clause_naming_a_gate_against_the_record() -> None:
    """The widening stated as the rule it is: a scenario whose Then-clause names
    a gate outcome is scored against the recorded result for that gate."""
    flat = flattened_prompt().lower()

    assert "then-clause" in flat or "then clause" in flat, (
        "the instructions never say what to do with a Then-clause that names a "
        "runtime outcome — the scenario shape this story exists to make scoreable"
    )
    assert "recorded" in flat, (
        "the instructions do not point the judge at the recorded result"
    )


def test_the_instruction_still_refuses_to_pass_on_a_general_impression() -> None:
    """Plan trap 2. The sentence being widened exists to stop the judge
    rubber-stamping; the widening is to named measurements, not to impressions."""
    assert "Never pass a scenario because the change looks reasonable overall." in (
        SYSTEM_PROMPT
    ), (
        "the looks-reasonable prohibition was weakened or removed while widening "
        "what counts as evidence; that trade is how this fix becomes a false PASS"
    )
    assert "individually" in SYSTEM_PROMPT, (
        "per-scenario scoring is no longer demanded; holistic passing is what "
        "the strict parser exists to refuse"
    )


# --- what the diff cannot show about itself -----------------------------------


def test_pasted_command_output_is_named_as_text_not_as_a_run() -> None:
    """071 US1 passed on output copied from its plan, and the reasoning said the
    commands had been run. The rule changes the description, not the score:
    Principle VIII asks agents to paste tool output."""
    flat = flattened_prompt()

    assert (
        "Command output pasted into the diff is text the agent committed, not a "
        "measurement"
    ) in flat
    assert "never say that the command was run" in flat
    assert "changes how you describe that evidence, not how you score it" in flat


# --- a skipped test is not a passing one --------------------------------------
#
# 109 US2 landed on a guarded live test that skips everywhere the factory runs:
# the gate was green, the test was in the diff, and nothing told the judge that
# the test had never executed.

SKIP_BLOCK = "skipped tests this gate reported"


def passing_tail(output_tail: str, diff_text: str = SMALL_DIFF) -> str:
    """The user message for one green gate that printed `output_tail`."""
    prompt = build_prompt(
        CRITERIA, diff_text, gate_results=[gate("test", output_tail=output_tail)]
    )
    return prompt.messages[1]["content"]


def test_a_passing_gate_shows_the_tests_pytest_skipped(tmp_path: Path) -> None:
    """pytest is asked for its own report here rather than quoted (D-098): what
    matters is that the wording it really prints reaches the judge."""
    suite = tmp_path / "test_guarded.py"
    suite.write_text(
        "import pytest\n"
        "def test_ordinary(): pass\n"
        "@pytest.mark.skipif(True, reason='no daemon here')\n"
        "def test_live(): raise AssertionError\n"
    )
    report = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-rs", "-p", "no:cacheprovider",
         "--rootdir", str(tmp_path), str(suite)],
        cwd=tmp_path, capture_output=True, text=True,
    )
    assert report.returncode == 0, report.stdout + report.stderr

    content = passing_tail(report.stdout)

    shown = content[content.index(SKIP_BLOCK) : content.index(DIFF_HEADING)]
    assert suite.name in shown
    assert "no daemon here" in shown


def test_a_bare_skip_count_says_that_no_test_was_named() -> None:
    content = passing_tail("11 passed, 1 skipped in 0.23s\n")

    shown = content[content.index(SKIP_BLOCK) : content.index(DIFF_HEADING)]
    assert "11 passed, 1 skipped in 0.23s" in shown
    assert "named none of the tests" in shown


def test_a_changed_files_skip_count_is_shown_before_the_others() -> None:
    """Some runners count skips a file at a time and name no test (vitest)."""
    lines = [
        f"✓ src/components/pkg{number}/thing.test.ts (3 tests | 1 skipped) 5ms"
        for number in range(60)
    ]
    path = "src/components/pkg59/thing.test.ts"
    diff = f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n@@ -1 +1 @@\n-old\n+new\n"

    content = passing_tail("\n".join(lines), diff)

    shown = content[content.index(SKIP_BLOCK) : content.index(DIFF_HEADING)]
    assert "more lines reporting skips not shown" in shown
    assert "pkg59/thing.test.ts" in shown


def test_the_judge_is_told_not_to_write_that_a_green_gate_failed() -> None:
    """A finding that says a passing gate failed is struck out as a contradiction,
    and the attempt could then pass on a test that never ran."""
    assert "never that the gate failed or did not pass" in flattened_prompt()


def test_pytest_skips_are_found_in_coloured_output(tmp_path: Path) -> None:
    """A colour code ends in a letter that touches the word it colours, so the
    word has to be found, and shown, without it."""
    suite = tmp_path / "test_guarded.py"
    suite.write_text("import pytest\n@pytest.mark.skip(reason='no daemon here')\ndef test_live(): pass\n")
    report = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-rs", "--color=yes", "-p", "no:cacheprovider",
         "--rootdir", str(tmp_path), str(suite)],
        cwd=tmp_path, capture_output=True, text=True,
    )
    assert report.returncode == 0, report.stdout + report.stderr
    assert "\x1b[" in report.stdout

    content = passing_tail(report.stdout)

    shown = content[content.index(SKIP_BLOCK) : content.index(DIFF_HEADING)]
    assert suite.name in shown and "no daemon here" in shown
    assert "\x1b" not in shown


def test_unittest_skips_are_found(tmp_path: Path) -> None:
    (tmp_path / "test_guarded.py").write_text(
        "import unittest\n"
        "class Guarded(unittest.TestCase):\n"
        "    @unittest.skip('no daemon here')\n"
        "    def test_live(self): pass\n"
    )
    for flags, expected in ([], "skipped=1"), (["-v"], "no daemon here"):
        report = subprocess.run(
            [sys.executable, "-m", "unittest", *flags, "test_guarded"],
            cwd=tmp_path, capture_output=True, text=True,
        )
        content = passing_tail(report.stdout + report.stderr)
        assert expected in content[content.index(SKIP_BLOCK) : content.index(DIFF_HEADING)]


@pytest.mark.parametrize("line, named", [
    ("--- SKIP: TestLive (0.00s)", True),
    ("test live::comes_up ... ignored", True),
    ("ok 3 - comes up # SKIP no daemon here", True),
    ("test result: ok. 5 passed; 0 failed; 2 ignored; 0 measured", False),
])
def test_other_runners_skips_are_found(line: str, named: bool) -> None:
    content = passing_tail(f"starting\n    {line}\ndone\n")

    shown = content[content.index(SKIP_BLOCK) : content.index(DIFF_HEADING)]
    assert line in shown
    assert ("named none of the tests" in shown) is not named
    assert "starting" not in shown and "done" not in shown


@pytest.mark.parametrize("tail", [
    "12 passed in 0.14s\n", "12 passed, 0 skipped\n", "",
    "OK (skipped=0)\n", "test result: ok. 5 passed; 0 failed; 0 ignored\n",
    "All checks passed, 3 files ignored\n",
])
def test_a_gate_with_no_skips_reads_as_it_did(tail: str) -> None:
    assert SKIP_BLOCK not in passing_tail(tail)
    assert passing_tail(tail) == passing_tail("")


def test_skips_in_the_files_this_diff_changes_are_shown_first() -> None:
    """The list is bounded, so what the bound drops must not be the one skip the
    story is about, and a dropped line is counted rather than lost."""
    touched = "SKIPPED tests/test_live.py::test_comes_up"
    others = [f"SKIPPED tests/test_other_{index}.py::test_live" for index in range(400)]
    diff = SMALL_DIFF + SMALL_DIFF.replace("factory/verify/judge.py", "tests/test_live.py")

    content = passing_tail("\n".join([*others, touched, "401 skipped"]), diff)

    shown = content[content.index(SKIP_BLOCK) : content.index(DIFF_HEADING)]
    assert touched in shown and "401 skipped" in shown
    assert shown.index(touched) < shown.index(others[0])
    kept = sum(line in shown for line in others)
    assert 0 < kept < len(others)
    assert f"{len(others) - kept} more" in shown
    assert len(shown) < GATE_OUTPUT_TAIL_LIMIT + 400


def test_the_skipped_lines_are_charged_to_the_same_evidence_limit() -> None:
    """The size check and the prompt have to measure one set of bytes."""
    results = [gate("test", output_tail="SKIPPED tests/test_live.py::test_up\n1 skipped\n")]
    blocks = _gate_blocks(results, SMALL_DIFF)

    _, gate_bytes = review_evidence_size(SMALL_DIFF, blocks)

    assert "\n".join(blocks) in build_prompt(
        CRITERIA, SMALL_DIFF, gate_results=results
    ).messages[1]["content"]
    assert gate_bytes == sum(len(block.encode()) + 1 for block in blocks)
    assert "tests/test_live.py::test_up" in "\n".join(blocks)


def test_the_instruction_says_a_skipped_test_did_not_run() -> None:
    flat = flattened_prompt()

    assert "A test the gate results list as skipped did not run" in flat
    # Narrow on purpose: a story that also has ordinary tests is not failed.
    assert "If other evidence shows the scenario, score it on that." in flat
    assert "the operator must run it where its guard is open" in flat
    # The lines are found by their wording, so finding none proves nothing.
    assert "a gate that lists none has not shown that every test ran" in flat


def test_the_instruction_says_an_approximate_figure_is_not_a_limit() -> None:
    """027 US2 was failed at 172.82 s against "toward the ~2m40s target"."""
    flat = flattened_prompt()

    assert (
        'A figure a criterion gives with "about", "roughly", "~" or "toward" is an '
        "aim, not a limit"
    ) in flat
    assert "Only explicit wording" in flat
    assert '"at most", "under", "no more than" or "at least"' in flat


def test_the_instruction_fails_work_that_says_its_own_requirement_is_unmet() -> None:
    """A story landed whose own source said it did not do what its MUST asked.
    The admission is a contradiction, so it has to be ruled on before the
    paragraph that makes a non-contradicting defect advisory."""
    flat = flattened_prompt()
    rule = flat.index("If text the diff adds")
    advisory = flat.index("If a defect visible in the diff does not contradict")

    assert rule < advisory
    stated = flat[rule:advisory]
    assert "states that a dispatched requirement or scenario is not met" in stated
    assert "deferred, stubbed or only partly done" in stated
    assert "contradicts that criterion and is not an advisory note" in stated
    assert "Fail the closest dispatched scenario" in stated
    # Hiding the gap is not the way out, or the rule rewards not admitting one.
    assert "Name the unmet requirement in your feedback" in stated
    assert "Removing the statement is not a remedy" in stated


def test_an_honest_note_about_other_work_is_not_a_failure() -> None:
    assert (
        "A note about work outside the dispatched requirements and scenarios is not "
        "such a statement"
    ) in flattened_prompt()
