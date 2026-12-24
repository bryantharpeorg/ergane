"""Running the target repo's declared gates, and surviving the ones that misbehave.

Gates are the deterministic half of verification (FR-002): the commands the repo
committed in its `factory.yaml`, run in the node's worktree, in the order the
repo declared them. The happy path is four lines; everything else in this module
is about the three ways a gate refuses to be simple.

**A gate that fails is data.** Non-zero exit, deadline, unusable manifest — each
becomes a `GateResult` the verdict truth table reads. Execution failures do not
raise past the caller, because an exception would cost the attempt its evidence.
An empty gate list is exactly the shape a naive verdict mistakes for "nothing
failed" (SC-002). A broken manifest is one `CONFIG_ERROR` result, never zero
results. A gate that cannot obtain an executable slot instead raises
`GateSlotUnavailable`: queue exhaustion is infrastructure, not a gate verdict.

**A gate that hangs owns children.** `bash -c "make test"` is a process tree, and
killing only its root leaves the grandchildren holding the output pipe: the
runner would still return, thirty seconds later, having waited for a `sleep` it
thought it had killed. So each gate gets its own session (`start_new_session`),
the deadline is enforced against the whole process *group*, and SIGTERM is
followed by SIGKILL once the grace period expires (R3) — a gate that traps TERM
does not get to outlive its timeout.

**A gate that fails still leaves evidence.** Output is drained by a thread rather
than collected at exit, so a killed gate's output is what it printed before it
died — which is where the explanation is. That drain keeps only a bounded window:
the last `OUTPUT_TAIL_LIMIT` bytes, because this text is copied into workflow
state, an escalation message and the evidence store, and one verbose test suite
should not be able to fill all three.

**A gate that writes is measured, not stopped.** The judge's patch is assembled
from the same worktree the gates just ran in, so a gate that writes into it has
edited its own evidence. Every execution is bracketed by a content snapshot
(`factory/verify/worktree_snapshot.py`); a gate that changed tracked content or
added an unignored path is reported `DIRTIED_WORKTREE` with the paths on its
result, and one that wrote only ignored paths is untouched, because a path the
judge never sees is not a path the gate can have moved. The worktree stays bound
writable throughout — this observes, and preventing it would break every gate
that legitimately needs a scratch file.

Execution sits behind the narrow `GateExecutor` seam (R3), so the backend can
change without touching verdict logic — and so tests can assert the timeout the
runner *resolved* without waiting out a ten-minute default to prove it is ten
minutes. A dispatched gate gets `BwrapGateExecutor` or it is refused; the host
executor runs only for a caller that hands it over.
"""

from __future__ import annotations

import fcntl
import json
import logging
import hashlib
import os
import shlex
import signal
import stat
import subprocess
import threading
import time
import dataclasses
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Callable, Mapping, Protocol, Sequence

from factory.registry import resolve_state_home
from factory.sandbox_ports import without_temporal
from factory.sandbox_scratch import ScratchError, ScratchLease, finish_scratch, inspection_source

from factory.verify.evidence_bounds import first_named
from factory.verify.factory_yaml import (
    LEGACY_MANIFEST_NAME,
    MANIFEST_NAME,
    PARSE_CLI_OK,
    PARSE_CLI_REJECTED,
    FactoryConfigError,
    config_error_result,
    load_factory_config,
    resolve_manifest_path,
)
from factory.verify.gate_annotation import annotate_install_advice
from factory.verify.artifact_capture import (
    SourceStatus,
    capture_source,
    observe_source,
)
from factory.verify.models import (
    MAX_ARTIFACT_STORED_BYTES,
    ArtifactDeclaration,
    GateArtifact,
    ArtifactType,
    CacheDeclaration,
    GateResult,
    GateStatus,
    VerificationConfig,
)
from factory.verify.toolchain import (
    DEFAULT_AGENT_RUNNER,
    GIT,
    NODE,
    UV,
    ResolvedTool,
    ToolchainError,
    container_path,
    find_install_root,
    resolve_toolchain,
    system_tree_argv,
)
from factory.verify.worktree_snapshot import (
    TreeSnapshot,
    changes_between,
    snapshot_tree,
)

#: Deadline for a gate the manifest gives no `timeouts` entry. Sourced from
#: `VerificationConfig` rather than restated: that field is the knob an operator
#: edits, and a second literal here would let tuning it silently do nothing.
DEFAULT_GATE_TIMEOUT_S: int = VerificationConfig().gate_timeout_s

#: How many gate subprocesses may run at once across the whole host (007 FR-005).
#:
#: The hazard fan-out introduces: N nodes' gates on one host contend for CPU, so
#: the same suite takes longer purely because neighbours exist, and a fixed
#: wall-clock timeout converts that stretch into a spurious FAIL — a verdict
#: that is not a fact about the node's code. Bounding gate concurrency *below*
#: node concurrency fixes the property rather than tolerating it: a node's
#: agent runs in parallel while its gates take a turn, and a gate's wall-clock
#: measures its own work, never the queue it waited in. The default of one is
#: the strongest form — gates serialize across the host — and is below any
#: `max_concurrent_nodes` above one. Two things hold it. A semaphore covers the
#: threads of one process, where every gate already runs (`asyncio.to_thread`).
#: File locks cover the host, because a rolling deploy keeps a draining worker
#: beside the current one (082): see `share_gate_slots_across_workers`.
DEFAULT_GATE_CONCURRENCY: int = 1

#: Seconds between tries at a slot another process holds. `flock` has no timed
#: wait, and a blocking one could be neither cancelled nor given a deadline.
_HOST_SLOT_RETRY_S = 1.0

#: How much of a gate's combined output is kept as evidence (R3).
OUTPUT_TAIL_LIMIT = 32 * 1024

#: Environment variable names a gate subprocess may inherit — an allowlist, not
#: a denylist, because a denylist protects the credentials we thought of and
#: leaks the ones invented next quarter (constitution V, R3). Anything a gate
#: genuinely needs belongs in the repo's own command, where it is reviewable.
SCRUBBED_ENV_ALLOWLIST: tuple[str, ...] = (
    "PATH",
    "HOME",
    "TMPDIR",
    "LANG",
    "LC_ALL",
    "LC_CTYPE",
    "TZ",
    "TERM",
    "USER",
    "LOGNAME",
    "SHELL",
    # Host capacity is a fact the repo's own command cannot know (D-070).
    # execution_profiles.profile refuses names outside its reviewed closed set;
    # this host declaration carries no credential.
    "ERGANE_LOCAL_PROFILE",
)

#: Used when the parent has no usable `PATH`. Without one, every gate fails with
#: "bash: command not found" — a config error wearing a gate failure's clothes.
FALLBACK_PATH = "/usr/local/bin:/usr/bin:/bin"

#: Seconds between SIGTERM and SIGKILL. Long enough for a test runner to flush
#: its report, short enough that a process ignoring TERM does not become the
#: verification's deadline.
DEFAULT_KILL_GRACE_S = 10.0

logger = logging.getLogger(__name__)

#: Absolute path the bwrap backend is pinned to. The pin is required because
#: AppArmor attaches a profile by executable path on exec, so a copied or vendored
#: binary does not carry the host's grant and fails with EPERM. The grant comes
#: from the profile this repository ships at container/ergane-bwrap.apparmor,
#: which no OS package installs; loading it is the operator's deliberate act.
BWRAP_BACKEND_BINARY = Path("/usr/bin/bwrap")


#: The directory under a runtime root that holds one home per node.
NODE_HOMES_DIRNAME = "homes"


def ordered_binds(binds: Sequence[tuple[str, str, str]]) -> list[str]:
    """Flatten filesystem binds into argv, shallowest path first.

    bwrap applies mounts in argv order, so a bind whose destination *contains*
    an earlier one silently replaces it. Every path in this factory has that
    shape: a node worktree lives at
    ``<target_repo>/.factory/worktrees/<epic>/<node>``, inside both the runtime
    root and the target repository, so emitting the worktree writable and the
    repository read-only afterwards made the worktree read-only.

    That is not hypothetical — it shipped. `011-agent-sandbox/US5` put gates
    behind the boundary and the first real epic to run under it
    (`033-ergane-install/us2`, 2026-08-15) failed its gate with
    ``failed to remove directory .venv/bin: Read-only file system``, because
    ``--ro-bind <target_repo>`` was emitted after ``--bind <worktree>``.

    Sorting by depth makes the most specific bind win regardless of the order
    callers happen to list them in, which is the property the mount set needs
    and the one an ad-hoc "is this the immediate parent?" guard cannot provide.
    Ties keep the caller's order, so two binds at the same depth stay as
    written. A temporary overlay is emitted as ``--overlay-src <source>
    --tmp-overlay <destination>`` at its destination's depth, before the
    deeper writable stores and read-only link files it contains (291 US1). A
    ``--tmpfs`` entry has no source, and hides the directory it covers.
    """
    ordered = sorted(binds, key=lambda bind: len(Path(bind[2]).parts))
    argv: list[str] = []
    for flag, source, dest in ordered:
        if flag == "--tmp-overlay":
            argv.extend(["--overlay-src", source, flag, dest])
        elif flag == "--tmpfs":
            argv.extend([flag, dest])
        else:
            argv.extend([flag, source, dest])
    return argv


def node_home_masks(
    trees: Sequence[Path], *, runtime_root: Path | None = None
) -> list[tuple[str, str, str]]:
    """An empty mount over each set of node homes that these exposed trees show.

    A node's home can hold a copied login, and a sandbox that binds a tree for
    another reason shows every home inside it. The runtime root is one such tree,
    and so is a target clone that the factory once ran from. Only a directory
    that is there is masked: bwrap cannot create a mount point in a read-only
    tree. For the same reason a mask goes on the real directory and never on a link
    to it: bwrap cannot reach a mount point through an absolute link. Pair this with
    `sealed`, after every other mount.
    """
    from factory.workgraph.worktree import DEFAULT_RUNTIME_ROOT, LEGACY_FACTORY_ROOT

    roots = [(runtime_root, runtime_root)] if runtime_root is not None else []
    for tree in trees:
        roots += [(tree, tree / name) for name in (DEFAULT_RUNTIME_ROOT, LEGACY_FACTORY_ROOT)]
    masks: list[tuple[str, str, str]] = []
    for tree, root in roots:
        homes, shown = (root / NODE_HOMES_DIRNAME).resolve(), tree.resolve()
        # A link out of the tree dangles in the sandbox. Nothing is shown through
        # it, and there is no place to mount.
        if not homes.is_dir() or not homes.is_relative_to(shown):
            continue
        mask = ("--tmpfs", "", str(tree / homes.relative_to(shown)))
        if mask not in masks:
            masks.append(mask)
    return masks


def sealed(masks: Sequence[tuple[str, str, str]]) -> list[str]:
    """Make each empty directory mount read-only, once everything inside it is mounted.

    Last, because bwrap creates the mount points inside a mask itself: the node's
    own home, and an interpreter that uv installed there. Left writable, a mask
    would accept a write and lose it, which reads to an agent as success.
    """
    return [
        token
        for flag, _, dest in masks if flag == "--tmpfs"
        for token in ("--remount-ro", dest)
    ]


def _is_python_tree(root: Path, binary: Path) -> bool:
    """Whether `binary` is the interpreter of a Python installation at `root`.

    By the landmark the interpreter itself looks for: the standard library's
    `os.py`. A virtualenv with a copied interpreter has none, and is mounted with
    the worktree it is in.
    """
    return (
        binary.parent.name == "bin"
        and binary.name.startswith(("python", "pypy"))
        and any(root.glob("lib*/py*/os.py"))
    )


