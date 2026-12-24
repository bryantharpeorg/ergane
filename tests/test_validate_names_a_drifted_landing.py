"""`spec validate` says when an edit reopens a story that has already landed.

A story's fingerprint covers its scenarios, the bodies of the requirements it
implements and its work-graph declaration. Editing any of them reopens the story
at the next dispatch, on a base that already contains its work, where no diff can
satisfy it. That was said only in `spec derive --delta`'s output, after the edit
was made, and nowhere at all when the roadmap did the deriving.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from factory.spec import validate_spec
from factory.spec.report import SpecValidation
from factory.workgraph.delta import derive_delta, fingerprint_for
from factory.workgraph.landed import fingerprint, landed_facts

EPIC = "001-demo"
BRANCH = "main"
LAYER = "landed_drift"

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
- **FR-003**: The system MUST name links.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-003]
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


class Repository:
    """One repository holding one spec whose US1 has landed."""

    def __init__(self, root: Path, spec: str = SPEC) -> None:
        self.root = root
        self.spec_dir = root / "specs" / EPIC
        self.spec_dir.mkdir(parents=True)
        git(root, "init", "--quiet", "-b", BRANCH)
        self.write(spec)
        git(root, "add", "-A")
        git(root, "commit", "--quiet", "-m", "Add the demo spec")
        git(root, "commit", "--quiet", "--allow-empty", "-m", f"{EPIC}/us1: US1 (#1)")
        self.landing = git(root, "rev-parse", "HEAD")

    def write(self, text: str) -> None:
        (self.spec_dir / "spec.md").write_text(text, encoding="utf-8")

    def validate(self) -> SpecValidation:
        return validate_spec(
            self.spec_dir, target_repo=str(self.root), specs_root=str(self.root / "specs")
        )


@pytest.fixture
def repo(tmp_path: Path) -> Repository:
    return Repository(tmp_path / "repo")


def _drift(report: SpecValidation) -> list[str]:
    """The layer's advisories. It has no other finding to give: see the verdict."""
    messages = [f.message for f in report.findings if f.layer == LAYER]
    assert messages == [f.message for f in report.advisories if f.layer == LAYER]
    return messages


def _not_checked(report: SpecValidation) -> list[str]:
    return [entry["reason"] for entry in report.skipped if entry["layer"] == LAYER]


def _move_fr_003(spec: str) -> str:
    return spec.replace("[FR-001, FR-003]", "[FR-001]").replace("[FR-002]", "[FR-002, FR-003]")


MOVE_FR_003 = _move_fr_003(SPEC)


def test_moving_a_requirement_off_a_landed_story_is_named(repo: Repository) -> None:
    repo.write(MOVE_FR_003)

    report = repo.validate()

    [message] = _drift(report)
    assert message.startswith("US1 landed at ")
    assert repo.landing[:12] in message
    assert "work-graph declaration" in message
    assert "scenarios" not in message
    assert "new story number" in message
    assert "restore the landed text" in message
    assert LAYER in report.checked


def test_a_spec_that_declares_no_state_is_a_draft_and_is_checked_too(tmp_path: Path) -> None:
    no_state = SPEC.removeprefix("---\nstate: ready\n---\n")
    repo = Repository(tmp_path / "repo", no_state)
    repo.write(_move_fr_003(no_state))

    report = repo.validate()

    [message] = _drift(report)
    assert message.startswith("US1 landed at ")
    assert LAYER in report.checked


US1_DECLARATION = "US1:\n  depends_on: []\n  implements: [FR-001, FR-003]\n"


def test_a_landed_story_taken_out_of_the_spec_is_named(repo: Repository) -> None:
    """Not a reopening: the graph compiles, and a delta of it is refused outright."""
    before, _, rest = SPEC.partition("### User Story 1")
    repo.write((before + rest[rest.index("### User Story 2"):]).replace(US1_DECLARATION, ""))

    [message] = _drift(repo.validate())

    assert "no longer declares it" in message
    assert "reopens" not in message


@pytest.mark.parametrize(
    "text",
    [
        SPEC,
        SPEC.replace("US1:\n", "US1:\n  persona: another\n"),
        SPEC.replace("**Then** it is found", "**Then** it is found quickly"),
    ],
    ids=["unedited", "persona-only", "an-unlanded-story"],
)
def test_an_edit_that_reopens_nothing_is_not_named(repo: Repository, text: str) -> None:
    repo.write(text)

    report = repo.validate()

    assert _drift(report) == []
    assert _not_checked(report) == []
    assert LAYER in report.checked


def test_a_spec_nothing_has_landed_for_does_not_claim_the_check(tmp_path: Path) -> None:
    """A draft is usually validated before anyone has pushed it anywhere."""
    repo = Repository(tmp_path / "repo")
    draft = repo.root / "specs" / "002-draft"
    draft.mkdir()
    (draft / "spec.md").write_text(SPEC, encoding="utf-8")

    report = validate_spec(
        draft, target_repo=str(repo.root), specs_root=str(repo.root / "specs")
    )

    assert _drift(report) == []
    assert _not_checked(report) == []
    assert LAYER not in report.checked


def test_a_landing_history_that_cannot_be_read_is_not_a_clean_bill(tmp_path: Path) -> None:
    root = tmp_path / "not-a-repository"
    spec_dir = root / "specs" / EPIC
    spec_dir.mkdir(parents=True)
    (spec_dir / "spec.md").write_text(MOVE_FR_003, encoding="utf-8")

    report = validate_spec(
        spec_dir, target_repo=str(root), specs_root=str(root / "specs")
    )

    assert _drift(report) == []
    assert len(_not_checked(report)) == 1
    assert LAYER not in report.checked


