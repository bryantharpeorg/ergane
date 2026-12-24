"""What an attempt is told, and what it is never told (FR-006, R9).

`factory/workgraph/prompt.py` is the one place the factory writes to an agent.
It is pure by construction — text in, prompt out, no filesystem and no registry
(contracts/prompt-assembly.md) — so this file is a plain unit test over string
fixtures: a small spec, a small plan, a small tasks file, and the prompt they
compose into.

Five properties are what these tests defend:

- **The prompt is lossless.** Nothing here summarizes, paraphrases, or truncates
  its inputs: the story's section, the whole plan, and the task slice arrive in
  the prompt exactly as they were authored. Bounding prompt size is the
  operator's concern (story-sized slices), not a silent transform — and because
  the assembler is deterministic and lossless, SC-001's replay determinism
  extends to prompts.

- **The slice is the scope fence.** A node gets its own story's tasks and no
  others. Carrying the whole tasks file would invite the attempt to work a
  sibling's slice in a worktree that is not the sibling's, which is precisely
  the failure edge unlocking exists to prevent.

- **A missing input is a loud failure, never an omitted section.** The assembler
  never invents context. A story with no findable task slice fails assembly by
  name, which fails the dispatch before a key is issued — the one input the
  grammar cannot make structural, hence the one explicit rule.

- **The two loops are stated as what they are** (FR-012). The inner ralph
  contract is advisory fast feedback; the outer 002 ladder is the verdict.
  An agent that reads its own green gates as a pass is reading the prompt wrong,
  so the prompt says so in as many words.

- **Prior evidence travels verbatim, newest last** (002 FR-006). A retry that
  paraphrased its predecessor's traceback would hand the agent a summary of a
  bug instead of the bug, and the tails are the whole reason a second attempt
  is worth spending.

Two deliberate choices in the setup:

- **The fixtures are inline strings, not files.** Reading them from disk would
  make this suite test the reader; the module under test takes text, so the
  tests hand it text. The fixture spec/plan/tasks are composed from the same
  constants the assertions quote, so a golden expectation cannot drift from the
  input it was cut out of.

- **The tasks fixture hides a phase heading inside a fenced block.** Header
  scanning is fence-masked (R9), and the decoy proves it twice over: it does not
  end the slice it sits inside, and it does not become a slice for the story it
  names.

Written before `factory/workgraph/prompt.py` exists (T016 precedes T017): until
the module lands, every test here fails at import.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

import pytest

from factory.usage.models import Termination
from factory.verify.criteria import parse_spec
from factory.verify.gates import SCRUBBED_ENV_ALLOWLIST, BwrapGateExecutor
from factory.verify.models import (
    GateResult,
    GateStatus,
    JudgeOutcome,
    JudgeScenarioFinding,
    JudgeVerdict,
    OutputCheck,
    OverallVerdict,
    VerificationForm,
    VerificationResult,
)
from factory.mergequeue.models import CheckFailure, ObservedOutcome, QueueOutcome
from factory.workgraph.models import WorkNode
from factory.workgraph.prompt import (
    FERRY_WINDOW_MINUTES,
    AttemptEvidence,
    LandingEvidence,
    OutputCeiling,
    PromptAssemblyError,
    build_attempt_prompt,
)
from factory.workgraph.worktree import branch_name

EPIC_ID = "demo-loans"

# --- fixture spec / plan / tasks ---------------------------------------------

STORY_ONE = """### User Story 1 - Borrow a book (Priority: P1)

A member borrows an available book and the catalogue records the loan against
them.

**Why this priority**: nothing else in the catalogue matters if a loan cannot be
recorded.

**Acceptance Scenarios**:

1. **Given** a member with no loans, **When** they borrow an available book, **Then** the catalogue records the loan against that member.
2. **Given** a book already on loan, **When** a second member borrows it, **Then** the request is refused naming the holder.
"""

STORY_TWO = """### User Story 2 - Return a book (Priority: P2)

A member returns a book and the catalogue clears the loan.

**Acceptance Scenarios**:

1. **Given** a member holding a loan, **When** they return the book, **Then** the loan is cleared.
"""

STORY_THREE = """### User Story 3 - Reserve a book (Priority: P3)

A member reserves a book that is currently on loan.

**Acceptance Scenarios**:

1. **Given** a book on loan, **When** a member reserves it, **Then** the reservation is queued.
"""

FR_ONE = "- **FR-001**: The catalogue MUST record every loan against the borrowing member."

FR_TWO = """- **FR-002**: The catalogue MUST refuse a loan for a book that is already on
  loan, naming the member who holds it."""

FR_THREE = "- **FR-003**: The catalogue MUST clear a loan when the book is returned."

SPEC_TEXT = f"""# Feature Specification: Library Loans

## User Scenarios & Testing

{STORY_ONE}
{STORY_TWO}
{STORY_THREE}
## Requirements

### Functional Requirements

{FR_ONE}
{FR_TWO}
{FR_THREE}
"""

PLAN_TEXT = """# Implementation Plan: Library Loans

## Summary

One `loans` table is the system of record; the catalogue reads it and never
caches it.

## Technical Context

