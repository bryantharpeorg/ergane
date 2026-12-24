"""No story leaves its evidence at the repository root.

Twelve specs once told builders to paste output into "the attempt report", and
every builder made the same root file. Two stories that both wrote it conflicted
at landing, and a verified story was lost to a file no code reads. The specs were
corrected and six more landings still wrote one, copying the files already there.

The evidence itself belongs in the diff (constitution VIII), so this names where
to put it instead of ignoring the file.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.page_holds_true import REPO_ROOT


def refuse_root_attempt_reports(root: Path) -> None:
    found = sorted(path.name for path in root.glob("attempt-report*"))
    assert not found, (
        f"{', '.join(found)} at the repository root: another story writing the same "
        "name conflicts with this one at landing. Move the evidence to "
        "specs/<spec>/artifacts/<story>-evidence.md and commit it there."
    )


def test_no_attempt_report_sits_at_the_repository_root() -> None:
    refuse_root_attempt_reports(REPO_ROOT)


@pytest.mark.parametrize("name", ["attempt-report.md", "attempt-report-us2.md"])
def test_a_root_attempt_report_is_refused_and_told_where_to_go(tmp_path: Path, name: str) -> None:
    (tmp_path / name).write_text("evidence\n", encoding="utf-8")
    with pytest.raises(AssertionError, match=r"specs/<spec>/artifacts/<story>-evidence\.md"):
        refuse_root_attempt_reports(tmp_path)


def test_evidence_inside_a_spec_directory_is_fine(tmp_path: Path) -> None:
    spec = tmp_path / "specs" / "001-example"
    spec.mkdir(parents=True)
    (spec / "attempt-report-us1.md").write_text("evidence\n", encoding="utf-8")
    refuse_root_attempt_reports(tmp_path)
