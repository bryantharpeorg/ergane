"""US3: optional readiness requirements and bounded static checks."""

from __future__ import annotations

import asyncio
import subprocess
from pathlib import Path

import pytest

from factory.supervision.readiness_checks import (
    ReadinessCache,
    ReadinessRequest,
    collect_readiness,
    local_executable_identity,
)
from factory.workgraph.credential_status import (
    CredentialCode,
    CredentialRoute,
    CredentialRunner,
    CredentialStatus,
)
from tests.test_201_us2_receipt_fixtures import base_receipt

from factory.verify.factory_yaml import FactoryConfigError, parse_factory_config


_TOOL_TOO_LONG = "c" * 129


def _manifest(readiness: str = "readiness: {}") -> str:
    return "\n".join(
        (
            "version: 2",
            "runtime: bwrap",
            "gates:",
            '  test: "true"',
            readiness,
        )
    )


def test_omitted_readiness_preserves_manifest_and_defaults() -> None:
    config = parse_factory_config(_manifest("readiness: {}"))
    omitted = parse_factory_config(
        "\n".join(("version: 2", "runtime: bwrap", "gates:", '  test: "true"'))
    )

    assert config.readiness is not None
    assert config.readiness.required_tools == ()
    assert config.readiness.static_cache_ttl_s == 300
    assert omitted.readiness is None


def test_readiness_resolves_valid_tool_names_and_bound_once() -> None:
    config = parse_factory_config(
        _manifest(
            "readiness:\n"
            "  required_tools:\n"
            "    - codex\n"
            "    - claude\n"
            "  static_cache_ttl_s: 0\n"
        )
    )

    assert config.readiness is not None
    assert config.readiness.required_tools == ("codex", "claude")
    assert config.readiness.static_cache_ttl_s == 0


@pytest.mark.parametrize(
    ("readiness", "rule"),
    [
        ("readiness:\n  unknown: true", "readiness_key"),
        ("readiness:\n  required_tools: true", "required_tools"),
        ("readiness:\n  required_tools: [codex, codex]", "required_tools"),
        ("readiness:\n  required_tools: ['/usr/bin/codex']", "required_tools"),
        ("readiness:\n  required_tools: ['bad name']", "required_tools"),
        ("readiness:\n  required_tools: ['codex\\x2f']", "required_tools"),
        (f"readiness:\n  required_tools: ['{_TOOL_TOO_LONG}']", "required_tools"),
        ("readiness:\n  required_tools: [1]", "required_tools"),
        ("readiness:\n  static_cache_ttl_s: true", "static_cache_ttl_s"),
        ("readiness:\n  static_cache_ttl_s: -1", "static_cache_ttl_s"),
        ("readiness:\n  static_cache_ttl_s: 3601", "static_cache_ttl_s"),
        ("readiness:\n  static_cache_ttl_s: '300'", "static_cache_ttl_s"),
    ],
)
def test_malformed_readiness_refuses_manifest(readiness: str, rule: str) -> None:
    with pytest.raises(FactoryConfigError) as raised:
        parse_factory_config(_manifest(readiness))

    assert raised.value.rule == rule


def test_more_than_32_unique_tools_refuse_manifest(tmp_path: Path) -> None:
    tools = "\n".join(f"      - tool-{index:02d}" for index in range(33))
    with pytest.raises(FactoryConfigError) as raised:
        parse_factory_config(
            _manifest(
                "readiness:\n"
                "  required_tools:\n"
                f"{tools}\n"
            )
        )

    assert raised.value.rule == "required_tools"


def _request(**overrides):
    values = {
        "role": "builder",
        "runner": "claude-code",
        "backend": None,
        "model": None,
        "route": "gateway",
        "reasoning_effort": None,
        "required_tools": (),
        "config_fingerprint": "a" * 64,
        "standards_fingerprint": "b" * 64,
        "policy_version": "1",
        "observed_host_id": "host-a",
        "boot_identity": "boot-1",
        "deployment_identity": "deployment-1",
        "credential_owner_generation": 7,
        "credential_expiry_epoch_s": 1800.0,
    }
    values.update(overrides)
    return ReadinessRequest(**values)


def _tool_identity(name: str, *, present: bool = True):
    if not present:
        return None
    return (name, Path(f"/fixtures/{name}"), 1024, 123456789)