**Language/Version**: Python 3.11+

**Storage**: one SQLite file, `loans.db`.
"""

#: A phase heading inside a fenced block: masked, so it neither ends the slice
#: it sits in nor becomes User Story 3's slice.
FENCED_DECOY = """```text
## Phase 9: User Story 3 - Reserve a book (Priority: P3)
```"""

TASKS_US1_SLICE = f"""## Phase 2: User Story 1 - Borrow a book (Priority: P1)

**Goal**: a loan is recorded against the member who borrowed the book.

- [ ] T002 [US1] Write tests/test_loans.py FIRST — records a loan, refuses a double loan
- [ ] T003 [US1] Implement library/loans.py until T002 passes

The tasks template renders phase headings like this one:

{FENCED_DECOY}
"""

TASKS_TEXT = f"""# Tasks: Library Loans

## Phase 1: Setup

- [ ] T001 Create the package skeleton

{TASKS_US1_SLICE}
## Phase 3: User Story 2 - Return a book (Priority: P2)

- [ ] T004 [US2] Write tests/test_returns.py FIRST
- [ ] T005 [US2] Implement the return path until T004 passes
"""

#: The prompt's own sections, in contracts/prompt-assembly.md order. `Standards`
#: and `Prior attempt evidence` are conditional and asserted separately.
SECTIONS = (
    "## Role and scope",
    "## The inner loop (advisory)",
    "## The outer loop (authoritative)",
    "## If you are blocked, ask the operator",
    "## Story",
    "## Plan",
    "## Your task slice",
)

STANDARDS_SECTION = "## Standards"
EVIDENCE_SECTION = "## Prior attempt evidence"


# --- helpers ------------------------------------------------------------------


def make_node(**overrides: Any) -> WorkNode:
    """The node under assembly; override only what a test is about."""
    fields: dict[str, Any] = {
        "id": "us1",
        "story_key": "US1",
        "persona": "implementer",
        "spec_ref": "demo-loans/US1",
        "requirement_keys": ["US1", "FR-001", "FR-002"],
        "depends_on": [],
    }
    fields.update(overrides)
    return WorkNode(**fields)


def build(**overrides: Any) -> str:
    """A first attempt's prompt over the fixture texts."""
    kwargs: dict[str, Any] = {
        "node": make_node(),
        "epic_id": EPIC_ID,
        "spec_text": SPEC_TEXT,
        "plan_text": PLAN_TEXT,
        "tasks_text": TASKS_TEXT,
    }
    kwargs.update(overrides)
    return build_attempt_prompt(**kwargs)


def section_of(prompt: str, heading: str) -> str:
    """One section's text: its heading through the next section heading."""
    start = prompt.index(heading)
    rest = prompt[start + len(heading) :]
    end = rest.find("\n## ")
    return heading + (rest if end == -1 else rest[:end])
    """One section's text: its heading through the next section heading."""
    start = prompt.index(heading)
    rest = prompt[start + len(heading) :]
    end = rest.find("\n## ")
    return heading + (rest if end == -1 else rest[:end])


def make_gate(**overrides: Any) -> GateResult:
    fields: dict[str, Any] = {
        "name": "test",
        "command": "uv run pytest -q",
        "status": GateStatus.FAIL,
        "exit_code": 1,
        "duration_s": 12.5,
        "output_tail": "gate output",
    }
    fields.update(overrides)
    return GateResult(**fields)


def make_judge(feedback: str) -> JudgeVerdict:
    return JudgeVerdict(
        outcome=JudgeOutcome.RETRY,
        findings=[
            JudgeScenarioFinding(
                scenario="US1-S2", passed=False, reasoning="no refusal path"
            )
        ],
        feedback=feedback,
        judge_attempt=1,
        truncated_input=False,
        model_alias="judge",
    )


def make_result(
    attempt: int, gates: list[GateResult], judge: JudgeVerdict | None
) -> VerificationResult:
    return VerificationResult(
        epic_id=EPIC_ID,
        node_id="us1",
        attempt=attempt,
        form=VerificationForm.PHASE,
        gate_results=gates,
        output_check=OutputCheck(
            write_scope="worktree",
            has_diff=True,
            expected_artifacts=[],
            artifacts_present=None,
            passed=True,
        ),
        judge=judge,
        verdict=OverallVerdict.FAIL,
        judge_unavailable=False,
        criteria_drift=False,
        criteria_sha256="c" * 64,
        spec_ref="demo-loans/US1",
        started_at="2026-08-05T10:00:00Z",
        finished_at="2026-08-05T10:20:00Z",
    )


#: Planted evidence, quoted byte-for-byte by the assertions below.
ATTEMPT_ONE_TAIL = "ATTEMPT-1-GATE-TAIL\n  E   assert loans == 1\n"
ATTEMPT_TWO_TAIL = "ATTEMPT-2-GATE-TAIL\n  E   IndexError: list index out of range\n"
PASSING_TAIL = "PASSING-GATE-TAIL-MUST-NOT-APPEAR"
JUDGE_FEEDBACK = (
    "ATTEMPT-2-JUDGE-FEEDBACK: scenario US1-S2 is not covered — nothing refuses\n"
    "a second loan of the same book."
)


