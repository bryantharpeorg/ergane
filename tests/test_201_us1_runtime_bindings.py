"""US1: runtime binding inspection reports actual paths without side effects."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from factory.activities.usage_activities import _journal_path, _ledger_path
from factory.activities.verify_activities import _store_path
from factory.cli.nouns import build
from factory.attestation.journal import journal_path
from factory.supervision.runtime_bindings import project_runtime_bindings
from factory.workgraph.worktree import (
    DEFAULT_RUNTIME_ROOT,
    LEGACY_FACTORY_ROOT,
    RuntimeRootChoice,
    resolve_factory_root,
)


def _filesystem_snapshot(root: Path) -> set[str]:
    return {
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.name != ".DS_Store"
    }


def _unset_roots(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "ERGANE_ROOT",
        "FACTORY_ROOT",
        "ERGANE_LEDGER_PATH",
        "FACTORY_LEDGER_PATH",
        "ERGANE_VERIFICATION_DB_PATH",
        "FACTORY_VERIFICATION_DB_PATH",
        "ERGANE_ATTESTATION_DB",
        "FACTORY_ATTESTATION_DB",
    ):
        monkeypatch.delenv(name, raising=False)


def test_projection_uses_observed_cwd_and_does_not_create_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A remote projection is absolute and resolves against its declared cwd."""
    _unset_roots(monkeypatch)
    host_cwd = tmp_path / "worker-host"
    host_cwd.mkdir()
    before = _filesystem_snapshot(tmp_path)

    projection = project_runtime_bindings(
        env={
            "ERGANE_ROOT": str(tmp_path / "remote-runtime"),
            "ERGANE_LEDGER_PATH": "ledger.db",
            "ERGANE_VERIFICATION_DB_PATH": "verification.db",
            "ERGANE_ATTESTATION_DB": "launch.db",
        },
        cwd=host_cwd,
        packet_root=tmp_path / "packet-root",
    )

    assert projection.observed_cwd == host_cwd.resolve(strict=False)
    assert projection.runtime_root.path == (tmp_path / "remote-runtime").resolve(
        strict=False
    )
    assert projection.ledger.path == (host_cwd / "ledger.db").resolve(strict=False)
    assert projection.verification.path == (host_cwd / "verification.db").resolve(
        strict=False
    )
    assert projection.launch_journal.path == (host_cwd / "launch.db").resolve(
        strict=False
    )
    assert projection.packet.path == (tmp_path / "packet-root" / "attestation.db").resolve(
        strict=False
    )
    assert _filesystem_snapshot(tmp_path) == before


def test_projection_preserves_modern_over_legacy_env_precedence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both override names are projected, with the modern name winning."""
    _unset_roots(monkeypatch)
    projection = project_runtime_bindings(
        env={
            "ERGANE_ROOT": str(tmp_path / "modern"),
            "FACTORY_ROOT": str(tmp_path / "legacy"),
        },
        cwd=tmp_path,
    )

    assert projection.runtime_root.path == (tmp_path / "modern").resolve(strict=False)
    assert projection.runtime_root.source == "ERGANE_ROOT"
    assert projection.runtime_root.selection == RuntimeRootChoice.OVERRIDE


@pytest.mark.parametrize(
    ("legacy", "modern", "expected_choice", "expected_path"),
    (
        (False, False, RuntimeRootChoice.NEW, DEFAULT_RUNTIME_ROOT),
        (True, False, RuntimeRootChoice.LEGACY, LEGACY_FACTORY_ROOT),
        (True, True, RuntimeRootChoice.NEW, DEFAULT_RUNTIME_ROOT),
    ),
)
def test_projection_reports_directory_selection_without_creating_it(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    legacy: bool,
    modern: bool,
    expected_choice: RuntimeRootChoice,
    expected_path: Path,
) -> None:
    """Default directory selection stays observable and non-creating."""
    _unset_roots(monkeypatch)
    if legacy:
        (tmp_path / LEGACY_FACTORY_ROOT).mkdir()
    if modern:
        (tmp_path / DEFAULT_RUNTIME_ROOT).mkdir()
    before = _filesystem_snapshot(tmp_path)

    projection = project_runtime_bindings(env={}, cwd=tmp_path)
    binding = projection.runtime_root

    assert binding.path == (tmp_path / expected_path).resolve(strict=False)
    assert binding.source == "default"
    assert binding.selection == expected_choice
    assert binding.exists is (legacy or modern)
    if not (legacy or modern):
        assert binding.unavailable_reason is not None
        assert "absent" in binding.unavailable_reason
    if legacy and modern:
        assert binding.competing_path == (tmp_path / LEGACY_FACTORY_ROOT).resolve(
            strict=False
        )
        assert binding.note is not None
        assert "ignored in favor of" in binding.note
    assert _filesystem_snapshot(tmp_path) == before


def test_explicit_absent_root_wins_over_competing_defaults(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The winning explicit selection and its missing reason stay consistent."""
    _unset_roots(monkeypatch)
    (tmp_path / DEFAULT_RUNTIME_ROOT).mkdir()
    (tmp_path / LEGACY_FACTORY_ROOT).mkdir()
    selected = tmp_path / "explicit-but-absent"
    before = _filesystem_snapshot(tmp_path)

    binding = project_runtime_bindings(
        env={"ERGANE_ROOT": str(selected)}, cwd=tmp_path
    ).runtime_root

    assert binding.path == selected.resolve(strict=False)
    assert binding.source == "ERGANE_ROOT"
    assert binding.selection == RuntimeRootChoice.OVERRIDE
    assert binding.exists is False
    assert binding.unavailable_reason == "selected ERGANE_ROOT path is missing"
    assert _filesystem_snapshot(tmp_path) == before


