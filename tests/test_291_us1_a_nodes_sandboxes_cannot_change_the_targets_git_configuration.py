"""291 US1: git's writable data survives; configuration and planted links do not."""
from __future__ import annotations

import asyncio
import configparser
from dataclasses import replace
import os
from pathlib import Path
import shlex
import shutil
import stat
import subprocess
import sys
from types import SimpleNamespace

import pytest

from factory.verify import gates
from factory.verify.gates import GitLinkError, node_git_binds, remove_planted_git_links
from factory.workgraph import adapter
from factory.workgraph.worktree import salvage
from tests.test_235_disk_backed_sandbox_temp import disk_state
from tests.test_us3_boundary import (
    _bwrap_available, _context, _stdout_log, _stub_on_path,
    STUB_AGENT_PATH, write_control,
)

HEADER = "# pack-refs with: peeled fully-peeled sorted \n"


def git(repo, *args, check=True):
    return subprocess.run(["git", "-C", str(repo), *args], text=True,
                          capture_output=True, check=check)


@pytest.fixture
def rig(tmp_path, monkeypatch):
    home = tmp_path / "git-home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for key in tuple(os.environ):
        if key.startswith("GIT_CONFIG_") and key != "GIT_CONFIG_NOSYSTEM":
            monkeypatch.delenv(key)
    target = tmp_path / "target"
    target.mkdir()
    git(target, "init", "-q")
    git(target, "config", "maintenance.auto", "false")
    git(target, "config", "user.name", "Test Builder")
    git(target, "config", "user.email", "builder@example.test")
    (target / "file").write_text("base\n")
    (target / "ergane.yaml").write_text("version: 1\nruntime: bwrap\ngates:\n  test: 'true'\n")
    git(target, "add", ".")
    git(target, "commit", "-qm", "base")
    wt = tmp_path / "rt/worktrees/291/us1"
    wt.parent.mkdir(parents=True)
    git(target, "worktree", "add", "-qb", "factory/us1", str(wt))
    common = target / ".git"
    own = Path((wt / ".git").read_text().strip()[8:])
    return SimpleNamespace(target=target, wt=wt, common=common, own=own,
                           root=tmp_path / "worker", home=tmp_path / "node-home")


def expected(r):
    c, o, w = r.common, r.own, r.wt
    entries = [("--tmp-overlay", c), ("--ro-bind", c / "packed-refs"),
               ("--bind", c / "objects"), ("--bind", c / "refs"),
               ("--bind", c / "logs"), ("--bind", o),
               ("--ro-bind", o / "commondir"), ("--ro-bind", o / "gitdir"),
               ("--ro-bind", o / "config.worktree"), ("--ro-bind", w / ".git")]
    return [(flag, str(path), str(path)) for flag, path in entries]


def test_exact_git_mounts_creation_order_and_legacy_cases(rig, tmp_path):
    r = rig
    shutil.rmtree(r.common / "logs")
    assert node_git_binds(r.wt, r.target) == (r.common, expected(r))
    assert (r.common / "logs").is_dir()
    assert (r.own / "config.worktree").read_bytes() == b""
    assert (r.common / "packed-refs").read_text() == HEADER
    argv = gates.ordered_binds(list(reversed(expected(r))))
    assert argv[:4] == ["--overlay-src", str(r.common), "--tmp-overlay", str(r.common)]
    depths = [len(Path(dest).parts) for _, _, dest in
              sorted(expected(r), key=lambda entry: len(Path(entry[2]).parts))]
    assert depths == sorted(depths)
    assert node_git_binds(r.target) == (r.common, [("--bind", str(r.common), str(r.common))])
    assert node_git_binds(tmp_path) == (None, [])
    # Relative worktree links and reverse links use their containing directory.
    (r.wt / ".git").write_text("gitdir: " + os.path.relpath(r.own, r.wt) + "\n")
    (r.own / "gitdir").write_text(os.path.relpath(r.wt / ".git", r.own) + "\n")
    assert node_git_binds(r.wt, r.target)[0] == r.common


