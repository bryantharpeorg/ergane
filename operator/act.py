#!/usr/bin/env python3
"""The only way a turn acts on the floor.

Every action is checked against the bounds in code. This script never uses
shell=True and never puts an argument into a command string. Standard library
only; the fixed environment wrapper passes argv as positional arguments.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import pwd
import re
import sqlite3
import subprocess
import sys
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from string import Template
from zoneinfo import ZoneInfo

#: Git's command-scope settings for every command this script runs (spec 291):
#: a core.fsmonitor or hook planted in the checkout does not run.
SAFE_GIT_ENV = {
    "GIT_CONFIG_COUNT": "2",
    "GIT_CONFIG_KEY_0": "core.fsmonitor",
    "GIT_CONFIG_VALUE_0": "false",
    "GIT_CONFIG_KEY_1": "core.hooksPath",
    "GIT_CONFIG_VALUE_1": "/dev/null",
}

TREE = Path(__file__).resolve().parents[1]
OPS = Path(os.environ.get("ERGANE_OPS_DIR") or Path.home() / "ergane-ops")
DEFAULT_DB = OPS / "operator" / "operator.db"
DEFAULT_AWAY_LOG = OPS / "away-log.md"
STORE = Path(os.environ.get("ERGANE_VERIFICATION_DB_PATH") or
             Path.home() / ".local/state/ergane/runtime/verification.db")
TEMPORAL = Path.home() / ".temporalio" / "bin" / "temporal"
CHECKOUT = Path(os.environ.get("ERGANE_OPERATOR_CHECKOUT") or Path.home() / "code" / "ergane")
CENTRAL = ZoneInfo("America/Chicago")
ID = re.compile(r"^[0-9a-f]{12}$")
MAX_ANSWER = 4000
KNOWN_REQUIRES = {"no_draining_pinned_epics"}
QUEUE_BOUND = "run_granted_queued_row"
BUTTONS_BOUND = "escalation_buttons"
RETRY_BOUND = "escalation_retry"
ANSWER_BOUND = "answer_spec_interpretation_questions"
#: The entries that let `press` send each choice. Spec 282's rule on which choice is offered stays the ceiling.
CHOICE_BOUNDS = {"RETRY": (BUTTONS_BOUND, RETRY_BOUND), "KILL": (BUTTONS_BOUND,)}
#: A story that passed is retried again only on a page that came at least this long after its last RETRY (spec 320).
PASSED_RETRY_GAP = timedelta(minutes=10)
HAD_ITS_RETRY = "this story has had its one RETRY, so the page is Bryan's: record an ask and defer"
CANNOT_TELL_RETRY = ("cannot tell whether this story has had its one RETRY, so the page is Bryan's: "
                     "record an ask and defer")
#: A name is granted only by a line of exactly this form inside the `allowed_unattended:` block.
BOUND_ENTRY = re.compile(r"  - action: ([a-z][a-z0-9_]*)")
#: Every line at column 0 that starts with this counts as a version line, so a bare `version:` is a second one.
BOUND_VERSION = "version:"
LANDING_BRANCH = "ergane-buildout"
REPO = os.environ.get("ERGANE_OPERATOR_REPO") or "ergane"
#: A turn's cgroup, where its unit shows; a test points this at a file under its own folder.
CGROUP = Path("/proc/self/cgroup")
#: The unit `start_turn` names, with systemd's suffix; matched against one path component at a time.
TURN_UNIT = re.compile(r"ergane-operator-turn-([0-9]+)-[0-9a-f]{8}\.service")
BOUND_PLACEHOLDERS = ("HOME", "ERGANE_OPS_DIR")


class Refused(Exception):
    """A bound or a required read did not permit the action."""


class BoundsTemplate(Template):
    flags = 0
    pattern = r"\$(?:(?P<escaped>(?!))|(?P<named>(?!))|\{(?P<braced>[A-Za-z_][A-Za-z0-9_]*)\}|(?P<invalid>))"


def filled_bounds(text):
    """Validate every dollar in source order, including those in comments."""
    template = BoundsTemplate(text)
    placeholders = False
    for match in template.pattern.finditer(text):
        name = match.group("braced")
        if name is None:
            raise ValueError("a $ that begins no placeholder")
        if name not in BOUND_PLACEHOLDERS:
            raise ValueError(f"unknown placeholder ${{{name}}}")
        placeholders = True
    if not placeholders:
        return text
    home = os.environ.get("HOME")
    if not home:
        raise ValueError("HOME is not set")
    return template.substitute(HOME=home, ERGANE_OPS_DIR=os.environ.get("ERGANE_OPS_DIR") or home + "/ergane-ops")


def login_home():
    """The account's home from the password database, which no environment variable changes.

    A uid with no entry refuses. It never falls back to HOME, Path.home() or anything else the environment holds.
    """
    try:
        return Path(pwd.getpwuid(os.getuid()).pw_dir)
    except KeyError as error:
        raise Refused("the account has no home in the password database") from error


def gh_env():
    """The whole environment of a `gh` read: nothing in it comes from the caller's."""
    uid = os.getuid()
    return {"PATH": "/usr/bin:/bin", "HOME": str(login_home()), "XDG_RUNTIME_DIR": f"/run/user/{uid}",
            "DBUS_SESSION_BUS_ADDRESS": f"unix:path=/run/user/{uid}/bus"}


