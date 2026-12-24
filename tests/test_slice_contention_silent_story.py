"""A story whose tasks name no production file is said to be unreadable, not clear.

The slice-contention layer compares the files two stories' tasks name. Epic 072's
US1 named `factory/cli/nouns/spec.py` five times; US2's implementation tasks named
only a test. The layer had nothing to compare, validation was clean, and both
nodes edited that file at the same time.

Advice only, like every other word from this layer: nothing here adds an edge or
moves the exit code.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from factory.spec import validate_spec

FILE = "factory/spec_noun.py"


def _trio(
    tmp_path: Path,
    slices: list[str],
    *,
    graph: dict[int, str] | None = None,
    record: dict[str, dict[str, Any]] | None = None,
    state: str = "draft",
) -> Path:
    """One story per entry of `slices`, each entry being that story's task prose."""
    spec_dir = tmp_path / "target" / "specs" / "001-silent"
    spec_dir.mkdir(parents=True)
    (tmp_path / "target" / "ergane.yaml").write_text(
        'version: 2\nruntime: bwrap\ngates:\n  test: "true"\n', encoding="utf-8"
    )
    numbers = range(1, len(slices) + 1)
    stories = "".join(
        f"### User Story {n} - Story {n} (Priority: P1)\n\nAs an operator, I want {n}.\n\n"
        f"**Acceptance Scenarios**:\n\n1. **Given** {n}, **When** it runs, **Then** a "
        "committed test shows it.\n\n"
        for n in numbers
    )
    edges = "".join(
        f"US{n}:\n  depends_on: []\n  implements: [FR-001]\n{(graph or {}).get(n, '')}"
        for n in numbers
    )
    (spec_dir / "spec.md").write_text(
        f"---\nstate: {state}\n---\n\n## Requirements\n\n- **FR-001**: The system MUST work.\n\n"
        f"{stories}## Work Graph\n\n```yaml\n{edges}```\n",
        encoding="utf-8",
    )
    plan = "# Plan\n\nOne reader.\n"
    if record is not None:
        plan += "\n## Refinement Record\n\n```yaml\n" + yaml.safe_dump(
            {"version": 1, "reviewed_revision": "HEAD", "stories": record}, sort_keys=False
        ) + "```\n"
    (spec_dir / "plan.md").write_text(plan, encoding="utf-8")
    (spec_dir / "tasks.md").write_text(
        "# Tasks\n\n" + "".join(
            f"## Phase {n}: User Story {n}\n\n- [ ] T00{n} [US{n}] cover US{n}-S1: {prose}\n\n"
            for n, prose in zip(numbers, slices)
        ),
        encoding="utf-8",
    )
    return spec_dir


def _advice(spec_dir: Path) -> list[str]:
    report = validate_spec(
        spec_dir, target_repo=str(spec_dir.parents[1]), specs_root=str(spec_dir.parent)
    )
    found = [item for item in report.findings if item.layer == "slice_contention"]
    assert all(item.severity == "advisory" for item in found)
    assert "slice_contention" in report.checked
    return [item.message for item in found]


@pytest.mark.parametrize(
    "prose",
    [
        "change the validator",
        "write `tests/test_symbols.py`",
        "see `specs/001-silent/plan.md`",
        "write `web/src/page.test.tsx` and `web/src/page.spec.ts`",
        "write `web/__tests__/page.ts` and `web/e2e/page.ts`",
        "write `pkg/store_test.go`",
        "add a fixture to `app/conftest.py`",
    ],
    ids=["no-file", "only-a-test", "only-a-spec", "suffix", "directory", "go", "conftest"],
)
def test_a_story_that_names_no_production_file_is_named_with_its_siblings(
    tmp_path: Path, prose: str
) -> None:
    (message,) = _advice(_trio(tmp_path, [f"edit `{FILE}`", prose]))

    assert message.startswith("US2's tasks name no production file")
    assert "US1" in message
    assert "Refinement Record" in message


def test_it_does_not_move_the_verdict(tmp_path: Path) -> None:
    spec_dir = _trio(tmp_path, [f"edit `{FILE}`", "change the validator"])
    report = validate_spec(
        spec_dir, target_repo=str(spec_dir.parents[1]), specs_root=str(spec_dir.parent)
    )
    assert report.verdict == "pass", report.refusals


