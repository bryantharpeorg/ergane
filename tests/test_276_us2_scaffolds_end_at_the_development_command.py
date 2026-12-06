"""US2: scaffolds and refinement guidance leave declared gates to the factory."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from factory.doctor.models import Finding
from factory.doctor.scaffold import scaffold_spec
from tests.test_198_us2_refinement_record import _checked, _pair
from tests.test_doctor_scaffold import sample_findings

VERIFICATION_TASK = (
    "- [ ] Development command passes green; "
    "the factory runs the declared gates after you stop."
)
#: The builder-facing text this spec removes from every scaffold.
OLD_TEXT = ("Final gate command passes green", "run the gate command")
SKILL = Path(__file__).resolve().parent.parent / ".agents" / "skills" / "refine-spec" / "SKILL.md"

#: Recorded from base 8d7885a; this is independent of current scaffold output.
DEMONSTRATION_TASKS = (
    "# Tasks: 276-demo\n\n"
    "## Phase 1: User Story 1 — Demo title\n\n"
    "- [ ] [P] [US1-S1] Write the generator's failing tests around "
    "`factory/doctor/scaffold.py:33 — scaffold_spec` — must fail.\n"
    "- [ ] [US1] Implement the scaffold generator so the tests pass. Anchor with "
    "`factory/doctor/scaffold.py:33 — scaffold_spec`.\n"
    "- [ ] [US1] Paste the validator transcript and the demonstration mode output.\n"
).encode("utf-8")

_SLOT_INPUTS = {
    "slug": "276-demo",
    "title": "Demo title",
    "anchor": "factory/doctor/scaffold.py:33 — scaffold_spec",
}


def _collapsed(text: str) -> str:
    return " ".join(text.split())


@pytest.mark.parametrize("fixes", [[], ["a declared fix"]])
def test_scaffold_without_findings_ends_at_the_development_command(fixes: list[str]) -> None:
    _spec, _plan, tasks_md = scaffold_spec(**_SLOT_INPUTS, fixes=fixes)

    assert tasks_md.endswith(f"## Verification\n\n{VERIFICATION_TASK}")
    for old in OLD_TEXT:
        assert old not in tasks_md


def test_scaffold_from_findings_ends_at_the_development_command(
    sample_findings: list[Finding],
) -> None:
    _spec, _plan, tasks_md = scaffold_spec(
        slug="276-findings", findings=sample_findings, specs_root="specs", target_repo="."
    )

    first, second = (finding.key for finding in sample_findings)
    assert (
        f"- [ ] T001 Implement the fix for `{first}` and run its focused tests." in tasks_md
    )
    assert (
        f"- [ ] T002 Implement the fix for `{second}` and run its focused tests." in tasks_md
    )
    assert tasks_md.endswith(f"## Verification\n\n{VERIFICATION_TASK}\n")
    for old in OLD_TEXT:
        assert old not in tasks_md


@pytest.mark.parametrize("fixes", [[], ["a declared fix"]])
def test_demonstration_scaffold_is_byte_for_byte_unchanged(fixes: list[str]) -> None:
    _spec, _plan, tasks_md = scaffold_spec(**_SLOT_INPUTS, fixes=fixes, demonstration=True)

    assert tasks_md.encode("utf-8") == DEMONSTRATION_TASKS
    assert "## Verification" not in tasks_md
    for old in OLD_TEXT:
        assert old not in tasks_md


def test_refine_spec_skill_leaves_the_declared_gates_to_the_factory() -> None:
    skill = SKILL.read_text(encoding="utf-8")
    match = re.search(
        r"^## Separate checks by boundary\n(.*?)(?=^## |\Z)", skill, re.MULTILINE | re.DOTALL
    )
    assert match, "the skill lost its '## Separate checks by boundary' section"
    section = _collapsed(match.group(1))

    bullet = _collapsed(
        "- `checks.handoff` is the literal `declared_gates`: the gates the factory "
        "runs on the worktree after the builder stops. No development subset is the "
        "handoff boundary. No task tells the builder to run the declared gates; a "
        "story's last task runs `checks.development`."
    )
    assert bullet in section
    assert section.count("`checks.handoff`") == 1


def _boundary_refusals(root: Path, field: str, value: str) -> tuple[str, ...]:
    record = _pair()
    record["stories"]["US1"]["checks"][field] = value
    report = _checked(root, record)[4]
    return report.refusals


@pytest.mark.parametrize("field,literal", [
    ("handoff", "declared_gates"), ("independent", "declared_pipeline"),
])
@pytest.mark.parametrize("value", ["pytest -q tests/test_one.py", "", "development", "None"])
def test_refinement_record_still_refuses_a_boundary_other_than_its_literal(
    tmp_path: Path, field: str, literal: str, value: str,
) -> None:
    refusals = _boundary_refusals(tmp_path, field, value)

    assert len(refusals) == 1
    assert f"must be literal '{literal}'" in refusals[0]


@pytest.mark.parametrize("field,literal", [
    ("handoff", "declared_gates"), ("independent", "declared_pipeline"),
])
def test_refinement_record_still_accepts_the_declared_boundary_literals(
    tmp_path: Path, field: str, literal: str,
) -> None:
    assert _boundary_refusals(tmp_path, field, literal) == ()
