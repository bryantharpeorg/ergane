"""The roadmap reads the specs that landed, not the ones somebody last pulled.

The corpus is read from a checkout, and the only thing that moved that checkout
was the refresh before a dispatch. An idle roadmap dispatches nothing, so a spec
marked landed on the landing branch stayed `ready` here until an operator ran a
pull, and a spec marked ready stayed invisible.

The checkout is only ever moved forward, and only when nothing of the operator's
is in it: every control below leaves it exactly as it stood and still gets a
roadmap. Real repositories, because a scripted git cannot show that a file was
left alone.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any, Callable

import pytest
from temporalio.testing import WorkflowEnvironment

from factory.roadmap.models import SpecState
from factory.roadmap.workflow import _FAST, ReadCorpusInput, read_corpus_activity
from factory.workgraph import worktree
from tests.target_repo import git
from tests.test_roadmap_scheduler import (  # noqa: F401
    TARGET_REPO,
    RoadmapWorld,
    _write_spec,
    build_corpus,
    env,
    run_roadmap,
)

BRANCH = "dev"
SPEC = "001-alpha"
MANIFEST = """\
version: 1
runtime: bwrap
gates:
  test: "uv run pytest -q"
"""
DECLARED = MANIFEST + f"landing_branch: {BRANCH}\n"


def _publish(repo: Path, state: SpecState) -> None:
    """Set the spec's state in one working copy and push it."""
    _write_spec(repo / "specs" / SPEC, state=state)
    git(repo, "add", "-A")
    git(repo, "commit", "--quiet", "-m", f"mark the spec {state.value}")
    git(repo, "push", "--quiet", "origin", BRANCH)


def _build(tmp_path: Path, manifest: str = DECLARED) -> Path:
    """A clone that has the spec at `ready`, behind an origin that has it `landed`."""
    origin = tmp_path / "origin.git"
    git(tmp_path, "init", "--quiet", "--bare", "-b", BRANCH, str(origin))
    clone, elsewhere = tmp_path / "clone", tmp_path / "elsewhere"
    git(tmp_path, "clone", "--quiet", str(origin), str(clone))
    (clone / "ergane.yaml").write_text(manifest, encoding="utf-8")
    (clone / ".gitignore").write_text(".factory/\n", encoding="utf-8")
    _publish(clone, SpecState.READY)
    git(tmp_path, "clone", "--quiet", str(origin), str(elsewhere))
    _publish(elsewhere, SpecState.LANDED)
    return clone


@pytest.fixture
def clone(tmp_path: Path) -> Path:
    return _build(tmp_path)


async def _state_read(specs_root: Path, target_repo: Path | str) -> SpecState:
    roadmap = await read_corpus_activity(
        ReadCorpusInput(specs_root=str(specs_root), target_repo=str(target_repo))
    )
    [entry] = roadmap.entries
    return entry.state


def _standing(repo: Path) -> tuple[str, ...]:
    """Everything a move would change: the commit, the branch and the tree."""
    return (
        git(repo, "rev-parse", "HEAD"),
        git(repo, "rev-parse", "--abbrev-ref", "HEAD"),
        git(repo, "status", "--porcelain"),
        (repo / "specs" / SPEC / "spec.md").read_text(encoding="utf-8"),
    )


async def test_a_state_that_landed_is_read_without_anyone_pulling(clone: Path) -> None:
    assert await _state_read(clone / "specs", clone) is SpecState.LANDED
    assert git(clone, "status", "--porcelain") == ""


async def test_untracked_files_do_not_hold_the_checkout_back(clone: Path) -> None:
    (clone / "notes.txt").write_text("mine\n", encoding="utf-8")

    assert await _state_read(clone / "specs", clone) is SpecState.LANDED
    assert (clone / "notes.txt").read_text(encoding="utf-8") == "mine\n"


def _edit(clone: Path) -> None:
    (clone / ".gitignore").write_text(".factory/\n*.log\n", encoding="utf-8")


def _commit(clone: Path) -> None:
    _edit(clone)
    git(clone, "commit", "--quiet", "-am", "not pushed")


def _switch(clone: Path) -> None:
    git(clone, "switch", "--quiet", "-c", "operator/work")


def _detach(clone: Path) -> None:
    git(clone, "switch", "--quiet", "--detach")


def _lose_origin(clone: Path) -> None:
    git(clone, "remote", "set-url", "origin", str(clone.parent / "gone.git"))


def _drop_origin(clone: Path) -> None:
    git(clone, "remote", "remove", "origin")


@pytest.mark.parametrize(
    "prepare", [_edit, _commit, _switch, _detach, _lose_origin, _drop_origin]
)
async def test_a_checkout_that_is_not_plainly_behind_is_read_as_it_stands(
    clone: Path, prepare: Callable[[Path], None]
) -> None:
    prepare(clone)
    before = _standing(clone)

    assert await _state_read(clone / "specs", clone) is SpecState.READY
    assert _standing(clone) == before


