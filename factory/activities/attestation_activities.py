from __future__ import annotations

import asyncio
from contextlib import closing
from pathlib import Path

from temporalio import activity
from temporalio.exceptions import ApplicationError

from dataclasses import dataclass
from factory.attestation.archive import ArchiveLimits, export_epic_packet, export_packet
from factory.attestation.journal import complete_packet, connect_readonly, journal_path, record_packet_evidence, record_packet_intent
from factory.attestation.models import PacketEvidence, PacketFile, PacketRecord
from factory.attestation.intake import IntakeResult, IntakeUnfinished, collect_landed_evidence as intake_landed_evidence
from factory.mergequeue.forge import resolve_forge_for_repo
from factory.verify.factory_yaml import load_factory_config_with_name
from factory.verify.models import PacketPolicy


@dataclass(frozen=True)
class CollectPacketEvidenceInput:
    packet_id: str; evidence_id: str; target: str; epic_id: str; node_id: str; attempt: int; outcome: str
    outcome_reason: str = ""; worktree_path: str = ""; max_evidence_bytes: int = 64 * 1024


@dataclass(frozen=True)
class FinalizeAttemptPacketInput:
    packet_id: str; evidence_id: str; target: str; epic_id: str; node_id: str; attempt: int; outcome: str
    # `max_evidence_bytes` bounds what collection lists. The packet itself is bounded by the archive
    # limits every other export of the story uses, or a finalized packet would hold less than the next one.
    reason: str = ""; max_evidence_bytes: int = 64 * 1024
    root: str = ""


@dataclass(frozen=True)
class PacketNode: node_id: str; state: str; reason: str = ""; packet_reference: str = ""


@dataclass(frozen=True)
class FinalizeEpicPacketInput:
    packet_id: str; target: str; epic_id: str; outcome: str; nodes: tuple[PacketNode, ...] = ()
    max_evidence_bytes: int = 64 * 1024


@dataclass(frozen=True)
class CollectPacketEvidenceOutput: record: PacketRecord | None = None; evidence: PacketEvidence | None = None


@dataclass(frozen=True)
class FinalizePacketOutput: record: PacketRecord | None = None


@dataclass(frozen=True)
class CollectLandedEvidenceInput:
    target: str = ""
    epic_id: str = ""
    node_id: str = ""
    landed_revision: str = ""
    epic_run_id: str = ""
    packet_policy: PacketPolicy = PacketPolicy()


@activity.defn
async def collect_landed_evidence(request: CollectLandedEvidenceInput) -> IntakeResult:
    """Collect one landed story's CI evidence, on a thread.

    It downloads run artifacts through the forge, so on the worker's event loop
    it would stop every other activity's heartbeat for as long as that takes.
    """

    def _collect() -> IntakeResult:
        config, _ = load_factory_config_with_name(request.target)
        return intake_landed_evidence(
            journal_path().parent, request.packet_policy,
            resolve_forge_for_repo(repo_path=request.target), target=request.target,
            epic_id=request.epic_id, node_id=request.node_id, landed_revision=request.landed_revision,
            packet_id=f"{request.epic_id}:{request.node_id}:evidence:{request.epic_run_id}",
            forge_name=config.forge,
        )

    try:
        return await asyncio.to_thread(_collect)
    except IntakeUnfinished as error:
        raise ApplicationError(str(error), type="IntakeUnfinished") from error


def _safe_target(target: str) -> str:
    return Path(target).name if target.startswith("/") else target.replace("/", "-")


def _limits(max_bytes: int) -> ArchiveLimits:
    return ArchiveLimits(max_bytes, max_bytes, max_bytes, max_bytes, 256)


def _record(journal: Path, request: FinalizeAttemptPacketInput | FinalizeEpicPacketInput, status: str, reason: str = "", error: str = "") -> PacketRecord:
    node_id = "_epic" if isinstance(request, FinalizeEpicPacketInput) else request.node_id
    evidence_id = request.packet_id if node_id == "_epic" else request.evidence_id
    return record_packet_intent(journal, PacketRecord(request.packet_id, request.target, request.epic_id, node_id,
        f"{_safe_target(request.target)}:{request.epic_id}/{node_id}", request.outcome, status, evidence_id,
        reason, error=error))


