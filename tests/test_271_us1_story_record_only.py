"""271-US1: an attempt carries only its own story's Refinement Record entry.

`build_attempt_prompt(story_record_only=True)` cuts the plan's Refinement Record
to the node's own entry, as that entry's own lines (D-084), and refuses loudly
when it cannot. The default path, and every history recorded before the
`attempt-story-record-only-v1` marker, renders today's bytes: `tests/test_prompt.py`
and `tests/test_238_complete_review_input.py` are that control, imported here
and never edited.
"""

import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from factory.workgraph.models import WorkGraph
from factory.workgraph.preflight import assembly_findings
from factory.workgraph.prompt import (
    _PLAN_PREAMBLE,
    _PLAN_PREAMBLE_STORY_RECORD,
    PromptAssemblyError,
)
from factory.workgraph import prompt as prompt_module
from factory.workgraph.story_record import narrow_to_story, record_span
from factory.workgraph.workflow import EpicInput
from tests.test_238_complete_review_input import cell, dispatched_prompt
from tests.test_prompt import (
    EPIC_ID,
    PLAN_TEXT,
    SPEC_TEXT,
    TASKS_TEXT,
    build,
    make_node,
    section_of,
)

ROOT = Path(__file__).resolve().parent.parent
US2_NODE = {"id": "us2", "story_key": "US2", "requirement_keys": ["US2", "FR-003"]}

THREE_STORY_PLAN = """# Plan: Library Loans

## Summary

Prose before the record.

## Refinement Record

```yaml
version: 1
reviewed_revision: abc123
stories:
  US1:
    tests:
    - path: tests/test_one.py
    writes:
    - one.py
    open_questions: []
  US2:
    tests:
    - path: tests/test_two.py

    writes:
    - two.py
    open_questions: []
  US3:
    # a comment line inside the entry
    tests:
    - path: tests/test_three.py
    writes:
    - three.py
    open_questions:
    - which store?
```

## After the record

Prose after the record.
"""

#: The same plan with the `US1` and `US3` entries' lines removed and nothing else.
US2_ONLY_PLAN = """# Plan: Library Loans

## Summary

Prose before the record.

## Refinement Record

```yaml
version: 1
reviewed_revision: abc123
stories:
  US2:
    tests:
    - path: tests/test_two.py

    writes:
    - two.py
    open_questions: []
```

## After the record

Prose after the record.
"""


def _record(plan_text: str) -> dict:
    """The record a plan carries, parsed, through the one fence scan."""
    start, end = record_span(plan_text)
    return yaml.safe_load("\n".join(plan_text.splitlines()[start:end]))


def _projection(plan_text: str, story: str) -> dict:
    full = _record(plan_text)
    return {**full, "stories": {story: full["stories"][story]}}


def _plan_section(prompt: str) -> str:
    """The prompt's `## Plan` section, which holds `##` headings of its own."""
    start = prompt.index("## Plan\n")
    return prompt[start : prompt.index("\n\n## Your task slice", start)]


def _with_record(body: str) -> str:
    return f"# Plan\n\n## Refinement Record\n\n{body}\n\n## After\n\nTail.\n"


# --- S1, S2: the cut ----------------------------------------------------------


def test_the_plan_section_holds_the_plans_bytes_and_only_the_nodes_entry() -> None:
    """S1: the plan's own lines outside the fence, the node's entry inside it."""
    node = make_node(**US2_NODE)
    narrowed = build(node=node, plan_text=THREE_STORY_PLAN, story_record_only=True)

    assert _plan_section(narrowed) == "\n\n".join(
        [
            "## Plan",
            _PLAN_PREAMBLE_STORY_RECORD.format(story_key="US2"),
            US2_ONLY_PLAN.strip(),
        ]
    )
    section = _plan_section(narrowed)
    assert "D-084" in section
    assert "tests/test_two.py\n\n    writes:" in section  # US2's blank line
    assert "## After the record\n\nProse after the record." in section
    assert "tests/test_one.py" not in section
    assert "tests/test_three.py" not in section

    # FR-006: nothing but the plan section differs from the default prompt.
    full = build(node=node, plan_text=THREE_STORY_PLAN)
    assert narrowed.replace(_plan_section(narrowed), _plan_section(full)) == full
    assert section_of(narrowed, "## Your task slice") == section_of(
        full, "## Your task slice"
    )


