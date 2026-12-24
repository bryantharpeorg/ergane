"""The one place the factory touches an agent (D-018).

Launch a headless coding agent in the node's worktree, watch it, end it when its
deadline passes, classify how it ended, keep what it produced. That is the whole
seam: no diff is read here, no usage is counted here, and nothing the agent
*says* is inspected anywhere (FR-012). A second agent is a second class in this
module — `adapter_for` resolves the persona registry's `agent` field to one — and
the orchestration above it does not change. Since 154-US4 the attempt policy that
policy's name implies — pid file, orphan reap, archive, monitor loop, deadline,
operator-question ferry, backend resolution, standards path — is written once, in
`SharedAttemptPolicy`; an adapter class supplies only the per-CLI surface (argv,
prompt delivery, provider env, home seeding, credential discovery, the
turn-happened probe, refusal markers) and delegates.

Four properties are the reason this file is longer than a `subprocess.run`:

- **The child environment is built, not filtered** (US2-S1). `attempt_env`
  returns exactly the proxy URL, the attempt's virtual key, and a four-name
  passthrough. A denylist would protect the credentials we thought of and leak
  the one the worker host acquires next quarter; by constructing the environment
  the master key and the bot token are absent because nothing put them there
  (constitution V). The virtual key is the only credential that crosses into the
  child, which is exactly what makes the attempt's spend attributable.

- **A deadline ends the process tree.** An agent spawns `git`, `uv`, test
  runners; killing its root leaves grandchildren holding the worktree. So the
  agent gets its own session, the deadline is enforced against the whole process
  *group*, and SIGTERM is followed by SIGKILL once the grace expires — 002's gate
  runner pattern, for the same reason. The bound is enforced here rather than by
  Temporal's `start_to_close_timeout` because a Temporal timeout kills the
  activity and leaves the agent running, forfeiting both the classification and
  the salvage the node's terminal path depends on (R2).

- **The previous attempt is reaped before this one launches** (R4). A worker that
  died mid-attempt leaves an agent alive against the same worktree, and Temporal
  will happily retry the activity into it. Two agents in one worktree is
  corruption, so a pgid file per node is the next run's handle on the last one.
  Reaping is a precaution, not a gate: garbage in that file costs the node
  nothing.

- **Evidence survives every path** (FR-007). `stdout.log` is streamed straight
  into the attempt's archive directory rather than collected at exit, so a killed
  agent leaves what it had printed by the time it died, and the session
  transcript is copied in afterwards on the completed, failed, timed-out and
  killed paths alike. The archive lives under the worker host's `.factory/`,
  never inside a worktree, where salvage would commit the agent's own transcript
  to the node branch and the diff check would read it as work.

Classification is exit status and one structural fact: zero → `COMPLETED`,
non-zero → `AGENT_ERROR`, a non-zero exit with no agent turn behind it →
`PRE_AGENT_FAILURE` (095-US1), deadline → `TIMEOUT`, cancellation → `KILLED`.
`COMPLETED` is a statement about a process, never a claim that the work is done —
the verdict belongs to component 2, later, from the worktree.

The one addition to "exit status and nothing else" is still not a reading of
what the agent *said* (FR-012). The agent CLI writes its session transcript on
its first turn, so the absence of that file is the structural tell that the
process produced no token, prepared no worktree, and attempted nothing of the
story — the fact that separates a credential that expired from a build that
broke. The dying process's own words are quoted for the operator one layer up,
in the activity, and decide nothing here.
"""

from __future__ import annotations

import asyncio
import contextlib
import ctypes
import json
import logging
import os
import pwd
import re
import secrets
import shutil
import signal
import stat
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from pathlib import Path
from typing import Any, Awaitable, Callable, Iterable, Iterator, Mapping, Protocol, Sequence

from factory.sandbox_ports import without_temporal
from factory.sandbox_scratch import (
    ScratchError, ScratchLease, ScratchSlot, blank_file, ensure_blank_file,
    finish_scratch, inspection_source,
)
from factory.config import (
    ANTIGRAVITY_AGENT,
    ANTIGRAVITY_EFFORTS,
    ANTIGRAVITY_EXECUTABLE,
    CLAUDE_CODE_EFFORTS,
    CLAUDE_CODE_EXECUTABLE,
    ROUTE_SUBSCRIPTION,
    SUBSCRIPTION_AGENT,
    effective_route,
)
from factory.usage.models import Termination, UsageSnapshot
from factory.verify.factory_yaml import FactoryConfigError, MANIFEST_NAME, load_factory_config, resolve_manifest_path
from factory.verify.gates import (
    NODE_HOMES_DIRNAME, BwrapGateExecutor, GitLinkError, node_git_binds,
    node_home_masks, ordered_binds, sealed,
    remove_planted_git_links,
)
from factory.verify.toolchain import (
    CODEX_RUNNER,
    CodexToolchainLayout,
    GIT,
    NODE,
    UV,
    ResolvedTool,
    ToolchainError,
    container_path,
    declared_codex_toolchain,
    npm_install_root,
    resolve_toolchain,
    toolchain_binds,
    system_tree_argv,
)
from factory.workgraph.detector import compare_and_report, capture_start
from factory.workgraph.codex_credential import (
    CredentialDeclaration,
    CredentialFinalization,
    CredentialFenceFailure,
    credential_provenance_json,
    finalize_current_candidate,
    validate_codex_credential,
)
from factory.workgraph.codex_events import INVALID_JSON, decode_codex_events, typed_auth_refusal
from factory.workgraph.models import AdapterResult, AttemptContext
from factory.workgraph.progress import INERT_NOTICE_AFTER_S, AttemptProgress, ProgressWatch
from factory.workgraph.provider_limits import (
    ProviderLimit, claude_limit, claude_output_limit, codex_limit,
)
from factory.workgraph.session_bus import SessionBusError, keyring_bus, sandbox_bus_path
from factory.locking import LockUnavailable
from factory.workgraph.worktree import SALVAGE_AUTHOR_EMAIL, SALVAGE_AUTHOR_NAME

#: The agent's combined stdout and stderr, streamed live into the attempt's
#: archive directory. Interleaved as the agent wrote it: two files would put the
#: burden of reconstructing the order on whoever reads the evidence.
STDOUT_LOG_NAME = "stdout.log"

CODEX_EVENTS_NAME = "codex-events.jsonl"
CODEX_STDERR_NAME = "codex-stderr.log"
CODEX_RAW_STATUS_NAME = "codex-raw-status.json"

CODEX_RAW_MAX_BYTES = 1_048_576
CODEX_RAW_RETENTION_FILES = 1


class InvocationOutputPolicy(StrEnum):
    """How a backend routes the two process output streams."""

    COMBINED = "combined"
    SEPARATE = "separate"

#: Environment variable names the agent inherits from the worker, on top of the
#: two the attempt itself supplies. `PATH` is what finds the agent binary and the
#: tools it shells out to; `LANG`/`TERM` keep its output decodable and unadorned.
#: `HOME` is intentionally absent: it is the factory's per-node home, written from
#: `AttemptContext` rather than inherited (US1). A name absent from the worker's
#: environment stays absent from the child's — passthrough is passthrough, not
#: invention.
PASSTHROUGH_ENV: tuple[str, ...] = ("PATH", "LANG", "TERM")

#: The agent CLI, resolved from the child's `PATH` (R6). Not configurable: which
#: binary a persona runs is the registry's `agent` field, which selects a class.
DEFAULT_EXECUTABLE = CLAUDE_CODE_EXECUTABLE

#: The environment variable that carries the operator's long-lived subscription
#: bearer token. `claude setup-token` mints it and tells the operator to export it
#: under this name; the factory carries it into subscription-routed attempts and
#: the Claude Code subscription judge (spec 288; US1 FR-001/FR-003/FR-006).
CLAUDE_CODE_OAUTH_TOKEN = "CLAUDE_CODE_OAUTH_TOKEN"

#: A subscription-routed attempt used the long-lived token from the worker
#: environment (US1 FR-005).
CREDENTIAL_SOURCE_OAUTH_TOKEN = "oauth_token"

#: A subscription-routed attempt fell back to the copied operator credential
#: seeded into the per-node HOME (US1 FR-004/FR-005).
CREDENTIAL_SOURCE_COPIED_CREDENTIALS = "copied_credentials"

#: Seconds between SIGTERM and SIGKILL at the deadline. Long enough for an agent
#: to flush the session transcript that is about to become the only account of
#: what it was doing, short enough that ignoring TERM buys nothing.
DEFAULT_GRACE_S = 10.0

#: How long a failing process may have run and still be read as pre-agent
#: (095-US1). It is not the discriminator — the absence of a session transcript
#: is — it is the guard on the discriminator. The transcript's location is a
#: convention of the agent CLI, and the day that convention moves, every failing
#: attempt would look tokenless; a run that held the worktree for a minute
#: plainly did more than fail to start, so it stays an `AGENT_ERROR` whatever the
#: transcript path says. Generous in the other direction on purpose: the failure
#: this bound exists for ran four attempts in thirteen seconds, and a credential
#: refusal is a local check, not a round trip.
PRE_AGENT_WINDOW_S = 60.0

#: How often the adapter beats while waiting (R2) — the interval that makes a
#: multi-hour attempt cancellable in seconds rather than at its deadline.
#:
#: One second, not the leisurely half-minute a liveness signal would need,
#: because the beat is also the *only* channel a kill travels down: Temporal
#: delivers activity cancellation in a heartbeat's response, and its client
#: batches beats to one round trip per 80% of the activity's heartbeat timeout.
#: The interval and that timeout therefore bound how long an agent keeps
#: spending after an operator says stop (`workflow._AGENT_HEARTBEAT_TIMEOUT`
#: derives from this constant for exactly that reason). Beating this often costs
#: nothing — it is an in-process call whose round trips are batched away, and the
#: monitor loop is already awake to check the deadline.
DEFAULT_HEARTBEAT_INTERVAL_S = 1.0

#: Seconds between usage reads while the agent works (R3, plan US1). Much slower
#: than the beat: the read is a proxy round trip, throttled to its own cadence so
#: an hours-long attempt issues a bounded number of `/key/info` calls. The same
#: value the old loop polled at, so moving the read inside the activity does not
#: change how often the proxy is queried — it only stops charging the workflow's
#: history for it (FR-001, FR-002).
DEFAULT_POLL_INTERVAL_S = 30

#: Seconds between ferry answer polls while a question is in flight (008-US3).
#: The answer read is a store round trip the bridge fills, throttled to its own
#: cadence the way the usage read is — a question waiting hours for an operator
#: issues a bounded number of polls, and the beat (which carries liveness) is
#: never gated on it. The question ships up the moment its file appears (no
#: throttle: it ships once); only the answer poll is cadenced.
DEFAULT_FERRY_INTERVAL_S = 5.0

#: How long a beat may wait for the one notice about an inert agent to go out.
#: Well inside the activity's heartbeat timeout.
_INERT_NOTICE_TIMEOUT_S = 20.0

#: The env var that hands the agent its archive directory (008-US3). The ferry
#: files live under it, in `ferry/`, never in the worktree (where salvage would
#: commit them — FR-007). The agent learns the directory from the environment
#: the adapter builds, not from a worker path in the prompt (the prompt carries
#: no worker path).
ATTEMPT_ARCHIVE_ENV = "ATTEMPT_ARCHIVE"


#: The name and email the factory attributes to agent commits and salvage (FR-005,
#: constitution VI). Imported from `worktree.py` so the two surfaces never drift.
_SALVAGE_AUTHOR_NAME = SALVAGE_AUTHOR_NAME
_SALVAGE_AUTHOR_EMAIL = SALVAGE_AUTHOR_EMAIL

#: The ferry's directory and file names — the contract the adapter's monitor loop
#: and the agent share. The agent writes `$ATTEMPT_ARCHIVE/ferry/question` and
#: waits for `answer` beside it; the adapter ferries question up and answer down
#: (FR-009). The directory is the one part of the archive a sandboxed agent can
#: reach (D-134): the rest is the evidence the host reads after it.
FERRY_DIRNAME = "ferry"
FERRY_QUESTION_FILE = "question"
FERRY_ANSWER_FILE = "answer"

#: The most of a question the host reads. A question is prose for a person, and
#: the agent that writes the file could write anything of any size.
FERRY_QUESTION_LIMIT_BYTES = 16 * 1024

#: The stdout marker that means a subscription-routed attempt reached the
#: sandbox but the CLI refused the credential (US3-S5/FR-013). Measured
#: 2026-08-19: printed on stdout, not stderr, with exit status 1.
SUBSCRIPTION_REFUSAL_MARKER = "Not logged in · Please run /login"

#: What the same CLI prints when the credential it was handed has expired.
#: Measured 2026-08-28 on two epics: exit status 1, after it had opened a session
#: file, so the attempt does not have the shape of one that never started. Kept to
#: the measured words: an agent whose story is about logging in may print the
#: first half of them.
EXPIRED_SESSION_REFUSAL_MARKER = "Failed to authenticate: OAuth session expired"

#: The stdout marker that means the runner refused the launch because the
#: session id was already in use (107 FR-014). Measured: printed on stdout with
#: exit status 1, `Error: Session ID <36-char uuid> is already in use.` The id
#: varies per refusal, so the marker is the stable substring, not the whole
#: line — a classifier that matched the literal 74-byte refusal would rot on the
#: next CLI bump (trap 11).
SESSION_ID_REFUSAL_MARKER = "is already in use."

_NON_ALNUM = re.compile(r"[^a-zA-Z0-9]")


async def _invoke_heartbeat(
    heartbeat: Callable[..., Awaitable[None] | None],
    snapshot: UsageSnapshot | None,
    progress: AttemptProgress | None = None,
) -> None:
    """Fire the beat, tolerating a sync or async callback.

    Temporal's `activity.heartbeat` is sync; a test's spy may be `async def`.
    The snapshot is the beat's details — the only reason a callback is ever
    interesting is what it carries, so a callback that raises is a real defect
    (unlike a spend read failing) and propagates.

    Progress is a second detail and never a part of the first: the workflow and
    older readers take the snapshot from the first one and nothing else.
    """
    result = heartbeat(snapshot) if progress is None else heartbeat(snapshot, progress)
    if result is not None:
        await result


class _FerryState:
    """The in-attempt ferry's per-attempt state, kept across beats (008-US3).

    The monitor loop is beat-sized, so the ferry has to remember three things
    between beats: whether the question has shipped (``question_id`` is set the
    moment the send succeeds, so the question ships up exactly once), whether
    the answer has been delivered (``answer_written`` stops the answer poll the
    beat after it lands), and the ferry directory both files live in. A plain
    object rather than a dataclass because the two booleans mutate every beat
    and a frozen dataclass would rebuild one each time for no gain.

    The agent, not this state, bounds the ferry window: when its own wait
    elapses it proceeds to the US1 final-message path, so the state never holds
    a timer and the adapter never decides a question is over (FR-009).

    The agent can write anything into that directory, so neither method follows
    what it finds there: a link planted as ``question`` would make the host read
    out a file the sandbox hides, and one planted as ``answer`` would make the
    host overwrite its target.
    """

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.question_id: str | None = None
        self.answer_written: bool = False

    def read_question(self) -> str | None:
        """The question file's text, or None if the agent has not written one yet.

        A filesystem read that fails is treated as "no question yet": a
        transient I/O error must not convert a question into a hang (FR-009),
        and the next beat will try again. An empty file is None too — a question
        with no body parks nothing, the same rule the US1 detector applies. So
        are a link and a pipe: this runs on the worker's event loop, and opening
        a pipe the ordinary way would stop every attempt on it.
        """
        try:
            fd = os.open(
                self.directory / FERRY_QUESTION_FILE,
                os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
            )
        except OSError:
            return None
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                return None
            with os.fdopen(os.dup(fd), "rb") as source:
                text = source.read(FERRY_QUESTION_LIMIT_BYTES)
        except OSError:
            return None
        finally:
            os.close(fd)
        return text.decode("utf-8", errors="replace") or None

    def write_answer(self, answer: str) -> None:
        """Deliver the answer down to the polling agent.

        Best-effort like the archive step: a write that fails leaves the agent
        polling, and the agent degrades to the US1 path when its window elapses.
        Marked written before the bytes are observed so a second beat does not
        double-deliver. The answer is written to a new file and renamed into
        place, so the agent never reads half of one, and whatever stood under
        that name is replaced and never written through.
        """
        if self.answer_written:
            return
        self.answer_written = True
        partial = self.directory / f"{FERRY_ANSWER_FILE}.{secrets.token_hex(4)}.tmp"
        # A failed write is not a hang: the agent degrades to the US1 path when
        # its window elapses.
        with contextlib.suppress(OSError):
            with partial.open("xb") as sink:
                sink.write(answer.encode("utf-8"))
            partial.replace(self.directory / FERRY_ANSWER_FILE)


def _open_ferry(archive: Path, context: AttemptContext) -> Path:
    """The attempt's ferry directory, holding no earlier execution's files.

    The activity may be run again on the same archive after a worker died. A
    question that the dead execution left would ship again on the first beat, and
    its answer would be read as the reply to a question not yet asked, so both
    are renamed aside. The name is new each time: a rename onto a name the agent
    planted could fail. Below the archive's real path, as `ATTEMPT_ARCHIVE` is: the
    runtime root may be relative, or a link that a sandbox cannot mount through.
    """
    directory = archive.resolve() / FERRY_DIRNAME
    directory.mkdir(exist_ok=True)
    for name in (FERRY_QUESTION_FILE, FERRY_ANSWER_FILE):
        with contextlib.suppress(FileNotFoundError):
            os.rename(
                directory / name,
                directory / f"{name}-{context.session_id}-{secrets.token_hex(4)}",
            )
    return directory


