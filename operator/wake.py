#!/usr/bin/env python3
"""Record Ergane's floor in operator.db: a model-free wake, in dry-run.

One wake reads the floor from live sources and writes one `wakes` row: the
running epics with their nodes, the escalations and questions still waiting,
and the landing branch's tip. The floor then has a record that does not depend
on any operator session being open.

What changed since the last good wake is then classified. A change is one
event of class `milestone`, `needs_judgment` or `deadline`, each saying what an
operator turn would do about it, or it is noise, counted on the wake row.
An epic belongs to the repository whose recorded path is the one it was dispatched
with; with no such record its changes are counted as `skipped_other`.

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
import copy
import hashlib
import importlib.util
import json
import os
import re
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

#: Git's command-scope settings for every command this script runs (spec 291):
#: a core.fsmonitor or hook planted in the checkout does not run.
SAFE_GIT_ENV = {
    "GIT_CONFIG_COUNT": "2",
    "GIT_CONFIG_KEY_0": "core.fsmonitor",
    "GIT_CONFIG_VALUE_0": "false",
    "GIT_CONFIG_KEY_1": "core.hooksPath",
    "GIT_CONFIG_VALUE_1": "/dev/null",
}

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

SCHEMA_VERSION = 2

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
    target    TEXT NOT NULL CHECK (target <> '' AND target <> 'other'),
    detail    TEXT NOT NULL,               -- JSON object
    would     TEXT NOT NULL
);
"""

#: What one wake keeps for each node of a running epic, and for each epic besides its nodes.
NODE_KEYS = ("state", "attempt", "landing_state", "pr_number")
EPIC_KEYS = ("epic_state", "target_repo", "worker_revision")
#: The workflow types whose store rows wait on the operator, by the table that holds the rows.
WAITING = {"escalations": "EscalationWorkflow", "questions": "QuestionWorkflow"}
#: A running waiting-workflow with no unresolved store row: kept, with nothing known but its id.
UNJOINED = {"epic": None, "node": None, "expires_at": None}
SHA = re.compile(r"[0-9a-f]{40,64}")
#: An event's class, and the turn it asks an operator for.
WOULD = {"deadline": "start a deadline turn", "needs_judgment": "start an ordinary turn",
         "milestone": "re-evaluate queued actions"}
