"""US2 of 161: the deployed standalone Codex layout is one qualified fact.

The npm image pin answers "what the container installs"; it does not answer
"what the worker will run." These tests plant both layouts in temporary roots and
drive the production resolver at the exact declared executable, version and
install root. An executable that can only answer `--version`, or that appears
first on an ambient search path, does not qualify the deployment.
"""

from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

import factory.verify.toolchain as toolchain_module
from factory.verify.toolchain import (
    CODEX_RUNNER,
    CODEX_RUNNER_PACKAGE,
    CODEX_RUNNER_VERSION,
    npm_install_root,
    toolchain_binds,
    resolve_codex_toolchain,
)
from factory.verify.toolchain import ToolchainLayoutError


DECLARED_VERSION = "0.154.0"


def _plant_tool(path: Path, body: str) -> Path:
    """Plant an executable at `path` and return that path."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


def _plant_standalone(
    root: Path,
    *,
    version: str = DECLARED_VERSION,
    required: bool = True,
) -> Path:
    """Plant the selected standalone shape: one executable and its payload."""
    install = root / "toolchain" / "bin"
    executable = _plant_tool(
        install / "codex",
        'if [ "$1" = "--version" ]; then printf "codex-cli %s\\n" '
        f'"{version}"; else printf "codex-payload-ran\\n"; fi',
    )
    if required:
        for name in ("uv", "node", "git"):
            _plant_tool(
                install / name,
                f'printf "{name}-required-tool-ran\\n"; exit 0',
            )
    return executable


def _search_env(root: Path) -> dict[str, str]:
    """A search path wholly owned by the planted host under test."""
    return {"PATH": str(root / "toolchain" / "bin")}


def test_the_selected_standalone_layout_is_a_qualified_fact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The resolver returns every fact needed to build the boundary."""
    monkeypatch.setattr(
        toolchain_module, "_SYSTEM_FALLBACK_DIRS", (str(tmp_path / "empty"),)
    )
    executable = _plant_standalone(tmp_path)

    layout = resolve_codex_toolchain(
        executable=executable,
        declared_version=DECLARED_VERSION,
        install_root=executable.parent,
        env=_search_env(tmp_path),
    )

    assert layout.executable.found_at == executable
    assert layout.executable.real_path == executable.resolve()
    assert layout.install_root == executable.parent
    assert layout.declared_version == DECLARED_VERSION
    assert layout.observed_version == DECLARED_VERSION
    assert [tool.name for tool in layout.required_tools] == ["uv", "node", "git"]
    assert layout.payload_facts == (
        ("codex", "self-contained"),
        ("uv", "beside-executable"),
        ("node", "beside-executable"),
        ("git", "beside-executable"),
    )


def test_a_selected_standalone_without_required_payload_refuses_by_stable_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`--version` does not make an executable-only install a toolchain."""
    monkeypatch.setattr(
        toolchain_module, "_SYSTEM_FALLBACK_DIRS", (str(tmp_path / "empty"),)
    )
    executable = _plant_standalone(tmp_path, required=False)

    with pytest.raises(ToolchainLayoutError) as raised:
        resolve_codex_toolchain(
            executable=executable,
            declared_version=DECLARED_VERSION,
            install_root=executable.parent,
            env=_search_env(tmp_path),
        )

    assert raised.value.code == "CODEX_STANDALONE_PAYLOAD_MISSING"
    assert "uv" in raised.value.message
    assert "node" in raised.value.message
    assert "git" in raised.value.message


def test_a_mismatched_declared_version_refuses_by_stable_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The exact observed CLI must match the worker's declaration."""
    monkeypatch.setattr(
        toolchain_module, "_SYSTEM_FALLBACK_DIRS", (str(tmp_path / "empty"),)
    )
    executable = _plant_standalone(tmp_path, version="0.155.0")

    with pytest.raises(ToolchainLayoutError) as raised:
        resolve_codex_toolchain(
            executable=executable,
            declared_version=DECLARED_VERSION,
            install_root=executable.parent,
            env=_search_env(tmp_path),
        )

    assert raised.value.code == "CODEX_STANDALONE_VERSION_MISMATCH"
    assert str(executable) in raised.value.message


def test_a_leaf_bind_refuses_before_it_flattens_the_selected_layout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The standalone contract binds its payload, never only its launcher."""
    monkeypatch.setattr(
        toolchain_module, "_SYSTEM_FALLBACK_DIRS", (str(tmp_path / "empty"),)
    )
    executable = _plant_standalone(tmp_path)
    layout = resolve_codex_toolchain(
        executable=executable,
        declared_version=DECLARED_VERSION,
        install_root=executable.parent,
        env=_search_env(tmp_path),
    )

    binds = toolchain_binds(layout)

    assert ("--ro-bind", str(layout.install_root), str(layout.install_root)) in binds
    assert not any(
        destination == str(layout.executable.found_at)
        for flag, _source, destination in binds
        if flag == "--ro-bind"
    ), f"the executable leaf must not be the only selected-layout bind: {binds}"


def test_existing_npm_resolution_is_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The npm control stays green and makes no standalone-layout claim."""
    package_root = tmp_path / "prefix" / "lib" / "node_modules" / "@openai" / "codex"
    launcher = _plant_tool(package_root / "bin" / "codex.js", "exit 0")
    entry_dir = tmp_path / "prefix" / "bin"
    entry = entry_dir / "codex"
    entry.parent.mkdir(parents=True, exist_ok=True)
    entry.symlink_to(os.path.relpath(launcher, entry.parent))
    monkeypatch.setattr(
        "factory.verify.toolchain._SYSTEM_FALLBACK_DIRS", (str(tmp_path / "empty"),)
    )
    monkeypatch.setenv("PATH", str(entry.parent))

    from factory.verify.toolchain import find_tool

    resolved = find_tool(CODEX_RUNNER)

    assert resolved is not None
    assert resolved.found_at == entry
    assert npm_install_root(resolved) == tmp_path / "prefix" / "lib" / "node_modules"
    assert CODEX_RUNNER_PACKAGE == "@openai/codex"
    assert CODEX_RUNNER_VERSION == "0.153.4"
