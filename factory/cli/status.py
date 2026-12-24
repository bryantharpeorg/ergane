"""`ergane status`: the operator's morning question, answered in one screen.

What is running, what is it doing story by story, what is queued behind it,
what is waiting on a ready flip, and how fast is it moving. Every one of those
already had an answer somewhere — `build status` for one epic you already knew
the id of, `spec list` for the corpus, `roadmap status` for the scheduler,
`verification_results` for the clock — so this is a join, not a mechanism. It
re-queries nothing in its own way: the disposition is `factory.roadmap.
discovery`'s ladder, the per-epic table is `build status`'s renderer, readiness
is `compute_readiness`, and the times are the evidence store's own columns.

Three properties are load-bearing:

- **It writes nothing.** No directory, no store, no signal (FR-002). The
  runtime-root resolver creates `.ergane/` as a side effect when neither root
  exists, so this module never calls it; the evidence store is opened through
  SQLite's `mode=ro` door and only when the file is already there.
- **Degraded is a mode, not an error.** An operator reaching for `ergane
  status` during an outage is the one who most needs the corpus half, so a
  Temporal failure becomes one note naming the address and an exit code that
  says "degraded", never an abort (FR-004). 052 split that into the two events
  it always was: the server not answering (`TRANSPORT_FAILED` — degraded, exit
  3) and a workflow refusing a reading the server did deliver (`QUERY_REFUSED`
  — the section says why, exit 0). One name for both is what let a refused
  roadmap query kill the whole command.
- **Pace is measurement.** `started_at`/`finished_at` bracket one verification,
  not one story: the builder's own run, the wait before it and merge-queue time
  are not in the store at all. The output therefore carries verification times,
  labelled as that, and a remaining count, and no arrival time anywhere (FR-003).

### Which basis "blocked by" is a fact about

`compute_readiness` takes two resolvers, and *which ones a caller injects is
the whole answer*. `ergane spec list` injects none, so a dependency counts as
satisfied only when its own frontmatter attests `state: landed`;
`RoadmapWorkflow` injects `landed_for=self._observed_resolver()` and resolves
landings it has watched. They disagree, and on 2026-08-15 the disagreement was
visible on one screen:

    $ ergane spec list specs
    011-agent-sandbox    ready   blocked by: 043-runtime-root-integrity
    $ ergane spec landed specs/043-runtime-root-integrity
    US1..US4 landed at ... (observed)

An operator reading the first line plans around a blocker that is not there —
the dangerous direction, because it is the one that stops work that would in
fact dispatch (finding
`interpreter/spec-list-reports-blockers-the-scheduler-does-not-see`).

This command does not inherit that. It injects a `landed_for` resolver that
reads the target repo's landing history through the existing `landed_facts`
reader — a spec is observed-landed when every story its spec declares has a
landing commit on the landing branch — and it *names the basis it used* on the
queue header. When no repo can be read the basis degrades to attestation, and
then every blocked line is labelled `[attestation only]`, because a blocked
line read on its own is exactly what misleads. The reading is done without
fetching (FR-002 again), which the header also says: a stale clone under-reports
landings, and the operator is entitled to know that is possible.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sqlite3
import subprocess
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

from temporalio.client import WorkflowQueryFailedError, WorkflowQueryRejectedError
from temporalio.service import RPCError

from factory.activities.roadmap_activities import _OPEN_EPIC_STATUS
from factory.build_identity import engine_code_note
from factory.cli.errors import EXIT_OK, EXIT_TRANSPORT, OperatorError
from factory.cli.verification_store import (
    store_missing,
    store_reading,
    verification_store_path,
)
from factory.registry import resolve_state_home
from factory.supervision.engine_identity import cli_version, engine_skew, read_identity
from factory.roadmap.discovery import (
    CLOSED_STATUSES,
    WEDGED,
    RoadmapOwner,
    RoadmapScheduleState,
    render_schedule_line,
    resolve_roadmap,
    workflow_task_is_failing,
)
from factory.roadmap.schedule import dials_note
from factory.roadmap.workflow import ParkedFinding
from factory.roadmap.models import (
    SPEC_NAME,
    LandedKind,
    LandedStatus,
    Readiness,
    Roadmap,
    RoadmapError,
    SpecState,
    compute_readiness,
    read_roadmap,
)
from factory.verify.criteria import parse_spec
from factory.verify.models import RequirementKind
from factory.verify.store import attempt_timings, connect_readonly
from factory.workgraph.cli import DEFAULT_SPECS_ROOT
from factory.workgraph.delta import fingerprint_for
from factory.workgraph.landed import (
    _resolve_default_head as _landing_head,
    LandedFact,
    fingerprint,
    incomplete_history,
    landed_facts,
)
from factory.workgraph.workflow import _TERMINAL_STATES
from factory.workgraph.worktree import _commits_behind, landing_branch

#: The prefix `build`'s id seam applies; the epics section strips it back off to
#: recover the spec directory, which is what the evidence store is keyed by.
EPIC_ID_PREFIX = "epic-"

#: Node states that mean a story is done being worked, whichever way it ended.
#: Spelled as plain strings because the query answers with JSON, not enums.
_TERMINAL_NODE_STATES = frozenset(str(state) for state in _TERMINAL_STATES)


# --- the two ways a Temporal read fails ---------------------------------------
#
# Two names, because they are two events and this command says different things
# about them. Before 052 there was one name, and the difference cost the verb:
#
#     $ ergane status specs
#     ergane: unexpected error (RoadmapStatus.__init__() missing 1 required
#     positional argument: 'max_concurrent_nodes'); re-run with --debug
#     [exit 1]
#
# The roadmap query below was already wrapped in `except RPCError`, with a
# comment describing precisely that situation. It could never fire.
# `WorkflowQueryFailedError` is not an `RPCError` — `issubclass` is `False`, they
# are *siblings* under `TemporalError` — so a workflow-side refusal walked past
# the guard written for it and out through the CLI's boundary handler, taking
# the corpus half of the report with it. A guard is only as good as the class it
# names, and nothing in the suite was checking the name. Now something is
# (`tests/test_ergane_status.py`, the `EXPECTED_GUARDS` sweep).
#
# Neither tuple is a place to add `Exception`. A blanket catch around a query
# would have fixed the symptom and converted every future defect behind one into
# a blank section with a plausible note — the command would stop dying and start
# lying, which is the same silence one layer along (FR-004).

#: Transport: the server did not answer at all. Nothing this command wanted to
#: read is readable, so the report is degraded and exits `EXIT_TRANSPORT`.
TRANSPORT_FAILED: tuple[type[BaseException], ...] = (RPCError,)

#: The server answered and the *workflow* would not — most often because a
#: running history predates a field the query result now declares. Only the one
#: reading that was refused is missing, so the section that asked names the
#: cause and the command still exits 0. This is a degraded *reading*, not a
#: degraded connection, and conflating the two is what a single guard did.
QUERY_REFUSED: tuple[type[BaseException], ...] = (
    WorkflowQueryFailedError,
    WorkflowQueryRejectedError,
)


# --- the document -------------------------------------------------------------


@dataclass(frozen=True)
class RoadmapDisposition:
    """What owns dispatch, and what it says it is doing.

    The top half comes from the discovery ladder (owner, schedule, run, next
    tick); the bottom half from the run's own `roadmap_status` query, and is
    `None` when there is no run to ask.
    """

    owner: str
    workflow_id: str | None
    schedule_id: str | None
    schedule_paused: bool | None
    next_action_at: str | None
    looked_for: list[str]
    dispatch_paused: bool | None = None
    running: list[str] = field(default_factory=list)
    #: The open epics that left no slot free for a waiting spec, as the run
    #: named them. Empty when nothing was waiting, and for a run whose answer
    #: predates the field.
    held_by: list[str] = field(default_factory=list)
    #: Each refused spec, in the order the roadmap reported it. The fields are
    #: the roadmap's own; the count is a rendering concern, not the payload.
    parked: list[ParkedFinding] | None = None
    #: The specs whose epic ended without landing. An open run does not dispatch
    #: one again; empty when the run has ended, because the next starts without
    #: that memory.
    ended_unlanded: list[str] = field(default_factory=list)
    #: Why the bottom half is missing, when the run refused to answer. `None`
    #: whenever it answered *or* whenever there was no run to ask — an absent
    #: reading and a refused one look the same in the fields above, and only one
    #: of them is worth an operator's attention.
    dispatch_unavailable: str | None = None
    #: That the run's concurrency is not the manifest's, in one sentence; `None`
    #: when they agree or cannot be compared.
    dials_note: str | None = None
    #: How the run that answered ended — `FAILED`, `TERMINATED`, `TIMED_OUT` or
    #: `CANCELED`, and `COMPLETED` only where no schedule starts another — or
    #: `None`. A closed run still answers its query, with the last thing it knew,
    #: so without this the fields above describe a dead scheduler as a healthy one.
    last_run_closed: str | None = None
    #: What the schedule is actually *doing* — `paused`, `running`, `held`,
    #: `starved` or `unknown` — decided on the location and copied here whole. The
    #: renderer below is handed a finished verdict rather than the
    #: `schedule_paused` boolean above and a clock, because a renderer that
    #: decides is a renderer the other verb can disagree with (FR-009). Carried as
    #: its plain word, as `owner` is, so `--json` says exactly what the human
    #: rendering says.
    schedule_state: str | None = None
    #: The evidence a starved line names, alongside `skipped_overlap_count`:
    #: how long since a tick *actually* started. `None` when none ever did.
    seconds_since_last_start: int | None = None
    #: Lifetime count of ticks the overlap policy skipped. Evidence inside the
    #: sentence, never a trigger — it never decreases.
    skipped_overlap_count: int | None = None


@dataclass(frozen=True)
class EpicView:
    """One running epic and its per-story table, as `epic_status` answers it."""

    workflow_id: str
    epic_id: str
    epic_state: str
    execution_status: str
    nodes: dict[str, Any]
    #: Why this epic has no table, when it refused the query. An epic that has
    #: closed is dropped instead; this field is only ever set for one that is
    #: open, listed, and unwilling to describe itself.
    refusal: str | None = None
    #: Its spec has landed and no story in it is still being worked, so what is
    #: left of this epic is the slot it occupies (see `_only_holds_a_slot`).
    only_holds_a_slot: bool = False
    #: The rest of the answer, as the epic gave it: its dials, its repository,
    #: its evidence packet. Empty for a worker too old to send any.
    document: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AttemptPace:
    """How long one attempt's verification took: its gates and its judge.

    Not how long the attempt took. The builder's run is over before the first of
    the two stamps, and no store records it. None if a stamp will not parse.
    """

    node_id: str
    attempt: int
    verdict: str
    #: The same figure under the name `--json` readers already have.
    seconds: int | None
    verification_seconds: int | None


@dataclass(frozen=True)
class EpicPace:
    """One epic's measured attempts and how many of its stories are still open.

    `attempts_read` is what tells an epic that has finished no attempt from a
    store nobody could read: both leave `attempts` empty.
    """

    epic_id: str
    attempts: list[AttemptPace]
    stories_total: int
    stories_remaining: int
    attempts_read: bool = True


@dataclass(frozen=True)
class QueueEntry:
    """One spec as the queue and drafts sections read it."""

    spec_dir: str
    state: str
    dispatchable: bool
    blockers: list[str]


@dataclass(frozen=True)
class ReadinessBasis:
    """Which facts decided "blocked", said in a sentence the operator can read."""

    observed: bool
    detail: str


@dataclass(frozen=True)
class FloorStatus:
    """The whole floor: one document, rendered human or `--json` (FR-005)."""

    specs_root: str
    roadmap: RoadmapDisposition | None
    epics: list[EpicView]
    queue: list[QueueEntry]
    drafts: list[QueueEntry]
    pace: list[EpicPace]
    readiness_basis: ReadinessBasis
    notes: list[str]
    degraded: bool


# --- the command --------------------------------------------------------------


def status_command(args: argparse.Namespace) -> int:
    """Read the floor and print it, once."""
    floor = asyncio.run(collect_floor(Path(args.specs_root)))
    if getattr(args, "as_json", False):
        print(json.dumps(asdict(floor), indent=2))
    else:
        print(render_floor(floor))
    # FR-004: the code distinguishes a report that is complete from one that had
    # to leave sections out. Transport is the reason it ever happens.
    return EXIT_TRANSPORT if floor.degraded else EXIT_OK


async def collect_floor(specs_root: Path) -> FloorStatus:
    """Join every source into one document, corpus first.

    Corpus first on purpose: it is the half that survives an outage, and doing
    it before the client is opened means a Temporal failure cannot cost it.
    """
    roadmap = _read_corpus(specs_root)
    basis, landed_for, drifted_for = _readiness_basis(roadmap, specs_root)
    readiness = compute_readiness(
        roadmap, landed_for=landed_for, drifted_for=drifted_for
    )
    queue = _entries(readiness, SpecState.READY)
    drafts = _entries(readiness, SpecState.DRAFT)

    notes: list[str] = []
    disposition: RoadmapDisposition | None = None
    epics: list[EpicView] = []
    degraded = False

    engine = read_identity(resolve_state_home())
    sentence = engine_skew(engine) or engine_code_note(engine)
    if sentence is not None:
        notes.append(sentence)

    from factory.cli.nouns import _open_client

    try:
        client = await _open_client()
    except OperatorError as error:
        notes.append(f"{error}; the roadmap and epics sections could not be read")
        degraded = True
    else:
        try:
            disposition = await _disposition(client, specs_root)
            epics = [
                replace(
                    epic,
                    only_holds_a_slot=_only_holds_a_slot(epic, readiness, specs_root),
                )
                for epic in await _running_epics(client)
            ]
        except TRANSPORT_FAILED as error:
            notes.append(
                f"Temporal answered, but not the reads this needs ({error}); "
                "the roadmap and epics sections could not be read"
            )
            disposition = None
            epics = []
            degraded = True
        except QUERY_REFUSED as error:
            # A backstop, and worth naming as one rather than leaving to be
            # discovered: every query this command makes today is guarded at its
            # own call site, where the refusal can be reported in the section
            # that asked for it, so nothing reaches here yet. What this clause
            # buys is the *next* query added to either helper — it degrades
            # instead of killing the command, which is the failure mode 052
            # exists to end, and it does so before anyone remembers to guard it.
            # It is not `degraded`: the server answered.
            notes.append(
                f"a workflow refused a query ({error}); the reading it would "
                "have provided is missing from this report"
            )

    pace = _pace(epics)
    if any(not epic.attempts_read for epic in pace):
        store = verification_store_path()
        cause = f"cannot open {store}" if store.exists() else store_missing(store)
        notes.append(f"{cause}; no attempt could be read for the pace section")

    return FloorStatus(
        specs_root=str(specs_root),
        roadmap=disposition,
        epics=epics,
        queue=queue,
        drafts=drafts,
        pace=pace,
        readiness_basis=basis,
        notes=notes,
        degraded=degraded,
    )


# --- the corpus half ----------------------------------------------------------


def _read_corpus(specs_root: Path) -> Roadmap:
    """The corpus, or a refusal — a broken corpus yields no partial report."""
    try:
        return read_roadmap(specs_root)
    except RoadmapError as error:
        raise OperatorError(str(error)) from error
    except OSError as error:
        raise OperatorError(f"cannot read specs root {specs_root}: {error}") from error


def _entries(readiness: Any, state: SpecState) -> list[QueueEntry]:
    """Every spec in one declared state, in the corpus's own sorted order."""
    return [
        QueueEntry(
            spec_dir=spec.spec_dir,
            state=spec.rendered_state,
            dispatchable=spec.dispatchable,
            blockers=list(spec.blockers),
        )
        for spec in readiness.specs
        if spec.state is state
    ]


