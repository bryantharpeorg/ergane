"""Bounded, credential-free controls for both production execution boundaries."""
from __future__ import annotations

import asyncio
from dataclasses import replace
import errno
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor

import pytest

from factory.verify.gates import BwrapGateExecutor, GateInvocation
from factory.verify.toolchain import ResolvedTool
from factory.workgraph.adapter import AgentInvocation, BwrapBackend
from factory.workgraph.adapter import AdapterError, ClaudeCodeAdapter, SharedAttemptPolicy
from factory.workgraph.models import AttemptContext
from factory.usage.models import Termination
from factory.sandbox_scratch import (ScratchRefused, allocate_scratch, filesystem,
                                     group_dead, record_scratch, scratch_parent)


@pytest.fixture(autouse=True)
def disk_scratch(monkeypatch):
    """Own a disk fixture under this checkout, never inventory shared /tmp."""
    cache = Path(__file__).resolve().parents[1] / ".cache"
    cache.mkdir(exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix="235-", dir=cache))
    monkeypatch.setattr("factory.registry.resolve_state_home", lambda: root / "state")
    yield root
    shutil.rmtree(root)


def tools():
    return [ResolvedTool("python3", Path("/usr/bin/python3"), Path("/usr/bin/python3"))]


def agent(root, code):
    worktree = root / "workspace" / "node"
    home = root / "runtime" / "homes" / "node"
    worktree.mkdir(parents=True, exist_ok=True)
    home.mkdir(parents=True, exist_ok=True)
    backend = BwrapBackend(executable="python3")
    backend._toolchain = tools
    invocation = AgentInvocation(["/usr/bin/python3", "-c", code], "", worktree,
                                 {"HOME": str(home)}, subprocess.DEVNULL, None, "probe")
    return backend, invocation


def gate(root, code, timeout=5):
    worktree = root / "gate-workspace" / "node"
    worktree.mkdir(parents=True, exist_ok=True)
    executor = BwrapGateExecutor(grace_s=.1)
    executor._toolchain = tools
    invocation = GateInvocation("probe", "/usr/bin/python3 -c " + shlex.quote(code),
                                worktree, timeout, {})
    return executor, invocation


def observe(boundary):
    built = boundary._build_argv
    sources = []
    def record(invocation):
        argv = built(invocation)
        sources.extend(Path(argv[i + 1]) for i, flag in enumerate(argv[:-2])
                       if flag == "--bind" and argv[i + 2] == "/tmp")
        sources.extend(Path(os.readlink("/proc/self/fd/" + argv[i + 1]))
                       for i, flag in enumerate(argv[:-2])
                       if flag == "--bind-fd" and argv[i + 2] == "/tmp")
        return argv
    boundary._build_argv = record
    return sources


async def ready(path):
    for _ in range(250):
        if path.exists():
            return
        await asyncio.sleep(.02)
    pytest.fail(f"child did not publish {path.name}")


async def prove_dead(process):
    await process.wait()
    for _ in range(100):
        if group_dead(process.pid):
            return True
        await asyncio.sleep(.01)
    return False


@pytest.mark.parametrize("boundary", ["agent", "gate"])
async def test_actual_tmp_mount_has_private_host_bytes(disk_scratch, boundary):
    root = disk_scratch
    marker = root / ("workspace/node" if boundary == "agent" else "gate-workspace/node") / "ready"
    code = ("from pathlib import Path; import time; "
            "Path('/tmp/fixture').write_bytes(b'bounded-fixture'); "
            f"Path({str(marker)!r}).write_text(Path('/proc/self/mountinfo').read_text()); "
            "time.sleep(1)")
    launcher, invocation = agent(root, code) if boundary == "agent" else gate(root, code)
    sources = observe(launcher)
    pool = ThreadPoolExecutor(1)
    process = None
    future = None
    try:
        if boundary == "agent":
            process = await launcher.launch(invocation)
        else:
            future = pool.submit(launcher.run, invocation)
        await ready(marker)
        assert len(sources) == 1, "production /tmp must bind one owned disk leaf"
        assert (sources[0] / "fixture").read_bytes() == b"bounded-fixture"
        facts = [line for line in marker.read_text().splitlines() if line.split()[4] == "/tmp"]
        fd = os.open(sources[0], os.O_RDONLY | os.O_DIRECTORY)
        try:
            backing = filesystem(fd)
        finally:
            os.close(fd)
        assert len(facts) == 1 and f" - {backing} " in facts[0], facts
        print(json.dumps({"boundary": boundary, "source": str(sources[0]),
                          "mountinfo": facts[0], "bytes_hex": (sources[0] / "fixture").read_bytes().hex()}))
    finally:
        if process is not None:
            await process.wait()
            from factory.sandbox_scratch import group_dead, record_scratch
            record_scratch(process.sandbox_scratch, tree_dead=await prove_dead(process))
        if future is not None:
            outcome = future.result(timeout=5)
            assert outcome.exit_code == 0 and not outcome.timed_out, outcome
        pool.shutdown()
    assert not sources[0].exists()
    print(json.dumps({"boundary": boundary, "cleanup": "removed", "child_exit": 0}))


