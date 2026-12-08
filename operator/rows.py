#!/usr/bin/env python3
"""The only writer of the operator's asks, grants, queue, work and claims rows.

Every write commits to operator.db, then appends one away-log line. This script
records operator state; it never acts on the floor. Standard library only,
including when run as isolated Python source with -c.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

OPS = Path(os.environ.get("ERGANE_OPS_DIR") or Path.home() / "ergane-ops")
DEFAULT_DB = OPS / "operator" / "operator.db"
DEFAULT_AWAY_LOG = OPS / "away-log.md"
DEFAULT_PACKET = OPS / "operator" / "operator-packet.json"
CENTRAL = ZoneInfo("America/Chicago")
ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,63}$")
TIME_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
ROWS_SCHEMA_VERSION = 1
ROWS_SCHEMA = """
CREATE TABLE IF NOT EXISTS rows_schema_version (version INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS asks (
    ask_id TEXT PRIMARY KEY,
    question TEXT NOT NULL,
    asked_by TEXT NOT NULL,
    asked_at TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('open', 'granted', 'declined', 'withdrawn')),
    closed_at TEXT,
    closed_by TEXT,
    note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS grants (
    grant_id TEXT PRIMARY KEY,
    action TEXT NOT NULL,
    scope TEXT NOT NULL,
    source TEXT NOT NULL,
    ask_id TEXT REFERENCES asks (ask_id),
    granted_at TEXT NOT NULL,
    recorded_by TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('active', 'spent', 'superseded', 'revoked')),
    superseded_by TEXT REFERENCES grants (grant_id),
    closed_at TEXT,
    note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS queue (
    queue_id TEXT PRIMARY KEY,
    grant_id TEXT NOT NULL REFERENCES grants (grant_id),
    when_json TEXT NOT NULL,
    requires TEXT NOT NULL,
    run TEXT NOT NULL,
    env TEXT NOT NULL,
    mode TEXT NOT NULL CHECK (mode IN ('model', 'direct')),
    expires_at TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('pending', 'claimed', 'done', 'failed', 'expired')),
    created_at TEXT NOT NULL,
    created_by TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS work (
    work_id TEXT PRIMARY KEY,
    what TEXT NOT NULL,
    location TEXT NOT NULL,
    next_step TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('open', 'done', 'dropped')),
    touched_at TEXT NOT NULL,
    touched_by TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS claims (
    event_id TEXT PRIMARY KEY,
    claimed_by TEXT NOT NULL,
    claimed_at TEXT NOT NULL,
    lease_until TEXT NOT NULL,
    holder_host TEXT NOT NULL,
    holder_pid INTEGER,
    outcome TEXT,
    finished_at TEXT
);
"""


class Refused(Exception):
    """The requested state transition is not allowed."""


class SchemaMismatch(Exception):
    """Rows from another schema version cannot be interpreted safely."""


def open_rows(path, *, begin_write: bool = False) -> sqlite3.Connection:
    """Create only our schema, atomically, leaving the wake's schema alone.

    A command keeps this transaction open so its first refusal also rolls back
    schema creation. Standalone callers get a committed, ready connection.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10, isolation_level=None)
    try:
        conn.execute("BEGIN IMMEDIATE")
        # executescript would commit an existing transaction before running DDL.
        statement = ""
        for line in ROWS_SCHEMA.splitlines(keepends=True):
            statement += line
            if sqlite3.complete_statement(statement):
                conn.execute(statement)
                statement = ""
        versions = conn.execute("SELECT version FROM rows_schema_version").fetchall()
        if not versions:
            conn.execute("INSERT INTO rows_schema_version VALUES (?)", (ROWS_SCHEMA_VERSION,))
        elif versions != [(ROWS_SCHEMA_VERSION,)]:
            raise SchemaMismatch(
                f"{path}: rows_schema_version is {versions}; expected {ROWS_SCHEMA_VERSION}"
            )
        if not begin_write:
            conn.commit()
    except BaseException:
        conn.rollback()
        conn.close()
        raise
    conn.row_factory = sqlite3.Row
    return conn


