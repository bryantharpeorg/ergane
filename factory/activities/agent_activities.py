"""The activity surface of dispatch: resolve, prepare, run, salvage, remove.

`factory/workgraph/` is a library — a validator, a git wrapper, an adapter. This
module is where those become things a workflow can call, which means it owns the
two concerns the library deliberately does not: reading the world at a known
moment, and turning a library exception into an error the interpreter can branch
on without reading prose.

The activities are one node's life, in order. `resolve_graph` reads
`personas.yaml` once per epic and hands back a snapshot, so an operator editing
the registry mid-epic changes the *next* epic — the same discipline 002 applies
to criteria; `resolve_persona` is that read for the one role no node names, the
judge, which needs an alias and a key of its own without being routed to.
`prepare_worktree` opens (or re-opens) the node's one worktree.
`run_agent_attempt` is the only place an agent runs. `read_worktree_diff` is the
one place the resulting patch is read, because the workflow that hands it to the
judge may touch nothing itself. `salvage_worktree` and `remove_worktree` are the
terminal pair constitution VI requires on every path out, in that order.

Four things decided here rather than in the library:

- **Where `.factory/` is.** The library takes a root; the activities resolve one,
  from `FACTORY_ROOT` or the documented default. Everything that reads this state
  — the operator, the next worker, the sweep — has to agree with the writer about
  the location, so there is exactly one function that answers the question.

- **Which failures are worth a retry.** A graph the registry cannot resolve, a
  declared standards document that is not in the worktree, an agent binary that
  is not on the host: all non-retryable, because re-running reproduces them
  exactly and the ladder's budget exists for proxies and worktrees, not for
  typos. A git command that failed stays retryable — a lock, a full disk and a
  slow filesystem are all things a second attempt fixes.

- **What a rejection says.** `GRAPH_INVALID` carries the validator's message
  verbatim, and that message names the offending node. An operator holding a
  ten-node epic needs the offender, not "invalid workgraph". There is one error
  type for every way a graph can fail to resolve, including an unreadable
  registry, because the workflow's response to all of them is identical — the
  epic does not start — and the message already says which file to go and edit.

- **How a kill reports itself.** Cancellation is how `kill_epic` reaches a
  running agent. The adapter kills the process group and archives the evidence
  before it re-raises; this module turns that into a `CancelledError` carrying
  the `AdapterResult` in its details, so the workflow's kill sequence records the
  KILLED classification the adapter *observed* rather than inferring it from the
  fact that it asked. Temporal still sees a cancelled activity, which is what
  makes the kill visible in the epic's history.

`load_prompt_sources` is the odd one out: a pure read, no worktree, no agent. It
exists so `factory/workgraph/prompt.py` can stay pure (FR-006, R9) — text in,
prompt out — with every file read on this side of the activity boundary.

No credential is read here. The per-attempt virtual key arrives inside the
`AttemptContext` the workflow assembled and goes no further than the child
environment the adapter builds; `LITELLM_MASTER_KEY` and `TELEGRAM_BOT_TOKEN`
sit in the same worker environment and have no path into any of these calls
(constitution V).
"""

from __future__ import annotations

import asyncio
import logging
import os
import subprocess
import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable

from temporalio import activity
from temporalio.exceptions import ApplicationError, CancelledError

from factory.verify.models import FrozenCompleteInput, ReviewBinding, CompleteInputEvidence, CompleteInputRefused

from factory.activities.usage_activities import open_client
from factory.activities.notify_activities import (
    close_attempt_questions,
    ferry_read_answer,
    ferry_send_question,
    send_attempt_notice,
)
from factory.config import (
    ConfigError,
    Persona,
    effective_route,
    load_personas,
    with_target_personas,
)
from factory.supervision import worker_readiness
from factory.usage.models import Termination, UsageSnapshot
from factory.verify.factory_yaml import (
    MANIFEST_NAME,
    FactoryConfigError,
    load_factory_config,
    resolve_manifest_path,
)
from factory.verify.models import CriteriaSet
from factory.verify.question import TranscriptReadError, detect_operator_question
from factory.workgraph import worktree as worktrees
from factory.workgraph.adapter import (
    ATTEMPT_ARCHIVE_ENV,
    CODEX_STDERR_NAME,
    DEFAULT_HEARTBEAT_INTERVAL_S,
    SESSION_ID_REFUSAL_MARKER,
    STDOUT_LOG_NAME,
    AdapterError,
    adapter_for,
    home_path,
    transcript_dir,
)
from factory.workgraph.codex_events import (
    EvidenceCompleteness,
    FatalSource,
    typed_auth_refusal,
)
from factory.workgraph.models import (
    AdapterResult,
    AttemptContext,
    ResolvedNode,
    ResolvedPersona,
    RoutingSnapshot,
    STANDARDS_SOURCE_LANDING,
    STANDARDS_SOURCE_PINNED,
    StandardsResolution,
    WorkGraph,
    WorkGraphError,
    WorkNode,
    resolve_timeout_s,
    validate_workgraph,
)
from factory.env import (
    ERGANE_ROOT_ENV,
    FACTORY_ROOT_ENV,
    resolve_env_path,
)
from factory.workgraph.progress import AttemptProgress
from factory.workgraph.worktree import (
    DEFAULT_FACTORY_ROOT,
    PreparedWorktree,
    SpecRevisionProof,
    WorktreeError,
    WorktreeOwnershipError,
)
from factory.verify.models import RefConflictInfo

#: Where the salvage mirror's outcome goes. A mirror failure is reported rather
#: than raised (047 FR-002), so this log line is the only place an operator
#: learns that a terminated node's work is still on one disk.
logger = logging.getLogger(__name__)

#: The activity error type for a graph that must not dispatch (FR-002): an
#: unknown persona, a persona resolving no timeout, a dangling dependency, a
#: cycle, or a registry the loader refuses. Always non-retryable — the graph and
#: the registry are both files, and reading them again a second later gives the
#: same answer.
GRAPH_INVALID = "GRAPH_INVALID"

#: The activity error type for a `factory.yaml` that declares a standards
#: document the worktree does not have (R11). A config error, caught before a key
#: is issued rather than by an agent told to read a file that is not there.
STANDARDS_MISSING = "STANDARDS_MISSING"

#: The activity error type for a git operation that failed. Retryable: a lock, a
#: full disk and a slow filesystem are all things a second attempt fixes, and a
#: worktree the worker could not reach this second is the workflow's retry budget
#: to spend, not the ladder's.
WORKTREE_FAILED = "WORKTREE_FAILED"

SPEC_REVISION_PROOF_FAILED = "SPEC_REVISION_PROOF_FAILED"

#: The activity error type for a node directory that belongs to a different
#: clone than the dispatch names (107 FR-003), or to none. Never retryable, and that is the
#: whole reason it is not `WORKTREE_FAILED`: two repositories disagreeing about
#: who owns a directory is deterministic, so the retry budget above would spend
#: three attempts arriving at the same refusal, interleaved with Temporal's own
#: retry noise, over a fault only an operator can clear.
WORKTREE_OWNERSHIP_MISMATCH = "WORKTREE_OWNERSHIP_MISMATCH"

#: Names the dispatch that owns the `attempt-<n>` directories beside it.
DISPATCH_MARKER_NAME = ".dispatch"

#: How long each remote call that retires a merged node's branch may take. The
#: node reads as merged only once the activity returns, and three calls at git's
#: own bound outlast the activity's.
RETIRE_REMOTE_TIMEOUT_S = 30

#: The activity error type for an agent that could not be started at all — no
#: such adapter, or no such binary on the worker host. Distinct from a non-zero
#: exit, which is an `AGENT_ERROR` termination and ordinary ladder input.
AGENT_LAUNCH_FAILED = "AGENT_LAUNCH_FAILED"

# 195-US4: readiness is a pre-agent launch refusal, but it names its own
# boundary so the workflow can avoid a launch retry without inventing an
# ordinary failed attempt.
BUILDER_READINESS_REFUSAL = "BUILDER_READINESS_REFUSAL"

