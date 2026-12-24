"""US1 of 159: only structurally eligible managed ChatGPT state is admitted.

Every fixture below is synthetic and every result is redacted. The parser may
read credential bytes, but no token, credential JSON, or operator home path is
allowed to leave that file-copy boundary.
"""

from __future__ import annotations

import base64
import json
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator

import pytest

from factory.workgraph.codex_credential import (
    CredentialDeclaration,
    CredentialFailure,
    CredentialMode,
    CredentialProviderResult,
    CredentialReadinessState,
    credential_provenance_json,
    validate_codex_credential,
)
from factory.workgraph.adapter import (
    CODEX_HOME_ENV,
    CodexAdapter,
    discover_codex_credential,
)
from factory.supervision.units import CODEX_BOOTSTRAP_SOURCE_ENV, CODEX_OWNER_PATH_ENV
from factory.workgraph.models import AttemptContext

NOW = datetime(2026, 9, 12, 12, 0, 0, tzinfo=timezone.utc)
OWNER_ID = "codex-factory"
GENERATION = 17


@pytest.fixture(scope="module", autouse=True)
def host_with_its_own_codex_deployment(
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[None]:
    """A host whose shell declares a managed credential of its own.

    The declaration outranks `CODEX_HOME`, so on such a host a test that sets
    only `CODEX_HOME` reads the host's credential instead of the one it planted.
    Declaring one here makes that visible on every host; it is as synthetic as
    the rest.
    """
    host = tmp_path_factory.mktemp("host-codex-deployment")
    source = declaration(host, managed_payload(refresh_token="synthetic-host-refresh-token"))
    with pytest.MonkeyPatch.context() as environment:
        environment.setenv(CODEX_BOOTSTRAP_SOURCE_ENV, str(source.source_path))
        environment.setenv(CODEX_OWNER_PATH_ENV, str(host / "owner"))
        yield


@pytest.fixture(autouse=True)
def worker_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every test here plants its own credential; none may discover the host's."""
    for name in (CODEX_HOME_ENV, CODEX_BOOTSTRAP_SOURCE_ENV, CODEX_OWNER_PATH_ENV):
        monkeypatch.delenv(name, raising=False)


def _encode_expiry(expires_at: datetime) -> str:
    """Encode an expiry the way Codex records it, without a real token."""
    payload = base64.urlsafe_b64encode(
        json.dumps({"exp": int(expires_at.timestamp())}).encode("utf-8")
    ).decode("ascii").rstrip("=")
    return f"synthetic-id-token.{payload}.synthetic-signature"


def managed_payload(
    *,
    refresh_token: str = "synthetic-refresh-token",
    expires_at: datetime | None = None,
) -> dict[str, object]:
    id_token = _encode_expiry(expires_at or NOW + timedelta(hours=1))
    tokens = {
        "id_token": id_token,
        "access_token": "synthetic-access-token",
        "refresh_token": refresh_token,
        "account_id": "synthetic-account-id",
    }
    return {
        "auth_mode": "chatgpt",
        "OPENAI_API_KEY": None,
        "tokens": tokens,
        "last_refresh": (NOW - timedelta(days=1)).isoformat(),
    }


def declaration(tmp_path: Path, payload: dict[str, object] | bytes | str) -> CredentialDeclaration:
    path = tmp_path / "auth.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, bytes):
        path.write_bytes(payload)
    else:
        path.write_text(json.dumps(payload), encoding="utf-8")
    return CredentialDeclaration(
        owner_id=OWNER_ID,
        source_path=path,
        generation=GENERATION,
    )


def assert_no_secret_or_home(
    values: object,
    *,
    path: Path,
    forbidden: tuple[str, ...],
) -> None:
    flattened = json.dumps(asdict(values) if isinstance(values, tuple) else str(values))
    assert str(path) not in flattened
    assert str(path.parent) not in flattened
    for value in forbidden:
        assert value not in flattened


def test_managed_chatgpt_shape_is_admitted_locally(tmp_path: Path) -> None:
    source = declaration(tmp_path, managed_payload())
    credential = validate_codex_credential(source, now=NOW)

    assert credential.admitted is True
    assert credential.failure is None
    assert credential.mode == CredentialMode.MANAGED_CHATGPT
    assert credential.readiness.state == CredentialReadinessState.ELIGIBLE
    assert credential.readiness.reason == "managed auth structure is locally refresh-capable"
    assert credential.readiness.access_expires_at is not None


def test_api_key_mode_is_refused_by_name_without_exposing_the_key(
    tmp_path: Path,
) -> None:
    source = declaration(
        tmp_path,
        {"auth_mode": "apikey", "OPENAI_API_KEY": "synthetic-api-key-value"},
    )
    credential = validate_codex_credential(source, now=NOW)

    assert credential.admitted is False
    assert credential.mode == CredentialMode.API_KEY
    assert credential.failure == CredentialFailure.UNSUPPORTED_MODE
    assert "API-key" in credential.refusal
    assert_no_secret_or_home(
        credential,
        path=source.source_path,
        forbidden=("synthetic-api-key-value",),
    )


def test_external_token_mode_is_refused_by_name(tmp_path: Path) -> None:
    source = declaration(
        tmp_path,
        {
            "auth_mode": "external-token",
            "CODEX_ACCESS_TOKEN": "synthetic-external-token-value",
        },
    )
    credential = validate_codex_credential(source, now=NOW)

    assert credential.admitted is False
    assert credential.mode == CredentialMode.EXTERNAL_TOKEN
    assert credential.failure == CredentialFailure.UNSUPPORTED_MODE
    assert "external-token" in credential.refusal
    assert_no_secret_or_home(
        credential,
        path=source.source_path,
        forbidden=("synthetic-external-token-value",),
    )


def test_malformed_json_is_refused_by_name(tmp_path: Path) -> None:
    source = declaration(tmp_path, b"{not-json")
    credential = validate_codex_credential(source, now=NOW)

    assert credential.admitted is False
    assert credential.mode == CredentialMode.UNKNOWN
    assert credential.failure == CredentialFailure.MALFORMED_JSON
    assert "malformed JSON" in credential.refusal


def test_missing_refresh_data_is_refused_locally(tmp_path: Path) -> None:
    payload = managed_payload()
    del payload["tokens"]  # type: ignore[misc]
    source = declaration(tmp_path, payload)
    credential = validate_codex_credential(source, now=NOW)

    assert credential.admitted is False
    assert credential.mode == CredentialMode.MANAGED_CHATGPT
    assert credential.failure == CredentialFailure.MISSING_REFRESH
    assert "refresh" in credential.refusal


def test_inaccessible_storage_is_refused_by_name(tmp_path: Path) -> None:
    path = tmp_path / "auth.json"
    path.write_text(json.dumps(managed_payload()), encoding="utf-8")
    path.chmod(0o000)
    source = CredentialDeclaration(
        owner_id=OWNER_ID, source_path=path, generation=GENERATION
    )

    credential = validate_codex_credential(source, now=NOW)

    assert credential.admitted is False
    assert credential.failure == CredentialFailure.INACCESSIBLE_SOURCE
    assert "inaccessible storage" in credential.refusal


def test_explicit_missing_source_never_falls_back_interactively(
    tmp_path: Path,
) -> None:
    """A declared missing source stays missing when a login exists elsewhere."""
    codex_home = tmp_path / "interactive-codex-home"
    codex_home.mkdir()
    (codex_home / "auth.json").write_text(
        json.dumps(managed_payload()), encoding="utf-8"
    )
    declared = tmp_path / "declared-codex-home"
    declared.mkdir()
    missing_source = CredentialDeclaration(
        owner_id=OWNER_ID,
        source_path=declared / "auth.json",
        generation=GENERATION,
    )
    environ: dict[str, str] = {CODEX_HOME_ENV: str(codex_home)}

    assert (
        discover_codex_credential(
            operator_home=tmp_path / "operator-home",
            environ=environ,
            declaration=missing_source,
        )
        is None
    )
    assert discover_codex_credential(
        operator_home=tmp_path / "operator-home", environ=environ
    ) == (codex_home / "auth.json")


def test_expired_access_with_refresh_data_is_eligible_to_attempt_refresh(
    tmp_path: Path,
) -> None:
    source = declaration(
        tmp_path,
        managed_payload(expires_at=NOW - timedelta(seconds=1)),
    )
    credential = validate_codex_credential(source, now=NOW)

    assert credential.admitted is True
    assert credential.readiness.state == (
        CredentialReadinessState.ELIGIBLE_TO_ATTEMPT_REFRESH
    )
    assert credential.readiness.access_expires_at == NOW - timedelta(seconds=1)
    assert "expired access" in credential.readiness.reason
    assert "structurally present refresh data" in credential.readiness.reason


def test_locally_missing_and_malformed_refresh_data_are_refused_locally(
    tmp_path: Path,
) -> None:
    missing = managed_payload()
    missing["tokens"] = {  # type: ignore[assignment]
        "id_token": _encode_expiry(NOW),
        "access_token": "synthetic-access-token",
    }
    malformed = managed_payload(refresh_token=123)  # type: ignore[arg-type]

    for source_payload in (missing, malformed):
        credential = validate_codex_credential(
            declaration(tmp_path, source_payload), now=NOW
        )
        assert credential.admitted is False
        assert credential.failure == CredentialFailure.MISSING_REFRESH
        assert credential.readiness.state == (
            CredentialReadinessState.LOCALLY_INELIGIBLE
        )


def test_only_a_recorded_provider_result_is_called_revoked(tmp_path: Path) -> None:
    valid = CredentialDeclaration(
        owner_id=OWNER_ID,
        source_path=declaration(tmp_path, managed_payload()).source_path,
        generation=GENERATION + 1,
    )
    revoked = CredentialDeclaration(
        owner_id=OWNER_ID,
        source_path=valid.source_path,
        generation=GENERATION,
        provider_result=CredentialProviderResult.REVOKED,
    )

    assert validate_codex_credential(valid, now=NOW).readiness.state == (
        CredentialReadinessState.ELIGIBLE
    )
    revoked_credential = validate_codex_credential(revoked, now=NOW)
    assert revoked_credential.admitted is False
    assert revoked_credential.failure == CredentialFailure.PROVIDER_REVOKED
    assert revoked_credential.readiness.state == CredentialReadinessState.REVOKED
    assert "recorded Codex provider result" in revoked_credential.refusal


def test_provenance_is_fully_redacted_and_serializable(tmp_path: Path) -> None:
    """The workflow record names identity facts only, never credential data."""
    path = tmp_path / "operator-home" / ".codex" / "auth.json"
    source = declaration(tmp_path, managed_payload())
    credential = validate_codex_credential(source, now=NOW)
    provenance = credential.provenance
    assert provenance is not None

    assert provenance.owner_id == OWNER_ID
    assert provenance.source_kind == "codex-file"
    assert provenance.credential_mode == CredentialMode.MANAGED_CHATGPT
    assert provenance.generation == GENERATION
    assert len(provenance.path_identity) == 64

    serialized = credential_provenance_json(provenance)
    assert list(json.loads(serialized)) == [
        "credential_mode",
        "generation",
        "owner_id",
        "path_identity",
        "source_kind",
    ]
    assert "source_path" not in json.loads(serialized)
    assert_no_secret_or_home(
        credential,
        path=path,
        forbidden=(
            "synthetic-id-token",
            "synthetic-access-token",
            "synthetic-refresh-token",
            "synthetic-account-id",
        ),
    )
    assert_no_secret_or_home(
        serialized,
        path=path,
        forbidden=("synthetic-id-token", str(path)),
    )


def _codex_attempt(*, worktree: Path, node_home: Path) -> AttemptContext:
    return AttemptContext(
        epic_id="159-a-subscription-credential-has-one-durable-owner",
        node_id="us1",
        attempt=1,
        prompt="synthetic prompt",
        worktree_path=str(worktree),
        home_path=str(node_home),
        proxy_url="http://litellm.invalid:4000",
        virtual_key="",
        model_alias="synthetic-model",
        session_id="00000000-0000-4000-8000-000000000001",
        timeout_s=60,
        agent="codex",
        route="subscription",
    )


def test_codex_adapter_records_serialized_provenance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The adapter's workflow record is the redacted provenance JSON itself."""
    codex_home = tmp_path / "codex-home"
    codex_home.mkdir()
    path = codex_home / "auth.json"
    path.write_text(json.dumps(managed_payload()), encoding="utf-8")
    monkeypatch.setenv(CODEX_HOME_ENV, str(codex_home))
    source = CredentialDeclaration(
        owner_id=OWNER_ID, source_path=path, generation=1
    )
    expected = credential_provenance_json(
        validate_codex_credential(source, now=NOW).provenance
    )
    context = _codex_attempt(
        worktree=tmp_path / "worktree",
        node_home=tmp_path / "node-home",
    )

    stage = CodexAdapter()._credential(context)

    assert stage.path == path
    assert stage.source == expected
    assert str(path) not in stage.source


def test_codex_adapter_refuses_api_key_shape(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    codex_home = tmp_path / "codex-home"
    codex_home.mkdir()
    (codex_home / "auth.json").write_text(
        json.dumps(
            {"auth_mode": "apikey", "OPENAI_API_KEY": "synthetic-api-key-value"}
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv(CODEX_HOME_ENV, str(codex_home))
    context = _codex_attempt(
        worktree=tmp_path / "worktree",
        node_home=tmp_path / "node-home",
    )

    stage = CodexAdapter()._credential(context)

    assert stage.path is None
    assert stage.gateway is False
    assert stage.error == (
        "API-key mode is not a managed ChatGPT subscription credential"
    )
    assert "synthetic-api-key-value" not in str(stage)
