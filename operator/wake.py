#!/usr/bin/env python3
"""Record Ergane's floor in operator.db: a model-free wake, in dry-run.

One wake reads the floor from live sources and writes one `wakes` row: the
running epics with their nodes, the escalations and questions still waiting,
and the landing branch's tip. The floor then has a record that does not depend
on any operator session being open.

It reads only, and acts on nothing: no signal, termination, reset, fetch, push,
merge or answer. Nothing is done with what it records until phase 2. It writes
nothing but its database: no away-log line, no packet, nothing under the
checkout.

Standard library only, so it runs as `python3 -I operator/wake.py --dry-run`.
The launcher (operator/wake-current.sh) runs it from the current worker's
deployed tree.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

# Runtime state stays outside git, where the brief keeps its packet and away-log.
OPS = Path(os.environ.get("ERGANE_OPS_DIR") or Path.home() / "ergane-ops")
DEFAULT_DB = OPS / "operator" / "operator.db"
TEMPORAL = Path.home() / ".temporalio" / "bin" / "temporal"
# Operator tooling for this one repository, as the brief's dials are: not
# factory code, so nothing here reads ergane.yaml.
NAMESPACE = "factory"
LANDING_BRANCH = "ergane-buildout"
READ_TIMEOUT_S = 15
EPIC_QUERY = "epic_status"
STORE = Path.home() / ".local/state/ergane/runtime/verification.db"

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS wakes (
    wake_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    taken_at      TEXT NOT NULL,           -- UTC, ISO 8601, ends in Z
    outcome       TEXT NOT NULL,           -- 'ok' or 'unavailable: <source>: <message>'
    digest        TEXT,                    -- SHA-256 hex of the canonical snapshot; NULL unless ok
    snapshot      TEXT,                    -- canonical JSON; only when digest differs from the last ok wake's
    noise         INTEGER NOT NULL DEFAULT 0,
    skipped_other INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS events (
    event_id  TEXT PRIMARY KEY,            -- SHA-256 hex of kind + "\\n" + subject
    wake_id   INTEGER NOT NULL REFERENCES wakes (wake_id),
    class     TEXT NOT NULL CHECK (class IN ('milestone', 'needs_judgment', 'deadline')),
    kind      TEXT NOT NULL,
    subject   TEXT NOT NULL,
    target    TEXT NOT NULL CHECK (target IN ('ergane', 'unknown')),
    detail    TEXT NOT NULL,               -- JSON object
    would     TEXT NOT NULL
);
"""

#: What one wake keeps for each node of a running epic, and for each epic besides its nodes.
NODE_KEYS = ("state", "attempt", "landing_state", "pr_number")
EPIC_KEYS = ("epic_state", "target_repo", "worker_revision")
#: The workflow types whose store rows wait on the operator, by the table that holds the rows.
PENDING = {"escalations": "EscalationWorkflow", "questions": "QuestionWorkflow"}
#: A running waiting-workflow with no unresolved store row: kept, with nothing known but its id.
UNJOINED = {"epic": None, "node": None, "expires_at": None}
SHA = re.compile(r"[0-9a-f]{40,64}")


class SourceUnavailable(Exception):
    """A source failed, so the floor is unknown. It is never read as an empty floor."""

    def __init__(self, source: str, message: str):
        super().__init__(f"{source}: {message}")
        self.source = source
        self.message = message


class SchemaMismatch(Exception):
    """The database was written by a wake speaking another schema version."""


