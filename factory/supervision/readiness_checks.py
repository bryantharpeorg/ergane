"""Bounded static readiness checks and their process-local cache."""

from __future__ import annotations

import os
import shutil
import time
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from factory.verify.codex_judge import EFFORTS
from factory.workgraph.credential_status import (
    CredentialCode,
    CredentialRoute,
    CredentialStatus,
)
from factory.supervision.readiness_receipt import (
    CheckRecord,
    HostIdentity,
    ReceiptValue,
)


READINESS_CHECK_VERSION = 1
DEFAULT_STATIC_TTL_S = 300
PROBE_TIMEOUT_S = 2.0
AGGREGATE_TIMEOUT_S = 10.0
CACHE_LIMIT = 128
_BOOT_IDENTITY_POSITION = 13
_DEPLOYMENT_IDENTITY_POSITION = 14

_PRIVATE_SCORER_BACKEND = "codex-subscription"
_JUDGE_GATEWAY_BACKEND = "gateway"


@dataclass(frozen=True)
class ReadinessRequest:
    """The role-specific inputs whose static evidence is checked and cached."""

    role: str
    runner: str
    backend: str | None
    model: str | None
    route: str
    reasoning_effort: str | None
    required_tools: tuple[str, ...]
    config_fingerprint: str
    standards_fingerprint: str
    policy_version: str
    observed_host_id: str
    boot_identity: str | None
    deployment_identity: str | None
    credential_owner_generation: int | None
    credential_expiry_epoch_s: float | None


@dataclass(frozen=True)
class ReadinessSnapshot:
    """One observation made on one host at one moment."""

    host: HostIdentity
    checks: tuple[CheckRecord, ...]
    dynamic_checks: tuple[CheckRecord, ...]
    cache_reused: int
    cache_invalidated: int
    provider_calls: int
    probe_calls: int


@dataclass(frozen=True)
class _CacheEntry:
    expires_monotonic_s: float
    check: CheckRecord
    executable_identity: object


def _identity_position(key: tuple[object, ...], position: int) -> bool:
    return key[position] is None


class ReadinessCache:
    """A bounded LRU cache for static readiness observations only."""

    def __init__(self, *, limit: int = CACHE_LIMIT) -> None:
        self._entries: OrderedDict[tuple[object, ...], _CacheEntry] = OrderedDict()
        self._limit = limit

    def __len__(self) -> int:
        return len(self._entries)

    def get(
        self,
        key: tuple[object, ...],
        *,
        now_monotonic_s: float,
        executable_identity: object,
        requires_identity: bool = False,
    ) -> _CacheEntry | None:
        entry = self._entries.get(key)
        if _identity_position(key, _BOOT_IDENTITY_POSITION) or _identity_position(
            key, _DEPLOYMENT_IDENTITY_POSITION
        ):
            return None
        if requires_identity and executable_identity is None:
            return None
        if entry is None or entry.expires_monotonic_s < now_monotonic_s:
            return None
        if entry.executable_identity != executable_identity:
            del self._entries[key]
            return None
        self._entries.move_to_end(key)
        return entry

    def put(
        self,
        key: tuple[object, ...],
        *,
        entry: _CacheEntry,
    ) -> None:
        self._entries[key] = entry
        self._entries.move_to_end(key)
        while len(self._entries) > self._limit:
            self._entries.popitem(last=False)


def collect_readiness(
    request: ReadinessRequest,
    cache: ReadinessCache,
    *,
    executable_identity: object = None,
    provider_status: tuple[bool | None, str] | CredentialStatus,
    owner_admission: Callable[[], tuple[tuple[str, str], ...]],
    static_cache_ttl_s: int = DEFAULT_STATIC_TTL_S,
    monotonic_time: Callable[[], float] | None = None,
    wall_time: Callable[[], datetime] | None = None,
) -> ReadinessSnapshot:
    """Collect one host's role-specific readiness evidence.

    `executable_identity` is the fixture/injected result of the local identity
    check; absent means the named tool is missing. `provider_status` is an
    already-redacted local observation and is never a provider call. Owner and
    admission state are fetched through `owner_admission` on every collection.
    """
    monotonic = monotonic_time or _default_monotonic
    wall_now = wall_time or _default_wall
    now_monotonic_s = monotonic()
    observation_time = wall_now().isoformat()
    expiry_time = (
        datetime.fromtimestamp(wall_now().timestamp() + static_cache_ttl_s, timezone.utc)
        .isoformat()
    ) if static_cache_ttl_s > 0 else None

    checks: list[CheckRecord] = []
    reused = 0
    invalidated = 0
    for check_id, outcome in (
        ("runner-role", _runner_role_check(request)),
        ("required-tools", _required_tools_check(request, executable_identity)),
        ("provider-qualification", _provider_qualification_check(provider_status)),
    ):
        cached = cache.get(
            _cache_key(request, check_id),
            now_monotonic_s=now_monotonic_s,
            executable_identity=executable_identity if check_id == "required-tools" else None,
            requires_identity=check_id == "required-tools",
        ) if static_cache_ttl_s > 0 else None
        if cached is not None:
            checks.append(cached.check)
            reused += 1
            continue
        check = CheckRecord(
            check_id=check_id,
            status=outcome[0],
            reason=outcome[1],
            observation_time=observation_time,
            expiry_time=expiry_time,
        )
        if check.status != "unavailable":
            cache.put(
                _cache_key(request, check_id),
                entry=_CacheEntry(
                    expires_monotonic_s=now_monotonic_s + static_cache_ttl_s,
                    check=check,
                    executable_identity=(
                        executable_identity if check_id == "required-tools" else None
                    ),
                ),
            )
            invalidated += 1
        checks.append(check)

    dynamic_checks = _owner_admission_check(owner_admission, wall_now())
    return ReadinessSnapshot(
        host=_host_identity(request),
        checks=tuple(checks),
        dynamic_checks=tuple(dynamic_checks),
        cache_reused=reused,
        cache_invalidated=invalidated,
        provider_calls=0,
        probe_calls=0,
    )