class AdapterError(RuntimeError):
    """The agent could not be run at all — infrastructure, never a verdict.

    Distinct from a non-zero exit, which is an `AGENT_ERROR` termination and
    ordinary ladder input. This is "there is no such adapter" or "the binary is
    not on the worker host": a config error the operator has to fix, and one the
    ladder must not spend an attempt on.
    """


logger = logging.getLogger(__name__)


# The launch seam (US2) --------------------------------------------------------


@dataclass(frozen=True)
class AgentInvocation:
    """Everything one launch backend receives: the argv, prompt, env, cwd, and the
    persona routing the prompt was assembled for.

    This is the seam's payload, not the adapter's policy. The monitor, the
    deadline, the archive, and the detector all stay in the adapter; only the
    moment of spawning the agent process moves behind this boundary.
    """

    argv: list[str]
    prompt: str
    worktree: Path
    env: dict[str, str]
    log: Any
    standards_path: str | None
    model_alias: str
    #: The adapter's policy, not a backend's guess. Combined is the default so
    #: every existing invocation keeps today's contract; a separate invocation
    #: must also supply the second sink before it can launch.
    output_policy: InvocationOutputPolicy = InvocationOutputPolicy.COMBINED
    stderr_log: Any | None = None
    scratch: ScratchSlot = field(default_factory=ScratchSlot)
    #: The socket of the attempt's own keyring bus proxy (275-US3). Only a
    #: sandbox needs one, and only a runner whose login is the desktop keyring:
    #: the host launch reaches the session bus as it always did, and every
    #: other runner's sandbox is handed none and binds none.
    session_bus: Path | None = None
    #: The epic's declared target; a linked sandbox must not infer its owner.
    target_repo: Path | None = None
    #: Where the agent leaves a question and finds its answer, as a real path. A
    #: sandbox binds this one directory of the attempt's archive writable.
    ferry: Path | None = None


class AgentBackend(Protocol):
    """How one agent runtime turns an invocation into a running process.

    Following the `GateExecutor` precedent: the adapter owns the policy
    (deadline, signals, archive), and the backend owns only the spawn. Two
    implementations exist in US2: the host launch (today's direct spawn, kept
    but selectable only explicitly) and the fake the tests drive. The bwrap
    implementation plugs into the same socket in US3.
    """

    name: str

    async def launch(
        self,
        invocation: AgentInvocation,
    ) -> asyncio.subprocess.Process: ...


#: Absolute path the bwrap backend is pinned to. The pin is required because
#: AppArmor attaches a profile by executable path on exec, so a copied or vendored
#: binary does not carry the host's grant and fails with EPERM. The grant comes
#: from the profile this repository ships at container/ergane-bwrap.apparmor,
#: which no OS package installs; loading it is the operator's deliberate act.
BWRAP_BACKEND_BINARY = Path("/usr/bin/bwrap")


def _inside_system_tree(path: Path, system_root: Path) -> bool:
    """Whether the system-tree bind already carries `path`.

    `system_tree_argv` ro-binds `<root>/usr` wholesale, so anything under it
    needs no entry of its own — and a `--symlink` at a path the bound tree
    already carries makes bwrap refuse to start (measured for claude in the
    demo container, 2026-08-26; the gate executor keeps the same rule in
    `_toolchain_binds`). `system_root` is the seam tests supply a fake tree
    through.
    """
    return str(path).startswith(str(system_root / "usr") + "/")


class AgentBackendBase:
    def _stderr_sink(self, invocation: AgentInvocation) -> Any:
        if invocation.output_policy is InvocationOutputPolicy.COMBINED:
            return asyncio.subprocess.STDOUT
        if invocation.stderr_log is None:
            raise AdapterError("separate output policy requires an stderr sink")
        return invocation.stderr_log


class HostAgentBackend(AgentBackendBase):
    """Today's direct host launch, now one implementation behind the seam.

    Selectable only explicitly — the default path resolves the backend from the
    manifest's `runtime:` key. This implementation exists so US4 can run a
    control with the boundary disabled, and for no other production path.
    """

    name = "host"

    def __init__(self, *, executable: str = DEFAULT_EXECUTABLE) -> None:
        self.executable = executable

    async def launch(self, invocation: AgentInvocation) -> asyncio.subprocess.Process:
        try:
            stderr = self._stderr_sink(invocation)
            return await asyncio.create_subprocess_exec(
                *invocation.argv,
                stdin=asyncio.subprocess.PIPE,
                stdout=invocation.log,
                stderr=stderr,
                cwd=str(invocation.worktree),
                env=invocation.env,
                start_new_session=True,
            )
        except OSError as error:
            raise AdapterError(
                f"could not launch agent '{self.executable}' for "
                f"{invocation.argv}: {error}"
            ) from error

#: What the agent CLIs load from each directory above the one they start in.
_CONTEXT_FILES = ("CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", "GEMINI.md")
_CONTEXT_DIRECTORY = ".claude"


def _operator_context_masks(
    trees: Sequence[Path], worktree: Path
) -> list[tuple[str, str, str]]:
    """Hide the instructions an exposed tree keeps above the worktree.

    A node's worktree is often inside the target clone, under its runtime root,
    and an agent CLI reads the instruction files of every directory above it. In
    the clone those are the operator's live copies, uncommitted edits and local
    rules included, which no reviewer of the story ever sees. The worktree holds
    the committed ones, and they stay as they are.

    A file is blank from the start of the attempt, which is when the CLI reads it.
    The kernel drops a mount on one file when that file is replaced on the host, as
    an editor or a checkout does, so a CLI that reads it again after that sees it.
    """
    above = [tree for tree in trees if tree != worktree and worktree.is_relative_to(tree)]
    masks: list[tuple[str, str, str]] = []
    for directory in worktree.parents:
        if not any(directory.is_relative_to(tree) for tree in above if tree != Path("/")):
            continue
        for name in (*_CONTEXT_FILES, _CONTEXT_DIRECTORY):
            entry = directory / name
            shown = entry.resolve()
            # A link that leaves the exposed trees dangles in the sandbox, where
            # it shows nothing and cannot be mounted on. One that leads into the
            # worktree shows the story's own copy.
            if shown.is_relative_to(worktree) or worktree.is_relative_to(shown):
                continue
            if entry.is_symlink() and not any(
                shown.is_relative_to(tree.resolve()) for tree in above
            ):
                continue
            # On what a link names, not on the link: bwrap cannot reach a mount
            # point through an absolute one. Two names may share one file.
            if name == _CONTEXT_DIRECTORY and shown.is_dir():
                mask = ("--tmpfs", "", str(shown))
            elif name != _CONTEXT_DIRECTORY and shown.is_file():
                mask = ("--ro-bind", str(blank_file()), str(shown))
            else:
                continue
            if mask not in masks:
                masks.append(mask)
    return masks


class BwrapBackend(AgentBackendBase):
    """Bubblewrap containment: the agent's filesystem is its worktree, not the host.

    The mount set is deliberately minimal (US3). `/usr` is read-only, and each
    of `/bin`, `/lib`, `/lib64` and `/sbin` is mirrored exactly where the host
    keeps a symlink there — derived per host by `system_tree_argv`, because the
    set differs by architecture and a written-down one starts no agent on a host
    that disagrees with it. `/proc`, `/dev`, and a private disk `/tmp` give the shell
    and toolchain enough of a runtime to function. The node worktree is bound writable at the same absolute
    path, and only the leaf worktree — never the runtime root that contains it.

    Git worktrees keep their metadata in the parent repository's `.git` tree:
    the worktree's `.git` file points back to `.git/worktrees/<name>`. After
    checking that link against the declared target, a temporary overlay lets git
    write configuration and pseudorefs without persisting them. Real objects,
    refs, logs and the node's own metadata stay writable so commits land; link
    files, config.worktree and packed-refs stay read-only (291 US1). The target's
    working tree remains read-only.

    The toolchain is *discovered*, not declared: `uv`, `node`, `git` and the
    agent runner are resolved on the host at dispatch time and bound read-only
    at the paths discovery returned, with `claude`'s symlink target mounted at
    the symlink's own path so it is not dangling inside the container. `PATH`
    inside the container is derived from those same resolutions, so it can only
    name directories the mount set actually put there. The literals this used to
    carry named one operator's home and two toolchain version numbers; both
    failed as `bwrap: Can't find source path` after the fork, reaching the
    operator as a diffless `agent_error`. See `factory.verify.toolchain`. No
    operator home directory is exposed (trap 13); the factory-owned per-node
    home is the only writable location beyond the worktree (trap 3). Every other
    node's home is hidden, wherever a read-only tree would show it.

    The process gets its own PID namespace (`--unshare-pid`) and bwrap dies with
    its parent (`--die-with-parent`) so the existing process-group kill reaches
    the whole namespaced tree (trap 2). Network is intentionally not unshared so
    the agent can reach the proxy; only Temporal's ports are refused
    (`factory.sandbox_ports`, D-136).
    """

    name = "bwrap"

    def __init__(
        self,
        *,
        executable: str = DEFAULT_EXECUTABLE,
        system_root: Path | str = Path("/"),
        owner_path: Path | str | None = None,
        codex_layout: CodexToolchainLayout | None = None,
    ) -> None:
        self.executable = executable
        #: The host whose system layout the mount set is read from. The real
        #: root in production; a supplied tree in a test, which is the only way
        #: to assert both the `/lib64` and the no-`/lib64` branch on one machine.
        self.system_root = Path(system_root)
        #: The declared durable owner root, mounted as an empty tmpfs overlay
        #: when present. Its bytes stay host-side; this is the explicit negative
        #: mount the child boundary carries (161-US1).
        self.owner_path = Path(owner_path) if owner_path is not None else None
        self.codex_layout = codex_layout

    def _binary(self) -> Path:
        return BWRAP_BACKEND_BINARY

    def _platform(self) -> str:
        return "linux"

    def _toolchain(self) -> list[ResolvedTool]:
        """Discover the agent's toolchain on this host, refusing by name on a miss.

        All four are required: the previous version of this method bound all
        four unguarded, so a host missing one already could not launch — the
        difference is that it failed as ``bwrap: Can't find source path`` from a
        forked process, reaching the operator as a diffless `agent_error`
        instead of as the name of the tool that is not installed.

        Nothing here is a literal. What used to sit in this method was one
        operator's home and two version numbers, and both rotted: the agent
        runner's store held `2.1.222`, `2.1.223` and `2.1.224` while this list
        pinned the middle one, so the installer's next prune would have turned
        every dispatch into that same mount error.

        The order is load-bearing twice: it is the order the binds are listed
        in, and `container_path` derives the container's `PATH` from it. It
        matches the literal list this replaced, so on the host that ran the
        literals the assembled argv is unchanged — proven by diffing the two.
        """
        if self.executable == CODEX_RUNNER and self.codex_layout is not None:
            return [self.codex_layout.executable, *self.codex_layout.required_tools]
        return resolve_toolchain(
            (self.executable, UV, NODE, GIT),
            purpose="the agent sandbox",
        )

    def _toolchain_binds(
        self, tools: Sequence[ResolvedTool] | None = None
    ) -> list[tuple[str, str, str]]:
        """Read-only binds for the agent's toolchain (trap 13).

        Each tuple is (bwrap flag, host source, container destination). Source
        and destination differ where the tool is a symlink: the agent runner is
        a link in the operator's home pointing into a versioned install, and
        binding the *resolved* file at the *link's* path is what keeps it from
        dangling inside the boundary while the container's `PATH` still finds
        it where it expects to.

        The second runner breaks that shape in one way (155-US4, measured on
        the real 0.153.4 tarball): an npm-installed `codex` is a JS launcher
        whose payload lives *beside it in the package tree*, which it resolves
        through `node_modules` at run time. Binding the lone launcher leaf
        leaves every payload lookup outside the namespace, and the node dies
        before writing anything — the diffless-start failure shape. The npm
        case therefore binds the whole `node_modules` tree the resolution
        walks and recreates the launcher inside it as the symlink `PATH`
        names, rather than flattening the link into a leaf.

        A runner that lives inside the system tree gets *nothing* here —
        `/usr` is already bound whole, launcher, payload and link included,
        and any entry at that path makes bwrap refuse to start (measured for
        claude in the demo container, 2026-08-26).
        """
        if self.executable == CODEX_RUNNER and self.codex_layout is not None:
            return toolchain_binds(self.codex_layout)
        resolved = self._toolchain() if tools is None else tools
        binds: list[tuple[str, str, str]] = []
        for tool in resolved:
            if tool.name == CODEX_RUNNER:
                if _inside_system_tree(tool.found_at, self.system_root):
                    # npm installed it under /usr, which `system_tree_argv`
                    # binds whole: launcher, payload and PATH symlink are all
                    # already inside the namespace. Any entry at that path —
                    # above all a `--symlink` where the bound tree already
                    # carries one — makes bwrap refuse to start. Emit nothing.
                    continue
                root = npm_install_root(tool)
                if root is None:
                    # Not npm-packaged (a wrapper script, a lone binary): the
                    # leaf bind is the whole truth about that layout, so the
                    # general rule applies unchanged.
                    binds.append(("--ro-bind", *tool.bind))
                    continue
                binds.append(("--ro-bind", str(root), str(root)))
                launcher_real = tool.real_path
                if tool.found_at != launcher_real:
                    binds.append(("--symlink", str(launcher_real), str(tool.found_at)))
                continue
            binds.append(("--ro-bind", *tool.bind))
        return binds

    def _build_argv(self, invocation: AgentInvocation) -> list[str]:
        """Assemble the bwrap command from the proven mount set."""
        binary = str(self._binary())
        worktree = invocation.worktree.resolve()
        env = invocation.env
        home = Path(env.get("HOME") or worktree)
        home = home.resolve()

        # Check all halves of a linked worktree against the epic's declaration
        # before exposing its git stores. Configuration and hooks stay temporary.
        if (worktree / ".git").is_file() and invocation.target_repo is None:
            raise GitLinkError(f"{worktree}: no declared target repository for its .git link")
        target_git_dir, git_binds = node_git_binds(worktree, invocation.target_repo)

        argv: list[str] = [
            binary,
            # The environment the child gets is BUILT, never inherited. bwrap
            # passes its own environment through by default, and this backend
            # is launched without an `env=` argument, so without this flag the
            # sandboxed agent receives the *worker's* entire environment —
            # `attempt_env`'s allowlist notwithstanding, because that dict is
            # only read for the `--setenv` values below, never applied as the
            # base. Measured 2026-08-17 on a live implementer: its `pytest`
            # child held `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` and the
            # worker unit's own systemd variables, and the live-notify smoke
            # test — which skips only on *absent* credentials — paged the
            # operator once per suite run all night. `--clearenv` must precede
            # every `--setenv`: bwrap keeps what is set after it, and clears
            # what came before.
            "--clearenv",
        ]

        # The system tree is read off the host, never declared: `/usr` bound
        # read-only, plus a symlink for each of `/bin`, `/lib`, `/lib64` and
        # `/sbin` that this host itself keeps as one, with that link's own
        # target. What stood here was a hand-written pair of entries under a
        # comment asserting which of them exist — a fact about one machine,
        # which is why the sandbox could not start on a host whose loader lives
        # in `/lib64`. Emitted before `binds`: a symlink after a bind covering
        # its path is a different bug. See `factory.verify.toolchain`.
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
        # reader; the mount order is the helper's. See `ordered_binds` for the
        # 2026-08-15 failure that made this ordering explicit rather than
        # incidental.
        binds: list[tuple[str, str, str]] = []

        # The node worktree: only the leaf, at the same absolute path. Its
        # parent is read-only so bwrap does not create a writable intermediate
        # directory that exposes sibling worktrees (trap 9).
        binds.append(("--ro-bind", str(worktree.parent), str(worktree.parent)))
        binds.append(("--bind", str(worktree), str(worktree)))

        # The factory-owned per-node home is the only writable home. Everything
        # else under the runtime root is hidden behind an empty mount: it holds
        # the stores, every other node's home and every transcript, and the target
        # clone bound below may contain it. The worktree and the home are deeper,
        # so they are mounted on top (trap 9, US3-S4). The runtime root is the
        # parent of the `homes/` directory, i.e. three levels above the node home.
        runtime_root_candidates = [home.parent, home.parent.parent, home.parent.parent.parent]
        runtime_root = next(
            (candidate for candidate in reversed(runtime_root_candidates)
             if candidate.is_dir() and candidate.name == NODE_HOMES_DIRNAME),
            home.parent.parent.parent,
        ).parent
        hides_root = (runtime_root / "homes").is_dir() and runtime_root not in (
            Path("/"), Path("/tmp"), worktree.parent
        )
        binds.append(("--bind", str(home), str(home)))
        # The question ferry, and nothing else of the attempt's archive: the host
        # reads the rest as evidence after the agent, so the agent must not be
        # able to change it.
        if invocation.ferry is not None:
            binds.append(("--bind", str(invocation.ferry), str(invocation.ferry)))
        exposed = [worktree.parent]

        # Git plumbing: writable stores over disposable configuration, with
        # read-only link files and packed refs. Depth ordering preserves these
        # mounts inside the read-only target working tree, with its own skip rule.
        if target_git_dir is not None:
            target_worktree = target_git_dir.parent
            if target_worktree not in (worktree.parent, home):
                binds.append(("--ro-bind", str(target_worktree), str(target_worktree)))
            binds.extend(git_binds)
            exposed.append(target_worktree)

        # Every other node's home is under that root or in one of those read-only
        # trees, and a home can hold a copied login. The masks are empty; this node's
        # own home is bound back inside the one that covers it, because it is deeper.
        masks = [("--tmpfs", "", str(runtime_root))] if hides_root else []
        masks += node_home_masks(exposed, runtime_root=None if hides_root else runtime_root)
        # The operator's own instructions, where the worktree is inside one of
        # those trees and the agent CLI would load them on its way up from it.
        masks += _operator_context_masks([runtime_root, *exposed], worktree)
        binds.extend(masks)

        # Read-only toolchain leaves (trap 13), plus the three things any
        # attempt that runs the repo's own suite needs. The agent runs the gate
        # command itself during its inner loop, so its mount set must carry
        # everything the gate executor's does — proven on 2026-08-15 by giving
        # the agent the boundary without them: `uv run` inside the namespace
        # died with `Temporary failure in name resolution` before a single test
        # ran. The gate executor owns the definitions; reusing them is what
        # keeps the two mount sets from drifting apart again.
        # Resolved once and used twice — for these binds and for the container
        # `PATH` below — so the mount set and the search path cannot name
        # different directories.
        tools = self._toolchain()
        binds.extend(self._toolchain_binds(tools))
        # The caches the worktree's manifest declares (101 FR-004), read from the
        # same file the gate boundary reads them from. A target whose toolchain
        # lives in a declared cache (plate-solver's cargo and rustup, 2026-10-28)
        # could run it in its gates and not here. A worktree that declares none,
        # or whose manifest does not load, gets the uv default it always got.
        try:
            manifest_path, _ = resolve_manifest_path(worktree)
            declared_caches = load_factory_config(manifest_path).caches
        except FactoryConfigError:
            declared_caches = ()
        gate_boundary = BwrapGateExecutor(caches=declared_caches)
        for source, dest in gate_boundary._interpreter_binds(worktree):
            binds.append(("--ro-bind", source, dest))
        for source, dest in gate_boundary._resolver_binds():
            binds.append(("--ro-bind", source, dest))
        cache_binds = gate_boundary._cache_binds()
        for cache in cache_binds:
            binds.append(("--bind", cache.source, cache.dest))

        # The executable itself, when it is an absolute path not already mounted.
        executable_bind = self._bind_executable(invocation)
        if executable_bind:
            binds.append(
                (executable_bind[0], executable_bind[1], executable_bind[2])
            )

        # Depth ordering preserves worktrees below /tmp without exposing host /tmp.
        scratch = invocation.scratch.lease
        source = scratch.mount_source if scratch is not None else str(inspection_source())
        binds = [bind for bind in binds if bind[2] != "/tmp"]
        binds.append(("--bind", source, "/tmp"))
        # The keyring's bus (275-US3): the attempt's own proxy socket, bound
        # read-only where the runner looks for the session bus. The host's bus
        # itself is never bound, so nothing else on it is reachable. The runner
        # finds the bus at that path by itself; no variable tells it where.
        if invocation.session_bus is not None:
            binds.append(("--ro-bind", str(invocation.session_bus), sandbox_bus_path()))
        argv.extend(ordered_binds(binds))
        # Mask the host lease parent if a read-only ancestor exposes it.
        argv.extend(["--tmpfs", str(scratch.path.parent if scratch else inspection_source().parent)])
        if self.owner_path is not None:
            argv.extend(["--tmpfs", str(self.owner_path)])
        argv.extend(sealed(masks))
        argv.extend(["--chdir", str(worktree)])
        argv.extend(["--setenv", "HOME", str(home)])
        for cache in cache_binds:
            if cache.env is not None:
                argv.extend(["--setenv", cache.env, cache.dest])

        # PATH must name the bind points inside the container; inherited PATH
        # points at host paths that may not be mounted. Derived from the same
        # resolutions the toolchain binds came from — a second list of literals
        # here was the other half of the defect, because it could name a
        # directory nothing had mounted.
        argv.extend(["--setenv", "PATH", container_path(tools)])

        # Pass through the remaining allowlisted env vars from the invocation.
        for name in PASSTHROUGH_ENV:
            if name in env and name != "PATH":
                argv.extend(["--setenv", name, env[name]])
        for name in (
            "ANTHROPIC_BASE_URL",
            "ANTHROPIC_AUTH_TOKEN",
            CLAUDE_CODE_OAUTH_TOKEN,
            "CLAUDE_CODE_MAX_CONTEXT_TOKENS",
            "CLAUDE_CODE_MAX_OUTPUT_TOKENS",
            # 155-US1 (FR-003): Codex's two names — the key the generated
            # config.toml names as its env_key, and the per-node CODEX_HOME the
            # adapter seeds. Added to this list only because `--clearenv` makes
            # it the whole of the child env; a name absent here never reaches a
            # sandboxed Codex child (trap 6: only what the launch requires).
            CODEX_GATEWAY_KEY,
            CODEX_HOME_ENV,
            ATTEMPT_ARCHIVE_ENV,
            # Git identity and configuration are intentionally suppressed in the
            # allowlist, but the seeded `.gitconfig` in the per-node home is not
            # always enough for linked worktrees; pass the variables through
            # when the worker provides them so commit/diff succeed (US3-S2).
            "GIT_AUTHOR_NAME",
            "GIT_AUTHOR_EMAIL",
            "GIT_COMMITTER_NAME",
            "GIT_COMMITTER_EMAIL",
            "GIT_CONFIG_GLOBAL",
            "GIT_CONFIG_SYSTEM",
        ):
            if name in env:
                argv.extend(["--setenv", name, env[name]])

        # Sealed after the last mount, because bwrap makes the mount points in it.
        # Left writable, it would take a write and lose it with the sandbox.
        if hides_root:
            argv.extend(["--remount-ro", str(runtime_root)])

        # Process/signal boundary (trap 2).
        argv.extend(["--unshare-pid", "--die-with-parent"])

        # Finally the agent itself.
        argv.append("--")
        argv.extend(invocation.argv)
        return argv

    def _bind_executable(self, invocation: AgentInvocation) -> list[str]:
        """Bind the agent executable itself so it is resolvable inside the namespace.

        The executable argv may be an absolute path to a script (the test stub) or
        a name found on PATH (the real `claude` CLI). An absolute path that is not
        under `/usr` or another already-mounted tree must be bound explicitly, or
        bwrap's execvp sees `No such file or directory`. A bare name is left to
        the container PATH.
        """
        argv0 = invocation.argv[0]
        if not argv0.startswith("/"):
            return []
        path = Path(argv0).resolve()
        # Already covered by a previous mount (e.g. /usr/bin/claude).
        for mounted in ("/usr",):
            if str(path).startswith(mounted):
                return []
        return ["--ro-bind", str(path), str(path)]

    async def launch(self, invocation: AgentInvocation) -> asyncio.subprocess.Process:
        binary = self._binary()
        if not binary.is_file():
            raise AdapterError(
                f"sandbox backend 'bwrap' not available: {binary} missing on "
                f"{self._platform()}"
            )

        # Toolchain discovery and system-tree derivation both happen inside
        # `_build_argv`, so a host missing a tool — or holding something at a
        # system path that can be neither mirrored nor bound — refuses here, by
        # name, before anything forks. `SystemTreeError` is a `ToolchainError`
        # so that one `except` covers both. `AdapterError` is
        # the right class for it: infrastructure the operator has to fix, never
        # a verdict, and never an attempt the ladder should spend.
        try:
            self._build_argv(invocation)
            ensure_blank_file()
            stderr = self._stderr_sink(invocation)
            if invocation.scratch.lease is None:
                invocation.scratch.lease = ScratchLease.allocate('agent')
            lease = invocation.scratch.lease
            if lease.launched:
                raise ScratchError('SANDBOX_SCRATCH_OWNER: execution lease cannot be reused')
            lease.validate()
            argv = self._build_argv(invocation)
            lease.validate()
        except (ToolchainError, ScratchError) as error:
            report = finish_scratch(invocation.scratch.lease, process_dead=
                invocation.scratch.lease is not None and not invocation.scratch.lease.launched)
            raise AdapterError(str(error) + ('; ' + report if report else '')) from error
        lease.launched = True
        options_fd = None
        try:
            command, options_fd = _options_off_the_command_line(argv)
            return await asyncio.create_subprocess_exec(
                *without_temporal(command), stdin=asyncio.subprocess.PIPE,
                stdout=invocation.log, stderr=stderr, cwd=str(invocation.worktree),
                start_new_session=True, pass_fds=(*lease.pass_fds, options_fd),
            )
        except OSError as error:
            report = finish_scratch(lease, process_dead=True)
            raise AdapterError(
                f"could not launch sandbox backend 'bwrap' (errno={error.errno}); {report}"
            ) from error
        except BaseException:
            finish_scratch(lease, process_dead=False)
            raise
        finally:
            if options_fd is not None:
                os.close(options_fd)


