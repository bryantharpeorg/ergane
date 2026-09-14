"""US4: explicit runner, route and mode selection across status surfaces."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from factory.workgraph.codex_credential import (
    CredentialDeclaration,
    validate_codex_credential,
)
from factory.workgraph.credential_status import (
    credential_status,
    render_credential_status,
)


def _declaration(path: Path, payload: dict[str, object]) -> CredentialDeclaration:
    source = path / "auth.json"
    source.write_text(json.dumps(payload), encoding="utf-8")
    return CredentialDeclaration(
        owner_id="synthetic-owner",
        generation=7,
        source_path=source,
    )


def test_documented_external_token_mode_is_stable_but_unqualified(
    tmp_path: Path,
) -> None:
    declaration = _declaration(
        tmp_path,
        {
            "auth_mode": "chatgptAuthTokens",
            "CODEX_ACCESS_TOKEN": "synthetic-external-token-value",
        },
    )
    credential = validate_codex_credential(
        declaration,
        now=datetime(2026, 9, 14, tzinfo=timezone.utc),
    )
    status = credential_status(
        runner="codex",
        route="subscription",
        codex_credential=credential,
    )

    assert credential.admitted is False
    assert credential.mode == "external-token"
    assert credential.failure == "unsupported-mode"
    assert credential.readiness.state == "locally-ineligible"
    assert "external-token" in credential.refusal
    assert status.code == "invalid"
    assert status.qualification == "held"

    rendered = render_credential_status(status)
    assert "mode=external-token" in rendered
    assert "unsupported" in rendered
    assert "synthetic-external-token-value" not in rendered