def test_allocation_is_private_unique_and_inspection_is_pure(disk_scratch):
    before = set(disk_scratch.iterdir())
    launcher, invocation = agent(disk_scratch, "pass")
    launcher._build_argv(invocation)
    launcher._build_argv(invocation)
    assert not scratch_parent().exists()
    first, second = allocate_scratch(), allocate_scratch()
    try:
        assert first.path != second.path
        assert first.path.stat().st_mode & 0o777 == 0o700
        assert list(first.path.iterdir()) == list(second.path.iterdir()) == []
        (second.path / "sentinel").write_bytes(b"sibling")
        first.release(tree_dead=True)
        assert (second.path / "sentinel").read_bytes() == b"sibling"
        assert set(disk_scratch.iterdir()) >= before
    finally:
        if not first.closed:
            first.release(tree_dead=True)
        second.release(tree_dead=True)


@pytest.mark.parametrize("replacement", ["root", "leaf", "symlink"])
def test_replacement_retains_owned_and_foreign_bytes(disk_scratch, replacement):
    lease, sibling = allocate_scratch(), allocate_scratch()
    foreign = disk_scratch / "foreign"
    foreign.mkdir()
    (foreign / "sentinel").write_bytes(b"foreign")
    (lease.path / "fixture").write_bytes(b"owned")
    old = lease.path.with_name("detached")
    if replacement == "root":
        old = lease.parent.with_name("detached-root")
        lease.parent.rename(old)
        lease.parent.mkdir(mode=0o700)
        moved_leaf = old / lease.name
    else:
        lease.path.rename(old)
        moved_leaf = old
        if replacement == "symlink":
            lease.path.symlink_to(foreign, target_is_directory=True)
        else:
            lease.path.mkdir(mode=0o700)
            (lease.path / "foreign").write_bytes(b"replacement")
    with pytest.raises(OSError):
        lease.validate()
    facts = lease.release(tree_dead=True)
    assert facts["status"] == "retained"
    assert (moved_leaf / "fixture").read_bytes() == b"owned"
    assert (foreign / "sentinel").read_bytes() == b"foreign"
    assert sibling.path.exists() if replacement != "root" else (old / sibling.name).exists()
    sibling.release(tree_dead=replacement != "root")


