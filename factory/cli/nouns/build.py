"""The `build` noun: start an epic, watch it, and send its signals.

`ergane build start|status|pause|resume|kill|answer|resolve` is the operator
surface over `EpicWorkflow`.  Almost every behaviour is a port from
`factory/workgraph/cli.py`, with two deliberate changes:

- Exit codes follow the `ergane` contract: transport/service failures are 3,
  user errors are 1.
- The signal verbs (`pause`, `resume`, `kill`, `answer`, `resolve`) give the
  five signals the workflow already declared a typed CLI instead of a hand-typed
  `temporal workflow signal` invocation.

One argument convention holds across the noun (068 FR-010): **every verb that
acts on an epic already started takes `epic_id` as its first positional** —
`status`, `pause`, `resume`, `kill`, `answer`, `resolve`, `reset`,
`complete-node-externally`.  The id is what Temporal's own output prints and
what an operator has to hand when something has gone wrong, and `reset` was the
one verb that asked for something else, at exactly the moment it was hardest to
produce.  Three verbs are declared exceptions, for reasons that are about what
they *are* rather than about consistency: `start` is keyed by the compiled
artifact because it creates the epic, `salvage` is keyed by it because it must
work with no Temporal at all, and `external-completion-count` takes no
positional because it reports a store-wide count.  The family is pinned by
`tests/test_build_verbs_take_an_epic_id.py`, which fails if a new subcommand
appears in neither list.
"""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
import json
import re
import sqlite3
import sys
from collections import Counter
from contextlib import closing
from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

from temporalio.client import Client, WorkflowFailureError, WorkflowQueryFailedError, WorkflowQueryRejectedError
from temporalio.api.enums.v1.workflow_pb2 import PendingActivityState
from temporalio.exceptions import WorkflowAlreadyStartedError
from temporalio.service import RPCError, RPCStatusCode
from datetime import datetime, timedelta, timezone

#: The server answered but the workflow would not answer this query. A read that
#: is refused degrades: the command reports the cause and still exits 0.
#: Distinct from a transport failure because the connection is fine.
QUERY_REFUSED: tuple[type[BaseException], ...] = (
    WorkflowQueryFailedError,
    WorkflowQueryRejectedError,
)

#: The server did not answer at all. Nothing this command wanted to read is
#: readable, so the read fails with the transport exit code.
TRANSPORT_FAILED: tuple[type[BaseException], ...] = (RPCError,)

# `EXIT_TRANSPORT` hoisted: `_reset_epic` has named it since it was written
# without importing it, so a non-NOT_FOUND RPC failure on `describe` raised
# `NameError` instead of the operator error it meant to.
from factory.cli.errors import (
    EXIT_OK,
    EXIT_TRANSPORT,
    EXIT_USAGE,
    EXIT_USER,
    OperatorError,
)
from factory.build_identity import code_identity, is_packaged
from factory.cli.expiry import expiry_phrase
from factory.env import FACTORY_ROOT_ENV
from factory.cli.landing import (
    LANDING_DIAL_FLAGS,
    add_landing_dial_flags,
    halt_after_pass_from_args,
    landing_config_from_args,
    landing_overrides_from_args,
)
from factory.cli.nouns import Noun, _open_preflight_client
from factory.cli.promotion import (
    add_promotion_persona_flag,
    checked_promotion_persona,
    with_promotion_persona,
)
from factory.cli.verification_store import (
    existing_verification_store,
    store_missing,
    store_reading,
    verification_store_path as _verification_store_path,
)
from factory.config import (
    ConfigError,
    Persona,
    WriteScope,
    load_personas,
    resolve_default_registry_path,
    target_personas_path,
    with_target_personas,
)
from factory.verify.diffbounds import DIFF_REFUSAL_THRESHOLD
from factory.workgraph.shape import shape_of_nodes, shape_sentence
from factory.verify.factory_yaml import (
    FactoryConfigError,
    load_landing_dials,
    load_loop_config,
    load_packet_policy,
)
from factory.verify.ladder import rung_personas
from factory.notify.service import (
    DEFAULT_TEMPORAL_ADDRESS,
    DEFAULT_TEMPORAL_NAMESPACE,
    EXTERNAL_COMPLETION_SIGNAL,
    QUESTION_SIGNAL_NAME,
    SIGNAL_NAME,
    TEMPORAL_ADDRESS_ENV,
    TEMPORAL_NAMESPACE_ENV,
)
# 127-US3 (FR-009): the gate tail is clipped through the escalation pages' own
# clipper rather than a second one. The clipper is promoted to this public name
# in that module, behaviour and bound unchanged; before this story no production
# module imported a private name from `factory.notify.messages`.
from factory.notify.messages import (
    EVIDENCE_TAIL_LINES,
    criteria_drift_line,
    generated_files_line,
    output_check_line,
    paths_marker,
    tail,
)
from factory.usage.litellm_client import LiteLLMClient
from factory.usage.models import UsageSnapshot
from factory.verify.models import (
    UNCHARGED_ANSWERED_QUESTION,
    UNKNOWN_BASE_REF,
    UNRESOLVED_MODEL_ALIAS,
    EscalationChoice,
    EscalationRecord,
    GateStatus,
    JudgeOutcome,
    OutputCheck,
    PacketPolicy,
    QuestionRecord,
    VerificationConfig,
    VerificationResult,
)
from factory.verify.store import (
    EXPIRED,
    ExternalCompletionCount,
    connect as verify_connect,
    connect_readonly as verify_connect_readonly,
    dispatch_groups,
    epic_history,
    external_completion_count,
    get_escalation,
    get_question,
    node_history,
    pending_escalations,
    pending_questions,
)
from factory.workgraph.adapter import transcript_dir
from factory.workgraph.progress import INERT_SHOWN_AFTER_S, AttemptProgress
from factory.workgraph.models import (
    EpicState,
    NodeState,
    WorkGraph,
    WorkGraphError,
    validate_workgraph,
)
from factory.workgraph.preflight import (
    PreflightFinding,
    check_aliases,
    engine_skew_findings,
    landed_story_findings,
    landing_readiness_preflight,
    prompt_assembly_preflight,
    refusals,
)
from factory.workgraph.cli import (
    DEFAULT_SPECS_ROOT,
    SPEC_NAME,
    STATUS_READ_TIMEOUT_S,
    _StatusDeadline,
    load_workgraph,
)
from factory.workgraph.derive import DerivationError, derive_workgraph
from factory.workgraph.credential_status import (
    CredentialRoute,
    CredentialRunner,
    credential_status,
    render_credential_status,
)
from factory.workgraph.workflow import TASK_QUEUE, EpicInput, EpicStatus, EpicWorkflow
from factory.mergequeue.forge import (
    ForgeError,
    UnknownForgeError,
    resolve_forge_for_repo,
)
from factory.supervision.deploy import describe_deployment
from factory.supervision.engine_identity import loopback_gateway
from factory.supervision.worker_readiness import freeze_builder_requirements
from factory.versioning import DEPLOYMENT_NAME
from factory.mergequeue.models import LandingConfig, landing_dials
from factory.mergequeue.reset import reset_node_on_forge, reset_note
from factory.workgraph.worktree import (
    NodeSalvage,
    WorktreeError,
    branch_name,
    checkout_root,
    landing_branch,
    node_branch_kept,
    read_node_salvage,
    reset as reset_worktree,
    resolve_factory_root,
    same_clone,
    select_factory_root,
    surviving_worktree,
    _has_remote as has_remote,
)
from factory.workgraph.landed import _resolve_default_head, hand_landing_lines

#: Compiled artifact naming convention, shared with `spec derive`.
ARTIFACT_NAME = "workgraph.json"

#: Structural timeout used by the CLI's vacuous persona registry.
_STRUCTURAL_TIMEOUT_S = 1

#: Signal names the workflow already declares.
PAUSE_SIGNAL = "pause_epic"
RESUME_SIGNAL = "resume_epic"
KILL_SIGNAL = "kill_epic"


# --- ports from factory/workgraph/cli.py --------------------------------------


#: The one prefix that turns a spec directory's name into a workflow id.
#: Written once, on purpose: every build verb must inherit normalization from
#: the seam below rather than re-deriving it (046 plan, trap 7).
EPIC_ID_PREFIX = "epic-"

#: 156 US1: the command that clears an *unversioned* worker running code the tree
#: has moved past (systemd user units, `ergane worker install`). Named once: every
#: message `skew_refusal` composes for one must spell the same remedy, so an
#: operator never diagnoses a skew they could have restarted. A deployed version
#: has no such unit, and `skew_refusal` names the deploy instead.
RESTART_REMEDY = "systemctl --user restart ergane-worker"


def workflow_id(epic_id: str) -> str:
    """The one id convention: predictable from the spec directory's name.

    Also the one place the prefix is applied, which is why the normalization
    lives here.  Temporal's own output prints the workflow id
    (`epic-011-agent-sandbox`), the operator pastes that into a build verb, and
    before 046-US3 the verb dialled `epic-epic-011-agent-sandbox`.  An id that
    already carries the prefix is returned unchanged, so both forms name one
    workflow and every verb gets the fix without being edited.

    This narrows nothing and widens nothing: exactly one id comes back, so
    exactly one workflow is dialled.  An id that names no running epic still
    fails, with the refusal `looked_for` composes.
    """
    if epic_id.startswith(EPIC_ID_PREFIX):
        return epic_id
    return f"{EPIC_ID_PREFIX}{epic_id}"


def workflow_id_candidates(epic_id: str) -> tuple[str, ...]:
    """Every workflow id this argument could name, the dialled one first.

    One entry for the ordinary spec-directory form.  Two when the argument
    already carries the prefix: the id `workflow_id` dials, and the doubled id
    that a spec directory *literally* named `epic-…` produced before ids were
    normalized.  The second entry exists so a refusal can name the collision —
    it is never dialled.  Chasing it would widen what counts as found, which is
    a worse defect than the double prefix this replaces.
    """
    dialled = workflow_id(epic_id)
    doubled = f"{EPIC_ID_PREFIX}{epic_id}"
    if doubled == dialled:
        return (dialled,)
    return (dialled, doubled)


def looked_for(epic_id: str) -> str:
    """The parenthetical every not-found refusal shares.

    Unchanged for the ordinary form — an id that matches nothing fails today's
    way, naming the one workflow id it dialled.  For an already-prefixed id it
    names both candidates, so a collision with a spec directory literally named
    `epic-…` is legible rather than silent.
    """
    candidates = workflow_id_candidates(epic_id)
    if len(candidates) == 1:
        return f"looked for workflow id {candidates[0]}"
    return (
        f"looked for workflow id {candidates[0]}, not {candidates[1]} "
        f"(a spec directory literally named '{epic_id}' would be the latter)"
    )


def store_epic_ids(epic_id: str) -> tuple[str, ...]:
    """Every id this argument's stored rows could be keyed on, the likely one first.

    `workflow_id` read the other way. The verification store, the usage ledger
    and the attestation journal key a row on the spec directory's name, so a
    pasted workflow id finds nothing until its prefix comes off. The argument
    itself stays the second candidate, for a spec directory literally named
    `epic-…`: stripping alone would hide its rows for good.
    """
    if epic_id.startswith(EPIC_ID_PREFIX):
        return (epic_id.removeprefix(EPIC_ID_PREFIX), epic_id)
    return (epic_id,)


def stored_epic_id(epic_id: str, has_rows: Callable[[str], bool]) -> str:
    """The id a store actually keys this epic on, or the likely one if it has none."""
    candidates = store_epic_ids(epic_id)
    return next((name for name in candidates if has_rows(name)), candidates[0])


def _positive_int(value: str) -> int:
    """An argparse type: a positive integer, or a usage error."""
    try:
        parsed = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"max-concurrent-nodes must be a positive integer, got {value!r}"
        )
    if parsed < 1:
        raise argparse.ArgumentTypeError(
            f"max-concurrent-nodes must be a positive integer, got {value!r}"
        )
    return parsed


def _persona_registry(graph: WorkGraph) -> Mapping[str, Persona]:
    """A registry that answers for every persona the graph names, and no more.

    Structural only: it lets `validate_workgraph` check the graph's shape, and its
    membership rule cannot fail against it. Whether the real registry holds each
    persona is `unknown_persona_findings`' question, asked in the preflight.

    `skills` is reserved and unused (062-US3 FR-009): structural personas pass an
    empty tuple only to satisfy the dataclass.
    """
    return {
        node.persona: Persona(
            name=node.persona,
            agent="",
            model=None,
            fallback=None,
            # skills is reserved and unused; the empty tuple keeps the dataclass happy.
            skills=(),
            write_scope=WriteScope.WORKTREE,
            needs_worktree=True,
            timeout_s=_STRUCTURAL_TIMEOUT_S,
        )
        for node in graph.nodes
    }


def _preflight_registry() -> dict[str, Persona]:
    """The CLI's own view of the registry, read from its `personas.yaml`."""
    return load_personas()


async def _run_preflight(graph: WorkGraph) -> list[PreflightFinding]:
    """Check that every prompt assembles and the landing can happen, then the proxy.

    The same checks the roadmap's pre-dispatch activity runs, in the same order
    and from the same module (044 FR-004, 107 FR-011): an epic started by hand
    dies of an unassemblable `tasks.md` exactly the way a scheduled one does, so
    it is refused here rather than one tick after `ergane build start` printed a
    workflow id. Assembly reads `specs_root/feature` — where the graph itself
    says its authored trio lives, and where dispatch will read it.

    107 adds the two facts the landing turns on, and they go second because they
    are the same bargain one step later: a node worktree registered to another
    clone, and a landing branch that would be inferred rather than declared, both
    cost a full build before they announce themselves. This arm resolves *this*
    host's runtime root, the way `_reset_epic` does; the worker resolves its own,
    and on a split host the finding names which root it read (plan R5).

    All three collected, none short-circuited: an operator fixing one refusal per
    run is the failure mode, and here each round trip is a dispatch that has to
    be started again.
    """
    findings = engine_skew_findings()
    findings += prompt_assembly_preflight(
        graph, Path(graph.specs_root) / graph.feature
    )
    findings += landing_readiness_preflight(graph, _preflight_factory_root())
    findings += await check_aliases(
        graph,
        with_target_personas(_preflight_registry(), graph.target_repo),
        _open_preflight_client(),
    )
    return refusals(
        findings, lambda note: print(f"ergane: {note}", file=sys.stderr)
    )


def _preflight_factory_root() -> Path:
    """The runtime root this host keeps node worktrees under (107 FR-009).

    Read the way the worker's `factory_root()` reads it, so the directories this
    checks are the directories a dispatch on this host would reuse — the env
    override first, then `.ergane/`, then the legacy `.factory/`.
    """
    root, _choice, _source = resolve_factory_root(FACTORY_ROOT_ENV)
    return root


async def _preflight_exit_code(findings: list[PreflightFinding]) -> int:
    """Map preflight findings to the `ergane` scripting contract.

    A proxy that would not answer is a service failure (exit 3).  A proxy that
    answered and reported an operator-fixable problem is a user error (exit 1).
    """
    if not findings:
        return EXIT_OK
    if any(finding.transport for finding in findings):
        from factory.cli.errors import EXIT_TRANSPORT

        return EXIT_TRANSPORT
    return EXIT_USER


async def _connect() -> Client:
    """One client, from the notify bridge's exact environment contract.

    Implemented as a wrapper around the package-level seam so tests can
    substitute a fake client: `factory.cli.main` reloads this file on every
    invocation, so a patch on the imported `build` module is lost, but the
    package object is stable and a patch on `factory.cli.nouns._open_client`
    survives.
    """
    from factory.cli.nouns import _open_client

    return await _open_client()


async def _live_spend(
    client: Client,
    handle: Any,
    document: Mapping[str, Any],
    *,
    deadline: _StatusDeadline | None = None,
) -> dict[str, Mapping[str, Any]]:
    """Each running attempt's newest heartbeat snapshot, per node.

    A read: if the describe call fails we degrade to no live spend rather than
    killing the status report. The `Exception` catches below are not around
    Temporal calls — they guard decoding a heartbeat payload and reading the
    client data converter, both of which can raise for local reasons.

    The pending activity is the fact and its heartbeat payload is a detail of it
    (147 FR-007): the entry is recorded before anything is decoded, so a payload
    that will not decode costs that node its spend and never its agent. When the
    shared deadline runs out inside a decode, no further payload is tried and
    the remaining agents are still listed.
    """
    deadline = deadline or _StatusDeadline(STATUS_READ_TIMEOUT_S)
    try:
        description = await deadline.read(handle.describe(), "spend describe", optional=True)
    except TRANSPORT_FAILED:
        # Degrade: live spend is optional extra detail.
        return {}
    except QUERY_REFUSED:
        # A workflow that refuses a status query will also refuse describe.
        # Degrade rather than report the same refusal twice.
        return {}

    if description is None:
        return {}
    pending = description.raw_description.pending_activities
    try:
        converter = client.data_converter
    except Exception:
        converter = None

    nodes: Mapping[str, Mapping[str, Any]] = document["nodes"]
    live: dict[str, Mapping[str, Any]] = {}
    for activity_info in pending:
        if not activity_info.HasField("activity_type"):
            continue
        if activity_info.activity_type.name != "run_agent_attempt":
            continue
        node_id = activity_info.activity_id
        if node_id not in nodes:
            continue
        entry: dict[str, Any] = {
            "state": PendingActivityState.Name(
                activity_info.state
            ).removeprefix("PENDING_ACTIVITY_STATE_"),
            "activity_attempt": activity_info.attempt,
        }
        if activity_info.HasField("last_heartbeat_time"):
            entry["last_heartbeat_at"] = (
                activity_info.last_heartbeat_time.ToDatetime(tzinfo=timezone.utc)
            ).isoformat()
        live[node_id] = entry
        if converter is None or not activity_info.HasField("heartbeat_details"):
            continue
        # Decoded one at a time, so that neither detail costs the other.
        payloads = list(activity_info.heartbeat_details.payloads)
        try:
            decoded = await deadline.read(
                converter.decode(payloads[:1], [UsageSnapshot | None]),
                "heartbeat decode", optional=True,
            )
        except Exception:
            continue
        if decoded is None:
            # The deadline is spent, for this payload and for every later one.
            converter = None
            continue
        snapshot = decoded[0] if decoded else None
        if snapshot is not None:
            entry["spend_usd"] = snapshot.spend_usd
            entry["cost_basis"] = "proxy_estimate"
            entry["captured_at"] = snapshot.captured_at
        if len(payloads) < 2:
            # The attempt's first minute, or a worker that sends no progress.
            continue
        try:
            read = await deadline.read(
                converter.decode(payloads[1:2], [AttemptProgress]),
                "progress decode", optional=True,
            )
        except Exception:
            continue
        if read is None:
            converter = None
        elif isinstance(read[0], AttemptProgress):
            entry["last_progress_at"] = read[0].last_progress_at
            entry["inactive_s"] = read[0].quiet_s()
    return live


