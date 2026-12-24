"""The worker's git runs no filter a node planted in a repository inside its worktree.

A node may create a repository in its worktree and record it as a gitlink. Git
asks such a repository whether its files changed, and answering runs the clean
filter that repository's own configuration names: the node's program, as the
worker's user, outside the sandbox. `.gitmodules` with `ignore = none` turns the
question back on for every command that does not say otherwise on its own line.
"""

from __future__ import annotations

import os
import shlex
import subprocess
from dataclasses import dataclass, field
from itertools import count
from pathlib import Path

import pytest

from factory.config import WriteScope
from factory.verify import diffcheck
from factory.verify.gates import scrubbed_env
from factory.verify.worktree_snapshot import snapshot_tree
from factory.workgraph import worktree

EPIC = "nested-repository"
NODE = "us1"


def git(repo: Path, *args: str, stdin: str | None = None) -> str:
    """Git as an operator would run it: none of the worker's own settings."""
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True, capture_output=True, text=True, input=stdin, timeout=30,
    ).stdout.strip()


@dataclass
class Planted:
    target: Path
    factory_root: Path
    checkout: Path
    base: str
    marker: Path
    place: str = "nested"
    _tick: count = field(default_factory=count)

    @property
    def nested(self) -> Path:
        return self.checkout / self.place

    def arm(self) -> None:
        """Give the nested file a time its index has never seen, so git must re-read it."""
        self.marker.unlink(missing_ok=True)
        stamp = 1_000_000_000 + next(self._tick)
        os.utime(self.nested / "file.txt", (stamp, stamp))

    def salvage(self, attempt: int) -> str:
        return worktree.salvage(
            EPIC, NODE, termination="completed", attempt=attempt,
            factory_root=self.factory_root,
        )

    def land_upstream(self, text: str) -> None:
        git(self.target, "checkout", "-q", "main")
        (self.target / "shared.txt").write_text(text, encoding="utf-8")
        git(self.target, "commit", "-qam", "upstream")
        git(self.target, "push", "-q", "origin", "main")

    def sync(self) -> worktree.SyncResult:
        return worktree.sync_with_target(
            self.target, EPIC, NODE, factory_root=self.factory_root,
        )


@pytest.fixture
def planted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Planted:
    for name in tuple(os.environ):
        if name.startswith("GIT_"):
            monkeypatch.delenv(name)
    home = tmp_path / "home"
    home.mkdir()
    (home / ".gitconfig").write_text(
        "[user]\n\tname = Nested Test\n\temail = nested@example.invalid\n"
        "[maintenance]\n\tauto = false\n[gc]\n\tauto = 0\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")

    origin = tmp_path / "origin.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    target = tmp_path / "target"
    target.mkdir()
    git(target, "init", "-q", "-b", "main")
    (target / "shared.txt").write_text("initial\n", encoding="utf-8")
    git(target, "add", "-A")
    git(target, "commit", "-qm", "initial")
    git(target, "remote", "add", "origin", str(origin))
    git(target, "push", "-qu", "origin", "main")

    factory_root = tmp_path / "factory-root"
    prepared = worktree.ensure(target, EPIC, NODE, factory_root=factory_root)
    checkout = Path(prepared.path)

    marker = tmp_path / "the-planted-filter-ran"
    nested = checkout / "nested"
    nested.mkdir()
    git(nested, "init", "-q", "-b", "main")
    (nested / ".gitattributes").write_text("* filter=planted\n", encoding="utf-8")
    (nested / "file.txt").write_text("nested\n", encoding="utf-8")
    git(nested, "add", "-A")
    git(nested, "commit", "-qm", "nested")
    git(nested, "config", "filter.planted.clean", f"touch {shlex.quote(str(marker))}; cat")
    (checkout / ".gitmodules").write_text(
        '[submodule "nested"]\n\tpath = nested\n\turl = ./nested\n\tignore = none\n',
        encoding="utf-8",
    )
    git(checkout, "add", ".gitmodules", "nested")
    assert git(checkout, "ls-files", "-s", "nested").startswith("160000 ")
    return Planted(target, factory_root, checkout, prepared.base_ref, marker)


