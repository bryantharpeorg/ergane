"""Real parser behavior for the attestation packet noun."""

from __future__ import annotations

import hashlib
import json
import shutil
import io
import sqlite3
from pathlib import Path
from contextlib import closing, redirect_stderr, redirect_stdout

import pytest
import yaml

from factory.attestation.attachments import AttachmentInput, attach_attachment
from factory.cli.main import main
from tests.test_attestation_archive import SUBJECT, _write, _selector
from tests.test_attestation_lifecycle import oversized, seed_launch, seed_verdict


def _run(*args: str) -> tuple[int, str, str]:
    stdout, stderr = io.StringIO(), io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = main(list(args))
    return code, stdout.getvalue(), stderr.getvalue()


def _export_args(root: Path, output: Path, *selectors: str, strict: bool = False) -> list[str]:
    args = [
        "attestation", "export", "--root", str(root),
        "--subject", SUBJECT, "--output", str(output),
    ]
    for selector in selectors:
        args.extend(("--selector", selector))
    if strict:
        args.append("--strict")
    return args


def test_cli_selects_export_relocates_and_offline_verifies(tmp_path: Path) -> None:
    root = tmp_path / "evidence"
    _write(root)
    code, output, _ = _run(
        "attestation", "show", "--root", str(root), "--subject", SUBJECT,
        "--revision", "attempt-2",
    )
    assert code == 0
    document = json.loads(output)
    assert document["subject"] == SUBJECT
    assert document["latest_launch"]["outcome"] == "succeeded"

    archive = root / "cli-packet.zip"
    code, output, _ = _run(*_export_args(root, archive, _selector(2)))
    assert code == 0
    result = json.loads(output)
    assert result["revision"] == result["content_revision"]
    assert result["complete"] is True
    assert output

    relocated = tmp_path / "relocated" / "cli-packet.zip"
    relocated.parent.mkdir()
    shutil.move(archive, relocated)
    shutil.rmtree(root / "source-worktree")
    code, output, _ = _run("attestation", "verify", str(relocated), "--strict")
    assert code == 0
    assert json.loads(output)["subject"] == SUBJECT


def test_cli_refuses_ambiguous_subjects_and_incomplete_strict_export(tmp_path: Path) -> None:
    root = tmp_path / "evidence"
    _write(root)
    code, _, error = _run("attestation", "show", "--root", str(root), "--subject", SUBJECT)
    assert code == 1
    assert "ambiguous" in error

    archive = root / "strict.zip"
    code, _, error = _run(
        *_export_args(root, archive, _selector(1), _selector(2), _selector(3), strict=True)
    )
    assert code == 1
    assert "incomplete" in error
    assert not archive.exists()

    incomplete = root / "incomplete.zip"
    code, _, _ = _run(*_export_args(root, incomplete, _selector(3)))
    assert code == 0
    code, _, error = _run("attestation", "verify", str(incomplete), "--strict")
    assert code == 1
    assert "incomplete" in error


def test_show_and_verify_do_not_change_the_evidence_root(tmp_path: Path) -> None:
    root = tmp_path / "evidence"
    _write(root)
    archive = root / "readonly.zip"
    code, _, _ = _run(*_export_args(root, archive, _selector(2)))
    assert code == 0

    # Settle fixture writes before measuring read commands. SQLite can defer
    # a WAL checkpoint until an earlier writer connection is released.
    for database in sorted(root.glob("*.db")):
        with closing(sqlite3.connect(database)) as connection:
            busy, _, _ = connection.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
            assert busy == 0

    def state() -> list[tuple[Path, tuple[int, bytes | None]]]:
        return sorted(
            (
                path,
                (
                    path.stat().st_mode,
                    None if not path.is_file() else path.read_bytes(),
                ),
            )
            for path in root.rglob("*")
            if path != archive and not path.name.endswith((".db-shm", ".db-wal"))
        )

    before = state()
    code, _, _ = _run("attestation", "show", "--root", str(root), "--subject", SUBJECT, "--revision", "attempt-2")
    code += _run("attestation", "verify", str(archive))[0]
    assert code == 0
    after = state()
    assert after == before


