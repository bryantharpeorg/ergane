"""A spec's `**Status**:` line may not contradict its frontmatter state.

The roadmap reads `state:` in the frontmatter and nothing else, but a person reads
the page from the top and meets `**Status**: Draft` first. Seven landed specs said
Draft or Ready there. `ergane spec validate` now says so, as advice: the line
decides nothing, so it never blocks a spec.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from factory.spec import validate_spec
from factory.spec.layers import _check_status_line
from tests.page_holds_true import REPO_ROOT

_FIXTURES = REPO_ROOT / "tests" / "fixtures" / "spec_validate"
_SPEC = "001-clean-trio"


def _validate(tmp_path: Path, state: str | None, status: str):
    """The clean fixture trio with one status line added under its title."""
    root = tmp_path / "specs"
    shutil.copytree(_FIXTURES / "clean-specs" / _SPEC, root / _SPEC)
    spec = root / _SPEC / "spec.md"
    text = spec.read_text(encoding="utf-8")
    text = text.replace(
        "---\nstate: draft\n---\n", f"---\nstate: {state}\n---\n" if state else "", 1
    )
    title = "# Feature Specification: A clean synthetic trio for spec validate goldens\n"
    assert title in text
    spec.write_text(text.replace(title, f"{title}\n{status}\n"), encoding="utf-8")
    return validate_spec(
        root / _SPEC, target_repo=str(_FIXTURES / "target-repo"), specs_root=str(root)
    )


@pytest.mark.parametrize(
    "state,status",
    [
        ("ready", "**Status**: Draft"),
        ("landed", "**Status**: Ready for dev (2026-08-07). This is the widening"),
        ("landed", "**Status**: **draft** (split 2026-08-13)"),
    ],
)
def test_a_contradicting_status_line_is_one_advisory_and_still_passes(
    tmp_path: Path, state: str, status: str
) -> None:
    report = _validate(tmp_path, state, status)
    assert report.verdict == "pass"
    assert [finding.layer for finding in report.advisories] == ["frontmatter"]
    message = report.advisories[0].message
    assert f"state: {state}" in message
    assert status.split(":")[0] in message


@pytest.mark.parametrize(
    "state,status",
    [
        ("ready", "**Status**: Ready for dev"),
        ("landed", "**Status**: Drafted the night the ledger filled up"),
        ("landed", "No status line at all."),
        ("landed", "```text\n**Status**: Draft\n```"),
        (None, "**Status**: Ready"),
    ],
    ids=["agrees", "narrative", "absent", "quoted-in-a-fence", "no-declared-state"],
)
def test_a_status_line_that_contradicts_nothing_is_silent(
    tmp_path: Path, state: str | None, status: str
) -> None:
    report = _validate(tmp_path, state, status)
    assert report.verdict == "pass"
    assert report.advisories == []


#: The finished specs whose pages said Draft or Ready, corrected 2026-12-23.
_CORRECTED = (
    "001-usage-tracking",
    "002-verification-gating",
    "003-merge-queue",
    "007-parallel-dispatch",
    "023-composable-verification",
    "033-ergane-install",
    "042-supervised-services",
)


@pytest.mark.parametrize("spec", _CORRECTED)
def test_a_corrected_spec_no_longer_contradicts_its_state(spec: str) -> None:
    """Only the seven, never the whole corpus.

    A pull request that changes only a spec's `state:` line runs the planning
    checks and not pytest. A sweep here would let the flip that introduces a
    contradiction merge, then fail the next code change over a file it never
    touched. The validator's advisory covers every other spec.
    """
    findings: list = []
    text = (REPO_ROOT / "specs" / spec / "spec.md").read_text(encoding="utf-8")
    _check_status_line(text, findings)
    assert not findings, findings[0].message
