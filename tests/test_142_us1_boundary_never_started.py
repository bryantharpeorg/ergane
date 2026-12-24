"""142 US1 — a boundary that never started is not a gate that failed.

The boundary's refusal is a field on the outcome, never an exit code: a command
that ran can exit 127 too. Every assertion here reads the field, the status or
the verdict a run produced. The refusal arms are driven through
`BwrapGateExecutor` constructed directly, which is also what
`resolve_gate_executor` hands a gate whatever the host has installed;
`tests/test_us5_gates.py` holds the resolver to that.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from factory.verify import gates as gates_module
from factory.verify import toolchain as toolchain_module
from factory.verify.gates import (
    BwrapGateExecutor,
    ExecutionOutcome,
    GateInvocation,
    SubprocessGateExecutor,
    _to_result,
)
from factory.verify.models import (
    GateResult,
    GateStatus,
    OutputCheck,
    OverallVerdict,
    VerificationForm,
    VerificationResult,
    boundary_never_ran,
    compose_result,
    gates_passed,
)
from tests.test_toolchain_discovery import PlantedHost

SPEC_DIR = "specs/142-an-attempt-the-story-never-got-is-not-charged-to-it"


def _detonate(*args: object, **kwargs: object) -> None:
    raise AssertionError("a gate forked although its boundary refused before the command")


def _invocation(
    name: str = "test", command: str = "true", cwd: Path = Path(".")
) -> GateInvocation:
    return GateInvocation(name=name, command=command, cwd=cwd, timeout_s=30, env={})


def _gate(status: GateStatus, name: str = "lint") -> GateResult:
    """A gate result shaped the way the boundary records each status."""
    if status is GateStatus.NEVER_STARTED:
        exit_code: int | None = 127
    elif status in (GateStatus.TIMEOUT, GateStatus.CONFIG_ERROR):
        exit_code = None
    else:
        exit_code = 0 if status is GateStatus.PASS else 3
    return GateResult(
        name=name,
        command=f"bash gates/{name}.sh",
        status=status,
        exit_code=exit_code,
        duration_s=1.0,
        output_tail=f"{name}: {status.value}",
    )


def _compose(gate_results: list[GateResult]) -> VerificationResult:
    """One attempt's evidence with a passing output check and no judge."""
    return compose_result(
        epic_id="142-an-attempt-the-story-never-got-is-not-charged-to-it",
        node_id="us1",
        attempt=1,
        form=VerificationForm.PHASE,
        gate_results=gate_results,
        output_check=OutputCheck(
            write_scope="worktree",
            has_diff=True,
            expected_artifacts=[],
            artifacts_present=None,
            passed=True,
        ),
        judge=None,
        criteria_sha256="0" * 64,
        spec_ref=f"{SPEC_DIR}/spec.md",
        started_at="2026-11-24T00:00:00Z",
        finished_at="2026-11-24T00:00:01Z",
    )


# --- FR-001: the refusal is a field, on each refusal arm -------------------------


