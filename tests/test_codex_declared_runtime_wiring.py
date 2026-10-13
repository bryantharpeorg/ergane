"""Exercise the production backend resolver, not an injected bwrap layout."""
from __future__ import annotations

import asyncio
import os
import signal
from pathlib import Path

import pytest

from tests.test_235_disk_backed_sandbox_temp import disk_state

from factory.workgraph.adapter import (
    AdapterError, AgentInvocation, BwrapBackend, ClaudeCodeAdapter,
    CodexAdapter, SharedAttemptPolicy,
)


DECLARATIONS = (
    "ERGANE_CODEX_EXECUTABLE", "ERGANE_CODEX_INSTALL_ROOT",
    "ERGANE_CODEX_DECLARED_VERSION",
)


def plant(path: Path, body: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n" + body + "\n")
    path.chmod(0o755)
    return path


@pytest.fixture
def deployment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    root = tmp_path / "selected-install"
    executable = plant(root / "bin/codex", '''if [ "$1" = --version ]; then
printf 'codex-cli 97.3.1\n'
else
exec "$(dirname "$0")/codex-code-mode-host"
fi''')
    plant(root / "bin/codex-code-mode-host", "printf 'sibling-runtime-ran\\n'")
    for name in ("uv", "node", "git"):
        plant(root / "bin" / name, "exit 0")
    competing = plant(tmp_path / "ambient/codex", "exit 73")
    monkeypatch.setenv("PATH", f"{competing.parent}:{executable.parent}:/usr/bin")
    monkeypatch.setenv("ERGANE_CODEX_EXECUTABLE", str(executable))
    monkeypatch.setenv("ERGANE_CODEX_INSTALL_ROOT", str(root))
    monkeypatch.setenv("ERGANE_CODEX_DECLARED_VERSION", "97.3.1")
    work = tmp_path / "runtime/worktrees/probe/us1"
    work.mkdir(parents=True)
    (work / "ergane.yaml").write_text(
        "version: 1\nruntime: bwrap\ngates:\n  test: uv run pytest -q\n"
    )
    return work, executable, root


def resolve(work: Path):
    return SharedAttemptPolicy(CodexAdapter())._resolve_backend(work, None)


def test_production_resolution_selects_the_declared_install_not_path(deployment):
    work, executable, root = deployment
    backend = resolve(work)
    assert isinstance(backend, BwrapBackend)
    assert backend.codex_layout is not None
    assert backend.codex_layout.executable.found_at == executable
    assert backend.codex_layout.install_root == root
    assert ("--ro-bind", str(root), str(root)) in backend._toolchain_binds()


@pytest.mark.parametrize("missing", DECLARATIONS)
def test_partial_declaration_refuses_without_path_fallback(deployment, monkeypatch, missing):
    work, _, _ = deployment
    monkeypatch.delenv(missing)
    with pytest.raises(AdapterError, match=missing):
        resolve(work)


@pytest.mark.parametrize("field", DECLARATIONS[:2])
def test_relative_declaration_refuses(deployment, monkeypatch, field):
    work, _, _ = deployment
    monkeypatch.setenv(field, "relative-install")
    with pytest.raises(AdapterError, match="absolute"):
        resolve(work)


def test_changed_version_refuses_before_launch(deployment, monkeypatch):
    work, _, _ = deployment
    monkeypatch.setenv("ERGANE_CODEX_DECLARED_VERSION", "97.3.2")
    with pytest.raises(AdapterError, match="97.3.2"):
        resolve(work)


def test_undeclared_and_other_runner_behavior_is_unchanged(deployment, monkeypatch):
    work, _, _ = deployment
    for key in DECLARATIONS:
        monkeypatch.delenv(key)
    assert resolve(work).codex_layout is None
    monkeypatch.setenv(DECLARATIONS[0], "invalid partial declaration")
    backend = SharedAttemptPolicy(ClaudeCodeAdapter())._resolve_backend(work, None)
    assert backend.codex_layout is None


def test_symlink_declaration_uses_the_payload_path_inside_the_mount(deployment, monkeypatch, tmp_path):
    work, executable, _ = deployment
    link = tmp_path / "launcher"
    link.symlink_to(executable)
    monkeypatch.setenv(DECLARATIONS[0], str(link))
    backend = resolve(work)
    assert backend.codex_layout is not None
    assert backend.codex_layout.executable.found_at == executable


@pytest.mark.skipif(not Path('/usr/bin/bwrap').is_file(), reason="bwrap not installed")
@pytest.mark.parametrize("ambient_decoy", [True, False])
async def test_resolved_production_boundary_runs_sibling_and_hides_owner(
    deployment, monkeypatch, tmp_path, ambient_decoy,
):
    work, executable, _ = deployment
    if not ambient_decoy:
        launcher = tmp_path / "path-alias/codex"
        launcher.parent.mkdir()
        launcher.symlink_to(executable)
        monkeypatch.setenv("PATH", f"{launcher.parent}:{executable.parent}:/usr/bin")
    private_home = tmp_path / "runtime/homes/probe/us1"
    private_home.mkdir(parents=True)
    owner = tmp_path / "runtime/owner"
    owner.mkdir()
    (owner / "synthetic-owner-marker").write_text("must remain host-side")
    monkeypatch.setenv("ERGANE_CODEX_OWNER_PATH", str(owner))
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-parent-only")
    backend = resolve(work)
    with (tmp_path / "output.log").open("wb") as sink:
        invocation = AgentInvocation(
            argv=["/bin/sh", "-c", 'test -z "$OPENAI_API_KEY" && '
                  'test -z "$ERGANE_CODEX_EXECUTABLE" && '
                  'test ! -e "$1/synthetic-owner-marker" && codex', "probe", str(owner)],
            prompt="", worktree=work, env={"HOME": str(private_home)}, log=sink,
            standards_path=None, model_alias="synthetic-model",
        )
        process = await backend.launch(invocation)
        assert process.stdin is not None
        process.stdin.close()
        try:
            await asyncio.wait_for(process.wait(), 10)
        finally:
            if process.returncode is None:
                os.killpg(process.pid, signal.SIGKILL)
                await process.wait()
        from tests.test_235_disk_backed_sandbox_temp import _end
        await _end(process, invocation)
    assert process.returncode == 0
    assert (tmp_path / "output.log").read_text() == "sibling-runtime-ran\n"
