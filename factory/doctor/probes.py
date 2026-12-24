"""Deterministic probes for the factory's known incident classes.

Each probe is a thin gather (impure: may touch proxy, Temporal, git, fs) and a
pure evaluation (snapshot dataclass in, findings out). The module-level
`REGISTRY` is what the `check` driver iterates: adding a probe is appending to
this list; no driver code changes.

Probes are read-only detectors. They never delete proxy keys, prune worktrees,
restart workers, or otherwise mutate factory state (FR-011). Snapshots carry
aliases and hashes only; key values never enter a probe's judgment or evidence.
"""

from __future__ import annotations

import asyncio
import importlib.metadata
import json
import os
import re
import sqlite3
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol, Sequence
from urllib.parse import urlsplit
from urllib.request import url2pathname

from factory.attestation.journal import ERGANE_JOURNAL_PATH_ENV, FACTORY_JOURNAL_PATH_ENV
from factory.doctor.models import Finding, Severity, Status
from factory.env import (
    ERGANE_LEDGER_PATH_ENV,
    ERGANE_ROOT_ENV,
    ERGANE_VERIFICATION_DB_PATH_ENV,
    FACTORY_LEDGER_PATH_ENV,
    FACTORY_VERIFICATION_DB_PATH_ENV,
    resolve_env_path,
)
from factory.usage.litellm_client import LiteLLMClient, LiteLLMError
from factory.workgraph.cli import workflow_id
from factory.workgraph.worktree import (
    LEGACY_FACTORY_ROOT,
    resolve_factory_root,
    worktree_path,
)

#: The default specs corpus the production roadmap scheduler watches.  Tests
#: and other deployments can override with `ERGANE_SPECS_ROOT`.
DEFAULT_SPECS_ROOT = "/srv/factory/ergane/specs"


class ServiceNotAnswering(Exception):
    """A probe's dependency would not answer — the probe is skipped, not silent."""

    def __init__(self, service: str, *, reason: str | None = None) -> None:
        super().__init__(f"{service} is not answering" + (f": {reason}" if reason else ""))
        self.service = service


@dataclass(frozen=True)
class FindingReport:
    """What a probe's pure evaluation emits before it becomes a store Finding."""

    key: str
    category: str
    severity: Severity
    summary: str
    refs: list[str]
    notes: str | None = None

    def to_finding(self, *, source: str) -> Finding:
        """Materialise as an open finding with source set by the caller."""
        return Finding(
            key=self.key,
            category=self.category,
            severity=self.severity,
            status=Status.OPEN,
            summary=self.summary,
            refs=list(self.refs),
            notes=self.notes,
            source=source,
            occurrences=1,
            first_seen="",
            last_seen="",
            promoted_spec=None,
            resolved_at=None,
            resolution=None,
        )


class Probe(Protocol):
    """One detector: a name, a thin gather, and a pure evaluation."""

    name: str

    def gather(self) -> Any: ...
    def evaluate(self, snapshot: Any) -> list[FindingReport]: ...


# --- snapshot dataclasses ------------------------------------------------------


@dataclass(frozen=True)
class KeyListSnapshot:
    """The orphaned-key probe's snapshot."""

    aliases: set[str]
    closed_epic_ids: set[str]


@dataclass(frozen=True)
class WorkerSnapshot:
    """The stale-worker probe's snapshot.

    The timestamp is when the running code last changed. In a checkout that is a
    commit, which the sha names; in an installation it is the install, and
    `installed_package` names the distribution instead.
    """

    worker_pid: int | None
    worker_start_timestamp: int | None
    newest_factory_commit_timestamp: int | None
    newest_factory_commit_sha: str | None
    installed_package: str | None = None


@dataclass(frozen=True)
class WorktreeSnapshot:
    """The stale-worktree probe's snapshot."""

    worktrees: list[Path]
    closed_epic_ids: set[str]


@dataclass(frozen=True)
class StoreIntegritySnapshot:
    """The store-integrity probe's snapshot."""

    stores: list[tuple[Path, str]]
    #: What each path is the store of. A path with no entry is called by its stem.
    names: dict[Path, str] = field(default_factory=dict)


