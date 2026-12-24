"""Build and export one landed spec's rollup from retained evidence.

The input is assembled from three places the factory already writes: the
journal's launches (grouped into one execution per epic run), the story packet
folders, and the landing history of the target's landing branch. Nothing here
fetches, and nothing is written outside `<root>/attestation/packets/`.
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import sqlite3
import tempfile
from contextlib import closing
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Mapping

from factory.attestation.archive import (
    PacketError,
    SpecExportResult,
    _safe_component,
    _safe_target,
    export_spec_rollup,
    packet_chain_head,
    read_manifest,
)
from factory.attestation.journal import _launch_from_row, connect_readonly, read_usage_observations
from factory.attestation.models import LaunchRecord
from factory.attestation.rollup import (
    EpicExecution,
    SpecRollup,
    StoryRevision,
    UsageRecord,
    resolve_spec_rollup,
)
from factory.attestation.usage import METRICS, UsageObservation
from factory.workgraph.landed import fingerprint, landed_facts
from factory.workgraph.worktree import landing_branch

_ABSENT = "absent"


@dataclass(frozen=True)
class SpecRollupInput:
    """The executions a spec's rollup selects from, and which revision it rolls up."""

    target: str
    executions: tuple[EpicExecution, ...]
    selections: Mapping[str, str]
    spec_revision: str
    spec_fingerprint: str
    execution_id: str


@dataclass(frozen=True)
class SpecRollupOutput:
    """One spec's rollup: what was selected, and the archive holding it.

    Both come from one reading of the evidence, so the selection describes
    exactly the archive beside it.
    """

    rollup: SpecRollup
    export: SpecExportResult


def _spec_folder(root: Path, target: str, spec_dir: str) -> Path:
    """`<root>/attestation/packets/<safe target>/<spec>`. An unsafe name is refused."""
    return (
        root / "attestation" / "packets"
        / _safe_component(_safe_target(target), "target")
        / _safe_component(spec_dir, "epic")
    )


def _same_directory(left: str, right: str) -> bool:
    """Whether two recorded targets name one directory, however each was spelled."""
    try:
        return left.startswith("/") and Path(left).resolve() == Path(right).resolve()
    except OSError:
        return False


def _recorded_launches(journal: Path, target: str, spec_dir: str) -> tuple[LaunchRecord, ...]:
    """The spec's launches for `target`, in journal row order.

    `launch_ordinal` restarts in every epic run, so it cannot say which of two
    launches the journal recorded last; the row can.
    """
    try:
        with closing(connect_readonly(journal)) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                "SELECT * FROM launches WHERE epic_id = ? ORDER BY rowid", (spec_dir,)
            ).fetchall()
    except FileNotFoundError:
        return ()
    # A launch belongs to the spec when it was recorded under the target as
    # given, or under a spelling of the same directory.
    return tuple(
        _launch_from_row(row)
        for row in rows
        if row["target"] == target or _same_directory(row["target"], target)
    )


def _story_packets(story: StoryRevision, folder: Path) -> list[StoryRevision]:
    """One revision for every packet in the story's folder, in name order."""
    revisions = []
    for path in sorted(folder.joinpath(story.node_id).glob("*.zip")):
        content = path.read_bytes()
        revision = str(read_manifest(path).get("content_revision"))
        revisions.append(replace(
            story, revision_id=revision, packet_id=path.name, packet_revision=revision,
            packet_digest=hashlib.sha256(content).hexdigest(), packet_bytes=content, packet_status="included",
        ))
    return revisions


def _usage_records(journal: Path, launches: tuple[LaunchRecord, ...]) -> dict[str, list[UsageRecord]]:
    """Usage observations by epic run, each under the launch that owns its invocation.

    A launch owns one observation for every request it made, so all of them are
    listed: the rollup's totals are their sum.
    """
    observations: dict[str, list[UsageObservation]] = {}
    for item in read_usage_observations(journal):
        observations.setdefault(item.invocation_id, []).append(item)
    records: dict[str, list[UsageRecord]] = {}
    for launch in launches:
        for item in observations.get(launch.invocation_id, ()):
            metrics = {metric: getattr(item, metric) for metric in METRICS}
            records.setdefault(launch.epic_run_id, []).append(UsageRecord(
                invocation_id=launch.invocation_id,
                source_id=item.source_id,
                source=item.source,
                builder_or_judge=launch.phase,
                metrics=metrics,
                metrics_complete=all(value is not None for value in metrics.values()),
            ))
    return records