def test_the_narrowed_record_parses_to_the_full_record_with_one_story() -> None:
    """S2: `version` and `reviewed_revision` survive; `stories` is the one entry."""
    narrowed = build(
        node=make_node(**US2_NODE), plan_text=THREE_STORY_PLAN, story_record_only=True
    )
    plan = _plan_section(narrowed).split(_PLAN_PREAMBLE_STORY_RECORD.format(story_key="US2"))[1]
    record = _record(plan)

    assert record == _projection(THREE_STORY_PLAN, "US2")
    assert record["version"] == 1
    assert record["reviewed_revision"] == "abc123"
    assert record["stories"] == {"US2": _record(THREE_STORY_PLAN)["stories"]["US2"]}


@pytest.mark.parametrize("ending", ["\n", "\r\n"], ids=["lf", "crlf"])
@pytest.mark.parametrize("trailing_newline", [True, False], ids=["newline", "no-newline"])
def test_the_cut_keeps_every_byte_outside_the_entries_it_removes(
    ending: str, trailing_newline: bool
) -> None:
    """Trap 3: line endings and a missing final newline are the plan's own."""
    plan, expected = THREE_STORY_PLAN, US2_ONLY_PLAN
    if not trailing_newline:
        plan, expected = plan.rstrip("\n"), expected.rstrip("\n")
    plan, expected = plan.replace("\n", ending), expected.replace("\n", ending)

    assert narrow_to_story(plan, "US2") == expected


def test_a_story_key_is_matched_whole_not_by_prefix() -> None:
    """`US1` keeps `US1` and drops `US10`, which only starts with it."""
    plan = _with_record(
        "```yaml\nversion: 1\nstories:\n  US10:\n    tests: []\n  US1:\n    tests: [a]\n```"
    )

    assert narrow_to_story(plan, "US1") == _with_record(
        "```yaml\nversion: 1\nstories:\n  US1:\n    tests: [a]\n```"
    )


# --- S3: nothing to narrow ----------------------------------------------------


ONLY_US1_PLAN = _with_record(
    "```yaml\nversion: 1\nreviewed_revision: abc123\nstories:\n  US1:\n    tests: []\n```"
)


def test_a_plan_with_no_record_or_only_the_nodes_entry_is_the_default_prompt() -> None:
    """S3: no removal, no new preamble — byte-identical to the flag off."""
    for plan in (PLAN_TEXT, ONLY_US1_PLAN):
        narrowed = build(plan_text=plan, story_record_only=True)
        assert narrowed == build(plan_text=plan, story_record_only=False)
        assert narrowed == build(plan_text=plan)
        assert _PLAN_PREAMBLE in narrowed
        assert "D-084" not in narrowed


def test_the_default_carries_every_entry_under_the_unchanged_preamble() -> None:
    """S3: with the flag off, nothing new runs."""
    prompted = build(plan_text=THREE_STORY_PLAN)

    assert _PLAN_PREAMBLE in prompted
    assert THREE_STORY_PLAN.strip() in prompted
    assert "D-084" not in prompted


# --- S4: a record that cannot be narrowed is a loud failure -------------------


UNNARROWABLE = {
    "flow-style": _with_record(
        "```yaml\nversion: 1\nstories: {US1: {tests: []}, US2: {tests: []}}\n```"
    ),
    "no-entry": _with_record(
        "```yaml\nversion: 1\nstories:\n  US1:\n    tests: []\n  US3:\n    tests: []\n```"
    ),
    "invalid-yaml": _with_record(
        "```yaml\nversion: 1\nstories:\n  US2: [unclosed\n```"
    ),
    "unclosed-fence": "# Plan\n\n## Refinement Record\n\n```yaml\nversion: 1\nstories:\n  US2:\n    tests: []\n",
}


