"""Tests for non-creating runtime binding inspection."""

from __future__ import annotations

from pathlib import Path

import pytest

import factory.workgraph.worktree as worktree_module
from factory.workgraph.worktree import (
    DEFAULT_RUNTIME_ROOT,
    LEGACY_FACTORY_ROOT,
    RuntimeRootChoice,
    resolve_factory_root,
)

from factory.supervision.runtime_bindings import (
    RuntimeBinding,
    project_runtime_bindings,
)


def test_explicit_cwd_and_modern_override_are_host_bound(tmp_path: Path) -> None:
    host_cwd = tmp_path / "worker-host"
    host_cwd.mkdir()
    cli_cwd = tmp_path / "cli-host"

    bindings = project_runtime_bindings(
        host_cwd, env={"ERGANE_ROOT": str(tmp_path / "remote-runtime")}
    )

    assert bindings.runtime_root.path == tmp_path / "remote-runtime"
    assert bindings.runtime_root.source == "ERGANE_ROOT"
    assert bindings.runtime_root.exists is False
    assert bindings.runtime_root.reason == "runtime root does not exist"
    assert cli_cwd.exists() is False


def test_legacy_override_wins_ambient_directories(tmp_path: Path) -> None:
    host_cwd = tmp_path / "worker-host"
    host_cwd.mkdir()

    bindings = project_runtime_bindings(
        host_cwd, env={"FACTORY_ROOT": str(host_cwd / "legacy-root")}
    )

    assert bindings.runtime_root.path == host_cwd / "legacy-root"
    assert bindings.runtime_root.source == "FACTORY_ROOT"
    assert bindings.runtime_root.exists is False


def test_missing_and_competing_roots_are_observed_without_creation(
    tmp_path: Path,
) -> None:
    absent = project_runtime_bindings(tmp_path, env={})
    absent_before = _tree_identity(tmp_path)

    assert absent.runtime_root.choice == RuntimeRootChoice.NEW
    assert absent.runtime_root.path == tmp_path / DEFAULT_RUNTIME_ROOT
    assert absent.runtime_root.modern_exists is False
    assert absent.runtime_root.legacy_exists is False
    assert absent.runtime_root.reason == "runtime root does not exist"
    assert _tree_identity(tmp_path) == absent_before

    legacy = tmp_path / LEGACY_FACTORY_ROOT
    legacy.mkdir()
    (legacy / "ledger.db").write_bytes(b"legacy")
    modern = tmp_path / DEFAULT_RUNTIME_ROOT
    modern.mkdir()
    (modern / "verification.db").write_bytes(b"modern")
    competing_before = _tree_identity(tmp_path)

    competing = project_runtime_bindings(tmp_path, env={})

    assert competing.runtime_root.choice == RuntimeRootChoice.NEW
    assert competing.runtime_root.path == modern
    assert competing.runtime_root.modern_exists is True
    assert competing.runtime_root.legacy_exists is True
    assert competing.runtime_root.reason == (
        "legacy .factory directory is ignored in favor of .ergane"
    )
    assert _tree_identity(tmp_path) == competing_before


def test_creating_wrapper_keeps_default_creation_behavior(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("ERGANE_ROOT", raising=False)
    monkeypatch.delenv("FACTORY_ROOT", raising=False)
    worktree_module._DEPRECATED_LEGACY_ROOT = None
    project_runtime_bindings(tmp_path, env={})

    assert (tmp_path / DEFAULT_RUNTIME_ROOT).exists() is False
    root, choice, _source = resolve_factory_root()

    assert root.resolve() == tmp_path / DEFAULT_RUNTIME_ROOT
    assert choice is RuntimeRootChoice.NEW
    assert (tmp_path / DEFAULT_RUNTIME_ROOT).is_dir()


def _tree_identity(root: Path) -> tuple[tuple[str, bool, int], ...]:
    return tuple(
        (
            path.relative_to(root).as_posix(),
            path.is_dir(),
            path.stat().st_size if path.is_file() else -1,
        )
        for path in sorted(root.rglob("*"))
    )