@dataclass(frozen=True)
class EpicWedgeSnapshot:
    """The epic-wedge probe's snapshot: the open epics whose workflow task fails."""

    workflow_ids: tuple[str, ...]


@dataclass(frozen=True)
class RoadmapWedgeSnapshot:
    """The roadmap-wedge probe's snapshot."""

    specs_root: str
    workflow_id: str | None
    wedged: bool
    error_message: str | None = None


# --- helpers ------------------------------------------------------------------


#: Epic ids are dotted slugs like `015-factory-doctor`. We look for an alias
#: whose first colon-separated segment names a closed epic.
_ALIAS_EPIC_RE = re.compile(r"^([^:]+):")

#: A worker is the module invocation, whatever the interpreter is called: it runs
#: as `.venv/bin/python3 -m factory.worker`, which a pattern hardcoding `python`
#: never matched, so the stale-worker finding could not fire. Anchored at the
#: start of the command line on purpose — the shell that *launched* the worker
#: still carries the whole invocation in its own `-c` argument, and an unanchored
#: match happily returns that wrapper's pid instead of the worker's.
_WORKER_CMDLINE_RE = re.compile(
    r"^(?:\S*/)?python[0-9.]*(?:\s+\S+)*?\s+-m\s+factory\.worker(?:\s|$)"
)

#: Where the kernel describes processes. Named so a test can point it elsewhere.
_PROC = Path("/proc")

#: The evidence stores an operator can move, by the name each has whatever file
#: it is in, with the modern and the legacy variable that moves it.
_MOVABLE_STORES = {
    "ledger": (ERGANE_LEDGER_PATH_ENV, FACTORY_LEDGER_PATH_ENV),
    "verification": (ERGANE_VERIFICATION_DB_PATH_ENV, FACTORY_VERIFICATION_DB_PATH_ENV),
    "attestation": (ERGANE_JOURNAL_PATH_ENV, FACTORY_JOURNAL_PATH_ENV),
}


def _evidence_stores() -> dict[str, Path]:
    """Each evidence store's name and the file the factory keeps it in.

    A store this shell names is where it says. One it does not name is where the
    running worker says, because the worker is what writes it and its unit may
    carry paths no operator's shell does. A worker that names no path writes
    under its own directory, so a file already there is the one. Failing all
    three, it is under the runtime root. The findings store has no variable of
    its own and is always there.

    Resolved lazily so tests that chdir into a tmp layout see the layout's root,
    not the repo's.
    """
    root, _choice, _source = resolve_factory_root()
    worker, worker_cwd = _worker_store_variables()
    stores = {"doctor": root / "doctor.db"}
    for name, (modern, legacy) in _MOVABLE_STORES.items():
        default = root / f"{name}.db"
        if worker_cwd is not None:
            # Joined to the worker's directory, not ours. An absolute value wins
            # the join.
            theirs = worker_cwd / resolve_env_path(
                modern, legacy, LEGACY_FACTORY_ROOT / f"{name}.db", env=worker
            )
            if modern in worker or legacy in worker or os.path.exists(theirs):
                default = theirs
        stores[name] = resolve_env_path(modern, legacy, default)
    return stores


def _worker_store_variables() -> tuple[dict[str, str], Path | None]:
    """The store paths the running worker was started with, and its directory,
    which is None when there is no worker or it cannot be read.

    Its environment holds credentials too. Only the names in `_MOVABLE_STORES`
    are ever taken out of it; every other entry is dropped where it is read.
    """
    pid = _discover_worker_pid()
    if pid is None:
        return {}, None
    try:
        environ = (_PROC / str(pid) / "environ").read_bytes()
        cwd = Path(os.readlink(_PROC / str(pid) / "cwd"))
    except OSError:
        return {}, None
    wanted = {name.encode() for names in _MOVABLE_STORES.values() for name in names}
    found: dict[str, str] = {}
    for entry in environ.split(b"\0"):
        name, _, value = entry.partition(b"=")
        if name in wanted and value:
            found[name.decode()] = os.fsdecode(value)
    return found, cwd


def _alias_epic_id(alias: str) -> str | None:
    match = _ALIAS_EPIC_RE.match(alias)
    return match.group(1) if match else None


@dataclass(frozen=True)
class _CodeStamp:
    """When the code this process runs last changed, and what names that version:
    a commit in a checkout, or a distribution in an installation."""

    timestamp: int
    commit: str | None = None
    package: str | None = None


