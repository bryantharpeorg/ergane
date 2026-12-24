"""The delta reads one spec text and the landing branch holds another.

A delta graph is derived from a spec text somebody handed over and a baseline
read from the landing branch. Both derivation surfaces, `ergane spec derive
--delta` and the roadmap's `derive_spec`, can be handed a text the branch does
not hold: the clone is behind, or the spec was committed here and never pushed.

Every repository here is real: a bare origin, the operator's clone of it, and a
second clone that lands work, so "behind" and "unpushed" are states of git and
not of a fake.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from temporalio.exceptions import ApplicationError

from factory.activities import roadmap_activities
from factory.activities.roadmap_activities import DeriveInput, derive_spec
from factory.workgraph.landed import SpecNotOnLandingBranch, landed_facts

EPIC = "001-demo"
BRANCH = "main"

SPEC = """---
state: ready
---
# Demo

### User Story 1 - Save a link (Priority: P1)

As the operator, I want this.

**Acceptance Scenarios**:

1. **Given** a link, **When** I save it, **Then** it is kept.

### User Story 2 - Find a link (Priority: P2)

As the operator, I want this.

**Acceptance Scenarios**:

1. **Given** a saved link, **When** I look, **Then** it is found.

## Requirements *(mandatory)*

- **FR-001**: The system MUST keep links.
- **FR-002**: The system MUST find links.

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


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(cwd), "-c", "user.name=Fixture",
         "-c", "user.email=fixture@ergane.invalid", *args],
        check=True, capture_output=True, text=True,
    ).stdout.strip()


class Repositories:
    """A bare origin, the clone a derivation reads, and a clone that lands work."""

    def __init__(self, root: Path) -> None:
        self.origin = root / "origin.git"
        subprocess.run(
            ["git", "init", "--quiet", "--bare", "-b", BRANCH, str(self.origin)], check=True
        )
        self.lander = root / "lander"
        self._clone(self.lander)
        git(self.lander, "commit", "--quiet", "--allow-empty", "-m", "first commit")
        git(self.lander, "push", "--quiet", "origin", f"HEAD:{BRANCH}")
        self.clone = root / "clone"
        self._clone(self.clone)
        self.spec_path = self.clone / "specs" / EPIC / "spec.md"

    def _clone(self, destination: Path) -> None:
        subprocess.run(
            ["git", "clone", "--quiet", str(self.origin), str(destination)],
            check=True, capture_output=True,
        )
        git(destination, "checkout", "--quiet", "-B", BRANCH)

    def write(self, checkout: Path, text: str) -> None:
        path = checkout / "specs" / EPIC / "spec.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def commit(self, checkout: Path, message: str, *, push: bool) -> str:
        git(checkout, "add", "-A")
        git(checkout, "commit", "--quiet", "--allow-empty", "-m", message)
        if push:
            git(checkout, "push", "--quiet", "origin", f"HEAD:{BRANCH}")
        return git(checkout, "rev-parse", "HEAD")

    def request(self, text: str) -> DeriveInput:
        return DeriveInput(
            spec_text=text, epic_id=EPIC, feature=EPIC,
            specs_root=str(self.clone / "specs"), target_repo=str(self.clone),
        )


@pytest.fixture
def repos(tmp_path: Path) -> Repositories:
    return Repositories(tmp_path)


