"""Non-creating inspection of the runtime bindings used on one host."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from factory.attestation.journal import (
    DEFAULT_JOURNAL_PATH,
    ERGANE_JOURNAL_PATH_ENV,
    FACTORY_JOURNAL_PATH_ENV,
)
from factory.activities.usage_activities import (
    DEFAULT_LEDGER_PATH,
    ERGANE_LEDGER_PATH_ENV,
)
from factory.activities.verify_activities import (
    DEFAULT_VERIFICATION_DB_PATH,
    ERGANE_VERIFICATION_DB_PATH_ENV,
)
from factory.env import (
    ERGANE_ROOT_ENV,
    FACTORY_ROOT_ENV,
    FACTORY_LEDGER_PATH_ENV,
    FACTORY_VERIFICATION_DB_PATH_ENV,
)
from factory.workgraph.worktree import (
    DEFAULT_RUNTIME_ROOT,
    LEGACY_FACTORY_ROOT,
    RuntimeRootChoice,
    resolve_runtime_root,
)


@dataclass(frozen=True)
class RuntimeBinding:
    """One observed path and the declaration that selected it."""

    path: Path
    source: str
    exists: bool
    reason: str | None


@dataclass(frozen=True)
class RuntimeRootBinding(RuntimeBinding):
    """The root name selected by the existing runtime-root rules."""

    choice: RuntimeRootChoice
    modern_path: Path
    legacy_path: Path
    modern_exists: bool
    legacy_exists: bool


@dataclass(frozen=True)
class RuntimeBindings:
    """The distinct stores read and written by the existing runtime callers."""

    runtime_root: RuntimeRootBinding
    ledger: RuntimeBinding
    verification: RuntimeBinding
    packet: RuntimeBinding
    launch_journal: RuntimeBinding
    mismatches: tuple[tuple[str, str], ...] = ()


def project_runtime_bindings(
    host_cwd: Path | str,
    *,
    env: Mapping[str, str] | None = None,
    packet_root: Path | str | None = None,
    expected: Mapping[str, Path | str] | None = None,
) -> RuntimeBindings:
    """Project absolute runtime and store bindings without mutating the host.

    `host_cwd` is the working directory of the host whose bindings are being
    described, not necessarily the CLI process working directory. Store
    defaults and relative overrides are resolved against it.
    """
    cwd = _absolute(Path(host_cwd))
    observed_env: Mapping[str, str] = {} if env is None else env

    runtime_path, choice, source = resolve_runtime_root(observed_env, cwd)
    if not runtime_path.is_absolute():
        runtime_path = cwd / runtime_path
    runtime_path = _absolute(runtime_path)
    modern_path = _absolute(cwd / DEFAULT_RUNTIME_ROOT)
    legacy_path = _absolute(cwd / LEGACY_FACTORY_ROOT)
    modern_exists = modern_path.is_dir()
    legacy_exists = legacy_path.is_dir()
    runtime_reason = _root_reason(
        observed_env, choice, modern_exists, legacy_exists
    )
    runtime_root = RuntimeRootBinding(
        path=_absolute(runtime_path),
        source=source or _root_source(choice),
        exists=runtime_path.is_dir(),
        reason=runtime_reason,
        choice=choice,
        modern_path=modern_path,
        legacy_path=legacy_path,
        modern_exists=modern_exists,
        legacy_exists=legacy_exists,
    )

    ledger = _store_binding(
        observed_env,
        cwd,
        ERGANE_LEDGER_PATH_ENV,
        FACTORY_LEDGER_PATH_ENV,
        DEFAULT_LEDGER_PATH,
        default_source="default:.factory/ledger.db",
    )
    verification = _store_binding(
        observed_env,
        cwd,
        ERGANE_VERIFICATION_DB_PATH_ENV,
        FACTORY_VERIFICATION_DB_PATH_ENV,
        DEFAULT_VERIFICATION_DB_PATH,
        default_source="default:.factory/verification.db",
    )
    launch_journal = _store_binding(
        observed_env,
        cwd,
        ERGANE_JOURNAL_PATH_ENV,
        FACTORY_JOURNAL_PATH_ENV,
        DEFAULT_JOURNAL_PATH,
        default_source="default:.factory/attestation.db",
    )
    packet_source, packet_base = _packet_base(
        packet_root, cwd, observed_env, launch_journal
    )
    packet = RuntimeBinding(
        path=_absolute(packet_base / "attestation" / "packets"),
        source=packet_source,
        exists=(packet_base / "attestation" / "packets").is_dir(),
        reason=(
            "packet directory does not exist"
            if not (packet_base / "attestation" / "packets").is_dir()
            else None
        ),
    )
    return RuntimeBindings(
        runtime_root=runtime_root,
        ledger=ledger,
        verification=verification,
        packet=packet,
        launch_journal=launch_journal,
        mismatches=_expected_mismatches(
            RuntimeBindings(
                runtime_root=runtime_root,
                ledger=ledger,
                verification=verification,
                packet=packet,
                launch_journal=launch_journal,
            ),
            expected,
        ),
    )


def _root_reason(
    env: Mapping[str, str],
    choice: RuntimeRootChoice,
    modern_exists: bool,
    legacy_exists: bool,
) -> str | None:
    if modern_exists and legacy_exists:
        return (
            f"legacy {LEGACY_FACTORY_ROOT} directory is ignored in favor of "
            f"{DEFAULT_RUNTIME_ROOT}"
        )
    if not modern_exists and not legacy_exists:
        return "runtime root does not exist"
    return None


def _root_source(choice: RuntimeRootChoice) -> str:
    return {
        RuntimeRootChoice.NEW: f"default:{DEFAULT_RUNTIME_ROOT.as_posix()}",
        RuntimeRootChoice.LEGACY: f"legacy:{LEGACY_FACTORY_ROOT.as_posix()}",
        RuntimeRootChoice.OVERRIDE: "override",
    }[choice]


def _store_binding(
    env: Mapping[str, str],
    cwd: Path,
    new_name: str,
    old_name: str,
    default: Path,
    *,
    default_source: str,
) -> RuntimeBinding:
    new_value = env.get(new_name)
    old_value = env.get(old_name)
    if new_value is not None:
        value, source = new_value, new_name
    elif old_value is not None:
        value, source = old_value, old_name
    else:
        value, source = default, default_source
    path = _absolute(cwd / value)
    exists = path.exists()
    return RuntimeBinding(
        path=path,
        source=source,
        exists=exists,
        reason=None if exists else "store does not exist",
    )


def _packet_base(
    packet_root: Path | str | None,
    cwd: Path,
    env: Mapping[str, str],
    launch_journal: RuntimeBinding,
) -> tuple[str, Path]:
    if packet_root is not None:
        return "packet_root", _absolute(cwd / Path(packet_root))
    return "launch journal parent", launch_journal.path.parent


def _expected_mismatches(
    bindings: RuntimeBindings,
    expected: Mapping[str, Path | str] | None,
) -> tuple[tuple[str, str], ...]:
    if not expected:
        return ()
    actual = {
        "runtime_root": bindings.runtime_root,
        "ledger": bindings.ledger,
        "verification": bindings.verification,
        "packet": bindings.packet,
        "launch_journal": bindings.launch_journal,
    }
    mismatches: list[tuple[str, str]] = []
    for name, value in expected.items():
        if name not in actual:
            mismatches.append((name, "unknown expected binding name"))
        elif actual[name].path != _absolute(Path(value)):
            mismatches.append(
                (
                    name,
                    f"expected {name} binding does not match actual binding",
                )
            )
    return tuple(mismatches)


def _absolute(path: Path) -> Path:
    return path.resolve(strict=False)