def _holds_a_home(root: Path, worktree: Path) -> bool:
    """Whether a mount of `root` would show the operator's home or a node's.

    A whole one, or the operator's `~/.local`, which has the shape of an
    installation and keeps keyrings and this factory's own state. An interpreter
    may well be installed deeper inside a home, under the operator's version
    manager or under the node's own `uv`.
    """
    operator = Path.home().resolve()
    homes = worktree.resolve().parent.parent.parent / NODE_HOMES_DIRNAME
    return (
        any(kept.is_relative_to(root) for kept in (operator / ".local", homes))
        or root.parent == homes
        or root.parent.parent == homes
    )


class GitLinkError(ToolchainError):
    """A node's git link failed validation before its sandbox started (291 US1)."""


def _checked_git_link(
    worktree: Path, target_repo: Path | None = None,
) -> tuple[Path, Path] | None:
    """Check all three link files and the real paths the sandbox will expose.

    Examine files before reading them: a FIFO must be refused, never opened.
    Both mounting and cleanup use this check, so cleanup cannot reach paths a
    sandbox would refuse. Directory and absent .git cases keep their old binds.
    """
    examining = worktree / ".git"

    def refuse(reason: str) -> None:
        raise GitLinkError(f"{worktree}: {reason}")

    def metadata(path: Path) -> os.stat_result | None:
        nonlocal examining
        examining = path
        try:
            return os.lstat(path)
        except FileNotFoundError:
            return None

    def regular_text(path: Path) -> str:
        info = metadata(path)
        if info is None or not stat.S_ISREG(info.st_mode):
            refuse(f"{path} is missing or not a regular file")
        return path.read_text(encoding="utf-8").strip()

    def resolved(path: Path) -> Path:
        nonlocal examining
        examining = path
        return path.resolve()

    try:
        git_file = worktree / ".git"
        info = metadata(git_file)
        if info is not None and stat.S_ISLNK(info.st_mode):
            refuse("its .git is a symbolic link")
        if info is None or stat.S_ISDIR(info.st_mode):
            return None
        text = regular_text(git_file)
        if len(text.splitlines()) != 1 or not text.startswith("gitdir: "):
            refuse("its .git file is not one gitdir line")
        own = resolved(worktree / text[len("gitdir: "):])
        common = own.parent.parent
        own_info = metadata(own)
        if (own.parent.name != "worktrees" or common.name != ".git"
                or own_info is None or not stat.S_ISDIR(own_info.st_mode)):
            refuse(f"its .git file names {own}, which is not a .git/worktrees/<name> directory")

        back = regular_text(own / "gitdir")
        if resolved(own / back) != resolved(git_file):
            refuse(f"{own}/gitdir does not link back to it")
        shared = regular_text(own / "commondir")
        if resolved(own / shared) != common:
            refuse(f"{own}/commondir does not name {common}")
        if target_repo is not None and common != resolved(Path(target_repo) / ".git"):
            refuse(f"its .git links into {common}, not the declared target {target_repo}")

        if metadata(common / "commondir") is not None:
            refuse(f"{common} holds a commondir file")
        if metadata(common / "reftable") is not None:
            refuse(f"{common} keeps its refs in reftable format")
        config = metadata(common / "config")
        if config is None or not stat.S_ISREG(config.st_mode):
            refuse(f"{common}/config is missing or not a regular file")

        paths = [common / name for name in
                 ("config", "packed-refs", "hooks", "objects", "refs", "logs")]
        hooks = metadata(common / "hooks")
        if hooks is not None:
            if stat.S_ISLNK(hooks.st_mode):
                refuse(f"{common}/hooks is a symbolic link")
            examining = common / "hooks"
            paths.extend((common / "hooks").iterdir())
        paths.extend(own / name for name in ("commondir", "gitdir", "config.worktree"))
        for path in paths:
            entry = metadata(path)
            if entry is not None and stat.S_ISLNK(entry.st_mode):
                refuse(f"{path} is a symbolic link")

        files = [common / "config", common / "packed-refs", own / "commondir",
                 own / "gitdir", own / "config.worktree", git_file]
        files.extend(path for path in paths if path.parent == common / "hooks")
        for path in files:
            entry = metadata(path)
            if entry is not None and stat.S_ISREG(entry.st_mode) and entry.st_nlink != 1:
                refuse(f"{path} has another name")
        for path in (own / "config.worktree", common / "packed-refs"):
            entry = metadata(path)
            if entry is not None:
                if path.name == "config.worktree":
                    if not stat.S_ISREG(entry.st_mode) or entry.st_size != 0:
                        refuse(f"{path} is not an empty regular file")
                elif not stat.S_ISREG(entry.st_mode):
                    refuse(f"{path} is not a regular file")
        return common, own
    except GitLinkError:
        raise
    except (OSError, UnicodeError, ValueError, RuntimeError) as error:
        raise GitLinkError(f"{worktree}: cannot examine {examining}: {error}") from error


def node_git_binds(
    worktree: Path, target_repo: Path | None = None,
) -> tuple[Path | None, list[tuple[str, str, str]]]:
    """Return the target git directory and the mounts both sandboxes use.

    A checked linked worktree gets a temporary overlay for configuration and
    hooks, with real objects, refs, logs and its own metadata writable so its
    commits land. Link files, empty config.worktree and packed-refs are read-only:
    packing refs into a disposable layer could otherwise delete the real refs.
    """
    link = _checked_git_link(worktree, target_repo)
    if link is None:
        git_file = worktree / ".git"
        if git_file.is_dir():
            common = git_file.resolve()
            return common, [("--bind", str(common), str(common))]
        return None, []
    common, own = link
    try:
        (common / "logs").mkdir(exist_ok=True)
        for path, content in (
            (common / "packed-refs", "# pack-refs with: peeled fully-peeled sorted \n"),
            (own / "config.worktree", ""),
        ):
            try:
                with path.open("x", encoding="utf-8") as stream:
                    stream.write(content)
            except FileExistsError:
                pass
        remove_planted_git_links(worktree, target_repo)
    except Exception as error:
        raise GitLinkError(f"{worktree}: cannot prepare git mounts: {error}") from error
    entries = [
        ("--tmp-overlay", common),
        ("--ro-bind", common / "packed-refs"),
        *(("--bind", common / name) for name in ("objects", "refs", "logs")),
        ("--bind", own),
        *(("--ro-bind", own / name) for name in ("commondir", "gitdir", "config.worktree")),
        ("--ro-bind", worktree / ".git"),
    ]
    return common, [(flag, str(path), str(path)) for flag, path in entries]


def _listing(fd: int) -> Iterator[tuple[str, bool, bool]]:
    with os.scandir(fd) as entries:
        return iter([(e.name, e.is_symlink(), e.is_dir(follow_symlinks=False))
                     for e in entries])


def _record_removal(removed: list[Path], path: str, name: str) -> None:
    removed.append(Path(path, name))
    logger.warning("removed a planted git link: %s/%s", path, name)


def _sweep(folder: Path, removed: list[Path]) -> None:
    """Walk without recursion or a descriptor per depth, never following links.

    Reach children only from the held parent, restore owner access, and climb
    through the child descriptor with an identity check. Concurrent git may
    remove temporary names; a sibling may move or chmod a shared folder. Neither
    makes a path outside these stores safe to open, chmod or unlink. Display
    paths never limit the walk: descriptors reach even beyond PATH_MAX.
    """
    try:
        top = os.open(folder, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError as error:
        logger.warning("planted-link sweep skipped %s: %s", folder, error)
        return
    fd = -1
    try:
        mode = os.fstat(top).st_mode
        if mode & 0o700 != 0o700:
            os.chmod(f"/proc/self/fd/{top}", stat.S_IMODE(mode) | 0o700)
        fd = os.open(".", os.O_RDONLY | os.O_DIRECTORY, dir_fd=top)
        here = os.fstat(fd)
        levels = [((here.st_dev, here.st_ino), str(folder), _listing(fd))]
    except OSError as error:
        logger.warning("planted-link sweep skipped %s: %s", folder, error)
        if fd >= 0:
            os.close(fd)
        return
    finally:
        os.close(top)
    try:
        while levels:
            _, path, names = levels[-1]
            entry = next(names, None)
            if entry is None:
                levels.pop()
                if not levels:
                    break
                try:
                    parent = os.open("..", os.O_RDONLY | os.O_DIRECTORY, dir_fd=fd)
                    os.close(fd)
                    fd = parent
                    back = os.fstat(fd)
                except OSError as error:
                    logger.warning("planted-link sweep lost its place under %s: %s", folder, error)
                    return
                if (back.st_dev, back.st_ino) != levels[-1][0]:
                    logger.warning("planted-link sweep lost its place under %s", folder)
                    return
                continue
            name, is_link, is_dir = entry
            try:
                if is_link:
                    # A sibling may have replaced the listed link with a file.
                    if stat.S_ISLNK(os.lstat(name, dir_fd=fd).st_mode):
                        os.unlink(name, dir_fd=fd)
                        _record_removal(removed, path, name)
                    continue
                if not is_dir:
                    continue
                child_path = f"{path}/{name}"
                child_mode = os.lstat(name, dir_fd=fd).st_mode
                if stat.S_ISLNK(child_mode):
                    os.unlink(name, dir_fd=fd)
                    _record_removal(removed, path, name)
                    continue
                if not stat.S_ISDIR(child_mode):
                    continue
                if child_mode & 0o700 != 0o700:
                    os.chmod(name, stat.S_IMODE(child_mode) | 0o700,
                             dir_fd=fd, follow_symlinks=False)
                child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                                dir_fd=fd)
                try:
                    there = os.fstat(child)
                    listing = _listing(child)
                except OSError:
                    os.close(child)
                    raise
                os.close(fd)
                fd = child
                levels.append(((there.st_dev, there.st_ino), child_path, listing))
            except FileNotFoundError:
                continue
            except Exception as error:
                logger.warning("planted-link sweep skipped %s/%s: %s", path, name, error)
    finally:
        os.close(fd)


def remove_planted_git_links(
    worktree: Path, target_repo: Path | None = None,
) -> list[Path]:
    """Remove and log links left where git writes in place (291 US1).

    Git itself makes no symbolic links in these paths. Leave regular files and
    link targets alone; restore only owner access on real folders. Refuse to
    sweep a worktree whose three link files no longer check out.
    """
    try:
        link = _checked_git_link(worktree, target_repo)
    except GitLinkError as error:
        logger.warning("planted-link sweep refused: %s", error)
        return []
    if link is None:
        return []
    common, own = link
    removed: list[Path] = []
    for folder in (own, common / "refs", common / "logs", common / "objects"):
        _sweep(folder, removed)
    return removed


_READ_CHUNK = 64 * 1024

#: The drain trims back to the tail once it holds this multiple of the limit —
#: bounded memory without a slice on every chunk.
_TRIM_FACTOR = 4

#: How long to wait for the drain thread after the gate's group is gone. It ends
#: at EOF, which the SIGKILL guarantees; the bound is only so a process that
#: escaped its group cannot hang the verification.
_DRAIN_JOIN_S = 5.0


# Candidate parser protocol --------------------------------------------------


@dataclass(frozen=True)
class CandidateOutcome:
    """Raw result from a candidate parser subprocess.

    `refusal` says why none was started, and is empty when one was.
    """

    exit_code: int | None
    stdout: str
    stderr: str
    timed_out: bool = False
    refusal: str = ""


@dataclass(frozen=True)
class _AcceptedConfig:
    """A candidate acceptance: the subset of the protocol the runner consumes.

    "The subset the runner consumes" is the whole hazard: a field the manifest
    parser reads and the parser CLI emits still arrives here as nothing unless
    it is named. `writes` is carried for that reason (084 FR-012) — the runner
    this shape feeds is the one a worktree carrying its own parser selects,
    which is every Ergane node, so a declaration that stopped at
    `FactoryConfig` would be parsed, stored, emitted and never read.
    """

    kind: str = "accepted"
    gates: dict[str, str] | None = None
    timeouts: dict[str, int] | None = None
    writes: dict[str, bool] | None = None
    artifacts: tuple[ArtifactDeclaration, ...] | None = None