@pytest.mark.parametrize("condition", ["memory", "unowned", "inaccessible", "full", "unavailable"])
def test_storage_refuses_before_spawn_and_never_falls_back(disk_scratch, tmp_path,
                                                          monkeypatch, condition):
    import factory.sandbox_scratch as scratch
    parent = scratch_parent()
    parent.mkdir(parents=True, mode=0o700)
    if condition == "memory":
        monkeypatch.setattr("factory.registry.resolve_state_home", lambda: tmp_path)
        # If the test host's temp base is disk, inject precisely the backing
        # probe's refusal; the real tmpfs refusal has its own control below.
        monkeypatch.setattr(scratch, "filesystem", lambda fd: (_ for _ in ()).throw(
            ScratchRefused("sandbox scratch: memory-backed filesystem")))
    elif condition == "unowned":
        monkeypatch.setattr(scratch.os, "geteuid", lambda: -1)
    elif condition == "inaccessible":
        parent.chmod(0)
    else:
        original = scratch.os.mkdir
        def refuse(name, *args, **kwargs):
            if str(name).startswith("execution-"):
                raise OSError(errno.ENOSPC if condition == "full" else errno.EIO, "bounded refusal")
            return original(name, *args, **kwargs)
        monkeypatch.setattr(scratch.os, "mkdir", refuse)
    executor, invocation = gate(disk_scratch, "raise AssertionError('must not run')")
    monkeypatch.setattr("factory.verify.gates.subprocess.Popen",
                        lambda *a, **kw: pytest.fail("unsafe storage reached spawn"))
    try:
        outcome = executor.run(invocation)
        assert outcome.exit_code == 127 and not outcome.timed_out
        assert "sandbox scratch" in outcome.output
    finally:
        parent.chmod(0o700)


def test_actual_memory_filesystem_is_refused():
    # /dev is the intentional private runtime tmpfs; read its backing only.
    fd = os.open("/dev", os.O_RDONLY | os.O_DIRECTORY)
    try:
        with pytest.raises(ScratchRefused, match="memory-backed or unproven"):
            filesystem(fd)
    finally:
        os.close(fd)


def test_cleanup_failure_and_unproven_death_are_reported(disk_scratch, monkeypatch, caplog):
    lease, sibling = allocate_scratch(), allocate_scratch()
    (lease.path / "fixture").write_bytes(b"retain")
    (sibling.path / "sentinel").write_bytes(b"live")
    facts = lease.release(tree_dead=False)
    assert facts["status"] == "retained" and "unproven" in facts["reason"]
    assert (lease.path / "fixture").read_bytes() == b"retain"
    another = allocate_scratch()
    with monkeypatch.context() as patch:
        patch.setattr(shutil, "rmtree", lambda *a, **kw: (_ for _ in ()).throw(OSError(errno.EIO, "refused")))
        # The seam preserves the symlink-safety declaration, so it reaches the
        # actual removal failure rather than failing qualification beforehand.
        patch.setattr(shutil.rmtree, "avoids_symlink_attacks", True, raising=False)
        facts = another.release(tree_dead=True)
    assert facts["status"] == "retained" and Path(facts["retained_path"]).is_dir()
    assert "cleanup refused" in caplog.text
    assert (sibling.path / "sentinel").read_bytes() == b"live"
    sibling.release(tree_dead=True)


def test_nested_symlink_is_removed_without_following_it(disk_scratch):
    lease = allocate_scratch()
    foreign = disk_scratch / "foreign"
    foreign.mkdir()
    (foreign / "sentinel").write_bytes(b"foreign")
    (lease.path / "link").symlink_to(foreign, target_is_directory=True)
    assert lease.release(tree_dead=True)["status"] == "removed"
    assert (foreign / "sentinel").read_bytes() == b"foreign"


def test_directory_substitution_at_removal_cannot_delete_foreign_bytes(disk_scratch, monkeypatch):
    lease = allocate_scratch()
    (lease.path / "owned").write_bytes(b"owned")
    foreign = lease.parent / "foreign"
    foreign.mkdir(mode=0o700)
    (foreign / "sentinel").write_bytes(b"foreign")
    original = shutil.rmtree
    def substituted(name, **kwargs):
        if "dir_fd" not in kwargs:
            return original(name, **kwargs)
        # Independently change the directory after the launcher's identity
        # check. Removal must use the pinned leaf rather than reopen this name.
        os.rename(lease.name, "detached", src_dir_fd=lease.root_fd, dst_dir_fd=lease.root_fd)
        os.rename("foreign", lease.name, src_dir_fd=lease.root_fd, dst_dir_fd=lease.root_fd)
        return original(name, **kwargs)
    substituted.avoids_symlink_attacks = True
    monkeypatch.setattr(shutil, "rmtree", substituted)
    facts = lease.release(tree_dead=True)
    assert (lease.parent / lease.name / "sentinel").read_bytes() == b"foreign"
    assert facts["status"] == "retained"


