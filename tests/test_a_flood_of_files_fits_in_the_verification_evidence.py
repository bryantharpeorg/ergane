"""A build tree left in the worktree costs an attempt, not the node.

Temporal refuses an activity result over 2 MiB, and a refused result ends the
node with no verdict and nobody asked. A builder that leaves thousands of files
behind used to reach that through three lists that named every one of them: the
Git evidence, the output check's refusals, and the paths a gate wrote. Each list
now names the first of them and says how many there were.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import pytest
from temporalio.converter import default as default_data_converter
from temporalio.testing import ActivityEnvironment

from factory.activities.verify_activities import (
    CaptureAttemptEvidenceInput,
    capture_attempt_evidence,
)
from factory.attestation import read_attempt_evidence
from factory.config import WriteScope
from factory.notify.messages import render_history
from factory.verify.diffcheck import check_output
from factory.verify.gates import ExecutionOutcome, GateInvocation, run_gates
from factory.verify.models import GateResult, GateStatus, OutputCheck
from factory.verify.store import (
    _gate_from_dict,
    _gate_to_dict,
    _output_check_from_dict,
    _output_check_to_dict,
)
from factory.workgraph.prompt import _gate_writes_block, _output_check_block
from tests.target_repo import git
from tests.test_notify import make_result

#: Enough that each list, written out whole, is past the limit.
FLOOD = 16_000
BUILD_TREE = "web/target/" + "incremental-build-output-" * 5
TEMPORAL_LIMIT = 2 * 1024 * 1024


def result_bytes(value: object) -> int:
    """What the activity's result weighs in the converter the factory runs."""
    return len(default_data_converter().payload_converter.to_payload(value).data)


def flood(worktree: Path) -> None:
    tree = worktree / BUILD_TREE
    tree.mkdir(parents=True)
    for index in range(FLOOD):
        (tree / f"{index:05d}.o").write_bytes(b"\x7fELF")


async def test_the_git_evidence_fits_and_the_journal_keeps_every_file(
    node_worktree: Callable[..., Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    worktree = node_worktree()
    base = git(worktree, "rev-parse", "HEAD").strip()
    flood(worktree)
    journal = tmp_path / "attestation.db"
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(journal))

    returned = await ActivityEnvironment().run(
        capture_attempt_evidence,
        CaptureAttemptEvidenceInput(
            evidence_id="e", epic_id="epic", node_id="us1", attempt=1, dispatch="d",
            worktree_path=str(worktree), base_ref=base, attempted_ref="worktree",
            verified_ref="worktree", gate_results=[],
        ),
    )

    [journaled] = read_attempt_evidence(journal)
    assert len(journaled.attempted_files) == len(journaled.verified_files) == FLOOD
    assert result_bytes(journaled) > TEMPORAL_LIMIT, "the flood has to be one"
    assert result_bytes(returned) < TEMPORAL_LIMIT / 2
    assert returned.attempted_commit == journaled.attempted_commit
    kept = len(returned.attempted_files)
    assert 0 < kept < FLOOD
    assert returned.attempted_files == journaled.attempted_files[:kept]


@pytest.fixture
def refused_flood(node_worktree: Callable[..., Path]) -> OutputCheck:
    """The output check of a node that committed a tree its repository ignores."""
    worktree = node_worktree()
    base = git(worktree, "rev-parse", "HEAD").strip()
    flood(worktree)
    git(worktree, "add", "-A")
    git(worktree, "commit", "--quiet", "-m", "the build tree, by accident")
    with (worktree / ".gitignore").open("a", encoding="utf-8") as ignore:
        ignore.write("\nweb/target/\n")
    return check_output(worktree, WriteScope.WORKTREE, base_ref=base)


def test_a_flood_of_refused_paths_fits_and_says_how_many_are_not_listed(
    refused_flood: OutputCheck,
) -> None:
    assert refused_flood.passed is False
    assert result_bytes(refused_flood) < TEMPORAL_LIMIT / 2

    *named, rest = refused_flood.hygiene_violations
    assert all(violation.path.startswith("web/target/") for violation in named)
    assert len(named) + rest.paths == FLOOD
    assert str(rest.paths) in rest.path

    stored = json.loads(json.dumps(_output_check_to_dict(refused_flood)))
    assert _output_check_from_dict(stored).hygiene_violations == [*named, rest]


def test_the_next_attempt_and_the_operator_are_told_the_real_number(
    refused_flood: OutputCheck,
) -> None:
    rest = refused_flood.hygiene_violations[-1]

    assert rest.path in _output_check_block(refused_flood)
    [line] = [
        line
        for line in render_history([make_result(output_check=refused_flood)]).splitlines()
        if "output check" in line
    ]
    assert f"carries {FLOOD} path(s) it may not" in line
    assert f"+{FLOOD - 3} more" in line


class FloodingExecutor:
    """Runs no command: it leaves the flood behind and reports success."""

    def run(self, invocation: GateInvocation) -> ExecutionOutcome:
        flood(Path(invocation.cwd))
        return ExecutionOutcome(exit_code=0, output="ok", duration_s=0.01, timed_out=False)


@pytest.fixture
def flooding_gate(node_worktree: Callable[..., Path], tmp_path: Path) -> GateResult:
    manifest = tmp_path / "ergane.yaml"
    manifest.write_text("version: 1\nruntime: bwrap\ngates:\n  test: build\n", encoding="utf-8")
    [result] = run_gates(node_worktree(), manifest_path=manifest, executor=FloodingExecutor())
    return result


def test_a_gate_that_wrote_a_flood_is_refused_and_the_real_number_is_told(
    flooding_gate: GateResult,
) -> None:
    assert flooding_gate.status is GateStatus.DIRTIED_WORKTREE, flooding_gate.output_tail
    assert flooding_gate.worktree_writes_total == FLOOD
    kept = len(flooding_gate.worktree_writes)
    assert 0 < kept < FLOOD
    assert result_bytes(flooding_gate) < TEMPORAL_LIMIT / 2

    stored = json.loads(json.dumps(_gate_to_dict(flooding_gate)))
    assert _gate_from_dict(stored) == flooding_gate

    assert f"{FLOOD - kept} more" in _gate_writes_block(flooding_gate)
    summary = render_history([make_result(gate_results=[flooding_gate])])
    assert f"wrote {FLOOD} path(s)" in summary
    assert f"+{FLOOD - 3} more" in summary
