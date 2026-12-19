#!/usr/bin/env python3
"""Run one bounded operator turn per claimed event, in transient user units.

Standard library only. Rows owns claims; no transaction stays open across a
subprocess. All shell text is fixed, with paths and prompts passed as argv.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import subprocess
import uuid
from datetime import datetime, timedelta, timezone
from functools import partial
from pathlib import Path
from zoneinfo import ZoneInfo

TREE = Path(__file__).resolve().parents[1]
OPS = Path(os.environ.get("ERGANE_OPS_DIR") or Path.home() / "ergane-ops")
CHECKOUT = Path(os.environ.get("ERGANE_OPERATOR_CHECKOUT") or Path.home() / "code" / "ergane")
STORE = Path.home() / ".local/state/ergane/runtime/verification.db"
TEMPORAL = Path.home() / ".temporalio" / "bin" / "temporal"
CLAUDE = Path(os.environ.get("ERGANE_CLAUDE_BIN") or Path.home() / ".local/bin/claude")
CENTRAL = ZoneInfo("America/Chicago")
DEADLINE_S, ORDINARY_S = 600, 1800
DEADLINE_LEASE_MIN, ORDINARY_LEASE_MIN = 12, 35
ORDINARY_SLOTS, DEADLINE_SLOTS = 1, 2
CAP_HOUR, CAP_DAY = 6, 60
USAGE_CEILING, USAGE_TIMEOUT_S, USAGE_REUSE_S = 50, 20, 600
FRESH_S, MAX_TURNS_PER_CLAIM = 3600, 2
MODEL, EFFORT = "claude-opus-5-5", "xhigh"
LANES = ("queue", "deadline", "judgment")
USAGE_LINE = re.compile(r"Current week \(all models\): (\d+)% used")
WAITING = {"escalation_pending": "escalations", "question_new": "questions",
           "question_near_expiry": "questions"}
SCHEMA_VERSION = 1
SCHEMA = """
CREATE TABLE IF NOT EXISTS turns_schema_version (version INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS turns (
    turn_id INTEGER PRIMARY KEY AUTOINCREMENT,
    lane TEXT NOT NULL CHECK (lane IN ('deadline', 'ordinary')),
    claim_id TEXT NOT NULL, claimed_as TEXT NOT NULL, unit TEXT NOT NULL,
    session_id TEXT NOT NULL, started_at TEXT NOT NULL, ended_at TEXT,
    outcome TEXT NOT NULL CHECK (outcome IN ('starting', 'running', 'done', 'failed', 'killed', 'unhandled')),
    note TEXT NOT NULL DEFAULT '', denials INTEGER,
    input_tokens INTEGER, output_tokens INTEGER, cache_read_tokens INTEGER, cache_write_tokens INTEGER
);
CREATE TABLE IF NOT EXISTS holds (
    subject TEXT PRIMARY KEY, reason TEXT NOT NULL, first_at TEXT NOT NULL, last_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS usage_reads (read_at TEXT NOT NULL, percent INTEGER);
"""


def run(argv, *, env_script=False, timeout=60, checkout=CHECKOUT) -> subprocess.CompletedProcess:
    if env_script:
        argv = ["bash", "-c", 'eval "$(scripts/ergane-env.sh)" >/dev/null 2>&1 && exec "$@"', "_", *argv]
    return subprocess.run(argv, cwd=checkout, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=timeout)


def stamp(moment):
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def read_json(path):
    try:
        value = json.loads(path.read_text())
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def open_turns(path):
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            for statement in SCHEMA.split(";"):
                if statement.strip():
                    conn.execute(statement)
            versions = [r[0] for r in conn.execute("SELECT version FROM turns_schema_version")]
            if not versions:
                conn.execute("INSERT INTO turns_schema_version VALUES (?)", (SCHEMA_VERSION,))
            elif versions != [SCHEMA_VERSION]:
                raise ValueError(f"turns_schema_version is {versions}; expected {SCHEMA_VERSION}")
    except BaseException:
        conn.close()
        raise
    return conn


def has_table(conn, name):
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()


def row_repo(conn, kind, row_id):
    """A queued row belongs to its grant; unscoped rows belong to Ergane."""
    if kind == "queue":
        grant = conn.execute("SELECT grant_id FROM queue WHERE queue_id=?", (row_id,)).fetchone()
        if grant is None:
            return "ergane"
        kind, row_id = "grant", grant[0]
    if has_table(conn, "repo_scope"):
        scope = conn.execute("SELECT repo FROM repo_scope WHERE kind=? AND row_id=?", (kind, row_id)).fetchone()
        if scope is not None:
            return scope[0]
    return "ergane"


def claim_repo(conn, claim_id):
    """The repository a claim is for: an event's target, else its queued row's grant's, else Ergane."""
    event = (conn.execute("SELECT target FROM events WHERE event_id=?", (claim_id,)).fetchone()
             if has_table(conn, "events") else None)
    if event is not None:
        repo = event[0]
    else:
        repo = row_repo(conn, "queue", claim_id) if has_table(conn, "queue") else "ergane"
    return "ergane" if repo == "unknown" else repo


def known_when(when):
    if not isinstance(when, dict):
        return False
    keys = set(when)
    if keys == {"landing_tip_moved"}:
        return when["landing_tip_moved"] is True
    if not isinstance(when.get("epic"), str) or not when["epic"]:
        return False
    return ((keys == {"epic", "status"} and when["status"] == "COMPLETED")
            or (keys == {"epic", "node", "state"} and when["state"] == "MERGED"
                and isinstance(when["node"], str) and bool(when["node"])))


def when_event(when, event):
    try:
        detail = json.loads(event["detail"])
    except (TypeError, ValueError):
        return False
    if not isinstance(detail, dict):
        return False
    if "landing_tip_moved" in when:
        return event["kind"] == "landing_tip_moved"
    return (detail.get("epic") == when["epic"]
            and (("status" in when and event["kind"] == "epic_completed")
                 or ("node" in when and event["kind"] == "node_merged"
                     and detail.get("node") == when["node"])))


def ran_marker(db_path, queue_id):
    return Path(db_path).resolve().parent.parent / "turns" / "ran" / queue_id


def turn_count(conn, claim_id):
    if not has_table(conn, "turns"):
        return 0
    return conn.execute(
        "SELECT count(*) FROM turns WHERE claim_id=? AND note NOT LIKE 'never started%'",
        (claim_id,)).fetchone()[0]


def due_rows(db_path, now):
    """Read event-backed pending rows and safe, lapsed daemon claims to retry."""
    conn = sqlite3.connect(Path(db_path).resolve().as_uri() + "?mode=ro", uri=True, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        if not has_table(conn, "queue"):
            return []
        due = []
        events = (conn.execute(
            "SELECT e.*, w.taken_at FROM events e JOIN wakes w ON w.wake_id=e.wake_id "
            "ORDER BY w.taken_at, e.rowid").fetchall()
            if has_table(conn, "events") and has_table(conn, "wakes") else [])
        for queued in conn.execute("SELECT * FROM queue WHERE expires_at>? ORDER BY created_at, queue_id",
                                   (stamp(now),)):
            row = dict(queued)
            if row["state"] == "pending":
                try:
                    when = json.loads(row["when_json"])
                except (TypeError, ValueError):
                    continue
                if not known_when(when):
                    continue
                repo = row_repo(conn, "grant", row["grant_id"])
                event = next((e for e in events if e["taken_at"] > row["created_at"]
                              and e["target"] in (repo, "unknown") and when_event(when, e)), None)
                if event is not None:
                    due.append({**row, "event": dict(event)})
            elif row["state"] == "claimed" and has_table(conn, "claims"):
                claim = conn.execute("SELECT * FROM claims WHERE event_id=?", (row["queue_id"],)).fetchone()
                if (claim is not None and claim["outcome"] is None
                        and claim["lease_until"] <= stamp(now) and claim["claimed_by"].startswith("daemon turn ")
                        and not ran_marker(db_path, row["queue_id"]).exists()
                        and turn_count(conn, row["queue_id"]) < MAX_TURNS_PER_CLAIM):
                    due.append({**row, "event": None})
        return due
    finally:
        conn.close()


class TurnWake:
    """One wake's state and side effects, shared across all three lanes."""

    def __init__(self, conn, db, now, runner, ops, tree, checkout, store, transcripts):
        self.conn, self.db, self.now, self.runner = conn, Path(db).resolve(), now, runner
        self.ops, self.tree, self.checkout = Path(ops).resolve(), Path(tree).resolve(), Path(checkout).resolve()
        self.store, self.transcripts = Path(store), Path(transcripts)
        self.requirements = {}

    def has_table(self, name):
        return has_table(self.conn, name)

    def claim(self, claim_id):
        if self.has_table("claims"):
            return self.conn.execute("SELECT * FROM claims WHERE event_id=?", (claim_id,)).fetchone()
        return None

    def hold(self, subject, reason):
        with self.conn:
            self.conn.execute(
                "INSERT INTO holds VALUES (?, ?, ?, ?) ON CONFLICT(subject) DO UPDATE "
                "SET reason=excluded.reason, last_at=excluded.last_at",
                (subject, " ".join(reason.split())[:80], stamp(self.now), stamp(self.now)))

    def rows(self, verb, claim_id, by, *args):
        return self.runner(["python3", "-I", str(self.tree / "operator/rows.py"), verb,
                            "--id", claim_id, "--by", by, *args, "--db", str(self.db),
                            "--away-log", str(self.ops / "away-log.md")], timeout=15)

    def attempts(self, claim_id):
        return turn_count(self.conn, claim_id)

    def finish(self, turn, outcome, note=""):
        result = self.rows("finish", turn["claim_id"], turn["claimed_as"],
                           "--outcome", outcome, "--note", note)
        if result.returncode not in (0, 5):
            raise RuntimeError(f"rows finish exit {result.returncode}: {result.stderr.strip()}")

    def handled(self, event, turn, directory):
        if event is None:  # A queued row is finished by act.py run-row.
            claim = self.claim(turn["claim_id"])
            return claim is not None and claim["outcome"] is not None
        table = WAITING.get(event["kind"])
        if table is None:
            return True
        if read_json(directory / "handled.json").get("id") == event["subject"]:
            return True
        conn = sqlite3.connect(self.store.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)
        try:
            row = conn.execute(f"SELECT resolution FROM {table} WHERE workflow_id=?",
                               (event["subject"],)).fetchone()
            return row is not None and row[0] is not None and row[0] != "EXPIRED"
        finally:
            conn.close()

    def claim_repo(self, claim_id):
        return claim_repo(self.conn, claim_id)

    def repo_checkout(self, repo):
        if repo == "ergane":
            return self.checkout
        row = self.conn.execute("SELECT checkout FROM operator_repos WHERE slug=?", (repo,)).fetchone()
        if row is None:
            raise ValueError(f"operator_repos has no checkout for {repo}")
        return Path(row[0])

    def reap(self):
        for turn in self.conn.execute("SELECT * FROM turns WHERE outcome IN ('starting', 'running')").fetchall():
            status = self.runner(["systemctl", "--user", "is-active", turn["unit"]], timeout=15)
            if status.returncode not in (0, 3, 4):
                raise RuntimeError(f"systemctl is-active exit {status.returncode}: {status.stderr.strip()}")
            # Exit 4 is "no such unit" (systemctl(1); systemd 253 and later). A turn's
            # unit runs with --collect, so systemd unloads it once the turn ends.
            if status.returncode != 4 and status.stdout.strip() in ("active", "activating"):
                continue
            never_started = turn["outcome"] == "starting"
            if never_started and (self.now - datetime.fromisoformat(turn["started_at"])).total_seconds() <= 300:
                continue  # The wake may have stopped just before systemd-run.
            directory = self.ops / "turns" / str(turn["turn_id"])
            result = read_json(directory / "result.json")
            event = self.conn.execute("SELECT * FROM events WHERE event_id=?", (turn["claim_id"],)).fetchone()
            note = "never started" if never_started else ""
            if never_started or not isinstance(result.get("is_error"), bool):
                outcome = "killed"
            elif result["is_error"]:
                outcome, note = "failed", str(result.get("subtype", ""))
            else:
                outcome = "done" if self.handled(event, turn, directory) else "unhandled"
            usage = result.get("usage") if isinstance(result.get("usage"), dict) else {}
            denials = result.get("permission_denials")
            # Keep the declared UUID as a fallback when no result was produced.
            session_id = result.get("session_id") or turn["session_id"]
            repo = self.claim_repo(turn["claim_id"])
            transcripts = self.transcripts if repo == "ergane" else (
                Path.home() / ".claude/projects" / re.sub(r"[^A-Za-z0-9]", "-", str(self.repo_checkout(repo))))
            transcript = transcripts / f"{session_id}.jsonl"
            if transcript.is_file():
                directory.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(transcript, directory / "transcript.jsonl")
            claim = self.claim(turn["claim_id"])
            if claim is not None and claim["outcome"] is None:
                if outcome == "done" and event is not None:
                    self.finish(turn, "done")
                elif event is None and ran_marker(self.db, turn["claim_id"]).exists():
                    self.finish(turn, "failed", "ran, outcome not recorded")
                    self.hold(turn["claim_id"], "held: ran, outcome not recorded")
                elif self.attempts(turn["claim_id"]) - int(never_started) >= MAX_TURNS_PER_CLAIM:
                    failure_note = outcome if event is not None else "turn ended without run-row"
                    self.finish(turn, "failed", failure_note)
                    self.hold(turn["claim_id"], "held: 2 turns did not handle it")
            # A failed finish leaves the row reapable on the next wake. No
            # database transaction spans that subprocess.
            with self.conn:
                self.conn.execute(
                    "UPDATE turns SET ended_at=?, outcome=?, note=?, session_id=?, denials=?, "
                    "input_tokens=?, output_tokens=?, cache_read_tokens=?, cache_write_tokens=? WHERE turn_id=?",
                    (stamp(self.now), outcome, note, session_id,
                     len(denials) if isinstance(denials, list) else None,
                     usage.get("input_tokens"), usage.get("output_tokens"), usage.get("cache_read_input_tokens"),
                     usage.get("cache_creation_input_tokens"), turn["turn_id"]))

    def candidates(self):
        last = self.conn.execute("SELECT snapshot FROM wakes WHERE outcome='ok' AND snapshot IS NOT NULL "
                                 "ORDER BY wake_id DESC LIMIT 1").fetchone()
        snapshot = json.loads(last[0]) if last else {}
        active = {row[0] for row in self.conn.execute(
            "SELECT slug FROM operator_repos WHERE state='active'")} if self.has_table("operator_repos") else set()
        waiting = ",".join("?" for _ in WAITING)
        events = self.conn.execute(
            "SELECT e.*, w.taken_at FROM events e JOIN wakes w ON w.wake_id=e.wake_id "
            "WHERE e.class IN ('deadline', 'needs_judgment') AND (w.taken_at>=? "
            f"OR e.kind IN ({waiting})) ORDER BY w.taken_at, e.rowid",
            (stamp(self.now - timedelta(seconds=FRESH_S)), *WAITING)).fetchall()
        for event in events:
            table = WAITING.get(event["kind"])
            if table and event["subject"] not in snapshot.get(table, {}):
                continue
            claim = self.claim(event["event_id"])
            if claim is not None and (claim["outcome"] is not None or claim["lease_until"] > stamp(self.now)):
                continue
            if self.attempts(event["event_id"]) >= MAX_TURNS_PER_CLAIM:
                continue
            target = event["target"]
            if target not in ("ergane", "unknown") and target not in active:
                self.hold(event["event_id"], f"held: repository {target} is not active")
                continue
            if target == "unknown" and event["kind"] != "escalation_pending":
                self.hold(event["event_id"], "held: target unknown")
                continue
            yield event

    def queue_maintenance(self):
        if not self.has_table("queue"):
            return
        for row in self.conn.execute("SELECT * FROM queue WHERE state IN ('pending', 'claimed')").fetchall():
            if row["expires_at"] <= stamp(self.now):
                if row["state"] == "pending":
                    result = self.rows("expire", row["queue_id"], "daemon")
                    if result.returncode not in (0, 1, 5):
                        raise RuntimeError(f"rows expire exit {result.returncode}: {result.stderr.strip()}")
                else:
                    claim = self.claim(row["queue_id"])
                    if claim is not None and claim["outcome"] is None and claim["lease_until"] <= stamp(self.now):
                        self.finish({"claim_id": row["queue_id"], "claimed_as": claim["claimed_by"]},
                                    "failed", "expired while claimed")
            elif row["state"] == "pending":
                try:
                    when = json.loads(row["when_json"])
                except (TypeError, ValueError):
                    when = None
                if not known_when(when):
                    self.hold(row["queue_id"], "held: unreadable when")

    def temporal_read(self, *args):
        result = self.runner([str(TEMPORAL), *args], env_script=True, timeout=15)
        if result.returncode:
            raise ValueError("unreadable temporal response")
        return result.stdout

    def no_draining_pinned_epics(self):
        """Cache the requirement's reads (including refusals) for this wake."""
        entry = "no_draining_pinned_epics"
        if entry not in self.requirements:
            holds = False
            try:
                text = self.temporal_read("worker", "deployment", "describe", "--namespace", "factory",
                                          "--name", "ergane-worker")
                worker = next((fields[1] for line in text.splitlines() if len(fields := line.split()) >= 2
                               and fields[0] == "CurrentVersionBuildID" and len(fields[1]) == 8), None)
                if worker is None:
                    raise ValueError("unreadable current worker version")
                running = json.loads(self.temporal_read(
                    "workflow", "list", "--namespace", "factory", "--query",
                    "ExecutionStatus='Running' AND WorkflowType='EpicWorkflow'", "-o", "json"))
                if not isinstance(running, list):
                    raise ValueError("unreadable running epics")
                revisions = []
                for item in running:
                    execution = item["execution"]
                    workflow_id, run_id = execution["workflowId"], execution.get("runId")
                    if (not isinstance(workflow_id, str) or not workflow_id
                            or (run_id is not None and (not isinstance(run_id, str) or not run_id))):
                        raise ValueError("unreadable running epic")
                    args = ["workflow", "query", "-w", workflow_id, "--type", "epic_status", "--namespace", "factory"]
                    if run_id:
                        args += ["--run-id", run_id]
                    status = json.loads(self.temporal_read(*args, "-o", "json"))["queryResult"][0]
                    revisions.append(status.get("worker_revision"))
                holds = all(revision == worker for revision in revisions)
            except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError, IndexError, AttributeError):
                pass
            self.requirements[entry] = holds
        return self.requirements[entry]

    def requires_hold(self, row):
        try:
            requires = json.loads(row["requires"])
            if not isinstance(requires, list) or not all(isinstance(entry, str) for entry in requires):
                raise ValueError
        except (TypeError, ValueError):
            return "held: requires unreadable"
        for entry in requires:
            if entry != "no_draining_pinned_epics":
                return f"held: requires unknown {entry}"
        if requires and not self.no_draining_pinned_epics():
            return "held: requires no_draining_pinned_epics"
        return None

    def queue_candidates(self):
        for row in due_rows(self.db, self.now):
            grant = self.conn.execute("SELECT * FROM grants WHERE grant_id=?", (row["grant_id"],)).fetchone()
            state = grant["state"] if grant is not None else "missing"
            reason = f"held: grant {state}" if state != "active" else self.requires_hold(row)
            if reason:
                self.hold(row["queue_id"], reason)
            else:
                yield {**row, "grant": dict(grant)}

    def usage(self):
        last = self.conn.execute("SELECT * FROM usage_reads ORDER BY rowid DESC LIMIT 1").fetchone()
        if last and (self.now - datetime.fromisoformat(last["read_at"])).total_seconds() < USAGE_REUSE_S:
            return last["percent"]
        percent = None
        try:
            result = self.runner([str(CLAUDE), "-p", "/usage", "--setting-sources", "",
                                  "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
                                  "--permission-mode", "dontAsk", "--permission-prompts", "none",
                                  "--no-session-persistence"], timeout=USAGE_TIMEOUT_S)
            match = USAGE_LINE.search(result.stdout)
            if result.returncode == 0 and match:
                percent = int(match[1])
        except (subprocess.TimeoutExpired, OSError):
            pass
        with self.conn:
            self.conn.execute("INSERT INTO usage_reads VALUES (?, ?)", (stamp(self.now), percent))
        return percent

    def ordinary_hold(self, repo="ergane"):
        """Why `repo`'s next ordinary turn waits; each repository has its own turn and counts, one usage ceiling."""
        suffix = "" if repo == "ergane" else f" ({repo})"
        turns = [turn for turn in self.conn.execute(
            "SELECT claim_id, started_at, outcome, note FROM turns WHERE lane='ordinary' "
            "AND (outcome IN ('starting', 'running') OR started_at>=?)",
            (stamp(self.now - timedelta(seconds=86400)),)) if self.claim_repo(turn["claim_id"]) == repo]
        if sum(turn["outcome"] in ("starting", "running") for turn in turns) >= ORDINARY_SLOTS:
            return f"held: an ordinary turn is running{suffix}"
        for seconds, cap, label in ((3600, CAP_HOUR, f"{CAP_HOUR}/h"), (86400, CAP_DAY, f"{CAP_DAY}/24h")):
            since = stamp(self.now - timedelta(seconds=seconds))
            if sum(turn["started_at"] >= since and not turn["note"].lower().startswith("never started")
                   for turn in turns) >= cap:
                return f"held: cap {label}{suffix}"
        percent = self.usage()
        if percent is None:
            return f"held: usage unreadable{suffix}"
        if percent >= USAGE_CEILING:
            return f"held: usage {percent}%{suffix}"
        return None

    def deadline_hold(self, repo="ergane"):
        """Why `repo`'s next deadline turn waits: a deadline reads no usage and counts no hour or day."""
        running = sum(self.claim_repo(turn["claim_id"]) == repo for turn in self.conn.execute(
            "SELECT claim_id FROM turns WHERE lane='deadline' AND outcome IN ('starting', 'running')"))
        if running >= DEADLINE_SLOTS:
            return "held: deadline turns running" + ("" if repo == "ergane" else f" ({repo})")
        return None

    def start_turn(self, lane, event):
        session_id = str(uuid.uuid4())
        claim_id = event["queue_id"] if "queue_id" in event else event["event_id"]
        with self.conn:
            turn_id = self.conn.execute(
                "INSERT INTO turns (lane, claim_id, claimed_as, unit, session_id, started_at, outcome) "
                "VALUES (?, ?, '', '', ?, ?, 'starting')", (lane, claim_id, session_id, stamp(self.now))).lastrowid
            by, unit = f"daemon turn {turn_id}", f"ergane-operator-turn-{turn_id}-{session_id[:8]}"
            self.conn.execute("UPDATE turns SET claimed_as=?, unit=? WHERE turn_id=?", (by, unit, turn_id))
        lease = DEADLINE_LEASE_MIN if lane == "deadline" else ORDINARY_LEASE_MIN
        claim = self.rows("claim", claim_id, by, "--lease-min", str(lease))
        if claim.returncode not in (0, 5):
            with self.conn:
                self.conn.execute("DELETE FROM turns WHERE turn_id=?", (turn_id,))
            if claim.returncode != 1:
                self.hold(claim_id, f"held: claim exit {claim.returncode}")
            return
        directory = self.ops / "turns" / str(turn_id)
        directory.mkdir(parents=True, exist_ok=True)
        repo = self.claim_repo(claim_id)
        checkout = self.repo_checkout(repo)
        template = json.loads((self.tree / "operator/turn-settings.json").read_text())
        values = {"tree": self.tree, "checkout": self.checkout, "ops": self.ops,
                  "repo": repo, "repo_checkout": checkout}

        def render(value):
            if isinstance(value, str):
                for name, replacement in values.items():
                    value = value.replace("{" + name + "}", str(replacement))
                return value
            if isinstance(value, list):
                return [render(item) for item in value]
            if isinstance(value, dict):
                return {key: render(item) for key, item in value.items()}
            return value

        settings = directory / "settings.json"
        settings.write_text(json.dumps(render(template), indent=2) + "\n")
        prompt_file = directory / "turn.md"
        text = (self.tree / "operator/turn.md").read_text()
        for name, value in (("tree", self.tree), ("checkout", self.checkout), ("ops", self.ops)):
            text = text.replace("{" + name + "}", str(value))
        prompt_file.write_text(text)
        if "queue_id" in event:
            met = event["event"]
            due = (f"is due: its condition {event['when_json']} was met by {met['kind']} {met['subject']}."
                   if met is not None else "is due again: an earlier turn ended before run-row, and nothing ran.")
            grant = event["grant"]
            command = f'\nRun it with: python3 -I {self.tree}/operator/act.py run-row {claim_id} --by "{by}"'
            body = (f"Lane: ordinary. Claimed as: {by}.\nQueued row {claim_id} {due}\n"
                    f"Grant {event['grant_id']}: {grant['action']}: {grant['scope']}.")
            prompt = body[:2000 - len(command)] + command
        else:
            recorded = datetime.fromisoformat(event["taken_at"]).astimezone(CENTRAL).strftime("%Y-%m-%d %H:%M:%S %Z")
            prompt = (f"Lane: {lane}. Claimed as: {by}.\n"
                      f"Event: {event['class']} {event['kind']} {event['subject']} (target {event['target']}), "
                      f"recorded {recorded}.\nDetail: {event['detail']}")[:2000]
        if repo != "ergane":
            repository_line = f"\nRepository: {repo} ({checkout})."
            prompt = prompt[:2000 - len(repository_line)] + repository_line
        argv = ["systemd-run", "--user", "--quiet", "--collect", "--unit", unit,
                "--property", f"RuntimeMaxSec={DEADLINE_S if lane == 'deadline' else ORDINARY_S}",
                "--working-directory", str(checkout), "--setenv", f"ERGANE_OPS_DIR={self.ops}",
                "--setenv", f"ERGANE_TURN_DIR={directory}",
                *(["--setenv", f"ERGANE_OPERATOR_REPO={repo}"] if repo != "ergane" else []),
                "--setenv", "BASH_DEFAULT_TIMEOUT_MS=1800000", "--setenv", "BASH_MAX_TIMEOUT_MS=1800000",
                "--", "/bin/sh", "-c", 'exec "$0" "$@" >"$ERGANE_TURN_DIR/result.json" 2>"$ERGANE_TURN_DIR/stderr.txt"',
                str(CLAUDE), "-p", prompt, "--model", MODEL, "--effort", EFFORT,
                "--permission-mode", "dontAsk", "--permission-prompts", "none", "--setting-sources", "",
                "--settings", str(settings), "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
                "--append-system-prompt-file", str(prompt_file),
                "--max-turns", "40", "--output-format", "json", "--session-id", session_id]
        try:
            result = self.runner(argv, timeout=15)
            error = (result.stderr or result.stdout or f"exit {result.returncode}").strip() if result.returncode else ""
        except (OSError, subprocess.TimeoutExpired) as exc:
            error = str(exc)
        with self.conn:
            self.conn.execute("UPDATE turns SET outcome=?, note=?, ended_at=? WHERE turn_id=?",
                              ("failed" if error else "running", f"never started: {error}" if error else "",
                               stamp(self.now) if error else None, turn_id))
            if not error:
                self.conn.execute("DELETE FROM holds WHERE subject=?", (claim_id,))


def act_on(db_path, now, lanes, *, runner=run, ops=OPS, tree=TREE, checkout=CHECKOUT, store=None, transcripts=None):
    if not set(lanes).issubset(LANES):
        raise ValueError(f"lanes must be from {','.join(LANES)}")
    store = store or os.environ.get("ERGANE_VERIFICATION_DB_PATH") or STORE
    transcripts = transcripts or Path.home() / ".claude/projects" / str(checkout).replace("/", "-")
    if runner is run:
        runner = partial(run, checkout=checkout)
    conn = open_turns(db_path)
    try:
        turn_wake = TurnWake(conn, db_path, now, runner, ops, tree, checkout, store, transcripts)
        turn_wake.reap()
        candidates = list(turn_wake.candidates())
        for lane, enabled, class_ in (("deadline", "deadline", "deadline"), ("ordinary", "judgment", "needs_judgment")):
            if enabled not in lanes:
                continue
            for event in candidates:
                if event["class"] != class_:
                    continue
                repo = claim_repo(conn, event["event_id"])
                reason = turn_wake.ordinary_hold(repo) if lane == "ordinary" else turn_wake.deadline_hold(repo)
                if reason:
                    turn_wake.hold(event["event_id"], reason)
                else:
                    turn_wake.start_turn(lane, event)
        if "queue" in lanes:
            turn_wake.queue_maintenance()
            for row in turn_wake.queue_candidates():
                reason = turn_wake.ordinary_hold(claim_repo(conn, row["queue_id"]))
                if reason:
                    turn_wake.hold(row["queue_id"], reason)
                else:
                    turn_wake.start_turn("ordinary", row)
    finally:
        conn.close()