def prior_two_attempts() -> tuple[AttemptEvidence, AttemptEvidence]:
    """Two failed attempts, oldest first, each with distinguishable evidence."""
    first = AttemptEvidence(
        termination=Termination.COMPLETED,
        result=make_result(
            attempt=1,
            gates=[make_gate(output_tail=ATTEMPT_ONE_TAIL)],
            judge=None,
        ),
    )
    second = AttemptEvidence(
        termination=Termination.TIMEOUT,
        result=make_result(
            attempt=2,
            gates=[
                make_gate(
                    name="lint",
                    command="ruff check .",
                    status=GateStatus.PASS,
                    exit_code=0,
                    output_tail=PASSING_TAIL,
                ),
                make_gate(output_tail=ATTEMPT_TWO_TAIL),
            ],
            judge=make_judge(JUDGE_FEEDBACK),
        ),
    )
    return first, second


# --- golden assembly ----------------------------------------------------------


def test_sections_appear_once_each_in_contract_order() -> None:
    """The shape of contracts/prompt-assembly.md § Prompt shape, in that order."""
    prompt = build()

    for heading in SECTIONS:
        assert prompt.count(heading) == 1, f"{heading} appears {prompt.count(heading)}x"

    positions = [prompt.index(heading) for heading in SECTIONS]
    assert positions == sorted(positions), "sections are out of contract order"


def test_role_section_names_the_epic_the_node_and_its_branch() -> None:
    """The slice contract is parameterized by story/epic ids, not generic prose."""
    role = section_of(build(), "## Role and scope")

    assert EPIC_ID in role
    assert "us1" in role
    assert branch_name(EPIC_ID, "us1") in role


def test_story_sections_are_verbatim_and_scoped_to_this_node() -> None:
    """The node's story and its `implements` FRs, whole; nobody else's."""
    prompt = build()

    assert STORY_ONE.strip() in prompt
    assert FR_ONE in prompt
    assert FR_TWO in prompt

    # A sibling story and an FR this node does not implement are not this node's
    # business: requirement_keys is the fence, and it was fixed at derivation.
    assert STORY_TWO.strip() not in prompt
    assert STORY_THREE.strip() not in prompt
    assert FR_THREE not in prompt


def test_a_requirement_is_shown_whole_to_the_builder_and_to_the_judge() -> None:
    """The judge scores the paragraphs indented under a requirement, so the builder
    has to be shown them too: both read a bullet's end from one rule."""
    whole = (
        "- **FR-001**: The catalogue MUST record every loan.\n"
        "\n"
        "  A renewal SHALL be recorded as a loan of its own:\n"
        "\n"
        "  ```text\n"
        "  loan 7 renews loan 3\n"
        "  ```"
    )
    spec_text = SPEC_TEXT.replace(FR_ONE, whole)

    prompt = build(spec_text=spec_text)

    assert f"{whole}\n\n{FR_TWO}" in prompt
    (body,) = [item.body for item in parse_spec(spec_text) if item.key == "FR-001"]
    assert body == " ".join(whole.partition(": ")[2].split())


def test_plan_is_carried_whole() -> None:
    """The full plan is the clarified context set — no summary, no excerpt."""
    assert PLAN_TEXT.strip() in build()


def test_task_slice_is_this_story_phase_and_nothing_else() -> None:
    """Fence-masked header scan: the slice ends at the next real heading."""
    prompt = build()

    assert TASKS_US1_SLICE.strip() in prompt
    assert FENCED_DECOY in prompt, "a fenced heading does not end the slice"

    assert "T001" not in prompt, "the setup phase is not this node's slice"
    assert "T004" not in prompt, "a sibling story's slice never travels"
    assert "T005" not in prompt


def test_assembly_is_deterministic() -> None:
    """Same inputs, same bytes — SC-001's replay determinism extends to prompts."""
    first = build()
    second = build()
    assert first == second

    # Equal-valued but distinct inputs must also agree: nothing in assembly may
    # depend on object identity, clock, or iteration order.
    evidence = prior_two_attempts()
    assert build(prior_attempts=list(evidence)) == build(
        prior_attempts=list(prior_two_attempts())
    )


def test_exact_output_preflight_is_optional_and_precedes_handoff_context() -> None:
    command = (
        "ergane check output . --base-ref " + "a" * 40
        + " --write-scope worktree --diff-size-limit 98304"
    )

    ordinary = build()
    prompted = build(output_check_command=command)

    assert "## Exact output preflight" not in ordinary
    section = section_of(prompted, "## Exact output preflight")
    normalized = " ".join(section.split())
    assert command in section
    assert "once your development command passes" in normalized
    assert "again immediately before return" in normalized
    assert "negative controls" in normalized
    assert prompted.index("## Exact output preflight") < prompted.index(
        "## If you are blocked, ask the operator"
    )


# --- the two loops (FR-012) ---------------------------------------------------


