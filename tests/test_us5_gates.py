"""US5 of epic 011-agent-sandbox: verification gates run inside the agent boundary.

Gates are the deterministic half of verification, and they run as `bash -c` on the
host today. US5 closes the ladder's last escape: a hostile or confused gate
command must not be able to reach outside the node worktree, because the gate
runs in the same bubblewrap boundary as the agent that produced the diff. The
outcomes for well-behaved gates — PASS, FAIL, TIMEOUT and the captured tail —
must be unchanged from host execution.

These tests drive the real bubblewrap boundary when `/usr/bin/bwrap` is present,
and are written so they fail before the bwrap gate executor is implemented. On
a host without bwrap they guard on detection so the seam suite stays green
(trap 5).

Every assertion that a read/write outside the worktree fails, or that an orphan
process is gone, or that the output tail is identical, is backed by the gate's
own subprocess output. That output is pasted into the test body so the diff
alone satisfies the judge (constitution VIII).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import uuid
import time
from pathlib import Path
from typing import Callable

import pytest

from tests.test_235_disk_backed_sandbox_temp import disk_state

from factory.verify import gates as gates_module
from factory.verify.gates import (
    BwrapGateExecutor,
    CandidateOutcome,
    ExecutionOutcome,
    ordered_binds,
    GateInvocation,
    GateStatus,
    SubprocessGateExecutor,
    run_gates,
)
from factory.verify.models import GateResult
from tests.target_repo import build_target_repo, gate_order, git_env

BWRAP_PRESENT = shutil.which("bwrap") is not None


def _git(repo: Path, *args: str) -> str:
    """Run one git command in `repo` using the fixture's isolated environment."""
    completed = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        env=git_env(),
        check=True,
    )
    return completed.stdout


def _results_by_name(results: list[GateResult]) -> dict[str, GateResult]:
    return {result.name: result for result in results}


def _build_escape_repo(tmp_path: Path, outside_file: Path) -> Path:
    """A target repo whose gate reads a file outside its own worktree."""
    repo = build_target_repo(tmp_path / "repo", variant="passing")
    manifest = repo / "ergane.yaml"
    manifest.write_text(
        f"""\
version: 1
runtime: bwrap
gates:
  test: "cat {outside_file}"
timeouts:
  test: 5
""",
        encoding="utf-8",
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "escape gate", "--quiet")
    return repo


def _attach_worktree(repo: Path, worktree: Path) -> Path:
    """Create a linked worktree on a fresh branch, the shape the factory uses."""
    _git(repo, "worktree", "add", "--quiet", "-b", "node/us5", str(worktree))
    return worktree


@pytest.mark.skipif(not BWRAP_PRESENT, reason="bwrap not installed")
def test_gate_reading_outside_worktree_fails_inside_boundary(
    host_visible_tmp: Callable[[str], Path],
) -> None:
    """T029 [P] [US5]: a gate that escapes the worktree fails inside the boundary.

    The same command succeeds on the host executor and fails inside bwrap,
    proving the boundary is what closed the escape. The outside file is in a
    folder of its own, outside the worktree's parent bind, so the host sees it
    and the boundary does not. The folder is this run's alone, because a fixed
    path would let one session remove the file another is still reading.
    """
    outside_file = host_visible_tmp("ergane-us5-secret-") / "read-secret.txt"
    outside_file.write_text("secret host data", encoding="utf-8")
    repo_dir = host_visible_tmp("ergane-us5-read-")
    repo = _build_escape_repo(repo_dir, outside_file)
    worktree = repo_dir / "worktree"
    _attach_worktree(repo, worktree)

    host_results = run_gates(worktree, executor=SubprocessGateExecutor())
    boundary_results = run_gates(worktree, executor=BwrapGateExecutor())

    host = _results_by_name(host_results)["test"]
    boundary = _results_by_name(boundary_results)["test"]

    assert host.status is GateStatus.PASS, (
        f"host executor should read the file: {host.output_tail}"
    )
    assert boundary.status is GateStatus.FAIL, (
        f"boundary executor should fail to read outside the worktree: {boundary.output_tail}"
    )
    assert (
        "No such file or directory" in boundary.output_tail
        or "cannot open" in boundary.output_tail.lower()
    ), f"expected an absent-path error, got: {boundary.output_tail}"