def render_status(
    epic_id: str,
    document: Mapping[str, Any],
    execution_status: str,
    *,
    live_spend: Mapping[str, Mapping[str, Any]] | None = None,
    landing_head: tuple[str, str] | None = None,
) -> str:
    """The human view: the epic's line, then one line per node, in query order.

    `landing_head` is `(branch, sha)` read live by the caller, or `None` when it
    could not be read (118-US2, FR-007). It is a parameter rather than something
    resolved here because this function is a renderer and reads no git.
    """
    nodes: Mapping[str, Mapping[str, Any]] = document["nodes"]
    id_width = max((len(node_id) for node_id in nodes), default=0)
    state_width = max(
        (len(str(node["state"])) for node in nodes.values()), default=0
    )
    live = live_spend or {}

    lines = [
        f"epic {epic_id}  {document['epic_state']}  "
        f"execution {execution_status}{_not_landed_token(document)}"
    ]
    if nodes and all("depends_on" in node and "depends_on_merged" in node for node in nodes.values()):
        shape = shape_of_nodes(list(nodes), {
            node_id: [*node["depends_on"], *node["depends_on_merged"]]
            for node_id, node in nodes.items()
        })
        lines.append(f"shape  {shape_sentence(shape)}")
    lines.extend(_ladder_dial_lines(document))
    lines.extend(_landing_dial_lines(document))
    lines.extend(_frozen_persona_lines(document))
    lines.extend(_halt_after_pass_lines(document))
    bundle = document.get("observability_bundle")
    if bundle:
        lines.append(f"observability bundle  {bundle}")
    observability_error = document.get("observability_error")
    if observability_error:
        lines.append(f"observability error  {observability_error}")
    lines.extend(_unfinished_lines(document))
    for node_id, node in nodes.items():
        figure = live.get(node_id)
        live_token = _live_agent_token(figure)
        provenance = node.get("provenance")
        external_token = (
            f"  external completion: {provenance}" if provenance else ""
        )
        launch = node.get("launch_ordinal", node["attempt"])
        ladder = node.get("ladder_ordinal", launch)
        ladder_token = f"  ladder {ladder}" if ladder != launch else ""
        lines.append(
            f"{node_id.ljust(id_width)}  {str(node['state']).ljust(state_width)}  "
            f"attempt {node['attempt']}{ladder_token}  {node['branch']}"
            f"{_routing_token(node)}{_judge_token(node)}"
            f"{_base_token(node, landing_head)}"
            f"{live_token}{external_token}{_reason_token(node)}"
            f"{_housekeeping_token(node)}{_forge_unavailable_token(node)}"
            f"{_queue_token(node)}{_rerun_token(node)}"
        )
        lines.extend(_attempt_note_lines(node))
        lines.extend(_dead_landing_lines(epic_id, node_id, node))
    return "\n".join(lines)


def _not_landed_token(document: Mapping[str, Any]) -> str:
    """The stories a COMPLETED epic did not land, beside the word COMPLETED.

    The state means every story ended, however it ended, and it is what an
    operator reads before moving on to the next spec.
    """
    if document["epic_state"] != "COMPLETED":
        return ""
    nodes = document["nodes"]
    ended = [
        f"{node_id} {node['state']}"
        for node_id, node in nodes.items()
        if node["state"] in ("KILLED", "FAILED")
    ]
    if not ended:
        return ""
    return f"  {len(ended)} of {len(nodes)} stories did not land: {', '.join(ended)}"


def _unfinished_lines(document: Mapping[str, Any]) -> list[str]:
    """The stories a COMPLETED epic left undone, said above the rows that show it.

    COMPLETED means the epic stopped scheduling, not that every story ended. A
    parked story, or one that never started, is easy to miss under that word.
    """
    if document["epic_state"] != "COMPLETED":
        return []
    left = [
        f"{node_id} ({node['state']})"
        for node_id, node in document["nodes"].items()
        if node["state"] in ("PENDING", "WAITING_OPERATOR")
    ]
    if not left:
        return []
    return [f"unfinished  {', '.join(left)}: this epic ended without finishing them"]


def _dead_landing_lines(
    epic_id: str, node_id: str, node: Mapping[str, Any]
) -> list[str]:
    """How to land a branch the factory verified and then stopped landing.

    Only for a landing that ended KILLED: nothing is driving it, and its branch
    is what an operator lands by hand. A REJECTED one may still recover.
    """
    if node.get("landing_state") != "KILLED":
        return []
    return [
        f"  {line}"
        for line in hand_landing_lines(
            epic_id=store_epic_ids(epic_id)[0], node_id=node_id
        )
    ]


def _queue_token(node: Mapping[str, Any]) -> str:
    state = node.get("queue_state")
    if node["state"] == "ENQUEUED" and state:
        return f"  queue: {state}"
    return ""


def _rerun_token(node: Mapping[str, Any]) -> str:
    n = node.get("reruns", 0)
    return f"  rerun {n}" if n >= 1 else ""


#: What the landing half of the base token says when no head was read. It names
#: the *reading* rather than the landing, because "landing unavailable" beside a
#: node with an open PR would read as a claim about the landing. A degraded
#: reading, never a guessed number: a head inferred from the base would read as
#: "current" for every node in the epic.
_LANDING_HEAD_UNAVAILABLE = "landing head unavailable"

#: How much of a sha the comparison needs. Twelve hex digits is what the rest of
#: this repository's operator surfaces print, and the full value stays on the
#: verification row for anyone auditing rather than diagnosing.
_SHA_WIDTH = 12


def _base_token(
    node: Mapping[str, Any], landing_head: tuple[str, str] | None
) -> str:
    """The node's pinned base beside the landing branch's current head (FR-007).

    The whole value of this story's reading is that the two numbers sit on one
    line for one node, because the question an operator is asking is a
    comparison: a base three landings behind the landing branch is valid history
    and unmergeable in practice, and until now that fact was an investigation.

    Absent for a node that has prepared nothing — there is no pin, and printing
    the sentinel beside a landing head would invite a comparison with nothing on
    one side of it. Absent, too, for an older worker's answer, which carries no
    such key: this reading degrades rather than inventing one (052).

    `landing_head` is `None` in two cases that read the same way on purpose: the
    caller tried and could not resolve a head, and the epic's answer named no
    repository to try. Both are "no head was read here", which is what the token
    says.
    """
    base = node.get("base_ref")
    if not base or base == UNKNOWN_BASE_REF:
        return ""
    pinned = f"  base {str(base)[:_SHA_WIDTH]}"
    if landing_head is None:
        return f"{pinned}  {_LANDING_HEAD_UNAVAILABLE}"
    branch, head = landing_head
    return f"{pinned}  landing head {branch} {head[:_SHA_WIDTH]}"


#: What the dial block is headed with, and what a reading that could not be
#: taken prints instead. Spelled once: the degraded line has to be recognisable
#: as the same block's absence rather than as a new kind of message.
_DIALS_HEADER = "landing dials"
_DIALS_UNAVAILABLE = f"{_DIALS_HEADER}  unavailable"


def _frozen_personas(document: Mapping[str, Any]) -> dict[str, str]:
    """The model each persona froze on, or nothing from a worker that sent none."""
    models = document.get("persona_models")
    if not isinstance(models, Mapping):
        return {}
    return {str(name): str(model) for name, model in models.items() if model}


def _frozen_persona_lines(document: Mapping[str, Any]) -> list[str]:
    """What every story of this epic runs on, the ones that have not started too."""
    frozen = _frozen_personas(document)
    if not frozen:
        return []
    return ["personas frozen at dispatch: "
            + ", ".join(f"{name}={model}" for name, model in frozen.items())]


def _registry_differences(document: Mapping[str, Any]) -> list[dict[str, str | None]]:
    """Where the registry this host reads now differs from what the epic froze.

    Read here rather than by the renderer, which reads no files. A registry that
    does not load says nothing about the epic, so it costs the operator this note
    and never the status they asked for.
    """
    frozen = _frozen_personas(document)
    if not frozen:
        return []
    target = document.get("target_repo") or None
    path = resolve_default_registry_path()
    try:
        shared = load_personas(path)
        current = with_target_personas(shared, target, path)
    except (ConfigError, OSError, UnicodeDecodeError):
        return []
    differences: list[dict[str, str | None]] = []
    for name, model in frozen.items():
        persona = current.get(name)
        if persona is not None and persona.model == model:
            continue
        own = persona is not None and persona is not shared.get(name)
        differences.append({
            "persona": name,
            "epic": model,
            "registry": persona.model if persona is not None else None,
            "path": str(target_personas_path(target, path) if own and target else path),
        })
    return differences


def _registry_difference_line(difference: Mapping[str, str | None]) -> str:
    now = (f"now says {difference['registry']}" if difference["registry"]
           else "no longer names a model for it")
    return (f"note: persona {difference['persona']}: {difference['path']} {now}; this epic "
            f"keeps {difference['epic']}, and the edit reaches the next epic")


def _landing_dial_lines(document: Mapping[str, Any]) -> list[str]:
    """The landing dials in force, one per line, each said to be set or defaulted.

    081-US3, FR-008/FR-009. US1 made these settable and US2 carried them to a
    scheduled epic's children; neither is falsifiable from outside the process
    that typed the flag, which is the shape of the last five readiness defects.
    This is the reading that makes them falsifiable — printed under the epic's
    own line, before the nodes, because it is a property of the epic rather than
    of any node.

    The provenance is read from the epic's `landing_overrides` — the field names
    its operator actually typed, carried from the command that typed them, and
    the ones its repository's `landing:` block declares — never by comparing a value against `LandingConfig()`. That comparison is the
    obvious implementation and it is wrong in precisely the case the operator is
    checking: an operator who typed `--landing-poll-interval-s 60` is asking
    whether their flag arrived, and "60, same as the default" does not answer it.

    Flags rather than field names, because the flag is what the operator typed
    and what they would retype; `LANDING_DIAL_FLAGS` is the CLI's own map, so a
    dial added to the model with a flag behind it appears here for free and one
    added without a flag is US1's failing test, not a silently missing line.

    FR-010 governs everything below: this is a *reading*, and no shape of it may
    cost the operator the epic and node lines they came for. The document is
    whatever the worker sent — a worker that predates this story sends no dials
    at all, and one queried before `run` recorded them sends `null` — so a
    reading that cannot be taken degrades to one honest line. It is never
    guessed: printing the code defaults for an epic whose dials could not be
    read would invent the exact answer this story exists to stop inventing.
    """
    try:
        config = document.get("landing_config")
        if not isinstance(config, Mapping):
            return [_DIALS_UNAVAILABLE]
        overrides = document.get("landing_overrides") or ()
        if isinstance(overrides, (str, bytes)) or not isinstance(overrides, Iterable):
            return [_DIALS_UNAVAILABLE]
        typed = set(overrides)

        dials: list[tuple[str, str, str]] = []
        for flag, field in LANDING_DIAL_FLAGS.items():
            if field not in config:
                # A dial the worker did not report is a dial this CLI cannot
                # read. Half a block would read as a complete one.
                return [_DIALS_UNAVAILABLE]
            dials.append(
                (flag, str(config[field]), "set" if field in typed else "default")
            )
    except Exception:
        # The last resort, and the reason it is broad: every branch above reads
        # a decoded payload built by a worker this CLI does not control, and
        # spec 052's rule is that `ergane build status` degrades rather than
        # breaks. A malformed dial costs its own line and nothing else.
        return [_DIALS_UNAVAILABLE]

    flag_width = max(len(flag) for flag, _, _ in dials)
    value_width = max(len(value) for _, value, _ in dials)
    return [_DIALS_HEADER] + [
        f"  {flag.ljust(flag_width)}  {value.rjust(value_width)}  {provenance}"
        for flag, value, provenance in dials
    ]


#: What the ladder's dial block is headed with, and what a reading that could
#: not be taken prints instead — the landing block's two constants, one rung
#: earlier in the epic's life.
_LADDER_HEADER = "ladder dials"
_LADDER_UNAVAILABLE = f"{_LADDER_HEADER}  unavailable"

#: The three bounds the ladder can stop on, named as they are *declared*: the
#: keys of a target repo's `factory.yaml` `ladder:` block, which are also the
#: fields of `VerificationConfig` and the words an escalation uses when one of
#: them runs out (095-US3, FR-008). One vocabulary, so an operator who reads
#: "ladder exhausted: max_judge_retries = 2" on Telegram can find that number on
#: this page without translating.
#:
#: Flags would be the landing block's spelling and would be wrong here: nobody
#: types these on `ergane build start`. They are declared per target repo, which
#: is why the block carries no set-or-defaulted column — the CLI never sees the
#: manifest and would have to guess the provenance, and 081-US3's whole argument
#: is that a guessed provenance answers the wrong question.
#:
#: `max_pre_agent_failures` is deliberately not here. It bounds the refusals
#: that never reach a rung (095-US2), so it is not one of the three the story is
#: about, and the escalation names it in full when it is the bound that fired.
_LADDER_DIALS = ("max_attempts", "max_judge_retries", "debugger_cycles")


def _ladder_dial_lines(document: Mapping[str, Any]) -> list[str]:
    """The ladder's bounds in force, one per line (095-US3, FR-009).

    The reading 081-US3 gave the landing half, for the half that decides how
    many chances a story gets. The dials were settable and unobservable: an epic
    dispatched with `ladder: {max_attempts: 6, debugger_cycles: 3}` printed
    neither number anywhere, so the six attempts it spent under a rewrite cap of
    two could only be explained by reading `factory/verify/ladder.py`. That is
    the same defect class 081 was written for, one rung earlier.

    Printed beside the landing dials because they are the same kind of fact — a
    property of the epic rather than of any node — and because the two together
    are what an operator diagnosing a stuck build compares.

    Degraded rather than guessed, and 052's rule again: a worker that predates
    this story sends no ladder config at all, and one queried before `run`
    recorded it sends `null`. Neither may cost the operator the epic and node
    lines they came for, and neither may be answered with the code defaults —
    printing `max_attempts 3` for an epic nobody can read the dials of invents
    the exact answer this block exists to stop inventing.
    """
    try:
        config = document.get("ladder_config")
        if not isinstance(config, Mapping):
            return [_LADDER_UNAVAILABLE]

        dials: list[tuple[str, str]] = []
        for dial in _LADDER_DIALS:
            if dial not in config:
                # A bound the worker did not report is a bound this CLI cannot
                # read. Half a block would read as a complete one.
                return [_LADDER_UNAVAILABLE]
            dials.append((dial, str(config[dial])))
    except Exception:
        # The landing block's last resort, for the landing block's reason: this
        # reads a decoded payload built by a worker the CLI does not control,
        # and a malformed dial costs its own line and nothing else.
        return [_LADDER_UNAVAILABLE]

    name_width = max(len(name) for name, _ in dials)
    value_width = max(len(value) for _, value in dials)
    return [_LADDER_HEADER] + [
        f"  {name.ljust(name_width)}  {value.rjust(value_width)}"
        for name, value in dials
    ]


#: What the halting-mode block says, and what it says when the reading cannot be
#: taken. The wording distinguishes an absent landing from a failed one (FR-014).
_HALT_HEADER = "halting mode"
_HALT_UNAVAILABLE = f"{_HALT_HEADER}  unavailable"
_LANDING_NOT_ATTEMPTED = (
    "landing not attempted: the epic was dispatched with --halt-after-pass; "
    "to land, start the epic without that flag and ensure the target repo has "
    "a forge configured"
)


def _halt_after_pass_lines(document: Mapping[str, Any]) -> list[str]:
    """One line when halting mode is in force, otherwise nothing."""
    try:
        if not document.get("halt_after_pass"):
            return []
    except Exception:
        return []
    return ["", _LANDING_NOT_ATTEMPTED]


def _forge_unavailable_token(node: Mapping[str, Any]) -> str:
    """The current failed-read window, flattened onto the operator's node line."""
    since = node.get("forge_unavailable_since")
    reason = node.get("forge_unavailable_reason")
    if since is None or reason is None:
        return ""
    return "  forge unavailable since " + " ".join(f"{since}: {reason}".split())


def _reason_token(node: Mapping[str, Any]) -> str:
    """Why a node ended, when the ladder did not produce the ending (078-US3).

    `terminal_reason` has been on the record and in the query since 025; what it
    has never been is *printed*. The case that made the gap cost an evening is a
    landing poller that stopped — the record knew the poll had died and the
    status still read `ENQUEUED` — so the reason now ends the node's line
    (FR-009). Absent for every node that ended the way the ladder said it would,
    which is nearly all of them.

    Whitespace is flattened because the line is the unit an operator reads. The
    text is never truncated: the tail of a forge's refusal is usually the half
    that names the cause.
    """
    reason = node.get("terminal_reason")
    if not reason:
        return ""
    return "  reason: " + " ".join(str(reason).split())