def test_an_overlap_the_layer_can_see_is_still_said_first(tmp_path: Path) -> None:
    messages = _advice(_trio(tmp_path, [f"edit `{FILE}`", "change it", f"edit `{FILE}`"]))
    assert len(messages) == 2
    assert messages[0].startswith("US1 and US3 both name")
    assert messages[1].startswith("US2's tasks name no production file")
    assert "US1 and US3" in messages[1]


@pytest.mark.parametrize(
    "slices,graph",
    [
        ([f"edit `{FILE}`", "edit `factory/other.py`"], {}),
        # Named like a test, and not one.
        ([f"edit `{FILE}`", "edit `app/latest.go`"], {}),
        ([f"edit `{FILE}`", "edit `api/openapi.spec.yaml`"], {}),
        ([f"edit `{FILE}`", "change it"], {2: "  depends_on_merged: [US1]\n"}),
        ([f"edit `{FILE}`", "change it"], {2: "  concurrent_with: [US1]\n"}),
        (["change it"], {}),
    ],
    ids=["names-a-file", "latest", "openapi-spec", "ordered", "waived", "alone"],
)
def test_a_story_with_nothing_to_warn_about_is_silent(
    tmp_path: Path, slices: list[str], graph: dict[int, str]
) -> None:
    assert _advice(_trio(tmp_path, slices, graph=graph)) == []


def test_a_scaffold_still_to_be_filled_in_is_silent_until_it_is(tmp_path: Path) -> None:
    """An unwritten task names no file because it is unwritten; derivation says so."""
    unwritten = "ERGANE-TODO: add the next task here."
    assert _advice(_trio(tmp_path / "scaffold", [f"edit `{FILE}`", unwritten])) == []
    assert len(_advice(_trio(tmp_path / "filled", [f"edit `{FILE}`", "add it"]))) == 1


def test_a_landed_spec_has_no_stories_left_to_run_beside_each_other(tmp_path: Path) -> None:
    assert _advice(_trio(tmp_path, [f"edit `{FILE}`", "change it"], state="landed")) == []


def _shared(other: str) -> dict[str, str]:
    return {"path": FILE, "other_spec": "001-silent", "other_story": other,
            "disposition": "concurrent", "reason": "both append"}


@pytest.mark.parametrize(
    "us1,us2,expected",
    [
        # Declared, and nowhere near its sibling: the question is answered.
        ({}, {"writes": ["factory/elsewhere.py"]}, None),
        # Declared, and the sibling's tasks name the same file.
        ({}, {"writes": [FILE]}, FILE),
        # Declared on both sides, though the sibling's tasks name another file.
        ({"writes": ["factory/shared.py"]}, {"writes": ["factory/shared.py"]}, "factory/shared.py"),
        # The pair is spoken for, from either side: the record's own check has it.
        ({}, {"writes": [FILE], "shared_writes": [_shared("US1")]}, None),
        ({"writes": [FILE], "shared_writes": [_shared("US2")]}, {"writes": [FILE]}, None),
        # It says it writes nothing, and why.
        ({}, {"writes": [], "no_write_reason": "evidence only"}, None),
        # A record that says nothing usable is no answer.
        ({}, {"writes": []}, ""),
        ({}, {"writes": "factory/elsewhere.py"}, ""),
    ],
    ids=["disjoint", "slice-overlap", "record-overlap", "shared-here", "shared-there",
         "writes-nothing", "empty", "malformed"],
)
def test_the_refinement_record_answers_for_a_silent_story(
    tmp_path: Path, us1: dict[str, Any], us2: dict[str, Any], expected: str | None
) -> None:
    messages = _advice(
        _trio(tmp_path, [f"edit `{FILE}`", "change the validator"], record={"US1": us1, "US2": us2})
    )
    if expected is None:
        assert messages == []
        return
    (message,) = messages
    assert message.startswith("US2's tasks name no production file")
    assert "US1" in message
    if expected:
        assert f"`{expected}`" in message and "`shared_writes`" in message
        # One of the two ways out edits the story's declaration.
        assert "has not landed" in message and "`--delta`" in message
