"""Probe evaluation: pure snapshot in, findings out.

Written before `factory/doctor/probes.py` exists (T010 precedes T013): until the
module lands, tests here fail at import. Every probe's judgment must be
deterministic and its finding keys stable across evaluations of the same
snapshot — recurrence, not duplication.
"""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import time
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Iterator

import pytest
from temporalio.client import WorkflowExecutionStatus
from temporalio.service import RPCError, RPCStatusCode

import factory.doctor.probes as probes
from factory.activities.usage_activities import DEFAULT_LEDGER_PATH
from factory.activities.verify_activities import DEFAULT_VERIFICATION_DB_PATH
from factory.attestation.journal import DEFAULT_JOURNAL_PATH
from factory.doctor.models import Severity
from factory.doctor.store import connect
from factory.doctor.probes import (
    KeyListSnapshot,
    OrphanedKeyProbe,
    ServiceNotAnswering,
    StoreIntegritySnapshot,
    StoreIntegrityProbe,
    StaleWorktreeProbe,
    StaleWorkerProbe,
    WorktreeSnapshot,
    WorkerSnapshot,
    _closed_epics_from_temporal,
    _discover_worker_pid,
    _worker_start_time,
)
from factory.workgraph.cli import workflow_id
from factory.workgraph.worktree import ERGANE_ROOT_ENV, FACTORY_ROOT_ENV


class TestOrphanedKeyProbe:
    """A proxy key whose alias names a closed epic is an orphaned-key incident."""

    def test_alias_for_closed_epic_files_finding_naming_alias(self) -> None:
        snapshot = KeyListSnapshot(
            aliases={"015-factory-doctor:us2:1:implementer"},
            closed_epic_ids={"015-factory-doctor"},
        )

        findings = OrphanedKeyProbe().evaluate(snapshot)

        assert len(findings) == 1
        f = findings[0]
        assert f.key == "ops/orphaned-proxy-key/015-factory-doctor:us2:1:implementer"
        assert f.category == "ops"
        assert f.severity == Severity.WARNING
        assert "015-factory-doctor:us2:1:implementer" in f.summary
        assert "015-factory-doctor:us2:1:implementer" in f.refs[0]

    def test_alias_for_open_epic_is_silent(self) -> None:
        snapshot = KeyListSnapshot(
            aliases={"015-factory-doctor:us2:1:implementer"},
            closed_epic_ids={"some-other-epic"},
        )

        assert OrphanedKeyProbe().evaluate(snapshot) == []

    def test_non_epic_alias_is_silent(self) -> None:
        snapshot = KeyListSnapshot(
            aliases={"manual-operator-key"},
            closed_epic_ids={"015-factory-doctor"},
        )

        assert OrphanedKeyProbe().evaluate(snapshot) == []

    def test_key_is_stable_across_evaluations(self) -> None:
        snapshot = KeyListSnapshot(
            aliases={"015-factory-doctor:us2:1:implementer"},
            closed_epic_ids={"015-factory-doctor"},
        )
        probe = OrphanedKeyProbe()

        first = {f.key for f in probe.evaluate(snapshot)}
        second = {f.key for f in probe.evaluate(snapshot)}
        assert first == second
        assert len(first) == 1


class TestStaleWorkerProbe:
    """A worker older than the newest `factory/` commit is a stale-worker incident."""

    def test_worker_started_before_newest_factory_commit_files_finding(self) -> None:
        snapshot = WorkerSnapshot(
            worker_pid=1234,
            worker_start_timestamp=1_000_000,
            newest_factory_commit_timestamp=2_000_000,
            newest_factory_commit_sha="abc1234",
        )

        findings = StaleWorkerProbe().evaluate(snapshot)

        assert len(findings) == 1
        f = findings[0]
        assert f.key == "ops/stale-worker"
        assert f.category == "ops"
        assert f.severity == Severity.CRITICAL
        assert "abc1234" in f.summary
        assert str(1_000_000) in f.refs[0]
        assert str(2_000_000) in f.refs[1]

    def test_worker_started_after_newest_factory_commit_is_silent(self) -> None:
        snapshot = WorkerSnapshot(
            worker_pid=1234,
            worker_start_timestamp=2_000_001,
            newest_factory_commit_timestamp=2_000_000,
            newest_factory_commit_sha="abc1234",
        )

        assert StaleWorkerProbe().evaluate(snapshot) == []

    def test_no_worker_running_files_info_finding(self) -> None:
        snapshot = WorkerSnapshot(
            worker_pid=None,
            worker_start_timestamp=None,
            newest_factory_commit_timestamp=2_000_000,
            newest_factory_commit_sha="abc1234",
        )

        findings = StaleWorkerProbe().evaluate(snapshot)

        assert len(findings) == 1
        f = findings[0]
        assert f.key == "ops/no-worker-running"
        assert f.category == "ops"
        assert f.severity == Severity.INFO

    def test_key_is_stable_across_evaluations(self) -> None:
        snapshot = WorkerSnapshot(
            worker_pid=1234,
            worker_start_timestamp=1_000_000,
            newest_factory_commit_timestamp=2_000_000,
            newest_factory_commit_sha="abc1234",
        )
        probe = StaleWorkerProbe()

        first = {f.key for f in probe.evaluate(snapshot)}
        second = {f.key for f in probe.evaluate(snapshot)}
        assert first == second
        assert len(first) == 1


