"""Implementation of `ergane roadmap`.

`start` compiles a `RoadmapInput` from the operator's flags and starts the
long-running `RoadmapWorkflow`. `pause`, `resume`, `promote`, `unpark` and
`rescan` send signals; `status` queries `roadmap_status`. All traffic uses the notify bridge's
environment contract for Temporal.

`unpark` is the reply to what `status` reports: a spec the roadmap refused
before dispatch stays parked for the life of the run chain, because the guards
skip it before any check runs, so the operator who fixed the named document says
so with this verb (044 US2-S4).

A promotion and a park both live in the run and end with it. A schedule's runs
drain and exit within a tick, so most of the time there is none to signal, and
each verb then says what does the same job instead.

The verbs that act on a *running* roadmap reach it through
`factory.roadmap.discovery`, because `roadmap-<root>` is only where a roadmap
lives when an operator started it by hand: a schedule's runs are
`roadmap-<root>-<timestamp>`, so the bare id resolves to nothing and the verbs
used to refuse a roadmap Temporal could plainly see (finding
`cli/roadmap-verbs-cannot-see-schedule-driven-runs`, 2026-08-15). `pause` and
`resume` then act on whatever owns *dispatch* — the schedule, when a schedule
owns it, since pausing one of its runs stops nothing: the next tick starts
another.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from temporalio.client import Client, WorkflowExecutionStatus
from temporalio.exceptions import WorkflowAlreadyStartedError
from temporalio.service import RPCError, RPCStatusCode

from factory.cli.errors import EXIT_OK, EXIT_TRANSPORT, OperatorError
from factory.cli.landing import (
    add_landing_dial_flags,
    halt_after_pass_from_args,
    landing_config_from_args,
    landing_overrides_from_args,
)
from factory.cli.promotion import (
    add_promotion_persona_flag,
    checked_promotion_persona,
)
from factory.cli.status import (
    QUERY_REFUSED,
    ended_badly,
    held_slots_lines,
    run_status_name,
    work_in_hand,
)
from factory.controlplane.resolve import (
    ControlPlaneResolutionError,
    connect_kwargs,
    resolve_temporal_target,
)
from factory.roadmap.discovery import (
    CLOSED_STATUSES,
    RoadmapLocation,
    RoadmapOwner,
    resolve_roadmap,
    workflow_task_is_failing,
)
from factory.roadmap.models import (
    LandedKind,
    RoadmapError,
    SpecState,
    read_roadmap,
)
from factory.roadmap.schedule import dials_note
from factory.roadmap.workflow import (
    TASK_QUEUE,
    RoadmapInput,
    RoadmapSpecStatus,
    RoadmapStatus,
    RoadmapWorkflow,
    roadmap_workflow_id,
)
from factory.supervision.engine_identity import loopback_gateway
from factory.usage.litellm_client import PROXY_URL_ENV
from factory.verify.models import VerificationConfig
from factory.workgraph.cli import workflow_id as epic_workflow_id
from factory.workgraph.workflow import TASK_QUEUE as EPIC_TASK_QUEUE


DEFAULT_MAX_CONCURRENT_EPICS = 1
DEFAULT_MAX_CONCURRENT_NODES = 1
DEFAULT_POLL_INTERVAL_S = 30


def add_roadmap_parser(subparsers: argparse._SubParsersAction) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "roadmap",
        help="run and steer the roadmap scheduler",
        description="Start, signal, and query a roadmap over a specs corpus.",
    )
    verbs = parser.add_subparsers(dest="verb", required=True)

    start = verbs.add_parser("start", help="start a roadmap")
    start.add_argument("specs_root", help="path to the specs corpus")
    start.add_argument(
        "--target-repo",
        required=True,
        help="worker-host path to the target repo clone",
    )
    start.add_argument(
        "--proxy-url",
        default="",
        # Empty rather than `os.environ.get(PROXY_URL_ENV)`: an argparse default
        # is evaluated when the parser is built, which is every `--help`, and
        # the resolution now has a second source that would mean opening a file
        # to render help text. `roadmap_start_command` resolves it instead.
        help=(
            f"proxy URL for child epic keys "
            f"(default: ${PROXY_URL_ENV}, else the control-plane config)"
        ),
    )
    start.add_argument(
        "--max-concurrent-epics",
        type=_positive_int,
        default=DEFAULT_MAX_CONCURRENT_EPICS,
        help=f"concurrent child epics (default: {DEFAULT_MAX_CONCURRENT_EPICS})",
    )
    start.add_argument(
        "--max-concurrent-nodes",
        type=_positive_int,
        default=DEFAULT_MAX_CONCURRENT_NODES,
        help=f"ready nodes per child epic (default: {DEFAULT_MAX_CONCURRENT_NODES})",
    )
    start.add_argument(
        "--poll-interval-s",
        type=_positive_int,
        default=DEFAULT_POLL_INTERVAL_S,
        help=f"child-poll interval in seconds (default: {DEFAULT_POLL_INTERVAL_S})",
    )
    start.add_argument(
        "--idle-rescan-s",
        type=_optional_positive_int,
        default=None,
        metavar="SECONDS",
        help="idle rescan interval; omit to drain and exit",
    )
    add_promotion_persona_flag(start)
    # The same five dials `ergane build start` offers, declared from the same
    # module so the two verbs cannot drift (081 FR-006). They are worth more
    # here than there: a hand-started epic is one epic an operator is watching,
    # and a roadmap is every epic they are not. Note the poll dial is
    # `--landing-poll-interval-s`; `--poll-interval-s` above is this roadmap's
    # own child-poll beat and always was.
    add_landing_dial_flags(start)
    start.set_defaults(run=_run_async(roadmap_start_command))

    pause = verbs.add_parser("pause", help="pause dispatch")
    pause.add_argument("specs_root", help="path to the specs corpus")
    pause.set_defaults(run=_run_async(roadmap_pause_command))

    resume = verbs.add_parser("resume", help="resume dispatch")
    resume.add_argument("specs_root", help="path to the specs corpus")
    resume.set_defaults(run=_run_async(roadmap_resume_command))

    status = verbs.add_parser("status", help="query roadmap status")
    status.add_argument("specs_root", help="path to the specs corpus")
    status.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="print the query result verbatim instead of the human view",
    )
    status.set_defaults(run=_run_async(roadmap_status_command))

    promote = verbs.add_parser("promote", help="promote a draft spec to ready")
    promote.add_argument("specs_root", help="path to the specs corpus")
    promote.add_argument(
        "--spec",
        required=True,
        help="spec directory name to promote",
    )
    promote.set_defaults(run=_run_async(roadmap_promote_command))

    unpark = verbs.add_parser(
        "unpark", help="clear a parked spec so the next pass tries it again"
    )
    unpark.add_argument("specs_root", help="path to the specs corpus")
    unpark.add_argument(
        "--spec",
        required=True,
        help="spec directory name to unpark",
    )
    unpark.set_defaults(run=_run_async(roadmap_unpark_command))

    rescan = verbs.add_parser(
        "rescan", help="read the corpus again now and fill any free slot"
    )
    rescan.add_argument("specs_root", help="path to the specs corpus")
    rescan.set_defaults(run=_run_async(roadmap_rescan_command))

    return parser


def _positive_int(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"expected an integer, got {value!r}") from error
    if parsed < 1:
        raise argparse.ArgumentTypeError(f"expected a positive integer, got {value!r}")
    return parsed


def _optional_positive_int(value: str) -> int | None:
    if value.lower() in ("", "none"):
        return None
    return _positive_int(value)


def _run_async(command: Any) -> Any:
    """Wrap an async command so argparse's `run` is synchronous."""

    def run(args: argparse.Namespace) -> int:
        return asyncio.run(command(args))

    return run