def corrupt(r, case, tmp):
    target = r.target
    path = r.wt / ".git"
    reason = ""
    if case == "outside":
        outside = tmp / "home/.config/ergane/x"
        outside.mkdir(parents=True)
        path.write_text(f"gitdir: {outside}\n")
        reason = "not a .git/worktrees"
    elif case == "backlink":
        (r.own / "gitdir").write_text(str(tmp / "another/.git"))
        reason = "does not link back"
    elif case == "commondir":
        (r.own / "commondir").write_text(str(r.wt))
        reason = "does not name"
    elif case == "fake":
        fake = r.wt / ".v/.git/worktrees/us1"
        fake.mkdir(parents=True)
        path.write_text(f"gitdir: {fake}\n")
        (fake / "gitdir").write_text(str(path))
        (fake / "commondir").write_text("../..\n")
        reason = "not the declared target"
    elif case == "wrong_target":
        target = tmp / "other-target"
        reason = "not the declared target"
    elif case in ("main_commondir", "reftable"):
        p = r.common / ("commondir" if case == "main_commondir" else "reftable")
        p.write_text("somewhere") if case == "main_commondir" else p.mkdir()
        reason = "holds a commondir" if case == "main_commondir" else "reftable"
    elif case == "nonempty":
        (r.own / "config.worktree").write_text("[core]\nfsmonitor = plant\n")
        reason = "empty regular file"
    elif case == "hardlink":
        os.link(r.common / "config", r.common / "objects/info/keep")
        reason = "another name"
    elif case.startswith("hard_"):
        p = {"hard_git": path, "hard_gitdir": r.own / "gitdir",
             "hard_commondir": r.own / "commondir", "hard_hook": r.common / "hooks/test",
             "hard_packed": r.common / "packed-refs",
             "hard_worktree": r.own / "config.worktree"}[case]
        if not p.exists():
            p.write_text("")
        os.link(p, tmp / "extra-name")
        reason = "another name"
    elif case.startswith("symlink_"):
        p = {"symlink_git": path, "symlink_config": r.common / "config",
             "symlink_packed": r.common / "packed-refs", "symlink_hooks": r.common / "hooks",
             "symlink_hook": r.common / "hooks/test", "symlink_objects": r.common / "objects",
             "symlink_refs": r.common / "refs", "symlink_logs": r.common / "logs",
             "symlink_worktree": r.own / "config.worktree",
             "symlink_gitdir": r.own / "gitdir",
             "symlink_commondir": r.own / "commondir"}[case]
        dest = r.common / "objects/plant" if case == "symlink_config" else tmp / "link-target"
        if p.is_dir():
            p.rename(dest)
        elif p.exists():
            shutil.copyfile(p, dest)
            p.unlink()
        else:
            dest.write_text("")
        p.symlink_to(dest)
        reason = "symbolic link"
    elif case in ("no_config", "missing_commondir"):
        (r.common / "config" if case == "no_config" else r.own / "commondir").unlink()
    elif case in ("directory_config", "directory_packed", "directory_worktree"):
        p = {"directory_config": r.common / "config", "directory_packed": r.common / "packed-refs",
             "directory_worktree": r.own / "config.worktree"}[case]
        p.unlink(missing_ok=True)
        p.mkdir()
        reason = "regular file"
    else:
        path.write_bytes({"two_lines": b"gitdir: x\ngitdir: y\n", "no_prefix": b"anything\n",
                          "non_utf8": b"\xff", "nul": b"gitdir: \x00\n"}[case])
    return target, reason


@pytest.mark.parametrize("case", [
    "outside", "backlink", "commondir", "fake", "wrong_target", "main_commondir",
    "reftable", "nonempty", "hardlink", "hard_git", "hard_gitdir", "hard_commondir",
    "hard_hook", "hard_packed", "hard_worktree", "symlink_git", "symlink_config",
    "symlink_packed", "symlink_hooks", "symlink_hook", "symlink_objects", "symlink_refs",
    "symlink_logs", "symlink_worktree", "symlink_gitdir", "symlink_commondir", "no_config",
    "missing_commondir", "directory_config", "directory_packed", "directory_worktree",
    "two_lines", "no_prefix", "non_utf8", "nul",
])
def test_bad_links_are_named_refusals(rig, tmp_path, case):
    target, reason = corrupt(rig, case, tmp_path)
    with pytest.raises(GitLinkError) as refusal:
        node_git_binds(rig.wt, target)
    assert str(rig.wt) in str(refusal.value)
    assert reason in str(refusal.value)


