"""Landed facts and fingerprints: per-story baseline from default-branch history.

The reader is the pure seam US2's delta function builds on: it turns git + the
corpus into a map of story key → landing commit, with provenance distinguishing
attested baselines from observed attributions. It also pins each landed story's
fingerprint — its judgeable criteria and work-graph declaration — at any
revision, so drift detection compares the spec as it stands to the spec as it
was when the story landed, never to the working tree.

Fixtures are real git repositories built per test from a tiny spec skeleton.
Commit dates and identity are fixed so hashes are reproducible across machines;
the helpers live beside the tests rather than in a shared fixture module because
the shape of the spec and the commits are the test's own evidence.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Callable

import pytest

from factory.workgraph import landed as landed_module
from factory.workgraph.landed import (
    Fingerprint,
    IncompleteHistoryError,
    LandedFact,
    LandedKind,
    WorktreeError,
    fingerprint,
    landed_facts,
)

DEFAULT_BRANCH = "main"

EPIC_ID = "016-delta-derivation"

#: Fixture identity and timestamps are fixed so commit hashes are reproducible.
_FIXTURE_IDENTITY = ("Ergane Fixture", "fixture@ergane.invalid")
_FIXTURE_TIMESTAMP = "2026-01-01T00:00:00+00:00"


def _git_env(home: Path) -> dict[str, str]:
    """A git environment that ignores the host operator's configuration."""
    name, email = _FIXTURE_IDENTITY
    return {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": str(home),
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
        "GIT_AUTHOR_NAME": name,
        "GIT_AUTHOR_EMAIL": email,
        "GIT_AUTHOR_DATE": _FIXTURE_TIMESTAMP,
        "GIT_COMMITTER_NAME": name,
        "GIT_COMMITTER_EMAIL": email,
        "GIT_COMMITTER_DATE": _FIXTURE_TIMESTAMP,
        "GIT_TERMINAL_PROMPT": "0",
    }


def _git(repo: Path, *args: str, env: dict[str, str]) -> str:
    """Run one git command in `repo`, returning stdout; raise on failure."""
    completed = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    return completed.stdout


def _commit(
    repo: Path,
    subject: str,
    *,
    env: dict[str, str],
    body: str = "",
    allow_empty: bool = False,
) -> str:
    """Commit and return the full sha of the new commit."""
    message = subject if not body else f"{subject}\n\n{body}"
    args = ["commit", "--quiet", "-m", message]
    if allow_empty:
        args.append("--allow-empty")
    _git(repo, *args, env=env)
    return _git(repo, "rev-parse", "HEAD", env=env).strip()


def _merge(repo: Path, source_branch: str, *, env: dict[str, str], subject: str = "") -> str:
    """Merge `source_branch` into the current branch and return the merge commit sha."""
    _git(repo, "merge", "--no-ff", "--no-edit", source_branch, env=env)
    if subject:
        # Re-commit with the requested subject so the test controls the merge message.
        _git(repo, "commit", "--amend", "--no-edit", "-m", subject, env=env)
    return _git(repo, "rev-parse", "HEAD", env=env).strip()


@pytest.fixture
def repo_builder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[..., Path]:
    """Factory that builds a fresh git repo with one or more spec files."""
    empty_home = tmp_path / "empty-home"
    empty_home.mkdir()

    def build(specs: dict[str, str], *, default_branch: str = DEFAULT_BRANCH) -> Path:
        repo = tmp_path / "repo"
        repo.mkdir()
        env = _git_env(empty_home)
        # Do not borrow any host identity either.
        for key in (
            "GIT_AUTHOR_NAME",
            "GIT_AUTHOR_EMAIL",
            "GIT_COMMITTER_NAME",
            "GIT_COMMITTER_EMAIL",
        ):
            monkeypatch.delenv(key, raising=False)
        _git(repo, "init", "-b", default_branch, "--quiet", env=env)
        specs_dir = repo / "specs" / "016-delta-derivation"
        specs_dir.mkdir(parents=True)
        for name, text in specs.items():
            (specs_dir / name).write_text(text, encoding="utf-8")
        _git(repo, "add", "-A", env=env)
        # Initial commit with content; tests add their own follow-up commits.
        _commit(repo, "fixture skeleton", env=env)
        return repo

    return build


def _spec(
    *, state: str | None = None,
    stories: list[str] | None = None,
    work_graph: str = "",
) -> str:
    """A minimal Spec Kit feature spec with the requested pieces."""
    front = "---\n"
    if state is not None:
        front += f"state: {state}\n"
    front += "---\n"
    body = "# Feature\n\n"
    if stories:
        body += "## Requirements *(mandatory)*\n\n- **FR-001**: The system MUST do one thing.\n\n"
    stories = stories or []
    for number, title in enumerate(stories, start=1):
        body += (
            f"### User Story {number} - {title} (Priority: P{number})\n\n"
            "As the operator, I want this.\n\n"
            "**Acceptance Scenarios**:\n"
            f"1. **Given** a thing, **When** I act, **Then** it works.\n\n"
        )
    if work_graph:
        body += "## Work Graph\n\n```yaml\n" + work_graph + "\n```\n"
    return front + body


# --- T003: landed-facts grammar ----------------------------------------------


