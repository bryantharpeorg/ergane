"""US3 of 180: one durable terminal result for an absent fenced candidate."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from factory.workgraph.codex_credential import (
    CredentialCandidate,
    CredentialDeclaration,
    CredentialLease,
    CodexCredentialOwner,
)

NOW = datetime(2026, 9, 12, 12, 0, tzinfo=timezone.utc)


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

    journal = (
        owner.owner_directory / "journal.jsonl"
    ).read_text(encoding="utf-8").splitlines()
    events = [json.loads(line) for line in journal]
    terminal = events[-1]
    assert result.result.action == "quarantined"
    assert result.result.generation == 2
    assert result.result.reason == "missing-source"
    assert result.result.path is None
    assert result.released_ownership is True
    assert [event["kind"] for event in events[-2:]] == ["intent", "quarantined"]
    assert "candidate_sha256" not in events[-2]
    assert terminal["reason"] == "missing-source"
    assert "path" not in terminal
    assert not (owner.owner_directory / "candidates" / "pending" / "missing").exists()
    assert not (owner.owner_directory / "generations" / "2").exists()
    assert (owner.owner_directory / "generations" / "1" / "auth.json").read_text(
        encoding="utf-8"
    ) == json.dumps(managed_auth())
    assert not (owner.owner_directory / "active-lease.json").exists()
