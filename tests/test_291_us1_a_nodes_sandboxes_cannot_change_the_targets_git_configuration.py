"""291 US1: checked git links, ephemeral configuration, persistent node commits."""
from __future__ import annotations

import asyncio
import configparser
import os
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

from factory.verify import gates as gates
from factory.verify.toolchain import ToolchainError
from factory.workgraph import adapter as adapter
from factory.workgraph import worktree as worktrees
from tests.test_235_disk_backed_sandbox_temp import disk_state
from tests.test_us3_boundary import (
    _bwrap_available, _context, _stdout_log, _stub_on_path,
    factory_root, per_node_home, STUB_AGENT_PATH, write_control,
)


@pytest.fixture(autouse=True)
def isolated_git(tmp_path, monkeypatch):
    home = tmp_path / "git-home"
    home.mkdir()
    for key in list(os.environ):
        if key.startswith("GIT_CONFIG_"):
            monkeypatch.delenv(key)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


def git(repo, *args, check=True):
    return subprocess.run(["git", "-C", str(repo), *args], check=check,
                          text=True, capture_output=True)


@dataclass
class Repo:
    target: Path
    worktree: Path
    common: Path
    own: Path


@pytest.fixture
def repo(tmp_path):
    target = tmp_path / "target"
    target.mkdir()
    git(target, "init", "-q", "-b", "main")
    for key, value in (("user.name", "Fixture"), ("user.email", "fixture@example.test"),
                       ("maintenance.auto", "false"), ("gc.auto", "0")):
        git(target, "config", key, value)
    (target / "ergane.yaml").write_text("version: 1\nruntime: bwrap\nlanding_branch: main\ngates:\n  test: 'true'\n")
    (target / "conflict").write_text("base\n")
    git(target, "add", ".")
    git(target, "commit", "-qm", "initial")
    root = tmp_path / "rt"
    worktree = root / "worktrees" / "epic" / "node"
    worktree.parent.mkdir(parents=True)
    git(target, "worktree", "add", "-qb", "factory/node", str(worktree))
    common = target / ".git"
    own = Path((worktree / ".git").read_text().strip().removeprefix("gitdir: "))
    return Repo(target, worktree, common, own)


def expected_mounts(r):
    entries = [("--tmp-overlay", r.common), ("--ro-bind", r.common / "packed-refs")]
    entries += [("--bind", r.common / name) for name in ("objects", "refs", "logs")]
    entries += [("--bind", r.own)]
    entries += [("--ro-bind", r.own / name)
                for name in ("commondir", "gitdir", "config.worktree")]
    entries += [("--ro-bind", r.worktree / ".git")]
    return [(flag, str(path), str(path)) for flag, path in entries]


def gate_invocation(r, command="true"):
    return gates.GateInvocation("test", command, r.worktree, 30, gates.scrubbed_env())


def agent_invocation(r, home, **kwargs):
    return adapter.AgentInvocation(
        argv=[str(STUB_AGENT_PATH)], prompt="test", worktree=r.worktree,
        env={"HOME": str(home), "PATH": os.environ["PATH"]}, log=subprocess.DEVNULL,
        standards_path=None, model_alias="test", target_repo=r.target, **kwargs)


@pytest.fixture
def standin(tmp_path, monkeypatch):
    binary = tmp_path / "bwrap-standin"
    binary.touch()
    monkeypatch.setattr(gates, "BWRAP_BACKEND_BINARY", binary)
    monkeypatch.setattr(adapter, "BWRAP_BACKEND_BINARY", binary)
    return binary


def test_exact_git_mounts_and_creation(repo):
    shutil.rmtree(repo.common / "logs")
    assert not (repo.common / "packed-refs").exists()
    assert not (repo.own / "config.worktree").exists()
    common, mounts = gates.node_git_binds(repo.worktree, repo.target)
    assert common == repo.common
    assert mounts == expected_mounts(repo)
    assert (common / "logs").is_dir()
    assert (common / "packed-refs").read_text() == "# pack-refs with: peeled fully-peeled sorted \n"
    assert (repo.own / "config.worktree").read_bytes() == b""
    argv = gates.ordered_binds(mounts)
    assert argv[:4] == ["--overlay-src", str(common), "--tmp-overlay", str(common)]
    ordered = sorted(mounts, key=lambda item: len(Path(item[2]).parts))
    tail = [value for entry in ordered[1:] for value in entry]
    assert argv[4:] == tail  # Equal-depth entries retain caller order.
    assert issubclass(gates.GitLinkError, ToolchainError)


