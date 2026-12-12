"""US3 of spec 280: the brief shows the wake, and the timer is ready to install.

Every source is fake (plan trap 9): the wake's database is a temporary file
built with the wake's own SCHEMA, and the launcher runs against a fake checkout
holding only scripts/ergane-env.sh, a fake `temporal`, a fake `python3` and a
fake deployment tree. Nothing here runs temporal, gh or ergane, and nothing
writes outside tmp_path.
"""

from __future__ import annotations

import ast
import configparser
import importlib.util
import os
import sqlite3
import stat
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
BRIEF = REPO / "operator" / "session-brief.py"
WAKE = REPO / "operator" / "wake.py"
LAUNCHER = REPO / "operator" / "wake-current.sh"
README = REPO / "operator" / "README.md"
UNITS = REPO / "operator" / "systemd"
NOW = datetime(2026, 12, 8, 1, 2, 3, tzinfo=timezone.utc)


def ago(minutes: float, start: datetime = NOW) -> str:
    """A `taken_at` this many minutes before `start`, as the wake writes it."""
    moment = start - timedelta(minutes=minutes)
    return moment.isoformat(timespec="seconds").replace("+00:00", "Z")


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def wake() -> object:
    return load(WAKE, "wake_280_us3")


@pytest.fixture
def brief(tmp_path, monkeypatch) -> object:
    """The brief's module, with the ops directory under tmp_path."""
    monkeypatch.setenv("ERGANE_OPS_DIR", str(tmp_path / "ops"))
    return load(BRIEF, "brief_280_us3")