def open_db(path) -> sqlite3.Connection:
    """Open operator.db read-write, creating its directory and SCHEMA once.

    A database at another schema version is refused, never upgraded: its rows
    mean something this wake does not know.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, isolation_level=None)
    try:
        conn.execute("BEGIN IMMEDIATE")
        statement = ""
        for line in SCHEMA.splitlines(keepends=True):  # one statement at a time, to keep one transaction
            statement += line
            if sqlite3.complete_statement(statement):
                conn.execute(statement)
                statement = ""
        versions = conn.execute("SELECT version FROM schema_version").fetchall()
        if not versions:
            conn.execute("INSERT INTO schema_version (version) VALUES (?)", (SCHEMA_VERSION,))
            conn.commit()
        elif versions == [(SCHEMA_VERSION,)]:
            conn.rollback()
        else:
            conn.rollback()
            found = ", ".join(str(row[0]) for row in versions)
            raise SchemaMismatch(f"{path} is at schema version {found}; this wake speaks {SCHEMA_VERSION}")
    except BaseException:
        conn.close()
        raise
    return conn


def run_read(argv: list[str], *, env_script: bool, checkout: Path) -> str:
    """The default runner: one read-only command in the checkout, and its stdout.

    With `env_script`, the command runs after scripts/ergane-env.sh was
    evaluated silently, as the brief runs its temporal reads.
    """
    if env_script:
        argv = ["bash", "-c", 'eval "$(scripts/ergane-env.sh)" >/dev/null 2>&1 && exec "$@"', "_", *argv]
    result = subprocess.run(
        argv, cwd=checkout, capture_output=True, text=True, timeout=READ_TIMEOUT_S,
        stdin=subprocess.DEVNULL,
    )
    if result.returncode != 0:
        tail = (result.stderr or result.stdout).strip().splitlines()
        raise RuntimeError(tail[-1] if tail else f"exit {result.returncode}")
    return result.stdout


class CliSources:
    """The floor's sources. Every read goes through `runner(argv, *, env_script) -> str`.

    A test passes a runner of its own and a `store_path`; nothing else reaches
    the outside. Each method raises SourceUnavailable when its source fails.
    """

    def __init__(self, checkout, runner=None, store_path=None):
        self.checkout = Path(checkout)
        self.store_path = Path(store_path or os.environ.get("ERGANE_VERIFICATION_DB_PATH") or STORE)
        self.runner = runner or (lambda argv, env_script: run_read(argv, env_script=env_script, checkout=self.checkout))

    def _read(self, source: str, argv: list[str], env_script: bool = False) -> str:
        try:
            return self.runner(argv, env_script=env_script)
        except Exception as error:
            tail = str(error).strip().splitlines()
            raise SourceUnavailable(source, tail[-1] if tail else type(error).__name__) from error

    def _temporal(self, source: str, *args: str, run_id: str | None = None):
        argv = [str(TEMPORAL), *args, "--namespace", NAMESPACE]
        if run_id:
            argv += ["--run-id", run_id]
        text = self._read(source, [*argv, "-o", "json"], env_script=True)
        try:
            return json.loads(text)
        except ValueError as error:
            raise SourceUnavailable(source, f"not JSON: {text.strip()[:120]}") from error

    def running(self) -> list[dict]:
        """The running workflows, each as {type, workflow_id, run_id}."""
        items = self._temporal("workflow list", "workflow", "list", "--query", "ExecutionStatus='Running'",
                               "--limit", "500")
        if not isinstance(items, list):
            raise SourceUnavailable("workflow list", "the list is not a JSON array")
        try:
            return [{"type": item["type"]["name"], "workflow_id": item["execution"]["workflowId"],
                     "run_id": item["execution"]["runId"]} for item in items]
        except (KeyError, TypeError) as error:
            raise SourceUnavailable("workflow list", "a workflow has no execution or type") from error

    def epic_status(self, workflow_id: str, run_id: str | None = None) -> dict:
        """The epic's answer to the `epic_status` query, for a running epic or a completed one."""
        answer = self._temporal("epic_status", "workflow", "query", "-w", workflow_id, "--type", EPIC_QUERY,
                                run_id=run_id)
        try:
            return answer["queryResult"][0]
        except (KeyError, IndexError, TypeError) as error:
            raise SourceUnavailable("epic_status", f"{workflow_id} answered no {EPIC_QUERY}") from error

    def describe(self, workflow_id: str, run_id: str | None = None) -> dict:
        """The workflow's `workflowExecutionInfo`."""
        answer = self._temporal("describe", "workflow", "describe", "-w", workflow_id, run_id=run_id)
        try:
            return answer["workflowExecutionInfo"]
        except (KeyError, TypeError) as error:
            raise SourceUnavailable("describe", f"{workflow_id} has no workflowExecutionInfo") from error

    def store_pending(self) -> dict[str, list[dict]]:
        """The store's unresolved escalation and question rows, by table.

        Each row is {id, epic_id, node_id, expires_at}, where `id` is its
        workflow id. The store is opened read-only.
        """
        pending = {}
        try:
            conn = sqlite3.connect(f"file:{self.store_path}?mode=ro", uri=True)
            try:
                for table in PENDING:
                    pending[table] = [
                        dict(zip(("id", "epic_id", "node_id", "expires_at"), row))
                        for row in conn.execute(
                            f"SELECT workflow_id, epic_id, node_id, expires_at FROM {table} WHERE resolution IS NULL")
                    ]
            finally:
                conn.close()
        except sqlite3.Error as error:
            raise SourceUnavailable("verification store", str(error)) from error
        return pending

    def landing_tip(self) -> str:
        """The landing branch's commit on GitHub."""
        tip = self._read("landing tip", ["gh", "api", f"repos/{{owner}}/{{repo}}/branches/{LANDING_BRANCH}",
                                          "--jq", ".commit.sha"]).strip()
        if not SHA.fullmatch(tip):
            raise SourceUnavailable("landing tip", f"not a commit id: {tip[:80]}")
        return tip

    def remote_url(self, path) -> str:
        """A checkout's `origin`, read through git in that checkout."""
        return self._read("origin", ["git", "-C", str(path), "remote", "get-url", "origin"]).strip()