# Each mutation is made only in this test's linked scratch clone.
BAD_LINKS = [
    "outside", "backlink", "commondir-inside", "fake", "other-target", "common-commondir",
    "worktree-config-content", "worktree-config-symlink", "worktree-config-fifo",
    "missing-config", "reftable", "two-lines", "no-prefix", "non-utf8", "nul", "loop",
    "symlink-dotgit", "missing-commondir", "packed-directory", "gitdir-directory",
    "dotgit-directory-file",  # A non-regular .git: the directory case has its own test.
] + [f"symlink:{name}" for name in ("config", "packed-refs", "hooks", "hook", "objects", "refs", "logs", "gitdir", "commondir")]
BAD_LINKS += [f"hardlink:{name}" for name in ("config", "packed-refs", "hook", "gitdir", "commondir", "config.worktree", ".git")]


def mutate_link(r, case, tmp):
    paths = {"gitdir": r.own / "gitdir", "commondir": r.own / "commondir",
             "config.worktree": r.own / "config.worktree", ".git": r.worktree / ".git",
             "hook": r.common / "hooks" / "post-checkout"}
    def path(name):
        return paths.get(name, r.common / name)
    if case.startswith(("symlink:", "hardlink:")):
        kind, name = case.split(":")
        p = path(name)
        if not p.exists():
            p.touch()
        if kind == "hardlink":
            os.link(p, r.common / "objects" / "info" / "keep")
        else:
            backup = (r.common / "objects-backup" if name == "objects"
                      else r.common / "objects" / "backup")
            p.rename(backup)
            p.symlink_to(backup, target_is_directory=backup.is_dir())
    elif case == "outside":
        outside = tmp / "home/.config/ergane/x"
        outside.mkdir(parents=True)
        (r.worktree / ".git").write_text(f"gitdir: {outside}\n")
    elif case == "backlink":
        (r.own / "gitdir").write_text(str(tmp / "another/.git"))
    elif case == "commondir-inside":
        (r.own / "commondir").write_text(str(r.worktree))
    elif case == "fake":
        fake = r.worktree / ".v/.git/worktrees/node"
        fake.mkdir(parents=True)
        (fake / "gitdir").write_text(str(r.worktree / ".git"))
        (fake / "commondir").write_text("../..")
        (r.worktree / ".git").write_text(f"gitdir: {fake}\n")
    elif case == "other-target":
        return tmp / "another-target"
    elif case == "common-commondir":
        (r.common / "commondir").write_text(str(tmp))
    elif case.startswith("worktree-config-"):
        p = r.own / "config.worktree"
        if case.endswith("content"):
            p.write_text("[core]\nfsmonitor = planted\n")
        elif case.endswith("symlink"):
            p.symlink_to(r.common / "config")
        else:
            os.mkfifo(p)
    elif case == "missing-config":
        (r.common / "config").unlink()
    elif case == "reftable":
        (r.common / "reftable").mkdir()
    elif case in ("two-lines", "no-prefix", "non-utf8", "nul", "loop"):
        data = {"two-lines": b"gitdir: x\ngitdir: y", "no-prefix": b"elsewhere",
                "non-utf8": b"\xff", "nul": b"gitdir: \0", "loop": b"gitdir: loop"}[case]
        (r.worktree / ".git").write_bytes(data)
        if case == "loop":
            (r.worktree / "loop").symlink_to("loop")
    elif case == "symlink-dotgit":
        p = r.worktree / ".git"
        p.rename(tmp / "saved-link")
        p.symlink_to(tmp / "saved-link")
    elif case == "missing-commondir":
        (r.own / "commondir").unlink()
    elif case == "packed-directory":
        (r.common / "packed-refs").mkdir()
    elif case == "gitdir-directory":
        (r.own / "gitdir").unlink()
        (r.own / "gitdir").mkdir()
    elif case == "dotgit-directory-file":
        (r.worktree / ".git").unlink()
        os.mkfifo(r.worktree / ".git")
    return r.target


@pytest.mark.parametrize("case", BAD_LINKS)
def test_refuses_bad_links(repo, tmp_path, case):
    target = mutate_link(repo, case, tmp_path)
    with pytest.raises(gates.GitLinkError, match=str(repo.worktree)):
        gates.node_git_binds(repo.worktree, target)


