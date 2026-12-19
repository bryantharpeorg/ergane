#!/usr/bin/env python3
"""The only writer of the operator's asks, grants, queue, work and claims rows.

Writes commit to operator.db; all except prompt, seen, session-end and reconcile
then append one away-log line. This script records operator state; it never acts
on the floor. Standard library only,
including when run as isolated Python source with -c.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import socket
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

OPS = Path(os.environ.get("ERGANE_OPS_DIR") or Path.home() / "ergane-ops")
DEFAULT_DB = OPS / "operator" / "operator.db"
DEFAULT_AWAY_LOG = OPS / "away-log.md"
DEFAULT_PACKET = OPS / "operator" / "operator-packet.json"
CENTRAL = ZoneInfo("America/Chicago")
ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,63}$")
TIME_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
SESSION_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
PROMPT_ID_PATTERN = re.compile(r"[A-Za-z0-9-]{1,64}")
PROMPT_KEEP_DAYS = 30
SILENT_VERBS = ("prompt", "seen", "session-end", "reconcile")
ROWS_SCHEMA_VERSION = 3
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
CREATE TABLE IF NOT EXISTS row_lifecycle (
    kind TEXT NOT NULL CHECK (kind IN ('ask', 'grant', 'work')),
    row_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    session_id TEXT,
    done_when TEXT,
    review_after TEXT,
    review_note TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (kind, row_id)
);
CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    transcript_path TEXT NOT NULL DEFAULT '',
    holder_host TEXT NOT NULL DEFAULT '',
    holder_pid INTEGER,
    holder_start TEXT NOT NULL DEFAULT '',
    paused INTEGER NOT NULL DEFAULT 0 CHECK (paused IN (0, 1)),
    ended_at TEXT,
    end_reason TEXT
);
CREATE TABLE IF NOT EXISTS prompts (
    prompt_key INTEGER PRIMARY KEY,
    session_id TEXT NOT NULL,
    prompt_id TEXT NOT NULL DEFAULT '',
    submitted_at TEXT NOT NULL,
    reconciled_at TEXT,
    reconciled_by TEXT
);
CREATE TABLE IF NOT EXISTS operator_repos (
    slug TEXT PRIMARY KEY,
    checkout TEXT NOT NULL,
    landing_branch TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('active', 'closed')),
    added_at TEXT NOT NULL,
    added_by TEXT NOT NULL,
    closed_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS operator_repos_active_checkout
    ON operator_repos (checkout) WHERE state = 'active';
CREATE TABLE IF NOT EXISTS repo_scope (
    kind TEXT NOT NULL CHECK (kind IN ('ask', 'grant', 'work', 'session')),
    row_id TEXT NOT NULL,
    repo TEXT NOT NULL,
    PRIMARY KEY (kind, row_id)
);
"""
#: Created only by a `repo` command that records an identity, in that command's transaction.
IDENTITY_SCHEMA = """
CREATE TABLE IF NOT EXISTS repo_identity (
    slug TEXT PRIMARY KEY,
    github TEXT,
    target TEXT,
    recorded_at TEXT NOT NULL,
    recorded_by TEXT NOT NULL
);
"""


class Refused(Exception):
    """The requested state transition is not allowed."""


