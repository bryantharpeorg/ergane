"""286-US9: only the repository's owner changes its root operator bounds."""

from dataclasses import dataclass
from pathlib import Path
import subprocess

import pytest

from factory.git_safety import NESTED_UNREAD
from factory.verify import diffcheck
from factory.verify.factory_yaml import load_factory_config


BOUNDS = "operator/bounds.yaml"


@dataclass
class Repo:
    root: Path

    def git(self, *args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(self.root), *args],
            env=diffcheck.scrubbed_env(), capture_output=True, text=True,
            check=True,
        ).stdout

    def write(self, path: str, text: str = "observe: true\n") -> None:
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def commit(self) -> str:
        self.git("add", "-A")
        self.git("commit", "-qm", "fixture change")
        return self.git("rev-parse", "HEAD").strip()


@pytest.fixture(autouse=True)
def isolated_environment(tmp_path, monkeypatch):
    paths = {
        "HOME": "home", "ERGANE_OPS_DIR": "ops",
        "ERGANE_STATE_HOME": "state", "XDG_STATE_HOME": "xdg-state",
        "XDG_RUNTIME_DIR": "runtime", "XDG_CONFIG_HOME": "config",
    }
    isolated = {name: str(tmp_path / folder) for name, folder in paths.items()}
    empty_config = tmp_path / "empty-git-config"
    empty_config.write_text("", encoding="utf-8")
    isolated.update({
        "GIT_CONFIG_GLOBAL": str(empty_config),
        "GIT_CONFIG_SYSTEM": str(empty_config),
        "GIT_AUTHOR_NAME": "Bounds fixture",
        "GIT_COMMITTER_NAME": "Bounds fixture",
        "GIT_AUTHOR_EMAIL": "bounds@example.invalid",
        "GIT_COMMITTER_EMAIL": "bounds@example.invalid",
    })
    for name, value in isolated.items():
        monkeypatch.setenv(name, value)

    # Production scrubbing drops Git configuration variables. Keep the real Git
    # reads, but supply the fixture's isolation to both diff-reading modules.
    scrubbed = diffcheck.scrubbed_env

    def fixture_env():
        return scrubbed() | isolated

    monkeypatch.setattr(diffcheck, "scrubbed_env", fixture_env)
    monkeypatch.setattr(diffcheck.worktrees, "scrubbed_env", fixture_env)


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    tree = Repo(root)
    tree.git("init", "-q", "--initial-branch=attempt")
    tree.git("config", "diff.renames", "true")
    tree.write("README.md", "# Target repository\n")
    return tree


def assert_bounds_refused(result):
    assert result.passed is False
    assert result.has_diff is True
    assert len(result.hygiene_violations) == 1
    violation = result.hygiene_violations[0]
    assert violation.path == BOUNDS
    assert violation.rule.startswith("operator bounds:")
    assert "a node never changes operator/bounds.yaml" in violation.rule


def test_a_committed_bounds_edit_is_refused_without_dispatch_declarations(repo):
    repo.write(BOUNDS)
    base = repo.commit()
    repo.write(BOUNDS, "observe: false\n")
    repo.commit()

    result = diffcheck.check_output(repo.root, "worktree", base_ref=base)

    assert_bounds_refused(result)


@pytest.mark.parametrize("scope", ["worktree", "docs"])
@pytest.mark.parametrize("state", ["unstaged", "staged", "committed"])
@pytest.mark.parametrize("change", ["add", "edit", "delete"])
def test_diff_scopes_refuse_bounds_additions_edits_and_deletions(
    repo, scope, state, change,
):
    if change != "add":
        repo.write(BOUNDS)
    base = repo.commit()
    if change == "delete":
        (repo.root / BOUNDS).unlink()
    else:
        repo.write(BOUNDS, "observe: false\n")
    if state == "staged":
        repo.git("add", "-A")
    elif state == "committed":
        repo.commit()

    assert_bounds_refused(diffcheck.check_output(repo.root, scope, base_ref=base))


@pytest.mark.parametrize("scope", ["worktree", "docs"])
@pytest.mark.parametrize("branch", ["main", "ergane-buildout"])
def test_each_targets_landing_branch_gets_the_same_refusal(repo, scope, branch):
    manifest = (Path(__file__).parent / "fixtures/target_repo/ergane.yaml").read_text()
    repo.write("ergane.yaml", manifest + f"\nlanding_branch: {branch}\n")
    assert load_factory_config(repo.root / "ergane.yaml").landing_branch == branch
    repo.write(BOUNDS)
    base = repo.commit()
    repo.write(BOUNDS, "observe: false\n")
    repo.commit()

    assert_bounds_refused(diffcheck.check_output(repo.root, scope, base_ref=base))


@pytest.mark.parametrize("state", ["uncommitted", "committed"])
@pytest.mark.parametrize("path", [
    "operator/repos/x/bounds.yaml",
    "docs/operator/bounds.yaml",
    "operator/bounds.yaml.example",
])
def test_similar_paths_are_eligible_output(repo, state, path):
    base = repo.commit()
    repo.write(path)
    if state == "committed":
        repo.commit()

    result = diffcheck.check_output(repo.root, "worktree", base_ref=base)

    assert result.passed is True
    assert result.has_diff is True
    assert result.hygiene_violations == []