def test_store_projection_matches_actual_resolvers_and_stays_distinct(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each named binding agrees with the resolver actually used by its caller."""
    _unset_roots(monkeypatch)
    host_cwd = tmp_path / "worker"
    host_cwd.mkdir()
    monkeypatch.chdir(host_cwd)
    ledger_path = host_cwd / "custom" / "ledger.db"
    verification_path = host_cwd / "custom" / "verification.db"
    launch_path = host_cwd / "custom" / "launch.db"
    packet_root = host_cwd / "packet-store"
    monkeypatch.setenv("ERGANE_LEDGER_PATH", str(ledger_path))
    monkeypatch.setenv("ERGANE_VERIFICATION_DB_PATH", str(verification_path))
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(launch_path))
    projection = project_runtime_bindings(
        env={
            key: value
            for key, value in os.environ.items()
            if key.startswith("ERGANE_")
        },
        cwd=host_cwd,
        packet_root=packet_root,
    )

    assert projection.ledger.path == _ledger_path().resolve(strict=False)
    assert projection.verification.path == _store_path().resolve(strict=False)
    assert projection.verification.path == build._verification_store_path().resolve(
        strict=False
    )
    assert projection.launch_journal.path == journal_path().resolve(strict=False)
    assert projection.launch_journal.path == _journal_path().resolve(strict=False)
    assert projection.packet.path == (packet_root / "attestation.db").resolve(
        strict=False
    )
    assert projection.packet.path != projection.launch_journal.path


def test_projection_does_not_open_or_migrate_store_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Inspection observes existing stores by identity, not writable access."""
    _unset_roots(monkeypatch)
    runtime = tmp_path / LEGACY_FACTORY_ROOT
    runtime.mkdir()
    (runtime / "ledger.db").write_bytes(b"ledger")
    (runtime / "verification.db").write_bytes(b"verification")
    (runtime / "attestation.db").write_bytes(b"launch-journal")
    packet_root = tmp_path / "packets"
    packet_root.mkdir()
    (packet_root / "attestation.db").write_bytes(b"packet-journal")
    before = _filesystem_snapshot(tmp_path)

    projection = project_runtime_bindings(
        env={},
        cwd=tmp_path,
        packet_root=packet_root,
    )

    assert projection.runtime_root.exists
    assert projection.ledger.exists
    assert projection.verification.exists
    assert projection.launch_journal.exists
    assert projection.packet.exists
    assert _filesystem_snapshot(tmp_path) == before


def test_creating_wrapper_keeps_its_existing_behavior(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only the creating wrapper creates the default root."""
    _unset_roots(monkeypatch)
    cwd = tmp_path / "creating-wrapper"
    cwd.mkdir()
    monkeypatch.chdir(cwd)

    binding = project_runtime_bindings(env={}, cwd=cwd).runtime_root
    assert binding.exists is False
    assert _filesystem_snapshot(cwd) == set()

    root, choice, _source = resolve_factory_root()
    assert root.resolve(strict=False) == (cwd / DEFAULT_RUNTIME_ROOT).resolve(strict=False)
    assert choice is RuntimeRootChoice.NEW
    assert (cwd / DEFAULT_RUNTIME_ROOT).is_dir()