def one_line(text: str) -> str:
    return " ".join(text.split())


def append_log(path, now: datetime, by: str, verb: str, row_id: str, summary: str) -> None:
    stamp = now.astimezone(CENTRAL).strftime("%Y-%m-%d %-I:%M %p %Z")
    line = one_line(f"- {stamp} ({by}): rows {verb} {row_id}: {summary}")[:400] + "\n"
    data = line.encode("utf-8")
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        if os.write(fd, data) != len(data):
            raise OSError("short away-log write")
    finally:
        os.close(fd)


def identifier(value: str) -> str:
    if not ID_PATTERN.fullmatch(value):
        raise argparse.ArgumentTypeError(f"invalid id: {value!r}")
    return value


def utc(now: datetime) -> str:
    return now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    verbs = result.add_subparsers(dest="verb", required=True)
    for verb in ("ask", "answer", "grant", "close-grant", "work", "close-work", "import-packet"):
        command = verbs.add_parser(verb)
        command.add_argument("--db", type=Path, default=DEFAULT_DB)
        command.add_argument("--away-log", type=Path, default=DEFAULT_AWAY_LOG)
        command.add_argument("--by", required=True)
        if verb == "import-packet":
            command.add_argument("--packet", type=Path, default=DEFAULT_PACKET)
        else:
            command.add_argument("--id", type=identifier, required=True)
        if verb == "import-packet":
            continue
        elif verb == "ask":
            command.add_argument("--question", required=True)
        elif verb == "grant":
            command.add_argument("--action", type=identifier, required=True)
            command.add_argument("--scope", required=True)
            command.add_argument("--source", required=True)
            command.add_argument("--ask", type=identifier)
            command.add_argument("--supersedes", type=identifier, action="append", default=[])
        elif verb == "work":
            command.add_argument("--what", required=True)
            command.add_argument("--where", required=True)
            command.add_argument("--next", required=True)
        else:
            states = {
                "answer": ("granted", "declined", "withdrawn"),
                "close-grant": ("spent", "revoked"),
                "close-work": ("done", "dropped"),
            }
            command.add_argument("--state", choices=states[verb], required=True)
            if verb != "close-work":
                command.add_argument("--note", default="")
    return result


def find(conn, table: str, key: str, row_id: str):
    # Table and column names come only from this module, never command arguments.
    return conn.execute(f"SELECT * FROM {table} WHERE {key} = ?", (row_id,)).fetchone()


def new_id(conn, table: str, key: str, row_id: str) -> None:
    if find(conn, table, key, row_id) is not None:
        raise Refused(f"{key} {row_id} already exists")


def require_state(conn, table: str, key: str, row_id: str, state: str):
    row = find(conn, table, key, row_id)
    if row is None:
        raise Refused(f"unknown {key} {row_id}")
    if row["state"] != state:
        raise Refused(f"{key} {row_id} is {row['state']}; expected {state}")
    return row


def record_grant(conn, row_id, action, scope, source, ask_id, supersedes, stamp, by):
    new_id(conn, "grants", "grant_id", row_id)
    supersedes = list(dict.fromkeys(supersedes))
    for old_id in supersedes:
        require_state(conn, "grants", "grant_id", old_id, "active")
    for old in conn.execute(
        "SELECT grant_id FROM grants WHERE state = 'active' AND action = ? ORDER BY grant_id",
        (action,),
    ):
        if old["grant_id"] not in supersedes:
            raise Refused(
                f"active grant {old['grant_id']} has the same action; name it with --supersedes"
            )
    if ask_id is not None:
        require_state(conn, "asks", "ask_id", ask_id, "open")
    conn.execute(
        "INSERT INTO grants (grant_id, action, scope, source, ask_id, granted_at, recorded_by, state) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, 'active')",
        (row_id, action, scope, source, ask_id, stamp, by),
    )
    for old_id in supersedes:
        conn.execute(
            "UPDATE grants SET state = 'superseded', superseded_by = ?, closed_at = ? WHERE grant_id = ?",
            (row_id, stamp, old_id),
        )
    if ask_id is not None:
        conn.execute(
            "UPDATE asks SET state = 'granted', closed_at = ?, closed_by = ? WHERE ask_id = ?",
            (stamp, by, ask_id),
        )
    summary = f"{action}: {scope}"
    if supersedes:
        summary += f" (supersedes {', '.join(supersedes)})"
    if ask_id is not None:
        summary += f" (answers {ask_id})"
    return summary


