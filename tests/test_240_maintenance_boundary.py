"""US1 findings boundaries, exercised with owned stores and synthetic tokens."""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from factory.cli import doctor as live
from factory.cli.main import _build_parser, main
from factory.doctor import cli as legacy
from factory.doctor.models import HistoricalObservation, Severity, Status
from factory.doctor.store import connect, get_finding, list_events, resolve


BENIGN = "task-cleanup-queue-transition"
# Deliberately synthetic; no environment or credential files supply test data.
TOKEN = "sk-SYNTHETIC_240-token"
OTHER_TOKEN = "sk-SYNTHETIC_240-other"
# Expectations are literals, independent of either production regex/helper.
CASES = [
    pytest.param(BENIGN, False, BENIGN, id="task-name"),
    pytest.param("ordinary prose — 修復 café", False, "ordinary prose — 修復 café", id="prose"),
    pytest.param("(sk-1234567)", False, "(sk-1234567)", id="seven-body-chars"),
    pytest.param("mask-abcdefgh", False, "mask-abcdefgh", id="ascii-word-prefix"),
    pytest.param("_sk-abcdefgh", False, "_sk-abcdefgh", id="underscore-prefix"),
    pytest.param("修復sk-abcdefgh", False, "修復sk-abcdefgh", id="unicode-word-prefix"),
    pytest.param("é sk-short café", False, "é sk-short café", id="unicode-short"),
    pytest.param("sk-A1b2C3d4", True, "[REDACTED]", id="eight-body-chars"),
    pytest.param(TOKEN, True, "[REDACTED]", id="standalone"),
    pytest.param(f"({TOKEN}),", True, "([REDACTED]),", id="punctuation"),
    pytest.param(f"evidence {TOKEN} here", True, "evidence [REDACTED] here", id="embedded-prose"),
    pytest.param(f"修復 «{TOKEN}» café", True, "修復 «[REDACTED]» café", id="unicode-prose"),
    pytest.param(f"🔑{TOKEN}。", True, "🔑[REDACTED]。", id="unicode-symbol-boundaries"),
    pytest.param(f"{TOKEN}é", True, "[REDACTED]é", id="unicode-suffix-does-not-hide-token"),
    pytest.param("sk-1234567_ sk-1234567-", True, "[REDACTED] [REDACTED]", id="body-underscore-hyphen"),
    pytest.param(f"{BENIGN}: {TOKEN}\n{OTHER_TOKEN}", True,
                 f"{BENIGN}: [REDACTED]\n[REDACTED]", id="benign-and-two-tokens"),
]


def _flags(key: str = "ops/boundary", **evidence: str) -> list[str]:
    values = {"summary": "ordinary summary", "notes": "ordinary notes", "refs": "file.py:1"}
    values.update(evidence)
    flags = ["--key", key, "--category", "ops", "--severity", "warning"]
    for field, value in values.items():
        flags.extend((f"--{field}", value))
    return flags


def _report(api: str, db: Path, flags: list[str], capsys: pytest.CaptureFixture) -> tuple[int, str]:
    argv = ["findings", "report", "--db", str(db), *flags]
    if api == "live":
        code = main(argv)
        output = capsys.readouterr()
        assert output.out == ""
        return code, output.err
    args = _build_parser().parse_args(argv)
    conn = connect(db)
    try:
        try:
            code = legacy._report_command(args, conn)
        except legacy._UserError as error:
            assert type(error) is legacy._UserError
            return error.code, str(error)
        output = capsys.readouterr()
        assert output.out == output.err == ""
        return code, ""
    finally:
        conn.close()


def _snapshot(db: Path) -> tuple[list[tuple], list[tuple]]:
    conn = connect(db)
    try:
        return (
            conn.execute("SELECT * FROM findings ORDER BY key").fetchall(),
            conn.execute("SELECT * FROM finding_events ORDER BY id").fetchall(),
        )
    finally:
        conn.close()