async def _connect() -> Client:
    target = resolve_temporal_target()
    address, namespace = target.address, target.namespace
    try:
        security = connect_kwargs(target)
    except ControlPlaneResolutionError as error:
        raise OperatorError(str(error)) from error
    try:
        return await Client.connect(address, namespace=namespace, **security)
    except (RPCError, RuntimeError, OSError) as error:
        raise OperatorError(
            f"cannot reach Temporal at {address} (namespace '{namespace}'): {error}",
            EXIT_TRANSPORT,
        ) from error


def _workflow_id(args: argparse.Namespace) -> str:
    return roadmap_workflow_id(args.specs_root)


def _resolved_proxy_url(typed: str | None) -> str:
    """The gateway a roadmap's child epics will be started against (048 FR-006).

    `typed` is `--proxy-url`, which wins over both the environment and the config.

    Resolved here rather than at parser-construction time: an argparse default
    is evaluated on every `ergane roadmap --help`, and reading the operator's
    config file to render help text would be a file read nobody asked for.
    """
    from factory.controlplane.resolve import (
        ControlPlaneResolutionError,
        resolve_proxy_url,
    )

    if typed:
        url, source = typed, "--proxy-url"
    else:
        try:
            endpoint = resolve_proxy_url()
        except ControlPlaneResolutionError as error:
            raise OperatorError(
                f"{error}; child epics need a proxy to issue virtual keys"
            ) from error
        url, source = endpoint.url, endpoint.source
    unreachable = loopback_gateway(url, source)
    if unreachable is not None:
        raise OperatorError(f"{unreachable} No roadmap was started.")
    return url