@dataclass(frozen=True)
class _RejectedConfig:
    """A candidate rejection: the worker uses this message as the CONFIG_ERROR."""

    kind: str = "rejected"
    message: str = ""


@dataclass(frozen=True)
class _CannotRun:
    """A candidate that could not run: reason is appended to fallback tail."""

    kind: str = "cannot-run"
    reason: str = ""


class CandidateRunner(Protocol):
    """A callable seam for candidate parser subprocesses.

    Tests pass a plain callable `(worktree, manifest) -> CandidateOutcome`;
    the real implementation is an object with a `run` method. Both shapes
    are accepted so the public API matches the existing `executor` keyword.
    """

    def __call__(self, worktree: Path, manifest: Path) -> CandidateOutcome: ...


_CandidateResult = _AcceptedConfig | _RejectedConfig | _CannotRun


# Invocation seam ------------------------------------------------------------


@dataclass(frozen=True)
class GateInvocation:
    """Everything decided before a gate runs — the resolved plan for one gate.

    Timeout resolution (declared, overridden, defaulted), the worktree to run
    in, and the scrubbed environment are all settled here, so an executor has no
    policy left to get wrong and a test can assert the policy without running a
    process.
    """

    name: str
    command: str
    cwd: Path
    timeout_s: int
    env: dict[str, str]


@dataclass(frozen=True)
class ExecutionOutcome:
    """What an executor observed: still raw, not yet a verdict.

    `exit_code` is None exactly when there was no exit status to read, which is
    the timeout case; `timed_out` says so explicitly rather than leaving the
    mapping to infer it, because a gate killed by an unrelated signal reports a
    negative code and is an ordinary failure, not a deadline.

    `never_started` says the same for a boundary that refused before forking
    (142 FR-001), for the same reason: a command that ran can exit 127 too, so
    the refusal is a field of its own and never an inference from the code.
    """

    exit_code: int | None
    output: str
    duration_s: float
    timed_out: bool
    scratch_diagnostic: str = ""
    #: True exactly when the command never started. The default means it started.
    never_started: bool = False


class GateExecutor(Protocol):
    """The one thing a gate backend does (R3): run an invocation, report back."""

    def run(self, invocation: GateInvocation) -> ExecutionOutcome: ...


# Gate concurrency (007 FR-005) ------------------------------------------------


class GateWaitCancelled(RuntimeError):
    """The activity stopped while its worker thread was waiting for a slot."""


class GateSlotUnavailable(RuntimeError):
    """No slot was available in time to finish this gate inside its activity."""

    def __init__(self, gate: str, waited_s: float, ahead: int) -> None:
        self.gate = gate
        self.waited_s = waited_s
        self.ahead = ahead
        super().__init__(
            f"Gate {gate!r} never ran: waited {waited_s / 60:.2f} minutes "
            f"({waited_s:.2f} seconds) for a slot with {ahead} gate(s) ahead; "
            "its deadline plus grace cannot fit the activity window."
        )


@dataclass(frozen=True)
class SlotWait:
    """Optional activity liveness policy; start_by is an absolute wall clock."""

    on_wait: Callable[[str, float, int], None]
    cancelled: threading.Event
    poll_s: float = 30.0
    start_by: float | None = None

    def __post_init__(self) -> None:
        if self.poll_s <= 0:
            raise ValueError("slot wait poll_s must be positive")


def _gate_slot_wait(
    wait: SlotWait | None,
    timeout_s: int,
    activity_deadline: float | None,
    activity_grace_s: float,
) -> SlotWait | None:
    if wait is None or activity_deadline is None:
        return wait
    start_by = activity_deadline - timeout_s - activity_grace_s
    if wait.start_by is not None:
        start_by = min(start_by, wait.start_by)
    return dataclasses.replace(wait, start_by=start_by)


def _try_lock(path: Path) -> int | None:
    """An open handle holding `path`'s lock, or None when somebody else holds it."""
    handle = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(handle)
        return None
    except BaseException:
        os.close(handle)
        raise
    return handle


class GateConcurrencyLimiter:
    """A bound on how many gates run at once (007 FR-005).

    `run_gates` calls live in worker threads (`asyncio.to_thread` in the
    activity), so a `threading.Semaphore` is the one limiter every gate crosses
    regardless of which node dispatched it. A gate acquires a slot before its
    process starts and releases it when the process is done; the wall-clock
    bound is enforced inside that window, so a gate that waits for its turn
    measures only its own work, never the queue. That is what makes the verdict
    load-*independent* rather than load-*tolerant*.

    `acquire()` returns how many *other* gates were in flight when this one got
    its slot — the contention marker recorded on the `GateResult`, so a slow
    verdict is auditable afterwards. Zero means the gate had the budget to
    itself.

    That much is one process's. After `use_host_slots`, a gate also holds one of
    `bound` lock files in a directory every worker on the host shares, so the
    bound is theirs together. The locks are `flock`s: the kernel drops one when
    its holder exits, however it exits, so no stale file ever has to be removed.

    Workers take turns through one more file, `gate-next.lock`. Whoever holds it
    is next, and nobody takes a slot without holding it first. Without it, a
    worker with a queue would hand its slot from one of its own gates to the next
    in microseconds, and another worker, which can only look once a second, would
    get in when that queue was empty and not before.
    """

    def __init__(self, bound: int = DEFAULT_GATE_CONCURRENCY) -> None:
        if bound < 1:
            raise ValueError(
                f"gate concurrency bound must be >= 1, not {bound}"
            )
        self._bound = bound
        self._slots = threading.BoundedSemaphore(bound)
        self._in_flight = 0
        self._lock = threading.Lock()
        self._waiters: list[object] = []
        self._host_slots: Path | None = None
        self._host_locks: list[int] = []

    @property
    def bound(self) -> int:
        return self._bound

    def use_host_slots(self, directory: Path) -> None:
        """Share this bound with every process that names the same directory."""
        self._host_slots = directory

    @contextmanager
    def _host_turn(self) -> Iterator[Callable[[], bool]]:
        """Yield a try at one of the host's slots; False means wait and try again.

        The place next in line is kept between tries and given up on the way out,
        whether the slot was won or the wait was abandoned.
        """
        directory = self._host_slots
        place: int | None = None

        def take() -> bool:
            nonlocal place
            if directory is None:
                return True
            directory.mkdir(parents=True, exist_ok=True)
            if place is None:
                place = _try_lock(directory / "gate-next.lock")
                if place is None:
                    return False
            for number in range(self._bound):
                handle = _try_lock(directory / f"gate-slot-{number}.lock")
                if handle is not None:
                    with self._lock:
                        self._host_locks.append(handle)
                    return True
            return False

        try:
            yield take
        finally:
            if place is not None:
                os.close(place)

    def _drop_host_slot(self) -> None:
        with self._lock:
            handle = self._host_locks.pop() if self._host_locks else None
        if handle is not None:
            os.close(handle)

    def acquire(self, gate: str = "", *, wait: SlotWait | None = None) -> int:
        """Take a slot; return the count of *other* gates now in flight."""
        if wait is None:
            self._slots.acquire()
            try:
                with self._host_turn() as take:
                    while not take():
                        time.sleep(_HOST_SLOT_RETRY_S)
            except BaseException:
                self._slots.release()
                raise
            with self._lock:
                peers = self._in_flight
                self._in_flight += 1
            return peers

        started = time.monotonic()
        waiter = object()
        #: Gates known to be ahead in another process. One is all a refused lock
        #: shows: its holder has a gate running or next, and its queue is its own.
        elsewhere = 0
        with self._lock:
            self._waiters.append(waiter)

        def ahead() -> int:
            with self._lock:
                here = self._in_flight + self._waiters.index(waiter)
            return here + elsewhere

        def check() -> None:
            if wait.cancelled.is_set():
                raise GateWaitCancelled(f"Gate {gate!r} cancelled while waiting for a slot")
            if wait.start_by is not None and time.time() >= wait.start_by:
                raise GateSlotUnavailable(gate, time.monotonic() - started, ahead())

        try:
            while True:
                check()
                timeout = wait.poll_s
                if wait.start_by is not None:
                    timeout = min(timeout, max(0.0, wait.start_by - time.time()))
                if self._slots.acquire(timeout=timeout):
                    try:
                        # Cancellation/deadline may coincide with winning the slot.
                        check()
                        beat = time.monotonic() + wait.poll_s
                        with self._host_turn() as take:
                            while not take():
                                elsewhere = 1
                                wait.cancelled.wait(min(_HOST_SLOT_RETRY_S, wait.poll_s))
                                check()
                                if time.monotonic() >= beat:
                                    wait.on_wait(gate, time.monotonic() - started, ahead())
                                    beat = time.monotonic() + wait.poll_s
                    except BaseException:
                        self._slots.release()
                        raise
                    with self._lock:
                        peers = self._in_flight
                        self._in_flight += 1
                    return peers
                check()
                wait.on_wait(gate, time.monotonic() - started, ahead())
        finally:
            with self._lock:
                self._waiters.remove(waiter)

    def release(self) -> None:
        with self._lock:
            self._in_flight = max(0, self._in_flight - 1)
        self._drop_host_slot()
        self._slots.release()


#: The limiter `run_gates` uses when a caller does not supply one. Module-level
#: so two `run_gates` calls in two worker threads — the shape fan-out produces
#: — share the same bound rather than each racing unbounded.
_default_limiter = GateConcurrencyLimiter(DEFAULT_GATE_CONCURRENCY)


def share_gate_slots_across_workers() -> None:
    """Hold this process's gates to one bound with every other worker's.

    A worker calls this as it starts, and nothing else does. In particular it is
    not done at import: a gate that runs this repository's own tests would then
    wait for the slot of the very gate it is part of.
    """
    _default_limiter.use_host_slots(resolve_state_home() / "ergane" / "gate-slots")


# Environment ----------------------------------------------------------------


def scrubbed_env(source: Mapping[str, str] | None = None) -> dict[str, str]:
    """The environment a gate is allowed to see, drawn from `source` (default: this process').

    Names outside `SCRUBBED_ENV_ALLOWLIST` are dropped, so `LITELLM_MASTER_KEY`
    and `TELEGRAM_BOT_TOKEN` never reach a repo-declared command — nor does the
    next credential the worker host acquires, which is the whole reason this is
    an allowlist. Variables exported empty are treated as absent so `PATH=` gets
    the fallback rather than breaking every gate.
    """
    environ = os.environ if source is None else source
    env = {name: environ[name] for name in SCRUBBED_ENV_ALLOWLIST if environ.get(name)}
    env.setdefault("PATH", FALLBACK_PATH)
    return env


# Output tails ---------------------------------------------------------------


def tail_output(text: str, limit: int = OUTPUT_TAIL_LIMIT) -> str:
    """The last `limit` bytes of `text`, verbatim and still decodable.

    A suffix, with nothing inserted: this text is quoted into retry prompts
    (FR-006, SC-004), so a truncation marker here would put the factory's own
    voice inside what is supposed to be the tool's output. Marking truncation is
    judge-input assembly's job (R6), where the model has to be told not to read
    a cut as missing implementation.

    The cap is bytes because that is what the store and the message budgets are
    denominated in, but the cut lands on a character boundary — a tail sliced
    mid-character would not decode.
    """
    encoded = text.encode("utf-8")
    if len(encoded) <= limit:
        return text
    return _tail_bytes(encoded, limit).decode("utf-8")


def _tail_bytes(data: bytes, limit: int) -> bytes:
    if len(data) <= limit:
        return data
    window = data[-limit:]
    # Continuation bytes (0b10xxxxxx) at the front are the second half of a
    # character the cut went through; dropping them is what keeps the rest valid.
    start = 0
    while start < len(window) and window[start] & 0xC0 == 0x80:
        start += 1
    return window[start:]