def test_a_read_node_has_no_bounds_or_other_hygiene_check(repo, monkeypatch):
    repo.write(BOUNDS)
    base = repo.commit()
    repo.write(BOUNDS, "observe: false\n")
    repo.commit()
    repo.write("report.md", "Research output\n")
    original_git = diffcheck._git

    def no_bounds_read(worktree, *args, **kwargs):
        assert args[:2] != ("diff", "--no-renames")
        return original_git(worktree, *args, **kwargs)

    def no_hygiene_or_judge(*args, **kwargs):
        pytest.fail("a read node must not read hygiene rules or judge input")

    monkeypatch.setattr(diffcheck, "_git", no_bounds_read)
    monkeypatch.setattr(diffcheck, "hygiene_violations", no_hygiene_or_judge)
    monkeypatch.setattr(diffcheck, "operator_bounds_violations", no_hygiene_or_judge)
    monkeypatch.setattr(diffcheck, "judge_input", no_hygiene_or_judge)

    result = diffcheck.check_output(repo.root, "read", ["report.md"], base_ref=base)

    assert result.passed is True
    assert result.has_diff is True
    assert result.artifacts_present is True
    assert result.hygiene_violations == []


def test_bounds_and_dispatched_spec_violations_are_both_recorded(repo):
    spec_dir = "dispatched-feature"
    plan = f"{spec_dir}/plan.md"
    repo.write(plan, "# Original plan\n")
    repo.write(BOUNDS)
    base = repo.commit()
    repo.write(plan, "# Rewritten plan\n")
    repo.write(BOUNDS, "observe: false\n")

    result = diffcheck.check_output(
        repo.root, "worktree", base_ref=base, dispatched_spec_dir=spec_dir,
    )

    assert result.passed is False
    assert [(v.path, v.rule) for v in result.hygiene_violations] == [
        (plan, f"dispatched spec: {spec_dir}/"),
        (BOUNDS, diffcheck.OPERATOR_BOUNDS_RULE),
    ]


@pytest.mark.parametrize("scope", ["worktree", "docs"])
@pytest.mark.parametrize("state", ["unstaged", "staged", "committed"])
@pytest.mark.parametrize("direction", ["away", "onto"])
def test_renames_cannot_hide_either_end_of_the_bounds_path(
    repo, scope, state, direction,
):
    other = "operator/old-bounds.yaml"
    source, destination = (BOUNDS, other) if direction == "away" else (other, BOUNDS)
    repo.write(source)
    base = repo.commit()
    if state == "unstaged":
        (repo.root / source).rename(repo.root / destination)
    else:
        repo.git("mv", source, destination)
        if state == "committed":
            repo.commit()
    changed = diffcheck._changed_paths(repo.root, required=True, base_ref=base)
    if state == "committed":
        # Git's rename detection reports only the destination. In the away case,
        # the bounds rule must recover the old path through its own read.
        assert changed == [destination]
        if direction == "away":
            assert BOUNDS not in changed
    else:
        assert set(changed) == {source, destination}

    assert_bounds_refused(diffcheck.check_output(repo.root, scope, base_ref=base))


@pytest.mark.parametrize("scope", ["worktree", "docs"])
@pytest.mark.parametrize("declared_base", [False, True])
def test_an_unreadable_bounds_diff_is_infrastructure_not_a_violation(
    repo, monkeypatch, scope, declared_base,
):
    repo.write(BOUNDS)
    base = repo.commit()
    repo.write(BOUNDS, "observe: false\n")
    base_ref = base if declared_base else None
    expected = (
        "diff", "--no-renames", NESTED_UNREAD, "--name-only", "-z", base_ref or "HEAD",
        "--",
    )
    original_git = diffcheck._git
    original_rule = diffcheck.operator_bounds_violations
    reads = []
    recorded = []

    def unreadable(worktree, *args, **kwargs):
        if args == expected:
            assert worktree == repo.root
            reads.append(args)
            return None
        return original_git(worktree, *args, **kwargs)

    def record_violations(paths):
        violations = original_rule(paths)
        recorded.extend(violations)
        return violations

    monkeypatch.setattr(diffcheck, "_git", unreadable)
    monkeypatch.setattr(diffcheck, "operator_bounds_violations", record_violations)

    with pytest.raises(diffcheck.WorktreeMissingError) as failure:
        diffcheck.check_output(repo.root, scope, base_ref=base_ref)

    assert str(repo.root) in str(failure.value)
    assert reads == [expected]
    assert recorded == []


@pytest.mark.parametrize("history", ["clean", "missing-base", "unborn"])
def test_no_diff_reads_neither_bounds_nor_judge_input(repo, monkeypatch, history):
    if history == "unborn":
        (repo.root / "README.md").unlink()
    else:
        repo.commit()
    base_ref = "missing-ref" if history == "missing-base" else None
    original_git = diffcheck._git

    def no_bounds_read(worktree, *args, **kwargs):
        assert args[:2] != ("diff", "--no-renames")
        return original_git(worktree, *args, **kwargs)

    def no_judge_input(*args, **kwargs):
        pytest.fail("an empty diff must not be weighed")

    monkeypatch.setattr(diffcheck, "_git", no_bounds_read)
    monkeypatch.setattr(diffcheck, "judge_input", no_judge_input)

    result = diffcheck.check_output(repo.root, "worktree", base_ref=base_ref)

    assert result.passed is False
    assert result.has_diff is False
    assert result.hygiene_violations == []