def _readiness_basis(
    roadmap: Roadmap, specs_root: Path
) -> tuple[
    ReadinessBasis,
    Callable[[str], LandedStatus | None] | None,
    Callable[[str], bool] | None,
]:
    """Decide what "landed" is allowed to mean here, and say so.

    Returns the sentence the queue header carries and the resolvers
    `compute_readiness` reads observed landings and drift through — both `None`
    when there is no repository to read, which is the case that degrades to
    attestation and therefore the case that must be labelled.
    """
    repo = _repo_holding(specs_root)
    if repo is None:
        return (
            ReadinessBasis(
                observed=False,
                detail=(
                    "attestation only — no git repository holds this specs root, "
                    "so a landing nothing attests is invisible here"
                ),
            ),
            None,
            None,
        )

    try:
        branch = landing_branch(repo)
    except Exception as error:
        return (
            ReadinessBasis(
                observed=False,
                detail=f"attestation only — cannot read landing branch: {error}",
            ),
            None,
            None,
        )
    try:
        head = _landing_head(repo, branch, fetch=False)
        incomplete = incomplete_history(repo)
    except Exception as error:  # WorktreeError, or a repo with no commits yet
        return (
            ReadinessBasis(
                observed=False,
                detail=f"attestation only — cannot read branch {branch}: {error}",
            ),
            None,
            None,
        )
    if incomplete is not None:
        # `landed_facts` would refuse this clone, and both resolvers read a
        # refusal as "nothing landed" — so the header must not say it looked.
        return (
            ReadinessBasis(observed=False, detail=f"attestation only — {incomplete}"),
            None,
            None,
        )

    return (
        ReadinessBasis(
            observed=True,
            detail=(
                f"attestation, plus landings on {branch} ({head[:12]}) in {repo}, "
                f"read without fetching{_distance_behind(repo, head)}"
            ),
        ),
        _observed_landed_resolver(roadmap, specs_root, repo, branch),
        _drifted_landed_resolver(roadmap, specs_root, repo, branch),
    )


