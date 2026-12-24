"""Operator surface: the shared credential readiness and usage contract.

The model deliberately separates three answers: whether the effective route has
a credential, whether a real account is qualified (never inferred offline), and
what the runner actually measured. It reuses the existing Claude precedence and
Codex validator rather than re-reading credential bytes.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import StrEnum
from pathlib import Path
from typing import Mapping

from factory.usage.models import CodexUsageEvidence, UsageRecord
from factory.workgraph.adapter import (
    CLAUDE_CODE_OAUTH_TOKEN,
    CREDENTIAL_SOURCE_COPIED_CREDENTIALS,
    CREDENTIAL_SOURCE_OAUTH_TOKEN,
    _credential_expiry,
    _operator_home,
    discover_subscription_credential,
)
from factory.workgraph.codex_credential import (
    CodexCredential,
    CredentialFailure,
    CredentialReadinessState,
)


class CredentialRunner(StrEnum):
    """The runner whose effective route owns this credential check."""

    CLAUDE = "claude"
    CODEX = "codex"
    GATEWAY = "gateway"
    NONE = "none"


class CredentialRoute(StrEnum):
    """The effective route that decides which checks apply."""

    SUBSCRIPTION = "subscription"
    GATEWAY = "gateway"


class CredentialCode(StrEnum):
    """Stable lifecycle codes shared by every readiness renderer."""

    NOT_APPLICABLE = "not-applicable"
    ELIGIBLE = "eligible"
    RECOVERABLE = "recoverable"
    BUSY = "busy"
    INVALID = "invalid"
    MISSING_SOURCE = "missing-source"
    PROVIDER_REVOKED = "provider-revoked"
    TOPOLOGY_MISMATCH = "topology-mismatch"
    LOCALLY_INELIGIBLE = "locally-ineligible"


class CredentialCheck(StrEnum):
    """Named checks a route can make applicable or inapplicable."""

    CREDENTIAL_SOURCE = "credential-source"
    QUALIFICATION = "qualification"
    USAGE = "usage"
    GATEWAY_KEY = "gateway-key"


class CredentialQualification(StrEnum):
    """Offline structure never qualifies a real account for production use."""

    HELD = "held"


@dataclass(frozen=True)
class CredentialIssue:
    """One stable code, its redacted facts, and its operator remedy."""

    code: CredentialCode
    facts: Mapping[str, str | int | None]
    remedy: str


@dataclass(frozen=True)
class CredentialOwnerState:
    """A redacted owner result before a status surface translates it."""

    code: CredentialCode
    facts: Mapping[str, str | int | None]
    remedy: str


@dataclass(frozen=True)
class CredentialUsage:
    """Measured runner usage; absent values remain unknown, never zero."""

    source: str
    status: str
    cost_basis: str
    measurements: Mapping[str, int | None]


@dataclass(frozen=True)
class CredentialStatus:
    """The one contract consumed by install, preflight, and build status."""

    source: str | None = None
    expires_at: datetime | None = None
    runner: CredentialRunner = CredentialRunner.CLAUDE
    route: CredentialRoute | None = CredentialRoute.SUBSCRIPTION
    code: CredentialCode = CredentialCode.MISSING_SOURCE
    checks: tuple[CredentialCheck, ...] = ()
    issues: tuple[CredentialIssue, ...] = ()
    remedies: tuple[str, ...] = ()
    qualification: CredentialQualification = CredentialQualification.HELD
    usage: CredentialUsage | None = None


def _checks_for_route(route: CredentialRoute | None) -> tuple[CredentialCheck, ...]:
    if route is None:
        return ()
    if route is CredentialRoute.GATEWAY:
        return (CredentialCheck.GATEWAY_KEY,)
    return (
        CredentialCheck.CREDENTIAL_SOURCE,
        CredentialCheck.QUALIFICATION,
        CredentialCheck.USAGE,
    )


def _credential_runway(
    *,
    operator_home: Path | None = None,
    environ: Mapping[str, str] | None = None,
) -> CredentialStatus:
    """Read Claude's landed precedence without exposing a credential value."""
    source = os.environ if environ is None else environ
    token = source.get(CLAUDE_CODE_OAUTH_TOKEN)
    checks = _checks_for_route(CredentialRoute.SUBSCRIPTION)
    if token:
        return CredentialStatus(
            source=CREDENTIAL_SOURCE_OAUTH_TOKEN,
            expires_at=None,
            code=CredentialCode.ELIGIBLE,
            checks=checks,
        )

    remedies = (
        "run `claude auth login` on the worker host",
        f"set {CLAUDE_CODE_OAUTH_TOKEN} to a long-lived token from `claude setup-token`",
    )
    if operator_home is None:
        operator_home = _operator_home()
    credential_path = discover_subscription_credential(operator_home=operator_home)
    if credential_path is not None:
        expires_at = _credential_expiry(credential_path)
        if expires_at is not None and expires_at <= datetime.now(timezone.utc):
            # The adapter refuses every attempt on it, so this must not call it fit.
            return CredentialStatus(
                source=CREDENTIAL_SOURCE_COPIED_CREDENTIALS,
                expires_at=expires_at,
                code=CredentialCode.INVALID,
                checks=checks,
                issues=(
                    CredentialIssue(
                        CredentialCode.INVALID,
                        {"expired_at": expires_at.isoformat()},
                        "; ".join(remedies),
                    ),
                ),
                remedies=remedies,
            )
        return CredentialStatus(
            source=CREDENTIAL_SOURCE_COPIED_CREDENTIALS,
            expires_at=expires_at,
            code=CredentialCode.ELIGIBLE,
            checks=checks,
        )

    return CredentialStatus(
        source=None,
        expires_at=None,
        code=CredentialCode.MISSING_SOURCE,
        checks=checks,
        issues=(
            CredentialIssue(
                CredentialCode.MISSING_SOURCE,
                {},
                "; ".join(remedies),
            ),
        ),
        remedies=remedies,
    )


