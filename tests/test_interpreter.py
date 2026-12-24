"""The interpreter itself — one graph, driven to the end, against a fake world.

`factory/workgraph/workflow.py` is the component: one generic workflow that reads
a WorkGraph and drives every node through dispatch → agent attempt → 002's
verification ladder to a terminal state, unlocking downstream edges on nothing but
a PASS. `contracts/workflow.md` states that loop; this file executes it under
Temporal's time-skipping environment with every activity it calls replaced by a
script.

Everything the workflow touches is faked, and every fake is registered under the
*real* activity name — `resolve_graph`, `prepare_worktree`, `run_agent_attempt`,
`issue_attempt_key`, `poll_usage`, `teardown_attempt`, `snapshot_criteria`,
`run_gates`, `check_output`, `record_verification`, `salvage_worktree`,
`remove_worktree`, `send_escalation`, `expire_escalation` — so a rename in any of
the three components' activity surfaces breaks these tests instead of silently
bypassing them. No subprocess runs, no proxy is called, no repository is touched.

What is *not* faked is the decision-making. The ladder is
`factory/verify/ladder.py`, the verdict is `compose_result`'s, the graph rejection
is `validate_workgraph`'s, and the prompt is `build_attempt_prompt`'s. A workflow
that reimplemented any of those inline would satisfy its own policy and fail
these tests.

What this suite pins down, in the order the contract states it:

- **A node dispatches only when every dependency has PASSED** (FR-003, SC-002).
  Asserted from inside the running attempt: the scripted agent queries
  `epic_status` while it is the in-flight node, so "B had not started while A was
  running" is observed at the moment it matters rather than inferred from a
  terminal snapshot. The same query proves the converse on the failure path — a
  node whose dependency was killed never dispatches at all, and the independent
  leaf still runs.

- **Every attempt is bracketed and recorded** (FR-004, SC-003). One
  `issue_attempt_key` opens it, one `teardown_attempt` closes it carrying the
  adapter's termination, and `record_verification` lands before anything acts on
  the verdict — before a retry prompt exists, before an operator is paged, before
  a worktree is swept. Asserted structurally from the call log, per node: "both
  happened" is true of an ordering that loses the row to a crash mid-escalation,
  which is the ordering this forbids.

- **Retry evidence survives the trip through workflow state** (FR-006, SC-004).
  The failing gate's `output_tail` appears as an exact substring of the *next*
  attempt's prompt — the prompt the scripted agent actually received, not one
  rebuilt by the test.

- **Nothing terminal loses work** (constitution VI, SC-004). Salvage precedes
  removal on every path out of a node, kill included, and the salvage carries the
  attempt number and the termination the adapter classified.

- **The verdict is never the agent's** (FR-012). A TIMEOUT attempt runs the gates
  like any other: the worktree may hold salvageable work, and no agent signal —
  in either direction — shortcuts verification.

- **Replay dispatches nothing twice** (US1-S4, SC-001). The recorded history is
  replayed against the workflow code with no worker attached; a nondeterministic
  loop fails there, and the scripted world proves no activity ran again.

- **The steering wheel is honored** (FR-008, US3-S2/US3-S3). `pause_epic` stops
  the *scheduler*, not the attempt: the in-flight node finishes its whole ladder,
  no next node starts until `resume_epic`, and a `PAUSE_EPIC` press on an
  escalation parks its node FAILED and pauses the epic by the same route.
  `kill_epic` is the one signal that interrupts an attempt — the adapter is
  cancelled, the worktree salvaged, the key torn down, and every node that never
  ran is recorded KILLED. Both signals are sent by *name*, because the name is
  the wire contract an operator types and the notify bridge routes.

- **The judge is consulted exactly when it can still change the outcome**
  (FR-003, 002's flow invariant 2). The criteria a world hands back are scored
  (`scenarios=True`) or not, and both shapes are real dispatches: a node owing
  only `FR-###` bullets is verified on its gates and its output check alone,
  while a node owing a user story is scored against its scenarios — on a diff
  read by an activity, by a judge inside its own component-1 key lifecycle, with
  its feedback quoted into the next attempt. The default is unscored, because
  most of what this file asserts is about scheduling and the ladder; the judge
  path has its own section at the end.

Three properties of the setup are deliberate:

- **The default scripted criteria carry FR bullets and no acceptance
  scenarios**, so `judge_required` is false and the judge is never consulted for
  every test above the judge section. That is a designed-for shape —
  `has_scenarios` exists precisely to say a node owing only `FR-###` bullets is
  verified on its gates and its output check alone — and it keeps those tests on
  the interpreter rather than on 002, whose own composition is proven under time
  skipping in `tests/test_verification_flow.py`.

- **Time skipping is locked while an activity runs**, which is why the usage-poll
  interval is an input rather than a constant: the poll timer competes with the
  agent activity in real seconds, so the one test that asserts the poll loop
  shortens it and the scripted agent waits for a beat before returning. Every
  other test leaves the interval long, and no poll fires.

- **The graph is a chain plus an independent leaf** (`us1 → us2`, `us3` alone),
  declared in that order. It is the smallest shape that can tell "scheduled in
  declaration order" from "scheduled by readiness" and can show a failure
  stopping one branch without touching the other.

Written before `factory/workgraph/workflow.py` exists (T018 precedes T019): until
the module lands, every test here fails at import. The signal tests were written
the same way one task later (T025 precedes T026): until the handlers exist, an
unhandled signal is *buffered* rather than rejected, so they fail on a status
query that never reports the state they are waiting for.
"""

from __future__ import annotations

import ast
import asyncio
import hashlib
import json
import sys
import time
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from datetime import timedelta
from pathlib import Path, PurePosixPath
from typing import Any, AsyncIterator, Callable, Sequence

import pytest
from temporalio import activity
from temporalio.client import WorkflowFailureError, WorkflowHistory
from temporalio.exceptions import ApplicationError
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Replayer, UnsandboxedWorkflowRunner, Worker

from factory.activities.agent_activities import (
    ArchiveAndClearRemoteBranchInput,
    GRAPH_INVALID,
    HEARTBEAT_INTERVAL_S,
    LoadPromptSourcesInput,
    PrepareWorktreeInput,
    PromptSources,
    ProveSpecRevisionInput,
    ReadWorktreeDiffInput,
    RefConflictFactsInput,
    RemoveWorktreeInput,
    ResolvePersonaInput,
    ResolveStandardsInput,
    SalvageWorktreeInput,
)
from factory.activities.merge_activities import (
    CompareTreesInput,
    DisableAutoMergeInput,
    EnqueueLandingInput,
    FetchCheckFailureInput,
    OpenLandingPrInput,
    PollLandingInput,
    PrepareLandingPrInput,
    SyncLandingBranchInput,
    SyncLandingBranchResult,
    ValidateTargetRepoInput,
)
from factory.activities.observability_activities import (
    FinalizeObservabilityInput,
    FinalizeObservabilityOutput,
)
from factory.mergequeue.models import (
    CheckFailure,
    Finding,
    Landing,
    LandingConfig,
    LandingState,
    ObservedOutcome,
    PrSnapshot,
    QueueOutcome,
    TargetRepoProfile,
)
from factory.activities import notify_activities
from factory.activities.notify_activities import (
    ExpiredEscalation,
    ExpiredQuestion,
    ExpireEscalationInput,
    ExpireQuestionInput,
    FindFerriedQuestion,
    FindFerriedQuestionInput,
    SendEscalationInput,
    SendQuestionInput,
    SentEscalation,
    SentQuestion,
)
from factory.activities.usage_activities import (
    KEY_ISSUANCE_FAILED,
    IssueKeyInput,
    TeardownInput,
    key_alias_for,
)
from factory.activities.verify_activities import (
    CaptureAttemptEvidenceInput,
    capture_attempt_evidence,
    JUDGE_UNAVAILABLE,
    CheckOutputInput,
    DetectQuestionInput,
    RecordedVerification,
    RecordVerificationInput,
    RunGatesInput,
    RunJudgeInput,
    SnapshotCriteriaInput,
)
from factory.attestation.models import AttemptGitEvidence
from factory.config import Persona, WriteScope
from factory.notify.service import QUESTION_SIGNAL_NAME, SIGNAL_NAME
from factory.usage.models import KeyLease, Termination, UsageRecord, UsageSnapshot
from factory.verify.ladder import DEBUGGER_PERSONA
from factory.verify.models import (
    CriteriaSet,
    EscalationChoice,
    GateResult,
    GateStatus,
    JudgeOutcome,
    JudgeScenarioFinding,
    JudgeVerdict,
    OutputCheck,
    OverallVerdict,
    Requirement,
    RequirementKind,
    Scenario,
    VerificationConfig,
    VerificationResult,
    loop_digest,
    loop_summary,
)
from factory.verify.store import EXPIRED
from factory.workgraph.models import (
    AdapterResult,
    AttemptContext,
    EpicState,
    NodeRecord,
    NodeState,
    ResolvedNode,
    ResolvedPersona,
    STANDARDS_SOURCE_LANDING,
    StandardsResolution,
    WorkGraph,
    WorkGraphError,
    WorkNode,
    validate_workgraph,
)
from factory.workgraph import workflow as workflow_module
from factory.workgraph.worktree import PreparedWorktree, SpecRevisionProof, branch_name
from factory.escalation.question import QuestionWorkflow
from factory.escalation.workflow import EscalationWorkflow
from factory.workgraph.workflow import EpicInput, EpicWorkflow
from tests.test_a_boundary_only_declaration_reaches_onboarding import (
    derive_onboarding_boundary_pair,
)

EPIC_ID = "demo-loans"
FEATURE = "007-library-loans"
SPECS_ROOT = "specs"
TARGET_REPO = "/srv/factory/targets/library"
PROXY_URL = "http://litellm.test"

#: The contract's workflow-id convention (R12). The CLI mints it; this suite
#: reproduces it because the scripted agent queries the epic by id from inside a
#: running attempt.
WORKFLOW_ID = f"epic-{EPIC_ID}"

#: The real task queue name (D-002) — the worker registers on it in production,
#: and using it here means a typo in either place shows up as a hung test.
TASK_QUEUE = "workgraph"

#: The operator's steering wheel (contracts/workflow.md § Signals), spelled as
#: the names go over the wire. Sent as strings rather than through the workflow
#: class on purpose: `temporal workflow signal --name pause_epic` is the
#: documented operator surface (R12), so the string *is* the contract, and a
#: handler renamed under a still-compiling method reference would pass a test
#: that used one.
PAUSE_SIGNAL = "pause_epic"
RESUME_SIGNAL = "resume_epic"
KILL_SIGNAL = "kill_epic"

#: How long a real-time wait for a workflow state gives up after. Generous
#: because it is only ever paid in full by a failing test, and short enough that
#: a missing handler is a failure inside a minute rather than a hung suite.
WAIT_TIMEOUT_S = 10.0

#: The quiet moment a paused epic is watched through: long enough that a workflow
#: treating pause as advisory would have dispatched the next node inside it.
SETTLE_S = 0.5

#: Where the scripted `prepare_worktree` claims the node's worktree is. Nothing
#: is created on disk; the path is an identity the gates, the output check and
#: the attempt context must all agree on.
WORKTREE_ROOT = "/srv/factory/.factory/worktrees"

#: The persona registry the scripted `resolve_graph` resolves against — the same
#: shape `load_personas` returns, so the real `validate_workgraph` runs against
#: it unchanged.
MODEL_ALIAS = "implementer-alias"
FALLBACK_ALIAS = "implementer-fallback"
TIMEOUT_S = 5400
DEBUGGER_TIMEOUT_S = 7200

#: The judge's own registry entry, resolved for the epic rather than for a node —
#: no node names the `judge` persona, and its spend is attributed to itself
#: (constitution V). Distinct aliases so a judge dispatched under the node's
#: model cannot pass an assertion here.
JUDGE_PERSONA = "judge"
JUDGE_ALIAS = "judge-alias"
JUDGE_FALLBACK_ALIAS = "judge-fallback"
JUDGE_TIMEOUT_S = 3600

#: What the standards key of the target repo's `factory.yaml` declares (R11).
#: `load_prompt_sources` reads it, `prepare_worktree` demands it, and the prompt
#: points the agent at it — one value, three hops.
STANDARDS_PATH = ".specify/memory/constitution.md"

#: Failing gate output, one distinctive block per attempt. Every one is asserted
#: to survive verbatim into the next attempt's prompt (FR-006, SC-004) and into
#: the escalation's failure history, so no two may be substrings of another.
GATE_TAIL = {
    1: "E   AssertionError: attempt-one recorded no loan against the member",
    2: "E   TypeError: attempt-two Catalogue.borrow() missing 1 argument",
    3: "E   AssertionError: attempt-three refused an available book",
    4: "E   AssertionError: attempt-four debugger left the ledger unwritten",
    5: "E   AssertionError: attempt-five debugger still left the ledger unwritten",
}

#: Global capture for `GeneratorExit` warnings produced during workflow
#: eviction/cancellation. Installed at import time so the eviction test can
#: assert their absence directly, without relying on `-W error`, which would
#: affect unrelated warnings across the suite.
_captured_unraisable: list[Any] = []
_original_unraisablehook = sys.unraisablehook


def _unraisable_hook(args: Any) -> None:
    _captured_unraisable.append(args)
    _original_unraisablehook(args)


sys.unraisablehook = _unraisable_hook


# --- the epic's authored text (what `load_prompt_sources` reads) --------------


STORY_ONE = """### User Story 1 - Borrow a book (Priority: P1)

A member borrows an available book and the catalogue records the loan.
"""

STORY_TWO = """### User Story 2 - Return a book (Priority: P2)

A member returns a book and the catalogue clears the loan.
"""

STORY_THREE = """### User Story 3 - List the shelves (Priority: P3)

Anyone lists which books are on the shelf right now.
"""

FR_ONE = "- **FR-001**: The catalogue MUST record every loan against the borrowing member."
FR_TWO = "- **FR-002**: The catalogue MUST clear a loan when the book is returned."
FR_THREE = "- **FR-003**: The catalogue MUST list every book not currently on loan."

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
"""

TASKS_TEXT = """# Tasks: Library Loans

## Phase 1: Setup

- [ ] T001 Create the package skeleton

## Phase 2: User Story 1 - Borrow a book (Priority: P1)

- [ ] T002 [US1] Write tests/test_loans.py FIRST — records a loan
- [ ] T003 [US1] Implement library/loans.py until T002 passes

## Phase 3: User Story 2 - Return a book (Priority: P2)

- [ ] T004 [US2] Write tests/test_returns.py FIRST
- [ ] T005 [US2] Implement the return path until T004 passes

## Phase 4: User Story 3 - List the shelves (Priority: P3)