def _changed_tool_identity(name: str):
    return (name, Path(f"/fixtures/{name}"), 2048, 123456790)


def _static_provider(status: bool | None, reason: str):
    return (status, reason)


class _DynamicState:
    """Controlled stand-in for the caller's current owner/admission state."""

    def __init__(self, owner: str = "free", admission: str = "admitted"):
        self.owner = owner
        self.admission = admission

    def current(self):
        return ((self.owner, self.admission),)


def test_supported_and_missing_roles_are_distinct_static_outcomes() -> None:
    supported = collect_readiness(
        _request(), ReadinessCache(),
        executable_identity=_tool_identity("codex"),
        provider_status=_static_provider(True, "not a provider call"),
        owner_admission=_DynamicState().current,
    )
    missing = collect_readiness(
        _request(required_tools=("missing-browser",)),
        ReadinessCache(),
        executable_identity=None,
        provider_status=_static_provider(True, "no provider call"),
        owner_admission=_DynamicState().current,
    )

    assert supported.cache_reused == 0
    assert supported.cache_invalidated == 3
    assert next(row for row in supported.checks if row.check_id == "runner-role").status == "satisfied"
    assert next(row for row in missing.checks if row.check_id == "runner-role").status == "satisfied"
    assert next(row for row in missing.checks if row.check_id == "required-tools").status == "mismatch"


@pytest.mark.parametrize(
    "overrides",
    [
        {"role": "judge", "runner": "claude-code", "model": "gateway-model"},
        {"role": "builder", "runner": "codex", "backend": "codex-subscription"},
        {"role": "judge", "runner": "codex", "backend": "codex-subscription",
         "route": "subscription", "model": "private-model", "reasoning_effort": "bogus"},
    ],
)
def test_known_unsupported_runner_role_model_combination_refuses(
    overrides: dict[str, object],
) -> None:
    result = collect_readiness(
        _request(**overrides), ReadinessCache(),
        executable_identity=None,
        provider_status=_static_provider(None, "qualification unknown"),
        owner_admission=_DynamicState().current,
    )

    check = next(row for row in result.checks if row.check_id == "runner-role")
    assert check.status == "mismatch"
    assert "unsupported" in check.reason


def test_unknown_qualification_is_unavailable_and_unqualified_is_mismatch() -> None:
    unknown = collect_readiness(
        _request(role="judge", runner="codex", backend="codex-subscription",
                 route="subscription", model="private-model",
                 reasoning_effort="medium"),
        ReadinessCache(),
        executable_identity=_tool_identity("codex"),
        provider_status=_static_provider(None, "account qualification was not observed"),
        owner_admission=_DynamicState().current,
    )
    unqualified = collect_readiness(
        _request(role="judge", runner="codex", backend="codex-subscription",
                 route="subscription", model="private-model",
                 reasoning_effort="medium"),
        ReadinessCache(),
        executable_identity=_tool_identity("codex"),
        provider_status=_static_provider(False, "declared account is unqualified"),
        owner_admission=_DynamicState().current,
    )

    assert next(
        row for row in unknown.checks if row.check_id == "provider-qualification"
    ).status == "unavailable"
    assert next(
        row for row in unqualified.checks if row.check_id == "provider-qualification"
    ).status == "mismatch"


def test_checking_never_invokes_commands_providers_or_mutations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse(*args: object, **kwargs: object):
        raise AssertionError("readiness invoked an external effect")

    monkeypatch.setattr(subprocess, "run", refuse)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", refuse)
    monkeypatch.setattr("factory.verify.codex_judge.complete", refuse)

    result = collect_readiness(
        _request(required_tools=("missing-browser",)),
        ReadinessCache(),
        executable_identity=None,
        provider_status=_static_provider(None, "qualification was not observed"),
        owner_admission=_DynamicState().current,
    )

    assert result.provider_calls == 0
    assert result.probe_calls == 0
    assert next(row for row in result.checks if row.check_id == "required-tools").status == "mismatch"


def test_local_executable_lookup_uses_filesystem_only(tmp_path: Path) -> None:
    tool = tmp_path / "tool-under-test"
    tool.write_bytes(b"#!/bin/sh\n")
    tool.chmod(0o700)

    found = local_executable_identity("tool-under-test", path=str(tmp_path))
    absent = local_executable_identity("not-installed", path=str(tmp_path))

    assert found is not None
    assert found[1] == tool.resolve()
    assert absent is None


