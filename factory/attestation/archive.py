"""Deterministic, bounded, offline story-packet archives."""

from __future__ import annotations

import dataclasses
import hashlib
import html
import io
import json
import math
import os
import re
import sqlite3
import stat
import tempfile
import zipfile
import zlib
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, NamedTuple, Sequence

from factory.activities.verify_activities import DEFAULT_VERIFICATION_DB_PATH
from factory.attestation.journal import (
    connect_readonly,
    latest_launch,
    read_launches,
    read_receipt_store,
    read_scoring_evaluations,
)
from factory.attestation.attachments import (
    ATTACHMENT_CATEGORIES,
    read_attachment_content,
    read_attachment_events,
)
from factory.attestation.usage import read_usage_evidence
from factory.env import (
    ERGANE_LEDGER_PATH_ENV,
    ERGANE_VERIFICATION_DB_PATH_ENV,
    FACTORY_LEDGER_PATH_ENV,
    FACTORY_VERIFICATION_DB_PATH_ENV,
    resolve_env_path,
)
from factory.supervision.readiness_receipt import (
    ReceiptValidationError,
    project_receipt,
    render_receipt_text,
)
from factory.verify.models import UNKNOWN_DISPATCH, ArtifactType, GateArtifact, VerificationResult
from factory.verify.store import connect_readonly, node_history
from factory.attestation.rollup import SpecRollup, RollupError
from factory.workgraph.worktree import select_factory_root

FORMAT = "ergane-attestation-story"
SPEC_FORMAT = "ergane-attestation-spec"
GENERATOR_VERSION = "1.0.0"
MANIFEST_NAME = "manifest.json"
DIGEST_NAME = "manifest.sha256"
REPORT_NAME = "report.md"
ATTACHMENT_PREFIX = "attachments/"


@dataclass(frozen=True)
class ArchiveLimits:
    max_artifact_bytes: int = 8 * 1024 * 1024
    max_total_bytes: int = 32 * 1024 * 1024
    max_archive_bytes: int = 32 * 1024 * 1024
    max_expanded_bytes: int = 64 * 1024 * 1024
    max_entries: int = 512

    def __post_init__(self) -> None:
        values = dataclasses.asdict(self)
        for name, value in values.items():
            if not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be positive, finite, and numeric")


class Identity(NamedTuple):
    gate: str
    path: str
    dispatch: str
    capture_id: str

    def key(self) -> str:
        return "|".join(self)


class Item(NamedTuple):
    identity: Identity
    status: str
    reason: str
    sensitivity: str = "text"
    archive_name: str | None = None
    #: Whether somebody asked for it: a selector, a policy, an attachment. A strict export refuses
    #: only for what was asked for, so a gate artifact taken automatically never blocks one.
    required: bool = True


class ExportResult(NamedTuple):
    archive: Path
    revision: str
    content_revision: str
    predecessor_revision: str | None
    complete: bool
    items: tuple[Item, ...]

    @property
    def predecessor(self) -> str | None:
        return self.predecessor_revision


class SpecExportResult(NamedTuple):
    archive: Path
    revision: str
    content_digest: str
    complete: bool
    manifest: dict[str, object]
    nested_bytes: dict[str, bytes]


class PacketError(Exception):
    """A bounded refusal; the packet is not published or accepted."""


@dataclass(frozen=True)
class Subject:
    target: str
    epic_id: str
    node_id: str

    @property
    def value(self) -> str:
        return f"{self.target}:{self.epic_id}/{self.node_id}"

    @property
    def label(self) -> str:
        """The subject as a packet spells it. The journal is still looked up by `target`."""
        return f"{_target_label(self.target)}:{self.epic_id}/{self.node_id}"


def parse_subject(value: str) -> Subject:
    if not value or ":" not in value or "/" not in value.partition(":")[2]:
        raise PacketError("subject must be TARGET:EPIC/NODE")
    target, remainder = value.split(":", 1)
    epic, node = remainder.split("/", 1)
    if not target or not epic or not node:
        raise PacketError("subject must be TARGET:EPIC/NODE")
    if target.startswith("/") and any(part in {".", ".."} for part in Path(target).parts):
        raise PacketError("unsafe target")
    _safe_component(_safe_target(target), "target")
    _safe_component(epic, "epic")
    _safe_component(node, "node")
    return Subject(target, epic, node)


def _target_label(target: str) -> str:
    """A target as a packet names it: a checkout's folder name, never its path on this host.

    A packet is made to be handed on, and a private absolute path must not
    travel in one. It also keeps the subject the same when a checkout moves.
    """
    return Path(target).name if target.startswith("/") else target


def _safe_target(target: str) -> str:
    return Path(target).name if target.startswith("/") else target.replace("/", "-")


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def _is_safe_component(value: str) -> bool:
    return re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", value) is not None and value not in {".", ".."}


def _safe_component(value: str, label: str) -> str:
    if not _is_safe_component(value):
        raise PacketError(f"unsafe {label}")
    return value


def _packet_path(root: Path, subject: Subject) -> Path:
    target = _safe_component(_safe_target(subject.target), "target")
    return root / "attestation" / "packets" / target / subject.epic_id / subject.node_id


def _packet_directory(root: Path, subject: Subject) -> Path:
    path = _packet_path(root, subject)
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    for directory in (path, *path.parents[:4]):
        os.chmod(directory, 0o700)
    return path


def _require_file(path: Path, label: str) -> Path:
    if not path.is_file():
        raise PacketError(f"missing {label}: {path}")
    return path


def _selected_launches(
    launches: Sequence[LaunchRecord], subject: Subject
) -> tuple[LaunchRecord, ...]:
    return tuple(
        launch
        for launch in launches
        if launch.target == subject.target
        and launch.epic_id == subject.epic_id
        and launch.node_id == subject.node_id
    )