def build_spec_rollup_input(
    root: Path, target_repo: str, spec_dir: str, *, target: str | None = None
) -> SpecRollupInput:
    """Assemble one execution per epic run, each landed story under its latest launch, and usage."""
    root = Path(root)
    journal = root / "attestation.db"
    label = target or str(Path(target_repo).resolve())
    launches = _recorded_launches(journal, label, spec_dir)
    if not launches:
        raise PacketError(f"no launches recorded for {label}:{spec_dir} in {journal}")

    # One execution per epic run. A run is known by the spec revision of the
    # launch the journal recorded last in it, and the rolled-up revision is the
    # one of the run holding the launch recorded last of all.
    identity_of: dict[str, tuple[str, str]] = {}
    for launch in launches:
        identity_of[launch.epic_run_id] = (launch.spec_revision, launch.spec_fingerprint)
    latest_run = launches[-1].epic_run_id
    spec_revision, spec_fingerprint = identity_of[latest_run]

    folder = _spec_folder(root, label, spec_dir)
    stories: dict[str, list[StoryRevision]] = {run: [] for run in identity_of}
    latest_launch_of = {launch.node_id: launch for launch in launches}
    facts = landed_facts(target_repo, spec_dir, default_branch=landing_branch(Path(target_repo)), fetch=False)
    for fact in facts.values():
        node = fact.story_key.lower()
        # A story sits under the execution of its latest launch, or under the
        # chosen execution when it has none.
        run = latest_launch_of[node].epic_run_id if node in latest_launch_of else latest_run
        story = StoryRevision(
            node_id=node,
            revision_id=fact.commit,
            content_fingerprint=fingerprint(target_repo, fact.commit, spec_dir, fact.story_key).digest or _ABSENT,
            provenance=str(fact.kind),
            execution_id=run,
            packet_status="missing",
        )
        stories[run].extend(_story_packets(story, folder) or [story])
        if identity_of[run] != identity_of[latest_run]:
            # The execution is of another spec revision, so the rollup excludes
            # it along with the story's packets, which cannot nest in this one.
            # The chosen execution then names the story missing: a landed story
            # absent from the rollup is a gap the rollup reports, never one it
            # hides behind a complete answer.
            stories[latest_run].append(replace(story, execution_id=latest_run))

    usage_of = _usage_records(journal, launches)
    executions = tuple(
        EpicExecution(
            execution_id=run,
            target=label,
            spec_name=spec_dir,
            spec_revision=identity_of[run][0],
            spec_fingerprint=identity_of[run][1],
            stories=tuple(stories[run]),
            usage=tuple(usage_of.get(run, ())),
        )
        for run in identity_of
    )
    # The chain head is the selected revision of every story with packets in
    # an execution the rollup includes; its other packets are predecessors.
    selected: dict[str, str] = {}
    for run in stories:
        if identity_of[run] != identity_of[latest_run]:
            continue
        for story in stories[run]:
            head = packet_chain_head(folder / story.node_id)
            if head is not None and any(
                other.packet_status == "included" and other.packet_revision == head
                for other in stories[run] if other.node_id == story.node_id
            ):
                selected[story.node_id] = head
    return SpecRollupInput(label, executions, selected, spec_revision, spec_fingerprint, latest_run)


def roll_up_spec(
    root: Path, target_repo: str, spec_dir: str, *, target: str | None = None
) -> SpecRollupOutput:
    """Resolve the spec's input and export it under its `_spec` folder.

    The archive is named by the digest of its bytes. When a file of that name
    is already there it holds the same bytes, so nothing new is written.
    """
    source = build_spec_rollup_input(root, target_repo, spec_dir, target=target)
    resolved = resolve_spec_rollup(
        target=source.target,
        spec_name=spec_dir,
        spec_revision=source.spec_revision,
        spec_fingerprint=source.spec_fingerprint,
        executions=source.executions,
        selections=source.selections,
    )
    destination = _spec_folder(Path(root), source.target, spec_dir) / "_spec"
    destination.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(destination, 0o700)
    # A private folder inside `_spec`, never the system's temporary folder, so
    # an interrupted export leaves nothing beside the archives.
    work = Path(tempfile.mkdtemp(prefix=".rollup-", dir=destination))
    try:
        exported = export_spec_rollup(resolved, output=work / "rollup.zip")
        # The archive is named by the digest of its bytes, so that digest is its revision.
        digest = hashlib.sha256((work / "rollup.zip").read_bytes()).hexdigest()
        archive = destination / f"{digest}.zip"
        if archive.exists():
            work.joinpath("rollup.zip").unlink()
        else:
            os.replace(work / "rollup.zip", archive)
    finally:
        with contextlib.suppress(OSError):
            work.rmdir()
    return SpecRollupOutput(resolved, exported._replace(archive=archive, revision=digest))