#: The activity error type for authored text the prompt cannot be assembled
#: without (contracts/prompt-assembly.md): a missing input is a loud dispatch
#: failure, never an omitted section.
PROMPT_SOURCE_MISSING = "PROMPT_SOURCE_MISSING"

#: Where the worker host keeps worktrees, transcripts and pid files when it does
#: not say otherwise. One override, one default, one resolver (`factory_root`).
FACTORY_ROOT_ENV = FACTORY_ROOT_ENV  # re-export for existing callers
ERGANE_ROOT_ENV = ERGANE_ROOT_ENV  # re-export for tests and callers

#: How often a running attempt tells Temporal it is alive. At module scope so a
#: test can shrink it without waiting out a production-sized interval, and read
#: at call time so shrinking it works at all.
HEARTBEAT_INTERVAL_S = DEFAULT_HEARTBEAT_INTERVAL_S

#: The epic's authored text, under `<specs_root>/<feature>/`. `spec.md` is the
#: system of record for intent (D-023); the other two are the clarified context
#: set and the node's task slice.
SPEC_FILENAME = "spec.md"
PLAN_FILENAME = "plan.md"
TASKS_FILENAME = "tasks.md"


def factory_root() -> Path:
    """The worker host's state directory (plan.md § Storage).

    Always absolute. With no override it is `.ergane/` under the worker's working
    directory, made absolute here because git runs in the target clone and would
    resolve a relative path there.  Honors the legacy `FACTORY_ROOT` env name and
    reports it once per process.
    """
    root, _choice, _source = worktrees.resolve_factory_root(FACTORY_ROOT_ENV)
    return root


def _usage_reader(key: str) -> Callable[[], Awaitable[UsageSnapshot]]:
    """A spend read for `key`, one client per call (plan US1, R9).

    The adapter's monitor reads usage on its own `poll_interval_s` cadence and
    carries the newest snapshot as heartbeat details; this is the production
    closure the workflow's poll activity used to be. It reads the attempt's
    virtual key through the proxy's master-key client, opens and closes a client
    per read so a long attempt does not hold a connection open, and stamps the
    snapshot with the moment it was true — a value teardown may record hours
    later is only honest if its staleness is visible.

    A failure raises the client's own `LiteLLMError`; the adapter isolates it so
    a dead spend read never kills the beat.
    """
    async def read() -> UsageSnapshot:
        client = open_client()
        try:
            spend_usd = await client.get_spend(key)
        finally:
            await client.aclose()
        return UsageSnapshot(
            spend_usd=spend_usd,
            captured_at=datetime.now(timezone.utc)
            .isoformat(timespec="seconds")
            .replace("+00:00", "Z"),
        )

    return read


def _ferry_sender(
    context: AttemptContext,
) -> Callable[[str], Awaitable[str]] | None:
    """The ferry's send callable, bound to this attempt's identity (008-US3).

    Closes over the workflow id (the activity's own info), the epic/node/attempt
    the question is attributed to (FR-002), and the question text the agent
    writes — so the monitor loop calls one argument (the text) and the rest is
    already pinned. Returns ``None`` when the workflow id is unavailable (a
    bare-`ActivityEnvironment` test with no info), so the ferry degrades to the
    US1-only path rather than raising: a sender that cannot attribute a question
    ships nothing, and the agent degrades to the marker path if the window
    elapses (FR-009).
    """
    workflow_id = activity.info().workflow_id if activity.in_activity() else None
    if workflow_id is None:
        return None

    async def send(question_text: str) -> str:
        return await ferry_send_question(
            workflow_id,
            context.epic_id,
            context.node_id,
            context.attempt,
            question_text,
        )

    return send


def _inert_notifier(
    context: AttemptContext,
) -> Callable[[AttemptProgress, int], Awaitable[None]]:
    """Tells the operator, once, that this attempt has gone quiet.

    It names what the operator can do and does none of it: a quiet agent may be
    thinking, and ending it would lose the work it has not committed.
    """

    async def tell(progress: AttemptProgress, pid: int) -> None:
        minutes = progress.quiet_s() // 60
        notice = (
            f"{context.epic_id}/{context.node_id} attempt {context.attempt} has shown no "
            f"output, transcript or CPU activity for {minutes}m. It may be hung. Nothing "
            "was stopped: it runs until its own time limit of "
            f"{context.timeout_s // 60}m. To end only this attempt, end process {pid} "
            f"where the worker runs. `ergane build kill {context.epic_id}` ends the epic."
        )
        logger.warning("%s", notice)
        await send_attempt_notice(notice, f"{context.epic_id}/{context.node_id}")

    return tell


# --- resolve_graph (the registry snapshot) ------------------------------------


@activity.defn
async def resolve_graph(graph: WorkGraph) -> list[ResolvedNode]:
    """Read the persona registry against the graph, once, at epic start.

    Returns one `ResolvedNode` per node in declaration order (R10), each carrying
    the model alias, the issued key's model list, the write scope and the
    resolved timeout. The node travels through untouched: what was validated is
    what dispatches.

    The first node also carries the typed graph-bound routing snapshot, including
    independently declared judge/recovery roles, from this same validated read.
    Read-only — no filesystem beyond `personas.yaml` and the target's own
    persona file beside it (`with_target_personas`), no git or target repo.
    Temporal records the result; replay never re-resolves these declarations.

    Raises non-retryable `GRAPH_INVALID`, naming the offending node, for anything
    that would leave a node undispatchable.
    """
    try:
        registry = with_target_personas(load_personas(), graph.target_repo)
    except ConfigError as exc:
        # The loader's message already names the registry file and the persona;
        # a graph whose registry will not load is as undispatchable as one with
        # a dangling edge, and the workflow's response to both is the same.
        raise _graph_invalid(str(exc)) from exc

    try:
        validate_workgraph(graph, registry)
    except WorkGraphError as exc:
        raise _graph_invalid(str(exc)) from exc

    resolved = [_resolve_node(node, registry[node.persona]) for node in graph.nodes]
    if resolved:
        snapshot = RoutingSnapshot(
            graph=graph,
            version=1,
            personas={name: _resolve_persona(name, entry, complete=True)
                      for name, entry in registry.items() if entry.model is not None},
        )
        resolved[0] = replace(resolved[0], routing_snapshot=snapshot)
    return resolved


def _resolve_node(node: WorkNode, persona: Persona) -> ResolvedNode:
    """One node with the registry read against it (data-model.md § ResolvedNode).

    `models` is primary-then-fallback with nothing invented for a persona that
    declares neither: it becomes the issued key's constraint list (001), so an
    alias appearing here that the persona did not name would widen what the
    attempt may call.
    """
    timeout_s = resolve_timeout_s(node, persona)
    if persona.model is None or timeout_s is None:
        # `validate_workgraph` has already rejected an unresolvable timeout, so
        # reaching here means a deterministic persona carrying a per-story
        # override: routable on paper, and with no model to dispatch under.
        raise _graph_invalid(
            f"node '{node.id}': persona '{node.persona}' runs no agent and names "
            "no model — a producing node cannot be routed to it (constitution VII)"
        )

    return ResolvedNode(
        node=node,
        model_alias=persona.model,
        models=[alias for alias in (persona.model, persona.fallback) if alias],
        write_scope=persona.write_scope.value,
        timeout_s=timeout_s,
        context_window=persona.context_window,
        reasoning_effort=persona.reasoning_effort,
        launch_allowance=persona.launch_allowance,
    )


def _graph_invalid(message: str) -> ApplicationError:
    return ApplicationError(message, type=GRAPH_INVALID, non_retryable=True)


# --- resolve_persona (the roles no node names) --------------------------------


@dataclass(frozen=True)
class ResolvePersonaInput:
    """One registry entry to resolve, by name."""

    persona: str


