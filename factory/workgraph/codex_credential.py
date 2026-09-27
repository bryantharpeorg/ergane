"""Pure redacted records for file-backed managed ChatGPT credentials.

This module reads credential bytes and returns only structural facts. It never
carries a token value, never contacts a provider, and never invents an account
qualification: offline readiness is either local eligibility or a recorded
provider result.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import stat
import shutil
import uuid
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta, timezone
from enum import StrEnum
from pathlib import Path
from typing import Any

from factory.locking import LockUnavailable, exclusive_lock
from temporalio import activity, workflow
from temporalio.exceptions import ApplicationError


DENIED_REFRESH_NETWORK_METHODS = ("httpx", "requests", "urllib", "socket")


class CredentialMode(StrEnum):
    """The login shape observed in an ``auth.json`` document."""

    MANAGED_CHATGPT = "managed-chatgpt"
    API_KEY = "api-key"
    EXTERNAL_TOKEN = "external-token"
    UNKNOWN = "unknown"


class CredentialFailure(StrEnum):
    """Stable, redacted reasons a source is not structurally eligible."""

    MISSING_SOURCE = "missing-source"
    INACCESSIBLE_SOURCE = "inaccessible-source"
    MALFORMED_JSON = "malformed-json"
    UNSUPPORTED_MODE = "unsupported-mode"
    MISSING_REFRESH = "missing-refresh"
    PROVIDER_REVOKED = "provider-revoked"


class CredentialReadinessState(StrEnum):
    """Offline state, separate from account qualification."""

    ELIGIBLE = "eligible"
    ELIGIBLE_TO_ATTEMPT_REFRESH = "eligible-to-attempt-refresh"
    LOCALLY_INELIGIBLE = "locally-ineligible"
    REVOKED = "revoked"


class CredentialProviderResult(StrEnum):
    """Only a durable provider response may establish revocation."""

    REVOKED = "revoked"


@dataclass(frozen=True)
class CredentialDeclaration:
    """An explicit file source and its durable owner identity."""

    owner_id: str
    source_path: Path
    generation: int
    provider_result: CredentialProviderResult | None = None


@dataclass(frozen=True)
class CredentialOwnerKey:
    """The redacted durable identity that names one owner on one host."""

    owner_id: str
    host_id: str


@dataclass(frozen=True)
class CredentialOwnerTopology:
    """The declared operator-state roots that serve one credential identity."""

    roots: tuple[CredentialOwnerRoots, ...]

    def readiness_refusal(
        self, declaration: CredentialDeclaration
    ) -> str | None:
        """Refuse multi-host or multi-root declarations before any admission."""
        if not self.roots:
            return "credential owner topology declares no operator state root"
        hosts = {roots.host_id for roots in self.roots}
        if len(hosts) != 1:
            return "credential owner topology must declare one host"
        fingerprints = {
            (str(roots.root.resolve(strict=False)), roots.host_id)
            for roots in self.roots
        }
        if len(fingerprints) != 1:
            return (
                "credential owner topology must declare one operator state root "
                "on that host"
            )
        for roots in self.roots:
            path = roots.owner_directory(declaration)
            manifest_path = path / "owner-manifest.json"
            if not manifest_path.exists():
                continue
            try:
                observed = json.loads(manifest_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                return "credential owner manifest is unreadable"
            if observed.get("host_id") != roots.host_id:
                return "credential owner manifest declares another host"
            if observed.get("owner_id") != declaration.owner_id:
                return "credential owner manifest declares another credential"
        return None


@dataclass(frozen=True)
class CredentialOwnerRoots:
    """Resolution and admission for one host's operator-owned owner state."""

    root: Path
    host_id: str
    operator_uid: int | None = None

    def owner_directory(
        self,
        declaration: CredentialDeclaration,
        *,
        epic_id: str = "",
        target_repo: str = "",
        deployment_shape: str = "",
    ) -> Path:
        """Resolve one caller to the credential's host-global owner directory."""
        del epic_id, target_repo, deployment_shape
        if not declaration.owner_id.strip():
            raise ValueError("credential declaration requires a non-empty owner id")
        if not self.host_id.strip():
            raise ValueError("credential owner requires a non-empty host id")
        for name in (self.host_id, declaration.owner_id):
            if Path(name).name != name or name in {".", ".."}:
                raise ValueError("credential owner names must be simple directory names")
        return self.root / self.host_id / declaration.owner_id

    def source_identity(self, declaration: CredentialDeclaration) -> str:
        """The redacted identity of the declared source, never its bytes."""
        return hashlib.sha256(
            str(declaration.source_path.resolve(strict=False)).encode("utf-8")
        ).hexdigest()

    async def admit_concurrently(
        self,
        first: Path,
        second: Path,
        declaration: CredentialDeclaration | None = None,
    ) -> tuple[CredentialLease | None, CredentialBusy | None]:
        """Return the holder's lease and the second caller's BUSY result.

        The returned lease remains active; the caller owns its release.
        """
        try:
            lease = await self.admit(first, declaration)
        except CredentialOwnerBusy:
            return None, CredentialBusy(retry_after_s=1.0)
        try:
            await self.admit(second, declaration)
        except CredentialOwnerBusy as busy:
            return lease, busy
        raise ValueError("credential owner admitted two concurrent callers")

    async def admit(
        self,
        owner_directory: Path,
        declaration: CredentialDeclaration | None = None,
    ) -> CredentialLease:
        """Acquire a short transaction lease or report BUSY immediately."""
        if declaration is None:
            raise ValueError("credential owner admission requires a declaration")
        _prepare_private_owner_root(self.root, self.operator_uid)
        owner_directory.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        _validate_private_root(owner_directory.parent, self.operator_uid)
        owner_directory.mkdir(mode=0o700, exist_ok=True)
        if owner_directory.is_symlink():
            raise ValueError("credential owner directory must not be a symlink")
        _validate_private_root(owner_directory, self.operator_uid)
        root_stat = self.root.stat()
        manifest = {
            "owner_id": declaration.owner_id,
            "host_id": self.host_id,
            "generation": declaration.generation,
            "source_identity": self.source_identity(declaration),
            "root_device": root_stat.st_dev,
            "root_inode": root_stat.st_ino,
        }
        manifest_path = owner_directory / "owner-manifest.json"
        try:
            with exclusive_lock(owner_directory / "transaction", timeout_s=0):
                if not manifest_path.exists():
                    temporary = manifest_path.with_suffix(".json.tmp")
                    temporary.write_text(json.dumps(manifest), encoding="utf-8")
                    temporary.chmod(0o600)
                    temporary.replace(manifest_path)
                else:
                    observed = json.loads(manifest_path.read_text(encoding="utf-8"))
                    if observed != manifest:
                        if observed.get("host_id") != self.host_id:
                            raise ValueError(
                                "credential owner manifest declares another host"
                            )
                        if observed.get("owner_id") != declaration.owner_id:
                            raise ValueError(
                                "credential owner manifest declares another credential"
                            )
                        if (
                            observed.get("root_device") != root_stat.st_dev
                            or observed.get("root_inode") != root_stat.st_ino
                        ):
                            raise ValueError(
                                "credential owner root was replaced after declaration"
                            )
                        raise ValueError(
                            "credential owner manifest does not match declaration"
                        )
                active_path = owner_directory / "active-lease.json"
                if active_path.exists():
                    raise CredentialOwnerBusy(retry_after_s=1.0)
                lease = CredentialLease(
                    owner_id=declaration.owner_id,
                    host_id=self.host_id,
                    lease_id=str(uuid.uuid4()),
                )
                lease_path = active_path.with_suffix(".json.tmp")
                lease_path.write_text(json.dumps(asdict(lease)), encoding="utf-8")
                lease_path.chmod(0o600)
                lease_path.replace(active_path)
                return lease
        except LockUnavailable as unavailable:
            raise CredentialOwnerBusy(retry_after_s=1.0) from unavailable

    async def release(self, lease: CredentialLease, *, owner_directory: Path) -> None:
        """Remove the durable active-use marker exactly once."""
        _validate_private_root(self.root, self.operator_uid)
        _validate_private_root(owner_directory, self.operator_uid)
        path = owner_directory / "active-lease.json"
        if not path.exists():
            return
        with exclusive_lock(owner_directory / "transaction", timeout_s=0):
            if not path.exists():
                return
            pending = owner_directory / "builder-current.json"
            if pending.exists() or pending.is_symlink():
                raise ValueError("bounded credential delivery is unsettled; ownership retained")
            active = json.loads(path.read_text(encoding="utf-8"))
            if active.get("lease_id") != lease.lease_id:
                raise ValueError("credential lease does not own this active use")
            path.unlink()