def _housekeeping_token(node: Mapping[str, Any]) -> str:
    """What the factory tidied up after the node ended (127-US2 FR-007).

    The sibling `_reason_token` wanted: US1 split the terminal record's one
    overloaded field in two — why the node *ended*, and what the archive-and-
    clear did *after* it ended — and the overwrite happened because the second
    was printed as the first. The two therefore reach the operator as two
    labelled tokens on the same line, `reason:` and `housekeeping:`, and a line
    that reads one for the other is as wrong as the overwrite was.

    A sibling rather than a second flattener (trap 6): whitespace is flattened
    exactly the way `_reason_token` flattens it, for the same reason — the line
    is the unit an operator reads, and a multi-line git report is still one
    status line. The text is never truncated for the same reason too: the half
    that names what was kept is usually at the end.

    Absent for nearly every node: a report exists only when the archive-and-
    clear activity had something to say, and most endings have nothing to
    tidy. A node with a report and no cause prints the report alone, which is
    the truth US1's truth table row two already kept — neither token may claim
    the other's fact.
    """
    report = node.get("housekeeping_report")
    if not report:
        return ""
    return "  housekeeping: " + " ".join(str(report).split())


def _attempt_note_lines(node: Mapping[str, Any]) -> list[str]:
    """What the node's latest attempt was, when the line above cannot say it.

    Its own line rather than a token, because it is a sentence and it carries a
    remedy: 095-US1's whole point is that the operator learns "the session could
    not authenticate, run `claude login`" from the status screen instead of from
    a transcript nobody opens (FR-002). Absent for every attempt that reached the
    agent, and for an older worker's answer, which carries no such key.

    Whitespace is flattened for the same reason `_reason_token` flattens it — the
    line is the unit an operator reads — and the text is never truncated: the
    half that names the remedy is the half at the end.
    """
    note = node.get("attempt_note")
    if not note:
        return []
    return ["  " + " ".join(str(note).split())]


def _routing_token(node: Mapping[str, Any]) -> str:
    """What the node's current attempt is running, or nothing (075-US3 FR-012).

    The line already says which attempt a node is on; this says what that
    attempt *is*, which is the reading nothing offered while a rung ran the
    wrong model for eight days. The alias is printed verbatim, sentinel
    included: an attempt whose persona the epic's snapshot could not resolve
    reads `<unresolved>` rather than borrowing the node's own model (US3-S3).

    Absent for a node that has dispatched nothing — a persona with no attempt
    behind it is not a reading — and absent for an older worker's answer, which
    carries neither key.
    """
    persona = node.get("persona")
    if not persona:
        return ""
    return f"  persona {persona}  model {node.get('model_alias', '')}"


#: What every renderer says of an attempt no judge scored: its gates or its output
#: check failed first, its story has no scenarios, its loop excludes the judge, it
#: paused on a question, or its agent never started. The store's `judge_status`
#: calls the ones with a row NOT_REACHED.
_JUDGE_NOT_RUN = "judge not run"


def _judge_token(node: Mapping[str, Any]) -> str:
    """What the judge answered on the node's newest finished attempt.

    The attempt is named because the newest *finished* one is not the current
    one while a retry runs: attempt 1's RETRY beside a node on attempt 2 would
    otherwise read as attempt 2's answer. Absent when nothing is on record,
    which is a node that has finished no attempt and an older worker's answer.
    """
    history = node.get("history")
    if not history or "judge_outcome" not in history[-1]:
        return ""
    newest = history[-1]
    outcome = newest["judge_outcome"]
    answer = f"judge {outcome}" if outcome else _JUDGE_NOT_RUN
    return f"  {answer} (attempt {newest['attempt']})"


def _live_agent_token(figure: Mapping[str, Any] | None) -> str:
    """What the pending agent attempt is doing, and when spend was measured.

    The state is the pending activity's, not the node's own state: the workflow
    cannot see an activity's acceptance, so `describe()` is the only reading
    that answers it. Spend stays optional; when it is present, the capture time
    travels beside it so a value retained across a retry cannot read as fresh.

    A started agent only proves that a process exists, so an agent that has done
    nothing visible for a while says so here.
    """
    if figure is None:
        return ""
    token = f"  agent {figure['state']}"
    if "spend_usd" in figure:
        token += (
            f"  spend ${figure['spend_usd']:.2f} (proxy estimate; live cost only) "
            f"captured {figure['captured_at']}"
        )
    inactive_s = figure.get("inactive_s", 0)
    if inactive_s >= INERT_SHOWN_AFTER_S:
        token += (
            "  no output, transcript or CPU activity for "
            f"{inactive_s // 60}m (since {figure['last_progress_at']})"
        )
    return token


# --- commands -----------------------------------------------------------------


def start_command(args: argparse.Namespace) -> int:
    """Start one epic from a compiled graph.

    Everything that can be checked without a server is checked without one:
    file parse, structural validation, promotion persona, and proxy-url
    presence.  Only then is a client built.

    The promotion persona is checked first of all, before the graph is even
    read, because it is the one input that is wholly about what the operator
    typed: a typo in it is answerable without opening a file, and answering it
    last would mean an operator with both a stale graph and a mistyped persona
    fixes them one round trip at a time (FR-009).

    081-US1: the landing dials ride the same principle one step earlier still.
    They are refused by `argparse` at parse time (`factory/cli/landing.py`), so
    by the time this function runs a dial is either absent or usable, and what
    is left here is assembly.
    """
    promotion_persona = checked_promotion_persona(args.promotion_persona)
    landing_config = landing_config_from_args(args)
    # 081-US3 (FR-009): the names beside the values. Read here, from the same
    # namespace and in the same breath, because this is the only place in the
    # system that still knows the difference between a dial the operator typed
    # and a dial that happens to equal its default.
    landing_overrides = landing_overrides_from_args(args)
    # 109-US3: whether to halt at PASSED rather than attempting to land.
    halt_after_pass = halt_after_pass_from_args(args)

    try:
        graph = load_workgraph(args.graph)
    except WorkGraphError as error:
        raise OperatorError(str(error)) from error

    if not graph.nodes:
        raise OperatorError(
            f"workgraph '{graph.epic_id}' has zero nodes — nothing to build; "
            "use `ergane spec derive` to compile a non-empty graph"
        )

    try:
        validate_workgraph(graph, _persona_registry(graph))
    except WorkGraphError as error:
        raise OperatorError(str(error)) from error

    proxy_url = _resolved_proxy_url()

    try:
        config, verify_order, diff_refusal_bytes = load_loop_config(graph.target_repo)
        packet_policy = load_packet_policy(graph.target_repo)
        landing_config, landing_overrides = landing_dials(
            load_landing_dials(graph.target_repo), landing_config, landing_overrides
        )
    except FactoryConfigError as exc:
        raise OperatorError(
            f"preflight: manifest: [{exc.rule}] {exc.problem}"
        ) from exc

    # The flag overlays the manifest rather than replacing it: the ladder the
    # epic runs is the target repo's, with the one rung the operator declared
    # on this invocation switched on (FR-007).  Omitted, it changes nothing —
    # including a rung the manifest itself declared (FR-010).
    config = with_promotion_persona(config, promotion_persona)

    return asyncio.run(
        _start_epic(
            graph,
            proxy_url,
            args.max_concurrent_nodes,
            config=config,
            verify_order=verify_order,
            diff_refusal_bytes=diff_refusal_bytes,
            landing_config=landing_config,
            landing_overrides=landing_overrides,
            halt_after_pass=halt_after_pass,
            packet_policy=packet_policy,
            rebuild_landed=getattr(args, "rebuild_landed", False),
            **({"complete_input_path": args.complete_input_grant}
               if getattr(args, "complete_input_grant", None) else {}),
        )
    )


def _resolved_proxy_url() -> str:
    """Where this host's gateway is, environment first, declaration second.

    A CLI boundary is where this belongs: the endpoint is already a declared
    workflow input threaded from here (`EpicInput.proxy_url`), so the workflow
    reads neither the environment nor the disk (048 FR-007, constitution IV).
    The endpoint and not the credential: the master key is read on the worker
    host by the activity that mints the key, so demanding it here would refuse
    an epic on a host well able to run it.

    No default is available and none would be honest: an epic started against a
    guessed proxy mints keys the agent cannot use and burns an attempt to
    discover it (constitution VII). What changed in 048 is only that the
    refusal names *both* ways to satisfy it — the resolver supplies the routes,
    this site supplies the reason.
    """
    from factory.controlplane.resolve import (
        ControlPlaneResolutionError,
        resolve_proxy_url,
    )

    try:
        endpoint = resolve_proxy_url()
    except ControlPlaneResolutionError as error:
        raise OperatorError(
            f"{error}; the agent's virtual key is only honored at the proxy, "
            "so no epic can be started without it"
        ) from error
    unreachable = loopback_gateway(endpoint.url, endpoint.source)
    if unreachable is not None:
        raise OperatorError(f"{unreachable} Nothing was dispatched.")
    return endpoint.url


async def _start_epic(
    graph: WorkGraph,
    proxy_url: str,
    max_concurrent_nodes: int = 1,
    *,
    config: VerificationConfig | None = None,
    verify_order: tuple[str, ...] | None = None,
    diff_refusal_bytes: int | None = None,
    landing_config: LandingConfig | None = None,
    landing_overrides: tuple[str, ...] = (),
    halt_after_pass: bool = False,
    packet_policy: PacketPolicy = PacketPolicy(),
    complete_input_path: str | None = None,
    rebuild_landed: bool = False,
) -> int:
    client = await _connect()

    try:
        findings = await _run_preflight(graph)
    except ConfigError as error:
        raise OperatorError(f"preflight: {error}") from error

    if not rebuild_landed:
        # Beside `_run_preflight` rather than in it: that is the set of checks the
        # roadmap runs too, and the roadmap derives its own delta.
        for finding in landed_story_findings(graph):
            if finding.passed:
                print(f"ergane: note: {finding.detail}", file=sys.stderr)
            else:
                findings.append(finding)

    exit_code = await _preflight_exit_code(findings)
    if findings:
        for finding in findings:
            print(
                f"ergane: preflight [{finding.check}]: {finding.detail}",
                file=sys.stderr,
            )
        return exit_code

    if config is None:
        config = VerificationConfig()
    if verify_order is None:
        verify_order = ("gates", "diff_check", "judge")
    if diff_refusal_bytes is None:
        # 092 FR-004. `None` here is "this caller read no manifest", never "no
        # ceiling": the seam's own `None` disables the check, and that spelling
        # must not be reachable by omission. A caller that named nothing gets
        # today's threshold, which is what it got before the key existed.
        diff_refusal_bytes = DIFF_REFUSAL_THRESHOLD
    builder_requirements = freeze_builder_requirements(
        graph,
        diff_refusal_bytes=diff_refusal_bytes,
        registry=with_target_personas(_preflight_registry(), graph.target_repo),
        rung_personas=rung_personas(config),
    )
    if landing_config is None:
        # A caller that named no dials, not an operator who lowered one to
        # nothing: the model's own defaults decide, spelled in exactly one place
        # (`factory/mergequeue/models.py:390-400`).
        landing_config = LandingConfig()
    # 156 US1 (FR-001): the refusal stands between preflight and dispatch. A
    # worker running code the tree has moved past wedges the epic's first
    # workflow task in retry, so the epic is not started — the CLI says which
    # code each side runs and which command clears it, and exits non-zero
    # before `start_workflow` is reached.
    #
    # An advertisement of `None` refuses: an unknown revision cannot be
    # compared, and the conservative direction is the same refusal an unequal
    # one earns (US1-S3). An *unreadable* advertisement refuses nothing: no
    # open epic, an unanswered read — absence of evidence is not skew, and a
    # refusal there would lock an operator out of their own factory on the day
    # they most need it (US1-S4's direction, applied to the read itself).
    cli_revision = _cli_revision()
    advertisement = await _worker_advertisement(client)
    refusal = (
        skew_refusal(advertisement, cli_revision)
        if advertisement is not _UNREADABLE
        else None
    )
    if refusal is not None:
        print(f"ergane: {refusal}", file=sys.stderr)
        return EXIT_USER

    epic_workflow_id = workflow_id(graph.epic_id)
    complete_input = None
    if complete_input_path is not None:
        from factory.verify.factory_yaml import load_complete_input_grant
        complete_input = load_complete_input_grant(
            complete_input_path, graph, workflow_id=epic_workflow_id,
            worker_revision=advertisement if isinstance(advertisement, str) else None,
        )
    try:
        await client.start_workflow(
            EpicWorkflow.run,
            EpicInput(
                graph=graph,
                proxy_url=proxy_url,
                config=config,
                verify_order=verify_order,
                max_concurrent_nodes=max_concurrent_nodes,
                landing_config=landing_config,
                # 081-US1 (FR-005). Until this story the argument list stopped
                # one line above, so a hand-started epic ran the merge queue's
                # code defaults whatever its operator wanted.
                #
                # 081-US3 (FR-009): and the line below is why the epic can say
                # which of those dials were its operator's doing. A caller that
                # names none — the default — dispatches an epic that reports
                # every dial as defaulted, which is what it is.
                landing_overrides=landing_overrides,
                # 109-US3: halting mode stops at PASSED and never attempts to land.
                halt_after_pass=halt_after_pass,
                # 092-US2 (FR-004): the target repo's declared diff ceiling,
                # pinned from the manifest this command just read.
                diff_refusal_bytes=diff_refusal_bytes,
                packet_policy=packet_policy,
                builder_requirements=builder_requirements,
                complete_input=complete_input,
            ),
            id=epic_workflow_id,
            task_queue=TASK_QUEUE,
        )
    except WorkflowAlreadyStartedError as error:
        raise OperatorError(
            f"epic '{graph.epic_id}' is already running "
            f"(workflow id {epic_workflow_id})"
        ) from error

    print(epic_workflow_id)
    return EXIT_OK


def _cli_revision() -> str | None:
    """The revision of the CLI code that is running this command.

    A commit from a checkout, `wheel-<version>` from a packaged install.
    """
    # Tests patch the package-level seam; when present, use it so a reload does
    # not rebind to the real `git rev-parse`.
    from factory.cli.nouns import _cli_revision_for_tests

    seam = _cli_revision_for_tests()
    if seam is not None:
        return seam
    return code_identity(Path(__file__).resolve().parents[2])


#: What `_worker_advertisement` returns when no advertisement can be read: no
#: open epic, an unanswered listing, a refused query. Deliberately distinct from
#: `None`, which is an *advertisement* — a worker that answered "I have no
#: revision" (pre-053, or an unreadable checkout) and is refused for it (US1-S3).
#: Unreadable is not unknown; the two `None`s must never meet, or every first
#: `build start` on an empty floor would refuse and lock the operator out.
_UNREADABLE = object()

#: The type of `_worker_advertisement`'s answer, spelled out once.
Advertisement = str | None | object


class DeployedRevision(str):
    """A revision read off the worker deployment rather than off an open epic.

    Only the remedy depends on the difference: a versioned worker is replaced by
    deploying, and there is no unit to restart.
    """


async def _current_deployed_revision(client: Client) -> DeployedRevision | None:
    """The version Temporal starts a new epic on, or `None` when it names none.

    `None` covers a floor that never deployed a version, an unversioned worker, a
    server without the call and a client without the seam. The caller falls back
    to what an open epic says, which is right on every one of those floors.
    """
    try:
        info = await describe_deployment(
            client, DEPLOYMENT_NAME, namespace=client.namespace
        )
    except TRANSPORT_FAILED:
        return None
    except AttributeError:
        return None
    if info is None:
        return None
    current = info.routing_config.current_deployment_version.build_id
    return DeployedRevision(current) if current else None


async def _worker_advertisement(client: Client) -> Advertisement:
    """What the serving worker advertises about its revision, or `_UNREADABLE`.

    The worker that matters is the one a *new* epic would run on. On a floor
    deployed with `ergane worker deploy` that is the deployment's current version,
    and only the server knows it: running epics stay pinned to the version they
    started on, so after a deploy they answer with the draining one.

    On any other floor there is one worker, and the comparison uses the value the
    existing seam already produces (156 US1, FR-002): `EpicStatus.worker_revision`,
    the field 053's interceptor stamps into every `EpicInput` and `epic_status`
    answers with. The interceptor re-stamps every activation, so any open epic
    advertises the revision of the worker serving it *now*, and the first one is
    asked rather than the whole floor.

    An open epic is what activates the check on both floors. With none open the
    answer is `_UNREADABLE` whatever is deployed: a checkout that is ahead of the
    deployed commit is the ordinary state of a repository that lands its own work,
    and refusing on it would lock the operator out of an idle factory.

    The listing is the roadmap capacity read's own production shape
    (`factory/activities/roadmap_activities.py`, `ExecutionStatus = "Running"`),
    narrowed server-side the way `_running_epics` narrows it.

    Everything the read can hit — an empty floor, a server that will not answer
    the listing, an epic that refuses the query, one that closed between the
    two, a client that cannot be asked at all — degrades to `_UNREADABLE`, the
    same posture `engine_skew_findings` takes: the check activates only on
    evidence.
    """
    try:
        listed: str | None = None
        async for execution in client.list_workflows('ExecutionStatus = "Running"'):
            execution_id = str(execution.id)
            # Epic-shaped without re-reading the prefix constant: `workflow_id`
            # is idempotent, so it returns an already-prefixed id unchanged and
            # prefixes anything else (046's seam; the AST pin holds).
            if workflow_id(execution_id) == execution_id:
                listed = execution_id
                break
    except TRANSPORT_FAILED:
        return _UNREADABLE
    except AttributeError:
        # A client without the listing seam cannot be asked. That is a shape
        # this module never dials for, not a skew: refuse nothing on it.
        return _UNREADABLE
    if listed is None:
        return _UNREADABLE
    deployed = await _current_deployed_revision(client)
    if deployed is not None:
        return deployed
    try:
        document = await client.get_workflow_handle(listed).query("epic_status")
    except TRANSPORT_FAILED:
        return _UNREADABLE
    except QUERY_REFUSED:
        return _UNREADABLE
    except AttributeError:
        return _UNREADABLE
    if not isinstance(document, Mapping):
        return _UNREADABLE
    revision = document.get("worker_revision")
    if revision is None or isinstance(revision, str):
        return revision
    return _UNREADABLE


