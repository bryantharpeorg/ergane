"""US4: explicit runner, route and mode selection across status surfaces."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from factory.workgraph.codex_credential import (
    CredentialDeclaration,
    CredentialMode,
    CredentialReadiness,
    CredentialReadinessState,
    CodexCredential,
    validate_codex_credential,
)
from factory.workgraph.credential_status import (
    CredentialCheck,
    CredentialCode,
    CredentialIssue,
    CredentialQualification,
    CredentialRoute,
    CredentialRunner,
    CredentialStatus,
    credential_status,
    render_install_credential_status,
    render_preflight_credential_status,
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


def _managed_codex_credential() -> CodexCredential:
    return CodexCredential(
        admitted=True,
        mode=CredentialMode.MANAGED_CHATGPT,
        readiness=CredentialReadiness(
            state=CredentialReadinessState.ELIGIBLE,
            reason="synthetic managed structure",
        ),
    )


@pytest.mark.parametrize(
    ("runner", "route", "expected_code"),
    [
        (CredentialRunner.CLAUDE, CredentialRoute.SUBSCRIPTION, CredentialCode.ELIGIBLE),
        (CredentialRunner.CLAUDE, CredentialRoute.GATEWAY, CredentialCode.NOT_APPLICABLE),
        (CredentialRunner.CLAUDE, None, CredentialCode.NOT_APPLICABLE),
        (CredentialRunner.CODEX, CredentialRoute.SUBSCRIPTION, CredentialCode.MISSING_SOURCE),
        (CredentialRunner.CODEX, CredentialRoute.GATEWAY, CredentialCode.NOT_APPLICABLE),
        (CredentialRunner.CODEX, None, CredentialCode.NOT_APPLICABLE),
        (CredentialRunner.GATEWAY, CredentialRoute.SUBSCRIPTION, CredentialCode.NOT_APPLICABLE),
        (CredentialRunner.GATEWAY, CredentialRoute.GATEWAY, CredentialCode.NOT_APPLICABLE),
        (CredentialRunner.GATEWAY, None, CredentialCode.NOT_APPLICABLE),
        (CredentialRunner.NONE, CredentialRoute.SUBSCRIPTION, CredentialCode.NOT_APPLICABLE),
        (CredentialRunner.NONE, CredentialRoute.GATEWAY, CredentialCode.NOT_APPLICABLE),
        (CredentialRunner.NONE, None, CredentialCode.NOT_APPLICABLE),
    ],
)
def test_runner_route_pairs_are_total(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    runner: CredentialRunner,
    route: CredentialRoute | None,
    expected_code: CredentialCode,
) -> None:
    monkeypatch.delenv("CLAUDE_CODE_OAUTH_TOKEN", raising=False)
    operator_home = tmp_path / "operator"
    (operator_home / ".claude").mkdir(parents=True)
    (operator_home / ".codex").mkdir(parents=True)
    (operator_home / ".codex" / "auth.json").write_text(
        json.dumps(
            {
                "auth_mode": "chatgptAuthTokens",
                "CODEX_ACCESS_TOKEN": "synthetic-ambient-codex-value",
            }
        ),
        encoding="utf-8",
    )

    codex_credential = _managed_codex_credential() if (
        runner is CredentialRunner.CODEX and route is CredentialRoute.SUBSCRIPTION
    ) else None
    status = credential_status(
        runner=runner,
        route=route,
        operator_home=operator_home,
        environ={},
        codex_credential=codex_credential,
    )

    assert status.runner is runner
    assert status.route is route
    assert status.code is expected_code
    assert status.qualification == CredentialQualification.HELD
    assert "synthetic-ambient-codex-value" not in str(status)
    if runner is not CredentialRunner.CLAUDE:
        expected_source = (
            None if expected_code is CredentialCode.NOT_APPLICABLE else "declared-file"
        )
        assert status.source == expected_source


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


def test_renderers_keep_applicable_remedies_and_clean_not_applicable() -> None:
    applicable = CredentialStatus(
        runner=CredentialRunner.CODEX,
        route=CredentialRoute.SUBSCRIPTION,
        code=CredentialCode.MISSING_SOURCE,
        checks=(
            CredentialCheck.CREDENTIAL_SOURCE,
            CredentialCheck.QUALIFICATION,
            CredentialCheck.USAGE,
        ),
        issues=(
            CredentialIssue(
                CredentialCode.MISSING_SOURCE,
                {},
                "declare an explicit file-backed managed ChatGPT credential",
            ),
        ),
        remedies=("declare an explicit file-backed managed ChatGPT credential",),
    )
    not_applicable = CredentialStatus(
        runner=CredentialRunner.GATEWAY,
        route=CredentialRoute.GATEWAY,
        code=CredentialCode.NOT_APPLICABLE,
        checks=(CredentialCheck.GATEWAY_KEY,),
        source=None,
        remedies=(),
    )

    for rendered in (
        render_install_credential_status(applicable),
        render_preflight_credential_status(applicable),
        render_credential_status(applicable),
    ):
        assert "credential: missing-source" in rendered
        assert "runner: codex" in rendered
        assert "route: subscription" in rendered
        assert "declare an explicit file-backed managed ChatGPT credential" in rendered

    for rendered in (
        render_install_credential_status(not_applicable),
        render_preflight_credential_status(not_applicable),
        render_credential_status(not_applicable),
    ):
        assert "credential: not-applicable" in rendered
        assert "runner: gateway" in rendered
        assert "route: gateway" in rendered
        assert "source: none found" not in rendered
        assert "Remedies: " not in rendered
        assert "remedy: " not in rendered
