"""The spec-check workflow reviews the draft and ready specs a pull request changes, and no others.

A review of a landed spec costs minutes and can only say that it is already built, so the
step that picks the specs is run here as GitHub runs it, in a small repository.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import yaml

WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/spec-check.yml"


def _git(repo: Path, *args: str) -> None:
    identity = ("-c", "user.name=t", "-c", "user.email=t@example.invalid")
    subprocess.run(["git", *identity, *args], cwd=repo, check=True, capture_output=True)


def _write(repo: Path, name: str, state: str, text: str = "old") -> None:
    """A spec whose body quotes a state too: only the one at the top counts."""
    spec = repo / "specs" / name / "spec.md"
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_text(f"---\nstate: {state}\n---\n\n{text}\n\nstate: ready\n")


def _picked(repo: Path, tmp_path: Path) -> str:
    steps = yaml.safe_load(WORKFLOW.read_text())["jobs"]["spec-check"]["steps"]
    script = next(step["run"] for step in steps if step.get("id") == "unbuilt")
    output = tmp_path / "output"
    subprocess.run(
        ["bash", "-e", "-c", script], cwd=repo, check=True, capture_output=True,
        env={**os.environ, "BASE": "base", "RUNNER_TEMP": str(tmp_path), "GITHUB_OUTPUT": str(output)},
    )
    return output.read_text()


def test_only_changed_draft_and_ready_specs_are_reviewed(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "base")
    for name in ("001-a", "002-b", "003-c", "004-d", "005-e"):
        _write(repo, name, "ready")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "base")
    _git(repo, "switch", "-qc", "change")
    _write(repo, "001-a", "draft", "new")
    _write(repo, "002-b", "ready", "new")
    _write(repo, "003-c", "landed")
    _write(repo, "004-d", "deferred")
    (repo / "specs/001-a/plan.md").write_text("state: ready\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "change")

    assert _picked(repo, tmp_path) == "specs=specs/001-a/spec.md specs/002-b/spec.md\n"


def test_nothing_is_reviewed_when_every_changed_spec_is_finished(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "base")
    _write(repo, "001-a", "ready")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "base")
    _git(repo, "switch", "-qc", "change")
    _write(repo, "001-a", "deferred")
    _git(repo, "commit", "-qam", "change")

    assert _picked(repo, tmp_path) == "specs=\n"