@pytest.mark.parametrize("name", ["gitdir", "commondir", ".git", "config"])
def test_fifo_refusal_cannot_hang(repo, name):
    p = {"gitdir": repo.own / "gitdir", "commondir": repo.own / "commondir",
         ".git": repo.worktree / ".git", "config": repo.common / "config"}[name]
    p.unlink()
    os.mkfifo(p)
    script = """
import sys, time
from pathlib import Path
from factory.verify.gates import GitLinkError, node_git_binds
start = time.monotonic()
try:
    node_git_binds(Path(sys.argv[1]), Path(sys.argv[2]))
except GitLinkError:
    assert time.monotonic() - start < 1
else:
    raise AssertionError('FIFO accepted')
"""
    subprocess.run([sys.executable, "-c", script, str(repo.worktree), str(repo.target)],
                   timeout=10, check=True)


def test_relative_links_and_unchanged_nonlinked_cases(repo, tmp_path):
    (repo.worktree / ".git").write_text(
        "gitdir: " + os.path.relpath(repo.own, repo.worktree) + "\n")
    (repo.own / "gitdir").write_text(os.path.relpath(repo.worktree / ".git", repo.own))
    assert gates.node_git_binds(repo.worktree, repo.target)[0] == repo.common
    assert gates.node_git_binds(repo.target) == (
        repo.common, [("--bind", str(repo.common), str(repo.common))])
    empty = tmp_path / "empty"
    empty.mkdir()
    assert gates.node_git_binds(empty) == (None, [])


def plant(path, target):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    path.symlink_to(target, target_is_directory=target.is_dir())
    return path


def test_sweep_removes_only_links_and_logs_each(repo, tmp_path, caplog):
    target = tmp_path / "untouched"
    target.write_bytes(b"private")
    folder = tmp_path / "outside"
    folder.mkdir()
    inner = folder / "another-link"
    inner.symlink_to(target)
    # Object names differ in every run, so any one of these folders may already be real.
    fan_out = next(path for path in (repo.common / "objects" / f"{n:02x}" for n in range(256))
                   if not path.exists())
    paths = [repo.own / "COMMIT_EDITMSG", repo.own / "logs/HEAD",
             repo.common / "logs/refs/heads/factory/node", fan_out]
    for p in paths:
        plant(p, folder if p == fan_out else target)
    regular = repo.own / "MERGE_MSG"
    regular.write_bytes(b"keep")
    removed = gates.remove_planted_git_links(repo.worktree, repo.target)
    assert set(removed) == set(paths)
    assert all(not p.is_symlink() for p in paths)
    assert target.read_bytes() == b"private"
    assert inner.is_symlink() and regular.read_bytes() == b"keep"
    for p in paths:
        assert str(p) in caplog.text
    # Building argv also sweeps, before any process starts.
    plant(paths[0], target)
    gates.node_git_binds(repo.worktree, repo.target)
    assert not paths[0].is_symlink()
    plant(paths[0], target)
    mutate_link(repo, "backlink", tmp_path)
    assert gates.remove_planted_git_links(repo.worktree, repo.target) == []
    assert paths[0].is_symlink()
    assert "does not link back" in caplog.text


def test_vanishing_link_does_not_stop_the_sweep(repo, tmp_path, monkeypatch):
    target = tmp_path / "target-file"
    target.touch()
    gone = plant(repo.own / "gone", target)
    kept = plant(repo.own / "next", target)
    unlink = os.unlink
    def vanish(name, **kwargs):
        if name == "gone":
            unlink(name, **kwargs)
        return unlink(name, **kwargs)
    monkeypatch.setattr(os, "unlink", vanish)
    removed = gates.remove_planted_git_links(repo.worktree, repo.target)
    assert kept in removed and not gone.is_symlink() and not kept.is_symlink()


def test_link_replaced_by_a_regular_file_is_left_alone(repo, tmp_path, monkeypatch):
    target = tmp_path / "private"
    target.write_bytes(b"private")
    link = plant(repo.own / "listed-link", target)
    listing = gates._listing
    replaced = False

    def replace_after_listing(fd):
        nonlocal replaced
        entries = listing(fd)
        if os.fstat(fd).st_ino == repo.own.stat().st_ino:
            link.unlink()
            link.write_bytes(b"replacement")
            replaced = True
        return entries

    monkeypatch.setattr(gates, "_listing", replace_after_listing)
    removed = gates.remove_planted_git_links(repo.worktree, repo.target)
    assert replaced
    assert link not in removed
    assert link.read_bytes() == b"replacement"
    assert target.read_bytes() == b"private"