def database(wake, path: Path, wakes=(), events=()) -> Path:
    """A wake's database. `wakes` are (taken_at, outcome); `events` (wake_id, class, kind, subject, would)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(wake.SCHEMA)
    conn.executemany("INSERT INTO wakes (taken_at, outcome) VALUES (?, ?)", wakes)
    conn.executemany(
        "INSERT INTO events (event_id, wake_id, class, kind, subject, target, detail, would) "
        "VALUES (?, ?, ?, ?, ?, 'ergane', '{}', ?)",
        [(f"e{i}", *row) for i, row in enumerate(events)])
    conn.commit()
    conn.close()
    return path


def section(module, *args) -> str:
    return module.section("Wake daemon (dry-run)", lambda: module.wake_daemon(*args))


def event(wake_id: int, kind: str, cls: str = "needs_judgment") -> tuple:
    return (wake_id, cls, kind, f"epic-280-x/run-1/{kind}", f"start a {cls} turn")


def event_line(kind: str, cls: str = "needs_judgment") -> str:
    return f"- {cls} {kind} epic-280-x/run-1/{kind}: would start a {cls} turn"


# The brief's wake section (US3-S1 to US3-S5)


def test_the_section_shows_the_last_wake_and_its_latest_events(brief, wake, tmp_path, monkeypatch):
    # Since 285, every omitted event is counted after the newest listed events.
    monkeypatch.chdir(tmp_path)
    db = database(
        wake, Path("wake.db"),
        wakes=[(ago(25 * 60), "ok"), (ago(3), "ok")],
        events=[event(1, "a_day_old_escalation", "deadline"), event(1, "a_day_old_merge", "milestone"),
                event(1, "a_day_old_kill"),
                event(2, "node_killed"), event(2, "escalation_pending", "deadline"), event(2, "question_new"),
                event(2, "node_failed"), event(2, "epic_killed"), event(2, "landing_tip_moved", "milestone")])

    text = section(brief, db, NOW)
    body = text.split("\n", 1)[1].rstrip()

    assert text.startswith("## Wake daemon (dry-run)\n")
    lines = body.splitlines()
    assert lines[0] == "Last wake 6:59 PM CST Dec 7 (3 min ago): ok."
    # Counted by the wake that recorded them, in the last 24 hours only.
    assert lines[1] == "Last 24 h: milestone 1, deadline 1, needs_judgment 4."
    listed = [line for line in lines if line.startswith("- ")]
    expected = [event_line(kind) for kind in ("epic_killed", "node_failed", "question_new")] + [
        event_line("escalation_pending", "deadline"), event_line("node_killed")]
    assert listed and listed == expected[:len(listed)]
    assert lines[-1] == (f'+ {7 - len(listed)} more events; all: sqlite3 -readonly {db} '
                         '"SELECT * FROM events ORDER BY rowid DESC"')
    assert len(body) <= 700


def test_at_most_five_events_are_listed_newest_first(brief, wake, tmp_path, monkeypatch):
    # Since 285, events beyond the displayed prefix have an explicit count.
    monkeypatch.chdir(tmp_path)
    kinds = [f"node_killed_{n}" for n in range(7)]
    db = database(wake, Path("wake.db"), wakes=[(ago(3), "ok")],
                  events=[event(1, kind) for kind in kinds])

    lines = section(brief, db, NOW).rstrip().splitlines()

    listed = [line for line in lines if line.startswith("- ")]
    assert 0 < len(listed) <= 5
    assert listed == [event_line(kind) for kind in reversed(kinds)][:len(listed)]
    assert lines[-1] == (f'+ {len(kinds) - len(listed)} more events; all: sqlite3 -readonly {db} '
                         '"SELECT * FROM events ORDER BY rowid DESC"')
    assert len(brief.wake_daemon(db, NOW)) <= 700


def test_a_wake_over_ten_minutes_old_is_stale_and_says_for_how_long(brief, wake, tmp_path):
    db = database(wake, tmp_path / "fresh.db", wakes=[(ago(10), "ok")])
    assert section(brief, db, NOW).splitlines()[1] == "Last wake 6:52 PM CST Dec 7 (10 min ago): ok."

    db = database(wake, tmp_path / "stale.db", wakes=[(ago(10 * 60 + 30), "ok")])

    assert section(brief, db, NOW).splitlines()[1:3] == [
        "STALE: no wake for 630 min; the timer may be stopped.",
        "Last wake 8:32 AM CST Dec 7 (630 min ago): ok.",
    ]


def test_an_unavailable_outcome_is_named(brief, wake, tmp_path):
    db = database(wake, tmp_path / "operator.db",
                  wakes=[(ago(3), "unavailable: epic_status: the server closed the connection")])

    assert section(brief, db, NOW).splitlines()[1] == (
        "Last wake 6:59 PM CST Dec 7 (3 min ago): unavailable: epic_status: the server closed the connection.")


def test_no_database_says_not_installed_and_creates_nothing(brief, tmp_path):
    missing = tmp_path / "ops" / "operator" / "operator.db"
    assert brief.WAKE_DB == missing

    body = brief.wake_daemon(now=NOW)

    assert body == (f"Not installed: no {missing}. "
                    "Nothing watches the floor while no operator session is open.")
    assert not missing.parent.exists()


def test_a_database_with_no_wake_yet_says_so(brief, wake, tmp_path):
    db = database(wake, tmp_path / "operator.db")

    assert brief.wake_daemon(db, NOW) == (
        f"No wake recorded in {db} yet. Nothing watches the floor until the timer has run once.")


def test_the_database_is_opened_read_only_and_never_changed(brief, wake, tmp_path, monkeypatch):
    db = database(wake, tmp_path / "operator" / "operator.db", wakes=[(ago(3), "ok")],
                  events=[event(1, "node_killed")])
    db.chmod(0o444)
    before = (db.read_bytes(), db.stat().st_mtime_ns)
    opened = []
    connect = sqlite3.connect
    monkeypatch.setattr(brief.sqlite3, "connect", lambda *a, **k: opened.append((a, k)) or connect(*a, **k))

    assert event_line("node_killed") in brief.wake_daemon(db, NOW)

    assert all(a[0].startswith("file:") and a[0].endswith("mode=ro") for a, _ in opened), opened
    assert (db.read_bytes(), db.stat().st_mtime_ns) == before
    assert sorted(p.name for p in db.parent.iterdir()) == ["operator.db"]


def test_a_long_section_keeps_its_first_lines_and_drops_events_from_the_end(brief, wake, tmp_path, monkeypatch):
    # Since 285, the count line accounts for each event dropped to fit.
    monkeypatch.chdir(tmp_path)
    kinds = [f"node_killed_{n}" for n in range(5)]
    db = database(wake, Path("wake.db"),
                  wakes=[(ago(3), "unavailable: epic_status: " + "x" * 220)],
                  events=[event(1, kind) for kind in kinds])

    body = brief.wake_daemon(db, NOW)
    lines = body.splitlines()

    assert len(body) <= 700
    assert lines[0] == "Last wake 6:59 PM CST Dec 7 (3 min ago): unavailable: epic_status: " + "x" * (200 - len("unavailable: epic_status: ")) + "."
    assert lines[1] == "Last 24 h: milestone 0, deadline 0, needs_judgment 5."
    listed = [line for line in lines if line.startswith("- ")]
    assert listed == [event_line(kind) for kind in reversed(kinds)][:len(listed)]
    assert lines[-1] == (f'+ {len(kinds) - len(listed)} more events; all: sqlite3 -readonly {db} '
                         '"SELECT * FROM events ORDER BY rowid DESC"')


def test_the_section_is_after_floor_and_takes_no_path_from_the_file(brief):
    source = BRIEF.read_text(encoding="utf-8")

    floor, wake, bounds = (source.index(text) for text in (
        'section("Floor", floor)', 'section("Wake daemon (dry-run)", wake_daemon)', 'section(f"Bounds'))

    assert floor < wake < bounds
    # Since 285, the bound applies to each injected string.
    assert brief.INJECT_LIMIT_CHARS == 9500
    assert brief.WAKE_DB == brief.OPS / "operator" / "operator.db"
    function = next(node for node in ast.parse(source).body if getattr(node, "name", "") == "wake_daemon")
    assert "__file__" not in ast.get_source_segment(source, function)


# The systemd units and the launcher (US3-S6, US3-S7)


def unit(name: str) -> configparser.ConfigParser:
    parser = configparser.ConfigParser(interpolation=None)  # %t and %h are systemd's, not the parser's
    assert parser.read(UNITS / name)
    return parser


def test_the_service_is_a_flocked_oneshot_the_timer_runs_every_two_minutes():
    service = unit("ergane-operator-wake.service")

    assert service["Unit"]["description"] == "ergane operator wake (dry-run): record the floor; acts on nothing"
    assert service["Service"]["type"] == "oneshot"
    # Since 287, the oneshot wake is limited by its start timeout.
    assert service["Service"]["timeoutstartsec"] == "90"
    assert "runtimemaxsec" not in service["Service"]
    assert service["Service"]["execstart"] == (
        "/usr/bin/flock -n %t/ergane-operator-wake.lock %h/.local/libexec/ergane-operator-wake")
    assert "Install" not in service

    timer = unit("ergane-operator-wake.timer")

    assert timer["Timer"]["onbootsec"] == "90s"
    assert timer["Timer"]["onunitactivesec"] == "2min"
    assert timer["Timer"]["accuracysec"] == "15s"
    assert timer["Timer"]["unit"] == "ergane-operator-wake.service"
    assert timer["Install"]["wantedby"] == "timers.target"


FAKE_TEMPORAL = """\
#!/bin/sh
# Its stdout is only what Temporal prints; the record shows what it was asked.
{ printf 'temporal env=%s' "$ERGANE_TEST"; printf ' %s' "$@"; printf '\\n'; } >> "$RECORD"
[ -n "${FAKE_VERSION:-}" ] && echo "CurrentVersionBuildID  $FAKE_VERSION"
exit 0
"""
FAKE_PYTHON = """\
#!/bin/sh
{ printf 'python'; printf ' %s' "$@"; printf '\\n'; } >> "$RECORD"
"""
DEPLOYMENTS = Path(".local") / "state" / "ergane" / "supervision" / "deployments"
TEMPORAL = Path(".temporalio") / "bin" / "temporal"
QUERY = "temporal env=1 worker deployment describe --namespace factory --name ergane-worker"


@pytest.fixture
def floor(tmp_path) -> dict:
    """A fake HOME laid out as the launcher's defaults, and a record of what ran."""
    home = tmp_path / "home"
    record = tmp_path / "record"
    checkout = home / "code" / "ergane"
    (checkout / "scripts").mkdir(parents=True)
    env_script = checkout / "scripts" / "ergane-env.sh"  # executable, as the real one is
    env_script.write_text('echo "export ERGANE_TEST=1"\n')
    env_script.chmod(0o755)
    tree = home / DEPLOYMENTS / "be2bdf68" / "tree"
    (tree / "operator").mkdir(parents=True)
    (tree / "operator" / "wake.py").write_text("raise SystemExit('the real wake must not run here')\n")
    binaries = home / "bin"
    binaries.mkdir()
    (home / TEMPORAL).parent.mkdir(parents=True)
    for path, text in ((home / TEMPORAL, FAKE_TEMPORAL), (binaries / "python3", FAKE_PYTHON)):
        path.write_text(text)
        path.chmod(0o755)
    return {
        "home": home, "tree": tree, "checkout": checkout, "record": record,
        "paths": {"ERGANE_OPERATOR_CHECKOUT": str(checkout), "ERGANE_DEPLOYMENTS_DIR": str(home / DEPLOYMENTS),
                  "ERGANE_TEMPORAL_BIN": str(home / TEMPORAL)},
    }