def _selected_evaluations(
    evaluations: Sequence[JudgeEvaluationRecord], launches: Sequence[LaunchRecord]
) -> tuple[JudgeEvaluationRecord, ...]:
    invocation_ids = {launch.invocation_id for launch in launches}
    return tuple(evaluation for evaluation in evaluations if evaluation.invocation_id in invocation_ids)


def _selected_receipts(journal: Path, launches: Sequence[LaunchRecord]) -> dict[str, object]:
    receipts: list[dict[str, object]] = []
    for launch in launches:
        if launch.delivery_id is None:
            return {
                "available": False,
                "unavailable_reason": "launch has no delivery identity",
                "receipts": (),
            }
        try:
            readout = read_receipt_store(
                journal,
                target=launch.target,
                invocation_id=launch.invocation_id,
                delivery_id=launch.delivery_id,
            )
        except ReceiptValidationError as error:
            raise PacketError(f"malformed readiness receipt: {error}") from error
        if not readout.available:
            return {
                "available": False,
                "unavailable_reason": readout.unavailable_reason,
                "receipts": (),
            }
        receipts.extend(project_receipt(receipt) for receipt in readout.receipts)
    return {"available": True, "unavailable_reason": None, "receipts": tuple(receipts)}


def _launch_revisions(
    journal: Path, launches: Sequence[LaunchRecord]
) -> tuple[tuple[LaunchRecord, tuple[str, ...]], ...]:
    """Each launch with the revisions that select it: its outcome, and what its judge tested."""
    tested: dict[str, list[str]] = {}
    for evaluation in _selected_evaluations(read_scoring_evaluations(journal), launches):
        tested.setdefault(evaluation.invocation_id, []).append(evaluation.tested_revision)
    return tuple(
        (launch, tuple(value for value in (launch.outcome, *tested.get(launch.invocation_id, ())) if value))
        for launch in launches
    )


def _ambiguity(revisions: Sequence[tuple[LaunchRecord, tuple[str, ...]]]) -> str:
    """The refusal a multi-launch subject gets, naming every revision that would be accepted."""
    selected: dict[str, list[LaunchRecord]] = {}
    for launch, values in revisions:
        for value in dict.fromkeys(values):
            selected.setdefault(value, []).append(launch)
    lines = [
        f"{value} ({len(launches)} launches)" if len(launches) > 1
        else f"{value} ({launches[0].phase} launch, {launches[0].outcome or 'no outcome yet'})"
        for value, launches in selected.items()
    ] or ["there is none to pass yet: no launch has an outcome or a judge's tested revision"]
    return "\n  ".join(("ambiguous subject; pass an explicit revision", *lines))


def show_subject(root: Path, subject: str, revision: str | None = None) -> dict[str, object]:
    parsed = parse_subject(subject)
    if not root.is_dir():
        raise PacketError(f"missing evidence root: {root}")
    journal = _require_file(root / "attestation.db", "attestation journal")
    selected_launches = _selected_launches(read_launches(journal), parsed)
    if not selected_launches:
        raise PacketError(f"no subject {subject}")
    matched_launches = selected_launches
    if revision is not None or len(selected_launches) > 1:
        revisions = _launch_revisions(journal, selected_launches)
        if revision is None:
            raise PacketError(_ambiguity(revisions))
        matched_launches = tuple(launch for launch, values in revisions if revision in values)
        if not matched_launches:
            raise PacketError(f"revision {revision} not found")
    launch_dicts = [dataclasses.asdict(launch) for launch in matched_launches]
    readiness_receipts = _selected_receipts(journal, matched_launches)
    return {
        "subject": subject,
        "launches": launch_dicts,
        "latest_launch": launch_dicts[-1],
        "revision": revision,
        "readiness_receipts": readiness_receipts,
    }


def _identity(artifact: GateArtifact) -> Identity:
    return Identity(artifact.gate, artifact.path, artifact.dispatch, artifact.capture_id)


def _find_artifacts(results: Sequence[VerificationResult], identity: Identity) -> tuple[GateArtifact, ...]:
    found = [
        artifact
        for result in results
        for gate in result.gate_results
        for artifact in gate.artifacts
        if _identity(artifact) == identity
    ]
    unique = {repr(dataclasses.asdict(item)) for item in found}
    if len(unique) > 1:
        raise PacketError(f"ambiguous artifact selection: {identity.key()}")
    return tuple(found)


def _own_verdict(
    results: Sequence[VerificationResult], run: str, attempt: int | None
) -> Sequence[VerificationResult]:
    """The one verdict whose artifacts a packet takes when nobody selects any.

    The newest of the epic run that launched the subject last, or that run's
    verdict on `attempt`. Rows are kept per epic and node, so without the run a
    rebuilt story, or another target's story of the same name, would answer.
    """
    return [result for result in results if result.dispatch == run and attempt in (None, result.attempt)][-1:]


def _verdicts(root: Path, subject: Subject, run: str) -> list[VerificationResult]:
    """Every verdict kept under the story's names, with the store that knows its newest run first.

    The journal can be kept apart from the verdicts, so after the store beside
    it come the one the gates write to and the factory root's own. A store that
    is there can still be an old copy: the first to hold a verdict of `run`
    speaks for every run it knows, and the others add only the runs it does not.
    Only the one beside the journal is owed to the caller, so another that cannot
    be read, or that holds a row this version cannot decode, counts as not found.
    """
    beside = root / "verification.db"
    written = resolve_env_path(
        ERGANE_VERIFICATION_DB_PATH_ENV, FACTORY_VERIFICATION_DB_PATH_ENV, DEFAULT_VERIFICATION_DB_PATH
    )
    found: list[list[VerificationResult]] = []
    for store in dict.fromkeys((beside, written, select_factory_root().path / "verification.db")):
        if not store.is_file():
            continue
        try:
            with closing(connect_readonly(store)) as connection:
                results = node_history(connection, subject.epic_id, subject.node_id)
        except (sqlite3.Error, KeyError, TypeError, ValueError):
            if store == beside:
                raise
            continue
        found.append(results)
    found.sort(key=lambda results: not any(result.dispatch == run for result in results))
    verdicts: list[VerificationResult] = []
    for results in found:
        known = {result.dispatch for result in verdicts}
        verdicts += [result for result in results if result.dispatch not in known]
    return verdicts


