#!/usr/bin/env python3
"""Build the Ergane operator brief from live sources, for a Claude Code SessionStart hook.

Reads the hook's JSON on stdin (session_id, cwd, source) and prints a hook JSON
object whose additionalContext is the brief. Runs only for sessions whose
working directory is the operator checkout; anywhere else it prints nothing.

Every source is a read. Nothing here fetches, writes, dispatches or answers.
A source that fails is reported as unavailable, never guessed.

The bounds are read from the landing branch, so the checkout's current branch
never changes what an operator session may do. The wake daemon's last wake is
read from operator.db under the ops directory, the same way. The hook runs the landed copy of
this script for the same reason (see operator/README.md); run that way there is
no __file__, so --checkout names the operator checkout.

Run by hand to see the brief:  python3 operator/session-brief.py --text < /dev/null
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import sys
import time
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

CHECKOUT = Path(".")  # set in main() from --checkout or this file's repository
# Runtime state stays outside git: the packet and away-log change every turn.
OPS = Path(os.environ.get("ERGANE_OPS_DIR") or Path.home() / "ergane-ops")
PACKET = OPS / "operator" / "operator-packet.json"
AWAY_LOG = OPS / "away-log.md"
# The wake (operator/wake.py) records the floor here; the brief reads it, and never writes it.
WAKE_DB = OPS / "operator" / "operator.db"
WAKE_STALE_AFTER = timedelta(minutes=10)
WAKE_MAX_CHARS = 700
WAKE_CLASSES = ("milestone", "deadline", "needs_judgment")
PEER_DROPS = OPS / "plate-solver"
TEMPORAL = Path.home() / ".temporalio" / "bin" / "temporal"
LANDING_BRANCH = "ergane-buildout"
LANDING_REF = f"origin/{LANDING_BRANCH}"
BOUNDS = "operator/bounds.yaml"
CENTRAL = ZoneInfo("America/Chicago")
MAX_CHARS = 12000


def run(argv: list[str], timeout: float = 20, env_script: bool = False) -> str:
    """Run one read-only command in the operator checkout and return stdout."""
    if env_script:
        # ergane-env.sh prints export lines; eval them silently, never echo them.
        argv = ["bash", "-c", 'eval "$(scripts/ergane-env.sh)" >/dev/null 2>&1 && exec "$@"', "_", *argv]
    result = subprocess.run(
        argv, cwd=CHECKOUT, capture_output=True, text=True, timeout=timeout,
        stdin=subprocess.DEVNULL,
    )
    if result.returncode != 0:
        tail = (result.stderr or result.stdout).strip().splitlines()
        raise RuntimeError(tail[-1] if tail else f"exit {result.returncode}")
    return result.stdout


def section(title: str, build) -> str:
    try:
        body = build()
    except Exception as error:  # a failed source is reported, never guessed
        body = f"unavailable: {type(error).__name__}: {str(error)[:200]}"
    return f"## {title}\n{body.rstrip()}\n"


def central(moment: datetime) -> str:
    return moment.astimezone(CENTRAL).strftime("%-I:%M %p %Z %b %-d")


def operators() -> str:
    return (
        "There is no seat, so every session in this checkout acts within the bounds below. "
        "Queued actions are claimed through rows.py, so two sessions never run one."
    )


def bounds() -> str:
    local = CHECKOUT / BOUNDS
    try:
        text = run(["git", "show", f"{LANDING_REF}:{BOUNDS}"], timeout=10)
        origin = f"As landed on {LANDING_REF}."
        if local.exists() and local.read_text() != text:
            origin += " This checkout's copy differs; the landed one binds."
    except RuntimeError:
        text = local.read_text()
        origin = f"Not on {LANDING_REF} yet; showing this checkout's copy."
    kept = [line for line in text.splitlines() if not line.startswith("#")]
    return f"{origin} Bryan's file; never edit it. Propose changes as asks.\n" + "\n".join(kept).strip()


def floor() -> str:
    lines = []
    units = run(["systemctl", "--user", "list-units", "ergane-worker@*", "--no-legend", "--plain"], timeout=10)
    workers = [f"{u.split()[0]} {u.split()[3]}" for u in units.splitlines() if u.strip()]
    lines.append("- Workers: " + (", ".join(workers) if workers else "NONE RUNNING"))

    raw = run([str(TEMPORAL), "workflow", "list", "--namespace", "factory",
               "--query", "ExecutionStatus='Running'", "--limit", "50", "-o", "json"], env_script=True)
    running = json.loads(raw or "[]")
    escalations = [w for w in running if w["type"]["name"] == "EscalationWorkflow"]
    others = [w for w in running if w["type"]["name"] != "EscalationWorkflow"]
    if escalations:
        lines.append(f"- ESCALATIONS PENDING: {len(escalations)}. Each expires on its own clock.")
        lines += [f"  - {w['execution']['workflowId']} since {w.get('startTime', '')[:16]}Z" for w in escalations[:10]]
    else:
        lines.append("- Escalations pending: none")
    lines.append(f"- Running workflows: {len(others)}")
    lines += [f"  - {w['type']['name']} {w['execution']['workflowId']} since {w.get('startTime', '')[:16]}Z"
              for w in others[:12]]

    tip = run(["gh", "api", f"repos/{{owner}}/{{repo}}/branches/{LANDING_BRANCH}", "--jq", ".commit.sha"], timeout=15).strip()
    main = run(["gh", "api", "repos/{owner}/{repo}/branches/main", "--jq", ".commit.sha"], timeout=15).strip()
    lines.append(f"- {LANDING_BRANCH} tip on GitHub: {tip[:8]}; main: {main[:8]} (promotion is Bryan's)")

    branch = run(["git", "branch", "--show-current"], timeout=5).strip()
    head = run(["git", "rev-parse", "--short=8", "HEAD"], timeout=5).strip()
    dirty = [l for l in run(["git", "status", "--porcelain"], timeout=10).splitlines() if l.strip()]
    lines.append(f"- Operator checkout: {branch} at {head}, {len(dirty)} uncommitted path(s)")
    return "\n".join(lines)


def wake_daemon(db_path=None, now=None) -> str:
    """What the wake last recorded, from operator.db opened read-only.

    A wake the timer missed is the first thing said. The body is at most
    WAKE_MAX_CHARS characters: its last lines are dropped to keep that.
    """
    path = Path(db_path or WAKE_DB)
    now = now or datetime.now(timezone.utc)
    if not path.is_file():
        return (f"Not installed: no {path}. "
                "Nothing watches the floor while no operator session is open.")
    conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        last = conn.execute("SELECT taken_at, outcome FROM wakes ORDER BY wake_id DESC LIMIT 1").fetchone()
        if last is None:
            return f"No wake recorded in {path} yet. Nothing watches the floor until the timer has run once."
        lines = wake_lines(conn, *last, now)
    finally:
        conn.close()
    body = ""
    for line in lines:
        longer = f"{body}\n{line}" if body else line
        if len(longer) > WAKE_MAX_CHARS:
            break
        body = longer
    return body


def wake_lines(conn, taken_at: str, outcome: str, now: datetime) -> list[str]:
    """The wake's lines, the first ones the ones a long section keeps."""
    taken = datetime.fromisoformat(taken_at)
    if taken.tzinfo is None:
        taken = taken.replace(tzinfo=timezone.utc)
    age = now - taken
    minutes = max(0, int(age.total_seconds() // 60))
    lines = []
    if age > WAKE_STALE_AFTER:
        lines.append(f"STALE: no wake for {minutes} min; the timer may be stopped.")
    # An outcome is one line; an unavailable one says which source failed.
    lines.append(f"Last wake {central(taken)} ({minutes} min ago): {outcome.strip()[:200]}.")
    # taken_at is UTC text that ends in Z, so 24 hours back compares as text.
    since = (now - timedelta(hours=24)).astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    counts = dict(conn.execute(
        "SELECT e.class, count(*) FROM events e JOIN wakes w ON w.wake_id = e.wake_id "
        "WHERE w.taken_at >= ? GROUP BY e.class", (since,)))
    lines.append("Last 24 h: " + ", ".join(f"{name} {counts.get(name, 0)}" for name in WAKE_CLASSES) + ".")
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='turns'").fetchone():
        running = conn.execute("SELECT count(*) FROM turns WHERE outcome IN ('starting', 'running')").fetchone()[0]
        parts = [f"Turns: {running} running"]
        turns = conn.execute("SELECT lane, outcome, count(*) FROM turns WHERE started_at>=? "
                             "GROUP BY lane, outcome ORDER BY lane, outcome", (since,)).fetchall()
        if turns:
            parts.append("last 24 h: " + ", ".join(f"{lane} {result} {n}" for lane, result, n in turns))
        hold = conn.execute("SELECT reason, last_at FROM holds ORDER BY last_at DESC, rowid DESC LIMIT 1").fetchone()
        if hold:
            minutes_held = max(0, int((now - datetime.fromisoformat(hold[1])).total_seconds() // 60))
            parts.append(f"latest hold: {hold[0]} ({minutes_held} min ago)")
        lines.append(("; ".join(parts) + ".")[:300])
    lines += [f"- {cls} {kind} {subject[:48]}: would {would}" for cls, kind, subject, would in conn.execute(
        "SELECT class, kind, subject, would FROM events WHERE class IN ('deadline', 'needs_judgment') "
        "ORDER BY wake_id DESC, rowid DESC LIMIT 5")]
    return lines


def pull_requests() -> str:
    raw = run(["gh", "pr", "list", "--state", "open", "--limit", "30", "--json",
               "number,title,isDraft,mergeStateStatus,updatedAt"], timeout=20)
    prs = json.loads(raw)
    if not prs:
        return "none open"
    cutoff = datetime.fromtimestamp(time.time() - 30 * 86400, timezone.utc).isoformat()
    recent = [p for p in prs if p["updatedAt"] >= cutoff]
    stale = sorted(p["number"] for p in prs if p["updatedAt"] < cutoff)
    lines = [f"{len(prs)} open; touched in the last 30 days, newest first:"]
    for pr in sorted(recent, key=lambda p: p["updatedAt"], reverse=True)[:10]:
        draft = "draft " if pr["isDraft"] else ""
        lines.append(f"- #{pr['number']} {draft}{pr['mergeStateStatus']} {pr['updatedAt'][:10]} {pr['title'][:90]}")
    if stale:
        lines.append("- older and untouched: " + " ".join(f"#{n}" for n in stale))
    return "\n".join(lines)


def findings() -> str:
    raw = run(["uv", "run", "--quiet", "ergane", "findings", "list"], env_script=True)
    rows = []
    for line in raw.splitlines()[1:]:
        parts = line.split()
        if len(parts) < 5 or not parts[-2].isdigit():
            continue
        key = " ".join(parts[:-4])
        severity, status, count, age = parts[-4:]
        rows.append((key, severity, status, int(count), age))
    open_rows = [r for r in rows if r[2] == "open"]
    by_severity = Counter(r[1] for r in open_rows)
    rank = {"critical": 0, "error": 1, "warning": 2}
    top = sorted(open_rows, key=lambda r: (rank.get(r[1], 3), -r[3]))[:6]
    lines = [f"{len(open_rows)} open: " + ", ".join(f"{n} {s}" for s, n in by_severity.most_common())]
    lines += [f"- {r[1]} x{r[3]} {r[4]} {r[0][:110]}" for r in top]
    return "\n".join(lines)


def specs() -> str:
    raw = run(["uv", "run", "--quiet", "ergane", "spec", "list", "specs"], env_script=True)
    states: dict[str, list[str]] = {}
    for line in raw.splitlines():
        parts = line.split()
        if len(parts) >= 2 and re.match(r"^\d{3}-", parts[0]):
            states.setdefault(parts[1], []).append(parts[0][:3])
    lines = ["Counts: " + ", ".join(f"{len(v)} {k}" for k, v in sorted(states.items(), key=lambda kv: -len(kv[1])))]
    if states.get("ready"):
        lines.append("Ready (the roadmap dispatches these on its own if it runs): " + " ".join(states["ready"]))
    if states.get("draft"):
        lines.append("Draft: " + " ".join(states["draft"][-15:]))
    return "\n".join(lines)


def peer_drops() -> str:
    cutoff = time.time() - 14 * 86400
    files = sorted(
        (p for p in PEER_DROPS.glob("*") if p.is_file()
         and (p.name.startswith("finding-for-ergane-operator-") or p.name.startswith("handoff-ergane-"))
         and p.stat().st_mtime >= cutoff),
        key=lambda p: p.stat().st_mtime, reverse=True,
    )
    if not files:
        return f"none in {PEER_DROPS} in the last 14 days"
    return "\n".join(f"- {p} ({central(datetime.fromtimestamp(p.stat().st_mtime, timezone.utc))})" for p in files[:8])


def packet_asks() -> str:
    packet = json.loads(PACKET.read_text())
    generated = packet.get("generated_at", "?")
    lines = [f"Packet written {generated} by the seat; facts there are leads, recheck before acting."]
    pending = packet.get("pending_decision") or {}
    if pending:
        lines.append(f"- Pending decision for {pending.get('for', '?')}: {str(pending.get('question', ''))[:200]}")
    for ask in packet.get("authorizations", {}).get("approval_required", [])[:12]:
        lines.append(f"- ask {ask.get('action')}: {str(ask.get('scope', ''))[:140]}")
    return "\n".join(lines)


def ago(seconds: float) -> str:
    """A whole number of minutes, hours or days, rounded down."""
    seconds = max(0, int(seconds))
    if seconds < 3600:
        return f"{seconds // 60} min"
    if seconds < 48 * 3600:
        return f"{seconds // 3600} h"
    return f"{seconds // 86400} d"


@contextmanager
def rows_reader(db_path=None):
    """Read the shared file without importing rows or creating any state."""
    path = Path(db_path if db_path is not None else WAKE_DB)
    if not path.is_file():
        yield None
        return
    conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=10)
    try:
        imported = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'asks'").fetchone()
        yield conn if imported else None
    finally:
        conn.close()


def rows_body(lines: list[str], heading: str, limit: int, leading=()) -> str:
    """Drop the last rows to fit, rebuilding the shown count each time.

    Changed grants lead the count and active grants. If changes alone fill
    the section, keep their newest lines and the count, with zero active shown.
    """
    leading = list(leading)
    while True:
        body = "\n".join([*leading, heading.format(shown=len(lines)), *lines])
        if len(body) <= limit:
            return body
        if lines:
            lines.pop()
        else:
            leading.pop()


def asks_section(db_path=None, now=None) -> str:
    now = now or datetime.now(timezone.utc)
    with rows_reader(db_path) as conn:
        if conn is None:
            return "Rows not imported yet; showing the packet.\n" + packet_asks()
        rows = conn.execute(
            "SELECT ask_id, asked_at, question FROM asks WHERE state = 'open' ORDER BY asked_at, ask_id"
        ).fetchall()
    lines = []
    for ask_id, asked_at, question in rows:
        age = ago((now - datetime.fromisoformat(asked_at)).total_seconds())
        lines.append(" ".join(f"- {ask_id} ({age} old): {question}".split())[:120])
    return rows_body(lines, f"{len(rows)} open, {{shown}} shown, oldest first.", 1500)


def grants_section(db_path=None, now=None) -> str:
    now = now or datetime.now(timezone.utc)
    since = (now - timedelta(hours=24)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    until = now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with rows_reader(db_path) as conn:
        if conn is None:
            return "no rows yet"
        changes = conn.execute(
            "SELECT grant_id, state, superseded_by, closed_at FROM grants "
            "WHERE state IN ('superseded', 'revoked') AND closed_at >= ? AND closed_at <= ? "
            "ORDER BY closed_at DESC, grant_id", (since, until)
        ).fetchall()
        rows = conn.execute(
            "SELECT grant_id, action, scope FROM grants WHERE state = 'active' ORDER BY granted_at DESC, grant_id"
        ).fetchall()
    leading = []
    for grant_id, state, successor, closed_at in changes:
        change = f"superseded by {successor}" if state == "superseded" else "revoked"
        age = ago((now - datetime.fromisoformat(closed_at)).total_seconds())
        leading.append(f"- CHANGED {grant_id} {change} ({age} ago)")
    lines = [" ".join(f"- {grant_id}: {action + ': ' if action != grant_id else ''}{scope}".split())[:140]
             for grant_id, action, scope in rows]
    return rows_body(lines, f"{len(rows)} active, {{shown}} shown, newest first.", 800, leading)


def pending_due(conn, now):
    """Hook-local due rule: the hook is also run as source without __file__."""
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not {"events", "wakes"}.issubset(tables):
        return set()
    running = ({row[0] for row in conn.execute(
        "SELECT claim_id FROM turns WHERE outcome IN ('starting', 'running')")}
        if "turns" in tables else set())
    events = conn.execute("SELECT e.kind, e.detail, w.taken_at FROM events e "
                          "JOIN wakes w ON w.wake_id=e.wake_id").fetchall()
    due = set()
    for queue_id, raw, created in conn.execute(
            "SELECT queue_id, when_json, created_at FROM queue WHERE state='pending' AND expires_at>?",
            (now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),)):
        if queue_id in running:
            continue
        try:
            when = json.loads(raw)
        except (TypeError, ValueError):
            continue
        if not isinstance(when, dict):
            continue
        keys = set(when)
        landing = keys == {"landing_tip_moved"} and when["landing_tip_moved"] is True
        epic = isinstance(when.get("epic"), str) and bool(when["epic"])
        completed = epic and keys == {"epic", "status"} and when["status"] == "COMPLETED"
        merged = (epic and keys == {"epic", "node", "state"} and when["state"] == "MERGED"
                  and isinstance(when["node"], str) and bool(when["node"]))
        if not (landing or completed or merged):
            continue
        for kind, raw_detail, taken_at in events:
            if taken_at <= created:
                continue
            try:
                detail = json.loads(raw_detail)
            except (TypeError, ValueError):
                continue
            if not isinstance(detail, dict):
                continue
            if ((landing and kind == "landing_tip_moved")
                    or (detail.get("epic") == when.get("epic")
                        and ((completed and kind == "epic_completed")
                             or (merged and kind == "node_merged" and detail.get("node") == when["node"])))):
                due.add(queue_id)
                break
    return due


def queue_section(db_path=None, now=None) -> str:
    now = now or datetime.now(timezone.utc)
    with rows_reader(db_path) as conn:
        if conn is None:
            return "no rows yet"
        rows = conn.execute(
            "SELECT q.queue_id, q.state, q.grant_id, q.expires_at, q.when_json, c.claimed_by, c.lease_until "
            "FROM queue q LEFT JOIN claims c ON c.event_id = q.queue_id "
            "WHERE q.state IN ('pending', 'claimed') ORDER BY q.expires_at, q.queue_id"
        ).fetchall()
        due = pending_due(conn, now)
    if not rows:
        return "none pending"
    lines = []
    for queue_id, state, grant_id, expires_at, condition, holder, lease_until in rows:
        expiry = datetime.fromisoformat(expires_at)
        labels = f"- {queue_id} {state}"
        if queue_id in due:
            labels += " due"
        if expiry < now:
            labels += " PAST EXPIRY"
        if state == "claimed":
            labels += f" held by {holder} until {central(datetime.fromisoformat(lease_until))}"
        labels += f" (grant {grant_id}) expires {central(expiry)}"
        labels = " ".join(labels.split())
        room = 170 - len(labels) - 6  # ' when ' precedes the condition
        line = labels + (" when " + condition[:room] if room >= 20 else "")
        lines.append(line[:170])
    return rows_body(lines, f"{len(rows)} pending or claimed, {{shown}} shown, soonest expiry first.", 700)


def work_section(db_path=None, now=None) -> str:
    now = now or datetime.now(timezone.utc)
    with rows_reader(db_path) as conn:
        if conn is None:
            return "no rows yet"
        rows = conn.execute(
            "SELECT work_id, touched_at, touched_by, what, next_step, location FROM work "
            "WHERE state = 'open' ORDER BY touched_at DESC, work_id"
        ).fetchall()
    lines = []
    for work_id, touched_at, by, what, next_step, where in rows:
        age = ago((now - datetime.fromisoformat(touched_at)).total_seconds())
        lines.append(" ".join(f"- {work_id} ({age} ago, {by}): {what}; next: {next_step} @ {where}".split())[:200])
    return rows_body(lines, f"{len(rows)} open, {{shown}} shown, latest first.", 800)


def away_log() -> str:
    entries = [line for line in AWAY_LOG.read_text().splitlines() if line.startswith("- 20")]
    return "\n".join(line[:240] for line in entries[-6:]) or "empty"


def checkout_from(argv: list[str]) -> Path | None:
    if "--checkout" in argv[:-1]:
        return Path(argv[argv.index("--checkout") + 1]).resolve()
    here = globals().get("__file__")  # absent when run with -c from `git show`
    return Path(here).resolve().parents[1] if here else None


def main() -> int:
    global CHECKOUT
    text_mode = "--text" in sys.argv
    checkout = checkout_from(sys.argv[1:])
    if checkout is None:
        print("session-brief: run from git show, so --checkout <operator checkout> is required", file=sys.stderr)
        return 2
    CHECKOUT = checkout
    try:
        hook = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        hook = {}
    cwd = Path(hook.get("cwd") or os.getcwd()).resolve()
    if not text_mode and cwd != CHECKOUT:
        return 0  # not an operator session: inject nothing

    now = datetime.now(timezone.utc)
    source = hook.get("source", "manual")
    parts = [
        f"# Ergane operator brief, {central(now)} (SessionStart: {source})\n"
        "Built just now from live sources by operator/session-brief.py. "
        "Where it disagrees with a compaction summary or the packet, this is newer. "
        "If the bounds below are unavailable, treat every action as an ask.\n",
        section("Operators", operators),
        section("Floor", floor),
        section("Wake daemon (dry-run)", wake_daemon),
        section(f"Bounds ({BOUNDS})", bounds),
        section("Open asks", asks_section),
        section("Grants", grants_section),
        section("Queued actions", queue_section),
        section("Work in progress", work_section),
        section("Peer drops from plate-solver, last 14 days", peer_drops),
        section("Open PRs", pull_requests),
        section("Findings", findings),
        section("Specs", specs),
        section(f"Away-log, last entries ({AWAY_LOG})", away_log),
    ]
    brief = "\n".join(parts)
    if len(brief) > MAX_CHARS:
        brief = brief[:MAX_CHARS] + "\n[brief truncated; run the script with --text for all of it]"

    if text_mode:
        print(brief)
        return 0
    print(json.dumps({
        "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": brief},
        "systemMessage": f"Ergane operator brief loaded ({len(brief):,} chars)",
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