@activity.defn
async def resolve_persona(request: ResolvePersonaInput) -> ResolvedPersona:
    """Read one persona the graph does not name — the judge (constitution V).

    `resolve_graph` answers for nodes, and no node is routed to the judge: it
    scores what an implementer produced, on its own key and under its own alias.
    Called once at epic start for the same reason the graph is resolved there —
    an epic that cannot score its stories should fail before a key is spent
    discovering it, not four attempts in.

    The entry carries the persona's `agent` beside its alias (075-US1): whatever
    is routed by a `ResolvedPersona` runs an agent *and* a model, and an entry
    that answered only one of those questions is how an attempt came to be billed
    to the debugger while running the implementer's model (FR-002).

    Read-only and idempotent. Raises non-retryable `GRAPH_INVALID`, naming the
    persona, when the registry has no such entry or the entry names no model.
    """
    try:
        registry = load_personas()
    except ConfigError as exc:
        raise _graph_invalid(str(exc)) from exc

    persona = registry.get(request.persona)
    if persona is None:
        raise _graph_invalid(
            f"persona '{request.persona}' is not in the registry, so the work "
            "that needs it cannot be dispatched"
        )
    if persona.model is None:
        raise _graph_invalid(
            f"persona '{request.persona}' runs no agent and names no model — "
            "nothing can be dispatched to it (constitution VII)"
        )

    return _resolve_persona(request.persona, persona)


def _resolve_persona(name: str, persona: Persona, *, complete: bool = False) -> ResolvedPersona:
    """The shared conversion for legacy roles and the complete recorded read."""
    return ResolvedPersona(
        persona=name,
        model_alias=persona.model,
        models=[alias for alias in (persona.model, persona.fallback) if alias],
        agent=persona.agent,
        route=persona.route,
        reasoning_effort=persona.reasoning_effort,
        launch_allowance=persona.launch_allowance,
        timeout_s=persona.timeout_s,
        context_window=persona.context_window if complete else None,
        write_scope=persona.write_scope.value if complete else None,
        needs_worktree=persona.needs_worktree if complete else None,
        max_output_tokens=persona.max_output_tokens if complete else None,
    )


# --- prepare_worktree (FR-013, R11) -------------------------------------------


@dataclass(frozen=True)
class PrepareWorktreeInput:
    """Which node's worktree to open, and what the target repo demands be in it.

    `standards` is the `factory.yaml` path (R11) rather than its contents: the
    prompt points the agent at the document, and the agent reads it in the
    worktree. `None` means the repo declares nothing to obey, which is the
    ordinary case.
    """

    epic_id: str
    node_id: str
    target_repo: str
    standards: str | None = None


@activity.defn
async def prepare_worktree(request: PrepareWorktreeInput) -> PreparedWorktree:
    """Open the node's one worktree, creating it on first dispatch (FR-013).

    Idempotent across attempts and across activity re-runs: an existing worktree
    is returned untouched, with the base ref it was pinned to at creation, so an
    attempt opens the tree the previous attempt left behind.

    Raises non-retryable `STANDARDS_MISSING` when the target repo declares a
    standards document the worktree does not have, non-retryable
    `WORKTREE_OWNERSHIP_MISMATCH` when the node's directory is a worktree of a
    different clone, and retryable `WORKTREE_FAILED` when git itself refused.

    Runs in a worker thread: a first checkout of a large repository owns the wall
    clock for as long as it takes, and blocking the event loop would stall every
    other activity this worker is running.
    """
    try:
        prepared = await asyncio.to_thread(
            worktrees.ensure,
            request.target_repo,
            request.epic_id,
            request.node_id,
            factory_root=factory_root(),
        )
        prepared = replace(
            prepared,
            generated_paths=await asyncio.to_thread(
                worktrees.landing_generated_paths, request.target_repo
            ),
        )
    except WorktreeOwnershipError as exc:
        # Before the ordinary handler, because it is a `WorktreeError` too: the
        # discrimination is the type, so this clause has to see it first.
        raise ApplicationError(
            str(exc), type=WORKTREE_OWNERSHIP_MISMATCH, non_retryable=True
        ) from exc
    except WorktreeError as exc:
        raise ApplicationError(str(exc), type=WORKTREE_FAILED) from exc

    run_id = activity.info().workflow_run_id if activity.in_activity() else None
    if run_id is not None:
        await asyncio.to_thread(
            _set_aside_earlier_dispatch, request.epic_id, request.node_id, run_id
        )
    _require_standards(request, prepared)
    return prepared


def _set_aside_earlier_dispatch(epic_id: str, node_id: str, run_id: str) -> None:
    """Move what an earlier dispatch's attempts left out of this one's way.

    Transcripts and landing bodies are kept by attempt number, and a dispatch
    counts its attempts from 1, so the second dispatch of a node wrote over the
    first one's. They are moved into `dispatch-<run id>/` beside where they were,
    never deleted. Best effort: a story is not held up over an older one's logs.
    """
    root = factory_root()
    node_dirs = [root / tree / epic_id / node_id for tree in ("transcripts", "landing")]
    marker = node_dirs[0] / DISPATCH_MARKER_NAME
    try:
        earlier = marker.read_text(encoding="utf-8").strip() if marker.exists() else ""
        if earlier == run_id:
            return
        now = f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}"
        label = earlier or f"unknown-{now}"
        if any((node_dir / f"dispatch-{label}").exists() for node_dir in node_dirs):
            # An earlier move stopped halfway: what it moved is not to be mixed.
            label = f"{label}-{now}"
        for node_dir in node_dirs:
            attempts = sorted(node_dir.glob("attempt-*"))
            aside = node_dir / f"dispatch-{label}"
            if attempts:
                aside.mkdir()
            for attempt in attempts:
                attempt.rename(aside / attempt.name)
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(f"{run_id}\n", encoding="utf-8")
    except OSError as exc:
        logger.warning(
            "the transcripts an earlier dispatch of %s/%s left could not be set "
            "aside, and this one may write over them: %s",
            epic_id,
            node_id,
            exc,
        )


@dataclass(frozen=True)
class ProveSpecRevisionInput:
    """The snapshot and pinned tree whose bytes must agree."""

    criteria: CriteriaSet
    prepared: PreparedWorktree
    target_repo: str = ""


@activity.defn
async def prove_spec_revision(request: ProveSpecRevisionInput) -> SpecRevisionProof:
    """Turn the pinned base into an immutable revision only after content proof."""
    spec_path = request.criteria.source_path
    source = Path(spec_path)
    if source.is_absolute() and request.target_repo:
        try:
            spec_path = str(source.relative_to(Path(request.target_repo).resolve()))
        except ValueError as exc:
            raise ApplicationError(
                f"spec source path is outside the target repository: {source}",
                type=SPEC_REVISION_PROOF_FAILED,
                non_retryable=True,
            ) from exc
    try:
        return await asyncio.to_thread(
            worktrees.prove_spec_revision,
            request.prepared.path,
            base_ref=request.prepared.base_ref,
            spec_path=spec_path,
            spec_fingerprint=request.criteria.source_sha256,
        )
    except WorktreeError as exc:
        raise ApplicationError(str(exc), type=SPEC_REVISION_PROOF_FAILED, non_retryable=True) from exc


def _require_standards(
    request: PrepareWorktreeInput, prepared: PreparedWorktree
) -> None:
    """Refuse a dispatch whose declared standards document is not there (R11).

    Checked in the worktree the agent will actually see rather than in the clone
    it was branched from: those differ the moment a node's own attempt touches
    the file. The message names both the path and the node, because either one of
    them may be the thing that is wrong.
    """
    if not request.standards:
        return

    document = Path(prepared.path) / request.standards
    if document.is_file():
        return

    raise ApplicationError(
        f"node '{request.node_id}': {MANIFEST_NAME} declares "
        f"standards '{request.standards}', which is not in the node's worktree "
        f"(looked for {document})",
        type=STANDARDS_MISSING,
        non_retryable=True,
    )


# --- run_agent_attempt (the one place an agent runs) --------------------------