NEAR_EXPIRY_S = 3600
#: What the server says of an epic whose workflow task keeps failing. It retries the task forever and answers nothing.
TASK_FAILING = "Workflow Task in failed state"
EXECUTION_STATUS = "WORKFLOW_EXECUTION_STATUS_"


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

    Schema 1 migrates in the same transaction, preserving every event column
    and wake row. Any other version is refused unchanged.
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
        elif versions == [(1,)]:
            conn.execute("""
                CREATE TABLE events_v2 (
                    event_id TEXT PRIMARY KEY,
                    wake_id INTEGER NOT NULL REFERENCES wakes (wake_id),
                    class TEXT NOT NULL CHECK (class IN ('milestone', 'needs_judgment', 'deadline')),
                    kind TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    target TEXT NOT NULL CHECK (target <> '' AND target <> 'other'),
                    detail TEXT NOT NULL,
                    would TEXT NOT NULL
                )
            """)
            conn.execute("INSERT INTO events_v2 SELECT * FROM events")
            conn.execute("DROP TABLE events")
            conn.execute("ALTER TABLE events_v2 RENAME TO events")
            conn.execute("UPDATE schema_version SET version = ?", (SCHEMA_VERSION,))
            conn.commit()
        elif versions == [(SCHEMA_VERSION,)]:
            conn.rollback()
        else:
            conn.rollback()
            found = ", ".join(str(row[0]) for row in versions)
            raise SchemaMismatch(f"{path} is at schema version {found}; this wake speaks {SCHEMA_VERSION}")
    except BaseException:
        conn.rollback()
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
        stdin=subprocess.DEVNULL, env={**os.environ, **SAFE_GIT_ENV},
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
                for table in WAITING:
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

    One answer is not a failure: an epic whose workflow task keeps failing cannot
    answer until somebody acts, so it is recorded as `wedged` with nothing else
    known, and the rest of the floor is still watched. `keep_last_known` then
    fills in what an earlier wake knew.

    A waiting workflow is joined to its store row by id. A workflow with no
    unresolved row is still recorded, with nothing known but its id. A row with
    no running workflow is not waiting, and is left out.
    """
    snapshot = {"landing_tip": None, "epics": {}, "escalations": {}, "questions": {}}
    running = sources.running()
    for item in running:
        if item["type"] != "EpicWorkflow":
            continue
        try:
            status = sources.epic_status(item["workflow_id"], item["run_id"])
        except SourceUnavailable as error:
            if TASK_FAILING not in error.message:
                raise
            snapshot["epics"][item["workflow_id"]] = {
                "run_id": item["run_id"], **dict.fromkeys(EPIC_KEYS), "nodes": {}, "wedged": True}
            continue
        nodes = status.get("nodes")
        if not isinstance(nodes, dict) or not isinstance(status.get("epic_state"), str):
            raise SourceUnavailable("epic_status", f"{item['workflow_id']} has no epic_state or nodes")
        snapshot["epics"][item["workflow_id"]] = {
            "run_id": item["run_id"],
            **{key: status.get(key) for key in EPIC_KEYS},
            "nodes": {node_id: {key: node.get(key) for key in NODE_KEYS} for node_id, node in nodes.items()},
        }
    pending = sources.store_pending()
    for table, workflow_type in WAITING.items():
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


def keep_last_known(base, snapshot: dict) -> None:
    """Give each wedged epic in `snapshot` what `base`, the last `ok` wake's floor, knew of it.

    This floor is the next wake's base. An epic stored without its nodes would
    have its old changes recorded again once it recovers, and one stored without
    its repository would end as nobody's. Another run of the same epic has other
    nodes, and keeps the repository only.
    """
    for workflow_id, epic in snapshot["epics"].items():
        was = (base or {}).get("epics", {}).get(workflow_id)
        if was is None or not epic.get("wedged"):
            continue
        if was["run_id"] == epic["run_id"]:
            epic.update(was, wedged=True)
        else:
            epic["target_repo"] = was["target_repo"]


def canonical(snapshot: dict) -> str:
    """The snapshot's one text, the same for any two equal snapshots."""
    return json.dumps(snapshot, sort_keys=True, separators=(",", ":"))


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class Classified:
    """What one classification came to: its events, and the changes that were not one."""

    def __init__(self, events: list[dict], noise: int = 0, skipped_other: int = 0):
        self.events, self.noise, self.skipped_other = events, noise, skipped_other


def stamp(now: datetime) -> str:
    """A moment as the wake records it: UTC, ISO 8601, ending in Z."""
    return now.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def normalize_remote(url) -> str:
    """A remote's address as `host/owner/repo`, the same for every way of naming one repository."""
    text = str(url or "").strip().rstrip("/")
    if text.endswith(".git"):
        text = text[:-4]
    text = re.sub(r"^ssh://", "", text)
    text = re.sub(r"^git@([^:/]+)[:/]", r"\1/", text)  # git@host:owner/repo, the scp-like form
    return text.removeprefix("https://").lower()


def event(class_: str, kind: str, subject: str, target: str, **detail) -> dict:
    """One change worth a row, with what an operator turn would do about it."""
    return {"class": class_, "kind": kind, "subject": subject, "target": target, "detail": detail,
            "would": WOULD[class_]}


def event_id(kind: str, subject: str) -> str:
    return hashlib.sha256(f"{kind}\n{subject}".encode()).hexdigest()


def _state(node_change) -> str | None:
    return node_change["state"] if isinstance(node_change, dict) else None


