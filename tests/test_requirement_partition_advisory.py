"""A requirement assigned to one story and built by another is said before dispatch.

Interpreter spec 011 gave FR-009 to US1 while the refresh that satisfies it was
US3's task. The judge is shown one story's diff, so US1 could never pass FR-009
and US3's work was never scored against it. Validation was clean, because each
half was fine: the requirement exists, and every task sits in its own story's
slice.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from factory.spec import validate_spec


def _advice(
    tmp_path: Path, us1: str, us2: str, *, us1_implements: str = "FR-001", state: str = "draft"
) -> list[str]:
    """What validation says about a spec whose US2 implements FR-002."""
    target = tmp_path / "target"
    spec_dir = target / "specs" / "001-partition"
    spec_dir.mkdir(parents=True)
    (target / "ergane.yaml").write_text(
        'version: 2\nruntime: bwrap\ngates:\n  test: "true"\n', encoding="utf-8"
    )
    stories = "".join(
        f"### User Story {n} - Story {n} (Priority: P1)\n\nAs an operator, I want {n}.\n\n"
        f"**Acceptance Scenarios**:\n\n1. **Given** {n}, **When** it runs, **Then** a "
        "committed test shows it.\n\n"
        for n in (1, 2)
    )
    (spec_dir / "spec.md").write_text(
        f"---\nstate: {state}\n---\n\n## Requirements\n\n"
        "- **FR-001**: The system MUST store a target.\n"
        "- **FR-002**: The system MUST refresh a target.\n\n"
        f"{stories}## Work Graph\n\n```yaml\n"
        f"US1:\n  depends_on: []\n  implements: [{us1_implements}]\n"
        "US2:\n  depends_on: []\n  depends_on_merged: [US1]\n  implements: [FR-002]\n```\n",
        encoding="utf-8",
    )
    (spec_dir / "plan.md").write_text("# Plan\n\nOne store.\n", encoding="utf-8")
    (spec_dir / "tasks.md").write_text(
        "# Tasks\n\n"
        f"## Phase 1: User Story 1\n\n- [ ] T001 [US1] cover US1-S1 in `app/store.py`{us1}\n\n"
        f"## Phase 2: User Story 2\n\n- [ ] T002 [US2] cover US2-S1 in `app/panel.py`{us2}\n",
        encoding="utf-8",
    )
    report = validate_spec(spec_dir, target_repo=str(target), specs_root=str(spec_dir.parent))
    assert report.verdict == "pass", report.refusals
    assert "slice_coverage" in report.checked
    found = [item for item in report.findings if item.layer == "slice_coverage"]
    assert all(item.severity == "advisory" for item in found)
    return [item.message for item in found]


@pytest.mark.parametrize(
    "citation",
    [" (FR-002)", "\n  and refresh it too, per FR-002", " (FR-001/002)", " (FR-001, FR-002)"],
    ids=["same-line", "continuation", "shorthand", "list"],
)
def test_a_requirement_built_only_in_another_storys_slice_is_named(
    tmp_path: Path, citation: str
) -> None:
    (message,) = _advice(tmp_path, citation, "")

    assert message.startswith("FR-002 is assigned to US2")
    assert "US1's slice (T001)" in message
    assert "own diff" in message
    # `implements` is part of what `--delta` compares: following this advice on a
    # landed story would reopen it with nothing left to show the judge.
    assert "has not landed" in message and "`--delta`" in message


def test_a_landed_spec_is_not_told_to_move_a_requirement(tmp_path: Path) -> None:
    """Nothing of it will be dispatched again, unless somebody makes this edit."""
    assert _advice(tmp_path, " (FR-002)", "", state="landed") == []


@pytest.mark.parametrize(
    "us1,us2",
    [
        (" (FR-002)", " (FR-002)"),
        (" (FR-001, FR-002)", " (FR-001/002)"),
        (" (FR-001, FR-002)", " (FR-001 to FR-003)"),
        ("", ""),
        ("", " (FR-002)"),
        ("\n\n```text\n- [ ] T009 quoted, FR-002\n```", ""),
    ],
    ids=["both", "owner-by-shorthand", "owner-by-range", "nobody", "owner", "fenced"],
)
def test_a_requirement_its_own_story_works_on_or_nobody_cites_is_silent(
    tmp_path: Path, us1: str, us2: str
) -> None:
    assert _advice(tmp_path, us1, us2) == []


def test_a_requirement_two_stories_implement_is_silent_when_either_does_the_work(
    tmp_path: Path,
) -> None:
    assert _advice(tmp_path, " (FR-002)", "", us1_implements="FR-001, FR-002") == []