@dataclass(frozen=True)
class CredentialProvenance:
    """The only credential facts allowed into workflow state or logs."""

    owner_id: str
    source_kind: str
    credential_mode: CredentialMode
    path_identity: str
    generation: int


@dataclass(frozen=True)
class CredentialLease:
    """The redacted handle returned while one caller owns admission."""

    owner_id: str
    host_id: str
    lease_id: str


@dataclass(frozen=True)
class CredentialCandidate:
    """A candidate path plus redacted generation; its bytes never enter here."""

    path: Path
    generation: int


@dataclass(frozen=True)
class CredentialFinalization:
    """What happened after the current child was fenced."""

    candidate: CredentialCandidate
    result: Any = None
    retained_ownership: bool = False
    fence_error: str = ""
    released_ownership: bool = False


class CredentialFenceFailure(Exception):
    """A process group could not be proved reaped before credential reads."""


async def fence_prior_child_before_candidate(
    reap: Callable[[object], Awaitable[None] | None],
    inspect_candidate: Callable[[CredentialCandidate], Any],
    pid_file: object,
    candidate_path: Path,
    *,
    generation: int,
) -> Any:
    """Run a prior child's fence, and only then inspect its candidate."""
    candidate = CredentialCandidate(path=candidate_path, generation=generation)
    await _invoke_reap(reap, pid_file)
    return await inspect_candidate(candidate)