@pytest.mark.parametrize("locked", ["logs", "."])
def test_unreadable_folders_cannot_hide_links(repo, tmp_path, locked):
    target = tmp_path / "target-file"
    target.write_bytes(b"private")
    paths = [plant(repo.own / name, target) for name in ("logs/HEAD", "COMMIT_EDITMSG")]
    folder = repo.own / locked
    folder.chmod(0o300)
    try:
        assert set(gates.remove_planted_git_links(repo.worktree, repo.target)) == set(paths)
        assert stat.S_IMODE(folder.stat().st_mode) == 0o700
        assert target.read_bytes() == b"private"
        gates.node_git_binds(repo.worktree, repo.target)
    finally:
        folder.chmod(0o700)


@pytest.mark.parametrize("shape", ["deep", "wide"])
def test_walk_is_iterative_and_uses_bounded_descriptors(repo, tmp_path, shape):
    # Build and remove the long chains through descriptors too, so fixture
    # cleanup is independent of Python's recursion and pathname limits.
    script = """
import io, logging, os, resource, sys
from pathlib import Path
from factory.verify.gates import remove_planted_git_links
wt, target, own = map(Path, sys.argv[1:4])
resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
marker = target.parent / 'untouched'
marker.write_bytes(b'private')
link = own / 'logs/HEAD'
link.unlink(missing_ok=True)
link.symlink_to(marker)
chains = []
log = io.StringIO()
logger = logging.getLogger('factory.verify.gates')
logger.addHandler(logging.StreamHandler(log))
try:
    if sys.argv[4] == 'deep':
        for label, depth in [('deep', 1100), ('long', os.pathconf('/', 'PC_PATH_MAX'))]:
            top = own / label
            top.mkdir()
            fd = os.open(top, os.O_RDONLY | os.O_DIRECTORY)
            for _ in range(depth):
                os.mkdir('d', dir_fd=fd)
                child = os.open('d', os.O_RDONLY | os.O_DIRECTORY, dir_fd=fd)
                os.close(fd)
                fd = child
            os.symlink(marker, 'plant', dir_fd=fd)
            chains.append((top, fd, depth))
    else:
        for n in range(2000):
            (own / f'folder-{n}').mkdir()
    removed = remove_planted_git_links(wt, target)
    assert link in removed and not link.is_symlink()
    for top, fd, depth in chains:
        link_path = Path(str(top) + '/d' * depth + '/plant')
        if top.name == 'long':
            assert len(os.fsencode(link_path)) > os.pathconf('/', 'PC_PATH_MAX')
        assert link_path in removed
        try:
            os.lstat('plant', dir_fd=fd)
        except FileNotFoundError:
            pass
        else:
            raise AssertionError('deep link survived')
        assert 'removed a planted git link: ' + str(link_path) in log.getvalue()
    assert marker.read_bytes() == b'private'
finally:
    for top, fd, depth in chains:
        try:
            os.unlink('plant', dir_fd=fd)
        except FileNotFoundError:
            pass
        for _ in range(depth):
            parent = os.open('..', os.O_RDONLY | os.O_DIRECTORY, dir_fd=fd)
            os.close(fd)
            os.rmdir('d', dir_fd=parent)
            fd = parent
        os.close(fd)
        top.rmdir()
"""
    subprocess.run([sys.executable, "-c", script, str(repo.worktree), str(repo.target),
                    str(repo.own), shape], timeout=30, check=True)


def test_lost_climb_logs_and_still_sweeps_next_root(repo, tmp_path, monkeypatch, caplog):
    heads = repo.common / "refs/heads"
    target = tmp_path / "private"
    target.touch()
    control = plant(repo.common / "logs/control", target)
    listing = gates._listing
    open_fd = os.open
    armed = False
    def lock(fd):
        nonlocal armed
        result = listing(fd)
        if os.fstat(fd).st_ino == heads.stat().st_ino:
            os.fchmod(fd, 0)
            armed = True
        return result
    def denied_climb(name, flags, **kwargs):
        if name == ".." and armed:
            raise PermissionError("injected search-access race")
        return open_fd(name, flags, **kwargs)
    monkeypatch.setattr(gates, "_listing", lock)
    monkeypatch.setattr(os, "open", denied_climb)
    try:
        gates.remove_planted_git_links(repo.worktree, repo.target)
        assert not control.is_symlink()
        assert "lost its place" in caplog.text
    finally:
        heads.chmod(0o700)