#: What `git rev-parse --short` prints: at least seven hex digits.
_ABBREVIATED_COMMIT = re.compile(r"[0-9a-f]{7,40}")


def _same_revision(one: str, other: str) -> bool:
    """Whether two revisions name one commit.

    `git rev-parse --short` picks a length for the clone it runs in, so the
    deployed checkout and the operator's can abbreviate one commit differently.
    Only commits are compared by prefix; anything else has to be equal.
    """
    if one == other:
        return True
    if not all(_ABBREVIATED_COMMIT.fullmatch(each) for each in (one, other)):
        return False
    return one.startswith(other) or other.startswith(one)


def _no_skew_to_name(worker_revision: str | None, cli_revision: str | None) -> bool:
    """Whether the two agree, or this CLI cannot tell.

    A CLI that cannot name itself is blind, and its blindness must not lock the
    operator out (US1-S4). A packaged CLI is as blind to a commit as one with no
    revision at all. A worker that cannot be named is not blindness on this side,
    so it is not silent here (US1-S3).
    """
    if cli_revision is None:
        return True
    if worker_revision is None:
        return False
    return _same_revision(worker_revision, cli_revision) or (
        is_packaged(cli_revision) and not is_packaged(worker_revision)
    )


def _skew_notice(worker_revision: str | None, cli_revision: str | None) -> str | None:
    """A human-readable notice when the worker and CLI disagree, or None."""
    if _no_skew_to_name(worker_revision, cli_revision):
        return None
    if worker_revision is None:
        return (
            f"worker revision is unknown (CLI revision {cli_revision}); the worker "
            "predates this check, or git could not read its checkout"
        )
    if is_packaged(worker_revision) and not is_packaged(cli_revision):
        return (
            f"worker is a packaged install ({worker_revision}) and this CLI is a "
            f"checkout (CLI revision {cli_revision}), so the two cannot be compared"
        )
    return (
        f"worker is running different code: worker revision {worker_revision}, "
        f"CLI revision {cli_revision}"
    )


def skew_refusal(worker_revision: str | None, cli_revision: str | None) -> str | None:
    """The dispatch refusal for a skewed worker, or None when dispatch may proceed.

    156 US1 (FR-001): at dispatch the notice is not enough — an epic started
    under skew wedges its first workflow task in retry. The same arms as
    `_skew_notice`, through the same `_no_skew_to_name`: a worker that cannot be
    compared refuses (the conservative direction, US1-S3), a CLI that cannot name
    itself does not (US1-S4), and the aligned case composes nothing (FR-006).

    The difference is the third fact: a refusal the operator reads at a terminal
    carries its remedy in the same line — worker revision, tree revision, and the
    command that clears it (US1-S5). One line, so scrollback is a record (US3).
    That command depends on where the revision came from: an unversioned worker is
    restarted, a deployed one is replaced by a deploy, and a packaged one is met
    with the same package, because restarting it changes nothing.

    A separate function, not a flag on the notice: the notice renders in status
    output for every epic past and present, and the refusal must fire only where
    an epic would be created (plan trap 1).
    """
    if _no_skew_to_name(worker_revision, cli_revision):
        return None
    if worker_revision is None:
        return (
            f"worker revision is unknown (CLI revision {cli_revision}); "
            f"refusing to start an epic the worker would wedge. "
            f"Remedy: {RESTART_REMEDY}."
        )
    if is_packaged(worker_revision) and not is_packaged(cli_revision):
        return (
            f"worker is a packaged install ({worker_revision}) and this CLI is a "
            f"checkout (CLI revision {cli_revision}), so the two cannot be compared "
            f"— refusing to start an epic the worker might wedge. Remedy: run this "
            f"command with the packaged ergane the worker runs."
        )
    remedy = RESTART_REMEDY
    if isinstance(worker_revision, DeployedRevision):
        remedy = (
            f"ergane worker deploy {cli_revision}, or run this command with the "
            f"ergane of {worker_revision}, the version new epics run on"
        )
    return (
        f"worker is running different code: worker revision {worker_revision}, "
        f"CLI revision {cli_revision} — refusing to start an epic the worker "
        f"would wedge in workflow-task retry. Remedy: {remedy}."
    )


def status_command(args: argparse.Namespace) -> int:
    """Read one epic's live state."""
    return asyncio.run(_query_status(args.epic_id, as_json=args.as_json))


def credential_status_command(args: argparse.Namespace) -> int:
    """Show credential readiness for the selected runner and route."""
    runner = CredentialRunner.CLAUDE
    route = CredentialRoute.SUBSCRIPTION
    runner_value = getattr(args, "runner", None)
    route_value = getattr(args, "route", None)
    if runner_value is not None:
        runner = CredentialRunner(runner_value)
        route = CredentialRoute(route_value) if route_value is not None else None
    elif route_value is not None:
        route = CredentialRoute(route_value)
    status = credential_status(runner=runner, route=route)
    if args.as_json:
        print(
            json.dumps(
                {
                    "source": status.source,
                    "expires_at": (
                        status.expires_at.isoformat() if status.expires_at else None
                    ),
                    "remedies": list(status.remedies),
                    "runner": status.runner.value,
                    "route": (
                        status.route.value if status.route is not None else None
                    ),
                    "code": status.code.value,
                    "checks": [check.value for check in status.checks],
                    "qualification": status.qualification.value,
                    "issues": [
                        {
                            "code": issue.code.value,
                            "facts": dict(issue.facts),
                            "remedy": issue.remedy,
                        }
                        for issue in status.issues
                    ],
                    "usage": (
                        {
                            "source": status.usage.source,
                            "status": status.usage.status,
                            "cost_basis": status.usage.cost_basis,
                            "measurements": dict(status.usage.measurements),
                        }
                        if status.usage is not None
                        else None
                    ),
                },
                indent=2,
            )
        )
    else:
        print(render_credential_status(status))
    return EXIT_OK


def ship_command(args: argparse.Namespace) -> int:
    """Validate, derive, summarise and — with confirmation — dispatch one spec."""
    from factory.cli.nouns.spec import derive_spec_command, validate_spec_command
    from factory.config import ConfigError, load_personas, with_target_personas

    spec_dir = Path(args.spec_dir)
    epic_id = spec_dir.resolve().name

    # Stage 1: validate.  Stream the full labeled output and stop on refusal.
    print(f"ship: validating {spec_dir / ARTIFACT_NAME}")
    validate_code = validate_spec_command(args)
    if validate_code != EXIT_OK:
        return validate_code

    # Stage 2: derive.  Stream the full labeled output and stop on failure.
    print(f"ship: deriving {spec_dir / ARTIFACT_NAME}")
    # Ship requires the artifact on disk at stage 3, and derive no longer
    # writes one for a `--json` call with no output path (130-US1 FR-001).
    # Ship's own `--json` is a presentation flag and says nothing about where
    # the graph goes, so ship asks for the write the way FR-002 defines a
    # request: by path, on a copy of the namespace — the flag the operator
    # passed must not decide whether the file ship needs exists.
    derive_args = argparse.Namespace(**vars(args))
    if derive_args.output is None:
        derive_args.output = str(spec_dir / ARTIFACT_NAME)
    # Resolve the artifact path exactly the way derive does.
    artifact_path = Path(args.output) if args.output else spec_dir / ARTIFACT_NAME
    earlier = _written_at(artifact_path)
    derive_code = derive_spec_command(derive_args)
    if derive_code != EXIT_OK:
        return derive_code

    # A delta with nothing left to build succeeds and writes no file. A graph that
    # an earlier run left at this path is not its answer, and must not be loaded.
    written = _written_at(artifact_path)
    if written is None or (args.delta and written == earlier):
        raise OperatorError(
            f"ship expected compiled graph at {artifact_path}; "
            "derive reported success but wrote no artifact"
        )

    # Stage 3: load the graph and print the summary.
    graph = load_workgraph(artifact_path)
    print(f"ship: compiled graph '{graph.epic_id}' has {len(graph.nodes)} node(s)")

    try:
        personas = with_target_personas(load_personas(), graph.target_repo)
    except ConfigError as error:
        raise OperatorError(
            f"ship cannot resolve personas for the summary: {error}"
        ) from error

    # Declaration order is scheduling order (R10); the summary says both.
    order = [node.id for node in graph.nodes]
    print(f"dispatch order: {' '.join(order)}")
    for node in graph.nodes:
        persona = personas.get(node.persona)
        alias = persona.model if persona is not None and persona.model is not None else "<registry default>"
        print(f"  {node.id}  persona {node.persona}  model {alias}")

    # Stage 4: confirm unless --yes, then dispatch.
    if not args.yes:
        refused = _confirm_dispatch(epic_id)
        if refused is not None:
            return refused

    # Ship sets exactly one attribute on its namespace: the compiled graph path.
    args.graph = str(artifact_path)
    return start_command(args)


def _written_at(path: Path) -> int | None:
    """When a file was last written, or None if there is no such file."""
    return path.stat().st_mtime_ns if path.is_file() else None


def _landing_head(document: Mapping[str, Any]) -> tuple[str, str] | None:
    """The landing branch and its head *now*, or None if it cannot be read.

    118-US2, FR-007. Read at status time rather than carried from dispatch,
    because a head captured when the worktree was pinned is precisely the number
    that cannot show staleness — it is the base.

    The repository comes from the epic's own `target_repo` and the branch from
    that repository's declared `landing_branch`, never from the directory the
    operator's shell is in (constitution IX): a status read against whatever
    clone happened to be nearby would answer with a head that governs nothing.
    An answer that omits `target_repo` — an older worker's — gets no reading.

    Without a fetch, the same choice `factory/cli/status.py` makes for the same
    kind of reading: a status command may not hang on a network, and every
    dispatch fetches, so a clone the factory runs against carries a recent
    `origin/<branch>`. The broad catch is 052's rule — this reading costs its
    own token and never the report.
    """
    try:
        target_repo = document.get("target_repo")
        if not target_repo:
            return None
        repo = Path(str(target_repo))
        if not repo.is_dir():
            return None
        branch = landing_branch(repo)
        return branch, _resolve_default_head(repo, branch, fetch=False)
    except Exception:
        return None


def _completion_document(result: Any, *, epic_id: str, run_id: str) -> Mapping[str, Any]:
    """Accept actual terminal facts; omitted legacy routing stays omitted."""
    if not isinstance(result, Mapping):
        raise ValueError("expected an epic status result")
    if (result.get("epic_state") not in ("COMPLETED", "KILLED")
            or not isinstance(result.get("nodes"), Mapping)):
        raise ValueError("expected terminal epic state and nodes")
    for field, expected in (("epic_id", epic_id), ("run_id", run_id)):
        if field in result and result[field] != expected:
            raise ValueError(f"foreign {field} in completion result")
    for node_id, node in result["nodes"].items():
        if (not isinstance(node_id, str) or not isinstance(node, Mapping)
                or node.get("state") not in ("PASSED", "MERGED", "FAILED", "KILLED")
                or type(node.get("attempt")) is not int or node["attempt"] < 0
                or not isinstance(node.get("branch"), str)):
            raise ValueError(f"malformed terminal node '{node_id}'")
    from temporalio.converter import value_to_type
    # Validate nested recorded status fields too, while returning the original
    # mapping so legacy omissions do not become manufactured routing facts.
    value_to_type(EpicStatus, result)
    return result


async def _query_status(epic_id: str, *, as_json: bool) -> int:
    deadline = _StatusDeadline(
        STATUS_READ_TIMEOUT_S, epic_id=epic_id, error_type=OperatorError, code=EXIT_TRANSPORT
    )
    client = await deadline.read(_connect(), "connect")
    handle = client.get_workflow_handle(workflow_id(epic_id))

    refusal: str | None = None
    described = None
    try:
        described = await deadline.read(handle.describe(), "describe")
        status = described.status
        if status is None:
            raise OperatorError(
                f"cannot read epic '{epic_id}': no execution status reported",
                EXIT_TRANSPORT,
            )
        execution_status = status.name
    except TRANSPORT_FAILED as error:
        if error.status is RPCStatusCode.NOT_FOUND:
            raise OperatorError(
                f"no epic '{epic_id}' is running here ({looked_for(epic_id)})"
            ) from error
        raise OperatorError(f"cannot read epic '{epic_id}': {error}", EXIT_TRANSPORT) from error
    except QUERY_REFUSED as error:
        refusal = str(error) or type(error).__name__
        execution_status = "unavailable"

    document = None
    completion_refusal = None
    if execution_status == "COMPLETED":
        # Describe names the execution; neither a latest-run handle nor the
        # result API's default follow-runs behavior supplies that provenance.
        run_id = getattr(described, "run_id", None)
        described_id = getattr(described, "id", handle.id if hasattr(handle, "id") else None)
        if run_id and described_id == workflow_id(epic_id):
            handle = client.get_workflow_handle(workflow_id(epic_id), run_id=run_id)
            try:
                result = await deadline.read(handle.result(follow_runs=False), "completed result")
            except WorkflowFailureError as error:
                completion_refusal = f"completion result unavailable: {error}"
            except QUERY_REFUSED as error:
                completion_refusal = f"completion result unavailable: {error}"
            except TRANSPORT_FAILED as error:
                if error.status is not RPCStatusCode.NOT_FOUND:
                    raise OperatorError(
                        f"cannot read epic '{epic_id}': {error}", EXIT_TRANSPORT
                    ) from error
                completion_refusal = f"completion result unavailable: {error}"
            else:
                try:
                    document = _completion_document(result, epic_id=epic_id, run_id=run_id)
                except (ValueError, TypeError) as error:
                    completion_refusal = f"completion result unavailable: {error}"
        else:
            completion_refusal = "completion result unavailable: exact described execution identity missing or foreign"

    if document is None:
        try:
            document = await deadline.read(handle.query("epic_status"), "query")
        except QUERY_REFUSED as error:
            refusal = str(error) or type(error).__name__
            if completion_refusal:
                refusal += f"; {completion_refusal}"
            document = {"nodes": {}}
        except TRANSPORT_FAILED as error:
            if error.status is RPCStatusCode.NOT_FOUND:
                raise OperatorError(
                    f"no epic '{epic_id}' is running here ({looked_for(epic_id)})"
                ) from error
            raise OperatorError(f"cannot read epic '{epic_id}': {error}", EXIT_TRANSPORT) from error

    live_spend = {} if execution_status == "COMPLETED" else await _live_spend(
        client, handle, document, deadline=deadline
    )
    landing_head = _landing_head(document)
    cli_revision = _cli_revision()
    worker_revision = document.get("worker_revision")
    skew_notice = _skew_notice(worker_revision, cli_revision)
    differences = _registry_differences(document) if execution_status == "RUNNING" else []
    if as_json:
        rendered: Any = dict(document)
        rendered["execution_status"] = execution_status
        if differences:
            rendered["registry_differences"] = differences
        if live_spend:
            rendered["live_spend"] = live_spend
        if landing_head is not None:
            rendered["landing_head"] = {
                "branch": landing_head[0],
                "head": landing_head[1],
            }
        if refusal is not None:
            rendered["refusal"] = refusal
        if skew_notice is not None:
            rendered["skew_notice"] = skew_notice
        print(json.dumps(rendered, indent=2))
    else:
        if refusal is not None:
            print(f"epic {epic_id}  unavailable  ({refusal})")
        else:
            print(
                render_status(
                    epic_id,
                    document,
                    execution_status,
                    live_spend=live_spend,
                    landing_head=landing_head,
                )
            )
            for difference in differences:
                print(_registry_difference_line(difference))
        if skew_notice is not None:
            print(f"ergane: {skew_notice}", file=sys.stderr)
    return EXIT_OK


def pause_command(args: argparse.Namespace) -> int:
    """Send `pause_epic`."""
    return asyncio.run(_send_signal(args.epic_id, PAUSE_SIGNAL))


def resume_command(args: argparse.Namespace) -> int:
    """Send `resume_epic`."""
    return asyncio.run(_send_signal(args.epic_id, RESUME_SIGNAL))


def kill_command(args: argparse.Namespace) -> int:
    """Send `kill_epic`, confirming first unless --yes."""
    if not args.yes:
        try:
            confirmed = input(f"Kill epic '{args.epic_id}'? [y/N] ")
        except EOFError:
            confirmed = ""
        if confirmed.lower() not in ("y", "yes"):
            print("ergane: kill cancelled", file=sys.stderr)
            return EXIT_USER
    return asyncio.run(_send_signal(args.epic_id, KILL_SIGNAL))


def _confirm_dispatch(epic_id: str) -> int | None:
    """Reusable confirmation primitive: ask once, return EXIT_USER on decline.

    Same shape as `kill_command`'s confirmation: one `input`, `EOFError` as a
    decline, the same cancelled-message shape, and `EXIT_USER` on decline.
    Returns `None` when confirmed so callers can keep returning their own code.
    """
    try:
        confirmed = input(f"Dispatch epic '{epic_id}'? [y/N] ")
    except EOFError:
        confirmed = ""
    if confirmed.lower() not in ("y", "yes"):
        print("ergane: ship cancelled", file=sys.stderr)
        return EXIT_USER
    return None


