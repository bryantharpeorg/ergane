"""286-US9: only the repository's owner changes its root operator bounds."""

from dataclasses import dataclass
from pathlib import Path
import subprocess

import pytest

from factory.verify import diffcheck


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
