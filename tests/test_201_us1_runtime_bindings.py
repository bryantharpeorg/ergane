"""Tests for non-creating runtime binding inspection."""

from __future__ import annotations

from pathlib import Path

import pytest

from factory.activities.attestation_activities import FinalizeAttemptPacketInput
from factory.attestation.journal import journal_path

import factory.workgraph.worktree as worktree_module
from factory.activities import attestation_activities, usage_activities
from factory.activities import verify_activities
from factory.cli.nouns import build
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


@pytest.mark.parametrize("root_env", ["ERGANE_ROOT", "FACTORY_ROOT"])
def test_relative_runtime_and_packet_overrides_are_host_bound(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    root_env: str,
) -> None:
    host_cwd = tmp_path / "worker-host"
    host_cwd.mkdir()
    cli_cwd = tmp_path / "cli-host"
    cli_cwd.mkdir()
    monkeypatch.chdir(cli_cwd)

    bindings = project_runtime_bindings(
        host_cwd,
        env={
            root_env: "runtime",
            "ERGANE_LEDGER_PATH": "ledger.db",
            "ERGANE_VERIFICATION_DB_PATH": "verification.db",
            "ERGANE_ATTESTATION_DB": "attestation.db",
        },
        packet_root="packet-evidence",
    )

    actual_packet_request = FinalizeAttemptPacketInput(
        packet_id="packet-id",
        evidence_id="packet-id",
        target="team/repo",
        epic_id="201",
        node_id="US1",
        attempt=1,
        outcome="passed",
        root="packet-evidence",
    )

    assert bindings.runtime_root.path == host_cwd / "runtime"
    assert bindings.runtime_root.source == root_env
    assert bindings.packet.path == (
        host_cwd / "packet-evidence" / "attestation" / "packets"
    )
    monkeypatch.chdir(host_cwd)
    assert bindings.packet.path == (
        Path(actual_packet_request.root).resolve() / "attestation" / "packets"
    )
    monkeypatch.delenv("ERGANE_ROOT", raising=False)
    monkeypatch.delenv("FACTORY_ROOT", raising=False)
    monkeypatch.setenv(root_env, "runtime")
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", "attestation.db")
    monkeypatch.setenv("ERGANE_LEDGER_PATH", "ledger.db")
    monkeypatch.setenv("ERGANE_VERIFICATION_DB_PATH", "verification.db")
    assert bindings.launch_journal.path == (host_cwd / journal_path()).resolve()
    assert bindings.ledger.path == (
        host_cwd / usage_activities._ledger_path()
    ).resolve()
    assert bindings.verification.path == (
        host_cwd / verify_activities._store_path()
    ).resolve()
    assert bindings.verification.path == (
        host_cwd / build._verification_store_path()
    ).resolve()
    actual_root, _choice, _source = resolve_factory_root()
    assert (host_cwd / actual_root).resolve() == bindings.runtime_root.path
    assert bindings.packet.source == "packet_root"
    assert bindings.packet.exists is False
    assert bindings.packet.reason == "packet directory does not exist"
    assert bindings.launch_journal.path == (host_cwd / "attestation.db").resolve()
    assert cli_cwd.joinpath(
        "packet-evidence", "attestation", "packets"
    ).exists() is False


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


def test_store_bindings_agree_with_actual_resolvers(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    host_cwd = tmp_path / "worker-host"
    host_cwd.mkdir()
    ledger = tmp_path / "stores" / "usage.db"
    verification = tmp_path / "stores" / "verification.db"
    packet_root = tmp_path / "packets"
    journal = tmp_path / "journals" / "attestation.db"
    env = {
        "ERGANE_ROOT": str(host_cwd / "runtime"),
        "ERGANE_LEDGER_PATH": str(ledger),
        "ERGANE_VERIFICATION_DB_PATH": str(verification),
        "ERGANE_ATTESTATION_DB": str(journal),
    }
    (host_cwd / "runtime").mkdir()
    packet_root.mkdir()
    before = _tree_identity(tmp_path)

    bindings = project_runtime_bindings(host_cwd, env=env, packet_root=packet_root)

    monkeypatch.chdir(host_cwd)
    for name, value in env.items():
        monkeypatch.setenv(name, value)

    assert bindings.ledger.path == usage_activities._ledger_path()
    assert bindings.verification.path == verify_activities._store_path()
    assert bindings.launch_journal.path == attestation_activities.journal_path()
    assert bindings.packet.path == packet_root / "attestation" / "packets"
    assert bindings.launch_journal.path == journal
    assert bindings.ledger.source == "ERGANE_LEDGER_PATH"
    assert bindings.verification.source == "ERGANE_VERIFICATION_DB_PATH"
    assert bindings.launch_journal.source == "ERGANE_ATTESTATION_DB"
    assert bindings.packet.source == "packet_root"
    assert len({ledger, verification, packet_root, journal}) == 4
    assert bindings.ledger.exists is False
    assert bindings.ledger.reason == "store does not exist"
    assert _tree_identity(tmp_path) == before

    cli_before = _tree_identity(tmp_path)
    monkeypatch.setenv(
        "ERGANE_VERIFICATION_DB_PATH", str(tmp_path / "cli-verification.db")
    )
    assert build._verification_store_path() == tmp_path / "cli-verification.db"
    assert project_runtime_bindings(
        host_cwd, env={**env, "ERGANE_VERIFICATION_DB_PATH": str(tmp_path / "cli-verification.db")}
    ).verification.path == build._verification_store_path()
    assert _tree_identity(tmp_path) == cli_before


def test_expected_binding_mismatch_is_named(tmp_path: Path) -> None:
    host_cwd = tmp_path / "worker-host"
    expected = tmp_path / "declared" / "ledger.db"
    actual = tmp_path / "observed" / "ledger.db"

    bindings = project_runtime_bindings(
        host_cwd,
        env={"ERGANE_LEDGER_PATH": str(actual)},
        expected={"ledger": str(expected)},
    )

    assert bindings.ledger.path == actual
    assert bindings.mismatches == (
        (
            "ledger",
            "expected ledger binding does not match actual binding",
        ),
    )