def write_row(conn, args, stamp: str) -> str:
    if args.verb == "ask":
        new_id(conn, "asks", "ask_id", args.id)
        conn.execute(
            "INSERT INTO asks (ask_id, question, asked_by, asked_at, state) VALUES (?, ?, ?, ?, 'open')",
            (args.id, args.question, args.by, stamp),
        )
        return args.question
    if args.verb == "grant":
        return record_grant(conn, args.id, args.action, args.scope, args.source,
                            args.ask, args.supersedes, stamp, args.by)
    if args.verb == "work":
        row = find(conn, "work", "work_id", args.id)
        if row is not None and row["state"] != "open":
            raise Refused(f"work {args.id} is {row['state']}; record new work under a new id")
        conn.execute(
            "INSERT INTO work (work_id, what, location, next_step, state, touched_at, touched_by) "
            "VALUES (?, ?, ?, ?, 'open', ?, ?) ON CONFLICT (work_id) DO UPDATE SET "
            "what = excluded.what, location = excluded.location, next_step = excluded.next_step, "
            "touched_at = excluded.touched_at, touched_by = excluded.touched_by",
            (args.id, args.what, args.where, args.next, stamp, args.by),
        )
        return f"{args.what}; next: {args.next}"
    if args.verb == "answer":
        require_state(conn, "asks", "ask_id", args.id, "open")
        conn.execute(
            "UPDATE asks SET state = ?, closed_at = ?, closed_by = ?, note = ? WHERE ask_id = ?",
            (args.state, stamp, args.by, args.note, args.id),
        )
    elif args.verb == "close-grant":
        require_state(conn, "grants", "grant_id", args.id, "active")
        conn.execute(
            "UPDATE grants SET state = ?, closed_at = ?, note = ? WHERE grant_id = ?",
            (args.state, stamp, args.note, args.id),
        )
    elif args.verb == "close-work":
        require_state(conn, "work", "work_id", args.id, "open")
        conn.execute(
            "UPDATE work SET state = ?, touched_at = ?, touched_by = ? WHERE work_id = ?",
            (args.state, stamp, args.by, args.id),
        )
        return args.state
    return args.state + (f": {args.note}" if args.note else "")


def stored_time(value) -> bool:
    if not isinstance(value, str) or not TIME_PATTERN.fullmatch(value):
        return False
    try:
        datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return False
    return True


def packet_text(entry: dict, field: str, label: str, default=None) -> str:
    value = entry.get(field, default)
    if not isinstance(value, str):
        raise Refused(f"{label}: {field} must be a string")
    return value


def packet_time(entry: dict, field: str, label: str, fallback: str) -> str:
    if field not in entry:
        return fallback
    value = entry[field]
    if not stored_time(value):
        raise Refused(f"{label}: {field} must be UTC YYYY-MM-DDTHH:MM:SSZ")
    return value