def _default_monotonic() -> float:
    return time.monotonic()


def _default_wall() -> datetime:
    return datetime.now(timezone.utc)


def _runner_role_check(request: ReadinessRequest) -> tuple[str, str]:
    if request.role == "builder":
        allowed = (
            (request.runner == "claude-code" and request.route == "gateway" and request.backend is None),
            (request.runner == "claude-code" and request.route == "subscription" and request.backend is None),
            (request.runner == "codex" and request.route == "gateway" and request.backend is None),
        )
        if any(allowed):
            return "satisfied", "declared builder runner/route is supported"
        return "mismatch", "known unsupported builder runner/route combination"

    if request.role == "judge":
        gateway = (
            request.runner == "gateway" and request.route == "gateway"
            and request.backend == _JUDGE_GATEWAY_BACKEND
            and bool(request.model)
        )
        private = (
            request.runner == "codex"
            and request.backend == _PRIVATE_SCORER_BACKEND
            and request.route == "subscription"
            and bool(request.model)
            and request.reasoning_effort in EFFORTS
        )
        if gateway or private:
            return "satisfied", "declared judge tuple is within the supported boundary"
        return "mismatch", "known unsupported judge runner/model/role combination"

    return "mismatch", f"unsupported readiness role {request.role}"


def _required_tools_check(
    request: ReadinessRequest,
    executable_identity: object,
) -> tuple[str, str]:
    if not request.required_tools:
        return "not_applicable", "manifest declares no required executable"
    missing = [tool for tool in request.required_tools if executable_identity is None]
    if missing:
        return (
            "mismatch",
            f"declared executable is missing: {', '.join(missing)}",
        )
    return "satisfied", "required executable identity was observed locally"


def _provider_qualification_check(
    provider_status: tuple[bool | None, str] | CredentialStatus,
) -> tuple[str, str]:
    if isinstance(provider_status, CredentialStatus):
        if provider_status.route == CredentialRoute.GATEWAY:
            return "not_applicable", "gateway route does not carry account qualification"
        if provider_status.code in {
            CredentialCode.MISSING_SOURCE,
            CredentialCode.LOCALLY_INELIGIBLE,
            CredentialCode.INVALID,
            CredentialCode.PROVIDER_REVOKED,
        }:
            return (
                "mismatch",
                f"credential status is {provider_status.code.value}; account qualification is not met",
            )
        return (
            "unavailable",
            "credential status is offline evidence; account qualification is unknown",
        )
    known, reason = provider_status
    if known is True:
        return "satisfied", reason
    if known is False:
        return "mismatch", reason
    return "unavailable", reason


def _owner_admission_check(
    owner_admission: Callable[[], tuple[tuple[str, str], ...]],
    observation_time: datetime,
) -> tuple[CheckRecord, ...]:
    try:
        states = owner_admission()
    except Exception:
        return (
            CheckRecord(
                check_id="owner-admission",
                status="unavailable",
                reason="current owner/admission state could not be read",
                observation_time=observation_time.isoformat(),
                expiry_time=None,
            ),
        )
    if len(states) != 1:
        return (
            CheckRecord(
                check_id="owner-admission",
                status="unavailable",
                reason="current owner/admission state is not one observation",
                observation_time=observation_time.isoformat(),
                expiry_time=None,
            ),
        )
    owner, admission = states[0]
    if owner == "free" and admission == "admitted":
        status, reason = "satisfied", "free/admitted"
    else:
        status, reason = "mismatch", f"{owner}/{admission}"
    return (
        CheckRecord(
            check_id="owner-admission",
            status=status,
            reason=reason,
            observation_time=observation_time.isoformat(),
            expiry_time=None,
        ),
    )


def _host_identity(request: ReadinessRequest) -> HostIdentity:
    return HostIdentity(
        observed_host_id=request.observed_host_id,
        boot_identity=_named_identity(
            request.boot_identity,
            "worker boot identity is unavailable",
        ),
        deployment_identity=_named_identity(
            request.deployment_identity,
            "deployment identity is unavailable",
        ),
    )


def _named_identity(value: str | None, unavailable_reason: str) -> ReceiptValue:
    if value is None:
        return ReceiptValue(value=None, source=None, reason=unavailable_reason)
    return ReceiptValue(
        value=value,
        source="observed worker",
        reason=None,
    )


def _cache_key(request: ReadinessRequest, check_id: str) -> tuple[object, ...]:
    return (
        READINESS_CHECK_VERSION,
        check_id,
        request.role,
        request.runner,
        request.backend,
        request.model,
        request.route,
        request.reasoning_effort,
        request.required_tools,
        request.config_fingerprint,
        request.standards_fingerprint,
        request.policy_version,
        request.observed_host_id,
        request.boot_identity,
        request.deployment_identity,
        request.credential_owner_generation,
        request.credential_expiry_epoch_s,
    )


def local_executable_identity(
    name: str,
    *,
    path: str | None = None,
) -> tuple[str, Path, int, int] | None:
    """Resolve one executable name and its local file identity.

    This is intentionally only a filesystem observation; it never executes or
    hashes the executable and never treats a symlink target as a command.
    """
    found = shutil.which(name, mode=os.X_OK, path=path or os.environ.get("PATH", ""))
    if found is None:
        return None
    try:
        path_value = Path(found).resolve(strict=False)
        stat_result = path_value.stat()
    except OSError:
        return None
    return name, path_value, stat_result.st_size, stat_result.st_mtime_ns