def _distance_behind(repo: Path, head: str) -> str:
    """How much of `head` the files here do not have, or nothing to say.

    The states come from this checkout and the landings from the branch, so the
    distance between them is the size of the error the sentence admits to.
    """
    try:
        behind = _commits_behind(repo, "HEAD", head)
    except Exception:
        # The header is an aside; the readiness beside it was read without this.
        return ""
    return f"; this checkout is {behind} commit(s) behind it" if behind else ""


def _repo_holding(specs_root: Path) -> Path | None:
    """The git repository the corpus lives in, or None.

    Candidate markers are handed to Git rather than classified by shape: a
    linked worktree uses a file, while an empty `.git` directory is merely a
    path with the same name. An unrecognized candidate is skipped so discovery
    can still reach a valid repository farther up the tree.
    """
    current = specs_root.resolve()
    while True:
        if (current / ".git").exists() and _is_git_repository(current):
            return current
        if current == current.parent:
            return None
        current = current.parent


def _is_git_repository(candidate: Path) -> bool:
    """Whether Git recognizes this directory's `.git` marker as a repository."""
    completed = subprocess.run(
        [
            "git",
            "-C",
            str(candidate),
            "--git-dir",
            str(candidate / ".git"),
            "rev-parse",
            "--is-inside-work-tree",
        ],
        capture_output=True,
        check=False,
    )
    return completed.returncode == 0