async def test_an_untracked_file_in_the_way_is_not_overwritten(clone: Path) -> None:
    """Git refuses the move, and the refusal is not the corpus read's problem."""
    elsewhere = clone.parent / "elsewhere"
    (elsewhere / "notes.txt").write_text("theirs\n", encoding="utf-8")
    _publish(elsewhere, SpecState.DEFERRED)
    (clone / "notes.txt").write_text("mine\n", encoding="utf-8")
    before = _standing(clone)

    assert await _state_read(clone / "specs", clone) is SpecState.READY
    assert _standing(clone) == before
    assert (clone / "notes.txt").read_text(encoding="utf-8") == "mine\n"


async def test_an_ignored_file_in_the_way_is_not_overwritten(clone: Path) -> None:
    """Git replaces an ignored file without a word unless it is told not to."""
    elsewhere = clone.parent / "elsewhere"
    (elsewhere / "local.env").write_text("theirs\n", encoding="utf-8")
    _publish(elsewhere, SpecState.DEFERRED)
    (clone / ".git" / "info" / "exclude").write_text("local.env\n", encoding="utf-8")
    (clone / "local.env").write_text("mine\n", encoding="utf-8")
    before = _standing(clone)

    assert await _state_read(clone / "specs", clone) is SpecState.READY
    assert _standing(clone) == before
    assert (clone / "local.env").read_text(encoding="utf-8") == "mine\n"


async def test_the_first_spec_to_land_is_read_where_there_was_no_specs_directory(
    tmp_path: Path,
) -> None:
    """The directory arrives with the spec, so its absence cannot be a reason to wait."""
    clone = _build(tmp_path)
    elsewhere = tmp_path / "elsewhere"
    git(elsewhere, "rm", "-r", "--quiet", "specs")
    git(elsewhere, "commit", "--quiet", "-m", "no specs yet")
    git(elsewhere, "push", "--quiet", "origin", BRANCH)
    git(clone, "pull", "--quiet", "--ff-only", "origin", BRANCH)
    assert not (clone / "specs").exists()
    _publish(elsewhere, SpecState.READY)

    assert await _state_read(clone / "specs", clone) is SpecState.READY


async def test_a_branch_nobody_declared_is_not_followed(tmp_path: Path) -> None:
    """Without the declaration the branch is only what happens to be checked out."""
    clone = _build(tmp_path, MANIFEST)
    before = _standing(clone)

    assert await _state_read(clone / "specs", clone) is SpecState.READY
    assert _standing(clone) == before


async def test_a_corpus_outside_the_target_repo_is_left_alone(clone: Path) -> None:
    """The factory resets its target clone; it has never moved any other checkout."""
    operators = clone.parent / "operators"
    git(clone.parent, "clone", "--quiet", str(clone.parent / "origin.git"), str(operators))
    git(operators, "reset", "--quiet", "--hard", "HEAD~1")
    before = _standing(operators), _standing(clone)

    assert await _state_read(operators / "specs", clone) is SpecState.READY
    assert (_standing(operators), _standing(clone)) == before


async def test_a_linked_worktree_under_the_target_repo_is_another_checkout(
    clone: Path,
) -> None:
    linked = clone / ".factory" / "worktrees" / "node"
    git(clone, "worktree", "add", "--quiet", "--detach", str(linked))
    before = _standing(linked), _standing(clone)

    assert await _state_read(linked / "specs", clone) is SpecState.READY
    assert (_standing(linked), _standing(clone)) == before


async def test_a_remote_that_never_answers_does_not_take_the_run_down(
    clone: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The read is a hard stop for the run, so the fetch gives up well inside it."""
    real, waited = subprocess.run, []

    def run(argv: list[str], **kwargs: Any) -> Any:
        if "fetch" in argv:
            waited.append(kwargs["timeout"])
            raise subprocess.TimeoutExpired(argv, kwargs["timeout"])
        return real(argv, **kwargs)

    monkeypatch.setattr(worktree.subprocess, "run", run)

    assert await _state_read(clone / "specs", clone) is SpecState.READY
    [timeout] = waited
    assert timeout <= _FAST["start_to_close_timeout"].total_seconds() / 2


async def test_an_input_from_an_older_run_only_reads(clone: Path) -> None:
    before = _standing(clone)

    assert await _state_read(clone / "specs", "") is SpecState.READY
    assert _standing(clone) == before


async def test_the_run_says_which_clone_its_corpus_may_follow(
    env: WorkflowEnvironment,  # noqa: F811
    tmp_path: Path,
) -> None:
    specs_root = build_corpus(tmp_path, {SPEC: dict(state=SpecState.DRAFT)})
    async with run_roadmap(env, RoadmapWorld(), str(specs_root)) as handle:
        await handle.result()
        history = await handle.fetch_history()

    [request] = [
        json.loads(attributes.input.payloads[0].data)
        for event in history.events
        if (attributes := event.activity_task_scheduled_event_attributes)
        and attributes.activity_type.name == "read_corpus_activity"
    ]
    assert request == {"specs_root": str(specs_root), "target_repo": TARGET_REPO}
