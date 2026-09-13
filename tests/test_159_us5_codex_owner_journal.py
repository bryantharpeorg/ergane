"""US5 of 159: one durable refresh generation across every termination path."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

import pytest

from factory.workgraph.adapter import finalize_current_candidate
from factory.workgraph.codex_credential import (
    DENIED_REFRESH_NETWORK_METHODS,
    CredentialCandidate,
    CredentialDeclaration,
    CredentialLease,
    CodexCredentialOwner,
)

NOW = datetime(2026, 9, 12, 12, 0, tzinfo=timezone.utc)
REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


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


def test_refresh_network_seam_is_denied_and_source_guarded() -> None:
    """Only the Codex child performs refresh; Ergane performs no HTTP refresh."""
    source = (REPOSITORY_ROOT / "factory/workgraph/codex_credential.py").read_text(
        encoding="utf-8"
    )
    for marker in (
        "import httpx",
        "import urllib",
        "import socket",
        "import requests",
        "oauth/refresh",
        "token.refresh",
        "requests.post",
        "urlopen(",
    ):
        assert marker not in source
    assert DENIED_REFRESH_NETWORK_METHODS == (
        "httpx",
        "requests",
        "urllib",
        "socket",
    )


async def test_replayed_committed_intent_commits_and_releases_once(
    tmp_path: Path,
) -> None:
    """A crash after atomic promotion replays to one journal outcome."""
    owner, lease = await owner_for(tmp_path)
    await commit_generation(owner, lease, "generation-1", managed_auth(), 1)
    intent_id = "promoted-before-journal"
    durable = owner.owner_directory / "candidates" / "pending" / intent_id / "auth.json"
    durable.parent.mkdir(parents=True, exist_ok=True)
    durable.write_text(json.dumps(managed_auth()), encoding="utf-8")
    owner._append_event(
        {
            "kind": "intent",
            "intent_id": intent_id,
            "generation": 2,
            "termination": "timeout",
        }
    )
    generation = owner.owner_directory / "generations" / "2"
    generation.mkdir(mode=0o700, parents=True)
    shutil.copyfile(durable, generation / "auth.json")
    marker = generation / "committed.json"
    marker.write_text(
        json.dumps({"generation": 2, "intent_id": intent_id}), encoding="utf-8"
    )
    write_active_lease(owner, lease)

    first = await owner.finalize_intent(
        lease,
        intent_id,
        CredentialCandidate(durable, 2),
        termination="timeout",
        now=NOW,
    )
    second = await owner.finalize_intent(
        lease,
        intent_id,
        CredentialCandidate(durable, 2),
        termination="timeout",
        now=NOW,
    )

    kinds = [
        json.loads(line)["kind"]
        for line in (owner.owner_directory / "journal.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    assert first.result.action == "commit"
    assert second.result.action == "commit"
    assert kinds == ["intent", "committed", "intent", "committed"]
    assert owner._current_generation() == 2
    assert not (owner.owner_directory / "active-lease.json").exists()


async def test_replayed_invalid_intent_quarantines_once(tmp_path: Path) -> None:
    """A replayed provider rejection moves one file and releases once."""
    owner, lease = await owner_for(tmp_path)
    await commit_generation(owner, lease, "generation-1", managed_auth(), 1)
    write_active_lease(owner, lease)
    candidate = owner.owner_directory / "staging" / "rejected" / "auth.json"
    candidate.parent.mkdir(parents=True, exist_ok=True)
    candidate.write_text(json.dumps(managed_auth()), encoding="utf-8")

    first = await owner.finalize_intent(
        lease,
        "rejected",
        CredentialCandidate(candidate, 2),
        termination="failure",
        provider_rejected=True,
        now=NOW,
    )
    quarantine_path = first.result.path
    candidate.unlink(missing_ok=True)
    write_active_lease(owner, lease)
    second = await owner.finalize_intent(
        lease,
        "rejected",
        CredentialCandidate(candidate, 2),
        termination="failure",
        provider_rejected=True,
        now=NOW,
    )

    kinds = [
        json.loads(line)["kind"]
        for line in (owner.owner_directory / "journal.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    assert first.result.action == "quarantined"
    assert second.result.action == "quarantined"
    assert second.result.path == quarantine_path
    assert kinds == ["intent", "committed", "intent", "quarantined"]
    assert len(list((owner.owner_directory / "quarantine" / "2" / "rejected").iterdir())) == 1
    assert not (owner.owner_directory / "active-lease.json").exists()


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


async def test_crash_after_intent_recovers_the_last_valid_generation(
    tmp_path: Path,
) -> None:
    """A journaled-but-unprocessed intent cannot make recovery use the seed."""
    owner, lease = await owner_for(tmp_path)
    await commit_generation(owner, lease, "generation-1", managed_auth(), 1)
    seed = owner.owner_directory.parent / "bootstrap-auth.json"
    seed.write_text(json.dumps(managed_auth()), encoding="utf-8")
    write_active_lease(owner, lease)
    owner._append_event(
        {
            "kind": "intent",
            "intent_id": "interrupted-1",
            "generation": 2,
            "termination": "timeout",
        }
    )

    recovery = await owner.recover(seed, now=NOW)

    assert recovery.generation == 1
    assert recovery.path == owner.owner_directory / "generations" / "1" / "auth.json"
    assert recovery.released_ownership is True
    assert recovery.quarantined == ("interrupted-1",)
    assert not (
        owner.owner_directory / "generations" / "1" / "bootstrap-auth.json"
    ).exists()
    assert not (owner.owner_directory / "generations" / "2").exists()
    assert not (owner.owner_directory / "active-lease.json").exists()


@pytest.mark.parametrize(
    ("payload", "provider_rejected", "generation", "expected"),
    [
        (b"{not-json", False, 2, "malformed JSON"),
        ({"auth_mode": "apikey"}, False, 2, "API-key mode"),
        (managed_auth(), True, 2, "provider result revoked"),
    ],
)
async def test_invalid_candidates_are_quarantined_and_retain_generation(
    tmp_path: Path,
    payload: dict[str, object] | bytes,
    provider_rejected: bool,
    generation: int,
    expected: str,
) -> None:
    """A newest invalid candidate never replaces the prior valid owner."""
    owner, lease = await owner_for(tmp_path)
    await commit_generation(owner, lease, "generation-1", managed_auth(), 1)
    write_active_lease(owner, lease)
    candidate = owner.owner_directory / "staging" / "invalid" / "auth.json"
    candidate.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, bytes):
        candidate.write_bytes(payload)
    else:
        candidate.write_text(json.dumps(payload), encoding="utf-8")

    result = await owner.finalize_intent(
        lease,
        "invalid",
        CredentialCandidate(candidate, generation),
        termination="normal",
        provider_rejected=provider_rejected,
        now=NOW,
    )

    assert result.result.action == "quarantined"
    assert result.result.reason is not None and expected in result.result.reason
    assert result.result.path is not None
    assert result.result.path.read_bytes() == candidate.read_bytes()
    assert owner._current_generation() == 1
    assert not (owner.owner_directory / "generations" / "2").exists()
    assert not (owner.owner_directory / "active-lease.json").exists()


async def test_stale_candidate_is_quarantined_and_retains_generation(
    tmp_path: Path,
) -> None:
    """An older candidate is not promoted over a newer durable owner."""
    owner, lease = await owner_for(tmp_path)
    await commit_generation(owner, lease, "generation-2", managed_auth(), 2)
    write_active_lease(owner, lease)
    candidate = owner.owner_directory / "staging" / "stale" / "auth.json"
    candidate.parent.mkdir(parents=True, exist_ok=True)
    candidate.write_text(json.dumps(managed_auth()), encoding="utf-8")

    result = await owner.finalize_intent(
        lease,
        "stale",
        CredentialCandidate(candidate, 1),
        termination="normal",
        now=NOW,
    )

    assert result.result.action == "quarantined"
    assert "not newer" in result.result.reason
    assert owner._current_generation() == 2
    assert not (owner.owner_directory / "generations" / "1").exists()
    assert not (owner.owner_directory / "active-lease.json").exists()


async def test_recovery_skips_provider_rejected_newest_generation(
    tmp_path: Path,
) -> None:
    """Durable provider status, not file structure, selects recovery."""
    owner, lease = await owner_for(tmp_path)
    await commit_generation(owner, lease, "generation-1", managed_auth(), 1)
    await commit_generation(owner, lease, "generation-2", managed_auth(), 2)
    owner._append_event(
        {
            "kind": "provider-rejected",
            "intent_id": "generation-2-attempt",
            "generation": 2,
        }
    )

    recovery = await owner.recover(None, now=NOW)

    assert recovery.generation == 1
    assert recovery.path == owner.owner_directory / "generations" / "1" / "auth.json"


async def test_recovery_quarantines_malformed_newest_generation(
    tmp_path: Path,
) -> None:
    """Recovery scans backward and quarantines an invalid committed generation."""
    owner, lease = await owner_for(tmp_path)
    await commit_generation(owner, lease, "generation-1", managed_auth(), 1)
    await commit_generation(owner, lease, "generation-2", managed_auth(), 2)
    generation = owner.owner_directory / "generations" / "3"
    generation.mkdir(mode=0o700)
    (generation / "auth.json").write_bytes(b"{not-json")
    marker = generation / "committed.json"
    marker.write_text(
        json.dumps({"generation": 3, "intent_id": "generation-3"}),
        encoding="utf-8",
    )

    recovery = await owner.recover(None, now=NOW)

    assert recovery.generation == 2
    assert recovery.path == owner.owner_directory / "generations" / "2" / "auth.json"
    quarantined = list((owner.owner_directory / "quarantine" / "3").iterdir())
    assert len(quarantined) == 1
    assert (quarantined[0] / "auth.json").read_bytes() == b"{not-json"
    assert not generation.exists()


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