def test_inner_loop_is_stated_as_advisory_fast_feedback() -> None:
    """The ralph contract, generalized to the slice and demoted to advice."""
    inner = section_of(build(), "## The inner loop (advisory)")

    assert "test first" in inner.lower()
    assert "commit" in inner.lower()
    assert "gate" in inner.lower()
    assert "fast feedback" in inner.lower()
    inner = " ".join(inner.lower().split())
    assert "focused development checks" in inner
    assert "the factory runs them on your worktree as soon as you stop" in inner
    assert "one commit per task" not in inner.lower()


def test_outer_loop_is_stated_as_the_authoritative_verdict() -> None:
    """FR-012 in the prompt's own words: self-reported success carries no weight."""
    outer = section_of(build(), "## The outer loop (authoritative)")

    assert "carries no weight" in outer
    assert "Do not weaken tests" in outer


@pytest.mark.parametrize("landing_recovery", [False, True], ids=["first", "recovery"])
def test_the_outer_loop_separates_what_was_run_from_what_was_not(
    landing_recovery: bool,
) -> None:
    """A builder's "measured" is a claim the judge cannot check from the diff.

    So the prompt asks for the difference to be visible in it: the command and
    its output beside a claim that was run, and a plain "not run" where the
    sandbox lacks the command, never the plan's expected output passed off as seen.
    """
    evidence = checks_failed_evidence() if landing_recovery else None
    prompt = build(landing_evidence=evidence)
    outer = " ".join(section_of(prompt, "## The outer loop (authoritative)").split())

    assert "Only call something measured if you ran it in this attempt" in outer
    assert "commit the command and the output that shows it" in outer
    assert "does not have every command this story may mention" in outer
    assert '"not run: <command> is not available here"' in outer
    assert "do not copy expected output from the plan as if you had seen it" in outer


def test_the_operator_question_contract_states_the_marker_and_the_bar() -> None:
    """008-US1: the standing instruction that lets an agent ask a blocking fork.

    The marker is a fixed level-2 heading the agent writes in its final message,
    and the bar is high: a question names its fork and the options considered and
    is for genuinely blocking forks only. It also states the amendment's guard
    in the agent's own terms — a marker parks, it never passes (FR-010).
    """
    section = section_of(build(), "## If you are blocked, ask the operator")

    assert "## OPERATOR QUESTION" in section, (
        "the contract must name the exact marker the detector scans for"
    )
    assert "fork" in section.lower()
    assert "options" in section.lower()
    assert "blocking" in section.lower()
    # The guard: a marker is never a verdict. Stated so an agent does not reach
    # for the marker to pass its node (FR-010).
    assert "never passes" in section.lower() or "not a verdict" in section.lower()


def test_the_operator_question_contract_teaches_the_in_flight_ferry() -> None:
    """008-US3: the contract teaches the in-attempt ferry and its degradation.

    The ferry is the in-flight path: the agent writes its question to
    `$ATTEMPT_ARCHIVE/ferry/question`, waits for `answer`, and keeps its process and
    context alive while the answer travels (US3's whole point). The contract
    names the archive directory (never the worktree — salvage would commit a
    file left there, FR-007), the two ferry file names, and the bounded window:
    a question with no answer degrades to the US1 marker path, never a hang
    (FR-009). The marker path is still taught as the fallback, so an agent with
    no work to keep doing or a window that elapsed asks the same way US1 did.
    """
    section = section_of(build(), "## If you are blocked, ask the operator")

    # The ferry channel: the archive directory and the two file names.
    assert "$ATTEMPT_ARCHIVE" in section, (
        "the contract must name the archive directory the ferry files live in"
    )
    assert "`$ATTEMPT_ARCHIVE/ferry/question.tmp`" in section, "a half-written question"
    assert "`$ATTEMPT_ARCHIVE/ferry/question`" in section
    assert '[ -s "$ATTEMPT_ARCHIVE/ferry/answer" ]' in section
    # Nothing else in the archive reaches the host, so no other path is taught.
    assert section.count("$ATTEMPT_ARCHIVE/") == section.count("$ATTEMPT_ARCHIVE/ferry/")
    # The wait is one blocking command, with a stated end.
    assert f"at most {FERRY_WINDOW_MINUTES} minutes in all" in section
    # The ferry never writes to the worktree (FR-007): salvage would commit it.
    assert "worktree" in section.lower()
    # The ferry degrades to the marker path, never a hang (FR-009).
    assert "marker" in section.lower()
    assert "hang" in section.lower()
    # The marker path is still taught as the fallback.
    assert "## OPERATOR QUESTION" in section
    # Asked again in other words it would be paged twice, and a different question
    # closes the one that is still waiting.
    normalized = " ".join(section.split())
    assert "the same question, word for word" in normalized
    assert "only when the ferry's answer has arrived" in normalized
    # The detector ends the question at the next heading, so one inside it would
    # lose the operator the options and page the first part as another question.
    assert "Write it without Markdown headings" in normalized
    # A shell tool that hands control back early costs a model call each time.
    assert "`yield_time_ms`, pass 300000" in normalized
    assert "wait on that same command again" in normalized


# --- standards directive (R11) ------------------------------------------------


def test_standards_directive_is_absent_when_the_repo_declares_none() -> None:
    prompt = build()

    assert STANDARDS_SECTION not in prompt
    assert "STANDARDS.md" not in prompt