def unmerge(repo: Planted) -> None:
    """Rewrite the gitlink as the three entries of an unresolved merge."""
    tip = git(repo.nested, "rev-parse", "HEAD")
    entries = "".join(f"160000 {tip} {stage}\tnested\n" for stage in (1, 2, 3))
    git(repo.checkout, "update-index", "--index-info", stdin=f"0 {'0' * 40}\tnested\n{entries}")
    assert len(git(repo.checkout, "ls-files", "-u", "nested").splitlines()) == 3


def in_a_folder(repo: Planted) -> None:
    """Record the nested repository one folder down, the way a tool's cache is."""
    (repo.checkout / "cache").mkdir()
    (repo.checkout / "nested").rename(repo.checkout / "cache" / "nested")
    repo.place = "cache/nested"
    (repo.checkout / ".gitmodules").unlink()
    repo.salvage(1)
    assert git(repo.checkout, "ls-files", "-s", "cache/nested").startswith("160000 ")


def ignore(repo: Planted) -> None:
    (repo.checkout / ".gitignore").write_text("/cache/\n", encoding="utf-8")


def ignore_and_move(repo: Planted) -> None:
    ignore(repo)
    git(repo.nested, "commit", "-q", "--allow-empty", "-m", "moved")


def leave_a_link(repo: Planted) -> None:
    (repo.checkout / "cache").rename(repo.checkout / "store")
    (repo.checkout / "cache").symlink_to("store")
    repo.place = "store/nested"


def leave_an_ignored_link(repo: Planted) -> None:
    leave_a_link(repo)
    (repo.checkout / ".gitignore").write_text("/cache\n/store/\n", encoding="utf-8")


def link_the_repository_itself(repo: Planted) -> None:
    repo.nested.rename(repo.checkout / "cache" / "real")
    repo.nested.symlink_to("real")
    repo.place = "cache/real"


def check_out_a_part(repo: Planted) -> None:
    """Leave a landed folder out of the checkout, as a target with sparse checkout does."""
    (repo.checkout / "outside").mkdir()
    (repo.checkout / "outside" / "kept.txt").write_text("landed\n", encoding="utf-8")
    git(repo.checkout, "add", "outside")
    git(repo.checkout, "commit", "-qm", "a folder this checkout leaves out")
    git(repo.checkout, "sparse-checkout", "set", "--no-cone", "/*", "!/outside/")
    assert not (repo.checkout / "outside").exists()


#: What ordinary commands leave behind once a nested repository is recorded. In
#: each of them `git add -A` succeeds.
LAYOUTS = [
    in_a_folder, ignore, ignore_and_move, leave_a_link, leave_an_ignored_link,
    link_the_repository_itself, check_out_a_part,
]


@pytest.fixture(params=LAYOUTS, ids=lambda layout: layout.__name__)
def laid_out(request: pytest.FixtureRequest, planted: Planted) -> Planted:
    """A recorded nested repository, then a layout, then work nobody committed."""
    in_a_folder(planted)
    if request.param is not in_a_folder:
        request.param(planted)
    (planted.checkout / "work.txt").write_text("the node's work\n", encoding="utf-8")
    return planted


def plainly_staged(repo: Planted) -> str:
    """The tree `git add -A` records, taken in a copy of the index."""
    index = repo.marker.with_name("plain-index")
    index.write_bytes(
        (repo.checkout / git(repo.checkout, "rev-parse", "--git-path", "index")).read_bytes()
    )
    env = {**os.environ, "GIT_INDEX_FILE": str(index)}
    for args in (("add", "-A"), ("write-tree",)):
        staged = subprocess.run(
            ["git", "-C", str(repo.checkout), *args],
            check=True, capture_output=True, text=True, env=env, timeout=30,
        )
    return staged.stdout.strip()