def run(argv, *, env_script=False, extra_env=None, timeout=60, fixed_env=None) -> subprocess.CompletedProcess:
    if env_script:
        argv = ["bash", "-c", 'eval "$(scripts/ergane-env.sh)" >/dev/null 2>&1 && exec "$@"', "_", *argv]
    # With fixed_env nothing comes from the caller's environment or extra_env; SAFE_GIT_ENV is last either way.
    env = ({**os.environ, **(extra_env or {}), **SAFE_GIT_ENV} if fixed_env is None
           else {**fixed_env, **SAFE_GIT_ENV})
    return subprocess.run(
        argv, cwd=CHECKOUT, stdin=subprocess.DEVNULL, capture_output=True,
        text=True, timeout=timeout, env=env,
    )


def ergane(*args):
    return [str(TREE / ".venv" / "bin" / "ergane"), *args]


def identifier(value):
    if not ID.fullmatch(value):
        raise argparse.ArgumentTypeError("expected a 12-character hex id")
    return value


def row_identifier(value):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,63}", value):
        raise argparse.ArgumentTypeError("invalid row or event id")
    return value


def parser():
    result = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    verbs = result.add_subparsers(dest="verb", required=True)
    for verb in ("press", "answer", "run-row", "defer", "status", "pending", "show"):
        command = verbs.add_parser(verb, allow_abbrev=False)
        for flag in ("--db", "--store", "--away-log"):
            command.add_argument(flag, type=Path, default=None)
        if verb in ("press", "answer", "run-row", "defer"):
            command.add_argument("--by", required=True)
        if verb == "status":
            command.add_argument("epic_id")
        elif verb != "pending":
            command.add_argument("id", type=row_identifier if verb in ("run-row", "defer") else identifier)
        if verb == "press":
            command.add_argument("choice", choices=("RETRY", "KILL"))
        elif verb == "answer":
            command.add_argument("text")
        elif verb == "defer":
            command.add_argument("--reason", required=True)
    return result


@contextmanager
def read_db(path):
    # as_uri quotes '?' and '#', which can occur in an explicitly supplied path.
    conn = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def stored(path, table, row_id):
    key = {"escalations": "escalation_id", "questions": "question_id"}[table]
    with read_db(path) as conn:
        row = conn.execute(f"SELECT * FROM {table} WHERE {key} = ?", (row_id,)).fetchone()
        return dict(row) if row is not None else None


def unresolved(args, table):
    row = stored(args.store, table, args.id)
    if row is None:
        raise Refused(f"{args.id} is not in the store")
    if row["resolution"] is not None:
        raise Refused(f"{args.id} is resolved: {row['resolution']}")
    return row


def event_target(args, kind, workflow_id):
    with read_db(args.db) as conn:
        row = conn.execute("SELECT target FROM events WHERE kind = ? AND subject = ?",
                           (kind, workflow_id)).fetchone()
    if row is None:
        raise Refused(f"no {kind} event for {workflow_id}")
    return row["target"]


def read_command(runner, argv, *, env_script=False, fixed_env=None):
    try:
        result = runner(argv, env_script=env_script, **({} if fixed_env is None else {"fixed_env": fixed_env}))
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        raise Refused(f"read failed: {error}") from error
    if result.returncode:
        raise Refused(f"read failed: {result.stderr or result.stdout or result.returncode}")
    return result.stdout.strip()