def _observed_landed_resolver(
    roadmap: Roadmap, specs_root: Path, repo: Path, branch: str
) -> Callable[[str], LandedStatus | None]:
    """`compute_readiness`'s `landed_for`, backed by the repo's landing history.

    A spec is observed-landed when its spec declares at least one story and
    every declared story has a landing commit reachable from the landing branch.
    A spec whose frontmatter already attests `state: landed` is answered `None`
    without touching git: the attested path in `compute_readiness` satisfies it
    anyway, and a status command should not run a log scan to learn something
    the file already said. Answers are cached, so the corpus costs one scan per
    dependency actually consulted, not one per edge.
    """
    states = {entry.spec_dir: entry.state for entry in roadmap.entries}
    cache: dict[str, LandedStatus | None] = {}

    def resolve(spec_dir: str) -> LandedStatus | None:
        if spec_dir not in cache:
            cache[spec_dir] = (
                None
                if states.get(spec_dir) is SpecState.LANDED
                else _observed_landing(repo, branch, specs_root, spec_dir)
            )
        return cache[spec_dir]

    return resolve


def _drifted_landed_resolver(
    roadmap: Roadmap, specs_root: Path, repo: Path, branch: str
) -> Callable[[str], bool]:
    """`compute_readiness`'s `drifted_for`, backed by the same landing facts.

    US2 asks drift only for `ready` specs: it supplies the second half of their
    built determination. A `landed` entry keeps today's status-command behavior
    (no supplied drift read), and a story drifts when its pinned fingerprint and
    the working-tree fingerprint differ. A story without a baseline cannot say
    either way, so it is skipped; an unreadable repository is reported as not
    drifted, the same conservative direction `_observed_landing` takes.
    Reporting callers never fetch: staleness remains visible in the readiness
    basis.
    """
    states = {entry.spec_dir: entry.state for entry in roadmap.entries}
    facts_by_spec: dict[str, dict[str, LandedFact]] = {}

    def resolve(spec_dir: str) -> bool:
        if states.get(spec_dir) is not SpecState.READY:
            return False
        if spec_dir not in facts_by_spec:
            try:
                facts_by_spec[spec_dir] = landed_facts(
                    repo,
                    spec_dir,
                    default_branch=branch,
                    fetch=False,
                )
            except Exception:
                facts_by_spec[spec_dir] = {}
        return _changed_since_landing(
            repo, specs_root, spec_dir, facts_by_spec[spec_dir]
        )

    return resolve


