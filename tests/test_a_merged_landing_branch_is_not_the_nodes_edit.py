"""What a node took in by merging the landing branch is not charged to it as an edit.

An ordinary attempt is measured from the base its node was pinned at. A node
told to merge the landing branch, to pick up a spec fixed mid-epic, therefore
carries that landed fix in its own diff, and the rules that refuse a node's edit
to its spec, to another story's contract file or to the operator's bounds
refused the merge. The exemption believes nothing a node can write.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import pytest

from factory.config import WriteScope
from factory.verify.diffcheck import check_output
from factory.verify.models import OutputCheck
from tests.target_repo import git

SPEC_DIR = "specs/014-goto"
TRIO = (f"{SPEC_DIR}/spec.md", f"{SPEC_DIR}/plan.md", f"{SPEC_DIR}/tasks.md")
BOUNDS = "operator/bounds.yaml"
CONTRACT = "src/contract.py"
OTHER_SPEC = "specs/013-earlier/spec.md"
BRANCH = "trunk"
MANIFEST = f"""\
version: 1
runtime: bwrap
landing_branch: {BRANCH}
gates:
  test: "true"
"""


def write(root: Path, path: str, text: str) -> None:
    (root / path).parent.mkdir(parents=True, exist_ok=True)
    (root / path).write_text(text, encoding="utf-8")


@dataclass
class Epic:
    target: Path
    node: Path
    base: str

    def land(self, files: dict[str, str]) -> None:
        """Land a change on the real landing branch, as the operator would."""
        for path, text in files.items():
            write(self.target, path, text)
        git(self.target, "add", "-A")
        git(self.target, "commit", "-qm", "landed by somebody else")
        git(self.target, "push", "-q", "origin", BRANCH)

    def merge(self) -> None:
        git(self.node, "fetch", "-q", "origin")
        git(self.node, "merge", "-q", "--no-edit", f"origin/{BRANCH}")

    def work(self) -> None:
        write(self.node, "src/work.py", "WORK = 1\n")
        git(self.node, "add", "-A")
        git(self.node, "commit", "-qm", "the node's own work")

    def check(self) -> OutputCheck:
        return check_output(
            self.node, WriteScope.WORKTREE, base_ref=self.base,
            dispatched_spec_dir=SPEC_DIR, frozen_files={CONTRACT: "us1"},
        )

    def refused(self) -> list[str]:
        return sorted(violation.path for violation in self.check().hygiene_violations)


@pytest.fixture
def epic(tmp_path: Path) -> Epic:
    origin, target, node = (tmp_path / name for name in ("origin.git", "target", "node"))
    target.mkdir()
    git(tmp_path, "init", "-q", "--bare", "-b", BRANCH, str(origin))
    git(target, "init", "-q", "-b", BRANCH)
    git(target, "remote", "add", "origin", str(origin))
    write(target, "ergane.yaml", MANIFEST)
    write(target, CONTRACT, "CONTRACT = 1\n")
    write(target, BOUNDS, "observe: true\n")
    for path in (*TRIO, OTHER_SPEC):
        write(target, path, "as dispatched\n")
    git(target, "add", "-A")
    git(target, "commit", "-qm", "base")
    git(target, "push", "-qu", "origin", BRANCH)
    base = git(target, "rev-parse", "HEAD").strip()
    git(target, "worktree", "add", "-q", "-b", "node/us2", str(node), base)
    return Epic(target, node, base)


LANDED = {path: "fixed mid-epic\n" for path in (*TRIO, BOUNDS, CONTRACT, OTHER_SPEC)}
LANDED["ergane.yaml"] = MANIFEST + "timeouts:\n  test: 30\n"


@pytest.mark.parametrize("merged_first", [False, True], ids=["merge-commit", "fast-forward"])
def test_landed_changes_a_node_merged_are_not_refused(epic: Epic, merged_first: bool) -> None:
    epic.land(LANDED)
    if merged_first:
        epic.merge()
        epic.work()
    else:
        epic.work()
        epic.merge()

    result = epic.check()

    assert result.hygiene_violations == []
    assert result.passed is True


def test_a_landed_deletion_a_node_merged_is_not_refused(epic: Epic) -> None:
    epic.work()
    (epic.target / CONTRACT).unlink()
    epic.land({})
    epic.merge()

    assert epic.refused() == []


def test_a_conflict_marker_a_node_merged_is_not_refused_but_its_own_is(epic: Epic) -> None:
    conflict = "<" * 7 + " HEAD\nours\n" + "=" * 7 + "\ntheirs\n" + ">" * 7 + " main\n"
    epic.work()
    epic.land({"docs/landed.md": conflict})
    epic.merge()
    assert epic.refused() == []

    write(epic.node, "docs/mine.md", conflict)

    assert epic.refused() == ["docs/mine.md"]


def test_an_edit_on_top_of_the_merged_file_is_still_refused(epic: Epic) -> None:
    epic.work()
    epic.land(LANDED)
    epic.merge()
    write(epic.node, TRIO[2], "fixed mid-epic\n ")

    assert epic.refused() == [TRIO[2]]


def test_a_protected_file_made_beside_the_merge_is_still_refused(epic: Epic) -> None:
    """Untracked and absent from the landing branch: the node made it."""
    (epic.target / BOUNDS).unlink()
    epic.land({})
    epic.work()
    epic.merge()
    write(epic.node, BOUNDS, "observe: false\n")

    assert epic.refused() == [BOUNDS]


@pytest.mark.parametrize("path", sorted(LANDED))
@pytest.mark.parametrize("merged_first", [False, True], ids=["merge-commit", "fast-forward"])
def test_undoing_a_landed_change_is_refused(epic: Epic, path: str, merged_first: bool) -> None:
    """Against the node's own base an undone change is no change at all."""
    before = (epic.node / path).read_text(encoding="utf-8")
    epic.land({path: LANDED[path]})
    if not merged_first:
        epic.work()
    epic.merge()
    write(epic.node, path, before)
    git(epic.node, "commit", "-qam", "the node puts it back")
    if merged_first:
        epic.work()

    result = epic.check()

    assert result.passed is False
    [violation] = result.hygiene_violations
    assert violation.path == path
    # The node's own base shows no difference, so the refusal names what does.
    assert git(epic.target, "rev-parse", "--short=12", "HEAD").strip() in violation.rule