def read_json(runner, argv):
    try:
        return json.loads(read_command(runner, argv, env_script=True))
    except ValueError as error:
        raise Refused("read failed: invalid JSON") from error


def epic_status(runner, workflow_id, run_id=None):
    argv = [str(TEMPORAL), "workflow", "query", "-w", workflow_id, "--type", "epic_status",
            "--namespace", "factory"]
    if run_id:
        argv += ["--run-id", run_id]
    answer = read_json(runner, [*argv, "-o", "json"])
    try:
        status = answer["queryResult"][0]
        if not isinstance(status, dict):
            raise TypeError
        return status
    except (KeyError, IndexError, TypeError) as error:
        raise Refused(f"unreadable epic_status for {workflow_id}") from error


def recorded_identity(db, slug):
    """What the operator recorded for a repository with `rows.py repo`: `github` and `target`, None where missing."""
    with read_db(db) as conn:
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='repo_identity'").fetchone():
            row = conn.execute("SELECT github, target FROM repo_identity WHERE slug = ?", (slug,)).fetchone()
            if row is not None:
                return {"github": row["github"], "target": row["target"]}
    return {"github": None, "target": None}


def has_table(conn, name):
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()


def claim_repo(conn, claim_id):
    """The repository of a claim: an event's target, else its queued row's grant's, else Ergane's.

    `unknown` is Ergane's. operator/turns.py holds the same rule, since no script imports another; a test holds the
    two to the same answers.
    """
    event = (conn.execute("SELECT target FROM events WHERE event_id = ?", (claim_id,)).fetchone()
             if has_table(conn, "events") else None)
    repo = "ergane"
    if event is not None:
        repo = event[0]
    elif has_table(conn, "queue") and has_table(conn, "repo_scope"):
        scope = conn.execute("SELECT s.repo FROM queue q JOIN repo_scope s "
                             "ON s.kind = 'grant' AND s.row_id = q.grant_id WHERE q.queue_id = ?",
                             (claim_id,)).fetchone()
        repo = scope[0] if scope is not None else repo
    return "ergane" if repo == "unknown" else repo


def own_turn():
    """The turn this process runs in, `(turn id, unit)`, from the unit its cgroup path names; None when none does."""
    try:
        text = CGROUP.read_text()
    except (OSError, UnicodeError) as error:
        raise Refused(f"cannot read {CGROUP}: {error}") from error
    for line in text.splitlines():
        fields = line.split(":", 2)  # hierarchy:controllers:path
        if len(fields) < 3:
            continue
        for part in fields[2].split("/"):
            match = TURN_UNIT.fullmatch(part)
            if match:
                return int(match.group(1)), part.removesuffix(".service")
    return None


def acting_repo(args, turn_dir):
    """The repository `act.py` acts for, and inside a turn the turn's id.

    Outside a turn it is the environment's, as spec 286 left it, and the cgroup file is never opened. Inside one it
    is the repository the wake started the turn for, found through the unit the turn runs in; what the turn's own
    commands can set (the environment, the folder it names) must agree with it, or every verb is refused.
    """
    if turn_dir is None:
        return REPO, None
    found = own_turn()
    if found is None:
        raise Refused(f"no turn unit in {CGROUP}; a turn's act.py runs only in the unit the wake started")
    turn_id, unit = found
    for name in ("ERGANE_OPERATOR_CHECKOUT", "ERGANE_VERIFICATION_DB_PATH"):
        if name in os.environ:
            raise Refused(f"inside turn {turn_id}, {name} is set; the wake sets neither")
    if os.environ.get("HOME") != str(login_home()):
        raise Refused(f"inside turn {turn_id}, HOME is not the account's home")
    if Path(turn_dir).resolve() != (OPS / "turns" / str(turn_id)).resolve():
        raise Refused(f"ERGANE_TURN_DIR does not name turn {turn_id}'s folder")
    with read_db(args.db) as conn:
        row = (conn.execute("SELECT claim_id, outcome FROM turns WHERE turn_id = ? AND unit = ?",
                            (turn_id, unit)).fetchone() if has_table(conn, "turns") else None)
        if row is None:
            raise Refused(f"turn {turn_id} has no row for its unit")
        if row["outcome"] not in ("starting", "running"):
            raise Refused(f"turn {turn_id} is {row['outcome']}")
        repo = claim_repo(conn, row["claim_id"])
    if (os.environ.get("ERGANE_OPERATOR_REPO") or "ergane") != repo:
        raise Refused(f"turn {turn_id} is for {repo}")
    return repo, turn_id