def test_a_missing_sandbox_binary_is_recorded_as_a_command_that_never_started(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    host = PlantedHost(tmp_path)
    monkeypatch.setattr(gates_module, "BWRAP_BACKEND_BINARY", tmp_path / "no-such-bwrap")
    monkeypatch.setattr(subprocess, "Popen", _detonate)

    outcome = BwrapGateExecutor().run(_invocation(cwd=host.worktree))

    assert outcome.never_started is True, "the refusal must say the command never started"
    assert outcome.exit_code == 127
    assert "bwrap" in outcome.output


def test_a_toolchain_that_will_not_resolve_is_recorded_as_a_command_that_never_started(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The copy of `test_a_gate_on_a_host_without_uv_refuses_by_name_before_it_forks`
    # set-up, with the assertion moved from the exit code to the field.
    host = PlantedHost(tmp_path)
    host.plant("git")
    host.activate(monkeypatch)
    monkeypatch.setattr(
        toolchain_module, "_SYSTEM_FALLBACK_DIRS", (str(tmp_path / "empty"),)
    )
    monkeypatch.setattr(gates_module, "BWRAP_BACKEND_BINARY", host.bin_dir / "git")
    monkeypatch.setattr(subprocess, "Popen", _detonate)

    outcome = BwrapGateExecutor().run(_invocation(cwd=host.worktree))

    assert outcome.never_started is True, "a refusal before the fork never started the command"
    assert outcome.exit_code == 127
    assert "'uv'" in outcome.output, f"the refusal must name the tool: {outcome.output}"
    assert not outcome.timed_out


def test_a_command_that_ran_carries_the_default_and_no_refusal(tmp_path: Path) -> None:
    """The control: needs no `bwrap` on the host, because it never uses one."""
    outcome = SubprocessGateExecutor().run(
        GateInvocation(
            name="test",
            command="true",
            cwd=tmp_path,
            timeout_s=30,
            env={"PATH": os.environ.get("PATH", os.defpath)},
        )
    )

    assert outcome.exit_code == 0
    assert outcome.never_started is False


# --- FR-002 and FR-001's other half: the status, beside a command that ran 127 ---


def test_a_refusal_becomes_its_own_status_while_a_command_that_exited_127_stays_fail(
    tmp_path: Path,
) -> None:
    """The pair that fails a diff branching on `exit_code == 127`.

    Both results carry exit 127. Only the never-started outcome may be
    NEVER_STARTED, and the command that ran a `127` of its own accord stays FAIL.
    """
    refusal = "sandbox backend 'bwrap' not available: /nowhere missing on this host"
    refused = ExecutionOutcome(127, refusal, 0.0, False, never_started=True)
    refused_result = _to_result(_invocation(), refused)

    ran = SubprocessGateExecutor().run(
        GateInvocation(
            name="lint",
            command="exit 127",
            cwd=tmp_path,
            timeout_s=30,
            env={"PATH": os.environ.get("PATH", os.defpath)},
        )
    )
    ran_result = _to_result(_invocation(name="lint", command="exit 127"), ran)

    assert ran.exit_code == 127 and ran.never_started is False
    assert refused_result.status is GateStatus.NEVER_STARTED
    assert refused_result.status not in (
        GateStatus.FAIL,
        GateStatus.TIMEOUT,
        GateStatus.CONFIG_ERROR,
        GateStatus.DIRTIED_WORKTREE,
    )
    assert refused_result.exit_code == 127, "the boundary's own exit code is kept"
    assert refusal in refused_result.output_tail, "the boundary's own refusal text is kept"

    assert ran_result.status is GateStatus.FAIL, "a command that ran and exited 127 is a failure"
    assert ran_result.exit_code == 127


# --- FR-003: the deterministic half refuses it, and no verdict moves ----------------


def test_a_never_started_gate_fails_the_deterministic_half_and_no_other_verdict_moves() -> None:
    assert gates_passed([_gate(GateStatus.NEVER_STARTED)]) is False
    assert _compose([_gate(GateStatus.NEVER_STARTED)]).verdict is OverallVerdict.FAIL

    for status, verdict in (
        (GateStatus.PASS, OverallVerdict.PASS),
        (GateStatus.FAIL, OverallVerdict.FAIL),
        (GateStatus.TIMEOUT, OverallVerdict.FAIL),
        (GateStatus.CONFIG_ERROR, OverallVerdict.FAIL),
        (GateStatus.DIRTIED_WORKTREE, OverallVerdict.FAIL),
    ):
        results = [_gate(status)]
        assert gates_passed(results) is (status is GateStatus.PASS), status
        assert _compose(results).verdict is verdict, status


# --- FR-004: the predicate answers "never ran" for the refusal alone ----------------


def test_the_predicate_answers_never_ran_only_when_nothing_in_the_list_started() -> None:
    """Four lists, and a fifth that mixes a refusal with a gate that ran.

    A `CONFIG_ERROR` is a fact about the repository, which the attempt may have
    broken itself, so it ran. An empty list is missing evidence, which this
    module charges rather than excuses: `all(...)` over zero results would say
    "never ran" and hand the attempt a free rung. A predicate written as
    `any(status is NEVER_STARTED)` passes the first four and fails the last,
    which hands a genuine gate failure an uncharged retry.
    """
    assert boundary_never_ran([_gate(GateStatus.NEVER_STARTED)]) is True
    assert boundary_never_ran([_gate(GateStatus.FAIL)]) is False
    assert boundary_never_ran([_gate(GateStatus.CONFIG_ERROR)]) is False
    assert boundary_never_ran([]) is False

    refused = _gate(GateStatus.NEVER_STARTED, "lint")
    failed = _gate(GateStatus.FAIL, "test")
    assert boundary_never_ran([refused, failed]) is False
    assert boundary_never_ran([failed, refused]) is False
    assert boundary_never_ran([refused, _gate(GateStatus.NEVER_STARTED, "test")]) is True