async def roadmap_start_command(args: argparse.Namespace) -> int:
    # Checked before the specs root is even stat'd, and long before Temporal is
    # dialled: an unknown promotion persona is a refusal the operator can act
    # on without anything having been started (FR-009).  A roadmap is the
    # expensive place to learn about a typo — it would be carried into every
    # child epic it dispatches.
    promotion_persona = checked_promotion_persona(args.promotion_persona)

    specs_root = Path(args.specs_root).resolve()
    if not specs_root.exists():
        raise OperatorError(f"specs root {specs_root} does not exist")

    proxy_url = _resolved_proxy_url(args.proxy_url)

    client = await _connect()
    workflow_id = _workflow_id(args)
    input_data = RoadmapInput(
        specs_root=str(specs_root),
        target_repo=args.target_repo,
        proxy_url=proxy_url,
        max_concurrent_epics=args.max_concurrent_epics,
        max_concurrent_nodes=args.max_concurrent_nodes,
        # The operator's landing dials, over today's values for the ones they
        # did not set (FR-006). This line was `LandingConfig()` until 081-US2,
        # and it is why `factory/roadmap/workflow.py`'s
        # `landing_config=request.landing_config` — faithful since 044 — still
        # dispatched the defaults to every child epic: the value it forwarded
        # was made here, empty.
        #
        # FR-007, US2-S3 — what a change does to a running epic, stated where
        # the operator is standing when they ask: **it reaches the next
        # dispatch, and nothing that is already running.** These dials are
        # compiled into this run's input at start and carried verbatim across
        # every continue-as-new boundary; each child epic's `EpicInput` is
        # built once, at its own dispatch, and no signal on `RoadmapWorkflow`
        # reconfigures landing. To change a dial, start a roadmap with the new
        # value — the epics already in flight keep the ones they were
        # dispatched with. `tests/test_scheduled_epics_carry_the_dials.py`
        # proves both halves.
        landing_config=landing_config_from_args(args),
        # 081-US3 (FR-009): and which of them were typed here, so an operator
        # reading a child epic's status can tell this roadmap's choice from the
        # code default it happens to equal.
        landing_overrides=landing_overrides_from_args(args),
        # 109-US3: forward the halting mode to every child epic.
        halt_after_pass=halt_after_pass_from_args(args),
        # The only field of `VerificationConfig` a roadmap's operator sets: the
        # rest of every child's ladder is read from the target clone's manifest
        # at dispatch (023 US2), and this rides alongside it as an overlay the
        # workflow applies per child (FR-008).
        config=VerificationConfig(promotion_persona=promotion_persona),
        poll_interval_s=args.poll_interval_s,
        idle_rescan_s=args.idle_rescan_s,
        carry_over=None,
    )
    try:
        await client.start_workflow(
            RoadmapWorkflow.run,
            input_data,
            id=workflow_id,
            task_queue=EPIC_TASK_QUEUE,
        )
    except WorkflowAlreadyStartedError:
        raise OperatorError(
            f"roadmap '{specs_root.name}' is already running "
            f"(workflow id {workflow_id})"
        ) from None
    print(workflow_id)
    return EXIT_OK