def bounds_version(text, repo):
    """Refuse a landed bounds text that does not hold exactly one `version:` line at column 0, whose value is 1.

    Every column-0 line that starts with `version:` counts, whatever follows it, so `version:` alone or
    `version:<tab>2` is a second version rather than something the count skips.
    """
    lines = [line for line in text.split("\n") if line.startswith(BOUND_VERSION)]
    if not lines:
        raise Refused(f"landed bounds of {repo} name no version; act.py reads version 1")
    if len(lines) > 1:
        raise Refused(f"landed bounds of {repo} name {len(lines)} versions; act.py reads version 1")
    value = lines[0][len(BOUND_VERSION):]
    if value != " 1":
        shown = f"have version {value[1:]!r}" if value.startswith(" ") else f"have the version line {lines[0]!r}"
        raise Refused(f"landed bounds of {repo} {shown}; act.py reads version 1")


def granted(text):
    """The names an `allowed_unattended:` block grants, each by a line of exactly `  - action: <name>`.

    A blank or comment line neither ends the block nor grants; any other line at column 0 ends it. A name under
    another key, indented further, quoted, followed by a comment or misspelled grants nothing: every mistake
    narrows. Prose names such as `observe` are returned too; `require_bound` decides what a name lets act.py do.
    """
    names, inside = set(), False
    for line in text.split("\n"):
        if line == "allowed_unattended:":
            inside = True
        elif not line.strip() or line.lstrip(" ").startswith("#"):
            continue
        elif not line.startswith(" "):
            inside = False
        elif inside and (entry := BOUND_ENTRY.fullmatch(line)):
            names.add(entry.group(1))
    return names


def landing(args, repo):
    """`repo`'s recorded GitHub repository and its landing branch: where its bounds and its landing tip are read.

    Both come from the operator's own records, never from a checkout's remotes; a repository with no recorded
    GitHub repository, or another repository's with no active row, is refused before any read.
    """
    github = recorded_identity(args.db, repo)["github"]
    if not github:
        raise Refused(f"{repo} has no recorded GitHub repository; the Operator records it with rows.py repo --github")
    if repo == "ergane":
        return github, LANDING_BRANCH
    with read_db(args.db) as conn:
        row = (conn.execute("SELECT landing_branch FROM operator_repos WHERE slug = ? AND state = 'active'",
                            (repo,)).fetchone() if has_table(conn, "operator_repos") else None)
    if row is None:
        raise Refused(f"repository {repo} is not active")
    return github, row["landing_branch"]


def landed_bounds(args, repo, runner):
    """The names `repo`'s landed bounds grant, read once from the GitHub repository the operator recorded for it.

    Never from a local ref, a working copy or a remote's configuration, never `gh`'s `{owner}/{repo}` guess, and
    never another repository's file: a repository with no record, no file or unusable text is refused.
    """
    github, branch = landing(args, repo)
    encoded = read_command(runner, ["gh", "api", f"repos/{github}/contents/operator/bounds.yaml?ref={branch}",
                                    "--jq", ".content"], fixed_env=gh_env())
    try:
        # GitHub breaks `.content` into lines, so those newlines go; any other character outside base64 refuses.
        text = base64.b64decode(encoded.replace("\n", ""), validate=True).decode("utf-8")
    except (ValueError, UnicodeError) as error:
        raise Refused("unreadable landed bounds") from error
    try:
        text = filled_bounds(text)
    except ValueError as error:
        raise Refused(f"landed bounds unavailable: {error}") from error
    bounds_version(text, repo)
    return granted(text)


def require_bound(args, repo, names, runner):
    if not set(names) & landed_bounds(args, repo, runner):
        raise Refused(f"landed bounds of {repo} lack {' or '.join(names)}")