class _TailBuffer:
    """A stream's last `limit` bytes, accumulated from another thread.

    Bounded on purpose: a gate is free to print gigabytes, and holding them to
    keep 32 KiB would make an over-chatty test suite an out-of-memory failure.
    """

    def __init__(self, limit: int = OUTPUT_TAIL_LIMIT) -> None:
        self._limit = limit
        self._lock = threading.Lock()
        self._data = bytearray()

    def feed(self, chunk: bytes) -> None:
        with self._lock:
            self._data += chunk
            if len(self._data) > self._limit * _TRIM_FACTOR:
                del self._data[: -self._limit]

    def text(self) -> str:
        with self._lock:
            data = _tail_bytes(bytes(self._data), self._limit)
        # `replace` rather than `strict`: a gate killed mid-write leaves a partial
        # character, and losing the whole tail to one broken byte would lose the
        # failure's explanation with it.
        return data.decode("utf-8", errors="replace")


# Subprocess executor --------------------------------------------------------


class SubprocessGateExecutor:
    """Runs a gate as `bash -c <command>` in the worktree, on the worker host.

    `bash -c` rather than an argv split because repo gate commands legitimately
    use shell features (`&&`, globs, variables) and `factory.yaml` is
    operator-committed config at the same trust level as CI config (R3). It
    contains nothing: the command runs with the caller's own access to the host.
    `_resolve_gate_executor` never picks it.
    """

    def __init__(self, *, grace_s: float = DEFAULT_KILL_GRACE_S) -> None:
        self.grace_s = grace_s

    def run(self, invocation: GateInvocation) -> ExecutionOutcome:
        started = time.monotonic()
        process = subprocess.Popen(
            ["bash", "-c", invocation.command],
            cwd=str(invocation.cwd),
            env=dict(invocation.env),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            # Its own session, so the deadline can be enforced against the whole
            # process tree instead of just the shell at its root.
            start_new_session=True,
        )

        buffer = _TailBuffer()
        drain = threading.Thread(
            target=_drain,
            args=(process.stdout, buffer),
            name=f"gate-{invocation.name}-output",
            daemon=True,
        )
        drain.start()

        timed_out = False
        try:
            process.wait(timeout=invocation.timeout_s)
        except subprocess.TimeoutExpired:
            timed_out = True
            self._reclaim(process)

        drain.join(timeout=_DRAIN_JOIN_S)
        duration_s = time.monotonic() - started

        return ExecutionOutcome(
            exit_code=None if timed_out else process.returncode,
            output=buffer.text(),
            duration_s=duration_s,
            timed_out=timed_out,
        )

    def _reclaim(self, process: subprocess.Popen[bytes]) -> None:
        """SIGTERM the gate's process group, then SIGKILL what survives (R3)."""
        _signal_group(process, signal.SIGTERM)
        try:
            process.wait(timeout=self.grace_s)
        except subprocess.TimeoutExpired:
            pass
        # Sent even when the shell died politely: its children are in the same
        # group, outlive it, and keep the output pipe open until they are gone.
        _signal_group(process, signal.SIGKILL)
        process.wait()


def _signal_group(process: subprocess.Popen[bytes], sig: int) -> None:
    # `start_new_session` makes the child its own group leader, so its pid is the
    # group id. An already-empty group is the expected outcome of the second
    # signal, not an error.
    try:
        os.killpg(process.pid, sig)
    except (ProcessLookupError, PermissionError):
        pass


def _drain(stream: IO[bytes] | None, buffer: _TailBuffer) -> None:
    if stream is None:
        return
    try:
        while chunk := stream.read(_READ_CHUNK):
            buffer.feed(chunk)
    except (OSError, ValueError):
        # The pipe went away with the process; whatever was read is the evidence.
        pass
    finally:
        stream.close()


# Bubblewrap executor --------------------------------------------------------


@dataclass(frozen=True)
class CacheBind:
    """One cache mount the boundary carries, and the variable that names it.

    A pair of paths was enough while there was exactly one cache: the uv one,
    with `UV_CACHE_DIR` set for it unconditionally beside the loop that emitted
    it. It stops being enough the moment a second cache exists, because the
    variable is a property of the *bind* and not of the boundary — the loop that
    said `--setenv UV_CACHE_DIR <dest>` for every entry would, with two entries,
    point uv at the second one. Carrying the name here is what makes that
    unspellable rather than merely avoided (101 FR-008).

    `env` is `None` for a cache whose tool finds it without being told.
    """

    source: str
    dest: str
    env: str | None = None