async def _locate(args: argparse.Namespace) -> tuple[Client, RoadmapLocation]:
    """Connect and resolve the roadmap, or refuse by naming every rung tried.

    The refusal is the location's own (FR-007): with the full ladder in force it
    names the bare workflow id, the schedule and the run prefix, in the order
    they were tried, so the operator's next move is on the line.
    """
    client = await _connect()
    try:
        location = await resolve_roadmap(client, args.specs_root)
    except RPCError as error:
        raise OperatorError(
            f"cannot reach roadmap '{Path(args.specs_root).name}': {error}",
            EXIT_TRANSPORT,
        ) from error
    if not location.found:
        raise OperatorError(location.refusal)
    return client, location


async def _signal_run(
    client: Client, location: RoadmapLocation, name: str, *args: Any
) -> bool:
    """Signal the roadmap's run, and say whether an open one was there to take it.

    A signal to a closed run is answered with NOT_FOUND. On a scheduled roadmap
    that is the ordinary state, because its runs drain and exit between ticks,
    so each verb says what that means for what it was asked to do.
    """
    if location.workflow_id is None:
        return False
    try:
        await client.get_workflow_handle(location.workflow_id).signal(name, *args)
    except RPCError as error:
        if error.status is RPCStatusCode.NOT_FOUND:
            return False
        raise OperatorError(
            f"cannot reach roadmap '{location.root_name}': {error}", EXIT_TRANSPORT
        ) from error
    return True


def _next_run(location: RoadmapLocation) -> str:
    """The run that comes after one that has ended, as a clause's subject.

    Without a schedule it is one an operator starts. That is not a claim that no
    schedule exists: a server that cannot list them gives the same answer.
    """
    if location.schedule_id is None:
        return "the next run, which `ergane roadmap start` starts,"
    schedule = f"the next run schedule {location.schedule_id} starts"
    if location.schedule_paused:
        # Its next tick has a time, and passes without a run.
        return f"{schedule}, after `ergane roadmap resume`,"
    return f"{schedule} ({location.next_action_at or 'time unknown'})"


async def roadmap_pause_command(args: argparse.Namespace) -> int:
    """Stop dispatch at whatever owns it.

    A schedule-owned roadmap pauses at the schedule: signalling the run it
    happens to be on would report success while the next tick started a fresh
    one and dispatch continued — worse than refusing, because it lies. A run
    with no schedule this client can name is signalled, and the operator is told
    what could not be established, on stderr, because it is a caveat and not the
    output they asked for.
    """
    client, location = await _locate(args)
    if location.owner is RoadmapOwner.SCHEDULE:
        await client.get_schedule_handle(location.schedule_id).pause()
        print(
            f"paused schedule {location.schedule_id}: the schedule owns "
            "dispatch, so no further run will start"
        )
        return EXIT_OK
    if not await _signal_run(client, location, "pause_roadmap"):
        raise OperatorError(_nothing_open(location, "pause"))
    _warn_unowned(location, "paused")
    return EXIT_OK


async def roadmap_resume_command(args: argparse.Namespace) -> int:
    """Release dispatch at whatever owns it — the symmetric half of `pause`."""
    client, location = await _locate(args)
    if location.owner is RoadmapOwner.SCHEDULE:
        await client.get_schedule_handle(location.schedule_id).unpause()
        print(
            f"resumed schedule {location.schedule_id}: the schedule owns "
            "dispatch, so the next tick will start a run"
        )
        return EXIT_OK
    if not await _signal_run(client, location, "resume_roadmap"):
        raise OperatorError(_nothing_open(location, "resume"))
    _warn_unowned(location, "resumed")
    return EXIT_OK