@pytest.mark.parametrize("api", ["live", "legacy"])
@pytest.mark.parametrize("field", ["summary", "notes", "refs"])
@pytest.mark.parametrize("text,secret,clean", CASES)
def test_report_boundary(api, field, text, secret, clean, tmp_path, capsys):
    db = tmp_path / "owned.db"
    before = _snapshot(db)
    code, diagnostic = _report(api, db, _flags(**{field: text}), capsys)
    if secret:
        assert code == 1
        expected = "finding evidence contains a credential-like value; refusing"
        assert diagnostic == (f"ergane: {expected}\n" if api == "live" else expected)
        assert text not in diagnostic
        assert TOKEN not in diagnostic and OTHER_TOKEN not in diagnostic
        assert _snapshot(db) == before
    else:
        assert code == 0
        assert diagnostic == ""
        conn = connect(db)
        try:
            stored = get_finding(conn, "ops/boundary")
            assert stored is not None
            assert getattr(stored, field) == ([text] if field == "refs" else text)
            assert stored.severity is Severity.WARNING
            assert stored.status is Status.OPEN
            assert stored.occurrences == 1
            assert len(list_events(conn, stored.key)) == 1
        finally:
            conn.close()


@pytest.mark.parametrize("helpers", [live, legacy], ids=["live", "legacy"])
@pytest.mark.parametrize("text,secret,clean", CASES)
def test_sanitization_has_independent_expected_text(helpers, text, secret, clean):
    assert helpers._contains_secret(text) is secret
    assert helpers._sanitize_text(text) == clean
    assert helpers._contains_secret(None) is False
    assert helpers._sanitize_text(None) is None


def _entry(key: str, **evidence) -> dict:
    return {"key": key, "category": "ops", "severity": "warning",
            "summary": "batch summary", "notes": None, "refs": ["file.py:1"], **evidence}


def _batch(tmp_path: Path, entries: list[dict], source: str = "synthetic-audit") -> Path:
    path = tmp_path / "batch.json"
    path.write_text(json.dumps({"source": source, "findings": entries}), encoding="utf-8")
    return path


@pytest.mark.parametrize("api", ["live", "legacy"])
@pytest.mark.parametrize("position", ["first", "last"])
@pytest.mark.parametrize("field", ["summary", "notes", "refs"])
def test_refused_batch_leaves_all_rows_events_and_occurrences_unchanged(
    api, position, field, tmp_path, capsys,
):
    db = tmp_path / "owned.db"
    assert _report(api, db, _flags("ops/existing"), capsys) == (0, "")
    conn = connect(db)
    try:
        assert resolve(conn, "ops/existing", reason="previously fixed", resolved_at="2026-10-01T00:00:00Z")
    finally:
        conn.close()
    before = _snapshot(db)
    bad = _entry("ops/credential", **{field: [TOKEN] if field == "refs" else TOKEN})
    valid = [_entry("ops/existing", summary="would regress and recur"), _entry("ops/new")]
    entries = [bad, *valid] if position == "first" else [*valid, bad]
    path = _batch(tmp_path, entries)
    code, diagnostic = _report(api, db, ["--batch", str(path)], capsys)
    assert code == 1
    expected = "batch refused: finding 'ops/credential' contains a credential-like value"
    assert diagnostic == (f"ergane: {expected}\n" if api == "live" else expected)
    assert TOKEN not in diagnostic
    # Full rows include evidence, status, timestamps and occurrence counts.
    assert _snapshot(db) == before


