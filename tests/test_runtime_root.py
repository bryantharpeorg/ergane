"""Tests for the runtime root resolution and migration (US2).

The factory's runtime state lives under `.ergane/` by default.  Existing
managed repos may still have `.factory/`; the resolver must honor that legacy
name and tell the operator to migrate.  The migration itself is an operator
command so it can refuse to run while an epic is in flight.

Every test here uses tmp roots.  030's store guard refuses to open a real store
path under pytest, but that guard is a backstop, not the safety net these
tests rely on.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sqlite3
import warnings
from pathlib import Path
from typing import Callable

import pytest

import factory.workgraph.worktree as worktree_module
from factory.activities.agent_activities import (
    ERGANE_ROOT_ENV,
    FACTORY_ROOT_ENV,
    PrepareWorktreeInput,
    factory_root,
    prepare_worktree,
)
from factory.workgraph.worktree import (
    DEFAULT_FACTORY_ROOT,
    DEFAULT_RUNTIME_ROOT,
    LEGACY_FACTORY_ROOT,
    RuntimeRootChoice,
    ensure,
    resolve_factory_root,
)
from factory import worker as worker_module
from factory.supervision.units import supervision_home
from factory.workgraph.adapter import AgentInvocation, BwrapBackend
from tests.target_repo import git
from tests.test_toolchain_discovery import PlantedHost

#: The migration command the resolver names when it finds the legacy root.
MIGRATION_COMMAND = "ergane repo migrate-runtime-root"


def _unset_factory_root(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make sure the resolver reads the default, not an env override."""
    monkeypatch.delenv(FACTORY_ROOT_ENV, raising=False)
    monkeypatch.delenv(ERGANE_ROOT_ENV, raising=False)


@pytest.fixture(autouse=True)
def _reset_resolver_sentinel() -> None:
    """Each test sees the deprecation warning fresh, despite the module-level flag."""
    worktree_module._DEPRECATED_LEGACY_ROOT = None
    yield
    worktree_module._DEPRECATED_LEGACY_ROOT = None


# --- T008: root resolution ----------------------------------------------------


