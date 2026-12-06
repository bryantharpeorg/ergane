"""The `promote` scaffold: pure findings-in/text-out.

Written before `factory/doctor/scaffold.py` exists (T015 precedes T018): until
the module lands, tests here fail at import.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pytest

from factory.doctor.models import Finding, Severity, Status
from factory.doctor.scaffold import scaffold_spec
from factory.verify.criteria import parse_spec
from factory.verify.models import RequirementKind
from factory.workgraph.derive import DerivationError, derive_workgraph
from tests.test_198_us2_refinement_record import _checked, _pair


@pytest.fixture
def sample_findings() -> list[Finding]:
    return [
        Finding(
            key="interpreter/fire-and-forget-node-tasks",
            category="interpreter",
            severity=Severity.CRITICAL,
            status=Status.OPEN,
            summary="Node coroutines are dispatched fire-and-forget.",
            refs=["factory/workgraph/workflow.py:647-652"],
            notes="B1. Cheap partial belongs to the bugfix epic.",
            source="audit-2026-08-07",
            occurrences=1,
            first_seen="",
            last_seen="",
            promoted_spec=None,
            resolved_at=None,
            resolution=None,
        ),
        Finding(
            key="temporal/node-child-workflows",
            category="temporal",
            severity=Severity.WARNING,
            status=Status.OPEN,
            summary="Every node attempt runs inside one EpicWorkflow history.",
            refs=["factory/workgraph/workflow.py"],
            notes="T1 -> node-child-workflows epic.",
            source="audit-2026-08-07",
            occurrences=2,
            first_seen="",
            last_seen="",
            promoted_spec=None,
            resolved_at=None,
            resolution=None,
        ),
    ]


def test_scaffold_frontmatter_is_draft(sample_findings: list[Finding]) -> None:
    from factory.doctor.scaffold import scaffold_spec

    spec_text, _plan, _tasks = scaffold_spec(
        slug="audit-fixups",
        findings=sample_findings,
        specs_root="specs",
        target_repo=".",
    )
    assert spec_text.startswith("---\n")
    assert "state: draft" in spec_text.split("---\n")[1]


def test_scaffold_has_one_story_per_finding(sample_findings: list[Finding]) -> None:
    from factory.doctor.scaffold import scaffold_spec

    spec_text, _plan, _tasks = scaffold_spec(
        slug="audit-fixups", findings=sample_findings, specs_root="specs", target_repo="."
    )
    assert "### User Story 1 - Node coroutines are dispatched fire-and-forget. (Priority: P2)" in spec_text
    assert "### User Story 2 - Every node attempt runs inside one EpicWorkflow history. (Priority: P2)" in spec_text


def test_scaffold_folds_evidence_verbatim(sample_findings: list[Finding]) -> None:
    from factory.doctor.scaffold import scaffold_spec

    spec_text, _plan, _tasks = scaffold_spec(
        slug="audit-fixups", findings=sample_findings, specs_root="specs", target_repo="."
    )
    assert "Node coroutines are dispatched fire-and-forget." in spec_text
    assert "factory/workgraph/workflow.py:647-652" in spec_text
    assert "B1. Cheap partial belongs to the bugfix epic." in spec_text
    assert "Every node attempt runs inside one EpicWorkflow history." in spec_text
    assert "T1 -> node-child-workflows epic." in spec_text


def test_scaffold_has_scenario_stubs_matching_criteria_parser(
    sample_findings: list[Finding],
) -> None:
    from factory.doctor.scaffold import scaffold_spec

    spec_text, _plan, _tasks = scaffold_spec(
        slug="audit-fixups", findings=sample_findings, specs_root="specs", target_repo="."
    )
    # Every story must declare acceptance scenarios and each item must carry
    # bold Given/When/Then segments (factory.verify.criteria._STEP_RE).
    requirements = parse_spec(spec_text)
    stories = [r for r in requirements if r.kind is RequirementKind.STORY]
    assert len(stories) == 2
    for story in stories:
        assert story.scenarios, f"{story.key} has no scenarios"
        for scenario in story.scenarios:
            assert scenario.steps
            assert any(step.startswith("**Given") for step in scenario.steps)
            assert any(step.startswith("**When") for step in scenario.steps)
            assert any(step.startswith("**Then") for step in scenario.steps)


def test_scaffold_has_one_fr_bullet_per_finding_with_obligation(
    sample_findings: list[Finding],
) -> None:
    from factory.doctor.scaffold import scaffold_spec

    spec_text, _plan, _tasks = scaffold_spec(
        slug="audit-fixups", findings=sample_findings, specs_root="specs", target_repo="."
    )
    assert "- **FR-001**: The factory MUST" in spec_text
    assert "- **FR-002**: The factory MUST" in spec_text
    requirements = parse_spec(spec_text)
    frs = [r for r in requirements if r.kind is RequirementKind.FUNCTIONAL]
    assert len(frs) == 2
    for fr in frs:
        assert "MUST" in fr.body or "SHALL" in fr.body


def test_scaffold_has_work_graph_covering_every_story(
    sample_findings: list[Finding],
) -> None:
    from factory.doctor.scaffold import scaffold_spec

    spec_text, _plan, _tasks = scaffold_spec(
        slug="audit-fixups", findings=sample_findings, specs_root="specs", target_repo="."
    )
    assert "## Work Graph" in spec_text
    assert "US1:" in spec_text
    assert "US2:" in spec_text


def test_scaffold_compiles_with_zero_rejections(
    sample_findings: list[Finding],
) -> None:
    from factory.doctor.scaffold import scaffold_spec

    spec_text, _plan, _tasks = scaffold_spec(
        slug="audit-fixups", findings=sample_findings, specs_root="specs", target_repo="."
    )
    graph = derive_workgraph(
        spec_text,
        epic_id="audit-fixups",
        feature="audit-fixups",
        specs_root="specs",
        target_repo=".",
    )
    assert graph.epic_id == "audit-fixups"
    assert len(graph.nodes) == 2
    assert {n.story_key for n in graph.nodes} == {"US1", "US2"}


def test_scaffold_rejects_zero_findings() -> None:
    from factory.doctor.scaffold import scaffold_spec

    with pytest.raises(ValueError):
        scaffold_spec(slug="empty", findings=[], specs_root="specs", target_repo=".")


# --- 276 US2 (D-090): a story ends at its development command. ------------
# The factory runs the declared gates on the builder's worktree after it
# stops, so no scaffold or skill text tells the builder to run them. These
# tests live here, and not in a new module, by operator ruling of 2026-12-06.

VERIFICATION_TASK = (
    "- [ ] Development command passes green; "
    "the factory runs the declared gates after you stop."
)
#: The builder-facing text this spec removes from every scaffold.
OLD_TEXT = ("Final gate command passes green", "run the gate command")
SKILL = Path(__file__).resolve().parent.parent / ".agents" / "skills" / "refine-spec" / "SKILL.md"

#: The demonstration scaffold's `tasks.md` bytes, recorded at base 8d7885a
#: before any edit.
DEMONSTRATION_TASKS_SHA256 = "2429127963bba7e162b1b276f8bf09c4f6a2313680545e60629bb181337b4822"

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

    assert hashlib.sha256(tasks_md.encode()).hexdigest() == DEMONSTRATION_TASKS_SHA256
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
    return tuple(item for item in report.refusals if f"checks.{field}" in item)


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