@pytest.mark.parametrize("plan", UNNARROWABLE.values(), ids=UNNARROWABLE.keys())
def test_a_record_that_cannot_be_narrowed_refuses_naming_plan_and_story(plan: str) -> None:
    """S4: `PromptAssemblyError` on `plan.md` naming `US2`, and no whole-record fallback."""
    node = make_node(**US2_NODE)

    with pytest.raises(PromptAssemblyError) as refusal:
        build(node=node, plan_text=plan, story_record_only=True)

    assert refusal.value.document == "plan.md"
    assert "US2" in str(refusal.value)
    assert "node 'us2'" in str(refusal.value)
    # The same plan assembles under the flag off.
    assert plan.strip() in build(node=node, plan_text=plan, story_record_only=False)


# --- S5: both workflow sites --------------------------------------------------


@pytest.mark.parametrize("recovery", [False, True], ids=["node", "recovery"])
@pytest.mark.parametrize("present", [True, False], ids=["marker", "legacy"])
async def test_node_and_recovery_pass_what_the_marker_answers(
    cell, monkeypatch, recovery: bool, present: bool
) -> None:
    """S5: each site consults the marker and hands its answer to the assembler."""
    from factory.workgraph import workflow as wm

    seen: list[object] = []
    real = wm.build_attempt_prompt

    def spy(**kwargs):
        seen.append(kwargs.get("story_record_only"))
        return real(**kwargs)

    monkeypatch.setattr(wm, "build_attempt_prompt", spy)
    request = EpicInput(
        cell.graph,
        "",
        diff_refusal_bytes=98304,
        builder_requirements={"diff_bound": 98304},
    )
    _, patch_calls = await dispatched_prompt(
        cell,
        monkeypatch,
        request,
        recovery=recovery,
        patches={"attempt-story-record-only-v1"} if present else set(),
    )

    assert seen == [present]
    assert "attempt-story-record-only-v1" in patch_calls


# --- S6: the offline check ----------------------------------------------------


def _findings(plan_text: str):
    graph = WorkGraph(
        epic_id=EPIC_ID,
        feature="demo-loans",
        specs_root="specs",
        target_repo="/nonexistent",
        nodes=[make_node(spec_ref="demo-loans/US2", **US2_NODE)],
    )
    return assembly_findings(
        graph, spec_text=SPEC_TEXT, plan_text=plan_text, tasks_text=TASKS_TEXT
    )


def test_the_offline_check_reports_a_record_that_cannot_be_narrowed() -> None:
    """S6: a flow-style `stories` is the node's `plan.md` finding; a good one is none."""
    findings = _findings(UNNARROWABLE["flow-style"])

    assert [(f.document, f.node_id) for f in findings] == [("plan.md", "us2")]
    assert "US2" in findings[0].detail
    assert _findings(THREE_STORY_PLAN) == []


# --- S7: every record in this repository --------------------------------------


def test_every_record_in_specs_narrows_for_every_story() -> None:
    """S7: no narrowing raises, and each one re-parses to the projection."""
    narrowed_for = 0
    plans = sorted((ROOT / "specs").glob("*/plan.md"))
    assert plans
    for path in plans:
        text = path.read_text(encoding="utf-8")
        try:
            record = _record(text)
        except LookupError:
            continue
        stories = record.get("stories") or {}
        assert isinstance(stories, dict), path
        for story in stories:
            narrowed = narrow_to_story(text, story)
            assert _record(narrowed) == _projection(text, story), (path, story)
            narrowed_for += 1 if len(stories) > 1 else 0
    assert narrowed_for > 1


# --- S8: the module docstring -------------------------------------------------


def test_the_prompt_docstring_names_the_one_narrowing_and_d084() -> None:
    """S8 / FR-007: the exception sits inside the "Nothing is summarized" rule."""
    doc = " ".join(prompt_module.__doc__.split())
    bullet = doc[doc.index("Nothing is summarized") : doc.index("The slice is the scope fence")]

    assert "Refinement Record" in bullet
    assert "D-084" in bullet


# --- trap 1: the import order -------------------------------------------------


@pytest.mark.parametrize(
    "module",
    ["factory.workgraph.prompt", "factory.workgraph.story_record", "factory.spec.refinement"],
)
def test_each_module_imports_first_in_a_fresh_interpreter(module: str) -> None:
    """`factory.spec` imports the prompt module eagerly; the prompt must not import it back."""
    subprocess.run([sys.executable, "-c", f"import {module}"], check=True, cwd=ROOT)