async def finalize_current_candidate(
    terminate: Callable[[], Awaitable[None] | None],
    prove: Callable[[], Awaitable[None] | None],
    inspect_candidate: Callable[[CredentialCandidate], Any],
    candidate_path: Path,
    *,
    generation: int,
    quarantine: Callable[[CredentialCandidate], None] | None = None,
) -> CredentialFinalization:
    """Terminate, prove death, and only then read the candidate."""
    candidate = CredentialCandidate(path=candidate_path, generation=generation)
    await _invoke_termination(terminate)
    try:
        await _invoke_termination(prove)
    except CredentialFenceFailure as error:
        if quarantine is None:
            raise
        quarantine(candidate)
        return CredentialFinalization(
            candidate=candidate,
            retained_ownership=True,
            fence_error=str(error),
        )
    result = inspect_candidate(candidate)
    if result is not None and hasattr(result, "__await__"):
        result = await result
    if isinstance(result, CredentialFinalization):
        return result
    return CredentialFinalization(
        candidate=candidate,
        result=result,
    )


def quarantine_candidate(
    owner_directory: Path,
    candidate_path: Path,
    *,
    generation: int,
) -> Path:
    """Move an unread candidate out of staging without changing its bytes."""
    quarantine_directory = owner_directory / "quarantine" / str(generation)
    quarantine_directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = quarantine_directory / candidate_path.name
    suffix = 1
    while target.exists():
        target = quarantine_directory / f"{candidate_path.name}.{suffix}"
        suffix += 1
    candidate_path.replace(target)
    return target


@dataclass(frozen=True)
class CredentialOwnerOutcome:
    """The durable, redacted result of processing one candidate intent."""

    action: str
    generation: int
    reason: str | None = None
    path: Path | None = None


@dataclass(frozen=True)
class CredentialRecovery:
    """The durable generation recovery selected and the intents it closed."""

    generation: int
    path: Path
    released_ownership: bool
    quarantined: tuple[str, ...] = ()