@pytest.mark.parametrize("api", ["live", "legacy"])
def test_valid_batch_keeps_reporting_and_recurrence_lifecycle(api, tmp_path, capsys):
    db = tmp_path / "owned.db"
    assert _report(api, db, _flags("ops/existing"), capsys) == (0, "")
    conn = connect(db)
    try:
        original = get_finding(conn, "ops/existing")
        assert resolve(conn, "ops/existing", reason="fixed", resolved_at="2026-10-01T00:00:00Z")
    finally:
        conn.close()
    path = _batch(tmp_path, [
        _entry("ops/existing", summary=BENIGN, notes=BENIGN, refs=[BENIGN]),
        _entry("ops/new", summary="sk-short ordinary prose"),
    ])
    assert _report(api, db, ["--batch", str(path)], capsys) == (0, "")
    conn = connect(db)
    try:
        existing = get_finding(conn, "ops/existing")
        assert existing.status is Status.REGRESSED
        assert existing.occurrences == 2
        assert existing.first_seen == original.first_seen
        assert (existing.summary, existing.notes, existing.refs) == (BENIGN, BENIGN, [BENIGN])
        assert existing.source == "synthetic-audit"
        assert [event.kind for event in list_events(conn, existing.key)] == ["reported", "resolved", "regressed"]
        new = get_finding(conn, "ops/new")
        assert new.status is Status.OPEN and new.occurrences == 1
        assert new.summary == "sk-short ordinary prose"
        assert len(list_events(conn, new.key)) == 1
    finally:
        conn.close()


def test_real_historical_ingest_preserves_benign_text_and_redacted_id_identity(tmp_path, capsys):
    db = tmp_path / "owned.db"
    observed = "2026-09-01T00:00:00Z"
    entries = [
        _entry("ops/benign", summary=BENIGN, notes=BENIGN, refs=[BENIGN],
               observation_id=BENIGN, observed_at=observed),
        _entry("ops/redacted", summary=f"修復 ({TOKEN})", notes=TOKEN, refs=[TOKEN],
               observation_id=TOKEN, observed_at=observed),
        _entry("ops/distinct", observation_id=OTHER_TOKEN, observed_at=observed),
    ]
    path = _batch(tmp_path, entries, source=TOKEN)
    argv = ["findings", "ingest", "--batch", str(path), "--db", str(db), "--apply"]
    assert main(argv) == 0
    output = capsys.readouterr()
    assert output.out == output.err == ""
    before = _snapshot(db)
    assert main(argv) == 0
    assert _snapshot(db) == before  # Sanitized observation IDs stay idempotent.
    conn = connect(db)
    try:
        benign = get_finding(conn, "ops/benign")
        assert (benign.summary, benign.notes, benign.refs) == (BENIGN, BENIGN, [BENIGN])
        assert list_events(conn, benign.key)[0].observation_id == BENIGN
        redacted = get_finding(conn, "ops/redacted")
        assert (redacted.summary, redacted.notes, redacted.refs, redacted.source) == (
            "修復 ([REDACTED])", "[REDACTED]", ["[REDACTED]"], "[REDACTED]",
        )
        event = list_events(conn, redacted.key)[0]
        assert event.observation_id.startswith("[REDACTED:")
        assert event.observation_id != list_events(conn, "ops/distinct")[0].observation_id
        assert event.observed_at == observed
        assert redacted.occurrences == 1
        # The retained frozen carrier keeps lifecycle and typed metadata intact.
        observation = HistoricalObservation(replace(redacted, summary=BENIGN), TOKEN, observed, event.ingested_at)
        sanitized = legacy._sanitize_historical_observation(observation)
        assert sanitized.observation == observation.observation
        assert sanitized.observed_at == observed and sanitized.ingested_at == event.ingested_at
        assert sanitized.observation_id == event.observation_id
    finally:
        conn.close()
    assert TOKEN not in repr(before) and OTHER_TOKEN not in repr(before)
    assert TOKEN.encode() not in db.read_bytes() and OTHER_TOKEN.encode() not in db.read_bytes()


@pytest.mark.parametrize("text,expected", [(BENIGN, 0), (TOKEN, 1)], ids=["benign", "credential"])
def test_executable_root_cli_boundary(text, expected, tmp_path):
    db = tmp_path / "owned.db"
    result = subprocess.run(
        [sys.executable, "-m", "factory.cli.main", "findings", "report", "--db", str(db),
         *_flags(summary=text)], capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == expected
    assert result.stdout == ""
    assert TOKEN not in result.stderr
    assert ("credential-like value" in result.stderr) is bool(expected)
    conn = sqlite3.connect(db)
    try:
        rows = conn.execute("SELECT summary FROM findings").fetchall()
        assert rows == ([(BENIGN,)] if expected == 0 else [])
    finally:
        conn.close()
