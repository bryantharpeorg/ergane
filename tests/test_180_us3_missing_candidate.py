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