def _changed_since_landing(
    repo: Path, specs_root: Path, spec_dir: str, facts: Mapping[str, LandedFact]
) -> bool:
    """Whether any landed story of this spec reads differently than it landed."""
    declared = _declared_story_keys(specs_root / spec_dir / SPEC_NAME)
    if not declared:
        return False

    for story_key in declared:
        fact = facts.get(story_key)
        if fact is None:
            continue
        try:
            pinned = fingerprint(repo, fact.commit, spec_dir, story_key)
        except Exception:
            continue
        try:
            spec_text = (specs_root / spec_dir / SPEC_NAME).read_text(
                encoding="utf-8"
            )
        except OSError:
            continue
        current = fingerprint_for(spec_text, story_key)
        if pinned.digest is not None and current.digest != pinned.digest:
            return True
    return False


def _only_holds_a_slot(epic: EpicView, readiness: Readiness, specs_root: Path) -> bool:
    """Whether this open epic has nothing left to do but occupy a slot.

    The answer sits beside `ergane build kill`, so all of it has to hold: no
    story is still being worked, the spec has landed — by its own attestation or
    by its landing commits — and it has not changed since, because an epic that
    is rebuilding an amended spec has every story landed too. The node check
    comes first; it settles nearly every epic without a git read.
    """
    if not epic.nodes or any(
        str(node.get("state")) not in _TERMINAL_NODE_STATES
        for node in epic.nodes.values()
    ):
        return False
    spec = next(
        (spec for spec in readiness.specs if spec.spec_dir == epic.epic_id), None
    )
    if spec is None or not (spec.state is SpecState.LANDED or spec.observed_landed):
        return False
    repo = _repo_holding(specs_root)
    if repo is None:
        return False
    try:
        facts = landed_facts(
            repo, epic.epic_id, default_branch=landing_branch(repo), fetch=False
        )
    except Exception:
        # Nothing says whether it changed, and what this suggests is not undone.
        return False
    return not _changed_since_landing(repo, specs_root, epic.epic_id, facts)


def _observed_landing(
    repo: Path, branch: str, specs_root: Path, spec_dir: str
) -> LandedStatus | None:
    """Landed iff every story the spec declares has landed. Any doubt is `None`.

    `None` rather than `LandedStatus(landed=False)` on failure, deliberately: it
    lets `compute_readiness` fall through to the frontmatter, so an unreadable
    repository can only ever make this command *more* conservative than the
    attested reading, never less.
    """
    declared = _declared_story_keys(specs_root / spec_dir / SPEC_NAME)
    if not declared:
        return None
    try:
        facts = landed_facts(repo, spec_dir, default_branch=branch, fetch=False)
    except Exception:
        return None
    if all(story_key in facts for story_key in declared):
        return LandedStatus(landed=True, kind=LandedKind.OBSERVED)
    return None


def _declared_story_keys(spec_path: Path) -> tuple[str, ...]:
    """The story keys a spec declares, or `()` if it cannot be read or parsed."""
    try:
        text = spec_path.read_text(encoding="utf-8")
    except OSError:
        return ()
    try:
        requirements = parse_spec(text)
    except Exception:
        return ()
    return tuple(
        requirement.key
        for requirement in requirements
        if requirement.kind is RequirementKind.STORY
    )


# --- the Temporal half --------------------------------------------------------


#: The endings after which nothing is scheduling: the run stopped, and not
#: because its work was done. `COMPLETED` is a scheduled run between two ticks.
_ENDED_BADLY = frozenset({"FAILED", "TERMINATED", "TIMED_OUT", "CANCELED"})


async def run_status_name(handle: Any) -> str | None:
    """Whether a roadmap run is open, and how it ended if not; `None` if unreadable.

    Asked after the run has answered its query, so a description that cannot be
    read costs the two lines that depend on it and never the reading beside them.
    That includes a run in a state this client has no name for, which it reports
    as a `ValueError`. Any other exception is a defect and escapes: the missing
    line is read as "the run is alive".
    """
    try:
        return getattr((await handle.describe()).status, "name", None)
    except (RPCError, RuntimeError, OSError, ValueError):
        return None


def ended_badly(run_status: str | None) -> str | None:
    """How the run ended, when it ended badly; `None` for any other status."""
    return run_status if run_status in _ENDED_BADLY else None


def work_in_hand(run_status: str | None, running: Sequence[str]) -> list[str]:
    """What an open run is working on; nothing unless the run is known to be open.

    A closed run answers its query too, with whatever it had in flight when it
    died, and the epics it started go on without it.
    """
    return list(running) if run_status == "RUNNING" else []


def _ended_unlanded(
    document: Mapping[str, Any] | None, run_status: str | None
) -> list[str]:
    """What the run has given up on: observed, and observed not to have landed."""
    if document is None or run_status in CLOSED_STATUSES:
        return []
    return [
        str(spec.get("spec_dir", ""))
        for spec in document.get("specs") or []
        if spec.get("landed_kind") == LandedKind.OBSERVED.value
        and not spec.get("landed")
    ]