class TestStaleWorktreeProbe:
    """Worktrees under `.factory/worktrees/` for closed epics are stale."""

    def test_closed_epic_worktree_files_finding_naming_paths(self) -> None:
        snapshot = WorktreeSnapshot(
            worktrees=[
                Path(".factory/worktrees/015-factory-doctor/us2"),
                Path(".factory/worktrees/closed-epic/old-node"),
            ],
            closed_epic_ids={"closed-epic"},
        )

        findings = StaleWorktreeProbe().evaluate(snapshot)

        assert len(findings) == 1
        f = findings[0]
        assert f.key == "ops/stale-worktrees"
        assert f.category == "ops"
        assert f.severity == Severity.WARNING
        assert str(Path(".factory/worktrees/closed-epic/old-node")) in f.summary
        assert str(Path(".factory/worktrees/closed-epic/old-node")) in f.refs[0]

    def test_only_open_epic_worktrees_are_silent(self) -> None:
        snapshot = WorktreeSnapshot(
            worktrees=[Path(".factory/worktrees/015-factory-doctor/us2")],
            closed_epic_ids={"closed-epic"},
        )

        assert StaleWorktreeProbe().evaluate(snapshot) == []

    def test_no_worktrees_is_silent(self) -> None:
        snapshot = WorktreeSnapshot(
            worktrees=[],
            closed_epic_ids={"closed-epic"},
        )

        assert StaleWorktreeProbe().evaluate(snapshot) == []

    def test_key_is_stable_across_evaluations(self) -> None:
        snapshot = WorktreeSnapshot(
            worktrees=[Path(".factory/worktrees/closed-epic/old-node")],
            closed_epic_ids={"closed-epic"},
        )
        probe = StaleWorktreeProbe()

        first = {f.key for f in probe.evaluate(snapshot)}
        second = {f.key for f in probe.evaluate(snapshot)}
        assert first == second
        assert len(first) == 1


class TestStoreIntegrityProbe:
    """Evidence-store corruption is a critical finding."""

    def test_failed_quick_check_files_critical_finding_naming_store(self) -> None:
        snapshot = StoreIntegritySnapshot(
            stores=[
                (Path(".factory/doctor.db"), "ok"),
                (Path(".factory/verification.db"), "corrupt: missing page"),
            ],
        )

        findings = StoreIntegrityProbe().evaluate(snapshot)

        assert len(findings) == 1
        f = findings[0]
        assert f.key == "ops/evidence-store-corruption/verification"
        assert f.category == "ops"
        assert f.severity == Severity.CRITICAL
        assert "verification.db" in f.summary
        assert any("corrupt: missing page" in ref for ref in f.refs)

    def test_all_stores_clean_is_silent(self) -> None:
        snapshot = StoreIntegritySnapshot(
            stores=[
                (Path(".factory/doctor.db"), "ok"),
                (Path(".factory/verification.db"), "ok"),
            ],
        )

        assert StoreIntegrityProbe().evaluate(snapshot) == []

    def test_key_is_stable_across_evaluations(self) -> None:
        snapshot = StoreIntegritySnapshot(
            stores=[
                (Path(".factory/doctor.db"), "ok"),
                (Path(".factory/verification.db"), "corrupt"),
            ],
        )
        probe = StoreIntegrityProbe()

        first = {f.key for f in probe.evaluate(snapshot)}
        second = {f.key for f in probe.evaluate(snapshot)}
        assert first == second
        assert len(first) == 1


# --- gather paths -------------------------------------------------------------
#
# Everything above this line evaluates a hand-built snapshot, which is why the
# suite was fully green while `ergane doctor` could not complete a single run:
# no test had ever called a `gather()`. These do. Temporal is faked at
# `Client.connect` and the proxy at `LiteLLMClient.from_env`, so nothing here
# touches a live service.