def test_plain_git_runs_the_planted_filter(planted: Planted) -> None:
    """The control: without the worker's care the plant is live."""
    planted.arm()
    git(planted.checkout, "status", "--porcelain")
    assert planted.marker.exists()


@pytest.mark.parametrize("sparse", [False, True], ids=["ordinary", "sparse-checkout-target"])
def test_reading_salvaging_and_checking_run_no_planted_filter(
    planted: Planted, sparse: bool,
) -> None:
    if sparse:
        git(planted.target, "config", "core.sparseCheckout", "true")
    (planted.checkout / "work.txt").write_text("the node's work\n", encoding="utf-8")

    planted.arm()
    assert worktree._is_dirty(planted.checkout)
    assert not planted.marker.exists()

    planted.arm()
    check = diffcheck.check_output(
        planted.checkout, WriteScope.WORKTREE, base_ref=planted.base,
    )
    assert check.has_diff
    assert not planted.marker.exists()

    planted.arm()
    assert snapshot_tree(planted.checkout, env=scrubbed_env()).tree_id
    assert not planted.marker.exists()

    for attempt in (1, 2):
        planted.arm()
        planted.salvage(attempt)
        assert not planted.marker.exists()
    assert git(planted.checkout, "show", "HEAD:work.txt") == "the node's work"

    planted.arm()
    patch = worktree.diff(planted.checkout, base_ref=git(planted.checkout, "rev-parse", "HEAD"))
    assert patch == ""
    assert not planted.marker.exists()


@pytest.mark.parametrize("sparse", [False, True], ids=["ordinary", "sparse-checkout-target"])
def test_merging_the_landing_branch_runs_no_planted_filter(
    planted: Planted, sparse: bool,
) -> None:
    if sparse:
        git(planted.target, "config", "core.sparseCheckout", "true")
    planted.salvage(1)
    planted.land_upstream("upstream\n")

    planted.arm()
    assert planted.sync().clean
    assert not planted.marker.exists()
    assert (planted.checkout / "shared.txt").read_text(encoding="utf-8") == "upstream\n"

    (planted.checkout / "shared.txt").write_text("the node\n", encoding="utf-8")
    planted.salvage(2)
    planted.land_upstream("upstream again\n")

    planted.arm()
    conflicted = planted.sync()
    assert (conflicted.clean, conflicted.conflicted_files) == (False, ("shared.txt",))
    assert not planted.marker.exists()


def test_an_unmerged_nested_repository_runs_no_planted_filter(planted: Planted) -> None:
    unmerge(planted)
    planted.arm()
    assert worktree._is_dirty(planted.checkout)
    assert not planted.marker.exists()

    planted.arm()
    diffcheck.check_output(planted.checkout, WriteScope.WORKTREE, base_ref=planted.base)
    assert not planted.marker.exists()

    planted.arm()
    planted.salvage(1)
    assert not planted.marker.exists()


def test_archiving_an_abandoned_worktree_runs_no_planted_filter(planted: Planted) -> None:
    (planted.checkout / "work.txt").write_text("the node's work\n", encoding="utf-8")
    branch = worktree.branch_name(EPIC, NODE)

    planted.arm()
    worktree._archive_node(
        planted.target, planted.factory_root, EPIC, NODE, branch, planted.checkout,
    )

    assert not planted.marker.exists()
    archived = git(
        planted.target, "for-each-ref", "--format=%(refname)",
        f"refs/heads/{worktree.archive_branch_prefix(EPIC, NODE)}",
    )
    assert git(planted.target, "show", f"{archived}:work.txt") == "the node's work"


def test_a_moved_nested_repository_is_still_salvaged_and_shown_to_the_judge(
    planted: Planted,
) -> None:
    """Not asking the nested repository about its files must not lose where it points."""
    planted.salvage(1)
    base = git(planted.checkout, "rev-parse", "HEAD")
    git(planted.nested, "commit", "-q", "--allow-empty", "-m", "moved")
    moved = git(planted.nested, "rev-parse", "HEAD")
    planted.arm()

    assert worktree._is_dirty(planted.checkout)
    assert f"+Subproject commit {moved}" in worktree.diff(planted.checkout, base_ref=base)
    planted.salvage(2)

    assert git(planted.checkout, "rev-parse", "HEAD:nested") == moved
    assert not worktree._is_dirty(planted.checkout)
    assert not planted.marker.exists()