def _publish(journal: Path, request: FinalizeAttemptPacketInput | FinalizeEpicPacketInput, result: ExportResult, fallback: PacketRecord) -> FinalizePacketOutput:
    relative = result.archive.relative_to(journal.parent)
    published = complete_packet(journal, request.packet_id, revision=result.revision, archive_path=relative.as_posix())
    return FinalizePacketOutput(published or fallback)


@activity.defn
async def collect_packet_evidence(request: CollectPacketEvidenceInput) -> CollectPacketEvidenceOutput:
    """List what the terminal worktree holds, on a thread like every activity here."""
    return await asyncio.to_thread(_collect_packet_evidence, request)


def _collect_packet_evidence(request: CollectPacketEvidenceInput) -> CollectPacketEvidenceOutput:
    journal = journal_path(); retained = []; total = 0
    reason = request.outcome_reason or "terminal worktree"
    record = _record(journal, request, "pending", reason)
    source_root = Path(request.worktree_path) if request.worktree_path else None
    if source_root and source_root.is_dir():
        for path in sorted(source_root.iterdir()):
            if len(retained) >= 16 or total >= request.max_evidence_bytes:
                reason = "evidence limit reached"; break
            if path.is_symlink() or not path.is_file(): continue
            size = path.stat().st_size
            if total + size > request.max_evidence_bytes:
                retained.append(PacketFile(path.name, size, "", True)); reason = "evidence byte limit reached"; break
            total += size; retained.append(PacketFile(path.name, size, "", False))
    elif source_root:
        reason = "worktree was absent before collection"
    evidence = PacketEvidence(request.evidence_id, request.target, request.epic_id, request.node_id,
        request.attempt, request.outcome, request.worktree_path, tuple(retained), reason,
        source_root is not None and source_root.is_dir() and all(not item.truncated for item in retained))
    record_packet_evidence(journal, evidence)
    return CollectPacketEvidenceOutput(record, evidence)


@activity.defn
async def finalize_attempt_packet(request: FinalizeAttemptPacketInput) -> FinalizePacketOutput:
    return await asyncio.to_thread(_finalize_attempt_packet, request)


def _finalize_attempt_packet(request: FinalizeAttemptPacketInput) -> FinalizePacketOutput:
    root = Path(request.root) if request.root else journal_path().parent; journal = root / "attestation.db"
    with closing(connect_readonly(journal)) as connection:
        evidence = connection.execute("SELECT 1 FROM evidence_records WHERE evidence_id = ?", (request.evidence_id,)).fetchone()
    if evidence is None:
        return FinalizePacketOutput(_record(journal, request, "failed", "collection evidence missing", "no retained packet evidence"))
    try:
        result = export_packet(root, f"{request.target}:{request.epic_id}/{request.node_id}", attempt=request.attempt)
    except Exception as error:
        record = _record(journal, request, "failed", request.reason or "finalization failed", str(error))
        return FinalizePacketOutput(record)
    return _publish(journal, request, result, _record(journal, request, "pending"))


@activity.defn
async def finalize_epic_packet(request: FinalizeEpicPacketInput) -> FinalizePacketOutput:
    return await asyncio.to_thread(_finalize_epic_packet, request)


def _finalize_epic_packet(request: FinalizeEpicPacketInput) -> FinalizePacketOutput:
    root = journal_path().parent; journal = root / "attestation.db"
    record = _record(journal, request, "pending", "epic terminal state")
    try:
        result = export_epic_packet(root, _safe_target(request.target), request.epic_id,
            [node.__dict__ for node in request.nodes], limits=_limits(request.max_evidence_bytes))
    except Exception as error:
        record = _record(journal, request, "failed", "epic finalization failed", str(error))
        return FinalizePacketOutput(record)
    return _publish(journal, request, result, record)