def test_replacement_during_detach_never_overwrites_new_foreign_bytes(disk_scratch, monkeypatch):
    lease = allocate_scratch()
    leaf = lease.path
    (leaf / "owned").write_bytes(b"owned")
    foreign = disk_scratch / "foreign"
    foreign.write_bytes(b"foreign target")
    rename = os.rename
    def substitute(source, destination, **kwargs):
        if source == leaf.name:
            rename(source, "detached", **kwargs)
            os.symlink(foreign, source, dir_fd=lease.root_fd)
            rename(source, destination, **kwargs)
            leaf.write_bytes(b"new foreign bytes")
        else:
            rename(source, destination, **kwargs)
    monkeypatch.setattr(os, "rename", substitute)
    facts = lease.release(tree_dead=True)
    assert facts["status"] == "retained"
    assert leaf.read_bytes() == b"new foreign bytes"
    assert foreign.read_bytes() == b"foreign target"
    assert (lease.parent / "detached/owned").read_bytes() == b"owned"
    assert Path(facts["retained_path"]).is_symlink()


@pytest.mark.parametrize("replacement", ["directory", "symlink"])
def test_allocation_rollback_cannot_remove_a_replaced_leaf(disk_scratch, monkeypatch, replacement):
    from factory.sandbox_scratch import ScratchLease
    sibling = allocate_scratch()
    (sibling.path / "sentinel").write_bytes(b"live")
    validate = ScratchLease.validate
    paths = []
    def substitute(lease):
        if not paths:
            paths.extend([lease.path, lease.path.with_name("detached-allocation")])
            lease.path.rename(paths[1])
            if replacement == "directory":
                lease.path.mkdir(mode=0o700)
            else:
                lease.path.symlink_to(sibling.path, target_is_directory=True)
        return validate(lease)
    monkeypatch.setattr(ScratchLease, "validate", substitute)
    with pytest.raises(ScratchRefused):
        allocate_scratch()
    assert paths[0].exists(), "rollback must retain a replacement, including an empty directory"
    assert paths[1].is_dir(), "uncertain allocation remains available for reconciliation"
    assert (sibling.path / "sentinel").read_bytes() == b"live"
    sibling.release(tree_dead=True)


async def test_concurrent_agent_and_gate_cannot_reach_scratch_host_or_owner(disk_scratch):
    root = disk_scratch
    sibling = allocate_scratch()
    (sibling.path / "sentinel").write_bytes(b"live-sibling")
    owner = root / "runtime" / "owner"
    owner.mkdir(parents=True)
    (owner / "sentinel").write_bytes(b"owner")
    # An unrelated host temporary file planted by this run, never inventoried.
    with tempfile.NamedTemporaryFile(prefix="235-host-") as host:
        host.write(b"host")
        host.flush()
        paths = [str(sibling.path / "sentinel"), host.name, str(owner / "sentinel")]
        code = ("from pathlib import Path; import json,time; "
                "Path('/tmp/own').write_bytes(b'private'); "
                f"p={paths!r}; "
                "assert all(not Path(v).exists() for v in p); "
                "assert list(Path(" + repr(str(sibling.parent)) + ").iterdir())==[]; "
                "Path('ready').write_text(Path('/proc/self/mountinfo').read_text()); "
                "time.sleep(1)")
        backend, attempt = agent(root, code)
        backend.owner_path = owner
        executor, invocation = gate(root, code)
        agent_sources, gate_sources = observe(backend), observe(executor)
        with ThreadPoolExecutor(1) as pool:
            running_gate = pool.submit(executor.run, invocation)
            process = await backend.launch(attempt)
            try:
                await ready(attempt.worktree / "ready")
                await ready(invocation.cwd / "ready")
                assert agent_sources[0] != gate_sources[0] != sibling.path
                assert (agent_sources[0] / "own").read_bytes() == b"private"
                assert (gate_sources[0] / "own").read_bytes() == b"private"
                assert (sibling.path / "sentinel").read_bytes() == b"live-sibling"
            finally:
                await process.wait()
                record_scratch(process.sandbox_scratch, tree_dead=await prove_dead(process))
            outcome = running_gate.result(timeout=5)
            assert outcome.exit_code == 0, outcome
        host.seek(0)
        assert host.read() == b"host"
    assert (owner / "sentinel").read_bytes() == b"owner"
    assert not agent_sources[0].exists() and not gate_sources[0].exists()
    assert (sibling.path / "sentinel").read_bytes() == b"live-sibling"
    sibling.release(tree_dead=True)


