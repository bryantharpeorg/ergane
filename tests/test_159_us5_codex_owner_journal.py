"""US5 of 159: one durable refresh generation across every termination path."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from factory.workgraph.adapter import finalize_current_candidate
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


async def owner_for(tmp_path: Path, generation: int = 1) -> tuple[CodexCredentialOwner, CredentialLease]:
    declaration = CredentialDeclaration(
        owner_id="codex-factory",
        source_path=tmp_path / "operator-auth.json",
        generation=generation,
    )
    owner = CodexCredentialOwner(
        owner_directory=tmp_path / "operator-state" / "host-a" / "codex-factory",
        declaration=declaration,
        operator_uid=None,
    )
    owner.owner_directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    lease = CredentialLease(
        owner_id=declaration.owner_id,
        host_id="host-a",
        lease_id="lease-1",
    )
    return owner, lease


@pytest.mark.parametrize("termination", ["normal", "failure", "timeout", "cancelled"])
async def test_fenced_candidate_promotes_before_release(
    tmp_path: Path,
    termination: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Every fenced termination promotes once, then releases the owner."""
    owner, lease = await owner_for(tmp_path)
    candidate = owner.owner_directory / "staging" / "intent-1" / "auth.json"
    candidate.parent.mkdir(parents=True, exist_ok=True)
    candidate.write_text(json.dumps(managed_auth()), encoding="utf-8")
    calls: list[str] = []

    async def terminate() -> None:
        calls.append("terminate")

    async def prove() -> None:
        calls.append("prove")

    async def inspect(observed: CredentialCandidate) -> object:
        calls.append("candidate")
        assert observed.path == candidate
        return await owner.finalize_intent(
            lease,
            "intent-1",
            observed,
            termination=termination,
            now=NOW,
        )

    result = await finalize_current_candidate(
        terminate,
        prove,
        inspect,
        candidate,
        generation=2,
    )

    assert calls == ["terminate", "prove", "candidate"]
    committed = owner.owner_directory / "generations" / "2" / "auth.json"
    assert committed.read_text(encoding="utf-8") == candidate.read_text(encoding="utf-8")
    assert result.result.action == "commit"
    assert result.result.generation == 2
    assert result.released_ownership is True
    assert not (owner.owner_directory / "active-lease.json").exists()
    journal = (owner.owner_directory / "journal.jsonl").read_text(encoding="utf-8")
    assert [json.loads(line)["kind"] for line in journal.splitlines()] == [
        "intent",
        "committed",
    ]