def _held_artifacts(directory: Path, run: str) -> dict[Identity, bytes]:
    """The gate artifacts of `run` that the story's newest packet already carries.

    An export can be made where the gates' own stores are out of reach. It
    takes them from here, so a later packet never holds less than the one before.
    """
    head = packet_chain_head(directory)
    if head is None:
        return {}
    path = directory / f"{head}.zip"
    try:
        entries = verify_packet(path)["entries"]
    except PacketError:
        return {}
    with zipfile.ZipFile(path) as archive:
        return {
            Identity(**entry["identity"]): archive.read(name)
            for name, entry in entries.items()
            if entry.get("identity") and entry["identity"]["dispatch"] == run
            and not entry.get("attachment") and entry.get("sensitivity") != "opaque"
        }


def _artifact_root(root: Path, source: Path) -> Path:
    """The store to read `source` from: beside the journal, or under the factory root gates write to."""
    # A verdict names its artifact by the resolved path, whatever way `root` was typed.
    stores = [
        store
        for store in (root.resolve() / "artifacts", select_factory_root().path.resolve() / "artifacts")
        if store.is_dir()
    ]
    if not stores:
        raise PacketError("missing artifact store")
    return next((store for store in stores if source.is_relative_to(store)), stores[0])


def _archive_name(identity: Identity, used_names: set[str]) -> str:
    """The artifact's own file name, behind its capture when that name is taken or not a safe one.

    A category's name is taken from the start: reports attached by hand go in a
    directory of that name, and an archive with both cannot be extracted.
    """
    name = Path(identity.path).name
    if (
        not _is_safe_component(name)
        or name in ATTACHMENT_CATEGORIES
        or ATTACHMENT_PREFIX + name in used_names
    ):
        name = _safe_component(f"{identity.capture_id}-{name}", "artifact name")
    if ATTACHMENT_PREFIX + name in used_names:
        raise PacketError(f"duplicate archive name: {ATTACHMENT_PREFIX + name}")
    return ATTACHMENT_PREFIX + name


def _open_bounded(source: Path, artifact_root: Path, limits: ArchiveLimits) -> bytes:
    try:
        relative = source.relative_to(artifact_root)
    except ValueError as error:
        raise PacketError("artifact path escapes artifact containment") from error
    if relative.is_absolute() or any(part in {"", ".", ".."} for part in relative.parts):
        raise PacketError("artifact path escapes artifact containment")
    if any(part in {".codex", ".antigravity", "sessions"} or "rollout" in part for part in relative.parts):
        raise PacketError("raw CLI transcripts are excluded")

    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0)
    directory_flags = flags | getattr(os, "O_DIRECTORY", 0)
    no_follow = getattr(os, "O_NOFOLLOW", 0)
    directory = os.open(artifact_root, directory_flags | no_follow)
    try:
        for part in relative.parts[:-1]:
            part_stat = os.lstat(part, dir_fd=directory)
            if stat.S_ISLNK(part_stat.st_mode):
                raise PacketError("artifact source path contains a symlink")
            if not stat.S_ISDIR(part_stat.st_mode):
                raise PacketError("artifact source path is not a directory")
            next_directory = os.open(part, directory_flags | no_follow, dir_fd=directory)
            os.close(directory)
            directory = next_directory
        final_stat = os.lstat(relative.parts[-1], dir_fd=directory)
        if stat.S_ISLNK(final_stat.st_mode):
            raise PacketError("artifact source is a symlink")
        if stat.S_ISFIFO(final_stat.st_mode):
            raise PacketError("artifact source is a FIFO")
        if not stat.S_ISREG(final_stat.st_mode):
            raise PacketError("artifact source is not a regular file")
        if final_stat.st_nlink != 1:
            raise PacketError("artifact source is a hardlink alias")
        file_descriptor = os.open(relative.parts[-1], flags | no_follow, dir_fd=directory)
    finally:
        os.close(directory)
    with os.fdopen(file_descriptor, "rb", closefd=True) as handle:
        file_stat = os.fstat(handle.fileno())
        if stat.S_ISLNK(file_stat.st_mode):
            raise PacketError("artifact source is a symlink")
        if not stat.S_ISREG(file_stat.st_mode):
            if stat.S_ISFIFO(file_stat.st_mode):
                raise PacketError("artifact source is a FIFO")
            raise PacketError("artifact source is not a regular file")
        if file_stat.st_nlink != 1:
            raise PacketError("artifact source is a hardlink alias")
        if file_stat.st_size > limits.max_artifact_bytes:
            raise PacketError("artifact is too large for max_artifact_bytes")
        data = handle.read(limits.max_artifact_bytes + 1)
    if len(data) > limits.max_artifact_bytes:
        raise PacketError("artifact is too large for max_artifact_bytes")
    return data