def test_a_merge_that_keeps_none_of_what_landed_is_refused(epic: Epic) -> None:
    epic.land(LANDED)
    epic.work()
    git(epic.node, "fetch", "-q", "origin")
    git(epic.node, "merge", "-q", "-s", "ours", "--no-edit", f"origin/{BRANCH}")

    assert epic.refused() == sorted(LANDED)


@pytest.mark.parametrize("path", sorted({*TRIO, CONTRACT}))
def test_a_committed_rename_does_not_hide_the_file_it_took_away(epic: Epic, path: str) -> None:
    git(epic.node, "mv", path, "src/moved.txt")
    epic.work()

    assert epic.refused() == [path]


def test_a_node_that_put_its_own_edit_back_is_not_refused(epic: Epic) -> None:
    before = (epic.node / BOUNDS).read_text(encoding="utf-8")
    write(epic.node, BOUNDS, "observe: false\n")
    epic.work()
    write(epic.node, BOUNDS, before)
    git(epic.node, "commit", "-qam", "never mind")

    assert epic.refused() == []


@pytest.mark.parametrize("mark", ["--assume-unchanged", "--skip-worktree"])
def test_a_hidden_manifest_edit_on_top_of_the_merge_is_refused(epic: Epic, mark: str) -> None:
    epic.work()
    epic.land(LANDED)
    epic.merge()
    git(epic.node, "update-index", mark, "ergane.yaml")
    write(epic.node, "ergane.yaml", MANIFEST.replace('"true"', '"echo weakened"'))

    assert epic.refused() == ["ergane.yaml"]


