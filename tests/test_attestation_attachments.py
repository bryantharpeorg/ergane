from __future__ import annotations

import hashlib
import json
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
import yaml

from factory.attestation.archive import export_packet, read_manifest
from factory.attestation.attachments import ATTACHMENT_CATEGORIES, attach_attachment, read_attachment_events
from factory.verify.factory_yaml import parse_factory_config
from factory.verify.models import PacketPolicy
from tests.test_attestation_lifecycle import seed_launch, seed_verdict


ROOT = Path(__file__)


def _policy(**extra: object) -> PacketPolicy:
    values = {
        "enabled": True,
        "categories": ("integration", "uat", "security", "code_quality", "sbom"),
        "require_complete": True,
        "max_attachment_bytes": 4096,
        "max_total_attachment_bytes": 16384,
        "retention": "preserve",
        **extra,
    }
    return PacketPolicy(**values)


def _manifest(**extra: object) -> str:
    return yaml.safe_dump({
        "version": 2,
        "runtime": "bwrap",
        "gates": {"test": "uv run pytest -q"},
        **extra,
    }, sort_keys=False)


def _input(delivery: str, category: str, *, subject_revision: str = "rev",
           tested: str = "attempted-branch", relationship: str = "branch",
           content: bytes = b"shared bytes\n") -> dict[str, object]:
    return {
        "subject": "org/repo:167/US3",
        "subject_revision": subject_revision,
        "tested_revision": tested,
        "run_id": "ci-run-1",
        "delivery_id": delivery,
        "producer": "fixture-ci",
        "submitter": "ci-bot",
        "claimed_status": "pass",
        "content_digest": hashlib.sha256(content).hexdigest(),
        "category": category,
        "relationship": relationship,
        "attempted_revision": "rev" if relationship in {"branch", "merge_group"} else None,
        "landed_revision": "landed-1" if relationship in {"landed", "post_landing"} else None,
    }


@pytest.fixture()
def root(tmp_path: Path) -> Path:
    value = tmp_path / "evidence"
    value.mkdir()
    seed_launch(value / "attestation.db", "org/repo", "167", "US3", "invocation")
    seed_verdict(value / "verification.db", "167", "US3")
    return value


def test_attachment_policy_is_declared_and_validated() -> None:
    config = parse_factory_config(_manifest(packet={
        "enabled": True,
        "categories": ["integration", "uat", "security", "code_quality", "sbom"],
        "require_complete": True,
        "max_attachment_bytes": 4096,
        "max_total_attachment_bytes": 16384,
        "retention": "preserve",
    }))
    assert config.packet_policy == _policy()
    invalid = _manifest(packet={"enabled": True, "categories": ["scanner"]})
    with pytest.raises(Exception, match="packet_attachment_category"):
        parse_factory_config(invalid)


def test_categories_and_metadata_survive_export_without_interpretation(root: Path, tmp_path: Path) -> None:
    source = tmp_path / "reports"
    source.mkdir()
    expected = ("integration", "uat", "security", "code_quality", "sbom")
    for category in expected:
        (source / f"{category}.txt").write_bytes(b"report bytes\n")
        attach_attachment(root / "attestation.db", _input(category, category, content=b"report bytes\n"),
                          (source / f"{category}.txt").read_bytes(), policy=_policy())
    assert set(ATTACHMENT_CATEGORIES) >= set(expected)

    archive = tmp_path / "packet.zip"
    result = export_packet(root, "org/repo:167/US3", output=archive)
    assert result.complete is True
    with zipfile.ZipFile(archive) as packet:
        manifest = read_manifest(archive)
        for category in expected:
            name = f"attachments/{category}/{category}"
            assert packet.read(name) == b"report bytes\n"
            entry = manifest["entries"][name]
            assert entry["sensitivity"] == "opaque"
            assert entry["attachment"]["delivery_id"] == category
            assert entry["attachment"]["producer"] == "fixture-ci"
            assert entry["attachment"]["submitter"] == "ci-bot"
            assert entry["attachment"]["claimed_status"] == "pass"
            assert entry["attachment"]["tested_revision"] == "attempted-branch"