class RepositoryUsageError(Refused):
    """Repository selection is missing or conflicts with the turn's owner."""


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
        elif versions in ([(1,)], [(2,)]):
            conn.execute("UPDATE rows_schema_version SET version = ?", (ROWS_SCHEMA_VERSION,))
        elif versions != [(ROWS_SCHEMA_VERSION,)]:
            raise SchemaMismatch(
                f"{path}: rows_schema_version is {versions}; expected {ROWS_SCHEMA_VERSION}; 1 and 2 migrate"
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


def append_log(path, now: datetime, by: str, verb: str, row_id: str, summary: str, suffix: str = "",
               repo: str = "ergane") -> None:
    stamp = now.astimezone(CENTRAL).strftime("%Y-%m-%d %-I:%M %p %Z")
    label = f" ({repo})" if repo != "ergane" else ""
    line = one_line(f"- {stamp} ({by}): rows {verb} {row_id}{label}: {summary}")[:400 - len(suffix)] + suffix + "\n"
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


def repo_checkout(value: str) -> str:
    home = os.environ.get("HOME")
    if not home:
        raise argparse.ArgumentTypeError("HOME is not set")
    home = os.path.normpath(home)
    if (not re.fullmatch(r"(/[A-Za-z0-9._-]+)+", value)
            or any(part in (".", "..") for part in value.split("/"))
            or value == home or home.startswith(value + "/")):
        raise argparse.ArgumentTypeError("checkout must be an absolute safe path, neither HOME nor its ancestor")
    return value


def landing_branch(value: str) -> str:
    # No git ref has a . or .. segment, and the branch is put into a `gh api` path.
    if (not re.fullmatch(r"[A-Za-z0-9._/-]{1,100}", value)
            or any(part in (".", "..") for part in value.split("/"))):
        raise argparse.ArgumentTypeError("invalid landing branch")
    return value


def github_repository(value: str) -> str:
    if (not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,38}/[a-z0-9._-]{1,100}", value)
            or value.split("/")[1] in (".", "..")):
        raise argparse.ArgumentTypeError("--github must be a lower-case owner/name")
    return value


def session_identifier(value: str) -> str:
    if not SESSION_PATTERN.fullmatch(value):
        raise argparse.ArgumentTypeError(f"invalid session: {value!r}")
    return value


def prompt_identifier(value: str) -> str:
    if not PROMPT_ID_PATTERN.fullmatch(value):
        raise argparse.ArgumentTypeError(f"invalid prompt id: {value!r}")
    return value


def utc(now: datetime) -> str:
    return now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def canonical_json(value: str, kind: str) -> str:
    try:
        parsed = json.loads(value)
        # allow_nan=False also rejects non-JSON constants nested in a condition.
        canonical = json.dumps(parsed, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"invalid JSON: {error}") from error
    if kind == "when":
        valid = isinstance(parsed, dict) and bool(parsed)
        expected = "a nonempty JSON object"
    elif kind == "env":
        valid = isinstance(parsed, dict) and all(isinstance(item, str) for item in parsed.values())
        expected = "a JSON object of strings"
    else:
        valid = (isinstance(parsed, list) and all(isinstance(item, str) for item in parsed)
                 and (kind != "run" or bool(parsed)))
        expected = "a nonempty JSON list of strings" if kind == "run" else "a JSON list of strings"
    if not valid:
        raise argparse.ArgumentTypeError(f"{kind} must be {expected}")
    return canonical


def done_condition(value: str) -> str:
    canonical = canonical_json(value, "when")
    condition = json.loads(canonical)
    keys = set(condition)
    valid = (
        (keys == {"epic", "status"} and isinstance(condition["epic"], str)
         and bool(condition["epic"]) and condition["status"] == "COMPLETED")
        or (keys == {"pr", "state"} and type(condition["pr"]) is int
            and condition["pr"] > 0 and condition["state"] == "MERGED")
        or (keys == {"spec", "state"} and isinstance(condition["spec"], str)
            and re.fullmatch(r"[0-9]{3}-[a-z0-9-]+", condition["spec"]) is not None
            and condition["state"] == "landed")
    )
    if not valid:
        raise argparse.ArgumentTypeError("done-when must name a completed epic, merged pr or landed spec")
    return canonical


def expiry_time(value: str, label: str = "expires") -> str:
    if not stored_time(value):
        raise argparse.ArgumentTypeError(f"{label} must be UTC YYYY-MM-DDTHH:MM:SSZ")
    return value


def nonempty_note(value: str) -> str:
    if not value.strip():
        raise argparse.ArgumentTypeError("note must not be empty or blank")
    return value