def import_packet(conn, path: Path, by: str, stamp: str) -> str:
    try:
        raw = path.read_bytes()
        packet = json.loads(raw)
    except (OSError, ValueError, UnicodeError) as error:
        raise Refused(f"packet {path}: {error}") from error
    if not isinstance(packet, dict):
        raise Refused("packet must be an object")
    generated = packet.get("generated_at")
    if not stored_time(generated):
        generated = stamp
    authorizations = packet.get("authorizations", {})
    if not isinstance(authorizations, dict):
        raise Refused("authorizations must be an object")
    counts = {"approved": 0, "approval_required": 0, "work": 0}
    for lane in ("approved", "approval_required"):
        entries = authorizations.get(lane, [])
        if not isinstance(entries, list):
            raise Refused(f"{lane} must be a list")
        for index, entry in enumerate(entries):
            label = f"{lane}[{index}]"
            if not isinstance(entry, dict):
                raise Refused(f"{label}: entry must be an object")
            action = packet_text(entry, "action", label)
            if not ID_PATTERN.fullmatch(action):
                raise Refused(f"{label}: invalid action {action!r}")
            label += f" {action}"
            scope = packet_text(entry, "scope", label)
            source = packet_text(entry, "source_ref", label, "")
            if lane == "approved":
                granted_at = packet_time(entry, "granted_at", label, generated)
                record_grant(conn, action, action, scope, source or "packet", None, [], granted_at, by)
            else:
                new_id(conn, "asks", "ask_id", action)
                conn.execute(
                    "INSERT INTO asks (ask_id, question, asked_by, asked_at, state, note) "
                    "VALUES (?, ?, 'packet', ?, 'open', ?)",
                    (action, scope, generated, source),
                )
            counts[lane] += 1
    pending = packet.get("pending_decision", {})
    if not isinstance(pending, dict):
        raise Refused("pending_decision must be an object")
    if "question" in pending:
        question = packet_text(pending, "question", "pending_decision")
        if question:
            asked_at = packet_time(pending, "asked_at", "pending_decision", generated)
            target = packet_text(pending, "for", "pending_decision", "")
            new_id(conn, "asks", "ask_id", "pending_decision")
            conn.execute(
                "INSERT INTO asks (ask_id, question, asked_by, asked_at, state, note) "
                "VALUES ('pending_decision', ?, 'packet', ?, 'open', ?)",
                (question, asked_at, f"for {target}"),
            )
            counts["approval_required"] += 1
    next_step = packet_text(packet, "next_transition", "packet", "")
    if next_step:
        new_id(conn, "work", "work_id", "next_transition")
        conn.execute(
            "INSERT INTO work (work_id, what, location, next_step, state, touched_at, touched_by) "
            "VALUES ('next_transition', ?, ?, ?, 'open', ?, 'packet')",
            ("the packet's next transition", str(path), next_step, generated),
        )
        counts["work"] += 1
    digest = hashlib.sha256(raw).hexdigest()[:12]
    return (f"{counts['approved']} grants, {counts['approval_required']} asks, "
            f"{counts['work']} work rows from {path} (sha256 {digest})")


def main(argv: list[str], now: datetime | None = None) -> int:
    command = parser()
    try:
        args = command.parse_args(argv)
        if now is None:
            now = datetime.now(timezone.utc)
        if now.tzinfo is None or now.utcoffset() is None:
            command.error("now must be timezone-aware")
    except SystemExit as error:
        return error.code
    conn = None
    try:
        conn = open_rows(args.db, begin_write=True)
        if args.verb == "import-packet":
            args.id = args.packet.name
            summary = import_packet(conn, args.packet, args.by, utc(now))
        else:
            summary = write_row(conn, args, utc(now))
        conn.commit()
    except Refused as error:
        if conn is not None:
            conn.rollback()
        print(f"rows: refused: {one_line(str(error))}", file=sys.stderr)
        return 1
    except (OSError, sqlite3.Error, SchemaMismatch) as error:
        if conn is not None:
            conn.rollback()
        print(f"rows: database: {one_line(str(error))}", file=sys.stderr)
        return 3
    finally:
        if conn is not None:
            conn.close()
    try:
        append_log(args.away_log, now, args.by, args.verb, args.id, summary)
    except OSError as error:
        print(f"rows: row committed, but away-log append failed: {one_line(str(error))}", file=sys.stderr)
        return 5
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