def _source_status(root: Path, artifact: GateArtifact, limits: ArchiveLimits) -> tuple[str, str, bytes | None]:
    if not artifact.present:
        return "missing", "artifact was not stored", None
    if artifact.status != "permitted":
        return artifact.status, artifact.reason or f"artifact status is {artifact.status}", None
    if not artifact.stored_path:
        return "missing", "artifact bytes were not retained", None
    if artifact.type == ArtifactType.OPAQUE and ("codex" in artifact.path or "antigravity" in artifact.path or "session" in artifact.path or "rollout" in artifact.path):
        return "refused", "raw CLI transcripts are excluded", None
    source = Path(artifact.stored_path)
    try:
        data = _open_bounded(source, _artifact_root(root, source), limits)
    except PacketError as error:
        message = str(error)
        return ("oversized", message, None) if "too large for max_artifact_bytes" in message else ("refused", message, None)
    except FileNotFoundError:
        return "missing", "retained artifact bytes are gone", None
    except OSError as error:
        return "refused", f"artifact source could not be read: {error.strerror}", None
    if artifact.digest and artifact.digest != hashlib.sha256(data).hexdigest():
        return "refused", "stored artifact digest does not match retained bytes", None
    return "included", "retained declared artifact", data


def _redact(value: object) -> str:
    text = "" if value is None else str(value)
    text = re.sub(r"/(?:home|Users|root)/[^ \t\r\n]+", "[PRIVATE_PATH]", text)
    text = re.sub(r"(?i)\b\w*(?:api[_-]?token|token|authorization)\b\s*[:=]\s*\S+", "[REDACTED]", text)
    text = re.sub(r"\bsk-[A-Za-z0-9_-]{8,}\b", "[REDACTED]", text)
    return html.escape(text, quote=True)


def _usage_rows(root: Path, launches: Sequence[dict[str, object]]) -> list[dict[str, object]]:
    # The ledger beside the evidence root wins; otherwise the operator names one.
    ledger = root / "ledger.db"
    if not ledger.is_file():
        ledger = resolve_env_path(ERGANE_LEDGER_PATH_ENV, FACTORY_LEDGER_PATH_ENV, ledger)
    if not ledger.is_file():
        return []
    aliases = {str(launch.get("key_alias")) for launch in launches if launch.get("key_alias")}
    return [
        {
            "key_alias": evidence.key_alias,
            "builder_or_judge": evidence.builder_or_judge,
            "usage_source": evidence.usage_source,
            "usage_status": evidence.usage_status,
            "cost_basis": evidence.cost_basis,
            "complete_total": evidence.complete_total,
        }
        for evidence in read_usage_evidence(ledger)
        if evidence.key_alias in aliases
    ]


def _report(root: Path, subject: Subject, results: Sequence[VerificationResult], launches: Sequence[dict[str, object]], evaluations: Sequence[dict[str, object]], completeness: Sequence[Item]) -> str:
    launches = [dataclasses.asdict(launch) for launch in launches]
    evaluations = [dataclasses.asdict(evaluation) for evaluation in evaluations]
    lines = [f"# Attestation: {html.escape(subject.label)}", ""]
    for launch in launches:
        lines.extend([
            f"- launch `{_redact(launch.get('invocation_id'))}`: outcome `{_redact(launch.get('outcome'))}`",
        ])
    lines.extend(["", "## Judge history", ""])
    for evaluation in evaluations:
        lines.append(f"- `{_redact(evaluation.get('evaluation_id'))}` status `{_redact(evaluation.get('status'))}`: {_redact(evaluation.get('feedback'))}")
        for scenario, passed, reasoning in evaluation.get("scenario_results", ()):
            lines.append(f"  - `{_redact(scenario)}`: `{'pass' if passed else 'fail'}` — {_redact(reasoning)}")
    lines.extend(["", "## Verification", ""])
    for result in results:
        lines.append(f"- attempt {result.attempt}: `{result.verdict.value}`")
    lines.extend(["", "## Completeness", ""])
    for item in completeness:
        lines.append(f"- `{item.identity.key()}`: `{item.status}` — {_redact(item.reason)}"
                     + (" (not required)" if "required" in _completeness(item) else ""))
    lines.extend(["", "## Usage", ""])
    for row in _usage_rows(root, launches):
        lines.append(f"- {_redact(row)}")
    lines.extend(["", "Attachments are exact retained bytes. They are not redacted and may contain sensitive data."])
    return "\n".join(lines) + "\n"


def _completeness(item: Item) -> dict[str, object]:
    """One item as the manifest's `completeness` lists it; a gap nobody asked about says so."""
    entry: dict[str, object] = {"status": item.status, "reason": item.reason}
    if item.status != "included" and not item.required:
        entry["required"] = False
    return entry


def _refused_by_strict(entry: Mapping[str, object]) -> bool:
    """Whether a listed item is a gap strict completeness refuses, rather than one it only reports."""
    return entry.get("status") != "included" and entry.get("required") is not False


def _check_strict(strict: bool, completeness: Mapping[str, Mapping[str, object]]) -> None:
    refused = [f"{name}={entry.get('status')}" for name, entry in completeness.items() if _refused_by_strict(entry)]
    if strict and refused:
        raise PacketError("packet is incomplete: " + "; ".join(refused))


def _read_existing_manifests(directory: Path) -> list[dict[str, object]]:
    manifests = []
    for path in sorted(directory.glob("*.zip")):
        try:
            with zipfile.ZipFile(path, "r") as archive:
                manifests.append(json.loads(archive.read(MANIFEST_NAME)))
        except (OSError, zipfile.BadZipFile, KeyError, json.JSONDecodeError):
            continue
    return manifests


def _chain_length(revision: str, predecessors: dict[str, object]) -> int:
    """Count the packets from the chain's first link up to and including `revision`."""
    length, seen = 1, {revision}
    while predecessors.get(revision) in predecessors and predecessors[revision] not in seen:
        revision = str(predecessors[revision])
        seen.add(revision)
        length += 1
    return length


def packet_chain_head(directory: Path) -> str | None:
    """Return the revision no other packet in `directory` names as its predecessor.

    A fork leaves several. The one ending the longest chain wins, then the
    greatest revision.
    """
    manifests = _read_existing_manifests(directory)
    predecessors = {
        str(item.get("content_revision")): item.get("predecessor_revision")
        for item in manifests
    }
    named = set(predecessors.values())
    heads = [revision for revision in sorted(predecessors) if revision not in named]
    if not heads:
        return None
    return max(heads, key=lambda head: (_chain_length(head, predecessors), head))