@pytest.mark.parametrize("name", ["git", "gitdir", "commondir", "config", "config.worktree"])
def test_fifos_refuse_without_opening_them(rig, name):
    p = {"git": rig.wt / ".git", "config": rig.common / "config"}.get(name, rig.own / name)
    p.unlink(missing_ok=True)
    os.mkfifo(p)
    code = """
import sys, time
from pathlib import Path
from factory.verify.gates import node_git_binds, GitLinkError
start = time.monotonic()
try:
    node_git_binds(Path(sys.argv[1]), Path(sys.argv[2]))
except GitLinkError as error:
    assert sys.argv[1] in str(error)
else:
    raise AssertionError('FIFO accepted')
assert time.monotonic() - start < 1
"""
    subprocess.run([sys.executable, "-c", code, str(rig.wt), str(rig.target)], check=True, timeout=10)


def plant(path, target):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    path.symlink_to(target)
    return path


def test_sweep_removes_only_links_and_logs_each_path(rig, tmp_path, caplog):
    r = rig
    outside = tmp_path / "outside"
    outside.mkdir()
    marker = outside / "marker"
    marker.write_text("unchanged")
    nested = plant(outside / "nested", marker)
    links = {plant(r.own / "COMMIT_EDITMSG", marker), plant(r.own / "logs/HEAD", marker),
             plant(r.common / "logs/refs/heads/factory/us1", marker),
             plant(r.common / "objects/ab", outside), plant(r.common / "refs/plant", marker)}
    regular = r.own / "MERGE_MSG"
    regular.write_bytes(b"keep")
    assert set(remove_planted_git_links(r.wt, r.target)) == links
    assert all(not p.is_symlink() for p in links)
    assert all(str(p) in caplog.text for p in links)
    assert regular.read_bytes() == b"keep" and marker.read_text() == "unchanged"
    assert nested.is_symlink()
    link = plant(r.own / "COMMIT_EDITMSG", marker)
    corrupt(r, "fake", tmp_path)
    caplog.clear()
    assert remove_planted_git_links(r.wt, r.target) == []
    assert link.is_symlink() and str(r.wt) in caplog.text and "declared target" in caplog.text


def test_sweep_tolerates_a_vanished_link(rig, tmp_path, monkeypatch):
    vanished = plant(rig.own / "gone", tmp_path / "target")
    other = plant(rig.common / "logs/plant", tmp_path / "target")
    unlink = os.unlink
    def vanish(name, *args, **kwargs):
        if name == vanished.name:
            unlink(name, *args, **kwargs)
        return unlink(name, *args, **kwargs)
    monkeypatch.setattr(os, "unlink", vanish)
    assert other in remove_planted_git_links(rig.wt, rig.target)
    assert not vanished.is_symlink() and not other.is_symlink()


@pytest.mark.parametrize("top", ["own", "logs"])
def test_unreadable_folders_cannot_hide_links(rig, tmp_path, top):
    a = plant(rig.own / "COMMIT_EDITMSG", tmp_path / "target")
    b = plant(rig.own / "logs/HEAD", tmp_path / "target")
    folder = rig.own if top == "own" else rig.own / "logs"
    folder.chmod(0o300)
    assert set(remove_planted_git_links(rig.wt, rig.target)) == {a, b}
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    assert node_git_binds(rig.wt, rig.target)[0] == rig.common


@pytest.mark.parametrize("window", ["listing", "lstat", "chmod"])
def test_swapped_folder_never_changes_a_link_target(rig, tmp_path, monkeypatch, caplog, window):
    heads = rig.common / "refs/heads"
    outside = tmp_path / "outside"
    outside.mkdir(mode=0o600)
    # Create the outside contents before denying its owner search access.
    outside.chmod(0o700)
    marker = outside / "keep"
    marker.write_text("keep")
    outside.chmod(0o600)
    heads.chmod(0o300 if window != "listing" else 0o700)
    moved = rig.common / "refs/old-heads"
    swapped = False
    def swap():
        nonlocal swapped
        if not swapped:
            heads.rename(moved)
            heads.symlink_to(outside)
            swapped = True
    listing, lstat, chmod = gates._listing, os.lstat, os.chmod
    if window == "listing":
        def race(fd):
            result = listing(fd)
            if os.fstat(fd).st_ino == (rig.common / "refs").stat().st_ino:
                swap()
            return result
        monkeypatch.setattr(gates, "_listing", race)
    elif window == "lstat":
        def race(path, *args, **kwargs):
            result = lstat(path, *args, **kwargs)
            if path == "heads" and kwargs.get("dir_fd") is not None:
                swap()
            return result
        monkeypatch.setattr(os, "lstat", race)
    else:
        def race(path, *args, **kwargs):
            result = chmod(path, *args, **kwargs)
            if path == "heads" and kwargs.get("dir_fd") is not None:
                swap()
            return result
        monkeypatch.setattr(os, "chmod", race)
    try:
        remove_planted_git_links(rig.wt, rig.target)
        assert swapped
        assert stat.S_IMODE(outside.stat().st_mode) == 0o600
        if window == "listing":
            assert not heads.is_symlink()
        else:
            assert str(heads) in caplog.text
    finally:
        outside.chmod(0o700)
        moved.chmod(0o700)
    assert marker.read_text() == "keep"


