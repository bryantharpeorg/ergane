"""Intake after landing: a landed story collects its own CI evidence (274 US3).

The forge is asked which runs tested the change that landed as one revision, and
what each run kept. Nothing here reads a verdict into anything: runs that did
not all succeed are refused rather than attached, and a refusal is data. Every
call goes through the forge seam, so this module names no forge.
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from factory.attestation.archive import export_packet
from factory.attestation.attachments import attach_attachment
from factory.attestation.journal import complete_packet, latest_launch, record_packet_intent
from factory.attestation.models import PacketRecord
from factory.mergequeue.forge import DeliveryRun, Forge, ForgeError, LandedChange
from factory.verify.models import IntakeRule, PacketPolicy

#: Where intake's downloads live: under the evidence root, never the default
#: temp folder, and gone when the call returns.
WORK_FOLDER = Path("attestation") / "intake-work"
SUBMITTER = "ergane-intake"
SIDES = ("proposal", "landing")
_HEX40 = re.compile(r"[0-9a-f]{40}")


class IntakeUnfinished(Exception):
    """A chosen run has not finished, so intake can neither attach nor refuse yet.

    This is the one outcome that is neither a delivery nor a verdict on the
    story; the caller may try again.
    """

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.reason = message


@dataclass(frozen=True)
class IntakeResult:
    """What one intake did: `attached` or `refused`.

    `reason` says why a story was refused. `attached` counts its deliveries.
    `skipped` names each file intake would not read, as `"<side>: <member> <cause>"`.
    `revision` is the packet revision the deliveries were re-exported under.
    """

    status: str = ""
    reason: str = ""
    attached: int = 0
    skipped: tuple[str, ...] = ()
    revision: str = ""


def collect_landed_evidence(
    root: Path,
    policy: PacketPolicy,
    forge: Forge,
    *,
    target: str,
    epic_id: str,
    node_id: str,
    landed_revision: str,
    packet_id: str,
    forge_name: str,
) -> IntakeResult:
    """Attach the CI evidence of the change the forge says landed as `landed_revision`.

    Attaches nothing and raises `IntakeUnfinished` while a chosen run has not
    finished. Attaches nothing and refuses when the forge cannot report the
    change, when a side has no run, when a run did not succeed, or when an
    artifact a rule matches has expired. Otherwise
    it attaches each run's verdict as `integration` and the files of matched
    artifacts under each rule's category, then re-exports the packet and records
    it under `packet_id`.
    """
    subject = f"{target}:{epic_id}/{node_id}"
    launch = latest_launch(root / "attestation.db", target, epic_id, node_id)
    if launch is None:
        return _refused(f"no launch is recorded for subject {subject}")
    try:
        change = forge.landed_change_runs(landed_revision)
    except ForgeError as error:
        # The forge cannot say what tested this revision: a refusal for this
        # story, not a failure of the run that asked.
        return _refused(f"the forge cannot report the change landed as {landed_revision}: {error}")

    unfinished = [f"{run.side} run {run.run_id} of {run.workflow} is {run.status or 'starting'}"
                  for run in change.runs if run.status != "completed"]
    if unfinished:
        raise IntakeUnfinished("; ".join(unfinished))
    reason = _refusal_for(change, policy)
    if reason is not None:
        return _refused(reason)

    work_root = root / WORK_FOLDER
    work_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="intake-", dir=work_root))
    skipped: list[str] = []
    deliveries = 0
    try:
        for run in change.runs:
            deliveries += _take_run(root, policy, forge, folder, _Story(subject, launch.spec_revision, change,
                                                                        run, forge_name), skipped)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    revision = _re_export(root, subject, packet_id, target, epic_id, node_id)
    return IntakeResult("attached", "", deliveries, tuple(sorted(skipped)), revision)


def _refused(reason: str) -> IntakeResult:
    return IntakeResult("refused", reason)


# --- deciding, before anything is downloaded -----------------------------------


def _refusal_for(change: LandedChange, policy: PacketPolicy) -> str | None:
    """Why the change cannot be attached, or `None` when it can be."""
    sides = [side for side in SIDES if any(run.side == side for run in change.runs)]
    if len(sides) < len(SIDES):
        absent = [side for side in SIDES if side not in sides]
        return f"no run tested the change on its {', '.join(absent)} side"
    for run in change.runs:
        if run.conclusion != "success":
            return (f"{run.side} run {run.run_id} of {run.workflow} concluded "
                    f"{run.conclusion or 'nothing'}, not success")
    expired = [f"{artifact.name} of {run.side} run {run.run_id}"
               for run in change.runs for artifact in run.artifacts
               if artifact.expired and _rule_for(policy, artifact.name) is not None]
    if expired:
        return "the forge no longer keeps a matched artifact: " + ", ".join(expired)
    return None


def _rule_for(policy: PacketPolicy, name: str) -> IntakeRule | None:
    """The first rule whose `artifact` glob names `name`, or `None`."""
    return next((rule for rule in policy.intake if fnmatch.fnmatchcase(name, rule.artifact)), None)


# --- one run ------------------------------------------------------------------


@dataclass(frozen=True)
class _Story:
    """Everything a run's deliveries are identified by."""

    subject: str
    spec_revision: str
    change: LandedChange
    run: DeliveryRun
    forge_name: str