def take_snapshot(sources) -> dict:
    """The floor as one mapping. Any failed source raises SourceUnavailable.

    A waiting workflow is joined to its store row by id. A workflow with no
    unresolved row is still recorded, with nothing known but its id. A row with
    no running workflow is not waiting, and is left out.
    """
    snapshot = {"landing_tip": None, "epics": {}, "escalations": {}, "questions": {}}
    running = sources.running()
    for item in running:
        if item["type"] != "EpicWorkflow":
            continue
        status = sources.epic_status(item["workflow_id"], item["run_id"])
        nodes = status.get("nodes")
        if not isinstance(nodes, dict) or not isinstance(status.get("epic_state"), str):
            raise SourceUnavailable("epic_status", f"{item['workflow_id']} has no epic_state or nodes")
        snapshot["epics"][item["workflow_id"]] = {
            "run_id": item["run_id"],
            **{key: status.get(key) for key in EPIC_KEYS},
            "nodes": {node_id: {key: node.get(key) for key in NODE_KEYS} for node_id, node in nodes.items()},
        }
    pending = sources.store_pending()
    for table, workflow_type in PENDING.items():
        rows = {row["id"]: row for row in pending[table]}
        for item in running:
            if item["type"] != workflow_type:
                continue
            row = rows.get(item["workflow_id"])
            if row:
                snapshot[table][item["workflow_id"]] = {
                    "epic": f"epic-{row['epic_id']}", "node": row["node_id"], "expires_at": row["expires_at"]}
            else:
                snapshot[table][item["workflow_id"]] = dict(UNJOINED)
    snapshot["landing_tip"] = sources.landing_tip()
    return snapshot


def canonical(snapshot: dict) -> str:
    """The snapshot's one text, the same for any two equal snapshots."""
    return json.dumps(snapshot, sort_keys=True, separators=(",", ":"))


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def wake(sources, db_path, now: datetime) -> int:
    """Record one wake: a `wakes` row for the floor the sources report, or for why they could not.

    Returns the new row's wake_id.
    """
    conn = open_db(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        taken_at = now.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        try:
            text = canonical(take_snapshot(sources))
        except SourceUnavailable as error:
            # One line of at most 200 characters: the outcome is read as one line.
            message = error.message.strip().splitlines()[-1:] or [""]
            outcome, fingerprint, stored = f"unavailable: {error.source}: {message[0][:200]}", None, None
        else:
            fingerprint = digest(text)
            last = conn.execute(
                "SELECT digest FROM wakes WHERE outcome = 'ok' ORDER BY wake_id DESC LIMIT 1").fetchone()
            outcome, stored = "ok", None if last and last[0] == fingerprint else text
        row = conn.execute("INSERT INTO wakes (taken_at, outcome, digest, snapshot) VALUES (?, ?, ?, ?)",
                           (taken_at, outcome, fingerprint, stored))
        conn.commit()
        return row.lastrowid
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def checkout_from(named: str | None):
    """The operator checkout: the one named, or this file's repository."""
    if named:
        return Path(named).resolve()
    here = globals().get("__file__")  # absent when run with -c from `git show`
    return Path(here).resolve().parents[1] if here else None


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    if "--dry-run" not in argv:  # the only mode there is, so nothing is opened without it
        print("wake: only --dry-run exists until the operator can act (phase 2)", file=sys.stderr)
        return 2
    parser = argparse.ArgumentParser(prog="wake.py")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--checkout")
    parser.add_argument("--db", default=str(DEFAULT_DB))
    args = parser.parse_args(argv)
    checkout = checkout_from(args.checkout)
    if checkout is None:
        print("wake: run from git show, so --checkout <operator checkout> is required", file=sys.stderr)
        return 2
    try:
        wake(CliSources(checkout), args.db, datetime.now(timezone.utc))
    except (sqlite3.Error, SchemaMismatch, OSError) as error:
        print(f"wake: cannot write {args.db}: {error}", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