def positive_integer(value: str, maximum: int | None = None) -> int:
    number = int(value)
    if number < 1 or (maximum is not None and number > maximum):
        limit = f"1 to {maximum}" if maximum is not None else "1 or more"
        raise argparse.ArgumentTypeError(f"must be {limit}")
    return number


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    verbs = result.add_subparsers(dest="verb", required=True)
    for verb in ("ask", "answer", "grant", "close-grant", "work", "close-work", "import-packet",
                 "queue", "claim", "finish", "expire", "keep", "repo", "close-repo", *SILENT_VERBS):
        command = verbs.add_parser(verb, allow_abbrev=False)
        command.add_argument("--db", type=Path, default=None)
        command.add_argument("--away-log", type=Path, default=None)
        command.add_argument("--by", required=True)
        command.add_argument("--session", type=session_identifier, required=verb in SILENT_VERBS)
        if verb not in ("repo", "close-repo", "claim", "finish", "expire"):
            command.add_argument("--repo", type=identifier)
        if verb in ("ask", "grant", "work"):
            command.add_argument("--at", type=lambda value: expiry_time(value, "at"))
        if verb in ("grant", "work"):
            command.add_argument("--done-when", type=done_condition)
        if verb == "import-packet":
            command.add_argument("--packet", type=Path, default=DEFAULT_PACKET)
        elif verb not in SILENT_VERBS:
            command.add_argument("--id", type=identifier, required=True)
        if verb == "repo":
            command.add_argument("--checkout", type=repo_checkout, required=True)
            command.add_argument("--landing-branch", type=landing_branch, required=True)
            command.add_argument("--github", type=github_repository)
            command.add_argument("--target", type=repo_checkout)
        elif verb in ("import-packet", "expire", "close-repo"):
            continue
        elif verb in ("prompt", "seen"):
            command.add_argument("--pid", type=positive_integer, required=True)
            command.add_argument("--start", default="")
            command.add_argument("--transcript")
            if verb == "prompt":
                command.add_argument("--prompt-id", type=prompt_identifier)
            else:
                command.add_argument("--paused", type=int, choices=(0, 1), default=0)
        elif verb == "session-end":
            command.add_argument("--reason", type=identifier, required=True)
            command.add_argument("--transcript")
        elif verb == "reconcile":
            command.add_argument("--through", type=positive_integer, required=True)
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
        elif verb == "keep":
            command.add_argument("--kind", choices=("ask", "grant", "work"), required=True)
            command.add_argument("--until", type=lambda value: expiry_time(value, "until"), required=True)
            command.add_argument("--note", type=nonempty_note, required=True)
        elif verb == "queue":
            command.add_argument("--grant", type=identifier, required=True)
            command.add_argument("--when", type=lambda value: canonical_json(value, "when"), required=True)
            command.add_argument("--run", type=lambda value: canonical_json(value, "run"), required=True)
            command.add_argument("--requires", type=lambda value: canonical_json(value, "requires"), default="[]")
            command.add_argument("--env", type=lambda value: canonical_json(value, "env"), default="{}")
            command.add_argument("--mode", choices=("model", "direct"), default="model")
            command.add_argument("--expires", type=expiry_time, required=True)
        elif verb == "claim":
            command.add_argument("--lease-min", type=lambda value: positive_integer(value, 240), default=30)
            command.add_argument("--pid", type=positive_integer)
        elif verb == "finish":
            command.add_argument("--outcome", choices=("done", "failed"), required=True)
            command.add_argument("--note", default="")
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


def has_table(conn, name):
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def recorded_paths(conn):
    """Each active repository's recorded path: its target, or its checkout unless it is `ergane`."""
    targets = {row["slug"]: row["target"] for row in conn.execute("SELECT slug, target FROM repo_identity")}
    return {row["slug"]: targets.get(row["slug"]) or (row["checkout"] if row["slug"] != "ergane" else None)
            for row in conn.execute("SELECT slug, checkout FROM operator_repos WHERE state='active' ORDER BY slug")}