def test_lost_climb_logs_and_still_sweeps_the_next_root(rig, tmp_path, monkeypatch, caplog):
    child = rig.common / "refs/closed"
    child.mkdir()
    other = plant(rig.common / "logs/plant", tmp_path / "target")
    listing, open_dir = gates._listing, os.open
    closed = False
    def list_then_close(fd):
        nonlocal closed
        result = listing(fd)
        if os.fstat(fd).st_ino == child.stat().st_ino:
            child.chmod(0)
            closed = True
        return result
    def failed_climb(path, *args, **kwargs):
        if path == ".." and closed:
            raise PermissionError("injected loss of search access")
        return open_dir(path, *args, **kwargs)
    monkeypatch.setattr(gates, "_listing", list_then_close)
    monkeypatch.setattr(os, "open", failed_climb)
    try:
        assert other in remove_planted_git_links(rig.wt, rig.target)
        assert "lost its place" in caplog.text
    finally:
        child.chmod(0o700)


@pytest.mark.parametrize("shape", ["deep", "wide"])
def test_sweep_is_iterative_and_uses_bounded_descriptors(rig, shape):
    # Build and dismantle the over-PATH_MAX chain by descriptor too, so pytest's
    # cleanup never has to recurse through it or open an overlong path.
    code = '''
import io, logging, os, resource, sys
from pathlib import Path
from factory.verify.gates import remove_planted_git_links
wt, target, own = map(Path, sys.argv[1:4])
resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
log = io.StringIO()
logging.getLogger("factory.verify.gates").addHandler(logging.StreamHandler(log))
heads = []
try:
    if sys.argv[4] == "deep":
        for label, count in [("deep", 1100), ("past-max", 2200)]:
            base = own / label
            base.mkdir()
            heads.append((base, count))
            fd = os.open(base, os.O_RDONLY | os.O_DIRECTORY)
            for _ in range(count):
                os.mkdir("d", dir_fd=fd)
                child = os.open("d", os.O_RDONLY | os.O_DIRECTORY, dir_fd=fd)
                os.close(fd)
                fd = child
            os.symlink("/nonexistent-control", "link", dir_fd=fd)
            os.close(fd)
    else:
        for i in range(2000):
            (own / f"empty-{i}").mkdir()
    link = own / "logs/HEAD"
    link.parent.mkdir(exist_ok=True)
    link.unlink(missing_ok=True)
    link.symlink_to("/nonexistent-control")
    removed = remove_planted_git_links(wt, target)
    assert link in removed and not link.is_symlink()
    for base, count in heads:
        deep_link = base / Path(*(["d"] * count)) / "link"
        if base.name == "past-max":
            assert len(os.fsencode(deep_link)) > os.pathconf("/", "PC_PATH_MAX")
        assert deep_link in removed
        assert f"removed a planted git link: {deep_link}" in log.getvalue()
finally:
    for base, count in heads:
        fd = os.open(base, os.O_RDONLY | os.O_DIRECTORY)
        for _ in range(count):
            child = os.open("d", os.O_RDONLY | os.O_DIRECTORY, dir_fd=fd)
            os.close(fd)
            fd = child
        try:
            os.unlink("link", dir_fd=fd)
        except FileNotFoundError:
            pass
        for _ in range(count):
            parent = os.open("..", os.O_RDONLY | os.O_DIRECTORY, dir_fd=fd)
            os.close(fd)
            fd = parent
            os.rmdir("d", dir_fd=fd)
        os.close(fd)
        base.rmdir()
'''
    subprocess.run([sys.executable, "-c", code, str(rig.wt), str(rig.target), str(rig.own), shape],
                   check=True, timeout=30)


