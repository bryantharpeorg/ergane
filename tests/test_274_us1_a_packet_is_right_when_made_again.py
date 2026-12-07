"""274 US1: a packet is right when it is made again.

Seeds real journals, ledgers and packet folders and runs the real
``attach_attachment``, ``export_packet``, ``latest_launch`` and
``packet_chain_head``.
"""

from __future__ import annotations

import hashlib
import json
from contextlib import closing
from pathlib import Path
import sqlite3
import warnings
import zipfile

import pytest

from factory.attestation.archive import FORMAT, export_packet, packet_chain_head, read_manifest
from factory.attestation.attachments import AttachmentInput, attach_attachment, read_attachment_events
from factory.attestation.journal import latest_launch, record_launch, read_launches
from factory.attestation.models import LaunchRecord, RungSelection
from factory.env import ERGANE_LEDGER_PATH_ENV, FACTORY_LEDGER_PATH_ENV
from tests.test_attestation_archive import _usage
from tests.test_attestation_lifecycle import seed_launch

TARGET, EPIC, NODE = "org/repo", "274", "US1"
SUBJECT = f"{TARGET}:{EPIC}/{NODE}"
#: The key alias ``tests.test_attestation_archive._usage`` writes for US3, attempt 1.
ALIAS = "167:US3:1:builder"
REV_A, REV_B = "rev-a", "rev-b"
CONTENT = b"ci evidence\n"


def _launch(invocation: str, revision: str, *, run: str) -> LaunchRecord:
    return LaunchRecord(
        TARGET, revision, hashlib.sha256(revision.encode()).hexdigest(), EPIC, "workflow", run,
        NODE, invocation, 1, 1, "builder", "attempt", None, None, None, ALIAS, None,
        RungSelection(), (), "test",
    )


def _relaunch(root: Path, first: str, later: str) -> Path:
    """Record the subject under REV_A in one epic run, then under REV_B in a later one."""
    journal = root / "attestation.db"
    record_launch(journal, _launch(first, REV_A, run="run-1"))
    record_launch(journal, _launch(later, REV_B, run="run-2"))
    return journal


def _attachment(
    delivery: str, revision: str = REV_A, content: bytes = CONTENT, **changes: object
) -> AttachmentInput:
    values: dict[str, object] = dict(
        subject=SUBJECT, subject_revision=revision, tested_revision="t" * 40, run_id="ci-run-1",
        delivery_id=delivery, producer="fixture-ci", submitter="ci-bot", claimed_status="success",
        content_digest=hashlib.sha256(content).hexdigest(), category="integration",
        relationship="landed", attempted_revision=None, landed_revision="c" * 40,
    )
    return AttachmentInput(**{**values, **changes})


def _event_rows(journal: Path) -> list[tuple[object, ...]]:
    with closing(sqlite3.connect(f"{journal.as_uri()}?mode=ro", uri=True)) as connection:
        return connection.execute("SELECT ordinal, event_revision FROM attachment_events").fetchall()


def _usage_rows(report: str) -> list[str]:
    """The Usage section's rows; the report HTML-escapes its quotes."""
    section = report.partition("## Usage\n")[2]
    return [line for line in section.splitlines() if line.startswith("- ")]


def _report(result: object) -> str:
    with zipfile.ZipFile(getattr(result, "archive")) as archive:
        return archive.read("report.md").decode()


def _folder(root: Path) -> Path:
    # The exporter writes under the target with its slash made safe.
    return root / "attestation" / "packets" / TARGET.replace("/", "-") / EPIC / NODE


def _stub_packet(folder: Path, revision: str, predecessor: str | None) -> None:
    """Lay a packet holding only a manifest, so a chain can name any revisions it likes."""
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    manifest = json.dumps({
        "format": FORMAT, "content_revision": revision, "predecessor_revision": predecessor,
        "content_digest": f"digest of {revision}",
    })
    with zipfile.ZipFile(folder / f"{revision}.zip", "w") as archive:
        archive.writestr("manifest.json", manifest)