def record_repo(conn, args, stamp):
    if args.verb == "close-repo":
        if args.id == "ergane":
            raise Refused("the home repository is never closed")
        require_state(conn, "operator_repos", "slug", args.id, "active")
        conn.execute("UPDATE operator_repos SET state='closed', closed_at=? WHERE slug=?", (stamp, args.id))
        return "closed"
    old = find(conn, "operator_repos", "slug", args.id)
    identity = find(conn, "repo_identity", "slug", args.id) if has_table(conn, "repo_identity") else None
    new_values = {key: value for key, value in (("github", args.github), ("target", args.target))
                  if value is not None and (identity is None or identity[key] != value)}
    if (old is not None and old["state"] == "active" and old["checkout"] == args.checkout
            and old["landing_branch"] == args.landing_branch and not new_values):
        return None
    other = conn.execute(
        "SELECT slug FROM operator_repos WHERE checkout=? AND state='active' AND slug<>?",
        (args.checkout, args.id),
    ).fetchone()
    if other is not None:
        raise Refused(f"checkout {args.checkout} belongs to active repository {other['slug']}")
    conn.execute(
        "INSERT INTO operator_repos VALUES (?, ?, ?, 'active', ?, ?, NULL) "
        "ON CONFLICT (slug) DO UPDATE SET checkout=excluded.checkout, "
        "landing_branch=excluded.landing_branch, state='active', closed_at=NULL",
        (args.id, args.checkout, args.landing_branch, stamp, args.by),
    )
    if new_values:  # the table exists only once an identity has been recorded
        conn.execute(IDENTITY_SCHEMA)
        conn.execute(
            "INSERT INTO repo_identity (slug, github, target, recorded_at, recorded_by) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT (slug) DO UPDATE SET github=COALESCE(excluded.github, repo_identity.github), "
            "target=COALESCE(excluded.target, repo_identity.target), "
            "recorded_at=excluded.recorded_at, recorded_by=excluded.recorded_by",
            (args.id, args.github, args.target, stamp, args.by),
        )
    summary = f"{args.checkout} lands on {args.landing_branch}"
    if has_table(conn, "repo_identity"):
        # No two active repositories may share a recorded path, so no epic's path names two.
        paths = recorded_paths(conn)
        mine = paths.get(args.id)
        for slug, path in paths.items():
            if mine is not None and slug != args.id and path == mine:
                raise Refused(f"{mine} is already {slug}'s recorded path")
        recorded = find(conn, "repo_identity", "slug", args.id)
        if recorded is not None:
            summary += "".join(f"; {label} {recorded[key]}" for key, label in (("github", "GitHub"),
                                                                          ("target", "epics at"))
                               if recorded[key])
    return summary


def row_repo(conn, kind, row_id):
    row = conn.execute("SELECT repo FROM repo_scope WHERE kind=? AND row_id=?", (kind, row_id)).fetchone()
    return row["repo"] if row is not None else "ergane"


def record_scope(conn, kind, row_id, repo):
    conn.execute(
        "INSERT INTO repo_scope VALUES (?, ?, ?) ON CONFLICT (kind, row_id) DO UPDATE SET repo=excluded.repo",
        (kind, row_id, repo),
    )


def active_repo(conn, repo):
    if repo != "ergane":
        row = find(conn, "operator_repos", "slug", repo)
        if row is None or row["state"] != "active":
            raise Refused(f"{repo} is not an active operator repository")
    return repo


def resolve_repo(conn, args):
    """Resolve a named owner; None leaves an existing row's owner in charge."""
    if args.verb == "reconcile":
        return None
    if "ERGANE_TURN_DIR" in os.environ:
        repo = active_repo(conn, os.environ.get("ERGANE_OPERATOR_REPO") or "ergane")
        if args.repo is not None and args.repo != repo:
            raise RepositoryUsageError(f"inside a turn the repository is {repo}; --repo cannot change it")
        return repo
    repo = getattr(args, "repo", None) or os.environ.get("ERGANE_OPERATOR_REPO")
    if repo is not None:
        return active_repo(conn, repo)
    if args.session is not None:
        session = conn.execute(
            "SELECT repo FROM repo_scope WHERE kind='session' AND row_id=?", (args.session,),
        ).fetchone()
        if session is not None:
            return session["repo"]
    return None


