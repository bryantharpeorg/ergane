"""US4: one runner-aware readiness contract across every status surface."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from factory.workgraph.adapter import (
    CREDENTIAL_SOURCE_COPIED_CREDENTIALS,
    CLAUDE_CODE_OAUTH_TOKEN,
)
from factory.workgraph.credential_status import (
    CredentialIssue,
    CredentialCheck,
    CredentialCode,
    CredentialOwnerState,
    CredentialQualification,
    CredentialRoute,
    CredentialRunner,
    CredentialUsage,
    credential_status,
    render_install_credential_status,
    render_preflight_credential_status,
    render_credential_status,
)


@pytest.mark.parametrize(
    ("runner", "route", "expected_code", "expected_checks"),
    [
        (
            CredentialRunner.CLAUDE,
            CredentialRoute.SUBSCRIPTION,
            CredentialCode.ELIGIBLE,
            (
                CredentialCheck.CREDENTIAL_SOURCE,
                CredentialCheck.QUALIFICATION,
                CredentialCheck.USAGE,
            ),
        ),
        (
            CredentialRunner.CODEX,
            CredentialRoute.SUBSCRIPTION,
            CredentialCode.ELIGIBLE,
            (
                CredentialCheck.CREDENTIAL_SOURCE,
                CredentialCheck.QUALIFICATION,
                CredentialCheck.USAGE,
            ),
        ),
        (
            CredentialRunner.GATEWAY,
            CredentialRoute.GATEWAY,
            CredentialCode.NOT_APPLICABLE,
            (CredentialCheck.GATEWAY_KEY,),
        ),
        (CredentialRunner.NONE, None, CredentialCode.NOT_APPLICABLE, ()),
    ],
)
def test_runner_aware_status_reports_only_applicable_checks(
    runner: CredentialRunner,
    route: CredentialRoute | None,
    expected_code: CredentialCode,
    expected_checks: tuple[CredentialCheck, ...],
) -> None:
    status = credential_status(runner=runner, route=route)

    assert status.code is expected_code
    assert status.checks == expected_checks
    assert status.usage is None
    assert status.qualification is CredentialQualification.HELD
    if runner is CredentialRunner.GATEWAY:
        assert status.source is None
        assert status.expires_at is None


def test_claude_subscription_preserves_token_only_status() -> None:
    status = credential_status(
        runner=CredentialRunner.CLAUDE,
        route=CredentialRoute.SUBSCRIPTION,
        environ={CLAUDE_CODE_OAUTH_TOKEN: "synthetic-claude-token"},
    )

    assert status.code is CredentialCode.ELIGIBLE
    assert status.source == CREDENTIAL_SOURCE_OAUTH_TOKEN
    assert status.expires_at is None
    assert "long-lived" in render_credential_status(status)


def test_claude_subscription_preserves_copied_credential_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    operator_home = tmp_path / "operator"
    credential = operator_home / ".claude" / ".credentials.json"
    credential.parent.mkdir()
    expires_at = datetime(2099, 1, 1, tzinfo=timezone.utc)
    credential.write_text(
        json.dumps(
            {
                "claudeAiOauth": {
                    "accessToken": "synthetic-claude-access",
                    "refreshToken": "synthetic-claude-refresh",
                    "expiresAt": expires_at.isoformat(),
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.delenv(CLAUDE_CODE_OAUTH_TOKEN, raising=False)

    status = credential_status(
        runner=CredentialRunner.CLAUDE,
        operator_home=operator_home,
        environ={},
    )

    assert status.code is CredentialCode.ELIGIBLE
    assert status.source == CREDENTIAL_SOURCE_COPIED_CREDENTIALS
    assert status.expires_at == expires_at
    assert "copied interactive credential" in render_credential_status(status)


@pytest.mark.parametrize(
    "code",
    [
        CredentialCode.ELIGIBLE,
        CredentialCode.LOCALLY_INELIGIBLE,
        CredentialCode.BUSY,
        CredentialCode.INVALID,
        CredentialCode.RECOVERABLE,
        CredentialCode.PROVIDER_REVOKED,
        CredentialCode.TOPOLOGY_MISMATCH,
        CredentialCode.MISSING_SOURCE,
    ],
)
def test_lifecycle_codes_contract_across_install_preflight_and_build_status(
    code: CredentialCode,
) -> None:
    issue = CredentialIssue(
        code=code,
        facts={
            "owner_id": "shared-subscription",
            "host_id": "worker-host",
            "generation": 7,
        },
        remedy="inspect the declared operator state",
    )
    status = CredentialStatus(
        runner=CredentialRunner.CODEX,
        route=CredentialRoute.SUBSCRIPTION,
        code=code,
        checks=(
            CredentialCheck.CREDENTIAL_SOURCE,
            CredentialCheck.QUALIFICATION,
            CredentialCheck.USAGE,
        ),
        issues=(issue,),
        source="declared-file",
        qualification=CredentialQualification.HELD,
    )

    install = render_install_credential_status(status)
    preflight = render_preflight_credential_status(status)
    build = render_credential_status(status)
    for rendered in (install, preflight, build):
        assert f"credential: {code.value}" in rendered
        assert "owner_id=shared-subscription" in rendered
        assert "generation=7" in rendered
        assert issue.remedy in rendered


def _usage_record(
    *,
    prompt_tokens: int | None,
    completion_tokens: int | None,
    usage_source: str,
    usage_status: str,
    cost_basis: str,
) -> UsageRecord:
    return UsageRecord(
        epic_id="159",
        node_id="US4",
        attempt=1,
        persona="closer",
        spec_ref="specs/159",
        key_alias="subscription-key",
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        cache_read_tokens=None,
        cache_write_tokens=None,
        request_count=None,
        spend_usd=None,
        final_usage_confirmed=usage_status == "complete",
        termination=Termination.COMPLETED,
        issued_at="2026-09-13T00:00:00Z",
        torn_down_at="2026-09-13T00:01:00Z",
        usage_source=usage_source,
        usage_status=usage_status,
        cost_basis=cost_basis,
    )


def _status_with_usage(
    usage: CredentialUsage,
    code: CredentialCode = CredentialCode.ELIGIBLE,
    *,
    source: str = "codex-file",
) -> CredentialStatus:
    return CredentialStatus(
        runner=CredentialRunner.CODEX,
        route=CredentialRoute.SUBSCRIPTION,
        code=code,
        checks=(
            CredentialCheck.CREDENTIAL_SOURCE,
            CredentialCheck.QUALIFICATION,
            CredentialCheck.USAGE,
        ),
        source=source,
        qualification=CredentialQualification.HELD,
        usage=usage,
    )


def test_complete_subscription_measurement_renders_measured_subtotals() -> None:
    record = _usage_record(
        prompt_tokens=10,
        completion_tokens=4,
        usage_source="codex_cli",
        usage_status="complete",
        cost_basis="unknown",
    )
    evidence = CodexUsageEvidence(
        input_tokens=10,
        cached_input_tokens=None,
        output_tokens=4,
        reasoning_output_tokens=None,
        complete=True,
    )
    usage = credential_usage_from_record(record, codex_evidence=evidence)
    rendered = render_credential_status(_status_with_usage(usage))

    assert usage.source == "codex_cli"
    assert usage.status == "complete"
    assert usage.cost_basis == "unknown"
    assert "input=10" in rendered
    assert "output=4" in rendered
    assert "cache-read=unknown" in rendered
    assert "requests=unknown" in rendered
    assert "subscription dollars: unavailable" in rendered
    assert "0 tokens" not in rendered
    assert "free" not in rendered


@pytest.mark.parametrize("prompt_tokens", [7, None])
def test_partial_and_absent_subscription_measurements_stay_unmeasured(
    prompt_tokens: int | None,
) -> None:
    status = "partial" if prompt_tokens is not None else "unknown"
    record = _usage_record(
        prompt_tokens=prompt_tokens,
        completion_tokens=None,
        usage_source="codex_cli",
        usage_status=status,
        cost_basis="unknown",
    )
    usage = credential_usage_from_record(record)
    rendered = render_credential_status(_status_with_usage(usage))

    assert usage.source == "codex_cli"
    assert usage.status == status
    assert usage.cost_basis == "unknown"
    assert "subscription dollars: unavailable" in rendered
    assert ("input=7" in rendered) is (prompt_tokens == 7)
    assert ("output=unknown" in rendered) is (prompt_tokens is not None)
    assert "0 tokens" not in rendered
    assert "free" not in rendered


def test_auth_readiness_does_not_supply_usage_evidence() -> None:
    record = _usage_record(
        prompt_tokens=3,
        completion_tokens=2,
        usage_source="codex_cli",
        usage_status="complete",
        cost_basis="unknown",
    )
    usage = credential_usage_from_record(record)
    eligible = _status_with_usage(usage, CredentialCode.ELIGIBLE)
    missing = _status_with_usage(
        usage,
        CredentialCode.MISSING_SOURCE,
    )

    assert eligible.usage is missing.usage
    assert render_credential_status(eligible).count("usage: codex_cli") == 1
    assert render_credential_status(missing).count("usage: codex_cli") == 1