def export_packet(
    root: Path,
    subject: str,
    *,
    output: Path | None = None,
    selectors: Sequence[Identity | tuple[str, str, str, str]] | None = None,
    attempt: int | None = None,
    required_categories: Sequence[str] = (),
    required_relationships: Sequence[tuple[str, str]] = (),
    limits: ArchiveLimits | None = None,
    strict: bool = False,
) -> ExportResult:
    """Write one story's packet from the evidence kept for it.

    `selectors` names the gate artifacts to carry. Without it the packet takes
    every one the story's own verdict declared, except the opaque ones, which
    must be asked for by name. Every packet of a story comes through here, so
    one made later holds what the one before it held. `attempt` pins the
    verdict; the newest answers otherwise.

    `strict` refuses a packet that lacks anything asked for: by a selector, by
    `required_categories` or `required_relationships`, or by attaching it. An
    artifact taken without being named is not such a thing. When it cannot be
    carried the packet lists it and `complete` is false, but strict accepts it:
    a gate keeps only small files, and what it kept cannot be changed later.
    """
    parsed = parse_subject(subject)
    bounds = limits or ArchiveLimits()
    if not root.is_dir():
        raise PacketError(f"missing evidence root: {root}")
    journal = _require_file(root / "attestation.db", "attestation journal")
    launches = read_launches(journal)
    selected_launches = _selected_launches(launches, parsed)
    if not selected_launches:
        raise PacketError(f"no subject {subject}")
    # A relaunched subject is exported under the launch recorded last.
    subject_launch = latest_launch(journal, parsed.target, parsed.epic_id, parsed.node_id)
    if subject_launch is None:
        raise PacketError(f"no subject {subject}")

    run = subject_launch.epic_run_id
    results = _verdicts(root, parsed, run)
    records = read_scoring_evaluations(journal)
    evaluations = _selected_evaluations(records, selected_launches)
    items: list[Item] = []
    held: dict[Identity, bytes] = {}
    if selectors is None:
        results_searched = _own_verdict(results, run, attempt)
        held = _held_artifacts(_packet_path(root, parsed), run)
        identities = tuple(dict.fromkeys(
            _identity(artifact)
            for result in results_searched for gate in result.gate_results for artifact in gate.artifacts
            if artifact.type != ArtifactType.OPAQUE
        ))
        if not results_searched:
            items.append(Item(
                Identity("verification", "verdict", run, str(attempt or "newest")), "missing",
                "no verdict was found, so gate artifacts it may declare are not listed", required=False,
            ))
            # Which attempt a held artifact came from is not recorded, so a pinned one takes none.
            identities = tuple(held) if attempt is None else ()
    else:
        results_searched = results
        identities = tuple(Identity(*selector) for selector in selectors)
    if len(set(identities)) != len(identities):
        raise PacketError("duplicate artifact selection")
    contents: dict[str, bytes] = {}
    total = 0
    used_names: set[str] = set()
    selected_invocation_ids = {launch.invocation_id for launch in selected_launches}
    alias_prefix = f"{parsed.epic_id}:{parsed.node_id}:"
    unattributed = sum(
        record.key_alias.startswith(alias_prefix)
        and record.invocation_id not in selected_invocation_ids
        for record in records
    )
    if unattributed:
        items.append(Item(
            Identity("evaluation", "unattributed", "", str(unattributed)),
            "unattributed",
            f"unattributed evaluations: {unattributed}",
        ))
    for identity in identities:
        found = _find_artifacts(results_searched, identity)
        if found:
            status, reason, data = _source_status(root, found[0], bounds)
        else:
            status, reason, data = "missing", "no matching captured artifact", None
        if data is None and identity in held:
            status, reason, data = "included", "retained declared artifact", held[identity]
        # Bytes are carried as the gate wrote them, so nothing but the report is redacted text.
        opaque = bool(found) and found[0].type == ArtifactType.OPAQUE
        item = Item(identity, status, reason, "opaque" if opaque else "unredacted", required=selectors is not None)
        if data is not None:
            try:
                name = _archive_name(identity, used_names)
            except PacketError as error:
                if selectors is not None:
                    raise
                # Nobody asked for this one by name, so it costs itself and not the packet.
                items.append(item._replace(status="refused", reason=str(error)))
                continue
            total += len(data)
            if total > bounds.max_total_bytes:
                item = item._replace(status="oversized", reason="selected artifacts are too large for max_total_bytes")
            else:
                contents[name] = data
                used_names.add(name)
                item = item._replace(archive_name=name)
        items.append(item)

    attachments = read_attachment_events(journal, subject)
    attachment_metadata: dict[str, dict[str, object]] = {}
    for attachment in attachments:
        identity = Identity("attachment", attachment.category, "", attachment.event_revision)
        data = read_attachment_content(journal, attachment.event_revision)
        if hashlib.sha256(data).hexdigest() != attachment.content_sha256:
            raise PacketError(f"attachment digest mismatch: {attachment.delivery_id}")
        total += len(data)
        if len(data) > bounds.max_artifact_bytes or total > bounds.max_total_bytes:
            item = Item(identity, "oversized", "attachment exceeds archive bounds", "opaque")
        else:
            name = ATTACHMENT_PREFIX + _safe_component(
                attachment.category, "attachment category"
            ) + "/" + _safe_component(
                attachment.delivery_id, "attachment delivery ID"
            )
            if name in used_names:
                raise PacketError(f"duplicate archive name: {name}")
            contents[name] = data
            used_names.add(name)
            item = Item(identity, "included", "accepted local report bytes", "opaque", name)
            attachment_metadata[name] = {
                **dataclasses.asdict(attachment), "subject": parsed.label, "target": _target_label(parsed.target),
            }
        items.append(item)

    for category in sorted(set(required_categories) - {attachment.category for attachment in attachments}):
        identity = Identity("attachment", category, "", "missing")
        items.append(Item(identity, "missing", "category selected by packet policy is absent", "opaque"))
    covered = {(attachment.category, attachment.relationship) for attachment in attachments}
    for category, relationship in sorted(set(required_relationships) - covered):
        identity = Identity("attachment", category, relationship, "missing")
        items.append(Item(identity, "missing", f"no {category} evidence covers {relationship}", "opaque"))

    incomplete = [item for item in items if item.status != "included"]
    completeness = {item.identity.key(): _completeness(item) for item in items}
    _check_strict(strict, completeness)
    # Verdicts are kept per epic and node, so another target's story of the same name shares these
    # rows. One written before verdicts named their run cannot be told apart, and stays.
    runs = {UNKNOWN_DISPATCH, *(launch.epic_run_id for launch in selected_launches)}
    own_results = [result for result in results if result.dispatch in runs]
    report = _report(root, parsed, own_results, selected_launches, evaluations, items).encode("utf-8")
    attachment_lines = [
        f"- `{_redact(attachment.delivery_id)}` category `{_redact(attachment.category)}`"
        f" relationship `{_redact(attachment.relationship)}` tested `{_redact(attachment.tested_revision)}`"
        f" producer `{_redact(attachment.producer)}` submitter `{_redact(attachment.submitter)}`"
        f" claimed `{_redact(attachment.claimed_status)}`"
        for attachment in attachments
    ]
    if attachment_lines:
        report = report.rstrip(b"\n") + b"\n\n## Team attachments\n\n" + "\n".join(attachment_lines).encode("utf-8") + b"\n"
    contents[REPORT_NAME] = report
    entry_data = {
        name: {
            "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "identity": next((item.identity._asdict() for item in items if item.archive_name == name), None),
            "sensitivity": next((item.sensitivity for item in items if item.archive_name == name), "text"),
            "attachment": attachment_metadata.get(name),
        }
        for name, data in contents.items()
    }
    content_digest = hashlib.sha256(b"".join(contents[name] for name in sorted(contents))).hexdigest()
    directory = _packet_directory(root, parsed)
    existing = _read_existing_manifests(directory)
    matching = [manifest for manifest in existing if manifest.get("content_digest") == content_digest]
    if matching:
        revision = str(matching[0]["content_revision"])
        predecessor = matching[0].get("predecessor_revision")
    else:
        predecessor = packet_chain_head(directory)
        revision = hashlib.sha256(
            f"{parsed.label}\0{FORMAT}\0{subject_launch.spec_revision}\0{subject_launch.spec_fingerprint}\0{content_digest}\0{predecessor}".encode()
        ).hexdigest()
    manifest = {
        "schema_version": 1,
        "format": FORMAT,
        "generator_version": GENERATOR_VERSION,
        "subject": parsed.label,
        "spec_revision": subject_launch.spec_revision,
        "spec_fingerprint": subject_launch.spec_fingerprint,
        "content_revision": revision,
        "content_digest": content_digest,
        "predecessor_revision": predecessor,
        "completeness": completeness,
        "entries": entry_data,
    }
    manifest_bytes = _canonical(manifest)
    archive_names = [MANIFEST_NAME, DIGEST_NAME, REPORT_NAME, *sorted(used_names)]
    if len(archive_names) > bounds.max_entries:
        raise PacketError("archive is too large for max_entries")
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name in archive_names:
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o600 << 16
            archive.writestr(
                info,
                manifest_bytes if name == MANIFEST_NAME
                else hashlib.sha256(manifest_bytes).hexdigest().encode() if name == DIGEST_NAME
                else contents[name],
            )
    archive_bytes = payload.getvalue()
    destination = output or directory / f"{revision}.zip"
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(destination.parent, 0o700)
    _atomic_archive_write(directory / f"{revision}.zip", archive_bytes)
    if destination.resolve() != (directory / f"{revision}.zip").resolve():
        _atomic_archive_write(destination, archive_bytes)
    return ExportResult(destination, revision, revision, predecessor, not incomplete, tuple(items))