async def _disposition(client: Any, specs_root: Path) -> RoadmapDisposition:
    """Where the roadmap is, what owns it, and what it says it is doing.

    The location is US2's ladder verbatim — bare workflow, then owning schedule,
    then newest timestamped run — so a schedule-driven floor is read here for
    the same reason `ergane roadmap status` can read it.
    """
    location = await resolve_roadmap(client, str(specs_root))
    document: Mapping[str, Any] | None = None
    refusal: str | None = None
    run_status: str | None = None
    if location.workflow_id is not None:
        handle = client.get_workflow_handle(location.workflow_id)
        try:
            document = await handle.query("roadmap_status")
        except TRANSPORT_FAILED as error:
            # The run exists but will not answer: the disposition is still real,
            # and it is more useful than nothing.
            document = None
            refusal = WEDGED if workflow_task_is_failing(error) else None
        except QUERY_REFUSED as error:
            # Same outcome for the document, deliberately different for the
            # report. The run reached the server and refused this reading, which
            # is a fact about the *run* — a history recorded before the query
            # result grew a field, most often — and an operator who is told only
            # "unavailable" goes to the Temporal UI to find out why. So the
            # cause is carried up and printed where it was asked for. The
            # disposition around it stays, for the reason above: it came from
            # the discovery ladder, not from the query, and it is still true.
            document = None
            refusal = str(error) or type(error).__name__
        if document is not None:
            run_status = await run_status_name(handle)

    # One clock for the verdict and for the evidence it names, so the two halves
    # of a starved sentence cannot be measured a moment apart.
    now = datetime.now(timezone.utc)
    running = [] if document is None else list(document.get("running") or [])
    return RoadmapDisposition(
        owner=str(location.owner.value),
        workflow_id=location.workflow_id,
        schedule_id=location.schedule_id,
        schedule_paused=location.schedule_paused,
        next_action_at=location.next_action_at,
        looked_for=list(location.looked_for),
        dispatch_paused=None if document is None else bool(document.get("paused")),
        running=running,
        held_by=[] if document is None else list(document.get("held_by") or []),
        parked=None
        if document is None
        else [
            ParkedFinding(
                spec_dir=str(entry.get("spec_dir", "")),
                check=str(entry.get("check", "")),
                detail=str(entry.get("detail", "")),
            )
            for entry in document.get("parked") or []
        ],
        ended_unlanded=_ended_unlanded(document, run_status),
        dials_note=None
        if document is None
        else dials_note(
            specs_root,
            location,
            epics=document.get("max_concurrent_epics"),
            nodes=document.get("max_concurrent_nodes"),
            read=[str(spec.get("spec_dir", "")) for spec in document.get("specs") or []],
        ),
        dispatch_unavailable=refusal,
        last_run_closed=ended_badly(run_status) or location.closed_as,
        schedule_state=str(
            location.schedule_state_at(
                now, working_on=work_in_hand(run_status, running)
            )
        ),
        seconds_since_last_start=location.seconds_since_last_start(now),
        skipped_overlap_count=location.skipped_overlap_count,
    )


async def _running_epics(client: Any) -> list[EpicView]:
    """Every open `epic-*` workflow, queried for its story table.

    Listing rather than asking the roadmap for its children (the plan's route
    choice): it is the only reading that still works when the roadmap is paused
    with an epic in flight, which is precisely the floor an operator most wants
    to see. The visibility filter is the roadmap's own capacity query, so the
    narrowing happens on the server and a closed epic never reaches the report.
    """
    listed: list[tuple[str, str]] = []
    async for execution in client.list_workflows(
        f'ExecutionStatus = "{_OPEN_EPIC_STATUS}"'
    ):
        workflow_id = str(execution.id)
        if workflow_id.startswith(EPIC_ID_PREFIX):
            listed.append((workflow_id, _execution_status(execution)))

    views: list[EpicView] = []
    for workflow_id, execution_status in sorted(listed):
        document: Mapping[str, Any] = {}
        refusal: str | None = None
        try:
            document = await client.get_workflow_handle(workflow_id).query("epic_status")
        except TRANSPORT_FAILED as error:
            if not workflow_task_is_failing(error):
                # An epic that closed between the listing and the query is not an
                # error; it is simply no longer part of the answer.
                continue
            refusal = WEDGED
        except QUERY_REFUSED as error:
            # Not that event. The server reached this epic and it is still open
            # — it came back from a filter that asks for running executions —
            # so dropping it would under-report the floor by exactly the epic
            # something is wrong with. It is listed without a table instead,
            # carrying the reason it has none.
            refusal = str(error) or type(error).__name__
        views.append(
            EpicView(
                workflow_id=workflow_id,
                epic_id=workflow_id[len(EPIC_ID_PREFIX) :],
                epic_state=str(document.get("epic_state", "")),
                execution_status=execution_status,
                nodes=dict(document.get("nodes") or {}),
                refusal=refusal,
                document={
                    key: value
                    for key, value in document.items()
                    if key not in ("epic_state", "nodes")
                },
            )
        )
    return views


def _execution_status(execution: Any) -> str:
    """The listing's own execution status, or the status that was filtered for."""
    status = getattr(execution, "status", None)
    name = getattr(status, "name", None)
    return str(name) if name else _OPEN_EPIC_STATUS.upper()


# --- pace ---------------------------------------------------------------------