def derive_session_id(issued_id: str, attempt: int) -> str:
    """The runner-visible session id for one execution of the agent activity.

    A pure function of the workflow-issued id and the activity execution attempt
    (107 FR-012): attempt 1 returns the issued id unchanged, so every existing
    archive name, transcript path and status reading is untouched for the runs
    that never retry; any later attempt returns a different, deterministically
    derived, syntactically valid UUID. `uuid5` is deterministic and derives from
    values already in the frame, and the runner rejects a malformed id before it
    rejects a duplicate one (plan R8). The workflow computes nothing new, so the
    replay property is preserved by construction (traps 9 and 10).
    """
    if attempt <= 1:
        return issued_id
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{issued_id}:{attempt}"))


def _activity_execution_identity(
    info: Any, context: AttemptContext, execution_attempt: int
) -> worker_readiness.ExecutionIdentity:
    """Bind activity provenance from the SDK 1.31 supported field contract."""
    if info is None:
        return worker_readiness.ExecutionIdentity(
            invocation_id=str(context.invocation_id),
            workflow_id="activity",
            run_id=str(context.session_id),
            node_id=str(context.node_id),
            activity_delivery_id=str(execution_attempt),
        )
    if info.workflow_run_id is None:
        raise ValueError("activity workflow run id is unavailable")
    if info.workflow_id is None:
        raise ValueError("activity workflow id is unavailable")
    return worker_readiness.ExecutionIdentity(
        invocation_id=str(context.invocation_id),
        workflow_id=str(info.workflow_id),
        run_id=str(info.workflow_run_id),
        node_id=str(info.activity_id or context.node_id),
        activity_delivery_id=str(execution_attempt),
    )


@activity.defn
async def run_agent_attempt(context: AttemptContext) -> AdapterResult:
    """Run one agent attempt to its end, whatever that end is (D-018, FR-005).

    Returns the termination class and the archived transcript directory, and
    nothing else: the diff is read from the worktree and usage from the ledger,
    and nothing the agent *said* reaches node state (FR-012).

    Beats roughly every `HEARTBEAT_INTERVAL_S` while the agent works, which is
    what keeps a multi-hour attempt alive in Temporal's eyes and what makes a
    cancellation land within one interval instead of at the deadline.

    On cancellation the adapter has already ended the process group and archived
    the evidence; this re-raises as `CancelledError` carrying the `AdapterResult`
    so the kill sequence records the classification the adapter observed. Raises
    non-retryable `AGENT_LAUNCH_FAILED` when there was no agent to run.
    """
    root = factory_root()
    if not Path(context.home_path).is_absolute():
        # The workflow cannot know this worker's root, so it sends the default
        # one's name, and that would be made wherever the worker was started.
        context = replace(
            context, home_path=str(home_path(root, context.epic_id, context.node_id))
        )
    from datetime import datetime, timezone
    usage_started_at = datetime.now(timezone.utc).isoformat()
    usage_completed = False
    # The engine's log is all a container's operator has, so every attempt says
    # where it is and how it ended. Never what the agent said, was told or holds.
    logged_as = f"{context.epic_id}/{context.node_id} attempt {context.attempt}"
    evidence = transcript_dir(
        root, context.epic_id, context.node_id, context.attempt
    ).absolute()
    ending = "unfinished"
    ended: AdapterResult | None = None
    # An execution whose worker died may have asked something. Its agent is gone.
    close_attempt_questions(context.epic_id, context.node_id, context.attempt)
    try:
        # 107 FR-012: the runner-visible session id is derived once, here, from
        # the workflow-issued id and this execution's attempt number. The first
        # execution keeps the issued id; a retry gets a different, deterministic
        # UUID, so the one relaunch the retry policy exists to provide can start
        # instead of colliding with the id the first execution already used. The
        # frozen context is replaced once and passed down, so the invocation
        # argument and the transcript archive lookup read the same derived id
        # and cannot disagree (plan R9). The workflow's two issuance sites are
        # untouched — the replay property is preserved because the workflow
        # computes nothing new (traps 9 and 10).
        execution_attempt = activity.info().attempt if activity.in_activity() else 1
        derived = derive_session_id(context.session_id, execution_attempt)
        if derived != context.session_id:
            context = replace(context, session_id=derived)
        if (getattr(context, "launch_allowance", None) is not None
            or getattr(context, "codex_owner", None) is not None):
            from factory.workgraph.builder_allowance import validate_owner_binding
            try:
                validate_owner_binding(root, context)
            except (OSError, ValueError, TypeError) as error:
                raise ApplicationError("bounded builder owner changed before readiness",
                                       type=BUILDER_READINESS_REFUSAL, non_retryable=True) from error
        if context.readiness_requirements is not None:
            info = activity.info() if activity.in_activity() else None
            try:
                # On a thread: one runner is checked by running its own CLI, and
                # every other agent's heartbeat would wait for the answer.
                receipt = await asyncio.to_thread(
                    worker_readiness.check_builder_requirements,
                    context.readiness_requirements,
                    context,
                    owner_state=context.owner_admission,
                    delivery_id=str(execution_attempt),
                    execution=_activity_execution_identity(
                        info, context, execution_attempt
                    ),
                )
            except Exception as exc:
                raise ApplicationError(
                    f"builder readiness refused before adapter launch: {exc}",
                    type=BUILDER_READINESS_REFUSAL,
                    non_retryable=True,
                ) from exc
            refusal = worker_readiness.builder_readiness_refusal(receipt)
            try:
                worker_readiness.persist_builder_receipt(root, receipt)
            except OSError as exc:
                raise ApplicationError(
                    f"builder readiness receipt could not be recorded: {exc}",
                    type=BUILDER_READINESS_REFUSAL,
                    non_retryable=True,
                ) from exc
            if refusal is not None:
                raise ApplicationError(
                    refusal,
                    type=BUILDER_READINESS_REFUSAL,
                    non_retryable=True,
                )
        # The launch backend is resolved from the target repo's `runtime:` key
        # by the adapter itself (011-US2). Nothing overrides it here: an
        # unconditional assignment on this line pinned every production attempt
        # to the host launch for the whole of 011, while US3/US4/US5 proved a
        # boundary no dispatch could reach. Tests that need the host launch
        # declare `runtime: host` in their fixture manifest and get it through
        # the same resolution production uses.
        #
        # 154-US3 (FR-005): the adapter is the one the persona's registry entry
        # named — frozen onto this attempt as `agent` at dispatch (154-US1) and
        # validated against the adapter registry at load (154-US2). No default
        # here: an attempt whose payload predates the field refuses at the seam
        # (constitution IX), as the AGENT_LAUNCH_FAILED the `except` below
        # already speaks, rather than silently running an agent nobody chose.
        adapter = adapter_for(context.agent)
        logger.info(
            "%s: %s starting on the %s route with model %s; transcript in %s",
            logged_as,
            context.agent,
            effective_route(context.route, context.agent),
            context.model_alias,
            evidence,
        )
        result = await adapter.run_attempt(
            context,
            factory_root=root,
            heartbeat=activity.heartbeat,
            heartbeat_interval_s=HEARTBEAT_INTERVAL_S,
            read_usage=_usage_reader(context.virtual_key),
            # 008-US3: the in-attempt ferry. An agent that asks mid-flight writes
            # a `question` file to its archive directory; these callables ship it
            # up (record + page, the same `send_question` path US1 takes) and
            # poll the store for the operator's reply. Both are isolated by the
            # adapter so a dead ferry call never kills the liveness beat (FR-009).
            # The workflow id is the activity's own info — the same id the US1
            # terminal path puts on the `SendQuestionInput` — so a ferried
            # question is attributed to the same workflow that would have asked
            # it at the end.
            send_ferry_question=_ferry_sender(context),
            read_ferry_answer=ferry_read_answer,
            tell_inert=_inert_notifier(context),
        )
        # 107 FR-014: a launch the runner refused because the identifier was
        # already in use arrives as an ordinary AGENT_ERROR with the refusal on
        # stdout. Classify that marker as a named launch refusal — the existing
        # non-retryable launch-failure error type, quoting the runner's own line
        # — never as a missing transcript, and never as a new `Termination`
        # member (plan R13). The auth classifier below *returns* a reclassified
        # result; this one *raises*. Raised first because the launch-refusal
        # marker is also on Claude's declared tuple: a classification that ran
        # ahead would reclassify the attempt AUTH_FAILURE and this non-retryable
        # raise would never fire.
        _raise_if_launch_refused(context, result)
        # 155-US2 (FR-005): the CLI refused its credential. Which strings read
        # as that refusal is the adapter's declaration (`_refusal_markers`,
        # 154's per-CLI seam — Claude's two measured stdout markers, Codex's
        # measured stderr 401); interpreting them is this activity's (FR-012).
        # The reclassification is what keeps a refused run from reading as a
        # silent diffless success — 070's lesson, second runner over.
        result = _classify_auth_failure(adapter, result)
        # A provider that refused every request for a limit never ran the story.
        result = _classify_provider_limit(adapter, context, result)
        result = _attach_output_limit_detail(adapter, context, result)
        # 095-US1 FR-001: an attempt the adapter classified structurally as
        # pre-agent gets the dying process's own line attached to it, for the
        # operator and for nothing else. Enrichment, strictly after
        # classification: the termination above was decided without reading a
        # byte of this, so a message no release has printed yet changes what an
        # operator is told and never what the attempt *is* (plan trap 1).
        result = _attach_pre_agent_detail(result)
        usage_completed = result.termination == Termination.COMPLETED
        ended = result
        ending = result.termination.value
        return result
    except asyncio.CancelledError:
        ending = Termination.KILLED.value
        raise CancelledError(
            f"attempt {context.attempt} of {context.epic_id}/{context.node_id} "
            "was cancelled; the agent's process group is dead and its evidence "
            "is archived",
            AdapterResult(
                termination=Termination.KILLED,
                transcript_path=str(
                    transcript_dir(
                        root, context.epic_id, context.node_id, context.attempt
                    )
                ),
            ),
        ) from None
    except AdapterError as exc:
        # No adapter, or no binary: the worker host is misconfigured, and the
        # ladder must not spend one of the node's attempts discovering that.
        ending = AGENT_LAUNCH_FAILED
        raise ApplicationError(
            str(exc), type=AGENT_LAUNCH_FAILED, non_retryable=True
        ) from exc
    except Exception as exc:
        # A refused launch is an `ApplicationError`, and its type is the ending.
        ending = getattr(exc, "type", None) or type(exc).__name__
        raise
    finally:
        logger.info("%s: ended %s; transcript in %s", logged_as, ending, evidence)
        close_attempt_questions(
            context.epic_id, context.node_id, context.attempt,
            handed_on=lambda: _ended_on_its_question(ended),
        )
        # Accounting must never turn a finished/cancelled agent into a retry.
        from factory.usage.runner import archive_execution_usage
        try:
            archive_execution_usage(root, context, usage_started_at, usage_completed)
        except (OSError, ValueError, TypeError):
            activity.logger.warning("Could not archive runner usage for %s/%s attempt %s",
                                    context.epic_id, context.node_id, context.attempt)