def test_resolve_no_root_creates_ergane(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """No runtime root -> the resolver creates and returns `.ergane/`."""
    _unset_factory_root(monkeypatch)
    monkeypatch.chdir(tmp_path)
    root, choice, source = resolve_factory_root()
    assert root.resolve() == tmp_path / DEFAULT_RUNTIME_ROOT
    assert choice is RuntimeRootChoice.NEW
    assert source is None
    assert (tmp_path / DEFAULT_RUNTIME_ROOT).is_dir()


def test_resolve_legacy_only_uses_it_and_names_migration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only `.factory/` exists -> use it and tell the operator how to migrate."""
    _unset_factory_root(monkeypatch)
    monkeypatch.chdir(tmp_path)
    (tmp_path / LEGACY_FACTORY_ROOT).mkdir()
    (tmp_path / LEGACY_FACTORY_ROOT / "verification.db").write_text("legacy", encoding="utf-8")

    with pytest.warns(DeprecationWarning, match=MIGRATION_COMMAND):
        root, choice, source = resolve_factory_root()

    assert root.resolve() == tmp_path / LEGACY_FACTORY_ROOT
    assert choice is RuntimeRootChoice.LEGACY
    assert source is None
    assert (tmp_path / DEFAULT_RUNTIME_ROOT).is_dir() is False
    assert (tmp_path / LEGACY_FACTORY_ROOT / "verification.db").read_text(encoding="utf-8") == "legacy"


def test_resolve_new_wins_when_both_exist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """If both `.ergane/` and `.factory/` exist, `.ergane/` wins."""
    _unset_factory_root(monkeypatch)
    monkeypatch.chdir(tmp_path)
    (tmp_path / DEFAULT_RUNTIME_ROOT).mkdir()
    (tmp_path / DEFAULT_RUNTIME_ROOT / "verification.db").write_text("new", encoding="utf-8")
    (tmp_path / LEGACY_FACTORY_ROOT).mkdir()
    (tmp_path / LEGACY_FACTORY_ROOT / "verification.db").write_text("legacy", encoding="utf-8")

    with pytest.warns(DeprecationWarning, match="ignored"):
        root, choice, source = resolve_factory_root()

    assert root.resolve() == tmp_path / DEFAULT_RUNTIME_ROOT
    assert choice is RuntimeRootChoice.NEW
    assert source is None


def test_factory_root_helper_routes_through_resolver(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`factory_root()` from agent_activities returns what `resolve_factory_root` chose."""
    _unset_factory_root(monkeypatch)
    monkeypatch.chdir(tmp_path)
    (tmp_path / LEGACY_FACTORY_ROOT).mkdir()

    with pytest.warns(DeprecationWarning, match=MIGRATION_COMMAND):
        assert factory_root().resolve() == tmp_path / LEGACY_FACTORY_ROOT


@pytest.mark.parametrize(
    ("present", "expected"),
    [
        ((), DEFAULT_RUNTIME_ROOT),
        ((DEFAULT_RUNTIME_ROOT,), DEFAULT_RUNTIME_ROOT),
        ((LEGACY_FACTORY_ROOT,), LEGACY_FACTORY_ROOT),
        ((DEFAULT_RUNTIME_ROOT, LEGACY_FACTORY_ROOT), DEFAULT_RUNTIME_ROOT),
    ],
    ids=["neither", "new-only", "legacy-only", "both"],
)
@pytest.mark.filterwarnings("ignore::DeprecationWarning")
def test_the_resolved_root_is_absolute_whichever_directory_is_chosen(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    present: tuple[Path, ...],
    expected: Path,
) -> None:
    """A relative root names a different directory in every process that reads it."""
    _unset_factory_root(monkeypatch)
    monkeypatch.chdir(tmp_path)
    for name in present:
        (tmp_path / name).mkdir()

    root, _choice, _source = resolve_factory_root()

    assert root.is_absolute()
    assert root == (tmp_path / expected).resolve()


def test_a_worktree_prepared_from_outside_the_clone_is_where_it_says(
    tmp_path: Path,
    target_repo: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A worker started anywhere but the target repository finds its own worktree.

    `git worktree add` ran with the target clone as its directory, so a relative
    root put the worktree inside the clone while the reuse check, the standards
    read and the launcher all looked under the worker's own directory. A second
    `ensure` then met "already exists".
    """
    clone = target_repo("passing", name="clone")
    (clone / "STANDARDS.md").write_text("obey\n", encoding="utf-8")
    git(clone, "add", "STANDARDS.md")
    git(clone, "commit", "--quiet", "-m", "standards")
    elsewhere = tmp_path / "worker-cwd"
    elsewhere.mkdir()
    _unset_factory_root(monkeypatch)
    monkeypatch.chdir(elsewhere)

    prepared = ensure(clone, "e1", "us1", factory_root=factory_root())

    path = Path(prepared.path)
    assert path.is_absolute()
    assert path.is_dir()
    assert not path.is_relative_to(clone.resolve())
    assert ensure(clone, "e1", "us1", factory_root=factory_root()) == prepared

    reopened = asyncio.run(
        prepare_worktree(
            PrepareWorktreeInput(
                epic_id="e1", node_id="us1", target_repo=str(clone),
                standards="STANDARDS.md",
            )
        )
    )
    assert reopened == prepared


# --- T017: seam default exercised ---------------------------------------------


def test_running_epic_ids_default_factory_raises_transport_not_nameerror(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The real _temporal_client_factory default is entered by at least one test.

    With TEMPORAL_ADDRESS aimed at a closed port, the default seam must raise
    OperatorError naming the address and carrying EXIT_TRANSPORT, not NameError.
    This test intentionally does not rebind _temporal_client_factory, and clears
    the marker that would refuse the connection: the address is a closed port.
    """
    import factory.cli.repo as repo_module
    from factory.cli.errors import EXIT_TRANSPORT, OperatorError
    from factory.notify.service import TEMPORAL_ADDRESS_ENV

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.delenv(TEMPORAL_ADDRESS_ENV, raising=False)
    monkeypatch.setenv(TEMPORAL_ADDRESS_ENV, "127.0.0.1:1")

    with pytest.raises(OperatorError) as excinfo:
        asyncio.run(repo_module._running_epic_ids())

    error = excinfo.value
    assert error.code == EXIT_TRANSPORT
    assert "127.0.0.1:1" in str(error)


def test_running_epic_ids_refuses_to_leave_a_test_that_bound_no_seam(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A test that forgets the seam is told which one, and nothing is dialled.

    Without the refusal the read answered from whatever Temporal the host was
    running, so a verdict could depend on which epics were open at the time.
    """
    import factory.cli.repo as repo_module
    from factory.cli.errors import EXIT_TRANSPORT, OperatorError
    from factory.notify.service import TEMPORAL_ADDRESS_ENV

    dialled: list[str] = []

    async def connect(address: str, **_kwargs: object) -> None:
        dialled.append(address)
        raise RuntimeError("a connection was attempted")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv(TEMPORAL_ADDRESS_ENV, "127.0.0.1:1")
    monkeypatch.setattr(repo_module.Client, "connect", connect)

    with pytest.raises(OperatorError) as excinfo:
        asyncio.run(repo_module._running_epic_ids())

    assert dialled == []
    assert excinfo.value.code == EXIT_TRANSPORT
    assert "factory.cli.repo._temporal_client_factory" in str(excinfo.value)
    assert "127.0.0.1:1" in str(excinfo.value)


def test_running_epic_ids_names_an_address_the_client_cannot_parse(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A mistyped address is a transport refusal naming it, not a crash.

    The client raises `ValueError` for one before it opens a connection.
    """
    import factory.cli.repo as repo_module
    from factory.cli.errors import EXIT_TRANSPORT, OperatorError
    from factory.notify.service import TEMPORAL_ADDRESS_ENV

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.setenv(TEMPORAL_ADDRESS_ENV, "127.0.0.1:not-a-port")

    with pytest.raises(OperatorError) as excinfo:
        asyncio.run(repo_module._running_epic_ids())

    assert excinfo.value.code == EXIT_TRANSPORT
    assert "127.0.0.1:not-a-port" in str(excinfo.value)


# --- T009/T012: migration -----------------------------------------------------


@pytest.fixture
def migration_runner(monkeypatch: pytest.MonkeyPatch) -> Callable[..., tuple[int, str, str]]:
    """Run the migration command in-process and capture stdout/stderr."""
    def run(args: argparse.Namespace, env: dict[str, str] | None = None) -> tuple[int, str, str]:
        import io
        import sys

        saved = {k: os.environ.get(k) for k in (env or {})}
        for k, v in (env or {}).items():
            monkeypatch.setenv(k, v)
        from factory.cli.errors import OperatorError

        try:
            old_stdout, old_stderr = sys.stdout, sys.stderr
            buf_out, buf_err = io.StringIO(), io.StringIO()
            try:
                sys.stdout, sys.stderr = buf_out, buf_err
                from factory.cli.repo import migrate_runtime_root_command
                try:
                    code = migrate_runtime_root_command(args)
                except OperatorError as exc:
                    print(f"ergane: {exc}", file=sys.stderr)
                    code = exc.code
                except SystemExit as exc:
                    code = 0 if exc.code is None else int(exc.code)
            finally:
                sys.stdout, sys.stderr = old_stdout, old_stderr
        finally:
            for k, v in saved.items():
                if v is None:
                    monkeypatch.delenv(k, raising=False)
                else:
                    monkeypatch.setenv(k, v)
        return code, buf_out.getvalue(), buf_err.getvalue()

    return run


@pytest.fixture
def no_epics(monkeypatch: pytest.MonkeyPatch) -> None:
    """Patch the migration's capacity read to report no running epics."""
    import factory.cli.repo as repo_module

    async def empty() -> set[str]:
        return set()

    monkeypatch.setattr(repo_module, "_running_epic_ids", empty)


@pytest.fixture
def yes_args() -> argparse.Namespace:
    """An argparse namespace with --yes set, as the real parser would produce."""
    return argparse.Namespace(yes=True)


def _count_rows(db_path: Path, table: str) -> int:
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    finally:
        conn.close()


def _seed_legacy_root(legacy: Path) -> tuple[int, int]:
    """Create verification.db and ledger.db under `legacy` and return row counts."""
    legacy.mkdir(parents=True, exist_ok=True)
    verify_db = legacy / "verification.db"
    ledger_db = legacy / "ledger.db"

    # Use the real schemas so opening with the real connect() after the move works.
    from factory.usage import ledger
    from factory.verify import store

    with sqlite3.connect(verify_db) as conn:
        store._bootstrap_schema(conn)
        conn.execute(
            "INSERT INTO verification_results "
            "(epic_id, node_id, attempt, form, verdict, gate_results, output_check, "
            "criteria_sha256, spec_ref, started_at, finished_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("epic-legacy", "node-a", 1, "PHASE", "PASS", "[]", "{}",
             "sha", "spec-legacy", "2026-08-13T00:00:00Z", "2026-08-13T00:01:00Z"),
        )
        conn.commit()

    with sqlite3.connect(ledger_db) as conn:
        ledger._bootstrap_schema(conn)
        conn.execute(
            "INSERT INTO usage_records "
            "(epic_id, node_id, attempt, persona, spec_ref, key_alias, "
            "final_usage_confirmed, termination, issued_at, torn_down_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("epic-legacy", "node-a", 1, "impl", "spec-legacy", "epic-legacy:node-a:1:impl",
             0, "completed", "2026-08-13T00:00:00Z", "2026-08-13T00:01:00Z"),
        )
        conn.commit()

    return _count_rows(verify_db, "verification_results"), _count_rows(ledger_db, "usage_records")


def test_migration_moves_rows_intact_and_is_idempotent(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    migration_runner: Callable[..., tuple[int, str, str]],
    no_epics: None,
    yes_args: argparse.Namespace,
) -> None:
    """A populated legacy root migrates with identical row counts (FR-007).

    The migration moves `.factory/` to `.ergane/`.  The verification and usage
    stores must open after the move and return the counts they held before it.
    A second run reports already-migrated and moves nothing (idempotency).

    Pasted evidence (T012) — captured from a real tmp-root run:

        Before migration:
            verification_results: 1
            usage_records: 1
        After migration:
            verification_results: 1
            usage_records: 1

    A second run reports already-migrated and moves nothing (idempotency),
    leaving the counts unchanged.
    """
    _unset_factory_root(monkeypatch)
    monkeypatch.chdir(tmp_path)
    legacy = tmp_path / LEGACY_FACTORY_ROOT
    before_verify, before_usage = _seed_legacy_root(legacy)

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        code, out, err = migration_runner(yes_args)

    assert code == 0, err
    assert (tmp_path / DEFAULT_RUNTIME_ROOT).is_dir()
    assert (tmp_path / LEGACY_FACTORY_ROOT).exists() is False

    after_verify = _count_rows(tmp_path / DEFAULT_RUNTIME_ROOT / "verification.db", "verification_results")
    after_usage = _count_rows(tmp_path / DEFAULT_RUNTIME_ROOT / "ledger.db", "usage_records")
    assert after_verify == before_verify, f"verification rows changed: {before_verify} -> {after_verify}"
    assert after_usage == before_usage, f"usage rows changed: {before_usage} -> {after_usage}"

    # Idempotency: second run reports already-migrated and leaves files untouched.
    code2, out2, err2 = migration_runner(yes_args)
    assert code2 == 0, err2
    assert "already migrated" in out2.lower()
    assert _count_rows(tmp_path / DEFAULT_RUNTIME_ROOT / "verification.db", "verification_results") == before_verify
    assert _count_rows(tmp_path / DEFAULT_RUNTIME_ROOT / "ledger.db", "usage_records") == before_usage


def test_migration_refuses_when_epic_running(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    migration_runner: Callable[..., tuple[int, str, str]],
    yes_args: argparse.Namespace,
) -> None:
    """A running epic is refused by name so the store is not moved out from under it."""
    _unset_factory_root(monkeypatch)
    monkeypatch.chdir(tmp_path)
    (tmp_path / LEGACY_FACTORY_ROOT).mkdir()

    # Script the migration's capacity helper to report one open epic.
    import factory.cli.repo as repo_module

    async def scripted_open_epics() -> set[str]:
        return {"epic-040-live"}

    monkeypatch.setattr(repo_module, "_running_epic_ids", scripted_open_epics)

    code, out, err = migration_runner(yes_args)

    assert code == 1
    assert "epic-040-live" in err
    assert (tmp_path / DEFAULT_RUNTIME_ROOT).exists() is False


def test_migration_refusal_names_ergane_root(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    migration_runner: Callable[..., tuple[int, str, str]],
    yes_args: argparse.Namespace,
) -> None:
    """US4-S1: with only ERGANE_ROOT set, the refusal names ERGANE_ROOT and quotes its value."""
    override = tmp_path / "override-root"
    monkeypatch.setenv(ERGANE_ROOT_ENV, str(override))
    monkeypatch.delenv(FACTORY_ROOT_ENV, raising=False)
    monkeypatch.chdir(tmp_path)

    code, out, err = migration_runner(yes_args)

    assert code == 1
    assert f"ERGANE_ROOT is set to {override}" in err
    assert "FACTORY_ROOT is set" not in err


def test_migration_refusal_names_factory_root(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    migration_runner: Callable[..., tuple[int, str, str]],
    yes_args: argparse.Namespace,
) -> None:
    """US4-S2: with only FACTORY_ROOT set, the refusal names FACTORY_ROOT."""
    override = tmp_path / "override-root"
    monkeypatch.setenv(FACTORY_ROOT_ENV, str(override))
    monkeypatch.delenv(ERGANE_ROOT_ENV, raising=False)
    monkeypatch.chdir(tmp_path)

    code, out, err = migration_runner(yes_args)

    assert code == 1
    assert f"FACTORY_ROOT is set to {override}" in err


def test_migration_refusal_names_ergane_root_when_both_set(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    migration_runner: Callable[..., tuple[int, str, str]],
    yes_args: argparse.Namespace,
) -> None:
    """US4-S3: when both are set, ERGANE_ROOT wins and the refusal names it and its value."""
    new_override = tmp_path / "new-root"
    old_override = tmp_path / "old-root"
    monkeypatch.setenv(ERGANE_ROOT_ENV, str(new_override))
    monkeypatch.setenv(FACTORY_ROOT_ENV, str(old_override))
    monkeypatch.chdir(tmp_path)

    code, out, err = migration_runner(yes_args)

    assert code == 1
    assert f"ERGANE_ROOT is set to {new_override}" in err
    assert "FACTORY_ROOT is set" not in err


# --- what an agent sees of the root its home and worktree are in ---------------


def _shown_at(argv: list[str], path: Path) -> tuple[str, str]:
    """The `(flag, source)` of the last mount over `path`, the one bwrap shows."""
    shown = ("", "")
    for index, flag in enumerate(argv):
        if flag in ("--bind", "--ro-bind"):
            source, dest = argv[index + 1 : index + 3]
        elif flag == "--tmpfs":
            source, dest = "", argv[index + 1]
        else:
            continue
        if path.is_relative_to(dest):
            shown = (flag, source)
    return shown


def _agent_argv(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, worktree: Path, home: Path, target: Path
) -> list[str]:
    host = PlantedHost(tmp_path / "host")
    for name in ("uv", "node", "git", "claude"):
        host.plant(name)
    host.activate(monkeypatch)
    return BwrapBackend()._build_argv(
        AgentInvocation(
            argv=["claude", "-p"],
            prompt="implement the story",
            worktree=worktree,
            env={"PATH": os.environ["PATH"], "HOME": str(home)},
            log=None,
            standards_path=None,
            model_alias="anthropic/CHANGEME",
            target_repo=target,
        )
    )


@pytest.mark.parametrize("place", ["clone/.ergane", "elsewhere/.ergane"])
def test_an_agent_sees_only_its_own_part_of_the_runtime_root(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    target_repo: Callable[..., Path],
    place: str,
) -> None:
    """The root holds the stores, every transcript and every node's home. It was
    bound read-only for the sake of one home, and the target clone, which holds
    the default root, is bound as well."""
    target = target_repo("passing")
    root = (target if place.startswith("clone") else tmp_path / "elsewhere") / ".ergane"
    worktree, home = root / "worktrees/e/n", root / "homes/e/n"
    home.mkdir(parents=True)
    worktree.parent.mkdir(parents=True)
    git(target, "worktree", "add", "--quiet", "-b", "factory/e/n", str(worktree))
    others = [
        root / "verification.db",
        root / "homes/e/sibling/.claude/.credentials.json",
        root / "transcripts/e/sibling/attempt-1/stdout.log",
    ]
    for path in others:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("another node's\n", encoding="utf-8")

    argv = _agent_argv(monkeypatch, tmp_path, worktree, home, target)

    assert [_shown_at(argv, path) for path in others] == [("--tmpfs", "")] * 3
    assert _shown_at(argv, home / ".claude") == ("--bind", str(home))
    assert _shown_at(argv, worktree / "src") == ("--bind", str(worktree))
    assert _shown_at(argv, target / "README.md") == ("--ro-bind", str(target))
    # Read-only once everything is mounted in it: a write there has to fail
    # rather than vanish with the sandbox.
    sealed = max(index for index, token in enumerate(argv) if token == "--remount-ro")
    assert argv[sealed + 1] == str(root)
    assert not {"--bind", "--ro-bind", "--tmpfs", "--symlink"} & set(
        argv[sealed : argv.index("--")]
    )


def test_a_home_that_is_in_no_runtime_root_hides_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target_repo: Callable[..., Path]
) -> None:
    """The control: three levels above any other home is somebody's directory."""
    target = target_repo("passing")
    worktree = tmp_path / "worktrees/e/n"
    worktree.parent.mkdir(parents=True)
    git(target, "worktree", "add", "--quiet", "-b", "factory/e/n", str(worktree))
    home = tmp_path / "a/b/c/home"
    home.mkdir(parents=True)

    argv = _agent_argv(monkeypatch, tmp_path, worktree, home, target)

    assert "--remount-ro" not in argv
    assert str(tmp_path) not in argv
    assert _shown_at(argv, home) == ("--bind", str(home))