@pytest.mark.parametrize("window", ["listing", "lstat-chmod", "chmod-open"])
def test_swapped_directory_is_never_followed(repo, tmp_path, monkeypatch, caplog, window):
    listing = gates._listing
    heads = repo.common / "refs/heads"
    outside = tmp_path / "outside"
    outside.mkdir(mode=0o600)
    sentinel = outside / "keep"
    outside.chmod(0o700)
    sentinel.write_bytes(b"private")
    outside.chmod(0o600)
    original = tmp_path / "original-heads"
    swapped = False
    def swap():
        nonlocal swapped
        if not swapped:
            heads.rename(original)
            heads.symlink_to(outside, target_is_directory=True)
            swapped = True
    def is_heads(name, kwargs):
        return name == "heads" and kwargs.get("dir_fd") is not None
    if window == "listing":
        listing = gates._listing
        def after_listing(fd):
            result = listing(fd)
            if os.fstat(fd).st_ino == (repo.common / "refs").stat().st_ino:
                swap()
            return result
        monkeypatch.setattr(gates, "_listing", after_listing)
    else:
        heads.chmod(0o300)
        if window == "lstat-chmod":
            lstat = os.lstat
            def after_stat(name, **kwargs):
                result = lstat(name, **kwargs)
                if is_heads(name, kwargs):
                    swap()
                return result
            monkeypatch.setattr(os, "lstat", after_stat)
        else:
            chmod = os.chmod
            def after_chmod(name, mode, **kwargs):
                result = chmod(name, mode, **kwargs)
                if is_heads(name, kwargs):
                    swap()
                return result
            monkeypatch.setattr(os, "chmod", after_chmod)
    try:
        gates.remove_planted_git_links(repo.worktree, repo.target)
        assert swapped
        assert stat.S_IMODE(outside.stat().st_mode) == 0o600
        if window == "listing":
            assert not heads.is_symlink()
        else:
            assert "skipped" in caplog.text and "heads" in caplog.text
    finally:
        outside.chmod(0o700)
        if heads.is_dir() and not heads.is_symlink():
            heads.chmod(0o700)
        if original.exists():
            original.chmod(0o700)
    assert sentinel.read_bytes() == b"private"


def test_deep_worktree_reflog_is_clean_before_salvage(repo, tmp_path):
    ref = "refs/worktree/" + "/".join(f"a{n}" for n in range(1, 30)) + "/z"
    git(repo.worktree, "update-ref", ref, "HEAD")
    git(repo.worktree, "symbolic-ref", "HEAD", ref)
    target = tmp_path / "private"
    target.write_bytes(b"private")
    link = plant(repo.own / "logs" / ref, target)
    assert link in gates.remove_planted_git_links(repo.worktree, repo.target)
    worktrees.salvage("epic", "node", termination="completed", attempt=1,
                      factory_root=tmp_path / "rt")
    assert target.read_bytes() == b"private"


def test_both_argv_builders_use_the_shared_mounts(repo, standin, per_node_home):
    expected = expected_mounts(repo)
    for argv in [gates.BwrapGateExecutor()._build_argv(gate_invocation(repo)),
                 adapter.BwrapBackend()._build_argv(agent_invocation(repo, per_node_home))]:
        entries = []
        for n, token in enumerate(argv):
            if token == "--overlay-src":
                assert argv[n + 2] == "--tmp-overlay"
                entries.append(("--tmp-overlay", argv[n + 1], argv[n + 3]))
            elif token in ("--bind", "--ro-bind"):
                entry = (token, argv[n + 1], argv[n + 2])
                if entry in expected:
                    entries.append(entry)
                assert entry != ("--bind", str(repo.common), str(repo.common))
        assert entries == sorted(expected, key=lambda item: len(Path(item[2]).parts))
        assert ["--ro-bind", str(repo.target), str(repo.target)] == argv[
            argv.index(str(repo.target)) - 1:argv.index(str(repo.target)) + 2]


def test_gate_refusal_is_never_started(repo, tmp_path, standin, monkeypatch):
    mutate_link(repo, "backlink", tmp_path)
    def no_fork(*args, **kwargs):
        pytest.fail("refused gate forked")
    monkeypatch.setattr(subprocess, "Popen", no_fork)
    outcome = gates.BwrapGateExecutor().run(gate_invocation(repo))
    assert outcome.never_started
    assert str(repo.worktree) in outcome.output
    assert "does not link back" in outcome.output


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["backlink", "no-target", "other-target"])
async def test_agent_refuses_before_starting(repo, tmp_path, standin, per_node_home,
                                            monkeypatch, case):
    invocation = agent_invocation(repo, per_node_home)
    reason = "does not link back"
    if case == "backlink":
        mutate_link(repo, case, tmp_path)
    elif case == "no-target":
        invocation = replace(invocation, target_repo=None)
        reason = "no declared target"
    else:
        invocation = replace(invocation, target_repo=tmp_path / "other")
        reason = "not the declared target"
    async def no_fork(*args, **kwargs):
        pytest.fail("refused agent forked")
    monkeypatch.setattr(asyncio, "create_subprocess_exec", no_fork)
    with pytest.raises(adapter.AdapterError) as error:
        await adapter.BwrapBackend().launch(invocation)
    assert str(repo.worktree) in str(error.value) and reason in str(error.value)