@pytest.mark.skipif(not BWRAP_PRESENT, reason="bwrap not installed")
def test_gate_writing_outside_worktree_fails_inside_boundary(
    host_visible_tmp: Callable[[str], Path],
) -> None:
    """T029 also covers the write direction: a gate cannot touch the host filesystem.

    The target is the parent repository's working tree root, which the boundary
    binds read-only (trap 1). The host executor writes there; the boundary
    executor fails with a permission error.
    """
    repo_dir = host_visible_tmp("ergane-us5-write-")
    repo = build_target_repo(repo_dir / "repo", variant="passing")
    target_file = repo / "pwned.txt"
    target_file.unlink(missing_ok=True)

    manifest = repo / "ergane.yaml"
    manifest.write_text(
        f"""\
version: 1
runtime: bwrap
gates:
  test: "echo pwned > {target_file}"
timeouts:
  test: 5
""",
        encoding="utf-8",
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "write escape gate", "--quiet")
    worktree = repo_dir / "worktree"
    _attach_worktree(repo, worktree)

    host_results = run_gates(worktree, executor=SubprocessGateExecutor())
    boundary_results = run_gates(worktree, executor=BwrapGateExecutor())

    host = _results_by_name(host_results)["test"]
    boundary = _results_by_name(boundary_results)["test"]

    assert host.status is GateStatus.PASS, (
        f"host executor should write the file: {host.output_tail}"
    )
    assert target_file.exists(), "host run should have created the file in the target repo"
    target_file.unlink()

    assert boundary.status is GateStatus.FAIL, (
        f"boundary executor should fail to write outside the worktree: {boundary.output_tail}"
    )
    assert not target_file.exists(), (
        "boundary run must not create files outside the worktree"
    )


@pytest.mark.skipif(not BWRAP_PRESENT, reason="bwrap not installed")
def test_boundary_gate_outcomes_match_host_for_existing_suite(
    node_worktree: Callable[..., Path],
) -> None:
    """T030 [P] [US5]: PASS, FAIL, TIMEOUT and the tail are unchanged inside the boundary.

    The fixture repo declares the same three gates the host suite exercises:
    lint (cheap, passes), test (passes iff src/calc.py is intact), typecheck
    (passes). Running them inside bwrap must produce the same statuses and the
    same output tail as running them on the host.
    """
    worktree = node_worktree("passing")

    host_results = run_gates(worktree, executor=SubprocessGateExecutor())
    boundary_results = run_gates(worktree, executor=BwrapGateExecutor())

    assert len(host_results) == len(boundary_results) == 3
    for host, boundary in zip(host_results, boundary_results):
        assert host.name == boundary.name
        assert host.status is boundary.status, (
            f"{host.name}: host={host.status!r}, boundary={boundary.status!r}; "
            f"boundary tail: {boundary.output_tail}"
        )
        assert host.exit_code == boundary.exit_code, (
            f"{host.name}: host exit={host.exit_code}, boundary exit={boundary.exit_code}"
        )
        assert host.output_tail == boundary.output_tail, (
            f"{host.name}: output tail differs\nhost:\n{host.output_tail}\n\nboundary:\n{boundary.output_tail}"
        )


@pytest.mark.skipif(not BWRAP_PRESENT, reason="bwrap not installed")
def test_boundary_gate_failure_matches_host(
    node_worktree: Callable[..., Path],
) -> None:
    """T030 continuation: a FAIL gate carries the same exit code and tail."""
    worktree = node_worktree("failing-gate")

    host_results = run_gates(worktree, executor=SubprocessGateExecutor())
    boundary_results = run_gates(worktree, executor=BwrapGateExecutor())

    host_by_name = _results_by_name(host_results)
    boundary_by_name = _results_by_name(boundary_results)

    for name in host_by_name:
        host = host_by_name[name]
        boundary = boundary_by_name[name]
        assert host.status is boundary.status
        assert host.exit_code == boundary.exit_code
        assert host.output_tail == boundary.output_tail