def test_standards_directive_names_the_declared_path_and_says_obey_it() -> None:
    prompt = build(standards="docs/STANDARDS.md")

    section = section_of(prompt, STANDARDS_SECTION)
    assert "docs/STANDARDS.md" in section
    assert "obey" in section.lower()

    # Before the story: the agent reads the standards before it writes code.
    assert (
        prompt.index("## The outer loop (authoritative)")
        < prompt.index(STANDARDS_SECTION)
        < prompt.index("## Story")
    )


# --- retry evidence (002 FR-006) ----------------------------------------------


def test_first_attempt_carries_no_evidence_section() -> None:
    """Nothing failed yet; an empty evidence section would be invented context."""
    assert EVIDENCE_SECTION not in build()


def test_an_attempt_the_usage_window_stopped_is_not_called_a_failure() -> None:
    """Its work is committed and nobody graded it. Told only that the attempt did
    not pass, the next agent has reason to distrust good work or to do it again."""
    stopped = AttemptEvidence(termination=Termination.AGENT_ERROR, usage_window_spent=True)
    crashed = AttemptEvidence(termination=Termination.AGENT_ERROR)

    told = section_of(build(prior_attempts=[stopped]), EVIDENCE_SECTION)
    assert "This attempt did not fail." in told and "usage window" in told
    assert "committed in this worktree" in told

    # Control: an attempt that ended by itself is described as before.
    told = section_of(build(prior_attempts=[crashed]), EVIDENCE_SECTION)
    assert "usage window" not in told and "ended before verification ran" in told


def test_retry_carries_failed_gate_tails_and_judge_feedback_verbatim() -> None:
    prompt = build(prior_attempts=prior_two_attempts())

    assert prompt.index(EVIDENCE_SECTION) > prompt.index("## Your task slice")
    evidence = prompt[prompt.index(EVIDENCE_SECTION) :]

    assert ATTEMPT_ONE_TAIL in evidence
    assert ATTEMPT_TWO_TAIL in evidence
    assert JUDGE_FEEDBACK in evidence

    # The termination class is part of the evidence: an attempt that timed out
    # left different wreckage than one that ran to the end.
    assert Termination.COMPLETED.value in evidence
    assert Termination.TIMEOUT.value in evidence


def test_retry_evidence_is_ordered_oldest_first() -> None:
    """Newest last — the attempt just made is the one nearest the instruction."""
    prompt = build(prior_attempts=prior_two_attempts())

    assert prompt.index(ATTEMPT_ONE_TAIL) < prompt.index(ATTEMPT_TWO_TAIL)
    assert prompt.index(ATTEMPT_TWO_TAIL) < prompt.index(JUDGE_FEEDBACK)


def test_passing_gate_output_is_not_carried() -> None:
    """Failure evidence is the point; a green gate's output is noise."""
    assert PASSING_TAIL not in build(prior_attempts=prior_two_attempts())


# --- a gate failure the builder cannot reproduce -------------------------------
#
# A retry read the gate's failure, could not reproduce it in its worktree, called
# it a fault of the host and returned the tree unchanged. The same gate then
# failed the same way and the attempt was spent.

ELSEWHERE = "### If the gate failure does not happen here"


def _attempt(gates: list[GateResult], judge: JudgeVerdict | None = None) -> AttemptEvidence:
    return AttemptEvidence(
        termination=Termination.COMPLETED,
        result=make_result(attempt=1, gates=gates, judge=judge),
    )


def _run_like_the_gate(command: str, tmp_path: Path, **exported: str) -> str:
    """Run `command` through the line the prompt shows, as a builder would."""
    prompt = build(prior_attempts=[_attempt([make_gate()])])
    block = prompt[prompt.index(ELSEWHERE) :].split("```bash\n", 1)[1].split("```", 1)[0]
    assert "<the failing test>" in block and "'" not in command
    return subprocess.run(
        ["bash", "-c", block.replace("<the failing test>", command)],
        cwd=tmp_path, check=True, capture_output=True, text=True,
        env={
            "PATH": os.environ["PATH"],
            "HOME": "/builder",
            "TMPDIR": str(tmp_path),
            **exported,
        },
    ).stdout


def _environment_like_the_gate(tmp_path: Path, **exported: str) -> dict[str, str]:
    shown = _run_like_the_gate("env", tmp_path, **exported)
    return dict(line.split("=", 1) for line in shown.splitlines())


def test_a_failed_gate_is_the_builders_to_fix_even_when_it_passes_here() -> None:
    prompt = build(prior_attempts=[_attempt([make_gate(output_tail=ATTEMPT_ONE_TAIL)])])

    assert prompt.count(ELSEWHERE) == 1
    assert prompt.index(ELSEWHERE) > prompt.index(ATTEMPT_ONE_TAIL)
    told = " ".join(prompt[prompt.index(ELSEWHERE) :].split())
    assert "`HOME` is empty" in told
    own = told[told.index("If this story added or changed the failing test") :]
    assert "or changed anything that test runs" in own
    assert "change the code or the test so that it passes in both" in own
    assert "Do not return the tree unchanged" in own
    assert "`## OPERATOR QUESTION`" in told
    # 276: the factory runs the complete gates, so this asks for one test.
    assert "not the whole gate" in told