#: Texts the deriver refuses. In all but the first US1 is still declared, or
#: still meant to be, and in the last five its declaration is what is malformed.
DOES_NOT_COMPILE = {
    "requirement-declared-twice": SPEC.replace("- **FR-002**: The", "- **FR-001**: The"),
    "bracket-left-open": SPEC.replace("[FR-002]", "[FR-002"),
    "two-blocks": SPEC + "\n```yaml\nUS3: {}\n```\n",
    "empty-declaration": SPEC.replace(US1_DECLARATION, "US1:\n"),
    "scalar-declaration": SPEC.replace(US1_DECLARATION, "US1: nope\n"),
    "list-declaration": SPEC.replace(US1_DECLARATION, "US1: [a]\n"),
    "empty-implements": SPEC.replace("implements: [FR-001, FR-003]", "implements:"),
    "scalar-implements": SPEC.replace("implements: [FR-001, FR-003]", "implements: 4"),
}


@pytest.mark.parametrize("text", DOES_NOT_COMPILE.values(), ids=DOES_NOT_COMPILE)
def test_a_spec_that_does_not_compile_keeps_its_refusal_and_gets_no_advisory(
    repo: Repository, text: str
) -> None:
    """The deriver's refusal is what the author needs. This layer must neither lose
    it nor say, beside it, that a story with a typo was taken out of the spec."""
    repo.write(text)

    report = repo.validate()

    assert [f.layer for f in report.refusals].count("workgraph") == 1
    assert _drift(report) == []
    assert len(_not_checked(report)) == 1
    assert LAYER not in report.checked


@pytest.mark.parametrize("landed", DOES_NOT_COMPILE.values(), ids=DOES_NOT_COMPILE)
def test_a_landed_text_that_does_not_compile_does_not_stop_the_report(
    repo: Repository, landed: str
) -> None:
    """A landing commit's text has been through no check this layer can rely on.
    Compared or not checked are both answers; losing the others' findings is not."""
    repo.write(landed)
    git(repo.root, "add", "-A")
    git(repo.root, "commit", "--quiet", "-m", f"{EPIC}/us1: US1 (#2)")
    repo.write(SPEC)

    report = repo.validate()

    assert "workgraph" not in [f.layer for f in report.refusals]
    assert (LAYER in report.checked) != bool(_not_checked(report))


def test_a_branch_text_that_yaml_cannot_read_does_not_stop_the_report(
    repo: Repository,
) -> None:
    """A date no calendar has is a `ValueError` to YAML, and not a `YAMLError`."""
    repo.write(SPEC.replace("state: ready\n", "state: ready\nsince: 2026-99-99\n"))
    git(repo.root, "commit", "--quiet", "-am", "Date the demo spec")
    repo.write(SPEC)

    assert len(_not_checked(repo.validate())) == 1


def test_a_spec_kept_outside_a_specs_folder_is_not_claimed(
    repo: Repository, tmp_path: Path
) -> None:
    """The landing reader looks for `specs/<name>/spec.md` in the target; a spec
    kept under another name could only be compared with a different document."""
    elsewhere = tmp_path / "planning" / EPIC
    elsewhere.mkdir(parents=True)
    (elsewhere / "spec.md").write_text(MOVE_FR_003, encoding="utf-8")

    report = validate_spec(
        elsewhere, target_repo=str(repo.root), specs_root=str(elsewhere.parent)
    )

    assert _drift(report) == []
    [reason] = _not_checked(report)
    assert "planning/" in reason
    assert LAYER not in report.checked


def test_a_checkout_is_compared_with_the_clone_it_names(
    repo: Repository, tmp_path: Path
) -> None:
    """The spec is edited in one checkout and built in another."""
    checkout = tmp_path / "checkout" / "specs" / EPIC
    checkout.mkdir(parents=True)
    (checkout / "spec.md").write_text(MOVE_FR_003, encoding="utf-8")

    report = validate_spec(
        checkout, target_repo=str(repo.root), specs_root=str(checkout.parent)
    )

    [message] = _drift(report)
    assert repo.landing[:12] in message


def test_a_reopened_story_says_which_part_of_it_changed(repo: Repository) -> None:
    """`derive --delta` printed two digests: a fingerprint read from git carried
    no components, so the sentence that names the part could never be reached."""
    fact = landed_facts(repo.root, EPIC, default_branch=BRANCH, fetch=False)["US1"]
    pinned = fingerprint(repo.root, fact.commit, EPIC, "US1")
    text = SPEC.replace("US1:\n  depends_on: []\n", "US1:\n  depends_on: []\n  timeout: 60\n")

    result = derive_delta(
        text, baseline={"US1": {"commit": fact.commit, "fingerprint": pinned}},
        epic_id=EPIC, feature=EPIC, specs_root="specs", target_repo=str(repo.root),
    )

    assert result.provenance["us1"]["what_changed"] == "changed: declaration"


def test_a_story_reads_the_same_from_git_as_from_text(repo: Repository) -> None:
    pinned = fingerprint(repo.root, repo.landing, EPIC, "US1")

    assert pinned.digest == fingerprint_for(SPEC, "US1").digest
    assert pinned.components == fingerprint_for(SPEC, "US1").components