def existing_repo(conn, kind, row_id, resolved):
    repo = row_repo(conn, kind, row_id)
    if resolved is not None and resolved != repo:
        raise Refused(f"{kind} {row_id} belongs to {repo}")
    return repo


def command_repo(conn, args):
    """Bind row transitions before they can change any data."""
    if args.verb in ("repo", "close-repo", "claim", "finish", "expire", "import-packet"):
        return "ergane"
    resolved = resolve_repo(conn, args)
    kind = {"answer": "ask", "close-grant": "grant", "close-work": "work"}.get(args.verb)
    if args.verb == "keep":
        kind = args.kind
    if args.verb == "work" and find(conn, "work", "work_id", args.id) is not None:
        kind = "work"
    if kind is not None:
        return existing_repo(conn, kind, args.id, resolved)
    if args.verb == "queue":
        repo = existing_repo(conn, "grant", args.grant, resolved)
        # The wake records landing_tip_moved for Ergane's landing tip only, so another repository's row could never
        # come due on it.
        if repo != "ergane" and "landing_tip_moved" in json.loads(args.when):
            raise Refused(f"{repo}'s queued rows wait on an epic or a node; landing_tip_moved is ergane's landing tip")
        return repo
    if args.verb == "grant" and args.ask is not None:
        return existing_repo(conn, "ask", args.ask, resolved)
    if args.verb in ("ask", "grant", "work") and resolved is None:
        if conn.execute("SELECT 1 FROM operator_repos WHERE state='active' AND slug<>'ergane'").fetchone():
            raise RepositoryUsageError("name the repository with --repo, or pass --session")
        return "ergane"
    return resolved or "ergane"


def record_lifecycle(conn, kind, row_id, created_at, *, session_id=None, done_when=None,
                     review_after=None, review_note=""):
    # created_at is insert-only, including when an old row first gets metadata.
    conn.execute(
        "INSERT INTO row_lifecycle (kind, row_id, created_at, session_id, done_when, review_after, review_note) "
        "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (kind, row_id) DO UPDATE SET "
        "session_id = COALESCE(excluded.session_id, row_lifecycle.session_id), "
        "done_when = COALESCE(excluded.done_when, row_lifecycle.done_when), "
        "review_after = COALESCE(excluded.review_after, row_lifecycle.review_after), "
        "review_note = CASE WHEN excluded.review_after IS NOT NULL THEN excluded.review_note "
        "ELSE row_lifecycle.review_note END",
        (kind, row_id, created_at, session_id, done_when, review_after, review_note),
    )


