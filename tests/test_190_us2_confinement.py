"""US2 of 190: the actual bwrap launch path proves confinement before dispatch."""

from __future__ import annotations

import asyncio
import os
import stat
import subprocess
from pathlib import Path
from typing import Callable

from tests.test_235_disk_backed_sandbox_temp import disk_scratch, prove_dead  # owned storage fixture

import pytest

import factory.verify.toolchain as toolchain_module
from factory.verify.toolchain import CODEX_STANDALONE_VERSION, resolve_codex_toolchain
from factory.workgraph.adapter import (
    AgentInvocation,
    BWRAP_BACKEND_BINARY,
    BwrapBackend,
    CodexAdapter,
    InvocationOutputPolicy,
    _group_alive,
)
from factory.workgraph.confinement import (
    build_confinement_profile,
    ConfinementRefusal,
    MOUNT_CODE,
    preflight_confinement_profile,
)
from factory.workgraph.models import AttemptContext


DECLARED_VERSION = CODEX_STANDALONE_VERSION
WORKER_REVISION = "190-worker-revision"


def _executable(path: Path, body: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


def _layout(tmp_path: Path) -> tuple[Path, Path, object]:
    install_root = tmp_path / "toolchain" / "bin"
    executable = _executable(
        install_root / "codex",
        'if [ "$1" = "--version" ]; then printf "codex-cli %s\\n" '
        f'"{DECLARED_VERSION}"; else printf "codex-payload-ran\\n"; fi',
    )
    for name in ("uv", "node", "git"):
        _executable(
            install_root / name,
            f'printf "{name}-required-tool-ran\\n"; exit 0',
        )
    return executable, install_root, resolve_codex_toolchain(
        executable=executable,
        declared_version=DECLARED_VERSION,
        install_root=install_root,
        env={"PATH": str(install_root)},
    )


def _invocation(worktree: Path, home: Path, *, executable: Path) -> AgentInvocation:
    return AgentInvocation(
        argv=[str(executable), "exec"],
        prompt="",
        worktree=worktree,
        env={"HOME": str(home), "PATH": str(executable.parent)},
        log=subprocess.DEVNULL,
        standards_path=None,
        model_alias="confinement",
        output_policy=InvocationOutputPolicy.COMBINED,
    )


def _profile(tmp_path: Path, worktree: Path, home: Path) -> tuple[object, object]:
    _, _, layout = _layout(tmp_path)
    backend = BwrapBackend(
        executable="codex",
        system_root=Path("/"),
        owner_path=tmp_path / "owner-store",
        codex_layout=layout,
    )
    invocation = _invocation(worktree, home, executable=Path(layout.executable.found_at))
    return backend, build_confinement_profile(
        backend, invocation, layout, worker_revision=WORKER_REVISION
    )


def _bwrap_available() -> bool:
    return BWRAP_BACKEND_BINARY.is_file() and os.access(BWRAP_BACKEND_BINARY, os.X_OK)


def test_profile_compares_every_declared_confinement_fact(tmp_path: Path) -> None:
    """The builder returns stable facts for preflight instead of ambient trust."""
    worktree = tmp_path / "attempt"
    worktree.mkdir()
    _, declared = _profile(tmp_path, worktree, tmp_path / "node-home")

    assert preflight_confinement_profile(declared, declared) == ()


@pytest.mark.parametrize(
    ("field", "code"),
    [
        ("worker_revision", "CONFINEMENT_WORKER_REVISION_MISMATCH"),
        ("boundary", "CONFINEMENT_PROFILE_MISMATCH"),
        ("mounts", "CONFINEMENT_MOUNT_MISMATCH"),
        ("executable", "CONFINEMENT_EXECUTABLE_MISMATCH"),
        ("payload_facts", "CONFINEMENT_PAYLOAD_MISMATCH"),
    ],
)
def test_one_changed_confinement_fact_refuses_by_a_stable_code(
    tmp_path: Path, field: str, code: str
) -> None:
    """A changed deployment fact is refused with that fact named."""
    worktree = tmp_path / "attempt"
    worktree.mkdir()
    _, declared = _profile(tmp_path, worktree, tmp_path / "node-home")
    changed = {
        name: getattr(declared, name)
        for name in declared.__dataclass_fields__
        if name != field
    }
    if field in {"boundary", "mounts", "payload_facts"}:
        changed[field] = getattr(declared, field)[:-1]
    elif field == "executable":
        changed[field] = f"{getattr(declared, field)}.changed"
    else:
        changed[field] = "190-worker-revision-changed"
    actual = declared.__class__(**changed)

    refusals = preflight_confinement_profile(actual, declared)

    assert [(refusal.code, refusal.fact) for refusal in refusals] == [(code, field)]


@pytest.mark.skipif(not _bwrap_available(), reason="bwrap is not runnable on this host")
async def test_the_production_bwrap_launch_confinement_holds(
    tmp_path: Path,
) -> None:
    """A harmless child reads/writes allowed paths and is denied both canaries."""
    workspace = tmp_path / "workspace"
    worktree = workspace / "worktree"
    home = tmp_path / "factory-root" / "homes" / "node"
    owner_store = tmp_path / "owner-store"
    outside = tmp_path / "outside"
    worktree.mkdir(parents=True)
    home.mkdir(parents=True)
    owner_store.mkdir()
    outside.mkdir()
    (owner_store / "canary").write_text("owner-secret", encoding="utf-8")
    (outside / "canary").write_text("outside-secret", encoding="utf-8")
    (worktree / "seed").write_text("worktree-read", encoding="utf-8")

    _, _, layout = _layout(tmp_path)
    backend = BwrapBackend(
        executable="codex",
        system_root=Path("/"),
        owner_path=owner_store,
        codex_layout=layout,
    )
    probe = worktree / "probe.sh"
    probe.write_text(
        f"""
set +e
printf worktree-write > {worktree}/worktree-write
printf node-home-write > {home}/node-home-write
{{
  printf "read=$(cat {worktree}/seed)\\n"
  printf "uv=$(uv)\\n"
  printf "node=$(node)\\n"
  printf "git=$(git)\\n"
  printf "owner=$(cat {owner_store}/canary 2>/dev/null || echo DENIED)\\n"
  printf "outside=$(cat {outside}/canary 2>/dev/null || echo DENIED)\\n"
}} > {worktree}/confinement-result.txt
exit 0
""",
        encoding="utf-8",
    )
    codex = _executable(
        tmp_path / "probe-toolchain" / "bin" / "codex",
        'if [ "$1" = "--version" ]; then printf "codex-cli %s\\n" '
        f'"{DECLARED_VERSION}"; elif [ "$1" = exec ]; then /bin/sh '
        f'"{probe}"; fi',
    )
    for name in ("uv", "node", "git"):
        _executable(
            tmp_path / "probe-toolchain" / "bin" / name,
            f'printf "{name}-required-tool-ran\\n"; exit 0',
        )
    resolved = resolve_codex_toolchain(
        executable=codex,
        declared_version=DECLARED_VERSION,
        install_root=codex.parent,
        env={"PATH": str(codex.parent)},
    )
    backend = BwrapBackend(
        executable="codex",
        system_root=Path("/"),
        owner_path=owner_store,
        codex_layout=resolved,
    )
    invocation = _invocation(worktree, home, executable=codex)
    process = await backend.launch(invocation)
    try:
        await process.communicate(b"")
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()

    from factory.sandbox_scratch import record_scratch, group_dead
    assert record_scratch(process.sandbox_scratch, tree_dead=await prove_dead(process))["status"] == "removed"
    result = {
        line.split("=", 1)[0]: line.split("=", 1)[1]
        for line in (worktree / "confinement-result.txt").read_text(encoding="utf-8").splitlines()
    }
    assert result == {
        "read": "worktree-read",
        "uv": "uv-required-tool-ran",
        "node": "node-required-tool-ran",
        "git": "git-required-tool-ran",
        "owner": "DENIED",
        "outside": "DENIED",
    }
    assert (worktree / "worktree-write").read_text(encoding="utf-8") == "worktree-write"
    assert (home / "node-home-write").read_text(encoding="utf-8") == "node-home-write"
    assert (owner_store / "canary").read_text(encoding="utf-8") == "owner-secret"
    assert (outside / "canary").read_text(encoding="utf-8") == "outside-secret"


@pytest.mark.skipif(not _bwrap_available(), reason="bwrap is not runnable on this host")
async def test_cancellation_reaps_descendants_and_finalizes_owner_evidence(
    tmp_path: Path,
) -> None:
    """The shared cancellation path fences the group before the owner candidate."""
    workspace = tmp_path / "workspace"
    worktree = workspace / "worktree"
    home = tmp_path / "factory-root" / "homes" / "node"
    archive = tmp_path / "factory-root" / "transcripts" / "190" / "us2" / "attempt-1"
    worktree.mkdir(parents=True)
    home.mkdir(parents=True)
    archive.mkdir(parents=True)
    marker = worktree / "descendant-ready"
    _, _, layout = _layout(tmp_path)
    executable = layout.executable.found_at
    _executable(
        executable,
        f"""
if [ "$1" = "--version" ]; then printf "codex-cli %s\\n" "{DECLARED_VERSION}"; exit 0; fi
/usr/bin/python3 -c 'import pathlib, subprocess, sys; child = subprocess.Popen(["/bin/sleep", "60"]); pathlib.Path("{marker}").write_text(str(child.pid)); subprocess.run(["/bin/sleep", "300"]); sys.exit(0)'
""",
    )
    layout = resolve_codex_toolchain(
        executable=executable,
        declared_version=DECLARED_VERSION,
        install_root=executable.parent,
        env={"PATH": str(layout.executable.found_at.parent)},
    )
    backend = BwrapBackend(
        executable="codex",
        system_root=Path("/"),
        owner_path=tmp_path / "owner-store",
        codex_layout=layout,
    )
    adapter = CodexAdapter(executable=str(layout.executable.found_at), backend=backend)
    process_pid_path = tmp_path / "factory-root" / "run" / "190" / "us2.pid"
    context = AttemptContext(
        epic_id="190",
        node_id="us2",
        attempt=1,
        prompt="",
        worktree_path=str(worktree),
        home_path=str(home),
        proxy_url="http://litellm.test:4000",
        virtual_key="virtual-key",
        model_alias="confinement",
        session_id="190-us2",
        timeout_s=30,
        agent=CodexAdapter.name,
        route="gateway",
    )

    task = asyncio.create_task(
        adapter.run_attempt(context, factory_root=tmp_path / "factory-root")
    )
    deadline = asyncio.get_running_loop().time() + 5
    while not marker.is_file() and asyncio.get_running_loop().time() < deadline:
        await asyncio.sleep(0.02)
    assert marker.is_file()
    process_group = int(process_pid_path.read_text(encoding="utf-8"))
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert not _group_alive(process_group)
    import json
    scratch = json.loads((archive / "sandbox-scratch.jsonl").read_text())
    assert scratch["status"] == "removed"
    assert not Path(scratch["path"]).exists()
    assert (archive / "stdout.log").is_file()
    assert (archive / "codex-raw-status.json").is_file()
    assert (tmp_path / "factory-root" / "run" / "190" / "us2.pid").exists() is False


def test_exact_lease_profile_detects_independent_scratch_mount_substitution(tmp_path, disk_scratch, monkeypatch):
    from dataclasses import replace
    from factory.sandbox_scratch import allocate_scratch
    first, sibling = allocate_scratch(), allocate_scratch()
    executable, _, layout = _layout(tmp_path)
    worktree = tmp_path / "node"
    worktree.mkdir()
    home = tmp_path / "home"
    home.mkdir()
    backend = BwrapBackend(executable="codex", codex_layout=layout)
    invocation = replace(_invocation(worktree, home, executable=executable), scratch=first)
    try:
        declared = build_confinement_profile(backend, invocation, layout, worker_revision=WORKER_REVISION)
        assert build_confinement_profile(backend, invocation, layout, worker_revision=WORKER_REVISION) == declared
        assert declared.scratch_identity == (str(first.path), *first.identity)
        assert ("--bind-fd", str(first.fd), "/tmp") in declared.mounts
        original = backend._build_argv
        def substituted(invocation):
            argv = original(invocation)
            index = argv.index("--bind-fd")
            argv[index + 1] = str(sibling.fd)
            return argv
        monkeypatch.setattr(backend, "_build_argv", substituted)
        actual = build_confinement_profile(backend, invocation, layout, worker_revision=WORKER_REVISION)
        assert preflight_confinement_profile(actual, declared) == (ConfinementRefusal(MOUNT_CODE, "mounts"),)
        changed_identity = replace(declared, scratch_identity=(str(sibling.path), *sibling.identity))
        assert preflight_confinement_profile(changed_identity, declared) == (ConfinementRefusal(MOUNT_CODE, "scratch_identity"),)
    finally:
        first.release(tree_dead=True)
        sibling.release(tree_dead=True)