#: Where no retry ladder is running, whether or not the node opened a landing.
_NO_LADDER = frozenset(
    {
        NodeState.PENDING,
        NodeState.PASSED,
        NodeState.MERGED,
        NodeState.FAILED,
        NodeState.KILLED,
    }
)


_PARKED_OR_NEXT = "parked by its page or about to start another attempt"


def _stopped_ladder(node: Mapping[str, Any], *, running: bool) -> str | None:
    """How a page has stopped this node's ladder, or `None` while it may still run.

    Two pages leave the ladder running, an agent's question and a judge that could
    not score the agent's work, and both go out before their attempt has a verdict.
    The others are about an attempt that has one, or an agent that never started.

    A question that expired unanswered does leave a verdict, and until the next
    attempt gets its builder's lease the node looks as one parked by its page does in
    an epic that was resumed. The answer then names both.
    """
    parked = node.get("state") == NodeState.WAITING_OPERATOR
    if not parked and not node.get("awaiting_operator"):
        return None
    judged = any(
        past.get("attempt") == node.get("attempt")
        # A question that was answered: the next attempt is on its way.
        and past.get("uncharged_reason") != UNCHARGED_ANSWERED_QUESTION
        for past in node.get("history") or ()
    )
    unlaunched = (node.get("terminal_reason") or "").startswith("launch failed")
    if not judged and not unlaunched:
        return None
    if not parked:
        return "waiting for an answer to its page"
    return "parked by its page" if unlaunched or not running else _PARKED_OR_NEXT


def hand_back_refusal(
    epic_id: str, node_id: str, document: Mapping[str, Any]
) -> str | None:
    """Why no ladder would read a hand-back for this node, or `None` if one may.

    The epic buffers the signal for any node and answers nothing, and only a
    running retry ladder reads the buffer: not one that has yet to start, not one
    a page has stopped, not one whose last attempt is a branch already handed back,
    and not a landing's recovery attempt. The lines that say how to land the branch
    by hand go with the refusal only when the factory has stopped building and
    landing it, because two pull requests for one story is worse than none.
    """
    nodes = document["nodes"]
    node = nodes.get(node_id)
    if node is None:
        return (
            f"epic '{epic_id}' has no node '{node_id}' (it has: "
            f"{', '.join(nodes)}); nothing was sent"
        )
    state, landing = node.get("state"), node.get("landing_state")
    # The provenance outlives its attempt when the node is built again. The missing
    # model does not: no agent ran a branch that was handed back.
    if (landing is None and state not in _NO_LADDER and node.get("provenance")
            and node.get("model_alias") == UNRESOLVED_MODEL_ALIAS):
        return (
            f"node '{node_id}' of epic '{epic_id}' is {state}, checking a branch that "
            "was already handed back; that branch decides the node and no other is "
            "read, so nothing was sent"
        )
    running = document.get("epic_state") == EpicState.RUNNING
    stopped = _stopped_ladder(node, running=running) if landing is None else None
    if landing is None and stopped is None and state not in _NO_LADDER:
        return None
    where = f"with its landing {landing}" if landing is not None else stopped
    refusal = (
        f"node '{node_id}' of epic '{epic_id}' is "
        f"{state if where is None else f'{state}, {where}'}; a hand-back is read only "
        "while a node's retry ladder is running, so nothing was sent"
    )
    if stopped or state in (NodeState.KILLED, NodeState.FAILED) or landing == "KILLED":
        lines = hand_landing_lines(epic_id=store_epic_ids(epic_id)[0], node_id=node_id)
        if stopped == _PARKED_OR_NEXT:
            refusal += (
                ". Send it again if an attempt starts. Only if none does, "
                "land the branch by hand:"
            )
        refusal = "\n".join([refusal, *lines])
    return refusal


async def _hand_back(epic_id: str, node_id: str, branch: str, provenance: str) -> int:
    client = await _connect()
    document = await _epic_document(client.get_workflow_handle(workflow_id(epic_id)))
    asked = bool(document.get("nodes"))
    refusal = hand_back_refusal(epic_id, node_id, document) if asked else None
    if refusal is not None:
        raise OperatorError(refusal)
    code = await _send_signal_with_args(
        epic_id, EXTERNAL_COMPLETION_SIGNAL, [node_id, branch, provenance]
    )
    print(
        "the epic takes this branch only if the node's next verdict is a failure with "
        "no attempt left after it, and drops the hand-back otherwise"
    )
    if not asked:
        # Worth sending all the same: the server keeps a signal for a worker that
        # is down.
        print(
            f"ergane: epic '{epic_id}' could not be asked where node '{node_id}' is, "
            "so it is not known whether a ladder is still there to read this",
            file=sys.stderr,
        )
    return code


def complete_node_externally_command(args: argparse.Namespace) -> int:
    """Send `complete_node_externally` with provenance, if a ladder may read it.

    The signal is read only by a node whose ladder is running out, and the
    factory lands what it accepts under its own title. An operator whose node is
    past that point lands the branch themselves, so the verb also says what such
    a landing must carry to be seen.
    """
    code = asyncio.run(
        _hand_back(args.epic_id, args.node_id, args.branch, args.provenance)
    )
    for line in hand_landing_lines(
        epic_id=store_epic_ids(args.epic_id)[0], node_id=args.node_id
    ):
        print(line)
    return code


def external_completion_count_command(args: argparse.Namespace) -> int:
    """Report the durable count of externally-completed nodes."""
    path = _verification_store_path()
    if not path.exists():
        # No store means no use of the hatch: the count is 0, explicitly
        # measured by the absence of a counter (035-US3, FR-008).
        result = ExternalCompletionCount(total=0, by_spec={})
        _print_external_completion_count(result, args.as_json, path, present=False)
        return EXIT_OK

    try:
        conn = verify_connect_readonly(path)
    except sqlite3.Error as error:
        raise OperatorError(
            f"cannot read external-completion count from {path}: {error}",
            EXIT_TRANSPORT,
        ) from error
    try:
        result = external_completion_count(conn)
    finally:
        conn.close()

    _print_external_completion_count(result, args.as_json, path, present=True)
    return EXIT_OK


def attempts_command(args: argparse.Namespace) -> int:
    """Report what each of an epic's attempts was verified on. Reads, never writes.

    Shaped like `salvage` and for the same reason: no Temporal client. The row
    outlives the workflow, and the moment an operator asks what a verdict rested
    on is usually the moment the execution has aged out of Temporal — a reading
    that dialled the server would be unavailable exactly when it is wanted.

    The reading exists because of 092 (FR-007, US3-S3). Since US1 and US2 the
    judge may rule on a diff it was shown only part of: between the attention
    budget and the repository's refusal threshold, `prepare_diff` abridges and
    the verdict is formed over an abridgement. That is the outcome those stories
    exist to make reachable, and it is safe under Principle VIII only if a PASS
    taken that way can be told from one taken on a diff the judge read whole.
    Nothing else printed anywhere could tell them apart: `ergane build status`
    reports the workflow's own state and never the evidence row, so the fact was
    on the record and in nobody's hands.

    Every answer is exit 0. An epic nothing was recorded for, and a store that
    does not exist yet, are honest answers to "what was verified" rather than
    errors — the only refusal is a store this process cannot read, which is a
    transport failure and says so.
    """
    as_json = getattr(args, "as_json", False)
    path = _verification_store_path()
    if not path.exists():
        # Absent is "nothing has been recorded here", the same answer
        # `external-completion-count` gives — and, as there, a read never
        # creates the store it is reading.
        ids = _ids_looked_under(args.epic_id)
        print(f"no verification has been recorded for epic {ids}: {store_missing(path)}")
        return EXIT_OK

    try:
        conn = verify_connect_readonly(path)
    except sqlite3.Error as error:
        raise OperatorError(
            f"cannot read verification attempts from {path}: {error}",
            EXIT_TRANSPORT,
        ) from error
    try:
        epic_id = stored_epic_id(args.epic_id, lambda name: bool(epic_history(conn, name)))
        results = epic_history(conn, epic_id)
    except sqlite3.Error as error:
        raise OperatorError(
            f"cannot read verification attempts from {path}: {error}",
            EXIT_TRANSPORT,
        ) from error
    finally:
        conn.close()

    if as_json:
        print(
            json.dumps(
                {
                    "epic_id": epic_id,
                    "attempts": [
                        dataclasses.asdict(result) for result in results
                    ],
                    "evidence_store": {"state": "available", "path": str(path)},
                },
                indent=2,
            )
        )
        return EXIT_OK

    if not results:
        print(_no_attempts_line(args.epic_id, path))
        return EXIT_OK

    print(render_attempts(epic_id, results))
    return EXIT_OK


def _ids_looked_under(epic_id: str) -> str:
    return " or ".join(f"'{name}'" for name in store_epic_ids(epic_id))


def _no_attempts_line(epic_id: str, path: Path) -> str:
    """The empty answer, naming what was read so it can be disbelieved."""
    ids = _ids_looked_under(epic_id)
    return f"no verification has been recorded for epic {ids} ({store_reading(path)})"


#: What the judge-input token says when the row predates 092-US3, or when the
#: check never weighed a diff at all — a read-scoped node, an empty worktree.
#: Spelled out rather than left blank, because the one reading this verb must
#: never offer is silence that looks like "the judge saw it whole".
_JUDGE_INPUT_UNRECORDED = "judge input: not recorded"


def render_attempts(epic_id: str, results: Sequence[VerificationResult]) -> str:
    """The human view: the epic's line, then one line per recorded attempt.

    A renderer, so it reads no store and no clock: the caller holds the rows.
    Columns are padded from the widest value present rather than from a fixed
    width, the way `render_status` does it, so one long node id does not push
    every other line out of alignment with itself.

    A node built more than once gets a heading over each of its builds, naming
    which of how many it is and the dispatch that ran it (117 US3-S2). Without
    it a re-dispatched node printed as one long run of attempts — five lines
    that read exactly like a node that took five attempts once, which is the
    thing the operator most needs to be able to tell apart and the one thing
    nothing printed. A node dispatched once, which is nearly all of them, gets
    no heading at all: the count answers a question it does not raise, and a
    line over every node would push the readings this verb exists for one row
    further down for every attempt in the store (FR-009).
    """
    id_width = max((len(result.node_id) for result in results), default=0)
    form_width = max((len(str(result.form.value)) for result in results), default=0)

    counted = f"{len(results)} verification" + ("" if len(results) == 1 else "s")
    lines = [f"epic {epic_id}  {counted}"]
    groups = dispatch_groups(results)
    # The grouping is the store's, taken as handed back rather than recomputed:
    # a renderer that re-sorted would be a second opinion about the order.
    totals = Counter(group.results[0].node_id for group in groups)
    seen: Counter[str] = Counter()
    for group in groups:
        node_id = group.results[0].node_id
        seen[node_id] += 1
        if totals[node_id] > 1:
            lines.append(
                f"{node_id.ljust(id_width)}  "
                f"dispatch {seen[node_id]} of {totals[node_id]}  {group.dispatch}"
            )
        for result in group.results:
            answer = (
                _JUDGE_NOT_RUN
                if result.judge is None
                else f"judge {result.judge.outcome.value}"
            )
            line = (
                f"{result.node_id.ljust(id_width)}  attempt {result.attempt}  "
                f"{str(result.form.value).ljust(form_width)}  "
                f"{result.verdict.value}  {answer}"
            )
            if result.judge is not None and result.judge.outcome is not JudgeOutcome.UNAVAILABLE:
                line += f"  {_judge_input_token(result.output_check)}"
            lines.append(line)
            if not result.output_check.passed:
                lines.append(f"    {output_check_line(result.output_check)}")
            if result.criteria_drift:
                lines.append(f"    {criteria_drift_line(result)}")
            lines += _contradiction_lines(result)
    return "\n".join(lines)


def _contradiction_lines(result: VerificationResult) -> list[str]:
    """What this attempt did not charge the node for, indented under its line.

    116 US3-S3. A PASS composed over a judge that returned FAIL is the shape
    that needs explaining, and until this reading existed the explanation lived
    only in a JSON column — so the operator best placed to notice that the judge
    persona keeps contradicting green gates was the one least likely to look.

    Extra lines rather than another token on the attempt line, because there can
    be more than one and each carries a quotation. Nothing is printed for the
    ordinary attempt: silence here is the record saying the judge contradicted
    no measurement, which is what every row but a handful will say, and a line
    announcing that on every attempt would bury the ones that matter.

    Each line names the four things the record holds — the scenario the finding
    was neutralised on, the gate, the status that was actually measured, and the
    judge's own words. The claim is quoted rather than summarised for the reason
    `GateContradiction` keeps it: a reading that dropped it would send its
    reader back to the stored reasoning to find out what was disagreed with,
    which is the trip this whole verb exists to save.
    """
    return [
        f"    contradicted the {contradiction.gate} gate "
        f"(recorded {GateStatus(contradiction.recorded_status).value}) "
        f"on {contradiction.scenario}: {contradiction.claim!r}"
        for contradiction in result.gate_contradictions
    ]


def _judge_input_token(output_check: OutputCheck) -> str:
    """How much of this attempt's diff the judge was shown (092 FR-007).

    Only for an attempt the judge scored. The size decision belongs to the output
    check, which runs on a gate failure too, and printing it for an attempt the
    judge never answered claimed it had read a diff nobody may have sent.

    Three readings, never two. *Abridged* carries the numbers, because
    "part of it" is not actionable and "100206 bytes against a 65536-byte limit"
    is: an operator deciding whether to trust the PASS is deciding whether a
    third of a diff could have hidden the criterion. *Whole* is a claim the row
    makes, not an inference from a missing field. And a row that recorded neither
    says so, because reading it as "whole" would certify every verdict taken
    before this story existed on the authority of code that could not tell.

    The numbers come out of the record, never out of this module's constants:
    an attempt judged under an attention budget that has since moved has to be
    read under the one it was actually judged under, which is why the record
    carries it. The rendering says "limit" rather than naming that budget for
    the reason `tests/test_final_sweep.py` enforces on this whole component —
    it may not spell enforcement vocabulary in code (D-021).
    """
    record = output_check.abridgement
    if record is None:
        return _JUDGE_INPUT_UNRECORDED
    measured = f"{record.total_bytes} bytes against a {record.limit_bytes}-byte limit"
    if output_check.generated is not None:
        measured += f", without {generated_files_line(output_check.generated)}"
    if not record.abridged:
        return f"judge input: whole, {measured}"
    return (
        f"judge input: abridged, {measured} "
        f"({record.over_limit_bytes} bytes over)"
    )


# --- why: one verb assembles the causal chain (127-US3, FR-009) ---------------


def why_command(args: argparse.Namespace) -> int:
    """Assemble the causal chain behind a node's failure — one command, two sources.

    The evidence is spread across two places, and nothing joined them: the
    verification store holds the verdicts, the gate results and the judge's
    feedback and outlives the workflow; the ending — the terminal reason, the
    landing's queue outcomes and their rejection cause — is in workflow memory
    and reaches a reader only through the `epic_status` query. Answering "why
    did this die" was a filesystem walk and a `journalctl` read, which is the
    cost this verb exists to end.

    The store half is read the way `attempts_command` reads it, with no Temporal
    client — the transcript path is composed, never opened, because the walk is
    the work being removed (127 plan trap 11). The query half is read the way
    `_query_status` reads it, but its `NOT_FOUND` is *not* refused on the
    status code alone (127-US5, FR-010): both "no such epic" and "the execution
    aged out" arrive as that one status, and the store rows are the only fact
    that separates them — no rows refuse, rows degrade to the store half of
    the chain with the ending named absent.
    """
    path = _verification_store_path()
    try:
        conn = verify_connect_readonly(path)
    except sqlite3.Error as error:
        raise OperatorError(
            f"cannot read verification evidence from {path}: {error}",
            EXIT_TRANSPORT,
        ) from error
    try:
        epic_id = stored_epic_id(args.epic_id, lambda name: bool(epic_history(conn, name)))
        if args.node_id is not None:
            history = node_history(conn, epic_id, args.node_id)
        else:
            history = epic_history(conn, epic_id)
    except sqlite3.Error as error:
        raise OperatorError(
            f"cannot read verification evidence from {path}: {error}",
            EXIT_TRANSPORT,
        ) from error
    finally:
        conn.close()

    document: Mapping[str, Any] | None = None
    run_id: str | None = None
    ending_note: str | None = None
    try:
        document, run_id = _query_why_document(args.epic_id)
    except _ExecutionAgedOut:
        # NOT_FOUND on the query — the same status a never-started epic
        # produces, so the store rows read above are the only fact that
        # separates the two absences (127-US5, FR-010).
        if not history:
            raise OperatorError(
                f"no epic '{args.epic_id}' is running here "
                f"({looked_for(args.epic_id)}) and the verification store holds "
                f"no rows for {_ids_looked_under(args.epic_id)} "
                f"({store_reading(path)})"
            ) from None
        # Rows outlived their execution: the store half above is the answer,
        # the ending is named absent rather than the whole reading refused
        # (US5-S2).
        ending_note = (
            "the execution has aged out of the server; the ending "
            "(terminal reason, queue outcomes) died with it"
        )

    print(
        # The stored id, because the transcript directory is named after it.
        render_why(
            epic_id,
            args.node_id,
            history,
            document,
            path,
            run_id=run_id,
            ending_note=ending_note,
        )
    )
    return EXIT_OK


def _query_why_document(epic_id: str) -> tuple[Mapping[str, Any] | None, str]:
    """The `epic_status` answer, or None when the query is refused, and the run asked.

    A query the workflow will not answer is a degraded reading, not a failed
    command: the store half of the chain is still real, and the ending is
    reported as unavailable rather than as absent. `NOT_FOUND` is not decided
    here — it reaches this verb indistinguishable from "no such epic", and
    the caller holds the store rows that separate them (127-US5, FR-010), so
    it surfaces as `_ExecutionAgedOut` for `why_command` to branch on.
    """
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(_query_why(epic_id))
    finally:
        loop.close()