def _nothing_open(location: RoadmapLocation, verb: str) -> str:
    return (
        f"run {location.workflow_id} has ended and no owning schedule was found, "
        f"so there is nothing to {verb}; `ergane roadmap start` starts a run"
    )


def _warn_unowned(location: RoadmapLocation, verb: str) -> None:
    """Say so when only a run could be acted on and no schedule could be named."""
    if location.owner is not RoadmapOwner.RUN:
        return
    print(
        f"ergane: warning: no owning schedule was found for "
        f"{location.bare_workflow_id}, so only run {location.workflow_id} was "
        f"{verb}; a schedule tick would start a fresh run",
        file=sys.stderr,
    )


async def roadmap_promote_command(args: argparse.Namespace) -> int:
    """Have the open run treat one draft as ready.

    The promotion lives in that run. Between two ticks of a schedule there is no
    run to hold it, and the edit that lasts is the one the refusal names. It is
    phrased for the tree the roadmap reads, because the specs root typed here
    only finds the roadmap: two checkouts can share the name and not the files.
    """
    client, location = await _locate(args)
    edit = f"set `state: ready` in {args.spec}/spec.md in the specs tree the roadmap reads"
    if not await _signal_run(client, location, "promote_spec", args.spec):
        ended = (
            f"run {location.workflow_id} has ended"
            if location.workflow_id is not None
            else f"schedule {location.schedule_id} has started no run yet"
        )
        raise OperatorError(
            f"{ended}, and a promotion is held by an open run: {edit}, and land it "
            f"if that is another checkout; {_next_run(location)} reads it there"
        )
    if location.owner is not RoadmapOwner.WORKFLOW:
        print(
            f"promoted {args.spec} for run {location.workflow_id} only: a later run "
            f"starts without it, so to keep it {edit}"
        )
    return EXIT_OK


async def roadmap_unpark_command(args: argparse.Namespace) -> int:
    """Spend one spec's park, so the roadmap's next pass tries it again.

    The other half of a pre-dispatch refusal. `ergane roadmap status` names the
    parked spec and quotes the finding; the operator fixes what it named and
    runs this, and the next pass re-runs every check against the document as it
    now stands. Nothing is re-checked here — a spec that is still broken parks
    again — so this is safe to type at anything the status listed.

    Silent and exit 0 when a run takes the signal: the operator's evidence that
    it worked is the next `status`, not a sentence from the sender. A run that
    has ended took its parks with it, so what was asked for is already so.
    """
    client, location = await _locate(args)
    if location.workflow_id is None:
        raise OperatorError(
            f"schedule {location.schedule_id} owns roadmap "
            f"'{location.root_name}' but has started no run yet "
            f"(looked for {location.run_prefix}*)"
        )
    if not await _signal_run(client, location, "unpark_spec", args.spec):
        print(
            f"run {location.workflow_id} has ended and its parks ended with it: "
            f"{_next_run(location)} checks {args.spec} again"
        )
    return EXIT_OK


async def roadmap_rescan_command(args: argparse.Namespace) -> int:
    """Tell a running roadmap that the corpus has changed.

    A roadmap with an epic in flight reads the corpus when that epic ends, so a
    spec made ready meanwhile waits for it even with a slot free. This is how
    the operator says it need not. With no run open there is nothing to wake:
    a scheduled roadmap reads the corpus at the start of its next run, which is
    the answer rather than a failure.
    """
    client, location = await _locate(args)
    if await _signal_run(client, location, "rescan"):
        return EXIT_OK
    if location.schedule_id is None:
        # A server that cannot list schedules answers like one that has none.
        raise OperatorError(
            f"no run of roadmap '{location.root_name}' is open, so there is "
            "nothing to wake; `ergane roadmap start` starts one, and a schedule, "
            "if this roadmap has one, reads the corpus at its next tick"
        )
    paused = (
        "; it is paused, so `ergane roadmap resume` comes first"
        if location.schedule_paused
        else ""
    )
    print(
        f"no run is open, so there is nothing to wake: the next run schedule "
        f"{location.schedule_id} starts reads the corpus afresh{paused}"
    )
    return EXIT_OK