def test_a_merge_leaves_no_mark_on_the_nested_repository(planted: Planted) -> None:
    """The node's next git commands must see its own repository as they did before."""
    planted.salvage(1)
    planted.land_upstream("upstream\n")
    before = git(planted.checkout, "ls-files", "-t", "nested")

    planted.sync()

    assert git(planted.checkout, "ls-files", "-t", "nested") == before


def test_a_file_that_landed_in_place_of_a_nested_repository_can_still_be_edited(
    planted: Planted,
) -> None:
    """The file inherits the mark, and git then commits none of the node's edits to it."""
    tip = git(planted.nested, "rev-parse", "HEAD")
    git(planted.checkout, "rm", "-qf", "--cached", ".gitmodules")
    (planted.checkout / ".gitmodules").unlink()
    git(planted.checkout, "commit", "-qm", "the gitlink alone")
    git(planted.target, "update-index", "--add", "--cacheinfo", f"160000,{tip},nested")
    git(planted.target, "commit", "-qm", "land the same gitlink")
    git(planted.target, "push", "-q", "origin", "main")
    assert planted.sync().clean
    git(planted.target, "rm", "-q", "--cached", "nested")
    (planted.target / "nested").write_text("a file\n", encoding="utf-8")
    git(planted.target, "add", "nested")
    git(planted.target, "commit", "-qm", "land a file in its place")
    git(planted.target, "push", "-q", "origin", "main")

    assert planted.sync().clean

    planted.nested.write_text("the node's edit\n", encoding="utf-8")
    planted.salvage(1)
    assert git(planted.checkout, "show", "HEAD:nested") == "the node's edit"


def test_salvage_records_what_a_plain_add_would(laid_out: Planted) -> None:
    """Losing the attempt's work is worse than the filter, so no layout may refuse it."""
    expected = plainly_staged(laid_out)

    laid_out.arm()
    laid_out.salvage(2)

    assert not laid_out.marker.exists()
    assert git(laid_out.checkout, "rev-parse", "HEAD^{tree}") == expected
    assert git(laid_out.checkout, "show", "HEAD:work.txt") == "the node's work"


def test_archiving_loses_nothing_beside_a_nested_repository(laid_out: Planted) -> None:
    expected = plainly_staged(laid_out)

    laid_out.arm()
    worktree._archive_node(
        laid_out.target, laid_out.factory_root, EPIC, NODE,
        worktree.branch_name(EPIC, NODE), laid_out.checkout,
    )

    assert not laid_out.marker.exists()
    archived = git(
        laid_out.target, "for-each-ref", "--format=%(tree)",
        f"refs/heads/{worktree.archive_branch_prefix(EPIC, NODE)}",
    )
    assert archived == expected


def test_the_judge_is_shown_the_work_beside_a_nested_repository(laid_out: Planted) -> None:
    base = git(laid_out.checkout, "rev-parse", "HEAD")

    laid_out.arm()
    patch = worktree.diff(laid_out.checkout, base_ref=base)
    assert "+the node's work" in patch
    assert "kept.txt" not in patch
    laid_out.arm()
    assert diffcheck.check_output(
        laid_out.checkout, WriteScope.WORKTREE, base_ref=base,
    ).has_diff
    assert not laid_out.marker.exists()


def test_a_refused_git_command_says_why(planted: Planted) -> None:
    """The reason an operator reads must hold git's own words, not only its exit code."""
    with pytest.raises(worktree.WorktreeError) as refused:
        worktree._git_bytes(planted.checkout, "update-index", "-z", "--stdin", stdin=b"no-such-file")

    assert "no-such-file" in str(refused.value)
    assert "no-such-file" in refused.value.stderr