def record_grant(conn, row_id, action, scope, source, ask_id, supersedes, stamp, by, granted_at=None,
                 repo="ergane"):
    new_id(conn, "grants", "grant_id", row_id)
    supersedes = list(dict.fromkeys(supersedes))
    for old_id in supersedes:
        require_state(conn, "grants", "grant_id", old_id, "active")
        existing_repo(conn, "grant", old_id, repo)
    for old in conn.execute(
        "SELECT grant_id FROM grants WHERE state = 'active' AND action = ? "
        "AND COALESCE((SELECT repo FROM repo_scope WHERE kind='grant' AND row_id=grant_id), 'ergane') = ? "
        "ORDER BY grant_id",
        (action, repo),
    ):
        if old["grant_id"] not in supersedes:
            raise Refused(
                f"active grant {old['grant_id']} has the same action; name it with --supersedes"
            )
    if ask_id is not None:
        require_state(conn, "asks", "ask_id", ask_id, "open")
        existing_repo(conn, "ask", ask_id, repo)
    conn.execute(
        "INSERT INTO grants (grant_id, action, scope, source, ask_id, granted_at, recorded_by, state) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, 'active')",
        (row_id, action, scope, source, ask_id, granted_at or stamp, by),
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


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def record_claim(conn, args, stamp: str) -> str:
    # open_rows(begin_write=True) already holds BEGIN IMMEDIATE before any read.
    held = find(conn, "claims", "event_id", args.id)
    host = socket.gethostname()
    if held is not None:
        if held["outcome"] is not None:
            raise Refused(f"already finished: {held['outcome']}")
        if held["lease_until"] > stamp:
            raise Refused(f"held by {held['claimed_by']} until {held['lease_until']}")
        if held["holder_host"] != host:
            raise Refused(f"the lease lapsed, but the holder ran on {held['holder_host']}")
        if held["holder_pid"] is not None and alive(held["holder_pid"]):
            raise Refused(f"the lease lapsed, but holder pid {held['holder_pid']} is alive")

    queued = find(conn, "queue", "queue_id", args.id)
    if queued is not None:
        if held is None and queued["state"] != "pending":
            raise Refused(f"queued row is {queued['state']}")
        if queued["expires_at"] <= stamp:
            raise Refused(f"past its expiry {queued['expires_at']}")
        grant = find(conn, "grants", "grant_id", queued["grant_id"])
        state = grant["state"] if grant is not None else "missing"
        if state != "active":
            raise Refused(f"grant {queued['grant_id']} is {state}")
    elif held is None:
        events_exist = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'events'"
        ).fetchone()
        if not events_exist or find(conn, "events", "event_id", args.id) is None:
            raise Refused("unknown id")

    lease_until = utc(datetime.fromisoformat(stamp) + timedelta(minutes=args.lease_min))
    if held is None:
        conn.execute(
            "INSERT INTO claims (event_id, claimed_by, claimed_at, lease_until, holder_host, holder_pid) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (args.id, args.by, stamp, lease_until, host, args.pid),
        )
        summary = f"claimed until {lease_until}"
    else:
        conn.execute(
            "UPDATE claims SET claimed_by = ?, claimed_at = ?, lease_until = ?, holder_host = ?, "
            "holder_pid = ? WHERE event_id = ?",
            (args.by, stamp, lease_until, host, args.pid, args.id),
        )
        summary = f"reclaimed from {held['claimed_by']} until {lease_until}"
    if queued is not None:
        conn.execute(
            "UPDATE queue SET state = 'claimed', updated_at = ? WHERE queue_id = ?", (stamp, args.id),
        )
    return summary


def record_session(conn, args, stamp: str) -> str:
    if args.verb == "reconcile":
        result = conn.execute(
            "UPDATE prompts SET reconciled_at = ?, reconciled_by = ? "
            "WHERE session_id = ? AND prompt_key <= ? AND reconciled_at IS NULL",
            (stamp, args.by, args.session, args.through),
        )
        if not result.rowcount:
            raise Refused(f"no unreconciled prompts for session {args.session} through {args.through}")
        return ""

    if args.repo is not None:
        record_scope(conn, "session", args.session, args.repo)
    # Transcript omission preserves the previous path, including on session end.
    conn.execute(
        "INSERT INTO sessions (session_id, first_seen_at, last_seen_at, transcript_path) "
        "VALUES (?, ?, ?, COALESCE(?, '')) ON CONFLICT (session_id) DO UPDATE SET "
        "last_seen_at = excluded.last_seen_at, "
        "transcript_path = COALESCE(?, sessions.transcript_path)",
        (args.session, stamp, stamp, args.transcript, args.transcript),
    )
    if args.verb == "session-end":
        conn.execute("UPDATE sessions SET ended_at = ?, end_reason = ? WHERE session_id = ?",
                     (stamp, args.reason, args.session))
        return ""

    conn.execute(
        "UPDATE sessions SET holder_host = ?, holder_pid = ?, holder_start = ?, paused = ? "
        "WHERE session_id = ?",
        (socket.gethostname(), args.pid, args.start, getattr(args, "paused", 0), args.session),
    )
    if args.verb == "seen":
        return ""
    conn.execute("UPDATE sessions SET ended_at = NULL, end_reason = NULL WHERE session_id = ?",
                 (args.session,))
    prompt_key = conn.execute(
        "INSERT INTO prompts (session_id, prompt_id, submitted_at) VALUES (?, ?, ?)",
        (args.session, args.prompt_id or "", stamp),
    ).lastrowid
    if PROMPT_KEEP_DAYS is not None:
        cutoff = utc(datetime.fromisoformat(stamp) - timedelta(days=PROMPT_KEEP_DAYS))
        conn.execute("DELETE FROM prompts WHERE reconciled_at < ?", (cutoff,))
        conn.execute(
            "DELETE FROM sessions WHERE last_seen_at < ? "
            "AND NOT EXISTS (SELECT 1 FROM prompts WHERE prompts.session_id = sessions.session_id)",
            (cutoff,),
        )
    return str(prompt_key)