def test_a_test_the_story_has_nothing_to_do_with_is_left_to_the_next_gate_run() -> None:
    """One flaky test elsewhere must cost neither an edit nor a question.

    A question stops every other story until it is answered or expires, and one
    that expires brings the same prompt back, so a builder told to ask would ask
    again for as long as nobody answers. Stopping is enough: the gates run again,
    and the ladder escalates a test that keeps failing.
    """
    prompt = build(prior_attempts=[_attempt([make_gate()])])
    told = " ".join(prompt[prompt.index(ELSEWHERE) :].split())

    outside = told[told.index("If this story did neither") :]
    assert "the test passes with the line above" in outside
    assert "do not edit the test and do not ask about it" in outside
    assert "OPERATOR QUESTION" not in outside
    assert "name the test and what you ran in your final message, and stop" in outside
    assert "The factory runs the gates again" in outside
    # Not a way out for a failure the change did cause.
    assert "more than one attempt above, first look again" in outside


def test_the_line_shown_really_sets_what_the_gate_sets(tmp_path: Path) -> None:
    """Asked of the gate, so the two cannot drift apart unnoticed."""
    ran = _environment_like_the_gate(tmp_path)

    identity = BwrapGateExecutor()._identity_env()
    assert identity and {name: ran.get(name) for name in identity} == identity
    assert ran["PATH"] == os.environ["PATH"]
    assert ran["HOME"] != "/builder"
    assert list(Path(ran["HOME"]).iterdir()) == []


def test_the_line_shown_drops_what_the_gate_drops(tmp_path: Path) -> None:
    """A variable the builder exported must not make the line pass (101).

    The gate would still fail without it, and the builder would call that the
    host's fault again. The gate's own allowlist says which names may be there.
    """
    exported = {
        "PLAYWRIGHT_BROWSERS_PATH": "/builder/browsers",
        "GIT_CONFIG_GLOBAL": "/builder/.gitconfig",
        "ANTHROPIC_BASE_URL": "http://127.0.0.1:4000",
    }
    assert not set(exported) & set(SCRUBBED_ENV_ALLOWLIST)
    kept = {"LANG": "C.UTF-8", "UV_CACHE_DIR": "/builder/uv cache"}

    ran = _environment_like_the_gate(tmp_path, **exported, **kept)

    # `UV_CACHE_DIR` is set by the gate beside the cache it binds. The last three
    # are bash's own.
    assert set(ran) <= {
        *SCRUBBED_ENV_ALLOWLIST,
        *BwrapGateExecutor()._identity_env(),
        "UV_CACHE_DIR",
        "PWD", "SHLVL", "_",
    }
    assert {name: ran[name] for name in kept} == kept
    # A declared cache's variable is in the gate too, and no fixed line can name it.
    told = build(prior_attempts=[_attempt([make_gate()])]).split(ELSEWHERE, 1)[1]
    assert "each variable the manifest already names under `caches:`" in told
    # Unset stays unset: an empty value is not the same thing to every tool.
    assert not set(kept) & set(_environment_like_the_gate(tmp_path))


def test_the_line_shown_reproduces_the_failure_that_was_called_environmental(
    tmp_path: Path,
) -> None:
    """A repository's own `user.name` loses to the identity the gate exports."""
    author = _run_like_the_gate(
        "git init -q demo && cd demo && git config user.name Demo"
        " && git config user.email demo@example.invalid"
        " && git commit -q --allow-empty -m demo && git log -1 --format=%an",
        tmp_path,
    )

    assert author.strip() == BwrapGateExecutor()._identity_env()["GIT_AUTHOR_NAME"]


@pytest.mark.parametrize(
    "status", [s for s in GateStatus if s is not GateStatus.FAIL], ids=str
)
def test_a_gate_that_did_not_run_to_a_failure_gets_no_such_advice(
    status: GateStatus,
) -> None:
    """The advice would be wrong: nothing ran, or the gate itself is what to fix."""
    prompt = build(prior_attempts=[_attempt([make_gate(status=status)])])
    assert ELSEWHERE not in prompt


def test_the_advice_follows_the_latest_attempt_that_was_verified() -> None:
    failed = _attempt([make_gate()])
    passing = make_gate(status=GateStatus.PASS, exit_code=0)
    judged = _attempt([passing], judge=make_judge(JUDGE_FEEDBACK))
    # What the workflow records when the agent never started: no agent has read
    # the evidence before it, and the tree is as it was.
    not_launched = AttemptEvidence(termination=Termination.AGENT_ERROR, result=None)

    assert ELSEWHERE not in build()
    assert ELSEWHERE not in build(prior_attempts=[not_launched])
    assert ELSEWHERE not in build(prior_attempts=[judged])
    assert ELSEWHERE not in build(prior_attempts=[failed, judged])
    assert ELSEWHERE not in build(prior_attempts=[failed, judged, not_launched])
    assert ELSEWHERE in build(prior_attempts=[judged, failed])
    assert ELSEWHERE in build(prior_attempts=[failed, not_launched])


