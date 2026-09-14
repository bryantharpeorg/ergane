"""US4: explicit runner, route and mode selection across status surfaces."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from factory.cli.nouns import build as build_module
from factory.workgraph.codex_credential import (
    CredentialDeclaration,
    CredentialMode,
    CredentialReadiness,
    CredentialReadinessState,
    CodexCredential,
    validate_codex_credential,
)
from factory.cli.main import _build_parser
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
        (CredentialRunner.CLAUDE, None, CredentialCode.ELIGIBLE),
        (CredentialRunner.CODEX, CredentialRoute.SUBSCRIPTION, CredentialCode.MISSING_SOURCE),
        (CredentialRunner.CODEX, CredentialRoute.GATEWAY, CredentialCode.NOT_APPLICABLE),
        (CredentialRunner.CODEX, None, CredentialCode.MISSING_SOURCE),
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

    codex_credential = None
    expected_source = None
    if runner is CredentialRunner.CLAUDE:
        environ = {"CLAUDE_CODE_OAUTH_TOKEN": "synthetic-claude-token"}
    else:
        environ = {}
    status = credential_status(
        runner=runner,
        route=route,
        operator_home=operator_home,
        environ=environ,
        codex_credential=codex_credential,
    )

    assert status.runner is runner
    expected_effective_route = route
    if route is None and runner in {CredentialRunner.CLAUDE, CredentialRunner.CODEX}:
        expected_effective_route = CredentialRoute.SUBSCRIPTION
    elif route is None and runner is CredentialRunner.GATEWAY:
        expected_effective_route = CredentialRoute.GATEWAY
    assert status.route is expected_effective_route
    assert status.code is expected_code
    assert status.qualification == CredentialQualification.HELD
    assert "synthetic-ambient-codex-value" not in str(status)
    if expected_code is CredentialCode.NOT_APPLICABLE:
        expected_source = None
    elif runner is CredentialRunner.CODEX:
        expected_source = "declared-file"
    else:
        expected_source = "oauth_token"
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
    assert "failure=unsupported-mode" in rendered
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
    no_runner = CredentialStatus(
        runner=CredentialRunner.NONE,
        route=None,
        code=CredentialCode.NOT_APPLICABLE,
        checks=(),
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

    for status in (not_applicable, no_runner):
        for renderer in (
            render_install_credential_status,
            render_preflight_credential_status,
            render_credential_status,
        ):
            rendered = renderer(status)
            assert "credential: not-applicable" in rendered
            assert f"runner: {status.runner.value}" in rendered
            assert f"route: {status.route.value if status.route else 'none'}" in rendered
            assert "source: none found" not in rendered
            assert "Remedies: " not in rendered
            assert "remedy: " not in rendered


def test_real_parser_passes_explicit_selection_to_resolver(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    private_home = tmp_path / "operator"
    claude_dir = private_home / ".claude"
    codex_dir = private_home / ".codex"
    claude_dir.mkdir(parents=True, mode=0o700)
    codex_dir.mkdir(mode=0o700)
    expires_at = "2099-01-01T00:00:00+00:00"
    (claude_dir / ".credentials.json").write_text(
        json.dumps(
            {
                "claudeAiOauth": {
                    "accessToken": "synthetic-claude-access",
                    "refreshToken": "synthetic-claude-refresh",
                },
                "expiresAt": expires_at,
            }
        ),
        encoding="utf-8",
    )
    (codex_dir / "auth.json").write_text(
        json.dumps(
            {
                "auth_mode": "chatgptAuthTokens",
                "CODEX_ACCESS_TOKEN": "synthetic-ambient-codex-value",
            }
        ),
        encoding="utf-8",
    )
    real_credential_status = build_module.credential_status
    captured: dict[str, Any] = {}

    def resolver(**kwargs: Any) -> Any:
        captured.update(kwargs)
        kwargs["operator_home"] = private_home
        kwargs["environ"] = {}
        return real_credential_status(**kwargs)

    monkeypatch.setattr(build_module, "credential_status", resolver)
    parser = _build_parser()
    args = parser.parse_args(["build", "credential-status", "--json"])

    exit_code = build_module.credential_status_command(args)
    payload = json.loads(capsys.readouterr().out)

    assert exit_code == 0
    assert captured["runner"] == "claude"
    assert captured["route"] == "subscription"
    assert payload["code"] == "eligible"
    assert payload["runner"] == "claude"
    assert payload["route"] == "subscription"


def test_real_parser_help_labels_bare_command_claude_subscription(
    capsys: pytest.CaptureFixture[str],
) -> None:
    parser = _build_parser()
    with pytest.raises(SystemExit):
        parser.parse_args(["build", "credential-status", "--help"])

    assert "Claude/subscription" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("argv", "expected_runner", "expected_route", "expected_code", "as_json"),
    [
        (
            ["--runner", "codex", "--route", "subscription"],
            "codex",
            "subscription",
            "missing-source",
            True,
        ),
        (
            ["--runner", "gateway", "--route", "gateway"],
            "gateway",
            "gateway",
            "not-applicable",
            False,
        ),
    ],
)
def test_real_parser_explicit_runner_and_route_modes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    argv: list[str],
    expected_runner: str,
    expected_route: str,
    expected_code: str,
    as_json: bool,
) -> None:
    private_home = tmp_path / "operator"
    (private_home / ".codex").mkdir(parents=True, mode=0o700)
    (private_home / ".codex" / "auth.json").write_text(
        json.dumps(
            {
                "auth_mode": "chatgptAuthTokens",
                "CODEX_ACCESS_TOKEN": "synthetic-ambient-codex-value",
            }
        ),
        encoding="utf-8",
    )
    real_credential_status = build_module.credential_status
    captured: dict[str, Any] = {}

    def resolver(**kwargs: Any) -> Any:
        captured.update(kwargs)
        kwargs["operator_home"] = private_home
        kwargs["environ"] = {}
        return real_credential_status(**kwargs)

    monkeypatch.setattr(build_module, "credential_status", resolver)
    argv_with_mode = [*argv] + (["--json"] if as_json else [])
    args = _build_parser().parse_args(["build", "credential-status", *argv_with_mode])

    exit_code = build_module.credential_status_command(args)
    output = capsys.readouterr().out

    assert exit_code == 0
    assert captured["runner"] == expected_runner
    assert captured["route"] == expected_route
    if as_json:
        payload = json.loads(output)
        assert payload["runner"] == expected_runner
        assert payload["route"] == expected_route
        assert payload["code"] == expected_code
        assert "synthetic-ambient-codex-value" not in output
    else:
        assert f"runner: {expected_runner}" in output
        assert f"route: {expected_route}" in output
        assert "credential: not-applicable" in output