def policy_attempt(root, mode, monkeypatch):
    code = ("from pathlib import Path; import time; "
            "Path('/tmp/fixture').write_bytes(b'bounded'); "
            "print('retained diagnostic', flush=True); Path('ready').write_text('ready'); "
            + ("time.sleep(30)" if mode in {"timeout", "cancelled"} else
               "raise SystemExit(7)" if mode == "failed" else "pass"))
    backend, invocation = agent(root, code)
    cli = ClaudeCodeAdapter(executable="python3", backend=backend, grace_s=.1)
    monkeypatch.setattr(cli, "_argv", lambda context: invocation.argv)
    monkeypatch.setattr(cli, "_turn_happened", lambda *a: True)
    context = AttemptContext(epic_id="235", node_id="probe", attempt=1, prompt="",
        worktree_path=str(invocation.worktree), home_path=invocation.env["HOME"],
        proxy_url="http://unused.invalid", virtual_key="unused", model_alias="probe",
        session_id="probe", timeout_s=.2 if mode == "timeout" else 5, route="gateway")
    return cli, context, observe(backend)


@pytest.mark.parametrize("mode", ["completed", "failed", "timeout", "cancelled", "retained", "unreadable"])
async def test_agent_lifecycle_preserves_outcome_diagnostics_and_sibling(disk_scratch, monkeypatch, mode):
    sibling = allocate_scratch()
    (sibling.path / "sentinel").write_bytes(b"live")
    cli, context, sources = policy_attempt(disk_scratch, mode, monkeypatch)
    if mode == "retained":
        async def uncertain(*args):
            return False
        monkeypatch.setattr(SharedAttemptPolicy, "_prove_group_dead", uncertain)
    if mode == "unreadable":
        # The original credential fence may see no process when /proc cannot
        # be read. Scratch removal needs positive process-tree facts as well.
        monkeypatch.setattr("factory.sandbox_scratch.group_dead", lambda pid: False)
    task = asyncio.create_task(cli.run_attempt(context, factory_root=disk_scratch / "archive",
                                             heartbeat_interval_s=.02))
    if mode == "cancelled":
        await ready(Path(context.worktree_path) / "ready")
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    else:
        result = await task
        assert result.termination == {"completed": Termination.COMPLETED, "failed": Termination.AGENT_ERROR,
            "timeout": Termination.TIMEOUT, "retained": Termination.COMPLETED,
            "unreadable": Termination.COMPLETED}[mode]
        assert result.owner_retained == (mode in {"retained", "unreadable"})
    archive = disk_scratch / "archive/transcripts/235/probe/attempt-1"
    assert "retained diagnostic" in (archive / "stdout.log").read_text()
    facts = json.loads((archive / "sandbox-scratch.jsonl").read_text())
    print(json.dumps({"agent_outcome": mode, "scratch": facts}))
    assert facts["path"] == str(sources[0])
    assert facts["status"] == ("retained" if mode in {"retained", "unreadable"} else "removed")
    assert sources[0].exists() == (mode in {"retained", "unreadable"})
    assert (sibling.path / "sentinel").read_bytes() == b"live"
    sibling.release(tree_dead=True)


