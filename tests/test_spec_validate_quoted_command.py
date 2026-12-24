"""A Then-clause quoting a command no declared gate runs is named at validation.

The finp epic asked that `cargo doc` be clean while its manifest declared only
lint, build and test gates. The judge is shown the diff and those gates' results,
so nothing could ever show the clause met: two attempts were refused on it and
the epic was killed. Validation read the clause and said nothing, because it
looked at a command only when a runtime phrase stood beside it.

A warning, never a refusal: the command may be one a committed test runs.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from factory.spec import validate_spec
from tests.test_102_judge_evidence_report import _spec_dir

FINP = '`RUSTDOCFLAGS="-D warnings" cargo doc -p finder --no-deps` succeeds.'


def _report(tmp_path: Path, clause: str, gates: dict[str, str]) -> Any:
    repo = tmp_path / "target"
    repo.mkdir()
    declared = "".join(f"  {name}: '{command}'\n" for name, command in gates.items())
    (repo / "ergane.yaml").write_text(
        f"version: 2\nruntime: bwrap\ngates:\n{declared}", encoding="utf-8"
    )
    spec_dir = _spec_dir(tmp_path / "specs", "001-quoted", [("The docs build", [clause])])
    return validate_spec(spec_dir, target_repo=str(repo), specs_root=str(spec_dir.parent))


@pytest.mark.parametrize(
    "clause,gates,command",
    [
        (FINP, {"lint": "cargo clippy", "test": "cargo test"},
         'RUSTDOCFLAGS="-D warnings" cargo doc -p finder --no-deps'),
        # The word `test` inside the command is not evidence for the command.
        ("`cargo test --doc` passes.", {"lint": "cargo clippy"}, "cargo test --doc"),
        ("`npm test` passes.", {"lint": "npm run lint"}, "npm test"),
        ("`npm run build` exits 0.", {"lint": "npm run lint"}, "npm run build"),
        ("`cargo\n   doc --no-deps` is clean.", {"lint": "cargo clippy"}, "cargo doc --no-deps"),
        ("`cargo doc --no-deps` is clean.", {"lint": "cargo doctor"}, "cargo doc --no-deps"),
    ],
    ids=["finp", "test-in-the-command", "npm-test", "npm-run", "wrapped", "longer-word"],
)
def test_a_quoted_command_no_gate_runs_is_a_warning(
    tmp_path: Path, clause: str, gates: dict[str, str], command: str
) -> None:
    report = _report(tmp_path, clause, gates)

    assert report.verdict == "pass", report.refusals
    evidence = report.judge_evidence.as_dict()
    assert evidence["all_provable"] is False
    (warning,) = evidence["warnings"]
    assert warning["scenario_id"] == "US1-S1"
    assert warning["phrases"] == [command]
    assert f"`{command}`" in warning["message"]
    # Both ways out: the gates there are to extend, and the restatement.
    for name in gates:
        assert name in warning["message"]
    assert "proven by a committed test" in warning["message"]


@pytest.mark.parametrize(
    "clause,gates",
    [
        (FINP, {"lint": "cargo clippy && cargo doc --no-deps --workspace"}),
        # The suite's own gate runs a module of the suite, however each spells it.
        ("`pytest tests/page.py -q` passes.", {"unit": "uv run pytest -n auto"}),
        ("`uv run pytest tests/page.py` passes.", {"unit": "uv run pytest -n auto"}),
        ("`cargo doc --no-deps` is clean — proven by a committed test.", {"lint": "cargo clippy"}),
        ("`src/cargo/doc.rs` holds the reader.", {"lint": "cargo clippy"}),
        ("`cargo` is named and so is `make_page`.", {"lint": "cargo clippy"}),
        ("`git status` is clean.", {"lint": "cargo clippy"}),
    ],
    ids=["gate-runs-it", "suite", "suite-through-uv", "committed-test", "path", "symbol",
         "not-a-build-tool"],
)
def test_a_clause_the_judge_can_score_is_not_warned_about(
    tmp_path: Path, clause: str, gates: dict[str, str]
) -> None:
    report = _report(tmp_path, clause, gates)

    evidence = report.judge_evidence.as_dict()
    assert evidence["warnings"] == []
    assert evidence["all_provable"] is True


def test_a_command_beside_a_runtime_phrase_is_still_refused(tmp_path: Path) -> None:
    """The control: the refusal that was there before is untouched."""
    report = _report(tmp_path, "`cargo doc` renders correctly.", {"lint": "cargo clippy"})

    assert [item.layer for item in report.findings if item.severity == "refusal"] == ["evidence"]
