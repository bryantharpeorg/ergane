from __future__ import annotations

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

import yaml

from factory.attestation.archive import export_packet, read_manifest
from factory.cli.errors import run_cli
from factory.cli.nouns.attestation import add_attestation_parser
from factory.attestation.archive import export_spec_rollup
from factory.attestation.rollup import EpicExecution, StoryRevision, resolve_spec_rollup
from tests.test_attestation_lifecycle import seed_launch


def _manifest(*, categories: tuple[str, ...] = ("integration",)) -> str:
    return yaml.safe_dump({
        "version": 2,
        "runtime": "bwrap",
        "gates": {"test": "uv run pytest -q"},
        "packet": {
            "enabled": True,
            "categories": list(categories),
            "require_complete": True,
            "max_attachment_bytes": 4096,
            "max_total_attachment_bytes": 8192,
            "retention": "preserve",
        },
    }, sort_keys=False)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    add_attestation_parser(parser.add_subparsers())
    return parser


def _fixture(root: Path, manifest: Path) -> tuple[Path, Path]:
    seed_launch(root / "attestation.db", "team/repo", "167", "US1", "invocation")
    report = root / "ci-report.txt"
    report.write_bytes(b"fixture CI evidence\n")
    return report, manifest


def test_documented_attachment_and_private_export_example(tmp_path: Path) -> None:
    root = tmp_path / "evidence"
    root.mkdir()
    manifest = tmp_path / "ergane.yaml"
    manifest.write_text(_manifest())
    report, manifest = _fixture(root, manifest)
    parser = _parser()
    attach = parser.parse_args([
        "attestation", "attach", "--root", str(root), "--policy", str(manifest),
        "--subject", "team/repo:167/US1", "--subject-revision", "rev",
        "--tested-revision", "attempted-branch", "--run-id", "ci-run-1",
        "--delivery-id", "branch-report", "--producer", "fixture-ci",
        "--submitter", "ci-bot", "--claimed-status", "pass",
        "--content-digest", hashlib.sha256(report.read_bytes()).hexdigest(),
        "--category", "integration", "--relationship", "branch",
        "--attempted-revision", "rev", "--file", str(report),
    ])
    assert run_cli(lambda: attach.run(attach)) == 0

    output = tmp_path / "team-artifacts" / "packet.zip"
    export = parser.parse_args([
        "attestation", "export", "--root", str(root), "--subject", "team/repo:167/US1",
        "--output", str(output), "--policy", str(manifest),
    ])
    assert run_cli(lambda: export.run(export)) == 0
    assert output.is_file() and output.read_bytes()
    manifest = read_manifest(output)
    assert manifest["entries"]["attachments/integration/branch-report"]["sha256"]
    with zipfile.ZipFile(output) as packet:
        assert packet.read("attachments/integration/branch-report") == report.read_bytes()

    missing = parser.parse_args([
        "attestation", "export", "--root", str(root), "--subject", "team/repo:167/US1",
        "--output", str(tmp_path / "incomplete.zip"), "--policy", str(manifest),
        "--selector", "test:missing.txt:attempt:capture",
    ])
    assert run_cli(lambda: missing.run(missing)) == 1


def test_late_uat_refresh_selects_successor_and_preserves_predecessor(tmp_path: Path) -> None:
    root = tmp_path / "evidence"
    root.mkdir()
    seed_launch(root / "attestation.db", "team/repo", "167", "US1", "invocation")
    parser = _parser()
    manifest = tmp_path / "ergane.yaml"
    manifest.write_text(_manifest(categories=("integration", "uat")))
    old_archive = tmp_path / "old.zip"
    old_result = export_packet(root, "team/repo:167/US1", output=old_archive)
    story = StoryRevision("US1", old_result.content_revision, "content", "attempted", "run-1",
                              packet_revision=old_result.content_revision,
                              packet_digest=hashlib.sha256(old_archive.read_bytes()).hexdigest(),
                          packet_bytes=old_archive.read_bytes())
    old_rollup = resolve_spec_rollup(
        target="team/repo", spec_name="spec", spec_revision="rev", spec_fingerprint="f" * 64,
        executions=(EpicExecution("execution-1", "team/repo", "spec", "rev", "f" * 64, (story,)),),
    )
    export_spec_rollup(old_rollup, output=tmp_path / "old-rollup.zip")

    report = tmp_path / "uat.txt"
    report.write_bytes(b"later UAT evidence\n")
    attach = parser.parse_args([
        "attestation", "attach", "--root", str(root), "--policy", str(manifest),
        "--subject", "team/repo:167/US1", "--subject-revision", "rev",
        "--tested-revision", "uat-build-2", "--run-id", "uat-run-1",
        "--delivery-id", "uat-report", "--producer", "fixture-uat",
        "--submitter", "qa-bot", "--claimed-status", "pass",
        "--content-digest", hashlib.sha256(report.read_bytes()).hexdigest(),
        "--category", "uat", "--relationship", "post_landing",
        "--landed-revision", "landed-1", "--file", str(report),
    ])
    assert run_cli(lambda: attach.run(attach)) == 0
    new_result = export_packet(root, "team/repo:167/US1", output=tmp_path / "new.zip")
    assert new_result.content_revision != old_result.content_revision

    successor = StoryRevision("US1", new_result.content_revision, "content-successor", "post-landing", "run-1",
                              packet_revision=new_result.content_revision,
                              packet_digest=hashlib.sha256((tmp_path / "new.zip").read_bytes()).hexdigest(),
                              packet_bytes=(tmp_path / "new.zip").read_bytes())
    execution = EpicExecution("execution-1", "team/repo", "spec", "rev", "f" * 64, (story, successor))
    resolved = resolve_spec_rollup(
        target="team/repo", spec_name="spec", spec_revision="rev", spec_fingerprint="f" * 64,
        executions=(execution,), selections={"US1": new_result.content_revision},
    )
    spec_output = tmp_path / "spec-rollup.zip"
    result = export_spec_rollup(resolved, output=spec_output)
    assert result.manifest["selected_revisions"] == {"US1": new_result.content_revision}
    assert [item["revision_id"] for item in result.manifest["predecessor_content"]] == [
        old_result.content_revision,
    ]
    new_manifest = read_manifest(tmp_path / "new.zip")
    old_manifest = read_manifest(old_archive)
    assert "attachments/uat/uat-report" not in old_manifest["entries"]
    assert new_manifest["entries"]["attachments/uat/uat-report"]["sha256"]