class BwrapGateExecutor:
    """Runs a gate inside the same bubblewrap boundary as the agent (US5).

    The mount set is deliberately minimal: a read-only system tree, private disk
    for the gate's scratch state, the node worktree writable, the parent repo's
    git stores writable beneath a temporary git overlay, and read-only toolchain leaves. Network
    is intentionally not unshared, so a gate can install packages; only Temporal's
    ports are refused (`factory.sandbox_ports`, D-136). The gate runs
    in its own PID namespace with `--die-with-parent` so the existing group-kill
    path reaches the whole tree.

    "A read-only system tree" is derived per host, not declared: see
    `system_tree_argv`, which this boundary and the agent's share.
    """

    def __init__(
        self,
        *,
        grace_s: float = DEFAULT_KILL_GRACE_S,
        system_root: Path | str = Path("/"),
        caches: Sequence[CacheDeclaration] = (),
    ) -> None:
        self.grace_s = grace_s
        #: The host whose system layout the mount set is read from — the real
        #: root in production, a supplied tree in a test. Same seam, same
        #: default, as the agent boundary's.
        self.system_root = Path(system_root)
        #: The caches the target repository declared (101 FR-004), already
        #: bounded to the operator's home by the parser that read them. Empty by
        #: default, which is what every caller that predates the key passes and
        #: what every manifest that exists declares: the uv bind, alone, exactly
        #: as before (FR-006). Read from the manifest by `run_gates` rather than
        #: from the process environment — which repository's caches these are is
        #: a governing value, and it comes from the declaration that owns it.
        self.caches = tuple(caches)

    def run(
        self, invocation: GateInvocation, *, stderr: _TailBuffer | None = None
    ) -> ExecutionOutcome:
        """Run one command in the boundary; `stderr` keeps that stream apart.

        A gate's two streams are one piece of evidence and are merged. The
        manifest parser's are a protocol (D-042), so its caller passes a buffer
        for the second and reads only the parser's own stdout in `output`.
        """
        started = time.monotonic()
        if not BWRAP_BACKEND_BINARY.is_file():
            return ExecutionOutcome(127, f"sandbox backend 'bwrap' not available: {BWRAP_BACKEND_BINARY} missing on this host", 0.0, False, never_started=True)
        lease = process = None
        drains: list[threading.Thread] = []
        buffer = _TailBuffer()
        timed_out = False
        exit_code = 127
        report = ''
        try:
            self._build_argv(invocation)
            lease = ScratchLease.allocate('gate')
            argv = self._build_argv(invocation, scratch=lease)
            lease.validate()
            process = subprocess.Popen(
                without_temporal(argv), cwd=str(invocation.cwd), env=dict(invocation.env),
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT if stderr is None else subprocess.PIPE,
                start_new_session=True, pass_fds=lease.pass_fds,
            )
            lease.launched = True
            streams = [(process.stdout, buffer)]
            if stderr is not None:
                streams.append((process.stderr, stderr))
            for stream, sink in streams:
                drains.append(threading.Thread(target=_drain, args=(stream, sink),
                    name=f"gate-{invocation.name}-output", daemon=True))
                drains[-1].start()
            try:
                process.wait(timeout=invocation.timeout_s)
            except subprocess.TimeoutExpired:
                timed_out = True
            exit_code = None if timed_out else process.returncode
        except (ToolchainError, ScratchError, OSError) as error:
            report = (str(error) if isinstance(error, (ToolchainError, ScratchError))
                      else f'SANDBOX_SCRATCH_SPAWN: unavailable (errno={error.errno})')
        finally:
            dead = process is None
            if process is not None:
                try:
                    self._reclaim(process)
                    deadline = time.monotonic() + self.grace_s
                    while not self._group_dead(process.pid) and time.monotonic() < deadline:
                        time.sleep(0.01)
                    dead = self._group_dead(process.pid)
                except OSError as error:
                    report += f' process reaping unproven (errno={error.errno})'
                for drain in drains:
                    drain.join(timeout=_DRAIN_JOIN_S)
                    dead = dead and not drain.is_alive()
            lifecycle = finish_scratch(lease, process_dead=dead)
            if lifecycle:
                report += ('\n' if report else '') + lifecycle
            # Reap first: a finished gate cannot plant another link after this
            # sweep. Cleanup must never hide the gate's original outcome.
            try:
                remove_planted_git_links(Path(invocation.cwd))
            except OSError as error:
                logger.warning("post-gate planted-link sweep failed for %s: %s", invocation.cwd, error)
        output = buffer.text()
        if report:
            logger.info('%s', report)
        # Preserve the exact native output stream and its tail. Infrastructure
        # uncertainty is additionally visible in the existing error surface, but
        # never inside a stdout its caller asked to have by itself.
        if process is None or (stderr is None and lease.status.startswith('retained')):
            if report:
                output += ('\n' if output else '') + report
        # `process is None` is exactly "the fork never happened": the three
        # pre-fork arms of the `except` above. A lease retained after a fork is a
        # command that ran, and it keeps its field False.
        return ExecutionOutcome(exit_code, output, time.monotonic() - started,
                                timed_out, scratch_diagnostic=report,
                                never_started=process is None)

    @staticmethod
    def _group_dead(pgid: int) -> bool:
        try:
            os.killpg(pgid, 0)
        except ProcessLookupError:
            return True
        except PermissionError:
            pass
        return False

    def _reclaim(self, process: subprocess.Popen[bytes]) -> None:
        """SIGTERM the gate's process group, then SIGKILL what survives (R3)."""
        _signal_group(process, signal.SIGTERM)
        try:
            process.wait(timeout=self.grace_s)
        except subprocess.TimeoutExpired:
            pass
        _signal_group(process, signal.SIGKILL)
        process.wait()

    def _build_argv(self, invocation: GateInvocation, *, scratch: ScratchLease | None = None) -> list[str]:
        """Assemble the bwrap command from the proven mount set."""
        worktree = invocation.cwd.resolve()
        home = Path("/tmp/ergane-gate-home")

        argv: list[str] = [str(BWRAP_BACKEND_BINARY)]

        # The system tree, read off the host by the same derivation the agent
        # boundary uses (`system_tree_argv`) rather than written out here a
        # second time. The two copies this replaces were byte-identical,
        # including a comment claiming which system symlinks exist "on this
        # host" — which is how both boundaries came to be wrong about the same
        # machine at the same time. Emitted before `binds`, so no bind can
        # cover a symlink's path first.
        argv.extend(system_tree_argv(self.system_root))

        argv.extend([
            # Runtime pseudo-filesystems. Genuinely host-independent, unlike
            # the tree above.
            "--proc", "/proc",
            "--dev", "/dev",
        ])

        # Every filesystem bind is collected here and emitted by `ordered_binds`,
        # shallowest destination first, so a containing path can never overlay
        # the more specific bind inside it. Listing order below is for the
        # reader; the mount order is the helper's.
        binds: list[tuple[str, str, str]] = []

        # The parent read-only so bwrap does not create a writable intermediate
        # directory exposing sibling worktrees (trap 9); the node worktree
        # writable — only the leaf, at the same absolute path.
        if worktree.parent not in (Path("/"),):
            binds.append(("--ro-bind", str(worktree.parent), str(worktree.parent)))
        binds.append(("--bind", str(worktree), str(worktree)))

        # Git plumbing: disposable configuration and hooks, writable stores,
        # read-only link files and packed refs. Gates have no target declaration;
        # the preceding agent checked this same immutable link against its target
        # (291's approved gate exception). Keep this working-tree skip rule.
        target_git_dir, git_binds = node_git_binds(worktree)
        if target_git_dir is not None:
            target_worktree = target_git_dir.parent
            if target_worktree not in (worktree.parent, Path("/")):
                binds.append(
                    ("--ro-bind", str(target_worktree), str(target_worktree))
                )
            binds.extend(git_binds)

        # No gate needs a node's home, and these trees may contain some.
        exposed = [worktree.parent]
        if target_git_dir is not None:
            exposed.append(target_git_dir.parent)
        masks = node_home_masks([tree for tree in exposed if tree != Path("/")])
        binds.extend(masks)

        # Read-only toolchain leaves (trap 13), collected with the rest so a
        # leaf inside the worktree could not be overlaid by it either, plus the
        # interpreter the worktree's venv points at. The toolchain is resolved
        # once and used twice — for these binds and for the container `PATH`
        # below — so the two cannot name different directories.
        tools = self._toolchain()
        binds.extend(self._toolchain_binds(tools))
        for source, dest in self._interpreter_binds(worktree):
            binds.append(("--ro-bind", source, dest))
        for source, dest in self._resolver_binds():
            binds.append(("--ro-bind", source, dest))

        # The package caches are writable, and are the only binds outside the
        # worktree that are: see `_cache_binds`.
        cache_binds = self._cache_binds()
        for cache in cache_binds:
            binds.append(("--bind", cache.source, cache.dest))

        source = scratch.mount_source if scratch is not None else str(inspection_source())
        binds = [bind for bind in binds if bind[2] != "/tmp"]
        binds.append(("--bind", source, "/tmp"))
        argv.extend(ordered_binds(binds))
        argv.extend(["--tmpfs", str(scratch.path.parent if scratch else inspection_source().parent)])
        argv.extend(["--chdir", str(worktree)])

        # A factory-owned home for the gate, writable but not the operator's.
        argv.extend(["--tmpfs", str(home)])
        argv.extend(sealed(masks))
        # Everything above is mounted, so seal the root they are mounted on. It
        # is a tmpfs the gate could otherwise write to at any absolute path, and
        # CI runs the same suite unprivileged: a test that creates /srv/factory
        # passed here and was refused there. This must follow the last mount,
        # because bwrap creates each mountpoint on the root as it goes, and it
        # is not recursive, so every writable bind and tmpfs stays writable.
        argv.extend(["--remount-ro", "/"])
        argv.extend(["--setenv", "HOME", str(home)])
        # Each cache's own variable, beside its own bind and pointing at its own
        # destination — the same `--setenv` path `HOME` above takes. This loop
        # used to say `UV_CACHE_DIR` outright, which was correct only while the
        # list could hold one entry; a second entry would have sent uv to it.
        for cache in cache_binds:
            if cache.env is not None:
                argv.extend(["--setenv", cache.env, cache.dest])

        # PATH must name the bind points inside the container — derived from
        # the same resolutions the binds came from, never from a literal.
        argv.extend(["--setenv", "PATH", container_path(tools)])

        # A commit identity, so a gate that commits is not asked who it is.
        for name, value in self._identity_env().items():
            argv.extend(["--setenv", name, value])

        # Process/signal boundary (trap 2).
        argv.extend(["--unshare-pid", "--die-with-parent"])

        # Finally the gate itself, as `bash -c <command>`.
        argv.extend(["--", "bash", "-c", invocation.command])
        return argv

    def _toolchain(self) -> list[ResolvedTool]:
        """Discover the toolchain the gate may invoke, in `PATH` order.

        `uv` and `git` are required — every gate command in this factory runs
        through one and the verification store reads the other — so a host
        without them is refused by name rather than handed to bwrap, which
        would fail on the source path after the fork.

        `node` and the agent runner are optional, and were already guarded
        before discovery replaced the literals: a repository whose gates need
        neither still has gates that run, and degrading quietly is the
        behaviour this boundary shipped with.

        The order is load-bearing: `container_path` derives the container's
        `PATH` from it, and the resulting string must keep naming the package
        manager's directory ahead of the system one.
        """
        return resolve_toolchain(
            (UV, NODE, GIT, DEFAULT_AGENT_RUNNER),
            purpose="the gate boundary",
            optional=(NODE, DEFAULT_AGENT_RUNNER),
        )

    def _toolchain_binds(
        self, tools: Sequence[ResolvedTool] | None = None
    ) -> list[tuple[str, str, str]]:
        """Mounts for the toolchain the gate may invoke, as (flag, source, dest).

        "May invoke" includes the agent runner: a repository whose suite
        exercises its own dispatch path launches the agent *inside* the gate,
        and that inner launch binds the runner by source path. Without it here
        the inner boundary refuses to start at all —
        ``bwrap: Can't find source path .../share/claude/versions/2.1.223`` —
        which surfaced as an `agent_error` termination in a test that was
        actually asking a question about signals or deadlines. The whole
        install directory is bound rather than the version the outer launch
        happened to resolve, because the installer keeps several versions and
        prunes them on its own schedule; the inner launch may resolve a
        different one than this one did.

        The runner's `PATH` entry is *recreated as a symlink* rather than bound,
        and that is not decoration. A bind would flatten it: inside the
        namespace `~/.local/bin/claude` would be a regular file, its
        `<install>/versions/<version>` ancestry gone, and the next boundary in
        (this repository's suite runs its own gates, so there is always a next
        one) would resolve it to itself and bind a lone binary instead of the
        install directory. Measured, before the symlink went in: the full suite
        run inside its own gate failed with ``ls: cannot access
        '/home/admin/.local/share/claude/versions': No such file or directory``.
        Reproducing the layout instead of the file makes discovery give the same
        answer at every depth.

        Every path here comes from `_toolchain`, never from a literal: the
        version numbers that used to sit in this method rotted out from under
        it on the operator's own machine.
        """
        resolved = self._toolchain() if tools is None else tools
        binds: list[tuple[str, str, str]] = [
            ("--ro-bind", *tool.bind)
            for tool in resolved
            if tool.name != DEFAULT_AGENT_RUNNER
        ]

        # The runner, if this host has one. The installation is looked up
        # independently of the launcher (`find_install_root`) rather than read
        # off it, because the two are absent independently: a boundary built by
        # a factory predating this module mounts the payload and not the
        # launcher, and deriving one from the other lost the payload there.
        runner = next((t for t in resolved if t.name == DEFAULT_AGENT_RUNNER), None)
        root = find_install_root(DEFAULT_AGENT_RUNNER, tool=runner)

        # A runner that lives inside the system tree needs NOTHING from this
        # method: `system_tree_argv` ro-binds `/usr` wholesale, and that bind
        # already carries the launcher symlink, its target and its whole
        # ancestry. Emitting the `--symlink` anyway is not merely redundant —
        # bwrap refuses to create a symlink where the bound tree already has
        # one, and the gate dies before running anything:
        #
        #   bwrap: Can't make symlink at /usr/bin/claude: existing destination
        #     is ../lib/node_modules/@anthropic-ai/claude-code/bin/claude.exe
        #
        # Measured 2026-08-26 in the demo container, where npm installed the
        # runner as `/usr/bin/claude`: all four attempts of the demo's story
        # gate-FAILED in ~8ms each on this line while the agent boundary —
        # which ro-binds over the same path instead of symlinking — ran fine.
        # On the floor the runner is `~/.local/bin/claude`, no bind covers it,
        # and the symlink is what keeps nested gates resolving the versioned
        # install; that path is unchanged.
        def _inside_system_tree(path: Path) -> bool:
            return str(path).startswith(str(self.system_root / "usr") + "/")

        if runner is not None and _inside_system_tree(runner.found_at):
            if root is not None and not _inside_system_tree(root):
                binds.append(("--ro-bind", str(root), str(root)))
            return binds

        if root is not None:
            binds.append(("--ro-bind", str(root), str(root)))
        if runner is not None:
            if runner.found_at != runner.real_path:
                binds.append(
                    ("--symlink", str(runner.real_path), str(runner.found_at))
                )
            elif runner.found_at != root:
                binds.append(("--ro-bind", *runner.bind))
        return binds

    def _identity_env(self) -> dict[str, str]:
        """A commit identity for the gate, owned by the factory.

        `HOME` inside the boundary is a tmpfs, so git finds no global config
        and refuses to commit: ``unable to auto-detect email address``. Tests
        that build a throwaway repository and commit to it fail on that alone,
        with a message about identity rather than about what they were
        checking.

        The operator's `~/.gitconfig` is deliberately *not* bound in to supply
        it. On this host that file carries GitHub credential helpers, and
        mounting it would hand every gate run the operator's push credentials
        — the precise authority a verification boundary exists to withhold.
        Naming the identity in the environment costs one mount less and leaks
        nothing.
        """
        name = "Ergane Gate"
        email = "gate@ergane.local"
        return {
            "GIT_AUTHOR_NAME": name,
            "GIT_AUTHOR_EMAIL": email,
            "GIT_COMMITTER_NAME": name,
            "GIT_COMMITTER_EMAIL": email,
        }

    def _resolver_binds(self) -> list[tuple[str, str]]:
        """Name resolution and trust roots, so a gate's network works at all.

        The boundary deliberately does not unshare the network (egress is out
        of scope), but a namespace with no `/etc/resolv.conf` cannot resolve a
        hostname, and one with no trust store cannot complete a TLS handshake.
        The result is not "no network" — it is `Temporary failure in name
        resolution` in the middle of a package install, which reads like a
        broken dependency rather than a missing mount.

        Only these two paths are exposed, never `/etc` wholesale: the rest of
        it is host configuration the gate has no business reading.
        """
        binds: list[tuple[str, str]] = []
        for path in ("/etc/resolv.conf", "/etc/ssl"):
            if Path(path).exists():
                binds.append((path, path))
        return binds

    def _cache_binds(self) -> list[CacheBind]:
        """The package caches, writable, so a gate resolves as it does on the host.

        `HOME` inside the boundary is a tmpfs, so a package manager finds an
        empty cache and re-downloads everything a sync touches — on a host
        whose cache is already warm, that turns a two-second gate into a
        network-bound one, and on a host without egress it turns a passing
        gate into a failing one. Binding the real cache makes the boundary's
        behaviour match the host's, which is the property a verification
        boundary needs: it changes *where a gate may write*, not *whether the
        gate can run*.

        Writable on purpose — a read-only cache is worse than none, because
        the manager treats it as a corrupt one. `UV_CACHE_DIR` is set beside
        this bind (the tmpfs HOME would otherwise send uv looking elsewhere).

        **Every word above was true of npm, of a browser download cache, of any
        package world, and the implementation was one literal path.** 101 FR-004
        makes the set declarable, and the three properties the paragraphs above
        argue for are properties of *each* bind rather than of the uv one:

        - **writable**, so `--bind` and never `--ro-bind`, for every entry;
        - **conditional on existence**, because a host that has never run this
          gate has no cache to bind and refusing there would turn a cold host
          into a failing one (FR-005). A declared absence is logged rather than
          swallowed: the uv path is the factory's own guess, while a declared one
          is something an operator asked for, and silently not doing it would
          present later as a gate that is merely slow;
        - **paired with its variable**, carried on the `CacheBind` itself so the
          pairing cannot drift to whichever entry the emitting loop ends on.

        The uv default is emitted first and unconditionally, from the same
        expression it always was — not merged into the declared list, not
        re-derived from it. A repository that declares nothing gets a list
        identical to the one it got before this key existed, which is FR-006 and
        is the regression the whole fleet would otherwise pay for.
        """
        binds: list[CacheBind] = []

        cache = Path.home() / ".cache" / "uv"
        if cache.is_dir():
            binds.append(CacheBind(str(cache), str(cache), "UV_CACHE_DIR"))

        for declared in self.caches:
            if not Path(declared.path).is_dir():
                logger.warning(
                    "declared cache %s is not a directory on this host; the "
                    "gate runs without it",
                    declared.path,
                )
                continue
            binds.append(CacheBind(declared.path, declared.path, declared.env))

        return binds

    def _interpreter_binds(self, worktree: Path) -> list[tuple[str, str]]:
        """Bind the interpreter the worktree's virtualenv points at, if any.

        A `uv` virtualenv's `bin/python` is a symlink to an interpreter outside
        the worktree — on this host, under `~/.local/share/uv/python/`. Inside
        a boundary that does not carry it the symlink dangles, `uv` reports
        "Ignoring existing virtual environment linked to non-existent Python
        interpreter" and tries to *rebuild* the venv, which is how
        `033-ergane-install/us2` turned a read-only worktree into
        ``failed to remove directory .venv/bin`` rather than a clean error.

        The path is read from the venv rather than hardcoded: a Python version
        bump moves it, and a stale literal here would reintroduce the same
        failure with a new version number in it. Nothing is bound when there is
        no venv — a repo whose gates need no interpreter is not this method's
        business.
        """
        binds: list[tuple[str, str]] = []

        # The managed-interpreter store, whole. Binding only the one version a
        # venv currently points at is not enough: when the manager decides to
        # rebuild the environment it re-runs interpreter *discovery*, and a
        # store holding a single version reads as a store missing the one it
        # wants — it then falls back to the system python, and the gate silently
        # runs on a different interpreter than the host. Measured on
        # 2026-08-15: the boundary reported 3.12.3 where the host reported
        # 3.13.12. A verification boundary that changes the interpreter changes
        # what verification measures, so the whole read-only store is bound.
        store = Path.home() / ".local" / "share" / "uv" / "python"
        if store.is_dir():
            binds.append((str(store), str(store)))

        # And the interpreter the venv actually points at, wherever it lives —
        # a system or pyenv interpreter is outside the store above.
        link = worktree / ".venv" / "bin" / "python"
        try:
            target = link.resolve(strict=True)
        except (OSError, RuntimeError):
            return binds
        if not target.is_file():
            return binds
        # The interpreter's own installation tree — its stdlib sits beside the
        # binary, so binding the executable alone yields an interpreter that
        # cannot import anything.
        root = target.parent.parent
        if root.is_relative_to(store):
            return binds
        # A builder can write that link, and this bind is mounted on top of the
        # masks. So it may bring in an interpreter, and never a home: another
        # node's holds a copied login, and the operator's holds every one.
        if not _is_python_tree(root, target) or _holds_a_home(root, worktree):
            logger.warning(
                "%s names %s, which is not a Python installation this sandbox may "
                "show; it is left out", link, target,
            )
            return binds
        binds.append((str(root), str(root)))
        return binds

    def _container_path(self) -> str:
        """The container's `PATH`, derived from the discovered toolchain.

        Kept as a method because it is the one line of `_build_argv` a reader
        looks for; the derivation itself belongs beside the discovery, in
        `factory.verify.toolchain`, so the agent boundary shares it.
        """
        return container_path(self._toolchain())


