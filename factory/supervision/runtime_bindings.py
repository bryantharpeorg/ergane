"""Non-creating inspection of the runtime stores a host will actually use."""

from __future__ import annotations

import os

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from factory.activities.usage_activities import (
    DEFAULT_ATTESTATION_PATH,
    DEFAULT_LEDGER_PATH,
    ERGANE_ATTESTATION_PATH_ENV,
    ERGANE_LEDGER_PATH_ENV,
    ATTESTATION_PATH_ENV,
    FACTORY_LEDGER_PATH_ENV,
)
from factory.activities.verify_activities import (
    DEFAULT_VERIFICATION_DB_PATH,
    ERGANE_VERIFICATION_DB_PATH_ENV,
    FACTORY_VERIFICATION_DB_PATH_ENV,
)
from factory.env import resolve_env_path
from factory.workgraph.worktree import (
    FactoryRootSelection,
    select_factory_root,
)


@dataclass(frozen=True)
class RuntimeBinding:
    """One absolute store binding and the selection decision behind it."""

    path: Path
    source: str
    selection: str
    exists: bool
    unavailable_reason: str | None
    competing_path: Path | None = None
    note: str | None = None


@dataclass(frozen=True)
class RuntimeBindings:
    """The distinct runtime stores used by their existing callers."""

    runtime_root: RuntimeBinding
    ledger: RuntimeBinding
    verification: RuntimeBinding
    packet: RuntimeBinding
    launch_journal: RuntimeBinding
    observed_cwd: Path


def _host_cwd(cwd: Path | str | None) -> Path:
    return Path(cwd).resolve(strict=False) if cwd is not None else Path.cwd()


def _absolute(base: Path, value: str | Path) -> Path:
    path = Path(value)
    return (path if path.is_absolute() else base / path).resolve(strict=False)


def _binding(
    value: str | Path,
    *,
    base: Path,
    source: str,
    selection: str,
    require_file: bool,
    note: str | None = None,
) -> RuntimeBinding:
    path = _absolute(base, value)
    exists = path.is_dir() if not require_file else path.exists()
    reason = None
    if not exists:
        reason = f"selected {source} path is missing"
    elif require_file and not path.is_file():
        reason = "selected path is not a file"
    elif not require_file and not path.is_dir():
        reason = "selected path is not a directory"
    return RuntimeBinding(
        path=path,
        source=source,
        selection=selection,
        exists=exists,
        unavailable_reason=reason,
        note=note,
    )


def _env_source(new_name: str, old_name: str, env: Mapping[str, str] | None) -> str:
    values = os.environ if env is None else env
    if values.get(new_name) is not None:
        return new_name
    if values.get(old_name) is not None:
        return old_name
    return "default"


def project_runtime_bindings(
    env: Mapping[str, str] | None = None,
    *,
    cwd: Path | str | None = None,
    packet_root: Path | str | None = None,
) -> RuntimeBindings:
    """Project the absolute bindings without creating, opening or migrating them."""
    host_cwd = _host_cwd(cwd)
    root = select_factory_root(env, host_cwd)
    runtime_root = RuntimeBinding(
        path=root.path,
        source=root.source or "default",
        selection=root.choice.value,
        exists=root.exists,
        unavailable_reason=root.unavailable_reason,
        competing_path=root.competing_path,
        note=root.note,
    )

    ledger = _binding(
        resolve_env_path(
            ERGANE_LEDGER_PATH_ENV,
            FACTORY_LEDGER_PATH_ENV,
            DEFAULT_LEDGER_PATH,
            env=env,
        ),
        base=host_cwd,
        source=_env_source(ERGANE_LEDGER_PATH_ENV, FACTORY_LEDGER_PATH_ENV, env),
        selection="ledger",
        require_file=True,
    )
    verification = _binding(
        resolve_env_path(
            ERGANE_VERIFICATION_DB_PATH_ENV,
            FACTORY_VERIFICATION_DB_PATH_ENV,
            DEFAULT_VERIFICATION_DB_PATH,
            env=env,
        ),
        base=host_cwd,
        source=_env_source(
            ERGANE_VERIFICATION_DB_PATH_ENV,
            FACTORY_VERIFICATION_DB_PATH_ENV,
            env,
        ),
        selection="verification",
        require_file=True,
    )
    launch_journal = _binding(
        resolve_env_path(
            ERGANE_ATTESTATION_PATH_ENV,
            ATTESTATION_PATH_ENV,
            DEFAULT_ATTESTATION_PATH,
            env=env,
        ),
        base=host_cwd,
        source=_env_source(
            ERGANE_ATTESTATION_PATH_ENV,
            ATTESTATION_PATH_ENV,
            env,
        ),
        selection="launch_journal",
        require_file=True,
    )

    if packet_root is None:
        packet_value = launch_journal.path.parent / "attestation.db"
        packet_source = "launch journal parent"
    else:
        packet_value = Path(packet_root) / "attestation.db"
        packet_source = "declared packet root"
    packet = _binding(
        packet_value,
        base=host_cwd,
        source=packet_source,
        selection="packet",
        require_file=True,
    )

    return RuntimeBindings(
        runtime_root=runtime_root,
        ledger=ledger,
        verification=verification,
        packet=packet,
        launch_journal=launch_journal,
        observed_cwd=host_cwd,
    )
