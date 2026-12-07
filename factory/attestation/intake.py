"""A landed story collects its own CI evidence (274-US3, D-088).

Intake asks the target's forge which runs tested a landed change, attaches each
run's verdict and the artifact files the packet's `intake` rules match, and
re-exports the story packet. Both reads go through the forge seam: what is
attached is what the forge reported, never something inferred here.
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from factory.attestation.archive import PacketError, export_packet
from factory.attestation.attachments import AttachmentInput, attach_attachment
from factory.attestation.journal import complete_packet, latest_launch, record_packet_intent
from factory.attestation.models import PacketRecord
from factory.mergequeue.forge import DeliveryRun, Forge, ForgeError, LandedChange
from factory.verify.models import IntakeRule, PacketPolicy

SUBMITTER = "ergane-intake"
VERDICT_MEMBER = "verdict.json"
SIDES = (("proposal", "branch"), ("landing", "merge_group"))
_HEX40 = re.compile(r"[0-9a-fA-F]{40}")
_UNSAFE_ID_CHARACTERS = re.compile(r"[^A-Za-z0-9._-]")


class IntakeUnfinished(Exception):
    """A run that tested the landing has not finished; ask again later."""


@dataclass(frozen=True)
class IntakeResult:
    """What one intake came to.

    `status` is `attached` or `refused`. A refusal names its cause in `reason`
    and attaches nothing. `attached` lists the delivery IDs delivered, `skipped`
    names each file left out and why, and `revision` is the packet the intake
    re-exported.
    """

    status: str = "refused"
    reason: str = ""
    attached: tuple[str, ...] = ()
    skipped: tuple[str, ...] = ()
    revision: str = ""


@dataclass(frozen=True)
class _Member:
    """One matched artifact, and the folder the forge wrote its files into."""

    run: DeliveryRun
    rule: IntakeRule
    artifact: str
    folder: Path


def _record(journal: Path, packet_id: str, target: str, epic_id: str, node_id: str,
            status: str, reason: str, error: str = "") -> None:
    """Write the intake's packet record under its own ID, as the native packet
    activities write theirs. A completed record is never rewritten."""
    record_packet_intent(journal, PacketRecord(packet_id, target, epic_id, node_id,
        f"{target}:{epic_id}/{node_id}", "merged", status, packet_id, reason, error=error or None))


def _rule_for(name: str, policy: PacketPolicy) -> IntakeRule | None:
    """The first rule whose `artifact` glob matches `name`, case-sensitively."""
    return next((rule for rule in policy.intake if fnmatch.fnmatchcase(name, rule.artifact)), None)


def _run_id(run: DeliveryRun) -> str:
    return f"{run.run_id}.{run.attempt}"


def _delivery_id(member: _Member, path: str) -> str:
    """Derived from the side, the run, the attempt and the member's path, so a
    repeat delivers the same ID and is a no-op."""
    raw = f"{member.run.side}-{member.run.run_id}-{member.run.attempt}-{path}"
    return _UNSAFE_ID_CHARACTERS.sub("_", raw)


def _claimed(run: DeliveryRun) -> str:
    """The first job's recorded conclusion, else the run's own."""
    return next((conclusion for _, conclusion in run.jobs if conclusion), run.conclusion)


def _verdict(run: DeliveryRun) -> bytes:
    document = {
        "attempt": run.attempt,
        "conclusion": run.conclusion,
        "head_revision": run.head_revision,
        "jobs": [{"conclusion": conclusion, "name": name} for name, conclusion in run.jobs],
        "run_id": run.run_id,
        "side": run.side,
        "workflow": run.workflow,
    }
    return json.dumps(document, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _committed_values(document: object):
    """Every `tested_sha` or `commit_sha` in a JSON document, in document order."""
    if isinstance(document, dict):
        for key, value in document.items():
            if key in {"tested_sha", "commit_sha"} and isinstance(value, str):
                yield value
            elif isinstance(value, (dict, list)):
                yield from _committed_values(value)
    elif isinstance(document, list):
        for item in document:
            yield from _committed_values(item)


def _tested_revision(files: list[Path], number: int, head: str) -> str:
    """The commit the forge tested on the proposal side.

    Read from the run's own JSON reports: the first `tested_sha` or
    `commit_sha` naming a commit other than the change's head. A run whose
    reports name none is recorded against the change's merge content, by its
    number and head.
    """
    for path in files:
        if path.suffix != ".json":
            continue
        try:
            values = _committed_values(json.loads(path.read_text(encoding="utf-8")))
            named = next((value for value in values if _HEX40.fullmatch(value) and value != head), "")
        except (OSError, ValueError, UnicodeDecodeError):
            continue
        if named:
            return named
    return f"proposal-{number}-merge@{head}"


def _safe_files(member: _Member, policy: PacketPolicy, skipped: list[str]) -> list[Path]:
    """Check downloaded files before reading either metadata or attachments."""
    if member.folder.is_symlink():
        skipped.append(f"{member.artifact}: link")
        return []
    folder = member.folder.resolve()
    kept: list[Path] = []
    for directory, subdirectories, names in os.walk(member.folder):
        subdirectories.sort()
        for name in subdirectories[:]:
            path = Path(directory) / name
            if path.is_symlink():
                skipped.append(f"{path.relative_to(member.folder).as_posix()}: link")
                subdirectories.remove(name)
        for name in sorted(names):
            path = Path(directory) / name
            relative = path.relative_to(member.folder).as_posix()
            if path.is_symlink():
                skipped.append(f"{relative}: link")
            elif not path.resolve().is_relative_to(folder):
                skipped.append(f"{relative}: resolves outside its download folder")
            elif not stat.S_ISREG(path.lstat().st_mode):
                skipped.append(f"{relative}: not a regular file")
            elif path.stat().st_size > policy.max_attachment_bytes:
                skipped.append(f"{relative}: larger than max_attachment_bytes")
            else:
                kept.append(path)
    return sorted(kept)


def _deliveries(
    subject: str, subject_revision: str, change: LandedChange, members: list[_Member],
    policy: PacketPolicy, forge_name: str, skipped: list[str],
) -> list[tuple[AttachmentInput, bytes]]:
    """Every attachment the intake will make, verdicts first on each run.

    Nothing is written here, so a refusal found while listing still attaches
    nothing.
    """
    deliveries: list[tuple[AttachmentInput, bytes]] = []
    for run in change.runs:
        own = [(member, _safe_files(member, policy, skipped)) for member in members if member.run == run]
        if run.side == "proposal":
            relationship = "branch"
            tested = _tested_revision([path for _, files in own for path in files],
                                     change.proposal, change.head_revision)
        else:
            relationship = "merge_group"
            tested = run.head_revision or change.landed_revision
        revisions = {
            "subject": subject, "subject_revision": subject_revision, "tested_revision": tested,
            "run_id": _run_id(run), "submitter": SUBMITTER, "claimed_status": _claimed(run),
            "relationship": relationship,
            "attempted_revision": change.head_revision, "landed_revision": change.landed_revision,
        }
        if "integration" in policy.categories or not policy.categories:
            verdict = _verdict(run)
            deliveries.append((AttachmentInput(
                **revisions, category="integration",
                delivery_id=f"{run.side}-{run.run_id}-{run.attempt}-{VERDICT_MEMBER}",
                producer=f"{forge_name}:{run.workflow}/verdict",
                content_digest=hashlib.sha256(verdict).hexdigest()), verdict))
        for member, files in own:
            for path in files:
                relative = path.relative_to(member.folder).as_posix()
                if not PurePosixPath(relative).match(member.rule.files):
                    continue
                content = path.read_bytes()
                deliveries.append((AttachmentInput(
                    **revisions, category=member.rule.category,
                    delivery_id=_delivery_id(member, relative),
                    producer=f"{forge_name}:{run.workflow}/{member.artifact}",
                    content_digest=hashlib.sha256(content).hexdigest()), content))
    return deliveries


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
    """Attach what tested the change that landed as `landed_revision`.

    Returns a refusal, with nothing attached, when the subject has no launch, a
    side has no run, a run did not succeed, a matched artifact has expired, or
    the forge could not answer. Raises `IntakeUnfinished` while any run has not
    finished.
    """
    journal = root / "attestation.db"
    subject = f"{target}:{epic_id}/{node_id}"

    def refused(reason: str) -> IntakeResult:
        """A refusal is recorded under the packet ID, so an operator's status
        read names the story that got nothing."""
        _record(journal, packet_id, target, epic_id, node_id, "failed", reason, reason)
        return IntakeResult("refused", reason)

    launch = latest_launch(journal, target, epic_id, node_id)
    if launch is None:
        return refused(f"unknown subject: {subject}")
    try:
        change = forge.landed_change_runs(landed_revision)
    except ForgeError as error:
        return refused(f"the forge could not report the runs of {landed_revision}: {error}")

    unfinished = [f"{run.side} run {run.run_id} is {run.status or 'unnamed'}"
                  for run in change.runs if run.status != "completed"]
    if unfinished:
        reason = "; ".join(unfinished)
        _record(journal, packet_id, target, epic_id, node_id, "pending", reason)
        raise IntakeUnfinished(reason)
    missing = [f"no {side}-side run tested {landed_revision}" for side, _ in SIDES
               if not any(run.side == side for run in change.runs)]
    if missing:
        return refused("; ".join(missing))
    if not change.head_revision:
        return refused(f"the change that landed as {landed_revision} reports no head revision")
    failed = [f"{run.side} run {run.run_id} concluded {run.conclusion or 'nothing'}"
              for run in change.runs if run.conclusion != "success"]
    expired = [f"{run.side} run {run.run_id}: artifact {artifact.name} has expired"
               for run in change.runs for artifact in run.artifacts
               if artifact.expired and _rule_for(artifact.name, policy) is not None]
    if failed or expired:
        return refused("; ".join((*failed, *expired)))
    _record(journal, packet_id, target, epic_id, node_id, "pending", "intake in progress")

    work = root / "attestation" / "intake-work"
    work.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="intake-", dir=work) as directory:
        try:
            members = _download(forge, change, policy, Path(directory))
        except ForgeError as error:
            return refused(f"the forge could not hand over a matched artifact: {error}")
        skipped: list[str] = []
        deliveries = _deliveries(subject, launch.spec_revision, change, members, policy, forge_name, skipped)

    total = sum(len(content) for _, content in deliveries)
    if total > policy.max_total_attachment_bytes:
        return refused(f"the matched files take {total} bytes, larger than max_total_attachment_bytes")
    for attachment, content in deliveries:
        attach_attachment(journal, attachment, content, policy=policy)
    try:
        exported = export_packet(root, subject)
    except PacketError as error:
        _record(journal, packet_id, target, epic_id, node_id, "failed", "packet export failed", str(error))
        raise
    complete_packet(journal, packet_id, revision=exported.revision,
        archive_path=exported.archive.relative_to(root).as_posix())
    return IntakeResult("attached", "", tuple(item.delivery_id for item, _ in deliveries),
        tuple(skipped), exported.revision)


def _download(forge: Forge, change: LandedChange, policy: PacketPolicy, folder: Path) -> list[_Member]:
    """Download every artifact some rule matches, and no other.

    Each artifact lands in a folder of its own, so a member's path is relative
    to the artifact that holds it.
    """
    members: list[_Member] = []
    for run in change.runs:
        for artifact in run.artifacts:
            rule = _rule_for(artifact.name, policy)
            if rule is None:
                continue
            member = _Member(run, rule, artifact.name, folder / str(len(members)))
            forge.download_run_artifact(run.run_id, artifact.name, member.folder)
            members.append(member)
    return members