def _node_events(workflow_id: str, run: str, before: dict, after: dict, target: str) -> tuple[list[dict], int]:
    """Each node's change between two floors: its events, and a count of what else changed."""
    events, noise = [], 0
    for node_id in sorted(set(before) | set(after)):
        was, now = before.get(node_id), after.get(node_id)
        was_state, to = _state(was), _state(now)
        if was == now:
            continue
        if to == "MERGED" and was_state != "MERGED":
            kind, class_ = "node_merged", "milestone"
        elif to in ("KILLED", "FAILED") and was_state != to:
            kind, class_ = "node_killed" if to == "KILLED" else "node_failed", "needs_judgment"
        else:
            noise += 1
            continue
        events.append(event(class_, kind, f"{workflow_id}/{run}/{node_id}", target,
                           node=node_id, epic=workflow_id, **{"from": was_state, "to": to}))
    return events, noise


def _ended_event(workflow_id: str, run: str, final, execution_status, target: str) -> dict:
    """The one event an epic's end gives: the rules are tried in order, and the first that matches decides."""
    detail = {"epic": workflow_id, "run": run}
    if (not isinstance(final, dict) or not isinstance(final.get("epic_state"), str)
            or not isinstance(final.get("nodes"), dict) or not execution_status):
        return event("needs_judgment", "epic_ended_unreadable", f"{workflow_id}/{run}", target, **detail)
    ended_by = str(execution_status).removeprefix(EXECUTION_STATUS).lower()
    detail |= {"execution_status": ended_by, "epic_state": final["epic_state"]}
    if final["epic_state"] == "KILLED":
        kind, class_ = "epic_killed", "needs_judgment"
    elif ended_by == "completed" and final["epic_state"] == "COMPLETED":
        kind, class_ = "epic_completed", "milestone"
    else:
        kind, class_ = f"epic_ended_{ended_by}", "needs_judgment"
    return event(class_, kind, f"{workflow_id}/{run}", target, **detail)


def _seconds_left(expires_at, now: datetime) -> float | None:
    try:
        moment = datetime.fromisoformat(expires_at)
    except (TypeError, ValueError):
        return None  # not waiting towards an expiry the wake can read
    if moment.tzinfo is None:  # the store's times are UTC when they name no zone
        moment = moment.replace(tzinfo=timezone.utc)
    return (moment - now).total_seconds()


