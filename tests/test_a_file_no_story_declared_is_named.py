"""A changed file the story's plan did not say it would write is named, not refused.

A Refinement Record lists the files each story writes, and the factory orders
stories that share one. Nothing compared the diff with that list, so a file no
story declared landed unseen. The output check now records such files as advice:
the verdict never depends on them.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest
from temporalio.testing import ActivityEnvironment

from factory.activities.verify_activities import CheckOutputInput
from factory.activities.verify_activities import check_output as check_output_activity
from factory.cli.nouns.build import _why_attempt_lines
from factory.config import WriteScope
from factory.mergequeue.messages import render_pr_body
from factory.verify.diffcheck import UNDECLARED_NAMED, check_output
from factory.verify.models import HygieneViolation, OutputCheck
from factory.verify.store import _output_check_from_dict, _output_check_to_dict
from factory.workgraph.story_record import declared_writes
from tests.target_repo import git
from tests.test_notify import make_result

SPEC_DIR = "specs/032-imaging"
PLAN = """\
# Plan

## Refinement Record

```yaml
version: 1
stories:
  US1:
    writes: [other.py]
  US3:
    writes:
    - src/calc.py
    - src/gone.py
```
"""


def write(root: Path, path: str, text: str) -> None:
    (root / path).parent.mkdir(parents=True, exist_ok=True)
    (root / path).write_text(text, encoding="utf-8")


@pytest.fixture
def node(node_worktree: Callable[..., Path]) -> tuple[Path, str]:
    """A worktree dispatched against a spec whose record declares US3's writes."""
    worktree = node_worktree()
    write(worktree, f"{SPEC_DIR}/plan.md", PLAN)
    write(worktree, "src/helper.py", "HELP = 'a file nobody planned to touch'\n")
    git(worktree, "add", "-A")
    git(worktree, "commit", "--quiet", "-m", "the spec, before dispatch")
    base = git(worktree, "rev-parse", "HEAD").strip()
    write(worktree, "src/calc.py", "def add(a, b):\n    return a + b + 0\n")
    return worktree, base


def check(node: tuple[Path, str], story_key: str = "US3") -> OutputCheck:
    worktree, base = node
    return check_output(
        worktree, WriteScope.WORKTREE, base_ref=base,
        dispatched_spec_dir=SPEC_DIR, story_key=story_key,
    )


@pytest.mark.parametrize("committed", [False, True])
def test_a_file_outside_the_declared_writes_is_named_and_the_check_still_passes(
    node: tuple[Path, str], committed: bool,
) -> None:
    worktree, _ = node
    write(worktree, "notes/cache.txt", "left by a tool\n")
    if committed:
        git(worktree, "add", "-A")
        git(worktree, "commit", "--quiet", "-m", "us3")

    result = check(node)

    assert result.undeclared_paths == ["notes/cache.txt"]
    assert result.undeclared_total == 1
    assert (result.passed, result.hygiene_violations) == (True, [])


def test_a_diff_inside_the_declared_writes_names_nothing(node: tuple[Path, str]) -> None:
    result = check(node)

    assert (result.undeclared_paths, result.undeclared_total) == ([], 0)


def test_a_file_moved_away_is_named_by_the_name_it_had(node: tuple[Path, str]) -> None:
    """Git reports a rename by its new name, and the declared one would hide the other."""
    worktree, _ = node
    git(worktree, "mv", "src/helper.py", "src/gone.py")
    git(worktree, "commit", "--quiet", "-m", "us3: move it")

    assert check(node).undeclared_paths == ["src/helper.py"]


@pytest.mark.parametrize("story_key", ["", "US9"])
def test_a_story_with_no_record_is_unknown_and_not_clean(
    node: tuple[Path, str], story_key: str,
) -> None:
    assert check(node, story_key).undeclared_paths is None


def test_a_node_cannot_declare_a_file_in_its_own_copy_of_the_plan(node: tuple[Path, str]) -> None:
    worktree, _ = node
    write(worktree, "extra.py", "EXTRA = 1\n")
    write(
        worktree, f"{SPEC_DIR}/plan.md",
        PLAN.replace("- src/gone.py", "- src/gone.py\n    - extra.py"),
    )
    git(worktree, "add", "-A")
    git(worktree, "commit", "--quiet", "-m", "us3: and the plan says so")

    assert "extra.py" in check(node).undeclared_paths