class CodexCredentialOwner:
    """Append intent and durable outcomes for one fenced credential candidate."""

    def __init__(
        self,
        *,
        owner_directory: Path,
        declaration: CredentialDeclaration,
        operator_uid: int | None,
    ) -> None:
        self.owner_directory = owner_directory
        self.declaration = declaration
        self.operator_uid = operator_uid

    @property
    def _journal_path(self) -> Path:
        return self.owner_directory / "journal.jsonl"

    def _events(self) -> list[dict[str, Any]]:
        if not self._journal_path.exists():
            return []
        return [
            json.loads(line)
            for line in self._journal_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

    def _append_event(self, event: dict[str, Any]) -> None:
        """Append one redacted event while the owner transaction is held."""
        path = self._journal_path
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        existed = path.exists()
        with path.open("a", encoding="utf-8") as journal:
            if not existed:
                os.fchmod(journal.fileno(), 0o600)
            journal.write(json.dumps(event, sort_keys=True) + "\n")
            journal.flush()
            os.fsync(journal.fileno())

    def _intent_candidate(self, intent_id: str) -> Path:
        if not intent_id or Path(intent_id).name != intent_id:
            raise ValueError("credential owner intent id must be a simple name")
        return (
            self.owner_directory
            / "candidates"
            / "pending"
            / intent_id
            / "auth.json"
        )

    def _release_locked(self, lease: CredentialLease) -> None:
        path = self.owner_directory / "active-lease.json"
        if not path.exists():
            return
        active = json.loads(path.read_text(encoding="utf-8"))
        if active.get("lease_id") != lease.lease_id:
            raise ValueError("credential lease does not own this active use")
        path.unlink()

    async def finalize_intent(
        self,
        lease: CredentialLease,
        intent_id: str,
        candidate: CredentialCandidate,
        *,
        termination: str,
        provider_rejected: bool = False,
        now: datetime,
        release_ownership: bool = True,
    ) -> CredentialFinalization:
        """Finalize once; a bounded workflow may retain its lease until teardown."""
        del now
        durable_candidate = self._intent_candidate(intent_id)
        _validate_private_root(self.owner_directory, self.operator_uid)
        with exclusive_lock(self.owner_directory / "transaction", timeout_s=0):
            if not release_ownership:
                active = json.loads((self.owner_directory / "active-lease.json").read_text())
                if active != asdict(lease):
                    raise ValueError("candidate finalization does not own the active lease")
            events = self._events()
            outcome = next(
                (
                    event
                    for event in events
                    if event.get("intent_id") == intent_id
                    and event.get("kind") in {"committed", "quarantined"}
                ),
                None,
            )
            if outcome is not None:
                if release_ownership:
                    self._release_locked(lease)
                result = CredentialOwnerOutcome(
                    action="commit" if outcome["kind"] == "committed" else outcome["kind"],
                    generation=outcome["generation"],
                    reason=outcome.get("reason"),
                    path=Path(outcome["path"]) if outcome.get("path") else None,
                )
                return CredentialFinalization(
                    candidate=CredentialCandidate(
                        durable_candidate, candidate.generation
                    ),
                    result=result,
                    released_ownership=release_ownership,
                )
            if not any(
                event.get("kind") == "intent" and event.get("intent_id") == intent_id
                for event in events
            ):
                self._append_event(
                    {
                        "kind": "intent",
                        "intent_id": intent_id,
                        "generation": candidate.generation,
                        "termination": termination,
                    }
                )
            if durable_candidate.exists():
                candidate_bytes = durable_candidate.read_bytes()
            else:
                try:
                    candidate_bytes = candidate.path.read_bytes()
                except FileNotFoundError:
                    self._append_event(
                        {
                            "kind": "quarantined",
                            "intent_id": intent_id,
                            "generation": candidate.generation,
                            "reason": CredentialFailure.MISSING_SOURCE.value,
                        }
                    )
                    if release_ownership:
                        self._release_locked(lease)
                    return CredentialFinalization(
                        candidate=CredentialCandidate(
                            durable_candidate, candidate.generation
                        ),
                        result=CredentialOwnerOutcome(
                            action="quarantined",
                            generation=candidate.generation,
                            reason=CredentialFailure.MISSING_SOURCE.value,
                        ),
                        released_ownership=release_ownership,
                    )
                durable_candidate.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                durable_candidate.write_bytes(candidate_bytes)
                durable_candidate.chmod(0o600)
            promoted = self._promoted_intent_locked(intent_id, candidate.generation)
            if promoted is not None:
                self._append_event(
                    {
                        "kind": "committed",
                        "intent_id": intent_id,
                        "generation": candidate.generation,
                        "candidate_sha256": hashlib.sha256(
                            promoted.read_bytes()
                        ).hexdigest(),
                    }
                )
                if release_ownership:
                    self._release_locked(lease)
                return CredentialFinalization(
                    candidate=CredentialCandidate(promoted, candidate.generation),
                    result=CredentialOwnerOutcome(
                        action="commit",
                        generation=candidate.generation,
                        path=promoted,
                    ),
                    released_ownership=release_ownership,
                )
            current = self._current_generation()
            if current is not None and candidate.generation <= current:
                quarantine_directory = (
                    self.owner_directory
                    / "quarantine"
                    / str(candidate.generation)
                    / intent_id
                )
                quarantine_directory.mkdir(mode=0o700, parents=True, exist_ok=True)
                quarantine_path = quarantine_directory / durable_candidate.name
                durable_candidate.replace(quarantine_path)
                reason = "candidate generation is not newer than the committed owner"
                self._append_event(
                    {
                        "kind": "quarantined",
                        "intent_id": intent_id,
                        "generation": candidate.generation,
                        "reason": reason,
                        "path": str(quarantine_path),
                    }
                )
                if release_ownership:
                    self._release_locked(lease)
                return CredentialFinalization(
                    candidate=CredentialCandidate(
                        quarantine_path, candidate.generation
                    ),
                    result=CredentialOwnerOutcome(
                        action="quarantined",
                        generation=candidate.generation,
                        reason=reason,
                        path=quarantine_path,
                    ),
                    released_ownership=release_ownership,
                )
            observed = CredentialDeclaration(
                owner_id=self.declaration.owner_id,
                source_path=durable_candidate,
                generation=candidate.generation,
                provider_result=(
                    CredentialProviderResult.REVOKED
                    if provider_rejected
                    else self.declaration.provider_result
                ),
            )
            validation = validate_codex_credential(
                observed, now=datetime.now(timezone.utc)
            )
            if not validation.admitted:
                quarantine_directory = (
                    self.owner_directory
                    / "quarantine"
                    / str(candidate.generation)
                    / intent_id
                )
                quarantine_directory.mkdir(mode=0o700, parents=True, exist_ok=True)
                quarantine_path = quarantine_directory / durable_candidate.name
                durable_candidate.replace(quarantine_path)
                self._append_event(
                    {
                        "kind": "quarantined",
                        "intent_id": intent_id,
                        "generation": candidate.generation,
                        "reason": validation.refusal,
                        "path": str(quarantine_path),
                    }
                )
                if release_ownership:
                    self._release_locked(lease)
                return CredentialFinalization(
                    candidate=CredentialCandidate(
                        quarantine_path, candidate.generation
                    ),
                    result=CredentialOwnerOutcome(
                        action="quarantined",
                        generation=candidate.generation,
                        reason=validation.refusal,
                        path=quarantine_path,
                    ),
                    released_ownership=release_ownership,
                )

            committed = self._commit_locked(intent_id, candidate, durable_candidate)
            self._append_event(
                {
                    "kind": "committed",
                    "intent_id": intent_id,
                    "generation": candidate.generation,
                    "candidate_sha256": hashlib.sha256(
                        committed.read_bytes()
                    ).hexdigest(),
                }
            )
            if release_ownership:
                self._release_locked(lease)
            return CredentialFinalization(
                candidate=CredentialCandidate(committed, candidate.generation),
                result=CredentialOwnerOutcome(
                    action="commit",
                    generation=candidate.generation,
                    path=committed,
                ),
                released_ownership=release_ownership,
            )

    def _current_generation(self) -> int | None:
        generations = self._committed_generations()
        return generations[0] if generations else None

    def _committed_generations(self) -> list[int]:
        generations = self.owner_directory / "generations"
        if not generations.exists():
            return []
        candidates: list[int] = []
        for path in generations.iterdir():
            if not path.is_dir():
                continue
            try:
                generation = int(path.name)
            except ValueError:
                continue
            if (path / "committed.json").is_file():
                candidates.append(generation)
        return sorted(candidates, reverse=True)

    def _promoted_intent_locked(
        self, intent_id: str, generation: int
    ) -> Path | None:
        target = self.owner_directory / "generations" / str(generation)
        marker = target / "committed.json"
        if not marker.is_file():
            return None
        observed = json.loads(marker.read_text(encoding="utf-8"))
        if observed.get("intent_id") != intent_id:
            raise ValueError("generation was promoted by another credential intent")
        return target / "auth.json"

    def _commit_locked(
        self,
        intent_id: str,
        candidate: CredentialCandidate,
        durable_candidate: Path,
    ) -> Path:
        if self._promoted_intent_locked(intent_id, candidate.generation) is not None:
            return self.owner_directory / "generations" / str(candidate.generation) / "auth.json"
        current = self._current_generation()
        generations = self.owner_directory / "generations"
        generations.mkdir(mode=0o700, parents=True, exist_ok=True)
        staging = generations / f".{candidate.generation}-{intent_id}"
        if staging.exists():
            shutil.rmtree(staging)
        staging.mkdir(mode=0o700)
        staged = staging / "auth.json"
        shutil.copyfile(durable_candidate, staged)
        staged.chmod(0o600)
        marker = staging / "committed.json"
        marker.write_text(
            json.dumps(
                {"generation": candidate.generation, "intent_id": intent_id},
                sort_keys=True,
            ),
            encoding="utf-8",
        )
        marker.chmod(0o600)
        target = generations / str(candidate.generation)
        staging.replace(target)
        return target / "auth.json"

    async def recover(self, seed_path: Path | None, *, now: datetime) -> CredentialRecovery:
        """Close interrupted intents and select the newest locally valid owner."""
        del now
        _validate_private_root(self.owner_directory, self.operator_uid)
        quarantined: list[str] = []
        with exclusive_lock(self.owner_directory / "transaction", timeout_s=0):
            events = self._events()
            outcomes = {
                event.get("intent_id")
                for event in events
                if event.get("kind") in {"committed", "quarantined"}
            }
            for event in events:
                intent_id = event.get("intent_id")
                if event.get("kind") != "intent" or intent_id in outcomes:
                    continue
                candidate = self._intent_candidate(intent_id)
                if not candidate.exists():
                    self._append_event(
                        {
                            "kind": "quarantined",
                            "intent_id": intent_id,
                            "generation": event.get("generation", 0),
                            "reason": CredentialFailure.MISSING_SOURCE.value,
                        }
                    )
                    outcomes.add(intent_id)
                    quarantined.append(intent_id)
                    continue
                self._append_event(
                    {
                        "kind": "quarantined",
                        "intent_id": intent_id,
                        "generation": event.get("generation", 0),
                        "reason": "interrupted intent requires a fresh fenced attempt",
                        "path": str(candidate),
                    }
                )
                outcomes.add(intent_id)
                quarantined.append(intent_id)
            rejected = {
                event.get("generation")
                for event in events
                if event.get("kind") == "provider-rejected"
            }
            selected: tuple[int, Path] | None = None
            for generation in self._committed_generations():
                if generation in rejected:
                    continue
                path = self.owner_directory / "generations" / str(generation) / "auth.json"
                validation = validate_codex_credential(
                    replace(self.declaration, source_path=path, generation=generation),
                    now=datetime.now(timezone.utc),
                )
                if validation.admitted:
                    selected = (generation, path)
                    break
                quarantine_directory = self.owner_directory / "quarantine" / str(generation)
                quarantine_directory.mkdir(mode=0o700, parents=True, exist_ok=True)
                target = quarantine_directory / "generation"
                if target.exists():
                    shutil.rmtree(target)
                (self.owner_directory / "generations" / str(generation)).replace(target)
                self._append_event(
                    {
                        "kind": "quarantined",
                        "intent_id": f"recovery-{generation}",
                        "generation": generation,
                        "reason": validation.refusal,
                        "path": str(target / "auth.json"),
                    }
                )
                quarantined.append(f"recovery-{generation}")
            if selected is not None:
                generation, path = selected
            elif seed_path is not None and seed_path.is_file():
                seed_validation = validate_codex_credential(
                    self.declaration, now=datetime.now(timezone.utc)
                )
                if not seed_validation.admitted:
                    raise ValueError(seed_validation.refusal or "seed is not locally valid")
                generation = self.declaration.generation
                path = seed_path
            else:
                raise ValueError("credential owner recovery has no generation or seed")
            active_path = self.owner_directory / "active-lease.json"
            if active_path.exists():
                active = json.loads(active_path.read_text(encoding="utf-8"))
                self._release_locked(
                    CredentialLease(
                        owner_id=self.declaration.owner_id,
                        host_id=active.get("host_id", ""),
                        lease_id=active.get("lease_id", ""),
                    )
                )
            return CredentialRecovery(
                generation=generation,
                path=path,
                released_ownership=not active_path.exists(),
                quarantined=tuple(quarantined),
            )


@dataclass(frozen=True)
class CredentialBusy:
    """BUSY as data: workflow time, not a blocking activity wait."""

    retry_after_s: float = 1.0


@dataclass(frozen=True)
class CredentialOwnerAdmissionInput:
    """The redacted declaration and host placement needed to resolve one owner."""

    epic_id: str
    node_id: str
    target_repo: str
    deployment_shape: str
    owner_id: str
    source_path: str
    generation: int = 1
    host_id: str = ""
    operator_state_root: str = ""
    operator_uid: int | None = None


@dataclass(frozen=True)
class CredentialOwnerAdmissionResult:
    """BUSY as data; a lease only when admission was granted."""

    lease: CredentialLease | None = None
    busy: CredentialBusy | None = None
    refusal: str | None = None
    owner_directory: str | None = None
    operator_uid: int | None = None


@dataclass(frozen=True)
class CodexOwnerDeclaration:
    """The operator-declared owner placement pinned at epic start."""

    owner_id: str
    source_path: str
    host_id: str
    operator_state_root: str
    operator_uid: int
    generation: int = 1


@dataclass(frozen=True)
class GatewayProgressInput:
    """The redacted identity of one gateway attempt that may keep running."""

    epic_id: str
    node_id: str
    attempt: int
    route: str = "gateway"


@dataclass(frozen=True)
class MixedGatewayInput:
    """One subscription admission and one unrelated gateway attempt."""

    owner: CredentialOwnerAdmissionInput
    gateway: GatewayProgressInput


@dataclass
class CredentialOwnerBusy(Exception):
    """The short owner transaction found another active use."""

    retry_after_s: float = 1.0


def _prepare_private_owner_root(root: Path, operator_uid: int | None) -> None:
    if root.exists() and root.is_symlink():
        raise ValueError("credential owner root must not be a symlink")
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    _validate_private_root(root, operator_uid)


async def _invoke_reap(
    reap: Callable[[object], Awaitable[None] | None], pid_file: object
) -> None:
    """Run one reap/fence callback and preserve its named fence refusal."""
    result = reap(pid_file)
    if result is not None:
        await result


async def _invoke_termination(
    operation: Callable[[], Awaitable[None] | None],
) -> None:
    """Await either an async or an immediate termination/proof step."""
    result = operation()
    if result is not None:
        await result


def _validate_private_root(root: Path, operator_uid: int | None) -> None:
    if root.is_symlink() or not root.is_dir():
        raise ValueError("credential owner root must be a private directory")
    mode = stat.S_IMODE(root.stat().st_mode)
    if mode != 0o700:
        raise ValueError("credential owner root must have 0700 permissions")
    if operator_uid is not None and root.stat().st_uid != operator_uid:
        raise ValueError("credential owner root must be owned by the declared operator identity")


def _validate_admission_request(
    request: CredentialOwnerAdmissionInput,
) -> CredentialDeclaration:
    """Refuse an incomplete owner declaration before touching the filesystem."""
    if request.host_id.strip() == "":
        raise ValueError("credential owner admission requires a host id")
    if request.operator_state_root.strip() == "":
        raise ValueError("credential owner admission requires an operator state root")
    if request.source_path.strip() == "":
        raise ValueError("credential owner admission requires a credential source path")
    if request.operator_uid is None:
        raise ValueError("credential owner admission requires an operator uid")
    if request.generation < 1:
        raise ValueError("credential owner admission requires a generation of at least 1")
    root = Path(request.operator_state_root)
    source = Path(request.source_path)
    if not root.is_absolute() or not source.is_absolute():
        raise ValueError(
            "credential owner admission requires absolute declared paths"
        )
    return CredentialDeclaration(
        owner_id=request.owner_id,
        source_path=source,
        generation=request.generation,
    )


@activity.defn(name="admit_codex_owner")
async def admit_codex_owner(
    request: CredentialOwnerAdmissionInput,
) -> CredentialOwnerAdmissionResult:
    """Resolve and try one declared owner in a short activity transaction."""
    try:
        declaration = _validate_admission_request(request)
    except ValueError as error:
        return CredentialOwnerAdmissionResult(refusal=str(error))
    roots = CredentialOwnerRoots(
        root=Path(request.operator_state_root),
        host_id=request.host_id,
        operator_uid=request.operator_uid,
    )
    declaration = CredentialDeclaration(
        owner_id=request.owner_id,
        source_path=Path(request.source_path),
        generation=request.generation,
    )
    owner = roots.owner_directory(
        declaration,
        epic_id=request.epic_id,
        target_repo=request.target_repo,
        deployment_shape=request.deployment_shape,
    )
    try:
        lease = await roots.admit(owner, declaration)
        return CredentialOwnerAdmissionResult(
            lease=lease,
            owner_directory=str(owner),
            operator_uid=request.operator_uid,
        )
    except CredentialOwnerBusy as busy:
        return CredentialOwnerAdmissionResult(busy=CredentialBusy(busy.retry_after_s))
    except ValueError as error:
        return CredentialOwnerAdmissionResult(refusal=str(error))


@activity.defn(name="release_codex_owner")
async def release_codex_owner(
    request: CredentialOwnerAdmissionResult,
) -> None:
    """Release the durable active-use marker returned by admission."""
    if request.lease is None or request.owner_directory is None:
        return
    owner = Path(request.owner_directory)
    pending = owner / "builder-current.json"
    if pending.exists() or pending.is_symlink():
        raise ApplicationError("bounded credential delivery is unsettled; owner and candidate retained",
                               type="BOUNDED_OWNER_UNSETTLED", non_retryable=True)
    await CredentialOwnerRoots(
        root=owner.parent.parent,
        host_id=request.lease.host_id,
        operator_uid=request.operator_uid,
    ).release(request.lease, owner_directory=owner)


@activity.defn(name="gateway_credential_tick")
async def gateway_credential_tick(request: GatewayProgressInput) -> str:
    """Return the ordinary gateway attempt identity without a credential value."""
    return f"{request.epic_id}:{request.node_id}:{request.attempt}:{request.route}"


@dataclass(frozen=True)
class CredentialReadiness:
    """The offline answer about the observed structure."""

    state: CredentialReadinessState
    reason: str
    access_expires_at: datetime | None = None


@dataclass(frozen=True)
class CodexCredential:
    """A redacted validation result."""

    admitted: bool
    mode: CredentialMode
    readiness: CredentialReadiness
    failure: CredentialFailure | None = None
    refusal: str = ""
    provenance: CredentialProvenance | None = None


def credential_provenance_json(provenance: CredentialProvenance) -> str:
    """Serialize the frozen redacted record without adding credential data."""
    return json.dumps(asdict(provenance), sort_keys=True, separators=(",", ":"))


def _readiness_for_managed(
    data: dict[str, Any], now: datetime
) -> tuple[CredentialFailure | None, CredentialReadiness]:
    tokens = data.get("tokens")
    if not isinstance(tokens, dict):
        return (
            CredentialFailure.MISSING_REFRESH,
            CredentialReadiness(
                state=CredentialReadinessState.LOCALLY_INELIGIBLE,
                reason="missing refresh data",
            ),
        )
    refresh_token = tokens.get("refresh_token")
    if not isinstance(refresh_token, str) or not refresh_token.strip():
        return (
            CredentialFailure.MISSING_REFRESH,
            CredentialReadiness(
                state=CredentialReadinessState.LOCALLY_INELIGIBLE,
                reason="missing or malformed refresh token",
            ),
        )

    id_token = tokens.get("id_token")
    expires_at = _id_token_expiry(id_token)
    if expires_at is not None and expires_at <= now:
        return (
            None,
            CredentialReadiness(
                state=CredentialReadinessState.ELIGIBLE_TO_ATTEMPT_REFRESH,
                reason="expired access with structurally present refresh data",
                access_expires_at=expires_at,
            ),
        )
    return (
        None,
        CredentialReadiness(
            state=CredentialReadinessState.ELIGIBLE,
            reason="managed auth structure is locally refresh-capable",
            access_expires_at=expires_at,
        ),
    )


def _id_token_expiry(id_token: object) -> datetime | None:
    """Read an unverified expiry without retaining or exposing token bytes."""
    if not isinstance(id_token, str):
        return None
    try:
        _, encoded_payload, _ = id_token.split(".", 2)
        encoded_payload += "=" * (-len(encoded_payload) % 4)
        payload = json.loads(base64.urlsafe_b64decode(encoded_payload.encode("ascii")))
        timestamp = int(payload["exp"])
        return datetime.fromtimestamp(timestamp, tz=timezone.utc)
    except (KeyError, TypeError, ValueError, UnicodeError):
        return None


def _failure(
    mode: CredentialMode,
    failure: CredentialFailure,
    reason: str,
) -> CodexCredential:
    return CodexCredential(
        admitted=False,
        mode=mode,
        readiness=CredentialReadiness(
            state=CredentialReadinessState.LOCALLY_INELIGIBLE, reason=reason
        ),
        failure=failure,
        refusal=reason,
    )


def _unsupported(data: dict[str, Any]) -> CodexCredential:
    mode_value = data.get("auth_mode")
    if mode_value in {"apikey", "api_key"}:
        return _failure(
            CredentialMode.API_KEY,
            CredentialFailure.UNSUPPORTED_MODE,
            "API-key mode is not a managed ChatGPT subscription credential",
        )
    if mode_value in {"chatgptAuthTokens", "external-token", "external_token"}:
        return _failure(
            CredentialMode.EXTERNAL_TOKEN,
            CredentialFailure.UNSUPPORTED_MODE,
            "external-token mode is not a managed ChatGPT subscription credential",
        )
    return _failure(
        CredentialMode.UNKNOWN,
        CredentialFailure.UNSUPPORTED_MODE,
        "unsupported auth mode for a managed ChatGPT subscription credential",
    )


def validate_codex_credential(
    declaration: CredentialDeclaration, *, now: datetime
) -> CodexCredential:
    """Validate one declared file and return only redacted records."""
    if not declaration.owner_id.strip():
        raise ValueError("credential declaration requires a non-empty owner id")
    if declaration.generation < 1:
        raise ValueError("credential declaration requires a generation of at least 1")

    path = declaration.source_path
    try:
        if not path.is_file():
            return _failure(
                CredentialMode.UNKNOWN,
                CredentialFailure.MISSING_SOURCE,
                "credential source is missing",
            )
        try:
            raw = path.read_bytes()
        except PermissionError:
            return _failure(
                CredentialMode.UNKNOWN,
                CredentialFailure.INACCESSIBLE_SOURCE,
                "credential source has inaccessible storage",
            )
    except OSError:
        return _failure(
            CredentialMode.UNKNOWN,
            CredentialFailure.INACCESSIBLE_SOURCE,
            "credential source has inaccessible storage",
        )

    try:
        data = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return _failure(
            CredentialMode.UNKNOWN,
            CredentialFailure.MALFORMED_JSON,
            "credential source contains malformed JSON",
        )
    if not isinstance(data, dict):
        return _unsupported({})

    mode = (
        CredentialMode.MANAGED_CHATGPT
        if data.get("auth_mode") == "chatgpt"
        else CredentialMode.UNKNOWN
    )
    if mode is not CredentialMode.MANAGED_CHATGPT:
        return _unsupported(data)

    if declaration.provider_result is CredentialProviderResult.REVOKED:
        return CodexCredential(
            admitted=False,
            mode=mode,
            readiness=CredentialReadiness(
                state=CredentialReadinessState.REVOKED,
                reason="recorded Codex provider result revoked this generation",
            ),
            failure=CredentialFailure.PROVIDER_REVOKED,
            refusal="recorded Codex provider result revoked this generation",
        )

    failure, readiness = _readiness_for_managed(data, now)
    if failure is not None:
        return _failure(mode, failure, readiness.reason)

    path_identity = hashlib.sha256(str(path.absolute()).encode("utf-8")).hexdigest()
    provenance = CredentialProvenance(
        owner_id=declaration.owner_id,
        source_kind="codex-file",
        credential_mode=mode,
        path_identity=path_identity,
        generation=declaration.generation,
    )
    return CodexCredential(
        admitted=True,
        mode=mode,
        readiness=readiness,
        provenance=provenance,
    )


@workflow.defn
class CredentialAdmissionWorkflow:
    """Wait in workflow time for BUSY; never hold an activity open to wait."""

    @workflow.run
    async def run(
        self, request: CredentialOwnerAdmissionInput
    ) -> CredentialOwnerAdmissionResult:
        while True:
            result = await workflow.execute_activity(
                admit_codex_owner,
                request,
                start_to_close_timeout=timedelta(seconds=10),
            )
            if result.lease is not None or result.refusal is not None:
                return result
            await workflow.sleep(timedelta(seconds=result.busy.retry_after_s))


@workflow.defn
class MixedGatewayWorkflow:
    """Progress unrelated gateway work while admission repeats in workflow time."""

    @workflow.run
    async def run(self, request: MixedGatewayInput) -> int:
        admission = await workflow.execute_activity(
            admit_codex_owner,
            request.owner,
            start_to_close_timeout=timedelta(seconds=10),
        )
        if admission.busy is not None:
            gateway_ticks: list[str] = []
            for _ in range(3):
                gateway_ticks.append(
                    await workflow.execute_activity(
                        gateway_credential_tick,
                        request.gateway,
                        start_to_close_timeout=timedelta(seconds=1),
                    )
                )
            return len(gateway_ticks)
        gateway_ticks = []
        while True:
            gateway_ticks.append(
                await workflow.execute_activity(
                    gateway_credential_tick,
                    request.gateway,
                    start_to_close_timeout=timedelta(seconds=1),
                )
            )
            result = await workflow.execute_activity(
                admit_codex_owner,
                request.owner,
                start_to_close_timeout=timedelta(seconds=10),
            )
            if result.lease is not None:
                return len(gateway_ticks)
            if result.refusal is not None:
                raise ApplicationError(result.refusal, type="CREDENTIAL_OWNER_REFUSED")
            await workflow.sleep(timedelta(seconds=result.busy.retry_after_s))