def _atomic_archive_write(path: Path, data: bytes) -> None:
    if path.exists():
        if path.read_bytes() == data:
            return
        raise PacketError(f"refusing output collision: {path}")
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def export_spec_rollup(
    rollup: SpecRollup, *, output: Path | None = None, limits: ArchiveLimits | None = None
) -> SpecExportResult:
    """Build a portable spec archive from resolved, explicit nested packets."""
    bounds = limits or ArchiveLimits()
    contents: dict[str, bytes] = {}
    attachment_metadata: dict[str, dict[str, object]] = {}
    completeness: dict[str, dict[str, object]] = {}
    nested_bytes: dict[str, bytes] = {}
    selected_revisions: dict[str, str] = {}
    for story in rollup.selected_content:
        name = f"stories/{story.node_id}.zip"
        if story.packet_status == "missing" or story.packet_bytes is None:
            completeness[name] = {"status": "missing", "reason": "selected story packet is absent"}
            continue
        if story.packet_digest != hashlib.sha256(story.packet_bytes).hexdigest():
            raise RollupError(f"packet digest mismatch for {story.node_id}")
        if story.packet_revision != story.revision_id:
            raise RollupError(f"packet revision mismatch for {story.node_id}")
        if len(story.packet_bytes) > bounds.max_artifact_bytes:
            completeness[name] = {"status": "oversized", "reason": "packet is too large"}
            continue
        nested_bytes[name] = story.packet_bytes
        contents[name] = story.packet_bytes
        nested_manifest = _verify_nested_spec_packet(
            story.packet_bytes,
            story.node_id,
            story.packet_revision or story.revision_id,
            rollup.spec_revision,
            rollup.spec_fingerprint,
            bounds,
        )
        gaps = [item for item in nested_manifest["completeness"].values() if item.get("status") != "included"]
        completeness[name] = {
            "status": "partial" if gaps else story.packet_status,
            "reason": f"landing provenance: {story.provenance}",
        }
        if gaps and not any(_refused_by_strict(item) for item in gaps):
            completeness[name]["required"] = False
        selected_revisions[story.node_id] = story.revision_id

    report = _canonical({
        "selected_content": [
            {key: value for key, value in dataclasses.asdict(story).items() if key != "packet_bytes"}
            for story in rollup.selected_content
        ],
        "predecessor_content": [
            {key: value for key, value in dataclasses.asdict(story).items() if key != "packet_bytes"}
            for story in rollup.predecessor_content
        ],
        "usage_history": [dataclasses.asdict(item) for item in rollup.usage_history],
        "known_totals": rollup.known_totals,
        "totals_complete": rollup.totals_complete,
    })
    contents[REPORT_NAME] = report
    content_digest = hashlib.sha256(b"".join(contents[name] for name in sorted(contents))).hexdigest()
    complete = not any(item["status"] != "included" for item in completeness.values()) and rollup.totals_complete
    manifest: dict[str, object] = {
        "schema_version": 1,
        "format": SPEC_FORMAT,
        "generator_version": GENERATOR_VERSION,
        "target": _target_label(rollup.target),
        "spec_name": rollup.spec_name,
        "spec_revision": rollup.spec_revision,
        "spec_fingerprint": rollup.spec_fingerprint,
        "included_executions": list(rollup.included_executions),
        "excluded_executions": [list(item) for item in rollup.excluded_executions],
        "selection_policy": dict(rollup.selections),
        "selected_revisions": selected_revisions,
        "predecessor_content": [
            {key: value for key, value in dataclasses.asdict(story).items() if key != "packet_bytes"}
            for story in rollup.predecessor_content
        ],
        "content_digest": content_digest,
        "completeness": completeness,
        "entries": {
            name: {
                "size": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
                "selected_revision": next(
                    (story.revision_id for story in rollup.selected_content if f"stories/{story.node_id}.zip" == name),
                    None,
                ),
            }
            for name, data in contents.items()
        },
    }
    manifest_bytes = _canonical(manifest)
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name in [MANIFEST_NAME, DIGEST_NAME, *sorted(contents)]:
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o600 << 16
            archive.writestr(
                info,
                manifest_bytes if name == MANIFEST_NAME
                else hashlib.sha256(manifest_bytes).hexdigest().encode("ascii") if name == DIGEST_NAME
                else contents[name],
            )
    archive_bytes = payload.getvalue()
    if len(archive_bytes) > bounds.max_archive_bytes:
        raise RollupError("spec archive is too large")
    destination = output
    if destination is None:
        destination = Path("spec") / f"{content_digest}.zip"
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(destination.parent, 0o700)
    _atomic_archive_write(destination, archive_bytes)
    return SpecExportResult(destination, content_digest, content_digest, complete, manifest, nested_bytes)