def write_row(conn, args, stamp: str) -> str | None:
    if args.verb in ("repo", "close-repo"):
        return record_repo(conn, args, stamp)
    if args.verb in SILENT_VERBS:
        return record_session(conn, args, stamp)
    row_time = getattr(args, "at", None) or stamp
    if row_time > stamp:
        raise Refused(f"--at {row_time} is after now")
    if args.verb == "keep":
        table, key, state, time_column = {
            "ask": ("asks", "ask_id", "open", "asked_at"),
            "grant": ("grants", "grant_id", "active", "granted_at"),
            "work": ("work", "work_id", "open", "touched_at"),
        }[args.kind]
        row = require_state(conn, table, key, args.id, state)
        if args.until <= stamp:
            raise Refused(f"until {args.until} must be after now")
        record_lifecycle(conn, args.kind, args.id, row[time_column],
                         review_after=args.until, review_note=args.note)
        return f"{args.kind} until {args.until}: {args.note}"
    if args.verb == "claim":
        return record_claim(conn, args, stamp)
    if args.verb == "expire":
        row = require_state(conn, "queue", "queue_id", args.id, "pending")
        if row["expires_at"] > stamp:
            raise Refused(f"not past its expiry {row['expires_at']}")
        conn.execute("UPDATE queue SET state='expired', updated_at=? WHERE queue_id=?", (stamp, args.id))
        return f"expired at {row['expires_at']}"
    if args.verb == "finish":
        held = find(conn, "claims", "event_id", args.id)
        if held is None:
            raise Refused(f"unknown claim {args.id}")
        if held["outcome"] is not None:
            raise Refused(f"already finished: {held['outcome']}")
        if held["claimed_by"] != args.by:
            raise Refused(f"held by {held['claimed_by']}")
        outcome = args.outcome + (f": {args.note}" if args.note else "")
        conn.execute(
            "UPDATE claims SET outcome = ?, finished_at = ? WHERE event_id = ?",
            (outcome, stamp, args.id),
        )
        conn.execute(
            "UPDATE queue SET state = ?, updated_at = ? WHERE queue_id = ?",
            (args.outcome, stamp, args.id),
        )
        return outcome
    if args.verb == "queue":
        require_state(conn, "grants", "grant_id", args.grant, "active")
        if args.expires <= stamp:
            raise Refused(f"expiry {args.expires} must be after now")
        new_id(conn, "queue", "queue_id", args.id)
        conn.execute(
            "INSERT INTO queue (queue_id, grant_id, when_json, requires, run, env, mode, expires_at, "
            "state, created_at, created_by, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?)",
            (args.id, args.grant, args.when, args.requires, args.run, args.env, args.mode,
             args.expires, stamp, args.by, stamp),
        )
        return f"grant {args.grant}, when {args.when}, expires {args.expires}"
    if args.verb == "ask":
        new_id(conn, "asks", "ask_id", args.id)
        conn.execute(
            "INSERT INTO asks (ask_id, question, asked_by, asked_at, state) VALUES (?, ?, ?, ?, 'open')",
            (args.id, args.question, args.by, row_time),
        )
        record_lifecycle(conn, "ask", args.id, row_time, session_id=args.session)
        record_scope(conn, "ask", args.id, args.row_repo)
        return args.question
    if args.verb == "grant":
        summary = record_grant(conn, args.id, args.action, args.scope, args.source,
                               args.ask, args.supersedes, stamp, args.by, granted_at=row_time,
                               repo=args.row_repo)
        record_lifecycle(conn, "grant", args.id, row_time, session_id=args.session, done_when=args.done_when)
        record_scope(conn, "grant", args.id, args.row_repo)
        return summary
    if args.verb == "work":
        row = find(conn, "work", "work_id", args.id)
        if row is not None and row["state"] != "open":
            raise Refused(f"work {args.id} is {row['state']}; record new work under a new id")
        if row is not None and args.at is not None and row_time < row["touched_at"]:
            raise Refused(f"--at {row_time} is earlier than touched_at {row['touched_at']}")
        conn.execute(
            "INSERT INTO work (work_id, what, location, next_step, state, touched_at, touched_by) "
            "VALUES (?, ?, ?, ?, 'open', ?, ?) ON CONFLICT (work_id) DO UPDATE SET "
            "what = excluded.what, location = excluded.location, next_step = excluded.next_step, "
            "touched_at = excluded.touched_at, touched_by = excluded.touched_by",
            (args.id, args.what, args.where, args.next, row_time, args.by),
        )
        created_at = row["touched_at"] if row is not None else row_time
        record_lifecycle(conn, "work", args.id, created_at, session_id=args.session, done_when=args.done_when)
        if row is None:
            record_scope(conn, "work", args.id, args.row_repo)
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
        if args.verb in SILENT_VERBS:
            args.id = args.session
        if now is None:
            now = datetime.now(timezone.utc)
        if now.tzinfo is None or now.utcoffset() is None:
            command.error("now must be timezone-aware")
    except SystemExit as error:
        return error.code
    if "ERGANE_TURN_DIR" in os.environ and (args.db is not None or args.away_log is not None):
        print("rows: refused: no path flags inside a turn", file=sys.stderr)
        return 2
    if "ERGANE_TURN_DIR" in os.environ and args.verb in ("repo", "close-repo"):
        print("rows: refused: repositories cannot change inside a turn", file=sys.stderr)
        return 2
    if args.verb == "import-packet" and any(
        repo not in (None, "", "ergane") for repo in (args.repo, os.environ.get("ERGANE_OPERATOR_REPO"))
    ):
        print("rows: refused: import-packet writes only ergane's unscoped rows", file=sys.stderr)
        return 2
    args.db = args.db if args.db is not None else DEFAULT_DB
    args.away_log = args.away_log if args.away_log is not None else DEFAULT_AWAY_LOG
    conn = None
    try:
        conn = open_rows(args.db, begin_write=True)
        args.row_repo = command_repo(conn, args)
        if args.verb == "import-packet":
            args.id = args.packet.name
            summary = import_packet(conn, args.packet, args.by, utc(now))
        else:
            summary = write_row(conn, args, utc(now))
        if summary is None:
            conn.rollback()
            return 0
        conn.commit()
    except Refused as error:
        if conn is not None:
            conn.rollback()
        print(f"rows: refused: {one_line(str(error))}", file=sys.stderr)
        return 2 if isinstance(error, RepositoryUsageError) else 1
    except (OSError, sqlite3.Error, SchemaMismatch) as error:
        if conn is not None:
            conn.rollback()
        print(f"rows: database: {one_line(str(error))}", file=sys.stderr)
        return 3
    finally:
        if conn is not None:
            conn.close()
    if args.verb in SILENT_VERBS:
        if args.verb == "prompt":
            print(summary)
        return 0
    try:
        suffix = f" (at {args.at})" if getattr(args, "at", None) is not None else ""
        if args.session is not None:
            suffix += f" [session {args.session}]"
        append_log(args.away_log, now, args.by, args.verb, args.id, summary, suffix, args.row_repo)
    except OSError as error:
        print(f"rows: row committed, but away-log append failed: {one_line(str(error))}", file=sys.stderr)
        return 5
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