# Candidate parser implementation --------------------------------------------


def _interpret_candidate(
    exit_code: int | None,
    stdout: str,
    stderr: str,
    timed_out: bool,
    refusal: str = "",
) -> _CandidateResult:
    """Map a candidate parser subprocess result to accepted/rejected/cannot-run.

    Exit 0 alone is not acceptance (spec US2-S5, plan trap 2): a pre-CLI
    worktree's `factory.verify.factory_yaml` runs its module body, prints
    nothing, and exits 0. Only exit 0 **and** stdout that parses as a valid
    protocol JSON document means accepted. Any other exit code that is not the
    documented rejection code is cannot-run, including exit 2 from `uv run`
    over a worktree whose `pyproject.toml` an agent broke (plan trap 9).
    """
    if refusal:
        return _CannotRun(reason=refusal)

    if timed_out:
        return _CannotRun(reason="candidate parse timed out")

    if exit_code == PARSE_CLI_REJECTED:
        return _RejectedConfig(message=stderr.rstrip())

    if exit_code != PARSE_CLI_OK:
        return _CannotRun(reason=f"non-rejection exit code {exit_code}")

    try:
        document = json.loads(stdout)
    except json.JSONDecodeError:
        return _CannotRun(
            reason="exit 0 but stdout did not parse as protocol JSON"
        )

    if not isinstance(document, dict):
        return _CannotRun(reason="exit 0 but stdout did not parse as protocol JSON")

    gates_view = document.get("gates")
    timeouts_view = document.get("timeouts", {})
    writes_view = document.get("writes", {})
    artifacts_view = document.get("artifacts", [])

    if not isinstance(gates_view, dict) or not gates_view:
        return _CannotRun(reason="protocol gates mapping is empty")
    if not all(isinstance(name, str) and isinstance(cmd, str) and cmd.strip()
               for name, cmd in gates_view.items()):
        return _CannotRun(
            reason="protocol gates mapping is not a non-empty str-to-str mapping"
        )

    if not isinstance(timeouts_view, dict) or not all(
        isinstance(name, str) and isinstance(seconds, int) and seconds > 0
        for name, seconds in timeouts_view.items()
    ):
        return _CannotRun(
            reason="protocol timeouts are not str-to-positive-int"
        )

    # `type(...) is not bool` for the reason the manifest parser spells the same
    # check that way: `isinstance(True, int)` is true, so a loose check here
    # would read a candidate's `writes: {test: 1}` as a declaration.
    if not isinstance(writes_view, dict) or not all(
        isinstance(name, str) and type(declared) is bool
        for name, declared in writes_view.items()
    ):
        return _CannotRun(reason="protocol writes are not str-to-bool")

    if not isinstance(artifacts_view, list) or not all(
        isinstance(artifact, dict)
        and isinstance(artifact.get("gate"), str)
        and isinstance(artifact.get("path"), str)
        and isinstance(artifact.get("type"), str)
        for artifact in artifacts_view
    ):
        return _CannotRun(reason="protocol artifacts are not valid declarations")

    try:
        declarations = tuple(
            ArtifactDeclaration(
                gate=artifact["gate"],
                path=artifact["path"],
                type=ArtifactType(artifact["type"]),
            )
            for artifact in artifacts_view
        )
    except ValueError:
        return _CannotRun(reason="protocol artifacts contain an unknown type")

    return _AcceptedConfig(
        gates=dict(gates_view),
        timeouts=dict(timeouts_view),
        writes=dict(writes_view),
        artifacts=declarations,
    )


class SubprocessCandidateRunner:
    """Runs the worktree's candidate parser as `uv run -q python -m ...`.

    That parser is a file the agent could write, and `uv run` reads a
    `pyproject.toml` it could write too, so both run inside the gate boundary
    and nowhere else (D-133). Where the boundary cannot be had, no process is
    started and the worker's own imported parser decides; the worktree's Python
    is never run on the host instead.

    The protocol needs **separated** stdout/stderr streams (D-042). stdout is
    parsed as protocol JSON; stderr is kept for rejection and cannot-run messages.

    The same environment discipline and group-kill timeout discipline as gate
    commands apply here (FR-007), because it is the same executor: the subprocess
    gets `scrubbed_env()`, its own session, a TERM-then-KILL reclaim on timeout,
    and the same default deadline. The concurrency limiter is acquired around the
    whole run because a cold `uv run` may build a venv (plan trap 5).
    """

    def __init__(
        self,
        *,
        timeout_s: int = DEFAULT_GATE_TIMEOUT_S,
        grace_s: float = DEFAULT_KILL_GRACE_S,
        limiter: GateConcurrencyLimiter | None = None,
    ) -> None:
        self.timeout_s = timeout_s
        self.grace_s = grace_s
        self.limiter = limiter if limiter is not None else _default_limiter

    def run(
        self,
        worktree: Path,
        manifest: Path,
        *,
        slot_wait: SlotWait | None = None,
        activity_deadline: float | None = None,
        activity_grace_s: float = 60,
    ) -> CandidateOutcome:
        self.limiter.acquire(
            "candidate parser",
            wait=_gate_slot_wait(
                slot_wait, self.timeout_s, activity_deadline, activity_grace_s
            ),
        )
        try:
            return self._run_in_slot(worktree, manifest)
        finally:
            self.limiter.release()

    def _run_in_slot(self, worktree: Path, manifest: Path) -> CandidateOutcome:
        candidate_path = worktree / "factory" / "verify" / "factory_yaml.py"
        if not candidate_path.exists():
            return CandidateOutcome(
                exit_code=-1,
                stdout="",
                stderr="",
                timed_out=False,
            )

        if not manifest.resolve().is_relative_to(worktree.resolve()):
            return CandidateOutcome(
                None, "", "", refusal=f"{manifest} is outside the worktree's sandbox"
            )

        # The gate boundary's `HOME` is an empty tmpfs. The parser is told the
        # real path, which exists in there as a name with nothing readable in it
        # beyond the package caches, because it refuses a declared cache that is
        # not under the operator's home (101 FR-007). On a host that has never run
        # uv there is no cache to bind, and uv would try to make one under that
        # unwritable name and exit, so it is given the sandbox's own /tmp.
        errors = _TailBuffer()
        outcome = BwrapGateExecutor(grace_s=self.grace_s).run(
            GateInvocation(
                name="candidate-parser",
                command=(
                    'UV_CACHE_DIR="${UV_CACHE_DIR:-/tmp/uv-cache}" '
                    f"HOME={shlex.quote(str(Path.home()))} uv run -q python -m "
                    f"factory.verify.factory_yaml {shlex.quote(str(manifest))}"
                ),
                cwd=worktree,
                timeout_s=self.timeout_s,
                env=scrubbed_env(),
            ),
            stderr=errors,
        )
        if outcome.never_started:
            return CandidateOutcome(None, "", "", refusal=outcome.output)
        return CandidateOutcome(
            exit_code=outcome.exit_code,
            stdout=outcome.output,
            stderr=errors.text(),
            timed_out=outcome.timed_out,
        )


_default_candidate_runner = SubprocessCandidateRunner()


# The runner -----------------------------------------------------------------