def verify_spec_rollup(
    path: Path, *, limits: ArchiveLimits | None = None, strict: bool = False
) -> dict[str, object]:
    """Verify a spec archive and every nested packet without extraction or factory I/O."""
    bounds = limits or ArchiveLimits()
    manifest = verify_packet(path, limits=limits, strict=strict)
    if manifest.get("format") == FORMAT:
        return manifest
    if manifest.get("format") != SPEC_FORMAT:
        raise PacketError("unsupported spec packet format")
    selected = manifest.get("selected_revisions")
    if not isinstance(selected, dict) or not all(isinstance(value, str) for value in selected.values()):
        raise PacketError("invalid selected revisions")
    with zipfile.ZipFile(path, "r") as archive:
        for node_id, revision in selected.items():
            name = f"stories/{node_id}.zip"
            if name not in archive.namelist():
                raise PacketError(f"missing selected nested packet: {node_id}")
            entry = manifest["entries"][name]
            if not isinstance(entry, dict) or entry.get("sha256") != hashlib.sha256(archive.read(name)).hexdigest():
                raise PacketError(f"nested packet digest mismatch: {node_id}")
            if str(revision) != str(entry.get("selected_revision")):
                raise PacketError(f"nested selected revision mismatch: {node_id}")
            _verify_nested_spec_packet(
                archive.read(name),
                node_id,
                str(revision),
                str(manifest.get("spec_revision")),
                str(manifest.get("spec_fingerprint")),
                bounds,
            )
    return manifest


def _verify_nested_spec_packet(
    packet: bytes,
    node_id: str,
    selected_revision: str,
    spec_revision: str,
    spec_fingerprint: str,
    bounds: ArchiveLimits,
) -> dict[str, object]:
    with tempfile.TemporaryDirectory(prefix="ergane-nested-packet-") as directory:
        nested = Path(directory) / f"{node_id}.zip"
        nested.write_bytes(packet)
        try:
            manifest = verify_packet(nested, limits=bounds)
        except PacketError as error:
            raise PacketError(f"invalid nested packet {node_id}: {error}") from error
    if manifest.get("spec_revision") != spec_revision:
        raise PacketError(f"nested spec revision mismatch: {node_id}")
    if manifest.get("spec_fingerprint") != spec_fingerprint:
        raise PacketError(f"nested spec fingerprint mismatch: {node_id}")
    if manifest.get("content_revision") != selected_revision:
        raise PacketError(f"nested packet revision mismatch: {node_id}")
    return manifest