#: `MFD_CLOEXEC` from <linux/memfd.h>: only a launch that names this descriptor
#: passes it on.
_MFD_CLOEXEC = 1


def _options_off_the_command_line(argv: Sequence[str]) -> tuple[list[str], int]:
    """Move bwrap's own options into a file only the child can open.

    They carry the attempt's credential as `--setenv NAME VALUE`, and any user of
    the host can read a process's command line for as long as it runs. bwrap reads
    the same options, NUL-separated, from an inherited descriptor (`--args`) and
    closes it before it starts the agent. The caller closes this copy.
    """
    end = argv.index("--")
    # Through libc: the Python that uv installs is built without
    # `os.memfd_create`. Memory, because a file on disk would hold the credential.
    libc = ctypes.CDLL(None, use_errno=True)
    fd = libc.memfd_create(b"ergane-bwrap-options", ctypes.c_uint(_MFD_CLOEXEC))
    if fd < 0:
        raise OSError(ctypes.get_errno(), "cannot hold the sandbox options in memory")
    try:
        with os.fdopen(os.dup(fd), "wb") as sink:
            sink.write(b"".join(os.fsencode(option) + b"\0" for option in argv[1:end]))
        os.lseek(fd, 0, os.SEEK_SET)
    except BaseException:
        os.close(fd)
        raise
    return [argv[0], "--args", str(fd), *argv[end:]], fd


_BACKENDS: dict[str, type[AgentBackend]] = {
    HostAgentBackend.name: HostAgentBackend,
    BwrapBackend.name: BwrapBackend,
}


# The seam (D-018) ------------------------------------------------------------


class AgentAdapter(Protocol):
    """What the factory needs from an agent runner, entire.

    One method, not the five-step decomposition contracts/adapter.md sketches
    (launch/monitor/terminate/classify/transcript): those steps are real, but
    they are steps of *one policy* — the deadline, the process-group termination,
    the reap, the archive — and a protocol that exposed them would make every new
    adapter re-implement that policy, with the FR-007 and US2-S3 guarantees
    riding on each one getting it right. Since 154-US4 that policy has one
    shared implementation (`SharedAttemptPolicy`, below); what genuinely differs
    between agents is the narrow per-CLI surface it calls into, so that is what
    a second class supplies. The outer protocol stays one method either way.
    """

    #: The persona registry's `agent` value that selects this adapter.
    name: str

    async def run_attempt(
        self,
        context: AttemptContext,
        *,
        factory_root: Path | str,
        heartbeat: Callable[[UsageSnapshot | None], Awaitable[None] | None] | None = ...,
        heartbeat_interval_s: float = ...,
        read_usage: Callable[[], Awaitable[UsageSnapshot]] | None = ...,
        poll_interval_s: float = ...,
        send_ferry_question: Callable[[str], Awaitable[str]] | None = ...,
        read_ferry_answer: Callable[[str], Awaitable[str | None]] | None = ...,
        ferry_interval_s: float = ...,
        tell_inert: Callable[[AttemptProgress, int], Awaitable[None]] | None = ...,
    ) -> AdapterResult: ...


def adapter_for(agent: str, **options: Any) -> AgentAdapter:
    """The adapter a persona's `agent` field names (constitution VII).

    Unknown names raise rather than falling back to Claude Code: a persona
    naming an agent the factory cannot run is a registry error, and silently
    dispatching to a different agent would produce work nobody asked for under
    a model nobody chose.
    """
    implementation = _ADAPTERS.get(agent)
    if implementation is None:
        known = ", ".join(sorted(_ADAPTERS)) or "<none>"
        raise AdapterError(
            f"no adapter for agent '{agent}' (known: {known}) — a second agent is "
            "a second class in factory/workgraph/adapter.py (D-018)"
        )
    return implementation(**options)


# Paths on the worker host (plan.md § Storage) --------------------------------


def transcript_dir(
    factory_root: Path | str, epic_id: str, node_id: str, attempt: int
) -> Path:
    """`.factory/transcripts/<epic>/<node>/attempt-<n>/` — this attempt's evidence.

    Keyed by the same `(epic, node, attempt)` identity as the virtual key and the
    ledger row, so an archived run is attributable without a lookup, and retries
    of one node never overwrite the record a retry prompt quotes (FR-006).
    """
    return Path(factory_root) / "transcripts" / epic_id / node_id / f"attempt-{attempt}"


def _preserve_previous_stdout(archive: Path, context: AttemptContext) -> None:
    """Move a previous execution's `stdout.log` aside before this one truncates it.

    The truncating open at the top of `run_attempt` destroys the one file that
    would name the cause of a repeated identifier (107 FR-013): the earlier
    execution's own refusal, sitting in the same archive directory. Before the
    open, if a non-empty `stdout.log` is already there, move it to a name that
    states which execution wrote it. The name carries the *current* execution's
    derived session id — the per-execution discriminator, since the ladder attempt
    is identical across an activity retry (trap 9) — so two executions of one
    activity never overwrite each other's preserved log. The live file keeps its
    name and meaning: `_read_stdout` and the subscription classifier read exactly
    the file they read today (plan R10).
    """
    live = archive / STDOUT_LOG_NAME
    if not live.is_file() or live.stat().st_size == 0:
        return
    preserved = archive / f"stdout-{context.session_id}.log"
    with contextlib.suppress(OSError):
        live.replace(preserved)


def pid_file(factory_root: Path | str, epic_id: str, node_id: str) -> Path:
    """`.factory/run/<epic>/<node>.pid` — the next run's handle on this one (R4).

    Keyed by node rather than attempt because the worktree is the resource being
    protected and there is exactly one per node (FR-013): whichever attempt left
    a process behind, it is *this* node's worktree it is still writing to.
    """
    return Path(factory_root) / "run" / epic_id / f"{node_id}.pid"


def home_path(factory_root: Path | str, epic_id: str, node_id: str) -> Path:
    """`.factory/homes/<epic>/<node>` — this node's own `HOME`.

    Keyed by `(factory_root, epic_id, node_id)`, the same identity as the
    worktree and the pid file, so a node's retries share one home the same way
    they share one worktree (FR-003). Per-node, not per-attempt: two concurrent
    nodes of one epic must not write one configuration file.
    """
    return Path(factory_root) / "homes" / epic_id / node_id


def _operator_home() -> Path:
    """The operator's real home directory, even when this process's HOME is synthetic.

    The adapter runs with a per-node HOME, so ``Path.home()`` would return that
    synthetic directory. The passwd entry names the operator's home, which is
    where Claude Code stored the credential. Falls back to ``Path.home()`` when
    the passwd entry is unavailable.
    """
    try:
        return Path(pwd.getpwuid(os.getuid()).pw_dir)
    except (KeyError, OSError):
        return Path.home()


def _subscription_credential_paths(
    *,
    operator_home: Path | None = None,
    environ: Mapping[str, str] | None = None,
) -> list[Path]:
    """Every file `discover_subscription_credential` looks for, in order.

    The search and the refusal that reports it read this one list, so the refusal
    cannot name a place nobody looked.
    """
    if operator_home is None:
        operator_home = _operator_home()
    source = os.environ if environ is None else environ
    paths: list[Path] = []
    xdg_config = source.get("XDG_CONFIG_HOME")
    if xdg_config:
        paths.append(Path(xdg_config) / "claude" / ".credentials.json")
    paths.append(operator_home / ".config" / "claude" / ".credentials.json")
    paths.append(operator_home / ".claude" / ".credentials.json")
    return paths


def discover_subscription_credential(
    *,
    operator_home: Path | None = None,
    environ: Mapping[str, str] | None = None,
) -> Path | None:
    """Find the operator's Claude Code subscription credential on this host.

    The credential's location is a host fact, not a code constant. Searches, in
    order:

    1. ``$XDG_CONFIG_HOME/claude/.credentials.json``
    2. ``~/.config/claude/.credentials.json``
    3. ``~/.claude/.credentials.json`` (the path used in the 2026-08-19
       feasibility run)

    Returns ``None`` when none of those paths exist. The search is exposed with
    an optional ``operator_home`` so tests can drive discovery without touching
    the host's real home.
    """
    for path in _subscription_credential_paths(
        operator_home=operator_home, environ=environ
    ):
        if path.is_file():
            return path
    return None