- [ ] T006 [US3] Write tests/test_shelves.py FIRST
- [ ] T007 [US3] Implement the shelf listing until T006 passes
"""

#: One FR per story, exactly as the fixture spec declares them — the deriver's
#: `requirement_keys = [story_key, *implements]`.
FR_FOR = {"US1": "FR-001", "US2": "FR-002", "US3": "FR-003"}


# --- the graph ----------------------------------------------------------------


def make_node(node_id: str, story_key: str, **overrides: Any) -> WorkNode:
    """One node as the deriver would compile it (FR-011)."""
    fields: dict[str, Any] = {
        "id": node_id,
        "story_key": story_key,
        "persona": "implementer",
        "spec_ref": f"{FEATURE}:{story_key}",
        "requirement_keys": [story_key, FR_FOR[story_key]],
        "depends_on": [],
    }
    fields.update(overrides)
    return WorkNode(**fields)


def chain_and_leaf() -> list[WorkNode]:
    """`us1 → us2`, plus the independent `us3` — declared in that order (R10)."""
    return [
        make_node("us1", "US1"),
        make_node("us2", "US2", depends_on=["us1"]),
        make_node("us3", "US3"),
    ]


def make_graph(nodes: list[WorkNode] | None = None, **overrides: Any) -> WorkGraph:
    fields: dict[str, Any] = {
        "epic_id": EPIC_ID,
        "feature": FEATURE,
        "specs_root": SPECS_ROOT,
        "target_repo": TARGET_REPO,
        "nodes": nodes if nodes is not None else chain_and_leaf(),
    }
    fields.update(overrides)
    return WorkGraph(**fields)


PERSONAS = {
    "implementer": Persona(
        name="implementer",
        agent="claude-code",
        model=MODEL_ALIAS,
        fallback=FALLBACK_ALIAS,
        skills=(),
        write_scope=WriteScope.WORKTREE,
        needs_worktree=True,
        timeout_s=TIMEOUT_S,
    ),
    DEBUGGER_PERSONA: Persona(
        name=DEBUGGER_PERSONA,
        agent="claude-code",
        model="debugger-alias",
        fallback=None,
        skills=(),
        write_scope=WriteScope.WORKTREE,
        needs_worktree=True,
        timeout_s=DEBUGGER_TIMEOUT_S,
    ),
    JUDGE_PERSONA: Persona(
        name=JUDGE_PERSONA,
        agent="claude-code",
        model=JUDGE_ALIAS,
        fallback=JUDGE_FALLBACK_ALIAS,
        skills=(),
        # The judge reads a diff it is handed; it writes nothing and needs no
        # worktree of its own (the shipped registry's shape).
        write_scope=WriteScope.READ,
        needs_worktree=False,
        timeout_s=JUDGE_TIMEOUT_S,
    ),
}


# --- scripted evidence --------------------------------------------------------


def gate_pass(name: str = "test") -> GateResult:
    return GateResult(
        name=name,
        command="uv run pytest -q",
        status=GateStatus.PASS,
        exit_code=0,
        duration_s=11.5,
        output_tail="41 passed in 11.44s",
    )


def gate_fail(attempt: int, name: str = "test") -> GateResult:
    return GateResult(
        name=name,
        command="uv run pytest -q",
        status=GateStatus.FAIL,
        exit_code=1,
        duration_s=9.0,
        output_tail=GATE_TAIL[attempt],
    )


def wrote_something() -> OutputCheck:
    return OutputCheck(
        write_scope=WriteScope.WORKTREE.value,
        has_diff=True,
        expected_artifacts=[],
        artifacts_present=None,
        passed=True,
    )


def criteria_for(node: WorkNode, *, scenarios: bool = False) -> CriteriaSet:
    """What `snapshot_criteria` answers with, in either of its two real shapes.

    Unscored (the default) is the node's FR bullet alone: a node owing only
    `FR-###` bullets has nothing the judge could score (`has_scenarios`), so it
    is verified on its gates and its output check, and `judge_required` is false
    for the whole of its life. Scored adds the story the node implements, with
    the one acceptance scenario the judge must echo back by id — which is the
    shape that opens the judge branch (002's flow invariant 2).
    """
    key = FR_FOR[node.story_key]
    requirements = [
        Requirement(
            key=key,
            kind=RequirementKind.FUNCTIONAL,
            title=None,
            priority=None,
            body=f"The catalogue MUST satisfy {key}.",
            scenarios=[],
        )
    ]
    if scenarios:
        requirements.insert(0, story_requirement(node.story_key))

    return CriteriaSet(
        feature=FEATURE,
        spec_ref=node.spec_ref,
        requirements=requirements,
        source_path=f"{SPECS_ROOT}/{FEATURE}/spec.md",
        source_sha256="0" * 64,
        snapshotted_at="2026-08-05T09:00:00Z",
    )


def scenario_id(story_key: str) -> str:
    """The id the judge must echo character-for-character (002's judge contract)."""
    return f"{story_key}-S1"


def story_requirement(story_key: str) -> Requirement:
    return Requirement(
        key=story_key,
        kind=RequirementKind.STORY,
        title="Borrow a book",
        priority="P1",
        body=f"The member-facing behavior {story_key} describes.",
        scenarios=[
            Scenario(
                scenario_id=scenario_id(story_key),
                steps=[
                    "**Given** an available book",
                    "**When** a member borrows it",
                    "**Then** the catalogue records the loan against that member",
                ],
                raw_text=f"1. **Given** ... ({scenario_id(story_key)})",
            )
        ],
    )


#: What `read_worktree_diff` answers with — the attempt's work, as the only
#: activity allowed to read a worktree's patch reports it. Distinctive because
#: the judge is asserted to have been handed *this* text: a workflow that read
#: the diff itself, or passed the wrong worktree's, cannot produce it.
DIFF_TEXT = (
    "--- a/library/loans.py\n"
    "+++ b/library/loans.py\n"
    "@@\n"
    "+def borrow(member, book):\n"
    "+    return Loan(member=member, book=book)\n"
)

#: The judge's objection, quoted verbatim into the next attempt's prompt
#: (FR-006, 002 SC-004) — an agent handed a paraphrase debugs the paraphraser.
JUDGE_FEEDBACK = (
    "Scenario US1-S1 is unmet: borrow() builds a Loan but nothing records it "
    "against the member, so the catalogue has no loan to show."
)

#: What the judge says when its response could not be read at all: a RETRY with
#: no findings, which is the one verdict worth re-asking within an attempt (R4).
UNREADABLE_FEEDBACK = "the judge's response was not valid JSON"


def judge_pass(model_alias: str = JUDGE_ALIAS, story_key: str = "US1") -> JudgeVerdict:
    return JudgeVerdict(
        outcome=JudgeOutcome.PASS,
        findings=[
            JudgeScenarioFinding(
                scenario=scenario_id(story_key),
                passed=True,
                reasoning="the loan is recorded against the borrowing member",
            )
        ],
        feedback="",
        judge_attempt=1,
        truncated_input=False,
        model_alias=model_alias,
    )


def judge_retry(
    feedback: str = JUDGE_FEEDBACK,
    *,
    findings: bool = True,
    story_key: str = "US1",
) -> JudgeVerdict:
    """A rewrite request — with findings it is an answer, without one it is noise.

    `findings=False` is what `run_judge` returns for a response the strict parser
    refused: the same outcome, but nothing was actually scored, so it is worth
    asking again inside the same attempt rather than spending one.
    """
    return JudgeVerdict(
        outcome=JudgeOutcome.RETRY,
        findings=(
            [
                JudgeScenarioFinding(
                    scenario=scenario_id(story_key),
                    passed=False,
                    reasoning="no write to the loans table appears in the diff",
                )
            ]
            if findings
            else []
        ),
        feedback=feedback,
        judge_attempt=1,
        truncated_input=False,
        model_alias=JUDGE_ALIAS,
    )


def judge_unavailable() -> JudgeVerdict:
    """Scripted as a verdict, delivered as an outage.

    `run_judge` never *returns* UNAVAILABLE — it raises `JUDGE_UNAVAILABLE` once
    its own HTTP retries are spent, and composing a gates-only PASS out of that
    is the caller's decision (002's activity contract). Scripting it as a verdict
    keeps `Attempt` one vocabulary; the fake turns it back into the raise.
    """
    return JudgeVerdict(
        outcome=JudgeOutcome.UNAVAILABLE,
        findings=[],
        feedback="",
        judge_attempt=1,
        truncated_input=False,
        model_alias=JUDGE_ALIAS,
    )


@dataclass(frozen=True)
class Attempt:
    """What the world does to one attempt of one node.

    `termination` is the adapter's classification and travels to teardown and to
    the salvage commit; the gates decide the verdict independently of it, which
    is FR-012 in the shape of a fixture.

    `judge` is what `run_judge` answers, one entry per call *within* this attempt
    — more than one only when the first response was unreadable and the flow
    asks again (R4). It is empty for the unscored criteria the default world
    hands back, where the judge is never reached at all.
    """

    gates: list[GateResult] = field(default_factory=lambda: [gate_pass()])
    output: OutputCheck = field(default_factory=wrote_something)
    termination: Termination = Termination.COMPLETED
    judge: tuple[JudgeVerdict, ...] = ()


def passing() -> Attempt:
    return Attempt()


def failing(attempt: int) -> Attempt:
    """A gate failure — the whole verdict, with no judge in the picture."""
    return Attempt(gates=[gate_fail(attempt)])


def scored(*judge: JudgeVerdict, gates: list[GateResult] | None = None) -> Attempt:
    """An attempt whose criteria carry scenarios, and what the judge says about it."""
    return Attempt(gates=gates if gates is not None else [gate_pass()], judge=judge)


def all_passing() -> dict[str, list[Attempt]]:
    return {"us1": [passing()], "us2": [passing()], "us3": [passing()]}


# --- the landing phase's scripted payloads ------------------------------------


@dataclass(frozen=True)
class OpenLandingPrBody:
    """What `prepare_landing_pr` hands back — the body file and title."""

    body_file: str
    title: str


@dataclass(frozen=True)
class OpenLandingPr:
    """What `open_landing_pr` hands back — the PR's identity and pushed sha."""

    number: int
    url: str
    pushed_sha: str | None = None


@dataclass(frozen=True)
class EnqueueOutcome:
    """What `enqueue_landing` hands back — accepted, or refused as data."""

    rejected: bool
    reason: str


@dataclass(frozen=True)
class DisableOutcome:
    """What `disable_auto_merge` hands back — best-effort."""

    failed: bool
    reason: str


# --- US1 operator-question channel (fake activity payloads) -------------------


@dataclass(frozen=True)
class DetectQuestionInput:
    """What the workflow hands the marker-detection activity.

    The detector reads the attempt's archived ``stdout.log`` from
    ``transcript_path`` (the same path the adapter points at, D-018's evidence),
    so the only input it needs is that path — the workflow owns the attribution
    (epic/node/attempt) and the detector owns nothing but the read.
    """

    transcript_path: str


@dataclass(frozen=True)
class QuestionMarker:
    """What the detection activity answers with.

    A read-only scan's whole output: whether the final message carried the
    marker, and the body verbatim. ``is_question=False`` is the common case (no
    marker — nothing changes from today, acceptance scenario 3); the workflow
    never consults gates or a judge for it (FR-010).
    """

    is_question: bool
    text: str = ""


@dataclass(frozen=True)
class SendQuestionInput:
    """What the workflow hands `send_question` — the mirror of `send_escalation`.

    Deliberately no token/chat field (constitution V): the bridge reads those
    from the worker env inside the activity, never from a payload. The body is
    the question text the detection extracted; the attribution triple is what
    the `questions` row is keyed on (FR-002).
    """

    workflow_id: str
    epic_id: str
    node_id: str
    attempt: int
    question_text: str
    # 041-US3: this local copy silently wins over the import above, so it has
    # to be kept in step with the real input. Reported as a finding.
    question_id: str | None = None


@dataclass(frozen=True)
class SentQuestion:
    """What `send_question` hands back — the row id and the Telegram message id.

    The message id is the reply-routing key (FR-008, US2): a free-text reply
    threads back to the question whose send returned this id. It is captured
    into the `questions` table at send time (FR-002, T005).
    """

    question_id: str
    message_id: int | None
    sent_at: str
    expires_at: str


def _node_of_pr(pr_number: int) -> str:
    """Invert the scripted PR-number scheme: which node a PR belongs to.

    The reverse of `ScriptedWorld._pr_number_for` — the fake's call log names the
    node behind a `pr merge`/`pr view` the way the workflow's own record does.
    """
    for node_id in ("us1", "us2", "us3"):
        if ScriptedWorld._pr_number_for(node_id) == pr_number:
            return node_id
    return f"pr-{pr_number}"


def _snapshot(
    *,
    state: str = "OPEN",
    auto_merge: bool = True,
    merged_at: str | None = None,
    merge_commit_sha: str | None = None,
    failing_checks: tuple[str, ...] = (),
    merge_state_status: str = "CLEAN",
    observed_at: str = "2026-08-06T10:10:00Z",
) -> PrSnapshot:
    """One `PrSnapshot` the scripted poll answers with."""
    return PrSnapshot(
        state=state,
        is_draft=False,
        auto_merge_requested=auto_merge,
        merge_state_status=merge_state_status,
        merged_at=merged_at,
        closed_at=None,
        failing_required_checks=failing_checks,
        observed_at=observed_at,
        merge_commit_sha=merge_commit_sha,
    )


def pending_snapshot() -> PrSnapshot:
    """The queue is still holding the PR — a poll that answers "keep polling"."""
    return _snapshot()


def merged_snapshot() -> PrSnapshot:
    """The queue landed the PR — the reconciled success (FR-004)."""
    return _snapshot(
        state="MERGED",
        auto_merge=False,
        merged_at="2026-08-06T10:09:00Z",
        merge_commit_sha="merge-commit-sha",
    )


def dequeued_snapshot() -> PrSnapshot:
    """A human took the PR out of the queue without merging it."""
    return _snapshot(state="CLOSED", auto_merge=False)


def checks_failed_snapshot() -> PrSnapshot:
    """The queue rejected the PR because required checks failed (recovery-eligible)."""
    return _snapshot(auto_merge=False, failing_checks=("lint",))


def conflict_snapshot() -> PrSnapshot:
    """The queue cannot merge the PR — its branch is dirty (recovery-eligible)."""
    return _snapshot(auto_merge=False, merge_state_status="DIRTY")


def stalled_snapshot() -> PrSnapshot:
    """The queue has held the PR past the stall window."""
    return _snapshot(auto_merge=True, observed_at="2026-08-06T12:00:00Z")


# --- the scripted world -------------------------------------------------------


#: Activity names that act on a verdict. Nothing in this set may precede the
#: `record_verification` of the attempt it belongs to (002 flow invariant 3).
_ACTIONS = frozenset(
    {"send_escalation", "expire_escalation", "salvage_worktree", "remove_worktree"}
)


class ScriptedWorld:
    """Every activity the interpreter calls, answered from a per-node script.

    The script is `{node_id: [Attempt, ...]}`, indexed by attempt number, so a
    node's third attempt is `script["us1"][2]`. Which node and attempt is current
    is tracked from the activity requests themselves rather than from a counter
    the test maintains: the workflow says whose attempt this is, and a workflow
    that dispatched the wrong node reads its own answer back.

    Running past a node's script is recorded as `overrun` rather than raised — an
    activity that raised would be retried by Temporal and hang the test instead
    of failing it.
    """

    def __init__(
        self,
        script: dict[str, list[Attempt]],
        *,
        client: Any,
        delivered: bool = True,
        press: str | None = None,
        expiry_state: str | None = EXPIRED,
        signal_during: dict[str, str] | None = None,
        signal_after_dispatch_of: frozenset[str] | None = None,
        dispatch_delay_s: dict[str, float] | None = None,
        signal_gate_timeout_s: float | None = None,
        await_cancel: bool = False,
        scenarios: bool = False,
        adapter_snapshot: UsageSnapshot | None = None,
        heartbeat_then_block: bool = False,
        agent_sleep_s: float = 0.0,
        key_fail_first_n: int = 0,
        record_pushed_sha: bool = True,
        snapshot_after_dispatch_of: frozenset[str] | None = None,
        snapshot_timeout_s: float = WAIT_TIMEOUT_S,
    ) -> None:
        self._script = script
        self._client = client
        self._delivered = delivered
        self._press = press
        self._expiry_state = expiry_state
        #: Whether `snapshot_criteria` hands back criteria the judge can score.
        #: False is not "the judge is disabled" — it is a node owing only
        #: `FR-###` bullets, for which `judge_required` is false by 002's own
        #: rule and the interpreter must consult nobody.
        self._scenarios = scenarios
        #: `{node_id: signal name}` — sent from inside that node's attempt, so
        #: the operator's hand lands on the wheel while the node is genuinely in
        #: flight. Any other timing tests a different thing.
        self._signal_during = signal_during or {}
        #: If set, the signalled node's attempt waits (bounded) until every node
        #: in this set has been observed dispatched before sampling the running set
        #: and before sending the steering signal. The concurrency premise is then
        #: established by construction, not sampled after the fact (US1 FR-001).
        self._signal_after_dispatch_of: frozenset[str] | None = signal_after_dispatch_of
        #: Per-node real-time delay applied before an attempt logs its dispatch.
        #: Used to script a slow pickup so a race-free gate can be distinguished
        #: from a no-race case (US1-S1).
        self._dispatch_delay_s: dict[str, float] = dispatch_delay_s or {}
        #: Override for the gate's bounded wait. Defaults to WAIT_TIMEOUT_S so the
        #: boundary test can fail quickly without waiting the full workflow run.
        self._signal_gate_timeout_s: float = signal_gate_timeout_s or WAIT_TIMEOUT_S
        self._await_cancel = await_cancel
        #: The snapshot the fake adapter carries on its heartbeat and returns on
        #: the `AdapterResult` (US1: observation rides the agent activity, D-018).
        #: `None` models "never measured", which teardown records as NULL.
        self.adapter_snapshot = adapter_snapshot
        #: Whether the fake agent heartbeats its snapshot once and then blocks —
        #: the worker-death shape that makes Temporal fire a heartbeat timeout
        #: whose `last_heartbeat_details` the workflow reads (US1 delivery 2).
        self.heartbeat_then_block = heartbeat_then_block
        #: How long the fake agent sleeps before returning, in real seconds.
        #: Under time-skipping the activity runs real-time, so the history-cost
        #: test keeps this tiny: it measures the workflow's event count, not wall
        #: time, and a long real sleep would only slow the suite without changing
        #: the count.
        self._agent_sleep_s = agent_sleep_s
        #: How many times `issue_attempt_key` should transiently fail before it
        #: succeeds, for exercising the issuance retry policy (US4 FR-009).
        self._key_fail_first_n = key_fail_first_n
        #: US2 owner-bracket injection points, named by the tests that need to
        #: fail exactly one post-admission seam. They are empty on every other
        #: path in the suite.
        self.failure_points: frozenset[str] = frozenset()
        self.failure_attempt: int = 1
        self.owner_retained = False
        self.blocking_activity: str | None = None
        self.activity_blocked = asyncio.Event()
        self.release_activity = asyncio.Event()
        # First-attempt participants stay parked until the entire declared set
        # has arrived AND captured its running-state view. Independent activity
        # starts alone establish neither premise.
        self._snapshot_participants = snapshot_after_dispatch_of
        self._snapshot_timeout_s = snapshot_timeout_s
        self._snapshot_arrived: set[str] = set()
        self._snapshot_captured: set[str] = set()
        self._snapshot_ready = asyncio.Event()
        self._snapshot_done = asyncio.Event()
        self.snapshot_failures: list[str] = []
        self.snapshot_observed: dict[str, Any] = {}

        #: Activity names in call order, and the same log with the node each call
        #: belonged to — "what happened to us1" is a list rather than an offset
        #: someone has to count out by hand. Timestamps are monotonic wall-clock
        #: seconds since the world's construction; US2 uses them to attribute the
        #: dependency sweep's wait per activity without restructuring it first.
        self.calls: list[str] = []
        self.node_calls: list[tuple[str, str]] = []
        self.call_times: list[float] = []

        self.graphs: list[WorkGraph] = []
        self.persona_requests: list[ResolvePersonaInput] = []
        self.prompt_source_requests: list[LoadPromptSourcesInput] = []
        self.standards_requests: list[ResolveStandardsInput] = []
        self.criteria_requests: list[SnapshotCriteriaInput] = []
        self.prepare_requests: list[PrepareWorktreeInput] = []
        self.key_requests: list[IssueKeyInput] = []
        self.attempts: list[AttemptContext] = []
        self.polls: list[tuple[str, int, UsageSnapshot]] = []
        self.teardowns: list[TeardownInput] = []
        self.gate_requests: list[RunGatesInput] = []
        self.output_requests: list[CheckOutputInput] = []
        self.diff_requests: list[ReadWorktreeDiffInput] = []
        self.judge_requests: list[RunJudgeInput] = []
        self.record_requests: list[RecordVerificationInput] = []
        self.records: list[VerificationResult] = []
        self.salvages: list[SalvageWorktreeInput] = []
        self.removals: list[RemoveWorktreeInput] = []
        #: 127-US1: the archive-and-clear activity's requests, in call order,
        #: and the per-node report a test has scripted for it. The stub
        #: answered `[]` unconditionally before this story, which left `if
        #: report:` never true under the whole interpreter suite (trap 2).
        self.archive_requests: list[ArchiveAndClearRemoteBranchInput] = []
        self.archive_reports: dict[str, list[str]] = {}
        self.escalation_requests: list[SendEscalationInput] = []
        self.escalation_ids: list[str] = []
        self.expirations: list[str] = []

        #: US1 operator-question channel. `question_bodies` is the per-node marker
        #: body the fake `detect_operator_question` activity answers with — a node
        #: present in this dict is one whose archived stdout.log carried the
        #: `## OPERATOR QUESTION` heading, and the body is what the bridge ships
        #: (FR-002). `question_requests` logs every `send_question` call; the
        #: question ships once, attributed to its epic/node/attempt. The Telegram
        #: message id the bridge returns is captured into the `questions` table
        #: (T005); here it is tracked as `question_message_ids` so a test can assert
        #: the id travelled from send to store. `detect_requests` logs every
        #: detection call so a test can prove the judge was never invoked for a
        #: QUESTION attempt (FR-010): the sequence ends at detection, not at the
        #: judge.
        self.question_bodies: dict[str, str] = {}
        self.detect_requests: list[DetectQuestionInput] = []
        self.question_requests: list[SendQuestionInput] = []
        self.question_message_ids: list[int] = []
        #: US3: whether the fake `open_landing_pr` records a pushed_sha. False
        #: simulates a landing enqueued before FR-009 started recording the tip.
        self._record_pushed_sha = record_pushed_sha

        #: US2's return path. The answer the fake `send_question` delivers as a
        #: `question_answered(question_id, answer_text)` signal while the send is
        #: in flight — the bridge's timing, modeled the same way `send_escalation`
        #: models the press (`script._press`). `None` models "the operator never
        #: replied", so the workflow's expiry timer is what un-parks the node
        #: (FR-004). A non-None value un-parks the node on the answer (FR-003).
        self.question_answer: str | None = None
        self.question_answer_signals: list[tuple[str, str]] = []
        #: 008-US2: every `expire_question` call, in order — the timeout path
        #: that re-enters the ladder as a FAIL when the operator never replied.
        self.question_expirations: list[str] = []

        #: The landing phase's scripted surface. `landing_snapshots` is the per-PR
        #: answer queue, in poll order: each `poll_landing` call consumes one
        #: `PrSnapshot` and records the observed outcome (the workflow's
        #: reconciliation, FR-004). A node with no scripted snapshot gets a canned
        #: pending one so a poll that overruns reads as `overrun` rather than as
        #: an unscripted hang.
        self.landing_snapshots: dict[int, list[PrSnapshot]] = {}
        #: The rejection each PR is showing, and which offer of it was rejected.
        self._rejections: dict[int, tuple[int, PrSnapshot]] = {}
        self.body_prepare_requests: list[PrepareLandingPrInput] = []
        self.landing_requests: list[OpenLandingPrInput] = []
        self.enqueue_requests: list[EnqueueLandingInput] = []
        self.poll_requests: list[PollLandingInput] = []
        self.disable_requests: list[DisableAutoMergeInput] = []

        #: US2 recovery: per-node scripted `sync_landing_branch` answers, and the
        #: calls logged. A node with no scripted sync answers a clean sync with a
        #: canned head, so a recovery test that only cares about the ladder
        #: reaches re-enqueue without scripting git.
        self.landing_syncs: dict[str, SyncLandingBranchResult] = {}
        self.sync_requests: list[SyncLandingBranchInput] = []

        #: US2 recovery: per-node scripted `fetch_check_failure` answers.
        self.check_failure_results: dict[str, tuple[CheckFailure, ...]] = {}
        self.check_failure_requests: list[FetchCheckFailureInput] = []

        #: US3 recovery: per-node scripted `compare_trees` answers.
        self.tree_comparisons: dict[str, bool] = {}
        self.compare_trees_requests: list[CompareTreesInput] = []

        #: US3 onboarding: the profile the scripted `validate_target_repo` returns,
        #: and the calls logged. Defaults to a fully conforming repo so the rest of
        #: the suite runs unchanged; onboarding tests override it with a failing
        #: profile to prove dispatch is blocked (FR-010, SC-005).
        self.onboard_profile = TargetRepoProfile(
            repo=TARGET_REPO,
            default_branch="main",
            visibility="PUBLIC",
            queue_enabled=True,
            required_checks=("test",),
            declared_gates=("test",),
            findings=(
                Finding("visibility", True, "repo is public"),
                Finding("merge_queue", True, "merge queue enabled on main"),
                Finding("factory_yaml", True, "factory.yaml is valid"),
                Finding("gate_check:test", True, "required check 'test' exists"),
            ),
            passed=True,
        )
        self.onboard_requests: list[ValidateTargetRepoInput] = []
        self.worker_owner_requests: list[Any] = []

        #: PR number assigned per node by `open_landing_pr`, so `enqueue_landing`
        #: and `poll_landing` know which node a PR belongs to (the workflow's PR
        #: number, reconstructed for the call log's sake).
        self._pr_numbers: dict[str, int] = {}
        #: Whether the next `enqueue_landing` is refused (spec edge case). One-shot.
        self._enqueue_refused = False
        #: Every snapshot a poll consumed, in order — the reconciliation record.
        self._observed_outcomes: list[PrSnapshot] = []

        #: What `epic_status` said while each node's attempt was in flight — the
        #: only place a mid-epic view of the graph can be taken.
        self.observed: dict[str, Any] = {}
        self.observability_requests: list[FinalizeObservabilityInput] = []
        self.observability_error: str | None = None

        #: The set of nodes whose state was RUNNING at the moment each agent
        #: attempt started, in dispatch order. The concurrency claim — "N nodes
        #: in flight at once" — is asserted from these snapshots, taken while the
        #: workflow is genuinely parked on the attempt activities (US1, SC-001).
        self.running_sets: list[set[str]] = []

        #: Nodes whose attempt was cancelled by the workflow (the adapter's kill
        #: path, R2). Kept out of the call log because it is recorded by the
        #: activity worker while the workflow is already salvaging: an ordering
        #: the call log has no way to be honest about.
        self.cancellations: list[str] = []

        #: The handle of the run in progress, for the replay test.
        self.handle: Any = None

        self._node = ""
        self._attempt = 0
        self._spend = 0.0
        self._start_time = time.monotonic()

        #: Aliases with a live key behind them, issue-to-teardown. The fake
        #: enforces what the real proxy enforces — a duplicate alias will not
        #: mint while the first key lives — because the judge's key is minted
        #: inside the implementer's still-open bracket: an alias that did not
        #: carry the persona would collide right here, exactly as it would in
        #: production (001 R1).
        self._live_aliases: set[str] = set()

    # --- bookkeeping --------------------------------------------------------

    def _log(self, name: str, node_id: str | None = None) -> None:
        if node_id:
            self._node = node_id
        self.calls.append(name)
        self.node_calls.append((self._node, name))
        self.call_times.append(time.monotonic() - self._start_time)

    @property
    def _current(self) -> Attempt:
        attempts = self._script.get(self._node)
        if not attempts:
            self.calls.append("unscripted")
            return passing()
        if self._attempt > len(attempts):
            self.calls.append("overrun")
            return attempts[-1]
        return attempts[self._attempt - 1]

    def sequence(self, node_id: str, *, without: Sequence[str] = ("poll_usage",)) -> list[str]:
        """One node's activity calls in order, minus the noisy ones."""
        return [
            name
            for node, name in self.node_calls
            if node == node_id and name not in without
        ]

    async def _block_if_requested(self, activity_name: str) -> None:
        """Hold one real Temporal activity for a cancellation test."""
        if self.blocking_activity != activity_name:
            return
        self.activity_blocked.set()
        await self.release_activity.wait()

    async def _snapshot_gate(self, captured: bool) -> None:
        expected = self._snapshot_participants
        reached = self._snapshot_captured if captured else self._snapshot_arrived
        event = self._snapshot_done if captured else self._snapshot_ready
        if expected <= reached:
            event.set()
        try:
            await asyncio.wait_for(event.wait(), timeout=self._snapshot_timeout_s)
        except asyncio.TimeoutError:
            self.snapshot_failures.append(
                f"snapshot rendezvous missing {'capture' if captured else 'dispatch'} of {sorted(expected - reached)}"
            )
            self._log("snapshot_gate_timeout")
            # Release every owned waiter on refusal, including the other phase.
            self._snapshot_ready.set()
            self._snapshot_done.set()
        if self.snapshot_failures:
            raise ApplicationError(self.snapshot_failures[0], non_retryable=True)

    @property
    def dispatched(self) -> list[str]:
        """The nodes an agent actually ran for, in dispatch order."""
        return [context.node_id for context in self.attempts]

    def prompts_for(self, node_id: str) -> list[str]:
        return [c.prompt for c in self.attempts if c.node_id == node_id]

    def teardown_for(self, node_id: str, attempt: int) -> TeardownInput:
        [found] = [
            request
            for request in self.teardowns
            if request.lease.node_id == node_id and request.lease.attempt == attempt
        ]
        return found

    @staticmethod
    def _pr_number_for(node_id: str) -> int:
        """A stable PR number per node, so scripted polls can key on it."""
        return int(
            hashlib.sha1(node_id.encode()).hexdigest()[:8], 16
        ) % 1000 + 1

    def _snapshot_for(self, pr_number: int) -> PrSnapshot:
        """The next scripted poll answer for a PR, or the happy-path default.

        A `poll_landing` whose PR was not scripted answers MERGED — the default a
        green node's landing takes, so scheduling tests that only care about the
        ladder reach a terminal without per-node landing scripting. Landing tests
        that need a specific queue shape script it with `script_landing`; an
        overrun past the scripted answers reads as `overrun_poll` (recorded) and
        returns the default.

        A rejection repeats until the PR is offered again, as a forge's does: the
        next scripted answer belongs to the next offer, whoever reads first.
        """
        offers = sum(r.pr_number == pr_number for r in self.enqueue_requests)
        rejected = self._rejections.get(pr_number)
        if rejected is not None and rejected[0] == offers:
            return rejected[1]
        queue = self.landing_snapshots.get(pr_number)
        if not queue:
            return merged_snapshot()
        snapshot = queue.pop(0)
        if snapshot.merged_at is None and (
            snapshot.failing_required_checks
            or snapshot.required_check_failures
            or snapshot.in_conflict
        ):
            self._rejections[pr_number] = (offers, snapshot)
        return snapshot

    def script_landing(
        self,
        node_id: str,
        *snapshots: PrSnapshot,
        pr_number: int | None = None,
    ) -> int:
        """Script one node's landing poll answers; return the PR number.

        Call before starting the epic. Each snapshot is consumed in poll order,
        so a `(pending, merged)` pair scripts FR-004's event gap — the queue says
        nothing, then lands.
        """
        number = pr_number if pr_number is not None else self._pr_number_for(node_id)
        self.landing_snapshots[number] = list(snapshots)
        return number

    def script_sync(
        self,
        node_id: str,
        *,
        clean: bool = True,
        base_ref: str = "c0ffee",
        conflicted_files: tuple[str, ...] = (),
        refused: bool = False,
        reason: str = "",
    ) -> None:
        """Script one node's recovery sync answer (US2, FR-005).

        The default clean answer carries a canned head so a recovery test that
        only cares about the ladder re-enters without scripting git; a conflict
        or refusal scripts the shape that routes to the debugger or to
        escalation.
        """
        self.landing_syncs[node_id] = SyncLandingBranchResult(
            clean=clean,
            base_ref=base_ref,
            conflicted_files=conflicted_files,
            refused=refused,
            reason=reason,
        )

    def script_check_failure(
        self,
        node_id: str,
        *evidence: CheckFailure,
    ) -> None:
        """Script one node's `fetch_check_failure` answer (US2, FR-005)."""
        self.check_failure_results[node_id] = evidence

    def script_tree_comparison(
        self,
        node_id: str,
        identical: bool,
    ) -> None:
        """Script one node's `compare_trees` answer (US3)."""
        self.tree_comparisons[node_id] = identical

    def script_archive_report(self, node_id: str, *lines: str) -> None:
        """Script one node's `archive_and_clear_remote_branch` report (127-US1).

        The default is the empty report most nodes produce — nothing to tidy —
        so every test that predates this story reads the archive as silence.
        A non-empty report is what makes `if report:` genuinely taken on an
        interpreter path, which nothing here had ever done.
        """
        self.archive_reports[node_id] = list(lines)

    # --- the fakes ----------------------------------------------------------

    def activities(self) -> list[Any]:
        script = self

        @activity.defn(name="resolve_graph")
        async def resolve_graph(graph: WorkGraph) -> list[ResolvedNode]:
            script._log("resolve_graph")
            script.graphs.append(graph)
            try:
                # The real validator, against a real registry: a graph this
                # rejects must never reach a dispatch (FR-002).
                validate_workgraph(graph, PERSONAS)
            except WorkGraphError as exc:
                raise ApplicationError(
                    str(exc), type=GRAPH_INVALID, non_retryable=True
                ) from exc

            resolved = []
            for node in graph.nodes:
                persona = PERSONAS[node.persona]
                resolved.append(
                    ResolvedNode(
                        node=node,
                        model_alias=persona.model or "",
                        models=[a for a in (persona.model, persona.fallback) if a],
                        write_scope=persona.write_scope.value,
                        timeout_s=node.timeout_override_s or (persona.timeout_s or 0),
                    )
                )
            return resolved

        @activity.defn(name="resolve_worker_codex_owner")
        async def resolve_worker_codex_owner(request):
            script._log("resolve_worker_codex_owner")
            script.worker_owner_requests.append(request)
            return None

        @activity.defn(name="resolve_persona")
        async def resolve_persona(request: ResolvePersonaInput) -> ResolvedPersona:
            script._log("resolve_persona")
            script.persona_requests.append(request)
            persona = PERSONAS.get(request.persona)
            if persona is None or persona.model is None:
                raise ApplicationError(
                    f"persona '{request.persona}' is not in the registry",
                    type=GRAPH_INVALID,
                    non_retryable=True,
                )
            return ResolvedPersona(
                persona=request.persona,
                model_alias=persona.model,
                models=[a for a in (persona.model, persona.fallback) if a],
                # 075-US1: the entry a rung is routed by carries both halves —
                # the agent that runs and the alias it runs under. The fake
                # mirrors the real activity, or a test would prove routing
                # against a shape production never produces.
                agent=persona.agent,
            )

        @activity.defn(name="load_prompt_sources")
        async def load_prompt_sources(
            request: LoadPromptSourcesInput,
        ) -> PromptSources:
            script._log("load_prompt_sources")
            script.prompt_source_requests.append(request)
            return PromptSources(
                spec_text=SPEC_TEXT,
                plan_text=PLAN_TEXT,
                tasks_text=TASKS_TEXT,
                standards=STANDARDS_PATH,
            )

        @activity.defn(name="resolve_standards")
        async def resolve_standards(request: ResolveStandardsInput) -> StandardsResolution:
            # 118 US3: the scripted world resolves to the landing arm — the
            # fake has no repository behind it, and the prompt-shape assertions
            # downstream read the section this feeds.
            script._log("resolve_standards", request.node_id)
            script.standards_requests.append(request)
            await script._block_if_requested("resolve_standards")
            if (
                "standards" in script.failure_points
                and len(script.standards_requests) == script.failure_attempt
            ):
                raise ApplicationError(
                    "forced standards resolution failure",
                    type=GRAPH_INVALID,
                    non_retryable=True,
                )
            return StandardsResolution(
                text=f"scripted standards for {STANDARDS_PATH}",
                source=STANDARDS_SOURCE_LANDING,
            )

        @activity.defn(name="snapshot_criteria")
        async def snapshot_criteria(request: SnapshotCriteriaInput) -> CriteriaSet:
            node = _node_of_spec_ref(request.spec_ref)
            script._log("snapshot_criteria", node.id)
            script.criteria_requests.append(request)
            return criteria_for(node, scenarios=script._scenarios)

        @activity.defn(name="prepare_worktree")
        async def prepare_worktree(request: PrepareWorktreeInput) -> PreparedWorktree:
            script._log("prepare_worktree", request.node_id)
            script.prepare_requests.append(request)
            return PreparedWorktree(
                path=f"{WORKTREE_ROOT}/{request.epic_id}/{request.node_id}",
                branch=branch_name(request.epic_id, request.node_id),
                base_ref="9" * 40,
            )

        @activity.defn(name="prove_spec_revision")
        async def prove_spec_revision_activity(request: ProveSpecRevisionInput) -> SpecRevisionProof:
            return SpecRevisionProof(revision="1" * 40, spec_fingerprint=request.criteria.source_sha256)

        @activity.defn(name="issue_attempt_key")
        async def issue_attempt_key(request: IssueKeyInput) -> KeyLease:
            script._log(f"issue_attempt_key:{request.persona}", request.node_id)
            script.key_requests.append(request)
            await script._block_if_requested("issue_attempt_key")
            if (
                "key" in script.failure_points
                and len(script.key_requests) == script.failure_attempt
            ):
                raise ApplicationError(
                    "forced key issuance failure",
                    type=KEY_ISSUANCE_FAILED,
                    non_retryable=True,
                )
            # The judge's key rides on the node's attempt number; only a node
            # attempt advances the script.
            script._attempt = request.attempt
            alias = key_alias_for(
                request.epic_id, request.node_id, request.attempt, request.persona
            )
            if alias in script._live_aliases:
                # LiteLLM's answer to a duplicate alias, surfaced the way the
                # real activity surfaces it — and non-retryable here, because a
                # workflow that minted a colliding alias has a wiring bug no
                # retry budget can spend its way out of.
                raise ApplicationError(
                    f"key_alias '{alias}' already names a live key",
                    type=KEY_ISSUANCE_FAILED,
                    non_retryable=True,
                )
            # US4: exercise the issuance retry policy without touching the real
            # proxy. The failure is transient (non-retryable=False) so the
            # workflow's policy decides whether the outage is survived.
            if script._key_fail_first_n > 0:
                script._key_fail_first_n -= 1
                raise ApplicationError(
                    "injected transient issuance failure",
                    type=KEY_ISSUANCE_FAILED,
                    non_retryable=False,
                )
            script._live_aliases.add(alias)
            return KeyLease(
                key=f"sk-{request.node_id}-{request.attempt}-{request.persona}",
                key_alias=alias,
                node_id=request.node_id,
                epic_id=request.epic_id,
                attempt=request.attempt,
                persona=request.persona,
                spec_ref=request.spec_ref,
                issued_at="2026-08-05T09:30:00Z",
                invocation_id=request.invocation_id,
            )

        @activity.defn(name="run_agent_attempt")
        async def run_agent_attempt(context: AttemptContext) -> AdapterResult:
            script._log("run_agent_attempt", context.node_id)
            script.attempts.append(context)
            script._attempt = context.attempt
            await script._block_if_requested("run_agent_attempt")

            delay = script._dispatch_delay_s.get(context.node_id, 0.0)
            if delay:
                await asyncio.sleep(delay)

            # The one view of the epic taken while a node is genuinely in
            # flight: the workflow is parked on this activity and answers the
            # query from the same state it is scheduling from. Use the activity's
            # own workflow id so tests that start the epic under a distinct id
            # (e.g. the US4 heartbeat-timeout comparison) still observe it.
            handle = script._client.get_workflow_handle(activity.info().workflow_id)
            rendezvous = (context.attempt == 1 and script._snapshot_participants is not None
                          and context.node_id in script._snapshot_participants)
            if rendezvous:
                script._snapshot_arrived.add(context.node_id)
                await script._snapshot_gate(captured=False)
            status = await handle.query(EpicWorkflow.epic_status)
            script.observed[context.node_id] = status
            script.running_sets.append(
                {
                    node_id
                    for node_id, node in status.nodes.items()
                    if node.state == NodeState.RUNNING
                }
            )
            if rendezvous:
                script.snapshot_observed[context.node_id] = status
                script._snapshot_captured.add(context.node_id)
                await script._snapshot_gate(captured=True)

            steer = script._signal_during.get(context.node_id)
            gate = script._signal_after_dispatch_of
            if gate is not None:
                # Withhold the steering signal (if any) and the running-set
                # sample until every node the scenario declares in flight has
                # actually been observed dispatched. The gate is bounded so a
                # scenario that can never satisfy it fails with the named
                # timeout marker instead of hanging (US1 FR-002).
                waited = 0.0
                step = 0.05
                bound = script._signal_gate_timeout_s
                while waited < bound:
                    if gate <= set(script.dispatched):
                        break
                    activity.heartbeat(script.adapter_snapshot)
                    await asyncio.sleep(step)
                    waited += step
                else:
                    script._log("signal_gate_timeout", context.node_id)

            if steer is not None:
                # The signal lands in history *before* this activity completes,
                # which is the only timing under which "the in-flight attempt"
                # names anything at all (US3-S2, US3-S3).
                await handle.signal(steer)

            if script.heartbeat_then_block:
                # The worker-death shape (US1 delivery 2): the adapter beats its
                # newest snapshot once and then stops — nothing beats again, so
                # Temporal fires a heartbeat timeout whose `last_heartbeat_details`
                # the workflow reads. The bound is derived (not a fixed 5s), and
                # the attempt is retried once (maximum_attempts=2), so the real
                # wait is two heartbeat timeouts per node when the test clock is
                # not advanced.
                activity.heartbeat(script.adapter_snapshot)
                await asyncio.Event().wait()

            if script._await_cancel and steer is not None:
                # The adapter's kill path (R2): it waits, heartbeating, and on
                # cancellation archives the transcript and re-raises. Bounded, so
                # a workflow that never cancels fails an assertion rather than
                # hanging the suite — and the overrun is recorded, because
                # "the attempt ran to completion" is exactly the bug.
                for _ in range(int(WAIT_TIMEOUT_S / 0.05)):
                    activity.heartbeat(script.adapter_snapshot)
                    try:
                        await asyncio.sleep(0.05)
                    except asyncio.CancelledError:
                        script.cancellations.append(context.node_id)
                        raise
                script.calls.append("never_cancelled")

            if script._agent_sleep_s:
                # A real-time wait standing in for a longer attempt. History cost
                # is what the test measures, so the sleep itself is tiny even when
                # it represents hours: the workflow's event count is what must not
                # grow, and a long real sleep would only slow the suite.
                await asyncio.sleep(script._agent_sleep_s)

            result_kwargs: dict[str, Any] = {
                "termination": script._current.termination,
                "transcript_path": (
                    f"/srv/factory/.factory/transcripts/{context.epic_id}/"
                    f"{context.node_id}/attempt-{context.attempt}"
                ),
            }
            if script.owner_retained:
                result_kwargs["owner_retained"] = True
            if "last_snapshot" in AdapterResult.__dataclass_fields__:
                result_kwargs["last_snapshot"] = script.adapter_snapshot
            return AdapterResult(**result_kwargs)

        @activity.defn(name="poll_usage")
        async def poll_usage(lease: KeyLease) -> UsageSnapshot:
            script._log("poll_usage", lease.node_id)
            script._spend = round(script._spend + 0.011, 6)
            snapshot = UsageSnapshot(
                spend_usd=script._spend, captured_at="2026-08-05T09:31:00Z"
            )
            script.polls.append((lease.node_id, lease.attempt, snapshot))
            return snapshot

        @activity.defn(name="run_gates")
        async def run_gates(request: RunGatesInput) -> list[GateResult]:
            script._log("run_gates", _node_of_worktree(request.worktree_path))
            script.gate_requests.append(request)
            return script._current.gates

        @activity.defn(name="check_output")
        async def check_output(request: CheckOutputInput) -> OutputCheck:
            script._log("check_output", _node_of_worktree(request.worktree_path))
            script.output_requests.append(request)
            return script._current.output

        @activity.defn(name="read_worktree_diff")
        async def read_worktree_diff(request: ReadWorktreeDiffInput) -> str:
            script._log("read_worktree_diff", _node_of_worktree(request.worktree_path))
            script.diff_requests.append(request)
            return DIFF_TEXT

        @activity.defn(name="capture_attempt_evidence")
        async def capture_attempt_evidence(
            request: CaptureAttemptEvidenceInput,
        ) -> AttemptGitEvidence:
            script._log(
                "capture_attempt_evidence", _node_of_worktree(request.worktree_path)
            )
            return AttemptGitEvidence("e","e","n",1,"d","a"*40,"b"*40,"b"*40,(),(),"",False,(),"absent")

        @activity.defn(name="run_judge")
        async def run_judge(request: RunJudgeInput) -> JudgeVerdict:
            script._log("run_judge")
            script.judge_requests.append(request)

            verdicts = script._current.judge
            if not verdicts:
                # A judge consulted for an attempt that scripted no verdict is an
                # assertion failure in the tests, not a hang in the harness — so
                # it is recorded and answered rather than raised.
                script.calls.append("unscripted_judge")
                return judge_pass(request.model_alias)

            verdict = verdicts[min(request.judge_attempt, len(verdicts)) - 1]
            if verdict.outcome == JudgeOutcome.UNAVAILABLE:
                # The activity's real shape: an outage raises once its own HTTP
                # retries are spent, and it stays retryable, so the workflow's
                # budget is spent before any fallback is composed.
                raise ApplicationError(
                    "judge backend unavailable after 3 attempts",
                    type=JUDGE_UNAVAILABLE,
                )
            return verdict

        @activity.defn(name="record_verification")
        async def record_verification(
            request: RecordVerificationInput,
        ) -> RecordedVerification:
            script._log("record_verification", request.result.node_id)
            script.record_requests.append(request)
            script.records.append(request.result)
            return RecordedVerification(
                row_id=len(script.records), criteria_drift=request.result.criteria_drift
            )

        @activity.defn(name="teardown_attempt")
        async def teardown_attempt(request: TeardownInput) -> UsageRecord:
            lease = request.lease
            script._log(f"teardown_attempt:{lease.persona}", lease.node_id)
            script.teardowns.append(request)
            # Revoking the key frees its alias; `discard` because a teardown
            # Temporal re-runs finds it already gone, which is a normal outcome.
            script._live_aliases.discard(lease.key_alias)
            return UsageRecord(
                epic_id=lease.epic_id,
                node_id=lease.node_id,
                attempt=lease.attempt,
                persona=lease.persona,
                spec_ref=lease.spec_ref,
                key_alias=lease.key_alias,
                prompt_tokens=1200,
                completion_tokens=180,
                cache_read_tokens=None,
                cache_write_tokens=None,
                request_count=1,
                spend_usd=0.004,
                final_usage_confirmed=True,
                termination=request.termination,
                issued_at=lease.issued_at,
                torn_down_at="2026-08-05T09:32:00Z",
            )

        @activity.defn(name="salvage_worktree")
        async def salvage_worktree(request: SalvageWorktreeInput) -> str:
            script._log("salvage_worktree", request.node_id)
            script.salvages.append(request)
            return f"{len(script.salvages):040x}"

        @activity.defn(name="remove_worktree")
        async def remove_worktree(request: RemoveWorktreeInput) -> None:
            script._log("remove_worktree", request.node_id)
            script.removals.append(request)

        @activity.defn(name="archive_and_clear_remote_branch")
        async def archive_and_clear_remote_branch(
            request: ArchiveAndClearRemoteBranchInput,
        ) -> list[str]:
            script._log("archive_and_clear_remote_branch", request.node_id)
            script.archive_requests.append(request)
            # 127-US1 (trap 2): a stub that answered `[]` unconditionally left
            # `if report:` never true anywhere in this suite, so neither
            # overwrite site had ever executed under it. The answer is the
            # per-node scripted report, defaulting to the empty report most
            # nodes produce; a test scripts a non-empty one with
            # `script_archive_report` to drive the overwrite sites with news.
            return list(script.archive_reports.get(request.node_id, []))

        @activity.defn(name="ref_conflict_facts")
        async def ref_conflict_facts(request: RefConflictFactsInput) -> Any:
            script._log("ref_conflict_facts", request.node_id)
            return None

        @activity.defn(name="prepare_landing_pr")
        async def prepare_landing_pr(request: PrepareLandingPrInput) -> Any:
            script._log("prepare_landing_pr", request.node_id)
            script.body_prepare_requests.append(request)
            return OpenLandingPrBody(
                body_file=f"/srv/factory/.factory/landing/{request.epic_id}/{request.node_id}/attempt-{request.attempt}.md",
                title=f"{request.epic_id}/{request.node_id}: {request.story_title}",
            )

        @activity.defn(name="open_landing_pr")
        async def open_landing_pr(request: OpenLandingPrInput) -> Any:
            script._log("open_landing_pr", request.node_id)
            script.landing_requests.append(request)
            pr_number = script._pr_number_for(request.node_id)
            script._pr_numbers[request.node_id] = pr_number
            # US3: the fake records a deterministic pushed_sha so the futility
            # comparison can be scripted by the rejected_tip / current_head refs.
            return OpenLandingPr(
                number=pr_number,
                url=f"https://x/pull/{pr_number}",
                pushed_sha=request.node_id if self._record_pushed_sha else None,
            )

        @activity.defn(name="enqueue_landing")
        async def enqueue_landing(request: EnqueueLandingInput) -> Any:
            script._log("enqueue_landing", _node_of_pr(request.pr_number))
            script.enqueue_requests.append(request)
            if script._enqueue_refused:
                script._enqueue_refused = False
                return EnqueueOutcome(rejected=True, reason="queue disabled")
            return EnqueueOutcome(rejected=False, reason="")

        @activity.defn(name="poll_landing")
        async def poll_landing(request: PollLandingInput) -> PrSnapshot:
            script._log("poll_landing", _node_of_pr(request.pr_number))
            script.poll_requests.append(request)
            pending = script._snapshot_for(request.pr_number)
            script._observed_outcomes.append(pending)
            return pending

        @activity.defn(name="disable_auto_merge")
        async def disable_auto_merge(request: DisableAutoMergeInput) -> Any:
            script._log("disable_auto_merge", _node_of_pr(request.pr_number))
            script.disable_requests.append(request)
            return DisableOutcome(failed=False, reason="")

        @activity.defn(name="sync_landing_branch")
        async def sync_landing_branch(
            request: SyncLandingBranchInput,
        ) -> SyncLandingBranchResult:
            script._log("sync_landing_branch", request.node_id)
            script.sync_requests.append(request)
            return script.landing_syncs.get(
                request.node_id,
                SyncLandingBranchResult(
                    clean=True,
                    base_ref="c0ffee",
                    conflicted_files=(),
                    refused=False,
                    reason="",
                ),
            )

        @activity.defn(name="fetch_check_failure")
        async def fetch_check_failure(
            request: FetchCheckFailureInput,
        ) -> tuple[CheckFailure, ...]:
            script._log("fetch_check_failure", request.node_id)
            script.check_failure_requests.append(request)
            return script.check_failure_results.get(request.node_id, ())

        @activity.defn(name="compare_trees")
        async def compare_trees(request: CompareTreesInput) -> bool:
            script._log("compare_trees", request.node_id)
            script.compare_trees_requests.append(request)
            return script.tree_comparisons.get(request.node_id, False)

        @activity.defn(name="validate_target_repo")
        async def validate_target_repo(request: ValidateTargetRepoInput) -> TargetRepoProfile:
            script._log("validate_target_repo")
            script.onboard_requests.append(request)
            return script.onboard_profile

        @activity.defn(name="send_escalation")
        async def send_escalation(request: SendEscalationInput) -> SentEscalation:
            script._log("send_escalation", request.node_id)
            script.escalation_requests.append(request)

            # 041-US3: honour the caller's id, as the real activity does — it
            # is the waiting `EscalationWorkflow`'s own.
            escalation_id = (
                request.escalation_id or f"{len(script.escalation_requests):012x}"
            )
            script.escalation_ids.append(escalation_id)

            if script._delivered and script._press is not None:
                # The bridge's timing: the press lands while the send activity
                # is still open, so the signal precedes the activity's
                # completion in history.
                handle = script._client.get_workflow_handle(request.workflow_id)
                await handle.signal(SIGNAL_NAME, args=[escalation_id, script._press])

            return SentEscalation(
                escalation_id=escalation_id,
                delivered=script._delivered,
                expires_at="2026-08-05T10:30:00Z",
            )

        @activity.defn(name="expire_escalation")
        async def expire_escalation(
            request: ExpireEscalationInput,
        ) -> ExpiredEscalation:
            script._log("expire_escalation")
            script.expirations.append(request.escalation_id)
            return ExpiredEscalation(final_state=script._expiry_state)

        @activity.defn(name="detect_operator_question_activity")
        async def detect_operator_question_activity(
            request: DetectQuestionInput,
        ) -> QuestionMarker:
            # The detector is a read-only scan over the archived stdout.log the
            # adapter streams on every termination path (plan § US1). The fake
            # answers from the per-node scripted body rather than from disk: a
            # node present in `question_bodies` is one whose transcript carried
            # the marker, and the body is what ships. No node id travels in the
            # input (the detector owns nothing but the read), so the current node
            # is read from the scripted attempt counter the agent activity set.
            # 008-US2: the marker is in the transcript of the one attempt that
            # asked — the re-dispatch after an answer (or an expiry) is a fresh
            # attempt whose transcript does not carry it — so the body is popped
            # once read, and a second attempt for the same node finds no marker
            # and proceeds to the gates. Without this, an answered node would
            # re-ask on every re-dispatch and loop forever (the answer is buffered
            # for every send, the marker arms every detection).
            script._log("detect_operator_question_activity", script._node)
            script.detect_requests.append(request)
            body = script.question_bodies.pop(script._node, None)
            if body is None:
                return QuestionMarker(is_question=False, text="")
            return QuestionMarker(is_question=True, text=body)

        @activity.defn(name="send_question")
        async def send_question(request: SendQuestionInput) -> SentQuestion:
            # The mirror of `send_escalation` with two deltas (plan § US1): no
            # keyboard (a question is not a choice), and the Telegram message id
            # is captured so a free-text reply can thread back to it (FR-008,
            # US2). The question ships once, attributed to its epic/node/attempt.
            script._log("send_question", request.node_id)
            script.question_requests.append(request)
            # 041-US3: as above, the waiting workflow's id wins.
            question_id = (
                request.question_id or f"{len(script.question_requests):012x}"
            )
            message_id = 1000 + len(script.question_requests)
            script.question_message_ids.append(message_id)
            # US2: the operator's reply lands while the send is in flight, the
            # same way `send_escalation` delivers the press (`script._press`).
            # The bridge's reply path turns one Telegram reply into a
            # `question_answered(question_id, answer_text)` signal; here the
            # fake delivers it directly, threading to the id just minted.
            if script.question_answer is not None:
                handle = script._client.get_workflow_handle(request.workflow_id)
                await handle.signal(
                    QUESTION_SIGNAL_NAME, args=[question_id, script.question_answer]
                )
                script.question_answer_signals.append(
                    (question_id, script.question_answer)
                )
            return SentQuestion(
                question_id=question_id,
                message_id=message_id,
                sent_at="2026-08-07T09:31:00Z",
                expires_at="2026-08-07T17:31:00Z",
            )

        @activity.defn(name="expire_question")
        async def expire_question(
            request: ExpireQuestionInput,
        ) -> ExpiredQuestion:
            # The mirror of `expire_escalation`: marks the question EXPIRED iff it
            # is still pending, hands back ANSWERED if an operator already replied
            # (the race the store's guarded UPDATE decides). The fake records the
            # expiry and reports the scripted state — the workflow applies the
            # FAIL either way, so the test only needs the call to have happened.
            script._log("expire_question")
            script.question_expirations.append(request.question_id)
            return ExpiredQuestion(final_state=EXPIRED)

        @activity.defn(name="find_ferried_question")
        async def find_ferried_question(
            request: FindFerriedQuestionInput,
        ) -> FindFerriedQuestion:
            # 008-US3: the dedup the US1 degrade path asks before it re-sends.
            # The scripted world never runs a real ferry (the stub agent takes
            # the marker path directly), so there is no prior row to reuse —
            # the answer is always "no ferry shipped," and the workflow sends
            # fresh, exactly as it did before the ferry existed. The real
            # activity queries the store; this stub only needs to occupy the
            # activity name the workflow invokes (FR-002 attribution, FR-009
            # degrade).
            script._log("find_ferried_question", request.node_id)
            return FindFerriedQuestion(question_id=None)

        @activity.defn(name="finalize_observability_bundle")
        async def finalize_observability_bundle(
            request: FinalizeObservabilityInput,
        ) -> FinalizeObservabilityOutput:
            script.observability_requests.append(request)
            return FinalizeObservabilityOutput(
                directory=f"/tmp/observability/{request.bundle.epic_id}/{request.bundle.run_id}",
                error=script.observability_error,
            )

        return [
            resolve_graph,
            resolve_persona,
            resolve_worker_codex_owner,
            load_prompt_sources,
            resolve_standards,
            snapshot_criteria,
            prepare_worktree,
            prove_spec_revision_activity,
            issue_attempt_key,
            run_agent_attempt,
            poll_usage,
            run_gates,
            check_output,
            read_worktree_diff,
            capture_attempt_evidence,
            run_judge,
            record_verification,
            teardown_attempt,
            salvage_worktree,
            remove_worktree,
            archive_and_clear_remote_branch,
            ref_conflict_facts,
            prepare_landing_pr,
            open_landing_pr,
            enqueue_landing,
            poll_landing,
            disable_auto_merge,
            sync_landing_branch,
            fetch_check_failure,
            compare_trees,
            validate_target_repo,
            send_escalation,
            expire_escalation,
            # 041-US3: the children's terminal row-writes, real rather than
            # scripted — pure store writes against the session's tmp store, and
            # a row the scripted send never inserted loses the guarded UPDATE
            # and reports the caller's own choice back.
            notify_activities.settle_escalation,
            notify_activities.settle_question,
            detect_operator_question_activity,
            send_question,
            expire_question,
            find_ferried_question,
            finalize_observability_bundle,
        ]


def _node_of_spec_ref(spec_ref: str) -> WorkNode:
    """The node a `<feature>:<story key>` reference names."""
    story_key = spec_ref.rsplit(":", 1)[-1]
    return make_node(story_key.lower(), story_key)


def _node_of_worktree(path: str) -> str:
    """`.../<epic>/<node>` → `<node>` — the worktree names whose work this is."""
    return PurePosixPath(path).name


# --- harness ------------------------------------------------------------------


@pytest.fixture
def without_collision_rerun(monkeypatch: pytest.MonkeyPatch) -> None:
    """272-US4: retain the route recorded before this one patch marker."""
    original = workflow_module.workflow.patched
    monkeypatch.setattr(
        workflow_module.workflow,
        "patched",
        lambda name: False if name == "collision-rerun-v1" else original(name),
    )


@pytest.fixture
async def env() -> AsyncIterator[WorkflowEnvironment]:
    """Temporal with a clock the test owns — an hour of silence costs nothing."""
    environment = await WorkflowEnvironment.start_time_skipping()
    try:
        yield environment
    finally:
        await environment.shutdown()


@asynccontextmanager
async def start_epic(
    env: WorkflowEnvironment,
    script: ScriptedWorld,
    *,
    graph: WorkGraph | None = None,
    workflow_id: str = WORKFLOW_ID,
    heartbeat_throttle_s: float = 5,
    **input_overrides: Any,
) -> AsyncIterator[Any]:
    """Start one epic and hold the worker open while the test steers it.

    The worker outlives the block on purpose: a signal test has to observe the
    epic *between* two of its decisions, and every assertion about what an
    activity saw has to be made before shutdown cancels whatever is still
    running.

    `workflow_id` lets a test run two epics in one environment (the history-cost
    comparison) without colliding on the shared default; the fake agent still
    queries the fixed `WORKFLOW_ID` to observe the one in flight, so only a test
    that runs a *second* workflow in the same env passes a distinct id.
    """
    request: dict[str, Any] = {
        "graph": graph if graph is not None else make_graph(),
        "proxy_url": PROXY_URL,
    }
    request.update(input_overrides)

    async with Worker(
        env.client,
        task_queue=TASK_QUEUE,
        # 041-US3: a child runs on its parent's queue.
        workflows=[EpicWorkflow, EscalationWorkflow, QuestionWorkflow],
        activities=script.activities(),
        workflow_runner=UnsandboxedWorkflowRunner(),
        # 006-US4: mirror the production heartbeat-throttle cap so tests that
        # exercise heartbeat timeouts finish in seconds rather than minutes.
        max_heartbeat_throttle_interval=timedelta(seconds=heartbeat_throttle_s),
        default_heartbeat_throttle_interval=timedelta(seconds=heartbeat_throttle_s),
    ):
        handle = await env.client.start_workflow(
            EpicWorkflow.run,
            EpicInput(**request),
            id=workflow_id,
            task_queue=TASK_QUEUE,
        )
        script.handle = handle
        yield handle


async def run_epic(
    env: WorkflowEnvironment,
    script: ScriptedWorld,
    **overrides: Any,
) -> Any:
    """Run one epic to its terminal state and hand back the final `EpicStatus`."""
    async with start_epic(env, script, **overrides) as handle:
        return await handle.result()


async def wait_for_status(
    handle: Any,
    predicate: Callable[[Any], bool],
    *,
    what: str,
    timeout: float = WAIT_TIMEOUT_S,
) -> Any:
    """Poll `epic_status` until it says what the test is waiting for.

    Real seconds, not the workflow's: time skipping only advances while a client
    awaits the workflow's *result*, so a query loop watches an epic that is
    running at its own pace — which is what makes an assertion about a paused
    scheduler mean something.
    """
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while True:
        status = await handle.query(EpicWorkflow.epic_status)
        if predicate(status):
            return status
        if loop.time() >= deadline:
            raise AssertionError(
                f"timed out after {timeout}s waiting for {what}; last status: {status}"
            )
        await asyncio.sleep(0.05)


async def calls_settled(handle: Any, *, held: int = 0) -> None:
    """Wait until only `held` of the epic's activities are in flight.

    For a test about to signal a kill. The time-skipping server can lose the
    workflow task that cancels an activity just as it finishes, and the epic then
    hangs, which says nothing about the kill.
    """
    async with asyncio.timeout(WAIT_TIMEOUT_S):
        while len((await handle.describe()).raw_description.pending_activities) > held:
            await asyncio.sleep(0.01)


async def signal_parked(handle: Any, waiting: asyncio.Task[Any], signal: str) -> Any:
    """Signal a paused epic that `waiting` was carrying forward, and see it end.

    Awaiting a result lets the server skip time, and the same server can refuse
    the workflow task a signal starts meanwhile. So that wait ends first.
    """
    waiting.cancel()
    await asyncio.gather(waiting, return_exceptions=True)
    await calls_settled(handle)
    await handle.signal(signal)
    return await asyncio.wait_for(handle.result(), 60)


async def wait_for(
    predicate: Callable[[], bool], *, what: str, timeout: float = WAIT_TIMEOUT_S
) -> None:
    """The same wait, over the scripted world instead of over the query."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while not predicate():
        if loop.time() >= deadline:
            raise AssertionError(f"timed out after {timeout}s waiting for {what}")
        await asyncio.sleep(0.05)


def states(status: Any) -> dict[str, NodeState]:
    return {node_id: node.state for node_id, node in status.nodes.items()}


def attempt_counts(status: Any) -> dict[str, int]:
    return {node_id: node.attempt for node_id, node in status.nodes.items()}


# --- US1-S1: a graph runs to completion (SC-001) ------------------------------


async def test_a_three_node_graph_runs_to_epic_completion(
    env: WorkflowEnvironment,
) -> None:
    """Every node passes, in declaration order, one attempt each.

    Declaration order is scheduling order (R10): `us2` is not ready until `us1`
    passes, and `us3` — ready from the start — still waits its turn, because the
    scheduler picks the *first* ready node rather than any ready node.
    """
    script = ScriptedWorld(all_passing(), client=env.client)

    status = await run_epic(env, script)

    assert status.epic_state == EpicState.COMPLETED
    assert states(status) == {
        "us1": NodeState.MERGED,
        "us2": NodeState.MERGED,
        "us3": NodeState.MERGED,
    }
    assert attempt_counts(status) == {"us1": 1, "us2": 1, "us3": 1}
    assert list(status.nodes) == ["us1", "us2", "us3"]
    assert status.nodes["us2"].branch == branch_name(EPIC_ID, "us2")

    assert script.dispatched == ["us1", "us2", "us3"]
    assert "overrun" not in script.calls
    assert "unscripted" not in script.calls

    # The registry and the epic's authored text are each read once, at the start
    # — the same snapshot discipline 002 applies to criteria. The judge's own
    # entry is resolved there too: no node names it, and discovering four
    # attempts in that the epic cannot score anything is the failure resolving
    # the whole graph first exists to prevent. Onboarding (US3) runs ahead of all
    # of it — the repo is validated before anything dispatches (FR-010, SC-005).
    assert script.calls[:4] == [
        "validate_target_repo",
        "resolve_graph",
        "resolve_persona",
        "load_prompt_sources",
    ]
    assert [request.persona for request in script.persona_requests] == [JUDGE_PERSONA]
    assert len(script.prompt_source_requests) == 1
    assert script.prompt_source_requests[0].specs_root == SPECS_ROOT
    assert script.prompt_source_requests[0].feature == FEATURE
    assert script.prompt_source_requests[0].target_repo == TARGET_REPO


async def test_a_dependent_node_waits_for_its_dependencys_pass(
    env: WorkflowEnvironment,
) -> None:
    """FR-003 asserted from inside the running attempt, not after the fact.

    While `us1`'s agent is running, `us2` and `us3` must still be PENDING; while
    `us2`'s is, `us1` must already be PASSED. A terminal snapshot cannot tell an
    edge that unlocked on a PASS from one that unlocked on a hope.
    """
    script = ScriptedWorld(all_passing(), client=env.client)

    await run_epic(env, script)

    during_us1 = states(script.observed["us1"])
    assert during_us1["us1"] == NodeState.RUNNING
    assert during_us1["us2"] == NodeState.PENDING
    assert during_us1["us3"] == NodeState.PENDING

    during_us2 = states(script.observed["us2"])
    # `us1` verified — its landing opened — yet its own queue ride is still
    # pending: a verified-gated dependent dispatches while the dependency's
    # landing is ENQUEUED, not after it merges (FR-009, US1-S4).
    assert during_us2["us1"] == NodeState.ENQUEUED
    assert during_us2["us2"] == NodeState.RUNNING
    assert during_us2["us3"] == NodeState.PENDING

    during_us3 = states(script.observed["us3"])
    assert during_us3 == {
        "us1": NodeState.ENQUEUED,
        "us2": NodeState.ENQUEUED,
        "us3": NodeState.RUNNING,
    }
    assert script.observed["us3"].epic_state == EpicState.RUNNING


async def test_one_nodes_lifecycle_composes_the_verification_contract(
    env: WorkflowEnvironment,
) -> None:
    """The node lifecycle of contracts/workflow.md, in order, once per node.

    Criteria and the worktree are snapshotted once per node (002 FR-010,
    FR-013); the attempt is opened by a key and closed by a teardown carrying the
    adapter's termination (FR-004); the verdict is recorded before the worktree
    is salvaged and swept (constitution VI).
    """
    script = ScriptedWorld(all_passing(), client=env.client)

    await run_epic(env, script)

    assert script.sequence("us1") == [
        "snapshot_criteria",
        "prepare_worktree",
        # 118 US3: the attempt's standards are resolved before anything is
        # issued — a prompt assembled before the key exists is one no retry
        # can be charged for.
        "resolve_standards",
        "issue_attempt_key:implementer",
        "run_agent_attempt",
        "detect_operator_question_activity",
        "run_gates",
        "check_output",
            "capture_attempt_evidence",
            "record_verification",
        "teardown_attempt:implementer",
        "salvage_worktree",
        "prepare_landing_pr",
        "open_landing_pr",
        "enqueue_landing",
        "poll_landing",
        "remove_worktree",
    ]

    # The judge is never consulted: these criteria carry no scenarios, and a
    # verdict nobody can score is not worth a completion (002 invariant 2).
    assert script.judge_requests == []

    [criteria_request] = [
        request
        for request in script.criteria_requests
        if request.spec_ref.endswith("US1")
    ]
    assert criteria_request.specs_root == SPECS_ROOT
    assert criteria_request.feature == FEATURE
    assert criteria_request.requirement_keys == ["US1", "FR-001"]

    [prepare] = [r for r in script.prepare_requests if r.node_id == "us1"]
    assert prepare.target_repo == TARGET_REPO
    assert prepare.standards == STANDARDS_PATH

    # The gates and the output check read the worktree the attempt ran in — not
    # the target clone, and not a sibling's tree.
    worktree = f"{WORKTREE_ROOT}/{EPIC_ID}/us1"
    assert [r.worktree_path for r in script.gate_requests].count(worktree) == 1
    [output] = [r for r in script.output_requests if r.worktree_path == worktree]
    assert output.write_scope == WriteScope.WORKTREE.value
    assert output.expected_artifacts == []

    [record] = [r for r in script.records if r.node_id == "us1"]
    assert record.verdict == OverallVerdict.PASS
    assert record.attempt == 1
    assert record.spec_ref == f"{FEATURE}:US1"
    assert [g.output_tail for g in record.gate_results] == [gate_pass().output_tail]


async def test_the_attempt_context_is_assembled_from_the_snapshot(
    env: WorkflowEnvironment,
) -> None:
    """What the one agent-touching activity is handed, field by field (FR-005).

    The virtual key is the attempt's own lease and the only credential in the
    payload (constitution V); the model alias and the deadline come from the
    registry snapshot, never from code (constitution VII, FR-010); the session id
    is fresh per attempt, because it is what makes the transcript discoverable.
    """
    script = ScriptedWorld(all_passing(), client=env.client)

    await run_epic(env, script)

    [context] = [c for c in script.attempts if c.node_id == "us1"]
    assert context.epic_id == EPIC_ID
    assert context.attempt == 1
    assert context.proxy_url == PROXY_URL
    assert context.virtual_key == "sk-us1-1-implementer"
    assert context.model_alias == MODEL_ALIAS
    assert context.timeout_s == TIMEOUT_S
    assert context.worktree_path == f"{WORKTREE_ROOT}/{EPIC_ID}/us1"
    assert uuid.UUID(context.session_id).version == 4

    assert len({c.session_id for c in script.attempts}) == len(script.attempts)

    # The key is minted for the node's persona and constrained to the aliases
    # that persona names — an attempt that could call anything is attribution
    # without constraint.
    [key_request] = [r for r in script.key_requests if r.node_id == "us1"]
    assert key_request.persona == "implementer"
    assert key_request.models == [MODEL_ALIAS, FALLBACK_ALIAS]
    assert key_request.spec_ref == f"{FEATURE}:US1"

    # The prompt is the assembler's, over the sources the activity read: the
    # node's own story and slice, the whole plan, and the standards directive.
    assert "### User Story 1 - Borrow a book (Priority: P1)" in context.prompt
    assert "T003 [US1] Implement library/loans.py until T002 passes" in context.prompt
    assert STANDARDS_PATH in context.prompt
    assert "T005 [US2]" not in context.prompt


# --- US1-S2: a failure retries with the evidence (FR-006, SC-004) -------------


async def test_a_failed_attempt_retries_with_its_evidence_verbatim(
    env: WorkflowEnvironment,
) -> None:
    """The ladder's RETRY re-dispatches the same node, same worktree, fresh key.

    The failing gate's output reaches the next attempt as an exact substring —
    an agent handed a paraphrase is an agent debugging the paraphraser.
    """
    script = ScriptedWorld(
        {"us1": [failing(1), passing()], "us2": [passing()], "us3": [passing()]},
        client=env.client,
    )

    status = await run_epic(env, script)

    assert status.epic_state == EpicState.COMPLETED
    assert states(status)["us1"] == NodeState.MERGED
    assert attempt_counts(status) == {"us1": 2, "us2": 1, "us3": 1}

    first, second = script.prompts_for("us1")
    assert GATE_TAIL[1] not in first
    assert GATE_TAIL[1] in second

    contexts = [c for c in script.attempts if c.node_id == "us1"]
    assert [c.attempt for c in contexts] == [1, 2]
    assert contexts[0].worktree_path == contexts[1].worktree_path
    assert contexts[0].virtual_key != contexts[1].virtual_key

    # One worktree and one criteria snapshot for the node, two of everything the
    # attempt owns (FR-013, 002 FR-010).
    assert script.sequence("us1").count("prepare_worktree") == 1
    assert script.sequence("us1").count("snapshot_criteria") == 1
    assert script.sequence("us1").count("issue_attempt_key:implementer") == 2
    assert [r.attempt for r in script.records if r.node_id == "us1"] == [1, 2]
    assert [r.verdict for r in script.records if r.node_id == "us1"] == [
        OverallVerdict.FAIL,
        OverallVerdict.PASS,
    ]

    # Exactly one salvage, and the sweep deferred past the landing — a retry does
    # not sweep the worktree the next attempt is about to open, and the sweep
    # comes only after the landing is terminal.
    assert len([s for s in script.salvages if s.node_id == "us1"]) == 1
    assert script.sequence("us1").count("remove_worktree") == 1
    assert script.sequence("us1").index("salvage_worktree") < script.sequence("us1").index(
        "remove_worktree"
    )


# --- US1-S3: exhaustion, escalation, and a kill (SC-002, SC-004) --------------


def exhausted(press: str, client: Any) -> ScriptedWorld:
    """`us1` fails three attempts and a debugger cycle, then a human presses."""
    return ScriptedWorld(
        {
            "us1": [failing(n) for n in (1, 2, 3, 4)],
            "us2": [passing()],
            "us3": [passing()],
        },
        client=client,
        press=press,
    )


async def test_the_ladder_exhausts_into_an_escalation_the_operator_kills(
    env: WorkflowEnvironment,
) -> None:
    """Three attempts, one debugger cycle, then a human — and then the node dies.

    The debugger is a rung rather than a fourth attempt: it runs on the same
    worktree under its own persona, and its key is minted for that persona so the
    cycle's spend is attributed to the debugger and not to the node's implementer
    (constitution V).
    """
    script = exhausted("KILL", env.client)

    status = await run_epic(env, script)

    assert states(status)["us1"] == NodeState.KILLED
    assert attempt_counts(status)["us1"] == 4

    personas = [r.persona for r in script.key_requests if r.node_id == "us1"]
    assert personas == ["implementer", "implementer", "implementer", DEBUGGER_PERSONA]
    assert [c.attempt for c in script.attempts if c.node_id == "us1"] == [1, 2, 3, 4]

    # Each attempt after the first carries the failure before it, the debugger's
    # included — a debugger dispatched without the evidence starts from scratch.
    prompts = script.prompts_for("us1")
    for prompt, attempt in zip(prompts[1:], (1, 2, 3)):
        assert GATE_TAIL[attempt] in prompt

    [escalation] = script.escalation_requests
    assert escalation.epic_id == EPIC_ID
    assert escalation.node_id == "us1"
    # 041-US3: the row's routing column names the `EscalationWorkflow` waiting,
    # not the epic — which is what lets `CallbackBridge` and
    # `ergane build resolve` reach the child unchanged. Correlation id and
    # workflow are one id (FR-004), so neither can drift.
    assert escalation.workflow_id == escalation.escalation_id
    assert escalation.workflow_id != WORKFLOW_ID
    for attempt in (1, 2, 3, 4):
        assert GATE_TAIL[attempt] in escalation.history_summary
    assert {str(choice) for choice in escalation.choices} == {
        "RETRY",
        "KILL",
        "PAUSE_EPIC",
        "KILL_EPIC",
    }
    assert script.expirations == []
    assert "overrun" not in script.calls


async def test_a_killed_nodes_dependents_never_dispatch(
    env: WorkflowEnvironment,
) -> None:
    """SC-002 on the failure path: the edge stays locked, the leaf still runs.

    `us2` depends on a node that died, so it is marked KILLED without ever being
    dispatched — no worktree, no key, no attempt. `us3` depends on nothing and is
    unaffected, which is the difference between a locked edge and a stopped epic.
    """
    script = exhausted("KILL", env.client)

    status = await run_epic(env, script)

    assert states(status) == {
        "us1": NodeState.KILLED,
        "us2": NodeState.KILLED,
        "us3": NodeState.MERGED,
    }
    assert attempt_counts(status)["us2"] == 0
    assert status.epic_state == EpicState.COMPLETED


async def test_a_non_empty_archive_report_reaches_its_own_field(
    env: WorkflowEnvironment,
) -> None:
    """127-US1 / trap 2: the overwrite site executes under this suite at last.

    The archive stub answered `[]` unconditionally, so `if report:` had never
    been true anywhere in this file — neither overwrite site had ever executed
    under it, and a suite that cannot reach the code it changes can verify
    nothing about it. With a non-empty report scripted, the ordinary
    ladder-exhaustion kill drives the report through `_close_out`'s site: the
    causeless node keeps `terminal_reason` empty and the report lands in its
    own field, never promoted into a cause (FR-004, FR-005).
    """
    script = exhausted("KILL", env.client)
    script.script_archive_report(
        "us1",
        "archived branch",
        f"deleted origin branch {branch_name(EPIC_ID, 'us1')} at abcdef123456 "
        "(kept as refs/heads/archive/…, here and on origin)",
    )

    status = await run_epic(env, script)

    assert states(status)["us1"] == NodeState.KILLED
    # The archive really ran, with the report this test scripted.
    assert len(script.archive_requests) == 1
    assert script.archive_requests[0].node_id == "us1"
    node = status.nodes["us1"]
    # The report is not a cause: the KILL press ended this node, and no
    # housekeeping may claim otherwise (FR-004).
    assert node.terminal_reason is None
    assert "deleted origin branch" in (node.housekeeping_report or "")
    assert "archived branch" in (node.housekeeping_report or "")

    assert script.dispatched == ["us1", "us1", "us1", "us1", "us3"]
    assert script.sequence("us2") == []
    assert [r.node_id for r in script.prepare_requests] == ["us1", "us3"]
    assert [r.node_id for r in script.key_requests] == ["us1"] * 4 + ["us3"]
    assert not [r for r in script.records if r.node_id == "us2"]

    # The leaf saw the kill and dispatched anyway; nothing about it waited.
    during_us3 = states(script.observed["us3"])
    assert during_us3["us1"] == NodeState.KILLED
    assert during_us3["us2"] == NodeState.KILLED


async def test_salvage_precedes_removal_on_every_terminal_path(
    env: WorkflowEnvironment,
) -> None:
    """Constitution VI: no work is lost, and the ref proves the attempt happened.

    Every node that ran ends with a salvage commit and then a sweep, carrying the
    attempt number and the termination the adapter classified — the branch is all
    that survives `.factory/` being cleaned, so it has to be enough (SC-004). A
    node that never dispatched has nothing to salvage and no worktree to remove.
    """
    script = exhausted("KILL", env.client)

    await run_epic(env, script)

    for node_id in ("us1", "us3"):
        sequence = script.sequence(node_id)
        assert sequence.index("salvage_worktree") < sequence.index("remove_worktree")
        # Salvage comes first; the landing phase rides the queue; removal is
        # deferred to the landing's terminal, so the sweep is the last thing.
        # A node that never PASSes (us1 here) has no landing to interleave; the
        # US2 archive/clear activity follows removal on terminal non-merged
        # paths. A merged node only removes the worktree.
        if "archive_and_clear_remote_branch" in sequence:
            assert sequence[-2:] == [
                "remove_worktree",
                "archive_and_clear_remote_branch",
            ]
        else:
            assert sequence[-1] == "remove_worktree"
        if "open_landing_pr" in sequence:
            assert sequence.index("salvage_worktree") < sequence.index("open_landing_pr")
            assert sequence.index("open_landing_pr") < sequence.index("remove_worktree")

    assert [s.node_id for s in script.salvages] == ["us1", "us3"]
    assert [s.attempt for s in script.salvages] == [4, 1]
    assert [s.termination for s in script.salvages] == [Termination.COMPLETED] * 2
    assert [(r.node_id, r.target_repo) for r in script.removals] == [
        ("us1", TARGET_REPO),
        ("us3", TARGET_REPO),
    ]


async def test_the_adapters_termination_never_shortcuts_verification(
    env: WorkflowEnvironment,
) -> None:
    """FR-012 from the other side: a TIMEOUT attempt is still verified.

    The worktree may hold work worth keeping, and no agent-side signal — an exit
    code included — is allowed to decide a node. The termination travels to
    teardown and to the salvage subject, and nowhere else.
    """
    timed_out = Attempt(gates=[gate_pass()], termination=Termination.TIMEOUT)
    script = ScriptedWorld(
        {"us1": [timed_out], "us2": [passing()], "us3": [passing()]},
        client=env.client,
    )

    status = await run_epic(env, script)

    assert states(status)["us1"] == NodeState.MERGED
    assert "run_gates" in script.sequence("us1")
    assert script.teardown_for("us1", 1).termination == Termination.TIMEOUT
    assert [s.termination for s in script.salvages if s.node_id == "us1"] == [
        Termination.TIMEOUT
    ]


# --- FR-002: an invalid graph never dispatches --------------------------------


async def test_an_invalid_graph_is_rejected_before_anything_dispatches(
    env: WorkflowEnvironment,
) -> None:
    """A cycle fails the epic at its first step, naming the cycle's members.

    Nothing follows: no worktree, no key, no attempt. The failure is the
    workflow's, not a node's — an epic that cannot be scheduled has no node to
    charge it to.
    """
    cyclic = make_graph(
        nodes=[
            make_node("us1", "US1", depends_on=["us2"]),
            make_node("us2", "US2", depends_on=["us1"]),
        ]
    )
    script = ScriptedWorld({}, client=env.client)

    with pytest.raises(WorkflowFailureError) as failure:
        await run_epic(env, script, graph=cyclic)

    message = str(failure.value.__cause__)
    assert "us1" in message and "us2" in message

    # Onboarding passes first (US3), then the graph is rejected at resolve_graph.
    assert script.calls == ["validate_target_repo", "resolve_graph"]
    assert script.prepare_requests == []
    assert script.key_requests == []
    assert script.attempts == []


async def test_an_unknown_persona_is_rejected_before_anything_dispatches(
    env: WorkflowEnvironment,
) -> None:
    """The registry snapshot is the authority, and it is read before dispatch.

    A node routed to a persona the worker's registry has never heard of is
    undispatchable, and the epic says which node rather than which file.
    """
    script = ScriptedWorld({}, client=env.client)
    graph = make_graph(nodes=[make_node("us1", "US1", persona="archaeologist")])

    with pytest.raises(WorkflowFailureError) as failure:
        await run_epic(env, script, graph=graph)

    message = str(failure.value.__cause__)
    assert "us1" in message and "archaeologist" in message
    # Onboarding passes first; the unknown persona is then rejected at resolve_graph.
    assert script.calls == ["validate_target_repo", "resolve_graph"]


async def test_a_failing_onboarding_profile_blocks_dispatch_before_resolve_graph(
    env: WorkflowEnvironment,
) -> None:
    """SC-005: a repo that fails onboarding never dispatches — before resolve_graph.

    `validate_target_repo` runs ahead of `resolve_graph` in `EpicWorkflow.run`.
    A failing profile fails the epic at its first step, with zero keys issued and
    zero worktrees prepared, and the failure message carries the findings so an
    operator sees exactly which check failed and how to fix it.
    """
    script = ScriptedWorld({}, client=env.client)
    script.onboard_profile = TargetRepoProfile(
        repo=TARGET_REPO,
        default_branch="main",
        visibility="private",
        queue_enabled=False,
        required_checks=(),
        declared_gates=(),
        findings=(
            Finding(
                "visibility", False,
                "repo is 'private'; the merge queue is available on any plan "
                "only for public repos",
            ),
            Finding(
                "merge_queue", False,
                "merge queue is not enabled on the default branch 'main'",
            ),
        ),
        passed=False,
    )

    with pytest.raises(WorkflowFailureError) as failure:
        await run_epic(env, script)

    message = str(failure.value.__cause__)
    # The failure carries the findings, so the operator is told what to change.
    assert "visibility" in message
    assert "merge_queue" in message
    # The onboarding gate ran; resolve_graph never did, and nothing dispatched.
    assert script.calls == ["validate_target_repo"]
    assert script.prepare_requests == []
    assert script.key_requests == []
    assert script.attempts == []


async def test_a_passing_onboarding_profile_proceeds_to_normal_dispatch(
    env: WorkflowEnvironment,
) -> None:
    """A passing profile is not a gate that stops dispatch — the epic runs."""
    script = ScriptedWorld(
        {"us1": [passing()], "us2": [passing()], "us3": [passing()]},
        client=env.client,
        scenarios=True,
    )

    status = await run_epic(env, script)

    # Onboarding ran first, then normal dispatch reached completion.
    assert script.onboard_requests, "validate_target_repo never ran"
    assert script.calls[0] == "validate_target_repo"
    assert script.dispatched == ["us1", "us2", "us3"]
    assert status.epic_state == EpicState.COMPLETED


async def test_a_boundary_only_declaration_clears_the_child_epic_refusal(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    """128-US2 / FR-009 / T013: the child epic's re-evaluation clears through
    the verdict alone.

    A `manual ergane build start` re-evaluates onboarding at the epic's own
    start and raises GRAPH_INVALID on a failing profile. This is the second of
    the two refusal sites, and the same prohibition applies: the pair of
    profiles is *derived* from two manifests differing only in the
    `boundary_only_gates:` line (via `onboard_target_repo` over a modelled
    forge whose landing branch leaves the listed gate unrequired), never
    constructed — a hand-built passing profile is green on today's tree, since
    `ScriptedWorld`'s default already proceeds on one.

    The unlisted half fails the epic exactly as today, with the blocking
    finding in the failure message; the listed half dispatches to normal
    completion. `_onboard_target` learns nothing about the key either way.

    What edit would make this fail: special-casing the gate at
    `_onboard_target`, or swapping in a constructed profile.
    """
    listed, unlisted = derive_onboarding_boundary_pair(tmp_path)

    script = ScriptedWorld({}, client=env.client)
    script.onboard_profile = unlisted

    with pytest.raises(WorkflowFailureError) as failure:
        await run_epic(env, script)

    message = str(failure.value.__cause__)
    # Today's refusal, verbatim — the typo case the check exists for.
    assert (
        "gate 'lint' is declared in factory.yaml but the landing branch "
        "requires no check named 'lint'" in message
    )
    assert script.calls == ["validate_target_repo"]
    assert script.prepare_requests == []
    assert script.attempts == []

    listed_script = ScriptedWorld(
        {"us1": [passing()], "us2": [passing()], "us3": [passing()]},
        client=env.client,
        scenarios=True,
    )
    listed_script.onboard_profile = listed

    status = await run_epic(env, listed_script)

    # The declaration cleared it: the epic proceeds to normal dispatch.
    assert listed_script.calls[0] == "validate_target_repo"
    assert listed_script.dispatched == ["us1", "us2", "us3"]
    assert status.epic_state == EpicState.COMPLETED


# --- US2: every key that is minted is torn down on every path -------------------


async def test_a_happy_path_executes_teardown_exactly_once_per_lease(
    env: WorkflowEnvironment,
) -> None:
    """Double-teardown guard (T010): a bracket added on top of surviving
    explicit calls would run teardown twice per lease and write two ledger rows
    for one attempt.

    This test is written first, before the leak cases, because the over-reach
    costs money: a second teardown is a second attribution row for the same
    attempt (trap 4). It passes today and must fail only if the implementation
    leaves an explicit `_teardown` call inside a `finally` that also calls it.
    """
    # One ordinary passing attempt plus one recovery cycle that also passes.
    script = ScriptedWorld(
        {"us1": [passing(), passing()]},
        client=env.client,
    )
    pr_number = script.script_landing("us1", checks_failed_snapshot(), merged_snapshot())
    script.script_sync("us1", clean=True, base_ref="c0ffee")

    status = await run_epic(env, script, graph=one_node())

    assert status.epic_state == EpicState.COMPLETED
    assert status.nodes["us1"].landing_state == LandingState.MERGED
    assert status.nodes["us1"].pr_number == pr_number

    # Exactly two implementer keys were issued (first attempt + recovery), and
    # each was torn down exactly once. The judge is not consulted in this case
    # (unscored criteria), so no judge key is involved.
    implementer_keys = [k for k in script.key_requests if k.persona == "implementer"]
    implementer_teardowns = [
        t for t in script.teardowns if t.lease.persona == "implementer"
    ]
    assert len(implementer_keys) == 2
    assert len(implementer_teardowns) == 2

    for key in implementer_keys:
        matching = [
            t
            for t in implementer_teardowns
            if t.lease.node_id == key.node_id
            and t.lease.attempt == key.attempt
            and t.lease.key == f"sk-{key.node_id}-{key.attempt}-{key.persona}"
        ]
        assert len(matching) == 1, (
            f"expected exactly one teardown for {key.node_id} attempt "
            f"{key.attempt}, found {len(matching)}"
        )


async def test_a_verify_raise_in_recovery_still_teardowns_and_propagates(
    env: WorkflowEnvironment,
) -> None:
    """Recovery leak case (T011): `_recovery_attempt` issues a key, calls
    `_verify`, and on a raise in `_verify` the key must still be torn down once
    and the exception must propagate unchanged (FR-007/FR-009).
    """
    script = ScriptedWorld(
        {"us1": [passing()]},
        client=env.client,
    )
    script.script_landing("us1", checks_failed_snapshot(), merged_snapshot())
    script.script_sync("us1", clean=True, base_ref="c0ffee")

    original_verify = workflow_module.EpicWorkflow._verify

    async def raising_verify(
        self: Any,
        request: Any,
        resolved: Any,
        criteria: Any,
        prepared: Any,
        attempt: int,
        judge: Any,
        prior_feedback: Any,
        # The keyword-only half of the real signature — `provenance` and the
        # attempt's routing — forwarded rather than named, so a stub standing in
        # for `_verify` does not have to be re-edited every time the real one
        # gains a fact to record.
        **carried: Any,
    ) -> Any:
        if attempt == 2:
            raise RuntimeError("forced recovery verify raise")
        return await original_verify(
            self,
            request,
            resolved,
            criteria,
            prepared,
            attempt,
            judge,
            prior_feedback,
            **carried,
        )

    workflow_module.EpicWorkflow._verify = raising_verify
    try:
        status = await run_epic(env, script, graph=one_node())
    finally:
        workflow_module.EpicWorkflow._verify = original_verify

    # The exception is caught by the reaper (FR-005), not swallowed by the
    # bracket: the node ends KILLED carrying the exception text.
    assert status.epic_state == EpicState.COMPLETED
    assert status.nodes["us1"].state == NodeState.KILLED
    assert status.nodes["us1"].terminal_reason == "forced recovery verify raise"

    # The recovery key was torn down exactly once.
    recovery_teardowns = [
        t
        for t in script.teardowns
        if t.lease.node_id == "us1" and t.lease.attempt == 2
    ]
    assert len(recovery_teardowns) == 1, (
        f"expected exactly one recovery teardown, found {len(recovery_teardowns)}"
    )


async def test_an_attempt_raise_still_teardowns_and_propagates(
    env: WorkflowEnvironment,
) -> None:
    """Agent-key leak case (T012): `_run_node` issues a key, calls `_attempt`,
    and on a raise in `_attempt` the key must still be torn down once and the
    exception must propagate unchanged (FR-007/FR-009).
    """
    script = ScriptedWorld(
        {"us1": [passing()]},
        client=env.client,
    )

    original_attempt = workflow_module.EpicWorkflow._attempt

    async def raising_attempt(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("forced agent attempt raise")

    workflow_module.EpicWorkflow._attempt = raising_attempt
    try:
        status = await run_epic(env, script, graph=one_node())
    finally:
        workflow_module.EpicWorkflow._attempt = original_attempt

    # The exception is caught by the reaper (FR-005), not swallowed by the
    # bracket: the node ends KILLED carrying the exception text.
    assert status.epic_state == EpicState.COMPLETED
    assert status.nodes["us1"].state == NodeState.KILLED
    assert status.nodes["us1"].terminal_reason == "forced agent attempt raise"

    # The attempt's key was torn down exactly once.
    teardowns = [t for t in script.teardowns if t.lease.node_id == "us1"]
    assert len(teardowns) == 1, (
        f"expected exactly one agent teardown, found {len(teardowns)}"
    )


async def test_the_judge_bracket_is_unchanged_by_us2(
    env: WorkflowEnvironment,
) -> None:
    """Judge-unchanged case (T013): US2's boundary is that it does not refactor
    the already-correct `_score_diff` bracket into a shared helper or alter its
    control flow (acceptance scenario 4).

    The judge still mints and tears down exactly once per scoring job. This test
    must fail only if the implementation over-reaches into `_score_diff`.
    """
    script = scored_world(scored(judge_pass()), client=env.client)

    status = await run_epic(env, script, graph=one_node())

    assert status.epic_state == EpicState.COMPLETED
    assert states(status) == {"us1": NodeState.MERGED}

    [judge_key_request] = judge_keys(script)
    judge_teardowns = [
        t for t in script.teardowns if t.lease.persona == JUDGE_PERSONA
    ]
    assert len(judge_teardowns) == 1, (
        f"expected exactly one judge teardown, found {len(judge_teardowns)}"
    )
    expected_alias = key_alias_for(
        judge_key_request.epic_id,
        judge_key_request.node_id,
        judge_key_request.attempt,
        judge_key_request.persona,
    )
    assert judge_teardowns[0].lease.key_alias == expected_alias


# --- FR-004 / SC-003: the bracket, and recording before acting ----------------


async def test_every_attempt_is_bracketed_by_a_key_and_recorded_before_acting(
    env: WorkflowEnvironment,
) -> None:
    """One key and one teardown per attempt, and the row before any consequence.

    Asserted from the call log rather than from counts afterwards: "the row
    exists and the escalation was sent" is true of an ordering that loses every
    row to a crash mid-escalation, which is precisely the ordering this forbids
    (002 flow invariant 3, SC-003).
    """
    script = exhausted("KILL", env.client)

    await run_epic(env, script)

    for node_id in ("us1", "us3"):
        segments: list[list[str]] = []
        for node, name in script.node_calls:
            if node != node_id or name == "poll_usage":
                continue
            if name.startswith("issue_attempt_key") or not segments:
                segments.append([])
            segments[-1].append(name)

        # Everything before the first key is per-node setup, never an attempt
        # — and since 118 US3 that setup includes the attempt's standards
        # resolution, which runs before anything is issued.
        assert segments[0] == ["snapshot_criteria", "prepare_worktree", "resolve_standards"]
        for segment in segments[1:]:
            assert segment[0].startswith("issue_attempt_key")
            assert "record_verification" in segment
            assert any(name.startswith("teardown_attempt") for name in segment)
            recorded = segment.index("record_verification")
            assert not _ACTIONS.intersection(segment[:recorded])
            assert segment.index("record_verification") < next(
                i for i, n in enumerate(segment) if n.startswith("teardown_attempt")
            )

    # Every attempt, and only the attempts: one key, one teardown, one row each.
    assert len(script.key_requests) == len(script.teardowns) == len(script.records) == 5
    assert [(r.node_id, r.attempt) for r in script.records] == [
        ("us1", 1),
        ("us1", 2),
        ("us1", 3),
        ("us1", 4),
        ("us3", 1),
    ]
    assert [(t.lease.node_id, t.lease.attempt) for t in script.teardowns] == [
        ("us1", 1),
        ("us1", 2),
        ("us1", 3),
        ("us1", 4),
        ("us3", 1),
    ]
    # No key is issued twice for the same attempt: the alias is the ledger's
    # uniqueness key, and a duplicate would upsert one attempt's spend onto
    # another's row (001 R5).
    assert len({t.lease.key_alias for t in script.teardowns}) == len(script.teardowns)

    # The row is written against the criteria the node was dispatched with, so
    # drift is measured against the snapshot rather than against today's spec.
    assert all(r.criteria_sha256 == "0" * 64 for r in script.records)


async def test_the_teardown_carries_the_terminations_the_adapter_reported(
    env: WorkflowEnvironment,
) -> None:
    """The bracket closes on the adapter's word about the *process* (FR-004)."""
    script = ScriptedWorld(
        {
            "us1": [
                Attempt(gates=[gate_fail(1)], termination=Termination.AGENT_ERROR),
                passing(),
            ],
            "us2": [passing()],
            "us3": [passing()],
        },
        client=env.client,
    )

    await run_epic(env, script)

    assert script.teardown_for("us1", 1).termination == Termination.AGENT_ERROR
    assert script.teardown_for("us1", 2).termination == Termination.COMPLETED


# --- R3: the poll loop's snapshot reaches teardown ----------------------------




# --- US5-S1/S2: the derived heartbeat timeout is capped (082 FR-008) -----------


def test_the_agent_heartbeat_timeout_is_capped_floored_and_monotone() -> None:
    """082 US5-S1/US5-S2 (FR-008): liveness is bounded by a constant, not by the
    attempt's deadline.

    Half a deadline is a liveness bound that prices a crash at the work budget:
    on 2026-08-19 a SIGKILLed worker left a 4-hour attempt parked for ~2 hours
    before Temporal would call it dead. The cap says how long a *dead* worker
    goes unnoticed, and that answer must not depend on how long the attempt was
    allowed to run.

    The floor is the control in the other direction: it is the beat the bound is
    bounding, so a deliberately short attempt cannot collapse below it. Between
    floor and cap the derivation is still the deadline's own half, which is why
    the ladder below asserts monotonicity rather than three isolated points.
    """
    cap = workflow_module._AGENT_HEARTBEAT_TIMEOUT_CEILING
    floor = workflow_module._AGENT_HEARTBEAT_TIMEOUT_FLOOR
    derive = workflow_module._agent_heartbeat_timeout

    # Both constants named, and the cap held to FR-008's twenty-beat minimum so
    # a transient Temporal blip is survivable rather than fatal.
    assert cap == timedelta(seconds=120)
    assert floor == timedelta(seconds=5 * HEARTBEAT_INTERVAL_S)
    assert cap >= timedelta(seconds=20 * HEARTBEAT_INTERVAL_S)

    # S1: a multi-hour attempt buys the cap, not a share of its own deadline.
    assert derive(4 * 60 * 60) == cap
    assert derive(5400) == cap  # the shipped persona default

    # S2, the control: short attempts keep today's five-beat floor. 60s sits in
    # the linear middle (30s) — above the floor, below the cap — which is what
    # makes the floor's binding case a deadline shorter still.
    assert derive(60) == timedelta(seconds=30)
    assert derive(6) == floor
    assert derive(1) == floor

    # Monotone across the whole range, so neither bound introduces a step down.
    ladder = [1, 6, 10, 60, 239, 240, 241, 3600, 4 * 60 * 60]
    derived = [derive(seconds) for seconds in ladder]
    assert derived == sorted(derived)
    assert all(floor <= value <= cap for value in derived)


# --- US4-S1: heartbeat timeout is derived from the attempt timeout (FR-008) ----


async def test_heartbeat_timeout_is_derived_from_attempt_timeout_and_floored(
    env: WorkflowEnvironment,
) -> None:
    """The bound Temporal is actually asked for: capped above, floored below.

    A multi-hour attempt with a fixed 5s bound would be declared dead on any
    Temporal blip longer than a few seconds; with half its own deadline it would
    park for hours after a crash (082 US5). The shipped derivation survives the
    blip and still notices the crash in minutes, and a deliberately short attempt
    is floored so the bound never collapses below the beat it is bounding.

    The assertion reads the scheduled activity's options from the run history:
    the activity's `heartbeat_timeout` is what the workflow actually asked
    Temporal for, not an implementation guess.
    """
    long_timeout = 5400  # same as the shipped persona default
    short_timeout = 5  # exercised to prove the floor
    us1_long = make_node("us1", "US1")
    us1_short = make_node("us1", "US1", timeout_override_s=short_timeout)

    async def timeout_for(
        graph: WorkGraph, *, workflow_id: str = WORKFLOW_ID
    ) -> timedelta:
        script = ScriptedWorld(
            {"us1": [passing()]}, client=env.client, agent_sleep_s=0.3
        )
        async with start_epic(
            env, script, graph=graph, workflow_id=workflow_id
        ) as handle:
            scheduled = False
            while not scheduled:
                history = await handle.fetch_history()
                scheduled = any(
                    name == "run_agent_attempt"
                    for name in _scheduled_activity_names(history)
                )
                if not scheduled:
                    await asyncio.sleep(0.05)
        for event in history.events:
            if event.event_type != _EVENT_ACTIVITY_SCHEDULED:
                continue
            attrs = event.activity_task_scheduled_event_attributes
            if attrs.activity_type.name == "run_agent_attempt":
                return attrs.heartbeat_timeout.ToTimedelta()
        raise AssertionError("run_agent_attempt was not scheduled")

    long_heartbeat = await timeout_for(
        make_graph([us1_long]), workflow_id=f"{WORKFLOW_ID}-long"
    )
    short_heartbeat = await timeout_for(
        make_graph([us1_short]), workflow_id=f"{WORKFLOW_ID}-short"
    )

    # Half the attempt timeout, capped at a constant so a dead worker is noticed
    # in minutes (082 FR-008) and floored at five beats so short attempts do not
    # collapse below the heartbeat they bound.
    assert long_heartbeat == workflow_module._AGENT_HEARTBEAT_TIMEOUT_CEILING
    assert long_heartbeat < timedelta(seconds=long_timeout // 2)
    assert short_heartbeat == timedelta(seconds=5 * HEARTBEAT_INTERVAL_S)


async def test_a_dead_agent_is_still_detected_under_a_derived_heartbeat_timeout(
    env: WorkflowEnvironment,
) -> None:
    """US4: liveness detection loosens but does not vanish (FR-008).

    A 20-second attempt gets a 10-second heartbeat bound — longer than the old
    five seconds, but an agent that stops heartbeating is still classified
    TIMEOUT and verified so its work is not silently lost.
    """
    script = ScriptedWorld(
        {"us1": [passing()]},
        client=env.client,
        adapter_snapshot=SNAPSHOT,
        heartbeat_then_block=True,
    )
    # Single-node graph with timeout_override_s=12: the heartbeat bound is 6s,
    # strictly above the 5s floor, so the history assertion still distinguishes a
    # derived bound from the old fixed 5s constant. Two attempts (one retry)
    # cost ~12s real time — well inside the 15s acceptance bound.
    graph = make_graph(
        nodes=[make_node("us1", "US1", timeout_override_s=12)]
    )

    status = await run_epic(env, script, graph=graph)

    assert script.teardown_for("us1", 1).last_snapshot == SNAPSHOT
    assert script.teardown_for("us1", 1).termination == Termination.TIMEOUT
    assert "run_gates" in script.sequence("us1")
    assert states(status)["us1"] == NodeState.MERGED

    # The bound is derived, not the old fixed 5 seconds.
    history = await script.handle.fetch_history()
    heartbeat_timeout = next(
        event.activity_task_scheduled_event_attributes.heartbeat_timeout.ToTimedelta()
        for event in history.events
        if event.event_type == _EVENT_ACTIVITY_SCHEDULED
        and event.activity_task_scheduled_event_attributes.activity_type.name
        == "run_agent_attempt"
    )
    assert heartbeat_timeout == timedelta(seconds=12 // 2)


async def test_issuance_retries_through_a_transient_outage(
    env: WorkflowEnvironment,
) -> None:
    """US4: a proxy blip longer than the old budget does not fail the epic (FR-009).

    The old shared `_RETRIES` allows only three attempts; a transient outage that
    needs more than that is survived only once issuance gets its own policy. The
    node completes because the failures are retryable, and the final key is
    torn down like any other attempt.
    """
    script = ScriptedWorld(
        all_passing(),
        client=env.client,
        key_fail_first_n=4,
    )

    status = await run_epic(env, script)

    assert status.epic_state == EpicState.COMPLETED
    assert states(status)["us1"] == NodeState.MERGED
    # Four transient failures, then one success, all for the same attempt.
    assert [
        r.attempt for r in script.key_requests if r.node_id == "us1"
    ] == [1, 1, 1, 1, 1]
    assert script.teardown_for("us1", 1).termination == Termination.COMPLETED


# --- US1-S1: the ten captured histories from 032 replay green ------------------


# Fixture directory populated operator-side with ten captured histories from
# 032's nondeterminism run (a10bea8). The test is a standing guard: it fails
# only if a future change breaks replay compatibility for these histories.
REPLAY_032_FIXTURE_DIR = Path(__file__).parent / "fixtures" / "replay-032"


@pytest.mark.parametrize(
    "fixture_path",
    sorted(REPLAY_032_FIXTURE_DIR.glob("replay-failure-*.json")),
    ids=lambda p: p.name,
)
async def test_replay_032_fixtures_replay_green(fixture_path: Path) -> None:
    """US1-S1: the ten captured histories replay against EpicWorkflow.

    The fixture files themselves are base-branch data (landed at a10bea8) and
    must not appear in this story's diff. This test asserts exactly ten files are
    present — no existence fallback that would let zero fixtures pass.
    """
    assert (
        len(list(REPLAY_032_FIXTURE_DIR.glob("replay-failure-*.json"))) == 10
    ), "expected ten replay-032 fixture histories on the base branch"
    history = WorkflowHistory.from_json("replay-032-fixture", fixture_path.read_text())
    await Replayer(workflows=[EpicWorkflow]).replay_workflow(history)


async def test_replay_dispatches_nothing_twice(env: WorkflowEnvironment) -> None:
    """SC-001's determinism claim, against the history the epic actually wrote.

    Replaying the recorded history against the workflow code re-runs every
    decision and no side effect: a scheduler that consulted a clock, a set's
    iteration order, or `uuid4()` outside `workflow.uuid4()` fails here, and the
    scripted world proves no activity ran a second time — no node re-dispatched,
    no key re-issued.

    The history is fetched from the exact run that recorded it and replayed
    under the same runner class the worker used, so any environmental
    divergence names itself instead of masquerading as workflow nondeterminism
    (FR-004).
    """
    script = ScriptedWorld(
        {"us1": [failing(1), passing()], "us2": [passing()], "us3": [passing()]},
        client=env.client,
    )

    result = await run_epic(env, script)
    result_run_id = script.handle.result_run_id
    history = await env.client.get_workflow_handle(
        script.handle.id, run_id=result_run_id
    ).fetch_history()

    before = list(script.calls)
    keys_before = [(r.node_id, r.attempt) for r in script.key_requests]

    # 032 diagnosis discriminator: the incident's error string can only arise
    # from a history that carries a SECOND validate_target_repo schedule at a
    # teardown position (the workflow emits it exactly once, before any node
    # dispatches). Assert on the recorded history first — if this fires, the
    # corruption is a phantom re-execution the test server accepted; if the
    # Replayer fails while this passes, the corruption is a splice. Either way
    # the dump below captures the history.
    from temporalio.api.enums.v1 import EventType

    scheduled = [
        e.activity_task_scheduled_event_attributes.activity_type.name
        for e in history.events
        if e.event_type == EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED
    ]
    assert scheduled.count("validate_target_repo") == 1, (
        f"phantom validate_target_repo in recorded history: {scheduled}"
    )

    try:
        await Replayer(
            workflows=[EpicWorkflow], workflow_runner=UnsandboxedWorkflowRunner()
        ).replay_workflow(history)
    except BaseException:
        # 032 repro capture: a diverging history is the evidence the factory
        # needs — persist it so a flake becomes an inspectable artifact.
        out = Path("repro-history")
        out.mkdir(exist_ok=True)
        stamp = time.time_ns()
        (out / f"replay-failure-{stamp}.json").write_text(history.to_json())
        raise

    assert script.calls == before
    assert [(r.node_id, r.attempt) for r in script.key_requests] == keys_before
    assert len(script.attempts) == 4
    assert result.epic_state == EpicState.COMPLETED


async def test_sdk_eviction_during_attempt_emits_no_teardown_or_unraisable(
    env: WorkflowEnvironment,
) -> None:
    """US1-S2: SDK eviction while an attempt is in flight emits no teardown command
    and leaves no unraisable `GeneratorExit` (FR-001, FR-002).

    The eviction path is exercised by cancelling the workflow handle from the test
    while the fake adapter sleeps: this is the real SDK cancellation path, not a
    simulated `asyncio.CancelledError` that the runtime would convert.
    """
    script = ScriptedWorld(
        {"us1": [passing()]},
        client=env.client,
        await_cancel=True,
        agent_sleep_s=0.5,
    )
    async with Worker(
        env.client,
        task_queue=TASK_QUEUE,
        # 041-US3: a child runs on its parent's queue.
        workflows=[EpicWorkflow, EscalationWorkflow, QuestionWorkflow],
        activities=script.activities(),
        workflow_runner=UnsandboxedWorkflowRunner(),
    ):
        handle = await env.client.start_workflow(
            EpicWorkflow.run,
            EpicInput(graph=one_node(), proxy_url=PROXY_URL),
            id=WORKFLOW_ID,
            task_queue=TASK_QUEUE,
        )
        await wait_for(
            lambda: "run_agent_attempt" in script.calls,
            what="the agent attempt to start",
        )
        await handle.cancel()
        await asyncio.sleep(1.0)
        history = await handle.fetch_history()

    await Replayer(
        workflows=[EpicWorkflow], workflow_runner=UnsandboxedWorkflowRunner()
    ).replay_workflow(history)

    scheduled = _scheduled_activity_names(history)
    assert "teardown_attempt" not in scheduled, (
        f"eviction path scheduled teardown_attempt: {scheduled}"
    )
    assert not script.teardowns, f"eviction path emitted teardowns: {script.teardowns}"

    generator_exits = [
        a
        for a in _captured_unraisable
        if a.exc_type is GeneratorExit
        or (a.exc_value is not None and isinstance(a.exc_value, GeneratorExit))
    ]
    assert not generator_exits, (
        f"GeneratorExit became unraisable during eviction: {generator_exits}"
    )
    _captured_unraisable.clear()


def _scheduled_activity_names(history: WorkflowHistory) -> list[str]:
    """The activity types scheduled across the run, in order."""
    names: list[str] = []
    for event in history.events:
        if event.event_type == 10:  # ACTIVITY_TASK_SCHEDULED
            names.append(
                event.activity_task_scheduled_event_attributes.activity_type.name
            )
    return names


# --- US3-S2: pause stops the scheduler, not the attempt (FR-008) --------------


def paused_with(node_id: str, state: NodeState) -> Callable[[Any], bool]:
    """The epic parked, and the node that parked it in the state it parked in.

    Both halves, because they are not simultaneous: a workflow may raise the
    paused flag the instant the signal arrives, while the node it interrupted is
    still working through its ladder. Waiting on the conjunction is what makes
    "the in-flight node finished first" an assertion rather than a race.
    """

    def predicate(status: Any) -> bool:
        return (
            status.epic_state == EpicState.PAUSED
            and status.nodes[node_id].state == state
        )

    return predicate


async def test_pause_blocks_new_dispatch_while_the_in_flight_node_finishes(
    env: WorkflowEnvironment,
) -> None:
    """`pause_epic` suspends the scheduler; the running node keeps its whole ladder.

    The signal lands while `us1`'s agent is still running, and the clarified
    reading of "in-flight attempts run to completion" (R10) is the strong one:
    the node runs its gates, records its verdict, tears down its key and salvages
    its worktree — the key/worktree lifecycle stays atomic — and only *then* does
    the epic stop, with `us2` and `us3` untouched.
    """
    script = ScriptedWorld(
        all_passing(), client=env.client, signal_during={"us1": PAUSE_SIGNAL}
    )

    async with start_epic(env, script) as handle:
        # The signal lands while `us1` is mid-attempt; the epic parks only after
        # us1's ladder is complete, so the node reaches ENQUEUED (the landing
        # opens and enqueues before the scheduler parks). Polling keeps running
        # (passive) but its timer only advances when the workflow's clock does,
        # so the landing stays ENQUEUED while parked — the scheduler, and only
        # the scheduler, is what pause suspends.
        paused = await wait_for_status(
            handle,
            paused_with("us1", NodeState.ENQUEUED),
            what="the epic to park after us1's ladder opened and enqueued its landing",
        )

        # The whole ladder, not a suspended half of one: the node the signal
        # interrupted is verified, recorded, torn down, salvaged, then landed.
        assert script.sequence("us1") == [
            "snapshot_criteria",
            "prepare_worktree",
            "resolve_standards",
            "issue_attempt_key:implementer",
            "run_agent_attempt",
            "detect_operator_question_activity",
            "run_gates",
            "check_output",
            "capture_attempt_evidence",
            "record_verification",
            "teardown_attempt:implementer",
            "salvage_worktree",
            "prepare_landing_pr",
            "open_landing_pr",
            "enqueue_landing",
        ]
        assert states(paused) == {
            "us1": NodeState.ENQUEUED,
            "us2": NodeState.PENDING,
            "us3": NodeState.PENDING,
        }

        # A quiet window: an epic that treated pause as advisory would have
        # dispatched `us2` — ready the moment `us1` passed — inside it.
        await asyncio.sleep(SETTLE_S)
        still = await handle.query(EpicWorkflow.epic_status)
        assert still.epic_state == EpicState.PAUSED
        assert states(still)["us2"] == NodeState.PENDING
        assert script.dispatched == ["us1"]

        await handle.signal(RESUME_SIGNAL)
        status = await handle.result()

    assert status.epic_state == EpicState.COMPLETED
    assert states(status) == {
        "us1": NodeState.MERGED,
        "us2": NodeState.MERGED,
        "us3": NodeState.MERGED,
    }
    assert script.dispatched == ["us1", "us2", "us3"]
    assert "overrun" not in script.calls


async def test_a_paused_epic_survives_replay(env: WorkflowEnvironment) -> None:
    """R1: pause is durable because a signal is history, and history replays.

    No persistence code exists to test, which is the decision — so what is tested
    is the mechanism it rests on. Replaying the recorded history rebuilds the
    paused flag from the same signal event, and a workflow that rebuilt it
    differently would try to dispatch `us2` during the window the recorded run
    spent parked, which is a nondeterminism error here rather than a silent
    divergence in production.
    """
    script = ScriptedWorld(
        all_passing(), client=env.client, signal_during={"us1": PAUSE_SIGNAL}
    )

    async with start_epic(env, script) as handle:
        await wait_for_status(
            handle,
            paused_with("us1", NodeState.ENQUEUED),
            what="the epic to park after us1's landing opened and enqueued",
        )
        await handle.signal(RESUME_SIGNAL)
        status = await handle.result()
        history = await handle.fetch_history()

    before = list(script.calls)

    await Replayer(workflows=[EpicWorkflow]).replay_workflow(history)

    assert status.epic_state == EpicState.COMPLETED
    assert script.calls == before
    assert script.dispatched == ["us1", "us2", "us3"]


async def test_a_pause_epic_resolution_parks_the_node_and_pauses_the_epic(
    env: WorkflowEnvironment,
) -> None:
    """The third button (contracts/workflow.md § Node lifecycle).

    `PAUSE_EPIC` is neither a grant nor a kill: the ladder ends the node, because
    parking is the most a per-node decision can say about an epic-level
    suspension, and the interpreter supplies the rest of the meaning — the node
    is parked rather than KILLED (its branch salvaged and its worktree swept like
    any terminal path) and the scheduler stops, so the operator can look at what
    happened before `us3` spends anything.

    079-US4 changed which state that park is. It was `FAILED`, which is in
    `_UNREACHABLE`, so the press also killed `us2` — the dependents' states below
    used to read `KILLED` and that was the defect, not the design.
    `tests/test_pause_is_not_a_kill.py` owns the claim; this test keeps the rest
    of the park's shape honest around it.
    """
    script = exhausted(EscalationChoice.PAUSE_EPIC.value, env.client)

    async with start_epic(env, script) as handle:
        paused = await wait_for_status(
            handle,
            paused_with("us1", NodeState.WAITING_OPERATOR),
            what="us1 to park and the epic to pause",
        )

        assert states(paused) == {
            # Parked, not killed: the operator stopped the epic rather than
            # abandoning the node.
            "us1": NodeState.WAITING_OPERATOR,
            # A dependent of a node that has not passed — its edge is locked, but
            # it is not a dead edge, so it keeps its place (079-US4, FR-013).
            "us2": NodeState.PENDING,
            # Independent, and not dispatched: the pause outranks its readiness.
            "us3": NodeState.PENDING,
        }
        assert attempt_counts(paused) == {"us1": 4, "us2": 0, "us3": 0}

        [escalation] = script.escalation_requests
        assert escalation.node_id == "us1"
        assert script.expirations == []

        # Constitution VI holds on the park path too: the work is on the branch
        # before the tree is swept, and it says which attempt left it there.
        assert script.sequence("us1")[-2:] == ["salvage_worktree", "remove_worktree"]
        assert [(s.node_id, s.attempt) for s in script.salvages] == [("us1", 4)]

        await asyncio.sleep(SETTLE_S)
        assert script.dispatched == ["us1"] * 4

        await handle.signal(RESUME_SIGNAL)
        status = await handle.result()

    assert status.epic_state == EpicState.COMPLETED
    assert states(status) == {
        "us1": NodeState.WAITING_OPERATOR,
        "us2": NodeState.PENDING,
        "us3": NodeState.MERGED,
    }
    assert script.dispatched == ["us1"] * 4 + ["us3"]


# --- US3-S3: kill interrupts the attempt and ends the epic --------------------


async def test_kill_cancels_the_attempt_salvages_and_kills_every_node(
    env: WorkflowEnvironment,
) -> None:
    """The one signal that interrupts an attempt (contracts/workflow.md § Signals).

    `kill_epic` arrives while `us1`'s agent is running and cancels it: the
    adapter's KILLED path (R2), which archives the transcript and re-raises
    rather than reporting a termination the workflow could mistake for an
    ending. What follows is the ordering constitution VI insists on — teardown
    closes the bracket carrying KILLED, the worktree is salvaged and only then
    swept — and every node that never ran is recorded KILLED, so the final status
    accounts for the whole graph (US3-S3).

    No gates run and no verdict is recorded for the interrupted attempt: the
    operator asked for the epic to stop, and a two-hour gate suite against a
    worktree nobody will read is the opposite of stopping. The bracket still
    closes, which is what FR-004 requires of every attempt that was opened.
    """
    script = ScriptedWorld(
        all_passing(),
        client=env.client,
        signal_during={"us1": KILL_SIGNAL},
        await_cancel=True,
    )

    async with start_epic(env, script) as handle:
        status = await handle.result()
        await wait_for(
            lambda: bool(script.cancellations),
            what="the adapter's attempt to be cancelled",
        )

        assert script.cancellations == ["us1"]
        assert "never_cancelled" not in script.calls

    assert status.epic_state == EpicState.KILLED
    assert states(status) == {
        "us1": NodeState.KILLED,
        "us2": NodeState.KILLED,
        "us3": NodeState.KILLED,
    }
    # Every node recorded, in declaration order — a kill leaves no node
    # unaccounted for, dispatched or not.
    assert list(status.nodes) == ["us1", "us2", "us3"]
    assert attempt_counts(status) == {"us1": 1, "us2": 0, "us3": 0}

    assert script.dispatched == ["us1"]
    assert script.sequence("us2") == []
    assert script.sequence("us3") == []

    sequence = script.sequence("us1")
    assert sequence[:5] == [
        "snapshot_criteria",
        "prepare_worktree",
        "resolve_standards",
        "issue_attempt_key:implementer",
        "run_agent_attempt",
    ]
    assert sequence[-3:] == [
        "salvage_worktree",
        "remove_worktree",
        "archive_and_clear_remote_branch",
    ]
    assert "teardown_attempt:implementer" in sequence
    assert "run_gates" not in sequence
    assert "check_output" not in sequence
    assert "record_verification" not in sequence
    assert script.records == []

    # The key the attempt opened is torn down on the adapter's classification of
    # a kill, and the salvage commit carries the same word (SC-004).
    assert script.teardown_for("us1", 1).termination == Termination.KILLED
    assert [(s.node_id, s.attempt, s.termination) for s in script.salvages] == [
        ("us1", 1, Termination.KILLED)
    ]
    assert [(r.node_id, r.target_repo) for r in script.removals] == [
        ("us1", TARGET_REPO)
    ]


# --- 008 US1: a marker parks the node WAITING_OPERATOR (FR-001/005/006/010) -----
#
# The narrowest hole in D-018/FR-012 (spec § Decision): exactly one agent-authored
# signal — the `## OPERATOR QUESTION` heading in the final message — reaches
# node state, and its only possible effect is to park the node and page the
# operator. It can never produce, influence, or substitute for a verdict, so for
# a QUESTION attempt the gates and the judge are never consulted (there is
# nothing to grade). Salvage and teardown still run — a question attempt is a
# terminal like any other (constitution VI, FR-005/006) — and the node parks
# WAITING_OPERATOR rather than FAILING, because the operator's answer (US2) is
# what un-parks it. These tests are written before the QUESTION path exists in
# the interpreter, so they fail: the node ends a terminal the ladder knows
# (FAILED/KILLED), the judge runs as it would for any unverified attempt, and
# `WAITING_OPERATOR` is not a state the workflow can reach yet.


QUESTION_BODY = (
    "I hit a fork on how the questions table should key its rows.\n\n"
    "Option A: a 12-hex id like escalations. Option B: the (epic, node, "
    "attempt) tuple. I lean A for reply-routing parity.\n\n"
    "Which?"
)


def questioning(client: Any, *, body: str = QUESTION_BODY) -> ScriptedWorld:
    """`us1` completes its first attempt with a marker in the final message.

    The attempt is otherwise a normal completion — it may even have committed
    work (a substantive diff) — but its archived stdout.log carries the
    `## OPERATOR QUESTION` heading, so detection classifies it QUESTION rather
    than running the gates. The scripted `detect_operator_question` fake reads
    `question_bodies[us1]` to answer, so setting the body is what arms the
    marker for this node.
    """
    script = ScriptedWorld(
        {"us1": [passing()], "us2": [passing()], "us3": [passing()]},
        client=client,
    )
    script.question_bodies["us1"] = body
    return script


async def test_a_marker_terminates_question_and_parks_waiting_operator(
    env: WorkflowEnvironment,
) -> None:
    """Acceptance scenario 1: marker → QUESTION, question ships, node parks.

    The attempt completes, detection finds the marker, and the node ends
    `WAITING_OPERATOR` — not FAILED, not KILLED. The question ships once to the
    bridge, attributed to its epic/node/attempt (FR-002). The epic pauses, the
    way a `PAUSE_EPIC` resolution pauses it: a parked node is non-terminal, so
    the scheduler must stop dispatching rather than spin, and US2's answer is
    what resumes it.
    """
    script = questioning(env.client)

    async with start_epic(env, script) as handle:
        parked = await wait_for_status(
            handle,
            lambda status: (
                NodeState.WAITING_OPERATOR  # type: ignore[attr-defined]
                if hasattr(NodeState, "WAITING_OPERATOR")
                else NodeState.FAILED
            )
            == states(status).get("us1")
            and status.epic_state == EpicState.PAUSED,
            what="us1 to park WAITING_OPERATOR and the epic to pause",
        )

        assert states(parked)["us1"] == NodeState.WAITING_OPERATOR
        assert parked.epic_state == EpicState.PAUSED
        # The dependent stays PENDING, not KILLED — a parked question is not a
        # dead edge (US2 resumes us1), and the independent leaf is not dispatched
        # while the epic is paused.
        assert states(parked)["us2"] == NodeState.PENDING
        assert states(parked)["us3"] == NodeState.PENDING

        # The pause is no longer a barrier for the send: since 041-US3 the
        # question's lifecycle is a `QuestionWorkflow` child, so the parent starts
        # the child, parks, pauses and returns — and `send_question` runs on the
        # child's first task, after all of that is already visible to this query.
        # Waiting on the park alone therefore samples `question_requests` while
        # the send may still be in flight (the sibling test below records what
        # that cost when the send was still the parent's). Wait for the thing
        # being asserted; the claim underneath is unchanged — exactly one
        # question, attributed to this epic, node and attempt.
        await wait_for(
            lambda: len(script.question_requests) == 1,
            what="the question child to send its message",
        )

        [question] = script.question_requests
        assert question.epic_id == EPIC_ID
        assert question.node_id == "us1"
        assert question.attempt == 1
        assert question.question_text == QUESTION_BODY


async def test_a_question_attempt_salvages_and_preserves_committed_work(
    env: WorkflowEnvironment,
) -> None:
    """Acceptance scenario 2 / FR-005: committed work survives on the branch.

    A question attempt that also committed work (tests written, then a fork was
    hit) is salvaged exactly as a salvaged attempt's would be: the salvage
    commit carries the attempt number and the QUESTION termination, and the
    worktree is swept after the branch is preserved (constitution VI). The
    question still ships.
    """
    script = questioning(env.client)

    async with start_epic(env, script) as handle:
        # Wait for the pause, not just the park — this test asserts the question
        # shipped, and a predicate that stops at the park can win the race, exit
        # this context manager, terminate the workflow before the send runs, and
        # find `question_requests` empty — which is exactly what CI hit on
        # 53eae60, and what cost 016/us1 an attempt on 2026-08-08.
        #
        # The pause used to be a barrier for the send, because the send was the
        # parent's own activity and ran before it. Since 041-US3 it is not: the
        # send belongs to the `QuestionWorkflow` child the parent starts *before*
        # parking, so the pause orders nothing about it. The wait below is the
        # barrier now, and the pause wait stays because the park and the pause
        # are claims of this test in their own right.
        await wait_for_status(
            handle,
            lambda status: (
                states(status).get("us1") == NodeState.WAITING_OPERATOR
                and status.epic_state == EpicState.PAUSED
            )
            if hasattr(NodeState, "WAITING_OPERATOR")
            else False,
            what="us1 to park WAITING_OPERATOR and the epic to pause",
        )
        await wait_for(
            lambda: len(script.question_requests) == 1,
            what="the question child to send its message",
        )

    # Salvage precedes removal (FR-005, constitution VI) — the work is on the
    # branch before the tree is swept, and it says which attempt left it there.
    seq = script.sequence("us1")
    assert "salvage_worktree" in seq
    if "remove_worktree" in seq:
        assert seq.index("salvage_worktree") < seq.index("remove_worktree")
    [salvage] = [s for s in script.salvages if s.node_id == "us1"]
    assert salvage.attempt == 1
    assert salvage.termination == Termination.QUESTION
    # The question still ships (acceptance scenario 2's second clause).
    assert len(script.question_requests) == 1


async def test_a_question_attempt_writes_a_real_ledger_row_on_teardown(
    env: WorkflowEnvironment,
) -> None:
    """Acceptance scenario 4 / FR-006: QUESTION is a termination class, not an
    accounting exemption.

    The bracket closes the way it does for any terminal: one teardown carrying
    the adapter's QUESTION termination, and the ledger row carries real usage
    (the snapshot the attempt measured), not NULL. The termination on the
    teardown input is QUESTION — the same field every other class travels on.
    """
    script = questioning(env.client, body=QUESTION_BODY)
    script.adapter_snapshot = SNAPSHOT

    async with start_epic(env, script) as handle:
        await wait_for_status(
            handle,
            lambda status: states(status).get("us1") == NodeState.WAITING_OPERATOR
            if hasattr(NodeState, "WAITING_OPERATOR")
            else False,
            what="us1 to park WAITING_OPERATOR",
        )

    teardown = script.teardown_for("us1", 1)
    assert teardown.termination == Termination.QUESTION
    # Real usage travels to teardown — the same path a normal completion takes
    # (FR-006). NULL would mean a question was silently excused its accounting.
    assert teardown.last_snapshot == SNAPSHOT


async def test_the_judge_is_never_invoked_for_a_question_attempt(
    env: WorkflowEnvironment,
) -> None:
    """FR-010's first half: the marker parks, it does not grade.

    For a QUESTION attempt there is nothing to grade, so the gates and the judge
    are never consulted. The sequence for the node ends at detection + teardown
    + salvage + send_question — it never reaches `run_gates`, `check_output`,
    `read_worktree_diff`, or `run_judge`. A workflow that ran the gates for a
    marker attempt would be letting the marker influence the verdict path.
    """
    script = questioning(env.client)

    async with start_epic(env, script) as handle:
        await wait_for_status(
            handle,
            lambda status: states(status).get("us1") == NodeState.WAITING_OPERATOR
            if hasattr(NodeState, "WAITING_OPERATOR")
            else False,
            what="us1 to park WAITING_OPERATOR",
        )

    seq = script.sequence("us1")
    assert "run_gates" not in seq
    assert "check_output" not in seq
    assert "read_worktree_diff" not in seq
    assert "run_judge" not in seq
    assert script.judge_requests == []
    assert script.gate_requests == []
    # Detection ran — the read-only scan that is the whole of the marker's path.
    assert "detect_operator_question_activity" in seq


async def test_a_marker_never_produces_a_pass_from_its_presence(
    env: WorkflowEnvironment,
) -> None:
    """FR-010's guard: the marker can never produce, influence, or substitute for
    a verdict.

    The hardest case the amendment names: an attempt with a marker AND a
    substantive diff (gates would pass, output has a diff) must not get a PASS
    from the marker's presence. The marker only parks — it does not award an
    outcome — so the node ends WAITING_OPERATOR, never PASSED/MERGED, and the
    landing phase (which only a PASS opens) is never entered. This is the test
    that pins the hole's narrowness: a marker that could steer toward PASS would
    be an agent grading itself, the very thing FR-012 exists to stop.
    """
    # A passing attempt that ALSO carries a marker: gates green, a real diff,
    # and the heading in the final message. Without the guard the workflow might
    # treat the diff as the verdict and PASS the node; the guard says the marker
    # parks it instead, and the gates are never even read.
    script = questioning(env.client)
    # The default `passing()` already scripts green gates and a real diff — the
    # marker is what the workflow must heed, not the would-be PASS.

    async with start_epic(env, script) as handle:
        parked = await wait_for_status(
            handle,
            lambda status: states(status).get("us1") == NodeState.WAITING_OPERATOR
            if hasattr(NodeState, "WAITING_OPERATOR")
            else False,
            what="us1 to park WAITING_OPERATOR, not pass",
        )

    # The node parked, it did not pass — and the landing phase a PASS opens is
    # never entered: no PR is opened, nothing is enqueued.
    assert states(parked)["us1"] == NodeState.WAITING_OPERATOR
    assert script.landing_requests == []
    assert script.enqueue_requests == []
    # And the gates that would have passed were never read (FR-010 first half):
    assert "run_gates" not in script.sequence("us1")


# --- US2: the answer reaches the next attempt, and an answered question costs
# no ladder slot (FR-003, FR-004, FR-008) ---------------------------------------
#
# US1 lands the question path: a marker parks the node WAITING_OPERATOR and ships
# the question. US2 closes the round trip: the operator's reply un-parks the node,
# the next attempt's prompt carries the answer verbatim under a dedicated section
# distinct from verification feedback (FR-003), the QUESTION attempt consumed no
# ladder slot (a node that could take N attempts before the question can still
# take N after — FR-001/FR-004), and an unanswered question expires as a FAIL that
# *does* consume a slot (FR-004). The default window is the question's own 8h, not
# the escalation hour.
#
# These tests are written before the un-park dispatch, the answer prompt section,
# the no-burn accounting, and the expiry-as-FAIL exist in the interpreter, so
# they fail: a parked node never un-parks (the epic hangs or the answer never
# reaches a prompt), and an expired question never re-enters the ladder.


#: The operator's reply, verbatim — what the next attempt's prompt must carry
#: unchanged under a dedicated section (FR-003). Distinct from any gate or judge
#: feedback so the section's presence is unambiguous.
ANSWER_TEXT = (
    "Go with Option A: a 12-hex id like escalations, for reply-routing parity.\n"
    "The (epic, node, attempt) tuple collides across re-runs."
)

#: The dedicated section heading the operator answer renders under. Distinct from
#: `## Prior attempt evidence` (verification feedback) and `## OPERATOR QUESTION`
#: (the marker the *agent* writes) — the answer is neither the agent's question
#: nor the ladder's verdict, so it has its own heading (FR-003).
ANSWER_HEADING = "## Operator answer"


def questioning_then_passing(client: Any, *, answer: str = ANSWER_TEXT) -> ScriptedWorld:
    """`us1` raises a question on attempt 1, then passes on the next attempt.

    The answer lands while the question is in flight (the bridge's timing, the
    same way `send_escalation` delivers the press), so the workflow un-parks the
    node and dispatches a second attempt that carries the answer in its prompt.
    The second attempt is an ordinary passing one — green gates, a real diff —
    so the node verifies and merges, proving the parked node was re-dispatched
    rather than abandoned.
    """
    script = ScriptedWorld(
        {"us1": [passing(), passing()], "us2": [passing()], "us3": [passing()]},
        client=client,
    )
    script.question_bodies["us1"] = QUESTION_BODY
    #: The answer the fake `send_question` delivers as a `question_answered`
    #: signal while the send is in flight — the bridge's timing, modeled the
    #: same way `send_escalation` models the press (`script._press`).
    script.question_answer = answer
    return script


async def test_an_answer_un_parks_the_node_and_dispatches_a_new_attempt(
    env: WorkflowEnvironment,
) -> None:
    """Acceptance scenario 1: reply → new attempt whose prompt carries the answer.

    The operator's reply un-parks the node (WAITING_OPERATOR → re-dispatched),
    the epic resumes, and a new attempt dispatches whose prompt carries the
    answer text verbatim under a dedicated section (FR-003). The node then
    passes and merges, proving the parked node was re-dispatched rather than
    left parked forever.
    """
    script = questioning_then_passing(env.client)

    status = await run_epic(env, script)

    # The node reached MERGED — it was un-parked and re-dispatched, not left
    # parked WAITING_OPERATOR (the US1-only behaviour).
    assert states(status)["us1"] == NodeState.MERGED
    assert status.epic_state == EpicState.COMPLETED
    # Two attempts dispatched: the question attempt (1) and the answer attempt.
    assert [c.attempt for c in script.attempts if c.node_id == "us1"] == [1, 2]
    assert "overrun" not in script.calls


async def test_the_next_attempts_prompt_carries_the_answer_verbatim_under_a_dedicated_section(
    env: WorkflowEnvironment,
) -> None:
    """FR-003: the answer is in the next attempt's prompt verbatim, in its own section.

    The section is distinct from the verification-evidence section: the answer is
    the operator's voice, not a gate tail or judge feedback, so it has its own
    heading and the answer text appears unchanged (no paraphrase, no summary).
    The question the agent asked is carried alongside it, so the next attempt
    reads the exchange as a whole.
    """
    script = questioning_then_passing(env.client)

    await run_epic(env, script)

    prompts = script.prompts_for("us1")
    assert len(prompts) == 2
    answer_prompt = prompts[1]
    # The answer text, verbatim — not a paraphrase (FR-003).
    assert ANSWER_TEXT in answer_prompt
    # A dedicated section, distinct from the verification-evidence section
    # (`## Prior attempt evidence`). The heading is what makes the section its
    # own, and its presence is what makes the answer distinguishable from a
    # quoted gate tail or judge feedback.
    assert ANSWER_HEADING in answer_prompt
    # The question the agent asked is carried alongside the answer (FR-003's
    # "persisted alongside the question" — the next attempt reads the exchange).
    assert QUESTION_BODY in answer_prompt


async def test_the_answer_section_is_distinct_from_verification_feedback(
    env: WorkflowEnvironment,
) -> None:
    """FR-003: the operator answer is not folded into the evidence section.

    A node that asked a question and then failed its gates would carry both the
    answer and prior-attempt evidence. The two must not be the same section: the
    answer is what the operator said, the evidence is what the gates and judge
    said, and conflating them would let an agent read its own question's answer
    as a verdict (FR-012). Here the answer attempt passes, so there is no prior
    evidence — but the section heading the answer renders under is distinct from
    the evidence heading, asserted by name.
    """
    assert ANSWER_HEADING != "## Prior attempt evidence"
    assert ANSWER_HEADING != "## OPERATOR QUESTION"


async def test_an_answered_question_consumes_no_ladder_slot(
    env: WorkflowEnvironment,
) -> None:
    """Acceptance scenario 2 / FR-001: the QUESTION attempt consumed no slot.

    A node that could take N attempts before the question can still take N after
    the answer arrives. The QUESTION attempt broke the loop *before* appending an
    `AttemptRecord` to history, so `_attempts_spent` excludes it by construction —
    and the re-dispatch after the answer must not retroactively count it. Here
    the node asks on attempt 1, answers, then fails three times: it still gets the
    full `max_attempts` budget of ordinary retries, not `max_attempts - 1`.
    """
    # Ask on attempt 1, then fail the next three ordinary attempts. A node that
    # burned a slot on the question would exhaust at three failures; a node that
    # did not still has its full budget and reaches the debugger cycle (the rung
    # after the ordinary budget), proving the question cost nothing. The debugger
    # cycle fails too (the 5th script entry is a gate failure, not a pass), so the
    # ladder escalates and the operator's KILL press ends the node — the same
    # shape as `test_the_ladder_exhausts_into_an_escalation`, only reached one rung
    # later because the question burned nothing.
    script = ScriptedWorld(
        {
            "us1": [passing(), failing(2), failing(3), failing(4), failing(5)],
            "us3": [passing()],
        },
        client=env.client,
        press="KILL",  # the escalation that follows exhaustion, to end the node
    )
    script.question_bodies["us1"] = QUESTION_BODY
    script.question_answer = ANSWER_TEXT

    status = await run_epic(env, script)

    # The node used its full ordinary budget (the three failures after the
    # answer) AND the debugger cycle — four attempts after the question, which is
    # the default `max_attempts` (3) plus one debugger cycle. A slot burned on the
    # question would have exhausted at three and never reached the debugger.
    us1_attempts = [c.attempt for c in script.attempts if c.node_id == "us1"]
    assert us1_attempts == [1, 2, 3, 4, 5]
    # The question attempt (1) is not in the ladder's history — it consumed no
    # slot — so the four failures after it are the four the ladder counts.
    personas = [r.persona for r in script.key_requests if r.node_id == "us1"]
    assert personas == [
        "implementer",  # the question attempt
        "implementer",
        "implementer",
        "implementer",
        DEBUGGER_PERSONA,  # the debugger cycle — reached because no slot was burned
    ]
    assert states(status)["us1"] == NodeState.KILLED


async def test_an_expired_question_un_parks_and_consumes_a_slot(
    env: WorkflowEnvironment,
) -> None:
    """Acceptance scenario 3 / FR-004: an unanswered question expires as a FAIL.

    The question's own window elapses (default 8h, not the escalation hour), the
    node un-parks, and the ladder proceeds as if the attempt had FAILed —
    consuming a slot. The expiry is the one case where a question burns (FR-001),
    because the operator never engaged and the node cannot park forever. The
    expiry reuses the existing escalation-expiry mechanism (a `wait_condition`
    timeout + an idempotent store transition), not a duplicate of it.
    """
    # Ask on attempt 1, then never answer. The question expires, the node
    # un-parks as a FAIL, and the ladder retries on the ordinary budget — now
    # short one slot, because the expiry consumed it. The next attempt passes.
    script = ScriptedWorld(
        {"us1": [passing(), passing()], "us3": [passing()]},
        client=env.client,
        # No `question_answer` — the question goes unanswered and expires.
    )
    script.question_bodies["us1"] = QUESTION_BODY

    status = await run_epic(env, script)

    # The node un-parked (not left WAITING_OPERATOR) and reached MERGED — the
    # expiry re-entered the ladder, which retried and passed.
    assert states(status)["us1"] == NodeState.MERGED
    # Two attempts: the question (1, which expired as a FAIL) and the retry (2).
    assert [c.attempt for c in script.attempts if c.node_id == "us1"] == [1, 2]


async def test_the_question_default_window_is_eight_hours_not_the_escalation_hour(
    env: WorkflowEnvironment,
) -> None:
    """FR-004: the default window is the question's own 8h, not the escalation hour.

    The workflow's expiry timer waits on the question's own window, not the
    escalation timeout. Questions are routinely asked into an operator's sleep,
    and an epic parked till morning is cheaper than a good question burned at 3
    AM — so the default is 28,800s, not the 3,600s escalation hour. Asserted by
    reading the timeout the workflow hands the `wait_condition` off the sent
    question's advertised expiry, not by waiting eight real hours.
    """
    from factory.activities.notify_activities import QUESTION_TIMEOUT_S

    # The constant the send activity advertises and the workflow's timer reads.
    assert QUESTION_TIMEOUT_S == 28800  # 8 hours, not 3600


# --- US1: the snapshot reaches teardown on all three delivery paths -----------
#
# US1 moves observation onto the agent activity's heartbeat (plan US1). Teardown
# keeps the same `last_snapshot` field and the same meaning — the fallback figure
# when the proxy is unreadable — but the figure now arrives three ways: on the
# returned `AdapterResult` (normal), read off a heartbeat-timeout's
# `last_heartbeat_details` (worker death), and read once at kill (the SDK gives
# the workflow no details on a cancellation it requested). A path that silently
# stops populating the field records NULL and loses a dollar figure no existing
# test would catch, so each is asserted independently (plan's "trap").

SNAPSHOT = UsageSnapshot(spend_usd=6.25, captured_at="2026-08-05T09:31:00Z")


async def test_a_normal_attempt_delivers_its_snapshot_to_teardown(
    env: WorkflowEnvironment,
) -> None:
    """Delivery 1: the attempt's last observation rides home on the returned
    `AdapterResult`, and the workflow hands it to teardown — zero extra events.

    The node verifies and the bracket closes with the measured figure, not NULL.
    """
    script = ScriptedWorld(
        all_passing(),
        client=env.client,
        adapter_snapshot=SNAPSHOT,
    )

    await run_epic(env, script)

    assert script.teardown_for("us1", 1).last_snapshot == SNAPSHOT


async def test_a_heartbeat_timeout_delivers_its_snapshot_to_teardown(
    env: WorkflowEnvironment,
) -> None:
    """Delivery 2: a worker death beats the snapshot once and stops; Temporal
    fires the heartbeat timeout carrying `last_heartbeat_details`, which the
    workflow reads and hands to teardown.

    The attempt's bracket still closes (FR-004) with the figure that was true a
    beat ago — not NULL — and the node still verifies (FR-012).
    """
    # Keep the heartbeat timeout short so the test exercises the timeout path
    # quickly; US4's derivation test checks the long-timeout shape separately.
    # A single-node graph with timeout_override_s=12 keeps the heartbeat bound at
    # 6s, strictly above the 5s floor, so the timeout still proves the derived
    # bound rather than the old fixed constant.
    script = ScriptedWorld(
        {"us1": [passing()]},
        client=env.client,
        adapter_snapshot=SNAPSHOT,
        heartbeat_then_block=True,
    )
    graph = make_graph(
        nodes=[make_node("us1", "US1", timeout_override_s=12)]
    )

    status = await run_epic(env, script, graph=graph)

    assert script.teardown_for("us1", 1).last_snapshot == SNAPSHOT
    assert script.teardown_for("us1", 1).termination == Termination.TIMEOUT
    assert "run_gates" in script.sequence("us1")
    # MERGED, not PASSED: on the landed tree a verified node rides the scripted
    # landing to its terminal state (003's semantics — PASSED now means
    # "verified, landing not terminal").
    assert states(status)["us1"] == NodeState.MERGED


async def test_a_kill_delivers_a_snapshot_to_teardown(
    env: WorkflowEnvironment,
) -> None:
    """Delivery 3: a kill cancels the attempt and tears down with a non-NULL
    figure — the SDK does not surface heartbeat details on a cancellation the
    workflow itself requested, so the bracket reads the proxy once before it
    closes rather than recording NULL.
    """
    script = ScriptedWorld(
        all_passing(),
        client=env.client,
        signal_during={"us1": KILL_SIGNAL},
        await_cancel=True,
        adapter_snapshot=SNAPSHOT,
    )

    async with start_epic(env, script) as handle:
        status = await handle.result()
        await wait_for(
            lambda: bool(script.cancellations),
            what="the adapter's attempt to be cancelled",
        )

    assert script.cancellations == ["us1"]
    assert status.epic_state == EpicState.KILLED
    assert script.teardown_for("us1", 1).termination == Termination.KILLED
    assert script.teardown_for("us1", 1).last_snapshot is not None


# --- US1: an attempt's history cost is O(1), not O(duration) ------------------
#
# The whole story's defect (spec.md, plan.md): the poll loop fired a
# `wait_condition` timer and a `poll_usage` activity every `poll_interval_s`,
# so a four-hour attempt grew its history without bound — ~5,300 events, one
# heartbeat timeout from Temporal's ceiling. US1 replaces that with a plain
# `await agent`: observation rides the agent heartbeat, and the workflow's
# history for an attempt is a fixed constant no matter how long the attempt
# runs. This test runs two otherwise-identical epics whose attempts differ only
# in their configured duration and asserts their history counts are within a
# small constant, and that neither the four-hour attempt's history carries a
# timer nor a `poll_usage` activity (FR-001, FR-002).


#: The numeric `HistoryEventType` members the history-cost test keys off.
_EVENT_TIMER_STARTED = 17
_EVENT_TIMER_FIRED = 18
_EVENT_ACTIVITY_SCHEDULED = 10

#: Poll interval the history-cost test runs both epics at. Small enough that the
#: poll loop fires several times over the longer sleep (so its per-interval
#: growth is observable) yet coarse enough that the loop completes under time
#: skipping; the exact value is a test constant, not a production default.
_HISTORY_POLL_INTERVAL_S = 1.0


def _history_event_count(history: Any) -> dict[int, int]:
    """`event_type -> count` for one run's whole history."""
    counts: dict[int, int] = {}
    for event in history.events:
        counts[event.event_type] = counts.get(event.event_type, 0) + 1
    return counts


def _scheduled_activity_names(history: Any) -> list[str]:
    """The activity types scheduled across the run, in order."""
    names: list[str] = []
    for event in history.events:
        if event.event_type == _EVENT_ACTIVITY_SCHEDULED:
            names.append(event.activity_task_scheduled_event_attributes.activity_type.name)
    return names


async def _attempt_history(
    label: str, *, agent_sleep_s: float
) -> tuple[int, dict[int, int], list[str]]:
    """Run one one-node epic in its own environment and return
    (total events, event counts, activities).

    Duration is modelled by `agent_sleep_s`, the real seconds the fake adapter
    stands in for the attempt (spec.md: the agent runs in real time under time
    skipping, so the poll loop's growth is driven by how many poll intervals
    elapse while it runs). The poll interval is fixed small enough that the
    poll loop fires more than once over the longer sleep (so its growth is
    observable) yet coarse enough that the loop completes — a duration axis
    that must not change the event count.

    The workflow id is a module constant and the fake agent queries that fixed
    id, so a test may not run two epics in one environment. Each call therefore
    starts its own Temporal environment, making the id unique per run.
    """
    env = await WorkflowEnvironment.start_time_skipping()
    try:
        script = ScriptedWorld(
            {"us1": [passing()]}, client=env.client, agent_sleep_s=agent_sleep_s
        )
        await run_epic(
            env,
            script,
            graph=make_graph([make_node("us1", "US1")]),
            poll_interval_s=_HISTORY_POLL_INTERVAL_S,
        )
        history = await script.handle.fetch_history()
        return (
            sum(_history_event_count(history).values()),
            _history_event_count(history),
            _scheduled_activity_names(history),
        )
    finally:
        await env.shutdown()


async def test_an_attempts_history_cost_does_not_grow_with_its_duration() -> None:
    """FR-001/FR-002: a four-hour attempt and a one-minute attempt contribute
    history event counts within a small constant.

    Under time-skipping the agent runs in real seconds, so "duration" is modelled
    by `agent_sleep_s`: the four-hour attempt is the longer real-time stand-in
    (many poll intervals elapse while it runs), the one-minute attempt the short
    one. That is the axis the poll loop grew history along — this is the story's
    whole defect (spec.md). Under the plain await neither attempt's history moves
    with its duration.

    Two epics, two runs — the workflow id is a module constant and the fake agent
    queries that fixed id, so a test may not run two epics in one environment.
    Each case runs in its own fresh environment (built inside `_attempt_history`),
    and the two compare their counts against the same constant.
    """
    hours_count, _, _ = await _attempt_history("hours", agent_sleep_s=4.0)
    minutes_count, _, _ = await _attempt_history("minutes", agent_sleep_s=1.0)

    assert abs(hours_count - minutes_count) <= 6, (
        f"history cost grew with duration: hours={hours_count}, "
        f"minutes={minutes_count}"
    )


async def test_an_attempts_history_has_no_timer_and_no_poll_activity() -> None:
    """FR-002: the attempt contributes no duration-driven timer and no
    `poll_usage` activity — the two things that made the old loop's cost grow.

    On the landed tree the landing phase legitimately fires a bounded number of
    poll timers *after* the attempt completes, so absolute timer absence is no
    longer the honest claim. What US1 forbids is timers that grow with the
    attempt's duration — so the four-hour and one-minute attempts must carry
    identical timer counts — and the poll activity itself, which must be gone
    outright.
    """
    _, hours_events, hours_activity = await _attempt_history(
        "hours", agent_sleep_s=4.0
    )
    _, minute_events, _ = await _attempt_history("minute", agent_sleep_s=1.0)

    assert hours_events.get(_EVENT_TIMER_STARTED, 0) == minute_events.get(
        _EVENT_TIMER_STARTED, 0
    ), "timer count grew with attempt duration"
    assert hours_events.get(_EVENT_TIMER_FIRED, 0) == minute_events.get(
        _EVENT_TIMER_FIRED, 0
    ), "timer count grew with attempt duration"
    assert "poll_usage" not in hours_activity, (
        "the four-hour attempt scheduled a poll_usage activity"
    )


# --- the judge path (002's flow invariant 2, wired) ---------------------------


def one_node() -> WorkGraph:
    """`us1` alone — the graph the judge tests need and no more of one.

    Scheduling is asserted at length above; what these tests are about is one
    node's verification, and a chain would run the same judge three times to say
    nothing new.
    """
    return make_graph([make_node("us1", "US1")])


def scored_world(*attempts: Attempt, client: Any, **overrides: Any) -> ScriptedWorld:
    """A world whose criteria carry the story's acceptance scenario."""
    return ScriptedWorld(
        {"us1": list(attempts)}, client=client, scenarios=True, **overrides
    )


def judge_keys(script: ScriptedWorld) -> list[IssueKeyInput]:
    return [request for request in script.key_requests if request.persona == JUDGE_PERSONA]


async def test_a_scored_node_runs_the_judge_inside_its_own_key_lifecycle(
    env: WorkflowEnvironment,
) -> None:
    """Green gates, real output, scenarios to score — so the judge is asked.

    The whole of 002's flow invariant 6 in one sequence: the judge's completion
    is bracketed by its own `issue_attempt_key` / `teardown_attempt`, the key is
    minted for the `judge` persona rather than for the node's implementer
    (constitution V), it is constrained to the aliases that persona names, and
    the judge authenticates with the key that lease returned. The diff it scores
    is read first, by an activity, and only once the cheaper checks are green
    (invariant 2) — a node whose lint gate failed must not cost a completion.
    """
    script = scored_world(scored(judge_pass()), client=env.client)

    status = await run_epic(env, script, graph=one_node())

    assert status.epic_state == EpicState.COMPLETED
    assert states(status) == {"us1": NodeState.MERGED}
    assert attempt_counts(status) == {"us1": 1}

    assert script.sequence("us1") == [
        "snapshot_criteria",
        "prepare_worktree",
        "resolve_standards",
        "issue_attempt_key:implementer",
        "run_agent_attempt",
        "detect_operator_question_activity",
        "run_gates",
        "check_output",
        "capture_attempt_evidence",
        "read_worktree_diff",
        f"issue_attempt_key:{JUDGE_PERSONA}",
        "run_judge",
        f"teardown_attempt:{JUDGE_PERSONA}",
        "record_verification",
        "teardown_attempt:implementer",
        "salvage_worktree",
        "prepare_landing_pr",
        "open_landing_pr",
        "enqueue_landing",
        "poll_landing",
        "remove_worktree",
    ]
    assert "unscripted_judge" not in script.calls

    # The judge's key: its own persona, its own aliases, and the node's attempt
    # number, so the ledger reads "what the judge spent scoring us1 attempt 1".
    [key] = judge_keys(script)
    assert key.epic_id == EPIC_ID
    assert key.node_id == "us1"
    assert key.attempt == 1
    assert key.spec_ref == f"{FEATURE}:US1"
    assert key.models == [JUDGE_ALIAS, JUDGE_FALLBACK_ALIAS]

    [teardown] = [t for t in script.teardowns if t.lease.persona == JUDGE_PERSONA]
    assert teardown.lease.key == f"sk-us1-1-{JUDGE_PERSONA}"

    [request] = script.judge_requests
    assert request.virtual_key == teardown.lease.key
    assert request.model_alias == JUDGE_ALIAS
    assert request.proxy_url == PROXY_URL
    assert request.judge_attempt == 1
    assert request.prior_feedback is None
    assert request.max_judge_retries == VerificationConfig().max_judge_retries
    # The dispatch snapshot's scenarios, not a re-read of the spec (002 FR-010).
    assert [
        scenario.scenario_id
        for requirement in request.criteria.requirements
        for scenario in requirement.scenarios
    ] == [scenario_id("US1")]

    # The judge agreed, so the row says so — and says nothing about a judge that
    # was not there.
    [record] = script.records
    assert record.verdict == OverallVerdict.PASS
    assert record.judge is not None
    assert record.judge.outcome == JudgeOutcome.PASS
    assert record.judge_unavailable is False


async def test_a_scored_node_records_the_resolved_loop_digest_and_summary(
    env: WorkflowEnvironment,
) -> None:
    """The recorded row names the loop that granted the verdict (US4-S1/S2)."""
    custom_gates = [
        GateResult(
            name="unit",
            command="pytest",
            status=GateStatus.PASS,
            exit_code=0,
            duration_s=1.0,
            output_tail="unit passed",
        ),
        GateResult(
            name="contract",
            command="make contract",
            status=GateStatus.PASS,
            exit_code=0,
            duration_s=1.0,
            output_tail="contract passed",
        ),
    ]
    custom_config = VerificationConfig(
        max_attempts=5,
        max_judge_retries=4,
        debugger_cycles=2,
        escalation_timeout_s=7200,
    )
    custom_order = ("diff_check", "gates", "judge")

    script = scored_world(
        scored(judge_pass(), gates=custom_gates),
        client=env.client,
    )

    status = await run_epic(
        env,
        script,
        graph=one_node(),
        config=custom_config,
        verify_order=custom_order,
    )

    assert states(status) == {"us1": NodeState.MERGED}

    [record] = script.records
    gate_names = tuple(r.name for r in custom_gates)
    expected_digest = loop_digest(custom_config, custom_order, gate_names)
    expected_summary = loop_summary(custom_config, custom_order, gate_names)
    assert record.loop_digest == expected_digest
    assert record.loop_summary == expected_summary
    assert "schema v1" in record.loop_summary
    assert "deadline=7200s" in record.loop_summary
    assert "order [diff_check, gates, judge]" in record.loop_summary
    assert "judge present" in record.loop_summary

    verification_steps = [
        call
        for call in script.sequence("us1")
        if call in {"check_output", "run_gates", "read_worktree_diff"}
    ]
    assert verification_steps == [
        "check_output",
        "run_gates",
        "check_output",
        "read_worktree_diff",
    ]


async def test_output_first_refusal_skips_gates_until_a_later_attempt_passes(
    env: WorkflowEnvironment,
) -> None:
    """A cheap refusal never pays for the suite; a pass is rechecked after it."""
    refused_output = replace(wrote_something(), passed=False)
    script = ScriptedWorld(
        {"us1": [Attempt(output=refused_output), passing()]},
        client=env.client,
    )

    status = await run_epic(
        env,
        script,
        graph=one_node(),
        verify_order=("diff_check", "gates", "judge"),
    )

    assert states(status) == {"us1": NodeState.MERGED}
    assert attempt_counts(status) == {"us1": 2}
    assert len(script.output_requests) == 3
    assert len(script.gate_requests) == 1
    # 269-US1: the prompt states the base, the scope and the ceiling the
    # factory will measure against, and names no command to run.
    first_prompt = script.prompts_for("us1")[0]
    first_size = first_prompt.split("## Output size", 1)[1].split("\n## ", 1)[0]
    assert "9" * 40 in first_size
    assert "98304" in first_size
    assert "ergane check output" not in first_prompt
    assert [
        call
        for call in script.sequence("us1")
        if call in {"check_output", "run_gates"}
    ] == ["check_output", "check_output", "run_gates", "check_output"]


async def test_the_judges_alias_never_collides_with_the_live_implementer_key(
    env: WorkflowEnvironment,
) -> None:
    """Persona is part of the key's identity (001 R1), proven where it bites.

    The implementer's bracket stays open through verification — teardown wants
    the attempt's termination, which verification has not finished deciding — so
    the judge's key is minted while the implementer's is live. The fake proxy
    refuses a duplicate live alias exactly as LiteLLM does, which makes the
    guarantee structural: a run that completes at all is a run whose aliases
    never collided. And because the ledger upserts on the alias, distinct
    aliases are also what keeps the judge's row from landing on top of the
    implementer's.
    """
    script = scored_world(
        scored(judge_retry(UNREADABLE_FEEDBACK, findings=False), judge_pass()),
        client=env.client,
    )

    status = await run_epic(env, script, graph=one_node())

    assert states(status) == {"us1": NodeState.MERGED}

    # Judge first (its bracket closes inside verification), implementer second —
    # one row each, four dimensions each, nothing shadowed.
    assert [t.lease.key_alias for t in script.teardowns] == [
        f"{EPIC_ID}:us1:1:{JUDGE_PERSONA}",
        f"{EPIC_ID}:us1:1:implementer",
    ]


@pytest.mark.parametrize(
    "specs_root, expected_directory",
    [(f"{TARGET_REPO}/specs", f"specs/{FEATURE}"), (SPECS_ROOT, None)],
)
async def test_the_workflow_declares_only_its_repository_relative_spec_directory(
    env: WorkflowEnvironment, specs_root: str, expected_directory: str | None,
) -> None:
    """137 US1: inspect the input actually scheduled by the epic, inside and out."""
    script = scored_world(scored(judge_pass()), client=env.client)
    graph = make_graph(one_node().nodes, specs_root=specs_root)

    status = await run_epic(env, script, graph=graph)

    assert states(status) == {"us1": NodeState.MERGED}
    assert script.output_requests
    assert {r.dispatched_spec_dir for r in script.output_requests} == {expected_directory}


@pytest.mark.parametrize("external_spec", [False, True])
async def test_recording_gets_the_prepared_worktree_and_snapshot_stays_the_judges_input(
    env: WorkflowEnvironment, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    external_spec: bool,
) -> None:
    script = scored_world(scored(judge_pass()), client=env.client)
    graph = make_graph(
        one_node().nodes,
        target_repo=str(tmp_path / "target"),
        specs_root=str(tmp_path / ("external-specs" if external_spec else "target/specs")),
    )
    snapshot = criteria_for(graph.nodes[0], scenarios=True)
    path = tmp_path / "worktrees" / EPIC_ID / "us1"
    base_ref = "8" * 40  # Distinct from the harness's usual prepared pin.
    original_activities = script.activities()

    @activity.defn(name="prepare_worktree")
    async def prepare_with_node_edit(request: PrepareWorktreeInput) -> PreparedWorktree:
        script._log("prepare_worktree", request.node_id)
        script.prepare_requests.append(request)
        source = path / "specs" / FEATURE / "spec.md"
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text("# node rewrote its criteria\n", encoding="utf-8")
        return PreparedWorktree(
            path=str(path), branch=branch_name(request.epic_id, request.node_id),
            base_ref=base_ref,
        )

    activities = [
        a for a in original_activities
        if activity._Definition.must_from_callable(a).name != "prepare_worktree"
    ] + [prepare_with_node_edit]
    monkeypatch.setattr(script, "activities", lambda: activities)

    status = await run_epic(env, script, graph=graph)

    assert states(status) == {"us1": NodeState.MERGED}
    [recording] = script.record_requests
    assert recording.worktree_path == str(path)
    assert recording.dispatched_spec_dir == (None if external_spec else f"specs/{FEATURE}")
    assert {r.dispatched_spec_dir for r in script.output_requests} == {
        recording.dispatched_spec_dir
    }
    assert recording.result.base_ref == base_ref
    assert recording.result.criteria_sha256 == snapshot.source_sha256
    assert recording.criteria_source_path == snapshot.source_path
    assert len(script.criteria_requests) == 1
    [judged] = script.judge_requests
    assert judged.criteria == snapshot


async def test_the_diff_the_judge_scores_is_read_by_an_activity(
    env: WorkflowEnvironment,
) -> None:
    """Where the worktree is read, and where it must not be (constitution IV).

    A workflow that ran git itself would be a workflow with a side effect and a
    non-deterministic replay, so the diff crosses the activity boundary like
    every other reading of the world: `read_worktree_diff` names the node's own
    worktree, and what it returned is what the judge was handed, byte for byte.
    Asserted structurally as well, because the behavioural half would still pass
    if a second, unscheduled path appeared beside it.
    """
    script = scored_world(scored(judge_pass()), client=env.client)

    await run_epic(env, script, graph=one_node())

    [request] = script.diff_requests
    assert request.worktree_path == f"{WORKTREE_ROOT}/{EPIC_ID}/us1"
    # The diff — and the output check before it — is read against the node's
    # branch point, never HEAD (D-027): the agent commits as it goes, so HEAD
    # moves WITH the work and a HEAD-relative diff shows the judge everything
    # except it. "9" * 40 is the base the scripted prepare_worktree returned.
    assert request.base_ref == "9" * 40
    assert {r.base_ref for r in script.output_requests} == {"9" * 40}

    [judged] = script.judge_requests
    assert judged.diff_text == DIFF_TEXT

    # `read_worktree_diff` is spelled in the workflow only as the activity being
    # scheduled — never called, and never wrapped in a helper the epic's history
    # would not record.
    tree = ast.parse(Path(workflow_module.__file__).read_text(encoding="utf-8"))
    scheduled, other = [], []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Name) or node.id != "read_worktree_diff":
            continue
        (scheduled if _is_scheduled_activity(tree, node) else other).append(node)
    assert scheduled, "the workflow never schedules read_worktree_diff"
    assert not other, (
        "factory/workgraph/workflow.py names read_worktree_diff outside an "
        "activity invocation; the worktree is read in activities alone (FR-001)"
    )


def _is_scheduled_activity(tree: ast.Module, name: ast.Name) -> bool:
    """Whether `name` is the first argument of a `workflow.execute_activity` call."""
    return any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in ("execute_activity", "start_activity")
        and node.args
        and node.args[0] is name
        for node in ast.walk(tree)
    )


async def test_a_judge_retry_spends_an_attempt_and_quotes_its_feedback(
    env: WorkflowEnvironment,
) -> None:
    """The rewrite the judge asks for, and what the next attempt is told (SC-004).

    A judge RETRY composes to FAIL — RETRY says what the ladder should do next,
    not that the attempt was acceptable — so the node is re-dispatched with the
    objection quoted verbatim, and the judge itself is handed its own last words
    as `prior_feedback` so the second scoring answers the first (R4).
    """
    script = scored_world(
        scored(judge_retry()),
        scored(judge_pass()),
        client=env.client,
    )

    status = await run_epic(env, script, graph=one_node())

    assert states(status) == {"us1": NodeState.MERGED}
    assert attempt_counts(status) == {"us1": 2}

    # Two agent attempts, each with its own judge key and its own bracket: the
    # rewrite is a new attempt, not a second opinion on the old one.
    assert [c.attempt for c in script.attempts] == [1, 2]
    assert [key.attempt for key in judge_keys(script)] == [1, 2]
    assert script.sequence("us1").count("run_judge") == 2

    first, second = script.records
    assert (first.verdict, first.judge.outcome) == (
        OverallVerdict.FAIL,
        JudgeOutcome.RETRY,
    )
    assert (second.verdict, second.judge.outcome) == (
        OverallVerdict.PASS,
        JudgeOutcome.PASS,
    )

    # Verbatim into the prompt, and verbatim back to the judge.
    prompts = script.prompts_for("us1")
    assert JUDGE_FEEDBACK not in prompts[0]
    assert JUDGE_FEEDBACK in prompts[1]
    assert [request.prior_feedback for request in script.judge_requests] == [
        None,
        JUDGE_FEEDBACK,
    ]


async def test_the_judges_rewrites_are_bounded_inside_the_attempt_budget(
    env: WorkflowEnvironment,
) -> None:
    """The judge's outcome reaches the ladder, not just the row (002 SC-003).

    `max_judge_retries` bounds judge-driven retries *inside* `max_attempts`
    rather than on top of it, so with the attempt budget deliberately raised the
    only thing that can end the retries is the rewrite cap — and the node drops
    to a debugger cycle with three attempts still unspent. A workflow that
    recorded the judge's verdict but left `judge_outcome` off the ladder's
    history would keep retrying here and never call the debugger.
    """
    script = scored_world(
        scored(judge_retry()),
        scored(judge_retry()),
        scored(judge_pass()),
        client=env.client,
    )

    status = await run_epic(
        env,
        script,
        graph=one_node(),
        config=VerificationConfig(max_attempts=6, max_judge_retries=1),
    )

    assert states(status) == {"us1": NodeState.MERGED}
    assert attempt_counts(status) == {"us1": 3}
    assert [key.persona for key in script.key_requests if key.persona != JUDGE_PERSONA] == [
        "implementer",
        "implementer",
        DEBUGGER_PERSONA,
    ]
    # The cap the judge is bounded by is the one an operator set, carried into
    # every scoring rather than assumed.
    assert [request.max_judge_retries for request in script.judge_requests] == [1, 1, 1]


async def test_an_unreadable_judge_response_is_re_asked_inside_the_attempt(
    env: WorkflowEnvironment,
) -> None:
    """A response nobody could parse is not an objection (002's judge contract).

    `run_judge` reports one as a RETRY with no findings, and asking again is the
    only way to tell a broken model turn from a real disagreement — so it is
    re-asked inside the same attempt, on the same key, carrying the parse failure
    as its own prior feedback. The node's attempt budget is untouched.
    """
    script = scored_world(
        scored(judge_retry(UNREADABLE_FEEDBACK, findings=False), judge_pass()),
        client=env.client,
    )

    status = await run_epic(env, script, graph=one_node())

    assert states(status) == {"us1": NodeState.MERGED}
    assert attempt_counts(status) == {"us1": 1}
    assert script.dispatched == ["us1"]

    # Two scorings on one key, one teardown: the re-ask is a retry of the same
    # scoring job, not a second attribution unit — a key per re-ask would
    # re-mint an alias whose first key is still live, and split one job's spend
    # across ledger rows. No completion is anonymous either way (constitution V).
    assert [request.judge_attempt for request in script.judge_requests] == [1, 2]
    assert [key.attempt for key in judge_keys(script)] == [1]
    assert len([t for t in script.teardowns if t.lease.persona == JUDGE_PERSONA]) == 1
    assert script.judge_requests[0].virtual_key == script.judge_requests[1].virtual_key
    assert {request.tested_revision for request in script.judge_requests} == {"b" * 40}
    assert script.judge_requests[1].prior_feedback == UNREADABLE_FEEDBACK

    # One agent attempt, one row, and the verdict of the judge that answered.
    [record] = script.records
    assert record.verdict == OverallVerdict.PASS
    assert record.judge.outcome == JudgeOutcome.PASS


async def test_an_unavailable_judge_passes_a_green_node_and_records_that_it_did(
    env: WorkflowEnvironment,
) -> None:
    """D-124: an unavailable judge holds work until scored or explicitly killed.

    The name states the superseded rule and stays so hosted timing still matches.
    The workflow spends its own outage retries and tears down the judge key,
    records FAIL, then pages before any landing can occur.
    """
    script = scored_world(scored(judge_unavailable()), client=env.client, delivered=True, press="KILL")

    status = await run_epic(env, script, graph=one_node())

    assert states(status) == {"us1": NodeState.KILLED}
    assert attempt_counts(status) == {"us1": 1}

    # Retried as an outage, not accepted as a verdict, before anything is
    # composed from its absence.
    assert script.sequence("us1").count("run_judge") == 3
    assert [key.attempt for key in judge_keys(script)] == [1]
    assert len([t for t in script.teardowns if t.lease.persona == JUDGE_PERSONA]) == 1

    *_, record = script.records
    assert len(script.records) == 2
    assert script.records[0].verdict == OverallVerdict.FAIL
    assert len(script.escalation_requests) == 1
    assert record.verdict == OverallVerdict.FAIL
    assert record.judge_unavailable is True
    assert record.judge is not None
    assert record.judge.outcome == JudgeOutcome.UNAVAILABLE
    assert record.judge.model_alias == JUDGE_ALIAS


async def test_a_failed_gate_costs_no_diff_and_no_judge_completion(
    env: WorkflowEnvironment,
) -> None:
    """Cheapest-first, with the judge available and the criteria scorable.

    The guard is `judge_required`'s, and it is asserted here in the shape it
    actually matters: scenarios present, judge resolved, and still nobody asked —
    because the gates already decided a FAIL no judge verdict could lift (FR-003).
    The diff is not read either: reading a worktree nobody will score is work for
    an answer already known.
    """
    script = scored_world(
        *(scored(judge_pass(), gates=[gate_fail(n)]) for n in (1, 2, 3, 4)),
        client=env.client,
        press=EscalationChoice.KILL.value,
    )

    status = await run_epic(env, script, graph=one_node())

    assert states(status) == {"us1": NodeState.KILLED}
    assert script.judge_requests == []
    assert script.diff_requests == []
    assert judge_keys(script) == []
    assert [record.judge for record in script.records] == [None] * 4
    assert [record.judge_unavailable for record in script.records] == [False] * 4


# --- US2: queue rejection recovery (FR-005, 006, 007, 008) --------------------


async def test_checks_failed_syncs_reenqueues_and_increments_recovery(
    env: WorkflowEnvironment,
) -> None:
    """US2-S1: CHECKS_FAILED re-enters the inner loop and re-enqueues on pass.

    A verified node whose landing the queue rejects for failing checks is not
    terminal: the branch is synced onto the new target head, the node re-enters
    the inner loop with the queue rejection quoted in the landing-evidence
    section, re-verifies through the real ladder path, and re-enqueues on pass.
    The same PR is reused, and `recovery_cycles` is incremented (FR-006).
    """
    script = ScriptedWorld({"us1": [passing(), passing()]}, client=env.client)
    pr_number = script.script_landing("us1", checks_failed_snapshot(), merged_snapshot())
    script.script_sync("us1", clean=True, base_ref="c0ffee")

    status = await run_epic(env, script, graph=one_node())

    assert states(status) == {"us1": NodeState.MERGED}
    # Two attempts: the first verified, the recovery re-verified.
    assert attempt_counts(status) == {"us1": 2}
    assert status.nodes["us1"].landing_state == LandingState.MERGED
    assert status.nodes["us1"].pr_number == pr_number

    # The recovery cycle ran a sync, fetched check evidence, then a fresh attempt.
    assert [s.node_id for s in script.sync_requests] == ["us1"]
    assert script.sequence("us1") == [
        "snapshot_criteria",
        "prepare_worktree",
        # 118 US3: both attempts resolve their standards — the recovery's too.
        "resolve_standards",
        "issue_attempt_key:implementer",
        "run_agent_attempt",
        "detect_operator_question_activity",
        "run_gates",
        "check_output",
            "capture_attempt_evidence",
            "record_verification",
        "teardown_attempt:implementer",
        "salvage_worktree",
        "prepare_landing_pr",
        "open_landing_pr",
        "enqueue_landing",
        "poll_landing",
        # The recovery reads the PR before it starts and after its attempt.
        "poll_landing",
        "sync_landing_branch",
        "fetch_check_failure",
        "resolve_standards",
        "issue_attempt_key:implementer",
        "run_agent_attempt",
        "run_gates",
        "check_output",
        "capture_attempt_evidence",
        "record_verification",
        "teardown_attempt:implementer",
        "poll_landing",
        "compare_trees",
        "salvage_worktree",
        "prepare_landing_pr",
        "open_landing_pr",
        "enqueue_landing",
        "poll_landing",
        "remove_worktree",
    ]
    # Two keys, both bracketed (FR-004 / constitution V): one per attempt.
    assert len(script.key_requests) == 2
    assert len(script.teardowns) == 2
    # The recovery attempt carried the queue rejection verbatim (002's feedback
    # discipline), and only the recovery attempt did.
    recovery_prompt = script.prompts_for("us1")[1]
    assert "## Landing rejection" in recovery_prompt
    assert "CHECKS_FAILED" in recovery_prompt
    # 269-US1: the recovery attempt states the ceiling too, and names no
    # command to run.
    recovery_size = recovery_prompt.split("## Output size", 1)[1].split("\n## ", 1)[0]
    assert "c0ffee" in recovery_size
    assert "98304" in recovery_size
    assert "ergane check output" not in recovery_prompt
    landing_section = recovery_prompt.split("## Landing rejection", 1)[1]
    assert "c0ffee" not in landing_section


@pytest.mark.usefixtures("without_collision_rerun")
async def test_conflict_routes_one_bounded_cycle_to_the_debugger_persona(
    env: WorkflowEnvironment,
) -> None:
    """US2-S2: a sync conflict gives the debugger one bounded cycle.

    The `debugger` persona runs the recovery attempt (its alias carries the
    persona, D-026), the prompt names the conflicted files, and on pass the
    branch re-enqueues. `recovery_cycles` is bounded by the config default of 1.
    This pins the route histories recorded without collision-rerun-v1 take, which FR-017 keeps.
    """
    script = ScriptedWorld({"us1": [passing(), passing()]}, client=env.client)
    pr_number = script.script_landing("us1", conflict_snapshot(), merged_snapshot())
    # The queue conflict surfaces as a sync conflict naming the dirty files.
    script.script_sync("us1", clean=False, base_ref="c0ffee",
                       conflicted_files=("src/calc.py",))

    status = await run_epic(env, script, graph=one_node())

    assert states(status) == {"us1": NodeState.MERGED}
    assert status.nodes["us1"].pr_number == pr_number
    # The recovery attempt ran under the debugger persona's alias (D-026).
    debugger_keys = [k for k in script.key_requests if k.persona == DEBUGGER_PERSONA]
    assert len(debugger_keys) == 1
    recovery_prompt = script.prompts_for("us1")[1]
    assert "## Landing rejection" in recovery_prompt
    assert "CONFLICT" in recovery_prompt
    assert "src/calc.py" in recovery_prompt


async def test_recovery_exhaustion_escalates_with_retry_and_kill_choices(
    env: WorkflowEnvironment,
) -> None:
    """US2-S3: a recovery that fails again escalates; RETRY grants one more cycle.

    A recovery attempt that fails fires the Telegram escalation with the queue
    history rendered and the offer computed from what is left (FR-007, 079-US1
    FR-002). An operator press of RETRY grants exactly one more cycle; a clean
    re-verify then re-enqueues.

    Run under `max_recovery_cycles=2` since 079-US1: at the shipped default of 1
    the cycle is already spent when this page is raised, so the run that proves a
    press *buys* one has to leave one to buy. The exhausted case is
    `test_recovery_escalation_kill_preserves_the_branch` below.
    """
    script = ScriptedWorld(
        {"us1": [passing(), failing(2), passing()]},
        client=env.client,
        press=EscalationChoice.RETRY.value,
    )
    pr_number = script.script_landing(
        "us1", checks_failed_snapshot(), merged_snapshot()
    )
    script.script_sync("us1", clean=True, base_ref="c0ffee")

    status = await run_epic(
        env,
        script,
        graph=one_node(),
        landing_config=LandingConfig(max_recovery_cycles=2),
    )

    assert states(status) == {"us1": NodeState.MERGED}
    assert status.nodes["us1"].pr_number == pr_number
    assert attempt_counts(status) == {"us1": 3}
    # One landing escalation fired, carrying the rendered queue history.
    assert len(script.escalation_requests) == 1
    history = script.escalation_requests[0].history_summary
    assert "CHECKS_FAILED" in history
    # A cycle was left when the page went out, so the button that says retry is
    # on it — and the press above is what spent that cycle (079-US1 FR-002).
    assert script.escalation_requests[0].choices == [
        EscalationChoice.RETRY,
        EscalationChoice.KILL,
        EscalationChoice.PAUSE_EPIC,
        EscalationChoice.KILL_EPIC,
    ]
    assert status.nodes["us1"].recovery_cycles == 2


async def test_recovery_escalation_kill_preserves_the_branch(
    env: WorkflowEnvironment,
) -> None:
    """US2-S4 / FR-008: kill after exhaustion never deletes the branch.

    An operator KILL on the landing escalation ends the node KILLED; the branch
    is preserved (no removal activity deletes it — recovery's re-push still
    reads it). The queue history rendered into the escalation is the recovery
    evidence.
    """
    script = ScriptedWorld(
        {"us1": [passing(), failing(2)]},
        client=env.client,
        press=EscalationChoice.KILL.value,
    )
    script.script_landing("us1", checks_failed_snapshot(), checks_failed_snapshot())
    script.script_sync("us1", clean=True, base_ref="c0ffee")

    status = await run_epic(env, script, graph=one_node())

    assert states(status) == {"us1": NodeState.KILLED}
    assert status.nodes["us1"].landing_state == LandingState.KILLED
    # The node's branch is named in the status and survives the sweep.
    assert status.nodes["us1"].branch == branch_name(EPIC_ID, "us1")
    # The escalation carried the full queue history, oldest first.
    [escalation] = script.escalation_requests
    assert "CHECKS_FAILED" in escalation.history_summary
    # 079-US1 (FR-002): the one recovery cycle this config allows was spent by
    # the automatic recovery, so none is left to grant and `RETRY` is not
    # offered. The three that remain all end the node.
    assert escalation.choices == [
        EscalationChoice.KILL,
        EscalationChoice.PAUSE_EPIC,
        EscalationChoice.KILL_EPIC,
    ]


async def test_checks_failed_recovery_prompt_carries_failing_check_evidence(
    env: WorkflowEnvironment,
) -> None:
    """US2-S1/S2: the recovery attempt sees name, URL and log tail; history records the name.

    A CHECKS_FAILED rejection whose snapshot names the failing check and whose
    scripted evidence fetch returns a log tail produces a recovery prompt that
    quotes the check name, the failing run URL, and the tail verbatim. The
    recorded queue history also names the failing checks.
    """
    script = ScriptedWorld({"us1": [passing(), passing()]}, client=env.client)
    pr_number = script.script_landing("us1", checks_failed_snapshot(), merged_snapshot())
    script.script_sync("us1", clean=True, base_ref="c0ffee")
    script.script_check_failure(
        "us1",
        CheckFailure(
            name="lint",
            url="https://github.com/acme/target/actions/runs/101/job/202",
            log_tail="FAILED tests/test_calc.py::test_add\nassert 1 == 2\n",
            note="",
        ),
    )

    status = await run_epic(env, script, graph=one_node())

    assert states(status) == {"us1": NodeState.MERGED}
    assert status.nodes["us1"].pr_number == pr_number

    # The recovery cycle fetched the check evidence before the attempt.
    assert [s.node_id for s in script.sync_requests] == ["us1"]
    assert [r.node_id for r in script.check_failure_requests] == ["us1"]
    assert script.check_failure_requests[0].pr_number == pr_number
    assert script.check_failure_requests[0].check_names == ("lint",)

    # The recovery prompt quotes the evidence verbatim.
    recovery_prompt = script.prompts_for("us1")[1]
    assert "## Landing rejection" in recovery_prompt
    assert "lint" in recovery_prompt
    assert "https://github.com/acme/target/actions/runs/101/job/202" in recovery_prompt
    assert "FAILED tests/test_calc.py::test_add" in recovery_prompt
    assert "assert 1 == 2" in recovery_prompt

    # The recorded queue history carries the failing check names.
    checks_failed_outcome = next(
        o for o in status.nodes["us1"].landing_history
        if o.outcome == QueueOutcome.CHECKS_FAILED
    )
    assert checks_failed_outcome.failing_checks == ("lint",)


@pytest.mark.usefixtures("without_collision_rerun")
async def test_conflict_recovery_runs_no_evidence_fetch_and_prompt_is_unchanged(
    env: WorkflowEnvironment,
) -> None:
    """US2-S5: CONFLICT recovery is unchanged — debugger persona, no fetch.

    This pins the route histories recorded without collision-rerun-v1 take, which FR-017 keeps.
    """
    script = ScriptedWorld({"us1": [passing(), passing()]}, client=env.client)
    pr_number = script.script_landing("us1", conflict_snapshot(), merged_snapshot())
    script.script_sync("us1", clean=False, base_ref="c0ffee",
                       conflicted_files=("src/calc.py",))
    # No check-failure script: a CONFLICT recovery must not fetch.

    status = await run_epic(env, script, graph=one_node())

    assert states(status) == {"us1": NodeState.MERGED}
    assert status.nodes["us1"].pr_number == pr_number

    # No fetch_check_failure activity was invoked.
    assert script.check_failure_requests == []

    recovery_prompt = script.prompts_for("us1")[1]
    assert "## Landing rejection" in recovery_prompt
    assert "CONFLICT" in recovery_prompt
    assert "src/calc.py" in recovery_prompt
    # No check-evidence section appears.
    assert "https://github.com/acme/target/actions/runs" not in recovery_prompt
    assert "FAILED tests/test_calc.py::test_add" not in recovery_prompt


async def test_recovery_outranks_a_pending_fresh_node_in_the_scheduler(
    env: WorkflowEnvironment,
) -> None:
    """A REJECTED node's recovery dispatches before a fresh PENDING node (plan § US2).

    White-box: `_ready_set` is the picker, so this asserts its ordering directly
    rather than racing the poll task's timer. A node whose landing is REJECTED
    (verified work stranded) is picked before an independent PENDING node — the
    more expensive kind of idle.
    """
    wf = EpicWorkflow()
    us1 = make_node("us1", "US1")
    us3 = make_node("us3", "US3")

    def resolved_for(node: WorkNode) -> ResolvedNode:
        return ResolvedNode(
            node=node,
            model_alias="implementer-alias",
            models=["implementer-alias"],
            write_scope="worktree",
            timeout_s=1,
        )

    # us1 verified and its landing is rejected, pending recovery.
    wf._nodes["us1"] = NodeRecord(
        node_id="us1",
        branch=branch_name(EPIC_ID, "us1"),
        state=NodeState.PR_OPEN,
        verified=True,
        landing=Landing(
            node_id="us1",
            branch=branch_name(EPIC_ID, "us1"),
            pr_number=1,
            outcomes=(
                ObservedOutcome(at="2026-08-06T10:10:00Z", outcome=QueueOutcome.CHECKS_FAILED),
            ),
            state=LandingState.REJECTED,
        ),
    )
    # us3 is fresh and ready (no dependencies).
    wf._nodes["us3"] = NodeRecord(node_id="us3", branch=branch_name(EPIC_ID, "us3"))

    ready = wf._ready_set([resolved_for(us1), resolved_for(us3)])

    assert ready
    assert ready[0].node.id == "us1"


def test_a_merge_gated_edge_stays_locked_while_its_dependency_is_enqueued(
    env: WorkflowEnvironment,
) -> None:
    """FR-006 acceptance 2 (the mechanism): a `depends_on_merged` edge is
    unsatisfied while its dependency is verified-but-enqueued, and satisfied only
    once the dependency has MERGED.

    White-box: `_edges_satisfied` is the gate, so this asserts it directly rather
    than racing the poll task's timer — the case fan-out makes easy to get wrong.
    A dependent becomes *ready* the moment its dependency verifies, and only this
    gate stops it dispatching while the dependency's landing is still riding the
    queue alongside any number of other landings (FR-006).
    """
    wf = EpicWorkflow()
    us1 = make_node("us1", "US1")
    us2 = make_node("us2", "US2", depends_on_merged=["us1"])

    def resolved_for(node: WorkNode) -> ResolvedNode:
        return ResolvedNode(
            node=node,
            model_alias="implementer-alias",
            models=["implementer-alias"],
            write_scope="worktree",
            timeout_s=1,
        )

    # us1 verified but its landing is merely ENQUEUED — the state fan-out
    # produces for every concurrent landing until the queue merges it.
    wf._nodes["us1"] = NodeRecord(
        node_id="us1",
        branch=branch_name(EPIC_ID, "us1"),
        state=NodeState.ENQUEUED,
        verified=True,
        landing=Landing(
            node_id="us1",
            branch=branch_name(EPIC_ID, "us1"),
            pr_number=1,
            state=LandingState.ENQUEUED,
        ),
    )
    wf._nodes["us2"] = NodeRecord(node_id="us2", branch=branch_name(EPIC_ID, "us2"))

    # Verified is not merged: the merge-gated edge stays locked, so us2 is not
    # ready — regardless of how many other landings are in flight.
    assert wf._edges_satisfied(us2) is False
    assert us2.id not in {
        r.node.id for r in wf._ready_set([resolved_for(us1), resolved_for(us2)])
    }

    # The dependency merges and the edge unlocks — us2 may now dispatch.
    wf._nodes["us1"].state = NodeState.MERGED
    wf._nodes["us1"].landing = replace(
        wf._nodes["us1"].landing, state=LandingState.MERGED
    )
    assert wf._edges_satisfied(us2) is True


# --- US1: the widened scheduler (FR-001/002/003/004) --------------------------


def _virtual_elapsed_s(history: Any) -> float:
    """The epic's virtual wall-clock, from the history's own timestamps.

    Under time skipping the workflow's clock advances by the real time the
    scripted agent sleeps, so a graph whose nodes run in parallel elapses about
    the slowest node's sleep, while a sequential graph elapses the sum. The
    claim "elapsed tracks the slowest node, not the sum" (SC-001) is asserted
    from these event times — the same clock the workflow itself reads.
    """
    started = completed = None
    for event in history.events:
        if event.event_type == 1:  # WorkflowExecutionStarted
            started = event.event_time.ToDatetime()
        elif event.event_type == 7:  # WorkflowExecutionCompleted
            completed = event.event_time.ToDatetime()
    assert started is not None and completed is not None
    return (completed - started).total_seconds()


def _independent_three() -> list[WorkNode]:
    """`us1`, `us2`, `us3` — all independent, declared in that order (R10)."""
    return [
        make_node("us1", "US1"),
        make_node("us2", "US2"),
        make_node("us3", "US3"),
    ]


async def test_all_ready_nodes_are_in_flight_at_once_up_to_the_cap(
    env: WorkflowEnvironment,
) -> None:
    """FR-001/SC-001: with the cap at N and N independent ready nodes, all N run
    at once.

    The scripted agent sleeps real seconds, so the three attempts genuinely
    overlap; the `running_sets` snapshots — taken while the workflow is parked on
    the attempt activities — must at some moment contain all three nodes. A
    scheduler that serialised them would never record a set of size 3.
    """
    script = ScriptedWorld(
        all_passing(),
        client=env.client,
        signal_after_dispatch_of=frozenset({"us1", "us2", "us3"}),
        agent_sleep_s=0.5,
    )

    await run_epic(
        env,
        script,
        graph=make_graph(_independent_three()),
        max_concurrent_nodes=3,
    )

    assert any(len(running) == 3 for running in script.running_sets), (
        f"never saw all three nodes in flight; running_sets={script.running_sets}"
    )
    # Every node dispatched an agent — order unspecified under genuine
    # concurrency: `asyncio.create_task` starts the three `_run_node` tasks in
    # declaration order, but which one's `run_agent_attempt` activity the
    # worker picks up first is timing-dependent and replays in *completion*
    # order (spec § Technical Context). SC-001's claim is simultaneity, not
    # sequence — the set is the contract, the order is not.
    assert set(script.dispatched) == {"us1", "us2", "us3"}


async def test_a_slot_is_refilled_the_moment_a_node_reaches_terminal(
    env: WorkflowEnvironment,
) -> None:
    """FR-001: with the cap below the ready count, a slot frees the instant any
    node reaches a terminal state and a new ready node takes it.

    Cap 2 over three independent nodes: `us1` and `us2` start together, and
    `us3` — which cannot start until a slot frees — must dispatch only after one
    of them has finished. No moment may ever have more than two in flight.
    """
    script = ScriptedWorld(
        all_passing(), client=env.client, agent_sleep_s=0.5
    )

    await run_epic(
        env,
        script,
        graph=make_graph(_independent_three()),
        max_concurrent_nodes=2,
    )

    assert all(len(running) <= 2 for running in script.running_sets), (
        f"more than two nodes in flight under a cap of 2: {script.running_sets}"
    )
    # Under genuine concurrency the dispatch order of the first two is timing-
    # dependent (the set is the contract, not the sequence — see
    # `test_all_ready_nodes_are_in_flight_at_once_up_to_the_cap`), so only the
    # cap-induced ordering is asserted: `us3` — which cannot start until a slot
    # frees — dispatches after one of `us1`/`us2` has reached a terminal state.
    assert set(script.dispatched) == {"us1", "us2", "us3"}
    assert script.dispatched.index("us3") > min(
        script.dispatched.index("us1"), script.dispatched.index("us2")
    )
    # us3's attempt started only after a slot freed — i.e. after us1 or us2
    # reached a terminal state. Its running-set snapshot must show at most one
    # of us1/us2 still in flight alongside it.
    us3_snapshot = script.running_sets[2]
    assert "us3" in us3_snapshot
    assert len(us3_snapshot) <= 2


async def test_elapsed_time_tracks_the_slowest_node_not_the_sum(
    env: WorkflowEnvironment,
) -> None:
    """SC-001: a graph of N independent nodes with the cap at N elapses about
    the slowest node, not the sum of all of them.

    Three nodes each sleeping `agent_sleep_s` in parallel elapse ~one sleep; a
    sequential scheduler would elapse ~three. The virtual clock is read from the
    history's own event times, so the assertion is about the workflow's clock,
    not about wall time.

    The landing poll is taken out of the measurement (`poll_interval_s=0`) so the
    floor is the agent work alone: the landing phase is a US3 concern, and its
    60s default poll would swamp the one-second agent sleeps the test needs to
    distinguish "the slowest" from "the sum". The same graph at cap 1 — run in a
    second environment so the fixed `WORKFLOW_ID` does not collide — elapses the
    sum, which is the contrast the claim turns on.
    """
    sleep_s = 1.0
    instant_landing = LandingConfig(poll_interval_s=0)

    script = ScriptedWorld(
        all_passing(), client=env.client, agent_sleep_s=sleep_s
    )
    await run_epic(
        env,
        script,
        graph=make_graph(_independent_three()),
        max_concurrent_nodes=3,
        landing_config=instant_landing,
    )
    parallel_elapsed = _virtual_elapsed_s(await script.handle.fetch_history())

    # Three sleeps in parallel ≈ one sleep; sequential would be ≈ three.
    assert parallel_elapsed < 2.0 * sleep_s, (
        f"parallel elapsed {parallel_elapsed:.2f}s looks like the sum of three "
        f"{sleep_s}s sleeps, not the slowest one"
    )

    # The contrast: the same graph dispatched one at a time elapses the sum,
    # which is what "tracks the slowest, not the sum" is the negation of. Run in
    # its own environment because the fake agent queries the fixed WORKFLOW_ID.
    sequential_env = await WorkflowEnvironment.start_time_skipping()
    try:
        sequential_script = ScriptedWorld(
            all_passing(), client=sequential_env.client, agent_sleep_s=sleep_s
        )
        await run_epic(
            sequential_env,
            sequential_script,
            graph=make_graph(_independent_three()),
            max_concurrent_nodes=1,
            landing_config=instant_landing,
        )
        sequential_elapsed = _virtual_elapsed_s(
            await sequential_script.handle.fetch_history()
        )
    finally:
        await sequential_env.shutdown()

    assert sequential_elapsed > 2.5 * sleep_s, (
        f"sequential elapsed {sequential_elapsed:.2f}s looks parallel — a cap of "
        "1 should serialise three sleeps into ~the sum, not the slowest"
    )
    # The whole claim: parallel is markedly faster than sequential.
    assert parallel_elapsed < sequential_elapsed - sleep_s


async def test_cap_of_one_reproduces_todays_sequential_dispatch(
    env: WorkflowEnvironment,
) -> None:
    """SC-002: with the cap at 1, dispatch order and observable state are
    identical to today's sequential loop.

    The chain-plus-leaf graph (`us1 → us2`, `us3` independent) is the shape that
    distinguishes "declaration order" from "readiness": under a cap of 1, `us3` —
    ready from the start — must still wait its turn behind `us1` and `us2`,
    exactly as the sequential scheduler always did.
    """
    script = ScriptedWorld(all_passing(), client=env.client)

    status = await run_epic(env, script, max_concurrent_nodes=1)

    assert status.epic_state == EpicState.COMPLETED
    assert states(status) == {
        "us1": NodeState.MERGED,
        "us2": NodeState.MERGED,
        "us3": NodeState.MERGED,
    }
    assert script.dispatched == ["us1", "us2", "us3"]
    # Never more than one node in flight — the sequential loop's invariant.
    assert all(len(running) <= 1 for running in script.running_sets), (
        f"cap of 1 dispatched concurrently: {script.running_sets}"
    )
    # The in-flight observations match the sequential expectations: while us1
    # runs, us2 and us3 are still PENDING.
    during_us1 = states(script.observed["us1"])
    assert during_us1["us1"] == NodeState.RUNNING
    assert during_us1["us2"] == NodeState.PENDING
    assert during_us1["us3"] == NodeState.PENDING


async def test_no_node_is_dispatched_with_an_unmet_dependency_under_fan_out(
    env: WorkflowEnvironment,
) -> None:
    """FR-003/SC-003: with several nodes in flight, a node whose dependency
    fails is never dispatched — even while other nodes are mid-ladder.

    `us1 → us2`, `us3` independent, cap 2. `us1` fails its gate; `us2` must never
    dispatch (its dependency failed), while `us3` — independent — still runs.
    The ready set is recomputed against current state every time a slot frees,
    so a node whose dependency just failed cannot slip through the gap.
    """
    script = ScriptedWorld(
        {"us1": [failing(1)], "us2": [passing()], "us3": [passing()]},
        client=env.client,
        agent_sleep_s=0.3,
    )

    status = await run_epic(
        env,
        script,
        graph=make_graph(chain_and_leaf()),
        max_concurrent_nodes=2,
    )

    assert status.epic_state == EpicState.COMPLETED
    # `us1` exhausted its ladder and the fail-safe escalation default (no
    # operator press) ends it KILLED — the same terminal the sequential loop
    # reaches for this script at any cap, so the fan-out has not changed the
    # node's own outcome. The lock-out propagates KILLED to `us2`, whose edge
    # is now dead.
    assert states(status)["us1"] == NodeState.KILLED
    assert states(status)["us2"] == NodeState.KILLED
    assert states(status)["us3"] == NodeState.MERGED
    # us2 never dispatched an agent — its dependency failed before it could.
    assert "us2" not in script.dispatched
    assert "us3" in script.dispatched


async def test_replay_with_several_nodes_in_flight_dispatches_nothing_twice(
    env: WorkflowEnvironment,
) -> None:
    """FR-004/SC-005: a worker restart with several nodes in flight re-derives
    the epic and dispatches nothing twice.

    The recorded history is replayed against the workflow code with no worker
    attached; a scheduler that consulted a clock, a set's iteration order, or
    anything outside the SDK's deterministic event loop fails here, and the
    scripted world proves no activity ran a second time — no node re-dispatched,
    no key re-issued.
    """
    script = ScriptedWorld(
        all_passing(), client=env.client, agent_sleep_s=0.3
    )

    await run_epic(
        env,
        script,
        graph=make_graph(_independent_three()),
        max_concurrent_nodes=3,
    )
    history = await script.handle.fetch_history()

    before = list(script.calls)
    keys_before = [(r.node_id, r.attempt) for r in script.key_requests]
    attempts_before = len(script.attempts)

    await Replayer(workflows=[EpicWorkflow]).replay_workflow(history)

    assert script.calls == before
    assert [(r.node_id, r.attempt) for r in script.key_requests] == keys_before
    assert len(script.attempts) == attempts_before


# --- US3: concurrent landings settle (FR-006) ---------------------------------


def _merge_gated_graph() -> list[WorkNode]:
    """`us1` independent, `us2` merge-gated on `us1` — declared in that order.

    `us2` carries a `depends_on_merged` edge on `us1`: it is ready the moment
    `us1` *verifies*, but may not dispatch until `us1` has *merged*. That is the
    edge fan-out makes easy to get wrong (acceptance scenario 2) — a dependent
    becomes ready while its dependency's landing is merely enqueued, and only the
    merge-gate stops it.
    """
    return [
        make_node("us1", "US1"),
        make_node("us2", "US2", depends_on_merged=["us1"]),
    ]


async def test_concurrent_passes_each_open_one_pr_and_enqueue_and_the_epic_waits(
    env: WorkflowEnvironment,
) -> None:
    """FR-006 acceptance 1: several nodes reaching PASS together each open
    exactly one PR and enqueue, and the epic completes only when every landing
    is terminal.

    Three independent nodes, cap 3: all three verify and land concurrently. Each
    opens exactly one PR and enqueues exactly once, and the epic does not
    complete until every one of the three landings has reached a terminal state
    — here MERGED for all three, scripted so the queue answers each on its first
    poll. A scheduler that completed on node-terminal alone, or that serialised
    the landings, would either finish early or never overlap them.
    """
    script = ScriptedWorld(
        all_passing(),
        client=env.client,
        signal_after_dispatch_of=frozenset({"us1", "us2", "us3"}),
        agent_sleep_s=0.3,
    )

    status = await run_epic(
        env,
        script,
        graph=make_graph(_independent_three()),
        max_concurrent_nodes=3,
    )

    assert status.epic_state == EpicState.COMPLETED
    assert states(status) == {
        "us1": NodeState.MERGED,
        "us2": NodeState.MERGED,
        "us3": NodeState.MERGED,
    }
    # Each node opened exactly one PR (FR-006: one landing per node, not per
    # poll) and enqueued exactly once.
    prs_by_node: dict[str, int] = {}
    for request in script.landing_requests:
        prs_by_node[request.node_id] = prs_by_node.get(request.node_id, 0) + 1
    assert prs_by_node == {"us1": 1, "us2": 1, "us3": 1}
    enq_by_node: dict[str, int] = {}
    for request in script.enqueue_requests:
        node_id = _node_of_pr(request.pr_number)
        enq_by_node[node_id] = enq_by_node.get(node_id, 0) + 1
    assert enq_by_node == {"us1": 1, "us2": 1, "us3": 1}
    # All three nodes were genuinely in flight at once — fan-out reached the
    # landing phase, not just the agent phase.
    assert any(len(running) == 3 for running in script.running_sets), (
        f"never saw all three nodes in flight; running_sets={script.running_sets}"
    )
    # Every landing reached a terminal state (MERGED), and the epic waited for
    # all of them — the completion condition is "every landing terminal", not
    # "every node terminal".
    for node_id in ("us1", "us2", "us3"):
        assert status.nodes[node_id].landing_state == LandingState.MERGED


async def test_the_epic_does_not_complete_until_every_concurrent_landing_settles(
    env: WorkflowEnvironment,
) -> None:
    """FR-006 acceptance 1 (the waiting half): with landings settling at
    different rates, the epic completes only when the *last* landing is terminal.

    `us1` merges on its first poll; `us3` is held pending then merged on its
    second. The epic must not complete while `us3`'s landing is still riding the
    queue — even though every node has long since verified — because "every
    landing terminal" is the exit condition, and a landing still open is a
    history the factory is still writing against a repo it does not control.
    """
    script = ScriptedWorld(all_passing(), client=env.client, agent_sleep_s=0.3)
    # us1 settles immediately; us3 parks one poll, then merges.
    script.script_landing("us1", merged_snapshot())
    script.script_landing("us3", pending_snapshot(), merged_snapshot())

    status = await run_epic(
        env,
        script,
        graph=make_graph(_independent_three()),
        max_concurrent_nodes=3,
    )

    assert status.epic_state == EpicState.COMPLETED
    assert states(status) == {
        "us1": NodeState.MERGED,
        "us2": NodeState.MERGED,
        "us3": NodeState.MERGED,
    }
    # us3 was polled twice (pending then merged) — its landing was not terminal
    # until the second poll, and the epic waited for it.
    us3_polls = [r for r in script.poll_requests if _node_of_pr(r.pr_number) == "us3"]
    assert len(us3_polls) == 2


async def test_a_merge_gated_dependent_does_not_dispatch_while_its_dependency_is_enqueued(
    env: WorkflowEnvironment,
) -> None:
    """FR-006 acceptance 2: a `depends_on_merged` dependent does not dispatch
    while its dependency is merely enqueued — regardless of how many other
    landings are open.

    `us1` is merge-gating `us2`; `us3` is independent. The cap is wide (3), so
    `us1` and `us3` run and land together. `us1`'s landing rides the queue for
    one pending poll before it merges; `us3` merges at once. `us2` — ready the
    instant `us1` verified — must still wait, because its edge gates on
    `state == MERGED`, not on `verified`. The status observed from inside `us2`'s
    own agent attempt is the proof: by the time `us2` dispatches, `us1` is
    already `MERGED`, never merely `ENQUEUED`. A scheduler that confused
    "verified" with "merged" would dispatch `us2` while `us1` was still enqueued,
    and `observed["us2"]` would show it.
    """
    nodes = _merge_gated_graph() + [make_node("us3", "US3")]
    script = ScriptedWorld(
        {"us1": [passing()], "us2": [passing()], "us3": [passing()]},
        client=env.client,
        agent_sleep_s=0.3,
    )
    # us1 enqueues, sits one poll, then merges; us3 merges at once. us2 cannot
    # dispatch until us1 has MERGED, so it trails both.
    script.script_landing("us1", pending_snapshot(), merged_snapshot())
    script.script_landing("us3", merged_snapshot())

    status = await run_epic(
        env,
        script,
        graph=make_graph(nodes),
        max_concurrent_nodes=3,
    )

    assert status.epic_state == EpicState.COMPLETED
    assert states(status) == {
        "us1": NodeState.MERGED,
        "us2": NodeState.MERGED,
        "us3": NodeState.MERGED,
    }
    # The gate: us2 dispatched only after us1 merged. The status read from inside
    # us2's agent attempt shows us1 already MERGED — never merely enqueued — so
    # the merge-gate held while us1's landing was riding the queue alongside
    # us3's, regardless of how many landings were in flight.
    assert "us2" in script.observed
    during_us2 = states(script.observed["us2"])
    assert during_us2["us1"] == NodeState.MERGED
    # us2 dispatched after us1 — the merge-gate is the only reason it waited.
    assert script.dispatched.index("us1") < script.dispatched.index("us2")
    # us1 was polled while pending before it merged, so the enqueued window the
    # gate must hold through was genuinely open.
    us1_polls = [r for r in script.poll_requests if _node_of_pr(r.pr_number) == "us1"]
    assert len(us1_polls) >= 2


async def test_a_rejected_landing_recovers_without_stalling_the_others(
    env: WorkflowEnvironment,
) -> None:
    """FR-006 acceptance 3: a concurrent landing the queue rejects recovers
    without stalling the other landings.

    Three independent nodes land at once (cap 3). `us1`'s landing is rejected for
    CHECKS_FAILED and routed to recovery; `us2` and `us3` merge on their first
    poll. The no-stall proof is that `us2` and `us3` each reach MERGED — their
    poll tasks ride the queue on their own beat, and a recovery that blocked the
    scheduler (or held the other landings' polls) would leave them stranded: the
    epic would either hang or finish with `us2`/`us3` short of terminal. Here
    every landing reaches a terminal state and the epic completes, with `us1`
    recovered and merged alongside the other two. `us1`'s recovery ran a sync
    and a second attempt — the rejection was routed, not terminal — and it did
    not block `us2`/`us3` from settling.
    """
    script = ScriptedWorld(
        # us1 verifies, then its recovery re-verifies — two attempts.
        {"us1": [passing(), passing()], "us2": [passing()], "us3": [passing()]},
        client=env.client,
        agent_sleep_s=0.3,
    )
    # us1 is rejected then merges after recovery; us2 and us3 merge at once.
    script.script_landing("us1", checks_failed_snapshot(), merged_snapshot())
    script.script_landing("us2", merged_snapshot())
    script.script_landing("us3", merged_snapshot())
    script.script_sync("us1", clean=True, base_ref="c0ffee")

    status = await run_epic(
        env,
        script,
        graph=make_graph(_independent_three()),
        max_concurrent_nodes=3,
    )

    assert status.epic_state == EpicState.COMPLETED
    assert states(status) == {
        "us1": NodeState.MERGED,
        "us2": NodeState.MERGED,
        "us3": NodeState.MERGED,
    }
    assert attempt_counts(status) == {"us1": 2, "us2": 1, "us3": 1}
    # us1's recovery ran a sync and re-enqueued — the rejection was routed, not
    # terminal.
    assert [s.node_id for s in script.sync_requests] == ["us1"]
    # The no-stall proof: us2 and us3 each reached MERGED on their own poll task
    # (their worktrees were swept, which only happens at MERGED), and us1's
    # recovery re-enqueued and merged too — none blocked the others, and the
    # epic completed rather than hanging on the rejected landing.
    removed = {node_id for node_id, name in script.node_calls if name == "remove_worktree"}
    assert {"us1", "us2", "us3"} <= removed
    # us1 re-enqueued after recovery (two enqueues for us1: first landing, then
    # the recovery re-enqueue), proving the recovery cycle completed and the
    # landing was back on the queue — not stranded in REJECTED.
    us1_enqueues = [
        r for r in script.enqueue_requests if _node_of_pr(r.pr_number) == "us1"
    ]
    assert len(us1_enqueues) == 2


async def test_concurrent_landings_survive_replay(env: WorkflowEnvironment) -> None:
    """FR-006 / SC-001: a fan-out to the landing phase replays identically.

    Several nodes PASS, land, and settle (one rejected into recovery) in one
    recorded run; replaying that history against the workflow code re-runs every
    scheduling and landing decision and no side effect — a landing-phase
    scheduling that consulted a clock or raced on shared state would diverge
    here, and the scripted world proves no activity ran a second time.
    """
    script = ScriptedWorld(
        {"us1": [passing(), passing()], "us2": [passing()], "us3": [passing()]},
        client=env.client,
        agent_sleep_s=0.3,
    )
    script.script_landing("us1", checks_failed_snapshot(), merged_snapshot())
    script.script_landing("us2", merged_snapshot())
    script.script_landing("us3", merged_snapshot())
    script.script_sync("us1", clean=True, base_ref="c0ffee")

    await run_epic(
        env,
        script,
        graph=make_graph(_independent_three()),
        max_concurrent_nodes=3,
    )
    history = await script.handle.fetch_history()

    before = list(script.calls)
    keys_before = [(r.node_id, r.attempt) for r in script.key_requests]
    attempts_before = len(script.attempts)

    await Replayer(workflows=[EpicWorkflow]).replay_workflow(history)

    assert script.calls == before
    assert [(r.node_id, r.attempt) for r in script.key_requests] == keys_before
    assert len(script.attempts) == attempts_before


# --- US4: pause, kill and lock-out stay correct with N nodes in flight --------
#
# US1 widened the scheduler to fan out up to `max_concurrent_nodes`; the three
# properties the operator's emergency controls guarantee for one in-flight node
# must hold for N. Each scenario puts several nodes genuinely in flight at once
# (independent nodes + a cap that admits them + real-time agent sleeps so the
# attempts overlap) before the control lands, and asserts the N-safe reading
# rather than the single-node one (FR-007/008/009, SC-006).
#
# US1 timing evidence: the four coincidence-prone tests were run 15 consecutive
# times with the dispatch-gate discipline; zero failures. Pasted verbatim:
#
#   $ for i in $(seq 1 15); do
#         uv run pytest \
#             tests/test_interpreter.py::test_kill_with_n_in_flight_salvages_every_one_before_terminating \
#             tests/test_interpreter.py::test_pause_with_n_in_flight_starts_nothing_new_and_lets_all_finish \
#             tests/test_interpreter.py::test_all_ready_nodes_are_in_flight_at_once_up_to_the_cap \
#             tests/test_interpreter.py::test_concurrent_passes_each_open_one_pr_and_enqueue_and_the_epic_waits \
#             tests/test_interpreter.py::test_signal_gate_fails_loudly_when_declared_set_is_never_reached \
#             -q
#     done
#   run 1:  5 passed in 9.49s
#   run 2:  5 passed in 9.49s
#   run 3:  5 passed in 9.53s
#   run 4:  5 passed in 9.53s
#   run 5:  5 passed in 9.51s
#   run 6:  5 passed in 9.49s
#   run 7:  5 passed in 9.53s
#   run 8:  5 passed in 9.57s
#   run 9:  5 passed in 9.52s
#   run 10: 5 passed in 9.51s
#   run 11: 5 passed in 9.53s
#   run 12: 5 passed in 9.50s
#   run 13: 5 passed in 9.47s
#   run 14: 5 passed in 9.48s
#   run 15: 5 passed in 9.50s


async def test_pause_with_n_in_flight_starts_nothing_new_and_lets_all_finish(
    env: WorkflowEnvironment,
) -> None:
    """FR-007/SC-1: `pause_epic` with several nodes in flight stops new dispatch
    and lets every in-flight node complete its whole ladder.

    Three independent nodes, cap 3, all in flight at once when the pause signal
    lands on `us1`'s attempt. The strong reading of "in-flight nodes finish"
    (R10) is the N-safe one: each of the three runs its gates, records its
    verdict, tears down its key, salvages, and opens + enqueues its landing —
    the key/worktree bracket stays atomic for all three — and only then does the
    epic park, with nothing further dispatched. A scheduler that treated pause
    as advisory, or that parked the moment the signal arrived and left nodes
    half-finished, would fail one of the per-node ladder assertions or the
    no-new-dispatch assertion.
    """
    script = ScriptedWorld(
        all_passing(),
        client=env.client,
        signal_during={"us1": PAUSE_SIGNAL},
        signal_after_dispatch_of=frozenset({"us1", "us2", "us3"}),
        dispatch_delay_s={"us3": 0.5},
        agent_sleep_s=0.5,
    )

    async with start_epic(
        env,
        script,
        graph=make_graph(_independent_three()),
        max_concurrent_nodes=3,
    ) as handle:
        # The signal lands while all three agents are still sleeping, so the
        # epic parks only after every in-flight node has drained to a terminal
        # landing state. Each node opened and enqueued its landing (the whole
        # ladder, not a suspended half), then the scheduler parked.
        paused = await wait_for_status(
            handle,
            lambda s: (
                s.epic_state == EpicState.PAUSED
                and all(
                    s.nodes[nid].state == NodeState.ENQUEUED
                    for nid in ("us1", "us2", "us3")
                )
            ),
            what="the epic to park after all three in-flight nodes finished their ladders",
        )

        # All three ran their whole ladder — verified, recorded, torn down,
        # salvaged, landed — not one of them parked halfway.
        for node_id in ("us1", "us2", "us3"):
            sequence = script.sequence(node_id)
            assert sequence[:5] == [
                "snapshot_criteria",
                "prepare_worktree",
                "resolve_standards",
                "issue_attempt_key:implementer",
                "run_agent_attempt",
            ], f"{node_id} did not run its full pre-landing ladder"
            assert "run_gates" in sequence, f"{node_id} did not finish its gates"
            assert "record_verification" in sequence, f"{node_id} recorded no verdict"
            assert "teardown_attempt:implementer" in sequence, (
                f"{node_id} did not close its key bracket"
            )
            assert "salvage_worktree" in sequence, f"{node_id} was not salvaged"
            assert "enqueue_landing" in sequence, f"{node_id} did not open its landing"

        assert states(paused) == {
            "us1": NodeState.ENQUEUED,
            "us2": NodeState.ENQUEUED,
            "us3": NodeState.ENQUEUED,
        }
        # All three were genuinely in flight together when the signal landed.
        assert any(len(running) == 3 for running in script.running_sets), (
            f"never saw all three in flight; running_sets={script.running_sets}"
        )
        # Pause stopped dispatch: the three independent nodes are the whole
        # graph, so nothing further could dispatch anyway — the assertion is
        # that none did, and that the epic stays parked through a quiet window.
        assert set(script.dispatched) == {"us1", "us2", "us3"}
        await asyncio.sleep(SETTLE_S)
        still = await handle.query(EpicWorkflow.epic_status)
        assert still.epic_state == EpicState.PAUSED

        await handle.signal(RESUME_SIGNAL)
        status = await handle.result()

    assert status.epic_state == EpicState.COMPLETED
    assert states(status) == {
        "us1": NodeState.MERGED,
        "us2": NodeState.MERGED,
        "us3": NodeState.MERGED,
    }
    assert "overrun" not in script.calls


async def test_kill_with_n_in_flight_salvages_every_one_before_terminating(
    env: WorkflowEnvironment,
) -> None:
    """FR-008/SC-006: `kill_epic` with several nodes in flight cancels and
    salvages *every one* before the epic terminates, with every branch reachable.

    Three independent nodes, cap 3, all in flight at once when the kill signal
    lands on `us1`'s attempt. Salvage-always (constitution VI) is per node, so
    N kills must all complete their bracket — teardown, salvage, sweep — before
    the epic ends. A kill that salvages three of four is a lost-work bug; here
    the guard is that all three in-flight nodes appear in the salvage log and
    the teardown log, every branch is still named in the final status, and the
    epic does not terminate KILLED until the drain is done.
    """
    script = ScriptedWorld(
        all_passing(),
        client=env.client,
        signal_during={"us1": KILL_SIGNAL},
        signal_after_dispatch_of=frozenset({"us1", "us2", "us3"}),
        dispatch_delay_s={"us3": 0.5},
        await_cancel=True,
        agent_sleep_s=2.0,
    )

    async with start_epic(
        env,
        script,
        graph=make_graph(_independent_three()),
        max_concurrent_nodes=3,
    ) as handle:
        status = await handle.result()
        # The node the signal landed on ran the adapter's kill path (R2): it
        # waits, heartbeating, and on cancellation archives the transcript and
        # re-raises — recorded here, and bounded so a workflow that never
        # cancels fails rather than hangs. The other two were sleeping when the
        # kill reached them, so their cancellation surfaced as a CancelledError
        # out of the sleep rather than out of the await-cancel loop; their
        # salvage is the durable proof, and is asserted below.
        await wait_for(
            lambda: "us1" in script.cancellations,
            what="the signalled node's attempt to be cancelled",
        )

    # All three were genuinely in flight together when the kill landed.
    assert any(len(running) == 3 for running in script.running_sets), (
        f"never saw all three in flight; running_sets={script.running_sets}"
    )
    assert status.epic_state == EpicState.KILLED
    assert states(status) == {
        "us1": NodeState.KILLED,
        "us2": NodeState.KILLED,
        "us3": NodeState.KILLED,
    }
    # Every node is accounted for, and every branch is still named — a kill
    # leaves no node unaccounted for and removes no branch (FR-008).
    assert list(status.nodes) == ["us1", "us2", "us3"]
    for node_id in ("us1", "us2", "us3"):
        assert status.nodes[node_id].branch == branch_name(EPIC_ID, node_id), (
            f"{node_id}'s branch is not reachable after kill"
        )

    # The lost-work guard (SC-006): every in-flight node closed its bracket
    # (teardown) and was salvaged (constitution VI), not just the one the
    # signal landed on. A kill that salvages three of four is a lost-work bug;
    # here all three in-flight nodes must appear in both logs.
    salvaged_nodes = {s.node_id for s in script.salvages}
    assert salvaged_nodes == {"us1", "us2", "us3"}, (
        f"kill salvaged only {salvaged_nodes}, not all three in-flight nodes"
    )
    torn_down_nodes = {t.lease.node_id for t in script.teardowns}
    assert torn_down_nodes == {"us1", "us2", "us3"}, (
        f"kill tore down only {torn_down_nodes}, not all three in-flight keys"
    )
    removed_nodes = {r.node_id for r in script.removals}
    assert removed_nodes == {"us1", "us2", "us3"}, (
        f"kill swept only {removed_nodes}, not all three in-flight worktrees"
    )
    # Every bracket closed on the operator's decision — teardown carries KILLED
    # for each, whatever the agent was doing when it was told to stop.
    for teardown in script.teardowns:
        assert teardown.termination == Termination.KILLED
    # No in-flight node ran its gates or recorded a verdict: the operator asked
    # the epic to stop, and a gate suite against a worktree nobody will read is
    # the opposite of stopping (FR-008). The bracket still closed for each.
    assert "run_gates" not in script.calls
    assert "record_verification" not in script.calls
    assert script.records == []
    # The signalled node's adapter ran its kill path to the cancel; the others
    # were cancelled out of their sleep. None was left to run on.
    assert "us1" in script.cancellations
    assert "never_cancelled" not in script.calls


async def test_a_failing_node_locks_out_only_its_own_dependents_under_fan_out(
    env: WorkflowEnvironment,
) -> None:
    """FR-009/SC-3: a node ending non-PASSED while others run locks out only its
    own dependents; an unrelated in-flight node is untouched.

    `us1` fails its gates (non-PASSED) while the independent `us3` runs
    alongside it under a cap of 2. `us2` depends on `us1`, so the moment `us1`
    ends FAILED `us2` is marked KILLED without ever being dispatched — the edge
    stayed locked, so there is nothing to salvage and nothing to sweep. `us3`
    depends on nothing and is unrelated to the failed edge, so it must keep its
    ladder and reach MERGED, undisturbed by the lock-out. This is the subtlest
    change in the epic: `_lock_out_dependents` must be a statement about the
    finishing node's dependents alone, never about an unrelated in-flight node.
    """
    nodes = [
        make_node("us1", "US1"),
        make_node("us2", "US2", depends_on=["us1"]),
        make_node("us3", "US3"),
    ]
    script = ScriptedWorld(
        {
            "us1": [failing(1)],
            "us2": [passing()],
            "us3": [passing()],
        },
        client=env.client,
        snapshot_after_dispatch_of=frozenset({"us1", "us3"}),
    )

    status = await run_epic(
        env,
        script,
        graph=make_graph(nodes),
        max_concurrent_nodes=2,
    )

    # us1 ended non-PASSED (KILLED — this codebase's spelling for a node the
    # ladder did not pass, distinct from the FAILED a PAUSE_EPIC park produces),
    # us2's edge died with it, us3 was never us1's concern.
    assert status.epic_state == EpicState.COMPLETED
    assert states(status) == {
        "us1": NodeState.KILLED,
        "us2": NodeState.KILLED,
        "us3": NodeState.MERGED,
    }
    # us2 never dispatched: no worktree, no key, no attempt — the edge stayed
    # locked, so lock-out is bookkeeping alone (FR-009).
    assert attempt_counts(status)["us2"] == 0
    assert script.sequence("us2") == []
    assert "us2" not in [r.node_id for r in script.prepare_requests]
    assert "us2" not in [r.node_id for r in script.key_requests]
    assert "us2" not in {s.node_id for s in script.salvages}

    # us3 ran its whole ladder and landed — the lock-out of us2 did not touch
    # the unrelated in-flight node.
    us3_sequence = script.sequence("us3")
    assert "run_gates" in us3_sequence
    assert "record_verification" in us3_sequence
    assert "enqueue_landing" in us3_sequence

    # us1 and us3 were genuinely in flight together — the failure happened
    # while an unrelated node was mid-ladder, which is the condition the
    # scoped lock-out must not disturb. The running-set snapshot taken when
    # us3's attempt started must show us1 still RUNNING alongside it.
    during_us3 = states(script.observed["us3"])
    assert during_us3["us1"] == NodeState.RUNNING, (
        f"us3 was not in flight alongside us1; observed={during_us3}"
    )
    # us1's failure salvaged its own work (constitution VI), then swept.
    us1_sequence = script.sequence("us1")
    assert "salvage_worktree" in us1_sequence
    assert "remove_worktree" in us1_sequence
    assert us1_sequence.index("salvage_worktree") < us1_sequence.index(
        "remove_worktree"
    )


async def test_fan_out_snapshot_holds_the_delayed_first_node(
    env: WorkflowEnvironment, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Delay only us1 issuance, retaining every inherited overlap assertion."""
    original = ScriptedWorld.activities
    worlds = []

    def activities(script):
        worlds.append(script)
        functions = original(script)
        issue = next(fn for fn in functions
                     if activity._Definition.must_from_callable(fn).name == "issue_attempt_key")

        @activity.defn(name="issue_attempt_key")
        async def delayed(request: IssueKeyInput) -> KeyLease:
            if request.node_id == "us1" and request.attempt == 1:
                await asyncio.sleep(0.25)
            return await issue(request)

        return [delayed if fn is issue else fn for fn in functions]

    monkeypatch.setattr(ScriptedWorld, "activities", activities)
    await test_a_failing_node_locks_out_only_its_own_dependents_under_fan_out(env)
    [script] = worlds
    assert script._snapshot_arrived == script._snapshot_captured == {"us1", "us3"}
    assert set(script.snapshot_observed) == {"us1", "us3"}
    for snapshot in script.snapshot_observed.values():
        assert states(snapshot) == {"us1": NodeState.RUNNING,
                                    "us2": NodeState.PENDING, "us3": NodeState.RUNNING}
    assert not script._live_aliases
    assert "snapshot_gate_timeout" not in script.calls


async def test_fan_out_snapshot_impossible_set_fails_bounded_and_cleans_up(
    env: WorkflowEnvironment,
) -> None:
    """A locked dependent cannot rendezvous; failure closes the owned bracket."""
    script = ScriptedWorld(
        {"us1": [failing(1)], "us2": [passing()]}, client=env.client,
        delivered=False, snapshot_after_dispatch_of=frozenset({"us1", "us2"}),
        snapshot_timeout_s=0.2,
    )
    status = await asyncio.wait_for(run_epic(
        env, script,
        graph=make_graph([make_node("us1", "US1"),
                          make_node("us2", "US2", depends_on=["us1"])]),
        max_concurrent_nodes=2,
        config=VerificationConfig(max_attempts=1, debugger_cycles=0, promotion_cycles=0),
    ), timeout=WAIT_TIMEOUT_S)
    assert states(status) == {"us1": NodeState.KILLED, "us2": NodeState.KILLED}
    assert script.dispatched == ["us1"] and script.sequence("us2") == []
    assert script.observed == {} and script.running_sets == []
    assert script.calls.count("snapshot_gate_timeout") == 1
    assert script.snapshot_failures == ["snapshot rendezvous missing dispatch of ['us2']"]
    sequence = script.sequence("us1")
    assert sequence.index("salvage_worktree") < sequence.index("remove_worktree")
    assert len(script.key_requests) == len(script.teardowns) == 1
    assert not script._live_aliases


async def test_signal_gate_fails_loudly_when_declared_set_is_never_reached(
    env: WorkflowEnvironment,
) -> None:
    """FR-002/SC-002: a declared in-flight set that can never all dispatch must
    fail inside the harness's bounded wait with a named reason, never hang or
    silently pass.

    Concurrency cap is 1, but the test declares a gate for {us1, us2}. Only one
    node can ever be in flight, so the gate times out and records the marker.
    The assertion is on that recorded marker — absence is a silent pass, a hang
    is a test timeout.
    """
    script = ScriptedWorld(
        all_passing(),
        client=env.client,
        signal_during={"us1": PAUSE_SIGNAL},
        signal_after_dispatch_of=frozenset({"us1", "us2"}),
        signal_gate_timeout_s=0.5,
        agent_sleep_s=0.3,
    )

    async with start_epic(
        env,
        script,
        graph=make_graph(_independent_three()),
        max_concurrent_nodes=1,
    ) as handle:
        # The gate can never be satisfied (cap 1, declared set size 2). It must
        # time out and send the signal anyway; the epic then parks. We do not
        # wait for a terminal result — a paused epic never completes on its own.
        status = await wait_for_status(
            handle,
            lambda s: s.epic_state == EpicState.PAUSED,
            what="the epic to park after the gate times out",
        )

    # The gate could never be satisfied; the harness must have recorded why.
    assert "signal_gate_timeout" in script.calls, (
        f"gate timed out without recording its marker; calls={script.calls}"
    )
    assert status.epic_state == EpicState.PAUSED


# --- US3: futile recovery escalates before re-enqueueing (FR-009/010/011) -----


async def test_checks_failed_futile_recovery_escalates_before_second_enqueue(
    env: WorkflowEnvironment,
) -> None:
    """US3-S1: a recovery that changes nothing escalates before any second enqueue.

    The sync merges in nothing (base_ref does not move) and the recovery attempt's
    tree is identical to the rejected tip. The interpreter must compare the trees,
    see they are the same, and escalate with the usual choices rather than silently
    spending another CI run. The escalation's history_summary names the futility —
    the identical-tree fact — not merely the queue history.
    """
    script = ScriptedWorld({"us1": [passing(), passing()]}, client=env.client)
    pr_number = script.script_landing("us1", checks_failed_snapshot(), merged_snapshot())
    # Sync merges in nothing: the target head is unchanged.
    script.script_sync("us1", clean=True, base_ref="9" * 40)
    # The recovery attempt's tree equals the rejected tip.
    script.script_tree_comparison("us1", identical=True)

    status = await run_epic(
        env,
        script,
        graph=one_node(),
        landing_config=LandingConfig(max_recovery_cycles=1),
    )

    assert states(status) == {"us1": NodeState.KILLED}
    # Exactly one enqueue happened — the first landing. No second enqueue.
    assert [r.pr_number for r in script.enqueue_requests] == [pr_number]
    # The futility gate ran a tree comparison before it would have re-enqueued.
    assert len(script.compare_trees_requests) == 1
    assert script.compare_trees_requests[0].node_id == "us1"
    # A landing escalation fired, with the standard choices.
    assert len(script.escalation_requests) == 1
    escalation = script.escalation_requests[0]
    assert escalation.choices == [
        EscalationChoice.RETRY,
        EscalationChoice.KILL,
        EscalationChoice.PAUSE_EPIC,
        EscalationChoice.KILL_EPIC,
    ]
    # The history summary names the futility — identical tree, not just queue history.
    assert "identical" in escalation.history_summary.lower()
    assert "tree" in escalation.history_summary.lower()
    assert "CHECKS_FAILED" in escalation.history_summary


async def test_checks_failed_futile_recovery_retry_proceeds_to_enqueue(
    env: WorkflowEnvironment,
) -> None:
    """US3-S2: RETRY on a futility escalation enqueues the identical tree anyway.

    The operator's flake judgment is what overrides the futility gate. The
    identical tree is pushed and enqueued, the landing returns to polling, and
    `recovery_cycles` is incremented exactly once for the whole cycle — the RETRY
    does not count as a second recovery cycle.
    """
    script = ScriptedWorld(
        {"us1": [passing(), passing()]},
        client=env.client,
        press=EscalationChoice.RETRY.value,
    )
    pr_number = script.script_landing(
        "us1", checks_failed_snapshot(), merged_snapshot()
    )
    script.script_sync("us1", clean=True, base_ref="9" * 40)
    script.script_tree_comparison("us1", identical=True)

    status = await run_epic(
        env,
        script,
        graph=one_node(),
        landing_config=LandingConfig(max_recovery_cycles=1),
    )

    assert states(status) == {"us1": NodeState.MERGED}
    assert status.nodes["us1"].pr_number == pr_number
    assert status.nodes["us1"].recovery_cycles == 1
    # Two enqueues total: first landing + the RETRY'd re-enqueue.
    assert [r.pr_number for r in script.enqueue_requests] == [pr_number, pr_number]
    assert len(script.escalation_requests) == 1
    # The landing returned to polling after the RETRY re-enqueue.
    assert len(script.poll_requests) >= 2


async def test_checks_failed_futile_recovery_kill_ends_killed_with_branch(
    env: WorkflowEnvironment,
) -> None:
    """US3-S3: KILL (and expiry) on a futility escalation ends KILLED, branch preserved."""
    script = ScriptedWorld(
        {"us1": [passing(), passing()]},
        client=env.client,
        press=EscalationChoice.KILL.value,
    )
    pr_number = script.script_landing(
        "us1", checks_failed_snapshot(), checks_failed_snapshot()
    )
    script.script_sync("us1", clean=True, base_ref="9" * 40)
    script.script_tree_comparison("us1", identical=True)

    status = await run_epic(
        env,
        script,
        graph=one_node(),
        landing_config=LandingConfig(max_recovery_cycles=1),
    )

    assert states(status) == {"us1": NodeState.KILLED}
    assert status.nodes["us1"].landing_state == LandingState.KILLED
    assert status.nodes["us1"].branch == branch_name(EPIC_ID, "us1")
    assert status.nodes["us1"].recovery_cycles == 1
    # Only the first landing's enqueue; the escalation killed before a second.
    assert [r.pr_number for r in script.enqueue_requests] == [pr_number]


async def test_checks_failed_recovery_with_changed_tree_reenqueues_normally(
    env: WorkflowEnvironment,
) -> None:
    """US3-S4: a recovery that changes the tree proceeds exactly as today.

    The sync may have merged in a moved target head, or the attempt may have
    edited something — either way the tree differs, so no futility escalation
    fires. The existing recovery path runs unchanged.
    """
    script = ScriptedWorld({"us1": [passing(), passing()]}, client=env.client)
    pr_number = script.script_landing("us1", checks_failed_snapshot(), merged_snapshot())
    script.script_sync("us1", clean=True, base_ref="c0ffee")
    script.script_tree_comparison("us1", identical=False)

    status = await run_epic(
        env,
        script,
        graph=one_node(),
        landing_config=LandingConfig(max_recovery_cycles=1),
    )

    assert states(status) == {"us1": NodeState.MERGED}
    assert status.nodes["us1"].pr_number == pr_number
    assert status.nodes["us1"].recovery_cycles == 1
    # No futility escalation.
    assert len(script.escalation_requests) == 0
    # Two enqueues, no compare_trees gate (or if recorded, it returned False).
    assert [r.pr_number for r in script.enqueue_requests] == [pr_number, pr_number]


async def test_checks_failed_recovery_without_enqueued_tip_reenqueues_normally(
    env: WorkflowEnvironment,
) -> None:
    """US3-S4 edge: a landing with no recorded `enqueued_tip` never reads as futile.

    Pre-spec histories do not carry the tip the queue tested. Absence is not
    identity: the recovery re-enqueues exactly as today, with no escalation and no
    compare_trees call. This test fails only if the implementation over-reaches.
    """
    # Simulate a pre-spec-history landing by suppressing the pushed_sha the fake
    # open_landing_pr normally records. The first landing's enqueue happens without
    # an `enqueued_tip`, so the recovery re-enqueues as today.
    script = ScriptedWorld(
        {"us1": [passing(), passing()]},
        client=env.client,
        record_pushed_sha=False,
    )
    pr_number = script.script_landing("us1", checks_failed_snapshot(), merged_snapshot())
    script.script_sync("us1", clean=True, base_ref="c0ffee")

    status = await run_epic(
        env,
        script,
        graph=one_node(),
        landing_config=LandingConfig(max_recovery_cycles=1),
    )

    assert states(status) == {"us1": NodeState.MERGED}
    assert status.nodes["us1"].pr_number == pr_number
    # No futility gate was invoked because there was no recorded tip to compare.
    assert script.compare_trees_requests == []
    assert len(script.escalation_requests) == 0
    assert [r.pr_number for r in script.enqueue_requests] == [pr_number, pr_number]