# --- a worker does not keep its state where an upgrade deletes it --------------


class _Reached(Exception):
    """The worker got as far as connecting."""


@pytest.fixture
def started(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Callable[[Path, Path], str]:
    """Start a worker installed in one directory from another; its refusal, or ""."""
    _unset_factory_root(monkeypatch)

    async def connect(*_args: object, **_kwargs: object) -> None:
        raise _Reached

    monkeypatch.setattr(worker_module.Client, "connect", connect)
    monkeypatch.setattr(worker_module, "raise_open_files_limit", lambda: None)

    def start(installed_in: Path, working_directory: Path) -> str:
        working_directory.mkdir(parents=True, exist_ok=True)
        monkeypatch.setattr(worker_module, "_INSTALL_ROOT", installed_in)
        monkeypatch.chdir(working_directory)
        try:
            asyncio.run(worker_module.main())
        except _Reached:
            return ""
        except SystemExit as refused:
            return str(refused)
        raise AssertionError("the worker neither connected nor refused")

    return start


@pytest.mark.parametrize("holds_state", [True, False])
def test_a_worker_refuses_to_keep_its_state_in_the_installed_package(
    tmp_path: Path, started: Callable[[Path, Path], str], holds_state: bool
) -> None:
    package = tmp_path / "lib/python3.12/site-packages"
    root = package / ".ergane"
    if holds_state:
        root.mkdir(parents=True)

    refusal = started(package, package)

    assert str(root) in refusal
    assert "ERGANE_ROOT" in refusal and "ergane worker install" in refusal
    # What is there already is this host's record, and must be moved first.
    assert ("move" in refusal) is holds_state
    assert root.exists() is holds_state


@pytest.mark.parametrize("name", [ERGANE_ROOT_ENV, FACTORY_ROOT_ENV])
def test_a_worker_refuses_a_named_root_inside_the_installed_package(
    tmp_path: Path,
    started: Callable[[Path, Path], str],
    monkeypatch: pytest.MonkeyPatch,
    name: str,
) -> None:
    """A relative name is resolved from where the unit starts the worker."""
    package = tmp_path / "lib/python3.12/site-packages"
    monkeypatch.setenv(name, "state/.ergane")

    refusal = started(package, package)

    assert f"{name} is 'state/.ergane'" in refusal
    assert str(package / "state/.ergane") in refusal
    assert "absolute path" in refusal
    assert started(package, tmp_path / "elsewhere") == ""


def test_a_worker_with_a_root_of_its_own_starts(
    tmp_path: Path, started: Callable[[Path, Path], str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The controls: a checkout or the container, a package install run from
    somewhere else, and one whose operator named the root."""
    checkout, package = tmp_path / "ergane", tmp_path / "lib/site-packages"
    assert started(checkout, checkout) == ""
    assert started(package, tmp_path / "state") == ""
    monkeypatch.setenv(ERGANE_ROOT_ENV, str(tmp_path / "state/.ergane"))
    assert started(package, package) == ""


def test_a_worker_that_keeps_its_state_in_its_own_deployment_says_so(
    started: Callable[[Path, Path], str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """It starts, as it always has. Reaping the deployment takes the homes."""
    monkeypatch.setenv("ERGANE_STATE_HOME", str(tmp_path / "state"))
    tree = supervision_home() / "deployments/c0ffee1/tree"

    with caplog.at_level("WARNING", logger=worker_module.logger.name):
        assert started(tree, tree) == ""
        assert str(tree / ".ergane") in caplog.text
        caplog.clear()
        monkeypatch.setenv(ERGANE_ROOT_ENV, str(tmp_path / "shared"))
        assert started(tree, tree) == ""
        assert caplog.text == ""
