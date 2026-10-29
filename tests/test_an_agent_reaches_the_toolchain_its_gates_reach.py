"""plate-solver, 2026-10-28: an agent can reach the toolchain its gates reach.

Two defects kept a Rust target's implementer from building what its gates build.
The agent boundary ignored the caches its manifest declares, where cargo and
rustup live. And `/usr/bin/cc` dangled in both boundaries, because it is a link
through `/etc/alternatives` and that directory was not mounted.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from factory.verify.toolchain import system_tree_argv
from factory.workgraph.adapter import BwrapBackend
from tests.test_toolchain_discovery import PlantedHost, _agent_invocation


@pytest.fixture
def host(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> PlantedHost:
    planted = PlantedHost(tmp_path)
    for name in ("uv", "node", "git", "claude"):
        planted.plant(name)
    planted.activate(monkeypatch)
    return planted


def _bound(argv: list[str], flag: str) -> list[tuple[str, str]]:
    return [
        (argv[index + 1], argv[index + 2])
        for index, token in enumerate(argv[:-2])
        if token == flag
    ]


def _setenv(argv: list[str]) -> dict[str, str]:
    return {
        argv[index + 1]: argv[index + 2]
        for index, token in enumerate(argv[:-2])
        if token == "--setenv"
    }


def test_the_agent_boundary_binds_the_caches_its_worktree_declares(
    host: PlantedHost,
) -> None:
    cargo = host.home / ".cache" / "ergane" / "rust" / "cargo"
    cargo.mkdir(parents=True)
    cargo = cargo.resolve()
    host.worktree.mkdir(parents=True, exist_ok=True)
    (host.worktree / "ergane.yaml").write_text(
        "version: 2\nruntime: bwrap\ngates:\n  test: \"true\"\n"
        f"caches:\n  - path: {cargo}\n    env: CARGO_HOME\n"
    )

    argv = BwrapBackend()._build_argv(_agent_invocation(host))

    assert (str(cargo), str(cargo)) in _bound(argv, "--bind")
    assert _setenv(argv)["CARGO_HOME"] == str(cargo)


def test_a_worktree_declaring_no_caches_adds_no_cache_bind(host: PlantedHost) -> None:
    host.worktree.mkdir(parents=True, exist_ok=True)
    (host.worktree / "ergane.yaml").write_text(
        "version: 2\nruntime: bwrap\ngates:\n  test: \"true\"\n"
    )

    argv = BwrapBackend()._build_argv(_agent_invocation(host))

    assert "CARGO_HOME" not in _setenv(argv)


def _system_root(tmp_path: Path, *, alternatives: bool) -> Path:
    root = tmp_path / "host"
    (root / "usr" / "bin").mkdir(parents=True)
    if alternatives:
        (root / "etc" / "alternatives").mkdir(parents=True)
    return root


def test_the_system_tree_carries_etc_alternatives_where_the_host_keeps_one(
    tmp_path: Path,
) -> None:
    root = _system_root(tmp_path, alternatives=True)

    argv = system_tree_argv(root)

    assert (str(root / "etc" / "alternatives"), "/etc/alternatives") in _bound(
        argv, "--ro-bind"
    )


def test_a_host_without_etc_alternatives_gets_the_tree_it_had(tmp_path: Path) -> None:
    root = _system_root(tmp_path, alternatives=False)

    assert system_tree_argv(root) == ["--ro-bind", str(root / "usr"), "/usr"]