async def roadmap_status_command(args: argparse.Namespace) -> int:
    client, location = await _locate(args)
    if location.workflow_id is None:
        # A schedule that owns dispatch but has not ticked: the disposition is
        # the whole answer, because there is no run to query.
        print(_render_disposition(location) + "no run has started yet")
        return EXIT_OK

    handle = client.get_workflow_handle(location.workflow_id)
    try:
        status = await handle.query("roadmap_status", result_type=RoadmapStatus)
    except RPCError as error:
        if workflow_task_is_failing(error):
            raise OperatorError(
                f"roadmap '{Path(args.specs_root).name}' is wedged "
                f"(run {location.workflow_id} has a failing workflow task). "
                "Terminate the run and let the schedule start a fresh one.",
                EXIT_TRANSPORT,
            ) from error
        raise OperatorError(
            f"cannot query roadmap '{Path(args.specs_root).name}': {error}",
            EXIT_TRANSPORT,
        ) from error
    except QUERY_REFUSED as error:
        try:
            close_status = (await handle.describe()).status
        # `ValueError` is a run in a state this client has no name for.
        except (RPCError, RuntimeError, OSError, ValueError):
            close_status = None
        close_status_name = "unknown" if close_status is None else close_status.name
        refusal_lines = str(error).splitlines()
        refusal = refusal_lines[0] if refusal_lines else type(error).__name__
        if close_status == WorkflowExecutionStatus.RUNNING:
            raise OperatorError(
                f"roadmap run {location.workflow_id} ({close_status_name}): "
                f"its history does not replay on this worker: '{refusal}'. "
                "Terminate the run and let the schedule start a fresh one.",
                EXIT_TRANSPORT,
            ) from error
        if args.as_json:
            raise OperatorError(
                f"roadmap run {location.workflow_id} (closed {close_status_name}): "
                f"status unavailable: {refusal}",
                EXIT_TRANSPORT,
            ) from error
        print(
            _render_disposition(location)
            + f"last run: closed {close_status_name}\n"
            + f"status unavailable: {refusal}"
        )
        return EXIT_OK

    if args.as_json:
        # Still the query result verbatim, which is what `--json` promises and
        # what a bare roadmap has always printed. The joined document — the
        # disposition beside the status — is `ergane status --json` (US1).
        print(json.dumps(asdict(status), indent=2))
    else:
        # A closed run answers from its history, so the document below reads the
        # same whether the scheduler is alive or died hours ago.
        run_status = await run_status_name(handle)
        closed = ended_badly(run_status) or location.closed_as
        print(
            _render_disposition(location, work_in_hand(run_status, status.running))
            + (f"last run: closed {closed}\n" if closed else "")
            + _render_status(
                status,
                run_status=run_status,
                wedged=await _wedged_epics(client, status.running),
                tree=_tree_reading(args.specs_root, status, location, run_status),
                dials=dials_note(
                    Path(args.specs_root),
                    location,
                    epics=status.max_concurrent_epics,
                    nodes=status.max_concurrent_nodes,
                    read=[spec.spec_dir for spec in status.specs],
                ),
            )
        )
    return EXIT_OK


#: Workflow-task tries before an epic is called wedged. A worker restart costs one
#: or two; the count never comes down until the task succeeds.
_WEDGED_AT_TRY = 3


async def _wedged_epics(client: Client, running: Sequence[str]) -> dict[str, int]:
    """Which running epics are only being retried, and the try each is on.

    The run started them and hears nothing until they end, so its own list calls
    an epic that has never got as far as an agent `running`.
    """
    wedged: dict[str, int] = {}
    for spec_dir in running:
        handle = client.get_workflow_handle(epic_workflow_id(spec_dir))
        try:
            description = await handle.describe()
        except (RPCError, RuntimeError, OSError, ValueError):
            continue
        raw = getattr(description, "raw_description", None)
        attempt = getattr(getattr(raw, "pending_workflow_task", None), "attempt", 0)
        if attempt >= _WEDGED_AT_TRY:
            wedged[spec_dir] = attempt
    return wedged


