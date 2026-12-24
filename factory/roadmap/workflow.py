"""The roadmap's scheduler: one long-lived workflow that dispatches specs as children.

US2's `RoadmapWorkflow` is the factory's second workflow type. Where
`EpicWorkflow` drives one spec's nodes to terminal states, `RoadmapWorkflow`
drives a whole `specs/` corpus's dispatchable specs to their child epics —
woken by each child's completion event, bounded to one concurrent epic by
default, parking any spec whose pre-dispatch refuses so one bad spec does not
stall the line. The gap it closes was measured the night the plan was drafted:
003 landed at 22:36 UTC and dev-ready 007 sat idle behind it for want of an
operator glance.

The scheduler is event-driven (FR-004): it computes the dispatchable set,
starts each as a child `EpicWorkflow`, and waits on the children's
completion. No interval poll for epic state exists anywhere — the one
capacity read per scheduling pass is a single activity call triggered by a
child completion, not a timer. "Landed" is derived from the child's returned
`EpicStatus` (FR-006's whole point): the epic `COMPLETED` *and* every node's
landing `MERGED`. An epic that completes with a `FAILED` node is finished
but not landed; its dependents stay blocked and the roadmap says why.

Three orderings carry the weight, and each is load-bearing:

1. **Pre-dispatch runs before every child starts** (FR-006, acceptance 1).
   Each dispatchable spec gets a fresh target clone at the current default
   branch, a derivation, the 006 preflight and the 003 onboarding — all as
   activities, because workflow code touches nothing. A refusal parks the
   spec with the finding verbatim and the roadmap proceeds to the next
   dispatchable spec, so one bad spec never stalls the line (acceptance 2).

2. **Landed is derived, never declared** (FR-006). The roadmap re-reads the
   corpus's frontmatter each pass and computes readiness against a resolver
   that consults the child results it has observed. A child that completed
   with every landing MERGED marks its spec observed-landed and unblocks its
   dependents in the same pass (acceptance 3); a child that completed without
   landing leaves dependents blocked and reports the dependency as
   finished-but-not-landed (acceptance 4). `EpicState` has no LANDED member;
   it stays derived, one level up from the workgraph's own discipline.

3. **The bound is a knob, and the order is declared** (FR-005). At most
   `max_concurrent_epics` children run at once (default one), and when two
   specs are simultaneously dispatchable the second waits for capacity in
   spec-directory order — the lexicographic order `read_roadmap` returns,
   which the numbered-directory convention makes the roadmap's declared
   order (acceptance 5). Capacity accounting counts every open `epic-*`
   workflow — the roadmap's own children *and* an operator-started epic
   mid-flight when the roadmap booted — so a restart never double-dispatches.

Child policies (no precedent in the repo, decided here, verified in T011):
`parent_close_policy=ABANDON` — killing or continuing the roadmap must never
kill an epic (SC-004) — and the default id-reuse policy, so a closed
`epic-<spec>` id is reusable (tonight's five-closed-runs precedent) while a
running collision parks the spec with the collision named, never adopts.

FR-009 (the credential discipline 001 established, extended one level up):
the master key lives only in the worker host environment and is read inside
the preflight activity's seam. No key value reaches the roadmap's workflow
input, a parked finding, a `roadmap_status` payload, or frontmatter parsing
output. The sweep (T012) asserts each surface.

Everything here is pure decision-making over recorded results: no filesystem,
no clock but `workflow.now()`, no randomness but `workflow.uuid4()`, and no
scheduling input but the corpus and the child results. Continue-as-new and
the operator signals (`pause_roadmap`/`resume_roadmap`/`promote_spec`) are
US3 — US2 runs the scheduler to quiescence and returns its status.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field, replace
from datetime import timedelta
from pathlib import Path
from typing import Any, Awaitable, Callable

from temporalio import activity, workflow
from temporalio.common import RetryPolicy, VersioningBehavior, WorkflowIDReusePolicy
from temporalio.exceptions import (
    ApplicationError,
    FailureError,
    is_cancelled_exception,
)
from temporalio.workflow import ParentClosePolicy

with workflow.unsafe.imports_passed_through():
    from factory.activities.notify_activities import (
        RecordRoadmapFailureInput,
        RecordRoadmapFailureResult,
        ResetRoadmapFailuresInput,
        SendRoadmapNoticeInput,
        record_roadmap_failure,
        reset_roadmap_failures,
        send_roadmap_notice,
    )
    from factory.notify.messages import (
        roadmap_failure_notice,
        roadmap_recovery_notice,
        roadmap_spec_failure,
    )
    from factory.activities.roadmap_activities import (
        CloneInput,
        CountOpenInput,
        DeriveInput,
        DriftInput,
        LandedInput,
        OnboardInput,
        PreflightInput,
        ReadLoopConfigInput,
        ReadLoopConfigResult,
        SpecRollupInput,
        clone_target,
        count_open_epics,
        derive_spec,
        drift_for_spec,
        follow_landing_branch,
        landed_for_spec,
        onboard_target,
        preflight_spec,
        read_loop_config,
        roll_up_landed_spec,
        tree_revision_activity,
        worker_revision_activity,
    )
    from factory.activities.verify_activities import (
        DEFAULT_VERIFICATION_DB_PATH,
        VERIFICATION_DB_PATH_ENV,
    )
    from factory.mergequeue.models import (
        LandingConfig,
        LandingState,
        TargetRepoProfile,
        landing_dials,
    )
    from factory.roadmap.models import (
        LandedKind,
        LandedStatus,
        Roadmap,
        RoadmapError,
        SpecEntry,
        SpecState,
        compute_readiness,
        read_roadmap,
    )
    from factory.versioning import workflow_versioning_behavior
    from factory.verify.models import VerificationConfig
    from factory.workgraph.models import EpicState
    from factory.workgraph.preflight import PreflightFinding
    from factory.workgraph.workflow import (
        TASK_QUEUE,
        EpicInput,
        EpicStatus,
        EpicWorkflow,
    )


#: The patch marker for filling a slot beside a running child. Decided once per
#: run — `workflow.patched` remembers its answer — so a run started on older code
#: keeps that code's order to its end.
_REFILL_PATCH = "roadmap-free-slot-is-refilled"

#: The patch marker for leaving a spec's text out of the workflow, decided once
#: per run in the same way (see `RoadmapWorkflow._spec_text`).
_SPEC_TEXT_PATCH = "roadmap-spec-text-stays-in-activities"

#: The patch marker for reporting a recovery before the idle wait.
_IDLE_RECOVERY_PATCH = "roadmap-idle-pass-reports-recovery"

#: Sentinel node id for a roadmap-level escalation.  A roadmap run is not a node,
#: but the escalations table is keyed by (epic_id, node_id); this sentinel keeps
#: roadmap failures in the same table and queryable as `node_id = 'roadmap'`.
_ROADMAP_NODE_ID = "roadmap"


def _is_epic_status(value: object) -> bool:
    """Runtime guard: a value can be interpreted as an `EpicStatus` (FR-005).

    The annotation `status: EpicStatus = handle.result()` only declares intent;
    a child returning `None` or a value from a different worker version can be
    a dataclass of the wrong shape. This guard checks the attributes the roadmap
    actually uses (`epic_state` and `nodes`) before `_landed_status_for` touches
    them (trap 2). `None` and dicts both fail here.
    """
    return hasattr(value, "epic_state") and hasattr(value, "nodes")


def _should_notify_failure(count: int) -> bool:
    """Throttle repeated identical failures geometrically (FR-003).

    The first failure is always reported; subsequent identical failures report
    only when the count is a power of three (1, 3, 9, 27, ...). This caps the
    message rate logarithmically: N consecutive failures produce at most
    ~log_3(N) pages.
    """
    if count <= 0:
        return False
    # A positive integer is a power of three iff repeatedly dividing by 3
    # reaches 1 with no remainder.
    while count % 3 == 0:
        count //= 3
    return count == 1


#: The id convention the roadmap takes: `roadmap-<specs-root-name>`, the sibling
#: of the epic CLI's `epic-<epic_id>` so the two id spaces cannot collide (the
#: plan's naming note). The spec dir under the roadmap is `<specs-root>/<dir>`,
#: and a child epic's id is `epic-<spec_dir>` — the epic CLI's own convention,
#: reused so an operator finds a roadmap-dispatched epic the same way they find
#: one they started by hand.
ROADMAP_ID_PREFIX = "roadmap-"


def roadmap_workflow_id(specs_root: str) -> str:
    """`roadmap-<specs-root-name>` — the roadmap's id, derived from its root.

    The specs root's directory name is the roadmap's identity (the plan's
    sibling convention to `epic-<epic_id>`), so two roadmaps over two different
    `specs/` roots never collide and an operator finds a roadmap by the root
    they pointed it at.
    """
    from pathlib import PurePosixPath

    return f"{ROADMAP_ID_PREFIX}{PurePosixPath(specs_root.rstrip('/')).name}"


#: The id a child epic runs under — the epic CLI's own convention, reused so a
#: roadmap-dispatched epic is indistinguishable from an operator-started one in
#: the Web UI and the capacity count.
def _epic_id_for(spec_dir: str) -> str:
    return f"epic-{spec_dir}"


#: 156-US2 (US2-S4, FR-003's conservative direction): the wording the park uses
#: when the worker's boot revision is `None` — a pre-053 worker stamps nothing,
#: so the comparison has one side missing. The vocabulary is the CLI refusal's
#: (`skew_refusal`, `factory/cli/nouns/build.py`), spelled here rather than
#: imported because FR-005 forbids the refusal path from importing code the
#: worker has not already imported, and a workflow module may not reach into the
#: CLI across the sandbox boundary. One vocabulary, two seams.
_UNKNOWN_REVISION_DETAIL = "worker revision is unknown"


#: What Python raises when two pieces of code disagree about a name or a
#: signature. Raised here and not by an activity, whose failure arrives wrapped.
_CODE_FAULTS = (TypeError, AttributeError, ImportError)


def _code_fault_note(worker_revision: str | None) -> str:
    """What to do about a `_CODE_FAULTS` failure, for the notice that carries it."""
    revision = f" (revision {worker_revision})" if worker_revision else ""
    return (
        ". This fault is in the factory's code and not in a spec. The usual cause is "
        f"that the code of the worker{revision} changed while this run was open: "
        "restart or redeploy the worker, and leave the specs as they are."
    )


def _skew_park_detail(
    worker_revision: str | None, tree_revision: str | None
) -> str | None:
    """The skew refusal the roadmap parks a spec with, or `None` to dispatch.

    156-US2 (FR-004): the roadmap's twin of the CLI's `skew_refusal` — same
    `None` arms, same remedy, different second value. The CLI compares the
    worker's boot revision against its own; the roadmap compares it against
    what the tree-revision activity answered, because the roadmap *is* the
    worker and needs the tree's answer read at ask time (FR-005).

    Pure and module-level like `_child_config`: a decision over data, testable
    without Temporal, and computable from the two strings alone — the boot
    stamp the payload carries and the activity's answer — so the refusal can
    never depend on code the worker has not already imported (FR-005).

    Worker-`None` is an unknown revision, which cannot be compared and parks
    (the conservative direction); tree-`None` is the tree's own blindness —
    the worker host is not a git checkout — and composes nothing, because
    "the tree cannot say what it is" is not skew and parking on it would lock
    every roadmap on such a host out of dispatching entirely. Equality is the
    aligned case, which adds nothing (FR-006: an aligned tick must not
    degrade dispatch into a park).

    The refusal is one line (US2-S2: it renders through the same park-reason
    surface every other park uses, and the standing contract is branch paths
    and cures), naming both revisions and the restart remedy — the same three
    facts the CLI refusal carries at the terminal.
    """
    remedy = "systemctl --user restart ergane-worker"
    if worker_revision is None:
        return (
            f"{_UNKNOWN_REVISION_DETAIL} (tree revision "
            f"{tree_revision or 'unknown'}); not dispatching an epic the "
            f"worker would wedge. Remedy: {remedy}."
        )
    if tree_revision is None:
        return None
    if worker_revision == tree_revision:
        return None
    return (
        f"worker is running different code: worker revision {worker_revision}, "
        f"tree revision {tree_revision} — not dispatching an epic the worker "
        f"would wedge in workflow-task retry. Remedy: {remedy}."
    )


def _child_config(
    pinned: VerificationConfig, requested: VerificationConfig
) -> VerificationConfig:
    """The ladder one child epic runs: the manifest's, plus the operator's rung.

    Two sources meet here, and until 075 only one of them arrived. Every dial
    of a child's ladder is read from the target clone's manifest at dispatch
    (023 US2) so that it belongs to the commit that will actually build, and
    `RoadmapInput.config` was passed straight past the child as a result —
    carried through continue-as-new, handed to nobody. That made the one field
    an operator can set on a roadmap (`--promotion-persona`, FR-008) a payload
    that reached no epic.

    The overlay is one field wide and it is an override, never a reset. A
    target repo that declares `ladder.promotion_persona` in its manifest has
    switched the rung on for itself; an operator who started the roadmap
    without the flag has said nothing about promotion, and saying nothing must
    not turn that rung off (FR-010). Nothing else the manifest pinned is
    touched — the flag names a promotion persona and has no standing over
    `max_attempts` or any other cap.

    Pure, and deliberately a module function rather than a line inside
    `_dispatch`: it is a decision over data, testable without Temporal, which
    is where constitution IV puts it.
    """
    if requested.promotion_persona is None:
        return pinned
    return replace(pinned, promotion_persona=requested.promotion_persona)


@dataclass(frozen=True)
class RoadmapInput:
    """One roadmap run's whole dispatch — the workflow's only argument.

    `specs_root` is the `specs/` corpus the roadmap reads each pass;
    `target_repo` is the worker-host path to the target clone each child epic
    dispatches against (bootstrap topology); `proxy_url` is where each child's
    virtual key is honored. `max_concurrent_epics` is the bound (FR-005),
    default one. The remaining fields pass through to each child's `EpicInput`
    unchanged — the roadmap does not choose a ladder or a landing policy, it
    forwards the operator's.

    `idle_rescan_s` is US3's idle-wait interval (FR-007): when nothing is
    dispatchable and nothing is in flight, the roadmap waits on a `rescan`
    signal or this timeout before re-reading the corpus. `None` means today's
    drain-and-exit behaviour (FR-006, acceptance 5).

    `carry_over` is US3's durability seam (FR-007): a run that resumes after a
    continue-as-new receives the previous run's observed landings, parked
    findings, promotions, pause flag, and bounds here, so the new run's empty
    instance fields are repopulated and the roadmap does not re-dispatch work
    whose result the carry-over already holds. `None` for the first run.

    No credential (FR-009): the master key lives in the worker environment and
    is read inside the preflight activity's seam, never here.
    """

    specs_root: str
    target_repo: str
    proxy_url: str
    max_concurrent_epics: int = 1
    #: How many ready nodes each child epic may have in flight at once (US2,
    #: FR-004). Defaulting to 1 preserves today's sequential behaviour for an
    #: unconfigured roadmap (acceptance 2). Validated in `run` beside the epic
    #: bound, and forwarded to every child `EpicInput`.
    max_concurrent_nodes: int = 1
    landing_config: LandingConfig = LandingConfig()
    #: 081-US3 (FR-009): which of those dials this roadmap's operator set, by
    #: name. Forwarded to every child epic beside the config itself, because a
    #: child that carried the values without them would report every dial as
    #: defaulted — "set but unreadable", the same defect US2 ended one layer up.
    landing_overrides: tuple[str, ...] = ()
    #: 109-US3: whether each child epic halts at PASSED rather than attempting
    #: to land. Forwarded unchanged to every child `EpicInput`.
    halt_after_pass: bool = False
    #: The operator's ladder overlay, not the ladder itself: every child epic's
    #: caps are read from the target clone's manifest at dispatch (023 US2),
    #: and `_child_config` lays the one field set here — `promotion_persona`
    #: (075 FR-008) — over the top.
    config: VerificationConfig = VerificationConfig()
    poll_interval_s: int = 30
    #: US3 idle-wait seconds (FR-007). `None` keeps drain-and-exit (FR-006).
    idle_rescan_s: int | None = None
    carry_over: "RoadmapCarryOver | None" = None
    #: 156-US2 (FR-004): the revision of the code the worker that imported this
    #: workflow was booted from — stamped at dispatch by the same interceptor
    #: that stamps `EpicInput` (053 US3), read by the skew check in `_dispatch`.
    #: `None` means the worker predates the stamp, which parks with the
    #: "unknown" wording rather than dispatching into a worker of unproven
    #: code. Defaulted so every payload written before this story decodes (the
    #: boundary rule `test_temporal_payload_shape.py` holds).
    worker_revision: str | None = None


@dataclass(frozen=True)
class ParkedFinding:
    """One spec the roadmap tried and refused, with the refusal verbatim (FR-006).

    `check` is the pre-dispatch stage that refused (`clone`, `derive`,
    `preflight:<finding.check>`, `onboarding`, `collision`);
    `detail` is the refusal the stage produced, carried verbatim so the
    operator's next move (fix the spec, the proxy, or the repo) is on the
    finding. A parked spec does not re-dispatch this run — the line does not
    retry one bad spec forever (plan § Edge Cases).
    """

    spec_dir: str
    check: str
    detail: str


@dataclass(frozen=True)
class RoadmapCarryOver:
    """US3's explicit state across a continue-as-new boundary (FR-007).

    The one moment continue-as-new is safe is quiescence — zero children open
    — and the carry-over is the fixed-size input the new run receives so it
    does not re-dispatch work the previous run already did. Everything *not*
    here is re-read on the new run (the corpus, the capacity), which is what
    makes "restarting re-reads the world" true for free (SC-004): a spec
    edited to `ready` between runs is seen, but a spec already observed-landed
    or already parked is not re-dispatched.

    `landed` and `parked` are the observed-landed and parked-finding maps the
    run accumulated; `promotions` are the spec dirs the operator promoted by
    signal (FR-008); `paused` is the pause flag (FR-008); `max_concurrent_epics`
    and `max_concurrent_nodes` are the bounds (FR-005/US2); `idle_rescan_s` is
    US3's idle configuration (FR-007). All are carried so a restart honours the
    operator's knobs (trap 4).

    No credential reaches any field (FR-009): `ParkedFinding.detail` carries a
    refusal's text, never a key; the maps hold spec dirs and `LandedStatus`es.
    """

    landed: tuple[tuple[str, LandedStatus], ...] = ()
    parked: tuple[ParkedFinding, ...] = ()
    promotions: tuple[str, ...] = ()
    paused: bool = False
    max_concurrent_epics: int = 1
    max_concurrent_nodes: int = 1
    idle_rescan_s: int | None = None
    #: The last complete query answer, captured at quiescence. It is read-only
    #: state for a query that arrives before the new run's corpus read; the
    #: fresh read remains the only scheduling authority. Defaulted so payloads
    #: written before it existed decode unchanged.
    previous_status: "RoadmapStatus | None" = None
    #: Specs whose child epic ended without a result: not dispatched again by
    #: this chain, and not in `landed`, because whether their stories landed is
    #: still the landing branch's to answer.
    ended: tuple[str, ...] = ()
    #: The chain this run belongs to when it reports failures
    #: (`RoadmapWorkflow`'s `_failure_chain_id`). Empty starts a chain of its own.
    failure_chain_id: str = ""

    @classmethod
    def from_state(
        cls,
        *,
        landed: dict[str, LandedStatus],
        parked: dict[str, ParkedFinding],
        promotions: dict[str, None] | set[str],
        paused: bool,
        max_concurrent_epics: int,
        max_concurrent_nodes: int,
        idle_rescan_s: int | None,
    ) -> "RoadmapCarryOver":
        """Build a carry-over from the run's live (mutable) state.

        The run holds its state in dicts (for `workflow.wait_condition`
        closures); the carry-over is frozen and ordered so the boundary
        payload is deterministic and serializable across the run.
        """
        return cls(
            landed=tuple(sorted(landed.items())),
            parked=tuple(parked[d] for d in sorted(parked)),
            promotions=tuple(sorted(set(promotions))),
            paused=paused,
            max_concurrent_epics=max_concurrent_epics,
            max_concurrent_nodes=max_concurrent_nodes,
            idle_rescan_s=idle_rescan_s,
        )

    def landed_map(self) -> dict[str, LandedStatus]:
        return dict(self.landed)

    def parked_map(self) -> dict[str, ParkedFinding]:
        return {p.spec_dir: p for p in self.parked}

    def promotion_set(self) -> set[str]:
        return set(self.promotions)


@dataclass(frozen=True)
class RoadmapSpecStatus:
    """One spec as an operator reads it (the `roadmap_status` query's answer).

    `state` is the declared intent; `rendered_state` is the state the operator
    sees (`amended` when a landed spec's fingerprints have drifted, otherwise
    the declared `state`). `dispatchable` is computed readiness; `blockers`
    names the unsatisfied edges; `landed` is whether this spec is itself
    observed-landed (a child returned COMPLETED with every landing MERGED);
    `unlanded` names dependencies that ran but did not land — the
    finished-but-not-landed report acceptance 4 demands, a subset of
    `blockers`. `landed_kind` is *how* this spec is landed — `ATTESTED`
    (frontmatter `state: landed`) or `OBSERVED` (a child returned landed) —
    `None` when it is not landed, so a report says why an edge is satisfied,
    not just that it is (FR-003, acceptance 5). `satisfied_as` carries the
    same distinction per satisfied dependency. `promoted` is US3's signal
    (FR-008): a draft the operator promoted is reported as promoted, not as
    `ready` in the file (the file remains the authority of record; the
    signal covers the gap until its next edit). `drifted` is US4's read-only
    signal: the frontmatter says `landed` but the fingerprints differ from
    their landing baseline.
    """

    spec_dir: str
    state: SpecState
    dispatchable: bool
    blockers: list[str]
    landed: bool
    unlanded: list[str]
    rendered_state: str = ""
    landed_kind: LandedKind | None = None
    satisfied_as: dict[str, LandedKind] = field(default_factory=dict)
    promoted: bool = False
    drifted: bool = False


@dataclass(frozen=True)
class RoadmapStatus:
    """The whole roadmap as an operator reads it — the query's answer and the
    run's result.

    `specs` is every spec in sorted order, `running` is the spec dirs whose
    child epics are in flight, `parked` is the specs refused this run with
    their findings verbatim, and `max_concurrent_epics` and
    `max_concurrent_nodes` are the bounds in force (FR-005, US2). `paused` is
    US3's pause flag (FR-008): a roadmap between epics reports it is not
    dispatching because the operator parked it, not because nothing is ready.
    No credential reaches any field (FR-009, asserted in T012).

    **Both bounds have defaults, and that is a wire-compatibility decision, not
    a convenience** (052 US2, FR-006). This record is a query answer *and* a run
    result, so it is encoded into histories that outlive the worker that wrote
    them; the roadmap's history outlives them by design, since US3 keeps one run
    chain alive across continue-as-new for as long as the line is running. When
    a later worker decodes one of those payloads, `temporalio` rebuilds the
    record with `cls(**decoded)` — an extra key is dropped, but a key the older
    payload never carried is a missing required argument. `max_concurrent_nodes`
    arrived here without a default and cost exactly that: `ergane status` died
    with `RoadmapStatus.__init__() missing 1 required positional argument:
    'max_concurrent_nodes'` and reported nothing at all.

    A default is honest here and only here because the bounds are *knobs*: one
    epic and one node is what an unconfigured roadmap runs (`RoadmapInput` says
    so, and `RoadmapWorkflow.__init__` starts there), so a payload that carries
    neither means "not configured" rather than "not known". `specs`, `running`
    and `parked` get no default for the same reason — defaulting them to empty
    would report a roadmap that knows about nothing, which is a lie an operator
    cannot see through. `tests/test_temporal_payload_shape.py` holds that line
    for every record on this boundary, not just this one.
    """

    specs: list[RoadmapSpecStatus]
    running: list[str]
    parked: list[ParkedFinding]
    max_concurrent_epics: int = 1
    max_concurrent_nodes: int = 1
    paused: bool = False
    #: The open epics that left no slot free, when a dispatchable spec was
    #: waiting for one at the last pass; empty otherwise. An epic the roadmap did
    #: not start is in none of the fields above, and one that outlived its spec
    #: can hold the only slot for days while everything else here reads idle.
    held_by: list[str] = field(default_factory=list)


#: Reads and small writes: a corpus parse, a spec read, a derivation, the
#: preflight's two proxy reads, onboarding's repo read, and the capacity
#: list. Same retry shape as the workgraph workflow's `_FAST` — idempotent
#: reads and fresh-id sends, safe to retry a couple of times, not worth more
#: while a child's ladder holds a decision.
_RETRIES = RetryPolicy(
    initial_interval=timedelta(seconds=1),
    maximum_interval=timedelta(seconds=30),
    maximum_attempts=3,
)
_FAST = {"start_to_close_timeout": timedelta(minutes=2), "retry_policy": _RETRIES}

#: Notification attempts: one try. A notifier that is down is data, not an error
#: (R11); delivery failures are reported as `delivered=False` and the workflow
#: moves on. Retrying only stalls the node on a dependency the escalation path
#: was designed not to have.
_NOTIFY = {
    "start_to_close_timeout": timedelta(minutes=1),
    "retry_policy": RetryPolicy(maximum_attempts=1),
}

#: git, which may be fetching a large repository for the first time (the same
#: bound the workgraph workflow's `_GIT` uses, derived from `worktree.GIT_TIMEOUT_S`).
_GIT = {"start_to_close_timeout": timedelta(minutes=10), "retry_policy": _RETRIES}


# --- filesystem reads the workflow needs (the workflow cannot read files) -----


@dataclass(frozen=True)
class ReadCorpusInput:
    """The specs root to read the corpus from (FR-006 corpus read).

    `target_repo` is the roadmap's own clone. When the specs root is inside it,
    the read may first bring that clone up to the landing branch
    (`follow_landing_branch`). Empty from a run older than the field.
    """

    specs_root: str
    target_repo: str = ""


@dataclass(frozen=True)
class ReadSpecInput:
    """One spec's text for derivation: which root, which spec dir."""

    specs_root: str
    spec_dir: str


@activity.defn
async def read_corpus_activity(request: ReadCorpusInput) -> Roadmap:
    """Read the whole corpus into a roadmap graph (FR-006 corpus read).

    A `RoadmapError` (a broken corpus) propagates as an activity failure the
    workflow raises — a corpus that does not parse is a hard stop, not a
    parked spec: there is no spec to park, and the operator's move is to fix
    the grammar. So does a specs root whose repository is not on this host.
    """
    return await asyncio.to_thread(_read_corpus, request)


def _read_corpus(request: ReadCorpusInput) -> Roadmap:
    """The blocking half: git, which may wait on a remote, and then the files."""
    root = Path(request.specs_root)
    if not root.exists() and not root.parent.exists():
        # A repository with no specs yet is an empty corpus. No repository at all
        # is a wrong path, and reading that as empty would dispatch nothing on
        # every tick and call each one a success.
        raise ApplicationError(
            f"specs root {root} does not exist on this worker's host, and neither "
            "does the directory that would hold it. What started this roadmap was "
            "probably set up on another host, or before the repository moved. Run "
            "`ergane init` in the repository's current checkout; if a schedule "
            "Ergane did not name is what starts it, remove that with "
            "`temporal schedule delete --schedule-id <id>`.",
            non_retryable=True,
        )
    follow_landing_branch(request.specs_root, request.target_repo)
    return read_roadmap(request.specs_root)


@activity.defn
async def read_spec_text_activity(request: ReadSpecInput) -> str:
    """Read one spec's text for derivation (the workflow cannot read files)."""
    return (Path(request.specs_root) / request.spec_dir / "spec.md").read_text(
        encoding="utf-8"
    )


# 082-US1/FR-002: AUTO_UPGRADE, and the probe is the reason rather than the
# preference. Measured on the dev server (T001, evidence/us1-t001-t002-probes.md):
# a PINNED workflow's continue-as-new *inherits* its version — new run id, same
# version, with a newer one current. The roadmap is the one workflow that never
# ends, so pinning it would make it the thing that keeps a dead version alive
# forever and FR-002 would fail structurally. Declared AUTO_UPGRADE, the same
# probe showed the run adopting the newly-current version at its next workflow
# task and the version it left reaching VERSION_DRAINAGE_STATUS_DRAINED on its
# own — no override, no continue-as-new nudge, no manual surgery.
#
# Safe because the child epics it dispatches pin independently: they are started
# with ParentClosePolicy.ABANDON and carry their own PINNED behavior, so the
# roadmap moving to new code never moves an epic already building on old code.
@workflow.defn(
    versioning_behavior=workflow_versioning_behavior(VersioningBehavior.AUTO_UPGRADE)
)
class RoadmapWorkflow:
    """One roadmap, from corpus read to every dispatchable spec's child landed.

    US2 runs the scheduler to quiescence and returns its status; US3 wraps the
    loop in continue-as-new at quiescence so no run's history grows with the
    number of epics (SC-003, FR-007), and exposes `pause_roadmap`,
    `resume_roadmap`, and `promote_spec` signals plus a `roadmap_status` query
    (FR-008). 044 US2 adds `unpark_spec`, the only way a park is ever spent. The child-start contract — ABANDON on parent close, default id
    reuse — is decided here and verified in T011; ABANDON is also what makes
    terminating the roadmap safe for a mid-flight child (SC-004).

    Continue-as-new fires *only* at quiescence — zero children open — the one
    moment no completion event can be lost across the run boundary. The new run
    receives the old run's state as an explicit `RoadmapCarryOver` input and
    re-reads everything else, which is what makes "restarting re-reads the
    world" true for free: a spec edited to `ready` between runs is seen, but a
    spec already observed-landed or already parked is not re-dispatched.
    """

    def __init__(self) -> None:
        #: The corpus, re-read each pass (an edit reaches the next pass, never
        #: the one in flight — 002's criteria discipline, one level up).
        self._roadmap: Roadmap | None = None
        #: Observed-landed facts: spec_dir -> LandedStatus. A child that
        #: completed with every landing MERGED marks its spec landed=True; a
        #: child that completed without landing marks landed=False so the
        #: readiness report can name it finished-but-not-landed (acceptance 4).
        self._landed: dict[str, LandedStatus] = {}
        #: Specs whose child ended with no result to read. A set, held as a dict
        #: for its order. See `RoadmapCarryOver.ended`.
        self._ended: dict[str, None] = {}
        #: The chain failures are recorded with: the first run of a chain that
        #: continued because its epics concluded. That chain is one piece of
        #: work, so the run after a failed epic is not a recovery from it.
        self._failure_chain_id = ""
        #: Specs parked this run, keyed by spec_dir. A parked spec does not
        #: re-dispatch — one bad spec must not stall the line, and the line does
        #: not retry it forever (FR-006, plan § Edge Cases). Written by `_park`
        #: and spent only by the operator's `unpark_spec` signal (044 US2-S4):
        #: the guards skip a parked spec before any check runs, so a fixed
        #: document is invisible until the operator says the park is spent.
        self._parked: dict[str, ParkedFinding] = {}
        #: In-flight child handles, keyed by spec_dir. The scheduler waits on
        #: these — never polls — so a completion is the event that wakes it.
        self._children: dict[str, Any] = {}
        self._max_concurrent_epics = 1
        self._max_concurrent_nodes = 1
        #: Spec text read this pass, used by the drift resolver (FR-009). It is
        #: refreshed each time the corpus is re-read and fed to `derive_spec`, so
        #: the drift activity compares the same text that derivation uses.
        self._roadmap_text: dict[str, str] = {}
        #: US4 drift cache: spec_dir -> bool, refreshed each pass so the
        #: `roadmap_status` query can report drift without executing activities.
        self._drift: dict[str, bool] = {}
        #: 274-US4 (FR-023): spec_dir -> whether the dispatch's manifest turned
        #: packets on. Read when the child is reaped. A child is always reaped
        #: in the run that started it, so the answer never needs to cross
        #: continue-as-new and the carry-over does not carry it.
        self._packets_on: dict[str, bool] = {}
        #: US3's roadmap-owned landed cache: spec_dir -> LandedStatus. It is
        #: refreshed once per pass, only for ready specs, and serves both the
        #: dispatch loop and the read-only status query from the same answer.
        self._computed_landed: dict[str, LandedStatus] = {}
        #: US3 operator surface (FR-008). `pause_roadmap` parks dispatch
        #: between epics — the in-flight child finishes (the epic pause
        #: contract, one level up); `promote_spec` records a draft the
        #: operator promoted so the next pass treats it as ready; `rescan`
        #: wakes an idle roadmap and triggers one corpus re-read. All three
        #: are history events, so replay rebuilds them exactly where the
        #: recorded run had them, and all ride the carry-over across
        #: continue-as-new.
        self._paused = False
        self._promotions: dict[str, None] = {}
        self._rescan_requested = False
        #: Something an operator said may have made a spec dispatchable, so a
        #: free slot beside a running child is worth another pass. Separate from
        #: `_rescan_requested`, which the idle wait consumes at quiescence.
        self._refill_requested = False
        #: The epics that kept the last pass from dispatching anything (see
        #: `RoadmapStatus.held_by`). Read by the query, never by the scheduler.
        self._held_by: list[str] = []
        #: The last complete status, restored from the carry-over at CAN and
        #: spent by the first fresh corpus read. It is never a scheduling input.
        self._previous_status: RoadmapStatus | None = None
        self._initializing = True
        self._early_signals: list[Callable[[], None]] = []

    # --- signals and query (FR-008) -------------------------------------------

    @workflow.signal
    def pause_roadmap(self) -> None:
        """Park dispatch between epics; the in-flight child finishes (FR-008).

        Only the scheduler is suspended — the child in flight keeps its ladder
        to the end, the same contract `pause_epic` honours one level down. A
        paused roadmap with no child in flight waits for `resume_roadmap`
        before dispatching; a paused roadmap with a child in flight lets the
        child land, then parks. Idempotent: pausing a paused roadmap is what
        an operator does when they are not sure the first one landed.
        """
        if self._initializing:
            self._early_signals.append(self.pause_roadmap)
        self._paused = True

    @workflow.signal
    def resume_roadmap(self) -> None:
        """Release the scheduler. A resume that arrives first never parks."""
        if self._initializing:
            self._early_signals.append(self.resume_roadmap)
        self._paused = False
        self._refill_requested = True

    @workflow.signal
    def rescan(self) -> None:
        """Re-read the corpus now, if there is anywhere to put what it finds (FR-007).

        An idle roadmap wakes and reads. One with a child in flight reads too,
        as long as a slot is free beside that child: this is how an operator who
        has just made a spec ready says so, instead of waiting for the epic to
        end. With every slot taken there is nothing to fill, and the pass that
        follows the next completion reads the corpus anyway.
        """
        if self._initializing:
            self._early_signals.append(self.rescan)
        self._rescan_requested = True
        self._refill_requested = True

    @workflow.signal
    def promote_spec(self, spec_dir: str) -> None:
        """Treat a named draft as ready on the next pass (FR-008, acceptance 3).

        The file remains the authority of record — the signal covers the gap
        until the frontmatter's next edit. The promotion applies while the
        spec's current frontmatter state is `draft`; if the operator edits the
        file to `ready`/`deferred`/`landed`, the file's state wins and the
        promotion is moot (the re-read sees the new state). Idempotent:
        promoting a spec twice is one promotion.
        """
        if self._initializing:
            self._early_signals.append(
                lambda: self._promotions.__setitem__(spec_dir, None)
            )
        self._promotions[spec_dir] = None
        self._refill_requested = True

    @workflow.signal
    def unpark_spec(self, spec_dir: str) -> None:
        """Spend a park so the next pass considers the spec again (044 US2-S4).

        A park records why a spec was refused *as it was read on that pass*, and
        nothing re-reads it: both dispatch guards skip a parked spec before any
        pre-dispatch check runs, and the finding rides the carry-over across
        every continue-as-new. That is deliberate — the line must not retry a bad
        spec forever (FR-006) — but without a way to spend it, an operator who
        fixed the document the finding named had no way to say so, and the spec
        was parked for the life of the run chain.

        This signal is that sentence and nothing more. It does not re-check
        anything and it grants no verdict: the next pass runs clone, derivation,
        preflight and onboarding again, so unparking a spec that is still broken
        simply parks it again, with whatever refusal is true now. Idempotent, and
        silent on a spec that is not parked — an operator who unparks twice, or
        names a spec the roadmap already dispatched, has said something harmless.

        The shape is `promote_spec`'s on purpose: one spec dir, applied on the
        next pass, a history event that replays where the recorded run had it and
        rides the carry-over.
        """
        if self._initializing:
            self._early_signals.append(lambda: self._parked.pop(spec_dir, None))
        self._parked.pop(spec_dir, None)
        self._refill_requested = True

    @workflow.query
    def roadmap_status(self) -> RoadmapStatus:
        """Every spec's state, the running children, parked findings, the bound.

        US3 (FR-008, acceptance 5): also reports the pause flag, per-spec
        promotions, and attested-vs-observed landings (FR-003's two kinds,
        surfaced in `landed_kind` and `satisfied_as`). Read-only: no activity,
        no mutation. No credential reaches any field (FR-009, asserted in T012).
        """
        roadmap = self._roadmap
        if roadmap is None:
            # Before the first fresh read, the last complete reading is the
            # query fallback. Its spec rows are stale observation, but its
            # controls are overlaid live here so a resume or unpark cannot be
            # resurrected from the boundary snapshot.
            if self._previous_status is not None:
                return RoadmapStatus(
                    specs=[
                        replace(spec, promoted=spec.spec_dir in self._promotions)
                        for spec in self._previous_status.specs
                    ],
                    running=sorted(self._children),
                    parked=[self._parked[d] for d in sorted(self._parked)],
                    max_concurrent_epics=self._max_concurrent_epics,
                    max_concurrent_nodes=self._max_concurrent_nodes,
                    paused=self._paused,
                    held_by=list(self._held_by),
                )
            # With no prior complete reading, the same bounds are the only
            # facts known. Leaning on record defaults instead would report one
            # node in flight for a run configured for four (052 US2).
            return RoadmapStatus(
                specs=[],
                running=[],
                parked=[],
                max_concurrent_epics=self._max_concurrent_epics,
                max_concurrent_nodes=self._max_concurrent_nodes,
                paused=self._paused,
                held_by=list(self._held_by),
            )
        # The query is read-only and runs without a request in scope, so it
        # cannot execute activities. It reports the landed and drift answers
        # computed on the last scheduling pass so the operator sees the same
        # built state the dispatch loop saw (FR-009, FR-014).
        readiness = compute_readiness(
            roadmap,
            landed_for=self._observed_resolver(),
            drifted_for=lambda spec_dir: self._drift.get(spec_dir, False),
        )
        specs: list[RoadmapSpecStatus] = []
        for entry in roadmap.entries:
            r = readiness.spec(entry.spec_dir)
            unlanded = [
                dep
                for dep in r.blockers
                if dep in self._ended
                or (dep in self._landed and not self._landed[dep].landed)
            ]
            # A spec's own landed state: observed takes precedence (the stronger,
            # derived fact), then attested (frontmatter `state: landed` — the
            # operator's word, FR-003's two kinds). `satisfied_as` already carries
            # the same precedence for dependencies; this mirrors it for the spec
            # itself, so an attested-landed spec reports `landed=True` with
            # `landed_kind=ATTESTED` and an observed one reports `OBSERVED`.
            own = self._landed.get(entry.spec_dir)
            if own is None:
                own = self._computed_landed.get(entry.spec_dir)
            if own is not None:
                # Observed facts are the stronger signal (FR-003). A child that
                # completed without landing is reported finished-but-not-landed
                # with kind OBSERVED, so the operator can distinguish it from a
                # spec the roadmap never dispatched.
                own_landed = own.landed
                own_kind: LandedKind | None = own.kind
            elif entry.state is SpecState.LANDED:
                own_landed = True
                own_kind = LandedKind.ATTESTED
            elif entry.spec_dir in self._ended:
                own_landed = False
                own_kind = LandedKind.OBSERVED
            else:
                own_landed = False
                own_kind = None
            specs.append(
                RoadmapSpecStatus(
                    spec_dir=entry.spec_dir,
                    state=entry.state,
                    dispatchable=r.dispatchable,
                    blockers=r.blockers,
                    landed=own_landed,
                    unlanded=unlanded,
                    rendered_state=r.rendered_state,
                    landed_kind=own_kind,
                    satisfied_as=dict(r.satisfied_as),
                    promoted=entry.spec_dir in self._promotions,
                    drifted=r.drifted,
                )
            )
        return RoadmapStatus(
            specs=specs,
            running=sorted(self._children),
            parked=[self._parked[d] for d in sorted(self._parked)],
            max_concurrent_epics=self._max_concurrent_epics,
            max_concurrent_nodes=self._max_concurrent_nodes,
            paused=self._paused,
            held_by=list(self._held_by),
        )

    # --- the main loop ---------------------------------------------------------

    @staticmethod
    def _validate_input(request: RoadmapInput) -> None:
        """Refuse bad input at roadmap start, with the offending value named.

        Both bounds must be positive integers, and `bool` is explicitly
        excluded because `isinstance(True, int)` is `True` (trap 5).
        """
        if not isinstance(request.max_concurrent_epics, int) or isinstance(
            request.max_concurrent_epics, bool
        ) or request.max_concurrent_epics < 1:
            raise ApplicationError(
                f"max_concurrent_epics must be a positive integer, got "
                f"{request.max_concurrent_epics!r}",
                non_retryable=True,
            )
        if not isinstance(request.max_concurrent_nodes, int) or isinstance(
            request.max_concurrent_nodes, bool
        ) or request.max_concurrent_nodes < 1:
            raise ApplicationError(
                f"max_concurrent_nodes must be a positive integer, got "
                f"{request.max_concurrent_nodes!r}",
                non_retryable=True,
            )

    @workflow.run
    async def run(self, request: RoadmapInput) -> RoadmapStatus:
        """Dispatch every dispatchable spec as a child, woken by completions.

        Reads the corpus, computes readiness against observed-landed facts
        (and the operator's promotions), and dispatches dispatchable specs in
        spec-directory order while capacity is free and the roadmap is not
        paused. Parks any spec whose pre-dispatch refuses, with the finding
        verbatim, and continues. Waits on child completions — never polls — to
        recompute readiness and dispatch newly-unblocked specs in the same
        pass. At quiescence (zero children open) after a child has concluded,
        continues-as-new carrying the run's state, so no run's history grows
        with the number of epics (FR-007); when nothing is dispatchable and
        none is in flight, returns.

        US4: a failure anywhere inside the loop is caught at the boundary,
        recorded durably, and reported to the operator before re-raising.
        This covers failures the run can observe; it does not cover a failure
        during continue-as-new, a terminated workflow, or a worker that dies —
        those are the heartbeat's job.
        """
        try:
            return await self._run_inner(request)
        except Exception as exc:
            # The loop body failed. Record and report before re-raising so the
            # operator knows the scheduler is stuck (FR-009/010/012). Reporting
            # itself is best-effort: a failure in the reporter must not replace
            # the pass's own exception (FR-008).
            try:
                await self._report_run_failure(request, exc)
            except Exception as report_exc:
                workflow.logger.exception(
                    "roadmap failure reporting raised: %s", report_exc
                )
            raise

    async def _run_inner(self, request: RoadmapInput) -> RoadmapStatus:
        """The scheduler body, separated from the failure boundary (FR-009)."""
        carried = request.carry_over.failure_chain_id if request.carry_over else ""
        self._failure_chain_id = carried or workflow.info().run_id
        replay_early_signals = workflow.patched(
            "roadmap-early-signals-survive-carry-over"
        )
        self._validate_input(request)
        self._max_concurrent_epics = request.max_concurrent_epics
        self._max_concurrent_nodes = request.max_concurrent_nodes
        # US3: repopulate the run's state from the carry-over (FR-007). The
        # first run has no carry-over; a run resuming after continue-as-new
        # receives the previous run's landings, parked findings, promotions,
        # and pause flag so it does not re-dispatch work already done.
        if request.carry_over is not None:
            self._previous_status = request.carry_over.previous_status
            self._landed = request.carry_over.landed_map()
            self._ended = dict.fromkeys(request.carry_over.ended)
            self._parked = request.carry_over.parked_map()
            self._promotions = {d: None for d in request.carry_over.promotion_set()}
            self._paused = request.carry_over.paused
            self._max_concurrent_epics = request.carry_over.max_concurrent_epics
            self._max_concurrent_nodes = request.carry_over.max_concurrent_nodes
            self._rescan_requested = False
        if replay_early_signals:
            early_signals = self._early_signals
            self._early_signals = []
            self._initializing = False
            for apply_signal in early_signals:
                apply_signal()
        else:
            self._early_signals = []
            self._initializing = False

        # Whether any child concluded this run — the gate for continue-as-new.
        # CAN fires at quiescence only after a child has concluded, so a run
        # that finds nothing dispatchable returns rather than CAN-looping, and
        # every run that CANs did one epic's worth of work (the bound, FR-007).
        completed_this_run = False

        while True:
            # Everything said before this read is answered by it. A signal that
            # lands after this line asks for one more pass.
            self._refill_requested = False
            self._roadmap = await workflow.execute_activity(
                read_corpus_activity,
                ReadCorpusInput(
                    specs_root=request.specs_root, target_repo=request.target_repo
                ),
                **_FAST,
            )
            self._previous_status = None
            # Filled only by a run older than `_SPEC_TEXT_PATCH`; see `_spec_text`.
            self._roadmap_text = {}
            # Apply the operator's promotions: a draft the operator promoted
            # by signal is treated as ready this pass (FR-008, acceptance 3).
            # The file remains the authority of record — a promotion only
            # applies while the current frontmatter state is `draft`, so an
            # edit to `ready`/`deferred`/`landed` makes the file's state win.
            self._roadmap = self._apply_promotions(self._roadmap)
            # US4: drift is read-only and repo-authoritative, but `compute_readiness`
            # is a pure synchronous function, so the async drift activity is awaited
            # here and the boolean result is injected (FR-009). The same maps are
            # cached for the `roadmap_status` query. The landed read precedes the
            # widened drift gate, because that gate asks which ready specs the
            # landed read reported landed.
            self._computed_landed = await self._compute_landed(request)
            self._drift = await self._compute_drift(request)
            readiness = compute_readiness(
                self._roadmap,
                landed_for=self._observed_resolver(),
                drifted_for=lambda spec_dir: self._drift.get(spec_dir, False),
            )
            # Dispatchable, in spec-directory order, excluding specs already
            # running, parked, or observed this run. A spec whose child has
            # concluded is recorded in `_landed` (landed or finished-but-not-
            # landed); neither re-dispatches — a landed spec is done, and a
            # finished-but-not-landed spec's dependents stay blocked by
            # acceptance 4 (the line does not retry it forever, FR-006). One
            # whose child gave no result is in `_ended`, for the same reason.
            # Lexicographic order is `read_roadmap`'s sorted order, which the
            # numbered directories make the declared order (FR-005, acceptance 5).
            dispatchable = [
                entry
                for entry in self._roadmap.entries
                if readiness.spec(entry.spec_dir).dispatchable
                and entry.spec_dir not in self._children
                and entry.spec_dir not in self._parked
                and entry.spec_dir not in self._landed
                and entry.spec_dir not in self._ended
            ]

            # Capacity: count every open epic-* workflow (the roadmap's own
            # children plus any operator-started epic), then fill free slots.
            # One read per pass, triggered by a completion — never an interval
            # poll (FR-004). A paused roadmap reads capacity but dispatches
            # nothing: the in-flight child finishes, then dispatch parks.
            free = 0
            self._held_by = []
            if dispatchable and not self._paused:
                open_result = await workflow.execute_activity(
                    count_open_epics, CountOpenInput(), **_FAST
                )
                free = request.max_concurrent_epics - len(open_result.open_ids)
                if free <= 0:
                    self._held_by = list(open_result.open_ids)
                if workflow.patched(_REFILL_PATCH):
                    # Dispatch in declaration order until the free slots are
                    # used. Only a started child uses one: a spec that parks
                    # leaves its slot to the next in line, in this same pass,
                    # so one bad spec never stalls the line (FR-006).
                    slots = max(0, free)
                    for entry in dispatchable:
                        if slots == 0 or self._paused:
                            break
                        await self._dispatch(entry, request)
                        if entry.spec_dir in self._children:
                            slots -= 1
                else:
                    for entry in dispatchable[: max(0, free)]:
                        await self._dispatch(entry, request)

            if self._children:
                # Wait for any child to complete — the event that wakes the
                # scheduler (FR-004). Reap finished children, record their landed
                # status, and loop to recompute readiness against the new facts.
                # An operator's signal wakes it too while a slot is free: the
                # limit is a rolling one, and the child still running may have
                # hours to go. A child exists only because this run dispatched
                # it, so the marker was already decided above and is reread here.
                refills = workflow.patched(_REFILL_PATCH)
                await workflow.wait_condition(
                    lambda: any(handle.done() for handle in self._children.values())
                    or (
                        refills
                        and self._refill_requested
                        and not self._paused
                        and len(self._children) < request.max_concurrent_epics
                    )
                )
                for spec_dir, handle in list(self._children.items()):
                    if not handle.done():
                        continue
                    del self._children[spec_dir]
                    # `result()` is a non-async accessor on a workflow future —
                    # the sandbox resolves the child's return value into it, so
                    # awaiting it raises (an `EpicStatus` is not awaitable). The
                    # `done()` guard above makes the value available now.
                    try:
                        status = handle.result()
                    except FailureError as exc:
                        # The child was terminated, cancelled or timed out, or it
                        # failed: there is no result to read, and `result()`
                        # raises instead. Ending a wedged epic by hand is the
                        # operator's only remedy for one, so it costs that epic
                        # and nothing else. Marked only here, where a run that
                        # predates it would have failed.
                        if not workflow.patched("roadmap-child-failure-is-reaped"):
                            raise
                        await self._report_ended_child(request, spec_dir, exc)
                        self._ended[spec_dir] = None
                        completed_this_run = True
                        continue
                    if not _is_epic_status(status):
                        received = type(status).__name__
                        await self._report_roadmap_failure(
                            request,
                            f"discarded child result for {spec_dir}: "
                            f"could not read returned value as EpicStatus "
                            f"(received {received})",
                        )
                        self._landed[spec_dir] = LandedStatus(
                            landed=False, kind=LandedKind.OBSERVED
                        )
                        completed_this_run = True
                        continue
                    self._landed[spec_dir] = self._landed_status_for(status)
                    completed_this_run = True
                    if (
                        self._landed[spec_dir].landed
                        and self._packets_on.get(spec_dir, False)
                        and workflow.patched("spec-rollup-on-landing-v1")
                    ):
                        await self._roll_up_landed(request, spec_dir)
                # A child concluded and zero are open now: continue-as-new at
                # quiescence (FR-007). The boundary is safe only here — no
                # completion event can be lost across it because no child is in
                # flight. The carry-over is the run's state as an explicit input
                # to the new run, which re-reads everything else.
                if not self._children and completed_this_run:
                    return await self._continue_as_new(request)
                continue

            # No child is in flight. A paused roadmap parks here: wait for
            # resume before dispatching again (FR-008). The in-flight child (if
            # any) has already finished above; with no child open, a paused
            # roadmap has nothing to wait on but the resume signal.
            if self._paused:
                await workflow.wait_condition(lambda: not self._paused)
                continue

            # If free capacity exists and a dispatchable spec remains un-tried
            # (one that parked a slot-free refusal above but left others, or
            # the bound held the rest), loop to reach it; if capacity is zero
            # we cannot make progress this run (every slot is held by an epic
            # the roadmap cannot observe completing), so we stop rather than
            # spin, and `held_by` names those epics in the answer. Otherwise
            # nothing is dispatchable and nothing is in flight.
            if free > 0 and any(
                entry.spec_dir not in self._parked
                and entry.spec_dir not in self._landed
                and entry.spec_dir not in self._children
                for entry in dispatchable
            ):
                continue
            # A child concluded this run and the roadmap is now quiescent —
            # continue-as-new to bound history (FR-007). The new run re-reads
            # the world and either dispatches the next spec or returns.
            if completed_this_run:
                return await self._continue_as_new(request)
            # US3: idle wait (FR-006/007). With idle configured, wait for a rescan
            # signal or the timeout at the quiescence boundary — zero children
            # open, so the boundary is safe and history stays flat. Without idle
            # config the loop returns exactly as it did before (acceptance 5).
            if request.idle_rescan_s:
                if workflow.patched(_IDLE_RECOVERY_PATCH):
                    await self._report_idle_pass(request)
                while True:
                    try:
                        await workflow.wait_condition(
                            lambda: self._rescan_requested,
                            timeout=timedelta(seconds=request.idle_rescan_s),
                        )
                    except asyncio.TimeoutError:
                        # Idle safety-net timeout: re-read the corpus once by
                        # continuing-as-new (the new run re-reads everything).
                        pass
                    if self._paused:
                        # pause_roadmap wins over rescan: stay parked until resume.
                        # The rescan flag is preserved so the next pass re-reads.
                        await workflow.wait_condition(lambda: not self._paused)
                        continue
                    self._rescan_requested = False
                    return await self._continue_as_new(request, same_work=False)
            break

        # A successful run clears any accumulated consecutive-failure count and
        # reports recovery if there were prior failures (FR-009, acceptance 3).
        await self._report_run_success(request)
        return self.roadmap_status()

    # --- continue-as-new: the durability boundary (FR-007) -------------------

    async def _continue_as_new(
        self, request: RoadmapInput, *, same_work: bool = True
    ) -> RoadmapStatus:
        """Continue-as-new at quiescence, carrying the run's state (FR-007).

        Called only when zero children are open and a child has concluded this
        run — the one moment the boundary is safe. Builds the carry-over from
        the run's live state and continues-as-new with the same dispatch
        arguments plus the carry-over, so the new run resumes the roadmap without
        re-dispatching work whose result the carry-over holds. `continue_as_new`
        raises `NoReturn`, so the return annotation is the status the new run
        will eventually produce (the SDK surfaces it to the caller across the
        chain).

        `same_work` is false after an idle wait. The next run is then a new look
        at the corpus, as a schedule's next tick would be, and counts whatever
        failures it meets as its own.
        """
        carry = RoadmapCarryOver.from_state(
            landed=self._landed,
            parked=self._parked,
            promotions=self._promotions,
            paused=self._paused,
            max_concurrent_epics=self._max_concurrent_epics,
            max_concurrent_nodes=self._max_concurrent_nodes,
            idle_rescan_s=request.idle_rescan_s,
        )
        carry = replace(
            carry,
            previous_status=self.roadmap_status(),
            ended=tuple(sorted(self._ended)),
            failure_chain_id=self._failure_chain_id if same_work else "",
        )
        return await workflow.continue_as_new(
            RoadmapInput(
                specs_root=request.specs_root,
                target_repo=request.target_repo,
                proxy_url=request.proxy_url,
                max_concurrent_epics=request.max_concurrent_epics,
                max_concurrent_nodes=request.max_concurrent_nodes,
                landing_config=request.landing_config,
                landing_overrides=request.landing_overrides,
                halt_after_pass=request.halt_after_pass,
                config=request.config,
                poll_interval_s=request.poll_interval_s,
                idle_rescan_s=request.idle_rescan_s,
                carry_over=carry,
                # `worker_revision` is deliberately NOT carried. The stamp is a
                # property of the worker that serves a run, not of the run: it
                # is left `None` here so the interceptor of whichever worker
                # picks the new run up re-stamps it (the `None` guard only
                # fills an unset field). Carrying it would glue this roadmap to
                # the boot revision of a worker that may have since been
                # restarted onto the tree — the very cure the park names — and
                # a carried stale stamp would re-park the spec after the
                # unpark, with no exit. Re-stamped per run, the operator's
                # restart clears the skew on the next boundary, which is the
                # story's whole point (US2-S3).
            ),
        )

    # --- US4 failure reporting (FR-009/010) -----------------------------------

    def _roadmap_failure_message(self, exc: Exception) -> str:
        """The failure message, verbatim from the exception (FR-009/012).

        A `FailureError` from an activity carries the useful detail on its
        cause; otherwise the exception's own string is used. No credential may
        be added here: the summary must contain only the failure's own text.
        """
        if isinstance(exc, FailureError) and exc.cause is not None:
            # FailureError.__str__ prefixes the cause with its type; the `.message`
            # attribute is the original text (US2-S1: carry the failure text verbatim).
            cause = exc.cause
            if isinstance(cause, FailureError):
                return cause.message
            return str(cause)
        return str(exc)

    async def _roll_up_landed(self, request: RoadmapInput, spec_dir: str) -> None:
        """Roll up one landed spec; a failure is reported and changes nothing (FR-023).

        Called once per spec, in the run that reaped its landed child, only when
        the dispatch's manifest turned packets on. The landing recorded in
        `_landed` stands whatever the rollup does: the activity's refusals come
        back as data, and an exception here is reported through the failure
        channel without parking the spec or touching the carry-over.
        """
        try:
            await workflow.execute_activity(
                roll_up_landed_spec,
                SpecRollupInput(target_repo=request.target_repo, spec_dir=spec_dir),
                start_to_close_timeout=timedelta(minutes=5),
                schedule_to_close_timeout=timedelta(minutes=10),
                retry_policy=RetryPolicy(maximum_attempts=3),
            )
        except Exception as exc:
            failure_text = self._roadmap_failure_message(exc)
            try:
                await self._report_roadmap_failure(
                    request,
                    roadmap_spec_failure("roll_up_landed_spec", spec_dir, failure_text),
                )
            except Exception as report_exc:
                workflow.logger.exception(
                    "roll_up_landed_spec(%s) failure reporting raised: %s", spec_dir, report_exc
                )

    async def _report_ended_child(
        self, request: RoadmapInput, spec_dir: str, exc: FailureError
    ) -> None:
        """Tell the operator a child epic ended with no result to read.

        Best-effort, as the rollup's report is: a reporter that is down must not
        bring back the failure this branch exists to contain.
        """
        kind = type(exc.cause or exc).__name__
        try:
            await self._report_roadmap_failure(
                request,
                f"child epic for {spec_dir} ended without a result: "
                f"{kind}: {self._roadmap_failure_message(exc)}",
            )
        except Exception as report_exc:
            workflow.logger.exception(
                "reporting the ended child epic for %s raised: %s", spec_dir, report_exc
            )

    async def _report_roadmap_failure(
        self, request: RoadmapInput, failure_text: str
    ) -> None:
        """Record one failure text and page the operator if the count warrants it.

        The count of consecutive failures is kept in the verification store so
        it survives workflow restarts. The roadmap-failure record is written
        before the send is attempted (FR-010): a notifier that is down loses the
        message, not the fact. Repetition is throttled so one message carries the
        count instead of one message per failure (FR-009, acceptance 2). The count
        is per cause, and a cause this run has already recorded comes back as 0,
        which pages nobody.

        The page is a notice, not an escalation: no inline keyboard, no offered
        choice, no response deadline, and no pending escalation row (US2).
        """
        roadmap_id = roadmap_workflow_id(request.specs_root)

        result: RecordRoadmapFailureResult = await workflow.execute_activity(
            record_roadmap_failure,
            RecordRoadmapFailureInput(
                db_path=None,
                roadmap_id=roadmap_id,
                failure_text=failure_text,
                chain_id=self._failure_chain_id,
            ),
            **_FAST,
        )

        if not _should_notify_failure(result.count):
            return

        message = roadmap_failure_notice(roadmap_id, failure_text, result.count)
        await workflow.execute_activity(
            send_roadmap_notice,
            SendRoadmapNoticeInput(roadmap_id=roadmap_id, message=message),
            **_NOTIFY,
        )

    async def _report_run_failure(self, request: RoadmapInput, exc: Exception) -> None:
        """Record and page for a run-level failure before the caller re-raises.

        The failure's own text comes first and whole. One fixed sentence follows
        it for a fault in this code, whose text otherwise reads as something a spec
        did. Nothing that changes from run to run may join it: repeats are counted
        by exact text, and a count that never passes one pages at every tick.
        """
        failure_text = self._roadmap_failure_message(exc)
        if isinstance(exc, _CODE_FAULTS):
            failure_text += _code_fault_note(request.worker_revision)
        await self._report_roadmap_failure(request, failure_text)

    async def _report_run_success(self, request: RoadmapInput) -> None:
        """Report recovery after prior failures.

        A successful pass resets the consecutive-failure count (FR-009,
        acceptance 3). If the store shows prior failures, a recovery message is
        sent so the operator knows the scheduler is healthy again. A run that got
        here with failures of its own, or of the runs it continues, has recovered
        from nothing: the store keeps the causes they recorded and answers 0.
        """
        roadmap_id = roadmap_workflow_id(request.specs_root)
        prior_count = await workflow.execute_activity(
            reset_roadmap_failures,
            ResetRoadmapFailuresInput(
                db_path=None,
                roadmap_id=roadmap_id,
                chain_id=self._failure_chain_id,
            ),
            **_FAST,
        )
        if prior_count:
            message = roadmap_recovery_notice(roadmap_id, prior_count)
            await workflow.execute_activity(
                send_roadmap_notice,
                SendRoadmapNoticeInput(roadmap_id=roadmap_id, message=message),
                **_NOTIFY,
            )

    async def _report_idle_pass(self, request: RoadmapInput) -> None:
        """Report a recovery from a roadmap that waits instead of finishing.

        Without this an idle roadmap never forgot a cause: one that came back
        weeks after it was fixed went on from its old count, in silence. It is
        best-effort, because this roadmap has no next tick to start it again.
        """
        try:
            await self._report_run_success(request)
        except Exception as exc:
            if is_cancelled_exception(exc):
                raise
            workflow.logger.exception("reporting an idle pass raised: %s", exc)

    def _apply_promotions(self, roadmap: Roadmap) -> Roadmap:
        """Return a roadmap where promoted drafts are treated as ready (FR-008).

        A promotion by signal covers the gap between a draft's frontmatter and
        its next edit (acceptance 3): while the spec's current state is
        `draft`, the promotion makes it `ready` for readiness computation, so
        it dispatches once its edges are satisfied. The file is the authority
        of record — if the operator edits the state away from `draft`, the
        file's state wins and the promotion is moot (the re-read sees the new
        state, and this function does not override it). A promoted spec is
        reported as `promoted` in `roadmap_status` regardless, so the operator
        sees the signal landed.
        """
        if not self._promotions:
            return roadmap
        entries = []
        for entry in roadmap.entries:
            if (
                entry.spec_dir in self._promotions
                and entry.state is SpecState.DRAFT
            ):
                entries.append(
                    SpecEntry(
                        spec_dir=entry.spec_dir,
                        state=SpecState.READY,
                        depends_on_landed=list(entry.depends_on_landed),
                        source=entry.source,
                    )
                )
            else:
                entries.append(entry)
        return Roadmap(specs_root=roadmap.specs_root, entries=entries)

    async def _spec_text(self, specs_root: str, spec_dir: str) -> str:
        """The spec text to put in an activity's input: none, since the patch.

        The activities read the document themselves (`spec_text_of`). Carried
        through here it was recorded once per read and once per use, which made
        it nearly all of a run's history. A run that was already open keeps the
        read it recorded, cached per pass so its drift and derivation agree.
        """
        if workflow.patched(_SPEC_TEXT_PATCH):
            return ""
        text = self._roadmap_text.get(spec_dir)
        if text is None:
            text = await workflow.execute_activity(
                read_spec_text_activity,
                ReadSpecInput(specs_root=specs_root, spec_dir=spec_dir),
                **_FAST,
            )
            self._roadmap_text[spec_dir] = text
        return text

    # --- dispatch: pre-dispatch, then start the child --------------------------

    async def _dispatch(self, entry: SpecEntry, request: RoadmapInput) -> None:
        """Run pre-dispatch for one spec, then start its child epic (FR-006).

        Any refusal parks the spec with the finding verbatim and returns
        without starting a child — the roadmap proceeds to the next
        dispatchable spec (acceptance 2). A child id that collides with a
        running workflow parks with the collision named, never adopts (T011).
        """
        spec_dir = entry.spec_dir
        child_workflow_id = _epic_id_for(spec_dir)

        # 1. Fresh clone at the current default branch (FR-006, acceptance 1).
        # A git failure surfaces as an `ActivityError` (a `FailureError`, not an
        # `ApplicationError`), so the catch is the `FailureError` base — a clone
        # that cannot be refreshed parks the spec rather than failing the
        # roadmap (FR-006: one bad spec must not stall the line).
        try:
            clone = await workflow.execute_activity(
                clone_target,
                CloneInput(target_repo=request.target_repo, spec_dir=spec_dir),
                **_GIT,
            )
        except FailureError as exc:
            self._park(spec_dir, "clone", str(exc))
            return
        # 090 US2 (FR-003, FR-004): a refresh that would have discarded the
        # operator's uncommitted or unpushed work declines instead, and says so
        # on the result. It is not an activity failure — a refused clone never
        # raises (`clone_target`'s contract), so this arm sits *alongside* the
        # one above rather than replacing it: a git error and "you have work
        # here" are different facts and an operator reading a parked spec is
        # entitled to see which one stopped it. The refusal parks verbatim,
        # because it is the only place the branch, the paths at risk and the
        # act that clears them are written.
        if clone.refusal:
            self._park(spec_dir, "clone", clone.refusal)
            return

        # 2. Derivation — the pure delta deriver behind a thin activity. A spec that
        # does not compile (no Work Graph section, a dangling edge, or identity
        # broken by a missing/renumbered story) parks here.
        spec_text = await self._spec_text(request.specs_root, spec_dir)
        try:
            graph = await workflow.execute_activity(
                derive_spec,
                DeriveInput(
                    spec_text=spec_text,
                    epic_id=spec_dir,
                    feature=spec_dir,
                    specs_root=request.specs_root,
                    target_repo=request.target_repo,
                ),
                **_FAST,
            )
        except FailureError as exc:
            # The derive activity re-raises a `DerivationError` as a
            # non-retryable `ApplicationError` (a `FailureError`), so the
            # refusal's verbatim message is what parks the spec (FR-006).
            self._park(spec_dir, "derive", _derivation_detail(exc))
            return

        # 3. The 006 preflight (model aliases, key collisions) and 044's prompt
        # assembly — shared with the CLI so the surfaces cannot drift. Any
        # finding parks the spec with the finding verbatim.
        #
        # `specs_root` travels with the request because the assembly check reads
        # the spec's trio, and workflow code cannot read files (constitution IV).
        # The activity opens `specs_root/spec_dir` — the same three documents the
        # dispatch path will read a moment later — so what is checked is what is
        # dispatched (044 FR-007) and this method stays deterministic.
        findings: list[PreflightFinding] = await workflow.execute_activity(
            preflight_spec,
            PreflightInput(
                graph=graph,
                proxy_url=request.proxy_url,
                spec_dir=spec_dir,
                specs_root=request.specs_root,
            ),
            **_FAST,
        )
        if findings:
            finding = findings[0]
            self._park(spec_dir, f"preflight:{finding.check}", finding.detail)
            return

        # 4. The 003 onboarding gate — reused as it stands. A failing repo
        # parks the spec (the child re-runs onboarding at its own start too).
        profile: TargetRepoProfile = await workflow.execute_activity(
            onboard_target,
            OnboardInput(target_repo=request.target_repo, spec_dir=spec_dir),
            **_FAST,
        )
        if not profile.passed:
            self._park(spec_dir, "onboarding", _onboarding_detail(profile))
            return

        # 5. Zero-node delta refusal after clone, before child start (FR-010).
        # The clone is already refreshed; if the spec is fully landed and nothing
        # drifted, the delta graph is empty and there is no work to dispatch.
        if not graph.nodes:
            self._park(spec_dir, "derive", "delta is empty: all stories are satisfied")
            return

        # 6. Dispatch-pinned loop config (023 US2). Read the operator clone's
        # manifest *after* onboarding and before child start, so the ladder and
        # verify order belong to the commit that will actually dispatch, not to a
        # stale parent payload or to any worktree the child may later write.
        try:
            loop_config: ReadLoopConfigResult = await workflow.execute_activity(
                read_loop_config,
                ReadLoopConfigInput(target_repo=request.target_repo, graph=graph),
                **_FAST,
            )
        except FailureError as exc:
            # `FactoryConfigError` is re-raised as a non-retryable ApplicationError
            # by the activity; park with the rule named and continue to the next spec
            # (FR-006: one bad manifest must not stall the line).
            self._park(spec_dir, "manifest", self._roadmap_failure_message(exc))
            return
        # 274-US4: remember what this dispatch's manifest said about packets. The
        # rollup at the reap reads it; the child received the same policy above.
        self._packets_on[spec_dir] = loop_config.packet_policy.enabled

        # 7. The 156 skew refusal (FR-004): a worker whose boot revision differs
        # from the revision its own tree is at would wedge the child's first
        # workflow task in retry — occurrence 3's shape. The comparison reads
        # the stamp on this run's own payload (`request.worker_revision`) and
        # the tree-revision activity's answer, both worker-side strings; the
        # activity was registered at worker boot, so the refusal sits entirely
        # in code the worker already has loaded and can never depend on the
        # code that moved (FR-005). 268 records the stamp at each check so a
        # replay compares the original serving worker's revision.
        #
        # The check runs after the clone/derive/preflight/onboarding gates and
        # before the child start: the park is a dispatch refusal (check
        # `dispatch`), not a corpus refusal, and a spec that would wedge must
        # be parked even if every earlier gate passed. Worker-`None` parks with
        # the "unknown" wording (US2-S4); tree-`None` composes nothing (the
        # worker host is not a git checkout — not skew).
        try:
            tree_revision: str | None = await workflow.execute_activity(
                tree_revision_activity,
                ReadLoopConfigInput(target_repo=request.target_repo),
                **_FAST,
            )
        except FailureError as exc:
            # The read failing is not skew: park with the failure verbatim and
            # let the line proceed — the same containment every sibling read
            # gets, so the check itself can never be the thing that wedges the
            # tick (trap 5).
            self._park(spec_dir, "dispatch", self._roadmap_failure_message(exc))
            return
        worker_revision = request.worker_revision
        if workflow.patched("roadmap-worker-revision-recorded"):
            try:
                worker_revision = await workflow.execute_local_activity(
                    worker_revision_activity, request.worker_revision, **_FAST
                )
            except FailureError as exc:
                self._park(spec_dir, "dispatch", self._roadmap_failure_message(exc))
                return
        refusal = _skew_park_detail(worker_revision, tree_revision)
        if refusal is not None:
            self._park(spec_dir, "dispatch", refusal)
            return

        # The dials the repository declares, under the ones typed at `roadmap
        # start`. A schedule types none, so the manifest is its only way to say.
        landing_config, landing_overrides = landing_dials(
            loop_config.landing, request.landing_config, request.landing_overrides
        )

        # 8. Start the child epic — ABANDON on parent close (SC-004: killing the
        # roadmap never kills the epic), default id reuse (a closed id is
        # reusable; a running collision parks, never adopts — T011).
        try:
            handle = await workflow.start_child_workflow(
                EpicWorkflow.run,
                EpicInput(
                    graph=graph,
                    proxy_url=request.proxy_url,
                    config=_child_config(loop_config.config, request.config),
                    verify_order=loop_config.verify_order,
                    # 092 FR-004: the child builds against its target repo's own
                    # declared diff ceiling, pinned by the same manifest read.
                    diff_refusal_bytes=loop_config.diff_refusal_bytes,
                    poll_interval_s=request.poll_interval_s,
                    landing_config=landing_config,
                    landing_overrides=landing_overrides,
                    max_concurrent_nodes=request.max_concurrent_nodes,
                    halt_after_pass=request.halt_after_pass,
                    packet_policy=loop_config.packet_policy,
                    builder_requirements=loop_config.builder_requirements,
                ),
                id=child_workflow_id,
                task_queue=TASK_QUEUE,
                parent_close_policy=ParentClosePolicy.ABANDON,
                id_reuse_policy=WorkflowIDReusePolicy.ALLOW_DUPLICATE,
            )
        except FailureError as exc:
            # A running collision under the child's id surfaces as a
            # `WorkflowAlreadyStartedError` (a `FailureError`): park with the
            # collision named, never adopt the running epic (T011).
            self._park(spec_dir, "collision", str(exc))
            return
        self._children[spec_dir] = handle

    def _park(self, spec_dir: str, check: str, detail: str) -> None:
        """Record a refusal verbatim so the line proceeds without the spec (FR-006)."""
        self._parked[spec_dir] = ParkedFinding(
            spec_dir=spec_dir, check=check, detail=detail
        )

    # --- the observed-landed and drift resolvers -------------------------------

    def _observed_resolver(self) -> Callable[[str], LandedStatus | None]:
        """The seam `compute_readiness` reads observed-landed facts through.

        Returns a `LandedStatus` for a spec the roadmap has watched a child of,
        or `None` to fall back to the frontmatter's attested path (FR-003's
        two kinds, distinguishable in reporting). Observed takes precedence
        over attested — it is the stronger, derived fact.
        """

        def resolve(spec_dir: str) -> LandedStatus | None:
            if spec_dir in self._landed:
                return self._landed[spec_dir]
            return self._computed_landed.get(spec_dir)

        return resolve

    def _drift_resolver(self, request: RoadmapInput) -> Callable[[str], Awaitable[bool]]:
        """The seam `compute_readiness` reads drift facts through (FR-009).

        A drift query is an activity call: the workflow cannot shell git, so
        `drift_for_spec` reads the refreshed target repo and returns whether the
        spec's fingerprints differ from its landing baseline. The result is cached
        for the pass so the render query and dispatch loop see the same value.

        US1: a drift-activity failure degrades rather than killing the run. The
        spec is reported as not drifted for this pass, the dispatch loop proceeds,
        and the failure is reported once through the roadmap's existing failure-
        notice path (trap 2). The catch is `FailureError`, the base class that
        carries activity failures, mirroring the dispatch stages (trap 1).
        """
        cached: dict[str, bool] = {}

        async def resolve(spec_dir: str) -> bool:
            if spec_dir in cached:
                return cached[spec_dir]
            if self._roadmap is None:
                return False
            entry = next(
                (e for e in self._roadmap.entries if e.spec_dir == spec_dir), None
            )
            landed_answer = self._computed_landed.get(spec_dir)
            covers = entry.state is SpecState.LANDED or (
                entry.state is SpecState.READY
                and landed_answer is not None
                and landed_answer.landed
            )
            if entry is None or not covers:
                cached[spec_dir] = False
                return False
            spec_text = await self._spec_text(request.specs_root, spec_dir)
            try:
                drifted = await workflow.execute_activity(
                    drift_for_spec,
                    DriftInput(
                        target_repo=request.target_repo,
                        spec_dir=spec_dir,
                        spec_text=spec_text,
                        specs_root=request.specs_root,
                    ),
                    **_FAST,
                )
            except FailureError as exc:
                # Degrade: treat the spec as not drifted for this pass and report
                # the failure once through the roadmap's failure-notice channel.
                failure_text = self._roadmap_failure_message(exc)
                await self._report_roadmap_failure(
                    request,
                    roadmap_spec_failure("drift_for_spec", spec_dir, failure_text),
                )
                cached[spec_dir] = False
                return False
            cached[spec_dir] = drifted
            return drifted

        return resolve

    async def _compute_drift(self, request: RoadmapInput) -> dict[str, bool]:
        """Refresh the drift cache for every landed spec in the current corpus.

        Drift is repo-authoritative and read-only: `drift_for_spec` shells git in an
        activity, so workflow code awaits the boolean result and injects it into the
        synchronous `compute_readiness` (FR-009). Every `landed` entry keeps its
        drift read, and a ready entry the landed read reported landed is added to
        that same bound; no other entry is read.
        """
        if self._roadmap is None:
            return {}
        drift: dict[str, bool] = {}
        resolver = self._drift_resolver(request)
        for entry in self._roadmap.entries:
            landed_answer = self._computed_landed.get(entry.spec_dir)
            if entry.state is SpecState.LANDED or (
                entry.state is SpecState.READY
                and landed_answer is not None
                and landed_answer.landed
            ):
                drift[entry.spec_dir] = await resolver(entry.spec_dir)
        return drift

    async def _compute_landed(
        self, request: RoadmapInput
    ) -> dict[str, LandedStatus | None]:
        """Refresh the roadmap's observed-landed cache for ready specs only.

        This is the roadmap's own answer to the same question `ergane status
        specs` asks from landing history. It is deliberately bounded to ready
        entries: a landed read for every spec would add a git scan per spec per
        pass, while the facts a child observed this run are already held in
        `_landed`. The query consumes this cache; it never executes activities.
        """
        if self._roadmap is None:
            return {}
        landed: dict[str, LandedStatus] = {}
        for entry in self._roadmap.entries:
            if entry.state is not SpecState.READY or entry.spec_dir in self._landed:
                continue
            spec_text = await self._spec_text(request.specs_root, entry.spec_dir)
            try:
                landed[entry.spec_dir] = await workflow.execute_activity(
                    landed_for_spec,
                    LandedInput(
                        target_repo=request.target_repo,
                        spec_dir=entry.spec_dir,
                        spec_text=spec_text,
                        specs_root=request.specs_root,
                    ),
                    **_FAST,
                )
            except FailureError as exc:
                # A failed read is doubt, not a negative answer: fall through to
                # attestation and let the existing failure channel say why.
                failure_text = self._roadmap_failure_message(exc)
                await self._report_roadmap_failure(
                    request,
                    roadmap_spec_failure(
                        "landed_for_spec", entry.spec_dir, failure_text
                    ),
                )
                landed[entry.spec_dir] = None
        return landed

    @staticmethod
    def _landed_status_for(status: EpicStatus) -> LandedStatus:
        """Derive landed from a child's `EpicStatus` (FR-006).

        Landed = `COMPLETED` *and* every node's landing `MERGED`. A child that
        completed with a FAILED or KILLED node is finished but not landed —
        `landed=False`, kind `OBSERVED` — so its dependents stay blocked and
        the readiness report names it finished-but-not-landed (acceptance 4).
        `EpicState` has no LANDED member; it stays derived.
        """
        completed = status.epic_state is EpicState.COMPLETED
        all_merged = all(
            node.landing_state is LandingState.MERGED
            for node in status.nodes.values()
        )
        return LandedStatus(
            landed=completed and all_merged, kind=LandedKind.OBSERVED
        )


# --- finding renderers (the verbatim-in-parked-finding discipline) ------------


def _derivation_detail(exc: FailureError) -> str:
    """The deriver's rejection, verbatim — the `DerivationError` message.

    The activity wraps a `DerivationError` in a non-retryable
    `ApplicationError`, which Temporal wraps again into an `ActivityError`
    whose own message is the generic "Activity task failed". The verbatim
    rejection rides on the inner cause (the same discipline the workgraph
    workflow uses to surface `resolve_graph`'s `GRAPH_INVALID` message), so the
    parked finding names the rejection — not "activity failed" (FR-006).
    """
    inner = exc.cause
    if isinstance(inner, ApplicationError):
        return inner.message or str(exc)
    return str(exc)


def _onboarding_detail(profile: TargetRepoProfile) -> str:
    """The onboarding findings rendered to one sentence (FR-006 verbatim).

    Each failing check names what was wrong; the parked finding carries them
    so the operator's move (fix the repo's visibility, merge queue, or checks)
    is on the finding.

    Blocking findings only (061-US3): this string is the *reason* a spec was
    parked, and a warning is by construction not a reason anything was parked.
    Listing one here would send the operator to fix a condition that was not
    holding their spec.
    """
    failed = [f for f in profile.findings if f.blocking]
    if not failed:
        return f"target repo {profile.repo} failed onboarding"
    lines = [
        f"[{f.check}] {f.detail}" for f in failed
    ]
    return (
        f"target repo {profile.repo} failed onboarding:\n  "
        + "\n  ".join(lines)
    )
