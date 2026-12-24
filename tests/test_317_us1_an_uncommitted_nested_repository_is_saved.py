"""317 US1: the four readers agree on files behind a stray git init."""

import os
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest

from factory.config import WriteScope
from factory.git_safety import NESTED_UNREAD, safe_git_env
from factory.verify import diffcheck
from factory.verify.gates import run_gates, scrubbed_env
from factory.verify.git_evidence import capture_attempt_evidence
from factory.verify.models import GateStatus
from factory.verify.worktree_snapshot import snapshot_tree
from factory.workgraph import worktree
from tests.test_a_gate_that_writes_does_not_pass import StubGateExecutor, _manifest
from tests.test_nested_repository_filter import EPIC, NODE, Planted, git

SPEC = "specs/317-fixture"


def write(root: Path, name: str, content: str = "new content\n") -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def init(path: Path, *, committed: bool = False) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    git(path, "init", "-q", "-b", "main")
    if committed:
        write(path, "file.txt", "nested content\n")
        git(path, "add", "-A")
        git(path, "commit", "-qm", "nested")
    return path


def raw_git(path: Path, *args: str) -> bytes:
    return subprocess.run(
        ["git", "-C", str(path), *args], check=True, capture_output=True,
        env=os.environ | safe_git_env(), timeout=30,
    ).stdout


def entries(path: Path) -> bytes:
    return raw_git(path, "ls-files", "--stage", "-z")


def tree_paths(path: Path, ref: str) -> set[str]:
    return {os.fsdecode(p) for p in raw_git(path, "ls-tree", "-r", "--name-only", "-z", ref).split(b"\0") if p}