def _running_names(running: Sequence[str], wedged: Mapping[str, int]) -> str:
    # An epic has attempts of its own, which are paid agent runs, so the number
    # says which kind it is.
    return ", ".join(
        f"{spec_dir} (WEDGED: workflow task retry {wedged[spec_dir]}, not an agent "
        "attempt; the usual cause is a worker running other code than this checkout)"
        if spec_dir in wedged
        else spec_dir
        for spec_dir in running
    )


def _render_disposition(
    location: RoadmapLocation, working_on: Sequence[str] = ()
) -> str:
    """The lines that say what owns dispatch, above the status document.

    `working_on` is what an open run said it has in flight, which is what tells a
    schedule held by a busy run from one that has stopped.

    A bare workflow renders none of them: it *is* the roadmap, there is no
    schedule to name, and its output stays byte-identical to the pre-046 verb.
    """
    lines: list[str] = []
    if location.schedule_id is not None:
        # The location's own line, not one built here. This sentence used to be
        # written in this file *and* in `factory/cli/status.py`, out of the same
        # boolean, so `running` meant `not paused` in both and a schedule that
        # had skipped every tick for six hours said `(running)` in both (FR-009).
        lines.append(
            location.schedule_line_at(datetime.now(timezone.utc), working_on=working_on)
        )
    if location.owner is RoadmapOwner.RUN:
        lines.append(
            f"schedule: none found (no schedule starts "
            f"{location.bare_workflow_id}*)"
        )
    if location.owner is not RoadmapOwner.WORKFLOW and location.workflow_id:
        lines.append(f"run: {location.workflow_id}")
    if location.next_action_at is not None:
        lines.append(f"next tick: {location.next_action_at}")
    return "".join(f"{line}\n" for line in lines)


@dataclass(frozen=True)
class _TreeReading:
    """What the files say that the run's board does not."""

    #: A clause for each spec whose file has another state than the run read.
    changed: Mapping[str, str] = field(default_factory=dict)
    #: The lines under the board.
    closing: tuple[str, ...] = ()


def _tree_reading(
    specs_root: str,
    status: RoadmapStatus,
    location: RoadmapLocation,
    run_status: str | None,
) -> _TreeReading:
    """Compare the board with the specs tree the operator typed.

    A run reads the corpus once a pass, and a pass lasts as long as its epics, so
    the board can be hours old. It is right about what the roadmap does next, and
    said nothing about why, which sent operators to edit a correct file again.
    """
    try:
        entries = read_roadmap(specs_root).entries
    except (RoadmapError, OSError, UnicodeError) as error:
        reason = str(error).splitlines()[0]
        return _TreeReading(
            closing=(f"{specs_root} was not compared with this run: {reason}",)
        )
    declared = {entry.spec_dir: entry.state for entry in entries}
    if not declared or not status.specs:
        return _TreeReading()

    read = {spec.spec_dir: spec for spec in status.specs}
    if declared.keys().isdisjoint(read):
        # Every `specs/` folder gives its roadmap the same id, whichever
        # repository it is in, so the run found may be another one's.
        return _TreeReading(
            closing=(f"this run reads another specs tree than {specs_root}",)
        )

    changed = {
        name: f" — the file says {declared[name].value}, this run read {spec.state.value}"
        for name, spec in read.items()
        if name in declared
        and declared[name] is not spec.state
        # A promotion is the run's own word for a file that still says draft.
        and not (spec.promoted and declared[name] is SpecState.DRAFT)
    }
    closing: list[str] = []
    unread = [name for name in declared if name not in read]
    if unread:
        ready = [name for name in unread if declared[name] is SpecState.READY]
        named = ", ".join(ready)
        if others := len(unread) - len(ready):
            named += f"{', and ' if ready else ''}{others} that are not ready"
        closing.append(f"not yet read by this run: {named}")
    if changed or unread:
        closing.append(
            f"{_reads_again(status, location, run_status)}; an edit in another "
            "checkout has to land first"
        )
    return _TreeReading(changed=changed, closing=tuple(closing))