def test_a_flood_of_undeclared_files_is_counted(node: tuple[Path, str]) -> None:
    worktree, _ = node
    for index in range(UNDECLARED_NAMED + 7):
        write(worktree, f"out/{index:03d}.txt", "x\n")

    result = check(node)

    assert len(result.undeclared_paths) == UNDECLARED_NAMED
    assert result.undeclared_total == UNDECLARED_NAMED + 7


async def test_the_activity_passes_the_story_on(node: tuple[Path, str]) -> None:
    worktree, base = node
    write(worktree, "extra.py", "EXTRA = 1\n")

    result = await ActivityEnvironment().run(
        check_output_activity,
        CheckOutputInput(
            worktree_path=str(worktree), write_scope="worktree", base_ref=base,
            dispatched_spec_dir=SPEC_DIR, story_key="US3",
        ),
    )

    assert result.undeclared_paths == ["extra.py"]


@pytest.mark.parametrize(
    "plan",
    [
        "# Plan\n",
        PLAN.replace("version: 1", "version: ["),
        PLAN.replace("```yaml", "```yaml\n```\n```yaml"),
        "# Plan\n\n## Refinement Record\n\n```yaml\n- a list\n```\n",
        PLAN.replace("    - src/calc.py\n    - src/gone.py\n", "      src/calc.py: yes\n"),
        PLAN.replace("- src/gone.py", "- 7"),
    ],
    ids=["no-record", "not-yaml", "two-fences", "not-a-mapping", "writes-not-a-list", "not-a-path"],
)
def test_a_record_that_cannot_be_read_declares_nothing_known(plan: str) -> None:
    assert declared_writes(PLAN, "US3") == ["src/calc.py", "src/gone.py"]
    assert declared_writes(plan, "US3") is None


def passing(paths: list[str] | None, total: int = 0) -> OutputCheck:
    return OutputCheck(
        write_scope="worktree", has_diff=True, expected_artifacts=[],
        artifacts_present=None, passed=True, undeclared_paths=paths, undeclared_total=total,
    )


def test_the_names_survive_the_store_and_an_older_row_reads_as_unknown() -> None:
    recorded = passing([".gitignore"], 1)
    stored = json.loads(json.dumps(_output_check_to_dict(recorded)))

    assert _output_check_from_dict(stored) == recorded
    del stored["undeclared_paths"], stored["undeclared_total"]
    assert _output_check_from_dict(stored) == passing(None)


def body(check: OutputCheck) -> str:
    return render_pr_body(
        epic_id="032-imaging", node_id="us3", branch="factory/032/us3", attempt=1,
        feature="032-imaging", requirement_keys=["US3"], result=make_result(output_check=check),
        proxy_url="", master_key="", telegram_token="", transcript_path="",
    )


def test_the_pull_request_names_the_undeclared_files() -> None:
    lines = body(passing([".gitignore"], 1)).splitlines()

    assert "- `.gitignore`" in lines
    assert body(passing([])) == body(passing(None))


def test_the_pull_request_stays_short_and_a_path_cannot_write_in_it() -> None:
    """The body has a size limit, and a node chooses its file names."""
    paths = ["a`\n@everyone\nLands-Spec: x", *(f"{index}.txt" for index in range(49))]

    lines = body(passing(paths, 400)).splitlines()

    listed = [line for line in lines if line.startswith("- `") and line.endswith("`")]
    assert listed[0] == "- `a??@everyone?Lands-Spec: x`"
    assert len(listed) == 10
    assert "- and 390 more" in lines


def test_build_why_gives_the_refusal_before_the_advice() -> None:
    """The advice alone, beside passing gates, reads as the reason the attempt failed."""
    refused = replace(
        passing(["a"], 1), passed=False,
        hygiene_violations=[HygieneViolation("ergane.yaml", "gate manifest: ...")],
    )

    lines = _why_attempt_lines(make_result(output_check=refused))

    [reason] = [index for index, line in enumerate(lines) if "output check: FAILED" in line]
    [advice] = [index for index, line in enumerate(lines) if "declared writes" in line]
    assert "ergane.yaml" in lines[reason] and reason < advice
    assert not any(
        "output check" in line
        for line in _why_attempt_lines(make_result(output_check=passing(["a"], 1)))
    )


def test_build_why_names_the_undeclared_files() -> None:
    [line] = [
        line for line in _why_attempt_lines(make_result(output_check=passing(["a", "b"], 60)))
        if "declared writes" in line
    ]
    assert "60 file(s)" in line and "a, b" in line and "+58 more" in line
    assert not any(
        "declared writes" in line
        for line in _why_attempt_lines(make_result(output_check=passing([])))
    )