def test_attributed_commit_yields_landed_fact(repo_builder: Callable[..., Path]) -> None:
    repo = repo_builder({"spec.md": _spec(stories=["US1"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    sha = _commit(
        repo,
        "016-delta-derivation/us1: US1 (#1)",
        env=env,
        allow_empty=True,
    )
    facts = landed_facts(repo, "016-delta-derivation", default_branch=DEFAULT_BRANCH)
    assert facts == {"US1": LandedFact(story_key="US1", commit=sha, kind=LandedKind.OBSERVED)}


def test_unattributed_subjects_contribute_nothing(repo_builder: Callable[..., Path]) -> None:
    repo = repo_builder({"spec.md": _spec(stories=["US1"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    _commit(repo, "docs: fix a typo", env=env, allow_empty=True)
    _commit(repo, "operator note: not a landing", env=env, allow_empty=True)
    facts = landed_facts(repo, "016-delta-derivation", default_branch=DEFAULT_BRANCH)
    assert facts == {}


def test_relanded_story_reports_newest_commit(repo_builder: Callable[..., Path]) -> None:
    repo = repo_builder({"spec.md": _spec(stories=["US1"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    first = _commit(repo, "016-delta-derivation/us1: US1 (#1)", env=env, allow_empty=True)
    second = _commit(repo, "016-delta-derivation/us1: US1 (#2)", env=env, allow_empty=True)
    facts = landed_facts(repo, "016-delta-derivation", default_branch=DEFAULT_BRANCH)
    assert facts == {"US1": LandedFact(story_key="US1", commit=second, kind=LandedKind.OBSERVED)}
    assert first not in {fact.commit for fact in facts.values()}


def test_story_without_attribution_reports_unlanded(repo_builder: Callable[..., Path]) -> None:
    repo = repo_builder({"spec.md": _spec(stories=["US1", "US2"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    sha = _commit(repo, "016-delta-derivation/us2: US2 (#1)", env=env, allow_empty=True)
    facts = landed_facts(repo, "016-delta-derivation", default_branch=DEFAULT_BRANCH)
    assert facts == {
        "US2": LandedFact(story_key="US2", commit=sha, kind=LandedKind.OBSERVED),
    }


def test_subject_must_match_epic_anchor(repo_builder: Callable[..., Path]) -> None:
    """A subject carrying another epic's attribution is invisible to this reader."""
    repo = repo_builder({"spec.md": _spec(stories=["US1"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    _commit(repo, "999-other/us1: US1 (#1)", env=env, allow_empty=True)
    facts = landed_facts(repo, EPIC_ID, default_branch=DEFAULT_BRANCH)
    assert facts == {}


# --- T013: US2 negative cases — these must never look like landings ----------


def test_salvage_subject_is_not_a_landing(repo_builder: Callable[..., Path]) -> None:
    """`salvage(<epic>/<node>): ...` carries the same id pair but is not a landing.

    This subject is the most dangerous near-miss: it has `<epic_id>/<node_id>` in
    the same order the historical recognizer looks for, and it is in every branch's
    history.  US2 is wrong if this ever matches.
    """
    repo = repo_builder({"spec.md": _spec(stories=["US1"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    _commit(repo, "salvage(016-delta-derivation/us1): completed attempt 1", env=env, allow_empty=True)
    facts = landed_facts(repo, EPIC_ID, default_branch=DEFAULT_BRANCH)
    assert facts == {}


def test_salvage_subject_with_pr_suffix_is_not_a_landing(repo_builder: Callable[..., Path]) -> None:
    """The real PR #28 salvage subject, suffix and all, must not read as a landing.

    The merge commit GitHub wrote for PR #28 carried the exact subject
    `salvage(021-roadmap-operability/us4): completed attempt 1 (#28)`. That 021
    subject is refused by the epic-anchor mismatch alone, so the load-bearing
    guard is the same suffixed shape anchored to the scanned epic:
    `salvage(016-delta-derivation/us1): completed attempt 1 (#28)`. Only a grammar
    refusal keeps that second subject out; if the reader ever learns to recognize
    salvage subjects, this test goes red. This is the standing guard in 010 T007's
    tradition: it passes immediately against the current reader and exists to catch
    the forbidden inverse fix.
    """
    repo = repo_builder({"spec.md": _spec(stories=["US1"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    _commit(
        repo,
        "salvage(021-roadmap-operability/us4): completed attempt 1 (#28)",
        env=env,
        allow_empty=True,
    )
    _commit(
        repo,
        "salvage(016-delta-derivation/us1): completed attempt 1 (#28)",
        env=env,
        allow_empty=True,
    )
    facts = landed_facts(repo, EPIC_ID, default_branch=DEFAULT_BRANCH)
    assert facts == {}


def test_other_salvage_and_operator_subjects_are_not_landings(repo_builder: Callable[..., Path]) -> None:
    """Other subjects that name an epic and story without a landing must not match."""
    repo = repo_builder({"spec.md": _spec(stories=["US1", "US4"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    _commit(repo, "salvage(003-merge-queue/us1): killed attempt 1", env=env, allow_empty=True)
    _commit(repo, "017-peer-channel: US4 — ephemeral consults + two-layer memory split", env=env, allow_empty=True)
    _commit(repo, "016-delta-derivation US1: attempt delivery-path and history-cost tests", env=env, allow_empty=True)
    facts = landed_facts(repo, EPIC_ID, default_branch=DEFAULT_BRANCH)
    assert facts == {}


def test_historical_merge_for_other_epic_is_ignored(repo_builder: Callable[..., Path]) -> None:
    """A git merge sentence for a different epic is ignored for this epic."""
    repo = repo_builder({"spec.md": _spec(stories=["US1"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    _git(repo, "checkout", "-b", "factory/999-other/us1", env=env)
    (repo / "specs" / EPIC_ID / "marker.txt").write_text("branch work", encoding="utf-8")
    _git(repo, "add", "-A", env=env)
    _commit(repo, "factory/999-other/us1: unrelated work", env=env)
    _git(repo, "checkout", DEFAULT_BRANCH, env=env)
    _merge(repo, "factory/999-other/us1", env=env, subject="Merge branch 'factory/999-other/us1' into main")
    facts = landed_facts(repo, EPIC_ID, default_branch=DEFAULT_BRANCH)
    assert facts == {}


# --- T014: US2 positive cases — pre-queue merge grammar -----------------------


def test_historical_merge_yields_historical_landed_fact(repo_builder: Callable[..., Path]) -> None:
    """Git's own merge subject for a node branch is read as a historical landing."""
    repo = repo_builder({"spec.md": _spec(stories=["US1"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    _git(repo, "checkout", "-b", f"factory/{EPIC_ID}/us1", env=env)
    (repo / "specs" / EPIC_ID / "us1.txt").write_text("us1", encoding="utf-8")
    _git(repo, "add", "-A", env=env)
    _commit(repo, f"factory/{EPIC_ID}/us1: implement US1", env=env)
    _git(repo, "checkout", DEFAULT_BRANCH, env=env)
    merge_sha = _merge(
        repo,
        f"factory/{EPIC_ID}/us1",
        env=env,
        subject=f"Merge branch 'factory/{EPIC_ID}/us1' into main",
    )
    facts = landed_facts(repo, EPIC_ID, default_branch=DEFAULT_BRANCH)
    assert facts == {"US1": LandedFact(story_key="US1", commit=merge_sha, kind=LandedKind.HISTORICAL)}


def test_historical_inferred_key_must_be_declared(repo_builder: Callable[..., Path]) -> None:
    """A merge for `us9` is ignored when the spec declares no US9."""
    repo = repo_builder({"spec.md": _spec(stories=["US1"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    _git(repo, "checkout", "-b", f"factory/{EPIC_ID}/us9", env=env)
    (repo / "specs" / EPIC_ID / "us9.txt").write_text("us9", encoding="utf-8")
    _git(repo, "add", "-A", env=env)
    _commit(repo, f"factory/{EPIC_ID}/us9: orphaned work", env=env)
    _git(repo, "checkout", DEFAULT_BRANCH, env=env)
    _merge(
        repo,
        f"factory/{EPIC_ID}/us9",
        env=env,
        subject=f"Merge branch 'factory/{EPIC_ID}/us9' into main",
    )
    facts = landed_facts(repo, EPIC_ID, default_branch=DEFAULT_BRANCH)
    assert facts == {}


# --- T015: US2 provenance kind and rendering ---------------------------------


def test_historical_kind_is_distinct_and_rendered(repo_builder: Callable[..., Path], capsys: pytest.CaptureFixture) -> None:
    """Historical facts carry their own LandedKind, and `landed_command` prints it."""
    from factory.workgraph.cli import landed_command

    repo = repo_builder({"spec.md": _spec(stories=["US1"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    _git(repo, "checkout", "-b", f"factory/{EPIC_ID}/us1", env=env)
    (repo / "specs" / EPIC_ID / "us1.txt").write_text("us1", encoding="utf-8")
    _git(repo, "add", "-A", env=env)
    _commit(repo, f"factory/{EPIC_ID}/us1: implement US1", env=env)
    _git(repo, "checkout", DEFAULT_BRANCH, env=env)
    merge_sha = _merge(
        repo,
        f"factory/{EPIC_ID}/us1",
        env=env,
        subject=f"Merge branch 'factory/{EPIC_ID}/us1' into main",
    )

    facts = landed_facts(repo, EPIC_ID, default_branch=DEFAULT_BRANCH)
    assert facts == {"US1": LandedFact(story_key="US1", commit=merge_sha, kind=LandedKind.HISTORICAL)}
    assert facts["US1"].kind not in {LandedKind.OBSERVED, LandedKind.ATTESTED}

    class Args:
        spec_dir = str(repo / "specs" / EPIC_ID)
        default_branch = DEFAULT_BRANCH

    landed_command(Args())
    captured = capsys.readouterr()
    assert "historical" in captured.out
    assert merge_sha[:12] in captured.out


# --- T016: US2 precedence — newer queue landing beats older historical merge --


def test_queue_landing_beats_historical_merge(repo_builder: Callable[..., Path]) -> None:
    """When both grammars land the same story, the newer queue landing wins.

    The rule is: scan newest-first and keep first-seen.  If the loop order ever
    changes, this test protects the behaviour rather than inheriting it from the
    implementation.
    """
    repo = repo_builder({"spec.md": _spec(stories=["US1"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    # Older historical merge.
    _git(repo, "checkout", "-b", f"factory/{EPIC_ID}/us1", env=env)
    (repo / "specs" / EPIC_ID / "old.txt").write_text("old", encoding="utf-8")
    _git(repo, "add", "-A", env=env)
    _commit(repo, f"factory/{EPIC_ID}/us1: first version", env=env)
    _git(repo, "checkout", DEFAULT_BRANCH, env=env)
    historical_sha = _merge(
        repo,
        f"factory/{EPIC_ID}/us1",
        env=env,
        subject=f"Merge branch 'factory/{EPIC_ID}/us1' into main",
    )
    # Newer queue-style landing for the same story.
    queue_sha = _commit(repo, f"{EPIC_ID}/us1: US1 (#42)", env=env, allow_empty=True)

    facts = landed_facts(repo, EPIC_ID, default_branch=DEFAULT_BRANCH)
    assert facts == {"US1": LandedFact(story_key="US1", commit=queue_sha, kind=LandedKind.OBSERVED)}
    assert facts["US1"].commit != historical_sha


# --- T017: US2 end-to-end through real merge commit ---------------------------


def test_end_to_end_real_merge_commit(repo_builder: Callable[..., Path]) -> None:
    """A real git merge commit is read end-to-end; no string-level-only mirage."""
    repo = repo_builder({"spec.md": _spec(stories=["US1", "US2"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    _git(repo, "checkout", "-b", f"factory/{EPIC_ID}/us2", env=env)
    (repo / "specs" / EPIC_ID / "us2.txt").write_text("us2", encoding="utf-8")
    _git(repo, "add", "-A", env=env)
    _commit(repo, f"factory/{EPIC_ID}/us2: implement US2", env=env)
    _git(repo, "checkout", DEFAULT_BRANCH, env=env)
    merge_sha = _merge(
        repo,
        f"factory/{EPIC_ID}/us2",
        env=env,
        subject=f"Merge branch 'factory/{EPIC_ID}/us2' into main",
    )
    facts = landed_facts(repo, EPIC_ID, default_branch=DEFAULT_BRANCH)
    assert facts == {"US2": LandedFact(story_key="US2", commit=merge_sha, kind=LandedKind.HISTORICAL)}


# --- US6: rescue trailer grammar (T048-T051, FR-015/FR-016) -------------------


def _commit_with_body(
    repo: Path, subject: str, body: str, *, env: dict[str, str]
) -> str:
    """Commit with an explicit subject and body via stdin, returning the sha."""
    message = f"{subject}\n\n{body}" if body else subject
    subprocess.run(
        ["git", "-C", str(repo), "commit", "--quiet", "--allow-empty", "-F", "-"],
        capture_output=True,
        text=True,
        env=env,
        check=True,
        input=message,
    )
    return _git(repo, "rev-parse", "HEAD", env=env).strip()


def test_prose_subject_with_rescue_trailer_yields_rescued_fact(
    repo_builder: Callable[..., Path],
) -> None:
    """US6-S1 / FR-015: a prose subject whose body carries the trailer is a landing.

    The trailer names this epic, node and story; the commit is read as a landing
    for that story with a provenance kind distinct from the queue-observed one.
    """
    repo = repo_builder({"spec.md": _spec(stories=["US1"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    sha = _commit_with_body(
        repo,
        "Rescue the landing by hand",
        f"Hand-opened PR merging the verified work.\n\nRescue: {EPIC_ID}/us1: US1",
        env=env,
    )
    facts = landed_facts(repo, EPIC_ID, default_branch=DEFAULT_BRANCH)
    assert facts == {"US1": LandedFact(story_key="US1", commit=sha, kind=LandedKind.RESCUED)}
    assert facts["US1"].kind not in {LandedKind.OBSERVED, LandedKind.ATTESTED, LandedKind.HISTORICAL}


def test_multiline_bodies_and_delimiters_never_mistaken_for_subjects(
    repo_builder: Callable[..., Path],
) -> None:
    """US6-S2 / FR-016: widening the read is a split change; bodies never become subjects.

    A history of commits with multi-line bodies, blank lines and subjects
    containing every delimiter the reader uses must parse completely, with the
    subject and the trailer each read from the right place. A body line that is
    not a trailer must never be read as one.
    """
    repo = repo_builder({"spec.md": _spec(stories=["US1"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    # A subject containing the tab/separator that the old line-oriented read
    # keyed on, with a body that itself contains a rescue-shaped line that is NOT
    # the trailer the commit carries.
    _commit_with_body(
        repo,
        f"{EPIC_ID}/us1\tUS1\t(#1)",
        "Body line one.\n\nNot the trailer:\nRescue: 999-other/us1: US9\n\nFinal line.",
        env=env,
    )
    # A body with a blank line and a trailer on a later line.
    _commit_with_body(
        repo,
        "Rescue prose two",
        f"Body.\n\n\nRescue: {EPIC_ID}/us1: US1\n\nTail.",
        env=env,
    )
    facts = landed_facts(repo, EPIC_ID, default_branch=DEFAULT_BRANCH)
    # Newest-first: the second commit's subject is prose so it matches nothing;
    # its trailer wins for US1 with kind RESCUED. Neither body line was read as a
    # subject and the trailer-shaped body line in commit 1 was not credited.
    assert facts == {"US1": LandedFact(story_key="US1", commit=_git(repo, "rev-parse", "HEAD", env=env).strip(), kind=LandedKind.RESCUED)}


def test_subject_grammar_wins_over_trailer_on_same_commit(
    repo_builder: Callable[..., Path],
) -> None:
    """US6-S3 / FR-015: a commit matching a subject grammar AND the trailer is
    recorded by the subject grammar — the declared precedence, asserted."""
    repo = repo_builder({"spec.md": _spec(stories=["US1"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    sha = _commit_with_body(
        repo,
        f"{EPIC_ID}/us1: US1 (#1)",
        f"Body.\n\nRescue: {EPIC_ID}/us1: US1",
        env=env,
    )
    facts = landed_facts(repo, EPIC_ID, default_branch=DEFAULT_BRANCH)
    # `_LANDING_RE` is tried first, so the subject wins and the kind is OBSERVED,
    # not RESCUED — the rule is asserted rather than left to scan order (plan R11).
    assert facts == {"US1": LandedFact(story_key="US1", commit=sha, kind=LandedKind.OBSERVED)}


def test_trailer_naming_undeclared_epic_or_story_is_ignored(
    repo_builder: Callable[..., Path],
) -> None:
    """US6-S4 / FR-015: a rescue trailer may not mark an unbuilt story landed.

    A trailer naming an epic the spec does not declare, or a story the spec does
    not declare, is ignored exactly as an unrecognised subject is.
    """
    repo = repo_builder({"spec.md": _spec(stories=["US1"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    # Trailer names a different epic.
    _commit_with_body(repo, "Prose one", "Rescue: 999-other/us1: US1", env=env)
    # Trailer names a story this spec does not declare (US9).
    _commit_with_body(repo, "Prose two", f"Rescue: {EPIC_ID}/us9: US9", env=env)
    # Trailer names a node id that maps to no declared story (node 'us9').
    _commit_with_body(repo, "Prose three", f"Rescue: {EPIC_ID}/us9: US1", env=env)
    facts = landed_facts(repo, EPIC_ID, default_branch=DEFAULT_BRANCH)
    assert facts == {}


def test_cli_prints_rescue_title_and_trailer_for_unlanded_stories(
    repo_builder: Callable[..., Path],
    capsys: pytest.CaptureFixture,
) -> None:
    """US6-S5 / FR-017: `spec landed` prints the exact PR title and trailer for
    every story it found no landing for, and nothing for the landed one."""
    from factory.workgraph.cli import landed_command

    spec = _spec(stories=["US1", "US2", "US3"])
    repo = repo_builder({"spec.md": spec})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    # US1 is rescued; US2 and US3 are unlanded.
    _commit_with_body(
        repo,
        "Rescue the first story",
        f"Body.\n\nRescue: {EPIC_ID}/us1: US1",
        env=env,
    )

    class Args:
        spec_dir = str(repo / "specs" / EPIC_ID)
        default_branch = DEFAULT_BRANCH
        as_json = False

    landed_command(Args())
    out = capsys.readouterr().out
    assert "US1 landed at" in out
    assert "rescued" in out
    # Every unlanded story gets the exact PR title and trailer, ready to paste.
    assert "US2 has no landing yet" in out
    assert f"title:   {EPIC_ID}/us2: US2 - US2" in out
    assert f"Rescue: {EPIC_ID}/us2: US2" in out
    assert "US3 has no landing yet" in out
    assert f"Rescue: {EPIC_ID}/us3: US3" in out
    # Where the trailer goes is half of the recipe: a squash of several commits
    # keeps their messages and drops the PR description.
    assert "commit message" in out


def test_the_printed_title_alone_is_enough_to_be_read_as_a_landing(
    repo_builder: Callable[..., Path],
    capsys: pytest.CaptureFixture,
) -> None:
    """The round trip that failed on a real rescue: several commits, squashed,
    so the body is their messages and the trailer in the PR description is gone."""
    from factory.workgraph.cli import landed_command

    spec = _spec(stories=["Save a link", "Find a link (by tag)"])
    repo = repo_builder({"spec.md": spec})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))

    class Args:
        spec_dir = str(repo / "specs" / EPIC_ID)
        default_branch = DEFAULT_BRANCH
        as_json = True

    landed_command(Args())
    titles = {
        entry["story_key"]: entry["pr_title"]
        for entry in json.loads(capsys.readouterr().out)["unlanded"]
    }
    assert set(titles) == {"US1", "US2"}
    landings = {
        story_key: _commit_with_body(
            repo, f"{title} (#36{number})", "* first commit\n\n* second commit", env=env
        )
        for number, (story_key, title) in enumerate(titles.items())
    }

    assert landed_facts(repo, EPIC_ID, default_branch=DEFAULT_BRANCH) == {
        story_key: LandedFact(story_key=story_key, commit=sha, kind=LandedKind.RESCUED)
        for story_key, sha in landings.items()
    }


# --- a hand-typed title that names the story and then says more ---------------


@pytest.mark.parametrize(
    "suffix",
    [
        # The two shapes this repository's own operators have used, 035 and 027.
        "(operator-landed after a late change) (#172)",
        "(operator-completed, externally built) (#56)",
        "(operator-landed after a late change)",
        # The shape `spec landed` prints.
        "- Save a link (#172)",
        "- Save a link",
        "- Save a link (and find it again) (#172)",
        # The shape is reserved, whatever it says: nothing here reads the words.
        "- criteria fix (#172)",
        "(part 1 of 2) (#172)",
    ],
)
def test_a_title_that_says_more_after_the_story_key_is_a_rescued_landing(
    repo_builder: Callable[..., Path], suffix: str
) -> None:
    repo = repo_builder({"spec.md": _spec(stories=["US1", "US2"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    sha = _commit(repo, f"{EPIC_ID}/us1: US1 {suffix}", env=env, allow_empty=True)
    facts = landed_facts(repo, EPIC_ID, default_branch=DEFAULT_BRANCH)
    assert facts == {"US1": LandedFact(story_key="US1", commit=sha, kind=LandedKind.RESCUED)}


@pytest.mark.parametrize(
    "subject",
    [
        # Words straight after the key: a plan or criteria change, not a landing.
        f"{EPIC_ID}/us1: US1 criteria fix (#9)",
        f"{EPIC_ID}/us1: US1-S3 (#9)",
        # The node and the story disagree.
        f"{EPIC_ID}/us2: US1 (by hand) (#9)",
        # A story this spec does not declare.
        f"{EPIC_ID}/us9: US9 (by hand) (#9)",
        # Another epic.
        "999-other/us1: US1 (by hand) (#9)",
        # The real subjects that only look close.
        f"salvage({EPIC_ID}/us1): completed attempt 1 (#28)",
        f"{EPIC_ID}: US1 (by hand) (#9)",
        f"Revert \"{EPIC_ID}/us1: US1 (by hand) (#9)\" (#10)",
    ],
)
def test_a_subject_that_is_not_a_landing_stays_unattributed(
    repo_builder: Callable[..., Path], subject: str
) -> None:
    """107 FR-015: outside the two reserved shapes, and for anything this spec does
    not declare, a hand-typed subject may not mark an unbuilt story landed."""
    repo = repo_builder({"spec.md": _spec(stories=["US1", "US2"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    _commit(repo, subject, env=env, allow_empty=True)
    assert landed_facts(repo, EPIC_ID, default_branch=DEFAULT_BRANCH) == {}


@pytest.mark.parametrize(
    ("message", "kind"),
    [
        (f"{EPIC_ID}/us1: US1 (#1)", LandedKind.OBSERVED),
        (f"Recovered work\n\nRescue: {EPIC_ID}/us1: US1", LandedKind.RESCUED),
    ],
)
def test_a_later_hand_typed_title_does_not_move_a_landing_already_found(
    repo_builder: Callable[..., Path], message: str, kind: LandedKind
) -> None:
    """It fills a gap and never displaces: a follow-up fix titled like the story
    must not become the commit the story's fingerprint is pinned at."""
    repo = repo_builder({"spec.md": _spec(stories=["US1"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    landing = _commit(repo, message, env=env, allow_empty=True)
    _commit(repo, f"{EPIC_ID}/us1: US1 (follow-up) (#2)", env=env, allow_empty=True)
    facts = landed_facts(repo, EPIC_ID, default_branch=DEFAULT_BRANCH)
    assert facts == {"US1": LandedFact(story_key="US1", commit=landing, kind=kind)}


@pytest.mark.parametrize(
    "message",
    [f"{EPIC_ID}/us1: US1 (#9)", f"Rework it\n\nRescue: {EPIC_ID}/us1: US1"],
    ids=["bare-title", "trailer"],
)
def test_a_reopened_story_lands_again_by_the_bare_title_or_the_trailer(
    repo_builder: Callable[..., Path], message: str
) -> None:
    """The two the documentation names, since a title that says more does not."""
    repo = repo_builder({"spec.md": _spec(stories=["US1"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    _commit(repo, f"{EPIC_ID}/us1: US1 (#1)", env=env, allow_empty=True)
    again = _commit(repo, message, env=env, allow_empty=True)
    assert landed_facts(repo, EPIC_ID, default_branch=DEFAULT_BRANCH)["US1"].commit == again


def test_a_hand_typed_landing_beats_the_attestation_fallback(
    repo_builder: Callable[..., Path],
) -> None:
    repo = repo_builder({"spec.md": _spec(state="landed", stories=["US1", "US2"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    attesting = _git(repo, "rev-parse", "HEAD", env=env).strip()
    sha = _commit(repo, f"{EPIC_ID}/us1: US1 (by hand) (#2)", env=env, allow_empty=True)
    assert landed_facts(repo, EPIC_ID, default_branch=DEFAULT_BRANCH) == {
        "US1": LandedFact(story_key="US1", commit=sha, kind=LandedKind.RESCUED),
        "US2": LandedFact(story_key="US2", commit=attesting, kind=LandedKind.ATTESTED),
    }


# --- T004: attestation fallback per story, not per spec ----------------------


def test_attested_landed_without_attribution_baselines_every_story(repo_builder: Callable[..., Path]) -> None:
    repo = repo_builder({"spec.md": _spec(state="draft", stories=["US1", "US2"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    # First commit is just the draft skeleton, not an attestation.
    _commit(repo, "fixture skeleton", env=env, allow_empty=True)
    # Now introduce the attestation in its own commit.
    (repo / "specs" / "016-delta-derivation" / "spec.md").write_text(
        _spec(state="landed", stories=["US1", "US2"]), encoding="utf-8"
    )
    _git(repo, "add", "-A", env=env)
    sha = _commit(repo, "attest landed", env=env)
    # Add an empty commit so HEAD has a parent; the attesting commit must still
    # be the one that introduced the frontmatter attestation, not HEAD.
    _commit(repo, "operator edit after attestation", env=env, allow_empty=True)
    facts = landed_facts(repo, "016-delta-derivation", default_branch=DEFAULT_BRANCH)
    assert facts == {
        "US1": LandedFact(story_key="US1", commit=sha, kind=LandedKind.ATTESTED),
        "US2": LandedFact(story_key="US2", commit=sha, kind=LandedKind.ATTESTED),
    }


def test_unattested_unattributed_spec_yields_empty_baseline(repo_builder: Callable[..., Path]) -> None:
    repo = repo_builder({"spec.md": _spec(stories=["US1"])})
    facts = landed_facts(repo, "016-delta-derivation", default_branch=DEFAULT_BRANCH)
    assert facts == {}


def _attest_in_followup(repo: Path, env: dict[str, str]) -> str:
    """Write `state: landed` into the spec and commit it, returning the sha."""
    (repo / "specs" / "016-delta-derivation" / "spec.md").write_text(
        _spec(state="landed", stories=["US1", "US2"]), encoding="utf-8"
    )
    _git(repo, "add", "-A", env=env)
    return _commit(repo, "attest landed", env=env)


def test_mixed_attested_and_attributed_resolves_per_story(repo_builder: Callable[..., Path]) -> None:
    repo = repo_builder({"spec.md": _spec(state="draft", stories=["US1", "US2"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    _commit(repo, "fixture skeleton", env=env, allow_empty=True)
    attesting = _attest_in_followup(repo, env)
    attributed = _commit(repo, "016-delta-derivation/us2: US2 (#1)", env=env, allow_empty=True)
    facts = landed_facts(repo, "016-delta-derivation", default_branch=DEFAULT_BRANCH)
    assert facts == {
        "US1": LandedFact(story_key="US1", commit=attesting, kind=LandedKind.ATTESTED),
        "US2": LandedFact(story_key="US2", commit=attributed, kind=LandedKind.OBSERVED),
    }


def test_attribution_beats_attestation_for_a_story(repo_builder: Callable[..., Path]) -> None:
    """The attesting commit is older than the attributed landing: the attributed
    one wins for US2, while a sibling with no attribution still falls back."""
    repo = repo_builder({"spec.md": _spec(state="draft", stories=["US1", "US2"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    _commit(repo, "fixture skeleton", env=env, allow_empty=True)
    attesting = _attest_in_followup(repo, env)
    _commit(repo, "operator edit after attestation", env=env, allow_empty=True)
    attributed = _commit(repo, "016-delta-derivation/us2: US2 (#1)", env=env, allow_empty=True)
    facts = landed_facts(repo, "016-delta-derivation", default_branch=DEFAULT_BRANCH)
    assert facts == {
        "US1": LandedFact(story_key="US1", commit=attesting, kind=LandedKind.ATTESTED),
        "US2": LandedFact(story_key="US2", commit=attributed, kind=LandedKind.OBSERVED),
    }


# --- a shallow clone cannot say where a story landed -------------------------


def _shallow_clone(source: Path, destination: Path, *, env: dict[str, str]) -> Path:
    """A depth-1 clone. The `file://` matters: a plain path ignores `--depth`."""
    _git(source, "clone", "--quiet", "--depth", "1", f"file://{source}", str(destination), env=env)
    return destination


@pytest.mark.parametrize("state", ["ready", "landed"])
def test_a_shallow_clone_refuses_instead_of_naming_the_wrong_landing(
    repo_builder: Callable[..., Path], tmp_path: Path, state: str
) -> None:
    """The boundary commit has no visible parent, so an attested spec used to read
    as attested *there*, and an unattested one as never landed at all."""
    repo = repo_builder({"spec.md": _spec(state=state, stories=["US1"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    landing = _commit(repo, f"{EPIC_ID}/us1: US1 (#1)", env=env, allow_empty=True)
    tip = _commit(repo, "later work", env=env, allow_empty=True)

    complete = tmp_path / "complete"
    _git(repo, "clone", "--quiet", f"file://{repo}", str(complete), env=env)
    assert landed_facts(complete, EPIC_ID, default_branch=DEFAULT_BRANCH) == {
        "US1": LandedFact(story_key="US1", commit=landing, kind=LandedKind.OBSERVED)
    }

    shallow = _shallow_clone(repo, tmp_path / "shallow", env=env)
    assert _git(shallow, "rev-parse", "HEAD", env=env).strip() == tip
    for fetch in (True, False):
        with pytest.raises(IncompleteHistoryError, match="git fetch --unshallow"):
            landed_facts(shallow, EPIC_ID, default_branch=DEFAULT_BRANCH, fetch=fetch)


def test_a_complete_history_costs_one_question_more(
    repo_builder: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The refusal is asked once per read, never once per commit scanned."""
    repo = repo_builder({"spec.md": _spec(state="landed", stories=["US1", "US2"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    for number in range(3):
        _commit(repo, f"later work {number}", env=env, allow_empty=True)
    asked: list[tuple[str, ...]] = []
    real_git = landed_module._git

    def recording(cwd: Path, *args: str, **kwargs: object) -> str:
        asked.append(args)
        return real_git(cwd, *args, **kwargs)

    monkeypatch.setattr(landed_module, "_git", recording)
    assert set(landed_facts(repo, EPIC_ID, default_branch=DEFAULT_BRANCH)) == {"US1", "US2"}
    assert asked.count(("rev-parse", "--is-shallow-repository")) == 1


# --- T005: fingerprints --------------------------------------------------------


def test_fingerprint_at_revision_matches_that_revision(repo_builder: Callable[..., Path]) -> None:
    spec = _spec(
        stories=["US1"],
        work_graph="US1:\n  depends_on: []\n  implements: []\n",
    )
    repo = repo_builder({"spec.md": spec})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    first = _commit(repo, "016-delta-derivation/us1: US1 (#1)", env=env, allow_empty=True)

    # Edit the working tree without committing.
    spec_path = repo / "specs" / "016-delta-derivation" / "spec.md"
    spec_path.write_text(spec + "\n<!-- working-tree edit -->\n", encoding="utf-8")

    fp = fingerprint(repo, first, "016-delta-derivation", "US1")
    assert fp.revision == first
    # The pinned fingerprint must not see the working-tree edit.
    assert "working-tree edit" not in str(fp)


def test_fingerprint_changes_with_scenario_edit(repo_builder: Callable[..., Path]) -> None:
    base = _spec(stories=["US1"], work_graph="US1:\n  depends_on: []\n  implements: []\n")
    repo = repo_builder({"spec.md": base})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    first = _commit(repo, "016-delta-derivation/us1: US1 (#1)", env=env, allow_empty=True)
    changed = base.replace("**Then** it works", "**Then** it works differently")
    (repo / "specs" / "016-delta-derivation" / "spec.md").write_text(changed, encoding="utf-8")
    _git(repo, "add", "-A", env=env)
    second = _commit(repo, "016-delta-derivation/us1: US1 (#2)", env=env)

    fp1 = fingerprint(repo, first, "016-delta-derivation", "US1")
    fp2 = fingerprint(repo, second, "016-delta-derivation", "US1")
    assert fp1.digest != fp2.digest


def test_fingerprint_changes_with_fr_body_edit(repo_builder: Callable[..., Path]) -> None:
    # _spec already declares FR-001 once; edit that existing body.
    base = _spec(stories=["US1"], work_graph="US1:\n  depends_on: []\n  implements: [FR-001]\n")
    repo = repo_builder({"spec.md": base})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    first = _commit(repo, "016-delta-derivation/us1: US1 (#1)", env=env, allow_empty=True)
    changed = base.replace("MUST do one thing", "MUST do another thing")
    (repo / "specs" / "016-delta-derivation" / "spec.md").write_text(changed, encoding="utf-8")
    _git(repo, "add", "-A", env=env)
    second = _commit(repo, "016-delta-derivation/us1: US1 (#2)", env=env)

    fp1 = fingerprint(repo, first, "016-delta-derivation", "US1")
    fp2 = fingerprint(repo, second, "016-delta-derivation", "US1")
    assert fp1.digest != fp2.digest


def test_fingerprint_changes_with_declaration_edit(repo_builder: Callable[..., Path]) -> None:
    base = _spec(stories=["US1", "US2"], work_graph="US1:\n  depends_on: []\n  implements: []\n")
    repo = repo_builder({"spec.md": base})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    first = _commit(repo, "016-delta-derivation/us1: US1 (#1)", env=env, allow_empty=True)
    changed = base.replace(
        "US1:\n  depends_on: []\n  implements: []\n",
        "US1:\n  depends_on: [US2]\n  implements: []\n",
    )
    (repo / "specs" / "016-delta-derivation" / "spec.md").write_text(changed, encoding="utf-8")
    _git(repo, "add", "-A", env=env)
    second = _commit(repo, "016-delta-derivation/us1: US1 (#2)", env=env)

    fp1 = fingerprint(repo, first, "016-delta-derivation", "US1")
    fp2 = fingerprint(repo, second, "016-delta-derivation", "US1")
    assert fp1.digest != fp2.digest


def test_fingerprint_unchanged_by_whitespace_reflow(repo_builder: Callable[..., Path]) -> None:
    base = _spec(stories=["US1"], work_graph="US1:\n  depends_on: []\n  implements: []\n")
    repo = repo_builder({"spec.md": base})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    first = _commit(repo, "016-delta-derivation/us1: US1 (#1)", env=env, allow_empty=True)
    # Extra spaces inside scenario and FR text are collapsed by _normalize.
    reflowed = base.replace("a thing", "a   thing")
    reflowed = reflowed.replace("one thing", "one   thing")
    (repo / "specs" / "016-delta-derivation" / "spec.md").write_text(reflowed, encoding="utf-8")
    _git(repo, "add", "-A", env=env)
    second = _commit(repo, "016-delta-derivation/us1: US1 (#2)", env=env)

    fp1 = fingerprint(repo, first, "016-delta-derivation", "US1")
    fp2 = fingerprint(repo, second, "016-delta-derivation", "US1")
    assert fp1.digest == fp2.digest


def test_fingerprint_missing_file_returns_no_baseline_sentinel(
    repo_builder: Callable[..., Path],
) -> None:
    """US1-S1 / FR-001: a spec file removed after landing yields a no-baseline
    sentinel, not a raised error."""
    repo = repo_builder({"spec.md": _spec(stories=["US1"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    sha = _commit(repo, "016-delta-derivation/us1: US1 (#1)", env=env, allow_empty=True)
    # Remove the whole spec directory in a new commit to create a missing path.
    shutil.rmtree(repo / "specs" / "016-delta-derivation")
    _git(repo, "add", "-A", env=env)
    missing = _commit(repo, "remove spec dir", env=env)
    fp = fingerprint(repo, missing, "016-delta-derivation", "US1")
    assert isinstance(fp, Fingerprint)
    assert fp.revision == missing
    assert fp.digest is None


def test_fingerprint_absence_does_not_depend_on_gits_wording(
    repo_builder: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """D-098: whether the spec exists at a revision is asked of git's object
    database, never read out of the sentence a failed `git show` prints."""
    repo = repo_builder({"spec.md": _spec(stories=["US1"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    shutil.rmtree(repo / "specs" / "016-delta-derivation")
    _git(repo, "add", "-A", env=env)
    missing = _commit(repo, "remove spec dir", env=env)

    real_git = landed_module._git

    def reworded(cwd: Path, *args: str, **kwargs: object) -> str:
        try:
            return real_git(cwd, *args, **kwargs)
        except WorktreeError as exc:
            raise WorktreeError("git said it some other way", stderr="reworded") from exc

    monkeypatch.setattr(landed_module, "_git", reworded)

    assert fingerprint(repo, missing, "016-delta-derivation", "US1").digest is None


def test_fingerprint_at_an_unknown_revision_is_an_error_not_an_absence(
    repo_builder: Callable[..., Path],
) -> None:
    """The control: an unreachable commit is not a spec that does not exist there."""
    repo = repo_builder({"spec.md": _spec(stories=["US1"])})
    with pytest.raises(WorktreeError):
        fingerprint(repo, "0" * 40, "016-delta-derivation", "US1")


def test_a_show_that_fails_on_a_present_spec_is_an_error_not_an_absence(
    repo_builder: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The other control: the file is there and git still could not read it."""
    repo = repo_builder({"spec.md": _spec(stories=["US1"])})
    env = _git_env(Path(os.environ.get("HOME", "/tmp")))
    head = _git(repo, "rev-parse", "HEAD", env=env).strip()
    real_git = landed_module._git

    def broken_show(cwd: Path, *args: str, **kwargs: object) -> str:
        if args[0] == "show":
            raise WorktreeError("the read failed")
        return real_git(cwd, *args, **kwargs)

    monkeypatch.setattr(landed_module, "_git", broken_show)

    with pytest.raises(WorktreeError, match="the read failed"):
        fingerprint(repo, head, "016-delta-derivation", "US1")