def run_gates(
    worktree: Path | str,
    *,
    manifest_path: Path | str | None = None,
    executor: GateExecutor | None = None,
    timeout_overrides: Mapping[str, int] | None = None,
    concurrency_limiter: GateConcurrencyLimiter | None = None,
    candidate_runner: CandidateRunner | None = None,
    slot_wait: SlotWait | None = None,
    activity_deadline: float | None = None,
    activity_grace_s: float = 60,
    artifact_destination: Path | str | None = None,
    capture_ids: Mapping[tuple[str, str], str] | None = None,
    capture_dispatch: str = "",
) -> list[GateResult]:
    """Run every gate the manifest declares, in declaration order, and report each.

    One result per declared gate — a failure or a timeout never cancels the
    gates after it, because the contract promises the caller a complete picture
    (contracts/activities.md) and a half-run suite understates what is broken.

    `manifest_path` defaults to the manifest the worktree commits but is separately
    settable: the activity receives both paths, and conflating them would make
    the manifest unreadable from anywhere but the worktree. An unusable manifest
    — absent, unparseable, or schema-invalid — returns exactly one
    `CONFIG_ERROR` result and runs nothing at all.

    `concurrency_limiter` bounds how many gates run at once across the host
    (007 FR-005): a gate acquires its slot before its process starts, so its
    wall-clock bound measures the gate's own work and never the queue it waited
    in — which is what keeps a neighbour's load from moving this node's verdict.
    Defaults to the module's one limiter, so two `run_gates` calls in two worker
    threads (the shape fan-out produces) share one bound, and so do two workers.

    `slot_wait` lets an activity heartbeat and cancel a queued invocation.
    When `activity_deadline` is known, each acquire refuses to start later than
    that wall clock minus its own timeout and `activity_grace_s`. This raises
    `GateSlotUnavailable`, never a FAIL/TIMEOUT result for an unexecuted gate.

    Every gate is watched for what it did to the worktree (084 FR-001): a gate
    whose command succeeded but whose execution changed tracked content or added
    an unignored path is reported `DIRTIED_WORKTREE`, carrying those paths on
    `worktree_writes`, and a gate that failed or timed out keeps that status and
    records them anyway. A snapshot git refuses is never read as a clean tree.

    `candidate_runner` resolves the manifest: when the worktree carries a
    candidate parser it is consulted first, via a sandboxed subprocess inside
    the worktree, with the worker's imported parser as fallback. A candidate
    rejection is one `CONFIG_ERROR` carrying the candidate's message; a
    candidate that cannot run falls back to today's in-process behaviour.
    """
    worktree = Path(worktree)
    manifest = _gate_manifest(worktree, manifest_path)

    # Resolve the backend early so a broken manifest still produces a CONFIG_ERROR
    # from the same code path, and so an explicit executor wins over runtime.
    backend = _resolve_gate_executor(
        executor, _read_boundary_from_manifest(manifest)
    )

    candidate_path = worktree / "factory" / "verify" / "factory_yaml.py"
    if candidate_path.exists():
        if candidate_runner is None:
            candidate = _default_candidate_runner.run(
                worktree,
                manifest,
                slot_wait=slot_wait,
                activity_deadline=activity_deadline,
                activity_grace_s=activity_grace_s,
            )
        else:
            candidate = candidate_runner(worktree, manifest)
        interpreted = _interpret_candidate(
            candidate.exit_code,
            candidate.stdout,
            candidate.stderr,
            candidate.timed_out,
            candidate.refusal,
        )
    else:
        interpreted = _CannotRun(reason="no candidate parser in worktree")

    if isinstance(interpreted, _AcceptedConfig):
        gates_view = interpreted.gates or {}
        timeouts_view = interpreted.timeouts or {}
        writes_view = interpreted.writes or {}
        artifacts_view = interpreted.artifacts or {}
        return _run_gate_list(
            worktree,
            manifest,
            gates_view,
            timeouts_view,
            writes_view,
            artifacts_view,
            executor=backend,
            timeout_overrides=timeout_overrides,
            concurrency_limiter=concurrency_limiter,
            slot_wait=slot_wait,
            activity_deadline=activity_deadline,
            activity_grace_s=activity_grace_s,
            artifact_destination=artifact_destination,
            capture_ids=capture_ids or {},
            capture_dispatch=capture_dispatch,
        )

    if isinstance(interpreted, _RejectedConfig):
        return [
            GateResult(
                name="config",
                command="",
                status=GateStatus.CONFIG_ERROR,
                exit_code=None,
                duration_s=0.0,
                output_tail=interpreted.message,
            )
        ]

    # cannot-run -> fallback to the worker's imported parser, byte-for-byte
    # today's behaviour, but record the candidate's failure if the worker also
    # refuses.
    try:
        config = load_factory_config(manifest)
    except FactoryConfigError as error:
        fallback = config_error_result(error)
        reason = getattr(interpreted, "reason", "")
        if reason:
            return [
                GateResult(
                    name=fallback.name,
                    command=fallback.command,
                    status=fallback.status,
                    exit_code=fallback.exit_code,
                    duration_s=fallback.duration_s,
                    output_tail=f"{fallback.output_tail}\n[candidate parser could not run: {reason}]",
                )
            ]
        return [fallback]

    return _run_gate_list_from_config(
        worktree,
        config,
        executor=backend,
        timeout_overrides=timeout_overrides,
        concurrency_limiter=concurrency_limiter,
        slot_wait=slot_wait,
        activity_deadline=activity_deadline,
        activity_grace_s=activity_grace_s,
        artifact_destination=artifact_destination,
        capture_ids=capture_ids,
        capture_dispatch=capture_dispatch,
    )


def _gate_manifest(worktree: Path, manifest_path: Path | str | None) -> Path:
    """The manifest a gate run reads: the caller's, else the worktree's own.

    Resolved by the helper every other reader uses (040 FR-001), so a repository
    still on the legacy name has the gates that onboarding accepted it with.
    """
    if manifest_path is not None:
        return Path(manifest_path)
    return resolve_manifest_path(worktree)[0]


def _resolve_gate_executor(
    executor: GateExecutor | None, boundary: "_BoundaryDeclarations"
) -> GateExecutor:
    """The sandbox, unless the caller handed over an executor of its own.

    There is one supported `runtime:` and this never picks anything else: a gate
    runs inside the boundary the agent had, or it does not run (011 FR-008,
    FR-009). Two conditions used to select the host executor in silence — no
    bubblewrap on the host, and a manifest this process could not parse — and in
    both the repo's commands ran with the operator's own access while the
    manifest still said `bwrap`. `BwrapGateExecutor.run` already refuses a
    missing binary by name, as a gate that never started (142), which costs the
    story nothing. The suite's own need to run on a host without bubblewrap is
    met by a fixture (`tests/conftest.py`), not here.

    The declared caches ride with the choice rather than beside it (101 FR-004),
    because they are only meaningful to the backend that has a mount set.
    """
    if executor is not None:
        return executor
    return BwrapGateExecutor(caches=boundary.caches)


@dataclass(frozen=True)
class _BoundaryDeclarations:
    """The manifest facts the gate boundary is assembled from."""

    caches: tuple[CacheDeclaration, ...] = ()


def _read_boundary_from_manifest(manifest: Path) -> _BoundaryDeclarations:
    """Read `caches:` — what the boundary carries beside its fixed mounts.

    `runtime:` is not read: it can only name the one supported backend, and a
    manifest that says anything else is refused before a gate runs. A manifest
    this process cannot parse declares nothing here, so its gates get the
    boundary without the declared caches. That is reachable: the worktree's own
    parser may accept what this one refuses, and its word is what decides.
    """
    try:
        config = load_factory_config(manifest)
    except FactoryConfigError:
        return _BoundaryDeclarations()
    return _BoundaryDeclarations(caches=config.caches)


def resolve_gate_executor(
    worktree: Path | str,
    *,
    manifest_path: Path | str | None = None,
    executor: GateExecutor | None = None,
) -> GateExecutor:
    """Public helper for callers that need the backend a gate will run in.

    The verify activity uses this so its heartbeating wrapper wraps the same
    backend `run_gates` would have chosen (US5) — which now includes the caches
    that backend carries, so the wrapped boundary and the one `run_gates` builds
    cannot mount different things.
    """
    worktree = Path(worktree)
    manifest = _gate_manifest(worktree, manifest_path)
    return _resolve_gate_executor(
        executor, _read_boundary_from_manifest(manifest)
    )


def _run_gate_list(
    worktree: Path,
    manifest: Path,
    gates_view: Mapping[str, str],
    timeouts_view: Mapping[str, int],
    writes_view: Mapping[str, bool] | None = None,
    artifacts_view: Sequence[ArtifactDeclaration]
    | Mapping[str, Sequence[ArtifactDeclaration]]
    | None = None,
    *,
    executor: GateExecutor,
    timeout_overrides: Mapping[str, int] | None,
    concurrency_limiter: GateConcurrencyLimiter | None,
    slot_wait: SlotWait | None = None,
    activity_deadline: float | None = None,
    activity_grace_s: float = 60,
    artifact_destination: Path | str | None = None,
    capture_ids: Mapping[tuple[str, str], str] | None = None,
    capture_dispatch: str = "",
) -> list[GateResult]:
    """Run gates from a JSON view (candidate acceptance or fallback).

    `writes_view` is the third view lifted off the candidate acceptance (084
    FR-012): which gates the manifest declared as legitimate writers. It is
    defaulted rather than required because a caller holding only gates and
    timeouts is holding a manifest that declared nothing, which is what an
    absent `writes:` block means everywhere else.
    """
    backend = executor
    declared = dict(writes_view or {})
    if isinstance(artifacts_view, Mapping):
        artifacts = dict(artifacts_view)
    else:
        artifacts = {
            artifact.gate: tuple(
                entry for entry in (artifacts_view or ()) if entry.gate == artifact.gate
            )
            for artifact in (artifacts_view or ())
        }
    overrides = dict(timeout_overrides or {})
    env = scrubbed_env()
    limiter = (
        concurrency_limiter
        if concurrency_limiter is not None
        else _default_limiter
    )

    results: list[GateResult] = []
    before = snapshot_tree(worktree, env=env)
    for name, command in gates_view.items():
        invocation = GateInvocation(
            name=name,
            command=command,
            cwd=worktree,
            timeout_s=_resolve_timeout(name, timeouts_view, overrides),
            env=env,
        )
        result, before = _run_watched(
            invocation,
            backend=backend,
            limiter=limiter,
            slot_wait=_gate_slot_wait(
                slot_wait, invocation.timeout_s, activity_deadline, activity_grace_s
            ),
            before=before,
            env=env,
            writes_declared=declared.get(name, False),
            artifacts=artifacts.get(name, ()),
            artifact_destination=artifact_destination,
            capture_ids=capture_ids or {},
            capture_dispatch=capture_dispatch,
        )
        results.append(result)
    return results


def _run_gate_list_from_config(
    worktree: Path,
    config,
    *,
    executor: GateExecutor,
    timeout_overrides: Mapping[str, int] | None,
    concurrency_limiter: GateConcurrencyLimiter | None,
    slot_wait: SlotWait | None = None,
    activity_deadline: float | None = None,
    activity_grace_s: float = 60,
    artifact_destination: Path | str | None = None,
    capture_ids: Mapping[tuple[str, str], str] | None = None,
    capture_dispatch: str = "",
) -> list[GateResult]:
    """Run gates from an in-process FactoryConfig (today's fallback path)."""
    backend = executor
    # `getattr` rather than an attribute read: this runner is also handed
    # config objects a caller built, and a shape that predates 084 declares
    # nothing rather than failing here.
    declared = dict(getattr(config, "writes", None) or {})
    artifacts = {
        artifact.gate: tuple(
            entry for entry in (getattr(config, "artifacts", None) or ())
            if entry.gate == artifact.gate
        )
        for artifact in (getattr(config, "artifacts", None) or ())
    }
    overrides = dict(timeout_overrides or {})
    env = scrubbed_env()
    limiter = (
        concurrency_limiter
        if concurrency_limiter is not None
        else _default_limiter
    )

    results: list[GateResult] = []
    before = snapshot_tree(worktree, env=env)
    for name, command in config.gates.items():
        invocation = GateInvocation(
            name=name,
            command=command,
            cwd=worktree,
            timeout_s=_resolve_timeout(name, config.timeouts, overrides),
            env=env,
        )
        result, before = _run_watched(
            invocation,
            backend=backend,
            limiter=limiter,
            slot_wait=_gate_slot_wait(
                slot_wait, invocation.timeout_s, activity_deadline, activity_grace_s
            ),
            before=before,
            env=env,
            writes_declared=declared.get(name, False),
            artifacts=artifacts.get(name, ()),
            artifact_destination=artifact_destination,
            capture_ids=capture_ids or {},
            capture_dispatch=capture_dispatch,
        )
        results.append(result)
    return results