@pytest.fixture
def waits(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Every wait the roadmap's derivation asked for, none of them real."""
    asked: list[float] = []
    monkeypatch.setattr(roadmap_activities, "_landing_lag_wait", asked.append)
    return asked


# --- the spec is not on the landing branch at all ----------------------------


async def test_the_roadmap_waits_out_a_landing_branch_that_is_seconds_behind(
    repos: Repositories, waits: list[float], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The spec is on this disk because it just landed; the branch read a moment
    later still answers with the commit before it. Reading again is the remedy."""
    repos.write(repos.clone, SPEC)
    repos.write(repos.lander, SPEC)

    def arrives(delay: float) -> None:
        waits.append(delay)
        if len(waits) == 2:
            repos.commit(repos.lander, "the spec lands", push=True)

    monkeypatch.setattr(roadmap_activities, "_landing_lag_wait", arrives)

    graph = await derive_spec(repos.request(SPEC))

    assert [node.id for node in graph.nodes] == ["us1", "us2"]
    assert waits == [1, 2]


async def test_a_spec_that_never_reaches_the_branch_is_refused_once_and_in_words(
    repos: Repositories, waits: list[float]
) -> None:
    """Non-retryable, so the park shows this sentence and the retry policy does not
    spend the same wait three times over."""
    repos.write(repos.clone, SPEC)
    repos.commit(repos.clone, "a spec nobody pushed", push=False)

    with pytest.raises(ApplicationError) as refused:
        await derive_spec(repos.request(SPEC))

    message = refused.value.message
    head = git(repos.lander, "rev-parse", "HEAD")
    assert f"spec {EPIC} is not on {BRANCH} at {head[:12]}" in message
    assert "never pushed" in message
    assert "git show" not in message
    assert "Work Graph" not in message
    assert refused.value.non_retryable
    assert waits == [1, 2, 4, 8]


@pytest.mark.parametrize("fetch", [True, False])
def test_every_other_reader_is_told_at_once(
    repos: Repositories, waits: list[float], monkeypatch: pytest.MonkeyPatch, fetch: bool
) -> None:
    """Drift runs this once per landed spec per pass, and an operator is at a
    prompt: neither should sit out a wait for a spec that was never pushed."""
    slept: list[float] = []
    monkeypatch.setattr("time.sleep", slept.append)
    repos.write(repos.clone, SPEC)

    with pytest.raises(SpecNotOnLandingBranch, match=f"spec {EPIC} is not on {BRANCH} at "):
        landed_facts(repos.clone, EPIC, default_branch=BRANCH, fetch=fetch)

    # `subprocess` sleeps in hundredths while it polls git; only a real wait is one.
    assert [delay for delay in slept if delay >= 1] == []
    assert waits == []


# --- the branch holds the spec, and not this text of it ----------------------

EDIT_US1 = SPEC.replace("**Then** it is kept", "**Then** it is kept for good")
EDIT_US2 = SPEC.replace("**Then** it is found", "**Then** it is found at once")


def _us1_has_landed(repos: Repositories) -> str:
    """The spec, then US1's landing, both on the branch and both in the clone."""
    repos.write(repos.lander, SPEC)
    repos.commit(repos.lander, "Add the demo spec", push=True)
    landing = repos.commit(repos.lander, f"{EPIC}/us1: US1 (#1)", push=True)
    git(repos.clone, "pull", "--quiet", "origin", BRANCH)
    return landing


def _derive(repos: Repositories, output: Path) -> int:
    from factory.cli.main import main

    return main([
        "spec", "derive", str(repos.spec_path.parent), "--delta",
        "--target-repo", str(repos.clone), "-o", str(output),
    ])


@pytest.fixture
def artifact(tmp_path: Path) -> Path:
    return tmp_path / "remainder.json"


@pytest.mark.parametrize("committed", [True, False], ids=["committed", "on-disk"])
def test_an_unpushed_edit_to_a_landed_story_is_refused(
    repos: Repositories, artifact: Path, capsys: pytest.CaptureFixture[str], committed: bool
) -> None:
    landing = _us1_has_landed(repos)
    repos.write(repos.clone, EDIT_US1)
    if committed:
        repos.commit(repos.clone, "Amend the demo spec", push=False)

    code = _derive(repos, artifact)

    said = capsys.readouterr()
    assert code != 0
    assert not artifact.exists()
    assert "reopened" not in said.out
    assert f"US1 (landed at {landing[:12]})" in said.err
    assert "US2" not in said.err
    assert f"land it on {BRANCH}" in said.err
    assert f"behind {BRANCH}" in said.err
    assert "builds each story named here again" in said.err
    assert "restore the landed text and write a new story" in said.err


def test_a_checkout_behind_the_branch_is_refused_the_same_way(
    repos: Repositories, artifact: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The digests are the same three as an unpushed edit's, so the sentence has
    to serve both: here nobody edited anything."""
    repos.write(repos.lander, SPEC)
    repos.commit(repos.lander, "Add the demo spec", push=True)
    git(repos.clone, "pull", "--quiet", "origin", BRANCH)
    repos.write(repos.lander, EDIT_US1)
    repos.commit(repos.lander, "Amend the demo spec", push=True)
    landing = repos.commit(repos.lander, f"{EPIC}/us1: US1 (#1)", push=True)

    code = _derive(repos, artifact)

    assert code != 0
    assert not artifact.exists()
    assert f"US1 (landed at {landing[:12]})" in capsys.readouterr().err


def test_an_edit_the_branch_holds_reopens_the_story_as_before(
    repos: Repositories, artifact: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _us1_has_landed(repos)
    repos.write(repos.clone, EDIT_US1)
    repos.commit(repos.clone, "Amend the demo spec", push=True)

    code = _derive(repos, artifact)

    assert code == 0
    assert artifact.exists()
    assert "us1 reopened: changed: scenarios" in capsys.readouterr().out


def test_a_second_edit_over_a_pushed_amendment_is_refused(
    repos: Repositories, artifact: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The branch no longer holds the landed text, and it does not hold this one."""
    landing = _us1_has_landed(repos)
    repos.write(repos.clone, EDIT_US1)
    repos.commit(repos.clone, "Amend the demo spec", push=True)
    repos.write(repos.clone, SPEC.replace("**Then** it is kept", "**Then** it is kept twice"))

    code = _derive(repos, artifact)

    assert code != 0
    assert not artifact.exists()
    assert f"US1 (landed at {landing[:12]})" in capsys.readouterr().err


def test_an_unpushed_edit_to_an_unlanded_story_is_not_refused(
    repos: Repositories, artifact: Path
) -> None:
    """Nothing landed is at stake. Whether the text may be built from is the
    dispatch's question, and it asks it."""
    _us1_has_landed(repos)
    repos.write(repos.clone, EDIT_US2)

    assert _derive(repos, artifact) == 0
    assert artifact.exists()


@pytest.mark.parametrize("carried", [EDIT_US1, ""], ids=["sent", "read-from-disk"])
async def test_the_roadmap_parks_an_unpushed_edit_to_a_landed_story(
    repos: Repositories, waits: list[float], carried: str
) -> None:
    """The roadmap names the spec; a run started before that still sends its text."""
    landing = _us1_has_landed(repos)
    if not carried:
        repos.write(repos.clone, EDIT_US1)

    with pytest.raises(ApplicationError) as refused:
        await derive_spec(repos.request(carried))

    assert f"US1 (landed at {landing[:12]})" in refused.value.message
    assert BRANCH in refused.value.message
    assert refused.value.non_retryable
    assert waits == [1, 2, 4, 8]


async def test_the_roadmap_waits_out_an_amendment_that_landed_seconds_ago(
    repos: Repositories, waits: list[float], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The refusal must not turn a branch read too early into a parked spec."""
    _us1_has_landed(repos)
    repos.write(repos.lander, EDIT_US1)

    def arrives(delay: float) -> None:
        waits.append(delay)
        repos.commit(repos.lander, "Amend the demo spec", push=True)

    monkeypatch.setattr(roadmap_activities, "_landing_lag_wait", arrives)

    graph = await derive_spec(repos.request(EDIT_US1))

    assert [node.id for node in graph.nodes] == ["us1", "us2"]
    assert waits == [1]


# --- a text that does not compile --------------------------------------------

#: US1 is the landed story, and in all but the first its declaration is malformed.
DOES_NOT_COMPILE = {
    "requirement-declared-twice": (
        SPEC.replace("- **FR-002**: The", "- **FR-001**: The"), "FR-001: [spec]"
    ),
    "scalar-declaration": (
        SPEC.replace("US1:\n  depends_on: []\n  implements: [FR-001]\n", "US1: nope\n"),
        "US1: [mapping]",
    ),
    "empty-implements": (
        SPEC.replace("implements: [FR-001]", "implements:"), "US1: [implements]"
    ),
    "scalar-implements": (
        SPEC.replace("implements: [FR-001]", "implements: 4"), "US1: [implements]"
    ),
}


@pytest.mark.parametrize("pushed", [True, False], ids=["pushed", "unpushed"])
@pytest.mark.parametrize(
    ("text", "refusal"), DOES_NOT_COMPILE.values(), ids=DOES_NOT_COMPILE
)
async def test_a_text_that_does_not_compile_is_the_derivers_to_refuse(
    repos: Repositories, artifact: Path, waits: list[float],
    capsys: pytest.CaptureFixture[str], text: str, refusal: str, pushed: bool,
) -> None:
    """Comparing it with the branch first gave the operator Python's own words for
    the typo, and gave the roadmap an error it retried. No wait can mend it either."""
    _us1_has_landed(repos)
    repos.write(repos.clone, text)
    if pushed:
        repos.commit(repos.clone, "Break the demo spec", push=True)

    code = _derive(repos, artifact)
    said = capsys.readouterr().err
    with pytest.raises(ApplicationError) as refused:
        await derive_spec(repos.request(text))

    assert code != 0
    assert not artifact.exists()
    assert str(repos.spec_path) in said
    assert refusal in said
    assert refusal in refused.value.message
    assert refused.value.type == "DerivationError"
    assert refused.value.non_retryable
    assert waits == []


@pytest.mark.parametrize(
    "broken", [text for text, _refusal in DOES_NOT_COMPILE.values()], ids=DOES_NOT_COMPILE
)
async def test_a_mended_text_over_a_broken_branch_is_refused_in_words(
    repos: Repositories, artifact: Path, waits: list[float],
    capsys: pytest.CaptureFixture[str], broken: str,
) -> None:
    """The branch's text is read here too, and nothing has compiled that one."""
    landing = _us1_has_landed(repos)
    repos.write(repos.clone, broken)
    repos.commit(repos.clone, "Break the demo spec", push=True)
    repos.write(repos.clone, EDIT_US1)

    code = _derive(repos, artifact)
    said = capsys.readouterr().err
    with pytest.raises(ApplicationError) as refused:
        await derive_spec(repos.request(EDIT_US1))

    assert code != 0
    assert not artifact.exists()
    for sentence in (said, refused.value.message):
        assert f"US1 (landed at {landing[:12]})" in sentence
        assert f"land it on {BRANCH}" in sentence
    assert refused.value.non_retryable