def run_launcher(floor, overrides: dict, version: str = "be2bdf68") -> subprocess.CompletedProcess[str]:
    env = {key: value for key, value in os.environ.items() if not key.startswith("ERGANE_")}
    env.update(HOME=str(floor["home"]), RECORD=str(floor["record"]), FAKE_VERSION=version)
    env["PATH"] = f"{floor['home'] / 'bin'}:{env['PATH']}"
    env.update(overrides)
    return subprocess.run([str(LAUNCHER)], env=env, capture_output=True, text=True, timeout=30)


def ran(record: Path) -> list[str]:
    return record.read_text().splitlines() if record.exists() else []


def test_the_launcher_runs_the_current_versions_deployed_wake_in_dry_run(floor):
    result = run_launcher(floor, floor["paths"])

    assert (result.returncode, result.stderr) == (0, "")
    assert ran(floor["record"]) == [
        QUERY,
        f"python -I {floor['tree']}/operator/wake.py --dry-run --checkout {floor['checkout']}",
    ]


def test_the_launcher_defaults_to_the_home_paths(floor):
    result = run_launcher(floor, {})

    assert (result.returncode, result.stderr) == (0, "")
    assert ran(floor["record"]) == [
        QUERY,
        f"python -I {floor['tree']}/operator/wake.py --dry-run --checkout {floor['checkout']}",
    ]