def classify(base, current, ended, targets, now: datetime) -> Classified:
    """The events between `base` and `current`, and the changes that were not one. Pure.

    `base` is the last `ok` wake's snapshot, or None on the first. `ended` holds,
    for each `(workflow id, run id)` in `base` but not in `current`, its
    `execution_status` and its final `epic_status`, or None when that could not
    be read. `targets` gives each epic's target: `ergane`, `other` or `unknown`.
    """
    events, noise, skipped = [], 0, 0

    def keep(target: str, found: list[dict], loud: int = 0) -> None:
        """Record an epic's events, or count them all when the epic is another repository's."""
        nonlocal noise, skipped
        if target == "other":
            skipped += len(found) + loud
        else:
            events.extend(found)
            noise += loud

    def target_of(epic) -> str:
        return targets.get(epic) or "unknown" if epic else "unknown"  # an epic that is not running

    now = now.astimezone(timezone.utc) if now.tzinfo else now.replace(tzinfo=timezone.utc)
    for table, class_, kind in (("escalations", "deadline", "escalation_pending"),
                                ("questions", "needs_judgment", "question_new")):
        for item_id, waiting in sorted(current.get(table, {}).items()):
            target, found = target_of(waiting.get("epic")), []
            if item_id not in (base or {}).get(table, {}):
                found.append(event(class_, kind, item_id, target,
                                  **{key: waiting.get(key) for key in ("epic", "node", "expires_at")}))
            if table == "questions":
                left = _seconds_left(waiting.get("expires_at"), now)
                if left is not None and 0 < left <= NEAR_EXPIRY_S:
                    found.append(event("deadline", "question_near_expiry", item_id, target,
                                      epic=waiting.get("epic"), node=waiting.get("node"),
                                      expires_at=waiting.get("expires_at")))
            keep(target, found)
    for workflow_id, epic in current["epics"].items():
        was = (base or {}).get("epics", {}).get(workflow_id, {})
        if epic.get("wedged") and not (was.get("wedged") and was["run_id"] == epic["run_id"]):
            # Keyed by the wake, as a pause is, so a second wedge of the same run is a new event.
            target = targets.get(workflow_id, "unknown")
            keep(target, [event("needs_judgment", "epic_wedged", f"{workflow_id}/{epic['run_id']}/{stamp(now)}",
                                target, epic=workflow_id, run=epic["run_id"])])
    if not base:
        return Classified(events, noise, skipped)  # the first wake: only what waits on the operator

    def fields(epic: dict) -> dict:
        return {key: value for key, value in epic.items() if key != "nodes"}

    questions_pending = {question.get("epic") for question in current.get("questions", {}).values()}
    # Runs that ended come before runs that started: the old run ends, then its replacement begins.
    for workflow_id, before in base["epics"].items():
        run = before["run_id"]
        if current["epics"].get(workflow_id, {}).get("run_id") == run:
            continue  # still running
        target = targets.get(workflow_id, "unknown")
        # A run the sources said nothing about has ended unreadably.
        ending = ended.get((workflow_id, run), {"execution_status": None, "final": None})
        final = ending.get("final")
        found = [_ended_event(workflow_id, run, final, ending.get("execution_status"), target)]
        # The nodes are compared with the final answer, so one that died just before the end still counts.
        loud = 0
        if isinstance(final, dict) and isinstance(final.get("nodes"), dict):
            died, loud = _node_events(workflow_id, run, before["nodes"], final["nodes"], target)
            found += died
        keep(target, found, loud)
    for workflow_id, epic in current["epics"].items():
        target = targets.get(workflow_id, "unknown")
        before = base["epics"].get(workflow_id)
        if before and before["run_id"] != epic["run_id"]:
            before = None  # another run of the epic: nothing of the old run is compared with it
        if before is None:
            keep(target, [event("milestone", "epic_started", f"{workflow_id}/{epic['run_id']}", target,
                                epic=workflow_id, run=epic["run_id"])])
            continue
        if epic.get("wedged"):
            continue  # what it holds is the base's own, so there is nothing to compare
        found, loud = _node_events(workflow_id, epic["run_id"], before["nodes"], epic["nodes"], target)
        if epic.get("epic_state") == "PAUSED" and before.get("epic_state") != "PAUSED":
            if workflow_id in questions_pending:
                loud += 1  # the pending question is the event; the pause itself is noise
            else:  # keyed by the wake, so a second pause of the same run is a new event
                found.append(event("needs_judgment", "epic_paused",
                                    f"{workflow_id}/{epic['run_id']}/{stamp(now)}", target,
                                    epic=workflow_id, run=epic["run_id"],
                                    **{"from": before.get("epic_state"), "to": "PAUSED"}))
        elif fields(before) != fields(epic):
            loud += 1
        keep(target, found, loud)
    if base["landing_tip"] != current["landing_tip"]:
        old, new = base["landing_tip"], current["landing_tip"]
        events.append(event("milestone", "landing_tip_moved", f"{old}..{new}", "ergane",
                            **{"from": old, "to": new}))
    return Classified(events, noise, skipped)


def ended_runs(sources, base, current) -> dict[tuple[str, str], dict]:
    """Each run in `base` that is no longer running, with how it ended.

    A read that fails leaves the final status None, so the epic ends unreadable.
    It never fails the wake. The run id is passed, because a re-dispatch reuses
    the workflow id.
    """
    ended = {}
    for workflow_id, before in (base or {}).get("epics", {}).items():
        run = before["run_id"]
        if current["epics"].get(workflow_id, {}).get("run_id") == run:
            continue
        status, final = None, None
        try:
            status = sources.describe(workflow_id, run_id=run).get("status")
            if status:
                final = sources.epic_status(workflow_id, run_id=run)
        except SourceUnavailable:
            final = None  # how it ended is unknown when its final status cannot be read
        ended[(workflow_id, run)] = {"execution_status": status, "final": final}
    return ended