def test_undoing_a_landed_change_behind_a_linked_manifest_is_refused(epic: Epic) -> None:
    (epic.target / "ergane.yaml").rename(epic.target / "gates.yaml")
    (epic.target / "ergane.yaml").symlink_to("gates.yaml")
    epic.land({})
    epic.merge()
    epic.base = git(epic.node, "rev-parse", "HEAD").strip()
    epic.work()
    epic.land({"gates.yaml": LANDED["ergane.yaml"]})
    epic.merge()
    assert epic.refused() == []

    write(epic.node, "gates.yaml", MANIFEST)
    git(epic.node, "commit", "-qam", "the node puts it back")

    assert epic.refused() == ["gates.yaml"]


def test_a_file_name_that_is_not_utf_8_does_not_stop_the_check(epic: Epic) -> None:
    """One such file anywhere in the target, which the node never touched."""
    odd = os.path.join(os.fsencode(epic.target), b"caf\xe9.txt")
    with open(odd, "wb") as handle:
        handle.write(b"old\n")
    epic.land({})
    epic.merge()
    epic.base = git(epic.node, "rev-parse", "HEAD").strip()
    epic.work()
    epic.land(LANDED)
    epic.merge()

    assert epic.refused() == []


def test_a_direct_edit_is_refused_when_nothing_was_merged(epic: Epic) -> None:
    epic.work()
    epic.land(LANDED)
    write(epic.node, TRIO[0], "fixed mid-epic\n")

    assert epic.refused() == [TRIO[0]]


def test_a_forged_landing_ref_exempts_nothing(epic: Epic) -> None:
    """A node writes the target's real refs, so none of them is asked."""
    write(epic.node, TRIO[0], "the node's own easier criteria\n")
    epic.work()
    git(epic.node, "update-ref", f"refs/remotes/origin/{BRANCH}", "HEAD")

    assert epic.refused() == [TRIO[0]]


def test_a_landing_branch_the_node_declares_exempts_nothing(epic: Epic) -> None:
    """The factory pushes node branches to the same remote, so a node could name its own."""
    write(epic.node, TRIO[0], "the node's own easier criteria\n")
    write(epic.node, "ergane.yaml", MANIFEST.replace(BRANCH, "node/us2"))
    epic.work()
    git(epic.node, "push", "-q", "origin", "node/us2")

    assert TRIO[0] in epic.refused()


def test_a_remote_that_cannot_be_asked_exempts_nothing(epic: Epic, tmp_path: Path) -> None:
    epic.work()
    epic.land(LANDED)
    epic.merge()
    git(epic.target, "remote", "set-url", "origin", str(tmp_path / "gone.git"))

    assert epic.refused() == sorted(LANDED)


def test_a_landing_branch_that_moved_on_after_the_merge_still_answers(epic: Epic) -> None:
    """The branch's head may be a commit this clone does not have yet."""
    epic.work()
    epic.land(LANDED)
    epic.merge()
    elsewhere = epic.target.parent / "elsewhere"
    git(epic.target.parent, "clone", "-q", str(epic.target.parent / "origin.git"), str(elsewhere))
    write(elsewhere, TRIO[0], "fixed again, after the node merged\n")
    git(elsewhere, "commit", "-qam", "landed later")
    git(elsewhere, "push", "-q", "origin", BRANCH)

    assert epic.refused() == []


def test_landed_files_a_node_merged_are_not_named_as_undeclared(epic: Epic) -> None:
    """Advice that lists other people's landed work would stop being read."""
    plan = (
        "## Refinement Record\n\n```yaml\nstories:\n  US2:\n    writes: [src/work.py]\n```\n"
    )
    epic.land({TRIO[1]: plan})
    epic.merge()
    base = git(epic.node, "rev-parse", "HEAD").strip()
    epic.land({"src/theirs.py": "LANDED = 1\n"})
    epic.work()
    write(epic.node, "src/mine.py", "MINE = 1\n")
    epic.merge()

    result = check_output(
        epic.node, WriteScope.WORKTREE, base_ref=base,
        dispatched_spec_dir=SPEC_DIR, story_key="US2",
    )

    assert result.undeclared_paths == ["src/mine.py"]