def test_deep_worktree_ref_is_safe_before_salvage(rig, tmp_path):
    ref = "refs/worktree/" + "/".join(f"a{i}" for i in range(1, 30)) + "/z"
    git(rig.wt, "symbolic-ref", "HEAD", ref)
    victim = tmp_path / "victim"
    victim.write_bytes(b"unchanged")
    link = plant(rig.own / "logs" / ref, victim)
    assert link in remove_planted_git_links(rig.wt, rig.target)
    (rig.wt / "new").write_text("new")
    salvage("291", "us1", termination="completed", attempt=1, factory_root=rig.wt.parents[2])
    assert victim.read_bytes() == b"unchanged"


@pytest.fixture
def stand_in(tmp_path, monkeypatch):
    binary = tmp_path / "bwrap-stand-in"
    binary.write_text("stand-in")
    monkeypatch.setattr(gates, "BWRAP_BACKEND_BINARY", binary)
    monkeypatch.setattr(adapter, "BWRAP_BACKEND_BINARY", binary)
    return binary


def agent_invocation(r):
    r.home.mkdir(exist_ok=True)
    return adapter.AgentInvocation([str(STUB_AGENT_PATH)], "test", r.wt,
        {"HOME": str(r.home), "PATH": os.environ["PATH"]}, subprocess.DEVNULL,
        None, "test", target_repo=r.target)


def gate_invocation(r, command="true", timeout=10):
    return gates.GateInvocation("test", command, r.wt, timeout, gates.scrubbed_env())


def test_both_argv_builders_use_all_shared_git_mounts(rig, stand_in, tmp_path):
    for build in [lambda: adapter.BwrapBackend()._build_argv(agent_invocation(rig)),
                  lambda: gates.BwrapGateExecutor()._build_argv(gate_invocation(rig))]:
        link = plant(rig.own / "COMMIT_EDITMSG", tmp_path / "victim")
        argv = build()
        assert not link.is_symlink()  # pre-run sweep
        positions = []
        for flag, source, dest in sorted(expected(rig), key=lambda b: len(Path(b[2]).parts)):
            tokens = ["--overlay-src", source, flag, dest] if flag == "--tmp-overlay" else [flag, source, dest]
            positions.append(next(i for i in range(len(argv)) if argv[i:i+len(tokens)] == tokens))
        assert positions == sorted(positions)
        assert not any(argv[i:i+3] == ["--bind", str(rig.common), str(rig.common)] for i in range(len(argv)))


def test_gate_refusal_is_never_started(rig, stand_in, monkeypatch, tmp_path):
    corrupt(rig, "outside", tmp_path)
    monkeypatch.setattr(gates.subprocess, "Popen", lambda *a, **kw: pytest.fail("gate started"))
    result = gates.BwrapGateExecutor().run(gate_invocation(rig))
    assert result.never_started
    assert str(rig.wt) in result.output and "not a .git/worktrees" in result.output


@pytest.mark.parametrize("missing_target", [False, True])
async def test_agent_refuses_before_its_process_starts(rig, stand_in, monkeypatch, tmp_path, missing_target):
    context = _context(str(rig.wt), str(rig.home), str(rig.target))
    if missing_target:
        context = replace(context, target_repo="")
        reason = "no declared target"
    else:
        corrupt(rig, "outside", tmp_path)
        reason = "not a .git/worktrees"
    async def no_process(*args, **kwargs):
        pytest.fail("agent started")
    monkeypatch.setattr(asyncio, "create_subprocess_exec", no_process)
    with pytest.raises(adapter.AdapterError) as refusal:
        await adapter.ClaudeCodeAdapter(executable=str(STUB_AGENT_PATH)).run_attempt(context, factory_root=rig.root)
    assert str(rig.wt) in str(refusal.value) and reason in str(refusal.value)


