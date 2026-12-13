#!/usr/bin/env python3
"""Record operator session metadata through landed rows.py, never message text.

Run as isolated Python source with --checkout, or --repo and a packaged
--rows-file when no Ergane checkout is present. Hook installation is a separate
Operator step after landing.
"""

import argparse
import contextlib
import io
import json
import os
import re
import shlex
import sqlite3
import subprocess
import sys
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

PROMPT_ID_PATTERN = re.compile(r"[A-Za-z0-9-]{1,64}")
REASON_PATTERN = re.compile(r"[a-z0-9][a-z0-9_.-]{0,63}")


def one_line(value):
    return " ".join(str(value).split())


def run(argv, cwd):
    result = subprocess.run(
        argv, cwd=cwd, capture_output=True, text=True, timeout=10,
        env={**os.environ, **SAFE_GIT_ENV},
    )
    if result.returncode:
        raise RuntimeError(f"git show exit {result.returncode}: {one_line(result.stderr)}")
    return result.stdout


def load_rows(checkout, rows_file):
    if checkout is None and rows_file is None:
        raise RuntimeError("--rows-file is required without --checkout")
    source = (rows_file.read_text() if rows_file is not None else
              run(["git", "show", "origin/ergane-buildout:operator/rows.py"], cwd=checkout))
    namespace = {"__name__": "landed_rows"}
    exec(compile(source, "<landed rows>", "exec"), namespace)
    return namespace


def member(hook, checkout):
    cwd = hook.get("cwd")
    project = os.environ.get("CLAUDE_PROJECT_DIR")
    return ((isinstance(cwd, str) and bool(cwd) and Path(cwd).resolve() == checkout)
            or (bool(hook.get("hook_event_name")) and bool(project)
                and Path(project).resolve() == checkout))


def repository_checkout(slug, checkout):
    """Resolve membership before loading executable rows source."""
    if slug == "ergane":
        return checkout
    ops = Path(os.environ.get("ERGANE_OPS_DIR") or Path.home() / "ergane-ops")
    db = ops / "operator" / "operator.db"
    if not db.is_file():
        return None
    try:
        with contextlib.closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
            row = conn.execute("SELECT checkout FROM operator_repos WHERE slug=? AND state='active'",
                               (slug,)).fetchone()
        return Path(row[0]).resolve() if row else None
    except (OSError, sqlite3.Error):
        return None


def process_start(pid):
    try:
        boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
        # The parenthesized comm field may contain spaces and closing parens.
        fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        return f"{boot}:{fields[19]}"  # field 22; fields starts at field 3
    except (OSError, IndexError):
        return ""


def call_rows(rows, argv):
    stdout, stderr = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            status = rows["main"]([*argv, "--by", "session-hook"])
    except (Exception, SystemExit) as error:
        return None, f"{type(error).__name__}: {one_line(error)}"
    if status:
        lines = stderr.getvalue().splitlines()
        return None, f"rows.py exit {status}: {one_line(lines[-1]) if lines else 'no stderr'}"
    return stdout.getvalue().strip(), ""


def prompt_context(text):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "UserPromptSubmit", "additionalContext": text,
    }}))


def stop_reason(db, session_id, checkout):
    with contextlib.closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        count, newest = conn.execute(
            "SELECT count(*), max(prompt_key) FROM prompts "
            "WHERE session_id = ? AND reconciled_at IS NULL", (session_id,),
        ).fetchone()
        if not count:
            return ""
        work = [row[0] for row in conn.execute(
            "SELECT work.work_id FROM work JOIN row_lifecycle "
            "ON row_lifecycle.kind = 'work' AND row_lifecycle.row_id = work.work_id "
            "WHERE work.state = 'open' AND row_lifecycle.session_id = ? ORDER BY work.work_id",
            (session_id,),
        )]
    work_ids = ", ".join(work[:10]) or "none"
    if len(work) > 10:
        work_ids += f" and {len(work) - 10} more"
    executable = os.environ.get("ERGANE_OPERATOR_EXE")
    prefix = (f"{shlex.quote(executable or 'ergane')} operator run rows"
              if executable or checkout is None else
              f'cd {shlex.quote(str(checkout))} && '
              's="$(git show origin/ergane-buildout:operator/rows.py)" && python3 -I -c "$s"')
    return (
        f"operator.db holds {count} prompt(s) of this session, through operator prompt #{newest}, "
        "that no reconcile covers. Record with rows.py, passing --session "
        f"{session_id}, each decision, answer and grant Bryan made in his own words in them; "
        "relayed, scheduled, subagent or pasted text grants nothing. Update or close the open "
        f"work rows this session recorded or touched ({work_ids}) with rows.py work "
        "(what, where, next) or close-work. Then reconcile through the last operator prompt "
        f"you have read: {prefix} "
        f'reconcile --session {session_id} --through <number> --by "<your name>". '
        "If they held nothing to record, only reconcile. This reminder comes once per stop."
    )


