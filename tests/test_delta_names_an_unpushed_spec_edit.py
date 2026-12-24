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