def check_target(args, row, runner):
    target = event_target(args, "escalation_pending", row["workflow_id"])
    if target == args.repo:
        return
    if args.repo != "ergane" or target != "unknown":
        raise Refused(f"the epic is not {args.repo}'s: its escalation_pending event's target is {target}")
    # The epic's own dispatched path, matched against what the operator recorded; no origin is read.
    recorded = recorded_identity(args.db, "ergane")["target"]
    if not recorded:
        raise Refused("ergane has no recorded target to match an unknown escalation's epic")
    status = epic_status(runner, "epic-" + row["epic_id"])
    target_repo = status.get("target_repo")
    if not isinstance(target_repo, str) or not target_repo:
        raise Refused("epic_status has no target_repo")
    if os.path.normpath(target_repo) != recorded:
        raise Refused("the epic's target_repo is not ergane's recorded target")


def choices(row):
    try:
        values = json.loads(row["choices"])
    except (TypeError, ValueError) as error:
        raise Refused("unreadable escalation choices") from error
    if not isinstance(values, list) or not all(isinstance(value, str) for value in values):
        raise Refused("unreadable escalation choices")
    return values


def press_choice(row):
    """The one choice spec 282's rule lets `press` send: RETRY while it is offered, KILL only when it is not."""
    offered = choices(row)
    return "RETRY" if "RETRY" in offered else "KILL" if "KILL" in offered else None


def aware(value):
    """A stored or Temporal timestamp as an aware datetime; ValueError or TypeError when it is not one."""
    when = datetime.fromisoformat(value)
    if when.tzinfo is None:
        raise ValueError("a time with no zone")
    return when


def had_its_retry(args, row, runner):
    """Whether the story of the page `row` has had its one RETRY in the current run of its epic (spec 320).

    A RETRY that a person pressed counts. The story gets another one only while it waits for something outside
    itself: a judge that is down, or its landing. The epic's start is read only when there is a RETRY to date.
    What cannot be told is refused, which leaves the page to Bryan as well.
    """
    story = (row["epic_id"], row["node_id"])
    with read_db(args.store) as conn:
        retries = conn.execute("SELECT resolved_at FROM escalations WHERE epic_id = ? AND node_id = ? "
                               "AND resolution = 'RETRY'", story).fetchall()
    if not retries:
        return False
    try:
        epic = read_json(runner, [str(TEMPORAL), "workflow", "describe", "-w", "epic-" + row["epic_id"],
                                  "--namespace", "factory", "-o", "json"])
        start = aware(epic["workflowExecutionInfo"]["startTime"])
        latest = max(aware(retry["resolved_at"]) for retry in retries)
        if latest < start:
            return False
        with read_db(args.store) as conn:
            results = conn.execute("SELECT id, verdict, judge_unavailable, finished_at FROM verification_results "
                                   "WHERE epic_id = ? AND node_id = ?", story).fetchall()
        finished = [(aware(result["finished_at"]), result["id"], result) for result in results]
        current = [entry for entry in finished if entry[0] >= start]
        if not current:
            return True
        newest = max(current, key=lambda entry: entry[:2])[2]
        silent = row["default_choice"] or "KILL"  # most pages store none, which means KILL
        # An attempt that waits for its judge has a FAIL row, so the flag is read before the verdict.
        if newest["judge_unavailable"] and silent in ("RETRY", "PAUSE_EPIC"):
            return False
        return not (newest["verdict"] == "PASS" and silent == "KILL"
                    and aware(row["sent_at"]) - latest >= PASSED_RETRY_GAP)
    except (Refused, KeyError, TypeError, ValueError) as error:
        raise Refused(CANNOT_TELL_RETRY) from error