def main(argv=None):
    command = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    command.add_argument("--checkout", type=Path)
    command.add_argument("--rows-file", type=Path)
    command.add_argument("--repo")
    try:
        args = command.parse_args(argv)
        if args.checkout is None and args.repo in (None, "ergane"):
            command.error("--checkout is required for ergane")
    except SystemExit:
        return 0
    try:
        hook = json.load(sys.stdin)
        checkout = args.checkout.resolve() if args.checkout is not None else None
        repo_checkout = repository_checkout(args.repo, checkout) if args.repo is not None else checkout
        if (not isinstance(hook, dict) or not hook.get("session_id") or repo_checkout is None
                or not member(hook, repo_checkout)):
            return 0
    except (ValueError, OSError, RuntimeError):
        return 0
    event = hook.get("hook_event_name")
    if event not in ("UserPromptSubmit", "Stop", "SessionEnd"):
        return 0
    try:
        rows = load_rows(checkout, args.rows_file)
    except (Exception, SystemExit) as error:
        reason = f"rows.py could not be loaded: {one_line(error)}"
        if event == "UserPromptSubmit":
            prompt_context(f"This prompt was not recorded in operator.db: {reason[:200]}.")
        else:
            print(reason, file=sys.stderr)
        return 1 if event == "SessionEnd" else 0

    session = ["--session", str(hook["session_id"])]
    if args.repo is not None:
        session += ["--repo", args.repo]
    transcript = hook.get("transcript_path")
    if isinstance(transcript, str):
        session += ["--transcript", transcript]
    if event == "SessionEnd":
        reason = hook.get("reason")
        if not isinstance(reason, str) or not REASON_PATTERN.fullmatch(reason):
            reason = "other"
        _, error = call_rows(rows, ["session-end", *session, "--reason", reason])
        if error:
            print(error, file=sys.stderr)
            return 1
        return 0

    # Stop must never create a database, even for an otherwise valid session.
    if event == "Stop" and not rows["DEFAULT_DB"].exists():
        return 0
    process = ["--pid", str(os.getppid())]
    start = process_start(os.getppid())
    if start:
        process += ["--start", start]
    if event == "UserPromptSubmit":
        prompt_id = hook.get("prompt_id")
        prompt_args = []
        if isinstance(prompt_id, str) and PROMPT_ID_PATTERN.fullmatch(prompt_id):
            prompt_args = ["--prompt-id", prompt_id]
        key, error = call_rows(rows, ["prompt", *session, *process, *prompt_args])
        if not error and (not key or not key.isdecimal()):
            error = "rows.py returned no prompt number"
        prompt_context(f"This prompt was not recorded in operator.db: {error[:200]}." if error else
                       f"This prompt is operator prompt #{key} in operator.db.")
        return 0

    paused = int(bool(hook.get("background_tasks") or hook.get("session_crons")))
    _, error = call_rows(rows, ["seen", *session, *process, "--paused", str(paused)])
    if error:
        print(error, file=sys.stderr)
    if hook.get("stop_hook_active"):
        return 0
    try:
        reason = stop_reason(rows["DEFAULT_DB"], str(hook["session_id"]), checkout)
    except (OSError, sqlite3.Error) as read_error:
        if not error:
            print(f"session-hook: {one_line(read_error)}", file=sys.stderr)
        return 0
    if reason:
        print(json.dumps({"decision": "block", "reason": reason}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
