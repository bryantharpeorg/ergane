"""Collect retained CI evidence for a landed story through its forge."""

from __future__ import annotations

import fnmatch
import hashlib
import json
import re
import shutil
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath

from factory.attestation.archive import PacketError, export_packet
from factory.attestation.attachments import AttachmentInput, attach_attachment
from factory.attestation.journal import complete_packet, latest_launch, record_packet_intent
from factory.attestation.models import PacketRecord
from factory.mergequeue.forge import Forge, ForgeError
from factory.verify.models import IntakeRule, PacketPolicy


@dataclass(frozen=True)
class IntakeResult:
    status: str = "refused"
    reason: str = ""
    attached: tuple[str, ...] = ()
    skipped: tuple[str, ...] = ()
    revision: str = ""


class IntakeUnfinished(Exception):
    """A chosen run has not reached its terminal status yet."""


def _rule(policy: PacketPolicy, name: str) -> IntakeRule | None:
    return next((rule for rule in policy.intake if fnmatch.fnmatchcase(name, rule.artifact)), None)


def promised_evidence(policy: PacketPolicy) -> tuple[tuple[str, str], ...]:
    """The (category, relationship) pairs every successful intake attaches: one run verdict per side."""
    if not policy.intake or "integration" not in policy.categories:
        return ()
    return ("integration", "branch"), ("integration", "merge_group")


def _document(content: bytes) -> object:
    try:
        return json.loads(content)
    except (ValueError, UnicodeError):
        return None


def _tested_revision(document: object, head: str) -> str | None:
    if isinstance(document, dict):
        for key in ("tested_sha", "commit_sha"):
            value = document.get(key)
            if isinstance(value, str) and re.fullmatch(r"[0-9a-fA-F]{40}", value) and value.lower() != head.lower():
                return value
        children = document.values()
    elif isinstance(document, list):
        children = document
    else:
        return None
    return next((revision for child in children if (revision := _tested_revision(child, head))), None)


def collect_landed_evidence(
    root: Path, policy: PacketPolicy, forge: Forge, *, target: str, epic_id: str,
    node_id: str, landed_revision: str, packet_id: str, forge_name: str,
) -> IntakeResult:
    root = Path(root)
    journal = root / "attestation.db"
    subject = f"{target}:{epic_id}/{node_id}"
    launch = latest_launch(journal, target, epic_id, node_id)
    if launch is None:
        return IntakeResult(reason=f"unknown subject: {subject}")
    change = forge.landed_change_runs(landed_revision)
    for run in change.runs:
        if run.status != "completed":
            raise IntakeUnfinished(f"{run.side} run {run.run_id} is {run.status or 'unfinished'}")
    for side in ("proposal", "landing"):
        if not any(run.side == side for run in change.runs):
            return IntakeResult(reason=f"{side} side has no run")
    for run in change.runs:
        if run.conclusion != "success":
            return IntakeResult(reason=f"{run.side} run {run.run_id} did not succeed: {run.conclusion}")
        for artifact in run.artifacts:
            if artifact.expired and _rule(policy, artifact.name) is not None:
                return IntakeResult(reason=f"{run.side} run {run.run_id} artifact {artifact.name} expired")

    work_root = root / "attestation" / "intake-work"
    work_root.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(dir=work_root))
    attached: list[str] = []
    skipped: list[str] = []
    try:
        # Download and inspect before delivering anything. Run metadata is common
        # to its verdict and all members, including a tested revision in JSON.
        deliveries = []
        for index, run in enumerate(change.runs):
            members = []
            tested = None
            for ordinal, artifact in enumerate(run.artifacts):
                rule = _rule(policy, artifact.name)
                if rule is None:
                    continue
                destination = folder / str(index) / str(ordinal)
                destination.mkdir(parents=True)
                forge.download_run_artifact(run.run_id, artifact.name, destination)
                for path in sorted(destination.rglob("*")):
                    relative = path.relative_to(destination).as_posix()
                    label = f"{run.side}/{run.run_id}/{artifact.name}/{relative}"
                    reason = ""
                    if path.is_symlink():
                        reason = "link"
                    elif not path.resolve().is_relative_to(destination.resolve()):
                        reason = "outside download folder"
                    elif not path.is_file():
                        continue
                    elif path.stat().st_size > policy.max_attachment_bytes:
                        reason = "larger than max_attachment_bytes"
                    if reason:
                        skipped.append(f"{label}: {reason}")
                        continue
                    content = path.read_bytes()
                    document = _document(content) if path.suffix == ".json" else None
                    if run.side == "proposal" and tested is None:
                        tested = _tested_revision(document, change.head_revision)
                    if PurePosixPath(relative).match(rule.files):
                        job = document.get("job", document.get("job_name", "")) if isinstance(document, dict) else ""
                        conclusion = dict(run.jobs).get(str(job)) or dict(run.jobs).get(
                            artifact.name.removeprefix("attestation-")
                        ) or run.conclusion
                        members.append((f"{artifact.name}/{relative}", artifact.name, rule.category, content, conclusion))
            if run.side == "proposal":
                tested = tested or f"proposal-{change.proposal}-merge@{change.head_revision}"
            else:
                tested = run.head_revision
            if not policy.categories or "integration" in policy.categories:
                verdict = {key: value for key, value in asdict(run).items() if key != "artifacts"}
                content = json.dumps(verdict, sort_keys=True, separators=(",", ":")).encode()
                members.insert(0, ("verdict.json", "verdict", "integration", content, run.conclusion))
            for relative, artifact_name, category, content, conclusion in members:
                delivery_id = re.sub(r"[^A-Za-z0-9._-]", "_", f"{run.side}-{run.run_id}-{run.attempt}-{relative}")
                deliveries.append((AttachmentInput(
                    subject=subject, subject_revision=launch.spec_revision, tested_revision=tested,
                    run_id=f"{run.run_id}.{run.attempt}", delivery_id=delivery_id,
                    producer=f"{forge_name}:{run.workflow}/{artifact_name}", submitter="ergane-intake",
                    claimed_status=conclusion, content_digest=hashlib.sha256(content).hexdigest(),
                    category=category, relationship="branch" if run.side == "proposal" else "merge_group",
                    attempted_revision=change.head_revision, landed_revision=landed_revision,
                ), content))
        for metadata, content in deliveries:
            attach_attachment(journal, metadata, content, policy=policy)
            attached.append(metadata.delivery_id)
        result = export_packet(root, subject)
        record_packet_intent(journal, PacketRecord(
            packet_id, target, epic_id, node_id, subject, "merged", "pending", packet_id, "landed CI evidence",
        ))
        complete_packet(journal, packet_id, revision=result.revision,
                        archive_path=result.archive.relative_to(root).as_posix())
        return IntakeResult("attached", "", tuple(attached), tuple(skipped), result.revision)
    except (ForgeError, PacketError, OSError, ValueError) as error:
        return IntakeResult("refused", str(error), tuple(attached), tuple(skipped))
    finally:
        shutil.rmtree(folder)
