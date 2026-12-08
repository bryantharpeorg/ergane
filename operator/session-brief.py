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


def seat(session_id: str) -> str:
    packet = json.loads(PACKET.read_text())
    owner = packet.get("ownership", {})
    owner_id = owner.get("owner_task_id", "")
    short = owner_id.rsplit("-", 5)[-5] if owner_id.count("-") >= 5 else owner_id
    lines = [f"Seat per the packet: {short or 'none'} ({owner.get('owner_status', '?')}, transfer {owner.get('transfer_state', '?')})."]
    if session_id and session_id in owner_id:
        lines.append("This session IS the seat. Act within the bounds below.")
    elif session_id:
        lines.append(
            f"This session ({session_id[:8]}) is NOT the seat. Stay read-only: do not act on the floor, "
            "answer escalations or write the packet until Bryan appoints you here or the packet records a release."
        )
    else:
        lines.append("No session id was given, so seat identity is unchecked.")
    return "\n".join(lines)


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
        section("Seat", lambda: seat(hook.get("session_id", ""))),
        section("Floor", floor),
        section("Wake daemon (dry-run)", wake_daemon),
        section(f"Bounds ({BOUNDS})", bounds),
        section("Open asks (packet)", packet_asks),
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