# --- loud failures ------------------------------------------------------------


def test_story_without_a_task_slice_fails_naming_the_story() -> None:
    """FR-006's one authored-missing input: no slice, no dispatch."""
    node = make_node(id="us3", story_key="US3", requirement_keys=["US3"])

    with pytest.raises(PromptAssemblyError) as excinfo:
        build(node=node)

    message = str(excinfo.value)
    assert "US3" in message
    assert "task" in message.lower()


def test_missing_story_section_fails_naming_the_story() -> None:
    """The assembler never invents context, structural guarantees notwithstanding."""
    node = make_node(id="us9", story_key="US9", requirement_keys=["US9"])
    tasks = TASKS_TEXT + (
        "\n## Phase 4: User Story 9 - Audit the catalogue (Priority: P3)\n\n"
        "- [ ] T006 [US9] Write tests/test_audit.py FIRST\n"
    )

    with pytest.raises(PromptAssemblyError) as excinfo:
        build(node=node, tasks_text=tasks)

    assert "US9" in str(excinfo.value)


def test_unknown_requirement_key_fails_naming_the_requirement() -> None:
    """A node cannot be told to implement an FR the spec does not declare."""
    node = make_node(requirement_keys=["US1", "FR-404"])

    with pytest.raises(PromptAssemblyError) as excinfo:
        build(node=node)

    assert "FR-404" in str(excinfo.value)


# --- landing evidence (US2 recovery, plan.md § US2) ---------------------------


def checks_failed_evidence() -> LandingEvidence:
    """A CHECKS_FAILED rejection: the queue history, one entry, no conflict."""
    return LandingEvidence(
        outcome=QueueOutcome.CHECKS_FAILED,
        queue_history=(
            ObservedOutcome(at="2026-08-06T10:10:00Z", outcome=QueueOutcome.CHECKS_FAILED),
        ),
        conflicted_files=(),
    )


def conflict_evidence() -> LandingEvidence:
    """A CONFLICT rejection: queue history plus the conflicted file list."""
    return LandingEvidence(
        outcome=QueueOutcome.CONFLICT,
        queue_history=(
            ObservedOutcome(at="2026-08-06T10:10:00Z", outcome=QueueOutcome.CONFLICT),
        ),
        conflicted_files=("src/loans.py",),
    )


LANDING_SECTION = "## Landing rejection"


def test_absent_landing_evidence_adds_no_section() -> None:
    """A fresh dispatch — no landing rejection — carries no landing section.

    Existing golden prompts are byte-identical: no landing evidence is the first
    attempt, and the prompt must not grow a section nothing asked for.
    """
    prompt = build()
    assert LANDING_SECTION not in prompt


def test_landing_evidence_carries_the_outcome_and_queue_history_verbatim() -> None:
    """The recovery prompt quotes the classified outcome and the queue history.

    The operator-facing history is reproduced verbatim (002's feedback
    discipline): the agent being re-driven is shown the actual sequence of queue
    outcomes, not a summary of it.
    """
    evidence = checks_failed_evidence()
    prompt = build(landing_evidence=evidence)

    assert LANDING_SECTION in prompt
    assert "CHECKS_FAILED" in prompt
    # The queue history timestamp and outcome both appear.
    assert "2026-08-06T10:10:00Z" in prompt
    assert "CHECKS_FAILED" in prompt


def test_conflict_evidence_names_the_conflicted_files_verbatim() -> None:
    """A CONFLICT rejection hands the debugger the conflicted file list.

    The conflicted paths are the debugger's work surface (FR-006): the prompt
    must name them so the persona resolves exactly the files the queue could not
    merge.
    """
    evidence = conflict_evidence()
    prompt = build(landing_evidence=evidence)

    assert LANDING_SECTION in prompt
    assert "CONFLICT" in prompt
    assert "src/loans.py" in prompt


def test_landing_evidence_assembly_is_deterministic() -> None:
    """Same inputs, same bytes — even for a recovery prompt (SC-001)."""
    evidence = conflict_evidence()
    first = build(landing_evidence=evidence)
    second = build(landing_evidence=evidence)

    assert first == second


def test_checks_failed_evidence_quotes_name_url_and_log_tail_verbatim() -> None:
    """US2-S1: the recovery prompt names the failing check and quotes its tail."""
    evidence = LandingEvidence(
        outcome=QueueOutcome.CHECKS_FAILED,
        queue_history=(
            ObservedOutcome(at="2026-08-06T10:10:00Z", outcome=QueueOutcome.CHECKS_FAILED),
        ),
        conflicted_files=(),
        failing_checks=(
            CheckFailure(
                name="test",
                url="https://github.com/acme/target/actions/runs/101/job/202",
                log_tail="FAILED tests/test_calc.py::test_add\nassert 1 == 2\n",
                note="",
            ),
        ),
    )
    prompt = build(landing_evidence=evidence)

    section = section_of(prompt, LANDING_SECTION)
    assert "test" in section
    assert "https://github.com/acme/target/actions/runs/101/job/202" in section
    assert "FAILED tests/test_calc.py::test_add" in section
    assert "assert 1 == 2" in section
    # Verbatim, not paraphrased.
    assert "failing log:" in section.lower() or "log tail" in section.lower()