@pytest.fixture
def node(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Planted:
    for name in tuple(os.environ):
        if name.startswith("GIT_"):
            monkeypatch.delenv(name)
    home = tmp_path / "home"
    home.mkdir()
    write(home, ".gitconfig", "[user]\nname = Test\nemail = test@example.invalid\n[gc]\nauto = 0\n[maintenance]\nauto = false\n")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    target = init(tmp_path / "target")
    write(target, "base/a.py", "base = 1\n")
    write(target, "plain.txt", "plain\n")
    (target / "link").symlink_to("base")
    write(target, ".gitignore", "*.pyc\n")
    write(target, f"{SPEC}/plan.md", "## Refinement Record\n\n```yaml\nversion: 1\nstories:\n  US1:\n    writes: [ordinary.txt]\n```\n")
    git(target, "add", "-A")
    git(target, "commit", "-qm", "base")
    factory_root = tmp_path / "factory-root"
    prepared = worktree.ensure(target, EPIC, NODE, factory_root=factory_root)
    return Planted(target, factory_root, Path(prepared.path), prepared.base_ref, tmp_path / "marker")


def check(node: Planted):
    return diffcheck.check_output(
        node.checkout, WriteScope.WORKTREE, base_ref=node.base,
        dispatched_spec_dir=SPEC, story_key="US1",
    )


def readers_match(node: Planted) -> str:
    before = entries(node.checkout)
    patch = worktree.diff(node.checkout, base_ref=node.base)
    assert entries(node.checkout) == before
    snapshot = snapshot_tree(node.checkout, env=scrubbed_env())
    assert not snapshot.error
    assert entries(node.checkout) == before
    tip = node.salvage(10)
    assert patch == raw_git(node.checkout, "diff", node.base, tip).decode()
    assert snapshot.tree_id == git(node.checkout, "rev-parse", f"{tip}^{{tree}}")
    return tip


def test_us1_s1_salvage_saves_files_and_is_idempotent(node: Planted) -> None:
    init(node.nested)
    write(node.checkout, "ordinary.txt")
    write(node.nested, "file.txt", "first\n")
    write(node.nested, "sub/file.txt", "second\n")
    write(node.nested, "ignored.pyc")
    tip = node.salvage(1)
    added = tree_paths(node.checkout, tip) - tree_paths(node.checkout, node.base)
    assert added == {"ordinary.txt", "nested/file.txt", "nested/sub/file.txt"}
    assert git(node.checkout, "show", f"{tip}:nested/file.txt") == "first"
    assert git(node.checkout, "show", f"{tip}:nested/sub/file.txt") == "second"
    assert node.salvage(1) == tip


LAYOUTS = [
    "files", "empty", "ignored-only", "recursive-unborn", "recursive-committed",
    "info-exclude", "invalid-config", "unborn-head", "byte-paths", "committed",
    "branch-files", "previous-gitlink", "tracked-folder", "replaced-file",
    "replaced-symlink", "replaced-then-committed",
]


def layout(node: Planted, name: str) -> dict[str, str]:
    """Expected new paths and git modes, independent of what the readers return."""
    root = node.checkout
    place = "nested"
    if name.startswith("replaced"):
        place = "link" if name == "replaced-symlink" else "plain.txt"
        (root / place).unlink()
    elif name == "tracked-folder":
        place = "base"
    nested = root / place
    if name == "branch-files":
        write(nested, "file.txt", "nested content\n")
        git(root, "add", "-A")
        git(root, "commit", "-qm", "branch files")
    init(nested)
    expected = {f"{place}/file.txt": "100644"}
    if name in {"empty", "ignored-only"}:
        expected = {}
        if name == "ignored-only":
            write(nested, "ignored.pyc")
    elif name == "recursive-unborn":
        init(nested / "inner")
        init(nested / "empty")
        write(nested / "inner", "file.txt")
        expected = {"nested/inner/file.txt": "100644"}
    elif name == "recursive-committed":
        init(nested / "inner", committed=True)
        expected = {"nested/inner": "160000"}
    elif name == "byte-paths":
        odd = "space *\nfolder/" + os.fsdecode(b"file-\xff.txt")
        write(nested, odd)
        expected = {f"nested/{odd}": "100644"}
    else:
        write(nested, "file.txt", "nested content\n")
        if name == "files":
            write(nested, "sub/file.txt")
            write(nested, "ignored.pyc")
            expected["nested/sub/file.txt"] = "100644"
        elif name == "info-exclude":
            write(nested, ".git/info/exclude", "*\n")
        elif name == "invalid-config":
            write(nested, ".git/config", "[unterminated\n")
        elif name in {"unborn-head", "committed", "branch-files", "previous-gitlink"}:
            git(nested, "add", "-A")
            git(nested, "commit", "-qm", "nested commit")
            if name == "unborn-head":
                git(nested, "symbolic-ref", "HEAD", "refs/heads/unborn")
            elif name == "committed":
                expected = {"nested": "160000"}
            elif name == "previous-gitlink":
                node.salvage(1)
                shutil.rmtree(nested / ".git")
                init(nested)
        elif name == "replaced-then-committed":
            node.salvage(1)
            write(nested, "another.txt")
            git(nested, "add", "-A")
            git(nested, "commit", "-qm", "nested commit")
            expected[f"{place}/another.txt"] = "100644"
    write(root, "ordinary.txt")
    return expected | {"ordinary.txt": "100644"}


@pytest.mark.parametrize("name", LAYOUTS)
def test_us1_s2_patch_snapshot_and_salvage_agree(node: Planted, name: str) -> None:
    expected = layout(node, name)
    tip = readers_match(node)
    actual = tree_paths(node.checkout, tip) - tree_paths(node.checkout, node.base)
    assert actual == set(expected)
    for path, mode in expected.items():
        assert raw_git(node.checkout, "ls-tree", tip, "--", f":(literal){path}").startswith(mode.encode())
        if mode == "100644":
            assert raw_git(node.checkout, "show", f"{tip}:{path}") == (node.checkout / path).read_bytes()


def test_us1_s3_branch_files_remain_visible_after_nested_commit(node: Planted) -> None:
    layout(node, "branch-files")
    patch = worktree.diff(node.checkout, base_ref=node.base)
    assert "+nested content" in patch
    assert "nested/file.txt" in patch
    assert "Subproject commit" not in patch


@pytest.mark.parametrize("place", ["operator", "nested"])
def test_us1_s4_output_rules_see_each_file(node: Planted, place: str) -> None:
    nested = init(node.checkout / place)
    write(nested, "bounds.yaml")
    write(nested, "sub/file.txt")
    before = entries(node.checkout)
    result = check(node)
    assert entries(node.checkout) == before
    assert set(result.undeclared_paths) == {f"{place}/bounds.yaml", f"{place}/sub/file.txt"}
    assert result.has_diff
    if place == "operator":
        assert not result.passed
        assert any(v.path == "operator/bounds.yaml" and v.rule == diffcheck.OPERATOR_BOUNDS_RULE for v in result.hygiene_violations)
    else:
        assert result.passed


@pytest.mark.parametrize("ignored", [False, True], ids=["empty", "ignored-only"])
def test_us1_s5_empty_repository_is_no_work(node: Planted, ignored: bool) -> None:
    init(node.nested)
    if ignored:
        write(node.nested, "only.pyc")
    result = check(node)
    assert not result.has_diff and not result.passed
    assert not worktree._is_dirty(node.checkout)
    write(node.checkout, "ordinary.txt")
    assert check(node).passed
    tip = node.salvage(1)
    assert tree_paths(node.checkout, tip) - tree_paths(node.checkout, node.base) == {"ordinary.txt"}
    assert node.salvage(1) == tip
    branch = worktree.branch_name(EPIC, NODE)
    worktree.remove(node.target, EPIC, NODE, factory_root=node.factory_root)
    assert not node.checkout.exists()
    assert git(node.target, "rev-parse", branch) == tip


def test_us1_s6_gates_and_attempt_evidence_read_nested_files(node: Planted, tmp_path: Path) -> None:
    init(node.nested)
    write(node.nested, "file.txt")
    manifest = _manifest(node.checkout, {"test": "true"})
    [quiet] = run_gates(node.checkout, manifest_path=manifest, executor=StubGateExecutor({}))
    assert quiet.status is GateStatus.PASS
    [writer] = run_gates(node.checkout, manifest_path=manifest, executor=StubGateExecutor({"nested/new.txt": "gate output\n"}))
    assert writer.status is not GateStatus.PASS
    assert writer.worktree_writes == ("nested/new.txt",)
    evidence = capture_attempt_evidence(
        node.checkout, base_ref=node.base, attempted_ref="worktree", verified_ref="worktree",
        gate_results=[quiet, writer], journal_path=str(tmp_path / "evidence.db"),
    )
    assert {f.path for f in evidence.verified_files} >= {"nested/file.txt", "nested/new.txt"}


@pytest.mark.parametrize("relative", [False, True], ids=["absolute", "relative"])
def test_us1_s7_committed_repository_remains_a_commit_link(
    node: Planted, monkeypatch: pytest.MonkeyPatch, relative: bool,
) -> None:
    init(node.nested, committed=True)
    nested_tip = git(node.nested, "rev-parse", "HEAD")
    if relative:
        monkeypatch.chdir(node.factory_root.parent)
        node.checkout = node.checkout.relative_to(Path.cwd())
        node.factory_root = node.factory_root.relative_to(Path.cwd())
    assert check(node).has_diff
    assert "Subproject commit " + nested_tip in worktree.diff(node.checkout, base_ref=node.base)
    tip = readers_match(node)
    assert git(node.checkout, "ls-tree", tip, "nested") == f"160000 commit {nested_tip}\tnested"


def test_us1_s8_nested_configuration_never_runs_and_excludes_nothing(node: Planted) -> None:
    init(node.nested)
    write(node.nested, "file.txt")
    write(node.nested, "sub/file.txt")
    write(node.nested, ".gitignore", "local-only\n")
    write(node.nested, "local-only")
    write(node.nested, ".gitattributes", "* filter=planted\n")
    write(node.nested, ".git/info/exclude", "*\n")
    program = node.marker.with_name("program")
    program.write_text(f"#!/bin/sh\ntouch {shlex.quote(str(node.marker))}\ncat\n", encoding="utf-8")
    program.chmod(0o755)
    git(node.nested, "config", "filter.planted.clean", shlex.quote(str(program)))
    git(node.nested, "config", "core.fsmonitor", str(program))
    assert check(node).passed
    assert not node.marker.exists()
    tip = readers_match(node)
    assert not node.marker.exists()
    assert tree_paths(node.checkout, tip) - tree_paths(node.checkout, node.base) == {
        "nested/file.txt", "nested/sub/file.txt", "nested/.gitattributes", "nested/.gitignore",
    }


def test_us1_s9_refusal_preserves_words_and_never_leaves_invented_entries(node: Planted, tmp_path: Path) -> None:
    init(node.nested)
    write(node.nested, "file.txt")
    git(node.target, "config", "core.autocrlf", "input")
    git(node.target, "config", "core.safecrlf", "true")
    (node.checkout / "refused.txt").write_bytes(b"windows\r\n")
    # Obtain this host's exact refusal using the post-opening ordinary-file layout.
    shutil.move(str(node.nested / ".git"), tmp_path / "nested-git")
    index = tmp_path / "control-index"
    shutil.copyfile(git(node.checkout, "rev-parse", "--git-path", "index"), index)
    refusal = subprocess.run(
        ["git", "-C", str(node.checkout), "add", "-A"], capture_output=True,
        env=scrubbed_env() | {"GIT_INDEX_FILE": str(index)} | safe_git_env(),
    )
    shutil.move(str(tmp_path / "nested-git"), node.nested / ".git")
    assert refusal.returncode != 0 and refusal.stderr.strip()
    words = refusal.stderr.decode().strip()
    before = entries(node.checkout)
    with pytest.raises(worktree.WorktreeError):
        worktree.diff(node.checkout, base_ref=node.base)
    assert entries(node.checkout) == before
    snapshot = snapshot_tree(node.checkout, env=scrubbed_env())
    assert str(node.checkout) in snapshot.error and words in snapshot.error
    assert entries(node.checkout) == before
    with pytest.raises(diffcheck.WorktreeMissingError):
        check(node)
    assert entries(node.checkout) == before
    with pytest.raises(worktree.WorktreeError) as error:
        node.salvage(1)
    assert str(node.checkout) in str(error.value) and words in str(error.value)
    for entry in entries(node.checkout).split(b"\0"):
        if entry:
            name = os.fsdecode(entry.partition(b"\t")[2])
            assert os.path.lexists(node.checkout / name) or name in tree_paths(node.checkout, "HEAD")


@pytest.mark.parametrize("previous", ["index-link", "base-link", "file"])
def test_us1_s10_invisible_replacement_is_named_and_survives_remove(node: Planted, previous: str) -> None:
    if previous == "file":
        (node.checkout / "plain.txt").unlink()
        node.place = "plain.txt"
        init(node.nested)
    else:
        init(node.nested, committed=True)
        tip = node.salvage(1)
        if previous == "base-link":
            node.base = tip
        shutil.rmtree(node.nested / ".git")
        (node.nested / "file.txt").unlink()
        init(node.nested)
    write(node.nested, "new.txt", "must survive\n")
    before = entries(node.checkout)
    assert worktree._is_dirty(node.checkout)
    result = check(node)
    assert result.has_diff and result.passed
    assert f"{node.place}/new.txt" in result.undeclared_paths
    assert f"{node.place}/" not in result.undeclared_paths
    assert entries(node.checkout) == before
    worktree.remove(node.target, EPIC, NODE, factory_root=node.factory_root)
    assert not node.checkout.exists()
    branch = worktree.branch_name(EPIC, NODE)
    assert git(node.target, "show", f"{branch}:{node.place}/new.txt") == "must survive"