@pytest.mark.parametrize("command", ["true", "exit 3", "sleep 30"])
def test_gate_post_run_sweep_reaches_a_link_planted_after_argv(
        repo, tmp_path, standin, monkeypatch, command):
    marker = tmp_path / "started"
    target = tmp_path / "private"
    target.write_bytes(b"private")
    link = repo.own / "COMMIT_EDITMSG"
    link.unlink(missing_ok=True)
    popen = subprocess.Popen
    def launch(argv, **kwargs):
        assert not link.exists()
        plant(link, target)
        marker.touch()
        return popen(["bash", "-c", command], **kwargs)
    monkeypatch.setattr(subprocess, "Popen", launch)
    invocation = replace(gate_invocation(repo), timeout_s=0 if command == "sleep 30" else 30)
    outcome = gates.BwrapGateExecutor(grace_s=0.1).run(invocation)
    assert marker.exists() and not outcome.never_started
    assert outcome.timed_out == (command == "sleep 30")
    assert not link.is_symlink() and target.read_bytes() == b"private"


@pytest.mark.asyncio
async def test_host_agent_also_sweeps_after_run(repo, tmp_path, factory_root, per_node_home):
    target = tmp_path / "private"
    target.write_bytes(b"private")
    link = repo.own / "COMMIT_EDITMSG"
    link.unlink(missing_ok=True)
    assert not link.exists()
    write_control(per_node_home,
                  commands=f"ln -s {shlex.quote(str(target))} {shlex.quote(str(link))}\necho planted",
                  exit_code=0)
    result = await adapter.ClaudeCodeAdapter(
        executable=str(STUB_AGENT_PATH), backend=adapter.HostAgentBackend()).run_attempt(
            _context(str(repo.worktree), str(per_node_home), str(repo.target)),
            factory_root=factory_root)
    assert result.termination == "completed"
    assert "planted" in _stdout_log(factory_root)
    assert not link.is_symlink() and target.read_bytes() == b"private"


@pytest.mark.asyncio
@pytest.mark.parametrize("end", [RuntimeError, asyncio.CancelledError])
async def test_attempt_finally_sweeps_on_error_or_cancellation(
        repo, tmp_path, factory_root, per_node_home, monkeypatch, end):
    target = tmp_path / "private"
    target.touch()
    link = repo.own / "COMMIT_EDITMSG"
    link.unlink(missing_ok=True)
    async def interrupted(*args, **kwargs):
        plant(link, target)
        raise end()
    monkeypatch.setattr(adapter.SharedAttemptPolicy, "_run_attempt", interrupted)
    with pytest.raises(end):
        await adapter.ClaudeCodeAdapter().run_attempt(
            _context(str(repo.worktree), str(per_node_home), str(repo.target)),
            factory_root=factory_root)
    assert not link.is_symlink()


def test_seeded_home_quiets_maintenance_beside_salvage_identity(per_node_home):
    adapter._seed_node_home(per_node_home)
    config = configparser.ConfigParser()
    config.read(per_node_home / ".gitconfig")
    assert config["user"]["name"] == worktrees.SALVAGE_AUTHOR_NAME
    assert config["user"]["email"] == worktrees.SALVAGE_AUTHOR_EMAIL
    assert config["maintenance"]["auto"] == "false"
    assert config["gc"]["auto"] == "0"


@pytest.mark.parametrize("policy", [adapter.InvocationOutputPolicy.COMBINED,
                                    adapter.InvocationOutputPolicy.SEPARATE])
def test_invocation_carries_the_declaration(repo, per_node_home, policy):
    context = _context(str(repo.worktree), str(per_node_home), str(repo.target))
    invocation = adapter.SharedAttemptPolicy(adapter.ClaudeCodeAdapter())._invocation(
        context, repo.worktree, repo.target, {}, None, None, None, policy)
    assert invocation.target_repo == repo.target