def _ended_on_its_question(ended: AdapterResult | None) -> bool:
    """Whether the workflow is about to give this attempt's question a workflow.

    The same scan the workflow orders next, under the same conditions. A transcript
    that cannot be read parks nothing, there or here.
    """
    if ended is None or ended.usage_window_spent or not ended.transcript_path:
        return False
    try:
        return detect_operator_question(Path(ended.transcript_path)) is not None
    except (TranscriptReadError, ValueError):
        return False


def _classify_auth_failure(adapter: Any, result: AdapterResult) -> AdapterResult:
    """Reclassify a typed or declared combined-log credential refusal.

    Codex now has typed JSONL evidence. When that evidence identifies a fatal
    error and its matching `turn.failed` terminal, it is terminal for this
    decision: a non-authentication body that quotes a marker never falls back to
    a substring scan, and an authentication body is accepted only as the exact
    matching pair. Claude has no event stream, so its measured combined-log
    declaration remains the compatibility path.

    No route gate: the refusal is a fact about the CLI's credential, and the
    measured Codex marker appears on every route's 401 (plan trap 2). The
    adapter that ran declared the markers — a CLI whose refusal shape differs
    declares its own; nothing here knows a stream by name.
    """
    if result.termination not in (Termination.AGENT_ERROR, Termination.PRE_AGENT_FAILURE):
        return result
    if not result.transcript_path:
        return result

    evidence = _codex_evidence_for_result(adapter, result)
    if evidence is not None and (evidence.thread_id or evidence.fatal_events):
        typed = _typed_codex_auth_outcome(
            evidence, _declared_refusal_markers(adapter), result.termination
        )
        if typed is None:
            return result
        return replace(result, termination=typed)

    archive = Path(result.transcript_path)
    # A CLI that keeps stderr separate names its own file, and prints its refusal
    # there. Its `stdout.log` is the agent's own last message, which may quote the
    # words without having been refused (275 FR-008). One that names none has a
    # combined log, beside the Codex file the scanner has always read.
    separate_stderr = getattr(adapter, "raw_stderr_name", None)
    log_paths = (
        [archive / separate_stderr]
        if separate_stderr is not None
        else [archive / STDOUT_LOG_NAME, archive / CODEX_STDERR_NAME]
    )
    log_text = ""
    for log_path in log_paths:
        try:
            log_text += log_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
    markers = _declared_refusal_markers(adapter)
    if not any(marker in log_text for marker in markers):
        return result

    return replace(result, termination=Termination.AUTH_FAILURE)


def _classify_provider_limit(
    adapter: Any, context: AttemptContext, result: AdapterResult
) -> AdapterResult:
    """An attempt whose provider answered nothing but a limit was never the story's.

    The structural pre-agent test cannot see it: a CLI retries a 429 for minutes,
    past `PRE_AGENT_WINDOW_S`, and Claude Code writes its session file whether or
    not a model ever answered. So the adapter that ran reads its CLI's own record
    of the ending. Only an attempt with no answer in it is reclassified, which is
    what keeps the pre-agent note true. A limit reached after the agent had worked
    leaves the termination alone, and an adapter that declares no such reader is
    unchanged.

    When the limit is the account's own usage window, the result also says so and
    says when it resets, whether or not the agent had worked: the same launch
    succeeds once it has, so the workflow waits instead of judging the attempt.
    """
    read_limit = getattr(adapter, "_provider_limit", None)
    if (
        read_limit is None
        or result.termination
        not in (Termination.AGENT_ERROR, Termination.PRE_AGENT_FAILURE)
        or not result.transcript_path
    ):
        return result
    limit = read_limit(context, Path(result.transcript_path))
    if limit is None or (limit.answered and not limit.window_spent):
        return result
    return replace(
        result,
        termination=(
            result.termination if limit.answered else Termination.PRE_AGENT_FAILURE
        ),
        detail=limit.line[:PRE_AGENT_DETAIL_LIMIT],
        usage_window_spent=limit.window_spent,
        limit_reset_time=limit.resets_at,
    )


def _attach_output_limit_detail(
    adapter: Any, context: AttemptContext, result: AdapterResult
) -> AdapterResult:
    """Say so when a reply too long for its setting is what ended the attempt.

    Its gates then report whatever a half-made tree reports, and only the session
    file holds the cause. The attempt stays what it was: the agent did run, and
    the ladder judges what it left. An adapter with no such reader is unchanged.
    """
    read_cut_off = getattr(adapter, "_output_limit", None)
    if (
        read_cut_off is None
        or result.termination != Termination.AGENT_ERROR
        or result.detail
        or not result.transcript_path
    ):
        return result
    line = read_cut_off(context, Path(result.transcript_path))
    if not line:
        return result
    # The CLI names its own variable, which a worker's environment never carries
    # into the attempt. The registry field is what an operator can set.
    return replace(
        result,
        detail=(
            f"{line[:PRE_AGENT_DETAIL_LIMIT]} (the persona registry's "
            f"max_output_tokens sets it for this builder)"
        ),
    )