def _codex_code(credential: CodexCredential) -> CredentialCode:
    if credential.readiness.state is CredentialReadinessState.REVOKED:
        return CredentialCode.PROVIDER_REVOKED
    if credential.readiness.state is CredentialReadinessState.ELIGIBLE_TO_ATTEMPT_REFRESH:
        return CredentialCode.RECOVERABLE
    if credential.readiness.state is CredentialReadinessState.ELIGIBLE:
        return CredentialCode.ELIGIBLE
    if credential.failure is CredentialFailure.MISSING_SOURCE:
        return CredentialCode.MISSING_SOURCE
    return CredentialCode.INVALID


def credential_status(
    *,
    runner: CredentialRunner = CredentialRunner.CLAUDE,
    route: CredentialRoute | None = None,
    operator_home: Path | None = None,
    environ: Mapping[str, str] | None = None,
    codex_credential: CodexCredential | None = None,
    owner_state: CredentialOwnerState | None = None,
) -> CredentialStatus:
    """Return the status for one runner's effective route.

    Codex consumes an existing redacted validator result; this seam does not
    duplicate authentication parsing or read token values.
    """
    runner = CredentialRunner(runner)
    route = None if route is None else CredentialRoute(route)
    if route is None:
        if runner in {CredentialRunner.CLAUDE, CredentialRunner.CODEX}:
            route = CredentialRoute.SUBSCRIPTION
        elif runner is CredentialRunner.GATEWAY:
            route = CredentialRoute.GATEWAY
        else:
            route = None
    checks = _checks_for_route(route)
    route_matches_runner = (
        route is CredentialRoute.SUBSCRIPTION
        and runner in {CredentialRunner.CLAUDE, CredentialRunner.CODEX}
    ) or (route is CredentialRoute.GATEWAY and runner is CredentialRunner.GATEWAY) or (
        route is None and runner is CredentialRunner.NONE
    )
    if not route_matches_runner:
        return CredentialStatus(
            source=None,
            expires_at=None,
            runner=runner,
            route=route,
            code=CredentialCode.NOT_APPLICABLE,
            checks=checks,
        )
    if runner is CredentialRunner.GATEWAY or route is None:
        return CredentialStatus(
            source=None,
            expires_at=None,
            runner=runner,
            route=route,
            code=CredentialCode.NOT_APPLICABLE,
            checks=checks,
        )
    if runner is CredentialRunner.CODEX:
        if owner_state is not None and owner_state.code is not CredentialCode.ELIGIBLE:
            issue = CredentialIssue(
                owner_state.code,
                owner_state.facts,
                owner_state.remedy,
            )
            return CredentialStatus(
                source="declared-file",
                expires_at=None,
                runner=runner,
                route=route,
                code=owner_state.code,
                checks=checks,
                issues=(issue,),
            )
        if codex_credential is not None:
            code = _codex_code(codex_credential)
            issue = CredentialIssue(
                code,
                {
                    "mode": codex_credential.mode.value,
                    "failure": (
                        codex_credential.failure.value if codex_credential.failure else None
                    ),
                    "reason": codex_credential.readiness.reason,
                },
                "repair the declared credential source",
            )
            return CredentialStatus(
                source="declared-file",
                expires_at=codex_credential.readiness.access_expires_at,
                runner=runner,
                route=route,
                code=code,
                checks=checks,
                issues=(issue,),
            )
        issue = CredentialIssue(
            CredentialCode.MISSING_SOURCE,
            {},
            "declare an explicit file-backed managed ChatGPT credential",
        )
        return CredentialStatus(
            source="declared-file",
            expires_at=None,
            runner=runner,
            route=route,
            code=CredentialCode.MISSING_SOURCE,
            checks=checks,
            issues=(issue,),
        )
    return _credential_runway(operator_home=operator_home, environ=environ)