def append_log(args, now, summary):
    stamp = now.astimezone(CENTRAL).strftime("%Y-%m-%d %-I:%M %p %Z")
    repo = f" ({args.repo})" if args.repo != "ergane" else ""
    line = " ".join(f"- {stamp} ({args.by}): act {args.verb} {args.id}{repo}: {summary}".split())[:400] + "\n"
    data = line.encode("utf-8")
    fd = os.open(args.away_log, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        if os.write(fd, data) != len(data):
            raise OSError("short away-log write")
    finally:
        os.close(fd)


def logged(args, now, summary, status):
    try:
        append_log(args, now, summary)
    except OSError as error:
        print(f"act: action ran, but away-log append failed: {error}", file=sys.stderr)
        return 5
    return status


def print_result(result):
    if result.stdout:
        print(result.stdout, end="" if result.stdout.endswith("\n") else "\n")
    if result.stderr:
        print(result.stderr, file=sys.stderr, end="" if result.stderr.endswith("\n") else "\n")


def floor_action(args, now, runner):
    table = "escalations" if args.verb == "press" else "questions"
    row = unresolved(args, table)
    if args.verb == "press":
        check_target(args, row, runner)
        allowed = press_choice(row)
        if args.choice != allowed:
            raise Refused("RETRY is offered so the bounds allow only RETRY" if allowed == "RETRY" else
                          "the bounds allow RETRY while it is offered, and KILL only when it is not")
        if args.choice == "RETRY" and had_its_retry(args, row, runner):
            raise Refused(HAD_ITS_RETRY)
        # Every check of spec 282, 286 and 320 is behind this one, so the bounds are read last before the action.
        require_bound(args, args.repo, CHOICE_BOUNDS[args.choice], runner)
        argv = ergane("build", "resolve", row["epic_id"], args.id, args.choice)
    else:
        args.text = args.text.strip()
        if not 1 <= len(args.text) <= MAX_ANSWER:
            raise Refused(f"answer must be 1 to {MAX_ANSWER} characters")
        target = event_target(args, "question_new", row["workflow_id"])
        if target != args.repo:
            raise Refused(f"the question is not {args.repo}'s: its question_new event's target is {target}")
        require_bound(args, args.repo, (ANSWER_BOUND,), runner)
        argv = ergane("build", "answer", row["epic_id"], args.id, args.text)
    try:
        result = runner(argv, env_script=True, extra_env={"ERGANE_VERIFICATION_DB_PATH": str(args.store)})
        print_result(result)
        code = result.returncode
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        print(f"act: action failed: {error}", file=sys.stderr)
        code = 1
    prefix = f"{row['epic_id']}/{row['node_id']}"
    summary = (f"{prefix} {args.choice}: exit {code}" if args.verb == "press" else
               f"{prefix} exit {code}: {args.text[:200]}")
    return logged(args, now, summary, 0 if code == 0 else 1)


def observe(args, runner):
    if args.verb == "status":
        result = runner(ergane("build", "status", args.epic_id), env_script=True,
                        extra_env={"ERGANE_VERIFICATION_DB_PATH": str(args.store)})
        print_result(result)
        return 0 if result.returncode == 0 else 1
    if args.verb == "pending":
        with read_db(args.store) as conn:
            pending = {table: [dict(row) for row in conn.execute(
                f"SELECT * FROM {table} WHERE resolution IS NULL")]
                for table in ("escalations", "questions")}
        print(json.dumps(pending, indent=2))
    else:
        row = stored(args.store, "escalations", args.id) or stored(args.store, "questions", args.id)
        if row is None:
            raise Refused(f"unknown id {args.id}")
        print(json.dumps(row, indent=2))
    return 0


def defer(args, now, turn_dir, runner):
    if not 1 <= len(args.reason.strip()) <= 400:
        raise Refused("reason must be 1 to 400 characters")
    row = stored(args.store, "escalations", args.id)
    if args.repo != "ergane":
        if row is not None:
            if event_target(args, "escalation_pending", row["workflow_id"]) != args.repo:
                raise Refused(f"escalation_pending event's target is not {args.repo}")
        elif stored(args.store, "questions", args.id) is None:
            raise Refused(f"{args.id} is neither an escalation nor a question in the store")
    # The resolution is checked before the choices are parsed. A question, a resolved escalation and one offering
    # neither choice are deferred with no bounds read.
    choice = press_choice(row) if row is not None and row["resolution"] is None else None
    if choice == "RETRY":
        try:
            if had_its_retry(args, row, runner):
                choice = None
        except Refused:
            choice = None  # `press` refuses this page too, so it is deferred, or no turn could handle it
    if choice:
        try:
            require_bound(args, args.repo, CHOICE_BOUNDS[choice], runner)
        except Refused:
            pass  # bounds that lack the entry, or cannot be read, grant no press: the deferral is recorded
        else:
            raise Refused("the bounds answer this escalation: press it")
    reason = args.reason.strip()
    (Path(turn_dir) / "handled.json").write_text(json.dumps({"id": args.id, "reason": reason}) + "\n")
    return logged(args, now, f"deferred: {reason}", 0)


def current_worker(runner):
    text = read_command(runner, [str(TEMPORAL), "worker", "deployment", "describe",
                                "--namespace", "factory", "--name", "ergane-worker"], env_script=True)
    for line in text.splitlines():
        fields = line.split()
        if len(fields) >= 2 and fields[0] == "CurrentVersionBuildID" and len(fields[1]) == 8:
            return fields[1]
    raise Refused("unreadable current worker version")


def check_requires(requires, worker, runner):
    for entry in requires:
        if entry not in KNOWN_REQUIRES:
            raise Refused(f"requires unknown {entry}")
    if "no_draining_pinned_epics" not in requires:
        return
    running = read_json(runner, [str(TEMPORAL), "workflow", "list", "--namespace", "factory", "--query",
                                "ExecutionStatus='Running' AND WorkflowType='EpicWorkflow'", "-o", "json"])
    if not isinstance(running, list):
        raise Refused("requires no_draining_pinned_epics: unreadable running epics")
    for item in running:
        try:
            execution = item["execution"]
            workflow_id, run_id = execution["workflowId"], execution.get("runId")
            if (not isinstance(workflow_id, str) or not workflow_id
                    or (run_id is not None and (not isinstance(run_id, str) or not run_id))):
                raise TypeError
            status = epic_status(runner, workflow_id, run_id)
        except (KeyError, TypeError) as error:
            raise Refused("requires no_draining_pinned_epics: unreadable running epic") from error
        if status.get("worker_revision") != worker:
            raise Refused("requires no_draining_pinned_epics does not hold")


def queue_payload(row):
    try:
        requires, argv, env = (json.loads(row[key]) for key in ("requires", "run", "env"))
    except (TypeError, ValueError) as error:
        raise Refused("unreadable queued row") from error
    if (not isinstance(requires, list) or not all(isinstance(value, str) for value in requires)
            or not isinstance(argv, list) or not argv or not all(isinstance(value, str) for value in argv)
            or not isinstance(env, dict) or not all(isinstance(value, str) for value in env.values())):
        raise Refused("invalid requires, argv or env in queued row")
    return requires, argv, env


def run_row(args, now, runner, turn_dir):
    with read_db(args.db) as conn:
        claim = conn.execute("SELECT * FROM claims WHERE event_id = ?", (args.id,)).fetchone()
        if claim is None:
            raise Refused("no claim for queued row")
        if claim["outcome"] is not None:
            raise Refused("claim has finished")
        if claim["claimed_by"] != args.by:
            raise Refused(f"claim held by {claim['claimed_by']}")
        row = conn.execute("SELECT * FROM queue WHERE queue_id = ?", (args.id,)).fetchone()
        if row is None or row["state"] != "claimed":
            raise Refused("queued row is missing or not claimed")
        scope = None
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='repo_scope'").fetchone():
            scope = conn.execute("SELECT repo FROM repo_scope WHERE kind='grant' AND row_id=?",
                                 (row["grant_id"],)).fetchone()
        # A grant with no repo_scope row is Ergane's. A queued row runs only for its grant's repository.
        owner = scope[0] if scope is not None else "ergane"
        if owner != args.repo:
            raise Refused(f"queued row {args.id} belongs to {owner}")
        try:
            expires = datetime.fromisoformat(row["expires_at"])
            if expires.tzinfo is None or expires <= now:
                raise ValueError
        except (TypeError, ValueError) as error:
            raise Refused("queued row is past its expiry or has an unreadable expiry") from error
        grant = conn.execute("SELECT state FROM grants WHERE grant_id = ?", (row["grant_id"],)).fetchone()
        if grant is None or grant["state"] != "active":
            raise Refused("grant is not active")
    # No database connection or transaction spans an external command.
    require_bound(args, args.repo, (QUEUE_BOUND,), runner)
    worker = current_worker(runner)
    requires, argv, env = queue_payload(row)
    check_requires(requires, worker, runner)
    if any(value.startswith("~") for value in argv):
        raise Refused("argv element starts with ~; no shell expands it")
    if any(value.startswith("@") and value not in ("@landing_tip", "@current_worker") for value in env.values()):
        raise Refused("unknown @ environment value")
    if "@landing_tip" in env.values():
        github, branch = landing(args, args.repo)
        tip = read_command(runner, ["gh", "api", f"repos/{github}/branches/{branch}", "--jq", ".commit.sha"],
                           fixed_env=gh_env())
        if not re.fullmatch(r"[0-9a-f]{40,64}", tip):
            raise Refused("unreadable landing tip")
        env = {key: tip if value == "@landing_tip" else value for key, value in env.items()}
    env = {key: worker if value == "@current_worker" else value for key, value in env.items()}
    marker = args.db.resolve().parent.parent / "turns" / "ran" / args.id
    marker.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(marker, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
    except FileExistsError as error:
        raise Refused("already ran; outcome was not recorded") from error
    os.close(fd)
    outcome, code, note = "failed", 1, ""
    try:
        result = runner(argv, extra_env=env, timeout=1200)
        print_result(result)
        code = result.returncode
        outcome = "done" if code == 0 else "failed"
        note = f"exit {code}"
        summary = note
    except subprocess.TimeoutExpired:
        note, summary = "timeout", "exit 1 (timeout)"
    except (OSError, ValueError) as error:
        note, summary = f"not started: {error}", "not started"
    finish = ["python3", "-I", str(TREE / "operator" / "rows.py"), "finish", "--id", args.id,
              "--by", args.by, "--outcome", outcome, "--note", note]
    if not turn_dir:
        finish += ["--db", str(args.db), "--away-log", str(args.away_log)]
    try:
        result = runner(finish)
        print_result(result)
        status = result.returncode if code == 0 else 1
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        print(f"act: finish failed: {error}", file=sys.stderr)
        status = 1
    script = next((Path(value).name for value in argv if value.endswith((".sh", ".py"))), Path(argv[0]).name)
    return logged(args, now, f"{script} {summary}", status)


def main(argv, now=None, runner=run):
    command = parser()
    try:
        args = command.parse_args(argv)
        turn_dir = os.environ.get("ERGANE_TURN_DIR")
        if turn_dir is not None and any(getattr(args, name) is not None for name in ("db", "store", "away_log")):
            command.error("no path flags inside a turn")
        if turn_dir is not None and not turn_dir:
            command.error("ERGANE_TURN_DIR must name the turn directory")
        args.db = args.db if args.db is not None else DEFAULT_DB
        args.store = args.store if args.store is not None else STORE
        args.away_log = args.away_log if args.away_log is not None else DEFAULT_AWAY_LOG
        if args.verb == "run-row" and (args.db.name != "operator.db" or args.db.parent.name != "operator"):
            command.error("--db must be named <dir>/operator/operator.db")
        if args.verb == "defer" and not turn_dir:
            command.error("defer runs only inside a turn")
        now = now if now is not None else datetime.now(timezone.utc)
        if now.tzinfo is None or now.utcoffset() is None:
            command.error("now must be timezone-aware")
    except SystemExit as error:
        return error.code
    try:
        args.repo, turn_id = acting_repo(args, turn_dir)
        if (turn_id is not None and args.verb in ("press", "answer", "run-row", "defer")
                and args.by != f"daemon turn {turn_id}"):
            raise Refused(f"inside turn {turn_id}, --by is daemon turn {turn_id}")
        if args.repo != "ergane":
            with read_db(args.db) as conn:
                active = None
                if has_table(conn, "operator_repos"):
                    active = conn.execute("SELECT 1 FROM operator_repos WHERE slug=? AND state='active'",
                                          (args.repo,)).fetchone()
            if not active:
                raise Refused(f"repository {args.repo} is not active")
        if args.verb == "run-row":
            return run_row(args, now, runner, turn_dir)
        if args.verb in ("press", "answer"):
            return floor_action(args, now, runner)
        if args.verb == "defer":
            return defer(args, now, turn_dir, runner)
        return observe(args, runner)
    except Refused as error:
        print("act: refused: " + " ".join(str(error).split()), file=sys.stderr)
        return 1
    except (OSError, sqlite3.Error) as error:
        print("act: database or file: " + " ".join(str(error).split()), file=sys.stderr)
        return 3
    except (ValueError, subprocess.TimeoutExpired) as error:
        print("act: read failed: " + " ".join(str(error).split()), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