def _pace(epics: Sequence[EpicView]) -> list[EpicPace]:
    """Measured verification times per running epic, plus what is still open.

    An epic that refused its query is skipped rather than counted: its story
    totals would both be zero, and "0 of 0 stories remaining" is a measurement
    the operator would have no way to distinguish from a finished epic.
    """
    measurable = [epic for epic in epics if epic.refusal is None]
    if not measurable:
        return []
    conn = open_store_readonly(verification_store_path())
    try:
        return [_epic_pace(conn, epic) for epic in measurable]
    finally:
        if conn is not None:
            conn.close()


def _epic_pace(conn: sqlite3.Connection | None, epic: EpicView) -> EpicPace:
    timings = [] if conn is None else attempt_timings(conn, epic.epic_id)
    measured = [_seconds_between(t.started_at, t.finished_at) for t in timings]
    return EpicPace(
        epic_id=epic.epic_id,
        attempts=[
            AttemptPace(
                node_id=timing.node_id,
                attempt=timing.attempt,
                verdict=timing.verdict,
                seconds=seconds,
                verification_seconds=seconds,
            )
            for timing, seconds in zip(timings, measured)
        ],
        stories_total=len(epic.nodes),
        stories_remaining=sum(
            1
            for node in epic.nodes.values()
            if str(node.get("state")) not in _TERMINAL_NODE_STATES
        ),
        attempts_read=conn is not None,
    )


def open_store_readonly(path: str | Path) -> sqlite3.Connection | None:
    """The evidence store, read-only, or `None` when there is nothing to read.

    Both halves are FR-002. The existence check is what stops a report from
    creating the store (and its parent directory) as a side effect of asking
    about it, and `connect_readonly` is what makes "not opened for write" a
    property of the connection rather than of this module's manners.

    One thing `mode=ro` does *not* prevent, said plainly rather than left to be
    discovered: reading a WAL-mode database materialises its `-wal`/`-shm`
    sidecars if they are absent, because that is how SQLite arranges shared
    access. No directory is created, no row is touched, and the connection still
    refuses every write — but it is a file appearing beside a store that already
    existed, so it is written down here rather than claimed away.
    """
    location = Path(path)
    if not location.exists():
        return None
    try:
        return connect_readonly(location)
    except sqlite3.Error:
        return None


def _seconds_between(started_at: str, finished_at: str) -> int | None:
    """Whole seconds between two stamps, or None if either will not parse."""
    try:
        started = datetime.fromisoformat(started_at)
        finished = datetime.fromisoformat(finished_at)
    except (TypeError, ValueError):
        return None
    return int((finished - started).total_seconds())


def _duration(seconds: int | None) -> str:
    """`45s`, `12m30s`, `2h10m30s` — a wall-time, never an instant."""
    if seconds is None:
        return "unknown"
    if seconds < 0:
        return "unknown"
    hours, rest = divmod(seconds, 3600)
    minutes, remainder = divmod(rest, 60)
    if hours:
        return f"{hours}h{minutes:02d}m{remainder:02d}s"
    if minutes:
        return f"{minutes}m{remainder:02d}s"
    return f"{remainder}s"


# --- the human view -----------------------------------------------------------


def render_floor(floor: FloorStatus) -> str:
    """Five sections, in the order the morning question is asked.

    Section headers are unindented and everything else is indented, which is
    what lets the report be skimmed — and what lets a test assert the order
    without matching prose.
    """
    lines: list[str] = []
    for note in floor.notes:
        lines.append(f"note: {note}")
    if floor.notes:
        lines.append("")

    lines += _section("roadmap", _roadmap_lines(floor))
    lines += _section("epics", _epic_lines(floor))
    lines += _section(
        f"queue (readiness: {floor.readiness_basis.detail})", _queue_lines(floor)
    )
    lines += _section("drafts", _draft_lines(floor))
    lines += _section("pace", _pace_lines(floor))
    return "\n".join(lines).rstrip("\n")


def _section(header: str, body: Iterable[str]) -> list[str]:
    return [header, *(f"  {line}" for line in body), ""]


def held_slots_lines(held_by: Sequence[str]) -> list[str]:
    """Why nothing was dispatched, when the reason is that no slot was free.

    One sentence for both verbs, and no line at all when no spec was waiting.
    """
    return [f"no free slot: held by {', '.join(held_by)}"] if held_by else []


def _roadmap_lines(floor: FloorStatus) -> list[str]:
    if floor.roadmap is None:
        return ["unavailable (see note)"]
    disposition = floor.roadmap
    lines: list[str] = []
    if disposition.schedule_id is not None:
        # Read, never re-derived: the verdict was decided on the location and
        # `_disposition` copied it here. This line and `roadmap.py`'s were the
        # same sentence written twice, which is why one could be fixed while the
        # other went on lying (FR-009).
        lines.append(
            render_schedule_line(
                disposition.schedule_id,
                disposition.schedule_state or RoadmapScheduleState.UNKNOWN.value,
                seconds_since_last_start=disposition.seconds_since_last_start,
                skipped_overlap_count=disposition.skipped_overlap_count,
                working_on=disposition.running,
            )
        )
    if disposition.owner == RoadmapOwner.RUN.value:
        lines.append("schedule: none found")
    if disposition.workflow_id is not None:
        lines.append(f"run: {disposition.workflow_id}")
    if disposition.next_action_at is not None:
        lines.append(f"next tick: {disposition.next_action_at}")
    if disposition.dispatch_paused is not None:
        if disposition.last_run_closed is not None:
            lines.append(f"last run: closed {disposition.last_run_closed}")
        lines.append(f"dispatch: {'paused' if disposition.dispatch_paused else 'running'}")
        if disposition.dials_note is not None:
            lines.append(disposition.dials_note)
        lines.append(f"running: {', '.join(disposition.running) or '-'}")
        lines.extend(held_slots_lines(disposition.held_by))
        lines.append(f"parked: {len(disposition.parked or [])}")
        for finding in disposition.parked or []:
            lines.append(f"  {finding.spec_dir} — check: {finding.check}")
            lines.append(f"    {finding.detail}")
    if disposition.dispatch_unavailable is not None:
        lines.append(f"dispatch: unavailable ({disposition.dispatch_unavailable})")
    if not lines:
        lines.append(f"none running (looked for {', then '.join(disposition.looked_for)})")
    return lines