def _typed_codex_auth_outcome(
    evidence: Any, markers: tuple[str, ...], unchanged: Termination
) -> Termination | None:
    """Answer from one adjacent typed fatal pair, or None when unconclusive.

    The measured fatal family is two events: the top-level `error` and the
    `turn.failed` whose error message repeats it. Diagnostic error items are
    not fatal events, and a later unrelated terminal is not the same failure.
    A complete pair is enough to decide: a marker match is a refusal, while any
    other matched fatal pair stays an ordinary failure even when its body quotes
    a historical refusal.
    """
    refused = typed_auth_refusal(evidence, markers)
    return None if refused is None else (Termination.AUTH_FAILURE if refused else unchanged)


def _codex_evidence_for_result(adapter: Any, result: AdapterResult):
    """Read the current typed evidence through the adapter's own seam.

    Claude has no event stream and therefore no such seam. Codex's seam already
    owns the archive path and the decoder; this activity does not duplicate that
    file contract or scan stderr as event evidence.
    """
    read_evidence = getattr(adapter, "_current_evidence", None)
    if read_evidence is None:
        return None
    return read_evidence({ATTEMPT_ARCHIVE_ENV: result.transcript_path})


def _declared_refusal_markers(adapter: Any) -> tuple[str, ...]:
    """The refusal markers the adapter that ran declared, empty when it names none.

    The per-CLI surface is an inner seam (154-US4): an object outside it — a
    stub, a test double — has no `_refusal_markers` to call, and an absent
    declaration answers "no markers", never a default set. The seam exists so
    this activity never hardcodes a CLI's refusal shape (FR-005); a fallback
    here would quietly restore the coupling the seam removed.
    """
    declared = getattr(adapter, "_refusal_markers", None)
    if declared is None:
        return ()
    return tuple(declared())


def _raise_if_launch_refused(context: AttemptContext, result: AdapterResult) -> None:
    """Raise a named launch refusal when the runner refused the session id.

    The runner's already-in-use refusal (107 FR-014) arrives as an ordinary
    `AGENT_ERROR` — the binary exists, it started, and it exited 1 — with the
    refusal on stdout. Detecting that marker here, on the success path beside the
    existing `except AdapterError`, turns the attempt into the existing
    non-retryable `AGENT_LAUNCH_FAILED` error type, quoting the runner's own
    line, rather than a missing transcript. It is not a new `Termination` member:
    a launch the runner refused before the first token wrote no diff, so there is
    nothing to grade and no ladder attempt to spend (plan R13). An ordinary
    non-zero exit carrying no marker is left untouched — ordinary ladder input.
    """
    if result.termination != Termination.AGENT_ERROR:
        return
    if not result.transcript_path:
        return

    log_path = Path(result.transcript_path) / STDOUT_LOG_NAME
    try:
        log_text = log_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return
    if SESSION_ID_REFUSAL_MARKER not in log_text:
        return

    line = next(
        (ln for ln in log_text.splitlines() if SESSION_ID_REFUSAL_MARKER in ln),
        SESSION_ID_REFUSAL_MARKER,
    )
    raise ApplicationError(
        f"runner refused the launch for {context.epic_id}/{context.node_id}: "
        f"{line.strip()}",
        type=AGENT_LAUNCH_FAILED,
        non_retryable=True,
    )


#: How much of the dead process's own line is carried up to the operator. A
#: pre-agent failure's whole stdout was 73 bytes on the day this was measured;
#: the bound is here so that a process which died mid-flood puts a line on a
#: status screen rather than a screenful.
PRE_AGENT_DETAIL_LIMIT = 240


def _attach_pre_agent_detail(result: AdapterResult) -> AdapterResult:
    """Quote the dying process's last words on a pre-agent failure (FR-001).

    The adapter has already classified this attempt from its shape, so nothing
    read here can change what it is — which is exactly why reading it is safe.
    What the operator gets is the one line that names the cause: on 2026-08-28
    "Failed to authenticate: OAuth session expired and could not be refreshed",
    a sentence no classification could have produced and no summary would have
    preserved.

    The *last* non-empty line, because a CLI's banner comes first and its
    complaint comes last. An unreadable log is not an error: the note degrades to
    its context and its general remedy, which is still more than the diffless
    `agent_error` this replaces.

    A refusal the factory made before launching anything arrives with its own
    sentence, remedies included. No process died, so nothing is read over it.
    """
    if result.termination not in (Termination.PRE_AGENT_FAILURE, Termination.AUTH_FAILURE):
        return result
    if result.detail:
        return result
    if not result.transcript_path:
        return result

    typed_detail = _codex_typed_detail(result)
    if typed_detail:
        return replace(result, detail=typed_detail[:PRE_AGENT_DETAIL_LIMIT])

    log_path = Path(result.transcript_path) / STDOUT_LOG_NAME
    try:
        log_text = log_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return result

    lines = [line.strip() for line in log_text.splitlines() if line.strip()]
    if not lines:
        return result
    return replace(result, detail=lines[-1][:PRE_AGENT_DETAIL_LIMIT])


def _codex_typed_detail(result: AdapterResult) -> str:
    """The typed fatal message, bounded exactly like the plain-text detail."""

    evidence = _codex_evidence_for_result_from_path(result.transcript_path)
    if evidence is None or evidence.completeness is not EvidenceCompleteness.COMPLETE:
        return ""
    return evidence.fatal_events[-1].message if evidence.fatal_events else ""


def _codex_evidence_for_result_from_path(transcript_path: str):
    from factory.workgraph.adapter import CodexAdapter

    return CodexAdapter()._current_evidence(
        {ATTEMPT_ARCHIVE_ENV: transcript_path}
    )


# --- read_worktree_diff (what the judge scores) -------------------------------


@dataclass(frozen=True)
class ReadWorktreeDiffInput:
    """Which worktree to read the attempt's patch out of, and against what.

    The path rather than the epic/node pair, because the two callers that read
    this worktree in the same breath — 002's `run_gates` and `check_output` —
    take the path the workflow is already holding, and a second way of naming the
    same directory is a second thing that can disagree.

    `base_ref` is the prepared worktree's branch point (D-027): the judge scores
    everything the attempt changed since the node began, which an agent
    following the inner ralph contract has partly *committed* by now — a diff
    against HEAD would hand the judge everything except that work.
    """

    worktree_path: str
    base_ref: str
    complete_input: FrozenCompleteInput | None = None
    review_binding: ReviewBinding | None = None
    complete_evidence: CompleteInputEvidence | None = None
    #: The files whose changes are left out, as `prepare_worktree` read them from
    #: the landing branch (D-139). A complete-input read is whole and ignores them.
    generated_paths: tuple[str, ...] = ()