class IdentityGap(Exception):
    """`ergane` is installed with no recorded target, so no epic can be attributed."""


#: The wake's outcome while the identity gap lasts (FR-023): the cause, what it stops, and the flag that ends it.
IDENTITY_GAP = ("ergane has no recorded target; no repository's turn starts or is reaped until the Operator "
                "records it with rows.py repo --target")


def recorded_paths(conn) -> list[tuple[str, str]] | None:
    """Each active repository's recorded path as (slug, path), or None when `operator_repos` does not exist.

    A repository's path is its `repo_identity` target or, for a repository other than
    `ergane`, its checkout when no target is recorded. Raises IdentityGap while `ergane`
    is active with no target. The operator wrote these values with `rows.py repo`, which
    no turn can run; a clone's git configuration is never read.
    """
    def has(table: str) -> bool:
        found = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
        return found is not None

    if not has("operator_repos"):
        return None
    targets = dict(conn.execute("SELECT slug, target FROM repo_identity").fetchall()) if has("repo_identity") else {}
    paths = []
    for slug, checkout in conn.execute("SELECT slug, checkout FROM operator_repos WHERE state = 'active'").fetchall():
        path = targets.get(slug) or (checkout if slug != "ergane" else None)
        if path is None:
            raise IdentityGap(IDENTITY_GAP)
        paths.append((slug, path))
    return paths


def resolve_targets(sources, base, current, repos=None) -> dict[str, str]:
    """Each epic's target: its operator repository's slug, `other` or `unknown`.

    `repos` is None for a database with no `operator_repos` table, and then spec 280's
    rule holds: an epic whose `target_repo` has the operator checkout's origin is
    `ergane`, another readable origin is `other`, and an unreadable one is `unknown`.

    Otherwise `repos` holds the active repositories' recorded (slug, path) pairs, possibly
    none, and no origin is read. An epic is the repository whose recorded path is its
    normalized `target_repo`, `unknown` when it has none or two repositories record its
    path, and `other` when no repository does.
    """
    if repos is None:
        origins = {}

        def origin_of(path):
            key = str(path) if path else ""
            if key not in origins:
                try:
                    origins[key] = normalize_remote(sources.remote_url(path)) if path else ""
                except SourceUnavailable:
                    origins[key] = ""
            return origins[key]

        here = origin_of(sources.checkout)

        def decide(repo):
            origin = origin_of(repo)
            if not (origin and here):
                return "unknown"
            return "ergane" if origin == here else "other"
    else:
        def decide(repo):
            if not isinstance(repo, str) or not repo:
                return "unknown"
            where = os.path.normpath(repo)
            matches = {slug for slug, path in repos if path == where}
            return "other" if not matches else next(iter(matches)) if len(matches) == 1 else "unknown"

    targets = {}
    for snapshot in (base, current):
        for workflow_id, epic in (snapshot or {}).get("epics", {}).items():
            targets[workflow_id] = decide(epic.get("target_repo"))
    return targets


def last_floor(conn) -> tuple | None:
    """What a wake is compared with: the last ok wake's stored floor, as (wake_id, digest, snapshot)."""
    return conn.execute(
        "SELECT wake_id, digest, snapshot FROM wakes WHERE outcome = 'ok' AND snapshot IS NOT NULL "
        "ORDER BY wake_id DESC LIMIT 1").fetchone()