def _run_watched(
    invocation: GateInvocation,
    *,
    backend: GateExecutor,
    limiter: GateConcurrencyLimiter,
    before: TreeSnapshot,
    env: Mapping[str, str],
    slot_wait: SlotWait | None = None,
    writes_declared: bool = False,
    artifacts: Sequence[ArtifactDeclaration] = (),
    artifact_destination: Path | str | None = None,
    capture_ids: Mapping[tuple[str, str], str] = {},
    capture_dispatch: str = "",
) -> tuple[GateResult, TreeSnapshot]:
    """Run one gate and report what running it did to the worktree (084 FR-001).

    The two gate-list runners above are near-identical twins, and which one a
    repo takes is decided by whether its worktree carries a candidate parser —
    so the snapshotting lives here, in the one body both of them call, rather
    than being written out twice and drifting. It wraps
    `backend.run(invocation)` for the same reason at the other axis: that is the
    single line `SubprocessGateExecutor`, `BwrapGateExecutor` and production's
    `_HeartbeatingExecutor` (`factory/activities/verify_activities.py:231-258`)
    all pass through, and a check inside any one of them is bypassed by the
    other two. This observes; it does not prevent — the worktree stays bound
    writable on purpose (`:640-645`), because gates that write scratch files are
    legitimate and only their effect on the judge's patch is not.

    Two things are deliberately outside the measurement. The limiter slot is
    released before the second snapshot, because holding a host-wide slot for a
    tree walk would make a gate's queue somebody else's wall clock; and
    `duration_s` stays the executor's, because it measures the gate's command
    and not the factory's bookkeeping. The "after" snapshot is returned so it
    becomes the next gate's "before": N gates cost N+1 snapshots, not 2N, and
    every path is attributed to exactly one gate.

    `writes_declared` says the manifest named this gate as a legitimate writer
    (084 FR-010). It is decided by the two runners, which is where the manifest
    is, and passed down rather than looked up here: the snapshot is taken and
    the paths are recorded identically either way, and only the verdict moves.
    """
    worktree_root = invocation.cwd
    baselines = (
        {
            declaration.path: observe_source(
                worktree_root,
                declaration.path,
                byte_limit=MAX_ARTIFACT_STORED_BYTES,
            )
            for declaration in artifacts
        }
        if artifact_destination is not None
        else {}
    )

    peers = limiter.acquire(invocation.name, wait=slot_wait)
    try:
        outcome = backend.run(invocation)
    finally:
        limiter.release()

    after = snapshot_tree(invocation.cwd, env=env)
    change = changes_between(invocation.cwd, before, after, env=env)
    result = _to_result(
        invocation,
        outcome,
        peers,
        worktree_writes=change.paths,
        snapshot_error=change.error,
        writes_declared=writes_declared,
        artifacts=artifacts,
    )
    collected = _collect_artifacts(
        invocation,
        artifacts,
        baselines,
        artifact_destination,
        capture_ids,
        capture_dispatch,
    )
    result = dataclasses.replace(result, artifacts=collected)
    # Carried forward even when it is an error: a gate that ran while the check
    # had no readable baseline cannot be vouched for either, and fail-closed is
    # this module's rule everywhere else.
    return result, after


def _collect_artifacts(
    invocation: GateInvocation,
    declarations: Sequence[ArtifactDeclaration],
    baselines: Mapping[str, object],
    destination: Path | str | None,
    capture_ids: Mapping[tuple[str, str], str] = {},
    capture_dispatch: str = "",
) -> tuple[GateArtifact, ...]:
    """Carry one gate's declared sources without touching its watched tree."""
    if destination is None:
        return ()

    worktree = invocation.cwd.resolve(strict=True)
    destination_path = Path(destination)
    if not destination_path.is_absolute():
        raise ValueError("artifact destination must be absolute")
    resolved_destination = destination_path.resolve(strict=False)
    if resolved_destination.is_relative_to(worktree):
        raise ValueError(
            f"artifact destination must not be inside the watched worktree: "
            f"{destination_path}"
        )

    records: list[GateArtifact] = []
    for declaration in declarations:
        baseline = baselines.get(declaration.path)
        capture = capture_source(
            worktree,
            declaration.path,
            byte_limit=MAX_ARTIFACT_STORED_BYTES,
            baseline=baseline,
        )
        present = capture.status in {SourceStatus.PERMITTED, SourceStatus.OVERSIZED}
        stored_path = None
        published = None
        capture_id = capture_ids.get((invocation.name, declaration.path))
        if capture_id is None:
            capture_id = hashlib.sha256(
                "\0".join(
                        [
                            capture_dispatch,
                            str(invocation.cwd),
                            str(resolved_destination),
                            invocation.name,
                            declaration.path,
                    ]
                ).encode("utf-8")
            ).hexdigest()
        if capture.status is SourceStatus.PERMITTED and capture.bytes is not None:
            published = publish_artifact_capture(
                resolved_destination,
                dispatch=capture_dispatch,
                capture_id=capture_id,
                gate=invocation.name,
                path=declaration.path,
                artifact_type=declaration.type,
                payload=capture.bytes,
                status=capture.status.value,
                provenance=capture.provenance.value,
                reason=capture.reason,
            )
            stored_path = Path(published.stored_path)

        records.append(
            GateArtifact(
                gate=invocation.name,
                path=declaration.path,
                type=declaration.type,
                present=present,
                size=capture.size,
                stored_path=str(stored_path) if stored_path is not None else None,
                status=capture.status.value,
                provenance=capture.provenance.value,
                dispatch=capture_dispatch,
                capture_id=capture_id,
                digest=published.digest if published is not None else capture.digest,
                reason=capture.reason,
            )
        )
    return tuple(records)


def publish_artifact_capture(
    destination: Path | str,
    *,
    dispatch: str,
    capture_id: str,
    gate: str,
    path: str,
    artifact_type: ArtifactType,
    payload: bytes,
    status: str = "permitted",
    provenance: str = "new",
    reason: str | None = None,
) -> GateArtifact:
    """Publish one capture atomically; identical redelivery is a no-op."""
    digest = hashlib.sha256(payload).hexdigest()
    capture_dir = Path(destination) / "captures" / gate / capture_id
    capture_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = capture_dir / "manifest.json"
    blob_path = capture_dir / digest
    if manifest_path.exists():
        existing = json.loads(manifest_path.read_text(encoding="utf-8"))
        if existing["digest"] != digest:
            raise ValueError(
                f"conflicting bytes for capture {capture_id}; "
                f"existing digest {existing['digest']}, incoming {digest}"
            )
    else:
        manifest = {
            "capture_id": capture_id,
            "dispatch": dispatch,
            "gate": gate,
            "path": path,
            "type": artifact_type.value,
            "digest": digest,
            "size": len(payload),
            "status": status,
            "provenance": provenance,
            "reason": reason,
        }
        _atomic_write(manifest_path, json.dumps(manifest).encode("utf-8"))
    if not blob_path.exists():
        _atomic_write(blob_path, payload)
    elif blob_path.read_bytes() != payload:
        raise ValueError(f"conflicting bytes at {blob_path}")

    return GateArtifact(
        gate=gate,
        path=path,
        type=artifact_type,
        present=True,
        size=len(payload),
        stored_path=str(blob_path),
        status=status,
        provenance=provenance,
        dispatch=dispatch,
        capture_id=capture_id,
        digest=digest,
        reason=reason,
    )


def _atomic_write(path: Path, payload: bytes) -> None:
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with temporary.open("wb") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def _resolve_timeout(
    name: str, declared: Mapping[str, int], overrides: Mapping[str, int]
) -> int:
    """Caller's override, else the manifest's declaration, else the default.

    The caller wins because overrides come from the verification config an
    operator is holding right now; the manifest wins over the default because
    the repo knows which of its suites is the slow one.
    """
    if name in overrides:
        return overrides[name]
    return declared.get(name, DEFAULT_GATE_TIMEOUT_S)


def _to_result(
    invocation: GateInvocation,
    outcome: ExecutionOutcome,
    concurrent_gates: int = 0,
    *,
    worktree_writes: tuple[str, ...] = (),
    snapshot_error: str = "",
    writes_declared: bool = False,
    artifacts: Sequence[ArtifactDeclaration] = (),
) -> GateResult:
    """Turn one execution into the evidence the verdict truth table reads.

    `tail_output` is applied here as well as in the executor: the cap is a
    property of a `GateResult`, and a future executor across the `GateExecutor`
    seam should not be able to widen it by forgetting.

    `concurrent_gates` is the contention marker (007 FR-005): how many *other*
    gates were in flight when this one got its turn. Zero for a gate that ran
    alone; a count for one that ran alongside peers, so a slow verdict is
    auditable rather than mysterious.

    `worktree_writes` and `snapshot_error` are what the worktree watch observed
    (084). The status ladder puts the *command's* verdict first: a gate that
    timed out or exited non-zero keeps that status and that exit code, because
    it is the more actionable headline, and it still records what it wrote so
    the picture stays complete (FR-005). Only a gate that succeeded can be
    demoted to `DIRTIED_WORKTREE`, and it is demoted for either finding — paths
    written, or a snapshot git refused — because a tree the check could not read
    is a tree it may not report as clean (FR-006). Git's own message joins the
    output tail rather than replacing it: the gate's output is where the gate's
    explanation is.

    `writes_declared` is the target repo's manifest saying this gate writes on
    purpose (084 FR-010), and it moves exactly one thing: a gate that succeeded
    and wrote keeps PASS instead of being demoted. It does not move the
    recording — the paths are still on the result, flagged declared, because an
    opt-out that omitted them would be an opt-out nobody could see. It does not
    cover a snapshot the check could not read either: declaring what a gate
    writes is not a claim about a tree git refused, and fail-closed is this
    module's rule wherever the evidence is missing rather than merely expected.
    Nor does it cover the gate manifest: a node that weakened a gate could have
    that gate put the file back before the output check reads it.
    """
    if outcome.timed_out:
        status, exit_code = GateStatus.TIMEOUT, None
    elif outcome.never_started:
        # 142 FR-002: the boundary refused before the command ran. Its own exit
        # code is kept as it was reported, and the status is read from the field,
        # never from the 127 both a refusal and a failing command can carry.
        status, exit_code = GateStatus.NEVER_STARTED, outcome.exit_code
    elif outcome.exit_code != 0:
        status, exit_code = GateStatus.FAIL, outcome.exit_code
    elif snapshot_error:
        status, exit_code = GateStatus.DIRTIED_WORKTREE, 0
    elif {MANIFEST_NAME, LEGACY_MANIFEST_NAME}.intersection(worktree_writes):
        status, exit_code = GateStatus.DIRTIED_WORKTREE, 0
    elif not writes_declared and tuple(
        path
        for path in worktree_writes
        if path not in {artifact.path for artifact in artifacts}
    ):
        status, exit_code = GateStatus.DIRTIED_WORKTREE, 0
    else:
        status, exit_code = GateStatus.PASS, 0

    output_truncated = len(outcome.output.encode("utf-8")) > OUTPUT_TAIL_LIMIT
    tail = tail_output(outcome.output)
    if snapshot_error:
        note = f"[worktree snapshot failed: {snapshot_error}]"
        tail = tail_output(f"{tail}\n{note}" if tail else note)

    # 101 FR-009. A gate that failed while a tool told the agent to install a
    # toolchain is the one failure whose own advice sends the next attempt
    # backwards: the install already ran, in a `HOME` the boundary replaced with
    # a tmpfs. The correction is appended here rather than in an executor
    # because this is the single line every backend's outcome passes through —
    # `SubprocessGateExecutor`, `BwrapGateExecutor` and the activity's
    # `_HeartbeatingExecutor` alike — and it is re-tailed rather than appended
    # blind so the cap stays a property of a `GateResult`. Re-tailing keeps the
    # note: it is at the end, so the cut lands on the noise ahead of it. Only a
    # command that failed is annotated — a green suite whose output happens to
    # quote the advice is not a toolchain failure, and a `HOME` lecture on a
    # PASS row is the noise this signature set is kept small to avoid.
    if status in (GateStatus.FAIL, GateStatus.TIMEOUT):
        tail = tail_output(annotate_install_advice(tail))

    return GateResult(
        name=invocation.name,
        command=invocation.command,
        status=status,
        exit_code=exit_code,
        duration_s=outcome.duration_s,
        output_tail=tail,
        output_truncated=output_truncated,
        concurrent_gates=concurrent_gates,
        # Shortened only here, after the status was decided from every path.
        worktree_writes=tuple(first_named(worktree_writes, str)),
        worktree_writes_total=len(worktree_writes),
        writes_declared=writes_declared,
    )