@pytest.mark.parametrize("boundary", ["agent", "gate"])
async def test_spawn_refusal_releases_only_its_lease(disk_scratch, monkeypatch, boundary):
    sibling = allocate_scratch()
    (sibling.path / "sentinel").write_bytes(b"live")
    if boundary == "agent":
        cli, context, sources = policy_attempt(disk_scratch, "completed", monkeypatch)
        async def refuse(*a, **kw):
            raise OSError(errno.EAGAIN, "spawn refused")
        monkeypatch.setattr(asyncio, "create_subprocess_exec", refuse)
        with pytest.raises(AdapterError, match="spawn refused"):
            await cli.run_attempt(context, factory_root=disk_scratch / "archive")
        assert (disk_scratch / "archive/transcripts/235/probe/attempt-1/sandbox-scratch.jsonl").is_file()
    else:
        executor, invocation = gate(disk_scratch, "pass")
        sources = observe(executor)
        def refuse(*a, **kw):
            raise OSError(errno.EAGAIN, "spawn refused")
        monkeypatch.setattr(subprocess, "Popen", refuse)
        result = executor.run(invocation)
        assert result.exit_code == 127 and "spawn refused" in result.output
    assert not sources[0].exists()
    assert (sibling.path / "sentinel").read_bytes() == b"live"
    sibling.release(tree_dead=True)


@pytest.mark.parametrize("mode", ["completed", "failed", "timeout", "cancelled", "retained"])
def test_gate_terminal_cleanup_retains_native_facts(disk_scratch, monkeypatch, caplog, mode):
    caplog.set_level("INFO", logger="factory.sandbox_scratch")
    code = "from pathlib import Path; import time; Path('/tmp/fixture').write_bytes(b'gate'); print('diagnostic',flush=True); "
    code += "time.sleep(30)" if mode == "timeout" else "raise SystemExit(7)" if mode == "failed" else "pass"
    executor, invocation = gate(disk_scratch, code, timeout=.1 if mode == "timeout" else 5)
    sources = observe(executor)
    sibling = allocate_scratch()
    (sibling.path / "sentinel").write_bytes(b"live")
    if mode == "retained":
        monkeypatch.setattr("factory.verify.gates.group_dead", lambda pid: False)
    if mode == "cancelled":
        original = subprocess.Popen
        def cancel(*a, **kw):
            process = original(*a, **kw)
            wait = process.wait
            def interrupted(*args, **kwargs):
                process.wait = wait
                raise KeyboardInterrupt("bounded cancellation")
            process.wait = interrupted
            return process
        monkeypatch.setattr(subprocess, "Popen", cancel)
        with pytest.raises(KeyboardInterrupt, match="bounded cancellation"):
            executor.run(invocation)
    else:
        result = executor.run(invocation)
        assert result.exit_code == (7 if mode == "failed" else None if mode == "timeout" else 0)
        assert result.timed_out == (mode == "timeout")
        assert "diagnostic" in result.output
        if mode == "retained":
            assert '"status": "retained"' in result.output
    assert sources[0].exists() == (mode == "retained")
    assert f'"filesystem": "{sibling.backing}"' in caplog.text
    assert (sibling.path / "sentinel").read_bytes() == b"live"
    sibling.release(tree_dead=True)


@pytest.mark.parametrize("boundary", ["agent", "gate"])
async def test_uncertain_spawn_retains_scratch(disk_scratch, monkeypatch, caplog, boundary):
    if boundary == "agent":
        backend, invocation = agent(disk_scratch, "pass")
        sources = observe(backend)
        async def uncertain(*a, **kw):
            raise asyncio.CancelledError()
        monkeypatch.setattr(asyncio, "create_subprocess_exec", uncertain)
        with pytest.raises(asyncio.CancelledError):
            await backend.launch(invocation)
    else:
        executor, invocation = gate(disk_scratch, "pass")
        sources = observe(executor)
        def uncertain(*a, **kw):
            raise KeyboardInterrupt()
        monkeypatch.setattr(subprocess, "Popen", uncertain)
        with pytest.raises(KeyboardInterrupt):
            executor.run(invocation)
    assert sources[0].is_dir()
    assert '"status": "retained"' in caplog.text and "unproven" in caplog.text


@pytest.mark.parametrize("replacement", ["root", "leaf"])
async def test_launch_revalidates_owned_identity_before_spawn(disk_scratch, monkeypatch, replacement):
    lease = allocate_scratch()
    backend, invocation = agent(disk_scratch, "pass")
    invocation = replace(invocation, scratch=lease)
    original = backend._build_argv
    foreign = disk_scratch / "foreign"
    foreign.mkdir()
    (foreign / "sentinel").write_bytes(b"foreign")
    def replaced(invocation):
        argv = original(invocation)
        path = lease.path if replacement == "leaf" else lease.parent
        path.rename(path.with_name("detached"))
        path.symlink_to(foreign, target_is_directory=True)
        return argv
    monkeypatch.setattr(backend, "_build_argv", replaced)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", lambda *a, **kw: pytest.fail("replaced storage spawned"))
    with pytest.raises(AdapterError):
        await backend.launch(invocation)
    assert (foreign / "sentinel").read_bytes() == b"foreign"
    assert lease.closed