def wake(sources, db_path, now: datetime) -> int:
    """Record one wake: a `wakes` row for the floor the sources report, or for why they could not.

    Returns the new row's wake_id. An `ok` wake also records what changed since
    the last `ok` wake, as events and as the two counts, in the same transaction.

    Every source is read before that transaction begins. The reads can take most
    of the wake's 90 seconds, and a session's prompt or a turn's action that
    writes this database gives up on the lock after ten.
    """
    conn = open_db(db_path)
    try:
        taken_at = stamp(now)
        snapshot = floor = fingerprint = None
        try:
            # Before any source is called: while ergane has no recorded target no epic can be attributed.
            conn.execute("BEGIN")  # a read transaction, so the paths are all from one moment
            try:
                repos = recorded_paths(conn)
            finally:
                conn.rollback()
            snapshot = take_snapshot(sources)
        except IdentityGap as gap:
            outcome = f"unavailable: identity: {gap}"
        except SourceUnavailable as error:
            # One line of at most 200 characters: the outcome is read as one line.
            # An unavailable wake classifies nothing: its floor is unknown, not empty.
            message = error.message.strip().splitlines()[-1:] or [""]
            outcome = f"unavailable: {error.source}: {message[0][:200]}"
        else:
            outcome = "ok"
        while True:
            found, last = Classified([]), last_floor(conn)
            if snapshot is not None:
                base = json.loads(last[2]) if last else None
                seen = copy.deepcopy(snapshot)  # each floor it is compared with fills in its own epics
                keep_last_known(base, seen)
                floor = canonical(seen)
                fingerprint = digest(floor)
                found = classify(base, seen, ended_runs(sources, base, seen),
                                 resolve_targets(sources, base, seen, repos=repos), now)
            conn.execute("BEGIN IMMEDIATE")
            if last_floor(conn) == last:
                break
            conn.rollback()  # another wake recorded a floor meanwhile: compare with that one instead
        stored = None if last and last[1] == fingerprint else floor
        row = conn.execute(
            "INSERT INTO wakes (taken_at, outcome, digest, snapshot, noise, skipped_other) VALUES (?, ?, ?, ?, ?, ?)",
            (taken_at, outcome, fingerprint, stored, found.noise, found.skipped_other))
        for one in found.events:
            conn.execute(
                "INSERT OR IGNORE INTO events (event_id, wake_id, class, kind, subject, target, detail, would) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (event_id(one["kind"], one["subject"]), row.lastrowid, one["class"], one["kind"], one["subject"],
                 one["target"], json.dumps(one["detail"], sort_keys=True), one["would"]))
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
    parser = argparse.ArgumentParser(prog="wake.py", allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--act", metavar="LANES")
    parser.add_argument("--checkout")
    parser.add_argument("--db", default=str(DEFAULT_DB))
    args = parser.parse_args(argv)
    if not args.dry_run and args.act is None:
        print("wake: give --dry-run, or --act with lanes from queue,deadline,judgment", file=sys.stderr)
        return 2
    lanes = set(args.act.split(",")) if args.act is not None else set()
    if args.act is not None:
        if not lanes.issubset({"queue", "deadline", "judgment"}):
            print("wake: --act lanes must be from queue,deadline,judgment", file=sys.stderr)
            return 2
        if not globals().get("__file__"):
            print("wake: --act runs only from the deployed file", file=sys.stderr)
            return 2
        db = Path(args.db).resolve()
        if db.name != "operator.db" or db.parent.name != "operator":
            print("wake: --act --db must name <dir>/operator/operator.db", file=sys.stderr)
            return 2
    checkout = checkout_from(args.checkout)
    if checkout is None:
        print("wake: run from git show, so --checkout <operator checkout> is required", file=sys.stderr)
        return 2
    try:
        now = datetime.now(timezone.utc)
        wake_id = wake(CliSources(checkout), args.db, now)
    except (sqlite3.Error, SchemaMismatch, OSError) as error:
        print(f"wake: cannot write {args.db}: {error}", file=sys.stderr)
        return 3
    if args.act is not None:
        try:
            with sqlite3.connect(args.db, timeout=10) as conn:
                outcome = conn.execute("SELECT outcome FROM wakes WHERE wake_id=?", (wake_id,)).fetchone()[0]
            if outcome == "ok":
                spec = importlib.util.spec_from_file_location("operator_turns", Path(__file__).parent / "turns.py")
                turns = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(turns)
                turns.act_on(db, now, lanes, ops=db.parent.parent, checkout=checkout)
        except Exception as error:
            print(f"wake: cannot act: {error}", file=sys.stderr)
            return 6
    return 0


if __name__ == "__main__":
    sys.exit(main())