@activity.defn
async def read_worktree_diff(request: ReadWorktreeDiffInput) -> str:
    """Read what the attempt changed, for the judge to score (FR-001).

    The workflow decides and touches nothing, so this is the one place a
    worktree's patch is read. Read-only — the patch is assembled against a
    scratch index, never the worktree's own — and safe to retry.

    Raises retryable `WORKTREE_FAILED` when git could not read the worktree: an
    unreachable directory resembles an empty diff exactly, and handing the judge
    "the agent produced nothing" over a lost mount charges an infrastructure
    failure to the attempt.

    Runs in a worker thread: a patch over a large repository owns the wall clock
    for as long as git takes.
    """
    if request.complete_input is not None:
        from factory.verify.factory_yaml import check_complete_input
        from factory.verify.git_evidence import _tree_or_commit
        import hashlib
        try:
            await asyncio.to_thread(check_complete_input, request.complete_input,
                request.review_binding, worktree_path=request.worktree_path,
                runtime_root=factory_root())
            if request.review_binding.base_ref != request.base_ref or request.complete_evidence is None:
                raise CompleteInputRefused("complete input diff read proof/base is absent or foreign")
            patch = await asyncio.to_thread(worktrees.diff, request.worktree_path,
                base_ref=request.base_ref, strict=True)
            proof = request.complete_evidence
            revision = await asyncio.to_thread(_tree_or_commit, Path(request.worktree_path), 'worktree')
            if (proof.grant_digest != request.complete_input.digest
                or proof.binding != request.review_binding or proof.tested_revision != revision
                or proof.candidate_sha256 != hashlib.sha256(patch.encode()).hexdigest()):
                raise CompleteInputRefused("complete input candidate changed before diff read")
            await asyncio.to_thread(check_complete_input,
                request.complete_input, request.review_binding,
                candidate={'tested_revision': revision, 'candidate_sha256': proof.candidate_sha256},
                runtime_root=factory_root())
            return patch
        except CompleteInputRefused as exc:
            raise ApplicationError(str(exc), type=exc.kind, non_retryable=True) from exc
    try:
        return await asyncio.to_thread(
            worktrees.diff, request.worktree_path, base_ref=request.base_ref,
            generated_paths=request.generated_paths,
        )
    except WorktreeError as exc:
        raise ApplicationError(str(exc), type=WORKTREE_FAILED) from exc


# --- salvage_worktree / remove_worktree (constitution VI) ---------------------


@dataclass(frozen=True)
class SalvageWorktreeInput:
    """One terminal attempt, in the terms the salvage commit's subject needs.

    `termination` is the adapter's classification, travelling from the workflow
    to the one commit subject that will outlive `.factory/` (SC-004). It arrives
    as a `Termination` member rather than as a list of one-character strings
    because the enum is a `StrEnum` — see `factory/usage/models.py` for why that
    spelling is load-bearing on any field a workflow hands to an activity.
    """

    epic_id: str
    node_id: str
    termination: Termination
    attempt: int
    #: D-129: which re-offer of this attempt's unchanged tree this is. Nonzero
    #: makes a commit even of a clean tree already salvaged, because a forge
    #: runs its checks again only for a head it has not seen.
    reoffer: int = 0


@activity.defn
async def salvage_worktree(request: SalvageWorktreeInput) -> str:
    """Commit whatever the attempt left to the node's branch, mirror it, return the sha.

    Runs on every termination path before any cleanup (constitution VI), and
    commits an empty tree as readily as a dirty one so every terminal attempt is
    observable from the ref alone (SC-004). Idempotent per attempt: a re-run
    after an unrecorded success lands on the same commit.

    The commit is the durable artifact; the mirror is what gets it off this
    machine (047 US1), and the per-attempt ref is what keeps the sha this
    activity returns resolvable after the branch has moved on (047 US2). Both
    run after the commit and outside the conversion below, unconditionally —
    including on the retry path where `salvage` short-circuits, because a retry
    after a failed push is exactly when a mirror is worth running, and a record
    written only inside the commit branch would be skipped on the very path
    Temporal takes to re-make it. Their failures are returned as data and
    logged, never raised: an unreachable remote that failed this activity would
    turn a successful salvage into a failed one.

    Raises non-retryable `WORKTREE_OWNERSHIP_MISMATCH`, with nothing committed,
    when the node's directory is no longer its own checkout.

    The ref is written before the mirror so the mirror can carry it (FR-008).

    The return value stays a plain `str` (047 FR-005). Three call sites in
    `EpicWorkflow` already schedule this activity and discard what it answers;
    widening the payload or adding a fourth command would be a replay hazard for
    every in-flight epic, and nothing here needs one — a linked worktree already
    knows its own remote.
    """
    try:
        sha = await asyncio.to_thread(
            worktrees.salvage,
            request.epic_id,
            request.node_id,
            termination=request.termination,
            attempt=request.attempt,
            factory_root=factory_root(),
            reoffer=request.reoffer,
        )
    except WorktreeOwnershipError as exc:
        # The directory is no longer this node's worktree, and answers the same
        # on every retry. First, because it is a `WorktreeError` too.
        raise ApplicationError(
            str(exc), type=WORKTREE_OWNERSHIP_MISMATCH, non_retryable=True
        ) from exc
    except WorktreeError as exc:
        raise ApplicationError(str(exc), type=WORKTREE_FAILED) from exc

    recorded = await asyncio.to_thread(
        worktrees.record_salvage_ref,
        request.epic_id,
        request.node_id,
        attempt=request.attempt,
        sha=sha,
        factory_root=factory_root(),
    )
    logger.info(
        "salvage ref for %s/%s attempt %s: written=%s %s",
        request.epic_id,
        request.node_id,
        request.attempt,
        recorded.written,
        recorded.detail,
    )

    outcome = await asyncio.to_thread(
        worktrees.mirror_node_branch,
        request.epic_id,
        request.node_id,
        factory_root=factory_root(),
    )
    logger.info(
        "salvage mirror for %s/%s attempt %s: pushed=%s %s; refs pushed=%s %s",
        request.epic_id,
        request.node_id,
        request.attempt,
        outcome.pushed,
        outcome.detail,
        outcome.refs_pushed,
        outcome.refs_detail,
    )
    return sha


@dataclass(frozen=True)
class RemoveWorktreeInput:
    """Which node's worktree to sweep, and the clone that administers it.

    `retire_branch` is set for a merged node: its branch on the remote has done
    its work, and one per landed story is what origin kept. Carried here rather
    than by a second activity, so the commands a running epic replays are the
    ones it recorded.
    """

    epic_id: str
    node_id: str
    target_repo: str
    retire_branch: bool = False


@activity.defn
async def remove_worktree(request: RemoveWorktreeInput) -> None:
    """Delete the node's worktree directory, leaving the branch and its history.

    Cleanup, never deletion of the record: once `.factory/` is swept, the branch
    and its salvage commits are the only thing left of the attempt, so what the
    tree still holds uncommitted is committed there first. Idempotent —
    an already-removed worktree, or one a node killed before dispatch never had,
    is success.

    With `retire_branch` the node's branch is then renamed into the archive
    namespace, here and on origin. Origin gets the merged commit and not what was
    committed over it just now, which nobody reviewed. That half is logged and never raised, and each
    remote call in it is bounded: the merge is already confirmed, and tidying a
    name may neither undo it nor hold it up (255).
    """
    try:
        await asyncio.to_thread(
            worktrees.remove,
            request.target_repo,
            request.epic_id,
            request.node_id,
            factory_root=factory_root(),
        )
    except WorktreeOwnershipError as exc:
        raise ApplicationError(
            str(exc), type=WORKTREE_OWNERSHIP_MISMATCH, non_retryable=True
        ) from exc
    except WorktreeError as exc:
        raise ApplicationError(str(exc), type=WORKTREE_FAILED) from exc

    if not request.retire_branch:
        return
    try:
        report = await asyncio.to_thread(
            worktrees.archive_and_clear_remote_branch,
            request.target_repo,
            request.epic_id,
            request.node_id,
            factory_root=factory_root(),
            remote_timeout_s=RETIRE_REMOTE_TIMEOUT_S,
            merged=True,
        )
    except (WorktreeError, OSError, subprocess.SubprocessError) as exc:
        report = [f"the merged branch was not retired: {exc}"]
    logger.info(
        "merged branch of %s/%s: %s",
        request.epic_id,
        request.node_id,
        "; ".join(report) or "nothing to retire",
    )


@dataclass(frozen=True)
class ArchiveAndClearRemoteBranchInput:
    """Which node's live remote branch to archive and clear."""

    epic_id: str
    node_id: str
    target_repo: str


