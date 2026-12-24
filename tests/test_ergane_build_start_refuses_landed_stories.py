"""`build start` does not build again what is already on the landing branch.

An operator reset an epic whose first story had landed, started its full graph,
and paid two agents to find the work already there. `ergane spec landed` knew;
nothing on the dispatch path asked.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import asdict
from pathlib import Path
from typing import Any

import pytest

from factory.workgraph.derive import derive_workgraph
from tests.test_156_us1_build_start_refuses_skewed_worker import (  # noqa: F401
    RecordingClient,
    fake_lite_llm_and_preflight,
    run,
    start_env,
)

FEATURE = "901-two-stories"

SPEC = f"""---
state: ready
---

# Feature Specification: {FEATURE}

## User Scenarios & Testing *(mandatory)*

### User Story 1 - First (Priority: P1)

As the operator, I build the first thing, so that it works.

**Acceptance Scenarios**:

1. **Given** a thing, **When** it is built, **Then** it works.

### User Story 2 - Second (Priority: P1)

As the operator, I build the second thing, so that it works.

**Acceptance Scenarios**:

1. **Given** a second thing, **When** it is built, **Then** it works.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST build the first thing.
- **FR-002**: The system MUST build the second thing.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001]
US2:
  depends_on: []
  implements: [FR-002]
