"""A plan is checked against the branch it will be built from, not only the checkout.

Seven authoring agents read a working tree sitting on an unlanded operator branch
and wrote seven plans against files that exist on no landed branch. Every
citation opened, so every validator passed all seven. A builder's worktree is cut
from the landing branch, so what a citation has to survive is that branch.

Each test builds its own origin and its own clone. The clone's
`refs/remotes/origin/<branch>` is read as it stands: validation never fetches.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

import pytest

from factory.spec import validate_spec

LAYER = "landing_reachability"
MODULE = "class Registration:\n    pass\n"


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        check=True,
        capture_output=True,
        text=True,
        env={
            "PATH": os.environ["PATH"],
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_SYSTEM": os.devnull,
        },
    ).stdout.strip()


def _write(repo: Path, relative: str, text: str) -> None:
    path = repo / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _commit(repo: Path, subject: str) -> str:
    _git(repo, "add", "-A")
    _git(repo, "commit", "--quiet", "--message", subject)
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def clone(tmp_path: Path) -> Path:
    """A clone on `operator/feature`, whose manifest lands on `buildout`."""
    origin = tmp_path / "origin"
    origin.mkdir()
    _git(origin, "init", "--quiet", "--initial-branch", "buildout")
    _write(
        origin,
        "ergane.yaml",
        'version: 2\nruntime: bwrap\ngates:\n  test: "true"\nlanding_branch: buildout\n',
    )
    _write(origin, "pkg/landed.py", "def landed():\n    return 1\n")
    _commit(origin, "base")
    repo = tmp_path / "clone"
    _git(tmp_path, "clone", "--quiet", str(origin), str(repo))
    _git(repo, "checkout", "--quiet", "-b", "operator/feature")
    return repo


def _trio(repo: Path, *, plan: str, tasks: str = "", state: str = "ready") -> Path:
    spec_dir = repo / "specs" / "001-registration"
    _write(
        repo,
        "specs/001-registration/spec.md",
        f"---\nstate: {state}\n---\n\n"
        "## Requirements\n\n- **FR-001**: The system MUST register.\n\n"
        "### User Story 1 - Register (Priority: P1)\n\nAs an operator, I want it.\n\n"
        "**Acceptance Scenarios**:\n\n"
        "1. **Given** a system, **When** it registers, **Then** a committed test shows it.\n\n"
        "## Work Graph\n\n```yaml\nUS1:\n  depends_on: []\n  implements: [FR-001]\n```\n",
    )
    _write(repo, "specs/001-registration/plan.md", f"# Plan\n\n{plan}\n")
    _write(
        repo,
        "specs/001-registration/tasks.md",
        "## Phase 1: User Story 1 - Register\n\n"
        f"- [ ] T001 [US1] cover US1-S1 in `pkg/landed.py`\n{tasks}",
    )
    return spec_dir


def _validate(repo: Path, spec_dir: Path) -> Any:
    return validate_spec(spec_dir, target_repo=str(repo), specs_root=str(spec_dir.parent))


def _found(report: Any) -> list[tuple[str, str]]:
    return [(item.severity, item.message) for item in report.findings if item.layer == LAYER]


def _skip_reasons(report: Any) -> list[str]:
    return [entry["reason"] for entry in report.skipped if entry["layer"] == LAYER]


def _unlanded(repo: Path) -> None:
    _write(repo, "pkg/registration.py", MODULE)
    _commit(repo, "an architecture nobody has landed")


def test_a_cited_file_that_is_not_on_the_landing_branch_is_refused(clone: Path) -> None:
    _unlanded(clone)
    spec_dir = _trio(clone, plan="Extend `pkg/registration.py:1` — `Registration`.")

    report = _validate(clone, spec_dir)

    assert report.verdict == "fail"
    ((severity, message),) = _found(report)
    assert severity == "refusal"
    assert message.startswith("plan.md:3: `pkg/registration.py`")
    head = _git(clone, "rev-parse", "refs/remotes/origin/buildout")
    assert f"origin/buildout ({head[:8]})" in message
    assert "operator/feature" in message
    assert LAYER in report.checked
    # The layers that read the working tree see nothing wrong: this is the one
    # that can.
    assert {item.layer for item in report.refusals} == {LAYER}


def test_one_finding_names_a_file_however_often_it_is_cited(clone: Path) -> None:
    _unlanded(clone)
    spec_dir = _trio(
        clone,
        plan="See `pkg/registration.py:1` and `./pkg/registration.py:2`.\n\n"
        "Again: `pkg/registration.py:1`.",
    )
    assert len(_found(_validate(clone, spec_dir))) == 1


def test_a_spec_that_cannot_dispatch_is_told_and_not_refused(clone: Path) -> None:
    _unlanded(clone)
    spec_dir = _trio(clone, plan="See `pkg/registration.py:1`.", state="landed")

    report = _validate(clone, spec_dir)

    assert [severity for severity, _ in _found(report)] == ["advisory"]
    assert report.verdict == "pass"


def test_a_file_only_a_task_names_is_an_advisory(clone: Path) -> None:
    """A task may be the one that creates the file, so naming it is not wrong."""
    _unlanded(clone)
    spec_dir = _trio(
        clone,
        plan="See `pkg/landed.py:1`.",
        tasks="- [ ] T002 [US1] write `pkg/registration.py` and `pkg/later.py`\n",
    )

    report = _validate(clone, spec_dir)

    ((severity, message),) = _found(report)
    assert severity == "advisory"
    assert "`pkg/registration.py`" in message
    # Not in this checkout either: an ordinary file still to be written.
    assert "pkg/later.py" not in message
    assert report.verdict == "pass"


@pytest.mark.parametrize(
    "plan",
    [
        "Extend `pkg/registration.py`, whose `Registration` owns the table.",
        "Extend `pkg/registration.py` — `Registration`.",
        "`pkg/landed.py` calls\n`Registration.lookup` in `pkg/registration.py`, which owns it.",
    ],
    ids=["owner", "symbol-and-no-line", "dependency"],
)
def test_a_file_the_plan_names_without_a_line_is_an_advisory(clone: Path, plan: str) -> None:
    """The commoner spelling, and the one the seven contaminated plans could use.

    Without a line number the plan may be describing a file it is going to add, so
    this is said and not refused. Being silent reported the branch as checked.
    """
    _unlanded(clone)
    spec_dir = _trio(clone, plan=plan)

    report = _validate(clone, spec_dir)

    ((severity, message),) = _found(report)
    assert severity == "advisory"
    assert "`pkg/registration.py` (plan.md)" in message
    assert "origin/buildout" in message and "operator/feature" in message
    assert report.verdict == "pass"


def test_one_advisory_names_every_document_a_file_is_in(clone: Path) -> None:
    _unlanded(clone)
    _write(clone, "pkg/second.py", MODULE)
    spec_dir = _trio(
        clone,
        plan="`pkg/registration.py` owns the table.",
        tasks="- [ ] T002 [US1] extend `pkg/registration.py` and `pkg/second.py`\n",
    )

    ((_, message),) = _found(_validate(clone, spec_dir))
    assert "`pkg/registration.py` (plan.md, tasks.md), `pkg/second.py` (tasks.md)" in message


def test_a_file_that_is_cited_somewhere_is_not_also_named(clone: Path) -> None:
    _unlanded(clone)
    spec_dir = _trio(
        clone,
        plan="Extend `pkg/registration.py:1`. Again, `pkg/registration.py`.",
        tasks="- [ ] T002 [US1] extend `pkg/registration.py`\n",
    )
    assert [severity for severity, _ in _found(_validate(clone, spec_dir))] == ["refusal"]


def test_a_file_git_ignores_was_never_going_to_land(clone: Path) -> None:
    """An installed dependency is in no commit, so no remedy here fits it.

    A file that was added despite the ignore rule is work like any other.
    """
    _write(clone, ".gitignore", ".venv/\n")
    _write(clone, ".venv/lib/dep.py", MODULE)
    _commit(clone, "ignore the environment")
    plan = "It retries at `.venv/lib/dep.py:1`, and `.venv/lib/dep.py` is installed."
    spec_dir = _trio(clone, plan=plan)

    report = _validate(clone, spec_dir)

    assert _found(report) == []
    assert LAYER in report.checked

    _git(clone, "add", "--force", ".venv/lib/dep.py")
    assert [severity for severity, _ in _found(_validate(clone, spec_dir))] == ["refusal"]


def test_an_ignored_file_is_known_inside_another_clone_or_behind_a_link(clone: Path) -> None:
    """Git lists nothing inside a nested repository or beneath a symlink, so a
    listing of ignored files leaves both of these out."""
    _write(clone, ".gitignore", "reference/\nmodels\n")
    _write(clone, "reference/dep/b.py", MODULE)
    _git(clone / "reference" / "dep", "init", "-q")
    _write(clone, "reference/weights/w.py", MODULE)
    (clone / "models").symlink_to(clone / "reference" / "weights")
    _commit(clone, "ignore what is only here to be read")
    _write(clone, "pkg/unlanded.py", MODULE)
    plan = "See `reference/dep/b.py:1`, `models/w.py:1` and `pkg/unlanded.py:1`."

    report = _validate(clone, _trio(clone, plan=plan))

    assert LAYER in report.checked
    [(severity, message)] = _found(report)
    assert severity == "refusal" and "pkg/unlanded.py" in message


def test_a_path_that_cannot_be_looked_at_is_left_unanswered(clone: Path) -> None:
    """A container's data directory is often closed to the user who validates.

    The file may be there or not, so nothing is said about it, and the files the
    layer can see are still answered for.
    """
    _unlanded(clone)
    closed = clone / "data" / "postgres"
    _write(clone, "data/postgres/postgresql.conf", "port = 5432\n")
    spec_dir = _trio(
        clone,
        plan="Settings live in `data/postgres/postgresql.conf`. Extend `pkg/registration.py`.",
    )
    closed.chmod(0)
    try:
        if os.access(closed, os.X_OK):
            pytest.skip("this user can enter any directory")
        report = _validate(clone, spec_dir)
    finally:
        closed.chmod(0o755)

    ((_, message),) = _found(report)
    assert "`pkg/registration.py`" in message and "postgresql.conf" not in message
    assert LAYER in report.checked


def test_a_name_too_long_to_be_a_file_is_left_unanswered(clone: Path) -> None:
    spec_dir = _trio(clone, plan=f"The generated name is `{'x' * 300}.py`, in `pkg/landed.py`.")

    report = _validate(clone, spec_dir)

    assert _found(report) == []
    assert report.verdict == "pass"


def test_every_anchor_layer_gives_the_line_an_editor_shows(clone: Path) -> None:
    """The frontmatter is not read for citations, and its lines still count.

    The file ends in a blank line, which must not move the count either.
    """
    _unlanded(clone)
    spec_dir = _trio(clone, plan="Nothing cited here.")
    spec = spec_dir / "spec.md"
    text = spec.read_text(encoding="utf-8")
    here = len(text.splitlines()) + 1
    spec.write_text(
        f"{text}`pkg/registration.py:9` and `pkg/registration.py:2` — `Missing`.\n\n",
        encoding="utf-8",
    )

    report = _validate(clone, spec_dir)

    said = {item.layer: item.message for item in report.findings if "registration" in item.message}
    assert set(said) == {LAYER, "anchor_resolution", "symbol_anchors"}
    for message in said.values():
        assert message.startswith(f"spec.md:{here}: ")


def test_a_landed_file_is_silent_and_so_are_paths_that_are_not_the_targets(clone: Path) -> None:
    """The control, beside the paths this question does not apply to.

    A spec's own documents land with it, and so do the other trios of the same
    planning change. A path outside the repository was never going to be in it.
    """
    _write(clone, "specs/002-sibling/plan.md", "# Plan\n")
    (clone.parent / "elsewhere.py").write_text("x = 1\n", encoding="utf-8")
    spec_dir = _trio(
        clone,
        plan="`pkg/landed.py:1`, `specs/001-registration/plan.md:1`, "
        f"`specs/002-sibling/plan.md:1`, `../elsewhere.py:1`, `{clone.parent}/elsewhere.py:1`.\n\n"
        "```text\n`pkg/quoted.py:1` and `pkg/quoted.py`\n```",
    )
    _write(clone, "pkg/quoted.py", "x = 1\n")
    _commit(clone, "planning, and a file only a fence quotes")

    report = _validate(clone, spec_dir)

    assert _found(report) == []
    assert LAYER in report.checked


def test_a_file_reached_through_a_landed_symlink_is_silent(clone: Path) -> None:
    """Git lists the link and nothing beneath it; the file is there all the same."""
    origin = clone.parent / "origin"
    (origin / "alias").symlink_to("pkg", target_is_directory=True)
    _commit(origin, "alias")
    _git(clone, "pull", "--quiet", "origin", "buildout")
    spec_dir = _trio(clone, plan="See `alias/landed.py:1`.")

    assert _found(_validate(clone, spec_dir)) == []


def test_the_landing_branch_is_read_as_this_clone_last_saw_it(clone: Path) -> None:
    """Landed upstream, not fetched here: refused, and the message says to fetch."""
    _unlanded(clone)
    _git(clone, "push", "--quiet", str(clone.parent / "origin"), "HEAD:refs/heads/landing")
    _git(clone.parent / "origin", "update-ref", "refs/heads/buildout", "refs/heads/landing")
    spec_dir = _trio(clone, plan="See `pkg/registration.py:1`.")

    ((_, message),) = _found(_validate(clone, spec_dir))
    assert "fetch" in message

    _git(clone, "fetch", "--quiet", "origin")
    assert _found(_validate(clone, spec_dir)) == []


def test_without_a_declared_landing_branch_the_layer_says_it_did_not_run(clone: Path) -> None:
    """No manifest: the checked-out branch is not an answer, it is the question."""
    _unlanded(clone)
    _git(clone, "rm", "--quiet", "ergane.yaml")
    _commit(clone, "no manifest")
    spec_dir = _trio(clone, plan="See `pkg/registration.py:1`.")

    report = _validate(clone, spec_dir)

    assert _found(report) == []
    assert LAYER not in report.checked
    (reason,) = _skip_reasons(report)
    assert "declares no landing branch" in reason


def test_without_the_remote_tracking_ref_the_layer_says_it_did_not_run(clone: Path) -> None:
    """A new repository has nothing landed to compare with, and no fetch is made."""
    _unlanded(clone)
    _git(clone, "remote", "remove", "origin")
    spec_dir = _trio(clone, plan="See `pkg/registration.py:1`.")

    report = _validate(clone, spec_dir)

    assert _found(report) == []
    (reason,) = _skip_reasons(report)
    assert "origin/buildout" in reason


@pytest.mark.parametrize("nested", [False, True], ids=["no-git", "inside-another-repo"])
def test_a_target_that_is_not_a_repository_root_is_not_compared(
    tmp_path: Path, clone: Path, nested: bool
) -> None:
    """A plain directory answers with the refs of whatever repository encloses it."""
    target = clone / "vendor" / "target" if nested else tmp_path / "plain"
    _write(target, "ergane.yaml", (clone / "ergane.yaml").read_text(encoding="utf-8"))
    _write(target, "pkg/registration.py", MODULE)
    spec_dir = _trio(target, plan="See `pkg/registration.py:1`.")

    report = _validate(target, spec_dir)

    assert _found(report) == []
    (reason,) = _skip_reasons(report)
    assert "not the root of a git repository" in reason