def test_missing_evidence_root_is_read_only(tmp_path: Path) -> None:
    root = tmp_path / "absent"
    code, _, error = _run("attestation", "show", "--root", str(root), "--subject", SUBJECT)
    assert code == 1
    assert "missing" in error
    assert not root.exists()


INTAKE_RULE = {"artifact": "attestation-*", "files": "*.json", "category": "integration"}


@pytest.fixture
def story(tmp_path: Path) -> Path:
    """An evidence root holding one launched story and its verdict."""
    root = tmp_path / "evidence"
    root.mkdir()
    seed_launch(root / "attestation.db", "org/repo", "167", "US3", "invocation")
    seed_verdict(root / "verification.db", "167", "US3")
    return root


def _attach_integration(root: Path, relationship: str) -> None:
    content = f"{relationship} suite passed\n".encode()
    attach_attachment(root / "attestation.db", AttachmentInput(
        subject=SUBJECT, subject_revision="rev", tested_revision=f"{relationship}-tree",
        run_id="ci-1", delivery_id=relationship, producer="ci", submitter="ci-bot",
        claimed_status="pass", content_digest=hashlib.sha256(content).hexdigest(),
        category="integration", relationship=relationship, attempted_revision="head",
    ), content)


def _export_under_policy(root: Path, output: Path, **packet: object) -> tuple[int, str, str]:
    manifest = output.with_suffix(".yaml")
    manifest.write_text(yaml.safe_dump({
        "version": 2, "runtime": "bwrap", "gates": {"test": "true"},
        "packet": {"enabled": True, "require_complete": True, **packet},
    }))
    return _run(*_export_args(root, output), "--policy", str(manifest))


def test_a_complete_packet_needs_both_sides_that_intake_promises(story: Path, tmp_path: Path) -> None:
    policy = {"categories": ["integration"], "intake": [INTAKE_RULE]}
    _attach_integration(story, "branch")

    code, _, error = _export_under_policy(story, tmp_path / "branch-only.zip", **policy)
    assert code == 1
    assert "incomplete" in error and "merge_group" in error and "|branch|" not in error
    assert not (tmp_path / "branch-only.zip").exists()

    _attach_integration(story, "merge_group")
    code, output, error = _export_under_policy(story, tmp_path / "both.zip", **policy)
    assert code == 0, error
    assert json.loads(output)["complete"] is True


@pytest.mark.parametrize("packet", [
    {"categories": ["integration"]},
    {"intake": [INTAKE_RULE]},
], ids=("no-intake-rules", "no-selected-categories"))
def test_without_a_promise_of_both_sides_branch_evidence_is_enough(
    story: Path, tmp_path: Path, packet: dict[str, object],
) -> None:
    _attach_integration(story, "branch")
    code, output, error = _export_under_policy(story, tmp_path / "packet.zip", **packet)
    assert code == 0, error
    assert json.loads(output)["complete"] is True


def test_a_report_too_large_for_the_gate_to_keep_does_not_block_a_complete_packet(story: Path, tmp_path: Path) -> None:
    """A gate keeps 64 KiB, so an ordinary coverage report is always `oversized`, and nothing can change that later."""
    seed_verdict(story / "verification.db", "167", "US3", [oversized("coverage.xml")])
    _attach_integration(story, "branch")

    code, output, error = _export_under_policy(story, tmp_path / "packet.zip", categories=["integration"])

    assert code == 0, error
    assert json.loads(output)["complete"] is False
    code, output, error = _run("attestation", "verify", str(tmp_path / "packet.zip"), "--strict")
    assert code == 0, error
    [gap] = [item for name, item in json.loads(output)["completeness"].items() if "coverage.xml" in name]
    assert gap["status"] == "oversized"