def export_epic_packet(root: Path, target: str, epic_id: str, nodes: Sequence[Mapping[str, object]], *, limits: ArchiveLimits | None = None) -> ExportResult:
    bounds = limits or ArchiveLimits()
    parsed = Subject(target, epic_id, "_epic")
    lines = ["# Epic packet", "", f"- subject: `{_redact(parsed.value)}`", ""]
    for node in nodes:
        reason, reference = node.get("reason", ""), node.get("packet_reference", "")
        lines.append(f"- {node['node_id']} — {node['state']}" + (f" (`{reference}`)" if reference else "") + (f": {_redact(reason)}" if reason else ""))
    report = "\n".join(lines) + "\n"
    content_bytes = report.encode("utf-8"); contents = {REPORT_NAME: content_bytes}
    content_digest = hashlib.sha256(content_bytes).hexdigest()
    manifest = {"schema_version": 1, "format": FORMAT, "generator_version": GENERATOR_VERSION, "subject": parsed.value, "content_revision": content_digest,
        "content_digest": content_digest, "predecessor_revision": None, "completeness": {},
        "entries": {REPORT_NAME: {"size": len(report), "sha256": content_digest}}}
    manifest_bytes = _canonical(manifest)
    archive_bytes = io.BytesIO()
    with zipfile.ZipFile(archive_bytes, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as packet:
        for name in (MANIFEST_NAME, DIGEST_NAME, REPORT_NAME):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED; info.create_system = 3; info.external_attr = 0o600 << 16
            payload = manifest_bytes if name == MANIFEST_NAME else hashlib.sha256(manifest_bytes).hexdigest().encode() if name == DIGEST_NAME else contents[name]
            packet.writestr(info, payload)
    data = archive_bytes.getvalue()
    if len(data) > bounds.max_archive_bytes:
        raise PacketError("archive is too large for max_archive_bytes")
    directory = _packet_directory(root, parsed)
    destination = directory / f"{content_digest}.zip"
    _atomic_archive_write(destination, data)
    return ExportResult(destination, content_digest, content_digest, None, True, ())


def read_manifest(path: Path) -> dict[str, object]:
    with zipfile.ZipFile(path, "r") as archive:
        return json.loads(archive.read(MANIFEST_NAME))


def verify_packet(
    path: Path, *, limits: ArchiveLimits | None = None, strict: bool = False
) -> dict[str, object]:
    bounds = limits or ArchiveLimits()
    if not path.is_file():
        raise PacketError(f"missing archive: {path}")
    if path.stat().st_size > bounds.max_archive_bytes:
        raise PacketError("archive is too large for max_archive_bytes")
    try:
        with zipfile.ZipFile(path, "r") as archive:
            infos = archive.infolist()
            if len(infos) > bounds.max_entries:
                raise PacketError("archive is too large for max_entries")
            names = [info.filename for info in infos]
            if len(names) != len(set(names)):
                raise PacketError("duplicate archive entry")
            if any(info.is_dir() or info.filename.startswith("/") or ".." in Path(info.filename).parts for info in infos):
                raise PacketError("unsafe archive entry")
            if sum(info.compress_size for info in infos) > bounds.max_archive_bytes:
                raise PacketError("archive is too large for max_archive_bytes")
            if sum(info.file_size for info in infos) > bounds.max_expanded_bytes:
                raise PacketError("archive is too large for max_expanded_bytes")
            required = {MANIFEST_NAME, DIGEST_NAME, REPORT_NAME}
            if not required.issubset(names):
                raise PacketError("missing required archive entry")
            try:
                manifest_bytes = archive.read(MANIFEST_NAME)
                manifest = json.loads(manifest_bytes)
                manifest_digest = archive.read(DIGEST_NAME)
            except (KeyError, zipfile.BadZipFile, zlib.error, json.JSONDecodeError) as error:
                raise PacketError("unreadable manifest") from error
            try:
                digest = manifest_digest.decode("ascii", errors="strict")
            except UnicodeDecodeError as error:
                raise PacketError("manifest digest mismatch") from error
            if hashlib.sha256(manifest_bytes).hexdigest() != digest:
                raise PacketError("manifest digest mismatch")
            if manifest.get("schema_version") != 1 or manifest.get("format") not in {FORMAT, SPEC_FORMAT}:
                raise PacketError("unsupported packet format")
            entries = manifest.get("entries")
            if not isinstance(entries, dict):
                raise PacketError("invalid manifest entries")
            expected = required | set(entries)
            if set(names) != expected:
                raise PacketError("unlisted archive entry")
            if REPORT_NAME not in entries:
                raise PacketError("invalid manifest entries")
            completeness = manifest.get("completeness")
            if not isinstance(completeness, dict):
                raise PacketError("invalid manifest completeness")
            if not all(isinstance(entry, dict) for entry in completeness.values()):
                raise PacketError("invalid manifest completeness")
            expanded = 0
            payload = {}
            for name, entry in entries.items():
                if not isinstance(entry, dict):
                    raise PacketError(f"invalid manifest entry: {name}")
                info = archive.getinfo(name)
                expanded += info.file_size
                if expanded > bounds.max_expanded_bytes:
                    raise PacketError("archive is too large for max_expanded_bytes")
                data = archive.read(name, pwd=None)
                if len(data) != entry.get("size") or hashlib.sha256(data).hexdigest() != entry.get("sha256"):
                    raise PacketError(f"entry digest mismatch: {name}")
                attachment = entry.get("attachment")
                if attachment is not None:
                    if not isinstance(attachment, dict) or attachment.get("content_sha256") != entry.get("sha256") or attachment.get("size") != len(data):
                        raise PacketError(f"attachment metadata mismatch: {name}")
                payload[name] = data
            digest = hashlib.sha256(b"".join(payload[name] for name in sorted(payload))).hexdigest()
            if digest != manifest.get("content_digest"):
                raise PacketError("content digest mismatch")
            _check_strict(strict, completeness)
            return manifest
    except (zipfile.BadZipFile, zlib.error) as error:
        raise PacketError("corrupted archive") from error
