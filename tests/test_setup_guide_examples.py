"""The examples in `docs/getting-started.md` are run, not only read.

A reader copies them into their own repository, so each one is taken out of the
page and handed to the code that would meet it there.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

from factory.roadmap.models import RoadmapError, SpecEntry, read_roadmap
from factory.verify.artifact_capture import SourceStatus
from factory.verify.factory_yaml import parse_factory_config
from factory.verify.gates import SubprocessGateExecutor, run_gates
from factory.verify.models import GateStatus
from factory.workgraph import worktree as wt
from factory.workgraph.landed import fingerprint_for
from tests.page_holds_true import REPO_ROOT
from tests.target_repo import DEFAULT_BRANCH, git

GUIDE = (REPO_ROOT / "docs" / "getting-started.md").read_text(encoding="utf-8")


def section(heading: str) -> str:
    """The text under one heading, up to the next heading of any level."""
    _, found, rest = GUIDE.partition(f"\n{heading}\n")
    assert found, f"docs/getting-started.md has no `{heading}` section"
    return re.split(r"^#+ ", rest, maxsplit=1, flags=re.MULTILINE)[0]


def block(heading: str, language: str) -> str:
    """The section's one fenced block in a language."""
    blocks = re.findall(
        rf"^```{language}\n(.*?)^```$", section(heading), re.MULTILINE | re.DOTALL
    )
    assert len(blocks) == 1, f"`{heading}` should print one {language} block"
    return blocks[0]


def manifest_text(heading: str) -> str:
    """The section's manifest example, plus the one required line it leaves out.

    The version is the page's to state. `ergane init` writes 1 by default, which
    refuses both examples, so a test that added the version would hide that.
    """
    return "runtime: bwrap\n" + block(heading, "yaml")


@pytest.mark.parametrize(
    ("draws", "status", "kept"),
    [
        (True, GateStatus.PASS, SourceStatus.PERMITTED),
        (False, GateStatus.FAIL, SourceStatus.ABSENT),
    ],
)
def test_the_visual_gate_example_keeps_a_new_picture_and_only_outside_git(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    draws: bool,
    status: GateStatus,
    kept: SourceStatus,
) -> None:
    """The printed manifest and ignore line, with an earlier run's picture in place.

    That old picture must not pass for a new one, nor cost the new one its bytes,
    and a picture in a story's commit would conflict with every other story's.
    """
    heading = "### A gate for something people look at"
    text = manifest_text(heading)
    (declared,) = parse_factory_config(text).artifacts
    npm = tmp_path / "bin" / "npm"
    npm.parent.mkdir()
    npm.write_text(
        f'#!/bin/sh\n[ "$2" != check:visual ] || ! {str(draws).lower()} '
        f"|| echo new > {declared.path}\n",
        encoding="utf-8",
    )
    npm.chmod(0o755)
    monkeypatch.setenv("PATH", f"{npm.parent}:{os.environ['PATH']}")

    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "--quiet", "-b", DEFAULT_BRANCH)
    (repo / "ergane.yaml").write_text(text, encoding="utf-8")
    (repo / ".gitignore").write_text(block(heading, "gitignore"), encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "--quiet", "-m", "base")

    root = tmp_path / "root"
    worktree = Path(wt.ensure(repo, "001-x", "us1", factory_root=root).path)
    picture = worktree / declared.path
    picture.parent.mkdir(parents=True)
    picture.write_text("old\n", encoding="utf-8")

    *earlier, visual = run_gates(
        worktree,
        manifest_path=worktree / "ergane.yaml",
        executor=SubprocessGateExecutor(),
        artifact_destination=tmp_path / "artifacts",
        capture_dispatch="one",
    )
    commit = wt.salvage("001-x", "us1", termination="completed", attempt=1, factory_root=root)

    assert [result.status for result in earlier] == [GateStatus.PASS]
    assert visual.status is status
    assert [(artifact.type, artifact.status) for artifact in visual.artifacts] == [
        ("opaque", kept)
    ]
    committed = git(repo, "ls-tree", "-r", "--name-only", commit).splitlines()
    assert "ergane.yaml" in committed
    assert declared.path not in committed


@pytest.mark.parametrize(
    ("fails_on_run", "status", "runs"), [(2, GateStatus.FAIL, 2), (0, GateStatus.PASS, 3)]
)
def test_the_repeated_gate_example_catches_a_check_that_fails_its_second_run(
    tmp_path: Path, fails_on_run: int, status: GateStatus, runs: int
) -> None:
    """The printed command, run by the gate runner over a check that counts its runs.

    The runs are one gate to the record: one result, and the only sign that they
    disagreed is what the command printed.
    """
    worktree = tmp_path / "worktree"
    subprocess.run(["git", "init", "--quiet", str(worktree)], check=True)
    count = tmp_path / "count"
    smoke = worktree / "smoke"
    smoke.write_text(
        f"#!/bin/sh\necho x >> '{count}'\n"
        f"[ \"$(wc -l < '{count}')\" -ne {fails_on_run} ]\n",
        encoding="utf-8",
    )
    smoke.chmod(0o755)
    manifest = tmp_path / "ergane.yaml"
    manifest.write_text(manifest_text("### A gate that may be flaky"), encoding="utf-8")

    (result,) = run_gates(worktree, manifest_path=manifest, executor=SubprocessGateExecutor())

    assert result.status is status
    assert len(count.read_text(encoding="utf-8").splitlines()) == runs
    assert result.output_tail.splitlines() == [f"smoke run {n}" for n in range(1, runs + 1)]


SPEC = """---
state: landed
depends_on_landed: [001-earlier]
{line}---
### User Story 1 - It works (Priority: P1)

**Acceptance Scenarios**:

1. **Given** a thing, **When** it runs, **Then** it works.
"""


def test_the_superseded_comment_changes_nothing_ergane_reads(tmp_path: Path) -> None:
    """The guide's comment is ignored, and the key someone might write instead is not."""

    def read(line: str) -> SpecEntry:
        for name, text in (("001-earlier", "# Earlier\n"), ("002-later", SPEC.format(line=line))):
            (tmp_path / name).mkdir(exist_ok=True)
            (tmp_path / name / "spec.md").write_text(text, encoding="utf-8")
        return read_roadmap(tmp_path).entries[1]

    comment = re.search(r"`(# superseded by [^`]+)`", section("## Dispatching your first epic"))
    assert comment, "docs/getting-started.md does not print the `# superseded by` comment"
    line = comment[1] + "\n"

    plain = read("")
    assert plain.depends_on_landed == ["001-earlier"]
    assert read(line) == plain

    def digest(text: str) -> str | None:
        return fingerprint_for(text, "US1").digest

    spec = SPEC.format(line="")
    assert digest(SPEC.format(line=line)) == digest(spec) != digest(spec.replace("a thing", "two"))
    with pytest.raises(RoadmapError, match="supersedes"):
        read("supersedes: [001-earlier]\n")