def credential_usage_from_record(
    record: UsageRecord,
    *,
    codex_evidence: CodexUsageEvidence | None = None,
) -> CredentialUsage:
    """Reuse landed usage provenance without inventing a gateway-row reader."""
    source = record.usage_source
    if source in {"", "legacy"} and codex_evidence is not None:
        source = codex_evidence.source
    measurements = {
        "input": record.prompt_tokens
        if record.prompt_tokens is not None
        else getattr(codex_evidence, "input_tokens", None),
        "output": record.completion_tokens
        if record.completion_tokens is not None
        else getattr(codex_evidence, "output_tokens", None),
        "cache-read": record.cache_read_tokens
        if record.cache_read_tokens is not None
        else getattr(codex_evidence, "cached_input_tokens", None),
        "reasoning": getattr(codex_evidence, "reasoning_output_tokens", None),
        "requests": record.request_count,
    }
    return CredentialUsage(
        source=source,
        status=record.usage_status,
        cost_basis=record.cost_basis,
        measurements=measurements,
    )


def _format_expiry(expires_at: datetime) -> str:
    """Human-readable remaining validity, never a credential value."""
    now = datetime.now(timezone.utc)
    remaining = expires_at - now
    total_seconds = int(remaining.total_seconds())
    if total_seconds <= 0:
        return "expired"
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    parts: list[str] = []
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    if seconds or not parts:
        parts.append(f"{seconds}s")
    return " ".join(parts)


def render_credential_status(status: CredentialStatus) -> str:
    """Render the answer the operator reads. No credential value may appear."""
    lines = [
        f"runner: {status.runner.value}",
        f"route: {status.route.value if status.route is not None else 'none'}",
        f"credential: {status.code.value}",
    ]
    if status.code is CredentialCode.NOT_APPLICABLE:
        return "; ".join(lines)
    if status.source == CREDENTIAL_SOURCE_OAUTH_TOKEN:
        lines.append("source: long-lived OAuth token (no expiry)")
    elif status.source == CREDENTIAL_SOURCE_COPIED_CREDENTIALS:
        if status.expires_at is None:
            validity = "remaining validity unknown"
        elif status.expires_at <= datetime.now(timezone.utc):
            validity = f"expired at {status.expires_at.isoformat()}"
        else:
            validity = f"expires in {_format_expiry(status.expires_at)}"
        lines.append(f"source: copied interactive credential ({validity})")
    elif status.source is not None:
        lines.append(f"source: {status.source}")
    else:
        remedies = "; ".join(status.remedies)
        lines.append(f"source: none found. Remedies: {remedies}")

    if status.issues:
        issue = status.issues[0]
        facts = ",".join(
            f"{key}={value}" for key, value in issue.facts.items() if value is not None
        )
        facts_part = f" ({facts})" if facts else ""
        lines.append(f"facts{facts_part}; remedy: {issue.remedy}")
    if status.usage is not None:
        measurements = "; ".join(
            f"{name}={value if value is not None else 'unknown'}"
            for name, value in status.usage.measurements.items()
        )
        lines.append(
            f"usage: {status.usage.source} ({status.usage.status}; "
            f"cost_basis={status.usage.cost_basis}; {measurements}; "
            "subscription dollars: unavailable)"
        )
    return "; ".join(lines)


def render_install_credential_status(status: CredentialStatus) -> str:
    """Install's renderer, driven by the one shared contract."""
    return f"install {render_credential_status(status)}"


def render_preflight_credential_status(status: CredentialStatus) -> str:
    """Preflight's renderer, driven by the one shared contract."""
    return f"preflight {render_credential_status(status)}"