def _credential_expiry(path: Path) -> datetime | None:
    """The recorded expiry of a copied credential, or `None` when it cannot be read.

    Reads the local file only (US2-S7 / FR-009). The CLI nests the credential
    under `claudeAiOauth` and records `expiresAt` as milliseconds since the epoch
    (the shape spec 070's plan measured); a file that keeps it at the top level, or
    as an ISO 8601 string, is read too. The field is looked for, not the object: a
    `claudeAiOauth` that records no expiry leaves the top level's standing. A time
    with no offset is UTC, because callers compare it with an aware `now`.

    Returns `None` for a missing file, unreadable JSON, an absent key, or a value
    that is neither shape — an unknown expiry is not evidence of a dead credential
    (US2-S4 / FR-008, trap 7).
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, Mapping):
            return None
        nested = data.get("claudeAiOauth")
        holder = nested if isinstance(nested, Mapping) and "expiresAt" in nested else data
        expires_at = holder.get("expiresAt")
        if isinstance(expires_at, (int, float)) and not isinstance(expires_at, bool):
            return datetime.fromtimestamp(expires_at / 1000, tz=timezone.utc)
        if not isinstance(expires_at, str):
            return None
        # Accept ISO 8601 timestamps with or without a trailing `Z`.
        parsed = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)
    except (OSError, OverflowError, ValueError, TypeError):
        return None


def _seed_node_home(home: Path, credential_path: Path | None = None) -> None:
    """Write the minimum the CLI needs to start non-interactively on this home.

    T001 found the answer is almost nothing: the CLI writes its own
    `.claude.json`, `plugins/`, `projects/`, `sessions/` and `backups/` from
    fresh defaults when given a bare writable home. The factory therefore
    writes git identity from constants owned by the salvage path (FR-005),
    and disables automatic maintenance. With packed-refs read-only, a pack
    would fail and print an error after a commit; these settings keep ordinary
    commits quiet, while the read-only mount supplies the safety (291 US1).

    For subscription-routed personas the operator's credential is also copied
    into this home (US3 FR-007). The placement is a file copy: per-node HOMEs
    are isolated by ``(epic, node)`` so concurrent nodes do not share the same
    credential file, and the operator's stored credential is never written to
    by the agent. The refresh-token rotation behaviour of the provider has not
    been measured; if rotation-on-use is the provider's behaviour, a copy still
    prevents concurrent nodes from invalidating each other, but the operator's
    own host login may be invalidated when the first node refreshes. That
    trade-off is documented here and in the diff (US3-S6/FR-015).

    The function takes no path into the operator's home and no argument that
    could carry one: every value it writes is imported from this module or
    `factory.workgraph.worktree`, except the credential copy which arrives
    through the discovered ``credential_path``.
    """
    config = (
        "[user]\n"
        f"\tname = {_SALVAGE_AUTHOR_NAME}\n"
        f"\temail = {_SALVAGE_AUTHOR_EMAIL}\n"
        "[maintenance]\n\tauto = false\n[gc]\n\tauto = 0\n"
    )
    (home / ".gitconfig").write_text(config, encoding="utf-8")
    if credential_path is not None:
        target = home / ".claude" / ".credentials.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(credential_path, target)
        target.chmod(0o600)


def project_dir_name(cwd: Path | str) -> str:
    """Claude Code's per-cwd transcript directory: `/home/a/b` → `-home-a-b`.

    Every non-alphanumeric character of the absolute path becomes `-`. The rule
    belongs to the CLI, not to the factory, so the factory reproduces it to find
    the file it archives (R6) and the Tier 1 smoke is what proves the two still
    agree.
    """
    return _NON_ALNUM.sub("-", str(Path(cwd).resolve()))


# The environment (US2-S1) ----------------------------------------------------


def attempt_env(
    context: AttemptContext,
    environ: Mapping[str, str] | None = None,
    *,
    routes_through_gateway: bool = True,
) -> dict[str, str]:
    """The agent's entire environment: gateway variables and the passthrough.

    An allowlist, so `LITELLM_MASTER_KEY` and `TELEGRAM_BOT_TOKEN` are absent by
    omission rather than by redaction (constitution V) — as is every other
    variable the worker happens to carry, credential or not. `ANTHROPIC_AUTH_TOKEN`
    rather than `ANTHROPIC_API_KEY`: it is the bearer-token path the LiteLLM proxy
    expects (R6).

    `HOME` is a constructed value, not a passthrough: it is the factory's
    per-node home under `factory_root` (US1), and the child receives it even when
    the worker environment carries no `HOME` at all (FR-002).

    Subscription-routed personas run against the operator's own credential via
    the CLI's normal login, so they receive neither the proxy URL nor a virtual
    key (US2 FR-006). The caller decides this with `routes_through_gateway`.
    """
    source = os.environ if environ is None else environ
    env: dict[str, str] = {
        "HOME": str(context.home_path),
    }
    if routes_through_gateway:
        env["ANTHROPIC_BASE_URL"] = context.proxy_url
        env["ANTHROPIC_AUTH_TOKEN"] = context.virtual_key
    else:
        # US1: subscription-routed personas authenticate with the operator's
        # longest-lived credential. Carry the token only in the subscription
        # branch; adding it to PASSTHROUGH_ENV would hand it to gateway personas
        # too (trap 1).
        #
        # 155-US3: the branch serves both adapters now, and the token is
        # Claude's credential. Codex subscription personas authenticate through
        # the `auth.json` their home seeding copied, so a Codex child receives
        # neither the token nor any gateway variable — the CLI would read a
        # Claude token as its own and the credential's provenance would read
        # wrong in the evidence.
        #
        # 275-US1 (FR-003): Antigravity keeps no credential in its environment
        # either. `agy` reads its login from the desktop keyring over the
        # session bus, and a Claude token in its environment would be a
        # credential the runner was never given.
        oauth_token = source.get(CLAUDE_CODE_OAUTH_TOKEN)
        if oauth_token and context.agent not in (CodexAdapter.name, ANTIGRAVITY_AGENT):
            env[CLAUDE_CODE_OAUTH_TOKEN] = oauth_token
    if context.context_window is not None:
        env["CLAUDE_CODE_MAX_CONTEXT_TOKENS"] = str(context.context_window)
    env.update({name: source[name] for name in PASSTHROUGH_ENV if source.get(name)})
    return env


# The shared attempt policy and its per-CLI seam (154-US4, FR-007) --------------
#
# `run_attempt` is mostly not about Claude. Pid file, orphan reap, archive
# directory, monitor loop, wall-clock deadline, operator-question ferry, backend
# resolution, standards path — none of that names a CLI, and a second adapter
# must not copy it. So the policy has exactly one implementation,
# `SharedAttemptPolicy`, and what an adapter supplies is the narrow per-CLI
# surface: argv, prompt delivery, provider env, home seeding, credential
# discovery, the turn-happened probe, refusal markers.
#
# This is an inner seam, deliberately NOT a widening of the outer protocol. The
# outer `AgentAdapter` protocol keeps its one `run_attempt` method — the
# five-method decomposition (launch/monitor/terminate/classify/transcript) that
# specs/005-workgraph-interpreter/contracts/adapter.md sketched was collapsed on
# purpose, because those steps are steps of *one policy* and a protocol that
# exposed them would make every new adapter re-implement it. The inner seam runs
# the other way: the shared policy calls *into* the adapter for the few things
# that genuinely differ, and nothing above `run_attempt` changes.


@dataclass(frozen=True)
class CredentialStage:
    """What one adapter's credential discovery found (154-US4 FR-007).

    Per-CLI because the *location* of a credential, and the format that says
    whether it is still valid, are conventions of the CLI; the *consequences* —
    seeding the home, refusing before the sandbox forks — are shared policy and
    live in `SharedAttemptPolicy`. A gateway-routed attempt discovers nothing:
    its credential is the attempt's virtual key, already carried on the context
    (constitution V).
    """

    #: True when the persona's route needs no discovered credential.
    gateway: bool
    #: The credential file this CLI reads, discovered on the worker host.
    path: Path | None = None
    #: The missing-credential refusal: infrastructure the operator fixes, so
    #: the policy raises it as an `AdapterError` — never an attempt the ladder
    #: should spend.
    error: str | None = None
    #: The no-longer-valid-credential refusal: a recorded `PRE_AGENT_FAILURE`,
    #: not an exception, because the process outcome is the classification.
    failure: str | None = None
    #: Whether the discovered credential is still valid, as the CLI's own
    #: format records validity. The policy refuses an expired one.
    expired: bool = False
    #: Where the credential came from, as the adapter's record states it
    #: (155-US3-S2). Free text by design — "which file" is a per-CLI fact, and
    #: Claude's precedence names a channel while Codex's names a path — so the
    #: policy records what the discovery declared instead of re-deriving it
    #: from a variable name only one CLI uses. `None` for a gateway attempt,
    #: whose credential is the attempt's virtual key (constitution V).
    source: str | None = None
    #: True when the CLI needs no credential file at all because it reads its
    #: login from somewhere the factory never touches (275-US1 FR-003:
    #: Antigravity's desktop keyring). Such a stage carries no `path`, and the
    #: policy does not refuse it for that.
    keyring: bool = False
    #: True when the credential is a token the worker's environment carries and
    #: `attempt_env` delivers. There is no file to seed, and the policy does not
    #: refuse the stage for having no `path`.
    token: bool = False


class SharedAttemptPolicy:
    """The one implementation of the agent-agnostic attempt policy (FR-007).

    Every adapter's `run_attempt` is this class, parameterised by the per-CLI
    surface its adapter supplies. Owning it here is what makes the second
    adapter's correctness structural rather than aspirational: the pid file,
    the orphan reap, the archive, the monitor loop, the deadline, the ferry,
    the backend resolution and the standards path are written once, and an
    adapter that gets them wrong is an adapter that did not call this.

    The surface is typed loosely on purpose: what an adapter supplies is data
    and small callables — `_argv`, `_deliver_prompt`, `_provider_env`,
    `_credential`, `_seed_home`, `_turn_happened` — not orchestration steps. A
    Protocol spelling that surface would be the five-method protocol the
    implementation deliberately collapsed, wearing a different name.
    """

    def __init__(self, cli: Any) -> None:
        self._cli = cli

    async def run_attempt(self, context: AttemptContext, *, factory_root: Path | str,
                          **kwargs: Any) -> AdapterResult:
        state: dict[str, Any] = {}
        try:
            return await self._run_attempt(context, factory_root=factory_root,
                                           _scratch_state=state, **kwargs)
        finally:
            invocation = state.get('invocation')
            lease = invocation.scratch.lease if invocation is not None else None
            process = state.get('process')
            dead = (not lease.launched if process is None and lease is not None
                    else state.get('process_dead', False))
            finish_scratch(lease, process_dead=bool(dead), diagnostic=
                transcript_dir(factory_root, context.epic_id, context.node_id,
                               context.attempt) / 'sandbox-scratch.json')
            # Every backend and termination path reaches here after the agent
            # is reaped. A cleanup error must not replace the attempt's result.
            try:
                remove_planted_git_links(
                    Path(context.worktree_path),
                    Path(context.target_repo) if context.target_repo else None,
                )
            except OSError as error:
                logger.warning("post-attempt planted-link sweep failed for %s: %s", context.worktree_path, error)

    async def _run_attempt(
        self,
        context: AttemptContext,
        *,
        factory_root: Path | str,
        _scratch_state: dict[str, Any],
        heartbeat: Callable[[UsageSnapshot | None], Awaitable[None] | None] | None = None,
        heartbeat_interval_s: float = DEFAULT_HEARTBEAT_INTERVAL_S,
        read_usage: Callable[[], Awaitable[UsageSnapshot]] | None = None,
        poll_interval_s: float = DEFAULT_POLL_INTERVAL_S,
        send_ferry_question: Callable[[str], Awaitable[str]] | None = None,
        read_ferry_answer: Callable[[str], Awaitable[str | None]] | None = None,
        ferry_interval_s: float = DEFAULT_FERRY_INTERVAL_S,
        tell_inert: Callable[[AttemptProgress, int], Awaitable[None]] | None = None,
    ) -> AdapterResult:
        """Run one attempt to its end, whatever that end is.

        Returns the termination class and the archive directory, and nothing else
        (D-018). Raises `asyncio.CancelledError` on the kill path *after* the
        group is dead and the evidence is archived, so Temporal records the
        cancellation and the workflow still salvages the worktree.

        The ferry (008-US3) is two optional callables the activity wires to the
        question store: ``send_ferry_question`` ships an in-flight question up
        (the same ``send_question`` row + Telegram send the US1 path uses), and
        ``read_ferry_answer`` polls for the operator's reply. Neither is the
        adapter's concern to provide — they are the seam the monitor loop ferries
        across, the way ``read_usage`` is the seam for spend. Both are
        failure-isolated: a ferry call that raises leaves the beat and the
        deadline intact, so a question can never become a hang (FR-009).
        Absent both, no ferry runs — the US1 final-message path is the whole
        question channel, unchanged.
        """
        archive = transcript_dir(
            factory_root, context.epic_id, context.node_id, context.attempt
        )
        archive.mkdir(parents=True, exist_ok=True)
        pids = pid_file(factory_root, context.epic_id, context.node_id)
        home = Path(context.home_path)
        try:
            home.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise AdapterError(
                f"could not create per-node home for {context.epic_id}/"
                f"{context.node_id}: {home}"
            ) from error

        # 154-US4 (FR-007): credential *discovery* is the adapter's — where a
        # CLI keeps its credential is the CLI's convention — but the *decision*
        # is the shared policy's. A subscription-routed attempt needs a
        # discovered credential seeded into its per-node HOME, and a missing or
        # expired one is a named refusal before the sandbox forks. 154-US1
        # (FR-006): the route is read from the route axis; a payload that
        # predates the field is answered from the legacy `agent` sentinel by
        # `effective_route`.
        bounded_credentials = None
        if context.launch_allowance is not None or context.codex_owner is not None:
            from factory.workgraph.builder_allowance import validate_owner_binding
            try:
                validate_owner_binding(Path(factory_root), context)
            except (OSError, ValueError, TypeError) as error:
                raise AdapterError("bounded builder does not own its declared credential") from error
            from factory.workgraph.builder_credentials import BoundedCredentialLifecycle
            try:
                bounded_credentials = BoundedCredentialLifecycle(
                    Path(factory_root), context, self._candidate_path(context, {}))
                await bounded_credentials.recover(self._reap, pids,
                    rejected=lambda: self._bounded_auth_rejected({ATTEMPT_ARCHIVE_ENV: str(archive)}))
            except (OSError, ValueError, LockUnavailable, CredentialFenceFailure):
                return self._refused_before_launch(archive, context,
                    "bounded prior credential delivery cannot be finalized; owner retained",
                    owner_retained=True)
        stage = self._cli._credential(context)
        credential_path = stage.path
        if not stage.gateway:
            if credential_path is None and not (stage.keyring or stage.token):
                raise AdapterError(stage.error or "subscription credential not found")
            if stage.expired:
                return self._refused_before_launch(archive, context, stage.failure or "")
        candidate_path = self._candidate_path(context, {})
        try:
            await self._reap(pids)
        except CredentialFenceFailure as error:
            return self._refused_before_launch(
                archive, context, str(error), owner_retained=True
            )
        # 155-US1 (FR-003): the seed is per-CLI and may need the whole context —
        # Codex's generated `config.toml` is parameterised by the attempt's
        # proxy URL, which only the context carries. The two-argument call is
        # the seam; a CLI that seeds from the credential alone ignores it.
        self._cli._seed_home(home, credential_path, context)
        worktree = Path(context.worktree_path).resolve()
        target_repo = Path(context.target_repo) if context.target_repo else None
        # `ATTEMPT_ARCHIVE` is the one constructed env var beyond the gateway
        # variables and the four passthroughs: the agent's ferry files live in the
        # archive directory (never the worktree, where salvage would commit them —
        # FR-007), so the agent has to know where it is. The real path, because the
        # agent's working directory is not the worker's and a sandbox shows the
        # runtime root at its own path, not at that of a link to it. Built here
        # rather than in `attempt_env` because the archive path is the adapter's
        # knowledge, derived from the same identity the transcript directory is.
        routes_through_gateway = (
            effective_route(context.route, context.agent) != ROUTE_SUBSCRIPTION
        )
        env = attempt_env(context, routes_through_gateway=routes_through_gateway)
        env = self._cli._provider_env(env, context)
        env[ATTEMPT_ARCHIVE_ENV] = str(archive.resolve())

        # US1: decide which credential source this subscription-routed attempt
        # will use, so the record can state the precedence rather than leaving it
        # to be inferred (FR-005, trap 10). Gateway personas have no credential
        # source to record here. 155-US3-S2: which strings name a source is the
        # adapter's declaration, made on the `CredentialStage` its `_credential`
        # returned — a gateway attempt discovers nothing and carries none.
        credential_source: str | None = None
        if not routes_through_gateway:
            credential_source = stage.source

        # US1: capture the target repository's tracked-file state before the agent runs.
        # On a thread, here and at the end: it is git over the whole target, and the
        # other agents' heartbeats wait for the same loop.
        if target_repo is not None:
            await asyncio.to_thread(capture_start, Path(factory_root), target_repo, context)

        _preserve_previous_stdout(archive, context)
        ferry = _open_ferry(archive, context)

        with self._open_invocation(
            context, worktree, target_repo, env, archive, ferry
        ) as invocation:
            _scratch_state["invocation"] = invocation
            # On a thread: a declared Codex is asked for its version, with a 30 s limit.
            backend = await asyncio.to_thread(self._resolve_backend, worktree, target_repo)
            if context.launch_allowance is not None:
                from factory.workgraph.builder_allowance import AllowanceRefused, reserve_launch
                try:
                    reserve_launch(Path(factory_root), context)
                except AllowanceRefused as error:
                    raise AdapterError(str(error)) from error
            if bounded_credentials is not None:
                try:
                    bounded_credentials.arm()
                except (OSError, ValueError, LockUnavailable, CredentialFenceFailure):
                    return AdapterResult(termination=Termination.PRE_AGENT_FAILURE,
                        transcript_path=str(archive), owner_retained=True,
                        detail="bounded credential intent unavailable; owner retained")
            try:
                process = await backend.launch(invocation)
                _scratch_state["process"] = process
            except BaseException:
                if bounded_credentials is not None:
                    return AdapterResult(termination=Termination.PRE_AGENT_FAILURE,
                        transcript_path=str(archive), owner_retained=True,
                        detail="bounded spawn outcome uncertain; owner retained")
                raise
            feeder = None
            try:
                if bounded_credentials is not None:
                    bounded_credentials.spawned(process.pid, pids)
                else:
                    _write_pid_file(pids, process.pid)
                feeder = asyncio.ensure_future(self._cli._deliver_prompt(process, context.prompt))
                termination, last_snapshot = await self._monitor(
                    process,
                    timeout_s=context.timeout_s,
                    heartbeat=heartbeat,
                    interval_s=heartbeat_interval_s,
                    read_usage=read_usage,
                    poll_interval_s=poll_interval_s,
                    ferry=ferry,
                    send_ferry_question=send_ferry_question,
                    read_ferry_answer=read_ferry_answer,
                    ferry_interval_s=ferry_interval_s,
                    # The JSONL stream is the structural tell; startup bookkeeping
                    # and diagnostic errors never become a model turn (US2).
                    agent_took_a_turn=lambda: self._cli._turn_happened(
                        context, worktree, env
                    ),
                    progress_files=lambda: self._progress_files(
                        context, worktree, env, archive
                    ),
                    tell_inert=tell_inert,
                )
                # 275-US2 FR-008: a CLI that exits 0 on failure has declared
                # how to read its result, and its stream says the attempt did
                # not succeed. The exit status was read once, in `_monitor`,
                # and is not read again: this is the result demoting the
                # completion it produced, to the class an ordinary failed
                # attempt has.
                if (
                    termination is Termination.COMPLETED
                    and getattr(self._cli, "_result_unsuccessful", None) is not None
                    and self._cli._result_unsuccessful({ATTEMPT_ARCHIVE_ENV: str(archive)})
                ):
                    termination = Termination.AGENT_ERROR
            except BaseException:
                # Cancellation (the workflow's kill) and any failure of the
                # monitor itself end identically: the process group dies and the
                # attempt keeps its evidence. Only the classification differs,
                # and on this path the workflow supplies it.
                finalization = await self._finalize_current(process, context, env,
                    bounded_credentials=bounded_credentials, termination="cancelled-or-error",
                    scratch_state=_scratch_state)
                if finalization.retained_ownership:
                    return AdapterResult(
                        termination=Termination.AGENT_ERROR,
                        transcript_path=str(archive),
                        detail=finalization.fence_error,
                        owner_retained=True,
                    )
                self._archive_session(context, worktree, env, archive)
                if bounded_credentials is not None:
                    bounded_credentials.clear_pid(pids, process.pid)
                else:
                    _clear_pid_file(pids)
                self._archive_plain_final(env, archive)
                self._finish_raw_files(context, archive)
                if target_repo is not None:
                    await asyncio.to_thread(compare_and_report, Path(factory_root), target_repo, context)
                raise
            finally:
                if feeder is not None:
                    await _stop_feeding(feeder)

        try:
            finalization = await self._finalize_current(process, context, env,
                bounded_credentials=bounded_credentials, termination=termination.value,
                scratch_state=_scratch_state)
        except CredentialFenceFailure as error:
            return AdapterResult(
                termination=termination,
                transcript_path=str(archive),
                detail=str(error),
                owner_retained=True,
            )
        if finalization.retained_ownership:
            return AdapterResult(
                termination=termination,
                transcript_path=str(archive),
                detail=finalization.fence_error,
                owner_retained=True,
            )
        self._archive_session(context, worktree, env, archive)
        if bounded_credentials is not None:
            bounded_credentials.clear_pid(pids, process.pid)
        else:
            _clear_pid_file(pids)
        self._archive_plain_final(env, archive)
        self._finish_raw_files(context, archive)
        if target_repo is not None:
            await asyncio.to_thread(compare_and_report, Path(factory_root), target_repo, context)
        return AdapterResult(
            termination=termination,
            transcript_path=str(archive),
            last_snapshot=last_snapshot,
            credential_source=credential_source,
        )

    def _refused_before_launch(
        self,
        archive: Path,
        context: AttemptContext,
        detail: str,
        *,
        owner_retained: bool = False,
    ) -> AdapterResult:
        """End an attempt the factory refused before it launched anything.

        The refusal is the attempt's evidence, so it is written where every later
        reader looks for evidence (FR-007): `stdout.log`. Without that file the
        workflow's question scan finds a named archive with nothing in it, reads
        an infrastructure failure, and ends the node over a login the operator
        only has to renew. An earlier execution's files are moved aside first, so
        nothing it wrote is read as this execution's. The one exception is the raw
        stream behind a credential the factory owns: a later recovery reads it to
        learn whether the provider rejected that credential, so it stays in place.
        """
        _preserve_previous_stdout(archive, context)
        if (
            getattr(self._cli, "output_policy", None) is InvocationOutputPolicy.SEPARATE
            and context.launch_allowance is None
            and context.codex_owner is None
        ):
            self._rotate_raw_files(archive, context)
        with contextlib.suppress(OSError):
            (archive / STDOUT_LOG_NAME).write_text(f"{detail}\n", encoding="utf-8")
        return AdapterResult(
            termination=Termination.PRE_AGENT_FAILURE,
            transcript_path=str(archive),
            detail=detail,
            owner_retained=owner_retained,
        )

    # -- backend resolution (011-US2), standards path, monitor, deadline,
    # reap, archive: the agent-agnostic policy, owned here alone (FR-007)

    def _resolve_backend(
        self,
        worktree: Path,
        target_repo: Path | None,
    ) -> AgentBackend:
        """Resolve the launch backend from the manifest's `runtime:` key.

        An explicitly supplied backend overrides the manifest (US4's control
        path). Otherwise the manifest is read from the worktree — the same
        committed file the gates will read — and `runtime` names the backend.
        A backend that cannot be provided is a refusal naming the backend and
        the platform, never a silent fallback to the host launch (FR-008).
        """
        if self._cli._backend is not None:
            return self._cli._backend

        manifest_dir = worktree if target_repo is None else target_repo
        try:
            manifest_path, _ = resolve_manifest_path(manifest_dir)
            runtime = load_factory_config(manifest_path).runtime
        except FactoryConfigError as error:
            raise AdapterError(str(error)) from error

        backend_class = _BACKENDS.get(runtime)
        if backend_class is None:
            known = ", ".join(sorted(_BACKENDS)) or "<none>"
            raise AdapterError(
                f"sandbox backend {runtime!r} is not supported on this platform "
                f"(known: {known})"
            )
        from factory.supervision.units import CODEX_OWNER_PATH_ENV

        codex_layout = None
        if backend_class is BwrapBackend and self._cli.executable == CODEX_RUNNER:
            try:
                codex_layout = declared_codex_toolchain(os.environ)
            except ToolchainError as error:
                raise AdapterError(str(error)) from error
        return backend_class(
            executable=self._cli.executable,
            **(
                {"owner_path": os.environ.get(CODEX_OWNER_PATH_ENV),
                 "codex_layout": codex_layout}
                if backend_class is BwrapBackend
                else {}
            ),
        )

    def _archive_plain_final(self, env: Mapping[str, str], archive: Path) -> None:
        """Let per-CLI evidence provide the plain compatibility value."""
        archive_final = getattr(self._cli, "_archive_final_message", None)
        if archive_final is not None:
            archive_final(env, archive)

    def _finish_raw_files(self, context: AttemptContext, archive: Path) -> None:
        """Apply declared raw-file bounds and record their provenance."""
        if getattr(self._cli, "output_policy", None) is not InvocationOutputPolicy.SEPARATE:
            return
        status: dict[str, object] = {}
        events_name, stderr_name, status_name = self._raw_names()
        for name in (events_name, stderr_name):
            path = archive / name
            original = path.stat().st_size if path.is_file() else 0
            if original > CODEX_RAW_MAX_BYTES:
                path.write_bytes(path.read_bytes()[:CODEX_RAW_MAX_BYTES])
            retained = path.stat().st_size if path.is_file() else 0
            truncated = original > CODEX_RAW_MAX_BYTES
            status[name] = {
                "original_bytes": original,
                "retained_bytes": retained,
                "limit_bytes": CODEX_RAW_MAX_BYTES,
                "truncated": truncated,
                "completeness": "incomplete" if truncated else "complete",
            }
            os.chmod(path, 0o600)
        status_path = archive / status_name
        status_path.write_text(json.dumps(status), encoding="utf-8")
        os.chmod(status_path, 0o600)

    def _raw_names(self) -> tuple[str, str, str]:
        """The CLI's own raw stream, stderr and status file names (275-US2).

        A CLI that keeps its raw output separate declares the names its archive
        uses; one that declares none keeps the Codex names the policy was
        written with, so a Codex archive is what it has always been."""
        return (
            getattr(self._cli, "raw_events_name", CODEX_EVENTS_NAME),
            getattr(self._cli, "raw_stderr_name", CODEX_STDERR_NAME),
            getattr(self._cli, "raw_status_name", CODEX_RAW_STATUS_NAME),
        )

    def _rotate_raw_files(self, archive: Path, context: AttemptContext) -> None:
        """Retain declared raw history for one archive without losing identity."""
        events_name, stderr_name, _ = self._raw_names()
        for name in (events_name, stderr_name):
            path = archive / name
            if path.is_file() and path.stat().st_size > 0:
                preserved = archive / f"{Path(name).stem}-{context.session_id}{path.suffix}"
                with contextlib.suppress(OSError):
                    path.replace(preserved)
        for name in (events_name, stderr_name):
            candidates = sorted(
                archive.glob(f"{Path(name).stem}-*"),
                key=lambda path: path.stat().st_mtime_ns,
                reverse=True,
            )
            for path in candidates[CODEX_RAW_RETENTION_FILES:]:
                with contextlib.suppress(OSError):
                    path.unlink()

    def _keyring_bus_scope(
        self,
        worktree: Path,
        target_repo: Path | None,
        archive: Path,
    ) -> Any:
        """The attempt's keyring bus proxy, for the one launch that needs it.

        A runner whose login is the desktop keyring (`needs_keyring_bus`)
        reaches it through a proxy only when a sandbox separates them: on the
        host backend the runner reaches the session bus as it always did, and
        no proxy is started (275-US3 FR-011). Every other runner is handed an
        empty scope, and nothing about its launch is asked of this method.

        A proxy that cannot serve the attempt is an adapter failure naming it,
        raised here so that it precedes the launch: the runner is never
        started without the bus its login is on.
        """
        if not getattr(self._cli, "needs_keyring_bus", False):
            return contextlib.nullcontext()
        if not isinstance(self._resolve_backend(worktree, target_repo), BwrapBackend):
            return contextlib.nullcontext()

        @contextlib.contextmanager
        def scoped() -> Iterator[Path]:
            try:
                with keyring_bus(archive / "keyring-bus", env=os.environ) as socket:
                    yield socket
            except SessionBusError as error:
                raise AdapterError(str(error)) from error

        return scoped()

    @contextlib.contextmanager
    def _open_invocation(
        self,
        context: AttemptContext,
        worktree: Path,
        target_repo: Path | None,
        env: dict[str, str],
        archive: Path,
        ferry: Path | None = None,
    ):
        """Open the sinks for one launch and close them after it is reaped.

        A launch that needs the keyring's bus also opens its proxy here, so
        the proxy lives exactly as long as the invocation (275-US3): it is up
        before the runner starts and down after the runner has been reaped.
        """
        if getattr(self._cli, "output_policy", None) is InvocationOutputPolicy.SEPARATE:
            self._rotate_raw_files(archive, context)
        events_name, stderr_name, _ = self._raw_names()
        with (archive / STDOUT_LOG_NAME).open("wb") as log:
            if getattr(self._cli, "output_policy", None) is InvocationOutputPolicy.SEPARATE:
                with (archive / events_name).open("wb") as event_log, (
                    archive / stderr_name
                ).open("wb") as stderr_log:
                    os.chmod(archive / events_name, 0o600)
                    os.chmod(archive / stderr_name, 0o600)
                    with self._keyring_bus_scope(worktree, target_repo, archive) as session_bus:
                        yield self._invocation(
                            context, worktree, target_repo, env, log,
                            event_log, stderr_log, InvocationOutputPolicy.SEPARATE,
                            session_bus, ferry,
                        )
                return
            with self._keyring_bus_scope(worktree, target_repo, archive) as session_bus:
                yield self._invocation(
                    context, worktree, target_repo, env, log,
                    None, None, InvocationOutputPolicy.COMBINED,
                    session_bus, ferry,
                )

    def _invocation(
        self,
        context: AttemptContext,
        worktree: Path,
        target_repo: Path | None,
        env: dict[str, str],
        log: Any,
        event_log: Any,
        stderr_log: Any,
        output_policy: InvocationOutputPolicy,
        session_bus: Path | None = None,
        ferry: Path | None = None,
    ) -> AgentInvocation:
        if output_policy is InvocationOutputPolicy.SEPARATE:
            return AgentInvocation(
                argv=self._cli._argv(context),
                prompt=context.prompt,
                worktree=worktree,
                env=env,
                log=event_log,
                stderr_log=stderr_log,
                output_policy=output_policy,
                standards_path=self._standards_path(worktree, target_repo),
                model_alias=context.model_alias,
                session_bus=session_bus,
                target_repo=target_repo,
                ferry=ferry,
            )
        return AgentInvocation(
            argv=self._cli._argv(context),
            prompt=context.prompt,
            worktree=worktree,
            env=env,
            log=log,
            output_policy=output_policy,
            standards_path=self._standards_path(worktree, target_repo),
            model_alias=context.model_alias,
            session_bus=session_bus,
            target_repo=target_repo,
            ferry=ferry,
        )

    def _standards_path(
        self,
        worktree: Path,
        target_repo: Path | None,
    ) -> str | None:
        """The standards document the target repo declared, if any.

        Read from the same manifest the backend is resolved from, so the fake
        backend in the parity test receives the same path prompt assembly will
        point the agent at. A broken manifest is treated as "no standards" here;
        the gate runner will surface it as a CONFIG_ERROR separately.
        """
        manifest_dir = worktree if target_repo is None else target_repo
        try:
            manifest_path, _ = resolve_manifest_path(manifest_dir)
            return load_factory_config(manifest_path).standards
        except FactoryConfigError:
            return None

    # -- monitor and terminate (R2) -------------------------------------------

    async def _monitor(
        self,
        process: asyncio.subprocess.Process,
        *,
        timeout_s: int,
        heartbeat: Callable[[UsageSnapshot | None], Awaitable[None] | None] | None,
        interval_s: float,
        read_usage: Callable[[], Awaitable[UsageSnapshot]] | None,
        poll_interval_s: float,
        ferry: Path,
        send_ferry_question: Callable[[str], Awaitable[str]] | None,
        read_ferry_answer: Callable[[str], Awaitable[str | None]] | None,
        ferry_interval_s: float,
        agent_took_a_turn: Callable[[], bool] | None = None,
        progress_files: Callable[[], Iterable[Path]] = tuple,
        tell_inert: Callable[[AttemptProgress, int], Awaitable[None]] | None = None,
    ) -> tuple[Termination, UsageSnapshot | None]:
        """Wait for the agent, beating as it goes, and end it at its deadline.

        The wait is chopped into heartbeat-sized pieces rather than one long
        `wait_for`: the beat is what keeps the activity alive in Temporal's eyes
        and what lets a cancellation land within a beat instead of at the
        deadline.

        Observation rides the beat (plan US1): every `poll_interval_s` the proxy
        is read once for the attempt's spend so far, and the newest snapshot (or
        `None` before any reading succeeded) is carried as the beat's details. A
        read that raises leaves the previous snapshot in place and the beat still
        fires — liveness and spend share one channel, and spend must never be
        able to kill liveness (constitution V).

        The ferry rides the beat too (008-US3): the monitor loop watches the
        ferry directory for a `question` file the in-flight agent writes, ships
        it up once through ``send_ferry_question``, and then polls
        ``read_ferry_answer`` on its own (slower) cadence, writing the answer back
        to an `answer` file the agent polls. The ferry is the same isolation the
        usage read is: a raising send or poll leaves the beat and the deadline
        intact, so a question can never become a hang or a timeout burn (FR-009).
        The agent, not the adapter, bounds the ferry window — it proceeds to the
        US1 final-message path when its own wait elapses, so the adapter's only
        ferry duty is to carry the question up and the answer down, never to
        decide when a question is over.

        So does the attempt's own progress. A beat proves only that the process
        exists, so it also carries when the agent last visibly did anything, and
        ``tell_inert`` is called once if that is long ago. Nothing here ends an
        agent for being quiet (spec 207 FR-005): only its deadline does.
        """
        loop = asyncio.get_running_loop()
        started = loop.time()
        deadline = started + timeout_s
        exited = asyncio.ensure_future(process.wait())

        snapshot: UsageSnapshot | None = None
    # The first read waits one full poll interval, so the first beat (one
    # heartbeat interval in) necessarily carries `None` — the attempt has
    # not been measured yet (constitution V: unknown, not zero).
        next_read = loop.time() + poll_interval_s

        watch = ProgressWatch(process.pid, progress_files)
        ferry_state = _FerryState(ferry)
    # The first answer poll is eligible the beat a question ships: the
    # cadence starts when the question is in flight, not at attempt start,
    # so a fast answer does not wait a full interval it would never need.
        next_ferry_read = 0.0

        try:
            while True:
                remaining = deadline - loop.time()
                if remaining <= 0:
                    break
                try:
                    await asyncio.wait_for(
                        asyncio.shield(exited), timeout=min(interval_s, remaining)
                    )
                except (asyncio.TimeoutError, TimeoutError):
                    now = loop.time()
                    if read_usage is not None and now >= next_read:
                        # A dead spend read must not kill liveness: keep the
                        # previous snapshot and let the beat fire anyway.
                        try:
                            snapshot = await read_usage()
                        except BaseException:
                            pass
                        next_read = now + poll_interval_s
                    # The ferry: a dead ferry call must not kill liveness either
                    # (FR-009). A question ships up once; an answer polls on its
                    # own cadence. Both are isolated the way the usage read is.
                    polled = await self._ferry_once(
                        ferry_state,
                        send_ferry_question=send_ferry_question,
                        read_ferry_answer=read_ferry_answer,
                        now=now,
                        next_read=next_ferry_read,
                    )
                    if polled:
                        next_ferry_read = now + ferry_interval_s
                    progress = watch.latest()
                    if heartbeat is not None:
                        await _invoke_heartbeat(heartbeat, snapshot, progress)
                    if (
                        tell_inert is not None
                        and progress is not None
                        and progress.quiet_s() >= INERT_NOTICE_AFTER_S
                    ):
                        told, tell_inert = tell_inert, None
                        try:
                            await asyncio.wait_for(
                                told(progress, process.pid), _INERT_NOTICE_TIMEOUT_S
                            )
                        except Exception as error:
                            # Once, delivered or not: the status line still says it.
                            logger.warning("inert-attempt notice failed: %s", error)
                    continue
                return (
                    (
                        Termination.COMPLETED
                        if process.returncode == 0
                        else _failure_class(
                            elapsed_s=loop.time() - started,
                            agent_took_a_turn=agent_took_a_turn,
                        )
                    ),
                    snapshot,
                )
        except BaseException:
            exited.cancel()
            raise

        return Termination.TIMEOUT, snapshot

    def _progress_files(
        self,
        context: AttemptContext,
        worktree: Path,
        env: Mapping[str, str],
        archive: Path,
    ) -> list[Path]:
        """The files a working agent keeps writing, wherever they are now.

        Everything the CLI prints is in the archive. A CLI that prints only its
        final message declares its session files (`_live_files`), which it writes
        turn by turn.
        """
        declared = getattr(self._cli, "_live_files", None)
        return [
            *(path for path in archive.iterdir() if path.is_file()),
            *(declared(context, worktree, env) if declared is not None else ()),
        ]

    async def _ferry_once(
        self,
        state: _FerryState,
        *,
        send_ferry_question: Callable[[str], Awaitable[str]] | None,
        read_ferry_answer: Callable[[str], Awaitable[str | None]] | None,
        now: float,
        next_read: float,
    ) -> bool:
        """One beat's worth of the ferry, fully isolated from liveness.

        Ships the question up the first time its file appears (and only then),
        and polls for the answer on the ferry cadence once a question is in
        flight. Every callable is wrapped: a raise leaves the state where it was
        and the beat still fires — the ferry can improve the round trip or
        degrade to the US1 path, but it can never hang the attempt (FR-009).

        Returns whether an answer poll ran this beat, so the caller throttles the
        next poll to ``ferry_interval_s`` only when a poll actually happened (a
        beat that shipped a question but did not poll keeps the cadence at
        "eligible now"). The two callables are independent: a question ships if a
        sender is wired, an answer polls if a reader is wired — either half may
        be absent (the US1-only path wires neither, and a sender-only path is a
        question that ferries up with no round trip back through the store).
        """
    # Ship the question up the moment its file appears, once.
        if send_ferry_question is not None and state.question_id is None:
            question = state.read_question()
            if question is not None:
                try:
                    state.question_id = await send_ferry_question(question)
                except BaseException:
                    # A failed send is not a hang: the agent keeps polling and
                    # degrades to the US1 path when its window elapses. Leave
                    # `question_id` unset so the next beat tries the send again.
                    pass

    # Poll for the answer on the ferry's own cadence, once a question is up.
        if (
            read_ferry_answer is None
            or state.question_id is None
            or state.answer_written
            or now < next_read
        ):
            return False
        try:
            answer = await read_ferry_answer(state.question_id)
        except BaseException:
            # A failed read is not a hang either: keep polling, keep beating.
            return True
        if answer is not None:
            state.write_answer(answer)
        return True

    async def _reclaim(self, process: asyncio.subprocess.Process) -> None:
        """SIGTERM the agent's process group, then SIGKILL what survives.

        The KILL is sent even when the agent exited politely on TERM: its
        children share the group, outlive it, and go on writing into the node's
        worktree until they are gone (002's gate runner, same reasoning).
        """
        _signal_group(process.pid, signal.SIGTERM)
        with contextlib.suppress(asyncio.TimeoutError, TimeoutError):
            await asyncio.wait_for(process.wait(), timeout=self._cli.grace_s)
        _kill_session(process.pid)
        await process.wait()

    async def _prove_group_dead(self, pgid: int) -> bool:
        """Return whether the whole group is gone after its final signal."""
        deadline = asyncio.get_running_loop().time() + self._cli.grace_s
        while _group_alive(pgid) and asyncio.get_running_loop().time() < deadline:
            await asyncio.sleep(0.01)
        return not _group_alive(pgid)

    async def _finalize_current(
        self,
        process: asyncio.subprocess.Process,
        context: AttemptContext,
        env: Mapping[str, str],
        *,
        bounded_credentials=None,
        termination: str = "unknown",
        scratch_state: dict[str, Any] | None = None,
    ) -> CredentialFinalization:
        """Terminate the current group and prove it dead before a final read."""
        candidate_path = self._candidate_path(context, env)

        async def terminate() -> None:
            await self._reclaim(process)

        async def prove() -> None:
            if not await self._prove_group_dead(process.pid):
                raise CredentialFenceFailure(
                    f"could not prove current process group {process.pid} died"
                )
            if scratch_state is not None:
                scratch_state['process_dead'] = True

        return await finalize_current_candidate(
            terminate,
            prove,
            (lambda candidate: bounded_credentials.finish(candidate, termination=termination,
                provider_rejected=self._bounded_auth_rejected(env)))
            if bounded_credentials is not None else (lambda candidate: candidate),
            candidate_path,
            generation=context.attempt,
            quarantine=getattr(self._cli, "_quarantine_candidate", None),
        )

    def _candidate_path(self, context: AttemptContext, env: Mapping[str, str]) -> Path:
        resolver = getattr(self._cli, "_credential_candidate", None)
        if resolver is None:
            return Path(env.get(ATTEMPT_ARCHIVE_ENV, "."))
        resolved = resolver(context, env)
        return resolved if resolved is not None else Path(env.get(ATTEMPT_ARCHIVE_ENV, "."))

    def _bounded_auth_rejected(self, env: Mapping[str, str]) -> bool:
        return typed_auth_refusal(self._cli._current_evidence(env), self._cli._refusal_markers()) is True

    # -- reap an orphan (R4) --------------------------------------------------

    async def _reap(self, pids: Path) -> None:
        """End the process group a previous run left behind, if it is still there.

        A precaution, not a gate: an unreadable, empty or nonsensical pid file is
        exactly what a worker killed mid-write leaves, and it must not cost the
        node its attempt. `0` is refused explicitly — `killpg(0, …)` means *this*
        process group, which is the worker's own.
        """
        pgid = _read_pgid(pids)
        if pgid is None or not _group_alive(pgid):
            return

        _kill_session(pgid)
        await asyncio.sleep(0.01)
        if _group_alive(pgid):
            raise CredentialFenceFailure(
                f"could not prove previous process group {pgid} died"
            )
        with contextlib.suppress(OSError):
            pids.unlink()

    # -- archive (FR-007) -----------------------------------------------------

    def _archive_session(
        self,
        context: AttemptContext,
        worktree: Path,
        env: Mapping[str, str],
        archive: Path,
    ) -> None:
        """Copy the agent's session transcript in beside `stdout.log`.

        A copy, not a move: the agent's own history stays where it put it. From
        the *child's* `HOME`, because that is the home the transcript was written
        under. An agent that wrote no transcript is not an error — the log is
        still evidence — and neither is a copy that fails: losing the archive
        step to an unwritable disk would cost a finished attempt its
        classification and buy a re-run of the agent.

        Where the transcript lives is per-CLI (`_transcripts`): Claude names one
        file after the session id it was given; Codex names its rollouts after
        ids it generated itself, under a date-keyed tree in `CODEX_HOME` — so
        the archive copies every file the adapter's list names, and invents
        none.
        """
        for source in self._cli._transcripts(context, worktree, env):
            if not source.is_file():
                continue
            with contextlib.suppress(OSError):
                shutil.copy2(source, archive / source.name)


# The first adapter (R6) ------------------------------------------------------


class ClaudeCodeAdapter:
    """`claude -p --dangerously-skip-permissions --model <alias> --session-id <uuid>`.

    The prompt arrives on **stdin**: assembled prompts run to hundreds of
    kilobytes and argv has a limit. The model alias travels from the persona
    registry through argv untouched — this class names no model (constitution
    VII) — and the session id, generated by the workflow with `workflow.uuid4()`,
    is what makes the transcript discoverable afterwards, since Claude Code names
    the file after it.

    `executable` and `grace_s` are constructor arguments for the tests' benefit
    (a stub agent, and a grace short enough to observe): in production nothing
    configures them, and the deadline itself is always the persona registry's
    (FR-010).
    """

    name = "claude-code"

    def __init__(
        self,
        *,
        executable: str = DEFAULT_EXECUTABLE,
        grace_s: float = DEFAULT_GRACE_S,
        backend: AgentBackend | None = None,
    ) -> None:
        self.executable = executable
        self.grace_s = grace_s
        self._backend = backend

    async def run_attempt(
        self,
        context: AttemptContext,
        *,
        factory_root: Path | str,
        heartbeat: Callable[[UsageSnapshot | None], Awaitable[None] | None] | None = None,
        heartbeat_interval_s: float = DEFAULT_HEARTBEAT_INTERVAL_S,
        read_usage: Callable[[], Awaitable[UsageSnapshot]] | None = None,
        poll_interval_s: float = DEFAULT_POLL_INTERVAL_S,
        send_ferry_question: Callable[[str], Awaitable[str]] | None = None,
        read_ferry_answer: Callable[[str], Awaitable[str | None]] | None = None,
        ferry_interval_s: float = DEFAULT_FERRY_INTERVAL_S,
        tell_inert: Callable[[AttemptProgress, int], Awaitable[None]] | None = None,
    ) -> AdapterResult:
        """Run one attempt to its end, whatever that end is.

        The whole body is the shared policy (FR-007): this delegate supplies
        the per-CLI surface to it and answers for nothing else. Returns the
        termination class and the archive directory, and nothing else (D-018).
        Raises `asyncio.CancelledError` on the kill path *after* the group is
        dead and the evidence is archived, so Temporal records the cancellation
        and the workflow still salvages the worktree.
        """
        return await SharedAttemptPolicy(self).run_attempt(
            context,
            factory_root=factory_root,
            heartbeat=heartbeat,
            heartbeat_interval_s=heartbeat_interval_s,
            read_usage=read_usage,
            poll_interval_s=poll_interval_s,
            send_ferry_question=send_ferry_question,
            read_ferry_answer=read_ferry_answer,
            ferry_interval_s=ferry_interval_s,
            tell_inert=tell_inert,
        )
    # -- the per-CLI surface (FR-007) -----------------------------------------

    def _argv(self, context: AttemptContext) -> list[str]:
        """The invocation, as the child receives it (R6).

        A declared effort travels as `--effort <level>` (D-085), on the
        subscription route and from Claude Code's own vocabulary only; anything
        else refuses here, before a child exists, as the registry already does.
        With no declared effort the argv is unchanged and the CLI keeps its own
        default."""
        effort_arguments: list[str] = []
        if context.reasoning_effort is not None:
            if (
                effective_route(context.route, context.agent) != ROUTE_SUBSCRIPTION
                or not isinstance(context.reasoning_effort, str)
                or context.reasoning_effort not in CLAUDE_CODE_EFFORTS
            ):
                raise AdapterError(
                    "declared reasoning effort requires a supported Claude Code subscription setting"
                )
            effort_arguments = ["--effort", context.reasoning_effort]
        return [
            self.executable,
            "-p",
            "--dangerously-skip-permissions",
            "--model",
            context.model_alias,
            *effort_arguments,
            "--session-id",
            context.session_id,
        ]

    def _provider_env(self, env: dict[str, str], context: AttemptContext) -> dict[str, str]:
        """The CLI's own variable name, on top of the constructed environment.

        `attempt_env` (shared policy) builds the proxy URL, the virtual key, the
        per-node `HOME` and the passthrough; the context-window declaration is
        Claude Code's own spelling of the idea (FR-010), and the reply size is
        set here alone, because no other runner takes one."""
        if context.context_window is not None:
            env["CLAUDE_CODE_MAX_CONTEXT_TOKENS"] = str(context.context_window)
        if context.max_output_tokens is not None:
            env["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] = str(context.max_output_tokens)
        return env

    async def _deliver_prompt(self, process: asyncio.subprocess.Process, prompt: str) -> None:
        """Claude Code reads its prompt on stdin: write it and close the pipe."""
        await _feed_prompt(process, prompt)

    def _credential(self, context: AttemptContext) -> CredentialStage:
        """Discover this CLI's credential for the attempt's route.

        Gateway personas need nothing discovered — the attempt's virtual key is
        the credential (constitution V). A subscription-routed attempt runs on
        the operator's own login, whose location is this CLI's convention: the
        search is `discover_subscription_credential`, and whether a found
        credential is still valid is read from the CLI's own expiry format. The
        long-lived token is a credential too, and a host that has it needs no
        login file."""
        if effective_route(context.route, context.agent) != ROUTE_SUBSCRIPTION:
            return CredentialStage(gateway=True)
        # An empty value is no token, here as in `attempt_env`.
        token_configured = bool(os.environ.get(CLAUDE_CODE_OAUTH_TOKEN))
        credential_path = discover_subscription_credential()
        if credential_path is None and token_configured:
            # The token authenticates by itself: `attempt_env` hands it to the
            # child, and the CLI needs no login beside it.
            return CredentialStage(
                gateway=False, token=True, source=CREDENTIAL_SOURCE_OAUTH_TOKEN
            )
        if credential_path is None:
            searched = ", ".join(str(path) for path in _subscription_credential_paths())
            return CredentialStage(
                gateway=False,
                path=None,
                error=(
                    "subscription credential not found: "
                    f"{CLAUDE_CODE_OAUTH_TOKEN} is not set, and no login file exists "
                    f"at any of {searched}. Set {CLAUDE_CODE_OAUTH_TOKEN} to a "
                    "long-lived token from `claude setup-token`, or run `claude auth "
                    "login` on the worker host. The engine container mounts no login "
                    "file, so there only the token works."
                ),
            )
        # US2 FR-007/FR-009: a copied credential whose recorded expiry has
        # passed and that is the only credential available is refused before
        # the sandbox forks. The long-lived token is checked first in
        # `attempt_env`, so if one is configured the file expiry is irrelevant.
        expires_at = _credential_expiry(credential_path)
        expired = (
            expires_at is not None
            and expires_at <= datetime.now(timezone.utc)
            and not token_configured
        )
        # The precedence the env carries is the source the record names:
        # `attempt_env` delivers the token when the worker has one (US1
        # FR-005), else the copy this stage seeds (US3 FR-007).
        return CredentialStage(
            gateway=False,
            path=credential_path,
            expired=expired,
            source=(
                CREDENTIAL_SOURCE_OAUTH_TOKEN
                if token_configured
                else CREDENTIAL_SOURCE_COPIED_CREDENTIALS
            ),
            failure=(
                f"subscription credential expired at {expires_at.isoformat()}: "
                "the copied interactive credential is no longer valid. "
                "Remedies: run `claude auth login` on the worker host, or "
                f"set {CLAUDE_CODE_OAUTH_TOKEN} to a long-lived token from "
                "`claude setup-token`."
            ) if expires_at is not None else None,
        )

    def _seed_home(self, home: Path, credential_path: Path | None, context: AttemptContext | None = None) -> None:
        """Seed the per-node home with what this CLI needs to start (US3 FR-007).

        The context is part of the seam since 155 (FR-003): a CLI whose
        configuration is generated from the attempt's routing needs it; Claude's
        seeding needs only the credential and takes none.
        """
        _seed_node_home(home, credential_path)

    def _transcripts(
        self, context: AttemptContext, worktree: Path, env: Mapping[str, str]
    ) -> list[Path]:
        """The session files this CLI writes, as this CLI spells the location."""
        transcript = session_transcript(context, worktree, env)
        return [transcript] if transcript is not None else []

    def _live_files(
        self, context: AttemptContext, worktree: Path, env: Mapping[str, str]
    ) -> list[Path]:
        """What this CLI writes while it works: its transcript and its subagents'."""
        return [
            path
            for transcript in self._transcripts(context, worktree, env)
            for path in (transcript, *transcript.with_suffix("").rglob("*.jsonl"))
        ]

    def _turn_happened(self, context: AttemptContext, worktree: Path, env: Mapping[str, str]) -> bool:
        """The structural tell that a turn ran (095-US1), as this CLI writes it."""
        return _wrote_session_transcript(context, worktree, env)

    def _refusal_markers(self) -> tuple[str, ...]:
        """stdout markers that mean this CLI refused rather than merely failed.

        Read by the activity layer, which owns interpreting them (FR-012): the
        adapter classifies by process outcome, and these name *why* a non-zero
        exit was a refusal. Measured strings — see each constant."""
        return (
            SUBSCRIPTION_REFUSAL_MARKER,
            EXPIRED_SESSION_REFUSAL_MARKER,
            SESSION_ID_REFUSAL_MARKER,
        )

    def _provider_limit(self, context: AttemptContext, archive: Path) -> ProviderLimit | None:
        """The limit that ended this attempt, from its archived transcript.

        Read by the activity layer, like `_refusal_markers`."""
        return claude_limit(archive / f"{context.session_id}.jsonl")

    def _output_limit(self, context: AttemptContext, archive: Path) -> str:
        """The CLI's own words when a reply too long for its setting ended this
        attempt, else `""`. Read by the activity layer, like `_provider_limit`."""
        return claude_output_limit(archive / f"{context.session_id}.jsonl")


# The second adapter (155-US1, D-018's promise kept) ----------------------------


#: The env var that carries the attempt's virtual key into a Codex launch: the
#: generated `config.toml` names it as the gateway provider's `env_key`, so
#: the key never lands on disk and the CLI reads it from its own env (measured
#: 2026-09-08: unset, the CLI refuses naming it). Every new env name goes on
#: the standing boundary's `--setenv` contract — under bwrap that is the whole
#: env after `--clearenv` — or it never reaches the child.
CODEX_GATEWAY_KEY = "CODEX_GATEWAY_KEY"

#: The env var naming the per-node CODEX_HOME the adapter seeds. The CLI reads
#: it directly (measured: with it set, session files land under it and NOT
#: under `$HOME/.codex`), which is what keeps concurrent nodes' session trees
#: isolated per node the way per-node `HOME`s already are.
CODEX_HOME_ENV = "CODEX_HOME"

#: The provider id the generated `config.toml` declares. A stable local name —
#: the persona's alias names the model, this names the route.
CODEX_GATEWAY_PROVIDER = "ergane-gateway"

#: The provider label the generated `config.toml` carries. Cosmetic to the CLI;
#: named once so the generated file has one spelling.
CODEX_GATEWAY_PROVIDER_NAME = "Ergane LiteLLM gateway"

#: The wire format Codex speaks to the gateway (plan trap 5): P1 proved the
#: proxy serves `/v1/responses`, and the US1 probe then proved the CLI
#: end-to-end on it (2026-09-08, real usage through 0.153.4). `chat`
#: acceptance is unresolved; probe before relying on it.
CODEX_WIRE_API = "responses"

#: The marker that means a Codex run refused the credential — the measured
#: analogue of `SUBSCRIPTION_REFUSAL_MARKER` (155-US2; measured 2026-09-08).
#: Codex prints its refusals on **stderr** with exit 1 — the inverse of Claude
#: Code — and this substring is the stable part across the measured shapes
#: (no credential, invalid gateway key; an unset key yields a different line
#: the key-mint path prevents by construction). When the event stream says
#: nothing of the failure, the marker is looked for in the CLI's stderr file.
CODEX_REFUSAL_MARKER = "unexpected status 401 Unauthorized"

#: The argv flag that disables Codex's own sandbox and approval prompts. The
#: factory's boundary (bwrap, US4) is what confines the node; a Codex CLI told
#: to enforce its read-only default inside it would refuse every write the
#: story needs. "Intended solely for running in environments that are
#: externally sandboxed" — this is that environment.
#:
#: UNANSWERED HAZARD (155-US4-S3, tied to the operator's sandbox-boundary
#: decision, recorded 2026-09-06): whether Codex's own Landlock/seccomp
#: sandbox nests inside the factory's bwrap jail is neither assumed to work
#: nor assumed to fail — deliberately unprobed, because the operator is
#: weighing moving away from bwrap entirely and P4 was deferred rather than
#: answered. What this story relies on is only the outer confinement plus the
#: bypass flag; if the operator replaces bwrap, this record moves with the
#: boundary that supersedes it, and the nesting question must be re-opened
#: there, not silently closed.
CODEX_BYPASS_FLAG = "--dangerously-bypass-approvals-and-sandbox"

#: Codex refuses to run outside a git repository without this flag (measured:
#: "Not inside a trusted directory…", exit 1, stderr). A node worktree is a
#: real git worktree, but a test's fixture is a plain directory; the launch
#: does not depend on which one it is handed.
CODEX_SKIP_GIT_CHECK_FLAG = "--skip-git-repo-check"


class CodexAdapter:
    """`codex exec --model <alias> --dangerously-bypass-approvals-and-sandbox
    --skip-git-repo-check --cd <worktree> -`, prompt on stdin.

    The second CLI behind 154's seam, and the first non-Claude value the
    registry's `agent` axis takes. Everything agent-agnostic is the shared
    policy's; this class supplies only the per-CLI surface, selected by the
    persona's `agent: codex` (154-US3).

    Three measured facts shape it (US1's probe, 2026-09-08, 0.153.4): the
    trailing `-` puts the prompt on stdin (the same delivery Claude's `-p`
    uses, closed by the same `_feed_prompt`); provider routing lives in a
    generated `config.toml` in the per-node `CODEX_HOME` (FR-003, D-048 — no
    control-plane config), declaring the gateway parameterised by the attempt's
    proxy URL with `CODEX_GATEWAY_KEY` as its `env_key`, so the key travels in
    the environment, never on disk; and there is no `--session-id` analogue
    (trap 4, measured) — Codex generates its own id, the workflow's id names
    the archive and nothing the CLI receives, and the turn probe is the
    rollout tree's existence, not one known filename.
    """

    name = "codex"

    output_policy = InvocationOutputPolicy.SEPARATE
    raw_events_name = CODEX_EVENTS_NAME
    raw_stderr_name = CODEX_STDERR_NAME
    raw_status_name = CODEX_RAW_STATUS_NAME

    def __init__(
        self,
        *,
        executable: str = "codex",
        grace_s: float = DEFAULT_GRACE_S,
        backend: AgentBackend | None = None,
    ) -> None:
        self.executable = executable
        self.grace_s = grace_s
        self._backend = backend

    async def run_attempt(
        self,
        context: AttemptContext,
        *,
        factory_root: Path | str,
        heartbeat: Callable[[UsageSnapshot | None], Awaitable[None] | None] | None = None,
        heartbeat_interval_s: float = DEFAULT_HEARTBEAT_INTERVAL_S,
        read_usage: Callable[[], Awaitable[UsageSnapshot]] | None = None,
        poll_interval_s: float = DEFAULT_POLL_INTERVAL_S,
        send_ferry_question: Callable[[str], Awaitable[str]] | None = None,
        read_ferry_answer: Callable[[str], Awaitable[str | None]] | None = None,
        ferry_interval_s: float = DEFAULT_FERRY_INTERVAL_S,
        tell_inert: Callable[[AttemptProgress, int], Awaitable[None]] | None = None,
    ) -> AdapterResult:
        """Run one attempt to its end, whatever that end is.

        The whole body is the shared policy (FR-007): this delegate supplies
        the per-CLI surface to it and answers for nothing else.
        """
        return await SharedAttemptPolicy(self).run_attempt(
            context,
            factory_root=factory_root,
            heartbeat=heartbeat,
            heartbeat_interval_s=heartbeat_interval_s,
            read_usage=read_usage,
            poll_interval_s=poll_interval_s,
            send_ferry_question=send_ferry_question,
            read_ferry_answer=read_ferry_answer,
            ferry_interval_s=ferry_interval_s,
            tell_inert=tell_inert,
        )

    # -- the per-CLI surface (FR-007) -----------------------------------------

    def _argv(self, context: AttemptContext) -> list[str]:
        """The invocation, as the child receives it (FR-004).

        `exec` for non-interactive, `--json` for the machine-readable stream,
        `-` for the stdin prompt, `--model` for
        the persona's alias, the bypass flag because the factory's boundary is
        the confinement, `--skip-git-repo-check` because repository shape is
        not the factory's contract, and `--cd` for the node worktree."""
        effort_arguments: list[str] = []
        if context.reasoning_effort is not None:
            from factory.verify.codex_judge import EFFORTS

            if (
                effective_route(context.route, context.agent) != ROUTE_SUBSCRIPTION
                or not isinstance(context.reasoning_effort, str)
                or context.reasoning_effort not in EFFORTS
            ):
                raise AdapterError("declared reasoning effort requires a supported Codex subscription setting")
            effort_arguments = ["-c", f"model_reasoning_effort={json.dumps(context.reasoning_effort)}"]
        return [
            self.executable,
            "exec",
            "--json",
            *effort_arguments,
            "--model",
            context.model_alias,
            CODEX_BYPASS_FLAG,
            CODEX_SKIP_GIT_CHECK_FLAG,
            "--cd",
            str(Path(context.worktree_path).resolve()),
            "-",
        ]

    def _provider_env(self, env: dict[str, str], context: AttemptContext) -> dict[str, str]:
        """The CLI's own variable names, on top of the constructed environment.

        The gateway key `attempt_env` already built is *renamed* here, not
        re-read from the context: the credential's one assembly site stays
        `attempt_env`, and this seam only re-spells it the way the generated
        `config.toml` names it. `CODEX_HOME` points at the seeded per-node
        home — canonicalised to the absolute location the declaration already
        names, because the child is about to change directory into the node
        worktree and a relative value would re-resolve there (164 FR-001);
        Claude's variables are dropped — a Codex child has no use for a
        credential pair its config never consults.
        """
        key = env.pop("ANTHROPIC_AUTH_TOKEN", None)
        if key is not None:
            env[CODEX_GATEWAY_KEY] = key
        env.pop("ANTHROPIC_BASE_URL", None)
        env.pop("CLAUDE_CODE_MAX_CONTEXT_TOKENS", None)
        env[CODEX_HOME_ENV] = str(resolve_codex_home(context.home_path))
        return env

    async def _deliver_prompt(self, process: asyncio.subprocess.Process, prompt: str) -> None:
        """`codex exec -` reads its prompt on stdin: write it and close the pipe."""
        await _feed_prompt(process, prompt)

    def _credential(self, context: AttemptContext) -> CredentialStage:
        """Discover this CLI's credential for the attempt's route.

        Gateway personas need nothing discovered — the attempt's virtual key is
        the credential (constitution V), travelling in the env the generated
        config names. A subscription persona runs on the credential the worker
        declares: the owner's newest committed generation, or the bootstrap file
        before the first one. With no declaration the launch is refused by name.
        The login in the operator's `~/.codex` or `$CODEX_HOME` is never looked
        for (D-137, constitution XI): a node that refreshed a copy of it could sign
        the operator out."""
        if effective_route(context.route, context.agent) != ROUTE_SUBSCRIPTION:
            return CredentialStage(gateway=True)
        from factory.supervision.units import (
            CODEX_BOOTSTRAP_SOURCE_ENV,
            CODEX_OWNER_PATH_ENV,
            codex_owner_credential_path,
            undeclared_codex_owner,
        )

        undeclared = undeclared_codex_owner()
        if undeclared is not None:
            return CredentialStage(gateway=False, path=None, error=undeclared)
        credential_path = codex_owner_credential_path(
            Path(os.environ[CODEX_OWNER_PATH_ENV])
        )
        if credential_path is None:
            credential_path = Path(os.environ[CODEX_BOOTSTRAP_SOURCE_ENV])
        validation = validate_codex_credential(
            CredentialDeclaration(
                owner_id="codex-factory",
                source_path=credential_path,
                generation=1,
            ),
            now=datetime.now(timezone.utc),
        )
        if not validation.admitted:
            return CredentialStage(
                gateway=False,
                path=None,
                error=validation.refusal,
            )
        return CredentialStage(
            gateway=False,
            path=credential_path,
            source=(
                credential_provenance_json(validation.provenance)
                if validation.provenance is not None
                else None
            ),
        )

    def _seed_home(
        self, home: Path, credential_path: Path | None, context: AttemptContext | None = None
    ) -> None:
        """Seed the per-node home: git identity plus the route's own config.

        The git identity is seeded the way Claude's is (FR-005). The route
        decides the rest (FR-003 vs FR-006): a gateway attempt gets the
        generated `config.toml` declaring the gateway provider, parameterised
        by the proxy URL with the key left to `env_key`; a subscription attempt
        gets the discovered `auth.json` copied into the per-node CODEX_HOME and
        no provider config at all — the CLI's own default provider reads that
        file, and a gateway declaration whose `env_key` names a variable the
        subscription never sets would refuse the launch (measured, US2
        evidence shape 2)."""
        # The git identity is seeded on both routes (FR-005): salvage owns
        # every Codex commit, whichever credential produced it. `None` for the
        # credential — `_seed_node_home`'s copy is Claude's placement, and an
        # auth.json under `.claude/` is a file no Codex CLI reads.
        _seed_node_home(home, None)
        # 164 FR-003: seeding, child execution, turn detection and archiving
        # agree on one identity — the absolute child-facing home, at this
        # seeding boundary before any cwd change. Seeding at the canonical
        # location is what makes the directory the child's canonicalised
        # CODEX_HOME names already exist.
        seed_target = resolve_codex_home(home)
        if context is not None and (
            effective_route(context.route, context.agent) != ROUTE_SUBSCRIPTION
        ):
            _seed_codex_config(seed_target, context)
            return
        elif credential_path is not None:
            with contextlib.suppress(FileNotFoundError):
                (seed_target / "config.toml").unlink()
            target = seed_target / "auth.json"
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(credential_path, target)
            target.chmod(0o600)

    def _transcripts(
        self, context: AttemptContext, worktree: Path, env: Mapping[str, str]
    ) -> list[Path]:
        """The session files this CLI writes, as this CLI spells the location.

        Codex names its rollouts after ids it generated itself (trap 4,
        measured), under a date-keyed tree in `CODEX_HOME`. Only a rollout whose
        decoded identity matches the current attempt's stream may be archived."""
        current = self._current_thread(env)
        if current is None:
            return []
        return [
            path
            for path in _codex_rollouts(env)
            if self._rollout_thread(path) == current
        ]

    def _credential_candidate(
        self, context: AttemptContext, env: Mapping[str, str] | None = None
    ) -> Path:
        """The route-specific file whose bytes may only be read after fencing."""
        codex_home = codex_home_path(context.home_path)
        if effective_route(context.route, context.agent) != ROUTE_SUBSCRIPTION:
            return codex_home / "config.toml"
        return codex_home / "auth.json"

    def _quarantine_candidate(self, candidate: object) -> None:
        path = getattr(candidate, "path")
        quarantine = path.parent / "quarantine" / str(getattr(candidate, "generation"))
        quarantine.mkdir(mode=0o700, parents=True, exist_ok=True)
        target = quarantine / path.name
        suffix = 1
        while target.exists():
            target = quarantine / f"{path.name}.{suffix}"
            suffix += 1
        path.replace(target)

    def _archive_final_message(
        self, env: Mapping[str, str], archive: Path
    ) -> None:
        """Keep neutral consumers on plain text: the last agent message only.

        A stream that never decoded as JSONL can still carry the legacy plain
        CLI output; preserving that value keeps the older adapter contracts
        readable without publishing a valid raw Codex event stream.
        """
        try:
            evidence = self._current_evidence(env)
            plain_log = archive / STDOUT_LOG_NAME
            legacy_raw = (archive / CODEX_EVENTS_NAME).read_bytes()
            if evidence.final_message is not None:
                plain_log.write_text(f"{evidence.final_message.text}\n", encoding="utf-8")
            elif any(reason.code == INVALID_JSON for reason in evidence.reasons) and (
                evidence.thread_id is None and b'"type"' not in legacy_raw
            ):
                plain_log.write_bytes(legacy_raw)
        except (AttributeError, OSError):
            pass

    def _turn_happened(self, context: AttemptContext, worktree: Path, env: Mapping[str, str]) -> bool:
        """The structural tell that a turn ran (095-US1), as Codex writes it.

        The current JSONL stream, not the rollout tree, decides whether model-
        authored activity occurred. Startup bookkeeping and diagnostic errors
        do not become evidence of a turn (US2 FR-006)."""
        return self._current_evidence(env).agent_took_a_turn

    def _current_evidence(self, env: Mapping[str, str]):
        archive = env.get(ATTEMPT_ARCHIVE_ENV)
        if not archive:
            return decode_codex_events(())
        try:
            raw = (Path(archive) / CODEX_EVENTS_NAME).read_bytes()
        except OSError:
            return decode_codex_events(())
        return decode_codex_events(raw.splitlines(keepends=True))

    def _current_thread(self, env: Mapping[str, str]) -> str | None:
        return self._current_evidence(env).thread_id

    def _rollout_thread(self, path: Path) -> str | None:
        try:
            return decode_codex_events(path.read_bytes().splitlines(keepends=True)).thread_id
        except OSError:
            return None

    def _refusal_markers(self) -> tuple[str, ...]:
        """Markers that mean this CLI refused rather than merely failed.

        Measured on stderr with exit 1 (the inverse of Claude Code), which this
        CLI's archive keeps in a file of its own, so the marker is matched there
        and in the typed events. See `CODEX_REFUSAL_MARKER`."""
        return (CODEX_REFUSAL_MARKER,)

    def _provider_limit(self, context: AttemptContext, archive: Path) -> ProviderLimit | None:
        """The limit that ended this attempt, from its thread's own rollout.

        Read in the node's `CODEX_HOME`, by the thread id Codex puts in the file
        name: the event stream carries the refusal only as a sentence. A command
        or an edit is an answer too, though neither is an agent message."""
        evidence = self._current_evidence({ATTEMPT_ARCHIVE_ENV: str(archive)})
        if not evidence.thread_id:
            return None
        answered = bool(
            evidence.agent_messages or evidence.command_outputs
            or evidence.file_changes or evidence.reasoning
        )
        env = {CODEX_HOME_ENV: str(resolve_codex_home(context.home_path))}
        for rollout in _codex_rollouts(env):
            if rollout.stem.endswith(f"-{evidence.thread_id}"):
                return codex_limit(rollout, answered=answered)
        return None


def codex_home_path(home_path: Path | str) -> Path:
    """The per-node CODEX_HOME: `<node home>/.codex` (FR-003)."""
    return Path(home_path) / ".codex"


def resolve_codex_home(home_path: Path | str) -> Path:
    """The child-facing CODEX_HOME: the declared per-node home, absolute.

    The workflow declares the per-node home with the *relative* runtime root
    it resolves against the worker's working directory (`home_path(
    DEFAULT_RUNTIME_ROOT, …)` is `.ergane/homes/<epic>/<node>`), and the
    activity seeds that directory there. The child then changes directory
    into the node worktree — a relative CODEX_HOME would re-resolve against
    the worktree and name a directory that does not exist (the 164 incident:
    four 131/147 launches refused with `CODEX_HOME points to
    ".ergane/homes/…", but that path does not exist`).

    This is the one canonicalisation point, on the adapter's activity-side
    preparation path (FR-001): the seeded directory is *identified*, not
    relocated — the absolute location is the one the relative declaration
    already named. It derives nothing from the child worktree, the operator's
    HOME, the checkout branch, an environment override or any other fallback
    (constitution IX): an already-absolute home resolves to itself, and an
    absent base is refused by name rather than guessed at.

    Kept beside `codex_home_path` and used by every consumer of the
    identity — `_provider_env`, `_seed_home`, and through the constructed
    env `_codex_rollouts` (FR-003) — so seeding, child execution, turn
    detection and archiving agree on one identity.
    """
    declared = Path(home_path)
    if declared.is_absolute():
        return codex_home_path(declared)
    root = Path.cwd() / declared
    return codex_home_path(root.resolve())


def _seed_codex_config(codex_home: Path, context: AttemptContext) -> None:
    """Write the generated `config.toml` declaring the gateway (FR-003).

    Provider routing belongs in this file — never in any `[[llm.persona]]`-style
    control-plane config (D-048) — and it is parameterised by the attempt's
    proxy URL alone: the key is named by `env_key` and travels in the
    environment, so no credential is written to disk twice.
    """
    codex_home.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(FileNotFoundError):
        (codex_home / "auth.json").unlink()
    config = (
        f'model_provider = "{CODEX_GATEWAY_PROVIDER}"\n'
        "\n"
        f"[model_providers.{CODEX_GATEWAY_PROVIDER}]\n"
        f'name = "{CODEX_GATEWAY_PROVIDER_NAME}"\n'
        f'base_url = "{context.proxy_url}/v1"\n'
        f'env_key = "{CODEX_GATEWAY_KEY}"\n'
        f'wire_api = "{CODEX_WIRE_API}"\n'
    )
    (codex_home / "config.toml").write_text(config, encoding="utf-8")


def _codex_rollouts(env: Mapping[str, str]) -> list[Path]:
    """Every rollout file this attempt's CODEX_HOME could hold.

    The tree is date-keyed (`sessions/<YYYY>/<MM>/<DD>/rollout-*.jsonl`) and
    the file names carry ids Codex generated itself, so the probe is the tree,
    not one known name. Sorted for a deterministic archive order.
    """
    codex_home = env.get(CODEX_HOME_ENV)
    if not codex_home:
        return []
    sessions = Path(codex_home) / "sessions"
    if not sessions.is_dir():
        return []
    try:
        return sorted(sessions.rglob("rollout-*.jsonl"))
    except OSError:
        # An unreadable tree answers "nothing found": the archive step then
        # copies nothing (the log is still evidence) and the turn probe
        # answers no — an unreadable CODEX_HOME means the launch itself failed
        # to write anything, which is the fact being reported.
        return []


class AntigravityAdapter:
    """`agy -p= --input-format stream-json --output-format stream-json --model
    <alias> --dangerously-skip-permissions --disable-slash-commands
    --print-timeout 0s`, the prompt on stdin as one stream-json user message.

    The third CLI behind the seam (275, D-089), selected by `agent:
    antigravity`. It has one route, `subscription`, and it is the first runner
    whose credential the factory never sees: `agy` reads its login from the
    desktop keyring over the session bus, so the per-node home holds nothing
    but the git identity and the environment holds no credential variable.

    Everything agent-agnostic is the shared policy's. What this class adds is
    the run's evidence (275-US2): the stream is archived as `agy` wrote it,
    under the runner's own names; a turn is an `agent_response` or `tool`
    step; and because `agy` exits 0 on every outcome, the result's status, not
    the exit status, is what says whether the attempt completed.
    """

    name = ANTIGRAVITY_AGENT

    output_policy = InvocationOutputPolicy.SEPARATE
    raw_events_name = "antigravity-events.jsonl"
    raw_stderr_name = "antigravity-stderr.log"
    raw_status_name = "antigravity-raw-status.json"

    #: The login is the desktop keyring, on the session bus. A sandbox has no
    #: bus, so a sandboxed attempt is given one through a proxy (275-US3).
    needs_keyring_bus = True

    def __init__(
        self,
        *,
        executable: str = ANTIGRAVITY_EXECUTABLE,
        grace_s: float = DEFAULT_GRACE_S,
        backend: AgentBackend | None = None,
    ) -> None:
        self.executable = executable
        self.grace_s = grace_s
        self._backend = backend

    async def run_attempt(
        self,
        context: AttemptContext,
        *,
        factory_root: Path | str,
        heartbeat: Callable[[UsageSnapshot | None], Awaitable[None] | None] | None = None,
        heartbeat_interval_s: float = DEFAULT_HEARTBEAT_INTERVAL_S,
        read_usage: Callable[[], Awaitable[UsageSnapshot]] | None = None,
        poll_interval_s: float = DEFAULT_POLL_INTERVAL_S,
        send_ferry_question: Callable[[str], Awaitable[str]] | None = None,
        read_ferry_answer: Callable[[str], Awaitable[str | None]] | None = None,
        ferry_interval_s: float = DEFAULT_FERRY_INTERVAL_S,
        tell_inert: Callable[[AttemptProgress, int], Awaitable[None]] | None = None,
    ) -> AdapterResult:
        """Run one attempt to its end, whatever that end is.

        The whole body is the shared policy (FR-007): this delegate supplies
        the per-CLI surface to it and answers for nothing else.
        """
        return await SharedAttemptPolicy(self).run_attempt(
            context,
            factory_root=factory_root,
            heartbeat=heartbeat,
            heartbeat_interval_s=heartbeat_interval_s,
            read_usage=read_usage,
            poll_interval_s=poll_interval_s,
            send_ferry_question=send_ferry_question,
            read_ferry_answer=read_ferry_answer,
            ferry_interval_s=ferry_interval_s,
            tell_inert=tell_inert,
        )

    # -- the per-CLI surface (FR-007) -----------------------------------------

    def _argv(self, context: AttemptContext) -> list[str]:
        """The invocation, as the child receives it (275-US1-S6).

        A declared effort travels as `--effort <level>` straight after the
        model, from the five levels `agy` takes; anything else refuses here,
        before a child exists, as the registry already does. The prompt is
        never in it: it arrives on stdin (`_deliver_prompt`)."""
        effort: list[str] = []
        if context.reasoning_effort is not None:
            if (
                effective_route(context.route, context.agent) != ROUTE_SUBSCRIPTION
                or not isinstance(context.reasoning_effort, str)
                or context.reasoning_effort not in ANTIGRAVITY_EFFORTS
            ):
                raise AdapterError(
                    "declared reasoning effort requires a supported Antigravity "
                    "subscription setting"
                )
            effort = ["--effort", context.reasoning_effort]
        return [
            self.executable,
            "-p=",
            "--input-format",
            "stream-json",
            "--output-format",
            "stream-json",
            "--model",
            context.model_alias,
            *effort,
            "--dangerously-skip-permissions",
            "--disable-slash-commands",
            "--print-timeout",
            "0s",
        ]

    def _provider_env(self, env: dict[str, str], context: AttemptContext) -> dict[str, str]:
        """Drop every other runner's variable; the runner adds none.

        `agy` reads its login from the desktop keyring, so the environment it
        receives is `HOME`, the passthrough and the archive directory — no
        Anthropic pair, no Claude token or context window, no gateway key. The
        variables are removed rather than never added because `attempt_env` is
        shared and keeps its one assembly site (constitution IX)."""
        env.pop("ANTHROPIC_AUTH_TOKEN", None)
        env.pop("ANTHROPIC_BASE_URL", None)
        env.pop("CLAUDE_CODE_MAX_CONTEXT_TOKENS", None)
        env.pop(CLAUDE_CODE_OAUTH_TOKEN, None)
        return env

    async def _deliver_prompt(self, process: asyncio.subprocess.Process, prompt: str) -> None:
        """`agy` reads stream-json on stdin: one user message, then end of input."""
        await _feed_prompt(
            process, json.dumps({"event": "user", "message": {"content": prompt}}) + "\n"
        )

    def _credential(self, context: AttemptContext) -> CredentialStage:
        """Discover this CLI's credential for the attempt's route.

        Nothing to discover and nothing to copy: `agy` fetches its own login
        from the desktop keyring, so the stage declares a keyring and carries
        no path. A missing login is not known here — it is the runner's
        refusal, which the attempt records (275-US2)."""
        return CredentialStage(
            gateway=False,
            path=None,
            keyring=True,
            source="desktop keyring over the session bus",
        )

    def _seed_home(
        self, home: Path, credential_path: Path | None, context: AttemptContext | None = None
    ) -> None:
        """Seed the per-node home with the git identity and nothing else.

        There is no credential to place (FR-004): the runner's login stays in
        the desktop keyring, which the factory never reads or copies."""
        _seed_node_home(home, None)

    def _transcripts(
        self, context: AttemptContext, worktree: Path, env: Mapping[str, str]
    ) -> list[Path]:
        """No session file is archived: `agy` keeps its own elsewhere, and the
        stream it prints is the attempt's evidence."""
        return []

    def _antigravity_events(self, env: Mapping[str, str]) -> list[dict[str, Any]]:
        """This attempt's stream, as JSON objects, in the order `agy` wrote it.

        The archive comes from `env[ATTEMPT_ARCHIVE_ENV]`. The file is split
        into lines as bytes and each line is decoded on its own, so one line
        the CLI wrote malformed or truncated is skipped, and the attempt
        keeps the evidence around it. Unreadable or absent is an empty list:
        the launch then produced no stream, which is the fact being reported.
        """
        archive = env.get(ATTEMPT_ARCHIVE_ENV)
        if not archive:
            return []
        try:
            raw = (Path(archive) / self.raw_events_name).read_bytes()
        except OSError:
            return []
        events: list[dict[str, Any]] = []
        for line in raw.splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if isinstance(event, dict):
                events.append(event)
        return events

    def _last_result(self, env: Mapping[str, str]) -> dict[str, Any] | None:
        """The `result` payload of the stream's last `result` event, if any."""
        for event in reversed(self._antigravity_events(env)):
            if event.get("type") == "result" and isinstance(event.get("result"), dict):
                return event["result"]
        return None

    def _archive_final_message(
        self, env: Mapping[str, str], archive: Path
    ) -> None:
        """The result's response, as plain text, for the readers of `stdout.log`.

        Nothing is written when the stream holds no `result`: there is no
        final message to publish, and the raw stream stays the evidence. A
        write that fails is not an attempt's failure — the stream is already
        archived, and losing a finished attempt over an unwritable log is the
        trade `_archive_session` refuses."""
        result = self._last_result(env)
        if result is None or not isinstance(result.get("response"), str):
            return
        with contextlib.suppress(OSError):
            (archive / STDOUT_LOG_NAME).write_text(f"{result['response']}\n", encoding="utf-8")

    def _turn_happened(self, context: AttemptContext, worktree: Path, env: Mapping[str, str]) -> bool:
        """The structural tell that a turn ran (095-US1), as `agy` writes it.

        A `step_update` whose `step_type` is `agent_response` or `tool` is
        model-authored work. The `init` event and `user_input` steps are
        startup bookkeeping and the prompt coming back, and are no turn."""
        for event in self._antigravity_events(env):
            step = event.get("step_update")
            if (
                event.get("type") == "step_update"
                and isinstance(step, dict)
                and step.get("step_type") in ("agent_response", "tool")
            ):
                return True
        return False

    def _result_unsuccessful(self, env: Mapping[str, str]) -> bool:
        """Whether the stream says this attempt did not succeed.

        `agy` exits 0 after a failed result, a cancelled one, and even a
        missing login, so an exit status of 0 is no evidence of success. A
        stream with no `result`, or whose last `result` is not `SUCCESS`, did
        not complete (275-US2 FR-008)."""
        result = self._last_result(env)
        return result is None or result.get("status") != "SUCCESS"

    def _refusal_markers(self) -> tuple[str, ...]:
        """The marker that means `agy` refused the login rather than merely
        failed. It exits 0 on every outcome, so the marker is read with the
        result's status, never an exit status (275-US2)."""
        return ("Authentication required",)


_ADAPTERS: dict[str, type[Any]] = {
    ClaudeCodeAdapter.name: ClaudeCodeAdapter,
    CodexAdapter.name: CodexAdapter,
    AntigravityAdapter.name: AntigravityAdapter,
}

# the pre-agent failure, classified structurally (095-US1) ---------------------


def session_transcript(
    context: AttemptContext, worktree: Path, env: Mapping[str, str]
) -> Path | None:
    """Where Claude Code writes this attempt's session transcript, or `None`.

    One definition, two readers (the archive step copies it, the classifier
    asks whether it exists). Since 155 this is one CLI's convention among
    several: where a session transcript lives is per-CLI (`CodexAdapter` names
    its own through `_transcripts`), and the shared policy never spells a
    per-CLI path itself.
    """
    home = env.get("HOME")
    if not home:
        return None
    return (
        Path(home)
        / ".claude"
        / "projects"
        / project_dir_name(worktree)
        / f"{context.session_id}.jsonl"
    )


def _wrote_session_transcript(
    context: AttemptContext, worktree: Path, env: Mapping[str, str]
) -> bool:
    """Whether the agent took a turn — the structural fact, read at exit.

    The CLI writes its session file on the first turn, so this is "did a token
    ever exist", asked without reading a word the agent said. A path that cannot
    be read answers *yes*: an unreadable disk is not evidence that no agent ran,
    and `AGENT_ERROR` is the classification that changes nothing.
    """
    try:
        transcript = session_transcript(context, worktree, env)
        return transcript is None or transcript.is_file()
    except OSError:
        return True


def _failure_class(
    *, elapsed_s: float, agent_took_a_turn: Callable[[], bool] | None
) -> Termination:
    """Which failure a non-zero exit was: the story's, or the environment's.

    Two structural facts and no message (plan trap 1). A process that ran longer
    than `PRE_AGENT_WINDOW_S` did more than fail to start, whatever the
    transcript convention says today; a process that wrote no session transcript
    produced no token, prepared no worktree, and attempted nothing of the story.
    Only both together are the pre-agent class.

    `agent_took_a_turn` is optional so a caller that cannot answer the question
    gets exactly today's behaviour rather than a guess, and a probe that raises
    is the caller's to isolate — this function is total by construction.
    """
    if agent_took_a_turn is None or elapsed_s >= PRE_AGENT_WINDOW_S:
        return Termination.AGENT_ERROR
    return (
        Termination.AGENT_ERROR
        if agent_took_a_turn()
        else Termination.PRE_AGENT_FAILURE
    )


# stdin, pids, signals --------------------------------------------------------


async def _feed_prompt(process: asyncio.subprocess.Process, prompt: str) -> None:
    """Write the prompt and close the pipe — the close is what ends the agent's read.

    Its own task because a child that never drains stdin would otherwise block
    the launch itself, and the deadline exists precisely for agents that
    misbehave. A pipe that breaks first (an agent that exited early) is that
    agent's exit status to report, not an exception to raise over it.
    """
    stdin = process.stdin
    if stdin is None:  # pragma: no cover - stdin is always a pipe here
        return
    try:
        stdin.write(prompt.encode("utf-8"))
        await stdin.drain()
    except (BrokenPipeError, ConnectionResetError):
        pass
    finally:
        with contextlib.suppress(BrokenPipeError, ConnectionResetError, OSError):
            stdin.close()


async def _stop_feeding(feeder: asyncio.Future[None]) -> None:
    """Let the writer finish, or cancel it if the agent is already gone."""
    feeder.cancel()
    with contextlib.suppress(asyncio.CancelledError, BrokenPipeError, OSError):
        await feeder


def _write_pid_file(pids: Path, pgid: int) -> None:
    """Record this attempt's process group, for whoever runs next (R4).

    The child is a session leader (`start_new_session`), so its pid *is* its
    group id — and the group is what has to die, since the agent's children are
    the half that outlives it.
    """
    pids.parent.mkdir(parents=True, exist_ok=True)
    pids.write_text(f"{pgid}\n", encoding="utf-8")


def _clear_pid_file(pids: Path, *, expected_pgid: int | None = None) -> None:
    """Drop the file on the way out: a stale pid is a reap of somebody else."""
    with contextlib.suppress(OSError):
        if expected_pgid is not None and _read_pgid(pids) != expected_pgid:
            return
        pids.unlink(missing_ok=True)


def _read_pgid(pids: Path) -> int | None:
    """The process group a previous run recorded, or None if there is not a usable one."""
    try:
        recorded = int(pids.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None
    if recorded <= 0 or recorded == os.getpgid(0):
        return None
    return recorded


def _group_alive(pgid: int) -> bool:
    """Whether a non-zombie member of the process group remains."""
    return bool(_session_groups(pgid))


def _session_groups(leader: int) -> set[int]:
    """The process groups of everything still running in the session `leader` began.

    More than its own group: `timeout` moves itself and its command to a new one,
    and so does a shell with job control.
    """
    groups: set[int] = set()
    if leader <= 0:
        return groups
    for process_directory in Path("/proc").glob("[0-9]*"):
        try:
            fields = (process_directory / "stat").read_text(encoding="utf-8").rsplit(")", 1)
            if len(fields) != 2:
                continue
            numbers = fields[1].split()
            if len(numbers) < 4 or int(numbers[3]) != leader:
                continue
            if numbers[0] != "Z":
                groups.add(int(numbers[2]))
        except (OSError, ValueError):
            continue
    return groups


def _kill_session(leader: int) -> None:
    """SIGKILL the group `leader` heads, then whatever left it for a group of its own."""
    _signal_group(leader, signal.SIGKILL)
    for group in _session_groups(leader) - {leader}:
        _signal_group(group, signal.SIGKILL)


def _signal_group(pgid: int, sig: int) -> None:
    """Signal a whole process group, tolerating one that has already gone.

    An empty group is the expected outcome of the second signal, not an error.
    """
    if pgid <= 0:
        return
    with contextlib.suppress(ProcessLookupError, PermissionError, OSError):
        os.killpg(pgid, sig)