def test_differently_deployed_worker_uses_only_observed_identity() -> None:
    worker_one = collect_readiness(
        _request(boot_identity="boot-worker-1"), ReadinessCache(),
        executable_identity=_tool_identity("codex"),
        provider_status=_static_provider(None, "no provider probe"),
        owner_admission=_DynamicState().current,
    )
    worker_two = collect_readiness(
        _request(
            observed_host_id="host-b", boot_identity="boot-worker-2",
            deployment_identity=None,
        ),
        ReadinessCache(),
        executable_identity=_tool_identity("codex"),
        provider_status=_static_provider(None, "no provider probe"),
        owner_admission=_DynamicState().current,
    )

    assert worker_one.host.observed_host_id == "host-a"
    assert worker_one.host.boot_identity.value == "boot-worker-1"
    assert worker_two.host.observed_host_id == "host-b"
    assert worker_two.host.boot_identity.value == "boot-worker-2"
    assert worker_two.host.deployment_identity.value is None
    assert worker_two.host.deployment_identity.reason == "deployment identity is unavailable"


def test_empty_floor_has_no_invented_worker_identity_or_execution() -> None:
    result = collect_readiness(
        _request(boot_identity=None, deployment_identity=None),
        ReadinessCache(),
        executable_identity=None,
        provider_status=_static_provider(None, "no provider probe"),
        owner_admission=_DynamicState().current,
    )

    assert result.host.boot_identity.value is None
    assert result.host.boot_identity.reason == "worker boot identity is unavailable"
    assert result.host.deployment_identity.value is None
    assert result.provider_calls == 0
    assert result.probe_calls == 0


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        (CredentialCode.ELIGIBLE, "unavailable"),
        (CredentialCode.MISSING_SOURCE, "mismatch"),
        (CredentialCode.LOCALLY_INELIGIBLE, "mismatch"),
        (CredentialCode.RECOVERABLE, "unavailable"),
    ],
)
def test_redacted_credential_status_does_not_supply_provider_qualification(
    code: CredentialCode,
    expected: str,
) -> None:
    result = collect_readiness(
        _request(), ReadinessCache(),
        executable_identity=_tool_identity("codex"),
        provider_status=CredentialStatus(
            runner=CredentialRunner.CODEX,
            route=CredentialRoute.SUBSCRIPTION,
            code=code,
        ),
        owner_admission=_DynamicState().current,
    )

    assert next(
        row for row in result.checks if row.check_id == "provider-qualification"
    ).status == expected


def test_static_cache_reuses_unchanged_evidence_within_bound() -> None:
    cache = ReadinessCache()
    first = collect_readiness(
        _request(), cache, executable_identity=_tool_identity("codex"),
        provider_status=_static_provider(True, "no provider call"),
        owner_admission=_DynamicState().current, monotonic_time=lambda: 100.0,
    )
    second = collect_readiness(
        _request(), cache, executable_identity=_tool_identity("codex"),
        provider_status=_static_provider(True, "no provider call"),
        owner_admission=_DynamicState().current, monotonic_time=lambda: 250.0,
    )

    assert first.cache_invalidated == 3
    assert second.cache_reused == 3
    assert second.cache_invalidated == 0


@pytest.mark.parametrize(
    "overrides",
    [
        {"config_fingerprint": "c" * 64},
        {"standards_fingerprint": "d" * 64},
        {"boot_identity": "boot-2"},
        {"credential_owner_generation": 8},
        {"credential_expiry_epoch_s": 1900.0},
    ],
)
def test_each_static_identity_change_invalidates_affected_evidence(
    overrides: dict[str, object],
) -> None:
    cache = ReadinessCache()
    base = collect_readiness(
        _request(), cache, executable_identity=_tool_identity("codex"),
        provider_status=_static_provider(True, "no provider call"),
        owner_admission=_DynamicState().current, monotonic_time=lambda: 100.0,
    )
    changed = collect_readiness(
        _request(**overrides), cache, executable_identity=_tool_identity("codex"),
        provider_status=_static_provider(True, "no provider call"),
        owner_admission=_DynamicState().current, monotonic_time=lambda: 101.0,
    )

    assert base.cache_invalidated == 3
    assert changed.cache_reused == 0
    assert changed.cache_invalidated == 3