async def test_live_lease_cannot_be_reused_or_removed_by_another_launch(disk_scratch):
    lease = allocate_scratch()
    backend, invocation = agent(disk_scratch, "import time; time.sleep(.2)")
    invocation = replace(invocation, scratch=lease)
    process = await backend.launch(invocation)
    try:
        with pytest.raises(AdapterError, match="already assigned"):
            await backend.launch(invocation)
        assert lease.path.is_dir() and not lease.closed
    finally:
        await process.wait()
        record_scratch(lease, tree_dead=await prove_dead(process))


async def test_repeated_production_runs_leave_only_live_owned_state(disk_scratch, caplog):
    caplog.set_level("INFO", logger="factory.sandbox_scratch")
    sibling = allocate_scratch()
    (sibling.path / "sentinel").write_bytes(b"live")
    before = {p.name: p.stat().st_ino for p in sibling.parent.iterdir()}
    identities = set()
    for _ in range(3):
        backend, invocation = agent(disk_scratch, "from pathlib import Path; Path('/tmp/fixture').write_bytes(b'x'*4096)")
        process = await backend.launch(invocation)
        lease = process.sandbox_scratch
        identities.add(str(lease.path))
        await process.wait()
        assert process.returncode == 0
        facts = record_scratch(lease, tree_dead=await prove_dead(process), archive=invocation.worktree)
        assert facts["status"] == "removed" and not lease.path.exists()
        executor, gate_invocation = gate(disk_scratch, "from pathlib import Path; Path('/tmp/fixture').write_bytes(b'y'*4096)")
        sources = observe(executor)
        outcome = executor.run(gate_invocation)
        assert outcome.exit_code == 0 and not outcome.timed_out
        identities.add(str(sources[0]))
        assert not sources[0].exists()
        after = {p.name: p.stat().st_ino for p in sibling.parent.iterdir()}
        assert after == before
    assert len(identities) == 6
    assert len((invocation.worktree / "sandbox-scratch.jsonl").read_text().splitlines()) == 3
    assert '"status": "removed"' in caplog.text
    assert (sibling.path / "sentinel").read_bytes() == b"live"
    sibling.release(tree_dead=True)


@pytest.mark.parametrize("boundary", ["agent", "gate"])
async def test_worktree_directly_below_tmp_does_not_overlay_private_tmp(disk_scratch, boundary):
    with tempfile.TemporaryDirectory(prefix="235-worktree-", dir="/tmp") as directory, tempfile.NamedTemporaryFile(prefix="235-host-", dir="/tmp") as host:
        worktree = Path(directory)
        code = ("from pathlib import Path; "
                f"assert not Path({host.name!r}).exists(); "
                "Path('/tmp/fixture').write_bytes(b'disk-under-tmp'); "
                "Path('mounts').write_text(Path('/proc/self/mountinfo').read_text())")
        if boundary == "agent":
            backend, invocation = agent(disk_scratch, code)
            invocation = replace(invocation, worktree=worktree)
            process = await backend.launch(invocation)
            await process.wait()
            assert process.returncode == 0
            lease = process.sandbox_scratch
            assert (lease.path / "fixture").read_bytes() == b"disk-under-tmp"
            assert record_scratch(lease, tree_dead=await prove_dead(process))["status"] == "removed"
        else:
            executor, invocation = gate(disk_scratch, code)
            invocation = replace(invocation, cwd=worktree)
            outcome = executor.run(invocation)
            assert outcome.exit_code == 0, outcome
        facts = [line for line in (worktree / "mounts").read_text().splitlines() if line.split()[4] == "/tmp"]
        assert len(facts) == 1 and " - tmpfs " not in facts[0]