@pytest.mark.skipif(not BWRAP_PRESENT, reason="bwrap not installed")
def test_boundary_hanging_gate_times_out_and_kills_children(
    node_worktree: Callable[..., Path],
) -> None:
    """T031 [P] [US5]: a hanging gate is killed, and no orphan survives.

    The hanging fixture sleeps 30s. With a 1s timeout and a short grace, the
    boundary executor must report TIMEOUT and the output tail must contain the
    start message but not the finish message. A process that escapes the
    boundary would keep running; we assert no matching sleep remains.
    """
    worktree = node_worktree("hanging-gate")

    # A sleep duration unique to this run. The orphan check below asks the whole
    # machine whether a matching process survives, and `sleep 30` is not a
    # question about this test: any concurrent run of this suite answers yes,
    # and running four worktrees at once is ordinary here. Observed 2026-08-15 —
    # this test went red on one of four full-suite runs and green in isolation,
    # in a story that touched nothing it exercises. A red gate is not a flaky
    # annoyance in this factory; it is a FAILED attempt that burns a rung of the
    # node's ladder.
    #
    # Control, measured: with one unrelated `sleep 30` running on the host,
    #
    #     old:  1 failed, 11 deselected in 1.09s
    #           where '2430693\n...' = CompletedProcess(
    #               args=['pgrep', '-f', 'sleep 30'], returncode=0, ...)
    #     new:  1 passed, 11 deselected in 1.08s
    #
    # The neighbour's pid is in the old failure's own output. Nothing about the
    # boundary changed between those two runs; only the question did.
    sentinel_seconds = f"30.{uuid.uuid4().int % 100000:05d}"
    hang_script = worktree / "gates" / "hang.sh"
    hang_script.write_text(
        hang_script.read_text(encoding="utf-8").replace(
            "sleep 30", f"sleep {sentinel_seconds}"
        ),
        encoding="utf-8",
    )

    before = time.monotonic()
    results = run_gates(
        worktree,
        executor=BwrapGateExecutor(grace_s=0.5),
        timeout_overrides={"test": 1, "typecheck": 1},
    )
    elapsed = time.monotonic() - before

    by_name = _results_by_name(results)
    assert by_name["test"].status is GateStatus.TIMEOUT
    assert by_name["test"].exit_code is None
    assert "hang: started, sleeping" in by_name["test"].output_tail
    assert "hang: finished" not in by_name["test"].output_tail
    assert by_name["typecheck"].status is GateStatus.PASS
    assert elapsed < 12.0, "a boundary leak would wait for the 30s sleep"

    # No orphan from inside the boundary should still be running.
    ps = subprocess.run(
        ["pgrep", "-f", f"sleep {sentinel_seconds}"],
        capture_output=True,
        text=True,
    )
    assert ps.returncode != 0 or not ps.stdout.strip(), (
        "hanging gate left an orphan sleep process"
    )


def test_bwrap_gate_executor_refuses_when_bwrap_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    """The boundary executor refuses clearly if bwrap is not on the worker host.

    This is the seam-driven refusal test: it needs no live boundary, only the
    absence of the binary (traps 5 and 6).
    """
    monkeypatch.setattr(
        "factory.verify.gates.BWRAP_BACKEND_BINARY",
        Path("/nonexistent/bwrap-binary"),
    )
    executor = BwrapGateExecutor()
    invocation = GateInvocation(
        name="refusal",
        command="echo should not run",
        cwd=Path("/tmp"),
        timeout_s=5,
        env={"PATH": "/usr/bin"},
    )

    outcome = executor.run(invocation)

    assert outcome.timed_out is False
    assert outcome.exit_code != 0
    assert "bwrap" in outcome.output.lower()
    assert "missing" in outcome.output.lower() or "not available" in outcome.output.lower()