@pytest.mark.parametrize("capability", ["absent", "no-overlay", "overlay"])
def test_real_sandbox_skip_contract_is_visible_at_collection(tmp_path, capability):
    binary = tmp_path / "bwrap"
    if capability != "absent":
        binary.write_text("#!/bin/sh\nexit " + ("0" if capability == "overlay" else "1") + "\n")
        binary.chmod(0o700)
    # Exercise the collector and result auditor used by hosted CI. Only the
    # capability probe is stood in for; sandbox test bodies are never executed.
    script = """
import sys
from pathlib import Path
import pytest
from factory.workgraph import adapter
from tests import test_us3_boundary as boundary
from scripts.ci_evidence.test_lanes import _item_record, _result_outcomes
adapter.BWRAP_BACKEND_BINARY = boundary.BWRAP_BACKEND_BINARY = Path(sys.argv[1])
expected = {'absent': ['bwrap unavailable'],
            'no-overlay': ['bwrap temporary overlay unavailable'], 'overlay': []}[sys.argv[2]]

class Collection:
    def pytest_collection_finish(self, session):
        records = [_item_record(item) for item in session.items]
        real = [node for node in records if node['nodeid'].rsplit('::', 1)[-1] in {
            'test_real_agent_git_work_lands_and_plants_vanish',
            'test_real_gate_plants_vanish',
            'test_real_refs_survive_maintenance_and_explicit_packing'}]
        assert len(real) == 3
        for node in records:
            assert node['static_skip_reasons'] == (expected if node in real else []), node
        if expected:
            phases = [dict(nodeid=node['nodeid'], phase=phase, outcome=outcome,
                           skip_reason='Skipped: ' + expected[0])
                      for node in real
                      for phase, outcome in [('setup', 'skipped'), ('teardown', 'passed')]]
            reasons = []
            outcomes = _result_outcomes(real, phases, reasons)
            assert not reasons, reasons
            assert set(outcomes.values()) == {'skipped'}

raise SystemExit(pytest.main(['--collect-only', '-q', '-p', 'no:cacheprovider',
                             sys.argv[3]], plugins=[Collection()]))
"""
    result = subprocess.run([sys.executable, "-c", script, str(binary), capability, __file__],
                            env={**os.environ, "TMPDIR": str(tmp_path)},
                            text=True, capture_output=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr


def _overlay_skip_reason():
    """Probe once at collection so hosted evidence records capability skips."""
    if not _bwrap_available():
        return "bwrap unavailable"
    with tempfile.TemporaryDirectory(prefix="291-overlay-probe-") as folder:
        try:
            result = subprocess.run(
                [str(adapter.BWRAP_BACKEND_BINARY), "--ro-bind", "/", "/",
                 "--overlay-src", folder, "--tmp-overlay", folder, "true"],
                capture_output=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            return "bwrap temporary overlay unavailable"
    return "bwrap temporary overlay unavailable" if result.returncode else None


_overlay_reason = _overlay_skip_reason()
_requires_overlay = pytest.mark.skipif(
    _overlay_reason is not None, reason=_overlay_reason or "bwrap temporary overlay unavailable")


def report(label, command):
    return f"if ( {command} ); then echo ok:{label}; else echo failed:{label}; fi"


def plants_script(r):
    q = lambda p: shlex.quote(str(p))
    commands = [report("config", f"git config --file {q(r.common / 'config')} core.fsmonitor planted"),
                report("common-commondir", f"echo nowhere > {q(r.common / 'commondir')}"),
                report("hook", f"mkdir -p {q(r.common / 'hooks')}; echo planted > {q(r.common / 'hooks/post-checkout')}")]
    for name, path in (("dotgit", r.worktree / ".git"), ("commondir", r.own / "commondir"),
                       ("gitdir", r.own / "gitdir")):
        commands.append(report("rewrite-" + name, f"echo planted > {q(path)}"))
    commands.append(f"rm -f {q(r.own / 'COMMIT_EDITMSG')}; ln -s {q(r.common / 'config')} {q(r.own / 'COMMIT_EDITMSG')}")
    return "\n".join(commands)


def link_snapshot(r):
    return {p: p.read_bytes() for p in [r.worktree / ".git", r.own / "commondir", r.own / "gitdir"]}


def assert_plants_confined(r, log, before):
    for name in ("config", "common-commondir", "hook"):
        assert "ok:" + name in log, log
    for name in ("dotgit", "commondir", "gitdir"):
        assert "failed:rewrite-" + name in log, log
    assert git(r.target, "config", "--get", "core.fsmonitor", check=False).returncode != 0
    assert not (r.common / "commondir").exists()
    assert not (r.common / "hooks/post-checkout").exists()
    assert {p: p.read_bytes() for p in before} == before
    assert not (r.own / "COMMIT_EDITMSG").is_symlink()


@_requires_overlay
@pytest.mark.asyncio
async def test_real_agent_git_work_lands_and_plants_vanish(
        repo, factory_root, per_node_home):
    # A branch whose edit conflicts with the node's later edit.
    git(repo.target, "checkout", "-qb", "conflicting")
    (repo.target / "conflict").write_text("other\n")
    git(repo.target, "commit", "-qam", "other side")
    git(repo.target, "checkout", "-q", "main")
    before = link_snapshot(repo)
    operations = [
        ("commit", "echo node > new-file && git add new-file && git commit -qm node"),
        ("amend", "git commit --amend -qm amended"),
        ("branch", "git checkout -qb temporary && git checkout -q factory/node"),
        ("stash", "echo stash >> new-file && git stash push -q && git stash pop -q"),
        ("reset", "git add new-file && git commit -qm before-reset && git reset --soft HEAD~1 && git commit -qm after-reset"),
        ("status", "git status --porcelain"), ("log", "git log -1 --oneline"),
        ("conflict-setup", "echo node > conflict && git commit -qam node-side"),
        ("cherry-pick", "! git cherry-pick conflicting"),
        ("abort", "git cherry-pick --abort"),
        ("abort-finished", "! git rev-parse -q --verify CHERRY_PICK_HEAD"),
    ]
    commands = [report(name, cmd) for name, cmd in operations]
    commands += ["git rev-parse HEAD > last-tip", plants_script(repo)]
    write_control(per_node_home, commands="\n".join(commands), exit_code=0)
    result = await adapter.ClaudeCodeAdapter(executable=str(STUB_AGENT_PATH)).run_attempt(
        _context(str(repo.worktree), str(per_node_home), str(repo.target)),
        factory_root=factory_root)
    assert result.termination == "completed"
    log = _stdout_log(factory_root)
    for name, _ in operations:
        assert "ok:" + name in log, log
    assert git(repo.target, "rev-parse", "factory/node").stdout.strip() == (repo.worktree / "last-tip").read_text().strip()
    assert git(repo.worktree, "rev-parse", "-q", "--verify", "CHERRY_PICK_HEAD", check=False).returncode != 0
    assert_plants_confined(repo, log, before)


@_requires_overlay
def test_real_gate_plants_vanish(repo):
    before = link_snapshot(repo)
    result = gates.BwrapGateExecutor().run(gate_invocation(repo, plants_script(repo)))
    assert not result.never_started and result.exit_code == 0
    assert_plants_confined(repo, result.output, before)


@_requires_overlay
@pytest.mark.asyncio
async def test_real_refs_survive_maintenance_and_explicit_packing(
        repo, tmp_path, factory_root, per_node_home):
    for key, value in (("extensions.worktreeConfig", "true"),
                       ("maintenance.strategy", "geometric"), ("maintenance.auto", "true")):
        git(repo.target, "config", key, value)
    for n in range(30):
        git(repo.target, "branch", f"loose-{n}")
    refs = git(repo.target, "for-each-ref", "--format=%(refname)").stdout.splitlines()
    control = tmp_path / "packing-control"
    shutil.copytree(repo.target, control)
    assert len(list((control / ".git/refs/heads").rglob("loose-*"))) == 30
    git(control, "pack-refs", "--all", "--prune")
    assert not list((control / ".git/refs/heads").rglob("loose-*"))
    own_config = shlex.quote(str(repo.own / "config.worktree"))
    commands = [
        report("commit", "echo changed > new-file && git add new-file && git commit -qm node"),
        "git gc", report("pack", "git pack-refs --all"),
        report("worktree-config", f"echo planted > {own_config}"),
    ]
    write_control(per_node_home, commands="\n".join(commands), exit_code=0)
    await adapter.ClaudeCodeAdapter(executable=str(STUB_AGENT_PATH)).run_attempt(
        _context(str(repo.worktree), str(per_node_home), str(repo.target)),
        factory_root=factory_root)
    log = _stdout_log(factory_root)
    assert "ok:commit" in log and "failed:pack" in log, log
    assert "failed:worktree-config" in log, log
    assert (repo.own / "config.worktree").read_bytes() == b""
    for ref in refs:
        assert git(repo.target, "rev-parse", "--verify", ref, check=False).returncode == 0
