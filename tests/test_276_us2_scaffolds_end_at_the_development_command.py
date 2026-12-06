"""276 US2: a scaffold and the refine-spec skill end a story at its development command.

D-090: the factory runs the declared gates on the builder's worktree after it
stops, so no scaffold or skill text tells the builder to run them.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pytest

from factory.doctor.models import Finding, Severity, Status
from factory.doctor.scaffold import scaffold_spec
from tests.test_198_us2_refinement_record import _checked, _pair

VERIFICATION_TASK = (
    "- [ ] Development command passes green; "
    "the factory runs the declared gates after you stop."
)
#: The builder-facing text this spec removes from every scaffold.
OLD_TEXT = ("Final gate command passes green", "run the gate command")
SKILL = Path(__file__).resolve().parent.parent / ".agents" / "skills" / "refine-spec" / "SKILL.md"

#: The demonstration scaffold's bytes, recorded at base 8d7885a before any edit.
DEMONSTRATION_TASKS_SHA256 = "2429127963bba7e162b1b276f8bf09c4f6a2313680545e60629bb181337b4822"

_SLOT_INPUTS = {
    "slug": "276-demo",
    "title": "Demo title",
    "anchor": "factory/doctor/scaffold.py:33 — scaffold_spec",
}


def _collapsed(text: str) -> str:
    return " ".join(text.split())


def _findings() -> list[Finding]:
    return [
        Finding(
            key="interpreter/fire-and-forget-node-tasks",
            category="interpreter",
            severity=Severity.CRITICAL,
            status=Status.OPEN,
            summary="Node coroutines are dispatched fire-and-forget.",
            refs=["factory/workgraph/workflow.py:647-652"],
            notes="",
            source="audit-2026-07-08",
            occurrences=1,
            first_seen="",
            last_seen="",
            promoted_spec=None,
            resolved_at=None,
            resolution=None,
        ),
        Finding(
            key="temporal/node-child-workflow",
            category="temporal",
            severity=Severity.WARNING,
            status=Status.OPEN,
            summary="Every node attempt runs inside one EpicWorkflow history.",
            refs=["factory/workgraph/workflow.py"],
            notes="",
            source="audit-2026-07-08",
            occurrences=2,
            first_seen="",
            last_seen="",
            promoted_spec=None,
            resolved_at=None,
            resolution=None,
        ),
    ]


@pytest.mark.parametrize("fixes", [[], ["a declared fix"]])
def test_scaffold_without_findings_ends_at_the_development_command(fixes: list[str]) -> None:
    _spec, _plan, tasks_md = scaffold_spec(**_SLOT_INPUTS, fixes=fixes)

    assert tasks_md.endswith(f"## Verification\n\n{VERIFICATION_TASK}")
    for old in OLD_TEXT:
        assert old not in tasks_md


def test_scaffold_from_findings_ends_at_the_development_command() -> None:
    _spec, _plan, tasks_md = scaffold_spec(
        slug="276-findings", findings=_findings(), specs_root="specs", target_repo="."
    )

    assert "- [ ] T001 Implement the fix for `interpreter/fire-and-forget-node-tasks` and run its focused tests." in tasks_md
    assert "- [ ] T002 Implement the fix for `temporal/node-child-workflow` and run its focused tests." in tasks_md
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


def _handoff_refusals(root: Path, value: str) -> tuple[str, ...]:
    record = _pair()
    record["stories"]["US1"]["checks"]["handoff"] = value
    report = _checked(root, record)[4]
    return tuple(item for item in report.refusals if "checks.handoff" in item)


@pytest.mark.parametrize("value", ["pytest -q tests/test_one.py", "", "development", "None"])
def test_refinement_record_still_refuses_a_handoff_other_than_declared_gates(
    tmp_path: Path, value: str,
) -> None:
    refusals = _handoff_refusals(tmp_path, value)

    assert len(refusals) == 1
    assert "must be literal 'declared_gates'" in refusals[0]


def test_refinement_record_still_accepts_the_literal_declared_gates(tmp_path: Path) -> None:
    assert _handoff_refusals(tmp_path, "declared_gates") == ()