def _reads_again(
    status: RoadmapStatus, location: RoadmapLocation, run_status: str | None
) -> str:
    if run_status in CLOSED_STATUSES:
        return f"{_next_run(location)} reads the specs tree afresh"
    if status.paused:
        # A rescan does not wake a paused run. Nor does the verb reach one under a
        # schedule, which is what it releases there.
        resumed = (
            "it is resumed"
            if location.owner is RoadmapOwner.SCHEDULE
            else "`ergane roadmap resume`"
        )
        if status.running:
            return (
                "this run is paused, and reads its specs tree again when one of its "
                f"epics ends, or after {resumed} if a slot is free"
            )
        return f"this run is paused, and reads its specs tree again only after {resumed}"
    if status.running:
        return (
            "this run reads its specs tree again when one of its epics ends, or "
            "on `ergane roadmap rescan` if a slot is free"
        )
    return "this run reads its specs tree again on `ergane roadmap rescan`"


def _spec_line(
    spec: RoadmapSpecStatus, *, parked: bool, run_status: str | None
) -> str:
    """One spec on the board. `[*]` is a spec this roadmap would take.

    Readiness alone does not say that: it is the spec's state and its edges, and
    the scheduler also passes over what it parked and what it saw end unlanded.
    A spec stranded that way kept its `[*]`, and an operator waited for it. One
    whose file has said `landed`, `deferred` or `draft` since is waiting for nothing.
    """
    flag, note = "*" if spec.dispatchable else " ", ""
    if parked:
        flag, note = " ", " — parked"
    elif (
        spec.state is SpecState.READY
        and not spec.landed
        and spec.landed_kind is LandedKind.OBSERVED
    ):
        flag = "!"
        note = " — its epic ended without landing; " + (
            "the next run may dispatch it again"
            if run_status in CLOSED_STATUSES
            else "this run will not dispatch it again"
        )
    return (
        f"  [{flag}] {spec.spec_dir}: {spec.rendered_state or spec.state.value} "
        f"(landed={spec.landed}, promoted={spec.promoted}){note}"
    )


def _render_status(
    status: RoadmapStatus,
    *,
    run_status: str | None = None,
    tree: _TreeReading = _TreeReading(),
    dials: str | None = None,
    wedged: Mapping[str, int] = {},
) -> str:
    """The status document, under headings that each name one subject.

    The first line used to read `roadmap: running`, which was the second line of
    this block to say `running` about something else — the third is the list of
    running epics — and, above it, `schedule: … (running)` said it about a
    schedule that had not started a tick in six hours. Three unrelated
    `running`s in one screen is how a reporter spent six hours reading the wrong
    one. It names its actual subject now, dispatch, with the word
    `factory/cli/status.py`'s floor report already used for the same fact, so
    the two verbs converge instead of drifting (FR-012).
    """
    lines = [
        f"dispatch: {'paused' if status.paused else 'running'}",
        f"concurrency: {status.max_concurrent_epics} epic(s), "
        f"{status.max_concurrent_nodes} node(s)",
        *([dials] if dials else []),
        f"running: {_running_names(status.running, wedged) or '-'}",
        *held_slots_lines(status.held_by),
        f"parked: {len(status.parked)}",
    ]
    for finding in status.parked:
        lines.append(f"  {finding.spec_dir} — check: {finding.check}")
        lines.append(f"    {finding.detail}")
    if status.specs:
        lines.append("specs:")
        parked = {finding.spec_dir for finding in status.parked}
        for spec in status.specs:
            lines.append(
                _spec_line(
                    spec, parked=spec.spec_dir in parked, run_status=run_status
                )
                + tree.changed.get(spec.spec_dir, "")
            )
    lines.extend(tree.closing)
    return "\n".join(lines)