def test_branch_and_merge_group_relationships_are_distinct(root: Path, tmp_path: Path) -> None:
    attach_attachment(root / "attestation.db",
                      _input("branch-run", "integration", tested="attempted-branch", content=b"branch green\n"),
                      b"branch green\n", policy=_policy())
    attach_attachment(root / "attestation.db",
                      _input("merge-run", "integration", tested="merge-head",
                             relationship="merge_group", content=b"merge green\n"),
                      b"merge green\n", policy=_policy())
    archive = tmp_path / "packet.zip"
    export_packet(root, "org/repo:167/US3", output=archive)
    manifest = read_manifest(archive)
    branch = manifest["entries"]["attachments/integration/branch-run"]["attachment"]
    merge = manifest["entries"]["attachments/integration/merge-run"]["attachment"]
    assert branch["tested_revision"] == "attempted-branch" and branch["relationship"] == "branch"
    assert merge["tested_revision"] == "merge-head" and merge["relationship"] == "merge_group"
    assert merge["attempted_revision"] == "rev"


def test_a_days_retention_is_recorded_and_the_bytes_are_exported(root: Path, tmp_path: Path) -> None:
    """D-135: the value is written on each attachment, and the export carries it.

    No day passes here, so this does not show what would happen after one.
    """
    policy = parse_factory_config(_manifest(packet={
        "enabled": True, "categories": ["integration"], "retention": "days:1",
    })).packet_policy
    for delivery in ("first", "second"):
        content = f"{delivery} report\n".encode()
        attach_attachment(root / "attestation.db", _input(delivery, "integration", content=content),
                          content, policy=policy)
    export_packet(root, "org/repo:167/US3", output=tmp_path / "packet.zip")

    records = read_attachment_events(root / "attestation.db", "org/repo:167/US3")
    assert [(record.delivery_id, record.retention) for record in records] == [
        ("first", "days:1"), ("second", "days:1")]
    with zipfile.ZipFile(tmp_path / "packet.zip") as packet:
        assert packet.read("attachments/integration/first") == b"first report\n"


def test_attachment_refusals_and_idempotent_repeats(root: Path, tmp_path: Path) -> None:
    data = b"repeat\n"
    valid = _input("repeat", "integration", content=data)
    first = attach_attachment(root / "attestation.db", _input("repeat", "integration", content=data), data, policy=_policy())
    assert attach_attachment(root / "attestation.db", valid, data, policy=_policy()) == first

    changed = {**valid, "delivery_id": "repeat"}
    with pytest.raises(Exception, match="delivery conflict"):
        attach_attachment(root / "attestation.db", _input("repeat", "integration", content=b"different\n"), b"different\n", policy=_policy())
    with pytest.raises(Exception, match="content digest"):
        attach_attachment(root / "attestation.db", _input("digest", "integration", content=data) | {"content_digest": "0" * 64}, data, policy=_policy())
    with pytest.raises(Exception, match="unknown subject"):
        attach_attachment(root / "attestation.db", _input("unknown", "integration", content=data) | {"subject": "org/repo:167/NOPE"},
                          data, policy=_policy())
    with pytest.raises(Exception, match="subject revision"):
        attach_attachment(root / "attestation.db", _input("mismatch", "integration", content=data) | {"subject_revision": "other"},
                          data, policy=_policy())

    original = tmp_path / "original.zip"
    export_packet(root, "org/repo:167/US3", output=original)
    original_bytes = original.read_bytes()
    attach_attachment(root / "attestation.db", _input("late", "uat", content=b"late\n"), b"late\n", policy=_policy())
    export_packet(root, "org/repo:167/US3", output=tmp_path / "successor.zip")
    assert original.read_bytes() == original_bytes


def test_concurrent_distinct_submissions_are_all_preserved(root: Path, tmp_path: Path) -> None:
    inputs = [_input(f"concurrent-{ordinal}", category) for ordinal, category in enumerate(
        ("integration", "security", "sbom"), start=1)]
    def submit(value: dict[str, object]) -> str:
        return attach_attachment(root / "attestation.db", value, b"shared bytes\n", policy=_policy()).event_revision
    with ThreadPoolExecutor(max_workers=3) as pool:
        revisions = list(pool.map(submit, inputs))
    assert len(set(revisions)) == 3
    records = read_attachment_events(root / "attestation.db", "org/repo:167/US3")
    assert [record.delivery_id for record in records] == ["concurrent-1", "concurrent-2", "concurrent-3"]
    assert len({record.predecessor_revision for record in records}) >= 2