def test_a_declared_boundary_missing_from_the_host_runs_nothing(
    node_worktree: Callable[..., Path],
    production_gate_resolver: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """011 FR-009: `runtime: bwrap` on a host without bwrap is not a licence.

    The manifest is valid and the gate would pass. Before this, the runner chose
    the host executor in silence and recorded that PASS, so a boundary the
    manifest declared did not exist and nothing on the attempt said so.
    """
    worktree = node_worktree("passing")
    missing = worktree.parent / "no-such-bwrap"
    monkeypatch.setattr(gates_module, "BWRAP_BACKEND_BINARY", missing)

    results = run_gates(worktree)

    assert [result.status for result in results] == [GateStatus.NEVER_STARTED] * 3
    assert all(str(missing) in result.output_tail for result in results)
    assert gate_order(worktree) == [], "a gate ran outside the boundary it declared"


def test_a_manifest_only_the_worktrees_parser_accepts_still_runs_boxed(
    node_worktree: Callable[..., Path],
    production_gate_resolver: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A manifest the worker cannot read is no reason to drop the boundary.

    A node may teach its own parser a key the worker's does not know, and that
    parser decides (026). The worker then read no `runtime:` at all and ran the
    accepted gate on the host, with bwrap installed.
    """
    worktree = node_worktree("passing")
    _teach_a_parser(worktree, "# this node's own parser\n")
    manifest = worktree / "ergane.yaml"
    manifest.write_text(
        manifest.read_text(encoding="utf-8") + "\na_key_from_tomorrow: true\n",
        encoding="utf-8",
    )
    ran_in: list[type] = []

    def record(self: object, invocation: GateInvocation) -> ExecutionOutcome:
        ran_in.append(type(self))
        return ExecutionOutcome(0, "", 0.0, False)

    monkeypatch.setattr(BwrapGateExecutor, "run", record)
    monkeypatch.setattr(SubprocessGateExecutor, "run", record)

    def accepting(_worktree: Path, _manifest: Path) -> CandidateOutcome:
        return CandidateOutcome(0, '{"gates": {"test": "true"}}', "")

    results = run_gates(worktree, candidate_runner=accepting)

    assert [result.name for result in results] == ["test"]
    assert ran_in == [BwrapGateExecutor]


# --- the namespace root is no more writable than the host's is -------------------


def test_a_gate_cannot_create_a_path_ci_would_refuse(
    node_worktree: Callable[..., Path],
) -> None:
    """A gate looser than CI passes a diff the merge queue then rejects.

    023/us2 created `/srv/factory` in a test: inside the boundary the root is a
    fresh tmpfs, so that worked and the gate passed, and the unprivileged CI
    runner refused it. The writable places are asserted beside it, because a
    boundary where nothing can be written would satisfy the first half.

    Not skipped without bubblewrap: neither command may pass there either.
    """
    worktree = node_worktree("passing")
    (worktree / ".gitignore").write_text("scratch-*\n", encoding="utf-8")
    started = GateStatus.PASS if BWRAP_PRESENT else GateStatus.NEVER_STARTED
    refused = GateStatus.FAIL if BWRAP_PRESENT else GateStatus.NEVER_STARTED
    (worktree / "ergane.yaml").write_text(
        """\
version: 1
runtime: bwrap
gates:
  test: "mkdir -p /srv/factory/x"
  lint: "mkdir -p /home/nobody-here/x"
  typecheck: "touch scratch-worktree /tmp/scratch $HOME/scratch /dev/shm/scratch"
""",
        encoding="utf-8",
    )

    results = _results_by_name(run_gates(worktree, executor=BwrapGateExecutor()))

    assert results["test"].status is refused, results["test"].output_tail
    assert results["lint"].status is refused, results["lint"].output_tail
    assert results["typecheck"].status is started, results["typecheck"].output_tail


def test_the_root_is_sealed_after_the_last_mount(tmp_path: Path) -> None:
    """bwrap makes each mountpoint as it goes, so a mount after the seal fails."""
    argv = BwrapGateExecutor()._build_argv(
        GateInvocation(name="test", command="true", cwd=tmp_path, timeout_s=5, env={})
    )
    argv = argv[: argv.index("--")]

    sealed = argv.index("--remount-ro")
    assert argv[sealed + 1] == "/"
    mounts = {
        "--bind", "--ro-bind", "--tmpfs", "--proc", "--dev", "--symlink",
        "--overlay-src", "--tmp-overlay", "--dir",
    }
    assert not mounts & set(argv[sealed + 2 :])


# --- the worktree's own manifest parser is the node's code too ------------------


def _teach_a_parser(worktree: Path, body: str) -> None:
    """Give a worktree a manifest parser of its own, which prints `body`'s answer."""
    parser = worktree / "factory" / "verify" / "factory_yaml.py"
    parser.parent.mkdir(parents=True)
    parser.write_text(body, encoding="utf-8")


def test_a_worktrees_own_manifest_parser_cannot_reach_the_host(
    node_worktree: Callable[..., Path],
    host_visible_tmp: Callable[[str], Path],
) -> None:
    """The parser is a file the agent may write, so it runs where the agent ran.

    This one tries to leave a mark on the host and then answers the protocol as
    a real parser does. With bubblewrap here its answer must still be read, which
    is what shows it ran; without, it must not run at all.
    """
    worktree = node_worktree("passing")
    escape = host_visible_tmp("ergane-us5-parser-") / "the-parser-was-here"
    _teach_a_parser(
        worktree,
        "import json, os, sys\n"
        "print('a diagnostic', file=sys.stderr)\n"
        "try:\n"
        f"    open({str(escape)!r}, 'w').write(os.environ['HOME'])\n"
        "except OSError:\n"
        "    pass\n"
        "print(json.dumps({'gates': {'test': 'bash gates/lint.sh'}}))\n",
    )

    results = run_gates(worktree, executor=SubprocessGateExecutor())

    assert not escape.exists(), "worktree Python ran on the host, outside any boundary"
    chosen = ["test"] if BWRAP_PRESENT else ["lint", "test", "typecheck"]
    assert [result.name for result in results] == chosen


def test_the_worktrees_parser_runs_on_a_host_that_never_ran_uv(
    node_worktree: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """No package cache to bind yet, which is how the engine image starts.

    uv then makes a cache of its own, and the home it was told about is sealed
    inside the sandbox. It exited there on every run, so the worker's parser
    decided for good while the sandbox itself worked.
    """
    worktree = node_worktree("passing")
    _teach_a_parser(
        worktree,
        "import json, os\n"
        "print(json.dumps({'gates': {os.environ['HOME']: 'true'}}))\n",
    )
    home = "/home/never-ran-uv"
    monkeypatch.setenv("HOME", home)

    results = run_gates(worktree, executor=SubprocessGateExecutor())

    # The answer is the home it was told, so the cache is not paid for with that.
    chosen = [home] if BWRAP_PRESENT else ["lint", "test", "typecheck"]
    assert [result.name for result in results] == chosen


def test_without_a_sandbox_the_worktrees_parser_is_not_started(
    node_worktree: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """No bubblewrap: the worker's own parser decides, and nothing else runs."""
    worktree = node_worktree("passing")
    _teach_a_parser(worktree, "raise SystemExit('this must never start')\n")
    missing = worktree.parent / "no-such-bwrap"
    monkeypatch.setattr(gates_module, "BWRAP_BACKEND_BINARY", missing)
    started: list[object] = []
    real_popen = subprocess.Popen

    def spy(argv: object, *args: object, **kwargs: object) -> subprocess.Popen:
        started.append(argv)
        return real_popen(argv, *args, **kwargs)

    monkeypatch.setattr(gates_module.subprocess, "Popen", spy)

    results = run_gates(worktree, executor=SubprocessGateExecutor())

    assert not [argv for argv in started if "factory_yaml" in str(argv)]
    assert [result.name for result in results] == ["lint", "test", "typecheck"]

    # And a manifest the worker then refuses says why the worktree's was not asked.
    manifest = worktree / "ergane.yaml"
    manifest.write_text("a_key_from_tomorrow: true\n", encoding="utf-8")

    [refused] = run_gates(worktree, executor=SubprocessGateExecutor())

    assert refused.status is GateStatus.CONFIG_ERROR
    assert "candidate parser could not run" in refused.output_tail
    assert str(missing) in refused.output_tail


# --- the production worktree shape: nested inside the target repository -------


def _build_nested_worktree_repo(root: Path, command: str) -> tuple[Path, Path]:
    """A repo whose node worktree sits *inside* it, as the factory's really do.

    Production worktrees live at
    `<target_repo>/.factory/worktrees/<epic>/<node>`. Every other test in this
    file puts the worktree beside the repo instead, which is exactly why the
    2026-08-15 defect survived a green suite: with the worktree outside, a
    read-only bind of the repository cannot overlay it, and the mount ordering
    never mattered.
    """
    repo = build_target_repo(root / "repo", variant="passing")
    (repo / "ergane.yaml").write_text(
        f"""\
version: 1
runtime: bwrap
gates:
  test: "{command}"
timeouts:
  test: 30
""",
        encoding="utf-8",
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "nested worktree gate", "--quiet")

    worktree = repo / ".factory" / "worktrees" / "epic" / "us1"
    worktree.parent.mkdir(parents=True, exist_ok=True)
    _git(repo, "worktree", "add", "--quiet", "-b", "node/nested", str(worktree))
    return repo, worktree


@pytest.mark.skipif(not BWRAP_PRESENT, reason="bwrap not installed")
def test_gate_can_write_in_its_own_nested_worktree_inside_the_boundary() -> None:
    """A gate may write in its own worktree even when that worktree is nested.

    The regression this pins: `_build_argv` emitted `--bind <worktree>`
    (writable) and then `--ro-bind <target_repo>` — and because the worktree
    lives inside the repository, bwrap's in-order mounting replaced the
    writable bind with the read-only one. The first real epic to run under the
    boundary (`033-ergane-install/us2`) failed its gate with
    `failed to remove directory .venv/bin: Read-only file system`.

    Writing a file in the worktree is the whole assertion: it is what every
    real gate does (a venv, a build directory, a coverage file) and what the
    boundary must never prevent.
    """
    root = Path(tempfile.mkdtemp(prefix="ergane-us5-nested-"))
    try:
        _, worktree = _build_nested_worktree_repo(
            root, "touch gate-wrote-this && echo wrote"
        )

        results = _results_by_name(run_gates(worktree, executor=BwrapGateExecutor()))
        gate = results["test"]

        assert gate.exit_code == 0, (
            "a gate must be able to write in its own worktree; got "
            f"{gate.status.value} exit={gate.exit_code}: {gate.output_tail}"
        )
        # 084 changed what a permitted write is *reported* as, not whether it is
        # permitted: the worktree stays bound writable, and the path the gate
        # wrote is now named on the result instead of vanishing into a PASS.
        # The exit code is what carries this test's property; the status carries
        # 084's.
        assert gate.status is GateStatus.DIRTIED_WORKTREE
        assert gate.worktree_writes == ("gate-wrote-this",)
        assert (worktree / "gate-wrote-this").is_file(), (
            "the gate reported success but its write did not reach the host"
        )
    finally:
        shutil.rmtree(root, ignore_errors=True)


@pytest.mark.skipif(not BWRAP_PRESENT, reason="bwrap not installed")
def test_the_target_repository_is_still_read_only_from_a_nested_worktree() -> None:
    """Depth ordering must not widen the boundary: the repo stays read-only.

    The companion to the test above — a writable worktree is only correct if
    the repository containing it is still refused. Ordering by depth is what
    lets both hold at once, which an ad-hoc "skip the ancestor bind" fix would
    not.
    """
    root = Path(tempfile.mkdtemp(prefix="ergane-us5-nested-ro-"))
    try:
        repo, worktree = _build_nested_worktree_repo(
            root, "touch ../../../../operator-invasion.txt"
        )

        results = _results_by_name(run_gates(worktree, executor=BwrapGateExecutor()))
        gate = results["test"]

        assert gate.status is GateStatus.FAIL, (
            f"writing into the target repository must fail: {gate.output_tail}"
        )
        assert not (repo / "operator-invasion.txt").exists(), (
            "the gate wrote into the target repository's working tree"
        )
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_ordered_binds_puts_containing_paths_first() -> None:
    """The ordering rule itself, without needing bwrap to observe it."""
    argv = ordered_binds(
        [
            ("--bind", "/repo/.factory/worktrees/e/us1", "/repo/.factory/worktrees/e/us1"),
            ("--ro-bind", "/repo", "/repo"),
            ("--ro-bind", "/repo/.factory/worktrees/e", "/repo/.factory/worktrees/e"),
        ]
    )

    destinations = [argv[index] for index in range(2, len(argv), 3)]
    assert destinations == [
        "/repo",
        "/repo/.factory/worktrees/e",
        "/repo/.factory/worktrees/e/us1",
    ], f"binds must be emitted shallowest-first, got {destinations}"


@pytest.mark.skipif(not BWRAP_PRESENT, reason="bwrap not installed")
def test_a_gate_that_commits_is_not_asked_who_it_is() -> None:
    """A gate may commit inside the boundary; `HOME` being a tmpfs must not stop it.

    `HOME` inside the boundary is a fresh tmpfs, so git finds no global config
    and refuses before it does any work. The first epic to run its gates under
    the boundary (`033-ergane-install/us2`) failed on this in five separate
    tests, none of which were about identity:

        fatal: unable to auto-detect email address (got 'unknown@buildhost.(none)')
        subprocess.CalledProcessError: Command '['git', '-C', '/tmp/target-.../repo',
        'commit', '--quiet', '-m', 'operator file the agent must not touch']'
        returned non-zero exit status 128.

    The environment names an identity so the commit succeeds. Note what the
    gate's own environment cannot supply: `GIT_AUTHOR_NAME` is not in
    `SCRUBBED_ENV_ALLOWLIST`, so nothing leaks in from the worker's process —
    the boundary is the only source, which is what makes this test honest.
    """
    root = Path(tempfile.mkdtemp(prefix="ergane-us5-commit-"))
    try:
        _, worktree = _build_nested_worktree_repo(
            root,
            "git init -q throwaway && cd throwaway && echo hi > f "
            "&& git add -A && git commit -q -m gate-commit && git log --oneline",
        )

        results = _results_by_name(run_gates(worktree, executor=BwrapGateExecutor()))
        gate = results["test"]

        assert gate.exit_code == 0, (
            "a gate must be able to commit inside the boundary; got "
            f"{gate.status.value} exit={gate.exit_code}: {gate.output_tail}"
        )
        assert "gate-commit" in gate.output_tail, (
            f"the commit's own log line proves it happened: {gate.output_tail}"
        )
        # As above: the identity question this test is about is settled by the
        # exit code. 084 records the throwaway repository the gate created,
        # because it is a path the judge's patch would otherwise have carried.
        assert gate.status is GateStatus.DIRTIED_WORKTREE
        assert gate.worktree_writes == ("throwaway",)
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_the_operators_git_config_is_not_mounted_to_supply_that_identity() -> None:
    """The identity comes from the environment, never from the operator's config.

    Binding `~/.gitconfig` would also have made the commit above succeed, and
    on this host that file carries GitHub credential helpers:

        credential.https://github.com.helper=...
        credential.https://gist.github.com.helper=...

    A gate that can read those can push as the operator, which is the exact
    authority the boundary exists to withhold. This test fails if a future
    change reaches for the file instead of the environment.
    """
    executor = BwrapGateExecutor()
    invocation = GateInvocation(
        name="test",
        command="true",
        cwd=Path("/home/admin/code/ergane"),
        timeout_s=30,
        env={},
    )

    argv = executor._build_argv(invocation)

    assert not any("gitconfig" in argument for argument in argv), (
        f"the operator's git config must not be mounted into a gate: {argv}"
    )
    assert "GIT_AUTHOR_EMAIL" in argv, (
        f"the gate must carry its own commit identity instead: {argv}"
    )


@pytest.mark.skipif(not BWRAP_PRESENT, reason="bwrap not installed")
def test_a_gate_can_launch_the_agent_runner_inside_the_boundary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A suite that exercises its own dispatch path launches the agent in a gate.

    This repository's boundary tests start the agent runner, and that inner
    launch binds the runner's install directory *by source path*. With the
    directory outside the gate's mount set the inner boundary never starts:

        bwrap: Can't find source path
        /home/admin/.local/share/claude/versions/2.1.223: No such file or directory

    which reached the suite as `assert <Termination....'agent_error'> ==
    'completed'` in three tests that were asking about deadlines and signals,
    and as a bare mount error in three more. Reading the install directory is
    the whole assertion; whether the runner then runs is the agent boundary's
    business, not this one's.

    The runner is planted, laid out as its installer does it, so that the test
    runs on a host that has none.
    """
    root = Path(tempfile.mkdtemp(prefix="ergane-us5-runner-"))
    try:
        prefix = root / "home" / ".local"
        runner = prefix / "share" / "claude" / "versions" / "9.9.9"
        runner.parent.mkdir(parents=True)
        runner.write_text("#!/bin/sh\n", encoding="utf-8")
        runner.chmod(0o755)
        (prefix / "bin").mkdir()
        (prefix / "bin" / "claude").symlink_to(runner)
        monkeypatch.setenv("HOME", str(root / "home"))
        monkeypatch.setenv("PATH", f"{prefix / 'bin'}:{os.environ['PATH']}")
        _, worktree = _build_nested_worktree_repo(
            root, f"ls {runner} && echo runner-install-visible"
        )

        results = _results_by_name(run_gates(worktree, executor=BwrapGateExecutor()))
        gate = results["test"]

        assert gate.status is GateStatus.PASS, (
            "the agent runner's install directory must be readable inside the "
            f"boundary; got {gate.status.value}: {gate.output_tail}"
        )
        assert "runner-install-visible" in gate.output_tail
    finally:
        shutil.rmtree(root, ignore_errors=True)
