"""The interpreter: one workflow, any graph, driven to a terminal state.

This is the component the other two were built for. `EpicWorkflow` has no
knowledge of any particular epic: it reads a `WorkGraph`, and everything it then
does — which node runs, when an edge opens, how many attempts a failure buys, who
gets paged — comes out of that data and out of the two pure decision functions
002 already ships (D-002). There is one workflow type in the factory, and adding
a node type or a dependency edge is a change to a JSON file, never to this file.

Its shape is `contracts/workflow.md`, which in turn *composes*
`specs/002-verification-gating/contracts/verification-flow.md` — the reference
loop 002 wrote out and proved under time skipping, here made production and
wrapped in the two things a per-node loop could not own: scheduling, and the
worktree lifecycle.

Seven orderings are this module's own contribution, and each is load-bearing:

1. **Resolve the whole graph before dispatching any of it** (FR-002). A cycle, a
   dangling edge, an unknown persona, a persona with no timeout: all of them fail
   the epic at its first step, with the offending node named, before a key exists
   to be spent or a worktree to be swept. The registry read that validates is the
   same snapshot every node is later dispatched from, so an operator editing
   `personas.yaml` mid-epic changes the *next* epic (002's criteria discipline,
   applied to routing).

2. **An edge opens on a PASS and on nothing else** (FR-003, SC-002). The ladder's
   `NextAction.PASSED` is the only thing that marks a node PASSED, and a node is
   only dispatched once every dependency holds that state. The converse is
   enforced eagerly rather than lazily: the moment a node ends FAILED or KILLED,
   every node that transitively depended on it is marked KILLED *without being
   dispatched*, so "the epic ran out of ready nodes" and "the epic finished" are
   the same condition and there is no path where an unmet dependency is merely
   not-yet-satisfied.

3. **Record before acting** (FR-004, SC-003). One `issue_attempt_key` opens every
   attempt and one `teardown_attempt` closes it carrying the adapter's
   termination; `record_verification` lands before anything reads the verdict —
   before a retry prompt is built, before an operator is paged, before a worktree
   is swept. The escalation a human answers is assembled from those rows, so an
   ordering that acted first would page them about attempts the store has no
   record of.

4. **Salvage, then sweep, on every path out of a node** (constitution VI,
   SC-004). Pass, gate failure, timeout, kill, escalation-expiry: each ends with
   a salvage commit carrying the attempt number and the termination the adapter
   classified, and only then is the worktree removed. Once `.factory/` is swept
   the branch is the only account of the attempt, so it has to be enough.

5. **The adapter's termination never shortcuts verification** (FR-012). A
   TIMEOUT or AGENT_ERROR attempt runs the gates exactly like a clean one: the
   worktree may hold salvageable work, and no agent-side signal — an exit code
   included — is allowed to decide a node in either direction. The termination
   travels to teardown and to the salvage subject, and nowhere else.

6. **The steering wheel turns the scheduler, not the node** (FR-008). `pause`
   stops dispatch and nothing else: every node already in flight keeps its whole
   ladder, because each key lease and worktree is one bracket and suspending a
   node halfway through would leave a key issued against work nobody is doing.
   With N in flight the scheduler drains every in-flight task to its terminal
   state — reaping each, applying the lock-out its ending demands — *before* it
   parks, so the sentence stays true of N rather than being quietly reinterpreted
   to one (FR-007). `kill` is the single exception and the only path that
   interrupts an attempt — it cancels the adapter (whose KILLED path archives the
   transcript first, R2), closes the bracket the attempt opened, salvages and
   sweeps, and then marks every node the epic never reached KILLED, so a killed
   epic still accounts for its whole graph. With N in flight the same drain runs
   for kill: each in-flight node closes its own bracket on the way out (the
   `_kill_requested` flag each `_attempt` polls), so salvage runs per node and a
   kill that salvages some-but-not-all is a lost-work bug the drain prevents
   (FR-008). `_lock_out_dependents` is scoped to the finishing node's edge: it
   only ever marks a `PENDING` node whose *own* dependency is unreachable, so an
   unrelated in-flight node (RUNNING, never PENDING) is never touched (FR-009).
   A `PAUSE_EPIC` press is where the two meet: the ladder can only end the node,
   so the node parks WAITING_OPERATOR — salvaged, swept, and distinguishable from
   the node an operator abandoned — and the epic-level half of that answer,
   stopping the scheduler, is supplied here. A cancel from Temporal is a `kill`
   that arrives another way.

7. **The judge is asked last, and only while it can still change the answer**
   (FR-003, 002's flow invariant 2). Repositories may put the cheap output check
   before gates; when they do, a refusal skips the suite and a passing suite is
   followed by the same check again so gate residue cannot escape it.
   `judge_required` is the guard: gates green, the final output check passed,
   criteria carrying acceptance scenarios. Only then is the
   worktree's patch read — by an activity, because workflow code touches nothing
   — and only then is a key minted. That key is the judge's own, for persona
   `judge` and constrained to that persona's aliases, so scoring is spend
   attributed to the scorer (constitution V); it is torn down whatever the call
   did, an outage included. A judge that stayed down through the workflow's own
   retry budget never passes: its attempt is recorded FAIL with
   `judge_unavailable` and held for an operator to re-score, on the ladder, in a
   landing's recovery and for a hand-back alike (D-124, D-138).

The debugger cycle runs on the node's own resolved alias and deadline for the
same reason — the registry snapshot covers graph nodes — but its key is minted
for persona `debugger`, so the cycle's spend is attributed to the debugger rather
than to the node's implementer (constitution V).

Everything here is pure decision-making over recorded results: no filesystem, no
clock but `workflow.now()`, no randomness but `workflow.uuid4()`, and no
scheduling input but graph declaration order and node state (constitution IV,
R10). That is what makes replay re-derive the epic without re-dispatching any of
it (SC-001), and what makes `pause` durable without a line of persistence code
(R1) — a signal is a history event, and replay rebuilds the flag.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import sys
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Sequence

from temporalio import workflow
from temporalio.common import RetryPolicy, VersioningBehavior
from temporalio.exceptions import (
    ActivityError,
    ApplicationError,
    ChildWorkflowError,
    TimeoutError as ActivityTimeoutError,
    TimeoutType,
    is_cancelled_exception,
)

with workflow.unsafe.imports_passed_through():
    from factory.activities.agent_activities import (
        AGENT_LAUNCH_FAILED,
        ArchiveAndClearRemoteBranchInput,
        BUILDER_READINESS_REFUSAL,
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
        archive_and_clear_remote_branch,
        load_prompt_sources,
        prepare_worktree,
        prove_spec_revision,
        read_worktree_diff,
        ref_conflict_facts,
        remove_worktree,
        resolve_graph,
        resolve_persona,
        resolve_standards,
        run_agent_attempt,
        salvage_worktree,
    )
    from factory.activities.merge_activities import (
        LANDING_REF_CONFLICT,
        CompareTreesInput,
        DisableAutoMergeInput,
        DisableResult,
        EnqueueLandingInput,
        FetchCheckFailureInput,
        OpenLandingPrInput,
        OpenLandingPrResult,
        PollLandingInput,
        PrepareLandingPrInput,
        SyncLandingBranchInput,
        ValidateTargetRepoInput,
        compare_trees,
        disable_auto_merge,
        enqueue_landing,
        fetch_check_failure,
        open_landing_pr,
        poll_landing,
        prepare_landing_pr,
        sync_landing_branch,
        validate_target_repo,
    )
    from factory.activities.notify_activities import (
        QUESTION_TIMEOUT_S,
        ExpireEscalationInput,
        expire_escalation,
    )
    from factory.notify.service import EXTERNAL_COMPLETION_SIGNAL
    from factory.escalation.question import (
        QuestionRequest,
        QuestionWorkflow,
    )
    from factory.escalation.workflow import (
        OUTCOME_ANSWERED as ESCALATION_ANSWERED,
        OUTCOME_EXPIRED as ESCALATION_EXPIRED,
        EscalationOutcome,
        EscalationRequest,
        EscalationWorkflow,
        child_correlation_id,
    )
    from factory.activities.usage_activities import (
        IssueKeyInput,
        TeardownInput,
        issue_attempt_key,
        poll_usage,
        teardown_attempt,
    )
    from factory.activities.verify_activities import (
        JUDGE_UNAVAILABLE,
        SUBSCRIPTION_OUTAGE,
        CheckOutputInput,
        DetectQuestionInput,
        RecordExternalCompletionInput,
        RecordVerificationInput,
        RunGatesInput,
        CaptureAttemptEvidenceInput,
        capture_attempt_evidence,
        RunJudgeInput,
        SnapshotCriteriaInput,
        check_output,
        detect_operator_question_activity,
        dispatched_spec_directory,
        record_external_completion,
        record_verification,
        run_gates,
        run_judge,
        snapshot_criteria,
    )
    from factory.attestation.models import GitFileChange, RungSelection
    from factory.activities.attestation_activities import (CollectPacketEvidenceInput, FinalizeAttemptPacketInput,
        FinalizeEpicPacketInput, PacketNode, collect_packet_evidence, finalize_attempt_packet, finalize_epic_packet,
        CollectLandedEvidenceInput, collect_landed_evidence)
    from factory.activities.observability_activities import (
        FinalizeObservabilityInput,
        finalize_observability_bundle,
    )
    from factory.observability.bundle import (
        BundleEvent,
        BundleInput,
        BundleNode,
        redact_bundle_input,
    )
    from factory.mergequeue.classify import classify
    from factory.mergequeue.models import (
        CheckFailure,
        Landing,
        LandingConfig,
        LandingState,
        ObservedOutcome,
        PrSnapshot,
        QueueOutcome,
        RejectionCause,
        TargetRepoProfile,
    )
    from factory.mergequeue.rejection import rejection_cause
    from factory.notify.messages import (
        UnansweredAttempt,
        render_history,
        render_landing_history,
    )
    from factory.usage.models import KeyLease, Termination, UsageSnapshot
    from factory.verify.diffbounds import DIFF_REFUSAL_THRESHOLD
    from factory.verify.judge import gateway_timeout_s
    from factory.verify.ladder import (
        DEBUGGER_PERSONA,
        ExhaustedBound,
        boundary_bound_spent,
        exhausted_bound,
        grant_produces_work,
        is_unoffered,
        next_action,
        offered_choices,
        pre_agent_bound_spent,
        rung_personas,
        uncharged_reason_for,
        usage_window_bound_spent,
        usage_window_exhaustion,
    )
    from factory.versioning import workflow_versioning_behavior
    # Recorded persona validation imports the scorer's effort catalog. Keep
    # that transport module outside the workflow sandbox, like the activities
    # that call it, so replay cannot replace the host package's transport with
    # a sandbox copy (and disconnect the activity's scoring seam).
    import factory.verify.codex_judge
    from factory.verify.models import (
    FrozenCompleteInput, ReviewBinding, CompleteInputEvidence, CompleteInputRefused,
        UNKNOWN_BASE_REF,
        UNKNOWN_BUILDER,
        UNCHARGED_ANSWERED_QUESTION,
        UNCHARGED_USAGE_WINDOW,
        UNRESOLVED_MODEL_ALIAS,
        AttemptRecord,
        CriteriaSet,
        EscalationChoice,
        GateResult,
        JudgeOutcome,
        JudgeVerdict,
        NextAction,
        PacketPolicy,
        OutputCheck,
        OverallVerdict,
        VerificationConfig,
        VerificationForm,
        VerificationResult,
        compose_result,
        judge_required,
        judge_should_be_reasked,
        loop_digest,
        loop_summary,
        route_of,
        validate_packet_policy,
    )
    from factory.workgraph.adapter import home_path
    from factory.workgraph.builder_allowance import (
        AllowanceOwnerRequest, resolve_allowance_owner, resolve_worker_codex_owner,
    )
    from factory.workgraph.codex_credential import (
        CodexOwnerDeclaration,
        CredentialOwnerAdmissionInput,
        CredentialOwnerAdmissionResult,
        admit_codex_owner,
        release_codex_owner,
    )
    from factory.workgraph.governance import (
        account_execution_route_refusal,
        account_execution_run_refusal,
    )
    from factory.config import (
        ANTIGRAVITY_AGENT,
        Persona,
        ROUTE_GATEWAY,
        ROUTE_SUBSCRIPTION,
        SUBSCRIPTION_AGENT,
        effective_route,
    )
    from factory.workgraph.antigravity_lease import (
        ANTIGRAVITY_LEASE_PATCH,
        ANTIGRAVITY_LIMIT_WAIT_MAX_S,
        ANTIGRAVITY_LIMIT_WAIT_UNPARSED_S,
        AntigravityAdmission,
        AntigravityLeaseInput,
        admit_antigravity_lease,
        release_antigravity_lease,
    )
    from factory.workgraph.models import (
        AdapterResult,
        AttemptContext,
        EpicState,
        NodeRecord,
        NodeState,
        ResolvedNode,
        ResolvedPersona,
        StandardsResolution,
        WorkGraph,
        WorkNode,
        ended_on_error_note,
        pre_agent_note,
        usage_window_note,
    )
    from factory.workgraph.contract import frozen_contract_files
    from factory.workgraph.landed import hand_landing_lines
    from factory.workgraph.prompt import (
        AttemptEvidence,
        LandingEvidence,
        OperatorAnswer,
        OutputCeiling,
        build_attempt_prompt,
    )
    from factory.workgraph.worktree import DEFAULT_FACTORY_ROOT, PreparedWorktree, branch_name

#: The one task queue every epic and every activity of this component runs on
#: (D-002). Named here rather than in the worker so the worker, the CLI and the
#: workflow cannot drift apart on a string.
TASK_QUEUE = "workgraph"

#: The registry entry the judge's own key is minted against — a persona, never a
#: model (constitution VII). Deliberately not the node's: the judge scores the
#: work, so the completion is attributed to the judge and constrained to the
#: aliases that persona names. No node is routed to it, which is why it is
#: resolved by name at epic start rather than found on a `ResolvedNode`.
JUDGE_PERSONA = "judge"

#: The judge's actual scoring boundary. The registry's compatibility `agent`
#: may name a CLI, but scoring does not launch one; this is the HTTP boundary
#: every evaluation travels over.
JUDGE_SCORING_BACKEND = "litellm-chat-completions"

#: D-132: a gateway judge's declared fallback scores when the primary cannot. Read
#: only once an outage has reached it, so no other running epic records it.
GATEWAY_JUDGE_FALLBACK = "gateway-judge-fallback-v1"

#: A launch refused at builder readiness pages before it ends its story. Read
#: only once one has been refused, so no other running epic records it.
READINESS_REFUSAL_PAGES = "readiness-refusal-pages-v1"

#: Patch marker: packets this run records carry its run id in their names.
#: Reached only when the target's packet policy is enabled.
PACKET_NAMES_ITS_RUN = "packet-names-its-run-v1"

#: Patch marker: a kill archives every node it caught, not only the ones killed in
#: an attempt. Reached only by a kill that finds such a node.
_KILL_SWEEP = "kill-clears-every-prepared-node"

#: Patch marker: a refused credential spends no rung, and a debugger or promoted
#: attempt that never ran does not use its rung up. Read only for an attempt that
#: ended either way.
_UNRUN_RUNGS_ARE_FREE = "a-rung-that-never-ran-is-not-spent-v1"

#: Patch marker: a landing that is killed ends even if its cleanup fails.
#: Consulted only once a removal or an archive has failed.
KILLED_LANDING_SURVIVES_CLEANUP = "killed-landing-survives-cleanup"

#: Patch marker: the same for every other ending. A name of its own, because a run
#: remembers one answer per name, and a history can hold the one above without this.
CLEANUP_KEEPS_THE_TERMINAL = "cleanup-keeps-the-terminal"

#: Patch marker: `PAUSE_EPIC` on a refused re-push ends the landing it parks.
_REFUSED_PUSH_PARK_ENDS_ITS_LANDING = "a-refused-push-park-ends-its-landing-v1"

#: Patch marker: a story and its landing end together when their coroutine stops
#: outside every ending. Read only where the landing is still open then.
_STOPPED_LANDING_IS_SETTLED = "a-stopped-landing-is-settled-v1"

#: How the reason of a recovery that stopped, or never ran, begins. The next one
#: takes such a reason away, and no other.
_RECOVERY_REASON = "the landing's recovery "


def _subscription_scoring_backend(agent: str) -> str:
    """288 FR-010: Claude Code's transport, preserving 191's Codex value."""
    return "claude-code-subscription" if agent == "claude-code" else "codex-subscription"


#: How often the workflow reads what a live attempt has spent (R3). A poll is a
#: read with no consequence — enforcement is deferred (D-021) — and its only
#: product is the fallback figure teardown records when the final read fails.
#: Settable per epic because a test cannot afford production's interval and
#: production cannot afford a test's.
DEFAULT_POLL_INTERVAL_S = 30

#: Node states from which no *verified-gated* dependent can ever be dispatched. A
#: node whose dependency reached one of these is KILLED where it stands, never
#: dispatched (SC-002). A landing-terminal that is not MERGED (KILLED / a final
#: rejection) is unreachable only for merge-gated dependents (`depends_on_merged`),
#: which wait for the dependency to MERGE, not merely to pass — FR-009.
_UNREACHABLE = frozenset({NodeState.FAILED, NodeState.KILLED})

#: Ladder actions that end a node.
_TERMINAL_ACTIONS = frozenset({NextAction.PASSED, NextAction.KILLED})

#: Node states nothing may move a node out of. The kill sequence writes over
#: every node that is not already in one of these, which is what makes a killed
#: epic's status an account of the whole graph rather than of the part that ran.
#: `PASSED` is normally not terminal — a verified node still owes its landing a
#: terminal, and `MERGED` is what a passed node reaches when the queue confirms it
#: (FR-009). In halting mode (109-US3) `PASSED` is made terminal by the code that
#: dispatches the node, not by this set, so the default path through `MERGED` is
#: unchanged.
_TERMINAL_STATES = frozenset({NodeState.MERGED, NodeState.FAILED, NodeState.KILLED})

#: Landing states that end a landing and admit no recovery: MERGED (the queue
#: landed it) and KILLED (operator/epic kill, or a rejection routed to a terminal).
#: `REJECTED` is deliberately absent — FR-006's bounded recovery cycle (US2) can
#: return a rejected landing to ENQUEUED.
_LANDING_TERMINAL = frozenset({LandingState.MERGED, LandingState.KILLED})

#: What a `PAUSE_EPIC` press leaves the node in (079-US4, FR-013).
#:
#: One name for both escalation sites, because they are one decision: the ladder
#: raises its page from an exhausted attempt budget and the landing raises its
#: from an exhausted recovery budget, and a park spelled separately in each is a
#: park that can drift in one of them. Both used to spell it `NodeState.FAILED`,
#: which is in `_UNREACHABLE` — so `_lock_out_dependents` read the parked node as
#: a dead edge and killed everything waiting on it. One press ended three nodes
#: (2026-08-19), which made the button labelled "pause the epic" the widest one
#: on the keyboard.
#:
#: `WAITING_OPERATOR` is the state that already means what a park means, and
#: `factory/workgraph/models.py` records why it sits outside `_UNREACHABLE`: a
#: parked question is not a dead edge, so its dependents stay PENDING rather than
#: being KILLED. A press is the same fact about the same node reached by a
#: different door — the node is stopped, a human is holding it, and nothing about
#: that says the rest of the graph is unbuildable. It also makes the park legible
#: to `ergane build reset`, which acts on a running epic only when somebody is
#: being waited on (068 FR-007): parked-as-FAILED satisfied neither half of that
#: and left the operator reaching for `temporal workflow terminate`.
#:
#: Non-terminal by design, and `_kill_remaining` writes over it — an operator who
#: parks and then kills gets the kill (US4-S5).
_PARKED = NodeState.WAITING_OPERATOR

#: Queue outcomes that are a rejection a recovery cycle can fix (US2, FR-006),
#: rather than a terminal the landing ends on. MERGED and DEQUEUED_BY_HUMAN end
#: the landing where they are read. STALLED ends nothing by itself: it is
#: re-requested once or put to an operator, and only their answer ends it.
_RECOVERY_OUTCOMES = frozenset(
    {QueueOutcome.CHECKS_FAILED, QueueOutcome.CONFLICT}
)

#: Activities here are idempotent reads, guarded upserts, and sends that mint a
#: fresh id per call — all safe to retry, none worth retrying for long while the
#: ladder holds a decision.
_RETRIES = RetryPolicy(
    initial_interval=timedelta(seconds=1),
    maximum_interval=timedelta(seconds=30),
    maximum_attempts=3,
)

#: One relaunch and no more. A worker that died mid-attempt leaves an orphaned
#: agent the adapter reaps before starting again (R4), which is worth exactly one
#: retry; a second would spend hours of model time on the assumption that the
#: third launch differs from the second. Everything past that is the ladder's
#: budget to spend, and the ladder can read the evidence.
_AGENT_RETRIES = RetryPolicy(
    initial_interval=timedelta(seconds=5),
    maximum_attempts=2,
)

#: Key issuance retries. A proxy restart is minutes, not seconds, and the only
#: thing this policy backs is `issue_attempt_key` (FR-009). `_RETRIES` stays
#: untouched because it is shared by `_FAST`, `_GIT`, `_GATES`, and `_JUDGE`, and
#: `teardown_attempt` keeps the old budget — the new tolerance is issuance-only.
_ISSUE_KEY_RETRIES = RetryPolicy(
    initial_interval=timedelta(seconds=2),
    maximum_interval=timedelta(seconds=60),
    maximum_attempts=8,
    backoff_coefficient=2.0,
)

OWNER_BUSY_WAIT_MAX_S = 60.0

#: Consulted only for an attempt whose result says a usage window is spent, which
#: no result recorded before this existed can say.
USAGE_WINDOW_WAIT_PATCH = "usage-window-wait-v1"

#: The provider's clock and this host's differ by a little, so a window that reads
#: as already reset is still given a moment. Without it a few refusals in the same
#: second would use up the whole bound.
USAGE_WINDOW_WAIT_MIN_S = 60.0


def _antigravity_limit_wait_s(reset_time: str, now: datetime) -> float:
    """Seconds to wait for a used-up account limit that resets at `reset_time`.

    A reset time that does not read as a timestamp waits an hour, and then the
    limits are read again. The wait never runs past
    `ANTIGRAVITY_LIMIT_WAIT_MAX_S`.
    """
    try:
        reset = datetime.fromisoformat(reset_time)
    except ValueError:
        return ANTIGRAVITY_LIMIT_WAIT_UNPARSED_S
    if reset.tzinfo is None:
        reset = reset.replace(tzinfo=timezone.utc)
    return max(0.0, min((reset - now).total_seconds(), ANTIGRAVITY_LIMIT_WAIT_MAX_S))

#: Onboarding checks that describe how an epic would LAND, and therefore say
#: nothing about an epic dispatched with --halt-after-pass. Every one of them
#: needs a forge the factory can read; the rest of onboarding judges the local
#: tree and still gates every dispatch. Exact names first, then prefixes for the
#: per-gate families `evaluate_repo` generates one finding each for.
_LANDING_ONLY_CHECKS = frozenset(
    {"repo_read", "gated_landing", "autonomous_landing", "landing_title"}
)
_LANDING_ONLY_CHECK_PREFIXES = ("gate_check:", "noop_gate:", "unknown_check:")


def _is_landing_only_check(check: str) -> bool:
    """Whether this onboarding finding is only about landing (109-US3/FR-012)."""
    return check in _LANDING_ONLY_CHECKS or check.startswith(
        _LANDING_ONLY_CHECK_PREFIXES
    )


#: Reads and small writes: a registry parse, a spec parse, a git diff, a SQLite
#: upsert, two API calls.
_FAST = {
    "start_to_close_timeout": timedelta(minutes=2),
    "retry_policy": _RETRIES,
}

#: Proxy round trips that page spend logs on the way (001 R3).
#: Issuance now has its own retry budget (FR-009); `_PROXY` is kept on `_RETRIES`
#: for `teardown_attempt`, whose budget is unchanged.
_PROXY = {
    "start_to_close_timeout": timedelta(minutes=5),
    "retry_policy": _RETRIES,
}

#: git, which may be checking out a large repository for the first time
#: (`worktree.GIT_TIMEOUT_S` bounds each command underneath).
_GIT = {
    "start_to_close_timeout": timedelta(minutes=10),
    "retry_policy": _RETRIES,
}

#: A whole gate suite, whose real liveness bound is the per-gate heartbeat below:
#: the number of gates a repo declares is the repo's business, and a ceiling that
#: guessed at it would fail the honest slow suite rather than the wedged one.
_GATES = {
    "start_to_close_timeout": timedelta(hours=2),
    "retry_policy": _RETRIES,
}

#: One bounded chat completion, plus the HTTP retries the judge makes inside it
#: (002 R4). Longer than a proxy round trip and far shorter than a gate suite: a
#: judge still thinking after a quarter of an hour is a judge nobody is waiting
#: for, and the ladder is holding the node open the whole time.
_JUDGE = {
    "start_to_close_timeout": timedelta(minutes=15),
    "retry_policy": _RETRIES,
}

#: The native scorer beats independently of model output. Fifteen seconds is
#: three times the worker's five-second delivery ceiling: a short host hiccup
#: survives, while an epic kill reaches a still-running subscription turn well
#: before its declared completion timeout.
_SUBSCRIPTION_JUDGE_HEARTBEAT_TIMEOUT = timedelta(seconds=15)

#: How long `run_gates` may be silent before it is declared dead. Not derived
#: from any gate's deadline: the activity beats every `_GATE_BEAT_S` (20 s) for as
#: long as it runs, so its silence says the worker is gone, and never that a gate
#: is slow. A hung gate is still ended by its own deadline. Fifteen missed beats,
#: not two or three, because a loop that stalls that long is alive, and the retry
#: that follows this timeout starts a second suite in the same worktree.
_GATE_HEARTBEAT_TIMEOUT = timedelta(seconds=300)

#: A launch ending's reason is diagnostic evidence, not a transcript: this
#: leaves room for a precise git or CLI sentence while keeping the workflow
#: payload bounded.
LAUNCH_REASON_LIMIT = 1_024

#: Grace on top of the node's own deadline before the *activity* is declared
#: dead. The adapter enforces the deadline itself and then has work to do —
#: TERM, KILL, archive the transcript (FR-007) — and an activity timeout that
#: fired first would discard exactly the evidence that path exists to produce.
_ADAPTER_GRACE_S = 120

#: Missed beats before a live attempt is presumed dead — which is to say, how
#: long a *crashed* worker's node sits parked before Temporal reschedules it.
#: The bound is derived from the attempt's own timeout so a long attempt
#: survives a multi-second Temporal blip, floored at five beats so a short one
#: never collapses below the beat it is bounding, and held under a constant
#: ceiling so a crash is never priced at a fraction of the work budget (FR-008).
#:
#: The derivation had no ceiling until 082 and ran all the way up — half a
#: multi-hour deadline — and the comment that defended it argued that "detecting
#: a dead worker a minute later costs nothing (the epic is stalled either way)".
#: True of a minute; on 2026-08-19 the actual figure was ~2 hours of park on one
#: SIGKILL. A liveness bound is not a work budget: how long a crash goes
#: unnoticed must not scale with how long the work was allowed to take, so above
#: the ceiling the derivation stops climbing.
#:
#: 120s is 24 beats of the worker's own 5s cadence ceiling
#: (`factory/worker.py`), comfortably past FR-008's twenty-beat minimum, so a
#: blip has to swallow two dozen consecutive beats before it reads as a death.
#: A false positive is survivable in any case: the retry dispatches into the
#: same worktree and the adapter reaps the recorded predecessor process group
#: before launching (FR-009, `adapter.pid_file` / `_reap`), so two agents never
#: share one worktree.
#:
#: The kill path reads the same number from the other side. Temporal delivers
#: activity cancellation in a heartbeat's *response* and batches heartbeats to
#: one round trip per 80% of this timeout, so a kill reaches the agent about
#: `0.8 ×` it after the operator sends it — and an agent running on after "stop"
#: is spending model time nobody wants while holding the worktree the workflow
#: is about to salvage (US3-S3). The worker's independently-set heartbeat
#: cadence ceiling is what actually keeps that latency small; this bound now
#: holds it too, rather than leaving it to the attempt's deadline.
#:
#: "Ceiling" rather than the shorter word for an upper bound: 006's SC-005
#: forbids this component from spelling enforcement vocabulary in code, and
#: `tests/test_final_sweep.py` fails the module that does.
_AGENT_HEARTBEAT_TIMEOUT_FLOOR = timedelta(seconds=5 * HEARTBEAT_INTERVAL_S)
_AGENT_HEARTBEAT_TIMEOUT_CEILING = timedelta(seconds=120)

#: How long Temporal may hold a scheduled `run_agent_attempt` before reporting
#: that no worker accepted it. This is a dedicated-queue availability bound,
#: not a work deadline: the same value applies to a twelve-second and a
#: four-hour attempt. Temporal says this option is for worker-specific task
#: queues, which is exactly this deployment — one `build_worker` serves the
#: `workgraph` queue, so a restart, outage or retirement can leave a task
#: accepted by nobody. The expiry is non-retryable at the server, so this is
#: deliberately well past a ten-second unit restart and the ordinary minutes
#: an operator needs to stop, land, and restart; a shorter bound would turn a
#: routine restart into a launch fault.
_AGENT_SCHEDULE_TO_START_TIMEOUT = timedelta(minutes=45)

def _agent_heartbeat_timeout(timeout_s: float) -> timedelta:
    """Heartbeat timeout for one attempt: half its deadline, within both bounds.

    The attempt's `start_to_close_timeout` (the work budget) and `_AGENT_RETRIES`
    (the recovery policy) are deliberately untouched: only the liveness bound
    moves.
    """
    return max(
        min(timedelta(seconds=timeout_s / 2), _AGENT_HEARTBEAT_TIMEOUT_CEILING),
        _AGENT_HEARTBEAT_TIMEOUT_FLOOR,
    )


#: How far down a failure's cause chain `_failure_detail` will walk. A bound
#: rather than a `while`, because the chain is built by a converter this code
#: does not own and an operator-facing string is not worth a loop that trusts it.
_CAUSE_DEPTH = 8


def _failure_detail(exc: BaseException) -> str:
    """The innermost sentence of a failure chain — the one that says why.

    An activity that raises reaches the workflow as an `ActivityError` whose own
    `str` is the fixed "Activity task failed"; the message an operator needs is
    the `ApplicationError` underneath it, which carries what the forge (or git,
    or the proxy) actually said. Walking to the deepest cause that has a message
    is what makes 078-US3's reason a reason rather than a category. Pure, so it
    replays identically.
    """
    detail = str(exc) or type(exc).__name__
    cause = exc.__cause__
    for _ in range(_CAUSE_DEPTH):
        if cause is None:
            break
        text = str(cause)
        if text:
            detail = text
        cause = cause.__cause__
    return detail


def _unlaunched_dependency_reason(dependency: str, *, merged: bool) -> str:
    """The packet/status phrase for one unsatisfied dependency edge."""
    return f"{dependency} did not {'merge' if merged else 'verify'}"


def _terminal_reason_class(reason: str | None) -> str | None:
    """A stable structural category; raw diagnostics never enter telemetry."""
    if reason is None:
        return None
    lowered = reason.lower()
    for needle, category in (
        ("landing poll stopped", "landing_poll_stopped"),
        ("schedule-to-start timeout", "no_agent_started"),
        ("launch failed", "agent_launch_failed"),
        ("heartbeat", "agent_heartbeat_timeout"),
        ("timeout", "timeout"),
        ("question", "operator_question"),
        ("escalat", "operator_escalation"),
        ("conflict", "landing_conflict"),
        ("check", "gate_or_check_failure"),
    ):
        if needle in lowered:
            return category
    return "terminal_failure"


# The two workflow-internal faults that reach `_LaunchFailed`, named so one
# reason producer can tell an adapter that could not fork the agent from a
# scheduled task that no worker accepted.
_AGENT_LAUNCH_FAULT = AGENT_LAUNCH_FAILED
_NO_AGENT_STARTED = "NO_AGENT_STARTED"
_READINESS_FAULT = BUILDER_READINESS_REFUSAL


class _ReadinessRefused(Exception):
    """A new-policy execution refused before the adapter was invoked."""


def _launch_failed_reason(exc: _LaunchFailed, failures: int) -> str:
    """One operator-facing reason for the two pre-first-token endings."""
    if exc.fault == _NO_AGENT_STARTED:
        return (
            f"launch failed {failures} time(s) "
            f"({_NO_AGENT_STARTED}: schedule-to-start timeout): {exc}"
        )
    return (
        f"launch failed {failures} time(s) "
        f"({_AGENT_LAUNCH_FAULT}): {exc}"
    )


def _launch_failed_summary(exc: _LaunchFailed, failures: int) -> str:
    """The same reason, expanded with the evidence the operator needs."""
    return (
        f"{_launch_failed_reason(exc, failures).capitalize()}\n\n"
        f"The agent could not be started after {failures} attempt(s). No node "
        f"attempt was recorded and no ordinary attempt was consumed."
    )


@dataclass(frozen=True)
class EpicInput:
    """One epic's whole dispatch — the workflow's only argument.

    `graph` is the compiled artifact (never hand-authored, FR-011) and carries
    the epic's identity, its target repo and its specs root. `proxy_url` is where
    the agent's virtual key is honored. `config` is the ladder's caps, passed in
    rather than read so an operator's retry policy is a property of the epic they
    started (002's `VerificationConfig`). `poll_interval_s` is the usage-poll beat
    (R3). `landing_config` is the merge-queue's knobs — how a PASS node lands,
    how often a landing is polled, when a wait counts as stalled (US1).
    """

    graph: WorkGraph
    proxy_url: str
    config: VerificationConfig = VerificationConfig()
    poll_interval_s: int = DEFAULT_POLL_INTERVAL_S
    landing_config: LandingConfig = LandingConfig()
    #: 081-US3: which of `landing_config`'s fields the operator actually set, by
    #: name. A `LandingConfig` is five values with no memory of where each came
    #: from, so an epic running `poll_interval_s=60` cannot say whether that is
    #: the operator's number or nobody's — and FR-009 turns on exactly that
    #: distinction. Built by `factory/cli/landing.py:landing_overrides_from_args`
    #: at the command that typed the flags, carried unread by the workflow, and
    #: reported back by `epic_status`. Empty means "nothing was set", which is
    #: also what every payload written before this story says.
    landing_overrides: tuple[str, ...] = ()
    #: 023 FR-003. The verification-step order the child epic must execute. It
    #: is part of dispatch so the operator clone's manifest pins it; a node
    #: worktree cannot move it. Defaults to today's order so every pre-023
    #: payload and every v1 repo replays identically.
    verify_order: tuple[str, ...] = ("gates", "diff_check", "judge")
    #: How many ready nodes the scheduler may have in flight at once (US1,
    #: FR-001/002). A property of the epic's dispatch — the machine's capacity,
    #: not the repo's — supplied at `ergane build start`. Defaulting to 1 is what
    #: makes SC-002 true by construction: an epic that does not ask for fan-out
    #: gets today's sequential behaviour exactly. Validated here as well as in
    #: the CLI, because `EpicInput` can be constructed without the CLI.
    max_concurrent_nodes: int = 1
    #: US4 FR-010: a scheduler-capacity bound, not credential serialization.
    #: A subscription persona may share the operator credential, but US2's
    #: durable owner now owns that safety. `None` means only the general cap
    #: applies; a declared positive integer can still lower this epic's local
    #: dispatch concurrency.
    max_concurrent_subscription_nodes: int | None = None
    #: 053 US3: the revision of the worker code that imported this workflow,
    #: captured once at worker boot and carried in the query answer. `None` when
    #: the worker predates this story or runs from a non-git tree. It is part of
    #: dispatch so the worker that will serve the epic advertises its own revision
    #: up front, and the query answer can return it without re-reading the tree.
    worker_revision: str | None = None
    #: 109-US3 (FR-012): when true, a node whose ladder PASSes stops at PASSED
    #: and the landing phase never begins. The default is false, preserving today's
    #: behaviour through MERGED (FR-015).
    halt_after_pass: bool = False
    #: 092 FR-004. The diff size above which this epic's nodes are refused
    #: unjudged, read from the target repo's manifest at dispatch beside the
    #: ladder and the step order (`load_loop_config`) and pinned here for the
    #: same reason they are: it decides a verdict, so a node worktree must not be
    #: able to move it. The default is `DIFF_REFUSAL_THRESHOLD`, so an epic
    #: dispatched by hand — and every payload written before this story — runs
    #: today's ceiling.
    diff_refusal_bytes: int = DIFF_REFUSAL_THRESHOLD
    complete_input: FrozenCompleteInput | None = None
    #: US2: the one host-global credential owner this epic may use. Absent
    #: means today's behaviour; present, only an effective subscription rung
    #: may acquire it.
    codex_owner: CodexOwnerDeclaration | None = None
    #: US2: the deployment shape this epic's nodes run in, only used to prove
    #: that callers with different shapes resolve the same owner.
    deployment_shape: str = ""
    packet_policy: PacketPolicy = PacketPolicy()
    #: 195-US4: the same versioned requirements both dispatch paths freeze.
    #: Absent is a legacy payload and preserves its history exactly.
    builder_requirements: dict[str, Any] | None = None
    #: 195-US5: the frozen scorer policy for new executions. Absent is a legacy
    #: payload; a non-null payload is enriched with the exact candidate, job,
    #: invocation and routing at each scoring command boundary.
    scoring_requirements: dict[str, Any] | None = None


@dataclass(frozen=True)
class NodeStatus:
    """One node as an operator reads it (contracts/workflow.md § Query).

    Deliberately narrower than `NodeRecord`: the branch is what survives every
    sweep, the state and attempt are what a human is watching, and the attempt
    history is evidence that belongs in the store rather than in a status line.
    `landing_state` and `pr_number` are the landing's observable identity and
    where it stands — `None` until the node's ladder PASSes and a landing opens
    (US1, FR-009).
    """

    state: NodeState
    attempt: int
    branch: str
    #: Whether the node's ladder PASSed — the fact a `depends_on` edge opens on
    #: (FR-009). Distinct from `state`: a verified node advances off PASSED the
    #: moment its landing opens, so "can its verified-gated dependents run?" is
    #: answered by this flag, not by `state == PASSED`.
    verified: bool = False
    landing_state: LandingState | None = None
    pr_number: int | None = None
    #: US2: the queue history an operator reads when a landing is rejected, in
    #: order. Empty until the node has a landing with recorded outcomes.
    landing_history: tuple[ObservedOutcome, ...] = ()
    #: US2: how many recovery cycles have been spent on this landing.
    recovery_cycles: int = 0
    #: 069-US1: the ladder's own history for this node — the records
    #: `factory.verify.ladder` counts attempts and debugger cycles from. The
    #: docstring above says evidence belongs in the store, and it still does;
    #: this is not evidence but the *other half of a budget reading*. A rejection
    #: spends from two independent budgets, `recovery_cycles` is already here,
    #: and a reader who can see only one of the pair cannot tell a node that
    #: stopped being charged from one still dying of the other.
    history: tuple[AttemptRecord, ...] = ()
    #: 069-US1: how many free rebases this landing has taken — the bound on the
    #: path that spends neither budget (FR-004).
    free_rebases: int = 0
    #: 069-US1: what the latest rejection was classified as, `None` when the
    #: landing has not been rejected or predates the classification.
    rejection_cause: RejectionCause | None = None
    #: US1: the reason a node ended KILLED when the ladder did not produce it.
    #: Set only when a node coroutine crashed; otherwise None.
    terminal_reason: str | None = None
    #: Continuous forge-read failure window; absent in older payloads.
    forge_unavailable_since: str | None = None
    forge_unavailable_reason: str | None = None
    #: 127-US1: the archive-and-clear housekeeping report, beside the cause and
    #: never over it. Populated from the record's field of the same name, so
    #: the report an operator reads on the status surface is the one the
    #: workflow recorded — a field that stopped at `NodeRecord` would reach no
    #: renderer, which is the overwrite defect in a new slot.
    housekeeping_report: str | None = None
    #: US2: external-completion provenance, or None for agent-built work.
    provenance: str | None = None
    #: 095-US1: what the node's latest attempt was, when its verdict does not say
    #: — the pre-agent failure's reason, its remedy, and the fact that its gates
    #: ran against a worktree no agent prepared (FR-002, FR-004). `None` for an
    #: attempt that reached the agent, and for an older worker's answer, which
    #: carries no such key.
    attempt_note: str | None = None
    #: 075-US3: what the node's current attempt is routed to — the persona the
    #: rung selected and the alias it runs under (FR-012). The history below
    #: answers the same question per *finished* attempt; this answers it for the
    #: one in flight, which is the attempt an operator is watching when a rung
    #: has just fired. `""` and `UNRESOLVED_MODEL_ALIAS` mean nothing has
    #: dispatched — or, on a node killed by a rung the snapshot could not
    #: resolve, that the persona named beside it never got a model (US3-S3).
    persona: str = ""
    model_alias: str = UNRESOLVED_MODEL_ALIAS
    #: 118-US2 (FR-007): the base this node's worktree is pinned to, read from
    #: the prepared worktree and from nowhere else. Beside the landing branch's
    #: current head — which the CLI reads live, because a head captured at
    #: preparation is precisely the number that cannot show staleness — it makes
    #: "verified against `<sha>`, landing branch is at `<sha>`" a line rather
    #: than an investigation. `UNKNOWN_BASE_REF` for a node that has prepared
    #: nothing, and for an older worker's answer, which carries no such key.
    base_ref: str = UNKNOWN_BASE_REF
    #: 068-US2: parked on a human — an open escalation child, or the question
    #: park. `state` cannot answer alone (a paged node reads `VERIFYING`, as one
    #: whose gates run does) and `ergane build reset` must tell them apart
    #: (FR-007). False by default, so a pre-068 worker's answer reads as
    #: "working" and reset refuses — the safe direction.
    awaiting_operator: bool = False
    #: 258-US2: the last queue reading, absent before enqueue or observation.
    queue_state: str | None = None
    #: Launches and charged ladder attempts can diverge after an operator answer.
    launch_ordinal: int = 0
    ladder_ordinal: int = 0
    #: 272-US4: collision reruns, absent in older query payloads.
    reruns: int = 0
    #: 272-US4: the node's compiled pass-edges.
    depends_on: tuple[str, ...] = ()
    #: 272-US4: the node's compiled merge-edges.
    depends_on_merged: tuple[str, ...] = ()


@dataclass(frozen=True)
class EpicStatus:
    """The epic's whole observable state — the query's answer and the run's result.

    `nodes` is keyed by node id in declaration order, which is also scheduling
    order (R10), so reading the status top to bottom reads the epic in the order
    it was authored to run.
    """

    epic_state: EpicState
    nodes: dict[str, NodeStatus]
    #: 053 US3: the worker revision that produced this answer, captured at worker
    #: boot and carried unchanged through the epic's life. `None` when the worker
    #: recorded none.
    worker_revision: str | None = None
    #: 081-US3 (FR-008): the landing dials this epic is actually running on —
    #: the merge-queue knobs it was dispatched with, not the code defaults a
    #: reader would otherwise have to assume. `None` until `run` records them,
    #: which is the answer a query that lands before the epic starts gets; a
    #: reader that cannot get them degrades rather than guessing (FR-010).
    landing_config: LandingConfig | None = None
    #: 081-US3 (FR-009): which of those dials the operator set, by name. The
    #: config above cannot say — 60 is 60 whoever chose it — and telling "set to
    #: 60" from "defaulted to 60" is the whole value of the reading.
    landing_overrides: tuple[str, ...] = ()
    #: 095-US3 (FR-009): the ladder's dials this epic is actually running on —
    #: the caps `next_action` is deciding by, not the code defaults a reader
    #: would otherwise have to assume. The landing dials have been readable since
    #: 081-US3 and these have not, which is how a node spent six attempts under a
    #: rewrite cap of two with nothing on screen naming either number. `None`
    #: until `run` records them, and for an older worker's answer; a reader that
    #: cannot get them degrades rather than guessing.
    ladder_config: VerificationConfig | None = None
    #: 109-US3 (FR-014): whether the epic was dispatched in halting mode, so a
    #: reader can tell "landing was not attempted" from "landing failed". Carried
    #: on the result/status even though the workflow already knows it, because the
    #: CLI renders from this document and a worker that predates the field simply
    #: omits it.
    halt_after_pass: bool = False
    #: 118-US2 (FR-007): the target repository this epic builds against. The CLI
    #: needs it to read the landing branch's current head, and it must come from
    #: the epic's own declaration rather than from the reader's working
    #: directory (constitution IX). `""` for an older worker's answer, which the
    #: reader degrades on rather than guessing a repository.
    target_repo: str = ""
    #: A terminal epic's durable offline retrospective, or None before export.
    observability_bundle: str | None = None
    #: Export failure is visible but never changes a node or epic verdict.
    observability_error: str | None = None
    #: The model each persona was frozen on when the epic started, the judge's
    #: too. The registry is read once, so an edit made since is not in here and
    #: reaches the next epic only. Empty before that read, for an older worker,
    #: and without the judge for a run that recorded no routing snapshot.
    persona_models: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class _Escalation:
    """One page to a human, and what came back.

    `resolution` is a plain string because it has four sources with one meaning:
    a button (`RETRY`/`KILL`/`PAUSE_EPIC`/`KILL_EPIC`), the store's `EXPIRED`, the fail-safe
    default applied when nobody was paged, and whatever the store reports when an
    expiry lost the race to a press. The ladder reads all four the same way.
    """

    escalation_id: str
    delivered: bool
    resolution: str


@dataclass(frozen=True)
class _OwnerAdmission:
    """The result of asking for the credential owner before an attempt.

    `result` is the Codex owner's answer, or the Antigravity lease's (275-US4).
    """

    result: CredentialOwnerAdmissionResult | AntigravityAdmission | None = None
    killed_before_attempt: bool = False


class _OwnerBracket:
    """One exact-lease cleanup bracket, from admission to agent handoff."""

    def __init__(
        self,
        admission: _OwnerAdmission,
        *,
        release: Any,
        record: NodeRecord,
    ) -> None:
        self._result = admission.result
        self._retained = False
        self._release = release
        self._record = record

    def retain(self) -> None:
        """Honor an adapter's unproved child fence instead of releasing."""
        self._retained = True
        self._record.attempt_note = "codex owner retained: child fence unproved"

    async def __aenter__(self) -> "_OwnerBracket":
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        if self._retained:
            return
        self._retained = True
        await self._release(self._result)


class _PreAttemptKill:
    """A typed marker for a kill that stopped admission before an attempt."""


_PRE_ATTEMPT_KILL = _PreAttemptKill()


@dataclass(frozen=True)
class _RecoveryNeverRan:
    """A landing recovery in which no agent, or no gate, ever started.

    Not a failed recovery: nothing about the story was measured, so the cycle it
    was charged comes back and an operator is told what stopped it.
    """

    reason: str


class _LaunchFailed(Exception):
    """A pre-first-token launch fault: the agent never started.

    Raised from `_attempt` when the adapter reports `AGENT_LAUNCH_FAILED`.  This
    is a workflow-internal signal, not an activity error to propagate: it tells
    `_run_node` to treat the node as launch-failed, outside the ordinary ladder.
    """

    fault: str = _AGENT_LAUNCH_FAULT

    def __init__(self, message: str, *, fault: str) -> None:
        super().__init__(message)
        self.fault = fault


def _never_worked(termination: Termination) -> bool:
    """Whether an attempt ended on the host's credential, not on its story.

    A refused credential is the same ending as an agent that never started, from
    the story's side (160 FR-012), and only its name differs.
    """
    return termination == Termination.PRE_AGENT_FAILURE or (
        termination == Termination.AUTH_FAILURE and workflow.patched(_UNRUN_RUNGS_ARE_FREE)
    )


def _unrun_rungs_are_free(
    history: Sequence[AttemptRecord], config: VerificationConfig
) -> bool:
    """Whether the ladder should count only the debugger and promotion cycles that ran."""
    rungs = rung_personas(config)
    return any(
        record.persona in rungs and (record.pre_agent or record.uncharged_reason)
        for record in history
    ) and workflow.patched(_UNRUN_RUNGS_ARE_FREE)


def _launch_outcome(termination: Termination) -> str:
    """Name a lifecycle ending without confusing it with ladder charging."""
    if termination == Termination.KILLED:
        return "cancelled"
    if termination == Termination.PRE_AGENT_FAILURE:
        return "pre_agent_failure"
    return termination.value


def _bounded_launch_reason(reason: str | None) -> str | None:
    """Keep the ending reason evidence-sized, without ever inventing one."""
    if reason is None:
        return None
    encoded = reason.strip().encode("utf-8")
    if len(encoded) <= LAUNCH_REASON_LIMIT:
        return reason.strip() or None
    return encoded[:LAUNCH_REASON_LIMIT].decode("utf-8", errors="ignore")


def _gate_input(
    *,
    epic_id: str,
    node_id: str,
    attempt: int,
    dispatch: str,
    worktree_path: str,
) -> RunGatesInput:
    """Give the activity attempt identity; compose no host location here."""
    return RunGatesInput(
        epic_id=epic_id,
        node_id=node_id,
        attempt=attempt,
        dispatch=dispatch,
        worktree_path=worktree_path,
    )


def _output_preflight_command(
    *, base_ref: str, write_scope: str, diff_size_limit: int
) -> str:
    """Render the exact check from already-validated dispatch values."""
    return (
        "ergane check output . "
        f"--base-ref {base_ref} "
        f"--write-scope {write_scope} "
        f"--diff-size-limit {diff_size_limit}"
    )


def _attempt_output_limit(request: EpicInput) -> int:
    """Select the frozen grant for the prompt, leaving native metadata ordinary."""
    # The grant was admitted at dispatch and remains independently revalidated
    # by native activities. Older histories must emit their original prompt.
    if request.complete_input is not None and workflow.patched(
        "attempt-granted-output-preflight-v1"
    ):
        return request.complete_input.grant.output_bytes
    return request.diff_refusal_bytes


def _generated_paths(request: EpicInput, prepared: PreparedWorktree) -> tuple[str, ...]:
    """The files whose changes are not counted or shown (D-139).

    A complete-input grant buys a review of the whole change, so there it is none.
    """
    return () if request.complete_input is not None else prepared.generated_paths


# 082-US1: an epic finishes on the code it started with. PINNED means every
# workflow task and activity of this run is served by the worker version that
# started it, however many newer versions become current while it builds — the
# whole point of the epic. Absent the environment gate this resolves to
# UNSPECIFIED, which is the argument's own default and what shipped before.
@workflow.defn(versioning_behavior=workflow_versioning_behavior(VersioningBehavior.PINNED))
class EpicWorkflow:
    """One epic, from graph validation to every node terminal."""

    def __init__(self) -> None:
        #: Per-node bookkeeping in declaration order — the whole of the epic's
        #: state, and the reason replay needs no store to rebuild it.
        self._nodes: dict[str, NodeRecord] = {}
        #: Pending polls have no outcome row. Retain their queue reading for
        #: queries, rebuilding it from activity results on replay.
        self._landing_queue_states: dict[str, str | None] = {}
        self._epic_state = EpicState.RUNNING
        #: 053 US3: the revision of the worker that imported this workflow class,
        #: captured once at worker boot and supplied in `EpicInput`. `None` when
        #: the worker predates this story or runs outside a git checkout.
        self._worker_revision: str | None = None
        #: 081-US3: the landing dials this epic was dispatched with, and which of
        #: them the operator named, recorded at the top of `run` so `epic_status`
        #: can report them without holding the request. `None` until then: a
        #: query that arrives before the epic starts has no dials to report, and
        #: saying so is honester than answering with the code defaults.
        self._landing_config: LandingConfig | None = None
        self._landing_overrides: tuple[str, ...] = ()
        #: 095-US3: the ladder's caps this epic is deciding by, recorded at the
        #: top of `run` beside the landing dials and for the same reason — the
        #: query answers what the epic is *using*, and a status that re-read the
        #: defaults would report a configuration nobody is running on. `None`
        #: until then.
        self._ladder_config: VerificationConfig | None = None
        #: 159-US2: the credential owner declaration pinned at dispatch.
        self._codex_owner: CodexOwnerDeclaration | None = None
        self._owner_handback = False
        #: US2: the one bracket each admitted node currently owes. A normal
        #: attempt closes and unregisters it; a pre-agent raise reaches the
        #: reaper while the exact lease is still open.
        self._owner_brackets: dict[str, _OwnerBracket] = {}
        #: Nodes whose branch and tree a kill's sweep must not touch: their own
        #: ending already archived them, or left them where they are on purpose.
        self._put_away: set[str] = set()
        #: 109-US3: whether this epic halts at PASSED. Recorded with the other
        #: dispatch flags so a status query answers it without holding the request.
        self._halt_after_pass: bool = False
        #: 190-US3: whether onboarding observed and declared the sole private
        #: non-landing account-execution cell. False is every other target.
        self._account_execution_allowed: bool = False
        self._subscription_judging = False
        self._recorded_judge: ResolvedPersona | None = None
        self._recorded_routing = False
        self._scoring_requirements: dict[str, Any] | None = None
        #: 118-US2 (FR-007): the target repository this epic builds against, so
        #: the status reader can resolve the landing branch's *current* head
        #: against the declared repo rather than against whatever directory the
        #: operator's shell happens to be in (constitution IX). Recorded at the
        #: top of `run`; `""` until then, and for an older worker's answer.
        self._target_repo: str = ""
        self._graph: WorkGraph | None = None
        self._packet_policy: PacketPolicy = PacketPolicy()
        self._packet_records: dict[str, str] = {}
        self._observability_events: list[BundleEvent] = []
        self._observability_started_at: str | None = None
        self._observability_bundle: str | None = None
        self._observability_error: str | None = None
        #: The `(node, dependency)` merge-edges the deriver added only because the
        #: two stories touch one file. Empty for a graph that has none.
        self._contention_edges: frozenset[tuple[str, str]] = frozenset()
        self._observability_ready: set[str] = set()
        self._observability_enabled = False
        #: Whether a story becoming ready ends the scheduler's wait by itself.
        self._ready_nodes_wake = False

        #: The epic's persona snapshot: one resolved entry per persona any
        #: attempt of this epic may be built for — every node's persona, the
        #: debugger's, and the configured promotion persona (075-US1 FR-003).
        #: Filled during `_resolve` and never again, which is what keeps an
        #: operator's mid-epic `personas.yaml` edit a fact about the *next* epic
        #: (FR-004). The scheduler reads it to tell subscription-routed nodes
        #: from gateway-routed ones (US4 FR-010); every attempt site reads it for
        #: the pair — agent and model alias — that says how the attempt runs.
        self._personas: dict[str, ResolvedPersona] = {}

        #: One background poll task per open landing, keyed by node id. Started
        #: when a PASS node's landing enqueues (US1) and reaped when the landing
        #: goes terminal. Deterministic under Temporal (`asyncio.ensure_future`
        #: inside the workflow): the poll loop is a timer-driven read, never a
        #: wall-clock one, so replay rebuilds it exactly.
        self._landing_tasks: dict[str, asyncio.Task[None]] = {}

        #: 041-US3: the epic buffers no operator answers of its own. Both
        #: lifecycles are children now, each owning its handler, buffer and
        #: timer — the 017 obstacle this removes.

        #: The steering wheel's whole state (FR-008). Two plain flags and no
        #: persistence: a signal is a history event, so replay rebuilds both
        #: exactly where the recorded run had them (R1).
        self._paused = False
        self._kill_requested = False

        #: 035-US1: buffered operator hand-backs `(node_id, branch, provenance)`.
        self._external_completions: list[tuple[str, str, str]] = []

    # --- signals and queries -------------------------------------------------

    @workflow.signal
    def pause_epic(self) -> None:
        """Stop dispatching; let the node in flight finish (contracts/workflow.md).

        Only the scheduler is suspended. The in-flight node keeps its ladder to
        the end — verdict recorded, key torn down, worktree salvaged and swept —
        because the key lease and the worktree are one bracket, and a node parked
        halfway through would hold an issued key against work nobody is doing
        (constitution V). Idempotent: pausing a paused epic is what an operator
        does when they are not sure the first one landed.
        """
        self._paused = True

    @workflow.signal
    def resume_epic(self) -> None:
        """Release the scheduler. A resume that arrives first simply never pauses."""
        self._paused = False

    @workflow.signal
    def kill_epic(self) -> None:
        """Stop the epic, in-flight attempt included (US3-S3).

        The one signal that interrupts an attempt: the flag is read both by the
        scheduler and by the running attempt's poll loop, which cancels the
        adapter within a heartbeat. Nothing here awaits or acts — a signal
        handler that ran the kill sequence would run it inside whatever workflow
        task delivered the signal, racing the node lifecycle it is trying to end.
        A kill is never taken back: no un-kill signal exists, because the keys
        are torn down and the worktrees swept by the time an operator could
        change their mind.
        """
        self._kill_requested = True

    @workflow.signal(name=EXTERNAL_COMPLETION_SIGNAL)
    def complete_node_externally(
        self, node_id: str, branch: str, provenance: str
    ) -> None:
        """Buffer an operator hand-back. Validation happens at the ladder decision."""
        self._external_completions.append((node_id, branch, provenance))

    @workflow.query
    def epic_status(self) -> EpicStatus:
        """What the CLI reads (FR-009). Read-only: no activity, no mutation."""
        return EpicStatus(
            epic_state=self._epic_state,
            nodes={
                node_id: NodeStatus(
                    state=record.state,
                    attempt=record.attempt,
                    launch_ordinal=record.launch_ordinal,
                    ladder_ordinal=record.ladder_ordinal,
                    branch=record.branch,
                    verified=record.verified,
                    landing_state=record.landing.state
                    if record.landing is not None
                    else None,
                    pr_number=record.landing.pr_number
                    if record.landing is not None
                    else None,
                    landing_history=record.landing.outcomes
                    if record.landing is not None
                    else (),
                    recovery_cycles=record.landing.recovery_cycles
                    if record.landing is not None
                    else 0,
                    terminal_reason=record.terminal_reason,
                    forge_unavailable_since=record.forge_unavailable_since,
                    forge_unavailable_reason=record.forge_unavailable_reason,
                    housekeeping_report=record.housekeeping_report,
                    attempt_note=record.attempt_note,
                    provenance=record.provenance,
                    persona=record.persona,
                    model_alias=record.model_alias,
                    # 118-US2: from the prepared worktree, the same place the
                    # verification row's base comes from, so the status line and
                    # the record can never disagree about what was measured.
                    base_ref=(
                        record.prepared.base_ref
                        if record.prepared is not None
                        else UNKNOWN_BASE_REF
                    ),
                    history=tuple(record.history),
                    free_rebases=record.landing.free_rebases
                    if record.landing is not None
                    else 0,
                    rejection_cause=record.landing.rejection_cause
                    if record.landing is not None
                    else None,
                    # Derived, not stored, so it cannot disagree with the park.
                    awaiting_operator=(
                        record.pending_escalation_id is not None
                        or record.state == NodeState.WAITING_OPERATOR
                    ),
                    queue_state=self._queue_state(record),
                    reruns=record.reruns,
                    depends_on=record.depends_on,
                    depends_on_merged=record.depends_on_merged,
                )
                for node_id, record in self._nodes.items()
            },
            worker_revision=self._worker_revision,
            landing_config=self._landing_config,
            landing_overrides=self._landing_overrides,
            ladder_config=self._ladder_config,
            halt_after_pass=self._halt_after_pass,
            target_repo=self._target_repo,
            observability_bundle=self._observability_bundle,
            observability_error=self._observability_error,
            persona_models={
                name: persona.model_alias
                for name, persona in (
                    *self._personas.items(), (JUDGE_PERSONA, self._recorded_judge),
                )
                if persona is not None and persona.model_alias
            },
        )

    def _queue_state(self, record: NodeRecord) -> str | None:
        if record.landing is None or record.landing.enqueued_at is None:
            return None
        observed = self._landing_queue_states.get(record.node_id)
        if observed == "armed" and record.landing.rearmed_once:
            return "re-armed once"
        return observed

    # --- the main loop (R10) -------------------------------------------------

    @workflow.run
    async def run(self, request: EpicInput) -> EpicStatus:
        """Drive every node of the graph to a terminal state, in declaration order.

        Sequential by design: one node at a time, the first ready one in
        declaration order, re-evaluated after each terminal state. Parallel
        execution is deferred (spec § deferred), and this loop is where it would
        widen — the ready set is already computed, only the picker is narrow.
        """
        graph = request.graph
        # Preserve every recorded history that predates the new terminal
        # activity and its event markers. New runs record the patch once.
        self._observability_enabled = workflow.patched("observability-bundle-v1")
        # Read here because the waits below use it, and a wait's condition may
        # issue no command. A run that began without it keeps its old waits.
        self._ready_nodes_wake = workflow.patched("ready-node-wakes-scheduler-v1")
        if request.graph.inferred_edges and workflow.patched(
            "contention-edge-released-by-dead-predecessor"
        ):
            self._contention_edges = frozenset(
                (edge.node_id, edge.depends_on_merged)
                for edge in request.graph.inferred_edges
            )
        self._observability_started_at = _now()
        self._observe("epic", "started", state=EpicState.RUNNING.value)
        # 053 US3: the worker revision is part of dispatch input, captured once at
        # worker boot, so the query answer can report the worker's revision without
        # re-reading the tree (which would always report the CLI's revision).
        self._worker_revision = request.worker_revision
        # 081-US3 (FR-008): the dials this epic will land on, recorded where the
        # query can reach them. Recorded rather than re-derived: this is the same
        # object `_land`, `_ride_landing` and the classifier are handed, so the
        # reading an operator gets is the configuration those paths run on and
        # cannot drift from it.
        self._landing_config = request.landing_config
        self._escalation_timeout_s = request.config.escalation_timeout_s
        self._landing_poll_interval_s = request.landing_config.poll_interval_s
        self._landing_overrides = tuple(request.landing_overrides)
        # 095-US3 (FR-009): the same move for the ladder's caps. This is the
        # object every `next_action` in this epic is decided by, so the dials an
        # operator reads are the dials the ladder is running on and cannot drift
        # from them.
        self._ladder_config = request.config
        self._codex_owner = request.codex_owner
        # 109-US3 (FR-012): record the halting mode alongside the other dispatch
        # flags so every status/query answer carries it.
        self._halt_after_pass = request.halt_after_pass
        # 118-US2 (FR-007): the declared target repo, carried so a status reader
        # resolves the landing head against the repository this epic actually
        # builds against.
        self._target_repo = request.graph.target_repo
        self._graph = request.graph
        self._packet_policy = validate_packet_policy(request.packet_policy)
        # The concurrency cap is validated here as well as in the CLI (FR-002):
        # `EpicInput` can be constructed without the CLI, so CLI-only validation
        # is not validation. A non-positive cap is a wiring error, not a dispatch
        # decision — fail the epic rather than silently serialise.
        if not isinstance(request.max_concurrent_nodes, int) or isinstance(
            request.max_concurrent_nodes, bool
        ) or request.max_concurrent_nodes < 1:
            raise ApplicationError(
                f"max_concurrent_nodes must be a positive integer, got "
                f"{request.max_concurrent_nodes!r}",
                type=GRAPH_INVALID,
                non_retryable=True,
            )
        # US4 FR-010: a declared subscription-specific limit must be a positive
        # integer, or absent.  An absent limit means "no additional cap beyond
        # max_concurrent_nodes"; a present one caps subscription-routed nodes
        # specifically.
        if request.max_concurrent_subscription_nodes is not None and (
            not isinstance(request.max_concurrent_subscription_nodes, int)
            or isinstance(request.max_concurrent_subscription_nodes, bool)
            or request.max_concurrent_subscription_nodes < 1
        ):
            raise ApplicationError(
                f"max_concurrent_subscription_nodes must be a positive integer or "
                f"None, got {request.max_concurrent_subscription_nodes!r}",
                type=GRAPH_INVALID,
                non_retryable=True,
            )
        # US3 onboarding gate (FR-010, SC-005): the target repo must conform to
        # the factory's assumptions — public, merge queue enabled on the default
        # branch, required checks matching factory.yaml's gates — before a single
        # key is issued or worktree created. A failing profile fails the epic
        # here, with its findings carried in the failure message so the operator
        # is told exactly what to change. Checked at every epic start, never
        # cached (spec § US3 IT).
        profile = await self._onboard_target(graph)
        resolved = await self._resolve(graph, request.config)
        allowance_tokens = tuple(sorted({item.launch_allowance for item in self._personas.values()
                                         if item.launch_allowance is not None}))
        if request.complete_input is not None:
            grant = request.complete_input.grant
            if (request.worker_revision != grant.worker_revision
                or graph.target_repo != grant.target_repo or graph.feature != grant.feature
                or workflow.info().workflow_id != grant.workflow_id
                or [(n.id, n.story_key) for n in graph.nodes] != [('us1', 'US1')]
                or allowance_tokens != (grant.producing_allowance,)):
                raise ApplicationError("complete input workflow/worker/producing authority differs",
                    type="INVALID_COMPLETE_INPUT", non_retryable=True)
        if allowance_tokens:
            declared_owner = await workflow.execute_activity(
                resolve_allowance_owner, AllowanceOwnerRequest(allowance_tokens, graph.target_repo), **_FAST)
            if self._codex_owner is not None and self._codex_owner != declared_owner:
                raise ApplicationError("bounded owner differs from supplied declaration",
                                       type=GRAPH_INVALID, non_retryable=True)
            self._codex_owner = declared_owner
        has_codex_subscription = any(
            item.agent == "codex"
            and effective_route(item.route, item.agent) == ROUTE_SUBSCRIPTION
            for item in self._personas.values()
        )
        if has_codex_subscription and workflow.patched("codex-owner-from-worker"):
            if not allowance_tokens and request.codex_owner is None:
                self._codex_owner = await workflow.execute_activity(
                    resolve_worker_codex_owner,
                    AllowanceOwnerRequest((), graph.target_repo),
                    **_FAST,
                )
            self._owner_handback = self._codex_owner is not None and request.codex_owner is None
        # US4 FR-010: a stable lookup from node id to persona name so the
        # scheduler can count in-flight subscription-routed nodes without recomputing
        # it on every dispatch decision.
        self._persona_by_node_id = {item.node.id: item.node.persona for item in resolved}
        if self._account_execution_allowed:
            routes = {
                item.node.id: effective_route(
                    self._personas[item.node.persona].route,
                    self._personas[item.node.persona].agent,
                )
                for item in resolved
                if self._personas[item.node.persona].agent != DETERMINISTIC_AGENT
            }
            route_refusal = account_execution_route_refusal(routes)
            if route_refusal is not None:
                raise ApplicationError(
                    route_refusal,
                    type=GRAPH_INVALID,
                    non_retryable=True,
                )
        # The one persona no node names, read in the same breath as the graph and
        # under the same snapshot rule: an epic with nobody to score its stories
        # fails here, not four attempts and one spent key later.
        judge = self._recorded_judge
        if judge is None:
            # Legacy histories recorded this separate command. Their absent
            # agent/route facts still require the original declaration.
            judge = await workflow.execute_activity(
                resolve_persona, ResolvePersonaInput(persona=JUDGE_PERSONA), **_FAST
            )
        self._subscription_judging = (
            workflow.patched("subscription-backed-judge")
            and effective_route(judge.route, judge.agent) == ROUTE_SUBSCRIPTION
        )
        self._scoring_requirements = (
            request.scoring_requirements
            if workflow.patched("scorer-readiness-v1")
            else None
        )

        self._nodes = {
            item.node.id: NodeRecord(
                node_id=item.node.id,
                branch=branch_name(graph.epic_id, item.node.id),
                depends_on=tuple(item.node.depends_on),
                depends_on_merged=tuple(item.node.depends_on_merged),
            )
            for item in resolved
        }
        for item in resolved:
            blockers = tuple(item.node.depends_on) + tuple(item.node.depends_on_merged)
            if blockers:
                self._observe(
                    "dag", "blocked", node_id=item.node.id,
                    state=NodeState.PENDING.value,
                    detail="blocked by " + ", ".join(blockers),
                )
            else:
                self._observability_ready.add(item.node.id)
                self._observe(
                    "dag", "ready", node_id=item.node.id,
                    state=NodeState.PENDING.value,
                )

        # The epic's authored text, read once: every node's prompt is cut from
        # these bytes, so a spec edited mid-epic reaches the next epic and not
        # this one (002 FR-010's discipline, applied to prompts).
        sources = await workflow.execute_activity(
            load_prompt_sources,
            LoadPromptSourcesInput(
                specs_root=graph.specs_root,
                feature=graph.feature,
                target_repo=graph.target_repo,
            ),
            **_FAST,
        )

        #: The nodes currently in flight, keyed by node id. The scheduler starts
        #: a `_run_node` task for each ready node while a slot is free, then
        #: parks on a task finishing (or a kill/pause arriving) and recomputes
        #: the ready set against the state that completion left behind (FR-001,
        #: FR-003). `asyncio.create_task` is the SDK's deterministic concurrency
        #: primitive — the same one the landing polls already use — so the fan-out
        #: replays identically (SC-001).
        in_flight: dict[str, asyncio.Task[None]] = {}

        cancelled = False
        while True:
            try:
                if not self._kill_requested:
                    await self._schedule(request, resolved, sources, judge, in_flight)
                if self._kill_requested:
                    # Kill outranks the ladder: every in-flight node closes its own
                    # bracket on the way out — its `_attempt` sees `_kill_requested` in
                    # the `wait_condition`, cancels its adapter, and runs teardown +
                    # salvage before returning (constitution VI). `task.cancel()` would
                    # interrupt that bracket at whatever `await` it was parked on and
                    # skip teardown, so the scheduler does NOT cancel: it waits for each
                    # in-flight task to finish itself, reaping each so the lock-out a
                    # killed node's dependents need is applied (FR-009). A kill that
                    # salvages three of four nodes is a lost-work bug; this is the guard.
                    await self._drain_in_flight(in_flight, resolved)
                    # In here too, because a cancel that arrives together with one of
                    # their own results raises out of them. They pass over what is
                    # already put away, so the second time finishes the first.
                    await self._kill_landings(graph)
                    await self._archive_killed_nodes(graph)
                break
            except (asyncio.CancelledError, ActivityError) as exc:
                # Temporal delivers a cancel here once, and to no node task, so the
                # brackets are still whole: take the kill's way out rather than end
                # where the epic stood. The worker dropping this run from its cache
                # also raises a cancellation, with no reason recorded; nothing may be
                # done about that one, because the run goes on from its history. The
                # marker is for the epics a cancel has already closed, which are still
                # replayed whenever their status is asked for.
                if (
                    cancelled
                    or workflow.cancellation_reason() is None
                    or not is_cancelled_exception(exc)
                    or not workflow.patched("a-cancel-runs-the-kill-sequence-v1")
                ):
                    raise
                cancelled = True
                self._kill_requested = True

        if self._kill_requested:
            self._kill_remaining()
            self._epic_state = EpicState.KILLED
        else:
            self._epic_state = EpicState.COMPLETED
        self._observe(
            "epic", "finished", state=self._epic_state.value
        )
        if self._observability_enabled:
            await self._finalize_observability(graph, request, resolved)
        await self._collect_landed_evidence(graph)
        await self._finalize_epic_packet(graph)
        return self.epic_status()

    async def _schedule(
        self,
        request: EpicInput,
        resolved: Sequence[ResolvedNode],
        sources: PromptSources,
        judge: ResolvedPersona,
        in_flight: dict[str, "asyncio.Task[None]"],
    ) -> None:
        """Dispatch, wait and reap until the epic is finished or a kill is asked for.

        `in_flight` belongs to the caller, which has to close out whatever is
        still in it when this returns, or raises, before every node has ended.
        """
        while True:
            if self._kill_requested:
                break
            if self._paused:
                # Pause stops dispatch and lets every in-flight node finish its
                # ladder — the key lease and the worktree are one bracket, and a
                # node parked halfway would hold an issued key against work
                # nobody is doing (constitution V). The node that *raised* the
                # pause (a PAUSE_EPIC escalation) sets the flag from inside its
                # own `_run_node` before that task is done, so the scheduler must
                # drain the in-flight set — reaping each task as it reaches its
                # terminal state and applying the lock-out its ending demands
                # — *before* it parks, or a dependent whose dependency just
                # failed is left PENDING through the pause instead of KILLED
                # (FR-009). Polling keeps running (passive) so an in-flight
                # landing is not left parked on a live queue, but recovery
                # dispatch waits for resume (US1).
                await self._drain_in_flight(in_flight, resolved)
                self._epic_state = EpicState.PAUSED
                # 008-US2: a question park is paused the same way a PAUSE_EPIC
                # press pauses, but its resume is time-based (the question's 8h
                # expiry) rather than signal-based, and a `wait_condition` with
                # no timeout creates no timer — so the time-skipping test
                # environment cannot advance the clock past the parked wait, and
                # the expiry never fires. The parked node's own `wait_condition`
                # carries the 8h timeout that expires it; the scheduler's wait
                # needs *a* timer too, so the environment can skip the window. A
                # bounded re-wait loop lets the clock advance without changing
                # the resume semantics: the condition is still `not _paused`,
                # and a timeout just re-evaluates it. (PAUSE_EPIC's resume is a
                # signal, which lands as an activation and re-evaluates the
                # condition before any timeout matters.)
                pause_reason = (
                    "operator_question"
                    if any(
                        record.pending_question_id is not None
                        for record in self._nodes.values()
                    )
                    else "operator_pause"
                )
                self._observe(
                    "scheduler", "started", phase="paused_idle",
                    state=EpicState.PAUSED.value, reason_class=pause_reason,
                )
                while self._paused and not self._kill_requested:
                    try:
                        await workflow.wait_condition(
                            lambda: not self._paused or self._kill_requested,
                            timeout=timedelta(seconds=QUESTION_TIMEOUT_S),
                        )
                    except asyncio.TimeoutError:
                        continue
                self._observe(
                    "scheduler", "ended", phase="paused_idle",
                    state=(
                        EpicState.KILLED.value
                        if self._kill_requested
                        else EpicState.RUNNING.value
                    ),
                    reason_class=pause_reason,
                )
                if not self._kill_requested:
                    self._epic_state = EpicState.RUNNING
                continue

            # Fill every free slot with a ready node. The ready set is read
            # fresh each pass — never cached across a completion — so a node
            # whose dependency just failed is not dispatched (FR-003, SC-003).
            # A REJECTED landing is a recovery, not a fresh dispatch: it routes
            # through `_run_recovery` (sync → debugger → re-verify → re-enqueue,
            # or escalate), which is the path the queue rejection came in on
            # (US2). Routing it through `_run_node` would re-issue a key and run
            # a fresh agent against a tree that already verified — the wrong
            # kind of work, charged to the wrong rung — so the scheduler picks
            # the handler the same way the base loop did, only now N of either
            # may be in flight at once.
            for item in self._ready_set(resolved):
                if self._kill_requested:
                    break
                if len(in_flight) >= request.max_concurrent_nodes:
                    break
                if item.node.id in in_flight:
                    continue
                if item.node.id not in self._observability_ready:
                    self._observability_ready.add(item.node.id)
                    self._observe(
                        "dag", "ready", node_id=item.node.id,
                        state=self._nodes[item.node.id].state.value,
                    )
                if not self._has_a_slot(item, in_flight, request):
                    continue
                landing = self._nodes[item.node.id].landing
                self._observe(
                    "scheduler",
                    "dispatched",
                    node_id=item.node.id,
                    state=self._nodes[item.node.id].state.value,
                )
                if landing is not None and landing.state == LandingState.REJECTED:
                    in_flight[item.node.id] = asyncio.create_task(
                        self._run_recovery(item, request, sources, judge)
                    )
                else:
                    in_flight[item.node.id] = asyncio.create_task(
                        self._run_node(item, request, sources, judge)
                    )

            if not in_flight:
                # No recovery pending and no fresh node ready. That is only the
                # epic's end when every landing is terminal (MERGED or KILLED);
                # a landing still riding the queue — or about to be rejected into
                # a recovery — parks the scheduler until the queue is done with
                # it (US1-S4), and a REJECTED landing wakes it into a recovery.
                if self._all_landings_terminal():
                    self._lock_out_dependents(resolved)
                    if self._contention_edges and self._ready_set(resolved):
                        # A story locked out just now can no longer merge, which
                        # releases one that only shared a file with it.
                        continue
                    if self._a_park_holds_work(resolved) and workflow.patched(
                        "a-parked-node-holds-the-epic-v1"
                    ):
                        # A resume ran what it could. Ending here would report
                        # COMPLETED above a story nobody ever tried.
                        self._paused = True
                        continue
                    break
                self._observe(
                    "scheduler", "started", phase="idle",
                    detail="waiting for landing or recovery",
                )
                await workflow.wait_condition(
                    lambda: self._all_landings_terminal()
                    or self._next_recovery(resolved) is not None
                    or self._kill_requested
                    or self._may_dispatch(resolved, in_flight, request)
                )
                self._observe(
                    "scheduler", "ended", phase="idle",
                    detail="landing or recovery became actionable",
                )
                continue

            # Park on the first in-flight node to reach a terminal state (or a
            # kill/pause arriving). `wait_condition` re-evaluates on every
            # activation, so a completion is picked up the moment it lands and a
            # slot frees immediately (FR-001). A landing is read by its own poll
            # task, so a merge or a rejection finishes no node here: a story it
            # made ready ends the wait too, when a slot is free for it. The
            # predicate is a pure function of task and node state and the
            # kill/pause flags, so it replays identically.
            await workflow.wait_condition(
                lambda: any(task.done() for task in in_flight.values())
                or self._kill_requested
                or self._paused
                or self._may_dispatch(resolved, in_flight, request)
            )

            # Reap every finished task, release its slot, and apply the lock-out
            # its terminal state demands — scoped to that node's dependents, so
            # unrelated in-flight nodes are never touched (FR-009). The ready set
            # is recomputed on the next pass against the state this left behind.
            for node_id, task in list(in_flight.items()):
                if not task.done():
                    continue
                await self._reap_finished(node_id, task, in_flight, resolved)

    def _observe(
        self,
        category: str,
        action: str,
        *,
        node_id: str | None = None,
        attempt: int | None = None,
        phase: str | None = None,
        state: str | None = None,
        detail: str | None = None,
        persona: str | None = None,
        model_alias: str | None = None,
        route: str | None = None,
        rung: str | None = None,
        reason_class: str | None = None,
    ) -> None:
        if not self._observability_enabled:
            return
        self._observability_events.append(
            BundleEvent(
                sequence=len(self._observability_events) + 1,
                at=_now(),
                category=category,
                action=action,
                node_id=node_id,
                attempt=attempt,
                phase=phase,
                state=state,
                detail=detail,
                persona=persona,
                model_alias=model_alias,
                route=route,
                rung=rung,
                reason_class=reason_class,
            )
        )

    def _observe_verification_error(
        self, node_id: str, attempt: int, error: BaseException
    ) -> None:
        self._observe(
            "verification", "ended", node_id=node_id, attempt=attempt,
            phase="verification", state="ERROR",
            detail=_terminal_reason_class(_failure_detail(error)),
        )

    async def _finalize_observability(
        self,
        graph: WorkGraph,
        request: EpicInput,
        resolved: Sequence[ResolvedNode],
    ) -> None:
        completed_at = _now()
        nodes = []
        dependencies = {
            item.node.id: (
                tuple(item.node.depends_on), tuple(item.node.depends_on_merged)
            )
            for item in resolved
        }
        # Build from the workflow's normalized records. Some compatibility
        # callers reconstruct only the WorkGraph envelope, leaving its node
        # payloads as dictionaries even though the resolved runtime state is
        # fully typed.
        for node_id, record in self._nodes.items():
            queue_history = tuple(
                {
                    "at": outcome.at,
                    "outcome": outcome.outcome.value,
                    "failing_checks": outcome.failing_checks,
                }
                for outcome in (record.landing.outcomes if record.landing else ())
            )
            node_dependencies = dependencies.get(node_id, ((), ()))
            nodes.append(
                BundleNode(
                    node_id=node_id,
                    state=record.state.value,
                    attempt=record.attempt,
                    persona=record.persona,
                    model_alias=record.model_alias,
                    base_ref=record.base_ref,
                    verified=record.verified,
                    terminal_reason=_terminal_reason_class(record.terminal_reason),
                    escalations=tuple(
                        {"resolution": resolution}
                        for resolution in record.escalations
                    ) + (
                        ({"ending_answer_recorded": True},)
                        if record.ending_answer is not None
                        else ()
                    ),
                    pr_number=record.landing.pr_number if record.landing else None,
                    queue_history=queue_history,
                    recovery_cycles=(
                        record.landing.recovery_cycles if record.landing else 0
                    ),
                    free_rebases=(record.landing.free_rebases if record.landing else 0),
                    rejection_cause=(
                        record.landing.rejection_cause.value
                        if record.landing and record.landing.rejection_cause
                        else None
                    ),
                    merged_at=(record.landing.merged_at if record.landing else None),
                    merge_commit_sha=(
                        record.landing.merge_commit_sha if record.landing else None
                    ),
                    depends_on=node_dependencies[0],
                    depends_on_merged=node_dependencies[1],
                )
            )
        config = {
            "max_concurrent_nodes": request.max_concurrent_nodes,
            "max_concurrent_subscription_nodes": request.max_concurrent_subscription_nodes,
            "halt_after_pass": request.halt_after_pass,
            "diff_refusal_bytes": request.diff_refusal_bytes,
            "verify_order": request.verify_order,
            "ladder": asdict(request.config),
            "landing": asdict(request.landing_config),
            "landing_overrides": request.landing_overrides,
        }
        bundle = BundleInput(
            epic_id=graph.epic_id,
            run_id=workflow.info().run_id,
            target=graph.target_repo,
            outcome=self._epic_state.value.lower(),
            started_at=self._observability_started_at or completed_at,
            completed_at=completed_at,
            worker_revision=self._worker_revision,
            target_commit=next(
                (record.base_ref for record in self._nodes.values() if record.base_ref),
                None,
            ),
            config=config,
            nodes=tuple(nodes),
            events=tuple(self._observability_events),
        )
        try:
            output = await workflow.execute_activity(
                finalize_observability_bundle,
                FinalizeObservabilityInput(
                    redact_bundle_input(bundle, registered=False)
                ),
                **_FAST,
            )
        except Exception as error:
            self._observability_error = _failure_detail(error)
            workflow.logger.warning(
                "observability bundle for %s failed: %s", graph.epic_id, error
            )
            return
        self._observability_bundle = output.directory or None
        self._observability_error = output.error

    async def _collect_landed_evidence(self, graph: WorkGraph) -> None:
        if not self._packet_policy.enabled or not self._packet_policy.intake:
            return
        if not workflow.patched("landed-evidence-v1"):
            return
        for node in graph.nodes:
            landing = self._nodes[node.id].landing
            if landing is None or landing.state != LandingState.MERGED or not landing.merge_commit_sha:
                continue
            try:
                result = await workflow.execute_activity(
                    collect_landed_evidence, CollectLandedEvidenceInput(
                        target=graph.target_repo, epic_id=graph.epic_id, node_id=node.id,
                        landed_revision=landing.merge_commit_sha, epic_run_id=workflow.info().run_id,
                        packet_policy=self._packet_policy,
                    ), start_to_close_timeout=timedelta(minutes=10),
                    retry_policy=RetryPolicy(initial_interval=timedelta(seconds=60),
                        backoff_coefficient=2, maximum_interval=timedelta(seconds=300), maximum_attempts=9),
                )
                if result.status == "refused":
                    workflow.logger.warning("landed evidence for %s refused: %s", node.id, result.reason)
            except Exception as error:
                workflow.logger.warning("landed evidence for %s failed: %s", node.id, error)

    async def _finalize_epic_packet(self, graph: WorkGraph) -> None:
        if not self._packet_policy.enabled: return
        nodes = []
        for node in graph.nodes:
            record, state = self._nodes[node.id], self._nodes[node.id].state.value.lower()
            reason, unlaunched = record.terminal_reason or "", record.prepared is None
            if unlaunched:
                reasons = [_unlaunched_dependency_reason(dependency, merged=False) for dependency in node.depends_on
                    if self._nodes[dependency].state.value.lower() not in {"passed", "merged"}]
                reasons.extend(_unlaunched_dependency_reason(dependency, merged=True) for dependency in node.depends_on_merged
                    if self._nodes[dependency].state != NodeState.MERGED)
                reason, state = "; ".join(reasons) or "never launched", "not-run"
            packet_id = self._packet_id(graph.epic_id, node.id, record.attempt, state)
            nodes.append(PacketNode(node.id, state, reason, self._packet_records.get(packet_id) or "missing"))
        try:
            await workflow.execute_activity(finalize_epic_packet, FinalizeEpicPacketInput(
                packet_id=self._packet_name(f"{graph.epic_id}:_epic"), target=graph.target_repo, epic_id=graph.epic_id,
                outcome="killed" if self._kill_requested else "completed", nodes=tuple(nodes),
                max_evidence_bytes=self._packet_policy.max_evidence_bytes),
                start_to_close_timeout=_PROXY["start_to_close_timeout"],
                retry_policy=RetryPolicy(maximum_attempts=self._packet_policy.max_attempts))
        except Exception as error:
            workflow.logger.warning("epic packet finalization for %s failed: %s", graph.epic_id, error)

    async def _onboard_target(self, graph: WorkGraph) -> TargetRepoProfile:
        """Validate the target repo before anything dispatches (FR-010, SC-005).

        The onboarding gate is structural and live at every epic start: it reads
        the repo's visibility, merge-queue rule and required checks via the
        `validate_target_repo` activity, and its `factory.yaml` through the 002
        loader. A failing profile fails the epic here — before `resolve_graph`,
        before any key is issued, before any worktree is prepared — with its
        findings rendered into the failure message so the operator is told which
        check failed and how to fix it. There is no caching: onboarding is a
        property of a repo that can change between epics, so it is re-read every
        time (spec § US3 IT).
        """
        profile: TargetRepoProfile = await workflow.execute_activity(
            validate_target_repo,
            ValidateTargetRepoInput(target_repo=graph.target_repo),
            **_FAST,
        )
        refusal = account_execution_run_refusal(
            profile.account_execution_allowed,
            halt_after_pass=self._halt_after_pass,
        )
        if refusal is not None:
            raise ApplicationError(
                refusal,
                type=GRAPH_INVALID,
                non_retryable=True,
            )
        if profile.passed:
            return profile

        failed = [f for f in profile.findings if not f.passed]

        # An epic dispatched with --halt-after-pass will never open a proposal,
        # never enter a queue and never land, so the onboarding findings that
        # describe HOW it would land cannot disqualify it. Every forge-dependent
        # check is a landing check — see `_LANDING_ONLY_CHECKS` — and the local
        # tree checks (gitignore, registry, manifest) still gate the dispatch.
        #
        # Without this, the demo could not run at all. Its repo is a local
        # git init with no remote, `gh` in the image is unauthenticated, and
        # `container/compose.demo.yaml` documents GH_TOKEN as optional --
        # "the demo itself does not require it to start". It did:
        #
        #   GRAPH_INVALID: target repo /home/ergane/repo failed onboarding;
        #     nothing dispatches against an unvalidated repo:
        #     [FAIL] repo_read: could not read the repo via its forge
        #       (GH_REFUSED): To get started with GitHub CLI, please run:
        #       gh auth login
        #
        # Measured 2026-08-26. `evaluate_init_facts` already exists because "a
        # repo with no GitHub remote is exactly the repo whose *local* findings
        # matter most" (onboard.py:405-412); this is that same reasoning applied
        # to the verdict rather than only to which findings get collected.
        if self._halt_after_pass:
            failed = [f for f in failed if not _is_landing_only_check(f.check)]
            # `blocking`, as the profile's own verdict reads them: a warning left
            # over from the landing findings refuses nothing by itself.
            if not any(f.blocking for f in failed):
                workflow.logger.info(
                    "target repo %s has no forge the factory can read; dispatching "
                    "anyway because --halt-after-pass means this epic never lands",
                    graph.target_repo,
                )
                return profile

        findings = "\n".join(f"  [{f.mark}] {f.check}: {f.detail}" for f in failed)
        raise ApplicationError(
            f"target repo {graph.target_repo} failed onboarding; nothing "
            f"dispatches against an unvalidated repo:\n{findings}",
            type=GRAPH_INVALID,
            non_retryable=True,
        )

    async def _resolve(
        self, graph: WorkGraph, config: VerificationConfig
    ) -> list[ResolvedNode]:
        """Validate the graph against the persona registry, or fail the epic.

        The rejection is re-raised as the workflow's own failure carrying the
        validator's message verbatim, because that message names the offending
        node and an `ActivityError`'s does not: an operator holding a ten-node
        epic needs "node 'us2' depends on 'us7', which is not a declared node",
        not "Activity task failed". Failing the workflow — rather than any node —
        is the honest shape: an epic that cannot be scheduled has no node to
        charge it to.
        """
        try:
            resolved = await workflow.execute_activity(resolve_graph, graph, **_FAST)
        except ActivityError as exc:
            invalid = exc.cause
            if isinstance(invalid, ApplicationError) and invalid.type == GRAPH_INVALID:
                raise ApplicationError(
                    invalid.message, type=GRAPH_INVALID, non_retryable=True
                ) from exc
            raise

        self._recorded_judge = None
        self._recorded_routing = False
        snapshots = [item.routing_snapshot for item in resolved
                     if item.routing_snapshot is not None]
        if snapshots:
            self._consume_routing_snapshot(graph, config, resolved, snapshots)
            return resolved

        # Legacy activity payloads omitted agent/route and role routing. Only
        # those histories require their original live declaration and separate
        # judge command; missing facts cannot be reconstructed from an alias.
        registry = self._read_registry()
        # Node personas first. Their aliases come from the resolution the
        # activity above just did, so an ordinary attempt is routed by exactly
        # the bytes `resolve_graph` validated; the registry supplies the `agent`
        # beside them, which `ResolvedNode` does not carry.
        self._personas = {
            item.node.persona: ResolvedPersona(
                persona=item.node.persona,
                model_alias=item.model_alias,
                models=list(item.models),
                agent=self._agent_of(registry, item.node.persona),
                # 154-US1: the route travels beside the agent, read from the
                # same frozen registry read — a mid-epic worker restart
                # re-derives the identical pair (FR-003).
                route=self._route_of(registry, item.node.persona),
                reasoning_effort=item.reasoning_effort,
                launch_allowance=item.launch_allowance,
            )
            for item in resolved
        }
        # Then the personas no node declares but a rung may still select. A rung
        # persona the registry does not have is left *out* of the snapshot rather
        # than failing the epic: an epic that never takes that rung is perfectly
        # dispatchable, and a node that does take it fails by name (FR-005).
        for persona_name in self._rung_personas(config):
            if persona_name in self._personas:
                continue
            entry = registry.get(persona_name)
            if entry is None or entry.model is None:
                continue
            self._personas[persona_name] = ResolvedPersona(
                persona=persona_name,
                model_alias=entry.model,
                models=[alias for alias in (entry.model, entry.fallback) if alias],
                agent=entry.agent,
                route=entry.route,
                reasoning_effort=entry.reasoning_effort,
                launch_allowance=entry.launch_allowance,
            )
        return resolved

    def _consume_routing_snapshot(self, graph, config, resolved, snapshots) -> None:
        """Validate recorded identities before owner admission or key issuance.

        The legacy absence above is a payload discriminator, so old histories
        retain their exact activity sequence without a new patch command.
        Registry validation is pure here; it reads no file or environment.
        """
        from pathlib import Path
        from factory.config import ConfigError, _build_persona
        from factory.activities.agent_activities import _resolve_node, _resolve_persona
        from factory.workgraph.adapter import _ADAPTERS

        def refuse(message):
            raise ApplicationError(
                f"epic '{graph.epic_id}' recorded routing: {message}",
                type=GRAPH_INVALID, non_retryable=True,
            )

        snapshot = snapshots[0]
        if (len(snapshots) != 1 or resolved[0].routing_snapshot is not snapshot
                or type(snapshot.version) is not int or snapshot.version != 1
                or snapshot.graph is None
                or asdict(snapshot.graph) != asdict(graph)):
            refuse("snapshot version/location or graph binding differs")
        if [asdict(item.node) for item in resolved] != [asdict(node) for node in graph.nodes]:
            refuse("node identities differ from the declared graph")
        registry = {}
        for name, entry in snapshot.personas.items():
            if (entry.persona != name or not entry.agent or not entry.route
                    or not 1 <= len(entry.models) <= 2 or entry.models[0] != entry.model_alias
                    or entry.write_scope is None or entry.needs_worktree is None):
                refuse(f"persona '{name}' has incomplete or foreign routing")
            try:
                registry[name] = _build_persona(Path("recorded-routing"), name, {
                    "agent": entry.agent, "route": entry.route, "model": entry.model_alias,
                    "fallback": entry.models[1] if len(entry.models) == 2 else None,
                    "timeout": entry.timeout_s, "context_window": entry.context_window,
                    "reasoning_effort": entry.reasoning_effort,
                    "launch_allowance": entry.launch_allowance,
                    "max_output_tokens": entry.max_output_tokens,
                    "write_scope": entry.write_scope, "needs_worktree": entry.needs_worktree,
                })
            except ConfigError as exc:
                refuse(str(exc))
            if _resolve_persona(name, registry[name], complete=True) != entry:
                refuse(f"persona '{name}' has noncanonical routing")
        for item in resolved:
            entry = registry.get(item.node.persona)
            if entry is None:
                refuse(f"node '{item.node.id}' persona '{item.node.persona}' is missing")
            if entry.agent not in _ADAPTERS:
                refuse(f"node '{item.node.id}' persona '{item.node.persona}' "
                       f"names unavailable runner '{entry.agent}'")
            if replace(item, routing_snapshot=None) != _resolve_node(item.node, entry):
                refuse(f"node '{item.node.id}' persona '{item.node.persona}' routing differs")
        judge = snapshot.personas.get(JUDGE_PERSONA)
        if judge is None:
            refuse(f"persona '{JUDGE_PERSONA}' is missing")
        applicable = {node.persona for node in graph.nodes} | set(self._rung_personas(config))
        self._personas = {name: entry for name, entry in snapshot.personas.items()
                          if name in applicable}
        self._recorded_judge = judge
        self._recorded_routing = True

    def _attempt_limits(self, resolved, routing) -> tuple[int, int | None]:
        """New attempts use the selected role's recorded limits and node override."""
        if not self._recorded_routing:
            return resolved.timeout_s, resolved.context_window
        timeout = resolved.node.timeout_override_s or routing.timeout_s
        if timeout is None:
            raise ApplicationError(
                f"node '{resolved.node.id}' selected persona '{routing.persona}' "
                "has no recorded timeout", type=GRAPH_INVALID, non_retryable=True,
            )
        return timeout, routing.context_window

    def _attempt_scope(self, resolved, routing) -> str:
        return routing.write_scope if self._recorded_routing and routing is not None else resolved.write_scope

    @staticmethod
    def _rung_personas(config: VerificationConfig) -> list[str]:
        """Every persona a rung may select that no node need declare."""
        return rung_personas(config)

    @staticmethod
    def _agent_of(registry: dict[str, Persona], persona_name: str) -> str:
        """The `agent` a persona declares, or empty when the registry lacks it.

        Empty is what it has always been for an unresolvable entry, and
        `_is_subscription_node` still reads it as "not a subscription node" — a
        routing misconfiguration fails the node on its own terms rather than
        being silently counted here.
        """
        entry = registry.get(persona_name)
        return entry.agent if entry is not None else ""

    @staticmethod
    def _route_of(registry: dict[str, Persona], persona_name: str) -> str:
        """The `route` a persona carries (154-US1), or empty when the registry
        lacks it — empty meaning the same unresolvable entry `_agent_of` reads
        empty, answered by `effective_route` from the legacy sentinel."""
        entry = registry.get(persona_name)
        return entry.route if entry is not None else ""

    @staticmethod
    def _rung_selection(
        action: NextAction, node: WorkNode, config: VerificationConfig
    ) -> tuple[str, str]:
        """Which persona the next attempt runs as, and which rung chose it.

        Pure, and a function of the ladder's decision alone (trap 9): the same
        action on the same node picks the same persona on a replay. The label
        travels with the name because the two are one decision, and because a
        failure to resolve the persona has to be able to say which rung asked
        for it.

        `PROMOTE` is a rung like the debugger's: the ladder only returns it when
        an operator configured a promotion persona (`_promotion_available`), and
        the attempt is recorded under that persona — which is what keeps
        `_promotion_cycles_spent` counting the rung rather than the node.
        """
        if action == NextAction.DEBUGGER:
            return DEBUGGER_PERSONA, "debugger rung"
        if action == NextAction.PROMOTE and config.promotion_persona:
            return config.promotion_persona, "promotion rung"
        return node.persona, "node's own routing"

    def _routing_for(self, persona_name: str, *, rung: str) -> ResolvedPersona:
        """The one entry an attempt's agent and model alias both come from.

        FR-002 in a function: there is no path that answers "which agent" without
        answering "which model", so the key minted for an attempt and the process
        that runs it cannot disagree about which persona is working.

        FR-005: a rung naming a persona the epic's snapshot never resolved fails
        the node here, naming both, rather than falling back to the node's own
        model. The fallback is the failure mode being ruled out — it would spend
        a debugger cycle running the builder that had already failed three times,
        and report a stronger rung in the ledger while doing it.
        """
        entry = self._personas.get(persona_name)
        if entry is None:
            raise ApplicationError(
                f"the {rung} selected persona '{persona_name}', which is not in "
                f"this epic's persona snapshot: it was not resolvable from the "
                f"registry at epic start, so there is no model to run it under. "
                f"Add '{persona_name}' to personas.yaml and start the epic again "
                f"(constitution VII).",
                type=GRAPH_INVALID,
                non_retryable=True,
            )
        if self._recorded_routing:
            from factory.workgraph.adapter import _ADAPTERS
            if entry.agent not in _ADAPTERS:
                raise ApplicationError(
                    f"the {rung} selected persona '{persona_name}', which names "
                    f"unavailable runner '{entry.agent}'", type=GRAPH_INVALID, non_retryable=True,
                )
        return entry

    def _recorded_model_alias(self, persona_name: str) -> str:
        """The alias to *report* for an attempt routed to this persona (075-US3).

        The same snapshot `_routing_for` selects from, read for the reporting
        path rather than the routing one — so the alias status shows and the
        alias the attempt runs cannot come from two different resolutions
        (FR-002's reasoning applied to the report).

        Where the two paths differ is the unresolvable case: `_routing_for`
        raises, because there is no model to dispatch under, and this returns
        `UNRESOLVED_MODEL_ALIAS`, because there is still something true to say.
        The fallback being ruled out is the node's own alias: a debugger rung
        reported as the implementer's model is exactly what let this defect run
        for eight days (FR-011, US3-S3).
        """
        entry = self._personas.get(persona_name)
        return entry.model_alias if entry is not None else UNRESOLVED_MODEL_ALIAS

    def _read_registry(self) -> dict[str, Persona]:
        """Compatibility read for legacy activity payloads only.

        Old history lacks runner/route and recovery entries. Replay therefore
        requires its original registry; arbitrary current configuration is not
        compatible. New complete snapshots never reach this filesystem read.
        An unavailable legacy declaration retains its historical empty result.
        """
        from factory.config import load_personas

        try:
            return load_personas()
        except Exception:
            return {}

    def _is_subscription_node(self, persona_name: str) -> bool:
        """Whether a node routed to this persona runs against the operator's subscription.

        The registry snapshot is filled during `_resolve`; an unknown persona is
        treated as non-subscription so a routing misconfiguration fails the node
        on its own terms rather than being silently counted here.

        154-US1 (FR-006): reads the route axis, not the agent name — a
        snapshot entry resolved before the route field existed is answered by
        `effective_route` from the legacy sentinel, so a pre-field payload
        still reads as itself.
        """
        persona = self._personas.get(persona_name)
        return persona is not None and (
            effective_route(persona.route, persona.agent) == ROUTE_SUBSCRIPTION
        )

    def _subscription_nodes_in_flight(
        self, in_flight: dict[str, asyncio.Task[None]]
    ) -> int:
        """How many in-flight nodes were originally routed through subscription."""
        return sum(
            1
            for node_id in in_flight
            if self._is_subscription_node(self._persona_by_node_id.get(node_id, ""))
        )

    def _has_a_slot(
        self,
        item: ResolvedNode,
        in_flight: dict[str, asyncio.Task[None]],
        request: EpicInput,
    ) -> bool:
        """Whether a ready node may start beside what is already in flight.

        US4 FR-010: a declared subscription limit bounds how many
        subscription-routed nodes this epic dispatches at once. It is not
        credential serialization; the effective-rung owner is.
        """
        if item.node.id in in_flight or len(in_flight) >= request.max_concurrent_nodes:
            return False
        limit = request.max_concurrent_subscription_nodes
        return (
            limit is None
            or not self._is_subscription_node(item.node.persona)
            or self._subscription_nodes_in_flight(in_flight) < limit
        )

    def _may_dispatch(
        self,
        resolved: Sequence[ResolvedNode],
        in_flight: dict[str, asyncio.Task[None]],
        request: EpicInput,
    ) -> bool:
        """Whether the scheduler would start something if it looked again now.

        It asks `_has_a_slot`, as the dispatch loop does, because a wake the loop
        then declined would come straight back without ever yielding.
        """
        return self._ready_nodes_wake and any(
            self._has_a_slot(item, in_flight, request)
            for item in self._ready_set(resolved)
        )

    def _next_recovery(self, resolved: Sequence[ResolvedNode]) -> ResolvedNode | None:
        """The first node whose landing is REJECTED and pending a recovery cycle.

        A rejection parks the node (`landing.state == REJECTED`) but never makes
        it terminal — the recovery routing (US2) owns what happens next. Recovery
        outranks a fresh PENDING node in the scheduler: stranded verified work is
        the more expensive kind of idle (plan.md § US2). Declaration order is the
        tiebreak, so recovery order is the authored order (R10).
        """
        for item in resolved:
            landing = self._nodes[item.node.id].landing
            if landing is not None and landing.state == LandingState.REJECTED:
                return item
        return None

    def _ready_set(self, resolved: Sequence[ResolvedNode]) -> list[ResolvedNode]:
        """Every node the scheduler may dispatch right now, in dispatch order.

        Recovery outranks fresh dispatch (plan.md § US2): a REJECTED landing is
        verified work that must not sit idle while independent fresh nodes run.
        Within each class, declaration order is the visible tiebreak whenever
        more than one node is ready, and the deriver emits stories in spec order,
        so the spec author's sequencing is what an operator sees run (R10).

        Two kinds of edge, distinguished by what unlocks them (FR-009): a
        `depends_on` edge unlocks when the dependency is *verified* — its ladder
        PASSed, `record.verified` — while a `depends_on_merged` edge unlocks only
        when the dependency has *merged*, `state == MERGED`. A verified but
        still-enqueued dependency therefore releases its verified-gated
        dependents while its own landing is still riding the queue (US1-S4).

        The set is a pure function of graph data and node state, so it is
        replay-identical (SC-001) — and it is recomputed against current state
        every time a slot frees, never cached across a completion, so a node
        whose dependency just failed cannot slip through the gap (FR-003,
        SC-003).
        """
        ready: list[ResolvedNode] = []
        for item in resolved:
            landing = self._nodes[item.node.id].landing
            if landing is not None and landing.state == LandingState.REJECTED:
                ready.append(item)
        for item in resolved:
            if self._nodes[item.node.id].state != NodeState.PENDING:
                continue
            if self._edges_satisfied(item.node):
                ready.append(item)
        return ready

    def _edges_satisfied(self, node: WorkNode) -> bool:
        """Whether every one of `node`'s two edge kinds is unlocked (FR-009).

        A merge-edge that only keeps two stories off one file is also unlocked by
        a dependency that can no longer merge: nothing of it will land, so there
        is nothing left to collide with and no code the dependent was promised.
        """
        if not all(
            self._nodes[dependency].verified
            for dependency in node.depends_on
        ):
            return False
        if not all(
            self._nodes[dependency].state == NodeState.MERGED
            or (
                (node.id, dependency) in self._contention_edges
                and self._can_no_longer_merge(dependency)
            )
            for dependency in node.depends_on_merged
        ):
            return False
        return True

    def _lock_out_dependents(self, resolved: Sequence[ResolvedNode]) -> None:
        """Kill what can no longer be dispatched, transitively (SC-002, FR-009).

        Run when a finished node is reaped, and at the scheduler's exit once
        nothing is ready or in flight and every landing is terminal. The exit
        sweep accounts for landings that ended terminal-but-unmerged on their
        background tasks without pre-empting a ready dispatch. A dependent is
        marked KILLED with a reason naming each dead edge, without a
        worktree, a key or an attempt — the edge stayed locked, so there is
        nothing to salvage and nothing to sweep — and the pass repeats until it
        settles, because a chain three deep dies all at once.

        A dependent whose edge is the dependency's *verdict* is never touched once
        that verdict exists, whether it was dispatched already or is still waiting
        for a slot: nothing that happens to the landing afterwards takes the
        verdict back. Only a merge-gated dependent still waiting for MERGED can be
        locked out by a landing that will never merge.
        """
        settled = False
        while not settled:
            settled = True
            for item in resolved:
                record = self._nodes[item.node.id]
                if record.state != NodeState.PENDING:
                    continue
                reasons = []
                for dependencies, merged in (
                    (item.node.depends_on, False),
                    (item.node.depends_on_merged, True),
                ):
                    for dependency in dependencies:
                        # Ask the existing predicate about one edge, preserving
                        # its park guard and both edge kinds' exact deadness.
                        edge = replace(
                            item.node,
                            depends_on=[] if merged else [dependency],
                            depends_on_merged=[dependency] if merged else [],
                        )
                        if self._dead_edge(edge):
                            reasons.append(_unlaunched_dependency_reason(dependency, merged=merged))
                if reasons:
                    record.state = NodeState.KILLED
                    record.terminal_reason = "not dispatched: " + "; ".join(reasons)
                    settled = False

    def _dead_edge(self, node: WorkNode) -> bool:
        """Whether any of `node`'s dependencies can never satisfy its edge.

        A `depends_on` edge is dead when its dependency ended without a verdict.
        One that verified has opened the edge for good, however its landing ended
        and whatever state that left the node in, as `_edges_satisfied` reads it.
        """
        for dependency in node.depends_on:
            record = self._nodes[dependency]
            # The marker is read only where the two readings differ, so no other
            # history gains one.
            if record.state in _UNREACHABLE and not (
                record.verified
                and workflow.patched("verified-edge-outlives-its-landing")
            ):
                return True
        # A merge-gated dependency's edge is dead when it can no longer merge,
        # unless the edge only orders two stories over a file: that one is
        # satisfied by the same ending, in `_edges_satisfied`.
        return any(
            self._can_no_longer_merge(dependency)
            and (node.id, dependency) not in self._contention_edges
            for dependency in node.depends_on_merged
        )

    def _can_no_longer_merge(self, node_id: str) -> bool:
        """Whether a dependency ended without its work reaching the target branch.

        It ended FAILED/KILLED outright, or its landing ended terminal without
        merging. A verified dependency still riding the queue might still merge.
        """
        record = self._nodes[node_id]
        if record.state == _PARKED:
            # 079-US4 (FR-013): a park is not a death, and the landing half
            # of the park would otherwise say it was. A `PAUSE_EPIC` press on
            # the landing page ends the landing KILLED — nothing is driving
            # the PR while the epic is stopped — and reading that as a dead
            # edge kills the merge-gated dependents the press was supposed to
            # leave standing. Keyed on the *node's* park rather than on the
            # landing's state, so a node that ended KILLED with an unmerged
            # landing is untouched: that is the control (US4-S4).
            return False
        return record.state in _UNREACHABLE or self._landing_unmerged_terminal(node_id)

    def _a_park_holds_work(self, resolved: Sequence[ResolvedNode]) -> bool:
        """Whether a story is still PENDING because the one it waits for is parked.

        Asked once nothing is ready, in flight or landing. A parked story that
        holds nothing back does not count: it owes only its operator, and the
        epic may complete around it (079-US4).
        """
        return any(
            self._nodes[item.node.id].state == NodeState.PENDING
            and any(
                self._nodes[dependency].state == _PARKED
                for dependency in (*item.node.depends_on, *item.node.depends_on_merged)
            )
            for item in resolved
        )

    def _landing_unmerged_terminal(self, node_id: str) -> bool:
        """Whether a node's landing ended terminal without merging (FR-009)."""
        landing = self._nodes[node_id].landing
        return (
            landing is not None
            and landing.state in _LANDING_TERMINAL
            and landing.state != LandingState.MERGED
        )

    def _all_landings_terminal(self) -> bool:
        """Whether every open landing has reached a terminal state.

        The main loop's second exit condition (US1-S4): an epic whose nodes are
        all terminal is not done until the queue has finished with every landing
        it was given. A node with no landing (never verified, killed, failed) owes
        nothing here.
        """
        return all(
            record.landing is None or record.landing.state in _LANDING_TERMINAL
            for record in self._nodes.values()
        )

    async def _drain_in_flight(
        self,
        in_flight: dict[str, "asyncio.Task[None]"],
        resolved: Sequence[ResolvedNode],
    ) -> None:
        """Wait for every in-flight node to finish, reaping each as it does.

        Used by the pause and the kill paths, which both need the in-flight set
        empty and every finished node's lock-out applied *before* they take their
        next step: a pause parks the scheduler (so the drain must run first, or
        a node that raised the pause mid-`_close_out` is left un-reaped and its
        dependents stay PENDING through the pause), and a kill waits for the
        epic's last bracket to close before it accounts for the rest.

        Each `_run_node` closes its own bracket — teardown, salvage — on its way
        out, so the drain only reaps: it waits on a task finishing, releases the
        slot, and applies the lock-out a non-PASSED terminal demands (FR-009).
        It does NOT cancel the tasks: cancelling would interrupt `_run_node` at
        whatever `await` it was parked on and skip teardown (constitution VI).
        The predicate is a pure function of task state, so it replays
        identically (SC-005).

        008-US2: a node parked on an operator question (WAITING_OPERATOR) is
        in-flight but not done — its `_run_node` is parked in a `wait_condition`
        for the answer, holding its slot for up to the question's 8h window. The
        drain must not wait on it: doing so would deadlock the pause (the task is
        alive by design). Such a node stays in `in_flight` across the pause and
        is reaped when its answer (or expiry) ends its `_run_node`. The pause's
        `wait_condition(not self._paused)` is what parks the scheduler while the
        parked node waits. A kill is different: it ends the park itself, so there
        the drain waits for that task too, and the sweep after it finds nobody
        still using the tree.

        A pause's drain is over when the pause is. An answer or a resume can come
        while the longest story still has hours to run, a usage-window wait
        included, and a story that is ready has nothing to wait for by then. The
        scheduler reaps whatever is still in flight, as it always does.
        """
        ends_with_the_pause = self._ready_nodes_wake and not self._kill_requested
        parked_too = (
            self._kill_requested
            and any(
                self._nodes[node_id].state == NodeState.WAITING_OPERATOR and not task.done()
                for node_id, task in in_flight.items()
            )
            and workflow.patched(_KILL_SWEEP)
        )
        drainable = {
            node_id: task
            for node_id, task in in_flight.items()
            if self._nodes[node_id].state != NodeState.WAITING_OPERATOR
            # 079-US3: "in-flight but not done" is the exemption, and a finished
            # task is not that case whatever the record still says. A parked node
            # whose coroutine already raised must be reaped here — waiting on it
            # cannot deadlock (it is done) and skipping it leaves a dead node
            # holding its dependents PENDING through the pause.
            or task.done()
            or parked_too
        }
        while drainable:
            await workflow.wait_condition(
                lambda: any(task.done() for task in drainable.values())
                or (ends_with_the_pause and not self._paused)
            )
            for node_id, task in list(drainable.items()):
                if not task.done():
                    continue
                await self._reap_finished(node_id, task, in_flight, resolved)
                del drainable[node_id]
            if ends_with_the_pause and not self._paused:
                return

    async def _reap_finished(
        self,
        node_id: str,
        task: "asyncio.Task[None]",
        in_flight: dict[str, "asyncio.Task[None]"],
        resolved: Sequence[ResolvedNode],
    ) -> None:
        """Release a finished node's slot and apply its lock-out.

        The task's outcome is retrieved rather than discarded: a node coroutine that
        raises ends here. `except Exception` is deliberate — `asyncio.CancelledError`
        derives from `BaseException`, so a bare `Exception` handler lets cancellation
        through (FR-006). The kill path deliberately never cancels node tasks so each
        closes its own bracket; treating cancellation as a recorded crash would defeat
        that design.

        The reason is the failure's *innermost* sentence, never the outermost
        (100 FR-005). A node dies most often inside an activity, and an activity
        that raises reaches this method as an `ActivityError` whose own `str` is
        the fixed "Activity task failed" — a sentence that is true of every
        failing activity in the factory and therefore diagnoses none of them.
        The measured cost of recording it was four hours and three wrong
        diagnoses over a landing whose push git had refused non-fast-forward and
        said so. `_failure_detail` walks to the cause that carries the reason,
        exactly as `_stop_landing` has since 078-US3; a raise from workflow code
        with no cause chain still reads as itself.
        """
        del in_flight[node_id]
        try:
            task.result()
        except Exception as exc:
            record = self._nodes[node_id]
            record.state = NodeState.KILLED
            record.terminal_reason = _failure_detail(exc)
            bracket = self._owner_brackets.get(node_id)
            if bracket is not None:
                await self._close_codex_owner_bracket(node_id, bracket, None)
            await self._settle_stopped_landing(record, exc)
            workflow.logger.exception(
                "node %s coroutine raised; left %s", node_id, record.state.value
            )
        # 109-US3: in halting mode PASSED is terminal, so a finished node at
        # PASSED must not lock out its dependents.
        if self._nodes[node_id].state not in {NodeState.PASSED, NodeState.MERGED}:
            self._lock_out_dependents(resolved)

    async def _settle_stopped_landing(self, record: NodeRecord, exc: Exception) -> None:
        """Make a story whose coroutine raised agree with its landing.

        The scheduler reads the landing by itself. A REJECTED one gets another
        recovery, so its story has not ended: called KILLED, it took the stories
        behind it along and then merged. The tree is in recovery by then, so the
        next cycle is a charged one, and with none left the page says what stopped
        this one. A park that could not save its tree is still the park that was
        asked for. Any other open landing has nobody left to drive it and would
        hold the epic open for good, so it ends with its story, as a killed
        landing does. A kill ends landings itself.
        """
        landing = record.landing
        if (
            landing is None
            or landing.state in _LANDING_TERMINAL
            or self._kill_requested
            or not workflow.patched(_STOPPED_LANDING_IS_SETTLED)
        ):
            return
        if landing.state == LandingState.REJECTED and record.ending_answer is None:
            if not isinstance(exc, ChildWorkflowError):
                # Only a page is a child, and one that could not be sent says
                # nothing about the recovery before it.
                record.recovery_stopped = record.terminal_reason
            # What a rejected landing waiting for its recovery already reads as.
            record.state = NodeState.ENQUEUED
            record.terminal_reason = f"{_RECOVERY_REASON}stopped: {record.terminal_reason}"
            return
        graph = self._graph
        if record.ending_answer == EscalationChoice.PAUSE_EPIC.value:
            # The answer was read against the merge and withdrawn already. The tree
            # stays as it is, because its work may be on no branch.
            record.landing = replace(landing, state=LandingState.KILLED)
            record.state = _PARKED
            return
        if await self._merged_meanwhile(graph, record):
            # The request to queue it can have worked and only its answer been lost.
            _report_housekeeping(
                record, f"stopped before its merge was read: {record.terminal_reason}"
            )
            record.terminal_reason = None
            return
        await self._withdraw_ended_landing(graph, record)
        await self._tidy_up(graph, record, packet_outcome="killed")
        record.landing = replace(record.landing, state=LandingState.KILLED)
        await self._finalize_node_packet(graph, record.node_id, record, outcome="killed")

    async def _kill_landings(self, graph: WorkGraph) -> None:
        """Take every open landing out of the queue and stop polling it (US1).

        Kill's landing half: cancel each background poll task, withdraw each open
        landing's pull request best-effort (FR-008 — a killed epic must not keep
        landing, and a failure to withdraw is surfaced, not fatal), and mark each
        open landing KILLED. The branches are `_archive_killed_nodes`' to put away,
        after every request to merge one has been withdrawn.
        """
        for task in list(self._landing_tasks.values()):
            task.cancel()
        self._landing_tasks.clear()
        for record in self._nodes.values():
            landing = record.landing
            if landing is None or landing.pr_number is None:
                continue
            if landing.state in _LANDING_TERMINAL:
                continue
            try:
                await self._withdraw_landing(graph, record)
            except ActivityError as exc:
                # The epic itself was cancelled mid-kill. The landings after this
                # one are still open, so the kill goes on to them (FR-008).
                _report_unwithdrawn(record, _failure_detail(exc))
            if self._settled_under_the_kill(record):
                continue
            await self._collect_node_packet(graph, record.node_id, record, outcome="passed-without-landing")
            await self._finalize_node_packet(graph, record.node_id, record, outcome="passed-without-landing")
            if self._settled_under_the_kill(record):
                continue
            record.landing = replace(landing, state=LandingState.KILLED)
            self._observe(
                "landing", "queue_exited", node_id=record.node_id,
                attempt=record.attempt, phase="queue", state="KILLED",
                detail="epic killed",
            )

    def _settled_under_the_kill(self, record: NodeRecord) -> bool:
        """Whether a ride that had read its merge recorded it while the kill waited.

        The marker is consulted only for that shape. A merge that stands has its
        landed evidence collected at the end, which older histories did not do.
        """
        return record.landing.state == LandingState.MERGED and workflow.patched(
            "a-merge-outlives-an-epic-kill-v1"
        )

    async def _ask_to_withdraw(
        self, graph: WorkGraph, record: NodeRecord, *, unless_queued: bool = False
    ) -> DisableResult:
        """Ask the forge to drop its merge request, and say what came of it.

        Best-effort: a forge that is down is no reason for the caller to fail
        (FR-008). A cancellation is not the forge's answer, so it is raised and
        stops the caller. `unless_queued` leaves a PR the forge has queued alone.
        """
        try:
            return await workflow.execute_activity(
                disable_auto_merge,
                DisableAutoMergeInput(
                    pr_number=record.landing.pr_number,
                    target_repo=graph.target_repo,
                    unless_queued=unless_queued,
                ),
                **_GIT,
            )
        except ActivityError as exc:
            if is_cancelled_exception(exc):
                raise
            return DisableResult(failed=True, reason=_failure_detail(exc))

    async def _withdraw_landing(self, graph: WorkGraph, record: NodeRecord) -> None:
        """Withdraw a landing for good, and say so when it may still merge."""
        result = await self._ask_to_withdraw(graph, record)
        if result.failed:
            _report_unwithdrawn(record, result.reason)

    async def _withdraw_ended_landing(self, graph: WorkGraph, record: NodeRecord) -> None:
        """Withdraw a landing the factory is ending, before anything else ends.

        First on every such path, because what follows is not neutral to an open
        request: salvage pushes the node's branch, which is the pull request's
        head, so a request still standing could merge the very tree being
        refused. Endings that clear the remote head usually close the pull
        request too, but not when the ref is kept, and a park clears nothing.
        """
        if (
            record.landing is not None
            and record.landing.pr_number is not None
            and workflow.patched("ended-landing-is-withdrawn-v1")
        ):
            await self._withdraw_landing(graph, record)

    async def _archive_killed_nodes(self, graph: WorkGraph) -> None:
        """Free the branch name of every node the kill caught outside an attempt.

        A node killed in its attempt archives its own branch in `_close_out`. One
        that was queued, parked, or whose coroutine raised did not, and its live
        branch on origin would refuse the first push of the next dispatch, after
        that story had been built and paid for.

        The archive alone, never the removal first: these trees were not all
        salvaged, and the archive commits what a tree holds before removing it
        (constitution VI). A node halted at PASSED keeps its branch, which is what
        a halted run is for. One failure is reported and the sweep goes on, a
        cancellation included, as `_kill_landings` does.
        """
        for record in self._nodes.values():
            if (
                record.prepared is None
                or record.node_id in self._put_away
                or record.state == NodeState.MERGED
                or (self._halt_after_pass and record.state == NodeState.PASSED)
                or not workflow.patched(_KILL_SWEEP)
            ):
                continue
            try:
                await self._archive_and_clear_remote_branch(graph, record)
            except ActivityError as exc:
                _report_housekeeping(record, f"branch archive failed: {_failure_detail(exc)}")

    def _kill_remaining(self) -> None:
        """Account for every node the kill caught short (US3-S3).

        A node that never dispatched has no worktree to salvage and no key to
        tear down — the node the kill *interrupted* did both on its way out, in
        its own lifecycle — so this is bookkeeping alone: the status an operator
        reads after a kill names every node in the graph, and none of them is
        left claiming to be pending an epic that has stopped.
        """
        for record in self._nodes.values():
            if record.state not in _TERMINAL_STATES:
                record.state = NodeState.KILLED

    # --- one node's life ----------------------------------------------------

    def _ladder_view(self, record: NodeRecord) -> tuple[list[AttemptRecord], list[str]]:
        """272-US4: read this tree's ladder without erasing lifetime evidence."""
        return (
            record.history[record.ladder_history_start:],
            record.escalations[record.ladder_escalations_start:],
        )

    async def _run_node(
        self,
        resolved: ResolvedNode,
        request: EpicInput,
        sources: PromptSources,
        judge: ResolvedPersona,
    ) -> None:
        """One node from dispatch to terminal state (contracts/workflow.md).

        Criteria and the worktree are taken once, before the first attempt: the
        goalposts are fixed for the node's whole life (002 FR-010) and every
        attempt — the debugger's included — opens the tree the previous attempt
        left behind (FR-013). Everything inside the attempt loop is per-attempt
        by construction: a fresh key, a fresh prompt, a fresh session id.
        """
        graph = request.graph
        node = resolved.node
        record = self._nodes[node.id]

        if record.reruns > 0 and record.criteria is not None:
            criteria = record.criteria
        else:
            criteria = await workflow.execute_activity(
                snapshot_criteria,
                SnapshotCriteriaInput(
                    specs_root=graph.specs_root,
                    feature=graph.feature,
                    spec_ref=node.spec_ref,
                    requirement_keys=list(node.requirement_keys),
                ),
                **_FAST,
            )
        prepared = await workflow.execute_activity(
            prepare_worktree,
            PrepareWorktreeInput(
                epic_id=graph.epic_id,
                node_id=node.id,
                target_repo=graph.target_repo,
                standards=sources.standards,
            ),
            **_GIT,
        )
        record.base_ref = prepared.base_ref
        # The recovery re-entry (US2) re-verifies this same tree against this same
        # pin and these same goalposts, so they live on the record rather than
        # only in this method's locals.
        record.prepared = prepared
        record.criteria = criteria

        spec_revision = criteria.source_path
        if workflow.patched("spec-revision-proof"):
            proof = await workflow.execute_activity(
                prove_spec_revision,
                ProveSpecRevisionInput(
                    criteria=criteria,
                    prepared=prepared,
                    target_repo=graph.target_repo,
                ),
                **_GIT,
            )
            spec_revision = proof.revision
            record.spec_revision = spec_revision

        # 035-US1: a PENDING node has no ladder outcome; any buffered signal is refused.
        await self._refuse_buffered_external_completions(
            graph.epic_id, node.id, reason="node ladder has not run"
        )

        results: list[VerificationResult] = []
        evidence: list[AttemptEvidence] = []
        #: Attempts that ended in a question nobody answered. They have no
        #: `VerificationResult`, and an operator's page names them.
        unanswered: list[UnansweredAttempt] = []
        #: What those attempts asked, until an operator does answer. Every later
        #: prompt says that nobody did, because the evidence it carries may be what
        #: told a builder to ask.
        open_questions: list[str] = []
        persona = node.persona
        #: Which rung selected `persona`, in the words an operator would want to
        #: read if it cannot be resolved (FR-005). It moves with the persona and
        #: for the same reason: the two are one decision.
        rung = "node's own routing"
        #: Set by a `PAUSE_EPIC` press: the node ends parked rather than
        #: abandoned, and the epic stops. Nothing else in the ladder's
        #: vocabulary distinguishes the two, because nothing else has to — a
        #: per-node decision cannot say "and stop the epic".
        parked = False
        #: The classification the node ends with if a kill lands before any
        #: attempt reports one of its own.
        termination = Termination.KILLED
        #: The judge's last objection, carried across attempts rather than to
        #: the next one only: an attempt that failed its gates never reached the
        #: judge, and what the judge last asked for is still the thing being
        #: answered (002 R4).
        prior_feedback: str | None = None
        lease: KeyLease | None = None
        teardown_done = True
        adapter_result: AdapterResult | None = None

        while True:
            if self._kill_requested:
                # Between two attempts, with the previous one's bracket already
                # closed: the kill outranks whatever the ladder was about to
                # grant, and no key is issued for an attempt nobody will read.
                action = NextAction.KILLED
                break

            # 159-US2: admission is the rung's boundary. It follows the effective
            # snapshot route and returns before the attempt number is charged.
            if self._recorded_routing:
                record.persona = persona
                record.model_alias = self._recorded_model_alias(persona)
                try:
                    self._attempt_limits(resolved, self._routing_for(persona, rung=rung))
                except ApplicationError as exc:
                    record.terminal_reason = str(exc)
                    action = NextAction.KILLED
                    break
            owner_admission = await self._acquire_codex_owner(
                request,
                graph,
                node.id,
                record,
                persona,
            )
            # 275-US4: an Antigravity attempt holds the host's own lease instead.
            antigravity = self._is_antigravity(persona)
            if antigravity:
                owner_admission = await self._acquire_antigravity_lease(
                    graph, node.id, persona,
                )
            if owner_admission.killed_before_attempt:
                action = NextAction.KILLED
                break
            owner = owner_admission.result
            owner_bracket = self._owner_bracket_for(owner_admission, record, antigravity=antigravity)
            await owner_bracket.__aenter__()
            self._owner_brackets[node.id] = owner_bracket

            # The one entry this attempt is routed by — the persona the *rung*
            # selected, not the node's (075-US1 FR-001). Key issuance and the
            # adapter read the same object, so the agent that runs and the alias
            # it runs under can never come from different resolutions (FR-002),
            # and whether this attempt routes through the gateway or the
            # operator's subscription is answered by the same entry (US2 FR-005).
            # Read before the attempt number advances: a rung whose persona
            # cannot be resolved dispatches nothing, so it must not consume an
            # attempt number either — the same discipline the launch-failure
            # path below applies to a fault that never reached the agent.
            # What status reports for the attempt about to run (075-US3
            # FR-012), written *before* the routing can fail: a rung whose
            # persona the snapshot never resolved must be reported as the
            # persona it asked for with no alias, rather than leaving the
            # previous attempt's model standing as this one's (US3-S3).
            record.persona = persona
            record.model_alias = self._recorded_model_alias(persona)
            routing = self._routing_for(persona, rung=rung)
            timeout_s, context_window = self._attempt_limits(resolved, routing)
            agent = routing.agent
            # 154-US1: the route rides the same snapshot entry the agent and
            # alias do — the key, the CLI and the credential are one decision.
            route = routing.route

            record.attempt += 1
            # The note is about the latest attempt, and this is a new one.
            record.attempt_note = None
            record.launch_ordinal += 1
            attempt_started_at = _now()
            selected = RungSelection(
                persona=persona,
                runner=agent or "<unresolved>",
                route=route or "<unknown>",
                model_aliases=tuple(routing.models),
                reason=rung,
            )
            if selected not in record.ladder:
                record.ladder.append(selected)
            # 118 US3 (FR-008): the attempt's standards text is resolved here,
            # per attempt, from the landing branch — a correction the operator
            # lands mid-epic reaches the next attempt, which reading the path
            # once per epic cannot do. The resolved copy travels into the
            # prompt-builder as already-read data, so the builder stays pure
            # (trap 6). Patched: histories recorded before this resolution
            # existed have no such activity call in them, and a replayed
            # multi-attempt node must keep assembling the prompts it was
            # originally handed.
            standards_resolution: StandardsResolution | None = None
            if workflow.patched("standards-resolved-per-attempt"):
                standards_resolution = await workflow.execute_activity(
                    resolve_standards,
                    ResolveStandardsInput(
                        epic_id=graph.epic_id,
                        node_id=node.id,
                        target_repo=graph.target_repo,
                        worktree_path=prepared.path,
                        standards=sources.standards,
                    ),
                    **_FAST,
                )
            # 269-US1 (FR-001, FR-002): the prompt tells the builder the base,
            # the write scope and the ceiling, rather than handing it a command
            # it has no CLI to run. The new marker is consulted FIRST: a fresh
            # run records it and never reaches the legacy branch, and a history
            # recorded before this spec has no such marker, so it reaches the
            # legacy branch and renders its original bytes (FR-004). The
            # ceiling is `_attempt_output_limit(request)` — the same value the
            # old command carried, so a granted complete input keeps its limit.
            output_ceiling: OutputCeiling | None = None
            output_check_command: str | None = None
            if workflow.patched("attempt-output-ceiling-v1"):
                output_ceiling = OutputCeiling(
                    base_ref=prepared.base_ref,
                    write_scope=self._attempt_scope(resolved, routing),
                    limit_bytes=_attempt_output_limit(request),
                    generated_paths=_generated_paths(request, prepared),
                )
            elif workflow.patched("attempt-output-preflight-v1"):
                output_check_command = _output_preflight_command(
                    base_ref=prepared.base_ref,
                    write_scope=self._attempt_scope(resolved, routing),
                    diff_size_limit=_attempt_output_limit(request),
                )
            # Pure, and built from workflow state alone: the same inputs on a
            # replay produce the same bytes, so a replayed attempt is handed the
            # prompt the first one was (FR-006, R9).
            prompt = build_attempt_prompt(
                node=node,
                epic_id=graph.epic_id,
                spec_text=sources.spec_text,
                plan_text=sources.plan_text,
                tasks_text=sources.tasks_text,
                standards=sources.standards,
                standards_resolution=standards_resolution,
                prior_attempts=evidence,
                operator_answer=record.operator_answer or (
                    OperatorAnswer(
                        question_text="\n\n".join(open_questions), answer_text="", unanswered=True
                    )
                    if open_questions else None
                ),
                frozen_files=frozen_contract_files(request.graph, node.id),
                output_ceiling=output_ceiling,
                output_check_command=output_check_command,
                # 271 / D-084: a history recorded before 271 has no such marker,
                # so it renders its original plan section, whole record included.
                story_record_only=workflow.patched("attempt-story-record-only-v1"),
            )
            lease = await workflow.execute_activity(
                issue_attempt_key,
                IssueKeyInput(
                    node_id=node.id,
                    epic_id=graph.epic_id,
                    attempt=record.attempt,
                    # The debugger's spend is the debugger's (constitution V),
                    # and so are the aliases it may call: a key constrained to
                    # the node's models would have the proxy refuse the very
                    # model the rung just chose.
                    persona=persona,
                    spec_ref=node.spec_ref,
                    models=list(routing.models),
                    agent=agent,
                    route=route,
                    target=graph.target_repo,
                    spec_revision=spec_revision,
                    spec_fingerprint=criteria.source_sha256,
                    epic_workflow_id=workflow.info().workflow_id,
                    epic_run_id=workflow.info().run_id,
                    invocation_id=(
                        f"{workflow.info().run_id}:{node.id}:{persona}:"
                        f"launch:{record.launch_ordinal}"
                    ),
                    launch_ordinal=record.launch_ordinal,
                    ladder_ordinal=record.ladder_ordinal,
                    ladder=tuple(record.ladder),
                    transition_reason=rung,
                ),
                start_to_close_timeout=_PROXY["start_to_close_timeout"],
                retry_policy=_ISSUE_KEY_RETRIES,
            )
            record.state = NodeState.KEY_ISSUED
            self._observe(
                "ladder",
                "attempt_routed",
                node_id=node.id,
                attempt=record.attempt,
                state=record.state.value,
                persona=persona,
                model_alias=routing.model_alias,
                route=route,
                rung=rung,
            )
            # A snapshot of some earlier attempt's key is not this attempt's
            # fallback figure: teardown would attribute another attempt's spend.
            record.last_snapshot = None
            teardown_done = False
            adapter_result: AdapterResult | None = None
            window_spent = False
            unrun_note = ""
            try:
                try:
                    adapter_result = await self._attempt(
                        record,
                        lease,
                        AttemptContext(
                            epic_id=graph.epic_id,
                            node_id=node.id,
                            attempt=record.attempt,
                            prompt=prompt,
                            worktree_path=prepared.path,
                            home_path=str(home_path(DEFAULT_FACTORY_ROOT, graph.epic_id, node.id)),
                            proxy_url=request.proxy_url,
                            virtual_key=lease.key,
                            model_alias=routing.model_alias,
                            reasoning_effort=routing.reasoning_effort,
                            launch_allowance=routing.launch_allowance,
                            resumes_question=(
                                record.operator_answer.question_id or None
                                if record.operator_answer is not None else None
                            ),
                            session_id=str(workflow.uuid4()),
                            timeout_s=timeout_s,
                            context_window=context_window,
                            max_output_tokens=routing.max_output_tokens,
                            target_repo=graph.target_repo,
                            agent=agent,
                            route=route,
                            invocation_id=(
                                f"{workflow.info().run_id}:{node.id}:{persona}:"
                                f"launch:{record.launch_ordinal}"
                            ),
                            readiness_requirements=request.builder_requirements,
                            codex_owner=owner if self._carries_codex_owner(routing) else None,
                            owner_admission=(
                                ("owned", "admitted")
                                if owner is not None and owner.lease is not None
                                else None
                            ),
                        ),
                    )
                    window_spent = self._usage_window_spent(adapter_result)
                    # Prompt assembly does not consume the exchange. A failed
                    # launch must carry it again, with the same question id.
                    # Only a started agent consumes it, before another question
                    # can park this node with a new exchange. An agent the
                    # provider stopped had it and never finished with it.
                    if (adapter_result is not None
                        and not _never_worked(adapter_result.termination)
                        and not window_spent):
                        record.operator_answer = None
                finally:
                    await self._close_codex_owner_bracket(
                        node.id,
                        owner_bracket,
                        adapter_result,
                    )
                # `None` is the attempt the kill cancelled: the adapter re-raises on
                # its KILLED path rather than reporting a termination the workflow
                # could mistake for an ending (R2), so the classification is the
                # workflow's own — it is the one that asked.
                if adapter_result is not None:
                    termination = adapter_result.termination
                    # 095-US1 (FR-002, FR-004): an attempt in which no agent turn
                    # ran carries its reason, its remedy and the fact that
                    # whatever the gates below report was measured on a worktree
                    # nobody prepared. The gates are still run and still recorded
                    # (trap 3), and this is the sentence that stops exit 127 on a
                    # missing binary from reading as the story's failure. Any other
                    # ending keeps the note this attempt's own cleanup may have left.
                    if _never_worked(termination) and not window_spent:
                        unrun_note = pre_agent_note(
                            adapter_result.detail,
                            refused=termination == Termination.AUTH_FAILURE,
                        )
                        record.attempt_note = unrun_note
                    if not window_spent:
                        self._note_an_error_ending(record, adapter_result)

                if self._kill_requested:
                    # The bracket still closes — FR-004 is about every attempt that
                    # was *opened* — but nothing is verified: a two-hour gate suite
                    # against a worktree nobody will read is the opposite of
                    # stopping, and the node ends KILLED whatever the gates say.
                    action = NextAction.KILLED
                    break

                if window_spent:
                    # The provider stopped this attempt, so there is nothing to
                    # grade: no gate and no judge reads an unfinished tree. Its work
                    # is committed for the next attempt, and its key and its lease
                    # are closed before a wait that may last hours.
                    await workflow.execute_activity(
                        salvage_worktree,
                        SalvageWorktreeInput(
                            epic_id=graph.epic_id,
                            node_id=node.id,
                            termination=termination,
                            attempt=record.attempt,
                        ),
                        **_GIT,
                    )
                    await self._teardown(
                        lease,
                        termination,
                        record.last_snapshot,
                        reason=adapter_result.detail,
                    )
                    teardown_done = True
                    evidence.append(
                        AttemptEvidence(
                            termination=termination,
                            result=None,
                            usage_window_spent=True,
                        )
                    )
                    self._record_usage_window_stop(
                        record, persona, routing, adapter_result
                    )
                    if self._usage_window_exhausted(record) is None:
                        # The same rung again, whichever it was: the ladder is asked
                        # only once a run of these stops has reached its bound.
                        await self._wait_for_usage_window(record, adapter_result)
                        continue

                # 008-US1: the narrowest hole in D-018/FR-012. The marker is the one
                # agent-authored signal that reaches node state, and its only effect
                # is to park — never to grade. Detection is a read-only scan over the
                # archived stdout.log the adapter streams on every termination path
                # (the transcript_path the adapter just returned), so it runs before
                # the gates and the judge are consulted: a QUESTION attempt has
                # nothing to grade, and consulting them would let the marker
                # influence the verdict path (FR-010).
                expired = False
                if adapter_result is not None and not window_spent:
                    marker = await workflow.execute_activity(
                        detect_operator_question_activity,
                        DetectQuestionInput(
                            transcript_path=adapter_result.transcript_path
                        ),
                        **_FAST,
                    )
                    if marker.is_question:
                        termination = Termination.QUESTION
                        # Salvage runs under _close_out on every terminal path
                        # (constitution VI, FR-005/006) — a question attempt is a
                        # terminal like any other, so the committed work survives on
                        # the branch and the ledger row carries the real usage.
                        # The attempt key is torn down before the park, not left
                        # open across a wait that may last hours or never resume: a
                        # parked question closes the bracket for this attempt; the
                        # next attempt after an answer or expiry mints a fresh key
                        # (FR-007/FR-008, 008-US2). Salvage runs here so committed
                        # work survives, but the worktree must *not* be removed yet
                        # — a parked question is non-terminal, and `_drain_in_flight`
                        # leaves it in-flight across the pause so an answer can
                        # resume on the same tree.
                        await workflow.execute_activity(
                            salvage_worktree,
                            SalvageWorktreeInput(
                                epic_id=graph.epic_id,
                                node_id=node.id,
                                termination=termination,
                                attempt=record.attempt,
                            ),
                            **_GIT,
                        )
                        # The question ships once, attributed to its epic/node/attempt
                        # (FR-002). The send happens after salvage, so the branch the
                        # operator might be asked about is the one the question names.
                        #
                        # 041-US3: the lifecycle is a `QuestionWorkflow` now — send,
                        # ferry dedup, the 8h window and the signal are all its, and
                        # its row names *it*, so a reply reaches what is waiting.
                        question = await workflow.start_child_workflow(
                            QuestionWorkflow.run,
                            QuestionRequest(
                                epic_id=graph.epic_id,
                                node_id=node.id,
                                attempt=record.attempt,
                                question_text=marker.text,
                                timeout_s=QUESTION_TIMEOUT_S,
                            ),
                            id=child_correlation_id(),
                        )
                        # Park the node and pause the epic — the operator's answer
                        # (US2) is what un-parks it. WAITING_OPERATOR is non-terminal
                        # and not a dead edge, so dependents stay PENDING; the pause
                        # stops the scheduler from dispatching anything else while it
                        # waits, the way a PAUSE_EPIC press does. Unlike PAUSE_EPIC,
                        # the node's `_run_node` task stays alive — parked in the
                        # `wait_condition` below for the answer or the question's own
                        # 8h window — so `_drain_in_flight` leaves it in-flight across
                        # the pause (a parked question is not a bracket to close), and
                        # the scheduler's `wait_condition(not self._paused)` is what
                        # idles while it waits. The node clears the pause itself on
                        # un-park, the way it set it on park — including when the
                        # park raises rather than ends, which is what the
                        # `except Exception` clause on this attempt's `try` is
                        # for (079-US3, FR-011).
                        record.state = NodeState.WAITING_OPERATOR
                        record.pending_question_id = question.id
                        self._paused = True
                        # Close the attempt key before the long wait: the park is
                        # non-terminal and may outlive this workflow activation, so
                        # teardown must run while the event loop is still present.
                        # The next attempt mints a fresh key on answer or expiry.
                        await self._teardown(
                            lease,
                            termination,
                            record.last_snapshot,
                            reason=marker.text,
                        )
                        teardown_done = True
                        # 008-US2: wait for the child to settle or for an operator's
                        # kill. The child owns the window (the question's own 8h, not
                        # the escalation hour, FR-004) and the signal; the kill is
                        # watched here because it is the *epic's* stop. `Task.done()`
                        # is a pure read, so this replays identically.
                        await workflow.wait_condition(
                            lambda: question.done() or self._kill_requested
                        )
                        if not question.done():
                            # A kill landed while parked. Cancel the child so its 8h
                            # timer dies with the park — the row stays pending, as it
                            # did when the epic's own wait was abandoned — and leave
                            # the node parked for the post-loop. Do not expire or
                            # answer: a stopped epic is neither a reply nor a burn.
                            question.cancel()
                            action = NextAction.KILLED
                            break
                        answered = await question
                        if not answered.answered:
                            # The operator never engaged; the child expired the row.
                            # Re-enter the ladder as a FAIL — the one case where a
                            # question burns a slot (FR-001/FR-004), because the node
                            # cannot park forever and the attempt that asked consumed
                            # a key. The FAIL `AttemptRecord` is what `_attempts_spent`
                            # counts, so appending it here is what consumes the slot.
                            record.history.append(
                                AttemptRecord(
                                    attempt=record.attempt,
                                    persona=persona,
                                    verdict=OverallVerdict.FAIL,
                                    model_alias=routing.model_alias,
                                )
                            )
                            record.ladder_ordinal += 1
                        else:
                            # The operator answered. Carry the exchange verbatim into
                            # the next attempt's prompt under a dedicated section
                            # (FR-003) — the question the agent asked and the answer the
                            # operator gave, read as the operator's decision. The
                            # QUESTION attempt broke the loop before the history append,
                            # so it has no record of its own. 142-US3 (FR-009) appends
                            # one now, so the history holds the attempt the number
                            # already counts. It is uncharged (`uncharged_reason`
                            # names the pause), so `_attempts_spent` excludes it (FR-005)
                            # and `ladder_ordinal` does not move. It is a FAIL, never a
                            # PASS: a PASS would land the node unverified (ladder.py
                            # next_action). The retry re-enters the ladder with the same
                            # budget it had before the question.
                            record.history.append(
                                AttemptRecord(
                                    attempt=record.attempt,
                                    persona=persona,
                                    verdict=OverallVerdict.FAIL,
                                    model_alias=routing.model_alias,
                                    uncharged_reason=UNCHARGED_ANSWERED_QUESTION,
                                )
                            )
                            record.operator_answer = OperatorAnswer(
                                question_text=marker.text,
                                answer_text=answered.answer_text,
                                question_id=question.id,
                            )
                            open_questions.clear()
                        # An answer or an expiry un-parks the node: an answer
                        # re-dispatches with the exchange in the prompt, an expiry
                        # re-enters the ladder as a FAIL. Clear the pause the park set
                        # (the scheduler is parked on `not self._paused`). An answer
                        # then `continue`s the `while True` loop, which increments
                        # `record.attempt` and builds a fresh prompt. (The kill path
                        # above `break`s, leaving the pause set so the scheduler stays
                        # parked too.)
                        record.pending_question_id = None
                        self._paused = False
                        # An expiry's FAIL is in history, and only the ladder can say
                        # what follows it. Histories recorded before this marker went
                        # straight back to dispatch, so a builder that asked again ran
                        # past the node's attempt limit until somebody answered.
                        expired = not answered.answered and workflow.patched(
                            "expired-question-asks-the-ladder-v1"
                        )
                        if not expired:
                            continue
                        unanswered.append(
                            UnansweredAttempt(
                                attempt=record.attempt,
                                question=marker.text,
                                started_at=attempt_started_at,
                                finished_at=_now(),
                            )
                        )
                        if marker.text not in open_questions:
                            open_questions.append(marker.text)

                    # For an expired question too: the node is parked no longer, and
                    # it can end here, where a parked node is never closed out.
                    record.state = NodeState.VERIFYING
                # An expired question already has its record and has nothing to
                # verify. The ladder below decides for it like any failed attempt.
                if not expired and not window_spent:
                    result, verdict = await self._verify(
                        request,
                        resolved,
                        criteria,
                        prepared,
                        record.attempt,
                        judge,
                        prior_feedback,
                        # The same object the key was minted from and the adapter
                        # ran under, so the row cannot name a third resolution
                        # (117 US2, FR-005).
                        routing=routing,
                        on_ladder=True,
                        spec_revision=record.spec_revision
                        if workflow.patched("judge-scoring-boundary")
                        else None,
                    )
                    if unrun_note and result.verdict == OverallVerdict.PASS:
                        # Whoever did or did not run, this tree was measured and
                        # passed. What the judge added to the note still stands.
                        added = (record.attempt_note or "").removeprefix(unrun_note)
                        record.attempt_note = added.removeprefix("; ") or None
                    if verdict is not None and verdict.feedback:
                        prior_feedback = verdict.feedback
                    results.append(result)
                    evidence.append(
                        AttemptEvidence(termination=termination, result=result)
                    )
                    # 142-US2 (FR-005, FR-013): a boundary that refused every gate spent
                    # no rung. Derived from the gate results, once, here and at the two
                    # other sites that append a verification-derived record.
                    uncharged = uncharged_reason_for(result.gate_results)
                    record.history.append(
                        AttemptRecord(
                            attempt=record.attempt,
                            persona=persona,
                            verdict=result.verdict,
                            judge_outcome=None if result.judge is None else result.judge.outcome,
                            # From the entry this attempt was routed by, not from a
                            # second lookup: the record has to say what ran, and the
                            # only thing that knows is the routing that dispatched it
                            # (075-US3 FR-011, plan trap 4).
                            model_alias=routing.model_alias,
                            # 095-US2 (FR-005): a pre-agent failure is not a rung, so
                            # the ladder's accounting excludes it. The flag is the
                            # record's own, keyed on the termination US1 classified.
                            pre_agent=_never_worked(termination),
                            uncharged_reason=uncharged,
                            # US1 (FR-005, trap 10): the adapter decided which credential
                            # source a subscription-routed attempt used; record it so
                            # the precedence is legible rather than inferred.
                            credential_source=adapter_result.credential_source,
                        )
                    )
                    # 252-US1 / 142-US2 (FR-013, trap 15): the charged-attempt count moves
                    # only for a record the ladder charges — not a pre-agent failure, and
                    # not a refusal the boundary spent no rung on.
                    if not _never_worked(termination) and not uncharged:
                        record.ladder_ordinal += 1

                    answer, record.judge_hold_answer = record.judge_hold_answer, None
                    if answer is not None:
                        self._apply_ending_answer(record, answer)
                        action = NextAction.KILLED
                        break

                ladder_history, ladder_escalations = self._ladder_view(record)
                unrun_free = _unrun_rungs_are_free(ladder_history, request.config)
                action = next_action(
                    ladder_history, request.config, escalations=ladder_escalations,
                    charged_rungs_only=unrun_free,
                )
                if action == NextAction.ESCALATE:
                    # 035-US1: the ladder is exhausted. Offer the operator hand-back
                    # precedence over paging: if a completion is buffered, verify it.
                    external_action = await self._apply_external_completion_if_present(
                        record, request, resolved, criteria, prepared, judge, results, evidence, termination
                    )
                    if external_action is not None:
                        action = external_action
                    else:
                        summary = render_history(results, unanswered=unanswered)
                        if record.attempt_note and (
                            termination == Termination.AGENT_ERROR
                            or pre_agent_bound_spent(
                                ladder_history, request.config, len(ladder_escalations)
                            )
                            or usage_window_bound_spent(
                                ladder_history, len(ladder_escalations)
                            )
                        ):
                            # Nothing above it can say what stopped these attempts:
                            # they left no gate result, or one no agent worked for,
                            # or one that a session cut short left behind.
                            summary = f"{summary}\n\n{record.attempt_note}"
                        escalation = await self._escalate(
                            graph,
                            node,
                            results,
                            request.config,
                            history_summary=summary,
                            # 079-US1 (FR-002): asked of the ladder itself, so
                            # the offer and the decision the press gets come from
                            # one budget. True on an exhausted ladder — a press
                            # raises `allowed` with it (068 FR-003).
                            retry_grants_work=grant_produces_work(
                                ladder_history, request.config, ladder_escalations,
                                charged_rungs_only=unrun_free,
                            ),
                            # 095-US2 (FR-007): an escalation raised on the
                            # pre-agent bound is an authentication escalation, and
                            # its fail-safe default is PAUSE_EPIC rather than
                            # KILL — a dead credential is fixed by
                            # re-authenticating, not by killing the node.
                            # 142-US2 (FR-008): a boundary that never starts a gate
                            # is a host to repair, not a node to kill, so the bound
                            # it spends takes the same non-destructive default.
                            default_choice=(
                                EscalationChoice.PAUSE_EPIC
                                if pre_agent_bound_spent(
                                    ladder_history, request.config, len(ladder_escalations)
                                )
                                or boundary_bound_spent(
                                    ladder_history, request.config, len(ladder_escalations)
                                )
                                # An account with no usage left is waited for or
                                # topped up, and neither is a reason to end a node.
                                or usage_window_bound_spent(
                                    ladder_history, len(ladder_escalations)
                                )
                                else None
                            ),
                            # 095-US3 (FR-008): which bound ended the node, asked
                            # of the ladder that just ended it rather than worked
                            # out again beside the message. The ladder returned
                            # ESCALATE on this exact history a moment ago, so the
                            # answer is never `None` here — the parameter is
                            # optional because the launch-failure page below has
                            # no exhausted ladder behind it at all (plan trap 5).
                            exhausted_bound=_bound_sentence(
                                exhausted_bound(
                                    ladder_history,
                                    request.config,
                                    escalations=ladder_escalations,
                                    charged_rungs_only=unrun_free,
                                )
                            ),
                        )
                        if escalation is None:
                            # 068-US2: stopped with the page open. No resolution
                            # exists, so none is recorded; the node ends KILLED
                            # through its own bracket, like any in-flight node a
                            # kill catches.
                            action = NextAction.KILLED
                            break
                        refused, parked = self._apply_ending_answer(record, escalation.resolution)
                        if refused:
                            action = NextAction.KILLED
                            break
                        ladder_history, ladder_escalations = self._ladder_view(record)
                        action = next_action(
                            ladder_history, request.config, escalations=ladder_escalations,
                            charged_rungs_only=unrun_free,
                        )
                        if action == NextAction.ESCALATE:
                            # 035-US1: one more hand-back chance before KILLED.
                            external_action = await self._apply_external_completion_if_present(
                                record, request, resolved, criteria, prepared, judge, results, evidence, termination
                            )
                            action = external_action if external_action is not None else NextAction.KILLED

                # 035-US1: non-exhausted nodes refuse any buffered signal.
                if action not in _TERMINAL_ACTIONS:
                    await self._refuse_buffered_external_completions(
                        graph.epic_id, node.id, reason="node ladder not exhausted"
                    )

                if action in _TERMINAL_ACTIONS:
                    break
                if window_spent:
                    # Answered with another attempt, so the stop is no longer what
                    # the status should say about this node.
                    record.attempt_note = None

                persona, rung = self._rung_selection(action, node, request.config)
            except _LaunchFailed as exc:
                # FR-005: a pre-first-token launch fault is not an attempt.  Record
                # it as launch evidence so the next prompt can name it, but do not
                # append an AttemptRecord — that is what `_attempts_spent` counts.
                # FR-006 is handled by the post-loop terminal_reason.
                record.launch_failures += 1
                evidence.append(
                    AttemptEvidence(termination=Termination.AGENT_ERROR, result=None)
                )
                # FR-007: bound launch retries independently of the attempt budget.
                # Exceeding the bound ends the node rather than looping forever.
                if record.launch_failures >= request.config.max_launch_retries:
                    action = NextAction.KILLED
                    record.terminal_reason = _launch_failed_reason(
                        exc, record.launch_failures
                    )
                    # FR-006: surface the launch failure as an operator-facing
                    # condition at the time it happens, not after the ladder exhausts.
                    # The escalation history names the launch fault and carries no
                    # verification results, because no attempt ever ran.
                    launch_summary = _launch_failed_summary(
                        exc, record.launch_failures
                    )
                    escalation = await self._escalate(
                        graph,
                        node,
                        [],
                        request.config,
                        # 079-US1 (FR-002): the one ladder page a press of RETRY
                        # buys nothing on — the launch budget is spent, so every
                        # answer left ends this node or parks it.
                        retry_grants_work=False,
                        history_summary=launch_summary,
                    )
                    # 068-US2: `None` is a stop with the page open — nothing to
                    # record, and the node ends KILLED.
                    if escalation is not None and not self._refuse_unoffered(
                        record, escalation.resolution
                    ):
                        record.escalations.append(escalation.resolution)
                        if escalation.resolution != EscalationChoice.RETRY:
                            record.ending_answer = escalation.resolution
                        if escalation.resolution == EscalationChoice.KILL_EPIC:
                            self._kill_requested = True
                        if (
                            escalation.resolution == EscalationChoice.PAUSE_EPIC
                            and workflow.patched("launch-failure-page-honours-pause-v1")
                        ):
                            # The park this page's button promises, as on the
                            # other two (079-US4). An epic that took the press
                            # before the marker killed the node, and replays so.
                            self._paused = True
                            parked = True
                    break
                action = NextAction.RETRY
                # Continue the loop, which increments attempt and re-dispatches.
                # The retry is bounded above, so this cannot loop forever.
                continue
            except _ReadinessRefused as exc:
                # 195-US4: a frozen execution refused after key and owner
                # admission but before the adapter. The key closes before the
                # page below, owner admission closed in `_attempt`, no
                # AttemptRecord is appended, and no launch retry is invented.
                action = NextAction.KILLED
                record.terminal_reason = f"builder readiness refused: {exc}"
                if not workflow.patched(READINESS_REFUSAL_PAGES):
                    break
                # No agent holds this key, so it does not stay live behind a page.
                await self._teardown(
                    lease, termination, record.last_snapshot, reason=record.terminal_reason
                )
                teardown_done = True
                # The story ends here unbuilt, and only this page says so. RETRY
                # is not offered: a launch now would meet the same refusal.
                escalation = await self._escalate(
                    graph, node, [], request.config,
                    retry_grants_work=False,
                    history_summary=(
                        f"Builder readiness refused: {exc}\n\n"
                        "No agent was started and no attempt was spent. This story is "
                        "not built. An epic keeps the launch settings it was "
                        "dispatched with, so to build it, clear what the refusal "
                        "names and dispatch the spec again."
                    ),
                )
                # Answered as the page above is.
                if escalation is not None and not self._refuse_unoffered(
                    record, escalation.resolution
                ):
                    record.escalations.append(escalation.resolution)
                    if escalation.resolution != EscalationChoice.RETRY:
                        record.ending_answer = escalation.resolution
                    if escalation.resolution == EscalationChoice.KILL_EPIC:
                        self._kill_requested = True
                    if escalation.resolution == EscalationChoice.PAUSE_EPIC:
                        self._paused = True
                        parked = True
                break
            except asyncio.CancelledError:
                # SDK eviction/cancellation: the worker is reclaiming this workflow
                # coroutine. Do not emit any further commands — `teardown_attempt`
                # must not run because the eviction path is not a normal node
                # ending and the SDK will not record new history anyway
                # (FR-002). Re-raise immediately so Python does not report a
                # swallowed cancellation that later awaits in `finally`.
                raise
            except Exception:
                await self._close_codex_owner_bracket(
                    node.id,
                    owner_bracket,
                    adapter_result,
                )
                # 079-US3 (FR-009/FR-011): release the park before the raise
                # leaves this coroutine. `_paused` and `pending_question_id` are
                # epic-wide state that only the parked node ever clears, and
                # `_drain_in_flight` deliberately does not wait on a
                # `WAITING_OPERATOR` node — so a task that dies holding them is
                # never reaped and nothing ever resumes the epic. The node stays
                # parked forever, every sibling behind it stays PENDING, and an
                # operator's answer reaches a coroutine that is already dead:
                # 073's morning, and the shape US3-S5 reproduces. The measured
                # cause was the teardown at the park itself — a ledger whose
                # `usage_records` CHECK predates `'question'` refuses the row
                # (US3-S6, fixed in `factory/usage/ledger.py`) — but any raise
                # between the park and the un-park has the same blast radius, so
                # the release does not ask what the reason was.
                #
                # Only a parked node holds the park: `record.state` is
                # `WAITING_OPERATOR` between the two assignments and nowhere
                # else in this loop, and the next attempt overwrites it at
                # `KEY_ISSUED`. The child is cancelled the way the
                # kill-while-parked path cancels it — its 8h window must not
                # outlive the node that asked — and the raise then reaches
                # `_reap_finished`, which ends the node KILLED with the failure
                # named rather than parked with no reason at all.
                if record.state == NodeState.WAITING_OPERATOR:
                    record.pending_question_id = None
                    self._paused = False
                    if not question.done():
                        question.cancel()
                raise
            finally:
                # Every key that is opened for an attempt is closed on every exit
                # (FR-007), including raises and the kills/questions that break the
                # loop. The bracket is per-iteration: one mint, one teardown. A
                # parked question closes its key before entering the long wait so
                # the workflow can be cancelled while parked without leaking it.
                #
                # The exception-interpreter excludes `asyncio.CancelledError` and
                # `GeneratorExit` from this finally: when the SDK evicts the workflow
                # coroutine, or when a suspended coroutine is garbage-collected, the
                # finally block still executes during finalization, and any `await`
                # here (including `workflow.execute_activity`) can produce an unraisable
                # `GeneratorExit` warning and emit commands the eviction path must not
                # emit (FR-002).
                if not teardown_done:
                    if lease is None:
                        teardown_done = True
                    elif sys.exc_info()[1] is not None and isinstance(
                        sys.exc_info()[1], (asyncio.CancelledError, GeneratorExit)
                    ):
                        teardown_done = True
                    else:
                        await self._teardown(
                            lease,
                            termination,
                            record.last_snapshot,
                            reason=(
                                adapter_result.detail
                                if adapter_result is not None and adapter_result.detail
                                else record.terminal_reason
                            ),
                        )

        # 035-US1: any unconsumed buffered signal is refused once the node is terminal.
        await self._refuse_buffered_external_completions(
            graph.epic_id, node.id, reason="node already terminal"
        )

        if action == NextAction.PASSED:
            # Verified — the fact FR-009's `depends_on` edges wait on, and the
            # moment the landing phase begins. The worktree is salvaged (its work
            # is the branch the PR will land), then the node lands; removal is
            # deferred to the landing's terminal, because recovery and the PR
            # both read the tree the work was done in (plan.md § US1). This is
            # the single PASSED grant an edge may open on (FR-003, SC-002).
            record.verified = True
            record.state = NodeState.PASSED
            await self._close_out(graph, node, record, termination, state=None)
            if request.halt_after_pass:
                # 109-US3 (FR-012/FR-013): in halting mode PASSED is terminal and
                # the landing phase never begins. The worktree is removed now,
                # because the landing phase that would have removed it later is
                # not happening, and the record is left at PASSED (FR-014).
                await self._collect_node_packet(
                    graph, node.id, record, outcome="passed-without-landing"
                )
                await self._tidy_up(graph, record, archive=False)
                await self._finalize_node_packet(
                    graph, node.id, record, outcome="passed-without-landing"
                )
            else:
                await self._land(graph, request, resolved, record, prepared, results[-1])
        elif parked:
            # 079-US4: a `PAUSE_EPIC` press. The node ends parked rather than
            # killed — `_PARKED` is outside `_UNREACHABLE`, so nothing waiting on
            # it is locked out (FR-013) — but it ends, and it closes its bracket
            # like every other terminal path: salvage, then sweep (constitution
            # VI). That is the whole difference from the question park below,
            # which is still *running* and owns its own tree.
            #
            # Ahead of the question branch on purpose, now that the two share a
            # state: `parked` is set only by the press, and a press that fell
            # through to a `pass` would skip the salvage and strand the worktree.
            state = _PARKED
            await self._close_out(graph, node, record, termination, state=state)
        elif record.state == NodeState.WAITING_OPERATOR:
            # 008-US1 parked here; US2 moved the un-park *inside* the loop (the
            # question path carries on after an answer or expiry, and `break`s on a
            # kill that lands while parked). So reaching this branch means a kill
            # stopped the epic mid-question: the node stays parked, the epic
            # stays paused, and nothing else dispatches. The state is the truth.
            pass
        else:
            state = NodeState.KILLED
            await self._close_out(graph, node, record, termination, state=state)

    def _note_an_error_ending(
        self, record: NodeRecord, adapter_result: AdapterResult
    ) -> None:
        """Say why the CLI stopped an agent that worked. The verdict cannot.

        A retained owner's detail is the factory's own sentence about its fence,
        and closing the owner bracket has already put that on the status.
        """
        if (adapter_result.termination == Termination.AGENT_ERROR
                and not adapter_result.owner_retained):
            record.attempt_note = ended_on_error_note(
                record.attempt, adapter_result.detail
            ) or record.attempt_note

    def _usage_window_spent(self, result: AdapterResult | None) -> bool:
        """Whether the account's usage window ended this attempt."""
        return (
            result is not None
            and result.usage_window_spent
            and workflow.patched(USAGE_WINDOW_WAIT_PATCH)
        )

    def _record_usage_window_stop(
        self,
        record: NodeRecord,
        persona: str,
        routing: ResolvedPersona,
        result: AdapterResult,
    ) -> None:
        """Record a stop that spends no rung.

        Not `pre_agent`, even where no turn ran: that flag has a bound and a remedy
        of its own, and neither fits an account that works again in an hour.
        """
        record.history.append(
            AttemptRecord(
                attempt=record.attempt,
                persona=persona,
                verdict=OverallVerdict.FAIL,
                model_alias=routing.model_alias,
                uncharged_reason=UNCHARGED_USAGE_WINDOW,
                credential_source=result.credential_source,
            )
        )
        record.attempt_note = usage_window_note(
            result.detail, resets_at=result.limit_reset_time
        )

    def _usage_window_exhausted(self, record: NodeRecord) -> ExhaustedBound | None:
        """The bound on a run of those stops once it is spent, else `None`."""
        history, escalations = self._ladder_view(record)
        return usage_window_exhaustion(history, len(escalations))

    async def _wait_for_usage_window(
        self, record: NodeRecord, result: AdapterResult
    ) -> None:
        """Wait until the account can be used again, or until a kill.

        The caller has closed the attempt's key and lease, so another node may use
        them meanwhile. A window longer than one wait is found still spent by the
        next attempt, and the bound counts it.
        """
        wait_s = max(
            USAGE_WINDOW_WAIT_MIN_S,
            _antigravity_limit_wait_s(result.limit_reset_time, workflow.now()),
        )
        resumes_at = workflow.now() + timedelta(seconds=wait_s)
        record.attempt_note = usage_window_note(
            result.detail, resumes_at.isoformat(timespec="minutes")
        )
        try:
            await workflow.wait_condition(
                lambda: self._kill_requested, timeout=timedelta(seconds=wait_s)
            )
        except asyncio.TimeoutError:
            pass
        record.attempt_note = None

    def _carries_codex_owner(self, routing: ResolvedPersona) -> bool:
        """Preserve allowance carriage and extend handback to owned Codex builders."""
        return routing.launch_allowance is not None or (
            self._owner_handback and routing.agent == "codex"
            and effective_route(routing.route, routing.agent) == ROUTE_SUBSCRIPTION
        )

    async def _acquire_codex_owner(
        self,
        request: EpicInput,
        graph: WorkGraph,
        node_id: str,
        record: NodeRecord,
        persona: str,
    ) -> _OwnerAdmission:
        """Acquire the Codex owner at the effective rung before charging it.

        An Antigravity persona holds the host's own lease instead (275-US4), and
        never this owner: its admission would be put aside for the lease's, and
        a Codex owner nobody releases blocks every later Codex attempt on the host.
        """
        if (self._codex_owner is None or not self._is_subscription_node(persona)
            or self._is_antigravity(persona)
            or (self._owner_handback and self._personas[persona].agent != "codex")):
            return _OwnerAdmission()
        declaration = self._codex_owner
        owner_input = CredentialOwnerAdmissionInput(
            epic_id=graph.epic_id,
            node_id=node_id,
            target_repo=graph.target_repo,
            deployment_shape=request.deployment_shape,
            owner_id=declaration.owner_id,
            source_path=declaration.source_path,
            generation=declaration.generation,
            host_id=declaration.host_id,
            operator_state_root=declaration.operator_state_root,
            operator_uid=declaration.operator_uid,
        )
        busy = 0
        while True:
            if self._kill_requested:
                return _OwnerAdmission(killed_before_attempt=True)
            result = await workflow.execute_activity(
                admit_codex_owner,
                owner_input,
                start_to_close_timeout=_PROXY["start_to_close_timeout"],
                retry_policy=_ISSUE_KEY_RETRIES,
            )
            if result.lease is not None or result.refusal is not None:
                if result.refusal is not None:
                    raise ApplicationError(
                        result.refusal,
                        type=GRAPH_INVALID,
                        non_retryable=True,
                    )
                return _OwnerAdmission(result=result)
            if workflow.patched("codex-owner-busy-backoff"):
                try:
                    await workflow.wait_condition(
                        lambda: self._kill_requested,
                        timeout=timedelta(seconds=min(
                            result.busy.retry_after_s * 2 ** busy,
                            OWNER_BUSY_WAIT_MAX_S,
                        )),
                    )
                except asyncio.TimeoutError:
                    pass
            else:
                await workflow.sleep(timedelta(seconds=result.busy.retry_after_s))
            busy += 1

    async def _release_codex_owner(
        self, result: CredentialOwnerAdmissionResult | None
    ) -> None:
        """Close the owner bracket on every attempt termination path."""
        if result is None or result.lease is None:
            return
        await workflow.execute_activity(
            release_codex_owner,
            result,
            start_to_close_timeout=_PROXY["start_to_close_timeout"],
            retry_policy=_ISSUE_KEY_RETRIES,
        )

    def _codex_owner_bracket(
        self,
        admission: _OwnerAdmission,
        record: NodeRecord,
    ) -> _OwnerBracket:
        """Open the bracket immediately after a successful admission."""
        return _OwnerBracket(admission, release=self._release_codex_owner, record=record)

    def _is_antigravity(self, persona: str) -> bool:
        """Whether an attempt on this persona runs on the Antigravity runner (275-US4)."""
        routing = self._personas.get(persona)
        return routing is not None and routing.agent == ANTIGRAVITY_AGENT

    async def _acquire_antigravity_lease(
        self,
        graph: WorkGraph,
        node_id: str,
        persona: str,
    ) -> _OwnerAdmission:
        """Admit the host's Antigravity lease before the attempt is charged.

        At most one attempt holds the lease on a host (FR-012), and none is
        started while a Gemini limit is used up (FR-013). A busy host or a used-up
        limit is waited for, without charging an attempt, and a kill ends either
        wait (FR-014). Only an Antigravity persona reaches the lease or its patch
        marker: every other persona answers before either is consulted (FR-015).
        """
        if not self._is_antigravity(persona):
            return _OwnerAdmission()
        if not workflow.patched(ANTIGRAVITY_LEASE_PATCH):
            return _OwnerAdmission()
        busy = 0
        while True:
            if self._kill_requested:
                return _OwnerAdmission(killed_before_attempt=True)
            admission = await workflow.execute_activity(
                admit_antigravity_lease,
                AntigravityLeaseInput(epic_id=graph.epic_id, node_id=node_id),
                start_to_close_timeout=_PROXY["start_to_close_timeout"],
                retry_policy=_ISSUE_KEY_RETRIES,
            )
            if admission.refusal:
                raise ApplicationError(
                    admission.refusal,
                    type=GRAPH_INVALID,
                    non_retryable=True,
                )
            if admission.lease is not None:
                return _OwnerAdmission(result=admission)
            if admission.limit_bucket:
                wait_s = _antigravity_limit_wait_s(
                    admission.limit_reset_time, workflow.now(),
                )
            else:
                wait_s = min(
                    admission.busy_retry_after_s * 2 ** busy,
                    OWNER_BUSY_WAIT_MAX_S,
                )
                busy += 1
            try:
                await workflow.wait_condition(
                    lambda: self._kill_requested,
                    timeout=timedelta(seconds=wait_s),
                )
            except asyncio.TimeoutError:
                pass

    async def _release_antigravity_lease(self, result: AntigravityAdmission | None) -> None:
        """Give back the Antigravity lease on every attempt termination path."""
        if result is None or result.lease is None:
            return
        await workflow.execute_activity(
            release_antigravity_lease,
            result.lease,
            start_to_close_timeout=_PROXY["start_to_close_timeout"],
            retry_policy=_ISSUE_KEY_RETRIES,
        )

    def _owner_bracket_for(
        self,
        admission: _OwnerAdmission,
        record: NodeRecord,
        *,
        antigravity: bool,
    ) -> _OwnerBracket:
        """Open the bracket that gives back whichever lease this attempt holds."""
        if antigravity:
            return _OwnerBracket(
                admission, release=self._release_antigravity_lease, record=record,
            )
        return self._codex_owner_bracket(admission, record)

    async def _close_codex_owner_bracket(
        self,
        node_id: str,
        bracket: _OwnerBracket,
        adapter_result: AdapterResult | None,
    ) -> None:
        """Settle the one owner bracket without confusing it with key teardown."""
        routing = self._personas.get(bracket._record.persona)
        bounded = routing is not None and self._carries_codex_owner(routing)
        if adapter_result is not None and adapter_result.owner_retained:
            bracket.retain()
            if bounded:
                self._put_away.add(node_id)
                bracket._record.attempt_note = "codex owner retained: bounded credential finalization unproved"
                if bracket._record.landing is not None:
                    bracket._record.landing = replace(bracket._record.landing, state=LandingState.KILLED)
                if self._owner_brackets.get(node_id) is bracket:
                    del self._owner_brackets[node_id]
                raise RuntimeError("bounded credential finalization unproved; owner and worktree retained")
        else:
            try:
                await bracket.__aexit__(None, None, None)
            except Exception:
                if bounded:
                    self._put_away.add(node_id)
                    bracket.retain()
                    bracket._record.attempt_note = "codex owner retained: bounded credential teardown unproved"
                    if bracket._record.landing is not None:
                        bracket._record.landing = replace(bracket._record.landing, state=LandingState.KILLED)
                raise
        if self._owner_brackets.get(node_id) is bracket:
            del self._owner_brackets[node_id]

    async def _attempt(
        self,
        record: NodeRecord,
        lease: KeyLease,
        context: AttemptContext,
    ) -> AdapterResult | None:
        """Run one agent attempt, and hand its measured spend to teardown.

        Observation lives inside the activity (plan US1): the adapter reads the
        proxy on its own cadence and carries the newest snapshot as heartbeat
        details, and the normal path returns it on the `AdapterResult`. The
        workflow no longer polls beside the attempt, so an attempt's history
        cost is a constant — no per-interval timer, no `poll_usage` activity
        (FR-001, FR-002).

        The wait is `wait_condition(timeout=None)`, which creates **no Temporal
        timer** (FR-002) while still re-evaluating the condition on every
        workflow activation: an operator's kill lands within a beat's response
        and the attempt's completion is picked up in the same breath. A kill
        still stops the adapter, and because the SDK does not surface heartbeat
        details on a cancellation the workflow itself requested, the bracket
        reads the proxy once before it closes rather than records NULL (FR-003,
        constitution V) — a constant cost per kill, not per interval.

        A worker death surfaces as an `ActivityError` whose cause is a heartbeat
        `TimeoutError` carrying the last heartbeat payload; the workflow reads
        that figure off it and reports the attempt TIMEOUT so it is verified like
        any other (FR-012). `None` is returned for the attempt a kill cancelled —
        there is no result, and the caller supplies the classification.

        A pre-first-token launch fault is the other `ActivityError` this method
        distinguishes: the adapter raised `AGENT_LAUNCH_FAILED`, which means no
        agent ever started.  It must not be recorded as an attempt (FR-005), so it
        is signalled to the caller as a launch failure rather than as an
        `AdapterResult`.
        """
        record.state = NodeState.RUNNING
        self._observe(
            "agent",
            "started",
            node_id=context.node_id,
            attempt=context.attempt,
            phase="builder",
            state=record.state.value,
            persona=record.persona,
            model_alias=context.model_alias,
            route=context.route,
        )
        agent = workflow.start_activity(
            run_agent_attempt,
            context,
            # The activity's id *is* the node id (US5): `ergane build status`
            # reads each pending `run_agent_attempt`'s heartbeat off `describe()`
            # and attributes the spend to the node named by `activity_id`, so a
            # wide epic with several attempts in flight charges each node alone
            # (FR-011). A node runs one attempt at a time, so the id is unique
            # among concurrently-pending agent activities by construction; it is
            # replay-safe because it is a fixed string, not a derived value.
            activity_id=context.node_id,
            start_to_close_timeout=timedelta(
                seconds=context.timeout_s + _ADAPTER_GRACE_S
            ),
            schedule_to_start_timeout=_AGENT_SCHEDULE_TO_START_TIMEOUT,
            heartbeat_timeout=_agent_heartbeat_timeout(context.timeout_s),
            retry_policy=_AGENT_RETRIES,
            # The recorded path must finish the owned child fence before its
            # credential bracket releases. Legacy command behavior is retained.
            **({"cancellation_type": workflow.ActivityCancellationType.WAIT_CANCELLATION_COMPLETED}
               if self._recorded_routing else {}),
        )

        await workflow.wait_condition(
            lambda: agent.done() or self._kill_requested,
            timeout=None,
        )

        if self._kill_requested and not agent.done():
            await self._cancel(agent)
            # The SDK does not surface heartbeat details on a cancellation the
            # workflow itself requested, so the bracket is closed with a single
            # proxy read rather than with a fabricated NULL (FR-003).
            record.last_snapshot = await workflow.execute_activity(
                poll_usage, lease, **_FAST
            )
            self._observe(
                "agent", "ended", node_id=context.node_id,
                attempt=context.attempt, phase="builder", state="KILLED"
            )
            return None

        try:
            result = await agent
        except ActivityError as exc:
            cause = exc.cause
            if (
                isinstance(cause, ApplicationError)
                and cause.type == _READINESS_FAULT
            ):
                raise _ReadinessRefused(cause.message) from exc
            if (
                isinstance(cause, ApplicationError)
                and cause.type == AGENT_LAUNCH_FAILED
            ):
                self._observe(
                    "agent", "ended", node_id=context.node_id,
                    attempt=context.attempt, phase="builder",
                    state=Termination.PRE_AGENT_FAILURE.value,
                )
                raise _LaunchFailed(
                    cause.message, fault=_AGENT_LAUNCH_FAULT
                ) from exc
            timed_out = self._attempt_timeout(record, exc)
            self._observe(
                "agent", "ended", node_id=context.node_id,
                attempt=context.attempt, phase="builder",
                state=timed_out.termination.value,
            )
            return timed_out
        record.last_snapshot = result.last_snapshot
        self._observe(
            "agent", "ended", node_id=context.node_id,
            attempt=context.attempt, phase="builder",
            state=result.termination.value,
        )
        return result

    def _attempt_timeout(
        self, record: NodeRecord, exc: ActivityError
    ) -> AdapterResult:
        """Turn a dead attempt into a TIMEOUT result, keeping its last measurement.

        The one ending that is not the adapter's word: the worker died and the
        activity heartbeated no more, so Temporal reports a heartbeat timeout.
        The figure that was true a beat ago rode the final heartbeat, and the SDK
        exposes it here (`TimeoutError.last_heartbeat_details`) — a teardown that
        can no longer reach the proxy still records what was measured, never a
        fabricated zero (constitution V). A heartbeat-timeout attempt is verified
        like any other (FR-012), so this returns an ordinary `AdapterResult`
        rather than letting the error escape.
        """
        timeout = exc.cause
        snapshot: UsageSnapshot | None = None
        if isinstance(timeout, ActivityTimeoutError):
            candidates = [timeout]
            current = timeout.__cause__
            for _ in range(_CAUSE_DEPTH):
                if current is None:
                    break
                if isinstance(current, ActivityTimeoutError):
                    candidates.append(current)
                current = current.__cause__
            for candidate in candidates:
                details = list(candidate.last_heartbeat_details)
                if details and isinstance(details[0], dict):
                    # The heartbeat payload round-trips as a dict on the workflow
                    # side, not as the dataclass (the activity encoded it, the
                    # workflow decodes to the JSON shape). Temporal can retain it
                    # either on the retry timeout itself or beneath its cause.
                    payload = details[0]
                    snapshot = UsageSnapshot(
                        spend_usd=payload["spend_usd"],
                        captured_at=payload["captured_at"],
                    )
                    break
            if snapshot is None and timeout.type == TimeoutType.SCHEDULE_TO_START:
                raise _LaunchFailed(
                    "no worker accepted the scheduled attempt",
                    fault=_NO_AGENT_STARTED,
                ) from exc
        record.last_snapshot = snapshot
        # No transcript: the worker died before the adapter could archive one,
        # so `transcript_path` stays its empty default rather than this module
        # inventing a path for an ending that produced no archive (FR-012).
        return AdapterResult(termination=Termination.TIMEOUT, last_snapshot=snapshot)

    async def _cancel(self, agent: workflow.ActivityHandle[AdapterResult]) -> None:
        """Stop the running attempt and wait for the cancellation to be recorded.

        The adapter's KILLED path terminates the process group, archives the
        transcript (FR-007) and re-raises rather than returning, so a cancelled
        attempt reaches the workflow as a failure — which is the correct shape
        and not an error to propagate: this workflow asked for it. However the
        attempt ended once it was told to stop is not a fact the epic turns on,
        so every ending is swallowed here and the node is closed out on the
        operator's decision instead.

        If the SDK itself is evicting this workflow, the cancellation propagates
        as `asyncio.CancelledError`. Swallowing it would leave a coroutine alive
        long enough to `await` in a `finally` block, which Python reports as an
        unraisable `GeneratorExit` and which can emit a teardown command after the
        SDK has already reclaimed the worker slot. Re-raising lets the SDK close
        the workflow coroutine cleanly without reaching any further awaits
        (FR-001).
        """
        agent.cancel()
        try:
            await agent
        except ActivityError:
            pass
        except asyncio.CancelledError:
            raise

    async def _teardown(
        self,
        lease: KeyLease,
        termination: Termination,
        last_snapshot: UsageSnapshot | None,
        *,
        reason: str | None = None,
    ) -> None:
        """Close a key's bracket (FR-004).

        On the adapter's word about the process, and on the last thing the proxy
        was willing to tell us (R3). Every path that issued a key comes through
        here — the verified attempt, the one a kill cut short, and the judge's
        own call, which nothing polls and which therefore has no fallback figure
        to fall back to.
        """
        await workflow.execute_activity(
            teardown_attempt,
            TeardownInput(
                lease=lease,
                termination=termination,
                last_snapshot=last_snapshot,
                launch_outcome=_launch_outcome(termination),
                launch_reason=_bounded_launch_reason(reason),
            ),
            **_PROXY,
        )

    async def _verify(
        self,
        request: EpicInput,
        resolved: ResolvedNode,
        criteria: CriteriaSet,
        prepared: PreparedWorktree,
        attempt: int,
        judge: ResolvedPersona,
        prior_feedback: str | None,
        *,
        provenance: str | None = None,
        routing: ResolvedPersona | None = None,
        spec_revision: str | None = None,
        on_ladder: bool = False,
    ) -> tuple[VerificationResult, JudgeVerdict | None]:
        """Declared cheap checks, final output, then the judge when it can matter.

        Repositories choose whether gates or the output check is cheaper.  A
        declared output-first loop refuses an oversized or unhygienic patch
        before the suite and skips that suite entirely on failure.  A passing
        suite is followed by the same output check again, because gates may
        create residue and the verdict must describe the tree returned, not the
        one handed to the suite.  Gates-first repositories retain their single
        post-gate output check. `judge_required` then gates the worktree read and
        scoring — reading a patch nobody will score is work for an answer already
        known.

        The verdict itself is `compose_result`'s. An unreachable judge never
        passes: the attempt is recorded FAIL with `judge_unavailable` and held
        for an operator to re-score (D-124, D-138). An answer that ended the hold
        is left on the node's record as `judge_hold_answer`, and every caller has
        to take it from there. The row lands before anything acts on it
        (invariant 3).

        `on_ladder` marks the caller whose holds are older than D-138's marker.

        `provenance` is recorded for externally-completed work (035-US1).

        `routing` is the entry this attempt was dispatched by, and the row's
        answer to "who built it" comes from it and from nothing else (117 US2,
        FR-005/FR-006, plan trap 5). It is threaded in rather than looked up
        here because the two disagree on exactly the attempt this matters for: a
        debugger rung relabels the persona and re-resolving from that name would
        record the *node's* alias for the rung's work. `None` is the
        externally-completed path, where the persona is the node's and no model
        ran at all."""
        node = resolved.node
        config = request.config
        started_at = _now()
        dispatch = workflow.info().run_id
        write_scope = self._attempt_scope(resolved, routing)

        self._observe(
            "verification", "started", node_id=node.id, attempt=attempt,
            phase="verification", state=NodeState.VERIFYING.value,
        )
        review_binding = None
        if request.complete_input is not None:
            if routing is None:
                raise ApplicationError("complete input requires the finite producing invocation",
                    type="INVALID_COMPLETE_INPUT", non_retryable=True)
            review_binding = ReviewBinding(request.graph.target_repo, request.graph.feature,
                node.story_key, prepared.base_ref, write_scope,
                workflow.info().workflow_id, dispatch,
                f"{dispatch}:{node.id}:{routing.persona}:launch:{self._nodes[node.id].launch_ordinal}",
                f"{dispatch}:{node.id}:{JUDGE_PERSONA}:score:{attempt}")
        output_input = CheckOutputInput(
            worktree_path=prepared.path,
            write_scope=write_scope,
            story_key=node.story_key,
            frozen_files=frozen_contract_files(request.graph, node.id),
            dispatched_spec_dir=dispatched_spec_directory(
                request.graph.specs_root, request.graph.target_repo, request.graph.feature,
            ),
            # Work is measured from where the node began (D-027): the agent
            # commits as it goes, so HEAD has moved with the work.
            base_ref=prepared.base_ref,
            expected_artifacts=[],
            # 092 FR-004: the target repo's own ceiling, pinned at dispatch.
            diff_size_limit=request.diff_refusal_bytes,
            generated_paths=_generated_paths(request, prepared),
            **({'complete_input': request.complete_input, 'review_binding': review_binding,
                'criteria': criteria} if request.complete_input is not None else {}),
        )

        async def run_output_check() -> OutputCheck:
            try:
                return await workflow.execute_activity(
                    check_output,
                    (replace(output_input, gate_results=gate_results or None)
                     if request.complete_input is not None else output_input),
                    **_FAST,
                )
            except Exception as error:
                self._observe_verification_error(node.id, attempt, error)
                raise

        async def run_declared_gates() -> list[GateResult]:
            self._observe(
                "gate", "started", node_id=node.id, attempt=attempt, phase="gates"
            )
            try:
                results = await workflow.execute_activity(
                    run_gates,
                    _gate_input(
                        epic_id=request.graph.epic_id,
                        node_id=node.id,
                        attempt=attempt,
                        dispatch=dispatch,
                        worktree_path=prepared.path,
                    ),
                    heartbeat_timeout=_GATE_HEARTBEAT_TIMEOUT,
                    **_GATES,
                )
            except Exception as error:
                self._observe(
                    "gate", "ended", node_id=node.id, attempt=attempt,
                    phase="gates", state="ERROR",
                    detail=_terminal_reason_class(_failure_detail(error)),
                )
                self._observe(
                    "verification", "ended", node_id=node.id, attempt=attempt,
                    phase="verification", state="ERROR",
                )
                raise
            self._observe(
                "gate",
                "ended",
                node_id=node.id,
                attempt=attempt,
                phase="gates",
                state=(
                    "PASS"
                    if all(result.status.value == "PASS" for result in results)
                    else "FAIL"
                ),
                detail=f"{len(results)} gate result(s)",
            )
            return list(results)

        declared_output_first = request.verify_order.index(
            "diff_check"
        ) < request.verify_order.index("gates")
        # Histories recorded before this ordering was implemented declared the
        # same tuple but still ran gates first. The marker preserves that replay
        # while making the declaration effective for new attempts.
        output_first = declared_output_first and workflow.patched(
            "output-first-before-gates-v1"
        )
        if request.complete_input is not None:
            output_first = True
        gate_results: list[GateResult] = []
        if output_first:
            output = await run_output_check()
            if output.passed:
                gate_results = await run_declared_gates()
                # Re-measure the returned tree: gates can create output or alter
                # hygiene even when their commands themselves pass.
                output = await run_output_check()
        else:
            gate_results = await run_declared_gates()
            output = await run_output_check()

        git_evidence = None
        if workflow.patched("attempt-git-evidence"):
            try:
                git_evidence = await workflow.execute_activity(
                    capture_attempt_evidence,
                    CaptureAttemptEvidenceInput(
                        evidence_id=f"{dispatch}:{node.id}:{attempt}:git",
                        epic_id=request.graph.epic_id,
                        node_id=node.id,
                        attempt=attempt,
                        dispatch=dispatch,
                        worktree_path=prepared.path,
                        base_ref=prepared.base_ref,
                        attempted_ref="worktree",
                        verified_ref="worktree",
                        gate_results=list(gate_results),
                    ),
                    **_GIT,
                )
            except Exception as error:
                self._observe_verification_error(node.id, attempt, error)
                raise

        verdict: JudgeVerdict | None = None
        outage_holds = False
        tested_revision = git_evidence.attempted_commit if git_evidence is not None else ""
        if judge_required(gate_results, output, criteria):
            try:
                diff_text = await workflow.execute_activity(
                    read_worktree_diff,
                    ReadWorktreeDiffInput(
                        worktree_path=prepared.path, base_ref=prepared.base_ref,
                        generated_paths=_generated_paths(request, prepared),
                        **({'complete_input': request.complete_input, 'review_binding': review_binding,
                            'complete_evidence': output.complete_input}
                           if request.complete_input is not None else {})
                    ),
                    **_GIT,
                )
            except Exception as error:
                self._observe_verification_error(node.id, attempt, error)
                raise
            self._observe(
                "judge", "started", node_id=node.id, attempt=attempt,
                phase="judge", persona=JUDGE_PERSONA,
                model_alias=judge.model_alias,
            )
            outage_holds = workflow.patched("judge-outage-holds-the-attempt")
            try:
                verdict = await self._judge(
                    request,
                    node,
                    criteria,
                    diff_text,
                    attempt,
                    judge,
                    prior_feedback,
                    # 116 FR-001: the measurements this guard was just handed. They
                    # were in scope on the line above and thrown away, which is how
                    # a scenario whose Then-clause is a runtime outcome became
                    # unscoreable — the judge was asked to guess an answer the
                    # factory had already written down.
                    gate_results,
                    tested_revision,
                    spec_revision,
                    **({'complete_evidence': output.complete_input}
                       if request.complete_input is not None else {}),
                )
            except Exception as error:
                self._observe(
                    "judge", "ended", node_id=node.id, attempt=attempt,
                    phase="judge", state="ERROR",
                    persona=JUDGE_PERSONA, model_alias=judge.model_alias,
                    detail=_terminal_reason_class(_failure_detail(error)),
                )
                self._observe(
                    "verification", "ended", node_id=node.id, attempt=attempt,
                    phase="verification", state="ERROR",
                )
                raise
            self._observe(
                "judge", "ended", node_id=node.id, attempt=attempt,
                phase="judge", state=verdict.outcome.value,
                persona=JUDGE_PERSONA, model_alias=judge.model_alias,
            )

        async def settle(final: JudgeVerdict | None, *, observe: bool = True):
            gate_names = tuple(r.name for r in gate_results)
            resolved_digest = loop_digest(config, request.verify_order, gate_names)
            resolved_summary = loop_summary(config, request.verify_order, gate_names)

            result = compose_result(
                epic_id=request.graph.epic_id,
                node_id=node.id,
                attempt=attempt,
                form=VerificationForm.PHASE,
                gate_results=gate_results,
                output_check=output,
                judge=final,
                require_judge_pass=(self._subscription_judging or request.complete_input is not None) and final is not None,
                judge_unavailable_blocks=outage_holds,
                criteria_sha256=criteria.source_sha256,
                spec_ref=node.spec_ref,
                started_at=started_at,
                finished_at=_now(),
                loop_digest=resolved_digest,
                loop_summary=resolved_summary,
                # 118 US2 (FR-006, plan trap 5): the pin the prepared worktree
                # already carries — the same value the gates and the judge above
                # were handed. Re-deriving it here would answer a *later* moment
                # than the one this verdict was measured on, which is the class of
                # defect this spec exists to end.
                base_ref=prepared.base_ref,
                # 117 US1 (FR-001, plan trap 4): this dispatch's own identity, read
                # from the run that is executing rather than minted here. A retried
                # `record_verification` replays into the same run id and lands on
                # the row it already wrote; a re-dispatch is a different run and
                # adds rows instead of overwriting the last build's evidence. A
                # timestamp or a fresh uuid would satisfy neither half.
                dispatch=dispatch,
                # 117 US2 (FR-005, FR-006, plan trap 5): read off the entry that
                # dispatched this attempt, at the point the rung resolved it. The
                # persona is the *rung's* — an operator's hand-back has no routing
                # and falls back to the node's, which is the only persona a branch
                # nobody's model wrote can honestly be filed under — and the alias
                # and the route are only ever the routing's, because an attempt no
                # model ran must not borrow one.
                persona=routing.persona if routing is not None else node.persona,
                model_alias=(
                    routing.model_alias if routing is not None else UNKNOWN_BUILDER
                ),
                route=(
                    route_of(effective_route(routing.route, routing.agent))
                    if routing is not None
                    else UNKNOWN_BUILDER
                ),
            )
            if provenance is not None:
                result = replace(result, provenance=provenance)
            if request.complete_input is not None:
                # The existing provenance column retains the scoped receipt even
                # for readers whose OutputCheck JSON predates the new typed field.
                result = replace(result, provenance=json.dumps({
                    'complete_input': asdict(request.complete_input),
                    'receipt': asdict(output.complete_input) if output.complete_input else None,
                    'independent_invocation': f'{dispatch}:{node.id}:{JUDGE_PERSONA}:score:{attempt}'
                        if final is not None else None,
                    'judge_outcome': final.outcome.value if final is not None else None,
                }, sort_keys=True))

            recorded = await workflow.execute_activity(
                record_verification,
                RecordVerificationInput(
                    result=result, criteria_source_path=criteria.source_path,
                    worktree_path=prepared.path,
                    dispatched_spec_dir=dispatched_spec_directory(
                        request.graph.specs_root, request.graph.target_repo,
                        request.graph.feature,
                    ),
                ),
                **_FAST,
            )
            if observe:
                self._observe(
                    "verification", "ended", node_id=node.id, attempt=attempt,
                    phase="verification", state=result.verdict.value,
                )
            # The activity re-hashed the spec file and may have found drift the
            # workflow could not see; the retry prompt and the escalation summary are
            # built from this bundle, so they read what the row reads (002 R8).
            return replace(result, criteria_drift=recorded.criteria_drift), final

        # The marker is read last, so a run that began before it still holds if its
        # first outage outside the ladder comes later.
        if (outage_holds and verdict is not None
                and verdict.outcome == JudgeOutcome.UNAVAILABLE
                and request.complete_input is None
                and (on_ladder
                     or workflow.patched("judge-outage-holds-outside-the-ladder-v1"))):
            if not self._kill_requested:
                await settle(verdict, observe=False)  # FAIL before the page.
                verdict = await self._hold_for_the_judge(
                    request, node, criteria, diff_text, attempt, judge, prior_feedback,
                    gate_results, tested_revision, spec_revision, verdict,
                    record_row=lambda held: settle(held, observe=False),
                )
            elif verdict.feedback != "subscription scoring cancelled by epic stop":
                self._judge_note(node.id, f"judge unavailable: attempt {attempt} did not land; "
                                 f"the epic stopped before it could be scored; {verdict.feedback}")
        return await settle(verdict)

    async def _judge(
        self,
        request: EpicInput,
        node: WorkNode,
        criteria: CriteriaSet,
        diff_text: str,
        attempt: int,
        judge: ResolvedPersona,
        prior_feedback: str | None,
        gate_results: Sequence[GateResult],
        tested_revision: str,
        spec_revision: str,
        complete_evidence: CompleteInputEvidence | None = None,
        *,
        rescore: int = 0,
    ) -> JudgeVerdict:
        """Use a declared gateway fallback only after a first-call outage.

        A gateway judge has the same rule as a subscription one (D-132).
        """
        verdict = await self._scoring_job(
            request, node, criteria, diff_text, attempt, judge, prior_feedback,
            gate_results, tested_revision, spec_revision, complete_evidence,
            rescore=rescore,
        )
        subscribed = self._subscription_judging
        if (verdict.outcome != JudgeOutcome.UNAVAILABLE
                or len(judge.models) != 2 or self._kill_requested
                or verdict.judge_attempt != 1):
            return verdict
        if not subscribed and (not verdict.gateway_outage
                               or judge.models[1] == judge.model_alias
                               or request.complete_input is not None
                               or not workflow.patched(GATEWAY_JUDGE_FALLBACK)):
            return verdict
        backend = (_subscription_scoring_backend(judge.agent) if subscribed
                   else JUDGE_SCORING_BACKEND)
        reason = f"{backend} {judge.model_alias} unavailable: {verdict.feedback}"
        if subscribed and not verdict.subscription_outage:
            self._judge_note(node.id, f"judge fallback refused: attempt {attempt}; {reason}")
            return verdict
        gateway = replace(judge, route=ROUTE_GATEWAY, model_alias=judge.models[1],
                          models=[judge.models[1]], reasoning_effort=None)
        try:
            verdict = replace(
                await self._scoring_job(
                    request, node, criteria, diff_text, attempt, gateway, prior_feedback,
                    gate_results, tested_revision, spec_revision, complete_evidence,
                    fallback=True, rescore=rescore,
                ),
                fallback_reason=reason,
            )
        except ActivityError as exc:
            # A gateway that is down issues no key for a second model either.
            # Raised, that would end a story its judge's outage only holds.
            if subscribed or is_cancelled_exception(exc):
                raise
            reason = (f"{reason}; its fallback {gateway.model_alias} did not score it: "
                      f"{_failure_detail(exc)}")
            verdict = replace(verdict, feedback=reason)
        unscored = verdict.outcome == JudgeOutcome.UNAVAILABLE
        self._judge_note(node.id, (
            f"judge fallback: attempt {attempt} {'was not ' if unscored else ''}scored on the "
            f"gateway by {gateway.model_alias}{' either' if unscored else ''}; {reason}"))
        return verdict

    def _judge_note(self, node_id: str, note: str) -> None:
        held = self._nodes[node_id].attempt_note
        self._nodes[node_id].attempt_note = f"{held}; {note}" if held else note
        workflow.logger.warning("%s", note)

    async def _hold_for_the_judge(
        self, request, node, criteria, diff_text, attempt, judge, prior_feedback,
        gate_results, tested_revision, spec_revision, verdict, *, record_row,
    ):
        """Keep this attempt's work and bracket until it is scored or stopped.

        A recovery's rejected pull request can also merge meanwhile, and then
        nothing is left to score. It is read before each page, while a page is
        open, before silence pauses the epic and before each re-score. The
        ladder and a hand-back have no landing, so there nothing is read.
        """
        record = self._nodes[node.id]
        timeout = request.config.escalation_timeout_s
        first = before = record.attempt_note
        rescore = 0
        landed = "its pull request merged without it"

        def end(why):
            # End the hold without offering a re-score; keep its latest reason.
            gone = (f"judge unavailable: attempt {attempt} is held no longer and did not land; "
                    f"{why}; {verdict.feedback}")
            record.attempt_note = f"{before}; {gone}" if before else gone
            return verdict

        while verdict.outcome == JudgeOutcome.UNAVAILABLE and not self._kill_requested:
            if await self._merged_meanwhile(request.graph, record):
                return end(landed)
            default = (EscalationChoice.RETRY if rescore < _JUDGE_HOLD_RESCORES
                       else EscalationChoice.PAUSE_EPIC)
            held = (f"judge unavailable: attempt {attempt} is held and has not landed; "
                    f"re-scored {rescore} times; RETRY re-scores it once the judge is "
                    f"back, and silence applies {default.value}; {verdict.feedback}")
            record.attempt_note = f"{before}; {held}" if before else held
            workflow.logger.warning("%s", held)
            outcome = await self._page_the_operator(record, EscalationRequest(
                epic_id=request.graph.epic_id,
                node_id=node.id,
                question=f"{node.id}: the judge could not score attempt {attempt}",
                history_summary=_judge_hold_summary(node.id, attempt, verdict, default),
                choices=offered_choices(retry_grants_work=True),
                timeout_s=timeout,
                default_choice=default,
            ), cause="judge_unavailable", landing_of=request.graph)
            if outcome is None:
                return end("the epic stopped while it was held")
            if record.landing is not None and record.landing.state == LandingState.MERGED:
                # The merge closed the page, and has already let go of the stories
                # behind this one. What the answer says about the epic is applied
                # here, before the next await, and is not left for the caller.
                if outcome.resolution == EscalationChoice.KILL_EPIC.value:
                    self._kill_requested = True
                await self._end_landing(request.graph, node, record, outcome.resolution)
                return end(landed)
            if outcome.resolution == EscalationChoice.PAUSE_EPIC.value:
                paused = (f"judge unavailable: attempt {attempt} is held and has not "
                          f"landed; re-scored {rescore} times; the epic is paused, and "
                          f"resuming it re-scores this attempt; {verdict.feedback}")
                record.attempt_note = f"{before}; {paused}" if before else paused
                # Keep VERIFYING: the pause and kill drains must await this
                # node's still-open builder bracket, rather than skip a park.
                # A press holds whatever the read says, so it pauses first and
                # nothing starts behind it. Silence pauses only for held work.
                pressed = outcome.outcome == ESCALATION_ANSWERED
                self._paused = self._paused or pressed
                if await self._merged_meanwhile(
                    request.graph, record, answer=outcome.resolution if pressed else None
                ):
                    return end(landed)
                if not pressed:
                    self._paused = True
                self._epic_state = EpicState.PAUSED
                await workflow.wait_condition(lambda: not self._paused or self._kill_requested)
                if self._kill_requested:
                    return end("the epic stopped while it was paused")
                self._epic_state = EpicState.RUNNING
            elif outcome.resolution != EscalationChoice.RETRY.value:
                record.judge_hold_answer = outcome.resolution
                return end(f"the hold ended on {outcome.resolution}")
            elif not outcome.delivered:
                # An undelivered page applies its default at once; only a
                # re-score waits, so notifier outages cannot buy a tight loop.
                try:
                    await workflow.wait_condition(
                        lambda: self._kill_requested, timeout=timedelta(seconds=timeout))
                except asyncio.TimeoutError:
                    pass
                if self._kill_requested:
                    return end("the epic stopped while it was held")
            if record.landing is not None:
                if await self._merged_meanwhile(request.graph, record):
                    return end(landed)
                if self._kill_requested:
                    break
            rescore += 1
            current = record.attempt_note
            self._observe("judge", "started", node_id=node.id, attempt=attempt,
                          phase="judge", persona=JUDGE_PERSONA, model_alias=judge.model_alias)
            try:
                verdict = await self._judge(
                    request, node, criteria, diff_text, attempt, judge, prior_feedback,
                    gate_results, tested_revision, spec_revision, rescore=rescore,
                )
            except Exception as error:
                self._observe("judge", "ended", node_id=node.id, attempt=attempt,
                              phase="judge", state="ERROR", persona=JUDGE_PERSONA,
                              model_alias=judge.model_alias,
                              detail=_terminal_reason_class(_failure_detail(error)))
                raise
            self._observe("judge", "ended", node_id=node.id, attempt=attempt,
                          phase="judge", state=verdict.outcome.value,
                          persona=JUDGE_PERSONA, model_alias=judge.model_alias)
            # Preserve fallback notes appended during this score (D-100), but
            # replace the last score's, and the hold clause, instead of growing
            # them each hour.
            if record.attempt_note and current and record.attempt_note.startswith(current):
                extra = record.attempt_note[len(current):].lstrip("; ")
                before = first
                if extra and extra not in (first or ""):
                    before = f"{first}; {extra}" if first else extra
            if verdict.outcome == JudgeOutcome.UNAVAILABLE:
                await record_row(verdict)
        if verdict.outcome == JudgeOutcome.UNAVAILABLE:
            return end("the epic stopped while it was held")
        done = f"judge re-scored attempt {attempt} after {rescore} hold(s): {verdict.outcome.value}"
        record.attempt_note = f"{before}; {done}" if before else done
        return verdict

    async def _scoring_job(
        self,
        request: EpicInput,
        node: WorkNode,
        criteria: CriteriaSet,
        diff_text: str,
        attempt: int,
        judge: ResolvedPersona,
        prior_feedback: str | None,
        gate_results: Sequence[GateResult],
        tested_revision: str,
        spec_revision: str,
        complete_evidence: CompleteInputEvidence | None = None,
        *,
        fallback: bool = False,
        rescore: int = 0,
    ) -> JudgeVerdict:
        """Score the diff, on one key minted and revoked for this scoring alone.

        One key, not one per re-ask: the loop below retries a single scoring
        job, and each re-ask is the same attribution unit — a fresh mint per
        re-ask would split one job's spend across ledger rows for no reader's
        benefit. The mint happens inside the implementer's still-open bracket,
        which is why the alias carries the persona (001 R1): the proxy refuses
        a duplicate alias while its key lives.

        What is worth re-asking is `judge_should_be_reasked`'s call, and it is
        made there rather than inline here so the rule reads as a rule: a
        response the strict parser could not read (a RETRY with no findings,
        where asking again is the only way to tell a broken model turn from a
        real objection), and a verdict that contradicts a gate this attempt
        recorded PASS (116 FR-007 — a judge fault is the one failure a judge
        retry is actually for). Any other RETRY names scenarios and contradicts
        nothing, which makes it an answer: re-asking it about an unchanged diff
        would buy the same verdict at twice the price, so it ends the attempt
        and the ladder takes over.

        Once the workflow's retry budget is spent, `JUDGE_UNAVAILABLE` becomes
        an UNAVAILABLE verdict. Its attempt is recorded FAIL and held for an
        operator to re-score, and it never passes (D-124, D-138). Every other
        error propagates as a wiring fault.
        """
        verdict: JudgeVerdict | None = None
        subscribed = (self._subscription_judging
                      and effective_route(judge.route, judge.agent) == ROUTE_SUBSCRIPTION)
        suffix = (f":rescore{rescore}" if rescore else "") + (":fallback" if fallback else "")

        lease = await workflow.execute_activity(
            issue_attempt_key,
            IssueKeyInput(
                node_id=node.id,
                epic_id=request.graph.epic_id,
                # The node's attempt number: this is the scoring of *that*
                # attempt, and the ledger should read it that way.
                attempt=attempt,
                persona=JUDGE_PERSONA,
                spec_ref=node.spec_ref,
                # The judge's key may call the judge's aliases and nothing
                # else: a key that could call anything is attribution
                # without constraint (constitution V).
                models=list(judge.models),
                # The key follows the persona being scored, including a
                # declared gateway fallback, rather than the shared registry.
                agent=judge.agent,
                route=effective_route(judge.route, judge.agent),
                scoring_backend=(
                    _subscription_scoring_backend(judge.agent) if subscribed else (
                        JUDGE_SCORING_BACKEND
                        if workflow.patched("judge-scoring-boundary") else ""
                    )
                ),
                target=request.graph.target_repo,
                spec_revision=(
                    criteria.source_path
                    if not workflow.patched("judge-scoring-boundary")
                    else spec_revision or criteria.source_path
                ),
                spec_fingerprint=criteria.source_sha256,
                epic_workflow_id=workflow.info().workflow_id,
                epic_run_id=workflow.info().run_id,
                invocation_id=(
                    f"{workflow.info().run_id}:{node.id}:{JUDGE_PERSONA}:"
                    f"score:{attempt}{suffix}"
                ),
                launch_ordinal=attempt,
                ladder_ordinal=attempt,
                scoring_job_id=f"{node.id}:{attempt}:score{suffix}",
                transition_reason=("judge fallback scoring job" if fallback else
                                   "judge re-scoring job" if rescore else "judge scoring job"),
            ),
            start_to_close_timeout=_PROXY["start_to_close_timeout"],
            retry_policy=_ISSUE_KEY_RETRIES,
        )
        try:
            for judge_attempt in range(1, request.config.max_judge_retries + 2):
                verdict = await self._score(
                    request,
                    criteria,
                    diff_text,
                    lease,
                    judge,
                    judge_attempt,
                    prior_feedback,
                    gate_results,
                    tested_revision,
                    **({'complete_evidence': complete_evidence}
                       if request.complete_input is not None else {}),
                )
                if not judge_should_be_reasked(verdict, gate_results):
                    break
                prior_feedback = verdict.feedback
        finally:
            # Even when the judge failed outright: a key that outlives its
            # call is spend nobody is reading, and teardown is what writes
            # the ledger row (001 R3).
            await self._teardown(lease, Termination.COMPLETED, None)

        assert verdict is not None  # the range above is never empty
        return verdict

    def _pop_external_completion(self, node_id: str) -> tuple[str, str] | None:
        """Remove and return the first buffered completion for `node_id`, if any."""
        for i, (nid, branch, provenance) in enumerate(self._external_completions):
            if nid == node_id:
                del self._external_completions[i]
                return (branch, provenance)
        return None

    async def _record_external_completion(
        self,
        epic_id: str,
        node_id: str,
        branch: str,
        provenance: str,
        accepted: bool,
        reason: str | None,
    ) -> None:
        await workflow.execute_activity(
            record_external_completion,
            RecordExternalCompletionInput(
                epic_id=epic_id, node_id=node_id, branch=branch,
                provenance=provenance, accepted=accepted, reason=reason,
            ),
            **_FAST,
        )

    async def _refuse_buffered_external_completions(
        self, epic_id: str, node_id: str, reason: str
    ) -> None:
        """Refuse every buffered completion for `node_id`, logging each one."""
        while True:
            completion = self._pop_external_completion(node_id)
            if completion is None:
                return
            branch, provenance = completion
            await self._record_external_completion(
                epic_id,
                node_id,
                branch,
                provenance,
                accepted=False,
                reason=reason,
            )

    async def _apply_external_completion_if_present(
        self,
        record: NodeRecord,
        request: EpicInput,
        resolved: ResolvedNode,
        criteria: CriteriaSet,
        prepared: PreparedWorktree,
        judge: ResolvedPersona,
        results: list[VerificationResult],
        evidence: list[Any],
        termination: Termination,
    ) -> NextAction | None:
        """If a completion signal is buffered for this node, verify it and return the terminal action.

        The ladder has just returned ESCALATE, so the node is exhausted. The
        operator's branch becomes the node's result; a new attempt number is issued
        for the external verification row. The path rejoins the normal VERIFYING
        flow: gates, judge, PR and queue all run unchanged, and a judge that cannot
        score the branch holds it as it holds an agent's attempt (D-138).
        """
        completion = self._pop_external_completion(record.node_id)
        if completion is None:
            return None

        branch, provenance = completion
        record.branch = branch
        record.attempt += 1
        record.provenance = provenance
        # 075-US3: an operator's hand-back is the node's current attempt, and no
        # model ran it. Reporting the alias the node's *agent* attempts used
        # would attribute a human's branch to a model — the same misattribution
        # US3-S3 rules out for an unresolvable rung, in the other direction.
        record.persona = resolved.node.persona
        record.model_alias = UNRESOLVED_MODEL_ALIAS

        result, verdict = await self._verify(
            request,
            resolved,
            criteria,
            prepared,
            record.attempt,
            judge,
            None,
            provenance=provenance,
        )

        # Keep evidence lists and ladder history consistent with the normal loop.
        results.append(result)
        evidence.append(AttemptEvidence(termination=termination, result=result))
        record.history.append(
            AttemptRecord(
                attempt=record.attempt,
                persona=resolved.node.persona,
                verdict=result.verdict,
                judge_outcome=None if result.judge is None else result.judge.outcome,
                # No alias: the operator's branch is the attempt, so there is no
                # model this record could honestly name (075-US3 FR-011).
                model_alias=UNRESOLVED_MODEL_ALIAS,
                # 142-US2 (FR-013): the hand-back's gates may never have started, and
                # then the attempt spends no rung, as on the ladder loop. This site
                # advances no ladder ordinal, and does not start to.
                uncharged_reason=uncharged_reason_for(result.gate_results),
            )
        )
        await self._record_external_completion(
            request.graph.epic_id, record.node_id, branch, provenance, accepted=True, reason=None
        )
        answer, record.judge_hold_answer = record.judge_hold_answer, None
        if answer is not None:
            self._apply_ending_answer(record, answer)
        return NextAction.PASSED if result.verdict == OverallVerdict.PASS else NextAction.KILLED

    async def _score(
        self,
        request: EpicInput,
        criteria: CriteriaSet,
        diff_text: str,
        lease: KeyLease,
        judge: ResolvedPersona,
        judge_attempt: int,
        prior_feedback: str | None,
        gate_results: Sequence[GateResult],
        tested_revision: str,
        complete_evidence: CompleteInputEvidence | None = None,
    ) -> JudgeVerdict:
        """One judge completion, with an outage answered rather than raised.

        `gate_results` is what this attempt's gates measured, carried into the
        prompt (116 FR-001). It travels down from `_verify` rather than being
        re-read here: the row being composed and the prompt being assembled must
        describe the same measurement, and a second reading would be a second
        moment.
        """
        subscribed = (self._subscription_judging
                      and effective_route(judge.route, judge.agent) == ROUTE_SUBSCRIPTION)
        scoring_input = RunJudgeInput(
            criteria=criteria,
            diff_text=diff_text,
            virtual_key=lease.key,
            proxy_url=request.proxy_url,
            model_alias=judge.model_alias,
            judge_attempt=judge_attempt,
            prior_feedback=prior_feedback,
            max_judge_retries=request.config.max_judge_retries,
            gate_results=list(gate_results),
            scoring_job_id=lease.scoring_job_id
            or f"{lease.epic_id}:{lease.node_id}:{lease.attempt}:score",
            invocation_id=lease.invocation_id,
            tested_revision=tested_revision,
            **({'complete_input': request.complete_input, 'target': request.graph.target_repo,
                'candidate_fingerprint': hashlib.sha256(diff_text.encode()).hexdigest(),
                'review_binding': complete_evidence.binding if complete_evidence else None,
                'complete_evidence': complete_evidence}
               if request.complete_input is not None else {}),
            key_alias=lease.key_alias,
            route=(
                effective_route(judge.route, judge.agent)
                if workflow.patched("judge-scoring-boundary")
                else "gateway"
            ),
            **({
                "backend": _subscription_scoring_backend(judge.agent),
                "reasoning_effort": judge.reasoning_effort,
                "timeout_s": judge.timeout_s,
            } if subscribed else {"timeout_s": gateway_timeout_s(judge.timeout_s)}),
            # The answer `_verify` got for this run, re-read rather than decided
            # again. A run without the hold passes an unavailable judge on its
            # gates, so there an unreadable one has to stay a FAIL (D-130).
            unreadable_is_unavailable=workflow.patched("judge-outage-holds-the-attempt"),
            max_output_tokens=judge.max_output_tokens,
        )
        if self._scoring_requirements is not None:
            route = (
                effective_route(judge.route, judge.agent)
                if workflow.patched("judge-scoring-boundary")
                else "gateway"
            )
            backend = (
                _subscription_scoring_backend(judge.agent)
                if subscribed
                else (JUDGE_SCORING_BACKEND if workflow.patched("judge-scoring-boundary") else "")
            )
            scoring_input = replace(
                scoring_input,
                target=request.graph.target_repo,
                candidate_fingerprint=hashlib.sha256(diff_text.encode("utf-8")).hexdigest(),
                scoring_requirements={
                    **self._scoring_requirements,
                    "candidate_fingerprint": hashlib.sha256(
                        diff_text.encode("utf-8")
                    ).hexdigest(),
                    "criteria_fingerprint": criteria.source_sha256,
                    "scoring_job_id": scoring_input.scoring_job_id,
                    "invocation_id": scoring_input.invocation_id,
                    "route": route,
                    "backend": backend,
                    "model_alias": judge.model_alias,
                    "reasoning_effort": judge.reasoning_effort,
                    "diff_bound": request.diff_refusal_bytes,
                },
            )
        try:
            if not subscribed:
                return await workflow.execute_activity(
                    run_judge, scoring_input, **_JUDGE,
                )

            scorer = workflow.start_activity(
                run_judge,
                scoring_input,
                start_to_close_timeout=timedelta(seconds=judge.timeout_s + 30),
                heartbeat_timeout=_SUBSCRIPTION_JUDGE_HEARTBEAT_TIMEOUT,
                cancellation_type=workflow.ActivityCancellationType.WAIT_CANCELLATION_COMPLETED,
                retry_policy=RetryPolicy(maximum_attempts=1),
            )
            await workflow.wait_condition(
                lambda: scorer.done() or self._kill_requested,
            )
            if self._kill_requested and not scorer.done():
                scorer.cancel()
                try:
                    await scorer
                except ActivityError:
                    pass
                return JudgeVerdict(
                    outcome=JudgeOutcome.UNAVAILABLE,
                    findings=[],
                    feedback="subscription scoring cancelled by epic stop",
                    judge_attempt=judge_attempt,
                    truncated_input=False,
                    model_alias=judge.model_alias,
                )
            return await scorer
        except ActivityError as exc:
            outage = exc.cause
            if not (
                isinstance(outage, ApplicationError) and outage.type == JUDGE_UNAVAILABLE
            ):
                raise
            return JudgeVerdict(
                outcome=JudgeOutcome.UNAVAILABLE,
                findings=[],
                # The library scrubbed this message before it was ever an error
                # (002 FR-009), and the row is the only place it is read: an
                # UNAVAILABLE behind green gates has no next attempt to tell.
                feedback=outage.message,
                judge_attempt=judge_attempt,
                truncated_input=False,
                model_alias=judge.model_alias,
                subscription_outage=SUBSCRIPTION_OUTAGE in outage.details,
                gateway_outage=not subscribed and not outage.non_retryable,
            )

    async def _escalate(
        self,
        graph: WorkGraph,
        node: WorkNode,
        results: Sequence[VerificationResult],
        config: VerificationConfig,
        *,
        retry_grants_work: bool,
        history_summary: str | None = None,
        default_choice: EscalationChoice | None = None,
        exhausted_bound: str | None = None,
    ) -> _Escalation | None:
        """Page a human, then wait exactly as long as waiting is worth (FR-008).

        An undelivered escalation applies the fail-safe default at once: waiting
        out an hour for a message nobody received delays the same kill and calls
        it patience (002 R11). A silence that runs out expires the row and takes
        the store's word for what happened — a press that beat the timer by a
        millisecond still decides the node (002 R12).

        041-US3: all of that is an `EscalationWorkflow` child's now, and this
        await parks no scheduler — `_run_node` is one task per node (FR-010).

        US2: a launch failure may pass a custom `history_summary` naming the fault,
        because there are no `VerificationResult`s to render.

        068-US2 (FR-006): `None` when the epic was stopped with the page still
        open — see `_page_the_operator`, which owns that wait now.

        079-US1 (FR-001): the offer is computed, not constant.
        `retry_grants_work` is the caller's answer to "will a press put this node
        back to work?" — the exhaustion path asks `grant_produces_work`, the
        launch-failure path answers False. Every offer keeps its ending choices
        (FR-003).

        095-US3 (FR-008): `exhausted_bound` is the ladder's own sentence naming
        which of its bounds ended the node, passed through untouched. A
        parameter for the same reason `retry_grants_work` is one — only the
        caller has the history and the config the answer is read from — and
        `None` on the launch-failure path, which has no exhausted ladder behind
        it and must not advertise one.
        """
        outcome = await self._page_the_operator(
            self._nodes[node.id],
            EscalationRequest(
                epic_id=graph.epic_id,
                node_id=node.id,
                # Every attempt, evidence and all (SC-005): the operator is being
                # asked to decide, and one summarized failure hides the shape the
                # decision turns on.
                history_summary=history_summary or render_history(results),
                choices=offered_choices(retry_grants_work=retry_grants_work),
                timeout_s=config.escalation_timeout_s,
                default_choice=default_choice,
                exhausted_bound=exhausted_bound,
            ),
            cause=(
                "ladder_exhausted"
                if exhausted_bound is not None
                else "agent_launch_failed"
            ),
        )
        if outcome is None:
            return None
        return _Escalation(
            escalation_id=outcome.escalation_id,
            delivered=outcome.delivered,
            resolution=outcome.resolution,
        )

    async def _page_the_operator(
        self, record: NodeRecord, request: EscalationRequest, *, cause: str,
        landing_of: WorkGraph | None = None,
    ) -> EscalationOutcome | None:
        """Raise one escalation child and wait for it — or for the epic's stop.

        068-US2 (FR-006). Both escalation paths used `execute_child_workflow`,
        which waits for the child and nothing else, so `ergane build kill` set a
        flag neither could read and an epic holding an unanswered page ignored
        the operator's stop for the whole of `escalation_timeout_s` — the hour
        that sent four sessions to `temporal workflow terminate`. The shape is
        the question park's: cancel the child so its timer dies with the epic
        and leave the row PENDING, because a stopped epic is neither a press nor
        a burn. `None` is that stop; the predicate is a pure `Task.done()` read
        beside a signal-set boolean, so it replays identically.

        079-US1 (FR-005) adds the second reason to raise nothing: a node whose
        operator already answered with something that ended it (on 2026-08-19
        three answered kills produced three fresh escalations for one node). It
        is here rather than at either call site so it holds for whatever raises
        the second page, including a path nobody has found yet.

        `landing_of` marks a page about a landing. Its pull request is read while
        the page is open, because a merge answers the question without anyone.
        """
        if self._kill_requested:
            # Already stopping: a page nobody will act on can only be answered
            # into the void.
            return None
        if record.ending_answer is not None:
            # Answered, and the answer ended the node. Reads to both callers the
            # way a stop does — the ladder ends the node KILLED, the landing
            # applies its fail-safe.
            return None
        # What a resolution coming back is checked against (FR-004): the record
        # of what this operator was actually shown.
        record.offered_choices = [str(choice) for choice in request.choices]
        # Workflow scope, so a replay mints the same correlation id.
        child = await workflow.start_child_workflow(
            EscalationWorkflow.run, request, id=child_correlation_id()
        )
        # What `epic_status` reports as `awaiting_operator`, and so what `reset`
        # reads to tell a waiting node from a working one.
        record.pending_escalation_id = child.id
        self._observe(
            "escalation", "started", node_id=request.node_id,
            attempt=record.attempt, phase="operator",
            detail=child.id,
            reason_class=cause,
        )
        try:
            if (
                landing_of is not None
                and record.landing is not None
                and record.landing.pr_number is not None
                and record.landing.state != LandingState.MERGED
                and workflow.patched("landing-page-reads-the-merge-v1")
            ):
                merged = await self._watch_for_merge(landing_of, record, child)
                if merged is not None:
                    child.cancel()
                    return await self._close_merged_page(
                        landing_of, record, request, child.id, merged, cause=cause
                    )
            else:
                await workflow.wait_condition(
                    lambda: child.done() or self._kill_requested
                )
            if not child.done():
                child.cancel()
                self._observe(
                    "escalation", "ended", node_id=request.node_id,
                    attempt=record.attempt, phase="operator", state="cancelled",
                    detail=child.id,
                    reason_class=cause,
                )
                return None
            outcome = await child
            self._observe(
                "escalation", "ended", node_id=request.node_id,
                attempt=record.attempt, phase="operator", state=outcome.resolution,
                detail=outcome.escalation_id,
                reason_class=cause,
            )
            return outcome
        finally:
            record.pending_escalation_id = None

    async def _watch_for_merge(
        self, graph: WorkGraph, record: NodeRecord,
        child: "workflow.ChildWorkflowHandle[Any, EscalationOutcome]",
    ) -> PrSnapshot | None:
        """Wait out a landing's page, reading the pull request on a slow beat.

        Returns the reading that shows a merge, or `None` once the page is
        answered or the epic is stopping: an answer in hand is applied, and
        whatever applies it reads the pull request once more itself.
        """
        beat = timedelta(seconds=max(self._landing_poll_interval_s, _PAGE_READ_INTERVAL_S))
        while True:
            try:
                await workflow.wait_condition(
                    lambda: child.done() or self._kill_requested, timeout=beat
                )
                return None
            except asyncio.TimeoutError:
                snapshot = await self._read_for_merge(graph, record)
            if child.done() or self._kill_requested:
                return None
            if snapshot is not None:
                return snapshot

    async def _close_merged_page(
        self, graph: WorkGraph, record: NodeRecord, request: EscalationRequest,
        escalation_id: str, snapshot: PrSnapshot, *, cause: str,
    ) -> EscalationOutcome:
        """Settle the merge that answered a page, and close the page's row.

        A press can reach the row a moment before the merge is read. What it
        says about the epic is still the operator's decision, so an ending
        choice that was offered is handed back; a `RETRY` has nothing left to
        retry and reads as no answer.

        From here on a failed activity stops nothing, a cancelled one included:
        the merge is a fact by now, and an epic kill does not undo it.
        """
        try:
            closed = await workflow.execute_activity(
                expire_escalation, ExpireEscalationInput(escalation_id=escalation_id), **_FAST
            )
            recorded = closed.final_state
        except ActivityError:
            recorded = None
        answered = (
            recorded in {str(choice) for choice in request.choices}
            and recorded != EscalationChoice.RETRY.value
        )
        self._observe(
            "escalation", "ended", node_id=request.node_id,
            attempt=record.attempt, phase="operator",
            state=recorded if answered else "merged",
            detail=escalation_id, reason_class=cause,
        )
        await self._settle_unridden_merge(graph, record, snapshot)
        _report_housekeeping(
            record, f"PR #{record.landing.pr_number} merged while its page was open"
        )
        return EscalationOutcome(
            escalation_id=escalation_id,
            outcome=ESCALATION_ANSWERED if answered else ESCALATION_EXPIRED,
            resolution=recorded if answered else ESCALATION_EXPIRED,
            identity="",
            delivered=True,
        )

    def _apply_ending_answer(self, record: NodeRecord, answer: str) -> tuple[bool, bool]:
        """Apply an operator's answer; return (refused, parked)."""
        if self._refuse_unoffered(record, answer):
            record.terminal_reason = _refusal_reason(record)
            return True, False
        record.escalations.append(answer)
        if answer != EscalationChoice.RETRY:
            record.ending_answer = answer
        if answer == EscalationChoice.PAUSE_EPIC:
            self._paused = True
            return False, True
        if answer == EscalationChoice.KILL_EPIC:
            self._kill_requested = True
        return False, False

    def _refuse_unoffered(self, record: NodeRecord, resolution: str) -> bool:
        """Refuse a resolution nobody offered, by name, and say that it was.

        079-US1 (FR-004). A resolution reaches a node from more places than its
        keyboard — the store's row arbitrates the press-versus-timer race, so a
        stale message naming a button this page never showed comes back as the
        answer, and applying one as the node's kill is indistinguishable
        afterwards from a real one. So it is refused: recorded by name, never
        appended to `escalations` (the ladder's input, meaning "the operator
        decided"), and carried to an operator by `_refusal_reason` through
        `terminal_reason`. Pure and total. `EXPIRED` is exempt (trap 4).
        """
        if not is_unoffered(resolution, record.offered_choices):
            return False
        record.refused_resolutions.append(resolution)
        return True

    async def _close_out(
        self,
        graph: WorkGraph,
        node: WorkNode,
        record: NodeRecord,
        termination: Termination,
        *,
        state: NodeState | None,
    ) -> None:
        """Salvage, sweep, then say what the node became (constitution VI).

        In that order on every path out — pass, gate failure, kill, and the
        `PAUSE_EPIC` park alike: the salvage commit carries the attempt number
        and the termination the adapter classified, so the branch alone accounts
        for how the node ended once `.factory/` is swept (SC-004). Removal takes
        the directory and never the record — the branch and its commits outlive
        it. The terminal state is decided by the caller, because only the caller
        knows whether a node that did not pass was abandoned or parked.

        A `state` of `None` is the PASS path: salvage still happens (the work's
        durable form precedes the push, constitution VI), but the worktree is
        *not* removed — the landing phase reads it and recovery needs it, so
        removal is deferred to the landing's terminal (plan.md § US1).
        """
        if state is not None:
            await self._collect_node_packet(graph, node.id, record, outcome=state.value.lower())
        await workflow.execute_activity(
            salvage_worktree,
            SalvageWorktreeInput(
                epic_id=graph.epic_id,
                node_id=node.id,
                termination=termination,
                attempt=record.attempt,
            ),
            **_GIT,
        )
        if state is None:
            # PASS path: salvage, defer removal. The caller sets the terminal
            # PASSED (the landing phase follows), so the single PASSED grant —
            # the one edge may open on (FR-003) — stays in `_run_node` under
            # `action == NextAction.PASSED`.
            return
        await self._tidy_up(graph, record, archive=False)
        record.state = state
        if state is not _PARKED:
            # Terminal (non-parked) path: archive the branch and clear the live
            # remote ref, so a later dispatch cannot collide with stale refs
            # (US2 FR-007).
            await self._archive_ended_node(graph, record)
            await self._finalize_node_packet(graph, node.id, record, outcome=state.value.lower() if state else "terminal")

    def _packet_id(self, epic_id: str, node_id: str, attempt: int, outcome: str) -> str:
        return self._packet_name(f"{epic_id}:{node_id}:{attempt}:{outcome}".replace(" ", "-"))

    def _packet_name(self, name: str) -> str:
        """`name`, told apart from the same packet of another dispatch of this epic.

        The journal never rewrites a completed packet row and does overwrite its
        evidence, so a name shared by two dispatches recorded the first one's
        packet and the second one's evidence under it. A run that began naming
        packets before this marker keeps the old name throughout: its finalize
        has to find what its collect stored.
        """
        if not workflow.patched(PACKET_NAMES_ITS_RUN):
            return name
        return f"{name}:{workflow.info().run_id}"

    async def _collect_node_packet(self, graph: WorkGraph, node_id: str, record: NodeRecord, *, outcome: str) -> None:
        if not self._packet_policy.enabled: return
        packet_id = self._packet_id(graph.epic_id, node_id, record.attempt, outcome)
        try: await workflow.execute_activity(collect_packet_evidence, CollectPacketEvidenceInput(
                packet_id=packet_id, evidence_id=packet_id, target=graph.target_repo, epic_id=graph.epic_id,
                node_id=node_id, attempt=record.attempt, outcome=outcome, outcome_reason=record.terminal_reason or "",
                worktree_path=record.prepared.path if record.prepared else "",
                max_evidence_bytes=self._packet_policy.max_evidence_bytes), **_FAST)
        except Exception as error: workflow.logger.warning("packet evidence collection for %s/%s failed: %s", graph.epic_id, node_id, error)

    async def _finalize_node_packet(self, graph: WorkGraph, node_id: str, record: NodeRecord, *, outcome: str) -> None:
        if not self._packet_policy.enabled: return
        packet_id = self._packet_id(graph.epic_id, node_id, record.attempt, outcome)
        try:
            published = await workflow.execute_activity(finalize_attempt_packet, FinalizeAttemptPacketInput(
                packet_id=packet_id, evidence_id=packet_id, target=graph.target_repo, epic_id=graph.epic_id,
                node_id=node_id, attempt=record.attempt, outcome=outcome, reason=record.terminal_reason or "",
                max_evidence_bytes=self._packet_policy.max_evidence_bytes),
                start_to_close_timeout=_PROXY["start_to_close_timeout"],
                retry_policy=RetryPolicy(maximum_attempts=self._packet_policy.max_attempts))
            self._packet_records[packet_id] = published.record.revision if published and published.record else ""
        except Exception as error:
            workflow.logger.warning("packet finalization for %s/%s failed: %s", graph.epic_id, node_id, error)

    # --- the landing phase (US1) -------------------------------------------

    async def _open_landing(
        self,
        graph: WorkGraph,
        request: EpicInput,
        node: WorkNode,
        record: NodeRecord,
        title: str,
        body_file: str,
    ) -> OpenLandingPrResult | None:
        """Push the node branch and open its PR, or page a human (100 FR-008).

        The one place either landing path pushes, because both of them do and the
        two used to say so in their own words. A ref conflict on the requeue is
        the same defect as one on the first landing — the branch is on origin
        either way — and 107 has already paid for the lesson that a fix applied
        to `_land` alone leaves the common case untouched.

        Forge failures share the landing's outage window, retrying this
        idempotent activity so an unacknowledged open reuses the branch's PR.
        `None` means the node has ended or parked and has nothing to enqueue.
        Push refusals keep their existing routes: a ref conflict pages at once;
        ownership and ordinary `PUSH_FAILED` failures are raised (FR-009).
        """
        grants = 0
        while True:
            try:
                opened = await workflow.execute_activity(
                    open_landing_pr,
                    OpenLandingPrInput(
                        epic_id=graph.epic_id,
                        node_id=node.id,
                        target_repo=graph.target_repo,
                        # No base: the activity resolves it from the target
                        # repository's own declaration (107 FR-006). The workflow
                        # cannot read a manifest (constitution IV), and the only
                        # branch fact it holds is `prepared.default_branch` — an
                        # observation of whatever an operator had checked out
                        # when the worktree was prepared, which is what killed
                        # three landings in eight days (D-051).
                        branch=record.branch,
                        title=title,
                        body_file=body_file,
                        # Clearing a stale ref, which is what a grant answers,
                        # closes the pull request on it. That is not a withdrawal.
                        earlier_pr=(
                            None if grants or record.landing is None
                            else record.landing.pr_number
                        ),
                    ),
                    **_GIT,
                )
                record.forge_unavailable_since = None
                record.forge_unavailable_reason = None
                if opened.ended is None:
                    return opened
                break
            except ActivityError as exc:
                if not _is_ref_conflict(exc):
                    cause = exc.cause
                    if isinstance(cause, ApplicationError) and cause.type in (
                        "LANDING_PUSH_REFUSED", "PUSH_FAILED",
                    ):
                        raise
                    # US1 may already have recorded the shared marker during
                    # an earlier failed read. Version US2's new commands too.
                    if not (
                        workflow.patched("forge-failure-is-unknown")
                        and workflow.patched("forge-open-enqueue-failure-is-unknown")
                    ):
                        raise
                    if not await self._handle_forge_unavailable(
                        graph, record, request.landing_config, _failure_detail(exc)
                    ):
                        return None
                    try:
                        await workflow.wait_condition(
                            lambda: self._kill_requested,
                            timeout=timedelta(seconds=request.landing_config.poll_interval_s),
                        )
                        return None
                    except asyncio.TimeoutError:
                        continue
                granted = await self._escalate_ref_conflict(
                    graph,
                    request,
                    node,
                    record,
                    exc,
                    retry_grants_work=grants < _REF_CONFLICT_GRANTS,
                )
                if not granted:
                    return None
                grants += 1
        await self._end_unoffered_landing(graph, node, record, opened.ended)
        return None

    async def _end_unoffered_landing(
        self, graph: WorkGraph, node: WorkNode, record: NodeRecord, ended: PrSnapshot
    ) -> None:
        """End a re-offer whose pull request was closed or merged during recovery.

        No ride was watching, so the open read it. A merge is this landing's. A
        close is an operator kill, as it is for a ride. No marker: a history from
        before the open could report this never holds an `ended`.
        """
        if ended.merged_at is not None:
            await self._settle_unridden_merge(graph, record, ended)
            return
        record.terminal_reason = (
            f"PR #{record.landing.pr_number} was closed without merging after its "
            "rejection, so this story was not offered again"
        )
        await self._end_landing(
            graph, node, record, EscalationChoice.KILL.value,
            unanswered=ObservedOutcome(
                at=_now(), outcome=QueueOutcome.DEQUEUED_BY_HUMAN, base_sha=ended.base_sha
            ),
        )

    async def _escalate_ref_conflict(
        self,
        graph: WorkGraph,
        request: EpicInput,
        node: WorkNode,
        record: NodeRecord,
        exc: ActivityError,
        *,
        retry_grants_work: bool,
    ) -> bool:
        """Page a human about a stale ref, then act on the answer (FR-008).

        The whole of what this story changes about a node's fate. Before it, a
        push git had already decided against was retried three times and then
        killed the node — a node that had passed its gates and its judge, whose
        work was committed, and whose PENDING dependents died with it. The state
        behind all that is one stale ref on origin, and clearing it is one
        command. So the node stops on a question instead of on a terminal.

        Escalating is not the same as not failing (plan trap 6). The activity
        really did fail, and `terminal_reason` says so *before* the page goes
        out: it is what `ergane build status` prints, and it is written here
        rather than only on the ending paths because a node parked on an open
        page has to be readable too. The reason is git's own — `_failure_detail`
        walks past the SDK's "Activity task failed" to the sentence the activity
        raised, which names the ref, quotes git's verdict, and carries the
        clearing command (`worktree._push_refusal`). A node that goes on to merge
        after the operator clears the ref keeps that line, and should: the
        conflict happened, and the landing that followed was hand-recovered.

        Returns True when the operator granted another push. Every other answer
        ends this node, and none of them ends the epic's other work: `KILL` is
        this node alone, `KILL_EPIC` is the epic by the operator's decision, and
        `PAUSE_EPIC` parks resumably (`_PARKED` is outside `_UNREACHABLE`, so a
        park locks nobody out — 079-US4 FR-013).
        """
        detail = _failure_detail(exc)
        record.terminal_reason = detail
        workflow.logger.error(
            "node %s could not push its branch: a stale ref on origin refused "
            "the push, so an operator is being asked rather than the node "
            "retried; %s",
            record.node_id,
            detail,
        )

        ref_facts = await workflow.execute_activity(
            ref_conflict_facts,
            RefConflictFactsInput(
                epic_id=graph.epic_id,
                node_id=record.node_id,
                target_repo=graph.target_repo,
            ),
            **_GIT,
        )

        while True:
            outcome = await self._page_the_operator(
                record,
                EscalationRequest(
                    epic_id=graph.epic_id,
                    node_id=record.node_id,
                    # The failure *is* the history here: there is no ladder of
                    # attempts to render, and the one thing the operator needs is
                    # the refusal with its remedy attached (US3-S3).
                    history_summary=detail,
                    choices=offered_choices(retry_grants_work=retry_grants_work),
                    timeout_s=request.config.escalation_timeout_s,
                    ref_conflict=ref_facts,
                ),
                cause="ref_conflict",
                landing_of=graph,
            )
            if outcome is None or not outcome.delivered:
                # Nobody was reached, or the epic stopped with the page open:
                # the fail-safe every escalation in this factory applies.
                resolution = EscalationChoice.KILL.value
                break
            resolution = outcome.resolution
            if not self._refuse_unoffered(record, resolution):
                break
            if len(record.refused_resolutions) >= _REFUSALS_BEFORE_FAILSAFE:
                # Asked often enough that asking again is its own failure
                # (079-US1 FR-004). The fail-safe applies, and the reason names
                # the refusals rather than claiming the operator killed it.
                record.terminal_reason = _refusal_reason(record)
                resolution = EscalationChoice.KILL.value
                break
            # A resolution nobody offered is not an answer, so nothing is
            # applied and the same question is put again.

        if resolution == EscalationChoice.RETRY.value:
            # Granted: the operator ran the command the page carried, and the
            # push is worth exactly one more try. `ending_answer` stays unset —
            # nothing has ended — so a later page on this node is still allowed.
            # A pull request that merged behind the page has nothing to push for.
            return not await self._merged_meanwhile(graph, record)

        record.ending_answer = resolution
        if resolution == EscalationChoice.KILL_EPIC.value:
            self._kill_requested = True
        if resolution == EscalationChoice.PAUSE_EPIC.value:
            self._paused = True
            self._epic_state = EpicState.PAUSED
        if await self._merged_meanwhile(graph, record, answer=resolution):
            return False
        await self._withdraw_ended_landing(graph, record)
        if resolution == EscalationChoice.PAUSE_EPIC.value:
            await self._close_out(
                graph, node, record, Termination.KILLED, state=_PARKED
            )
            # As in `_end_landing`: left REJECTED, a resume starts its recovery.
            if record.landing is not None and workflow.patched(
                _REFUSED_PUSH_PARK_ENDS_ITS_LANDING
            ):
                record.landing = replace(record.landing, state=LandingState.KILLED)
            record.state = _PARKED
            return False

        # KILL, KILL_EPIC, the hour of silence, and a page nobody received: all
        # end this node. Both callers salvaged just before the push, the first
        # landing in `_close_out` and the requeue in `_reenqueue`, so the branch
        # holds the work whatever the operator decides (constitution VI). US2 then
        # archives the branch and clears the live remote ref.
        await self._tidy_up(graph, record, packet_outcome="killed")
        if record.landing is not None:
            record.landing = replace(record.landing, state=LandingState.KILLED)
        record.state = NodeState.KILLED
        await self._finalize_node_packet(graph, record.node_id, record, outcome="killed")
        return False

    async def _land(
        self,
        graph: WorkGraph,
        request: EpicInput,
        resolved: ResolvedNode,
        record: NodeRecord,
        prepared: PreparedWorktree,
        result: VerificationResult,
    ) -> None:
        """Open a landing for a PASS node and start polling it (US1).

        Salvage already happened in `_close_out`. Here: render the PR body, push
        + open the PR, enqueue it, then start the background poll task that rides
        it to a terminal. The node advances PASSED → PR_OPEN → ENQUEUED as the
        landing does; `MERGED` is the verified node's terminal (FR-009). The main
        scheduler is not blocked: the poll runs on the queue's own beat while the
        epic goes on to other nodes (US1-S4).
        """
        node = resolved.node
        config = request.landing_config

        rendered = await workflow.execute_activity(
            prepare_landing_pr,
            PrepareLandingPrInput(
                epic_id=graph.epic_id,
                node_id=node.id,
                branch=record.branch,
                attempt=record.attempt,
                feature=graph.feature,
                requirement_keys=tuple(node.requirement_keys),
                result=result,
                story_title=node.story_key,
            ),
            **_FAST,
        )
        opened = await self._open_landing(
            graph, request, node, record, rendered.title, rendered.body_file
        )
        if opened is None:
            # 100 FR-008: git refused the push over a stale ref, an operator was
            # asked, and their answer ended (or parked) the node. There is no PR
            # to enqueue and no poller to start; the record already says what
            # happened and why.
            return
        landing = Landing(
            node_id=node.id,
            branch=record.branch,
            pr_number=opened.number,
            pr_url=opened.url,
            free_rebases=record.carried_free_rebases,
        )
        record.landing = landing
        record.state = NodeState.PR_OPEN
        self._observe(
            "landing", "pr_opened", node_id=node.id, attempt=record.attempt,
            phase="landing", state=record.state.value,
            detail=f"PR #{opened.number}",
        )
        # 069-US1: the verdict this landing was opened on, kept so a rebase that
        # spends no attempt can still re-render the body the node already earned.
        record.last_result = result
        record.tree_in_recovery = False

        enqueued = await workflow.execute_activity(
            enqueue_landing,
            EnqueueLandingInput(
                pr_number=opened.number,
                merge_method=config.merge_method,
                target_repo=graph.target_repo,
                pushed_sha=opened.pushed_sha,
            ),
            **_FAST,
        )
        if enqueued.rejected:
            if not (
                workflow.patched("forge-failure-is-unknown")
                and workflow.patched("forge-open-enqueue-failure-is-unknown")
            ):
                # Retained histories used to treat a refused request as a
                # dequeue. New requests are ambiguous until the PR is read.
                record.landing = replace(
                    landing,
                    outcomes=(
                        ObservedOutcome(at=_now(), outcome=QueueOutcome.DEQUEUED_BY_HUMAN),
                    ),
                    state=LandingState.KILLED,
                )
                record.state = NodeState.KILLED
                return
            if not await self._handle_forge_unavailable(
                graph, record, config, enqueued.reason
            ):
                return

        record.landing = replace(
            landing,
            enqueued_at=_now(),
            enqueue_unconfirmed=enqueued.rejected,
            enqueued_tip=opened.pushed_sha,
            # 069-US1: the base half of what the queue is about to test. The tip
            # says which tree; this says which world it was built for.
            enqueued_base=prepared.base_ref,
            state=LandingState.ENQUEUED,
        )
        record.state = NodeState.ENQUEUED
        self._observe(
            "landing", "queue_entered", node_id=node.id, attempt=record.attempt,
            phase="queue", state=record.state.value,
            detail=f"PR #{opened.number}",
        )
        self._landing_queue_states.pop(node.id, None)
        self._landing_tasks[node.id] = asyncio.ensure_future(
            self._ride_landing(graph, record, config)
        )

    async def _ride_landing(
        self,
        graph: WorkGraph,
        record: NodeRecord,
        config: LandingConfig,
    ) -> None:
        """Ride one landing, and say so if the ride stops (078-US3, FR-008/009).

        The observing half of the background poller, and the whole of what this
        story changes. `_poll_landing` is *spawned* rather than awaited — an
        epic must go on running its other nodes while a pull request sits in the
        queue (US3-S5) — and until this wrapper existed nobody read the task's
        exception. A `poll_landing` that raised left a dead task, a node
        reporting `ENQUEUED` forever, and an epic parked on a landing nothing
        was driving. The concurrency was never the defect; the silence was, so
        the fix observes the failure and keeps the task.

        `except Exception` is deliberate, and draws the same line
        `_reap_finished` draws: `asyncio.CancelledError` derives from
        `BaseException`, so the kill path's `task.cancel()` passes straight
        through and a cancelled poller is never recorded as a stopped one
        (US3-S4).

        That holds only while the ride is waiting on a timer or a page. Inside an
        activity the same cancel comes back as that activity's `ActivityError`,
        which is an `Exception`. Recording it as a crash marked the landing
        KILLED, and `_kill_landings`, still busy with an earlier landing, then
        passed over a pull request nobody had withdrawn. So a cancelled activity
        under a kill leaves the landing open for the kill to end.
        """
        try:
            await self._poll_landing(graph, record, config)
        except Exception as exc:
            if (
                self._kill_requested
                and is_cancelled_exception(exc)
                and workflow.patched("a-cancelled-ride-is-not-a-stopped-one-v1")
            ):
                return
            workflow.logger.exception(
                "landing poll for node %s stopped; nothing is watching its "
                "pull request",
                record.node_id,
            )
            self._stop_landing(record, exc)

    def _stop_landing(self, record: NodeRecord, exc: Exception) -> None:
        """Record a landing that no longer has a poller behind it (FR-008/009).

        A node already recorded MERGED keeps its landing, state and reason:
        anything that stops the ride afterwards is housekeeping, never a
        reversal of the confirmed merge.

        For a node not yet MERGED, two facts matter. The state stops implying that
        something is still asking the queue about this pull request, and the
        reason the asking stopped is written where `ergane build status` prints
        it. The landing is terminal for the same reason the dequeue and stall
        paths are: the epic is no longer driving it, so parking the main loop on
        it would only reproduce the hang this story exists to end. The branch
        outlives the kill, exactly as it does on every other landing-KILLED
        route — the pull request may still merge on the forge, and nothing here
        withdraws it.

        What reaches here has already spent the activity's retry budget
        (`_FAST`'s `_RETRIES`) or was declared non-retryable at the source, so
        one slow forge call is not a stopped poller (FR-010): a transient
        failure is retried inside the activity and never becomes an exception
        this method sees.
        """
        if record.state == NodeState.MERGED:
            _report_housekeeping(
                record, f"landing ride stopped after merge: {_failure_detail(exc)}"
            )
            return
        landing = record.landing
        pr = "?" if landing is None or landing.pr_number is None else landing.pr_number
        stopped = f"landing poll stopped for PR #{pr}: {_failure_detail(exc)}"
        record.terminal_reason = (
            f"{record.terminal_reason}; {stopped}"
            if landing is not None
            and landing.rejection_cause == RejectionCause.CHECK_EXECUTION
            and record.terminal_reason
            else stopped
        )
        record.state = NodeState.KILLED
        if landing is not None:
            record.landing = replace(landing, state=LandingState.KILLED)
            self._observe(
                "landing", "queue_exited", node_id=record.node_id,
                attempt=record.attempt, phase="queue", state="KILLED",
                detail="landing poll stopped",
            )

    async def _handle_forge_unavailable(
        self, graph: WorkGraph, record: NodeRecord, config: LandingConfig, reason: str
    ) -> bool:
        """Keep one continuous outage window across failed landing calls."""
        if record.forge_unavailable_since is None:
            record.forge_unavailable_since = _now()
        record.forge_unavailable_reason = reason
        elapsed = (workflow.now() - datetime.fromisoformat(
            record.forge_unavailable_since.replace("Z", "+00:00")
        )).total_seconds()
        if elapsed >= config.forge_unavailable_after_s:
            return await self._page_forge_unavailable(graph, record)
        return True

    async def _page_stalled(
        self, graph: WorkGraph, record: NodeRecord, snapshot: PrSnapshot
    ) -> bool:
        """Ask about a landing that outwaited its window; True keeps it riding.

        SC-002: a stall is worth escalating. Nothing here says the work is bad:
        it passed, it was offered, and the forge has not answered. A pull request
        that is neither queued nor ready is one the poll cannot explain, so the
        page also asks the forge for a run that failed without reporting a check.
        """
        landing = record.landing
        evidence: tuple[CheckFailure, ...] = ()
        if (
            snapshot.in_merge_queue is not True
            and snapshot.merge_state_status != "CLEAN"
            and landing.enqueued_tip is not None
        ):
            try:
                evidence = await workflow.execute_activity(
                    fetch_check_failure,
                    FetchCheckFailureInput(
                        epic_id=graph.epic_id,
                        node_id=record.node_id,
                        pr_number=landing.pr_number,
                        check_names=(),
                        target_repo=graph.target_repo,
                        head_revision=landing.enqueued_tip,
                    ),
                    **_FAST,
                )
            except ActivityError as exc:
                if is_cancelled_exception(exc):
                    raise
                evidence = (
                    CheckFailure("workflow runs", "", "",
                                 f"could not be read: {_failure_detail(exc)}"),
                )
        return await self._page_forge_unavailable(
            graph, record,
            summary=_stall_summary(landing, snapshot, evidence),
            cause="landing_stalled",
            unanswered=ObservedOutcome(
                at=_now(), outcome=QueueOutcome.STALLED, base_sha=snapshot.base_sha
            ),
        )

    async def _page_forge_unavailable(
        self, graph: WorkGraph, record: NodeRecord, *, summary: str | None = None,
        cause: str = "forge_unavailable", unanswered: ObservedOutcome | None = None,
    ) -> bool:
        """Page once per outage bound; RETRY keeps the same landing riding.

        Shared with the open/enqueue seams: a landing need not exist yet.
        Only ending choices tear down work; no recovery budget is spent.
        `unanswered` is what the landing's history keeps if the answer ends it.
        """
        detail = summary
        if detail is None:
            elapsed = (workflow.now() - datetime.fromisoformat(
                record.forge_unavailable_since.replace("Z", "+00:00")
            )).total_seconds()
            subject = (
                f"PR #{record.landing.pr_number}"
                if record.landing is not None
                else f"node {record.node_id} (pull request not yet confirmed)"
            )
            detail = (
                f"forge unavailable for {subject} for {int(elapsed)}s "
                f"since {record.forge_unavailable_since}: "
                f"{record.forge_unavailable_reason}"
            )
        # As with the ref-conflict page, status must explain a pending page,
        # and a later merge retains the operator's recovery history.
        record.terminal_reason = detail
        while True:
            outcome = await self._page_the_operator(
                record,
                EscalationRequest(
                    epic_id=graph.epic_id,
                    node_id=record.node_id,
                    history_summary=detail,
                    choices=offered_choices(retry_grants_work=True),
                    timeout_s=self._escalation_timeout_s,
                ),
                cause=cause,
                landing_of=graph,
            )
            if outcome is None or not outcome.delivered:
                resolution = EscalationChoice.KILL.value
                break
            resolution = outcome.resolution
            if not self._refuse_unoffered(record, resolution):
                break
            if len(record.refused_resolutions) >= _REFUSALS_BEFORE_FAILSAFE:
                record.terminal_reason = _refusal_reason(record)
                resolution = EscalationChoice.KILL.value
                break
        if resolution == EscalationChoice.RETRY.value:
            if summary is None:
                record.forge_unavailable_since = _now()
            return True
        node = next(node for node in graph.nodes if node.id == record.node_id)
        # A ride is cancelled by _kill_landings as soon as this flag is set.
        # Finish its teardown before asking the scheduler to kill the epic.
        await self._end_landing(
            graph, node, record, resolution, from_ride=True, unanswered=unanswered
        )
        if resolution == EscalationChoice.KILL_EPIC.value:
            self._kill_requested = True
        return False

    async def _poll_landing(
        self,
        graph: WorkGraph,
        record: NodeRecord,
        config: LandingConfig,
    ) -> None:
        """Ride one landing to a terminal, on the queue's own beat (US1, FR-004).

        A background task started when the landing enqueues. It polls the PR,
        classifies what the queue says, and advances the landing — a pending
        answer is a read with no consequence (D-021), and a terminal answer ends
        it. `MERGED` is the reconciled success (a late or manual merge included);
        recovery-eligible rejections park the landing for US2; an operator
        dequeue or stall ends it as a killed landing. The worktree, deferred at
        PASS, is removed only once the landing is terminal.
        """
        node_id = record.node_id
        while True:
            if self._kill_requested:
                return
            try:
                await workflow.wait_condition(
                    lambda: self._kill_requested,
                    timeout=timedelta(seconds=config.poll_interval_s),
                )
                if self._kill_requested:
                    return
            except asyncio.TimeoutError:
                pass

            try:
                snapshot = await workflow.execute_activity(
                    poll_landing,
                    PollLandingInput(
                        pr_number=record.landing.pr_number,
                        target_repo=graph.target_repo,
                    ),
                    **_FAST,
                )
            except ActivityError as exc:
                # Only a failed forge observation is unknown. Classification,
                # cleanup and cancellation retain their existing paths. Older
                # histories ended the ride here and must emit no new commands.
                if not workflow.patched("forge-failure-is-unknown"):
                    raise
                if not await self._handle_forge_unavailable(
                    graph, record, config, _failure_detail(exc)
                ):
                    return
                continue
            if not record.landing.enqueue_unconfirmed:
                record.forge_unavailable_since = None
                record.forge_unavailable_reason = None
            # D-128: while the PR is queued, a red check on the PR itself is the
            # queue's to judge. The marker is read only for that shape, so no
            # other landing's history gains a command.
            queued_red = snapshot.in_merge_queue is True and bool(
                snapshot.failing_required_checks or snapshot.required_check_failures
            )
            outcome = classify(
                snapshot,
                record.landing,
                config,
                now=snapshot.observed_at,
                queue_decides=queued_red
                and workflow.patched("queued-checks-defer-to-the-queue-v1"),
            )
            # Record the observation before any page or recovery await. A
            # successful resend below replaces a removal with the new arm.
            if snapshot.in_merge_queue is True:
                queue_state = snapshot.queue_entry_state
            elif snapshot.auto_merge_requested:
                queue_state = "armed"
            elif outcome is not None and not isinstance(outcome, QueueOutcome):
                reason = outcome.detail.removeprefix("queue removed this PR: ")
                queue_state = f"removed ({reason})"
            else:
                queue_state = None
            self._landing_queue_states[node_id] = queue_state
            queue_detail = ""
            if outcome is not None and not isinstance(outcome, QueueOutcome):
                if workflow.patched("queue-ejection-is-noticed"):
                    decision = outcome
                    queue_detail = decision.detail
                    outcome = decision.outcome
                    if decision.needs_rearm:
                        # A request the forge refused after the factory withdrew
                        # its own is not a queue that removed the pull request
                        # twice. It is sent again within the outage window.
                        repeats = record.landing.rearmed_once and not (
                            record.landing.enqueue_unconfirmed
                            and not decision.needs_page
                            and workflow.patched("unconfirmed-rearm-is-resent-v1")
                        )
                        if decision.needs_page or repeats:
                            if not await self._page_forge_unavailable(
                                graph, record, summary=queue_detail
                            ):
                                return
                        record.landing = replace(
                            record.landing, enqueue_unconfirmed=True, rearmed_once=True
                        )
                        # Reach 256's single enqueue resend below. RETRY grants
                        # the same request without spending a recovery cycle.
                        outcome = None
                else:
                    # Histories predating 258 waited on this shape. Reclassify
                    # without queue facts to retain that exact timer/command path.
                    outcome = classify(
                        replace(snapshot, in_merge_queue=None), record.landing,
                        config, now=snapshot.observed_at,
                    )
            if outcome == QueueOutcome.STALLED and workflow.patched(
                "stalled-landing-pages-v1"
            ):
                # Neither answer below appends an outcome while the ride goes on:
                # `classify` reads a last STALLED as "already escalated".
                if _armed_but_never_queued(snapshot, record.landing):
                    # The forge holds the request and is not acting on it. Take it
                    # back and make it again, once, through 256's resend below.
                    withdrawal = await self._ask_to_withdraw(
                        graph, record, unless_queued=True
                    )
                    if withdrawal.still_queued:
                        # The forge did act, after the poll read it. The PR keeps
                        # its place, and the queue gets a window of its own.
                        record.landing = replace(record.landing, stall_since=_now())
                        continue
                    record.landing = replace(
                        record.landing, enqueue_unconfirmed=True, rearmed_once=True,
                        enqueued_at=_now(), stall_since=None,
                    )
                    outcome = None
                elif await self._page_stalled(graph, record, snapshot):
                    # The window restarts and `enqueued_at` stays, because nothing
                    # was requested again: a removal from the queue while the page
                    # was open is still this request's, and the next poll reads it.
                    record.landing = replace(record.landing, stall_since=_now())
                    continue
                else:
                    if record.landing.state != LandingState.MERGED:
                        self._observe(
                            "landing", "queue_exited", node_id=node_id,
                            attempt=record.attempt, phase="queue",
                            state=record.landing.state.value, detail=outcome.value,
                        )
                    return
            if outcome is None:
                if record.landing.enqueue_unconfirmed:
                    # A refused request may have succeeded remotely. Only a
                    # fresh, nonterminal read permits another enqueue request.
                    enqueued = await workflow.execute_activity(
                        enqueue_landing,
                        EnqueueLandingInput(
                            pr_number=record.landing.pr_number,
                            merge_method=config.merge_method,
                            target_repo=graph.target_repo,
                            pushed_sha=record.landing.enqueued_tip,
                        ),
                        **_FAST,
                    )
                    if enqueued.rejected:
                        if not await self._handle_forge_unavailable(
                            graph, record, config, enqueued.reason
                        ):
                            return
                    else:
                        record.landing = replace(record.landing, enqueue_unconfirmed=False)
                        self._landing_queue_states[node_id] = "armed"
                        record.forge_unavailable_since = None
                        record.forge_unavailable_reason = None
                continue

            record.forge_unavailable_since = None
            record.forge_unavailable_reason = None
            failing_checks = (
                snapshot.failing_required_checks
                if outcome == QueueOutcome.CHECKS_FAILED or snapshot.required_check_failures
                else ()
            )
            record.landing = replace(
                record.landing,
                enqueue_unconfirmed=False,
                outcomes=record.landing.outcomes
                + (ObservedOutcome(
                    at=_now(), outcome=outcome, failing_checks=failing_checks,
                    required_check_failures=snapshot.required_check_failures,
                    in_conflict=snapshot.in_conflict, base_sha=snapshot.base_sha,
                    detail=queue_detail,
                ),),
            )
            if outcome == QueueOutcome.MERGED:
                await self._settle_merged(graph, record, snapshot)
                return
            if outcome in _RECOVERY_OUTCOMES:
                # Recovery-eligible (CHECKS_FAILED, CONFLICT): the landing is
                # rejected but not finished — US2's bounded recovery cycle owns
                # what happens next. Not terminal, so the epic parks on it.
                #
                # 069-US1: and *why* it was rejected is decided here, at the one
                # moment the snapshot exists. The recovery runs later, against a
                # world that may have moved again; re-deriving the cause then
                # would answer a question about a different moment.
                record.landing = replace(
                    record.landing,
                    rejection_cause=rejection_cause(
                        record.landing.outcomes[-1],
                        enqueued_base=record.landing.enqueued_base,
                        observed_base=snapshot.base_sha,
                    ),
                )
                if record.landing.rejection_cause == RejectionCause.CHECK_EXECUTION:
                    # Keep ENQUEUED during cleanup: exposing REJECTED across an
                    # activity await lets the scheduler start recovery while
                    # this poller is terminating the landing. Old snapshots keep
                    # their exact recovery path. Execution failure ends this
                    # landing before the scheduler can select code recovery,
                    # debugger promotion, free rebase or unchanged requeue.
                    record.terminal_reason = "required check execution failed: " + ", ".join(
                        f"{failure.name}={failure.conclusion}"
                        for failure in snapshot.required_check_failures
                    )
                    await self._withdraw_ended_landing(graph, record)
                    await self._tidy_up(graph, record, packet_outcome="killed")
                    record.landing = replace(record.landing, state=LandingState.KILLED)
                    record.state = NodeState.KILLED
                    self._observe(
                        "landing", "queue_exited", node_id=node_id,
                        attempt=record.attempt, phase="queue", state="KILLED",
                        detail=record.terminal_reason,
                    )
                    await self._finalize_node_packet(graph, node_id, record, outcome="killed")
                    return
                record.landing = replace(record.landing, state=LandingState.REJECTED)
                self._observe(
                    "landing", "queue_exited", node_id=node_id,
                    attempt=record.attempt, phase="queue", state="REJECTED",
                    detail=outcome.value,
                )
                return
            # DEQUEUED_BY_HUMAN is the operator's own act on the forge, so it is
            # terminal and asks nothing. (STALLED reaches here only in a history
            # older than its page.) Node ends killed, branch preserved. US2 archives
            # the branch and clears the live remote ref before marking it killed.
            await self._tidy_up(graph, record, packet_outcome="killed")
            record.landing = replace(record.landing, state=LandingState.KILLED)
            record.state = NodeState.KILLED
            self._observe(
                "landing", "queue_exited", node_id=node_id,
                attempt=record.attempt, phase="queue", state="KILLED",
                detail=outcome.value,
            )
            await self._finalize_node_packet(graph, node_id, record, outcome="killed")
            return

    async def _settle_merged(
        self, graph: WorkGraph, record: NodeRecord, snapshot: PrSnapshot,
        *, keep_tree: str | None = None, packet_first: bool = False,
    ) -> None:
        """Record a landing the forge reports merged, whoever read it.

        `keep_tree` says why the worktree must stay: it may hold work that is on
        no branch, and a merge does not make that work disposable.

        `packet_first` publishes the packet before the merge shows. A caller
        settling an answered page needs it: MERGED releases the stories behind
        this one, and the answer may be about to stop the epic. A ride that read
        the merge itself has no answer to apply, and keeps its recorded order.
        """
        node_id = record.node_id
        # The removal attempt precedes the terminal state, so the main
        # loop cannot complete while cleanup is running. Exhausted
        # removal retries leave housekeeping to report, but a confirmed
        # merge still ends MERGED (255-US1, FR-001/002).
        cleanup_detail = None
        if keep_tree is None:
            try:
                await self._remove_worktree(graph, node_id, packet_outcome="merged")
            except ActivityError as exc:
                if not workflow.patched("merged-survives-cleanup"):
                    raise
                cleanup_detail = _failure_detail(exc)
        else:
            await self._collect_node_packet(graph, node_id, record, outcome="merged")
        if packet_first:
            await self._finalize_node_packet(graph, node_id, record, outcome="merged")
        record.landing = replace(
            record.landing,
            state=LandingState.MERGED,
            merge_commit_sha=snapshot.merge_commit_sha,
            merged_at=snapshot.merged_at,
        )
        record.state = NodeState.MERGED
        self._observe(
            "landing", "queue_exited", node_id=node_id,
            attempt=record.attempt, phase="queue", state="MERGED",
        )
        self._observe(
            "landing", "merged", node_id=node_id,
            attempt=record.attempt, phase="landing", state="MERGED",
        )
        if not packet_first:
            await self._finalize_node_packet(graph, node_id, record, outcome="merged")
        if cleanup_detail is not None:
            _report_housekeeping(
                record, f"worktree cleanup after merge failed: {cleanup_detail}"
            )
        if keep_tree is not None:
            path = record.prepared.path if record.prepared is not None else "unknown"
            _report_housekeeping(record, f"worktree {path} left as it is: {keep_tree}")

    async def _read_for_merge(
        self, graph: WorkGraph, record: NodeRecord
    ) -> PrSnapshot | None:
        """One read of a landing nobody is riding; a snapshot only if it merged.

        A forge that does not answer is unknown, never a verdict (D-074), and a
        closed or red pull request is not news to a landing already rejected.
        """
        try:
            snapshot = await workflow.execute_activity(
                poll_landing,
                PollLandingInput(
                    pr_number=record.landing.pr_number, target_repo=graph.target_repo
                ),
                **_FAST,
            )
        except ActivityError as exc:
            if is_cancelled_exception(exc):
                raise
            return None
        return snapshot if snapshot.merged_at is not None else None

    async def _settle_unridden_merge(
        self, graph: WorkGraph, record: NodeRecord, snapshot: PrSnapshot,
        *, keep_tree: str | None = None,
    ) -> None:
        """Settle a merge that no ride was watching for.

        The pull request can have been offered before a recovery changed the
        tree. What merged is the offer, so later work is committed to the node's
        branch before its worktree goes (constitution VI), and the removal then
        archives that branch.
        """
        offered = record.last_result
        if keep_tree is None and offered is not None and record.attempt > offered.attempt:
            try:
                await workflow.execute_activity(
                    salvage_worktree,
                    SalvageWorktreeInput(
                        epic_id=graph.epic_id,
                        node_id=record.node_id,
                        termination=Termination.COMPLETED,
                        attempt=record.attempt,
                    ),
                    **_GIT,
                )
                _report_housekeeping(
                    record,
                    f"PR #{record.landing.pr_number} merged as attempt {offered.attempt} "
                    f"left it; later work is in the target clone, archived under "
                    f"archive/{record.branch}/",
                )
            except ActivityError as exc:
                keep_tree = f"later work could not be committed: {_failure_detail(exc)}"
        record.forge_unavailable_since = None
        record.forge_unavailable_reason = None
        self._landing_queue_states[record.node_id] = None
        record.landing = replace(
            record.landing,
            enqueue_unconfirmed=False,
            outcomes=record.landing.outcomes
            + (ObservedOutcome(
                at=_now(), outcome=QueueOutcome.MERGED, base_sha=snapshot.base_sha,
            ),),
        )
        await self._settle_merged(
            graph, record, snapshot, keep_tree=keep_tree, packet_first=True
        )

    async def _merged_meanwhile(
        self, graph: WorkGraph, record: NodeRecord,
        *, answer: str | None = None, keep_tree: str | None = None,
    ) -> bool:
        """Whether this landing has merged since it was last read; settle it if so.

        A ride stops when the queue rejects its pull request, but the forge can
        still merge it: by hand, or because the red check was not required. So
        the pull request is read again wherever the factory is about to act on
        the old reading. `answer` is what an operator, or silence, decided; a
        merge outranks what it says about the node, and the record says so.
        """
        landing = record.landing
        if landing is None or landing.pr_number is None:
            return False
        if landing.state == LandingState.MERGED:
            if answer == ESCALATION_EXPIRED:
                # The page itself read the merge, and said so when it closed.
                return True
        else:
            if not workflow.patched("landing-page-reads-the-merge-v1"):
                return False
            snapshot = await self._read_for_merge(graph, record)
            if snapshot is None:
                return False
            await self._settle_unridden_merge(graph, record, snapshot, keep_tree=keep_tree)
        if answer is not None:
            _report_housekeeping(
                record,
                f"PR #{landing.pr_number} had already merged when {answer} was applied, "
                "so this story stays landed",
            )
        return True

    async def _remove_worktree(self, graph: WorkGraph, node_id: str, *, packet_outcome: str | None = None) -> None:
        """The worktree removal deferred to landing-terminal time (plan.md § US1).

        A merged node's branch goes with it. The killed paths clear theirs with
        an activity of their own; asking for it here leaves the commands a
        running history replays as they were.
        """
        if packet_outcome is not None:
            await self._collect_node_packet(graph, node_id, self._nodes[node_id], outcome=packet_outcome)
        await workflow.execute_activity(
            remove_worktree,
            RemoveWorktreeInput(
                epic_id=graph.epic_id,
                node_id=node_id,
                target_repo=graph.target_repo,
                retire_branch=packet_outcome == "merged",
            ),
            **_GIT,
        )

    async def _tidy_up(
        self,
        graph: WorkGraph,
        record: NodeRecord,
        *,
        packet_outcome: str | None = None,
        archive: bool = True,
    ) -> None:
        """Clear what an ending left behind, without letting that change the ending.

        `archive=False` keeps the branch under its own name. Either way the removal
        commits what the tree holds first, which is the only commit a recovery that
        failed or was stopped ever gets (constitution VI). The archive is asked for
        after a failed removal too, because a directory that is not the node's
        worktree stops the removal and not the archive.
        """
        # A killed landing was contained first, under a marker of its own that some
        # histories hold. It keeps that marker, so those histories still replay.
        patch = (
            KILLED_LANDING_SURVIVES_CLEANUP
            if packet_outcome == "killed"
            else CLEANUP_KEEPS_THE_TERMINAL
        )
        await self._contained(
            record,
            "worktree removal",
            self._remove_worktree(graph, record.node_id, packet_outcome=packet_outcome),
            patch=patch,
        )
        if archive:
            await self._archive_ended_node(graph, record, patch=patch)

    async def _archive_ended_node(
        self, graph: WorkGraph, record: NodeRecord, *, patch: str = CLEANUP_KEEPS_THE_TERMINAL
    ) -> None:
        """Archive the branch of a node that will not run again in this epic.

        It counts as put away only once the archive has answered or been reported.
        A kill can cancel a landing in the middle of this, and its sweep then has
        to do the archive again.
        """
        await self._contained(
            record,
            "branch archive",
            self._archive_and_clear_remote_branch(graph, record),
            patch=patch,
        )
        self._put_away.add(record.node_id)

    async def _contained(
        self, record: NodeRecord, step: str, work: Awaitable[Any], *, patch: str
    ) -> None:
        """Await one cleanup step, and report its failure instead of raising it.

        Only for a node whose ending is decided, and a step that cannot lose its
        work: a removal or an archive, which delete nothing they have not
        committed. A busy tree or an unreachable remote is news about the host, and
        it used to replace the ending and its reason, or leave a landing REJECTED
        behind a page already answered, which starts its recovery over. Salvage
        itself is never contained. A cancellation is not a failure to report, so it
        is raised: a ride that is cancelled is being ended by `_kill_landings`.
        """
        try:
            await work
        except ActivityError as exc:
            if is_cancelled_exception(exc) or not workflow.patched(patch):
                raise
            _report_housekeeping(record, f"{step} failed: {_failure_detail(exc)}")

    async def _archive_and_clear_remote_branch(
        self, graph: WorkGraph, record: NodeRecord
    ) -> list[str]:
        """Archive the node's branch and clear its live remote ref (US2 FR-007).

        Terminal (non-parked, non-merged) paths call this. It commits what is
        still in the tree before it removes the tree, which is what 272-US4 and a
        landing's ending call it for. Report lines live on the record so the
        operator can see why a ref was kept — beside the cause in
        `terminal_reason`, never over it (127-US1 FR-002): a report is what the
        factory tidied up after the ending, not why the node ended. 272-US4 reads
        a failure here as "the work may not be saved", so only an ending contains
        one (`_contained`).
        """
        report = await workflow.execute_activity(
            archive_and_clear_remote_branch,
            ArchiveAndClearRemoteBranchInput(
                epic_id=graph.epic_id,
                node_id=record.node_id,
                target_repo=graph.target_repo,
            ),
            **_GIT,
        )
        if report:
            _report_housekeeping(record, "; ".join(report))
        return report

    # --- the landing-recovery routing (US2, FR-005/006/007/008) ---------------

    def _may_rerun(
        self, record: NodeRecord, landing: Landing, config: LandingConfig, *, granted: bool
    ) -> bool:
        """272-US4: consult the replay marker only at an available trigger."""
        return (
            not granted
            and record.reruns < 1
            and landing.free_rebases < config.max_free_rebases
            and workflow.patched("collision-rerun-v1")
        )

    async def _rerun(
        self,
        resolved: ResolvedNode,
        request: EpicInput,
        sources: PromptSources,
        judge: ResolvedPersona,
        record: NodeRecord,
        landing: Landing,
        *,
        conflicted_files: tuple[str, ...] = (),
    ) -> None:
        """272-US4: set aside one collision and start this node's ladder afresh.

        Constitution VI holds because the archive commits the worktree before
        anything is removed. A refused archive leaves both the branch and the
        tree alone on close-out, since neither may be assumed safely committed.
        A failed discard stays on its own ending-only page until it is settled.
        """
        graph = request.graph
        archive_error: str | None = None
        failure: str | None = None
        try:
            report = await self._archive_and_clear_remote_branch(graph, record)
        except ActivityError as exc:
            archive_error = _failure_detail(exc)
            failure = f"the archive failed: {archive_error!r}"
        else:
            if not any(line.startswith("deleted ") for line in report):
                failure = f"the remote head was not retired: {report!r}"

        if failure is None:
            try:
                prepared = await workflow.execute_activity(
                    prepare_worktree,
                    PrepareWorktreeInput(
                        epic_id=graph.epic_id,
                        node_id=record.node_id,
                        target_repo=graph.target_repo,
                        standards=sources.standards,
                    ),
                    **_GIT,
                )
            except ActivityError as exc:
                failure = f"the fresh worktree failed: {_failure_detail(exc)!r}"
            else:
                try:
                    await workflow.execute_activity(
                        prove_spec_revision,
                        ProveSpecRevisionInput(
                            criteria=record.criteria,
                            prepared=prepared,
                            target_repo=graph.target_repo,
                        ),
                        **_GIT,
                    )
                except ActivityError as exc:
                    failure = f"the spec revision failed: {_failure_detail(exc)!r}"

        if failure is not None:
            while True:
                answer = await self._escalate_landing(
                    graph, request, record,
                    retry_grants_work=False,
                    choices=[EscalationChoice.KILL, EscalationChoice.KILL_EPIC],
                    cause="landing_rerun_discard_failed",
                    exhausted_bound=failure,
                )
                if self._refuse_unoffered(record, answer):
                    if len(record.refused_resolutions) < _REFUSALS_BEFORE_FAILSAFE:
                        continue
                    record.terminal_reason = _refusal_reason(record)
                    answer = EscalationChoice.KILL.value
                if answer == EscalationChoice.KILL_EPIC.value:
                    self._kill_requested = True
                await self._end_landing(
                    graph, resolved.node, record, answer, archive_error=archive_error
                )
                return

        record.reruns += 1
        record.carried_free_rebases = landing.free_rebases + 1
        record.ladder_history_start = len(record.history)
        record.ladder_escalations_start = len(record.escalations)
        record.landing = None
        record.prepared = None
        record.base_ref = None
        record.state = NodeState.PENDING
        evidence = conflicted_files or landing.outcomes[-1].failing_checks
        self._observe(
            "landing", "rerun", node_id=record.node_id,
            detail=(
                f"set aside PR #{landing.pr_number}; cause={landing.rejection_cause}; "
                f"rerun starts after attempt {record.attempt}; evidence={evidence!r}"
            ),
        )
        await self._run_node(resolved, request, sources, judge)

    async def _run_recovery(
        self,
        resolved: ResolvedNode,
        request: EpicInput,
        sources: PromptSources,
        judge: ResolvedPersona,
        *,
        granted: bool = False,
    ) -> None:
        """One recovery cycle for a REJECTED landing, or escalate (US2).

        The main loop schedules this for a node whose landing is REJECTED
        (`_next_recovery`), outranking fresh nodes. A recovery cycle routes on
        the last classified outcome:

        - **CHECKS_FAILED** → sync the branch onto the new target head; a clean
          sync re-enters the inner loop as the node's own persona.
        - **CONFLICT** (or a sync that conflicts) → the `debugger` persona gets
          the cycle, with the conflicted files in the prompt (FR-006).
        - **Exhaustion** (`recovery_cycles >= max_recovery_cycles`, or a cycle
          that fails again, or a refused sync) → Telegram escalation with the
          queue history rendered and choices `[RETRY | KILL | PAUSE_EPIC |
          KILL_EPIC]` (FR-007). `RETRY` grants exactly one more cycle; 1h
          silence or `KILL` ends the node KILLED, branch preserved (FR-008);
          `PAUSE_EPIC` parks the node and pauses the epic; `KILL_EPIC` ends both.
        - **A cycle that a failed step stopped** → the next cycle, or with none
          left a page that names the failure, where silence pauses the epic.
        - **A spent usage window** → wait, then the same cycle again. A run of
          them pages on its own bound, and there silence pauses the epic.

        A recovery cycle that PASSes re-pushes + re-enqueues the same PR and
        starts a fresh poll — the landing is back on the queue (FR-005).

        069-US1 puts one route ahead of all of that. A rejection classified
        `BASE_MOVED` is the world moving under a tree that was never wrong, and
        the answer to it is a rebase, not an attempt: the branch syncs onto the
        new head and goes straight back into the queue, spending neither of the
        two budgets a recovery spends — no `recovery_cycles` increment here, and
        no `AttemptRecord` from `_recovery_attempt` for the ladder to count.
        Freeing one of those and not the other leaves the node dying at
        whichever was left, which is why both are named in one sentence.

        272-US4 (D-086) reruns a conflicted free sync or a free-rebased tree
        rejected NODE_CODE, once per node while free rebases remain, behind
        collision-rerun-v1. The archive preserves the old tree before a fresh
        ladder starts on the current landing head.

        Without an available rerun, that path is bounded by `max_free_rebases`
        (FR-004) and it is narrow: a sync that conflicts is *not* only a moved
        base — the node's work and the sibling's overlap textually, and
        reconciling them is work, so it drops back onto the charged cycle below
        and the debugger gets it exactly as it always did.
        """
        graph = request.graph
        record = self._nodes[resolved.node.id]
        landing = record.landing
        if landing is None:
            return
        # The rejection is old news by the time a cycle starts, and older still
        # after an operator was asked about it.
        if await self._merged_meanwhile(graph, record):
            return
        config = request.landing_config
        if (
            landing.rejection_cause == RejectionCause.NODE_CODE
            and landing.requeued_free
            and self._may_rerun(record, landing, config, granted=granted)
        ):
            await self._rerun(resolved, request, sources, judge, record, landing)
            return

        # 069-US1. `granted` is an operator who already answered an escalation:
        # they asked for a cycle, and giving them a silent rebase instead would
        # answer a different question than the one they pressed.
        # A rebase re-offers the verdict the landing was opened on. Without one
        # there is nothing to re-offer, and the charged cycle — which produces a
        # fresh verdict — is the honest route.
        earned = record.last_result
        free = (
            not granted
            and landing.rejection_cause == RejectionCause.BASE_MOVED
            and landing.free_rebases < config.max_free_rebases
            and earned is not None
        )
        if (
            free
            and record.tree_in_recovery
            and workflow.patched("a-free-rebase-needs-the-verified-tree-v1")
        ):
            # A recovery has been in this worktree since the landing was last
            # offered, and an answer nobody offered sent the landing back here.
            # The verdict a rebase re-offers is not this tree's (D-129).
            free = False

        if not free:
            # Exhaustion gates the automatic cycle. An operator's RETRY is not an
            # automatic cycle — it is one more cycle, granted by hand.
            if not granted and landing.recovery_cycles >= config.max_recovery_cycles:
                if record.recovery_stopped is not None:
                    # The last cycle never reached an end, so this is not yet the
                    # exhaustion below, whose page says the recovery ran.
                    await self._ask_about_an_unrun_recovery(
                        graph, request, resolved, sources, judge, record,
                        _RecoveryNeverRan(record.recovery_stopped),
                        granted=True, part_way=True,
                    )
                    return
                await self._escalate_and_apply(
                    graph, request, resolved, sources, judge,
                    # The one page raised before anything touches the worktree.
                    reoffer=self._may_reoffer(record, landing),
                )
                return

            record.landing = replace(
                landing, recovery_cycles=landing.recovery_cycles + 1, requeued_free=False
            )
        last = record.landing.outcomes[-1].outcome

        # The base the branch sat on before this sync — read before the sync
        # answers, because the sync is what moves it.
        base_before_sync = record.base_ref

        # The sync runs first for both recovery-eligible rejections: a
        # CHECKS_FAILED needs the new target head merged in, and a CONFLICT sync
        # is what surfaces the conflicted file list the debugger resolves. It is
        # also the rebase 069-US1's free path consists of.
        self._forget_the_last_recovery(record)
        in_recovery_before = record.tree_in_recovery
        record.tree_in_recovery = True
        sync = await workflow.execute_activity(
            sync_landing_branch,
            SyncLandingBranchInput(
                epic_id=graph.epic_id,
                node_id=record.node_id,
                target_repo=graph.target_repo,
            ),
            **_GIT,
        )
        if sync.refused and sync.tree_untouched and self._refunds_recoveries():
            # Only the fetch failed. The recovery never began, so everything this
            # call charged or changed goes back to what it was.
            record.landing = landing
            record.tree_in_recovery = in_recovery_before
            reason = f"the target branch could not be fetched: {sync.reason}"
            record.terminal_reason = f"{_RECOVERY_REASON}did not run: {reason}"
            await self._ask_about_an_unrun_recovery(
                graph, request, resolved, sources, judge, record,
                _RecoveryNeverRan(reason), granted=granted,
            )
            return
        if sync.refused:
            # A recovery that could not run is not a silent pass — it escalates.
            await self._escalate_and_apply(graph, request, resolved, sources, judge)
            return

        if free and not sync.clean:
            if self._may_rerun(record, landing, config, granted=granted):
                await self._rerun(
                    resolved, request, sources, judge, record, landing,
                    conflicted_files=sync.conflicted_files,
                )
                return
            # 069-US1: the base moved *and* the node's own work collides with
            # what landed. That is not "only a moved base" (FR-001's word), and
            # resolving it is work — so it is charged, and the gate the free
            # route skipped applies now.
            free = False
            spent = record.landing.recovery_cycles
            if not granted and spent >= config.max_recovery_cycles:
                await self._escalate_and_apply(graph, request, resolved, sources, judge)
                return
            record.landing = replace(
                record.landing,
                recovery_cycles=record.landing.recovery_cycles + 1,
                requeued_free=False,
            )

        # Carry the new branch point into re-verification (D-027 extended): the
        # diff and the judge see only the node's own work above the merged-in
        # target head.
        prepared = replace(record.prepared, base_ref=sync.base_ref)
        record.base_ref = sync.base_ref
        record.prepared = prepared

        # US3: remember whether the sync merged in nothing. This refutes the
        # stale-base hypothesis for the recovery attempt's prompt (FR-013).
        #
        # 069-US1 corrected the comparison: it read `record.base_ref` *after* the
        # line above had already assigned `sync.base_ref` to it, so it answered
        # "is the new head the new head" and was True whenever a head existed at
        # all. The fact it is supposed to state — did this sync merge anything in
        # — is the same fact the rejection classifier turns on, and a prompt that
        # tells the agent the base did not move while the workflow classified the
        # base as moved is two halves of one system disagreeing out loud.
        base_unmoved = (
            base_before_sync is not None and base_before_sync == sync.base_ref
        )

        if free and earned is not None:
            # The rebase *is* the recovery. No key is issued, no agent runs, and
            # no record joins `record.history`, so the ladder counts exactly what
            # it counted before the queue said anything (FR-001). `_reenqueue`
            # still runs the identical-tree refusal (FR-006): a rebase that
            # changed nothing must not re-offer the tree the queue just refused,
            # free or not.
            record.landing = replace(
                record.landing, free_rebases=landing.free_rebases + 1, requeued_free=True
            )
            await self._reenqueue(
                graph, request, resolved, sources, judge, record, prepared, earned
            )
            return

        failing_checks: tuple[CheckFailure, ...] = ()
        if sync.clean and last == QueueOutcome.CHECKS_FAILED:
            failing_checks = await workflow.execute_activity(
                fetch_check_failure,
                FetchCheckFailureInput(
                    epic_id=graph.epic_id,
                    node_id=record.node_id,
                    pr_number=landing.pr_number,
                    check_names=record.landing.outcomes[-1].failing_checks,
                    target_repo=graph.target_repo,
                ),
                **_FAST,
            )

        # The fork that decides whose work the recovery is (FR-006). A clean
        # re-sync leaves the node's own story to finish against a base that
        # moved under it; a conflicted one is a different job, handed to the
        # debugger. The two must keep differing — and since 075-US1 they differ
        # in the *model* as well as in the alias on the key, because the persona
        # selected here is now the persona the attempt is routed by.
        if sync.clean:
            persona = resolved.node.persona
            rung = "clean-sync recovery"
            conflicted_files = ()
        else:
            persona = DEBUGGER_PERSONA
            rung = "conflicted-sync recovery"
            conflicted_files = sync.conflicted_files

        noted = record.attempt_note
        while True:
            try:
                result = await self._recovery_attempt(
                    graph,
                    request,
                    resolved,
                    sources,
                    judge,
                    prepared,
                    persona,
                    conflicted_files,
                    failing_checks,
                    base_unmoved=base_unmoved,
                    rung=rung,
                )
            except Exception as exc:
                if record.landing.state == LandingState.MERGED:
                    # The judge's hold settled a merge with this attempt still to be
                    # closed (D-138). As when a ride stops after its merge, a write
                    # that then fails is reported and reverses nothing.
                    _report_housekeeping(
                        record, f"recovery stopped after merge: {_failure_detail(exc)}"
                    )
                    return
                # A Codex owner that could not be settled ends the landing here, and
                # the reaper ends the node without knowing it has a pull request.
                if record.landing.state == LandingState.KILLED:
                    await self._withdraw_ended_landing(graph, record)
                raise
            if not isinstance(result, AdapterResult):
                break
            # The provider stopped the recovery, so the cycle it belongs to is not
            # over: the same one starts again once the account can be used.
            exhausted = self._usage_window_exhausted(record)
            if exhausted is None:
                await self._wait_for_usage_window(record, result)
                if self._kill_requested:
                    result = None
                    break
            else:
                # Not the exhaustion below: no recovery ran to its end, and the queue
                # refused nothing a second time. So RETRY is offered however many
                # cycles are left, because it starts this one again and spends no other.
                resolution = await self._escalate_landing(
                    graph,
                    request,
                    record,
                    retry_grants_work=True,
                    note=(
                        f"{record.attempt_note} RETRY starts the same "
                        "recovery cycle again and spends no other."
                    ),
                    exhausted_bound=_bound_sentence(exhausted),
                    default_choice=EscalationChoice.PAUSE_EPIC,
                    cause="usage_window_spent",
                )
                if resolution != EscalationChoice.RETRY.value:
                    await self._apply_landing_resolution(
                        graph, request, resolved, resolution, sources, judge
                    )
                    return
                record.attempt_note = None
            # Either may have taken hours, and a merge leaves nothing to recover.
            if await self._merged_meanwhile(graph, record):
                return
        if result is _PRE_ATTEMPT_KILL:
            return
        answer, record.judge_hold_answer = record.judge_hold_answer, None
        if answer is not None:
            # The judge's page has already ended this landing, so it is not asked
            # about again (D-138). Applied ahead of the merge read below, which
            # would drop what the answer says about the epic.
            await self._apply_landing_resolution(
                graph, request, resolved, answer, sources, judge
            )
            return
        # The attempt took as long as an attempt takes. Merged behind it, there
        # is nothing left to offer and nothing to ask.
        if await self._merged_meanwhile(graph, record):
            return
        if isinstance(result, _RecoveryNeverRan):
            record.landing = replace(
                record.landing, recovery_cycles=record.landing.recovery_cycles - 1
            )
            await self._ask_about_an_unrun_recovery(
                graph, request, resolved, sources, judge, record, result, granted=True
            )
            return
        if result is not None:
            await self._reenqueue(
                graph, request, resolved, sources, judge, record, prepared, result
            )
            return

        # The recovery cycle failed again — exhaustion.
        record.landing = replace(record.landing, check_evidence=failing_checks)
        # 079-US1 (FR-002): this cycle is already charged, so the question is
        # whether the *next* can be. When it cannot, the grant below is
        # unreachable and the page says so rather than offering a button whose
        # only effect is the kill under it.
        retry_grants_work = (
            record.landing.recovery_cycles < config.max_recovery_cycles
        )
        resolution = await self._escalate_landing(
            graph,
            request,
            record,
            retry_grants_work=retry_grants_work,
            # What this recovery put on the status: why its CLI or judge stopped.
            note=record.attempt_note if record.attempt_note != noted else None,
            # 127-US4 (FR-011): the same reading of the budget names the dial —
            # when no cycle can be granted, `max_recovery_cycles` is the bound
            # that ended this node, and the page says so beside the offer it
            # explains.
            exhausted_bound=_bound_sentence(
                _landing_exhausted_bound(
                    retry_grants_work=retry_grants_work,
                    recovery_cycles=record.landing.recovery_cycles,
                    max_recovery_cycles=config.max_recovery_cycles,
                )
            ),
        )
        if resolution == EscalationChoice.RETRY.value:
            # Exactly one more cycle, granted by the operator.
            await self._run_recovery(
                resolved, request, sources, judge, granted=True
            )
            return
        await self._apply_landing_resolution(
            graph, request, resolved, resolution, sources, judge
        )

    async def _escalate_and_apply(
        self,
        graph: WorkGraph,
        request: EpicInput,
        resolved: ResolvedNode,
        sources: PromptSources,
        judge: ResolvedPersona,
        *,
        reoffer: bool = False,
        reoffer_failed: str | None = None,
    ) -> None:
        """Page a human about a landing, then act on whatever comes back.

        The pair every route out of `_run_recovery` that is not "try again" ends
        in: exhaustion, a sync that could not run, a moved base whose rebase
        collided. Extracted so the routing above reads as the decisions it makes
        rather than as three copies of the same two calls.

        079-US1 (FR-002): both halves of the retry rule live here. The offer
        carries `RETRY` only while a recovery cycle remains, and when it does a
        press *spends* one — the hand-granted cycle `_run_recovery` has always
        described and never gave this path. Without the second half the first is
        a narrower lie: a button that still fell through to the kill.

        127-US4 (FR-011): the same predicate names the bound. `cycles_left`
        False means the recovery budget is spent, and the page then carries the
        exhausted dial beside the offer it explains; a cycle remaining (or a
        landing so early it has none recorded) names none.

        D-129: `reoffer` is the caller's word that the worktree still holds the
        verified tree the queue rejected. The page then offers `RETRY` on a spent
        budget, and a press offers that tree again. It is never worked out here:
        this method is also reached with an unverified tree in the worktree.
        `reoffer_failed` is why the last such press came to nothing.
        """
        record = self._nodes[resolved.node.id]
        landing = record.landing
        cycles_left = (
            landing is not None
            and landing.recovery_cycles < request.landing_config.max_recovery_cycles
        )
        resolution = await self._escalate_landing(
            graph,
            request,
            record,
            retry_grants_work=cycles_left or reoffer,
            note=(
                "\n\n".join(filter(None, (reoffer_failed, _REOFFER_NOTE)))
                if reoffer else None
            ),
            exhausted_bound=_bound_sentence(
                _landing_exhausted_bound(
                    retry_grants_work=cycles_left,
                    reoffer=reoffer,
                    recovery_cycles=(
                        landing.recovery_cycles if landing is not None else 0
                    ),
                    max_recovery_cycles=request.landing_config.max_recovery_cycles,
                )
            ),
        )
        if resolution == EscalationChoice.RETRY.value and reoffer:
            await self._reoffer(graph, request, resolved, sources, judge, record)
            return
        if resolution == EscalationChoice.RETRY.value:
            # Exactly one more cycle, granted by hand — the same grant the
            # recovery-failure path makes, and offered only because the budget
            # said it could be honoured.
            await self._run_recovery(resolved, request, sources, judge, granted=True)
            return
        await self._apply_landing_resolution(
            graph, request, resolved, resolution, sources, judge
        )

    @staticmethod
    def _forget_the_last_recovery(record: NodeRecord) -> None:
        """Drop the reason an earlier recovery gave, now that another one starts."""
        record.recovery_stopped = None
        if (record.terminal_reason or "").startswith(_RECOVERY_REASON):
            record.terminal_reason = None

    def _refunds_recoveries(self) -> bool:
        """Consulted only once a recovery is known not to have run."""
        return workflow.patched("recovery-refunds-an-attempt-that-never-ran-v1")

    async def _ask_about_an_unrun_recovery(
        self,
        graph: WorkGraph,
        request: EpicInput,
        resolved: ResolvedNode,
        sources: PromptSources,
        judge: ResolvedPersona,
        record: NodeRecord,
        never_ran: _RecoveryNeverRan,
        *,
        granted: bool,
        part_way: bool = False,
    ) -> None:
        """Ask about a recovery that never ran, rather than try it again.

        The caller has given back the cycle. Whatever stopped this recovery is
        on the worker host, so an automatic second try would meet it too. For the
        same reason silence pauses the epic (095-US2): nothing here is a reason
        to end a story that passed. `granted` is whether a `RETRY` starts a
        hand-granted cycle, or the one the landing was already entitled to.

        `part_way` is a recovery that a failed step stopped. It keeps its cycle,
        because an agent may have run by then. The rest is the same question.
        """
        resolution = await self._escalate_landing(
            graph,
            request,
            record,
            retry_grants_work=True,
            note=(
                (
                    "The last recovery for this landing stopped part way on the "
                    "failure below, which is no verdict on the story's work.\n"
                    if part_way
                    else "The recovery for this landing did not run, so it spent no "
                    "recovery cycle, and nothing here is about the story's work.\n"
                )
                + f"{never_ran.reason}\n"
                "On this page, whatever the button legend below says, RETRY starts "
                "the recovery again. Fix the cause first, or it will end here again."
            ),
            default_choice=EscalationChoice.PAUSE_EPIC,
        )
        if resolution == EscalationChoice.RETRY.value:
            await self._run_recovery(resolved, request, sources, judge, granted=granted)
            return
        await self._apply_landing_resolution(
            graph, request, resolved, resolution, sources, judge
        )

    def _may_reoffer(self, record: NodeRecord, landing: Landing) -> bool:
        """D-129: whether a spent landing's page can sell its verified tree again.

        Only a red check can be somebody else's to fix; a conflict is about this
        tree. The replay marker is consulted last, where the offer is reachable.
        """
        return (
            landing.outcomes[-1].outcome == QueueOutcome.CHECKS_FAILED
            and record.last_result is not None
            and record.last_result.verdict == OverallVerdict.PASS
            and not record.tree_in_recovery
            and record.reoffers < _REOFFER_GRANTS
            and workflow.patched("spent-landing-offers-its-verified-tree-v1")
        )

    async def _reoffer(
        self,
        graph: WorkGraph,
        request: EpicInput,
        resolved: ResolvedNode,
        sources: PromptSources,
        judge: ResolvedPersona,
        record: NodeRecord,
    ) -> None:
        """Offer the verified tree again on the current target head (D-129).

        The operator has said the red was not this tree's fault, which is the
        judgment D-044 leaves to them. So nothing is rebuilt and nothing is
        charged: the target's head is merged in, and the verdict the tree already
        earned goes back to the queue with it. A tree that no longer merges
        cleanly is work, and gets the granted recovery the page said it would.
        """
        if await self._merged_meanwhile(graph, record):
            return
        self._forget_the_last_recovery(record)
        record.reoffers += 1
        record.tree_in_recovery = True
        sync = await workflow.execute_activity(
            sync_landing_branch,
            SyncLandingBranchInput(
                epic_id=graph.epic_id,
                node_id=record.node_id,
                target_repo=graph.target_repo,
            ),
            **_GIT,
        )
        if sync.refused and sync.tree_untouched:
            # The worktree still holds the verified tree, so the press bought
            # nothing and is given back. A person paces these pages.
            record.reoffers -= 1
            record.tree_in_recovery = False
            await self._escalate_and_apply(
                graph, request, resolved, sources, judge, reoffer=True,
                reoffer_failed=(
                    "The last RETRY offered nothing and was not counted, because the "
                    f"target branch could not be fetched: {sync.reason}"
                ),
            )
            return
        if sync.refused:
            await self._escalate_and_apply(graph, request, resolved, sources, judge)
            return
        if not sync.clean:
            # Syncing again reports the same unresolved files, so the granted
            # recovery starts from what this one found.
            await self._run_recovery(resolved, request, sources, judge, granted=True)
            return
        record.base_ref = sync.base_ref
        record.prepared = replace(record.prepared, base_ref=sync.base_ref)
        # A tree offered by hand is not a free rebase: a red after it must come
        # back to this page, not start 272-US4's rerun.
        record.landing = replace(record.landing, requeued_free=False)
        await self._reenqueue(
            graph, request, resolved, sources, judge, record,
            record.prepared, record.last_result, reoffer=record.reoffers,
        )

    async def _recovery_attempt(
        self,
        graph: WorkGraph,
        request: EpicInput,
        resolved: ResolvedNode,
        sources: PromptSources,
        judge: ResolvedPersona,
        prepared: PreparedWorktree,
        persona: str,
        conflicted_files: tuple[str, ...],
        failing_checks: tuple[CheckFailure, ...] = (),
        base_unmoved: bool = False,
        rung: str = "recovery",
    ) -> VerificationResult | _PreAttemptKill | _RecoveryNeverRan | AdapterResult | None:
        """One bounded recovery attempt: fresh key, landing evidence, then verify.

        The recovery attempt is an ordinary bracketed attempt (constitution V):
        a fresh key with the persona in the alias (D-026), the queue rejection
        quoted into the prompt, and the full 002 ladder authority (gates →
        output → judge). Returns the `VerificationResult` on PASS, the typed
        pre-attempt kill on an admission cancellation, the adapter's own result
        when a spent usage window stopped the attempt, which the caller waits out or
        pages for, `_RecoveryNeverRan` when no agent or no gate started, and `None`
        on a failed attempt — the caller routes both of the last two to escalation,
        and charges only the failure.
        A judge that could not score is waited for in `_verify`, and an answer that
        ended that wait is on the record for the caller to apply (D-138).

        The persona is the caller's, not the node's: a conflicted re-sync hands
        this tree to the debugger and a clean one keeps the node's own builder
        (FR-006). `rung` names which of the two chose it, so a persona that
        cannot be resolved fails the node saying so.
        """
        node = resolved.node
        record = self._nodes[node.id]
        landing = record.landing

        # 159-US2: recovery follows the current effective rung before it
        # increments the attempt boundary or mints a key.
        if self._recorded_routing:
            record.persona = persona
            record.model_alias = self._recorded_model_alias(persona)
            try:
                self._attempt_limits(resolved, self._routing_for(persona, rung=rung))
            except ApplicationError as exc:
                record.terminal_reason = str(exc)
                await self._withdraw_ended_landing(graph, record)
                await self._close_out(graph, node, record, Termination.KILLED, state=NodeState.KILLED)
                if workflow.patched(_STOPPED_LANDING_IS_SETTLED):
                    record.landing = replace(record.landing, state=LandingState.KILLED)
                return _PRE_ATTEMPT_KILL
        owner_admission = await self._acquire_codex_owner(
            request,
            graph,
            node.id,
            record,
            persona,
        )
        if owner_admission.killed_before_attempt:
            record.terminal_reason = "killed before credential owner admission"
            await self._withdraw_ended_landing(graph, record)
            await self._close_out(
                graph,
                node,
                record,
                Termination.KILLED,
                state=NodeState.KILLED,
            )
            return _PRE_ATTEMPT_KILL
        # 275-US4: an Antigravity attempt holds the host's own lease instead.
        antigravity = self._is_antigravity(persona)
        if antigravity:
            owner_admission = await self._acquire_antigravity_lease(graph, node.id, persona)
            if owner_admission.killed_before_attempt:
                record.terminal_reason = "killed before antigravity lease admission"
                await self._withdraw_ended_landing(graph, record)
                await self._close_out(
                    graph,
                    node,
                    record,
                    Termination.KILLED,
                    state=NodeState.KILLED,
                )
                return _PRE_ATTEMPT_KILL
        owner = owner_admission.result
        owner_bracket = self._owner_bracket_for(
            owner_admission, record, antigravity=antigravity,
        )
        await owner_bracket.__aenter__()
        self._owner_brackets[node.id] = owner_bracket

        record.attempt += 1
        record.attempt_note = None
        # 118 US3: a recovery is an attempt too, and its standards are resolved
        # the same way the ladder's are — per attempt, from the landing branch,
        # under the same patch. `record.prepared` is this node's prepared
        # worktree, set at first dispatch and reused by every attempt after.
        standards_resolution: StandardsResolution | None = None
        if workflow.patched("standards-resolved-per-attempt"):
            standards_resolution = await workflow.execute_activity(
                resolve_standards,
                ResolveStandardsInput(
                    epic_id=graph.epic_id,
                    node_id=node.id,
                    target_repo=graph.target_repo,
                    worktree_path=record.prepared.path,
                    standards=sources.standards,
                ),
                **_FAST,
            )
        # 269-US1 (FR-001, FR-002): the recovery attempt is told the ceiling
        # too, not handed a command it cannot run. The new marker is consulted
        # first, for the same reason and with the same legacy fallback as the
        # node attempt above; the write scope is this site's own, because a
        # recovery runs the sync's persona rather than the node's.
        output_ceiling: OutputCeiling | None = None
        output_check_command: str | None = None
        if workflow.patched("attempt-output-ceiling-v1"):
            output_ceiling = OutputCeiling(
                base_ref=prepared.base_ref,
                write_scope=self._attempt_scope(
                    resolved, self._personas.get(persona)
                ),
                limit_bytes=_attempt_output_limit(request),
                generated_paths=_generated_paths(request, prepared),
            )
        elif workflow.patched("attempt-output-preflight-v1"):
            output_check_command = _output_preflight_command(
                base_ref=prepared.base_ref,
                write_scope=self._attempt_scope(
                    resolved, self._personas.get(persona)
                ),
                diff_size_limit=_attempt_output_limit(request),
            )
        prompt = build_attempt_prompt(
            node=node,
            epic_id=graph.epic_id,
            spec_text=sources.spec_text,
            plan_text=sources.plan_text,
            tasks_text=sources.tasks_text,
            standards=sources.standards,
            standards_resolution=standards_resolution,
            prior_attempts=(),
            frozen_files=frozen_contract_files(request.graph, node.id),
            landing_evidence=LandingEvidence(
                outcome=landing.outcomes[-1].outcome,
                queue_history=landing.outcomes,
                conflicted_files=conflicted_files,
                failing_checks=failing_checks,
                base_unmoved=base_unmoved,
            ),
            output_ceiling=output_ceiling,
            output_check_command=output_check_command,
            # 271 / D-084: a history recorded before 271 has no such marker, so
            # it renders its original plan section, whole record included.
            story_record_only=workflow.patched("attempt-story-record-only-v1"),
        )

        if landing.outcomes[-1].detail:
            prompt += "\nQueue evidence: " + landing.outcomes[-1].detail + "\n"

        # Recovery runs whichever persona the sync's fork selected — the node's
        # own on a clean re-sync, the debugger's on a conflicted one — and takes
        # its whole routing from that persona's one snapshot entry, the same way
        # `_run_node` does (FR-001/FR-002).
        # The same pair status reports for an ordinary attempt, written before
        # the routing can fail for the same reason (075-US3 FR-012, US3-S3): a
        # recovery is the node's current attempt, and a conflicted re-sync
        # changes the persona it runs as.
        record.persona = persona
        record.model_alias = self._recorded_model_alias(persona)
        routing = self._routing_for(persona, rung=rung)
        timeout_s, context_window = self._attempt_limits(resolved, routing)
        recovery_agent = routing.agent
        # 154-US1: the recovery's route, from the same one snapshot entry —
        # the credential travels with the CLI it authenticates.
        recovery_route = routing.route

        record.launch_ordinal += 1

        lease = await workflow.execute_activity(
            issue_attempt_key,
            IssueKeyInput(
                node_id=node.id,
                epic_id=graph.epic_id,
                attempt=record.attempt,
                persona=persona,
                spec_ref=node.spec_ref,
                models=list(routing.models),
                agent=recovery_agent,
                route=recovery_route,
                **(
                    {
                        "target": graph.target_repo,
                        "spec_revision": record.spec_revision,
                        "spec_fingerprint": record.criteria.source_sha256,
                        "epic_workflow_id": workflow.info().workflow_id,
                        "epic_run_id": workflow.info().run_id,
                        "invocation_id": (
                            f"{workflow.info().run_id}:{node.id}:{persona}:"
                            f"launch:{record.launch_ordinal}"
                        ),
                        "launch_ordinal": record.launch_ordinal,
                        "ladder_ordinal": record.ladder_ordinal,
                        "ladder": tuple(record.ladder),
                        "transition_reason": rung,
                    }
                    if workflow.patched("spec-revision-proof")
                    else {}
                ),
            ),
            start_to_close_timeout=_PROXY["start_to_close_timeout"],
            retry_policy=_ISSUE_KEY_RETRIES,
        )
        record.last_snapshot = None
        self._observe(
            "ladder", "attempt_routed", node_id=node.id,
            attempt=record.attempt, phase="recovery", persona=persona,
            model_alias=routing.model_alias, route=recovery_route, rung=rung,
        )

        # Bound before the bracket so a raise out of `_attempt` still reaches
        # the finally with a defined key ending instead of becoming an
        # `UnboundLocalError` that leaks the lease.
        termination = Termination.KILLED
        adapter_result: AdapterResult | None = None
        #: Why no recovery ran, for this attempt's own usage record. The node's
        #: `terminal_reason` can be about an earlier one.
        never_ran_because: str | None = None
        try:
            try:
                adapter_result = await self._attempt(
                    record,
                    lease,
                    AttemptContext(
                        epic_id=graph.epic_id,
                        node_id=node.id,
                        attempt=record.attempt,
                        prompt=prompt,
                        worktree_path=prepared.path,
                        home_path=str(home_path(DEFAULT_FACTORY_ROOT, graph.epic_id, node.id)),
                        proxy_url=request.proxy_url,
                        virtual_key=lease.key,
                        model_alias=routing.model_alias,
                        session_id=str(workflow.uuid4()),
                        timeout_s=timeout_s,
                        context_window=context_window,
                        max_output_tokens=routing.max_output_tokens,
                        target_repo=graph.target_repo,
                        agent=recovery_agent,
                        route=recovery_route,
                        reasoning_effort=routing.reasoning_effort,
                        launch_allowance=routing.launch_allowance,
                        invocation_id=(
                            f"{workflow.info().run_id}:{node.id}:{persona}:"
                            f"launch:{record.launch_ordinal}"
                        ) if self._carries_codex_owner(routing) else "",
                        readiness_requirements=(request.builder_requirements
                                                if self._carries_codex_owner(routing) else None),
                        codex_owner=owner if self._carries_codex_owner(routing) else None,
                        owner_admission=(
                            ("owned", "admitted") if self._carries_codex_owner(routing)
                            and owner is not None and owner.lease is not None else None
                        ),
                    ),
                )
            finally:
                    await self._close_codex_owner_bracket(
                        node.id,
                        owner_bracket,
                        adapter_result,
                    )
            if adapter_result is None or self._kill_requested:
                termination = (
                    adapter_result.termination
                    if adapter_result is not None
                    else Termination.KILLED
                )
                return None

            termination = adapter_result.termination
            if self._usage_window_spent(adapter_result):
                # Nothing is committed here, unlike on the ladder: a conflicted
                # tree is this attempt's job, and a commit would call it resolved.
                self._record_usage_window_stop(
                    record, persona, routing, adapter_result
                )
                return adapter_result
            self._note_an_error_ending(record, adapter_result)
            # As on the ladder: the builder has exited, and a judge's hold can last.
            record.state = NodeState.VERIFYING
            result, _verdict = await self._verify(
                request,
                resolved,
                    record.criteria,
                prepared,
                record.attempt,
                    judge,
                    None,
                # A conflicted re-sync runs the debugger's model, and the row has
                # to say so as much as the history does (117 US2, FR-006).
                    routing=routing,
                    spec_revision=record.spec_revision
                    if workflow.patched("judge-scoring-boundary")
                    else None,
            )
            # 142-US2 (FR-013): a recovery whose gates never started spends no
            # rung, as on the ladder loop. This site advances no ladder ordinal
            # today, and does not start to.
            uncharged = uncharged_reason_for(result.gate_results)
            no_agent = _never_worked(termination)
            never_ran = bool(no_agent or uncharged) and self._refunds_recoveries()
            record.history.append(
                AttemptRecord(
                    attempt=record.attempt,
                    persona=persona,
                    verdict=result.verdict,
                    judge_outcome=None if result.judge is None else result.judge.outcome,
                    # The recovery's own routing, from the entry that dispatched
                    # it: a conflicted re-sync runs the debugger's model, and the
                    # record has to say so (075-US3 FR-011).
                    model_alias=routing.model_alias,
                    # 095-US2 (FR-005), as the ladder loop records it.
                    pre_agent=no_agent and never_ran,
                    uncharged_reason=uncharged,
                    credential_source=adapter_result.credential_source,
                )
            )
            if result.verdict == OverallVerdict.PASS:
                # Whoever did or did not run, this tree was measured and passed.
                return result
            if not never_ran:
                return None
            reason = (
                pre_agent_note(
                    adapter_result.detail, refused=termination == Termination.AUTH_FAILURE
                )
                if no_agent
                else "no gate could be started: "
                + " ".join(result.gate_results[0].output_tail.split())
            )
            record.terminal_reason = never_ran_because = (
                f"{_RECOVERY_REASON}did not run: {reason}"
            )
            return _RecoveryNeverRan(reason)
        except _LaunchFailed as exc:
            # A task nobody accepted produced no result and no attempt, so its
            # caller escalates the landing rather than letting the raise escape
            # to the reaper.
            if not self._refunds_recoveries():
                return None
            reason = _launch_failed_reason(exc, 1)
            record.terminal_reason = never_ran_because = (
                f"{_RECOVERY_REASON}did not run: {reason}"
            )
            return _RecoveryNeverRan(reason)
        except Exception as exc:
            await self._close_codex_owner_bracket(
                node.id,
                owner_bracket,
                adapter_result,
            )
            if not isinstance(exc, _ReadinessRefused) or not self._refunds_recoveries():
                raise
            # 195-US4 refuses before the adapter is invoked. Raised to the reaper,
            # it killed a verified node with nobody asked.
            reason = f"builder readiness refused: {exc}"
            record.terminal_reason = never_ran_because = (
                f"{_RECOVERY_REASON}did not run: {reason}"
            )
            return _RecoveryNeverRan(reason)
        finally:
            # The recovery key is closed on every exit, raise included, exactly
            # once per lease (FR-007/FR-008).
            if lease is not None:
                await self._teardown(
                    lease,
                    termination,
                    record.last_snapshot,
                    reason=(
                        adapter_result.detail
                        if adapter_result is not None and adapter_result.detail
                        else never_ran_because
                    ),
                )

    async def _reenqueue(
        self,
        graph: WorkGraph,
        request: EpicInput,
        resolved: ResolvedNode,
        sources: PromptSources,
        judge: ResolvedPersona,
        record: NodeRecord,
        prepared: PreparedWorktree,
        result: VerificationResult,
        *,
        reoffer: int = 0,
    ) -> None:
        """Salvage, re-push and re-enqueue the same PR after a recovery PASS (FR-005).

        The recovery PASS re-enters the landing phase exactly as the first
        landing did: salvage the recovery work (the branch's durable form,
        constitution VI), re-render the PR body, push the synced branch, and
        re-enqueue the *same* PR (`open_landing_pr` reuses it idempotently), then
        start a fresh poll task. `recovery_cycles` was already incremented.

        D-129: a nonzero `reoffer` is an operator's answer that the red was not
        this tree's. It skips the identical-tree question, which they have just
        answered, and gives the unchanged tree a new head to be checked on.
        """
        config = request.landing_config
        node = resolved.node
        landing = record.landing
        # US3: before preparing the PR, decide whether re-enqueueing would be
        # futile: the tree the queue already rejected vs. the tree we are about
        # to push. Identical trees require a human's flake judgment.
        if not reoffer and landing is not None and landing.enqueued_tip is not None:
            identical = await workflow.execute_activity(
                compare_trees,
                CompareTreesInput(
                    epic_id=graph.epic_id,
                    node_id=record.node_id,
                    target_repo=graph.target_repo,
                    rejected_tip=landing.enqueued_tip,
                    current_head=prepared.base_ref,
                ),
                **_GIT,
            )
            if identical:
                record.landing = replace(
                    landing,
                    check_evidence=(),
                    state=LandingState.REJECTED,
                )
                resolution = await self._escalate_landing(
                    graph,
                    request,
                    record,
                    # 079-US1 (FR-002): offered whatever the budget says,
                    # because this RETRY spends no cycle — it completes the
                    # interrupted enqueue of a tree the operator judged a flake
                    # (069-US2 below), the one answer this page exists to ask.
                    retry_grants_work=True,
                    note=(
                        "Re-enqueueing would be futile: the recovery's tree is "
                        "identical to the tree the queue already rejected. "
                        "RETRY means 'I judge the red a flake' and will enqueue "
                        "the identical tree."
                    ),
                )
                if resolution == EscalationChoice.RETRY.value:
                    if await self._merged_meanwhile(graph, record):
                        return
                    # The operator judged it a flake; complete the interrupted
                    # enqueue of the same recovery cycle.
                    record.landing = replace(
                        record.landing,
                        state=LandingState.REJECTED,
                    )
                else:
                    await self._apply_landing_resolution(
                        graph, request, resolved, resolution, sources, judge
                    )
                    return

        await workflow.execute_activity(
            salvage_worktree,
            SalvageWorktreeInput(
                epic_id=graph.epic_id,
                node_id=record.node_id,
                termination=Termination.COMPLETED,
                attempt=record.attempt,
                reoffer=reoffer,
            ),
            **_GIT,
        )
        rendered = await workflow.execute_activity(
            prepare_landing_pr,
            PrepareLandingPrInput(
                epic_id=graph.epic_id,
                node_id=record.node_id,
                branch=record.branch,
                attempt=record.attempt,
                feature=graph.feature,
                requirement_keys=tuple(node.requirement_keys),
                result=result,
                story_title=node.story_key,
            ),
            **_FAST,
        )
        opened = await self._open_landing(
            graph, request, node, record, rendered.title, rendered.body_file
        )
        if opened is None:
            # 100 FR-008, at the site that matters most: every node whose sibling
            # lands ahead of it comes back through the requeue, so a ref-conflict
            # route that reached only `_land` would pass every happy path and
            # leave the common case killing nodes exactly as before.
            return
        enqueued = await workflow.execute_activity(
            enqueue_landing,
            EnqueueLandingInput(
                pr_number=opened.number,
                merge_method=config.merge_method,
                target_repo=graph.target_repo,
                pushed_sha=opened.pushed_sha,
            ),
            **_FAST,
        )
        if enqueued.rejected:
            if not (
                workflow.patched("forge-failure-is-unknown")
                and workflow.patched("forge-open-enqueue-failure-is-unknown")
            ):
                await self._escalate_and_apply(graph, request, resolved, sources, judge)
                return
            if not await self._handle_forge_unavailable(
                graph, record, config, enqueued.reason
            ):
                return

        record.landing = replace(
            record.landing,
            # The one just armed, which is a new one if the old was offered to a
            # branch this repository no longer lands on, or its ref was cleared.
            pr_number=opened.number,
            pr_url=opened.url,
            enqueued_at=_now(),
            stall_since=None,
            enqueue_unconfirmed=enqueued.rejected,
            enqueued_tip=opened.pushed_sha,
            # 069-US1: the world this re-offer was built for. Without moving it
            # forward, the next rejection would be compared against the base of
            # a landing two cycles old and read as moved forever.
            enqueued_base=prepared.base_ref,
            state=LandingState.ENQUEUED,
        )
        record.state = NodeState.ENQUEUED
        record.last_result = result
        record.tree_in_recovery = False
        self._landing_queue_states.pop(record.node_id, None)
        self._observe(
            "landing", "queue_entered", node_id=record.node_id,
            attempt=record.attempt, phase="queue", state=record.state.value,
            detail=f"PR #{opened.number}; recovery",
        )
        # 078-US3: the requeue path's poller is observed exactly as the first
        # one is. This is the site a busy epic runs — every node whose sibling
        # lands ahead of it comes back through here — so a fix applied only to
        # `_land` would leave the common case as blind as it was.
        self._landing_tasks[record.node_id] = asyncio.ensure_future(
            self._ride_landing(graph, record, config)
        )

    async def _escalate_landing(
        self,
        graph: WorkGraph,
        request: EpicInput,
        record: NodeRecord,
        *,
        retry_grants_work: bool,
        note: str | None = None,
        exhausted_bound: str | None = None,
        choices: list[EscalationChoice] | None = None,
        cause: str = "landing_recovery_exhausted",
        default_choice: EscalationChoice | None = None,
    ) -> str:
        """Page a human with the rendered queue history and wait out the hour.

        The landing escalation carries the recovery evidence — every queue
        outcome in order and the recovery cycles spent — through the same
        `EscalationWorkflow` the verification ladder now uses. An undelivered
        message applies the fail-safe KILL at once; an hour of silence expires to
        KILL; the store's word on a press that beat the timer by a millisecond
        still decides (002 R12). 041-US3 moved all three into the child.

        079-US1 (FR-001/FR-002): `RETRY` goes in front of the ending choices only
        when this caller can honour it, because the sites disagree on what a
        retry *is* — one more recovery cycle bounded by the budget, or the
        futile-re-enqueue page's, which spends none.

        US3: an optional `note` explains why this escalation fired when it is not
        the ordinary exhaustion case — e.g. a futile re-enqueue. The note is
        appended to the rendered history summary so the operator sees the reason.

        068-US2 (FR-006): a landing page held the epic open against `ergane
        build kill` exactly as a verification one did, so this waits through
        `_page_the_operator` too. A stop applies the fail-safe an undelivered
        page does — nobody answered, so the node ends KILLED with its branch
        preserved — and records no press.

        127-US4 (FR-011): `exhausted_bound` is the landing's sentence naming
        which dial ended the node, passed through untouched — a parameter for
        the same reason `retry_grants_work` is one (only the caller holds the
        budget the answer is read from) and rendered by the same
        `_bound_sentence` the verification escalation hands its bound through.
        `None` for a page with no exhausted dial behind it — a cycle still
        grantable, or the futile re-enqueue, which is not an exhaustion — and
        the message then names none.

        `default_choice` is what silence, or a page nobody received, does instead
        of the ordinary KILL (095-US2 FR-007). A stop of the epic is still a KILL.
        """
        history_summary = render_landing_history(record.landing)
        if note:
            history_summary = f"{history_summary}\n\n{note}"
        # The branch survives every answer to this page, and landing it by hand is
        # what an operator does with it. Said last: a long history is clipped from
        # the front, and only the check evidence comes after this.
        recipe = hand_landing_lines(epic_id=graph.epic_id, node_id=record.node_id)
        if recipe:
            history_summary = "\n".join([history_summary, "", *recipe])
        outcome = await self._page_the_operator(
            record,
            EscalationRequest(
                epic_id=graph.epic_id,
                node_id=record.node_id,
                history_summary=history_summary,
                choices=(
                    offered_choices(retry_grants_work=retry_grants_work)
                    if choices is None else choices
                ),
                timeout_s=request.config.escalation_timeout_s,
                check_evidence=record.landing.check_evidence,
                exhausted_bound=exhausted_bound,
                default_choice=default_choice,
            ),
            cause=cause,
            # A failed rerun discard may have left work on no branch, which only
            # its own ending knows. That ending reads the pull request.
            landing_of=None if cause == "landing_rerun_discard_failed" else graph,
        )
        if outcome is None:
            return EscalationChoice.KILL.value
        if not outcome.delivered:
            return (default_choice or EscalationChoice.KILL).value
        return outcome.resolution

    async def _apply_landing_resolution(
        self,
        graph: WorkGraph,
        request: EpicInput,
        resolved: ResolvedNode,
        resolution: str,
        sources: PromptSources,
        judge: ResolvedPersona,
    ) -> None:
        """Act on an operator's landing decision (FR-007/008).

        `KILL` (and the hour of silence that defaults to it) ends the node KILLED
        with the branch preserved — removal takes the directory, never the branch
        (constitution VI). `PAUSE_EPIC` parks the node and pauses the epic,
        exactly as the verification ladder's escalation does. `KILL_EPIC` ends
        the epic and this node with it (068 FR-008), which is `KILL`'s effect on
        the node plus the scheduler's own stop. `RETRY` is not routed here — the
        caller grants one more recovery cycle.

        079-US1 (FR-004) puts one check in front of all that. The fall-through
        below read "KILL, EXPIRED, or anything unoffered — all end the node
        killed", making an unoffered resolution a kill nobody could tell from a
        real one. It is refused by name instead and the node left as it was, so
        the scheduler pages again rather than the refusal being spent as the
        node's death. `EXPIRED` is exempt (trap 4).
        """
        record = self._nodes[resolved.node.id]
        if self._refuse_unoffered(record, resolution):
            if len(record.refused_resolutions) < _REFUSALS_BEFORE_FAILSAFE:
                # Nothing is applied. The landing keeps its state — REJECTED on
                # every path here — and the scheduler picks it up for another
                # recovery, which pages again.
                return
            # Refused often enough that asking again is its own failure: the
            # fail-safe applies, with every refused name recorded.
            record.terminal_reason = _refusal_reason(record)
        if resolution == EscalationChoice.KILL_EPIC.value:
            # The epic-level half, set before the node closes out so the
            # scheduler sees the stop as soon as this task is reaped. The
            # node-level half is the KILL fall-through below: the two answers
            # differ only in what they do to the epic.
            self._kill_requested = True
        await self._end_landing(graph, resolved.node, record, resolution)

    async def _end_landing(
        self, graph: WorkGraph, node: WorkNode, record: NodeRecord, resolution: str,
        *, from_ride: bool = False, archive_error: str | None = None,
        unanswered: ObservedOutcome | None = None,
    ) -> None:
        """The common ending, including packet, branch and park semantics.

        A pull request that merged first ends the node MERGED whatever the
        answer was; what the answer says about the epic still applies.
        `unanswered` joins the landing's history once it is known not to have.

        A ride must finish packet publication before exposing a terminal
        landing: the scheduler may complete as soon as every landing ends.
        Existing recovery histories retain their original command/state order.
        """
        # FR-005: whatever the answer was, it ends this node, so no second page
        # is raised. The three answered choices and the hour of silence all land
        # here; only a `RETRY` grant, which never reaches this method, leaves a
        # question open.
        record.ending_answer = resolution
        if resolution == EscalationChoice.PAUSE_EPIC.value:
            # Before the first await, so nothing is dispatched behind the pause.
            self._paused = True
            self._epic_state = EpicState.PAUSED
        if await self._merged_meanwhile(
            graph, record, answer=resolution,
            keep_tree=None if archive_error is None else f"archive failed: {archive_error}",
        ):
            return
        if unanswered is not None:
            record.landing = replace(
                record.landing, outcomes=record.landing.outcomes + (unanswered,)
            )
        await self._withdraw_ended_landing(graph, record)
        if resolution == EscalationChoice.PAUSE_EPIC.value:
            # 079-US4 (FR-013), the landing site of the same one-line defect. The
            # ladder's page and this one raise from different budgets, so a fix
            # applied to one leaves the other killing dependents exactly as
            # before (trap 2). `_PARKED` is the one spelling of the park.
            await self._close_out(
                graph, node, record, Termination.KILLED, state=_PARKED
            )
            # The landing itself does end: nothing is driving this PR any more,
            # and a landing left REJECTED is a recovery the scheduler picks up
            # again the moment the epic resumes — a page-loop, not a park. What
            # must not follow from that ending is the merge-gated lock-out, and
            # `_dead_edge` is where the park is read (FR-013).
            if record.landing is not None:
                record.landing = replace(record.landing, state=LandingState.KILLED)
            record.state = _PARKED
            return
        # KILL, EXPIRED, or a refusal that ran out of re-asks (FR-004): all end
        # the node killed. What no longer reaches this line is a resolution
        # nobody offered on its first arrival — that is refused above. US2 then
        # archives the branch and clears the live remote ref.
        if archive_error is None:
            await self._tidy_up(graph, record, packet_outcome="killed")
        else:
            # 272-US4: the archive may have failed before committing dirty state.
            self._put_away.add(record.node_id)
            await self._collect_node_packet(graph, record.node_id, record, outcome="killed")
            path = record.prepared.path if record.prepared is not None else "unknown"
            _report_housekeeping(
                record,
                f"kept branch {record.branch} at its live name; "
                f"worktree {path} left as it is; archive failed: {archive_error}",
            )
        if from_ride:
            await self._finalize_node_packet(graph, record.node_id, record, outcome="killed")
        if record.landing is not None:
            record.landing = replace(record.landing, state=LandingState.KILLED)
        record.state = NodeState.KILLED
        if not from_ride:
            await self._finalize_node_packet(graph, record.node_id, record, outcome="killed")



#: How many hand-granted re-pushes one node may spend on a ref conflict (100
#: FR-008). One, and one is the whole budget: the grant exists because the
#: operator has just been shown the command that clears the ref, and a press
#: means "I ran it". A second refusal means they did not, or that something else
#: is holding the ref — and asking the same question again with the same answer
#: available is the loop this story removed from the retry policy, not a shape to
#: rebuild inside the escalation. So the second page offers the ending choices
#: only, and `offered_choices` stops advertising a button that cannot be honoured
#: (079-US1 FR-001).
_REF_CONFLICT_GRANTS = 1


def _is_ref_conflict(exc: ActivityError) -> bool:
    """Whether an activity failure is the deterministic ref conflict (FR-007).

    Reads the cause's *type*, exactly as `_score` reads `JUDGE_UNAVAILABLE`: the
    activity classified this on git's own stderr, at the boundary that had it,
    and the workflow's job is routing rather than a second opinion. Pure, so it
    replays identically.
    """
    cause = exc.cause
    return isinstance(cause, ApplicationError) and cause.type == LANDING_REF_CONFLICT


#: How many times one node's verified tree may be offered again by hand (D-129).
#: Two: one for a repository that has been fixed and one for a flake after it. A
#: third red on the same tree is no longer evidence about somebody else's code.
_REOFFER_GRANTS = 2

#: What `RETRY` means on the page that can offer the verified tree again. It says
#: so against the button legend, which describes the ladder's `RETRY`.
_REOFFER_NOTE = (
    "This tree passed its gates and its judge, and the queue rejected it for a "
    "red required check. On this page, whatever the button legend below says, "
    "RETRY offers the verified tree again on the current target head and spends "
    "no attempt. Use it after fixing the target repository, or if you judge the "
    "red a flake. If the tree no longer merges cleanly, RETRY starts one recovery "
    "attempt instead."
)


#: The shortest wait, in seconds, between reads of a pull request whose page is
#: open. A person is answering, so nothing is gained by asking the forge faster.
_PAGE_READ_INTERVAL_S = 60


#: How many refused resolutions one node may collect before the escalation is
#: closed out with its fail-safe instead of being asked again (079-US1, FR-004).
#: A refusal is not an answer, so the page is raised again — but a channel that
#: keeps returning choices nobody offered must not page an operator forever.
_REFUSALS_BEFORE_FAILSAFE = 3


#: Re-scores a judge hold makes before silence pauses the epic instead (D-124).
_JUDGE_HOLD_RESCORES = 3


def _judge_hold_summary(node_id, attempt, verdict, default):
    summary = (
        f"{node_id} attempt {attempt} is held: the judge ({verdict.model_alias}) could not "
        f"score it, so it has not landed. Reason: {verdict.feedback}. "
        + (f"It was the fallback: {verdict.fallback_reason}. " if verdict.fallback_reason else "")
        + "On this page, whatever "
        "the button legend below says, RETRY re-scores this attempt's diff and spends no "
        "attempt, and PAUSE_EPIC pauses the epic but keeps this attempt held for a resume "
        "to re-score. "
    )
    if default == EscalationChoice.RETRY:
        return summary + "If nobody answers, RETRY is applied after the timeout."
    return summary + (
        f"This hold has reached its limit of {_JUDGE_HOLD_RESCORES} re-scores, so if nobody "
        "answers, PAUSE_EPIC is applied after the timeout."
    )


def _armed_but_never_queued(snapshot: PrSnapshot, landing: Landing) -> bool:
    """Whether a stalled landing is ready, requested, and simply not being acted on.

    The one stall the factory can answer by itself, once. A pull request that is
    in the queue, blocked, or already re-requested is a question for an operator.
    """
    return (
        snapshot.auto_merge_requested
        and snapshot.in_merge_queue is not True
        and snapshot.merge_state_status == "CLEAN"
        and not snapshot.failing_required_checks
        and not snapshot.required_check_failures
        and not landing.rearmed_once
    )


def _stall_summary(
    landing: Landing, snapshot: PrSnapshot, evidence: tuple[CheckFailure, ...]
) -> str:
    """What a stalled landing is waiting on, and what each answer does about it."""
    if snapshot.in_merge_queue is True:
        held = f"in the merge queue ({snapshot.queue_entry_state or 'state unknown'})"
    elif snapshot.auto_merge_requested:
        held = "armed to merge, but the forge has not put it in the merge queue"
    else:
        held = "neither armed nor known to be in the merge queue"
    lines = [
        f"PR #{landing.pr_number} has waited since {landing.enqueued_at} and has neither "
        f"merged nor been rejected. It is {held}; its merge state is "
        f"{snapshot.merge_state_status or 'unknown'}."
    ]
    if landing.rearmed_once:
        lines.append("The factory has already withdrawn and repeated the merge request once.")
    lines += [
        f"- {found.name}: {found.note}" + (f" ({found.url})" if found.url else "")
        for found in evidence
    ]
    if any(found.url for found in evidence):
        lines.append(
            "Fixing that workflow does not start a new run by itself. After the fix, "
            "close and reopen the pull request, or push to it, and then press RETRY."
        )
    lines.append(
        "On this page, whatever the button legend below says, RETRY keeps this pull "
        "request waiting for one more window and spends no attempt."
    )
    return "\n".join(lines)


def _report_housekeeping(record: NodeRecord, line: str) -> None:
    """Add one line to what an ending left behind, keeping the lines before it."""
    record.housekeeping_report = (
        f"{record.housekeeping_report}; {line}" if record.housekeeping_report else line
    )


def _report_unwithdrawn(record: NodeRecord, reason: str) -> None:
    """Say that an ended landing's pull request is still the forge's to merge."""
    _report_housekeeping(
        record,
        f"PR #{record.landing.pr_number} could not be withdrawn and may "
        f"still merge: {reason}",
    )


def _refusal_reason(record: NodeRecord) -> str:
    """What a node ended of, when what ended it was refusals (FR-004).

    `ergane build status` prints `terminal_reason`, and "answered with something
    it never offered" is a different fact from "the operator killed it" — the
    difference the fall-through erased.
    """
    refused = ", ".join(record.refused_resolutions)
    offered = ", ".join(record.offered_choices) or "nothing"
    return (
        f"escalation answered with {len(record.refused_resolutions)} resolution(s) "
        f"it never offered: {refused} (offered: {offered})"
    )


def _bound_sentence(bound: "ExhaustedBound | None") -> str | None:
    """The ladder's line about which bound ended a node, or nothing (095-US3).

    The whole of this function is `describe`: the sentence is composed where the
    decision is, so the page and the ladder cannot disagree about which bound ran
    out or what it was set to (FR-008, plan trap 5). `None` passes straight
    through — an escalation the ladder did not exhaust names no bound.
    """
    return None if bound is None else bound.describe()


def _landing_exhausted_bound(
    *, retry_grants_work: bool, recovery_cycles: int, max_recovery_cycles: int,
    reoffer: bool = False,
) -> ExhaustedBound | None:
    """The landing's own exhausted bound, or `None` when no dial was reached.

    The landing escalation's answer to 095's, computed where the exhaustion is
    decided rather than inside `_escalate_landing` — only the caller holds the
    history and the budget, which is why `retry_grants_work` is a parameter
    there too. The dial is `max_recovery_cycles` (`LandingConfig`, not
    `VerificationConfig`): `exhausted_bound` the function reads a verification
    config, can only ever name one of four verification dials, and opens by
    asking `next_action`, which answers `ESCALATE` for nothing that has passed
    verification — so calling it on this path returns `None` and a page naming
    no bound, the exact wrong shape this must not ship.

    `None` rides the same rule the verification side does, in the opposite
    direction: the bound names a dial *spent*, and a caller still holding a
    cycle — or paging for a reason that is not an exhaustion at all, as the
    futile re-enqueue does — has not reached the dial and must not report it.
    The caller's own `retry_grants_work` predicate is that fact already, so the
    two answers come from one reading of the budget and cannot disagree.

    D-129: a page that can offer the verified tree again (`reoffer`) still names
    the spent dial, and does not call a grant futile, because its grant is not
    another recovery cycle.
    """
    if retry_grants_work:
        return None
    return ExhaustedBound(
        dial="max_recovery_cycles",
        value=max_recovery_cycles,
        note=(
            "the landing's recovery allowance is spent, so no further automatic "
            "recovery will run"
        ) if reoffer else (
            "the landing's recovery allowance is spent: the recovery cycle ran "
            "and the queue rejected it again. Another cycle buys another "
            "rejection of the same tree — grant one only to see it fail again"
        ),
    )


def _now() -> str:
    """The workflow's own clock, in the factory's one timestamp spelling.

    `workflow.now()` rather than `datetime.now()`: a replayed workflow has to
    stamp a row with the same instant the first run did.
    """
    return _iso(workflow.now())


def _iso(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds").replace("+00:00", "Z")