```
"""

TASKS = f"""# Tasks: {FEATURE}

## Phase 1: User Story 1 - First

- [ ] T001 [US1] Build the first thing in src/first.py

## Phase 2: User Story 2 - Second

- [ ] T002 [US2] Build the second thing in src/second.py
"""


def _git(repo: Path, *argv: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com",
         "-c", "commit.gpgsign=false", *argv],
        check=True, capture_output=True, text=True,
    )
    return done.stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A target whose landing branch holds the spec and US1's landing."""
    root = tmp_path / "target"
    spec_dir = root / "specs" / FEATURE
    spec_dir.mkdir(parents=True)
    (root / "ergane.yaml").write_text(
        "version: 1\nruntime: bwrap\nlanding_branch: main\ngates:\n  test: 'true'\n",
        encoding="utf-8",
    )
    (spec_dir / "spec.md").write_text(SPEC, encoding="utf-8")
    (spec_dir / "plan.md").write_text(f"# Implementation Plan: {FEATURE}\n", encoding="utf-8")
    (spec_dir / "tasks.md").write_text(TASKS, encoding="utf-8")
    _git(root, "init", "--quiet", "--initial-branch=main")
    _git(root, "add", "-A")
    _git(root, "commit", "--quiet", "-m", "Add the spec")
    (root / "first.py").write_text("FIRST = 1\n", encoding="utf-8")
    _git(root, "add", "-A")
    _git(root, "commit", "--quiet", "-m", f"{FEATURE}/us1: US1 (#1)")
    return root


def _graph(repo: Path, tmp_path: Path, *, epic_id: str = FEATURE, only: str | None = None) -> str:
    """The compiled graph, whole or (`only`) with one story kept."""
    specs = repo / "specs"
    graph = derive_workgraph(
        (specs / FEATURE / "spec.md").read_text(encoding="utf-8"),
        epic_id=epic_id, feature=FEATURE, specs_root=str(specs), target_repo=str(repo),
    )
    document = asdict(graph)
    if only is not None:
        document["nodes"] = [node for node in document["nodes"] if node["id"] == only]
    path = tmp_path / "workgraph.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return str(path)


@pytest.fixture
def client(start_env: Any) -> RecordingClient:  # noqa: F811
    return start_env()


def test_a_graph_holding_a_landed_story_is_refused(
    client: RecordingClient, run: Any, repo: Path, tmp_path: Path  # noqa: F811
) -> None:
    landed = _git(repo, "rev-parse", "HEAD")

    result = run("build", "start", _graph(repo, tmp_path))

    assert result.code == 1, result.stderr
    assert client.started == []
    assert f"US1 (landed at {landed[:12]})" in result.stderr
    assert "US2" not in result.stderr
    assert f"ergane spec derive {repo / 'specs' / FEATURE}" in result.stderr
    assert f"ergane build ship {repo / 'specs' / FEATURE}" in result.stderr
    assert "--delta" in result.stderr and "--rebuild-landed" in result.stderr


def test_landings_are_looked_up_by_the_spec_and_not_by_the_epic(
    client: RecordingClient, run: Any, repo: Path, tmp_path: Path  # noqa: F811
) -> None:
    """The two can differ, and the landing titles carry the spec's name."""
    result = run("build", "start", _graph(repo, tmp_path, epic_id="901-second-try"))

    assert result.code == 1, result.stderr
    assert client.started == []


def test_a_graph_of_what_remains_starts(
    client: RecordingClient, run: Any, repo: Path, tmp_path: Path  # noqa: F811
) -> None:
    result = run("build", "start", _graph(repo, tmp_path, only="us2"))

    assert result.code == 0, result.stderr
    assert len(client.started) == 1


def test_a_story_whose_text_changed_since_it_landed_starts(
    client: RecordingClient, run: Any, repo: Path, tmp_path: Path  # noqa: F811
) -> None:
    spec = repo / "specs" / FEATURE / "spec.md"
    spec.write_text(
        SPEC.replace("MUST build the first thing.", "MUST build the first thing twice."),
        encoding="utf-8",
    )
    _git(repo, "commit", "--quiet", "-am", "Amend US1")

    result = run("build", "start", _graph(repo, tmp_path))

    assert result.code == 0, result.stderr
    assert len(client.started) == 1


def test_rebuild_landed_starts_it_on_purpose(
    client: RecordingClient, run: Any, repo: Path, tmp_path: Path  # noqa: F811
) -> None:
    result = run("build", "start", _graph(repo, tmp_path), "--rebuild-landed")

    assert result.code == 0, result.stderr
    assert len(client.started) == 1


def test_when_everything_has_landed_no_delta_is_suggested(
    client: RecordingClient, run: Any, repo: Path, tmp_path: Path  # noqa: F811
) -> None:
    """A delta would be empty, so the command the refusal named led back to it."""
    _git(repo, "commit", "--quiet", "--allow-empty", "-m", f"{FEATURE}/us2: US2 (#2)")

    result = run("build", "start", _graph(repo, tmp_path))

    assert result.code == 1, result.stderr
    assert client.started == []
    assert "US1 (landed at" in result.stderr and "US2 (landed at" in result.stderr
    assert "--delta" not in result.stderr
    assert "--rebuild-landed" in result.stderr


def test_a_landed_graph_still_points_at_the_stories_it_leaves_out(
    client: RecordingClient, run: Any, repo: Path, tmp_path: Path  # noqa: F811
) -> None:
    result = run("build", "start", _graph(repo, tmp_path, only="us1"))

    assert result.code == 1, result.stderr
    assert client.started == []
    assert "--delta" in result.stderr


def test_a_cut_down_graph_names_no_delta_when_the_whole_spec_has_landed(
    client: RecordingClient, run: Any, repo: Path, tmp_path: Path  # noqa: F811
) -> None:
    """The graph holds US1 alone, and the US2 it leaves out is landed as well."""
    _git(repo, "commit", "--quiet", "--allow-empty", "-m", f"{FEATURE}/us2: US2 (#2)")

    result = run("build", "start", _graph(repo, tmp_path, only="us1"))

    assert result.code == 1, result.stderr
    assert "Nothing in this spec remains to build." in result.stderr
    assert "--delta" not in result.stderr


@pytest.mark.parametrize("flags", [(), ("--rebuild-landed",)])
def test_ship_does_not_load_an_older_graph_when_the_delta_is_empty(
    client: RecordingClient, run: Any, repo: Path, flags: tuple[str, ...]  # noqa: F811
) -> None:
    """An empty delta writes no file, and the full graph of an earlier run is still
    where ship looks for one."""
    _git(repo, "commit", "--quiet", "--allow-empty", "-m", f"{FEATURE}/us2: US2 (#2)")
    spec_dir = repo / "specs" / FEATURE
    _graph(repo, spec_dir)
    older = (spec_dir / "workgraph.json").read_bytes()

    result = run(
        "build", "ship", str(spec_dir), "--target-repo", str(repo),
        "--specs-root", str(repo / "specs"), "--yes", "--delta", *flags,
    )

    assert result.code == 1, result.stdout + result.stderr
    assert client.started == []
    assert "nothing to build" in result.stdout
    assert "compiled graph" not in result.stdout
    assert (spec_dir / "workgraph.json").read_bytes() == older


@pytest.mark.parametrize("flags, code", [((), 1), (("--rebuild-landed",), 0)])
def test_ship_refuses_and_overrides_the_same_way(
    client: RecordingClient, run: Any, repo: Path, flags: tuple[str, ...], code: int  # noqa: F811
) -> None:
    result = run(
        "build", "ship", str(repo / "specs" / FEATURE), "--target-repo", str(repo),
        "--specs-root", str(repo / "specs"), "--yes", *flags,
    )

    assert result.code == code, result.stdout + result.stderr
    assert len(client.started) == (0 if code else 1)
    assert ("US1 (landed at" in result.stderr) is bool(code)


def test_a_landing_whose_spec_cannot_be_read_is_a_note_and_not_a_refusal(
    client: RecordingClient, run: Any, repo: Path, tmp_path: Path  # noqa: F811
) -> None:
    """A landing commit older than the spec file has nothing to compare with."""
    spec_dir = repo / "specs" / FEATURE
    held = {path.name: path.read_text(encoding="utf-8") for path in spec_dir.iterdir()}
    _git(repo, "checkout", "--quiet", "--orphan", "fresh")
    _git(repo, "rm", "-r", "--quiet", "--cached", "specs")
    _git(repo, "commit", "--quiet", "-m", f"{FEATURE}/us1: US1 (#1)")
    for name, text in held.items():
        (spec_dir / name).write_text(text, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "--quiet", "-m", "Add the spec")
    _git(repo, "branch", "--force", "main", "fresh")

    result = run("build", "start", _graph(repo, tmp_path))

    assert result.code == 0, result.stderr
    assert len(client.started) == 1
    assert "cannot tell whether US1" in result.stderr


def test_a_history_that_cannot_be_read_holds_nothing_back(
    client: RecordingClient, run: Any, repo: Path, tmp_path: Path  # noqa: F811
) -> None:
    """No answer is not a landing, and the operator is told there was none."""
    graph = _graph(repo, tmp_path)
    (repo / ".git").rename(tmp_path / "not-the-git-dir")

    result = run("build", "start", graph)

    assert result.code == 0, result.stderr
    assert len(client.started) == 1
    assert "cannot tell which stories have landed" in result.stderr
