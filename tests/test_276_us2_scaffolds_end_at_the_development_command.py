"""276 US2: scaffolds and refinement end a story at its development command.

A scaffolded `tasks.md` tells the builder to run its development command and
leaves the declared gates to the factory (FR-005). The refine-spec skill says
who runs `checks.handoff` and when (FR-006), while the refinement record still
requires the literals `declared_gates` and `declared_pipeline` (FR-007).
"""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

import pytest
import yaml

from factory.doctor.models import Finding, Severity
from factory.doctor.scaffold import scaffold_spec
from factory.spec.refinement import check_refinement_record

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL = REPO_ROOT / ".agents" / "skills" / "refine-spec" / "SKILL.md"

VERIFICATION_TASK = (
    "- [ ] Development command passes green; the factory runs the declared gates "
    "after you stop."
)
RETIRED_GATE_TEXT = ("Final gate command passes green", "run the gate command")

#: sha256 of the demonstration trio's three texts, joined with NUL, at the base
#: revision (plan trap 4), recorded before this story edited anything.
DEMONSTRATION_AT_BASE = "b6ed84b6439a51eff9d457359c337fbc4e0503cd5aed3fb4bf3608e617e5d972"

SLUG = "276-demo"
NEW_SPEC = dict(slug=SLUG, title="A demonstration of the scaffold", anchor="factory/a.py:10 - a_sym")


def _finding(key: str) -> Finding:
    return Finding(
        key=key,
        category="tests",
        severity=Severity.WARNING,
        status="OPEN",
        summary=f"{key} fails sometimes.",
        refs=["factory/b.py:20 - b_sym"],
        notes=None,
        source="audit",
        occurrences=1,
        first_seen="",
        last_seen="",
        promoted_spec=None,
        resolved_at=None,
        resolution=None,
    )


def _trio(texts: tuple[str, str, str]) -> dict[str, str]:
    return dict(zip(("spec.md", "plan.md", "tasks.md"), texts))


def _findings_trio() -> dict[str, str]:
    return _trio(
        scaffold_spec(slug="from-findings", findings=[_finding("flaky/a"), _finding("flaky/b")])
    )


def _assert_no_gate_instruction(tasks: str) -> None:
    assert RETIRED_GATE_TEXT[0] not in tasks
    assert RETIRED_GATE_TEXT[1] not in tasks
    verification = tasks.split("## Verification\n", 1)[1].strip().splitlines()
    assert verification == [VERIFICATION_TASK]


def test_new_spec_without_findings_ends_at_the_development_command() -> None:
    tasks = _trio(scaffold_spec(**NEW_SPEC))["tasks.md"]
    _assert_no_gate_instruction(tasks)
    assert tasks.rstrip().endswith("## Verification\n\n" + VERIFICATION_TASK)


@pytest.mark.parametrize("fixes", [None, ["Carry the fix."]])
def test_new_spec_with_fixes_ends_at_the_development_command(fixes: list[str] | None) -> None:
    tasks = _trio(scaffold_spec(**NEW_SPEC, fixes=fixes))["tasks.md"]
    _assert_no_gate_instruction(tasks)


def test_findings_scaffold_ends_at_the_development_command() -> None:
    tasks = _findings_trio()["tasks.md"]
    _assert_no_gate_instruction(tasks)
    implementation = tasks.split("## Implementation\n", 1)[1].split("## Verification", 1)[0]
    assert [line for line in implementation.splitlines() if line] == [
        "- [ ] T001 Implement the fix for `flaky/a` and run its focused tests.",
        "- [ ] T002 Implement the fix for `flaky/b` and run its focused tests.",
    ]


def test_demonstration_scaffold_is_byte_for_byte_what_it_was() -> None:
    trio = _trio(scaffold_spec(**NEW_SPEC, demonstration=True))
    digest = hashlib.sha256("\0".join(trio[name] for name in trio).encode()).hexdigest()
    assert digest == DEMONSTRATION_AT_BASE
    assert "## Verification" not in trio["tasks.md"]


def _collapsed(text: str) -> str:
    return " ".join(text.split())


