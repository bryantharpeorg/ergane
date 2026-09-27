"""Fenced credential handback for explicitly bounded builder deliveries only.

The owner retains one workflow lease throughout activity redelivery. A small
private launch record preserves the prior candidate's identity before a new
delivery can seed the same home. An uncertain spawn has no safe automatic reuse.
"""
from dataclasses import asdict, replace
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path

from factory.locking import LockUnavailable, exclusive_lock
from factory.workgraph.builder_allowance import (
    AllowanceOwnerRequest, _read, _write, resolve_owner, validate_owner_binding, valid_token,
)
from factory.workgraph.codex_credential import (
    CodexCredentialOwner, CredentialCandidate, CredentialDeclaration,
    CredentialFenceFailure, CredentialFinalization,
)


class BoundedCredentialLifecycle:
    """One delivery's redacted owner handle; no credential values in state."""

    def __init__(self, root: Path, context, candidate_path: Path):
        validate_owner_binding(root, context)
        declaration = resolve_owner(root, AllowanceOwnerRequest((context.launch_allowance,), context.target_repo))
        self.root, self.context = root, context
        self.lease = context.codex_owner.lease
        self.directory = Path(context.codex_owner.owner_directory)
        self.candidate_path = candidate_path.resolve()
        self.record = self.directory / "builder-current.json"
        self.intent = hashlib.sha256(f"{context.invocation_id}\0{context.session_id}".encode()).hexdigest()
        self.owner = CodexCredentialOwner(owner_directory=self.directory,
            declaration=CredentialDeclaration(declaration.owner_id, Path(declaration.source_path), declaration.generation),
            operator_uid=declaration.operator_uid)

    def _current(self):
        value = _read(self.record)
        if (set(value) != {"version", "lease", "intent", "generation", "candidate_path", "pgid"}
            or type(value["version"]) is not int or value["version"] != 1 or value["lease"] != asdict(self.lease)
            or not valid_token(value["intent"])
            or value["candidate_path"] != str(self.candidate_path)
            or type(value["generation"]) is not int or value["generation"] < 1
            or (value["pgid"] is not None and (type(value["pgid"]) is not int or value["pgid"] <= 1))):
            raise CredentialFenceFailure("bounded prior delivery identity is unavailable")
        return value

    async def recover(self, reap, pids: Path, rejected=lambda: False):
        """Reap the recorded prior child before inspecting or replacing auth."""
        if self.record.exists() or self.record.is_symlink():
            value = self._current()
            from factory.workgraph.adapter import _read_pgid
            if value["pgid"] is None or _read_pgid(pids) != value["pgid"]:
                raise CredentialFenceFailure("bounded prior spawn cannot be proved; owner retained")
            await reap(pids)
            outcome = await self._finish(value, termination="interrupted", provider_rejected=rejected())
            if outcome.retained_ownership:
                raise CredentialFenceFailure(outcome.fence_error)
        else:
            await reap(pids)

    def arm(self):
        """Record intent before spawn, after allowance reservation and seeding."""
        with exclusive_lock(self.directory / "transaction", timeout_s=0):
            validate_owner_binding(self.root, self.context)
            if self.record.exists() or self.record.is_symlink():
                raise CredentialFenceFailure("bounded credential delivery is already active")
            _write(self.record, dict(version=1, lease=asdict(self.lease), intent=self.intent,
                generation=(self.owner._current_generation() or 0) + 1,
                candidate_path=str(self.candidate_path), pgid=None))

    def spawned(self, pgid: int, pids: Path):
        with exclusive_lock(self.directory / "transaction", timeout_s=0):
            value = self._current()
            if value["intent"] != self.intent:
                raise CredentialFenceFailure("bounded spawn identity changed")
            from factory.workgraph.adapter import _write_pid_file
            _write_pid_file(pids, pgid)
            _write(self.record, {**value, "pgid": pgid})

    def clear_pid(self, pids: Path, pgid: int):
        from factory.workgraph.adapter import _clear_pid_file
        with exclusive_lock(self.directory / "transaction", timeout_s=0):
            _clear_pid_file(pids, expected_pgid=pgid)

    async def finish(self, candidate: CredentialCandidate, *, termination: str, provider_rejected: bool = False):
        """Called only behind the adapter's existing whole-process-group fence."""
        try:
            validate_owner_binding(self.root, self.context)
            value = self._current()
            if value["intent"] != self.intent or candidate.path.resolve() != self.candidate_path:
                raise CredentialFenceFailure("bounded finalization identity changed")
            return await self._finish(value, termination=termination, provider_rejected=provider_rejected)
        except (OSError, ValueError, LockUnavailable, CredentialFenceFailure):
            return CredentialFinalization(candidate, retained_ownership=True,
                fence_error="bounded credential finalization unavailable; owner retained")

    async def _finish(self, value, *, termination: str, provider_rejected: bool = False):
        result = await self.owner.finalize_intent(self.lease, value["intent"],
            CredentialCandidate(self.candidate_path, value["generation"]),
            termination=termination, now=datetime.now(timezone.utc), release_ownership=False,
            provider_rejected=provider_rejected)
        if result.result.action != "commit":
            return replace(result, retained_ownership=True,
                           fence_error="bounded credential candidate quarantined; owner retained")
        # A redelivered worker may replay this committed journal intent and
        # arm a newer launch before the old worker resumes here. Cleanup must
        # compare the entire marker under the same lock used by arm/spawn.
        with exclusive_lock(self.directory / "transaction", timeout_s=0):
            validate_owner_binding(self.root, self.context)
            if self._current() != value:
                raise CredentialFenceFailure("bounded finalization was superseded; owner retained")
            self.record.unlink()
            parent = os.open(self.directory, os.O_DIRECTORY | os.O_RDONLY)
            try:
                os.fsync(parent)
            finally:
                os.close(parent)
        return result