def _take_run(root: Path, policy: PacketPolicy, forge: Forge, folder: Path, story: _Story,
             skipped: list[str]) -> int:
    """Take the verdict and the matched files of one run. Returns its deliveries."""
    run, change = story.run, story.change
    download = folder / f"{run.side}-{run.run_id}-{run.attempt}"
    members: list[tuple[IntakeRule, Path, Path]] = []
    readable: list[Path] = []
    for artifact in run.artifacts:
        rule = _rule_for(policy, artifact.name)
        if rule is None:
            continue  # a file no rule asked for is never downloaded
        place = download / artifact.name
        forge.download_run_artifact(run.run_id, artifact.name, place)
        files = _regular_files(place, skipped, run.side, artifact.name, policy.max_attachment_bytes)
        readable += files
        members += [(rule, path, place) for path in files
                    if _matches(path.relative_to(place).as_posix(), rule.files)]
    tested = _tested_revision(readable, run, change)

    deliveries = 0
    if not policy.categories or "integration" in policy.categories:
        _attach(root, policy, story, "verdict", "integration", run.conclusion, _verdict(run), tested)
        deliveries += 1
    for rule, path, place in members:
        relative = path.relative_to(download).as_posix()
        _attach(root, policy, story, relative, rule.category, _claimed(run, path.name), path.read_bytes(), tested,
                artifact=place.name)
        deliveries += 1
    return deliveries


def _verdict(run: DeliveryRun) -> bytes:
    document = {"workflow": run.workflow, "side": run.side, "run_id": run.run_id, "attempt": run.attempt,
                "head_revision": run.head_revision, "conclusion": run.conclusion, "jobs": [list(job) for job in run.jobs]}
    return json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def _regular_files(folder: Path, skipped: list[str], side: str, artifact: str, limit: int) -> list[Path]:
    """Every file under `folder` intake will read, sorted, in a walk that does
    not follow a linked folder. The rest is skipped and reported under the
    artifact that holds it."""
    readable: list[Path] = []
    for directory, linked, names in os.walk(folder, followlinks=False):
        for name in sorted(linked + names):
            path = Path(directory) / name
            member = path.relative_to(folder).as_posix()
            cause = _unreadable(path, folder, limit)
            if cause is None:
                readable.append(path)
            else:
                skipped.append(f"{side}: {artifact}/{member} {cause}")
    return readable


def _unreadable(path: Path, folder: Path, limit: int) -> str | None:
    """Why intake will not read `path`, or `None`. A linked folder is reported
    and never followed."""
    if path.is_symlink():
        return "is a link"
    if not path.is_file():
        return "is not a regular file"
    if not path.resolve().is_relative_to(folder.resolve()):
        return "resolves outside its download folder"
    if path.stat().st_size > limit:
        return "is larger than the limit max_attachment_bytes"
    return None


def _matches(member: str, pattern: str) -> bool:
    return PurePosixPath(member).match(pattern)


def _claimed(run: DeliveryRun, name: str) -> str:
    """The conclusion of the job a file is named for, else the run's own."""
    stem = PurePosixPath(name).stem
    conclusion = next((conclusion for job, conclusion in run.jobs if conclusion and job == stem), "")
    return conclusion or run.conclusion


def _tested_revision(paths: list[Path], run: DeliveryRun, change: LandedChange) -> str:
    """The revision this run says it tested.

    A proposal-side run names it in the JSON files intake can read, as the
    first 40-hex `tested_sha` or `commit_sha` that is not the change's head.
    A run that names none, and a landing-side run, is read off the run itself.
    """
    if run.side == "landing":
        return run.head_revision
    for path in sorted(paths):
        if path.suffix != ".json":
            continue
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, ValueError):
            continue
        revision = next((value for value in _strings(document)
                         if isinstance(value, str) and _HEX40.fullmatch(value) and value != run.head_revision), None)
        if revision is not None:
            return revision
    return f"proposal-{change.proposal}-merge@{run.head_revision}"


def _strings(value: object) -> list[object]:
    """Every value named `tested_sha` or `commit_sha` in a JSON document, at any
    depth, in document order; within one mapping, `tested_sha` comes first."""
    if isinstance(value, dict):
        named = [value[key] for key in ("tested_sha", "commit_sha") if key in value]
        return named + [_leaf for item in value.values() for _leaf in _strings(item)]
    if isinstance(value, list):
        return [_leaf for item in value for _leaf in _strings(item)]
    return []


def _attach(root: Path, policy: PacketPolicy, story: _Story, member: str, category: str, claimed: str,
            content: bytes, tested: str, *, artifact: str = "verdict") -> None:
    """Deliver one file. The same side, run, attempt and member always make the
    same delivery ID with the same facts, so a repeat changes nothing."""
    run, change = story.run, story.change
    landing = run.side == "landing"
    attach_attachment(root / "attestation.db", {
        "subject": story.subject,
        "subject_revision": story.spec_revision,
        "tested_revision": tested,
        "attempted_revision": change.head_revision if landing else run.head_revision,
        "landed_revision": change.landed_revision,
        "run_id": f"{run.run_id}.{run.attempt}",
        "delivery_id": re.sub(r"[^A-Za-z0-9._-]", "_", f"{run.side}-{run.run_id}-{run.attempt}-{member}"),
        "producer": f"{story.forge_name}:{run.workflow}/{artifact}",
        "submitter": SUBMITTER,
        "claimed_status": claimed,
        "content_digest": hashlib.sha256(content).hexdigest(),
        "category": category,
        "relationship": "merge_group" if landing else "branch",
    }, content, policy=policy)


# --- publishing ---------------------------------------------------------------


def _re_export(root: Path, subject: str, packet_id: str, target: str, epic_id: str, node_id: str) -> str:
    """Export the packet the deliveries made a successor, and record it."""
    result = export_packet(root, subject)
    record_packet_intent(root / "attestation.db", PacketRecord(
        packet_id, target, epic_id, node_id, subject, "merged", "pending", packet_id, "CI evidence intake"))
    complete_packet(root / "attestation.db", packet_id, revision=result.revision,
                    archive_path=result.archive.relative_to(root).as_posix())
    return result.revision