class _FakeHandle:
    """One workflow's describe result, or the error it raises instead."""

    def __init__(self, *, status: Any = None, error: Exception | None = None) -> None:
        self._status = status
        self._error = error

    async def describe(self) -> Any:
        if self._error is not None:
            raise self._error
        return SimpleNamespace(status=self._status)


class _FakeTemporalClient:
    def __init__(self, handles: dict[str, _FakeHandle]) -> None:
        self._handles = handles
        self.asked: list[str] = []

    def get_workflow_handle(self, wf_id: str) -> _FakeHandle:
        self.asked.append(wf_id)
        return self._handles.get(wf_id, _FakeHandle(status=None))


@pytest.fixture
def fake_temporal(monkeypatch: pytest.MonkeyPatch):
    """Install a fake `Client.connect`; returns a `setup(...)` for the test to call."""
    import temporalio.client

    def setup(
        handles: dict[str, _FakeHandle] | None = None,
        *,
        connect_error: Exception | None = None,
    ) -> _FakeTemporalClient:
        client = _FakeTemporalClient(handles or {})

        async def _connect(target_host: str, **kwargs: Any) -> _FakeTemporalClient:
            if connect_error is not None:
                raise connect_error
            return client

        monkeypatch.setattr(temporalio.client.Client, "connect", _connect)
        return client

    return setup


class TestClosedEpicsFromTemporal:
    """Closed-ness is read from the execution status, and it is a coroutine.

    The function used to call `asyncio.run` itself, which raised RuntimeError the
    moment a caller already owned a loop, and it tested `status.is_completed` —
    an attribute `WorkflowExecutionStatus` (an IntEnum) has never had.
    """

    async def test_running_epic_is_not_closed(self, fake_temporal: Any) -> None:
        fake_temporal(
            {workflow_id("006-x"): _FakeHandle(status=WorkflowExecutionStatus.RUNNING)}
        )

        assert await _closed_epics_from_temporal({"006-x"}) == set()

    @pytest.mark.parametrize(
        "status",
        [
            WorkflowExecutionStatus.COMPLETED,
            WorkflowExecutionStatus.FAILED,
            WorkflowExecutionStatus.CANCELED,
            WorkflowExecutionStatus.TERMINATED,
            WorkflowExecutionStatus.TIMED_OUT,
        ],
    )
    async def test_every_terminal_status_reads_as_closed(
        self, fake_temporal: Any, status: WorkflowExecutionStatus
    ) -> None:
        fake_temporal({workflow_id("006-x"): _FakeHandle(status=status)})

        assert await _closed_epics_from_temporal({"006-x"}) == {"006-x"}

    async def test_continued_as_new_is_still_open(self, fake_temporal: Any) -> None:
        """A continued run is the same logical epic; calling it closed would
        invite an operator to prune a live epic's worktree."""
        fake_temporal(
            {
                workflow_id("006-x"): _FakeHandle(
                    status=WorkflowExecutionStatus.CONTINUED_AS_NEW
                )
            }
        )

        assert await _closed_epics_from_temporal({"006-x"}) == set()

    async def test_absent_workflow_reads_as_closed(self, fake_temporal: Any) -> None:
        fake_temporal(
            {
                workflow_id("006-x"): _FakeHandle(
                    error=RPCError("no such workflow", RPCStatusCode.NOT_FOUND, b"")
                )
            }
        )

        assert await _closed_epics_from_temporal({"006-x"}) == {"006-x"}

    async def test_unreachable_temporal_is_a_skip_not_a_finding(
        self, fake_temporal: Any
    ) -> None:
        """A dead port surfaces as RuntimeError from temporalio, not OSError."""
        fake_temporal(connect_error=RuntimeError("connection refused"))

        with pytest.raises(ServiceNotAnswering) as caught:
            await _closed_epics_from_temporal({"006-x"})
        assert caught.value.service == "temporal"

    async def test_describe_failure_other_than_not_found_is_a_skip(
        self, fake_temporal: Any
    ) -> None:
        fake_temporal(
            {
                workflow_id("006-x"): _FakeHandle(
                    error=RPCError("unavailable", RPCStatusCode.UNAVAILABLE, b"")
                )
            }
        )

        with pytest.raises(ServiceNotAnswering):
            await _closed_epics_from_temporal({"006-x"})