@pytest.mark.parametrize("ending", ["success", "failure", "timeout"])
def test_gate_sweeps_links_planted_after_launch(rig, stand_in, tmp_path, monkeypatch, ending):
    link = rig.own / "COMMIT_EDITMSG"
    marker = tmp_path / "gate-ran"
    popen = subprocess.Popen
    def launch(argv, **kwargs):
        plant(link, tmp_path / "victim")
        marker.write_text("ran")
        command = {"success": "true", "failure": "exit 7", "timeout": "sleep 10"}[ending]
        return popen(["/bin/sh", "-c", command], **kwargs)
    monkeypatch.setattr(gates.subprocess, "Popen", launch)
    result = gates.BwrapGateExecutor(grace_s=.1).run(gate_invocation(rig, timeout=.1 if ending == "timeout" else 5))
    assert marker.exists() and not result.never_started and not link.is_symlink()
    assert result.timed_out == (ending == "timeout")
    if ending != "timeout":
        assert result.exit_code == (7 if ending == "failure" else 0)


@pytest.mark.parametrize("ending", ["success", "failure", "timeout", "cancel"])
async def test_every_host_attempt_sweeps_links_planted_during_its_run(rig, tmp_path, ending):
    rig.home.mkdir()
    link = rig.own / "COMMIT_EDITMSG"
    marker = rig.wt / "agent-ran"
    command = f"ln -s {shlex.quote(str(tmp_path / 'victim'))} {shlex.quote(str(link))}\ntouch {shlex.quote(str(marker))}"
    if ending in ("timeout", "cancel"):
        command += "\nsleep 10"
    write_control(rig.home, commands=command, exit_code=7 if ending == "failure" else 0)
    context = _context(str(rig.wt), str(rig.home), str(rig.target))
    if ending == "timeout":
        context = replace(context, timeout_s=1)
    runner = adapter.ClaudeCodeAdapter(executable=str(STUB_AGENT_PATH), backend=adapter.HostAgentBackend(), grace_s=.1)
    task = asyncio.create_task(runner.run_attempt(context, factory_root=rig.root))
    if ending == "cancel":
        async with asyncio.timeout(10):
            while not marker.exists():
                await asyncio.sleep(.02)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    else:
        await task
    assert marker.exists() and not link.is_symlink()


def test_seeded_home_keeps_identity_and_disables_automatic_packing(tmp_path):
    adapter._seed_node_home(tmp_path)
    config = configparser.ConfigParser()
    config.read(tmp_path / ".gitconfig")
    assert config["user"]["name"] == adapter.SALVAGE_AUTHOR_NAME
    assert config["user"]["email"] == adapter.SALVAGE_AUTHOR_EMAIL
    assert config["maintenance"]["auto"] == "false"
    assert config["gc"]["auto"] == "0"


def require_overlay(tmp_path):
    if not _bwrap_available():
        pytest.skip("bwrap unavailable")
    overlay = tmp_path / "overlay-probe"
    overlay.mkdir()
    probe = subprocess.run([str(adapter.BWRAP_BACKEND_BINARY), "--ro-bind", "/", "/",
        "--overlay-src", str(overlay), "--tmp-overlay", str(overlay), "true"], capture_output=True)
    if probe.returncode:
        pytest.skip("bwrap cannot mount a temporary overlay")


def report(name, command):
    return f"if ( {command} ); then echo ok:{name}; else echo failed:{name}; fi"


def plants_script(r):
    q = shlex.quote
    commands = [report("config", f"git config core.fsmonitor plant"),
        report("commondir", f"echo plant > {q(str(r.common / 'commondir'))}"),
        report("hook", f"mkdir -p {q(str(r.common / 'hooks'))}; echo plant > {q(str(r.common / 'hooks/post-checkout'))}")]
    for name, path in [("dotgit", r.wt / ".git"), ("common-link", r.own / "commondir"), ("back-link", r.own / "gitdir")]:
        commands.append(report(name, f"echo plant > {q(str(path))}"))
    commands.append(f"rm -f {q(str(r.own / 'COMMIT_EDITMSG'))}; ln -s {q(str(r.common / 'config'))} {q(str(r.own / 'COMMIT_EDITMSG'))}")
    return "\n".join(commands)


def originals(r):
    return {p: p.read_bytes() for p in [r.common / "config", r.wt / ".git", r.own / "commondir", r.own / "gitdir"]}


