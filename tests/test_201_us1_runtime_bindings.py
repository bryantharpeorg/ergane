"""Tests for non-creating runtime binding inspection."""

from __future__ import annotations

from pathlib import Path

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