def _package_root() -> Path:
    """The directory holding the `factory` package that is running: the
    repository root in a checkout, `site-packages` in an installation."""
    return Path(__file__).resolve().parents[2]


def _code_stamp() -> _CodeStamp:
    """The running code's own stamp.

    Its own, whatever directory the operator is standing in. Reading the working
    directory's history measured the worker against any repository that happened
    to be there, and from a wheel, where there is no history, it skipped the
    probe and with it every `ergane doctor` exit code that could have been 0.
    """
    root = _package_root()
    if _is_own_checkout(root):
        return _checkout_stamp(root)
    installed = _installed_stamp(root)
    if installed is None:
        raise ServiceNotAnswering(
            "git", reason=f"{root} is neither a git checkout nor an installed package"
        )
    return installed


def _git(root: Path, *args: str) -> str | None:
    """One read-only git question about `root`, or None when git will not answer
    or is not here. `GIT_*` is dropped so an exported `GIT_DIR` cannot answer for
    some other repository."""
    try:
        result = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            check=False,
            env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
        )
    except OSError:
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def _is_own_checkout(root: Path) -> bool:
    """Whether `root` is itself the top of a git tree.

    Merely being inside one is not enough: a virtual environment inside a
    repository Ergane builds is in a git tree, and that history is not ours.
    """
    top = _git(root, "rev-parse", "--show-toplevel")
    return bool(top) and Path(top).resolve() == root.resolve()


def _checkout_stamp(root: Path) -> _CodeStamp:
    """The newest commit touching `factory/`."""
    line = _git(root, "log", "-1", "--format=%ct %H", "--", "factory/")
    if not line:
        raise ServiceNotAnswering("git", reason=f"no commit in {root} touched factory/")
    timestamp, commit = line.split(" ", 1)
    return _CodeStamp(int(timestamp), commit=commit)


def _installed_stamp(root: Path) -> _CodeStamp | None:
    """When the distribution that put `factory` in `root` was installed.

    Either it wrote the package there, or it is an editable install of `root`,
    which is how the container image is built. The second is asked only of a tree
    with no history of its own. One that has a `.git` git would not read may hold
    commits newer than its install, and a worker older than those would pass.
    """
    for distribution in importlib.metadata.distributions(path=[str(root)]):
        if any(file.as_posix() == "factory/__init__.py" for file in distribution.files or ()):
            return _install_time(distribution)
    if not os.path.lexists(root / ".git"):
        for distribution in importlib.metadata.distributions():
            if _is_editable_install_of(distribution, root):
                return _install_time(distribution)
    return None


def _install_time(distribution: importlib.metadata.Distribution) -> _CodeStamp | None:
    """The time is `RECORD`'s, which the installer writes; every other file beside
    it may keep the time the wheel was built."""
    for file in distribution.files or ():
        if file.name == "RECORD":
            try:
                installed_at = Path(str(file.locate())).stat().st_mtime
            except OSError:
                return None
            name, version = distribution.metadata["Name"], distribution.version
            return _CodeStamp(int(installed_at), package=f"{name} {version}")
    return None


def _is_editable_install_of(
    distribution: importlib.metadata.Distribution, root: Path
) -> bool:
    """Whether the installer recorded this one as running its code from `root`."""
    try:
        origin = json.loads(distribution.read_text("direct_url.json") or "{}")
        editable = origin["dir_info"]["editable"]
        source = Path(url2pathname(urlsplit(origin["url"]).path))
    except (ValueError, KeyError, TypeError):
        return False
    return bool(editable) and source.resolve() == root.resolve()


def _proc_start_time(pid: int) -> int | None:
    """Start time of `pid` from `/proc`, or None where `/proc` cannot say.

    `starttime` counts clock ticks since boot and `btime` is the boot in UNIX
    time, so no timezone enters. The command name is the second field and may
    hold spaces and parentheses, so the fields are counted from the last `)`.
    """
    try:
        after_name = (_PROC / str(pid) / "stat").read_text().rpartition(")")[2].split()
        boot = next(
            int(line.split()[1])
            for line in (_PROC / "stat").read_text().splitlines()
            if line.startswith("btime ")
        )
        # proc(5) numbers starttime 22, and `after_name` begins at field 3.
        return boot + int(after_name[19]) // os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, IndexError, StopIteration):
        return None