@activity.defn
async def archive_and_clear_remote_branch(
    request: ArchiveAndClearRemoteBranchInput,
) -> list[str]:
    """Archive the node's branch and remove its live name from origin.

    Runs on terminal (non-parked) paths: commits what the tree still holds and
    removes the tree, renames the local branch into the archive namespace, pushes
    the archive, and deletes the live ref only when an archive ref holds its tip.
    An unreachable remote, a tip no archive holds and a directory that is not this
    clone's worktree are report lines, and each is left as it is. A tree that cannot
    be committed raises, and is not removed.
    """
    return await asyncio.to_thread(
        worktrees.archive_and_clear_remote_branch,
        request.target_repo,
        request.epic_id,
        request.node_id,
        factory_root=factory_root(),
    )


@dataclass(frozen=True)
class RefConflictFactsInput:
    """Which node ref to inspect locally for the escalation message (126-US3)."""

    epic_id: str
    node_id: str
    target_repo: str


@activity.defn
async def ref_conflict_facts(
    request: RefConflictFactsInput,
) -> RefConflictInfo | None:
    """Local-only facts about the ref blocking this node.

    The remote tip is read from the local remote-tracking ref, and reachability
    is checked against local archive refs. No remote read is performed.
    Returns None when the local clone has never seen the remote ref.
    """
    return await asyncio.to_thread(
        worktrees.ref_conflict_info,
        request.target_repo,
        request.epic_id,
        request.node_id,
    )


# --- load_prompt_sources (contracts/prompt-assembly.md) -----------------------


@dataclass(frozen=True)
class LoadPromptSourcesInput:
    """Where the epic's authored text lives, and which repo declares standards."""

    specs_root: str
    feature: str
    target_repo: str


@dataclass(frozen=True)
class PromptSources:
    """Everything on disk that a dispatch prompt is assembled from (R9).

    Text, verbatim and whole — the story sections and the task slice are cut out
    of it by pure functions in `factory/workgraph/prompt.py`, which is what keeps
    assembly deterministic and unit-testable. `standards` is the declared *path*,
    not the document: the prompt points the agent at it and the agent reads it in
    its own worktree, where `prepare_worktree` has already confirmed it exists.
    """

    spec_text: str
    plan_text: str
    tasks_text: str
    standards: str | None = None


@activity.defn
async def load_prompt_sources(request: LoadPromptSourcesInput) -> PromptSources:
    """Read the epic's spec, plan and tasks, plus the target repo's standards path.

    The one read-only activity in the dispatch path, and the reason prompt
    assembly itself touches no filesystem (FR-006). Raises non-retryable
    `PROMPT_SOURCE_MISSING` naming the path when any of the three documents is
    absent — the assembler never invents context, so a missing input is a loud
    dispatch failure rather than an omitted section.
    """
    feature_dir = Path(request.specs_root) / request.feature
    return PromptSources(
        spec_text=_read_source(feature_dir / SPEC_FILENAME),
        plan_text=_read_source(feature_dir / PLAN_FILENAME),
        tasks_text=_read_source(feature_dir / TASKS_FILENAME),
        standards=_declared_standards(request.target_repo),
    )


def _read_source(path: Path) -> str:
    """One authored document, verbatim; absent or unreadable is a dispatch failure."""
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ApplicationError(
            f"cannot read prompt source {path}: {exc}",
            type=PROMPT_SOURCE_MISSING,
            non_retryable=True,
        ) from exc


def _declared_standards(target_repo: str) -> str | None:
    """The standards document the target repo's manifest declares, if any (R11).

    A manifest that is absent or that the schema refuses reads as "declares no
    standards" rather than failing the dispatch. That is not a swallowed error:
    002's gate run reads the same manifest and reports an unusable one as a
    `CONFIG_ERROR` gate result, which fails the attempt with the parser's own
    diagnosis attached. Raising here would pre-empt that with strictly less.
    """
    try:
        manifest_path, _ = resolve_manifest_path(target_repo)
        return load_factory_config(manifest_path).standards
    except FactoryConfigError:
        return None


# --- resolve_standards (118 US3: FR-008, FR-009) -------------------------------


@dataclass(frozen=True)
class ResolveStandardsInput:
    """Which document to resolve for which node's attempt, and against which trees.

    `standards` is the declared *path* (R11) exactly as `load_prompt_sources`
    read it; `worktree_path` is the tree the attempt will actually run in, whose
    copy is the pinned tree's fallback — the same path the adapter already
    holds, never a second way of naming it. `node_id` makes the activity's own
    log attributable the way every other per-node activity's is.
    """

    epic_id: str
    node_id: str
    target_repo: str
    worktree_path: str
    standards: str | None = None


@activity.defn
async def resolve_standards(request: ResolveStandardsInput) -> StandardsResolution | None:
    """Resolve one attempt's standards text from the landing branch (118 FR-008).

    `load_prompt_sources` reads the declared *path* once per epic; the tree the
    prompt points at, though, is the worktree's — pinned at first dispatch — so
    a correction the operator lands mid-epic reaches no attempt of a running
    node. This closes that gap per attempt, where it is cheap: the document is
    by construction not the node's work product, so reading a fresh copy for
    every attempt moves no goalpost the reuse rule protects.

    The resolution lives in this module — the caller that already reads the
    repository — because the prompt builder is pure by construction and must
    stay so (118 trap 6): it takes a path and now an already-resolved text, and
    reads no repository of its own.

    The fallback is not politeness (trap 7): the landing branch may be
    unreachable, the path may not exist there yet, and the pinned tree's copy is
    what every attempt before this spec read. Any read failure — no `origin`,
    a fetch that fails, a path absent at the landing head, a decode error —
    falls back and is *reported* in `detail`, so the archived prompt says what
    the attempt received and why (FR-009, trap 8). Nothing here raises for a
    document that could not be fetched: a transient network condition must not
    become a dead node.

    Runs in a worker thread: the landing head is a fetch, and a fetch owns the
    wall clock for as long as the remote takes.
    """
    if not request.standards:
        return None
    return await asyncio.to_thread(
        _resolve_standards_sync,
        Path(request.target_repo),
        Path(request.worktree_path),
        request.standards,
    )


def _resolve_standards_sync(
    repo: Path, worktree: Path, standards: str
) -> StandardsResolution:
    """The blocking half: fetch the landing head, read the document at it.

    Pinned-copy fallback on any failure, with the failure carried in `detail`.
    The landing head is read the same way `capture_base_ref` reads it — remote
    first, clone's head when there is no remote — so the document resolved here
    is the one on the branch the factory actually lands on.
    """
    try:
        head = worktrees.capture_base_ref(repo)
        document = _git_show(repo, head, standards)
    except Exception as exc:  # noqa: BLE001 - the fallback *is* the contract
        # Trap 7: no failure mode here may fail the node. A document the
        # landing branch cannot produce falls back to the pinned copy, with
        # the reason carried for the archived prompt to quote.
        pinned = worktree / standards
        try:
            text = pinned.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as fallback_exc:
            # No standing copy either. Still not a raise: the attempt runs,
            # and the report says what the agent will not be told.
            return StandardsResolution(
                text="",
                source=STANDARDS_SOURCE_PINNED,
                detail=(
                    f"standards '{standards}' could not be read from either "
                    f"the landing branch ({exc}) or the pinned tree "
                    f"({fallback_exc}); no standards section can be resolved "
                    "for this attempt"
                ),
            )
        return StandardsResolution(
            text=text,
            source=STANDARDS_SOURCE_PINNED,
            detail=f"landing branch unreadable ({exc}); using the pinned tree's copy",
        )

    return StandardsResolution(
        text=document, source=STANDARDS_SOURCE_LANDING
    )


def _git_show(repo: Path, rev: str, path: str) -> str:
    """One document's text at `rev`, via `git show`; raises on any failure.

    The worktree module's `_git` is the one git wrapper here — allowlisted
    environment, bounded timeout, `WorktreeError` on refusal — and `landed.py`
    already reads documents out of a revision the same way. A failure is
    exactly what the fallback arm wants to see, so it propagates as-is.
    """
    return worktrees._git(repo, "show", f"{rev}:{path}")