def test_checks_failed_evidence_without_log_states_the_absence() -> None:
    """US2-S3: when the log could not be fetched, the prompt says so."""
    evidence = LandingEvidence(
        outcome=QueueOutcome.CHECKS_FAILED,
        queue_history=(
            ObservedOutcome(at="2026-08-06T10:10:00Z", outcome=QueueOutcome.CHECKS_FAILED),
        ),
        conflicted_files=(),
        failing_checks=(
            CheckFailure(
                name="test",
                url="https://github.com/acme/target/actions/runs/101/job/202",
                log_tail="",
                note="log unavailable: gh refused the fetch",
            ),
        ),
    )
    prompt = build(landing_evidence=evidence)

    section = section_of(prompt, LANDING_SECTION)
    assert "log unavailable" in section.lower() or "could not fetch" in section.lower()


def test_landing_evidence_with_old_fields_only_renders_unchanged() -> None:
    """US2: CONFLICT and pre-spec histories render exactly as today."""
    evidence = checks_failed_evidence()
    prompt = build(landing_evidence=evidence)

    section = section_of(prompt, LANDING_SECTION)
    assert "CHECKS_FAILED" in section
    assert "Failing check" not in section
    assert "log unavailable" not in section.lower()


def test_base_unmoved_fact_is_rendered_when_present() -> None:
    """US3-S6: a sync that merged in nothing refutes the stale-base hypothesis."""
    evidence = LandingEvidence(
        outcome=QueueOutcome.CHECKS_FAILED,
        queue_history=(
            ObservedOutcome(at="2026-08-06T10:10:00Z", outcome=QueueOutcome.CHECKS_FAILED),
        ),
        conflicted_files=(),
        base_unmoved=True,
    )
    prompt = build(landing_evidence=evidence)

    section = section_of(prompt, LANDING_SECTION)
    assert "base was not stale" in section.lower()
    assert "stale" in section.lower()


def test_base_unmoved_fact_is_absent_when_false() -> None:
    """US3-S6: without the flag, the prompt does not invent the sentence."""
    evidence = checks_failed_evidence()
    prompt = build(landing_evidence=evidence)

    section = section_of(prompt, LANDING_SECTION)
    assert "base was not stale" not in section.lower()


# --- 276 US1: the builder stops after its development checks -------------------
#
# A builder runs its story's development checks and stops. The factory runs the
# complete declared gates on the worktree right after, as it always did (D-090).
# These tests live in this module, not one of their own, by the operator's ruling
# of 2026-12-06. They read prompts assembled by `build_attempt_prompt` over
# representative trios.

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
    assert section_of(prompt, OUTER)[:-1] == _OUTER_LOOP
    assert section_of(prompt, BOUNDARY)[:-1] == _GATE_BOUNDARY


@pytest.mark.parametrize("assemble", TRIOS.values(), ids=list(TRIOS))
def test_pasted_output_is_stripped_of_the_hosts_details_before_it_is_committed(
    assemble,
) -> None:
    """The prompt asks for pasted output, so it must also say what to take out.

    Evidence carried the operator's host names and home paths into the tree
    because nothing said not to. The rule sits beside the sentence that asks.
    """
    outer = _collapsed(assemble(), OUTER)

    asks = outer.index("commit the command and the output that shows it")
    assert (
        "Before you commit pasted output, replace host names, user names, home "
        "paths and private network addresses in it with placeholders"
    ) in outer[asks:]
    assert "leave the rest as it was printed" in outer[asks:]


# The two sections, written out a second time on purpose, so an edit to either
# is a decision and never a side effect. D-090 left both alone. The 2026-12-23
# bug bash changed them.
_OUTER_LOOP = """## The outer loop (authoritative)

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
run. A diff that passes by deleting the check fails the outer loop.

Only call something measured if you ran it in this attempt, and commit the
command and the output that shows it with the claim. Your sandbox does not have
every command this story may mention. If one is missing, write
"not run: <command> is not available here" where the claim would go, and do not
copy expected output from the plan as if you had seen it.

Before you commit pasted output, replace host names, user names, home paths and
private network addresses in it with placeholders such as `<host>`, and leave the
rest as it was printed."""

_GATE_BOUNDARY = """## What does not survive to gate time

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

# 2. the same variable in front of the gate command, in ergane.yaml:
#    smoke: "PLAYWRIGHT_BROWSERS_PATH=$PWD/.cache/ms-playwright npx playwright test"
```

Both steps or neither: the install alone leaves the dependency present in the
worktree and invisible to the tool. If this repository has only `factory.yaml`,
edit that one; do not add `ergane.yaml` beside it, because then only the new file
is read.

That file decides what grades your work, so a diff that changes it is refused
unless your story declares it: its `writes` in the plan's Refinement Record list
the file or, in a plan with no record, the spec, plan or tasks name it. If yours
does not, leave the file alone and ask under `## OPERATOR QUESTION` with the exact
line the gate needs. The operator lands it."""