def test_skill_says_the_factory_runs_the_handoff_gates() -> None:
    skill = _collapsed(SKILL.read_text(encoding="utf-8"))
    section = skill.split("## Separate checks by boundary", 1)[1].split("\n## ", 1)[0]
    bullet = _collapsed(
        "`checks.handoff` is the literal `declared_gates`: the gates the factory runs "
        "on the worktree after the builder stops. No development subset is the handoff "
        "boundary. No task tells the builder to run the declared gates; a story's last "
        "task runs `checks.development`."
    )
    assert f"- {bullet}" in section
    assert "the literal `declared_gates`; no development subset is the handoff boundary" not in skill
    assert "- `checks.independent` is the literal `declared_pipeline`; no local run is the independent boundary." in section


def _story_record(handoff: str, independent: str = "declared_pipeline") -> dict[str, object]:
    return {
        "tests": [{
            "path": "tests/example.py",
            "status": "new",
            "disposition": "add",
            "assertion": "the bounded behavior is asserted",
            "decision": "spec.md:FR-001",
        }],
        "preserved_behavior": ["the bounded behavior remains deterministic"],
        "checks": {
            "development": ["uv run pytest tests/example.py"],
            "handoff": handoff,
            "independent": independent,
            "release": ["release owner: docs/decisions.md"],
        },
        "writes": ["factory/one.py"],
        "no_write_reason": "",
        "shared_writes": [],
        "open_questions": [],
    }


def _record_target(tmp_path: Path, record: dict[str, object]) -> tuple[Path, Path, Path]:
    target = tmp_path / "target"
    (target / "factory").mkdir(parents=True)
    (target / "tests").mkdir()
    (target / "docs").mkdir()
    (target / "ergane.yaml").write_text("version: 1\n", encoding="utf-8")
    (target / "docs" / "decisions.md").write_text("# Decisions\n", encoding="utf-8")
    (target / "factory" / "one.py").write_text("ONE = 1\n", encoding="utf-8")
    (target / "tests" / "example.py").write_text("def test_example(): pass\n", encoding="utf-8")
    specs_root = tmp_path / "specs"
    spec_dir = specs_root / "001-fixture"
    spec_dir.mkdir(parents=True)
    (spec_dir / "spec.md").write_text("# Feature Specification: Fixture\n", encoding="utf-8")
    (spec_dir / "tasks.md").write_text("# Tasks\n", encoding="utf-8")
    (spec_dir / "plan.md").write_text(
        "# Plan\n\n## Refinement Record\n\n```yaml\n"
        + yaml.safe_dump({"version": 1, "reviewed_revision": "HEAD", "stories": {"US1": record}},
                         sort_keys=False)
        + "```\n",
        encoding="utf-8",
    )
    for command in (
        ["git", "init", "-q", str(target)],
        ["git", "-C", str(target), "add", "."],
        ["git", "-C", str(target), "-c", "user.email=t@example", "-c", "user.name=T",
         "commit", "-qm", "fixture"],
    ):
        subprocess.run(command, check=True)
    return target, specs_root, spec_dir


def _refusals_for(tmp_path: Path, record: dict[str, object]) -> tuple[str, ...]:
    target, specs_root, spec_dir = _record_target(tmp_path, record)
    report = check_refinement_record(spec_dir, graph=None, target_repo=target, specs_root=specs_root)
    assert "coverage: derived graph unavailable" in report.skipped[0]
    return report.refusals


def test_record_with_the_literal_handoff_is_not_refused(tmp_path: Path) -> None:
    assert _refusals_for(tmp_path, _story_record("declared_gates")) == ()


@pytest.mark.parametrize("handoff", ["uv run pytest -q tests/", "", "DECLARED_GATES"])
def test_record_still_refuses_a_handoff_other_than_declared_gates(
    tmp_path: Path, handoff: str
) -> None:
    refusals = _refusals_for(tmp_path, _story_record(handoff))
    assert any(
        "US1.checks.handoff" in refusal
        and "must be literal 'declared_gates'" in refusal
        for refusal in refusals
    )
    assert len(refusals) == 1


@pytest.mark.parametrize("independent", ["uv run pytest -q", ""])
def test_record_still_refuses_an_independent_other_than_declared_pipeline(
    tmp_path: Path, independent: str
) -> None:
    refusals = _refusals_for(tmp_path, _story_record("declared_gates", independent))
    assert len(refusals) == 1
    assert "must be literal 'declared_pipeline'" in refusals[0]
