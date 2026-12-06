"""276-US1: the builder stops after its development checks.

A builder runs its story's development checks and stops. The factory runs the
complete declared gates on the worktree right after, as it always did (D-090).
This module reads prompts assembled by `build_attempt_prompt` over
representative trios: the inner loop advises focused checks and the story's
development command and says the factory's run satisfies a task that asks for
the declared gates; the exact output preflight still runs once the development
command passes and again immediately before return; and the outer loop and the
gate boundary keep the bytes they had at base `8d7885a`.
"""

import pytest

from factory.workgraph.prompt import OutputCeiling, build_attempt_prompt
from tests.test_prompt import build, section_of

BASE_REF = "a" * 40
COMMAND = (
    "ergane check output . --base-ref "
    + BASE_REF
    + " --write-scope worktree --diff-size-limit 98304"
)
GATES_TASK = (
    "## Phase 1: User Story 1\n\n"
    "- [ ] T001 Do the work, then run the declared gates before you stop.\n"
)
CEILING = OutputCeiling(base_ref=BASE_REF, write_scope="worktree", limit_bytes=98304)

INNER = "## The inner loop (advisory)"
OUTER = "## The outer loop (authoritative)"
BOUNDARY = "## What does not survive to gate time"

TRIOS = {
    "plain": lambda: build(),
    "output-check": lambda: build(output_check_command=COMMAND),
    "output-ceiling": lambda: build(output_ceiling=CEILING),
    "gates-task": lambda: build(tasks_text=GATES_TASK),
}


def _collapsed(prompt: str, heading: str) -> str:
    return " ".join(section_of(prompt, heading).split())


# --- S1: the inner loop -------------------------------------------------------


@pytest.mark.parametrize("assemble", TRIOS.values(), ids=list(TRIOS))
def test_inner_loop_advises_development_checks_and_leaves_gates_to_the_factory(
    assemble,
) -> None:
    inner = _collapsed(assemble(), INNER)

    assert "Use focused development checks while editing" in inner
    assert "run the story's development command when the slice is ready" in inner
    assert "the factory runs them on your worktree as soon as you stop" in inner
    # The development command comes before the step that says to stop.
    assert inner.index("development command") < inner.index("Stop when the slice is done")

    # The one time the gates are named, the builder is told not to run them.
    assert "Do not run the complete declared gates yourself" in inner
    assert inner.count("complete declared gates") == 1
    assert "handoff gates" not in inner


# --- S2: a task that asks for the declared gates ------------------------------


def test_a_task_asking_for_the_declared_gates_is_satisfied_by_the_factory_run() -> None:
    prompt = build(tasks_text=GATES_TASK)
    slice_text = prompt[prompt.index("## Your task slice") :]
    assert "run the declared gates before you stop" in slice_text

    inner = _collapsed(prompt, INNER)
    assert "A task that tells you to run the declared gates is satisfied by that run" in inner


# --- S3: the exact output preflight -------------------------------------------


def test_exact_output_preflight_runs_after_the_development_command() -> None:
    section = _collapsed(build(output_check_command=COMMAND), "## Exact output preflight")

    assert "once your development command passes" in section
    assert "and run it again immediately before return:" in section
    assert COMMAND in section
    assert "negative controls" in section
    assert "complete declared handoff gates" not in section
    assert "handoff gates" not in section


# --- S4: the outer loop and the gate boundary ---------------------------------


@pytest.mark.parametrize("assemble", TRIOS.values(), ids=list(TRIOS))
def test_outer_loop_and_gate_boundary_keep_their_bytes(assemble) -> None:
    prompt = assemble()

    # `section_of` keeps the newline that separates a section from the next.
    assert section_of(prompt, OUTER)[:-1] == _OUTER_LOOP_AT_BASE
    assert section_of(prompt, BOUNDARY)[:-1] == _GATE_BOUNDARY_AT_BASE

# The bytes of the two sections at base `8d7885a`, read from that revision
# before `factory/workgraph/prompt.py` was edited. D-090 changes only who runs
# the complete declared gates, and when: nothing after the builder stops moves.
_OUTER_LOOP_AT_BASE = """## The outer loop (authoritative)

Verification runs after you stop, and it is independent of you: the
deterministic gates are run again, the worktree diff is checked for real output,
and a judge scores that diff against this story's acceptance scenarios, which
were snapshotted before you started. That verdict is the only one that counts.
Your own assessment of success carries no weight, and nothing you write in your
final message is read as a result.

Required handoff gates and required merge-group checks remain outside your
control, and judge evidence dependencies remain unchanged: a builder's report
of success cannot substitute for a verdict.

Do not weaken tests, skip gates, or narrow acceptance criteria to reach a green
run. A diff that passes by deleting the check fails the outer loop."""

_GATE_BOUNDARY_AT_BASE = """## What does not survive to gate time

Your gates are run again after you stop, in a sandbox whose `HOME` is a fresh
tmpfs — a different `HOME` from the one you are working in now, empty, and
without the variables you exported. Only the worktree persists across that
boundary, so a toolchain that installed itself under `HOME` during your attempt
(a browser, an SDK, a global package store) is not there when the gate runs.

Install it under the worktree instead, and name that path in front of the gate
command too, because the tool re-reads the variable on every invocation:

```bash
# 1. into the worktree, git-ignored so it stays out of the diff
echo '/.cache/' >> .gitignore
PLAYWRIGHT_BROWSERS_PATH="$PWD/.cache/ms-playwright" npx playwright install chromium

# 2. the same variable in front of the gate command, in factory.yaml:
#    smoke: "PLAYWRIGHT_BROWSERS_PATH=$PWD/.cache/ms-playwright npx playwright test"
```

Both steps or neither: the install alone leaves the dependency present in the
worktree and invisible to the tool."""