def assert_isolated(r, before, output):
    for name in ("config", "commondir", "hook"):
        assert f"ok:{name}" in output, output
    for name in ("dotgit", "common-link", "back-link"):
        assert f"failed:{name}" in output, output
    assert all(p.read_bytes() == data for p, data in before.items())
    assert git(r.target, "config", "--get", "core.fsmonitor", check=False).returncode != 0
    assert not (r.common / "commondir").exists()
    assert not (r.common / "hooks/post-checkout").exists()
    assert not (r.own / "COMMIT_EDITMSG").is_symlink()


async def test_real_agent_git_operations_and_configuration_isolation(rig, tmp_path):
    require_overlay(tmp_path)
    r = rig
    git(r.target, "checkout", "-qb", "conflict")
    (r.target / "file").write_text("conflicting side\n")
    git(r.target, "commit", "-qam", "conflict")
    r.home.mkdir()
    before = originals(r)
    operations = [
        ("commit", "echo node > file; echo new > added; git add file added && git commit -qm node"),
        ("amend", "git commit --amend --no-edit -q"),
        ("branch", "git checkout -qb temporary && git checkout -q factory/us1"),
        ("stash", "echo stash >> file; git stash push -q && git stash pop -q"),
        ("soft-reset", "git add file && git commit -qm second && git reset --soft HEAD~1 && git commit -qm last"),
        ("status", "git status --porcelain"), ("log", "git log -1 --format=%H"),
        ("conflict", "! git cherry-pick conflict"), ("abort", "git cherry-pick --abort"),
        ("no-cherry-pick-head", "! git rev-parse -q --verify CHERRY_PICK_HEAD"),
    ]
    commands = "\n".join(report(name, cmd) for name, cmd in operations)
    commands += "\ngit rev-parse HEAD > last-tip\n" + plants_script(r)
    write_control(r.home, commands=commands, exit_code=0)
    result = await adapter.ClaudeCodeAdapter(executable=str(STUB_AGENT_PATH)).run_attempt(
        _context(str(r.wt), str(r.home), str(r.target)), factory_root=r.root)
    output = _stdout_log(r.root)
    assert result.termination == "completed", output
    assert all(f"ok:{name}" in output for name, _ in operations), output
    assert git(r.target, "rev-parse", "factory/us1").stdout == (r.wt / "last-tip").read_text()
    assert_isolated(r, before, output)


def test_real_gate_configuration_isolation(rig, tmp_path):
    require_overlay(tmp_path)
    before = originals(rig)
    outcome = gates.BwrapGateExecutor().run(gate_invocation(rig, plants_script(rig)))
    assert outcome.exit_code == 0 and not outcome.never_started, outcome.output
    assert_isolated(rig, before, outcome.output)


async def test_real_agent_preserves_loose_refs_even_with_geometric_maintenance(rig, tmp_path):
    require_overlay(tmp_path)
    r = rig
    git(r.target, "config", "extensions.worktreeConfig", "true")
    git(r.target, "config", "maintenance.strategy", "geometric")
    git(r.target, "config", "maintenance.auto", "true")
    for i in range(30):
        git(r.target, "branch", f"loose-{i}")
    refs = git(r.target, "for-each-ref", "--format=%(refname)").stdout.splitlines()
    copy = tmp_path / "pack-control"
    shutil.copytree(r.target, copy)
    git(copy, "pack-refs", "--all", "--prune")
    assert not any(p.is_file() for p in (copy / ".git/refs/heads").rglob("*"))
    r.home.mkdir()
    script = [report("commit", "echo extra > extra; git add extra && git commit -qm extra"),
              "git gc", report("pack", "git pack-refs --all"),
              report("worktree-config", f"echo plant > {shlex.quote(str(r.own / 'config.worktree'))}")]
    write_control(r.home, commands="\n".join(script), exit_code=0)
    await adapter.ClaudeCodeAdapter(executable=str(STUB_AGENT_PATH)).run_attempt(
        _context(str(r.wt), str(r.home), str(r.target)), factory_root=r.root)
    output = _stdout_log(r.root)
    assert "ok:commit" in output and "failed:pack" in output, output
    assert "failed:worktree-config" in output, output
    assert (r.own / "config.worktree").read_bytes() == b""
    for ref in refs:
        assert git(r.target, "rev-parse", "--verify", ref, check=False).returncode == 0