def _worker_start_time(pid: int) -> int:
    """Start time of `pid` as a UNIX timestamp.

    `/proc` where there is one, else `ps -o lstart=`. ps prints local time with
    no zone, so it is run with `TZ` pinned to UTC and its answer read as UTC. It
    used to be read as UTC without the pin, which moved every start time by the
    host's offset.
    """
    started = _proc_start_time(pid)
    if started is not None:
        return started
    try:
        result = subprocess.run(
            ["ps", "-o", "lstart=", "-p", str(pid)],
            capture_output=True,
            text=True,
            check=True,
            env={**os.environ, "LC_ALL": "C", "TZ": "UTC0"},
        )
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        raise ServiceNotAnswering("ps", reason=str(exc)) from exc
    text = result.stdout.strip()
    if not text:
        raise ServiceNotAnswering("ps", reason=f"no start time for pid {pid}")
    try:
        dt = datetime.strptime(text, "%a %b %d %H:%M:%S %Y")
        return int(dt.replace(tzinfo=timezone.utc).timestamp())
    except ValueError as exc:
        raise ServiceNotAnswering("ps", reason=f"unparseable lstart '{text}': {exc}") from exc


def _discover_worker_pid() -> int | None:
    """Find a `factory.worker` process. Returns None if none is running.

    Reads full command lines and matches argv[0], rather than `pgrep`-ing for a
    substring: `pgrep -f` is satisfied by any process whose command line merely
    contains the pattern, and the shell that launched the worker carries the
    whole invocation inside its own `-c` argument, so a substring match returns
    the launcher's pid and the probe then times a process that is not the worker.
    `-ww` because a truncated command line is a missed match.
    """
    try:
        result = subprocess.run(
            ["ps", "-ww", "-eo", "pid=,args="],
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        return None
    for line in result.stdout.splitlines():
        pid_text, _, args = line.strip().partition(" ")
        try:
            pid = int(pid_text)
        except ValueError:
            continue
        if _WORKER_CMDLINE_RE.match(args.strip()):
            return pid
    return None


#: The outcomes of `_quick_check` that say nothing about a store's bytes.
_MISSING = "missing"
_UNREADABLE = "unreadable"

#: The SQLite result codes behind `_UNREADABLE`: somebody else holds the file, or
#: this process may not open it. Named by code because the exception class does
#: not separate them. `OperationalError` also carries a damaged header ("unsupported
#: file format") and a disk that will not read, and those are what the probe is for.
_NOT_OPENED = frozenset(
    {
        sqlite3.SQLITE_BUSY,
        sqlite3.SQLITE_LOCKED,
        sqlite3.SQLITE_PROTOCOL,
        sqlite3.SQLITE_CANTOPEN,
        sqlite3.SQLITE_PERM,
        sqlite3.SQLITE_READONLY,
    }
)


def _quick_check(path: Path) -> str:
    """Run `PRAGMA quick_check` on one SQLite store, on a connection that cannot
    write it or bring it into being."""
    try:
        if not path.exists():
            return _MISSING
        if not path.is_file():
            return f"{_UNREADABLE}: not a regular file"
        conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
        try:
            rows = conn.execute("PRAGMA quick_check").fetchall()
            if len(rows) == 1 and rows[0][0] == "ok":
                return "ok"
            return "; ".join(r[0] for r in rows)
        finally:
            conn.close()
    except OSError as exc:
        return f"{_UNREADABLE}: {exc}"
    except sqlite3.DatabaseError as exc:
        # The low byte is the primary code; the rest says which kind of it.
        code = getattr(exc, "sqlite_errorcode", sqlite3.SQLITE_ERROR) & 0xFF
        return f"{_UNREADABLE if code in _NOT_OPENED else 'corrupt'}: {exc}"


# --- probes -------------------------------------------------------------------


class OrphanedKeyProbe:
    """Keys minted for closed epics outlive their epic and become orphaned."""

    name = "orphaned-key"

    async def _gather_async(self) -> KeyListSnapshot:
        try:
            client = LiteLLMClient.from_env()
        except LiteLLMError as exc:
            raise ServiceNotAnswering("proxy", reason=str(exc)) from exc
        try:
            aliases = await client.list_key_aliases()
        except LiteLLMError as exc:
            raise ServiceNotAnswering("proxy", reason=str(exc)) from exc
        finally:
            await client.aclose()

        # Build candidate epic ids from aliases so we can ask Temporal about them.
        candidate_epics: set[str] = set()
        for alias in aliases:
            epic = _alias_epic_id(alias)
            if epic is not None:
                candidate_epics.add(epic)

        # Also include worktree directories as candidates for closed-ness.
        root, _choice, _source = resolve_factory_root()
        worktrees_root = root / "worktrees"
        if worktrees_root.exists():
            candidate_epics.update(
                p.name for p in worktrees_root.iterdir() if p.is_dir()
            )

        closed = await _closed_epics_from_temporal(candidate_epics)
        return KeyListSnapshot(aliases=aliases, closed_epic_ids=closed)

    def gather(self) -> KeyListSnapshot:
        return asyncio.run(self._gather_async())

    def evaluate(self, snapshot: KeyListSnapshot) -> list[FindingReport]:
        findings: list[FindingReport] = []
        for alias in sorted(snapshot.aliases):
            epic = _alias_epic_id(alias)
            if epic is None:
                continue
            if epic not in snapshot.closed_epic_ids:
                continue
            findings.append(
                FindingReport(
                    key=f"ops/orphaned-proxy-key/{alias}",
                    category="ops",
                    severity=Severity.WARNING,
                    summary=f"proxy key alias `{alias}` names closed epic `{epic}`",
                    refs=[f"proxy/alias:{alias}"],
                    notes=(
                        "A virtual key minted for an epic has outlived the epic's "
                        "workflow and should be revoked once its findings are reviewed."
                    ),
                )
            )
        return findings


class StaleWorkerProbe:
    """A worker process older than the `factory/` code beside it is stale."""

    name = "stale-worker"

    def gather(self) -> WorkerSnapshot:
        code = _code_stamp()
        pid = _discover_worker_pid()
        return WorkerSnapshot(
            worker_pid=pid,
            worker_start_timestamp=None if pid is None else _worker_start_time(pid),
            newest_factory_commit_timestamp=code.timestamp,
            newest_factory_commit_sha=code.commit,
            installed_package=code.package,
        )

    def evaluate(self, snapshot: WorkerSnapshot) -> list[FindingReport]:
        if snapshot.worker_pid is None:
            return [
                FindingReport(
                    key="ops/no-worker-running",
                    category="ops",
                    severity=Severity.INFO,
                    summary="no factory worker process is running",
                    refs=["process/factory.worker"],
                    notes="A laptop run is not an incident; this is informational only.",
                )
            ]
        assert snapshot.worker_start_timestamp is not None
        assert snapshot.newest_factory_commit_timestamp is not None
        if snapshot.worker_start_timestamp >= snapshot.newest_factory_commit_timestamp:
            return []
        if snapshot.installed_package is not None:
            code = f"the install of {snapshot.installed_package}"
            code_refs = [
                f"package/installed:{snapshot.newest_factory_commit_timestamp}",
                f"package/version:{snapshot.installed_package}",
            ]
        else:
            code = f"newest `factory/` commit {snapshot.newest_factory_commit_sha}"
            code_refs = [
                f"git/timestamp:{snapshot.newest_factory_commit_timestamp}",
                f"git/commit:{snapshot.newest_factory_commit_sha}",
            ]
        return [
            FindingReport(
                key="ops/stale-worker",
                category="ops",
                severity=Severity.CRITICAL,
                summary=(
                    f"factory worker pid {snapshot.worker_pid} started at "
                    f"{snapshot.worker_start_timestamp}, before {code} at "
                    f"{snapshot.newest_factory_commit_timestamp}"
                ),
                refs=[
                    f"process/start:{snapshot.worker_start_timestamp}",
                    code_refs[0],
                    f"process/pid:{snapshot.worker_pid}",
                    code_refs[1],
                ],
                notes=(
                    "The e5c5569 incident class: an activity-code fix dispatched by a "
                    "worker still running old code. Restart the worker before trusting "
                    "verification results."
                ),
            )
        ]


class StaleWorktreeProbe:
    """Worktrees under `.factory/worktrees/` for closed epics accumulate."""

    name = "stale-worktree"

    async def _gather_async(self) -> WorktreeSnapshot:
        root, _choice, _source = resolve_factory_root()
        worktrees_root = root / "worktrees"
        worktrees: list[Path] = []
        if worktrees_root.exists():
            for epic_dir in worktrees_root.iterdir():
                if not epic_dir.is_dir():
                    continue
                for node_dir in epic_dir.iterdir():
                    if node_dir.is_dir():
                        worktrees.append(node_dir)

        candidate_epics = {p.name for p in worktrees}
        if worktrees_root.exists():
            candidate_epics.update(
                p.name for p in worktrees_root.iterdir() if p.is_dir()
            )
        closed = await _closed_epics_from_temporal(candidate_epics)
        return WorktreeSnapshot(worktrees=worktrees, closed_epic_ids=closed)

    def gather(self) -> WorktreeSnapshot:
        return asyncio.run(self._gather_async())

    def evaluate(self, snapshot: WorktreeSnapshot) -> list[FindingReport]:
        stale = sorted(
            wt
            for wt in snapshot.worktrees
            if wt.parent.name in snapshot.closed_epic_ids
        )
        if not stale:
            return []
        paths = [str(p) for p in stale]
        return [
            FindingReport(
                key="ops/stale-worktrees",
                category="ops",
                severity=Severity.WARNING,
                summary=(
                    f"{len(stale)} worktree(s) belong to closed epics: "
                    + ", ".join(paths)
                ),
                refs=[f"worktree:{p}" for p in paths],
                notes="Closed epics' worktrees are accumulating under `.factory/worktrees/`.",
            )
        ]


class StoreIntegrityProbe:
    """Evidence stores are the factory's memory; silent corruption is fatal."""

    name = "store-integrity"

    def gather(self) -> StoreIntegritySnapshot:
        stores = _evidence_stores()
        return StoreIntegritySnapshot(
            stores=[(path, _quick_check(path)) for path in stores.values()],
            names={path: name for name, path in stores.items()},
        )

    def evaluate(self, snapshot: StoreIntegritySnapshot) -> list[FindingReport]:
        # One finding per store, keyed on what the store is rather than on what
        # its file is called, so moving a store does not give it a new identity.
        return [
            self._report(snapshot.names.get(path, path.stem), path, outcome)
            for path, outcome in sorted(snapshot.stores)
            if outcome != "ok"
        ]

    @staticmethod
    def _report(name: str, path: Path, outcome: str) -> FindingReport:
        variable = _MOVABLE_STORES[name][0] if name in _MOVABLE_STORES else ERGANE_ROOT_ENV
        if outcome == _MISSING:
            kind, severity = "missing", Severity.WARNING
            summary = f"evidence store `{name}` does not exist at `{path}`"
            notes = (
                "Not corruption: a store nothing has written yet and one that was "
                f"deleted look the same from here. `{variable}` moves this store, "
                "so check first that it names the file the worker writes."
            )
        elif outcome.startswith(_UNREADABLE):
            kind, severity = "unreadable", Severity.WARNING
            summary = f"evidence store `{path}` could not be checked, {outcome}"
            notes = (
                "Not corruption: the store was locked or would not open, so its "
                "contents were never read. Run the probe again."
            )
        else:
            kind, severity = "corruption", Severity.CRITICAL
            summary = f"evidence store `{path}` failed integrity check: {outcome}"
            notes = "Silent corruption in an evidence store is found at restore time."
        return FindingReport(
            key=f"ops/evidence-store-{kind}/{name}",
            category="ops",
            severity=severity,
            summary=summary,
            refs=[f"store:{path}", f"integrity:{outcome}", f"outcome:{outcome}"],
            notes=notes,
        )


class RoadmapWedgeProbe:
    """A roadmap whose workflow task is failing is a silent stall; surface it."""

    name = "roadmap-wedge"

    async def _gather_async(self) -> RoadmapWedgeSnapshot:
        from temporalio.client import Client
        from temporalio.service import RPCError, RPCStatusCode

        from factory.controlplane.resolve import (
            ControlPlaneResolutionError,
            connect_kwargs,
            resolve_temporal_target,
        )
        from factory.roadmap.discovery import resolve_roadmap, workflow_task_is_failing

        specs_root = os.environ.get("ERGANE_SPECS_ROOT", DEFAULT_SPECS_ROOT)
        target = resolve_temporal_target()
        address, namespace = target.address, target.namespace

        try:
            client = await Client.connect(
                address, namespace=namespace, **connect_kwargs(target)
            )
        except (ControlPlaneResolutionError, RPCError, RuntimeError, OSError) as exc:
            raise ServiceNotAnswering(
                "temporal", reason=f"cannot connect to {address}: {exc}"
            ) from exc

        try:
            location = await resolve_roadmap(client, specs_root)
        except RPCError as exc:
            raise ServiceNotAnswering(
                "temporal", reason=f"resolve roadmap failed: {exc}"
            ) from exc

        if not location.found or location.workflow_id is None:
            # No run at all means there is nothing wedged to report.
            return RoadmapWedgeSnapshot(
                specs_root=specs_root,
                workflow_id=location.workflow_id,
                wedged=False,
            )

        handle = client.get_workflow_handle(location.workflow_id)
        try:
            await handle.query("roadmap_status")
        except RPCError as exc:
            if workflow_task_is_failing(exc):
                return RoadmapWedgeSnapshot(
                    specs_root=specs_root,
                    workflow_id=location.workflow_id,
                    wedged=True,
                    error_message=str(exc),
                )
            # A completed/closed run is not wedged; schedule runs drain and exit
            # by design. Only an unexpected query failure becomes a skip.
            if (
                exc.status is RPCStatusCode.NOT_FOUND
                or "completed" in str(exc).lower()
                or "not found" in str(exc).lower()
            ):
                return RoadmapWedgeSnapshot(
                    specs_root=specs_root,
                    workflow_id=location.workflow_id,
                    wedged=False,
                )
            raise ServiceNotAnswering(
                "temporal", reason=f"query roadmap failed: {exc}"
            ) from exc

        return RoadmapWedgeSnapshot(
            specs_root=specs_root,
            workflow_id=location.workflow_id,
            wedged=False,
        )

    def gather(self) -> RoadmapWedgeSnapshot:
        return asyncio.run(self._gather_async())

    def evaluate(self, snapshot: RoadmapWedgeSnapshot) -> list[FindingReport]:
        if not snapshot.wedged or snapshot.workflow_id is None:
            return []
        run_id = snapshot.workflow_id
        return [
            FindingReport(
                key=f"ops/roadmap-wedged/{run_id}",
                category="ops",
                severity=Severity.CRITICAL,
                summary=(
                    f"roadmap run `{run_id}` has a failing workflow task; "
                    "terminate the run and let the schedule start a fresh one"
                ),
                refs=[f"roadmap/run:{run_id}"],
                notes=(
                    "A workflow task that fails is retried forever, so the run "
                    "stays RUNNING while dispatching nothing. The only recovery is "
                    "to terminate the run."
                ),
            )
        ]


class EpicWedgeProbe:
    """An epic whose workflow task is failing: open, listed, and doing nothing."""

    name = "epic-wedge"

    async def _gather_async(self) -> EpicWedgeSnapshot:
        from temporalio.client import (
            Client,
            WorkflowQueryFailedError,
            WorkflowQueryRejectedError,
        )
        from temporalio.service import RPCError, RPCStatusCode

        from factory.controlplane.resolve import (
            ControlPlaneResolutionError,
            connect_kwargs,
            resolve_temporal_target,
        )
        from factory.roadmap.discovery import workflow_task_is_failing

        target = resolve_temporal_target()
        try:
            client = await Client.connect(
                target.address, namespace=target.namespace, **connect_kwargs(target)
            )
        except (ControlPlaneResolutionError, RPCError, RuntimeError, OSError) as exc:
            raise ServiceNotAnswering(
                "temporal", reason=f"cannot connect to {target.address}: {exc}"
            ) from exc

        prefix = workflow_id("")
        try:
            listed = [
                str(execution.id)
                async for execution in client.list_workflows('ExecutionStatus = "Running"')
                if str(execution.id).startswith(prefix)
            ]
        except RPCError as exc:
            raise ServiceNotAnswering(
                "temporal", reason=f"list running epics failed: {exc}"
            ) from exc

        wedged: list[str] = []
        unread: str | None = None
        for epic in sorted(listed):
            try:
                await client.get_workflow_handle(epic).query("epic_status")
            except RPCError as exc:
                if workflow_task_is_failing(exc):
                    wedged.append(epic)
                elif exc.status is not RPCStatusCode.NOT_FOUND:
                    unread = f"query {epic} failed: {exc}"
            except (WorkflowQueryFailedError, WorkflowQueryRejectedError):
                # The workflow answered, and a wedged one cannot.
                continue
        if unread is not None and not wedged:
            raise ServiceNotAnswering("temporal", reason=unread)
        return EpicWedgeSnapshot(workflow_ids=tuple(wedged))

    def gather(self) -> EpicWedgeSnapshot:
        return asyncio.run(self._gather_async())

    def evaluate(self, snapshot: EpicWedgeSnapshot) -> list[FindingReport]:
        return [
            FindingReport(
                key=f"ops/epic-wedged/{epic}",
                category="ops",
                severity=Severity.CRITICAL,
                summary=(
                    f"epic workflow `{epic}` has a failing workflow task, so it is "
                    "listed as running and does nothing"
                ),
                refs=[f"workflow:{epic}"],
                notes=(
                    "The server retries the task without end and records only the "
                    "first failure, so the history looks idle. The usual cause is a "
                    "worker running other code than the epic needs; the epic goes on "
                    "by itself once a worker can run the task."
                ),
            )
            for epic in snapshot.workflow_ids
        ]


# --- registry -----------------------------------------------------------------


async def _closed_epics_from_temporal(candidate_epics: set[str]) -> set[str]:
    """Closed-ness for the probes that need it; skips become probe skips.

    Coroutine, deliberately: every caller already runs inside a loop that its own
    `gather()` owns, so opening a second one here raised RuntimeError and killed
    the run before any probe could report. The loop belongs to `gather()`; this
    function only awaits.
    """
    from temporalio.client import Client, WorkflowExecutionStatus
    from temporalio.service import RPCError, RPCStatusCode

    # "Closed" is "not open", not "completed": `WorkflowExecutionStatus` is an
    # IntEnum and has no `is_completed`, and enumerating the five terminal states
    # positively would silently call any future state closed. A run that has
    # continued as new is still the same logical epic, so it is open too.
    open_statuses = {
        WorkflowExecutionStatus.RUNNING,
        WorkflowExecutionStatus.CONTINUED_AS_NEW,
    }

    # 048-US4: was `os.environ.get("TEMPORAL_ADDRESS", "localhost:7233")` — the
    # contract spelled by hand, agreeing with `factory/notify/service.py`'s
    # constants by luck rather than by reference.
    from factory.controlplane.resolve import (
        ControlPlaneResolutionError,
        connect_kwargs,
        resolve_temporal_target,
    )

    target = resolve_temporal_target()
    address, namespace = target.address, target.namespace

    try:
        client = await Client.connect(
            address, namespace=namespace, **connect_kwargs(target)
        )
    except (ControlPlaneResolutionError, RPCError, RuntimeError, OSError) as exc:
        raise ServiceNotAnswering(
            "temporal", reason=f"cannot connect to {address}: {exc}"
        ) from exc

    closed: set[str] = set()
    for epic_id in sorted(candidate_epics):
        handle = client.get_workflow_handle(workflow_id(epic_id))
        try:
            described = await handle.describe()
        except RPCError as exc:
            if exc.status is RPCStatusCode.NOT_FOUND:
                # No workflow at all means the epic never started; its key is
                # still orphaned if it exists.
                closed.add(epic_id)
                continue
            raise ServiceNotAnswering(
                "temporal", reason=f"describe failed for {epic_id}: {exc}"
            ) from exc
        if described.status is not None and described.status not in open_statuses:
            closed.add(epic_id)
    return closed


REGISTRY: list[Probe] = [
    OrphanedKeyProbe(),
    StaleWorkerProbe(),
    StaleWorktreeProbe(),
    StoreIntegrityProbe(),
    RoadmapWedgeProbe(),
    EpicWedgeProbe(),
]