def test_executable_identity_change_is_restat_on_use() -> None:
    cache = ReadinessCache()
    first = collect_readiness(
        _request(required_tools=("codex",)), cache,
        executable_identity=_changed_tool_identity("codex"),
        provider_status=_static_provider(True, "no provider call"),
        owner_admission=_DynamicState().current, monotonic_time=lambda: 100.0,
    )
    changed = collect_readiness(
        _request(required_tools=("codex",)), cache,
        executable_identity=_tool_identity("codex", present=True),
        provider_status=_static_provider(True, "no provider call"),
        owner_admission=_DynamicState().current, monotonic_time=lambda: 100.0,
    )

    assert first.cache_reused == 0
    assert changed.cache_invalidated == 1
    assert changed.cache_reused == 2


def test_zero_ttl_and_expiry_disable_reuse() -> None:
    zero = ReadinessCache()
    config = parse_factory_config(_manifest("readiness:\n  static_cache_ttl_s: 0"))
    resolved_ttl = config.readiness.static_cache_ttl_s
    assert resolved_ttl == 0
    first = collect_readiness(
        _request(required_tools=()), zero,
        executable_identity=None,
        provider_status=_static_provider(True, "no provider call"),
        owner_admission=_DynamicState().current, monotonic_time=lambda: 100.0,
        static_cache_ttl_s=resolved_ttl,
    )
    second = collect_readiness(
        _request(required_tools=()), zero,
        executable_identity=None,
        provider_status=_static_provider(True, "no provider call"),
        owner_admission=_DynamicState().current, monotonic_time=lambda: 100.0,
        static_cache_ttl_s=resolved_ttl,
    )
    expired = ReadinessCache()
    initial = collect_readiness(
        _request(required_tools=()), expired,
        executable_identity=None,
        provider_status=_static_provider(True, "no provider call"),
        owner_admission=_DynamicState().current, monotonic_time=lambda: 100.0,
    )
    later = collect_readiness(
        _request(required_tools=()), expired,
        executable_identity=None,
        provider_status=_static_provider(True, "no provider call"),
        owner_admission=_DynamicState().current, monotonic_time=lambda: 401.0,
    )

    assert first.cache_reused == 0 and second.cache_reused == 0
    assert initial.cache_invalidated == 3 and later.cache_reused == 0


def test_unavailable_identity_disables_reuse() -> None:
    cache = ReadinessCache()
    request = _request(boot_identity=None, deployment_identity=None)
    first = collect_readiness(
        request, cache, executable_identity=None,
        provider_status=_static_provider(True, "no provider call"),
        owner_admission=_DynamicState().current, monotonic_time=lambda: 100.0,
    )
    second = collect_readiness(
        request, cache, executable_identity=None,
        provider_status=_static_provider(True, "no provider call"),
        owner_admission=_DynamicState().current, monotonic_time=lambda: 100.0,
    )

    assert first.cache_reused == 0
    assert second.cache_reused == 0


def test_cache_is_bounded_by_eviction() -> None:
    cache = ReadinessCache()
    for index in range(129):
        collect_readiness(
            _request(boot_identity=f"boot-{index}"), cache,
            executable_identity=None,
            provider_status=_static_provider(True, "no provider call"),
            owner_admission=_DynamicState().current, monotonic_time=lambda: 100.0,
        )

    assert len(cache) == 128


def test_owner_and_admission_are_always_rechecked() -> None:
    cache = ReadinessCache()
    calls = 0
    dynamic = _DynamicState()

    def current():
        nonlocal calls
        calls += 1
        if calls == 2:
            dynamic.owner = "owned"
            dynamic.admission = "fenced"
        return ((dynamic.owner, dynamic.admission),)

    first = collect_readiness(
        _request(), cache, executable_identity=_tool_identity("codex"),
        provider_status=_static_provider(True, "no provider call"),
        owner_admission=current, monotonic_time=lambda: 100.0,
    )
    second = collect_readiness(
        _request(), cache, executable_identity=_tool_identity("codex"),
        provider_status=_static_provider(True, "no provider call"),
        owner_admission=current, monotonic_time=lambda: 100.0,
    )

    assert calls == 2
    assert first.dynamic_checks[0].reason == "free/admitted"
    assert second.dynamic_checks[0].status == "mismatch"
    assert second.dynamic_checks[0].reason == "owned/fenced"