def _epic_lines(floor: FloorStatus) -> list[str]:
    if floor.roadmap is None and not floor.epics:
        return ["unavailable (see note)"]
    if not floor.epics:
        return ["none running"]

    # The per-epic table is `build status`'s renderer, reused rather than
    # re-formatted, so the two verbs cannot drift into two shapes.
    from factory.cli.nouns.build import _landing_head as current_landing_head
    from factory.cli.nouns.build import render_status

    lines: list[str] = []
    for epic in floor.epics:
        if epic.refusal is not None:
            lines.append(f"{epic.epic_id}  unavailable ({epic.refusal})")
            continue
        document = {
            **epic.document,
            "epic_state": epic.epic_state,
            "nodes": epic.nodes,
        }
        lines.extend(
            render_status(
                epic.epic_id,
                document,
                epic.execution_status,
                landing_head=current_landing_head(document),
            ).splitlines()
        )
        if epic.only_holds_a_slot:
            lines.append(
                f"  its spec has landed and no story here is still being worked: if it "
                f"does not end by itself, `ergane build kill {epic.epic_id}` frees its "
                "slot; mark the spec `landed` first, or specs that depend on it may wait"
            )
    return lines


def _queue_lines(floor: FloorStatus) -> list[str]:
    if not floor.queue:
        return ["nothing is ready"]
    width = max(len(entry.spec_dir) for entry in floor.queue)
    state_width = max(len(entry.state) for entry in floor.queue)
    label = "" if floor.readiness_basis.observed else " [attestation only]"
    # The corpus says what is ready; only the run knows what it has set aside.
    roadmap = floor.roadmap
    parked = {finding.spec_dir for finding in (roadmap and roadmap.parked) or []}
    ended = set(roadmap.ended_unlanded) if roadmap else set()
    lines: list[str] = []
    for entry in floor.queue:
        base = f"{entry.spec_dir.ljust(width)}  {entry.state.ljust(state_width)}"
        if entry.blockers:
            lines.append(f"{base}  blocked by: {', '.join(entry.blockers)}{label}")
        elif not entry.dispatchable:
            lines.append(f"{base}  awaiting attestation")
        elif entry.spec_dir in parked:
            lines.append(f"{base}  parked by the roadmap")
        elif entry.spec_dir in ended:
            lines.append(f"{base}  epic ended without landing")
        else:
            lines.append(f"{base}  dispatchable")
    return lines


def _draft_lines(floor: FloorStatus) -> list[str]:
    if not floor.drafts:
        return ["none"]
    width = max(len(entry.spec_dir) for entry in floor.drafts)
    return [f"{entry.spec_dir.ljust(width)}  {entry.state}" for entry in floor.drafts]


def _pace_lines(floor: FloorStatus) -> list[str]:
    if not floor.pace:
        if floor.roadmap is None:
            return ["unavailable (see note)"]
        if floor.epics:
            return ["no running epic answered with a story table"]
        return ["no epic is running"]

    lines: list[str] = []
    for epic in floor.pace:
        lines.append(epic.epic_id)
        if not epic.attempts_read:
            lines.append("  attempts not read (see note)")
        elif not epic.attempts:
            lines.append(
                "  no attempt recorded for this epic yet "
                f"({store_reading(verification_store_path())})"
            )
        for attempt in epic.attempts:
            lines.append(
                f"  {attempt.node_id}  attempt {attempt.attempt}  "
                f"{attempt.verdict}  verified in {_duration(attempt.seconds)}"
            )
        lines.append(
            f"  {epic.stories_remaining} of {epic.stories_total} stories remaining"
        )
    lines.append(
        "verification time only (gates and judge); the builder's own run time is "
        "not recorded here"
    )
    return lines


# --- parser -------------------------------------------------------------------


def add_status_parser(subparsers: Any) -> None:
    parser = subparsers.add_parser(
        "status",
        help="what the whole floor is doing right now",
        description=(
            "The morning question in one screen: the roadmap's disposition, "
            "every running epic with its stories, the ready queue with its "
            "blockers, the drafts, and each epic's measured verification times. "
            "Reads only; writes, signals and creates nothing."
        ),
    )
    parser.add_argument(
        "specs_root",
        nargs="?",
        default=DEFAULT_SPECS_ROOT,
        help=f"the specs root to read (default: {DEFAULT_SPECS_ROOT})",
    )
    parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="print the whole floor as one document instead of the five sections",
    )
    parser.set_defaults(run=status_command)