class _ExecutionAgedOut(Exception):
    """`epic_status` answered NOT_FOUND while the store held rows (127-US5).

    Raised past the dial because only `why_command` holds the rows already
    read — the discriminator is the store, not the status code, so the dial
    cannot decide alone (FR-010).
    """


async def _query_why(epic_id: str) -> tuple[Mapping[str, Any] | None, str]:
    """The async half of `why_command`'s query read.

    The run id comes along because the store stamps it on every row as its
    `dispatch`: it is what tells this dispatch's attempts from an earlier one's.
    """
    client = await _connect()
    handle = client.get_workflow_handle(workflow_id(epic_id))
    try:
        try:
            document = await handle.query("epic_status")
        except QUERY_REFUSED:
            # The epic exists but will not describe itself. The store half of
            # the chain is still real; the ending is what is unavailable.
            document = None
        return document, (await handle.describe()).run_id
    except TRANSPORT_FAILED as error:
        if error.status is RPCStatusCode.NOT_FOUND:
            raise _ExecutionAgedOut from error
        raise OperatorError(
            f"cannot read epic '{epic_id}': {error}", EXIT_TRANSPORT
        ) from error


#: How a landing's queue outcome reaches the chain line — the `_value` shape
#: the escalation renderer uses, inlined for one enum read off a query answer.
def _queue_outcome_token(outcome: Any) -> str:
    return outcome.value if isinstance(outcome, Enum) else str(outcome)


def _why_queue_lines(status: Mapping[str, Any]) -> list[str]:
    """The landing's queue history, oldest first, with the rejection cause."""
    history = status.get("landing_history") or ()
    lines: list[str] = []
    for entry in history:
        if isinstance(entry, Mapping):
            outcome = _queue_outcome_token(entry.get("outcome"))
            at = entry.get("at") or ""
        else:
            outcome = _queue_outcome_token(getattr(entry, "outcome", entry))
            at = getattr(entry, "at", "")
        lines.append(f"  queue: {outcome}" + (f" at {at}" if at else ""))
    rejection = status.get("rejection_cause")
    if rejection:
        lines.append(f"  rejection cause: {_queue_outcome_token(rejection)}")
    return lines


def _why_failing_gate(result: VerificationResult) -> list[str]:
    """The failing gate and a bounded tail of its output.

    Clipped through the escalation pages' own clipper, promoted to a public
    name for this import (FR-009): `output_tail` is up to 32 KiB, and one
    unclipped print of it is half this story's diff bound (127 plan trap 15).
    A gate that passed is named without its output, the way the escalation
    pages already print one.
    """
    lines: list[str] = []
    for gate in result.gate_results:
        status = gate.status.value if isinstance(gate.status, Enum) else str(gate.status)
        suffix = "" if status == GateStatus.PASS.value else f" — exit {gate.exit_code}"
        lines.append(f"  gate {gate.name}: {status}{suffix}")
        if status != GateStatus.PASS.value and gate.output_tail:
            lines.append(f"    gate output (last {EVIDENCE_TAIL_LINES} lines):")
            for tail_line in tail(gate.output_tail).splitlines():
                lines.append(f"      {tail_line}")
    return lines


def _why_attempt_lines(result: VerificationResult) -> list[str]:
    """One attempt's half of the chain: verdict, gates, output check, judge."""
    lines = [
        f"  attempt {result.attempt}: {result.verdict.value} "
        f"({result.form.value}, verified at {result.finished_at})"
    ]
    lines += [f"    {line}" for line in _why_failing_gate(result)]
    if not result.output_check.passed:
        # First, so the advice below it is not read as the reason.
        lines.append(f"    {output_check_line(result.output_check)}")
    elif result.output_check.generated is not None:
        left_out = generated_files_line(result.output_check.generated)
        lines.append(f"    not shown to the judge: {left_out}")
    undeclared = result.output_check.undeclared_paths
    if undeclared:
        total = result.output_check.undeclared_total
        lines.append(
            f"    outside the story's declared writes: {total} file(s): "
            f"{paths_marker(undeclared, total)}"
        )
    if result.judge is None:
        lines.append(f"    {_JUDGE_NOT_RUN}")
    else:
        lines.append(f"    judge: {result.judge.outcome.value}")
        if result.judge.feedback:
            lines.append("    judge feedback:")
            for tail_line in tail(result.judge.feedback).splitlines():
                lines.append(f"      {tail_line}")
    if result.criteria_drift:
        lines.append(f"    {criteria_drift_line(result)}")
    return lines


def _why_ending_for_node(node: Mapping[str, Any]) -> list[str]:
    """One node's ending, read off its `NodeStatus` document."""
    lines: list[str] = []
    reason = node.get("terminal_reason")
    if reason:
        lines.append(f"  ending: {reason}")
    housekeeping = node.get("housekeeping_report")
    if housekeeping:
        lines.append(f"  housekeeping: {housekeeping}")
    lines += _why_queue_lines(node)
    return lines


#: The states a node does not leave, in the query document's own spelling.
_ENDED_STATES = ("MERGED", "FAILED", "KILLED")


def render_why(
    epic_id: str,
    node_id: str | None,
    history: Sequence[VerificationResult],
    document: Mapping[str, Any] | None,
    store_path: Path,
    *,
    run_id: str | None = None,
    ending_note: str | None = None,
) -> str:
    """The human view of the chain: per node, latest attempt first.

    A renderer, so it reads no store and no clock: the caller holds the rows
    and the query answer. The transcript directory is *composed* from the
    runtime root this host's worker uses (`select_factory_root`, which creates
    nothing) and printed without being opened, listed or tailed (127 plan trap 11).

    What counts as a failure worth explaining is the node's own state read off
    the query answer — KILLED, FAILED, a landing that did not end MERGED, or
    any failed attempt while the node is still going — not whether a node
    argument was passed: US3-S3 names a passed node explicitly and must still
    be told it has no failure to explain rather than be shown an empty chain. A
    node the query knows nothing about (no rows yet, a store half only) falls
    back to its verification record alone.

    `run_id` is the dispatch the epic is on now, or `None` once the execution is
    gone. Rows of any other dispatch are headed as an earlier one's, and with no
    run to compare against that is every group but the newest.
    """
    factory_root = select_factory_root().path

    statuses: Mapping[str, Mapping[str, Any]] = (
        {} if document is None else document.get("nodes", {})
    )
    if node_id is not None and document is not None and node_id not in statuses:
        raise OperatorError(
            f"epic '{epic_id}' is running but holds no node '{node_id}' "
            f"(nodes: {', '.join(statuses) or 'none'})"
        )

    # The node ids this run is asked about: the one named, or every node
    # either source holds, store order first.
    all_ids: list[str] = []
    for result in history:
        if result.node_id not in all_ids:
            all_ids.append(result.node_id)
    for id_of_node in statuses:
        if id_of_node not in all_ids:
            all_ids.append(id_of_node)
    if node_id is not None:
        all_ids = [node_id]

    by_node: dict[str, list[VerificationResult]] = {}
    for result in history:
        by_node.setdefault(result.node_id, []).append(result)

    lines = [f"epic {epic_id} — why"]
    for id_of_node in all_ids:
        if node_id is not None and id_of_node != node_id:
            continue
        node_status = statuses.get(id_of_node)
        results = by_node.get(id_of_node, [])
        if not _is_failure_to_explain(node_status, results):
            # US3-S3, the control: a node that passed and landed has no
            # failure to explain. Say so, once, rather than print an empty
            # chain for it.
            lines.append(f"{id_of_node}: no failure to explain")
            continue
        lines.append(f"{id_of_node}:")
        if node_status is not None and node_status.get("state") not in _ENDED_STATES:
            # First, so that the failures below do not read as an ending.
            lines.append(
                f"  now: {node_status.get('state')} attempt {node_status.get('attempt')}"
            )
        # Attempt numbers restart with each dispatch, and the newest rows need not
        # be this one's: an attempt that ended on a question records none.
        for number, group in enumerate(reversed(dispatch_groups(results))):
            earlier = number > 0 if run_id is None else group.dispatch != run_id
            if earlier:
                lines.append(f"  earlier dispatch {group.dispatch}")
            for result in reversed(group.results):
                lines += _why_attempt_lines(result)
        if results:
            latest = results[-1]
            transcript = transcript_dir(
                factory_root, epic_id, id_of_node, latest.attempt
            )
            # Where preparing a later dispatch puts an earlier one's transcripts.
            set_aside = (
                transcript.parent / f"dispatch-{latest.dispatch}" / transcript.name
            )
            if set_aside.is_dir():
                transcript = set_aside
            lines.append(f"  transcript: {transcript}")
        elif node_status is not None:
            transcript = transcript_dir(
                factory_root, epic_id, id_of_node,
                int(node_status.get("attempt") or 1),
            )
            lines.append(f"  transcript: {transcript}")
        if node_status is not None:
            lines += _why_ending_for_node(node_status)
            lines += _dead_landing_lines(epic_id, id_of_node, node_status)
        elif ending_note is not None:
            # 127-US5: the execution aged out — the rows above outlived it,
            # so the answer is real and only the ending is named absent.
            lines.append(f"  ending: unavailable — {ending_note}")
        elif document is None:
            # The query was refused (the epic is there but would not answer):
            # the store half above is real, and its absence is said rather
            # than left to be inferred from what did not print.
            lines.append(
                "  ending: unavailable — the epic is running but would not "
                "answer the epic_status query"
            )
        else:
            lines.append(
                f"  ending: unavailable — the epic_status query holds no node "
                f"{id_of_node} and the store holds no verdict"
            )

    return "\n".join(lines)


def _is_failure_to_explain(
    status: Mapping[str, Any] | None,
    results: Sequence[VerificationResult],
) -> bool:
    """Whether a node's chain has anything to explain (US3-S3).

    A node the query holds is read by its own state first: terminal-and-failed
    or a landing that ended anywhere but MERGED is a failure, and a node that
    passed or merged has none, whatever its earlier attempts did. Any other node
    is still going, and what it is doing now is usually a retry of something, so
    it falls back to its verification record, as a node the query knows nothing
    about does: a FAIL verdict is a failure to explain.
    """
    if status is not None:
        state = status.get("state")
        if state in ("KILLED", "FAILED"):
            return True
        landing_state = status.get("landing_state")
        if landing_state is not None and landing_state != "MERGED":
            return True
        if state in ("MERGED", "PASSED"):
            return False
    return any(result.verdict.value == "FAIL" for result in results)


def _print_external_completion_count(
    result: ExternalCompletionCount, as_json: bool, path: Path, *, present: bool
) -> None:
    """Render the count, total and per-spec, with the target and the store stated."""
    if as_json:
        print(
            json.dumps(
                {
                    "total": result.total,
                    "by_spec": result.by_spec,
                    "measured": result.measured,
                    "target": result.target,
                    "evidence_store": {
                        "state": "available" if present else "absent",
                        "path": str(path),
                    },
                },
                indent=2,
            )
        )
        return

    lines = [f"external completions: {result.total} (target: {result.target})"]
    if result.by_spec:
        width = max(len(spec) for spec in result.by_spec)
        for spec, count in sorted(result.by_spec.items()):
            lines.append(f"  {spec.ljust(width)}  {count}")
    else:
        lines.append("  no spec has used the external-completion hatch")
    lines.append(f"  {store_reading(path) if present else store_missing(path)}")
    print("\n".join(lines))


async def _send_signal_with_args(
    epic_id: str, signal_name: str, signal_args: list[Any]
) -> int:
    client = await _connect()
    handle = client.get_workflow_handle(workflow_id(epic_id))
    try:
        await handle.signal(signal_name, args=signal_args)
    except RPCError as error:
        if error.status is RPCStatusCode.NOT_FOUND:
            raise OperatorError(
                f"no epic '{epic_id}' is running here "
                f"({looked_for(epic_id)})"
            ) from error
        from factory.cli.errors import EXIT_TRANSPORT

        raise OperatorError(
            f"cannot signal epic '{epic_id}': {error}", EXIT_TRANSPORT
        ) from error
    print(f"sent {signal_name} to {workflow_id(epic_id)}")
    return EXIT_OK


async def _send_signal(epic_id: str, signal_name: str) -> int:
    client = await _connect()
    handle = client.get_workflow_handle(workflow_id(epic_id))
    try:
        await handle.signal(signal_name)
    except RPCError as error:
        if error.status is RPCStatusCode.NOT_FOUND:
            raise OperatorError(
                f"no epic '{epic_id}' is running here "
                f"({looked_for(epic_id)})"
            ) from error
        from factory.cli.errors import EXIT_TRANSPORT

        raise OperatorError(
            f"cannot signal epic '{epic_id}': {error}", EXIT_TRANSPORT
        ) from error
    print(f"sent {signal_name} to {workflow_id(epic_id)}")
    return EXIT_OK


def _names_epic(row_epic_id: str, epic_id: str) -> bool:
    """Whether a stored row belongs to the epic this argument names.

    Compared through the id seam, never against the raw argument: rows are keyed
    on the spec directory's name while `build status` prints the workflow id, so
    a pasted id compared raw reads as an epic with nothing pending.
    """
    return workflow_id(row_epic_id) == workflow_id(epic_id)


def _read_pending(path: Path, kind: str, read: Callable[[sqlite3.Connection], Any]) -> Any:
    """One listing read off the store, through the door that cannot write to it."""
    try:
        with closing(verify_connect_readonly(path)) as conn:
            return read(conn)
    except sqlite3.Error as error:
        raise OperatorError(
            f"cannot read pending {kind} from {path}: {error}", EXIT_TRANSPORT
        ) from error


def _nothing_pending_line(
    kind: str, epic_id: str, path: Path, pending_elsewhere: Iterable[str]
) -> str:
    """The empty listing: the store it was read from, and who does have a wait.

    A mistyped id, the wrong store and an epic with nothing waiting would
    otherwise print the same all-clear, and the question would expire behind it.
    """
    line = f"no pending {kind} for epic '{epic_id}' ({store_reading(path)})"
    counted = Counter(pending_elsewhere)
    if counted:
        named = ", ".join(f"{epic} ({n})" for epic, n in sorted(counted.items()))
        line += f"; pending for other epics: {named}"
    return line


def answer_command(args: argparse.Namespace) -> int:
    """List pending questions or send `question_answered`."""
    return asyncio.run(_answer(args.epic_id, args.question_id, args.text))


async def _answer(epic_id: str, question_id: str | None, text: str | None) -> int:
    store_path = existing_verification_store()
    if question_id is None:
        pending = _read_pending(store_path, "questions", pending_questions)
        questions = [q for q in pending if _names_epic(q.epic_id, epic_id)]
        if not questions:
            elsewhere = (q.epic_id for q in pending)
            print(_nothing_pending_line("questions", epic_id, store_path, elsewhere))
            return EXIT_OK
        now = datetime.now(timezone.utc)
        for q in questions:
            print(
                f"{q.question_id}  {q.node_id}  "
                f"expires {expiry_phrase(q.expires_at, now)}\n"
                f"  {q.question_text}"
            )
        return EXIT_OK

    with closing(verify_connect(store_path)) as conn:
        record = get_question(conn, question_id)
    if record is None:
        raise OperatorError(
            f"question '{question_id}' is not on record "
            f"({store_reading(store_path)}); nothing was signalled"
        )
    # Compared through the seam, not against the raw argument: `answer`
    # checks ownership before it dials, so a pasted workflow id would be
    # refused here and never reach the normalization at all.  This is the
    # same function every verb resolves with, not a second one.
    if not _names_epic(record.epic_id, epic_id):
        raise OperatorError(
            f"question '{question_id}' belongs to epic '{record.epic_id}', "
            f"not '{epic_id}'; nothing was signalled"
        )
    if record.resolution is not None:
        if record.resolution == EXPIRED:
            raise OperatorError(
                f"question '{question_id}' has expired: its window ran out, or the "
                "attempt that asked it ended without waiting; nothing was signalled"
            )
        raise OperatorError(
            f"question '{question_id}' is already "
            f"{record.resolution.lower()}; nothing was signalled"
        )
    if text is None or text == "":
        raise OperatorError(
            f"question '{question_id}' needs an answer text; "
            "nothing was signalled"
        )

    client = await _connect()
    # 041-US3: the row's `workflow_id` names whatever is waiting — a
    # `QuestionWorkflow` since the park migrated. Read rather than derived,
    # exactly as `CallbackBridge` has always done, so the verb cannot drift
    # from the button. That workflow settles its own row.
    handle = client.get_workflow_handle(record.workflow_id)
    # A builder that was still running when it asked reads the row itself: the row
    # names the epic, which listens for no answer.
    ferried = record.workflow_id in workflow_id_candidates(record.epic_id)
    if ferried:
        from factory.escalation.client import asking_attempt_is_over

        if await asking_attempt_is_over(handle, record):
            raise OperatorError(
                f"question '{question_id}' was asked by attempt {record.attempt} of "
                f"node '{record.node_id}', which is over; no agent would read the "
                "answer, so nothing was recorded"
            )
    try:
        await handle.signal(QUESTION_SIGNAL_NAME, args=[question_id, text])
    except RPCError as error:
        if error.status is RPCStatusCode.NOT_FOUND:
            raise OperatorError(
                f"no epic '{epic_id}' is running here "
                f"({looked_for(epic_id)})"
            ) from error
        from factory.cli.errors import EXIT_TRANSPORT

        raise OperatorError(
            f"cannot signal epic '{epic_id}': {error}", EXIT_TRANSPORT
        ) from error
    if ferried:
        # The signal above only proved that the epic is running.
        await _settle_ferried_question(store_path, client, question_id, text)
        print(
            f"answer recorded for question {question_id}, "
            "where the attempt that asked it is looking"
        )
        return EXIT_OK
    print(
        f"sent question_answered to {workflow_id(epic_id)} "
        f"for question {question_id}"
    )
    return EXIT_OK