def _names(folder: Path) -> list[str]:
    return sorted(path.name for path in folder.iterdir())


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for name in (ERGANE_LEDGER_PATH_ENV, FACTORY_LEDGER_PATH_ENV):
        monkeypatch.delenv(name, raising=False)
    value = tmp_path / "evidence"
    value.mkdir()
    return value


def test_usage_is_read_from_the_ledger_in_the_root(root: Path) -> None:
    record_launch(root / "attestation.db", _launch("builder-1", REV_A, run="run-1"))
    _usage(root / "ledger.db", "US3", 1, "complete")
    report = _report(export_packet(root, SUBJECT))
    rows = _usage_rows(report)
    assert len(rows) == 1 and f"key_alias&#x27;: &#x27;{ALIAS}&#x27;" in rows[0]


def test_a_usage_db_in_the_root_is_not_read(root: Path) -> None:
    record_launch(root / "attestation.db", _launch("builder-1", REV_A, run="run-1"))
    _usage(root / "usage.db", "US3", 1, "complete")
    assert _usage_rows(_report(export_packet(root, SUBJECT))) == []


@pytest.mark.parametrize("name", [ERGANE_LEDGER_PATH_ENV, FACTORY_LEDGER_PATH_ENV])
def test_usage_without_a_root_ledger_comes_from_the_named_one(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    record_launch(root / "attestation.db", _launch("builder-1", REV_A, run="run-1"))
    elsewhere = tmp_path / "elsewhere" / "ledger.db"
    _usage(elsewhere, "US4", 99, "complete")  # another story's alias only
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        monkeypatch.setenv(name, str(elsewhere))

    def rows() -> list[str]:
        return _usage_rows(_report(export_packet(root, SUBJECT)))

    assert rows() == []
    _usage(elsewhere, "US3", 1, "complete")  # the named ledger gains the subject's alias
    assert len(rows()) == 1 and f"key_alias&#x27;: &#x27;{ALIAS}&#x27;" in rows()[0]
    _usage(root / "ledger.db", "US4", 99, "complete")  # a ledger in the root wins
    assert rows() == []


@pytest.mark.parametrize(("first", "later"), [("a-1", "b-1"), ("z-1", "a-1")])
def test_latest_launch_is_the_one_recorded_last_across_epic_runs(
    root: Path, first: str, later: str
) -> None:
    journal = _relaunch(root, first, later)
    (old, new) = read_launches(journal)
    assert (old.launch_ordinal, new.launch_ordinal) == (1, 1)
    latest = latest_launch(journal, TARGET, EPIC, NODE)
    assert latest is not None
    assert (latest.invocation_id, latest.spec_revision, latest.epic_run_id) == (later, REV_B, "run-2")
    assert latest_launch(journal, TARGET, EPIC, "US2") is None


def test_an_attachment_accepts_every_revision_a_launch_recorded(root: Path) -> None:
    journal = _relaunch(root, "a-1", "b-1")
    for revision in (REV_A, REV_B):
        record = attach_attachment(journal, _attachment(f"delivery-{revision}", revision), CONTENT)
        assert record.subject_revision == revision

    with pytest.raises(ValueError, match="subject revision mismatch") as refused:
        attach_attachment(journal, _attachment("delivery-rev-c", "rev-c"), CONTENT)
    assert REV_A in str(refused.value) and REV_B in str(refused.value)
    with pytest.raises(ValueError, match="unknown subject"):
        attach_attachment(journal, _attachment("delivery-none", REV_A, subject=f"{TARGET}:{EPIC}/US2"), CONTENT)


@pytest.mark.parametrize("changes", [
    {"claimed_status": "failure"},
    {"tested_revision": "d" * 40},
    {"category": "coverage"},
    {"relationship": "branch", "attempted_revision": "e" * 40},
])
def test_a_repeated_delivery_is_a_no_op_or_a_metadata_conflict(
    root: Path, changes: dict[str, object]
) -> None:
    journal = _relaunch(root, "a-1", "b-1")
    first = attach_attachment(journal, _attachment("delivery-1"), CONTENT)
    before = _event_rows(journal)
    assert attach_attachment(journal, _attachment("delivery-1"), CONTENT) == first
    assert _event_rows(journal) == before

    with pytest.raises(ValueError, match="delivery conflict: same delivery ID has different metadata"):
        attach_attachment(journal, _attachment("delivery-1", **changes), CONTENT)
    assert _event_rows(journal) == before
    with pytest.raises(ValueError, match="delivery conflict: same delivery ID has different bytes"):
        attach_attachment(journal, _attachment("delivery-1", content=b"other bytes\n"), b"other bytes\n")
    assert _event_rows(journal) == before
    assert len(read_attachment_events(journal, SUBJECT)) == 1


def test_a_packet_exported_after_a_relaunch_carries_the_latest_spec_identity(root: Path) -> None:
    journal = root / "attestation.db"
    record_launch(journal, _launch("a-1", REV_A, run="run-1"))
    before = export_packet(root, SUBJECT)
    record_launch(journal, _launch("b-1", REV_B, run="run-2"))
    after = export_packet(root, SUBJECT)

    assert read_manifest(before.archive)["spec_revision"] == REV_A
    assert after.revision != before.revision
    assert after.predecessor_revision == before.revision
    manifest = read_manifest(after.archive)
    assert manifest["spec_revision"] == REV_B
    assert manifest["spec_fingerprint"] == hashlib.sha256(REV_B.encode()).hexdigest()
    # Launch history still holds every selected launch, both epic runs.
    report = _report(after)
    assert f"launch `a-1`" in report and f"launch `b-1`" in report


def test_the_predecessor_is_the_chain_end_not_the_greatest_revision(root: Path) -> None:
    seed_launch(root / "attestation.db", TARGET, EPIC, NODE, "builder-1")
    folder = _folder(root)
    # Chain order c -> a -> b; the names sort a, b, c.
    for revision, predecessor in (("c" * 64, None), ("a" * 64, "c" * 64), ("b" * 64, "a" * 64)):
        _stub_packet(folder, revision, predecessor)
    assert _names(folder) == [f"{digit * 64}.zip" for digit in "abc"]
    assert packet_chain_head(folder) == "b" * 64

    result = export_packet(root, SUBJECT)
    assert result.predecessor_revision == "b" * 64
    assert read_manifest(result.archive)["predecessor_revision"] == "b" * 64
    assert packet_chain_head(folder) == result.revision


@pytest.mark.parametrize(("chains", "head"), [
    ([["3", None], ["2", "3"], ["1", "2"], ["5", None], ["9", "5"]], "1"),
    ([["3", None], ["9", "3"], ["5", None], ["8", "5"]], "9"),
], ids=["longer-chain", "greater-revision"])
def test_a_forked_chain_names_the_longer_end_then_the_greater_revision(
    root: Path, chains: list[list[str | None]], head: str
) -> None:
    assert packet_chain_head(_folder(root)) is None
    for revision, predecessor in chains:
        _stub_packet(_folder(root), revision * 64, None if predecessor is None else predecessor * 64)
    assert packet_chain_head(_folder(root)) == head * 64


def test_an_export_matching_an_existing_packet_returns_it_unchanged(root: Path) -> None:
    seed_launch(root / "attestation.db", TARGET, EPIC, NODE, "builder-1")
    first = export_packet(root, SUBJECT)
    assert first.predecessor_revision is None
    # The folder grows another head, which a matching export does not take.
    _stub_packet(_folder(root), "9" * 64, None)
    _stub_packet(_folder(root), "8" * 64, "9" * 64)
    before = _names(_folder(root))

    again = export_packet(root, SUBJECT)
    assert (again.revision, again.predecessor_revision, again.archive) == (first.revision, None, first.archive)
    assert _names(_folder(root)) == before