class TestGatherOwnsExactlyOneEventLoop:
    """Each probe's sync `gather()` opens the one loop; nothing under it opens another.

    These are the regression pins for the crash that made `ergane doctor` unable
    to complete a run. Both call `gather()` from sync context, which is how the
    CLI calls it.
    """

    def test_stale_worktree_gather_from_sync_context(
        self, fake_temporal: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        # The session fixture pins the runtime-root env vars so tests cannot reach
        # the operator's checkout.  This gather path now routes through the resolver,
        # so drop the override and let it read the cwd (US2).
        monkeypatch.delenv(ERGANE_ROOT_ENV, raising=False)
        monkeypatch.delenv(FACTORY_ROOT_ENV, raising=False)
        monkeypatch.chdir(tmp_path)
        (tmp_path / ".factory" / "worktrees" / "closed-epic" / "us1").mkdir(parents=True)
        fake_temporal(
            {
                workflow_id("closed-epic"): _FakeHandle(
                    status=WorkflowExecutionStatus.COMPLETED
                )
            }
        )

        snapshot = StaleWorktreeProbe().gather()

        assert "closed-epic" in snapshot.closed_epic_ids
        assert snapshot.worktrees == [
            tmp_path.resolve() / ".factory/worktrees/closed-epic/us1"
        ]

    def test_orphaned_key_gather_from_sync_context(
        self, fake_temporal: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        monkeypatch.chdir(tmp_path)
        alias = "closed-epic:us1:1:implementer"

        class _StubProxy:
            async def list_key_aliases(self) -> set[str]:
                return {alias}

            async def aclose(self) -> None:
                return None

        monkeypatch.setattr(
            probes.LiteLLMClient, "from_env", classmethod(lambda cls: _StubProxy())
        )
        fake_temporal(
            {
                workflow_id("closed-epic"): _FakeHandle(
                    status=WorkflowExecutionStatus.COMPLETED
                )
            }
        )

        snapshot = OrphanedKeyProbe().gather()

        assert snapshot.aliases == {alias}
        assert snapshot.closed_epic_ids == {"closed-epic"}
        # And the whole probe still reaches its verdict from sync context.
        assert [f.key for f in OrphanedKeyProbe().evaluate(snapshot)] == [
            f"ops/orphaned-proxy-key/{alias}"
        ]


class TestWorkerDiscovery:
    """The worker is the module invocation, not a literal interpreter name.

    The old pattern was `pgrep -f "python -m factory.worker"`, which never
    matched the real `…/python3 -m factory.worker`, so `ops/stale-worker`
    — the finding this probe exists for — could not fire.
    """

    @staticmethod
    def _ps(monkeypatch: pytest.MonkeyPatch, lines: list[str]) -> None:
        def fake_run(cmd: list[str], **kwargs: Any) -> Any:
            assert cmd[0] == "ps"
            return SimpleNamespace(stdout="\n".join(lines) + "\n", returncode=0)

        monkeypatch.setattr(probes.subprocess, "run", fake_run)

    def test_finds_a_venv_python3_worker(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._ps(monkeypatch, ["4242 /repo/.venv/bin/python3 -m factory.worker"])

        assert _discover_worker_pid() == 4242

    def test_finds_a_worker_started_with_interpreter_flags(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        self._ps(monkeypatch, ["4242 /usr/bin/python3.12 -X dev -m factory.worker"])

        assert _discover_worker_pid() == 4242

    def test_launcher_shell_is_not_the_worker(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The shell that started the worker carries the whole invocation in its
        own `-c` argument; a substring match returns its pid and then times a
        process that is not the worker."""
        self._ps(
            monkeypatch,
            [
                "111 /bin/bash -c nohup /repo/.venv/bin/python3 -m factory.worker >> log",
                "222 /repo/.venv/bin/python3 -m factory.worker",
            ],
        )

        assert _discover_worker_pid() == 222

    def test_no_worker_returns_none(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._ps(
            monkeypatch,
            [
                "111 /bin/bash -c pgrep -f 'python -m factory.worker'",
                "222 python -m factory.roadmap",
                "333 vim factory/worker.py",
            ],
        )

        assert _discover_worker_pid() is None


class TestWorkerStartTime:
    """A process start time is an instant, so the host's timezone cannot move it.

    `ps -o lstart=` prints local time. Read as UTC it made every worker west of
    UTC look hours older than it was, which filed a critical `ops/stale-worker`
    against a fresh one, and east of UTC it hid a stale one.
    """

    #: Spelled as POSIX rules rather than zone names, so the test means the same
    #: thing on a host with no timezone database.
    ZONES = ["CST6CDT,M3.2.0,M11.1.0", "JST-9", "UTC0"]

    @pytest.fixture(params=ZONES)
    def zone(self, request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
        with monkeypatch.context() as patch:
            patch.setenv("TZ", request.param)
            time.tzset()
            yield request.param
        time.tzset()

    @staticmethod
    def _assert_reads_a_new_process_as_new() -> None:
        """Bracketed by the clock on both sides, with a minute's slack: the
        error being guarded against is hours."""
        before = time.time()
        child = subprocess.Popen(
            [sys.executable, "-c", "input()"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL
        )
        try:
            started = _worker_start_time(child.pid)
        finally:
            child.communicate(b"\n")
        assert before - 60 <= started <= time.time() + 60

    def test_a_new_process_reads_as_new_in_every_zone(self, zone: str) -> None:
        self._assert_reads_a_new_process_as_new()

    def test_the_ps_fallback_reads_the_same_instant_in_every_zone(
        self, zone: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        monkeypatch.setattr(probes, "_PROC", tmp_path / "no-proc-here", raising=False)
        self._assert_reads_a_new_process_as_new()

    def test_a_command_name_holding_spaces_and_parens_does_not_shift_the_fields(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        ticks = 500 * os.sysconf("SC_CLK_TCK")
        before_start = " ".join(str(n) for n in range(4, 22))
        (tmp_path / "77").mkdir()
        (tmp_path / "77" / "stat").write_text(
            f"77 (odd ) name) S {before_start} {ticks} 23 24\n"
        )
        (tmp_path / "stat").write_text("cpu 1 2 3\nbtime 1000\nprocesses 9\n")
        monkeypatch.setattr(probes, "_PROC", tmp_path, raising=False)

        assert _worker_start_time(77) == 1500


class TestCodeStamp:
    """The stamp a worker's age is measured against belongs to the code that is
    running, wherever it was installed and wherever the operator stands."""

    #: The order everything below happens in. Git reads a small number as a year,
    #: so these are real epoch seconds.
    BUILT_AT = 1_700_000_000
    INSTALLED_AT = BUILT_AT + 5_000

    @staticmethod
    def _git(repo: Path, *args: str, at: int = 1_700_000_000) -> str:
        when = f"{at} +0000"
        return subprocess.run(
            ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
            check=True,
            capture_output=True,
            text=True,
            env={**os.environ, "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when},
        ).stdout.strip()

    @classmethod
    def _checkout(cls, repo: Path, *, at: int) -> str:
        """A repository with one commit to `factory/`; returns its sha."""
        (repo / "factory").mkdir(parents=True)
        (repo / "factory" / "__init__.py").write_text("")
        cls._git(repo, "init", "-q")
        cls._git(repo, "add", "-A")
        cls._git(repo, "commit", "-q", "-m", "factory", at=at)
        return cls._git(repo, "rev-parse", "HEAD")

    @pytest.fixture
    def installed(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
        """The package as a wheel leaves it, in a venv inside someone else's
        repository: a git tree, and not ours."""
        consumer = tmp_path / "consumer"
        self._checkout(consumer, at=self.INSTALLED_AT + 4_000)
        root = consumer / ".venv" / "lib" / "site-packages"
        (root / "factory").mkdir(parents=True)
        (root / "factory" / "__init__.py").write_text("")
        info = root / "ergane_cli-9.9.9.dist-info"
        info.mkdir()
        (info / "METADATA").write_text("Metadata-Version: 2.1\nName: ergane-cli\nVersion: 9.9.9\n")
        (info / "RECORD").write_text(
            "factory/__init__.py,,\n"
            "ergane_cli-9.9.9.dist-info/METADATA,,\n"
            "ergane_cli-9.9.9.dist-info/RECORD,,\n"
        )
        # A wheel's METADATA keeps its build time. Only RECORD is written by the
        # install.
        os.utime(info / "METADATA", (self.BUILT_AT, self.BUILT_AT))
        os.utime(info / "RECORD", (self.INSTALLED_AT, self.INSTALLED_AT))
        self._runs_from(monkeypatch, root)
        monkeypatch.chdir(tmp_path)
        return root

    @staticmethod
    def _runs_from(monkeypatch: pytest.MonkeyPatch, root: Path) -> None:
        monkeypatch.setattr(probes, "_package_root", lambda: root, raising=False)

    @staticmethod
    def _worker_started(monkeypatch: pytest.MonkeyPatch, at: int) -> None:
        monkeypatch.setattr(probes, "_discover_worker_pid", lambda: 4242)
        monkeypatch.setattr(probes, "_worker_start_time", lambda pid: at)

    def test_a_worker_older_than_the_installed_package_is_stale(
        self, monkeypatch: pytest.MonkeyPatch, installed: Path
    ) -> None:
        self._worker_started(monkeypatch, self.INSTALLED_AT - 1)

        [finding] = StaleWorkerProbe().evaluate(StaleWorkerProbe().gather())

        assert finding.key == "ops/stale-worker"
        assert finding.severity == Severity.CRITICAL
        assert "ergane-cli 9.9.9" in finding.summary
        assert str(self.INSTALLED_AT) in finding.summary
        assert "None" not in finding.summary
        assert not any("None" in ref for ref in finding.refs)

    def test_a_worker_newer_than_the_installed_package_is_silent(
        self, monkeypatch: pytest.MonkeyPatch, installed: Path
    ) -> None:
        self._worker_started(monkeypatch, self.INSTALLED_AT)

        assert StaleWorkerProbe().evaluate(StaleWorkerProbe().gather()) == []

    def test_a_host_with_no_git_still_has_an_installed_stamp(
        self, monkeypatch: pytest.MonkeyPatch, installed: Path, tmp_path: Path
    ) -> None:
        self._worker_started(monkeypatch, self.INSTALLED_AT)
        empty = tmp_path / "empty-bin"
        empty.mkdir()
        monkeypatch.setenv("PATH", str(empty))

        assert (
            StaleWorkerProbe().gather().newest_factory_commit_timestamp
            == self.INSTALLED_AT
        )

    def test_a_checkout_is_stamped_by_its_own_history_not_the_working_directorys(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        own = self._checkout(tmp_path / "own", at=self.BUILT_AT)
        self._checkout(tmp_path / "unrelated", at=self.BUILT_AT + 8_000)
        self._runs_from(monkeypatch, tmp_path / "own")
        self._worker_started(monkeypatch, self.BUILT_AT + 1_000)
        monkeypatch.chdir(tmp_path / "unrelated")

        snapshot = StaleWorkerProbe().gather()

        assert snapshot.newest_factory_commit_timestamp == self.BUILT_AT
        assert snapshot.newest_factory_commit_sha == own
        assert StaleWorkerProbe().evaluate(snapshot) == []

    @pytest.fixture
    def editable(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
        """The container image's shape: a source tree copied without its `.git`,
        and an editable install whose metadata is in a virtual environment."""
        root = tmp_path / "opt" / "ergane"
        (root / "factory").mkdir(parents=True)
        (root / "factory" / "__init__.py").write_text("")
        site = root / ".venv" / "site-packages"
        info = site / "ergane_cli-9.9.9.dist-info"
        info.mkdir(parents=True)
        (info / "METADATA").write_text("Metadata-Version: 2.1\nName: ergane-cli\nVersion: 9.9.9\n")
        (info / "RECORD").write_text(
            "__editable__.ergane_cli-9.9.9.pth,,\n"
            "ergane_cli-9.9.9.dist-info/METADATA,,\n"
            "ergane_cli-9.9.9.dist-info/RECORD,,\n"
            "ergane_cli-9.9.9.dist-info/direct_url.json,,\n"
        )
        (info / "direct_url.json").write_text(
            json.dumps({"url": root.as_uri(), "dir_info": {"editable": True}})
        )
        os.utime(info / "RECORD", (self.INSTALLED_AT, self.INSTALLED_AT))
        monkeypatch.syspath_prepend(str(site))
        self._runs_from(monkeypatch, root)
        monkeypatch.chdir(tmp_path)
        return root

    def test_an_editable_install_with_no_history_is_stamped_by_its_install(
        self, monkeypatch: pytest.MonkeyPatch, editable: Path
    ) -> None:
        self._worker_started(monkeypatch, self.INSTALLED_AT - 1)

        snapshot = StaleWorkerProbe().gather()

        assert snapshot.newest_factory_commit_timestamp == self.INSTALLED_AT
        assert snapshot.installed_package == "ergane-cli 9.9.9"
        assert [f.key for f in StaleWorkerProbe().evaluate(snapshot)] == ["ops/stale-worker"]

    def test_a_checkout_git_will_not_read_is_not_stamped_by_its_install(
        self, monkeypatch: pytest.MonkeyPatch, editable: Path
    ) -> None:
        """Its commits may be newer than its install, so the install's time could
        call a stale worker fresh. Not knowing is a skip."""
        (editable / ".git").write_text("gitdir: /nowhere/at/all\n")
        self._worker_started(monkeypatch, self.INSTALLED_AT)

        with pytest.raises(ServiceNotAnswering):
            StaleWorkerProbe().gather()

    def test_an_editable_install_of_another_tree_says_nothing_about_this_one(
        self, monkeypatch: pytest.MonkeyPatch, editable: Path, tmp_path: Path
    ) -> None:
        self._runs_from(monkeypatch, tmp_path / "elsewhere")
        self._worker_started(monkeypatch, self.INSTALLED_AT)

        with pytest.raises(ServiceNotAnswering):
            StaleWorkerProbe().gather()

    def test_code_with_neither_source_is_a_skip(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        self._runs_from(monkeypatch, tmp_path / "nowhere")
        monkeypatch.chdir(tmp_path)

        with pytest.raises(ServiceNotAnswering):
            StaleWorkerProbe().gather()


class TestEvidenceStoreResolution:
    """The probe checks the stores the factory writes, not the ones a default
    path would have given it, and says which of three things is wrong."""

    MOVED = (
        "ERGANE_LEDGER_PATH",
        "FACTORY_LEDGER_PATH",
        "ERGANE_VERIFICATION_DB_PATH",
        "FACTORY_VERIFICATION_DB_PATH",
        "ERGANE_ATTESTATION_DB",
        "FACTORY_ATTESTATION_DB",
    )

    @pytest.fixture(autouse=True)
    def host(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
        """No variable set, no worker running, and a root holding doctor.db.

        `_discover_worker_pid` is always replaced here: on a host that runs the
        factory the real one would lead these tests to its live stores."""
        for name in self.MOVED:
            monkeypatch.delenv(name, raising=False)
        root = tmp_path / "root"
        root.mkdir()
        monkeypatch.setenv(ERGANE_ROOT_ENV, str(root))
        monkeypatch.setenv(FACTORY_ROOT_ENV, str(root))
        monkeypatch.setattr(probes, "_discover_worker_pid", lambda: None)
        connect(root / "doctor.db").close()
        return root

    @staticmethod
    def _sound(path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path)
        conn.execute("CREATE TABLE t (x)")
        conn.commit()
        conn.close()
        return path

    @staticmethod
    def _corrupt(path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"this was never a database" * 100)
        return path

    @staticmethod
    def _worker(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path, cwd: Path, **env: str
    ) -> None:
        """A running worker, as `/proc` describes one."""
        proc = tmp_path / "proc" / "4242"
        proc.mkdir(parents=True)
        (proc / "environ").write_bytes(
            b"".join(f"{name}={value}\0".encode() for name, value in env.items())
        )
        (proc / "cwd").symlink_to(cwd)
        monkeypatch.setattr(probes, "_PROC", tmp_path / "proc")
        monkeypatch.setattr(probes, "_discover_worker_pid", lambda: 4242)

    @staticmethod
    def _findings() -> dict[str, Any]:
        probe = StoreIntegrityProbe()
        return {finding.key: finding for finding in probe.evaluate(probe.gather())}

    @staticmethod
    def _checked() -> list[Path]:
        return [path for path, _outcome in StoreIntegrityProbe().gather().stores]

    def test_a_corrupt_store_at_a_moved_path_is_critical(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        ledger = self._corrupt(tmp_path / "runtime" / "ledger.db")
        verification = self._sound(tmp_path / "runtime" / "verification.db")
        attestation = self._sound(tmp_path / "runtime" / "attestation.db")
        monkeypatch.setenv("ERGANE_LEDGER_PATH", str(ledger))
        monkeypatch.setenv("ERGANE_VERIFICATION_DB_PATH", str(verification))
        monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(attestation))

        assert {ledger, verification, attestation} <= set(self._checked())
        findings = self._findings()
        assert list(findings) == ["ops/evidence-store-corruption/ledger"]
        finding = findings["ops/evidence-store-corruption/ledger"]
        assert finding.severity == Severity.CRITICAL
        assert str(ledger) in finding.summary

    def test_the_key_names_the_store_whatever_its_file_is_called(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        moved = self._corrupt(tmp_path / "usage-2026.sqlite")
        monkeypatch.setenv("ERGANE_LEDGER_PATH", str(moved))

        finding = self._findings()["ops/evidence-store-corruption/ledger"]
        assert str(moved) in finding.summary

    def test_the_running_workers_paths_are_used_when_this_shell_names_none(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """An operator's shell does not carry the unit's overrides, so without
        this the live stores are never opened."""
        workdir = tmp_path / "workdir"
        workdir.mkdir()
        self._worker(
            monkeypatch,
            tmp_path,
            workdir,
            ERGANE_LEDGER_PATH="state/ledger.db",
            FACTORY_VERIFICATION_DB_PATH=str(tmp_path / "v" / "verification.db"),
            LITELLM_MASTER_KEY="canary-not-for-anyone",
        )
        self._corrupt(workdir / "state" / "ledger.db")

        snapshot = StoreIntegrityProbe().gather()
        findings = StoreIntegrityProbe().evaluate(snapshot)

        checked = [path for path, _outcome in snapshot.stores]
        assert workdir / "state" / "ledger.db" in checked
        assert tmp_path / "v" / "verification.db" in checked
        assert "ops/evidence-store-corruption/ledger" in {f.key for f in findings}
        assert "canary-not-for-anyone" not in repr(snapshot) + repr(findings)

    def test_a_worker_that_names_no_path_is_checked_where_it_writes(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, host: Path
    ) -> None:
        """An installation with no overrides: the worker's stores are inside its
        own deployment. A store it has not written is looked for under the root."""
        tree = tmp_path / "deployments" / "abc1234" / "tree"
        tree.mkdir(parents=True)
        self._worker(monkeypatch, tmp_path, tree)
        self._corrupt(tree / DEFAULT_LEDGER_PATH)
        self._sound(tree / DEFAULT_VERIFICATION_DB_PATH)
        self._sound(host / "attestation.db")

        assert self._checked() == [
            host / "doctor.db",
            tree / DEFAULT_LEDGER_PATH,
            tree / DEFAULT_VERIFICATION_DB_PATH,
            host / "attestation.db",
        ]
        assert list(self._findings()) == ["ops/evidence-store-corruption/ledger"]

        self._sound(tree / DEFAULT_JOURNAL_PATH)
        assert tree / DEFAULT_JOURNAL_PATH in self._checked()

    def test_this_shells_own_path_wins_over_the_workers(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        self._worker(
            monkeypatch, tmp_path, tmp_path, ERGANE_LEDGER_PATH=str(tmp_path / "theirs.db")
        )
        monkeypatch.setenv("ERGANE_LEDGER_PATH", str(tmp_path / "ours.db"))

        checked = self._checked()
        assert tmp_path / "ours.db" in checked
        assert tmp_path / "theirs.db" not in checked

    def test_a_worker_whose_environment_cannot_be_read_leaves_the_root_paths(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, host: Path
    ) -> None:
        monkeypatch.setattr(probes, "_PROC", tmp_path / "no-proc-here")
        monkeypatch.setattr(probes, "_discover_worker_pid", lambda: 4242)

        assert self._checked() == [
            host / "doctor.db",
            host / "ledger.db",
            host / "verification.db",
            host / "attestation.db",
        ]

    def test_an_absent_store_is_a_warning_and_is_not_called_corruption(
        self, host: Path
    ) -> None:
        findings = self._findings()

        assert set(findings) == {
            "ops/evidence-store-missing/ledger",
            "ops/evidence-store-missing/verification",
            "ops/evidence-store-missing/attestation",
        }
        assert {f.severity for f in findings.values()} == {Severity.WARNING}
        ledger = findings["ops/evidence-store-missing/ledger"]
        assert str(host / "ledger.db") in ledger.summary
        assert "ERGANE_LEDGER_PATH" in (ledger.notes or "")
        # Looking for a store must not bring it into being.
        assert not (host / "ledger.db").exists()

    def test_a_store_that_cannot_be_opened_is_not_called_corruption(
        self, host: Path
    ) -> None:
        (host / "ledger.db").mkdir()

        finding = self._findings()["ops/evidence-store-unreadable/ledger"]
        assert finding.severity == Severity.WARNING
        assert str(host / "ledger.db") in finding.summary

    def test_a_locked_store_is_not_called_corruption(
        self, monkeypatch: pytest.MonkeyPatch, host: Path
    ) -> None:
        """Another connection holding the file says nothing about its bytes."""
        writer = sqlite3.connect(self._sound(host / "ledger.db"))
        # Only so the probe does not wait out its own timeout here.
        monkeypatch.setattr(sqlite3, "connect", partial(sqlite3.connect, timeout=0))
        try:
            writer.execute("BEGIN EXCLUSIVE")
            finding = self._findings()["ops/evidence-store-unreadable/ledger"]
        finally:
            writer.close()
        assert finding.severity == Severity.WARNING

    def test_a_damaged_header_is_corruption_whatever_class_sqlite_raises(
        self, host: Path
    ) -> None:
        """Byte 47 ends the schema format number. SQLite refuses a wrong one with
        the exception class it also uses for a locked file."""
        ledger = self._sound(host / "ledger.db")
        damaged = bytearray(ledger.read_bytes())
        damaged[47] = 200
        ledger.write_bytes(damaged)

        findings = self._findings()
        assert "ops/evidence-store-unreadable/ledger" not in findings
        assert findings["ops/evidence-store-corruption/ledger"].severity == Severity.CRITICAL