def test_no_current_version_exits_4_and_names_it_without_running_the_wake(floor):
    result = run_launcher(floor, floor["paths"], version="")

    assert result.returncode == 4
    assert "worker version" in result.stderr and "CurrentVersionBuildID" in result.stderr
    assert ran(floor["record"]) == [QUERY]


def test_a_version_with_no_wake_script_exits_4_and_names_it_without_running_the_wake(floor):
    (floor["tree"] / "operator" / "wake.py").unlink()

    result = run_launcher(floor, floor["paths"])

    assert result.returncode == 4
    assert "operator/wake.py" in result.stderr and str(floor["tree"]) in result.stderr
    assert ran(floor["record"]) == [QUERY]


def test_the_launcher_is_an_executable_posix_shell_script():
    # Git records only the executable bit (100755); the checkout's umask sets
    # the rest, and the worker's umask makes it 0775.
    assert LAUNCHER.stat().st_mode & stat.S_IXUSR
    assert LAUNCHER.read_text(encoding="utf-8").splitlines()[0] == "#!/bin/sh"


# The README (US3-S8)


def readme_section(heading: str) -> str:
    text = README.read_text(encoding="utf-8")
    assert text.count(f"\n{heading}\n") == 1
    return text.partition(f"\n{heading}\n")[2].split("\n## ", 1)[0]


def test_the_readme_drops_the_old_limit_and_documents_the_wake_and_its_install():
    readme = README.read_text(encoding="utf-8")

    assert "Nothing watches the floor while no operator session is open" not in readme
    limits = readme_section("## Limits")
    assert "every two minutes" in limits and "dry-run" in limits and "acts on nothing" in limits

    wake = readme_section("## The wake (dry-run)")
    assert "operator.db" in wake and "acts on nothing" in wake
    for step in ("Operator step", "git show origin/ergane-buildout:operator/wake-current.sh",
                 "~/.local/libexec/ergane-operator-wake", "~/.config/systemd/user/",
                 "ergane-operator-wake.service", "ergane-operator-wake.timer",
                 "systemctl --user daemon-reload", "systemctl --user enable --now ergane-operator-wake.timer"):
        assert step in wake, step