async def _settle_ferried_question(
    store_path: Path, client: Any, question_id: str, text: str
) -> None:
    """Hand the answer to the bridge that settles every other question row.

    Never a write of this verb's own (041 plan trap 10): the bridge already
    decides who may answer, which answer wins, and what a lost race reports.
    """
    from factory.cli.errors import EXIT_TRANSPORT
    from factory.notify.adapter import UNKNOWN_SENDER, InboundRelay
    from factory.notify.service import BridgeOutcome, CallbackBridge

    outcome = await CallbackBridge(db_path=store_path, client=client).handle_relay(
        InboundRelay(
            correlation_id=question_id, reply_text=text, sender_identity=UNKNOWN_SENDER
        )
    )
    if outcome is BridgeOutcome.RESOLVED:
        return
    if outcome is BridgeOutcome.UNAUTHORIZED:
        raise OperatorError(
            f"question '{question_id}' takes an answer only from "
            "escalation.authorized_responders; answer it with "
            f"`ergane answer {question_id} <text> --as <identity>`"
        )
    if outcome is BridgeOutcome.SIGNAL_FAILED:
        raise OperatorError(
            f"question '{question_id}': the orchestrator could not be reached; "
            "nothing was recorded, so the answer can be sent again",
            EXIT_TRANSPORT,
        )
    raise OperatorError(
        f"question '{question_id}' was settled while this answer was on its way "
        f"({outcome.value}); this answer was not recorded"
    )


def resolve_command(args: argparse.Namespace) -> int:
    """List pending escalations or send `escalation_resolved`."""
    return asyncio.run(_resolve(args.epic_id, args.escalation_id, args.choice))


def names_a_compiled_artifact(argument: str) -> bool:
    """Does this argument name a file on disk rather than an epic?

    Structural, and deliberately not a filesystem probe.  A spec directory's
    name is a single path component and no epic id ends in `.json`, so an
    argument carrying a separator or that suffix is a path the operator typed
    on purpose.  Deciding by "does this file exist?" instead is the one rule
    that could silently reinterpret a mistyped path as an epic id (068 trap 8):
    the path would miss, fall through to the epic-id branch, and be refused
    against a specs root the operator never mentioned, with the typo invisible.

    The two forms are therefore disjoint by construction, not by precedence.
    """
    return Path(argument).name != argument or argument.endswith(".json")


def resolve_reset_graph(
    argument: str, specs_root: str, target_repo: str | None = None
) -> tuple[WorkGraph, bool]:
    """The graph `reset` and `salvage` act on, from an epic id or an artifact path.

    With it, whether its target repository is only a guess: nobody named one and
    no compiled graph recorded one, so it is the checkout the spec was read from.

    An epic id resolves `<specs_root>/<epic_id>/workgraph.json` off disk, and
    there is no Temporal read that could supply the graph instead.  `describe()`
    exposes memo and static details only — no input — `ergane build start` sets
    no memo, and `fetch_history()` is gone past retention, which is precisely
    the state `reset` exists for.

    The roadmap compiles its graph in memory and never writes that file, so an
    epic it dispatched has only its `spec.md`.  That is compiled here, in memory
    too: these verbs need the node ids and the target repository, and a spec
    supplies the first of those.

    `target_repo` overrides whichever repository the graph names.  An artifact
    path is still accepted, unchanged in meaning (US3-S4).
    """
    if target_repo is not None:
        named = Path(target_repo).resolve()
        if checkout_root(named) is None:
            raise OperatorError(f"--target-repo {named} is not a git checkout")
        target_repo = str(named)
    if names_a_compiled_artifact(argument):
        graph = _read_compiled(Path(argument))
    else:
        directories = [
            (Path(specs_root) / name).resolve() for name in store_epic_ids(argument)
        ]
        compiled = next(
            (d / ARTIFACT_NAME for d in directories if (d / ARTIFACT_NAME).is_file()),
            None,
        )
        authored = next((d for d in directories if (d / SPEC_NAME).is_file()), None)
        if compiled is not None:
            graph = _read_compiled(compiled)
        elif authored is not None:
            return _compile_in_memory(authored, target_repo), target_repo is None
        else:
            raise OperatorError(
                f"no epic '{argument}' is compiled here (looked for "
                f"{directories[0] / ARTIFACT_NAME}, and for a {SPEC_NAME} beside "
                f"it to compile); pass --specs-root, or give the path to a "
                f"compiled {ARTIFACT_NAME} instead of an epic id"
            )
    if target_repo is not None:
        graph = replace(graph, target_repo=target_repo)
    return graph, False


def _read_compiled(location: Path) -> WorkGraph:
    try:
        return load_workgraph(location)
    except WorkGraphError as error:
        raise OperatorError(str(error)) from error


def _compile_in_memory(spec_dir: Path, target_repo: str | None) -> WorkGraph:
    """One spec's graph, for the ids in it, with nothing written back.

    `tasks.md` is left out on purpose: its slices order nodes and can refuse a
    spec, and neither has any bearing on what a finished epic left behind.

    The repository in use is printed because it may be a guess. An epic is built
    in the worker's clone, and read against another one it left nothing at all.
    """
    spec_path = spec_dir / SPEC_NAME
    guessed = target_repo is None
    if target_repo is None:
        checkout = checkout_root(spec_dir)
        if checkout is None:
            raise OperatorError(
                f"{spec_dir} is not inside a git checkout, so it does not say "
                "which repository the epic was built in; pass --target-repo"
            )
        target_repo = str(checkout)
    try:
        graph = derive_workgraph(
            spec_path.read_text(encoding="utf-8"),
            epic_id=spec_dir.name,
            feature=spec_dir.name,
            specs_root=str(spec_dir.parent),
            target_repo=target_repo,
            slice_contention="advise",
        )
    except (OSError, UnicodeDecodeError, DerivationError) as error:
        raise OperatorError(f"{spec_path}: {error}") from error
    hint = " (pass --target-repo if it was built in another clone)" if guessed else ""
    print(f"graph compiled from {spec_path}; target repository {target_repo}{hint}")
    return graph


def reset_command(args: argparse.Namespace) -> int:
    """Archive the survivors of a terminated epic so it can be relaunched safely."""
    graph, repo_is_a_guess = resolve_reset_graph(
        args.epic_id, args.specs_root, args.target_repo
    )
    return asyncio.run(_reset_epic(graph, repo_is_a_guess=repo_is_a_guess))


#: States in which something is actually being done — a key issued, an agent
#: writing, gates running, a PR riding the queue — and so work `reset` must not
#: archive out from under. `WAITING_OPERATOR`, `PENDING` and the terminals are
#: absent on purpose: a parked question is a wait, and an undispatched node has
#: nothing in flight to interrupt.
_NODE_STATES_AT_WORK = frozenset(
    {
        NodeState.KEY_ISSUED,
        NodeState.RUNNING,
        NodeState.VERIFYING,
        NodeState.PASSED,
        NodeState.PR_OPEN,
        NodeState.ENQUEUED,
    }
)


def nodes_at_work(document: Mapping[str, Any]) -> tuple[str, ...]:
    """Which of an epic's nodes are in flight, as opposed to waiting on a human.

    A node parked on a page reads `VERIFYING`, exactly as one whose gates run
    does, so `state` alone cannot tell work from waiting and `awaiting_operator`
    is what does — the distinction 068 trap 7 insists on. Read off the query's
    raw document, so an epic whose history predates the field still answers: no
    field counts as working, the safe direction, because the other one archives
    a worktree an agent is writing to.
    """
    nodes = document.get("nodes") or {}
    return tuple(
        node_id
        for node_id, node in sorted(nodes.items())
        if node.get("state") in _NODE_STATES_AT_WORK
        and not node.get("awaiting_operator")
    )


def nodes_awaiting_operator(document: Mapping[str, Any]) -> tuple[str, ...]:
    """Which of an epic's nodes are parked on a human — a page, or a question."""
    nodes = document.get("nodes") or {}
    return tuple(
        node_id
        for node_id, node in sorted(nodes.items())
        if node.get("awaiting_operator")
    )


def reset_refusal(epic_id: str, document: Mapping[str, Any]) -> str | None:
    """Why a *running* epic may not be reset, or `None` when it may (FR-007).

    `reset` used to refuse every epic whose workflow was RUNNING, and a stalled
    escalation is precisely what keeps one running. What replaces that is
    narrower than "no node is working": a running epic is reset **only** when
    somebody is being waited on *and* nothing is in flight behind them.

    Without the first half, an epic that started and has not yet dispatched (all
    `PENDING`, or nothing reported) would pass, and reset would archive the
    worktrees it is about to prepare — `PENDING` is not itself work, so the
    guard against that race is the *presence of a waiter*. Without the second,
    US2-S4's control is gone: an epic paging about one node while another builds
    would be reset out from under the live one. The fall-through message is the
    one this verb has always printed, so a refusal reads the same as before.
    """
    refusal = (
        f"epic '{epic_id}' is running (workflow id {workflow_id(epic_id)}); "
        "refusing to reset "
    )
    working = nodes_at_work(document)
    if working:
        return refusal + (
            f"while {', '.join(working)} "
            f"{'is' if len(working) == 1 else 'are'} still working"
        )
    if not nodes_awaiting_operator(document):
        return refusal + "while the workflow is active"
    return None


@dataclass(frozen=True)
class NoForge:
    """Why a reset resolved no forge, and whether that leaves work undone.

    The distinction is the whole of it, and getting it wrong costs the operator
    real time either way: a clone with no remote never pushed a node branch, so
    there is *nothing to do* and saying "not done" would send them looking for a
    pull request that was never opened. A forge that could not be built is work
    genuinely *undone*, and saying "nothing to do" would hide it (FR-011).
    """

    reason: str
    undone: bool


def _reset_forge(target_repo: Path | str) -> tuple[Any | None, NoForge | None]:
    """The forge whose state this reset must clear, or why there is none.

    Never raises, and never spawns anything to find out (069-US3, FR-011): a
    clone with no `origin` never pushed a node branch, so there is no forge state
    to clear and building a forge would be a subprocess asked a question already
    answered — which is also what keeps every offline reset test in this
    repository offline. A forge that cannot be *resolved* — an unknown name in
    the manifest, an unreadable manifest — is reported the same way a forge that
    cannot be reached is, because the operator's position is identical: the local
    reset is done and the forge work is theirs to finish.
    """
    repo = Path(target_repo)
    if not repo.is_dir():
        return None, NoForge(
            f"the target repository is not on this machine: {repo}", undone=True
        )
    if not has_remote(repo, "origin"):
        return None, NoForge(
            f"{repo} has no 'origin' remote, so no node branch was ever pushed",
            undone=False,
        )
    try:
        return resolve_forge_for_repo(repo_path=str(repo)), None
    except (UnknownForgeError, FactoryConfigError, ForgeError, OSError) as error:
        return None, NoForge(
            f"no forge could be resolved for {repo}: {error}", undone=True
        )


def _forge_reset_lines(
    forge: Any | None,
    absent: NoForge | None,
    epic_id: str,
    node_id: str,
    *,
    kept: bool = False,
) -> list[str]:
    """One node's forge cleanup, as the operator reads it.

    Every line is prefixed `forge:`, and an undone one says `not done` and names
    the head, so FR-011's report is a remedy rather than a complaint: what is
    printed is enough to finish the job by hand.

    `kept` is the local half's answer that the branch is in somebody's checkout.
    Retiring the head on the forge would take from under them the branch the line
    above has just said was left alone.
    """
    head = branch_name(epic_id, node_id)
    if forge is None:
        stated = absent or NoForge("no forge was resolved", undone=True)
        if not stated.undone:
            return [f"forge: nothing to do — {stated.reason}"]
        return [f"forge: not done for {head} — {stated.reason}"]
    if kept:
        return [
            f"forge: not done for {head} — the branch was kept, so its pull request "
            "and its head stay until the node is reset again"
        ]

    result = reset_node_on_forge(
        forge, head=head, note=reset_note(epic_id, node_id)
    )
    lines = [f"forge: {action}" for action in result.done]
    lines += [f"forge: not done — {undone}" for undone in result.not_done]
    return lines


async def _epic_document(handle: Any) -> Mapping[str, Any]:
    """What an epic says of itself, closed or not, or nothing when it cannot be asked."""
    try:
        document = await handle.query(
            "epic_status", rpc_timeout=timedelta(seconds=STATUS_READ_TIMEOUT_S)
        )
    except QUERY_REFUSED:
        return {}
    except TRANSPORT_FAILED:
        return {}
    return document if isinstance(document, Mapping) else {}


def _refuse_a_wrong_guess(graph: WorkGraph, document: Mapping[str, Any]) -> None:
    """Refuse when the epic names another repository than the one worked out for it.

    With no worktree left to ask, the wrong clone has nothing of the epic's and
    would report every node as `nothing to do`, while its branches wait where it
    was built.
    """
    recorded = document.get("target_repo")
    try:
        if not recorded or same_clone(recorded, graph.target_repo):
            return
    except WorktreeError as error:
        raise OperatorError(str(error)) from error
    raise OperatorError(
        f"epic '{graph.epic_id}' was built in {recorded}, not in "
        f"{graph.target_repo}; nothing was reset. Run it again with "
        f"--target-repo {recorded}, or the path that clone has on this machine"
    )


def _worktrees_elsewhere(graph: WorkGraph, factory_root: Path) -> dict[str, Path]:
    """Which nodes' surviving worktrees another clone owns, and which clone.

    `git worktree remove` fails on one of those, after its tree has been
    committed, so `reset` leaves them alone. Only when this clone owns none of
    the survivors is it simply the wrong one, and refused before the first node:
    an epic relaunched against a second clone can leave worktrees in both, and
    refusing those outright would refuse the reset from either side.
    """
    elsewhere: dict[str, Path] = {}
    owned_here = False
    for node in graph.nodes:
        try:
            survivor = surviving_worktree(
                graph.target_repo, graph.epic_id, node.id, factory_root=factory_root
            )
        except WorktreeError as error:
            raise OperatorError(str(error)) from error
        if survivor is None:
            continue
        if survivor.owned:
            owned_here = True
        elif survivor.owner is not None:
            elsewhere[node.id] = survivor.owner
    if elsewhere and not owned_here:
        raise OperatorError(
            f"{_owners_named(elsewhere)}, not to {graph.target_repo}; nothing was "
            f"reset. {_rerun_elsewhere(elsewhere)}"
        )
    return elsewhere


def _owners_named(elsewhere: Mapping[str, Path]) -> str:
    return "; ".join(
        f"{node_id}'s worktree belongs to {owner}"
        for node_id, owner in elsewhere.items()
    )


def _rerun_elsewhere(elsewhere: Mapping[str, Path]) -> str:
    owners = dict.fromkeys(elsewhere.values())
    flags = " and then with ".join(f"--target-repo {owner}" for owner in owners)
    return f"Run it again with {flags}"


async def _reset_epic(
    graph: WorkGraph, *, forge: Any | None = None, repo_is_a_guess: bool = False
) -> int:
    """Reset every node the graph names, after one Temporal read proves it is safe.

    Two halves, in this order and never the other one (069-US3). The local half
    archives the survivors; the forge half closes the node's open pull request
    and retires the head it pushed, which is what a rebuilt node collides with.
    Local first because its archive is the part that must always happen: the
    rename needs nothing off this machine, and it is what the operator is
    recovering with.

    Since 100-US1 the local half also retires that head, and the reason is that
    the forge half is the one that can be *absent*. `_reset_forge` answers "no
    forge" for a manifest it cannot read, a forge name it does not know and a
    forge that will not build; each of those reports the head as `not done` and
    leaves it on the remote, which is the mine 100 is about — a rebuilt node
    refused non-fast-forward after it has already passed verification. The local
    half reaches that ref over plain git on `origin`, the same channel the push
    used, so it is available wherever the head got there in the first place, and
    it degrades to a report when that channel is not (100 FR-003).

    The forge half is not thereby redundant: it closes the proposal, which no
    amount of git can do, and `retire_head` reports "no head on the forge" for
    one the local half has already removed.

    `forge` is the seam tests put a repository behind. Left unset — every
    operator invocation — the forge is the one the target repository declares,
    resolved once for the whole graph rather than per node.

    `repo_is_a_guess` is `resolve_reset_graph`'s: a repository nobody named is
    checked against the one the epic recorded, while the epic can still be asked.
    """
    client = await _connect()
    handle = client.get_workflow_handle(workflow_id(graph.epic_id))
    try:
        described = await handle.describe()
    except RPCError as error:
        if error.status is RPCStatusCode.NOT_FOUND:
            # Absence of workflow history is not an error for a cleanup verb.
            described = None
        else:
            raise OperatorError(
                f"cannot verify epic '{graph.epic_id}': {error}", EXIT_TRANSPORT
            ) from error

    waiting: tuple[str, ...] = ()
    document: Any = None
    if described is not None and described.status is not None:
        if described.status.name == "RUNNING":
            try:
                document = await handle.query("epic_status")
            except QUERY_REFUSED:
                document = None
            # A query refused, or answered unreadably, is never read as
            # "nothing is running": the alternative is archiving the worktree of
            # an epic that could not be asked what it was doing.
            if not isinstance(document, Mapping):
                raise OperatorError(
                    f"epic '{graph.epic_id}' is running (workflow id "
                    f"{workflow_id(graph.epic_id)}) and would not say what it "
                    "is doing; refusing to reset while the workflow is active"
                )
            refusal = reset_refusal(graph.epic_id, document)
            if refusal is not None:
                raise OperatorError(refusal)
            waiting = nodes_awaiting_operator(document)

    if repo_is_a_guess and described is not None:
        _refuse_a_wrong_guess(
            graph,
            await _epic_document(handle) if document is None else document,
        )

    factory_root = select_factory_root().path

    elsewhere = _worktrees_elsewhere(graph, factory_root)

    resolved, absent = (
        (forge, None) if forge is not None else _reset_forge(graph.target_repo)
    )

    for node in graph.nodes:
        if node.id in elsewhere:
            print(f"{node.id}: left alone, its worktree belongs to {elsewhere[node.id]}")
            continue
        actions = reset_worktree(
            graph.target_repo,
            graph.epic_id,
            node.id,
            factory_root=factory_root,
        )
        print(f"{node.id}: {', '.join(actions)}")
        for line in _forge_reset_lines(
            resolved, absent, graph.epic_id, node.id,
            kept=node_branch_kept(graph.target_repo, graph.epic_id, node.id),
        ):
            print(f"  {line}")

    if waiting:
        # Archived, and the epic is still alive holding an unanswered page. Name
        # the verb that ends it rather than ending it here: FR-008 makes that
        # the operator's own choice, and a reset that quietly killed would press
        # the button for them.
        print(
            f"note: epic '{graph.epic_id}' is still running, waiting on an "
            f"operator for {', '.join(waiting)}; "
            f"end it with `ergane build kill {graph.epic_id}`",
            file=sys.stderr,
        )

    if elsewhere:
        raise OperatorError(
            f"{', '.join(elsewhere)} not reset: {_owners_named(elsewhere)}. "
            f"{_rerun_elsewhere(elsewhere)}"
        )
    return EXIT_OK



