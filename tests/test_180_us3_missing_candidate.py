"""US3 of 180: one durable terminal result for an absent fenced candidate."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from dataclasses import dataclass
from pathlib import Path

import pytest

from factory.workgraph.codex_credential import (
    CredentialCandidate,
    CredentialDeclaration,
    CredentialLease,
    CodexCredentialOwner,
)

NOW = datetime(2026, 9, 14, 12, 0, tzinfo=timezone.utc)


def managed_auth() -> dict[str, object]:
    return {
        "auth_mode": "chatgpt",
        "OPENAI_API_KEY": None,
        "tokens": {
            "access_token": "synthetic-access-token",
            "refresh_token": "synthetic-refresh-token",
            "account_id": "synthetic-account-id",
        },
        "last_refresh": NOW.isoformat(),
    }


async def owner_for(tmp_path: Path) -> tuple[CodexCredentialOwner, CredentialLease]:
    declaration = CredentialDeclaration(
        owner_id="codex-factory",
        source_path=tmp_path / "operator-auth.json",
        generation=1,
    )
    owner = CodexCredentialOwner(
        owner_directory=tmp_path / "operator-state" / "host-a" / "codex-factory",
        declaration=declaration,
        operator_uid=None,
    )
    owner.owner_directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    return owner, CredentialLease(
        owner_id=declaration.owner_id,
        host_id="host-a",
        lease_id="lease-1",
    )


def write_active_lease(owner: CodexCredentialOwner, lease: CredentialLease) -> None:
    path = owner.owner_directory / "active-lease.json"
    path.write_text(json.dumps(vars(lease)), encoding="utf-8")
    path.chmod(0o600)


async def commit_generation(
    owner: CodexCredentialOwner,
    lease: CredentialLease,
    intent_id: str,
    payload: dict[str, object],
    generation: int,
) -> None:
    candidate = owner.owner_directory / "staging" / intent_id / "auth.json"
    candidate.parent.mkdir(parents=True, exist_ok=True)
    candidate.write_text(json.dumps(payload), encoding="utf-8")
    write_active_lease(owner, lease)
    result = await owner.finalize_intent(
        lease,
        intent_id,
        CredentialCandidate(candidate, generation),
        termination="normal",
        now=NOW,
    )
    assert result.result.action == "commit"


async def assert_missing_terminal(
    owner: CodexCredentialOwner,
    result: object,
    generation: int,
) -> None:
    assert result.result.action == "quarantined"
    assert result.result.generation == generation
    assert result.result.reason == "missing-source"
    assert result.result.path is None
    assert result.released_ownership is True
    journal = (owner.owner_directory / "journal.jsonl").read_text(
        encoding="utf-8"
    ).splitlines()
    events = [json.loads(line) for line in journal]
    intent = [event for event in events if event["kind"] == "intent"][-1]
    terminal = [event for event in events if event["kind"] == "quarantined"][-1]
    assert intent["generation"] == generation
    assert "candidate_sha256" not in intent
    assert terminal["generation"] == generation
    assert terminal["reason"] == "missing-source"
    assert "path" not in terminal
    assert not (
        owner.owner_directory / "candidates" / "pending" / intent["intent_id"]
    ).exists()
    assert not (owner.owner_directory / "generations" / str(generation)).exists()
    assert not (owner.owner_directory / "active-lease.json").exists()


async def test_absent_candidate_records_one_terminal_missing_source(
    tmp_path: Path,
) -> None:
    """An absent fenced candidate terminalizes before the lease is released."""
    owner, lease = await owner_for(tmp_path)
    await commit_generation(owner, lease, "generation-1", managed_auth(), 1)
    write_active_lease(owner, lease)
    candidate = owner.owner_directory / "staging" / "missing" / "auth.json"

    result = await owner.finalize_intent(
        lease,
        "missing",
        CredentialCandidate(candidate, 2),
        termination="failure",
        now=NOW,
    )

    await assert_missing_terminal(owner, result, 2)


async def test_raced_candidate_uses_byte_capture_not_exists(
    tmp_path: Path,
) -> None:
    """A stale positive observation cannot turn disappearance into a commit."""
    owner, lease = await owner_for(tmp_path)
    await commit_generation(owner, lease, "generation-1", managed_auth(), 1)
    write_active_lease(owner, lease)
    observed = owner.owner_directory / "staging" / "vanishing" / "auth.json"
    observed.parent.mkdir(parents=True, exist_ok=True)
    observed.write_text(json.dumps(managed_auth()), encoding="utf-8")
    assert observed.exists()
    observed.unlink()

    result = await owner.finalize_intent(
        lease,
        "raced",
        CredentialCandidate(observed, 2),
        termination="failure",
        now=NOW,
    )

    await assert_missing_terminal(owner, result, 2)


@dataclass(frozen=True)
class CaptureRacePath:
    """A positive observation cannot be reused after byte capture."""

    path: Path

    def exists(self) -> bool:
        return True

    def read_bytes(self) -> bytes:
        captured = self.path.read_bytes()
        self.path.unlink()
        return captured

    def __fspath__(self) -> str:
        return str(self.path)


async def test_persistence_uses_the_single_captured_buffer(tmp_path: Path) -> None:
    """An exists-then-copy seam fails after capture, while one capture persists."""
    owner, lease = await owner_for(tmp_path)
    await commit_generation(owner, lease, "generation-1", managed_auth(), 1)
    write_active_lease(owner, lease)
    observed = owner.owner_directory / "staging" / "capture-race" / "auth.json"
    observed.parent.mkdir(parents=True, exist_ok=True)
    observed.write_text(json.dumps(managed_auth()), encoding="utf-8")
    candidate = CaptureRacePath(observed)

    result = await owner.finalize_intent(
        lease,
        "capture-race",
        CredentialCandidate(candidate, 2),
        termination="normal",
        now=NOW,
    )

    committed = owner.owner_directory / "generations" / "2" / "auth.json"
    assert result.result.action == "commit"
    assert result.result.generation == 2
    assert committed.read_bytes() == json.dumps(managed_auth()).encode("utf-8")
    assert not observed.exists()
    assert not (owner.owner_directory / "active-lease.json").exists()


@pytest.mark.parametrize("crash_after", ["before-intent", "after-intent", "before-terminal", "after-terminal"])
async def test_missing_candidate_crashes_recover_once(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    crash_after: str,
) -> None:
    """Crashes around the journal writes converge to one terminal outcome."""
    owner, lease = await owner_for(tmp_path)
    await commit_generation(owner, lease, "generation-1", managed_auth(), 1)
    write_active_lease(owner, lease)
    candidate = owner.owner_directory / "staging" / "missing" / "auth.json"
    original_append = owner._append_event
    appended = 0

    def crash_on_durable_write(event: dict[str, object]) -> None:
        nonlocal appended
        if appended == 0 and crash_after == "before-intent":
            raise RuntimeError("injected crash before intent")
        original_append(event)
        appended += 1
        if crash_after == "after-intent" and appended == 1:
            raise RuntimeError("injected crash after intent")
        if crash_after == "before-terminal" and appended == 1:
            raise RuntimeError("injected crash before terminal")
        if crash_after == "after-terminal" and appended == 2:
            raise RuntimeError("injected crash after terminal")

    monkeypatch.setattr(owner, "_append_event", crash_on_durable_write)
    try:
        await owner.finalize_intent(
            lease,
            "missing",
            CredentialCandidate(candidate, 2),
            termination="failure",
            now=NOW,
        )
    except RuntimeError as error:
        assert "injected crash" in str(error)
    else:
        raise AssertionError("crash injection did not interrupt finalization")

    fresh_owner, _ = await owner_for(tmp_path)
    recovery = await fresh_owner.recover(None, now=NOW)
    replay = await fresh_owner.finalize_intent(
        lease,
        "missing",
        CredentialCandidate(candidate, 2),
        termination="failure",
        now=NOW,
    )

    await assert_missing_terminal(fresh_owner, replay, 2)
    terminal_events = [
        json.loads(line)
        for line in (fresh_owner.owner_directory / "journal.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if json.loads(line)["kind"] == "quarantined"
    ]
    assert recovery.released_ownership is True
    assert recovery.generation == 1
    assert recovery.path == fresh_owner.owner_directory / "generations" / "1" / "auth.json"
    assert len(terminal_events) == 1
    assert terminal_events[0]["reason"] == "missing-source"
    assert "path" not in terminal_events[0]
    assert (fresh_owner.owner_directory / "generations" / "1" / "auth.json").read_text(
        encoding="utf-8"
    ) == json.dumps(managed_auth())


async def test_old_committed_intent_replays_without_regression(tmp_path: Path) -> None:
    """An older committed generation replays without moving the selection back."""
    owner, lease = await owner_for(tmp_path)
    await commit_generation(owner, lease, "generation-1", managed_auth(), 1)
    await commit_generation(owner, lease, "generation-2", managed_auth(), 2)
    write_active_lease(owner, lease)
    candidate = owner.owner_directory / "staging" / "generation-1" / "auth.json"

    replay = await owner.finalize_intent(
        lease,
        "generation-1",
        CredentialCandidate(candidate, 1),
        termination="normal",
        now=NOW,
    )

    assert replay.result.action == "commit"
    assert replay.result.generation == 1
    assert replay.released_ownership is True
    current = owner.owner_directory / "generations" / "2"
    assert json.loads((current / "committed.json").read_text(encoding="utf-8")) == {
        "generation": 2,
        "intent_id": "generation-2",
    }
    assert (current / "auth.json").read_text(encoding="utf-8") == json.dumps(
        managed_auth()
    )
    assert owner._current_generation() == 2
    assert not (owner.owner_directory / "active-lease.json").exists()


async def test_external_token_candidate_quarantines_without_secrets(
    tmp_path: Path,
) -> None:
    """A locally ineligible token shape keeps the quarantine contract redacted."""
    owner, lease = await owner_for(tmp_path)
    await commit_generation(owner, lease, "generation-1", managed_auth(), 1)
    write_active_lease(owner, lease)
    candidate = owner.owner_directory / "staging" / "external" / "auth.json"
    candidate.parent.mkdir(parents=True, exist_ok=True)
    candidate.write_text(
        json.dumps(
            {
                "auth_mode": "external-token",
                "CODEX_ACCESS_TOKEN": "synthetic-external-token-value",
            }
        ),
        encoding="utf-8",
    )

    result = await owner.finalize_intent(
        lease,
        "external",
        CredentialCandidate(candidate, 2),
        termination="normal",
        now=NOW,
    )

    assert result.result.action == "quarantined"
    assert result.result.reason is not None
    assert "external-token" in result.result.reason
    assert result.result.generation == 2
    assert owner._current_generation() == 1
    journal = (owner.owner_directory / "journal.jsonl").read_text(encoding="utf-8")
    assert "synthetic-external-token-value" not in journal
    quarantine_path = result.result.path
    assert quarantine_path is not None
    assert quarantine_path.read_text(encoding="utf-8") == candidate.read_text(
        encoding="utf-8"
    )
    assert not (owner.owner_directory / "active-lease.json").exists()