def salvage_command(args: argparse.Namespace) -> int:
    """Report what every node of a compiled graph left behind. Reads, never writes.

    Shaped like `reset_command` — a compiled graph in, one block per node out —
    and deliberately unlike it in the one respect that matters: no Temporal
    client. `reset` reads the workflow because it is about to *change* the
    repository and must not do that under a running epic. This verb changes
    nothing, and the moment it is most needed is the moment a terminated epic's
    workflow has already aged out of Temporal (047 FR-010, SC-005). A read that
    required the server would be unavailable exactly when the question is asked.

    Every answer is exit 0. A node that never dispatched, a target with no
    remote and a remote that cannot be reached are all normal answers to "is my
    work anywhere?", not errors — the only refusal is a target repository that
    is not on this machine, because reporting a mistyped path as a graph's
    worth of nodes that left nothing is the one wrong answer this verb could
    give that an operator would believe.
    """
    graph, _ = resolve_reset_graph(args.graph, args.specs_root, args.target_repo)

    repo = Path(graph.target_repo)
    if not repo.is_dir():
        raise OperatorError(
            f"the graph's target repository is not on this machine: {repo} "
            f"(the graph is {args.graph})"
        )

    for node in graph.nodes:
        print(_salvage_block(read_node_salvage(repo, graph.epic_id, node.id)))
    return EXIT_OK


def _salvage_block(report: NodeSalvage) -> str:
    """One node's answer, as the operator reads it.

    The per-attempt refs are printed under their full names rather than as an
    attempt number, which is the second thing this verb is for: the convention
    `refs/salvage/<epic>/<node>/attempt-<n>-<sha12>` was documented only in
    `worktree.py`'s module docstring, and an operator who has seen the ref
    printed once can go back to plain git without reading the source.
    """
    lines = [f"{report.node_id}  {report.branch}"]
    if report.tip:
        lines.append(f"  tip          {report.tip}  {report.tip_subject}")
    else:
        lines.append("  tip          none: this node's branch is not in this clone")
    lines.append(
        f"  off-machine  {report.off_machine.value} ({report.off_machine_detail})"
    )
    lines += [
        f"  {archive.branch}  {archive.sha}  {archive.subject}  "
        f"({archive.off_machine.value})"
        for archive in report.archives
    ]
    if report.attempts:
        lines += [
            f"  {attempt.ref}  {attempt.sha}  {attempt.subject}"
            for attempt in report.attempts
        ]
    else:
        lines.append("  salvage refs none")
    return "\n".join(lines)


async def _resolve(
    epic_id: str, escalation_id: str | None, choice: str | None
) -> int:
    store_path = existing_verification_store()
    if escalation_id is None:
        pending = _read_pending(store_path, "escalations", pending_escalations)
        escalations = [e for e in pending if _names_epic(e.epic_id, epic_id)]
        if not escalations:
            elsewhere = (e.epic_id for e in pending)
            print(_nothing_pending_line("escalations", epic_id, store_path, elsewhere))
            return EXIT_OK
        now = datetime.now(timezone.utc)
        for e in escalations:
            choices = ", ".join(sorted(c.value for c in e.choices))
            silence = (e.default_choice or EscalationChoice.KILL).value
            print(
                f"{e.escalation_id}  {e.node_id}  "
                f"expires {expiry_phrase(e.expires_at, now)}\n"
                f"  choices: {choices}; silence applies {silence}"
            )
        return EXIT_OK

    conn = verify_connect(store_path)
    try:
        record = get_escalation(conn, escalation_id)
        if record is None:
            raise OperatorError(
                f"escalation '{escalation_id}' is not on record "
                f"({store_reading(store_path)}); nothing was signalled"
            )
        # Through the seam, for the reason `_answer` records above.
        if not _names_epic(record.epic_id, epic_id):
            raise OperatorError(
                f"escalation '{escalation_id}' belongs to epic "
                f"'{record.epic_id}', not '{epic_id}'; nothing was signalled"
            )
        if record.resolution is not None:
            if record.resolution == EXPIRED:
                raise OperatorError(
                    f"escalation '{escalation_id}' has expired; "
                    "nothing was signalled"
                )
            raise OperatorError(
                f"escalation '{escalation_id}' is already "
                f"{str(record.resolution).lower()}; nothing was signalled"
            )

        allowed = {c.value for c in record.choices}
        if choice is None:
            choices_text = ", ".join(sorted(allowed))
            print(
                f"escalation '{escalation_id}' offers: {choices_text}\n"
                "no choice given; nothing was signalled"
            )
            return EXIT_USER
        if choice not in allowed:
            choices_text = ", ".join(sorted(allowed))
            raise OperatorError(
                f"choice '{choice}' is not one of {choices_text}; "
                "nothing was signalled"
            )

        client = await _connect()
        # Through the row's routing column, for the reason `_answer` records.
        handle = client.get_workflow_handle(record.workflow_id)
        try:
            await handle.signal(SIGNAL_NAME, args=[escalation_id, choice])
        except RPCError as error:
            if error.status is RPCStatusCode.NOT_FOUND:
                raise OperatorError(
                    f"no epic '{epic_id}' is running here "
                    f"({looked_for(epic_id)})"
                ) from error
            from factory.cli.errors import EXIT_TRANSPORT

            raise OperatorError(
                f"cannot signal epic '{epic_id}': {error}", EXIT_TRANSPORT
            ) from error
        print(
            f"sent escalation_resolved to {workflow_id(epic_id)} "
            f"for escalation {escalation_id}: {choice}"
        )
        return EXIT_OK
    finally:
        conn.close()


# --- parser -------------------------------------------------------------------


def _add_graph_location(parser: argparse.ArgumentParser) -> None:
    """Where an epic id finds its graph, for the two verbs that take either form."""
    parser.add_argument(
        "--specs-root",
        dest="specs_root",
        default=DEFAULT_SPECS_ROOT,
        help=(
            f"where the epic's compiled {ARTIFACT_NAME}, or the {SPEC_NAME} it is "
            f"compiled from, lives (default: {DEFAULT_SPECS_ROOT})"
        ),
    )
    parser.add_argument(
        "--target-repo",
        dest="target_repo",
        default=None,
        help=(
            "the clone the epic was built in (default: the one the compiled "
            "graph names, or the repository holding the spec)"
        ),
    )


def _add_rebuild_landed_flag(parser: argparse.ArgumentParser) -> None:
    """The one way past `landed_story_findings`, on both verbs that dispatch."""
    parser.add_argument(
        "--rebuild-landed",
        action="store_true",
        help=(
            "build stories that are already on the landing branch again, for "
            "example after a revert (default: refuse a graph that holds one)"
        ),
    )


def add_parser(subparsers: Any) -> None:
    parser = subparsers.add_parser(
        "build",
        help="start, watch and signal an epic",
        description="Start an epic, read its state, and send workflow signals.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    start = commands.add_parser(
        "start", help="start the epic a compiled graph declares"
    )
    start.add_argument("graph", help=f"path to a compiled {ARTIFACT_NAME}")
    start.add_argument(
        "--max-concurrent-nodes",
        type=_positive_int,
        default=1,
        help=(
            "how many ready nodes the scheduler may have in flight at once "
            "(default: 1)"
        ),
    )
    start.add_argument("--complete-input-grant", help="private operator file for the finite 237 review exception")
    add_promotion_persona_flag(start)
    # 081-US1 (FR-001): the merge queue's knobs, on the verb that starts the
    # epic they govern. Declared through the shared module so `ergane roadmap
    # start` offers the same five flags with the same spellings and refusals.
    add_landing_dial_flags(start)
    _add_rebuild_landed_flag(start)
    start.set_defaults(run=start_command)

    ship = commands.add_parser(
        "ship",
        help="validate, derive and start one epic with a confirmation pause",
        description=(
            "Run `spec validate` and `spec derive` for one spec, print a summary "
            "of the compiled graph, then pause for confirmation before dispatching "
            "the epic.  With --yes the pause is skipped."
        ),
    )
    ship.add_argument("spec_dir", help="the feature directory holding spec.md")
    ship.add_argument(
        "--target-repo",
        required=True,
        help="worker-host path to the repository the epic builds in",
    )
    ship.add_argument(
        "--specs-root",
        dest="specs_root",
        default=DEFAULT_SPECS_ROOT,
        help=f"where the worker finds feature specs (default: {DEFAULT_SPECS_ROOT})",
    )
    ship.add_argument(
        "-o",
        "--output",
        default=None,
        help="write the artifact here instead of <spec-dir>/workgraph.json",
    )
    ship.add_argument(
        "--delta",
        action="store_true",
        help="derive only the work that remains against the landed baseline",
    )
    ship.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="emit validate/derive output as JSON instead of human prose",
    )
    ship.add_argument(
        "--max-concurrent-nodes",
        type=_positive_int,
        default=1,
        help=(
            "how many ready nodes the scheduler may have in flight at once "
            "(default: 1)"
        ),
    )
    add_promotion_persona_flag(ship)
    add_landing_dial_flags(ship)
    _add_rebuild_landed_flag(ship)
    ship.add_argument(
        "--yes",
        action="store_true",
        help="skip the interactive confirmation",
    )
    ship.set_defaults(run=ship_command)

    status = commands.add_parser("status", help="what one epic is doing right now")
    status.add_argument("epic_id", help="the epic id (the spec directory's name)")
    status.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="print the query result verbatim instead of the human view",
    )
    status.set_defaults(run=status_command)

    credential_status_parser = commands.add_parser(
        "credential-status",
        help=(
            "show Claude/subscription credential readiness; use --runner and "
            "--route for an explicit selection"
        ),
        description=(
            "With no selector this is the backward-compatible Claude/subscription "
            "status. --runner and --route select an explicit effective route."
        ),
    )
    credential_status_parser.add_argument(
        "--runner",
        choices=[runner.value for runner in CredentialRunner],
        help="the runner whose credential readiness to report",
    )
    credential_status_parser.add_argument(
        "--route",
        choices=[route.value for route in CredentialRoute],
        help="the effective route to report (default depends on --runner)",
    )
    credential_status_parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="emit the status as JSON instead of the human view",
    )
    credential_status_parser.set_defaults(run=credential_status_command)

    for name, signal_help in (
        ("pause", "pause dispatching; the in-flight node finishes"),
        ("resume", "release the scheduler after a pause"),
        ("kill", "stop the epic, in-flight attempt included"),
    ):
        sub = commands.add_parser(name, help=signal_help)
        sub.add_argument("epic_id", help="the epic id (the spec directory's name)")
        if name == "kill":
            sub.add_argument(
                "--yes",
                action="store_true",
                help="skip the interactive confirmation",
            )
        if name == "pause":
            sub.set_defaults(run=pause_command)
        elif name == "resume":
            sub.set_defaults(run=resume_command)
        else:
            sub.set_defaults(run=kill_command)

    answer = commands.add_parser(
        "answer",
        help="list pending questions or answer one",
    )
    answer.add_argument("epic_id", help="the epic id (the spec directory's name)")
    answer.add_argument(
        "question_id",
        nargs="?",
        help=(
            "the question id to answer; omit to list pending questions "
            "(`ergane questions list` is the read that cannot answer)"
        ),
    )
    answer.add_argument(
        "text",
        nargs="?",
        help="the answer text; required when question_id is given",
    )
    answer.set_defaults(run=answer_command)

    resolve = commands.add_parser(
        "resolve",
        help="list pending escalations or resolve one",
    )
    resolve.add_argument("epic_id", help="the epic id (the spec directory's name)")
    resolve.add_argument(
        "escalation_id",
        nargs="?",
        help=(
            "the escalation id to resolve; omit to list pending escalations "
            "(`ergane escalations list` is the read that cannot resolve)"
        ),
    )
    resolve.add_argument(
        "choice",
        nargs="?",
        help="the choice to record; required when escalation_id is given",
    )
    resolve.set_defaults(run=resolve_command)

    reset = commands.add_parser(
        "reset",
        help="archive a terminated epic's survivors so it can be relaunched",
        description=(
            "Keyed by the epic id, like every other verb that acts on an epic "
            f"already started. The compiled {ARTIFACT_NAME} is resolved from "
            f"<specs-root>/<epic-id>/{ARTIFACT_NAME} rather than read off the "
            "workflow, because it cannot be read off the workflow: describe() "
            "exposes no input, start sets no memo, and history is gone past "
            "retention by the time a reset is wanted. An epic the roadmap "
            f"dispatched has no such file, so its {SPEC_NAME} is compiled in "
            f"memory instead. A path to a compiled {ARTIFACT_NAME} is still "
            "accepted and still means what it did."
        ),
    )
    reset.add_argument(
        "epic_id",
        help=(
            "the epic id (the spec directory's name); a path to a compiled "
            f"{ARTIFACT_NAME} is still accepted"
        ),
    )
    _add_graph_location(reset)
    reset.set_defaults(run=reset_command)

    salvage = commands.add_parser(
        "salvage",
        help="what each of an epic's nodes left behind in the target repo",
        description=(
            "Read-only. For every node of an epic's graph, report the node's "
            "branch and tip, every per-attempt salvage ref "
            "(refs/salvage/<epic>/<node>/attempt-<n>-<sha12>), and whether the "
            "branch exists off this machine. Needs no Temporal server, which is "
            "the point: a terminated epic's workflow is usually gone by the time "
            "anyone asks."
        ),
    )
    salvage.add_argument(
        "graph",
        help=f"path to a compiled {ARTIFACT_NAME}, or an epic id as `reset` takes it",
    )
    _add_graph_location(salvage)
    salvage.set_defaults(run=salvage_command)

    attempts = commands.add_parser(
        "attempts",
        help="what each of an epic's attempts was verified on",
        description=(
            "Read-only. One line per recorded verification: the node, the "
            "attempt, the verdict, what the judge answered, and how much of "
            "the diff it was actually shown — abridged with its numbers, whole, or not "
            "recorded for rows written before the factory measured it. Reads "
            "the evidence store, so it needs no Temporal server: the row "
            "outlives the workflow, and the question is usually asked after "
            "the execution has aged out."
        ),
    )
    attempts.add_argument("epic_id", help="the epic id (the spec directory's name)")
    attempts.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="print the typed verification rows as JSON",
    )
    attempts.set_defaults(run=attempts_command)

    why = commands.add_parser(
        "why",
        help="assemble the causal chain behind a node's failure, ended or not",
        description=(
            "Read-only. For one node — or every node of the epic — "
            "print each recorded verdict, the failing gate with a bounded tail of "
            "its output, the judge's feedback where one exists, the queue "
            "outcomes the landing recorded, the transcript directory of the "
            "latest attempt (composed, never read), and the terminal reason. "
            "A node still going prints where it stands first. Joins the verification store with the live epic_status query; the "
            "ending is available only while the execution is."
        ),
    )
    why.add_argument("epic_id", help="the epic id (the spec directory's name)")
    why.add_argument(
        "node_id",
        nargs="?",
        help=(
            "the node to explain; omit to report every node of the epic"
        ),
    )
    why.set_defaults(run=why_command)

    complete_node_externally = commands.add_parser(
        "complete-node-externally",
        help="tell the epic a node was finished by the operator",
        description=(
            "Signal that the operator has finished a stuck node by hand. "
            "The branch becomes the node's result; the provenance string is "
            "recorded in the verification store."
        ),
    )
    complete_node_externally.add_argument(
        "epic_id", help="the epic id (the spec directory's name)"
    )
    complete_node_externally.add_argument(
        "node_id", help="the user-story id the signal is for"
    )
    complete_node_externally.add_argument(
        "branch", help="the branch the operator's work is on"
    )
    complete_node_externally.add_argument(
        "--provenance",
        required=True,
        help="who completed the work and how (e.g. 'operator:manual-2026-08-17')",
    )
    complete_node_externally.set_defaults(run=complete_node_externally_command)

    external_completion_count_parser = commands.add_parser(
        "external-completion-count",
        help="how many times the operator hand-back hatch has been used",
        description=(
            "Read the durable count of accepted external completions. "
            "Reports the total, the per-spec breakdown, and states that "
            "the target is zero. A store that has never recorded a use "
            "answers 0 explicitly, not as an empty table."
        ),
    )
    external_completion_count_parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="emit the count as JSON",
    )
    external_completion_count_parser.set_defaults(
        run=external_completion_count_command
    )


NOUN = Noun(
    name="build",
    summary="start, watch and signal an epic",
    order=30,
    add_parser=add_parser,
)
