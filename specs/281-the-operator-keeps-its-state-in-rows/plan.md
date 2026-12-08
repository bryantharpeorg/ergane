# Plan: The operator keeps its state in rows

## Reviewed source

Reviewed at `d780d5c29e57860c76e07305cf960710dfb5c09b` on `ergane-buildout`.
Spec 280's trio was read from its pull request, #959, at `7baf65e4`. This spec
depends on 280 having landed, so its code is named below by spec and symbol, not
by line: none of it is on the landing branch yet. Recheck every anchor by symbol
at your assignment base. The line numbers are hints.

- `OPS` (`operator/session-brief.py:36`): `$ERGANE_OPS_DIR` or `~/ergane-ops`, the directory `rows.py` shares
- `PACKET` (`operator/session-brief.py:37`) and `AWAY_LOG` (`operator/session-brief.py:38`): the packet the import reads, and the log every write appends to
- `MAX_CHARS` (`operator/session-brief.py:50`): 12000, as spec 280 set it; this spec leaves it there
- `operator/session-brief.py:68` — `section` (a failed source is reported, never guessed)
- `operator/session-brief.py:76` — `central` (Central time, which the new sections reuse)
- `operator/session-brief.py:80` — `seat` (unchanged: it reads the packet's `ownership` until phase 2)
- `operator/session-brief.py:260` — `packet_asks` (kept, as the fallback before the import)
- `operator/session-brief.py:272` — `away_log` (reads lines that start with `- 20`, the form `rows.py` writes)
- `operator/session-brief.py:284` — `main` (its `section("Open asks (packet)", packet_asks)` at `operator/session-brief.py:311` is what US3 replaces)
- `operator/README.md:18` — "What stays outside git", which US3 extends with `operator.db`
- `tests/test_operator_bounds.py:23` — `_brief` and `tests/test_operator_bounds.py:56` — `test_the_landed_copy_honours_the_named_checkout` (the landed brief runs with `-c` and no `__file__`)
- `tests/test_ergane_install_closing_step.py:326` — `_ergane_residue` (trap 13)
- `EXPECTED_CORPUS_SIZE` (`tests/test_218_profile_validator.py:18`): 250 after #959; this spec's pull request moves it to 251, not any story

**What spec 280 provides, by symbol, in its landed form:**
- `operator/wake.py`: `SCHEMA`, `SCHEMA_VERSION`, `open_db`, and the `schema_version`, `wakes` and `events` tables. The `events` table's key is `event_id`.
- `operator/session-brief.py`: `WAKE_DB` (`OPS / "operator" / "operator.db"`), `wake_daemon`, the `Wake daemon (dry-run)` section after `Floor`, and `MAX_CHARS = 12000`.
- `operator/README.md`: its `## The wake (dry-run)` section.
- Its rules this spec keeps: the database uses SQLite's default rollback journal (no WAL), and the brief opens it read-only.

## Measured facts

Measured on tharpebox on 2026-12-06:

- The packet's keys are `schema_version`, `packet_kind`, `generated_at`, `release`,
  `ownership`, `goal`, `limits`, `state`, `authorizations`, `pending_decision`,
  `next_transition`, `resume_reads`, `evidence` and `event_log`.
- `authorizations.approved` held 5 entries, each with `action`, `scope`,
  `granted_at` and `source_ref`. `authorizations.approval_required` held 18,
  each with `action`, `scope` and `source_ref`. No `action` repeated within
  either list. Every `action` was lower-case snake case.
- `pending_decision` is `{for, question, asked_at}`. `next_transition` is a string.
- The away-log had 2,073 lines. Recent lines read
  `- 2026-12-06 10:27 PM CST (Claude 7dffbd47): …`.
- The brief, built by hand, was 8,513 characters. Its `Open asks (packet)`
  section was 1,966 of them, and showed 12 of the 18 asks. A second
  measurement that night gave 8,530 and 1,969.
- `/usr/bin/python3` is 3.14.4.
- Re-measured on 2026-12-08, after spec 280 landed at b957f388: the brief was
  8,398 characters, its `Open asks (packet)` section 2,029, and its
  `Wake daemon (dry-run)` section 159 (no database yet; its limit is 700).

## Why one script

The design names two writers, `record.py` and `claim.py`. This spec makes them
one file, `operator/rows.py`, for one reason. Under `python3 -I`, a script's own
directory is not on `sys.path`. Run as `-c` source, the way the hook runs the
landed brief, a script has no `__file__` to find a sibling with. Two scripts
sharing a schema would need one of those. One script needs neither, and it is
still the only writer.

## US1 design

**`operator/rows.py`.** It is one file, standard library only, in the style of
`session-brief.py`. Its module docstring says that it is the only writer of the
operator's rows, that every write commits and then appends one away-log line,
and that it never acts on the floor.

**Constants.**
- `OPS`, the same expression as the brief's.
- `DEFAULT_DB = OPS / "operator" / "operator.db"` and `DEFAULT_AWAY_LOG = OPS / "away-log.md"`.
- `DEFAULT_PACKET = OPS / "operator" / "operator-packet.json"`.
- `CENTRAL = ZoneInfo("America/Chicago")`.
- `ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,63}$")`.
- `ROWS_SCHEMA_VERSION = 1`, and `ROWS_SCHEMA`, the DDL below.

```sql
CREATE TABLE IF NOT EXISTS rows_schema_version (version INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS asks (
    ask_id    TEXT PRIMARY KEY,
    question  TEXT NOT NULL,
    asked_by  TEXT NOT NULL,
    asked_at  TEXT NOT NULL,                -- UTC, %Y-%m-%dT%H:%M:%SZ
    state     TEXT NOT NULL CHECK (state IN ('open', 'granted', 'declined', 'withdrawn')),
    closed_at TEXT,
    closed_by TEXT,
    note      TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS grants (
    grant_id      TEXT PRIMARY KEY,
    action        TEXT NOT NULL,
    scope         TEXT NOT NULL,
    source        TEXT NOT NULL,            -- Bryan's words and when, or the packet's source_ref
    ask_id        TEXT REFERENCES asks (ask_id),
    granted_at    TEXT NOT NULL,
    recorded_by   TEXT NOT NULL,
    state         TEXT NOT NULL CHECK (state IN ('active', 'spent', 'superseded', 'revoked')),
    superseded_by TEXT REFERENCES grants (grant_id),
    closed_at     TEXT,
    note          TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS queue (
    queue_id   TEXT PRIMARY KEY,
    grant_id   TEXT NOT NULL REFERENCES grants (grant_id),
    when_json  TEXT NOT NULL,               -- canonical JSON object; phase 2 evaluates it
    requires   TEXT NOT NULL,               -- canonical JSON list of strings
    run        TEXT NOT NULL,               -- canonical JSON argv
    env        TEXT NOT NULL,               -- canonical JSON object of strings
    mode       TEXT NOT NULL CHECK (mode IN ('model', 'direct')),
    expires_at TEXT NOT NULL,
    state      TEXT NOT NULL CHECK (state IN ('pending', 'claimed', 'done', 'failed', 'expired')),
    created_at TEXT NOT NULL,
    created_by TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS work (
    work_id    TEXT PRIMARY KEY,
    what       TEXT NOT NULL,
    location   TEXT NOT NULL,               -- worktree, branch or pull request
    next_step  TEXT NOT NULL,
    state      TEXT NOT NULL CHECK (state IN ('open', 'done', 'dropped')),
    touched_at TEXT NOT NULL,
    touched_by TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS claims (
    event_id    TEXT PRIMARY KEY,           -- a queue_id, or an event_id from the wake's events table
    claimed_by  TEXT NOT NULL,
    claimed_at  TEXT NOT NULL,
    lease_until TEXT NOT NULL,
    holder_host TEXT NOT NULL,
    holder_pid  INTEGER,                    -- NULL when the claimer gave none
    outcome     TEXT,                       -- NULL while held
    finished_at TEXT
);
```

US1 creates `queue` and `claims`, which US2 fills and US3 reads, so that US2
and US3 can be built in parallel. Nothing in this spec sets a queued row to
`expired`. Phase 2 will, and the state is in the `CHECK` now so that phase 2
needs no migration. `REFERENCES` documents the links. `rows.py` checks each
link in code, and does not turn on `PRAGMA foreign_keys`.

**Opening.** `open_rows(path)` creates the parent directory, connects with
`timeout=10`, and runs `ROWS_SCHEMA` in one transaction. It inserts the
`rows_schema_version` row once, and refuses a database whose rows version is not
`ROWS_SCHEMA_VERSION`. It never reads or writes spec 280's `schema_version`,
`wakes` or `events`, except that US2 reads `events`. It keeps the default
rollback journal.

**Time.** Every stored time is UTC in the form `%Y-%m-%dT%H:%M:%SZ`.
`main(argv, now=None)` takes `now` from `datetime.now(timezone.utc)` when it is
`None`. Tests pass a timezone-aware UTC `now`, never a naive one, because
`astimezone` would read a naive time as local.

**The command line.** `main(argv: list[str], now: datetime | None = None) -> int`
uses `argparse` subcommands. Every subcommand takes `--db` (default
`DEFAULT_DB`), `--away-log` (default `DEFAULT_AWAY_LOG`) and a required `--by`,
the name of whoever records the row ("Bryan", "Claude 7dffbd47"). US1's verbs:

| Verb | Arguments | Effect |
| --- | --- | --- |
| `ask` | `--id --question` | a new `open` ask |
| `answer` | `--id --state granted\|declined\|withdrawn [--note]` | closes an `open` ask |
| `grant` | `--id --action --scope --source [--ask] [--supersedes ID]…` | a new `active` grant (rules below) |
| `close-grant` | `--id --state spent\|revoked [--note]` | closes an `active` grant |
| `work` | `--id --what --where --next` | inserts an `open` work row, or updates an `open` one's `what`, `location`, `next_step`, `touched_at` and `touched_by` |
| `close-work` | `--id --state done\|dropped` | closes an `open` work row |
| `import-packet` | `[--packet PATH]` | the one-time import below |

**The grant's rules**, all in its one transaction:
- The new id must not exist.
- Each `--supersedes` id must be an `active` grant. It becomes `superseded`, with
  `superseded_by` the new id and `closed_at` set.
- Any other `active` grant whose `action` equals the new grant's makes the write
  refused: `active grant <id> has the same action; name it with --supersedes`.
- `--ask`, when given, must be an `open` ask. It becomes `granted`, with
  `closed_at` and `closed_by`.

A `work` on a closed id is refused: `work <id> is <state>; record new work under a new id`.

**Exit status.**
- 0: the row was written and its away-log line appended.
- 1: refused. One line on stderr, starting `rows: refused: `, and nothing written.
- 2: a usage error. That covers `argparse`'s own errors, an id that does not
  match `ID_PATTERN`, and JSON or a time in the wrong form. `main` catches the
  `SystemExit` that `argparse` raises and returns its code, so an in-process
  test sees a return value of 2.
- 3: the database could not be opened or written, including another rows schema version.
- 5: the row was committed, but its away-log line could not be appended. The
  message says so. The row stays committed.

**The away-log line.** After the commit, the write appends one line:

```
- 2026-12-06 10:40 PM CST (Bryan): rows grant g2: land_pr: #959 only (supersedes g1)
```

- The time is `now.astimezone(CENTRAL).strftime("%Y-%m-%d %-I:%M %p %Z")`.
- Every run of whitespace in the summary, newlines included, becomes one
  space. The line is cut to 400 characters and ends with one `\n`.
- The file is opened with `os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)`,
  written with one `os.write` and closed. It is never read, truncated or rewritten.

| Verb | Summary |
| --- | --- |
| `ask` | the question |
| `answer` | the state, then `: <note>` if a note was given |
| `grant` | `<action>: <scope>`, then ` (supersedes a, b)` and ` (answers <ask>)` when they apply |
| `close-grant` | the state, then `: <note>` |
| `work` | `<what>; next: <next>` |
| `close-work` | the state |
| `import-packet` | `<G> grants, <A> asks, <W> work rows from <path> (sha256 <first 12 hex>)`, with the packet's file name as the id |

**The import.** `import-packet` reads the packet as JSON, maps it as below, and
writes every row in one transaction:

| Packet | Row |
| --- | --- |
| each `authorizations.approved[]` | grant: `grant_id` and `action` = its `action`; `scope`; `source` = `source_ref`, or `"packet"`; `granted_at` = its `granted_at`, or the packet's `generated_at`; `recorded_by` = `--by`; `ask_id` NULL; `state` `active` |
| each `authorizations.approval_required[]` | ask: `ask_id` = `action`; `question` = `scope`; `asked_at` = the packet's `generated_at`; `asked_by` `"packet"`; `note` = `source_ref` |
| `pending_decision`, when it has a `question` | ask: `ask_id` `pending_decision`; `question`; `asked_at` = its `asked_at`, or `generated_at`; `asked_by` `"packet"`; `note` = `for <for>` |
| `next_transition`, when a nonempty string | work: `work_id` `next_transition`; `what` `"the packet's next transition"`; `location` = the packet's path; `next_step` = the string; `touched_at` = `generated_at`; `touched_by` `"packet"` |

- **Refusals.** The whole import is refused, with nothing written, when:
  - an entry's `action` does not match `ID_PATTERN`;
  - an `action` repeats within `approved`, which would be two active grants with one action;
  - an entry's own time (an `approved` entry's `granted_at`, or
    `pending_decision`'s `asked_at`) is present but is not in the stored form;
  - any id exists already in its table.

  The refusal names the first offending entry, and the import exits 1.
- **Times.** The packet's `generated_at` is never a reason to refuse. When it is
  missing, or not in the stored form, it falls back to `now`.
- **The packet.** It is opened for reading only.
- **Running it twice.** A second run collides on the first id, and is refused.

## US2 design

**More verbs on the same command line.** US2 adds `queue`, `claim` and `finish`,
and a module function `alive(pid: int) -> bool`. US1's verbs and their behavior
stay as they are.

**`queue --id --grant --when --run [--requires] [--env] [--mode] --expires`.**
- **Parsing.** `--when` must parse as a nonempty JSON object. `--requires`
  defaults to `[]` and must be a JSON list of strings. `--run` must be a JSON
  list of at least one string. `--env` defaults to `{}` and must be a JSON object
  whose values are strings. `--mode` is `model` (the default) or `direct`.
  `--expires` must match `^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$`. Any failure
  here exits 2.
- **Rules.** The grant must exist and be `active`, the expiry must be after
  `now`, and the id must be new. Any failure here exits 1.
- **Stored form.** JSON is stored canonical:
  `json.dumps(value, sort_keys=True, separators=(",", ":"))`. The row starts
  `pending`, with `created_at`, `created_by` and `updated_at`.
- **Away-log summary.** `grant <g>, when <when>, expires <expires_at>`.

`rows.py` never evaluates `when` or `requires` (FR-007).

**`claim --id [--lease-min N] [--pid P]`.** `--lease-min` defaults to 30 and must
be 1 to 240, and `--pid` must be 1 or more, or it exits 2. A pid of 0 would make
`os.kill(0, 0)` signal the caller's own process group and report it alive. In one `BEGIN IMMEDIATE` transaction:
1. **An existing claim for the id.**
   - It has an outcome: refused, `already finished: <outcome>`.
   - `lease_until` is after `now`: refused, `held by <claimed_by> until <lease_until>`.
   - Its `holder_host` is not `socket.gethostname()`: refused, `the lease lapsed, but the holder ran on <host>`.
   - Its `holder_pid` is set and `alive(pid)`: refused, `the lease lapsed, but holder pid <pid> is alive`.
   - Otherwise it is reclaimed. The row's `claimed_by`, `claimed_at`,
     `lease_until`, `holder_host` and `holder_pid` are overwritten in place, and
     the away-log summary is `reclaimed from <old claimed_by> until <lease_until>`.
2. **No claim, and the id is a queued row.**
   - Its state must be `pending`, or the claim is refused with `queued row is <state>`.
3. **Any claim of a queued row, new or reclaimed.**
   - `expires_at` must be after `now`: otherwise refused, `past its expiry <expires_at>`.
   - Its grant must be `active`: otherwise refused, `grant <g> is <state>`.
   - Then the claim row is inserted or updated, and the queued row is set to
     `claimed` with `updated_at`.
4. **No claim, and the id is a wake event.** That means an `events` table
   exists and holds the id. The claim row is inserted, and nothing else changes.
5. **Anything else** is refused: `unknown id`.

The new claim's summary is `claimed until <lease_until>`. `holder_host` is
`socket.gethostname()`, and `holder_pid` is `--pid` or NULL.

**`finish --id --outcome done|failed [--note]`.** The claim must exist and have
no outcome, and its `claimed_by` must equal `--by`. Otherwise the call is
refused. The outcome is `done` or `failed`, followed by `: <note>` when a note
is given. `finished_at` is set. If the id is a queued row, its state becomes
`done` or `failed`, with `updated_at`. The away-log summary is the outcome.

**`alive(pid)`.**
- `os.kill(pid, 0)` returning means alive.
- `ProcessLookupError` means gone.
- `PermissionError` means alive.

Tests replace `alive` when they call `main` in-process. In a subprocess they use
a pid they know is gone: a child they started and waited for.

**Two claimers at once.** `BEGIN IMMEDIATE` takes the write lock before the
read. With `timeout=10`, the second claimer waits for the first to commit, then
reads its claim and is refused. No ordering of the two can give two winners.
The test starts several `python3 -I` processes on the same pending row, and
asserts that exactly one exits 0.

## US3 design

**Four sections in `operator/session-brief.py`.** Each is a function
`name(db_path=None, now=None) -> str`. `db_path` defaults to spec 280's
`WAKE_DB`, the same file. `now` defaults to the current UTC time. Each opens the
database with `sqlite3.connect(f"file:{path}?mode=ro", uri=True)`, never
creating or changing it. `main` replaces `section("Open asks (packet)", packet_asks)`
with these four, in this order, in the same place: after `Bounds` and before
`Peer drops`.

- **`asks_section`**, titled `Open asks`. It shows `open` asks, oldest
  `asked_at` first. The first line is `<N> open, <M> shown, oldest first.` Each
  line is `- <ask_id> (<age> old): <question>`, cut to 120 characters. The body
  is at most 1500 characters. Twelve full lines and their newlines take 1,452,
  which leaves 48 for the count line; `14 open, 12 shown, oldest first.` is 33.
  Keep the count line at most 48 characters, or US3-S2's "at least 12" fails.
  The trade: with the packet's ids, a question gets 80 to 87 characters,
  against 140 in today's packet section.
- **`grants_section`**, titled `Grants`. First come the grants that were
  superseded or revoked in the 24 hours before `now`, newest first:
  `- CHANGED <id> superseded by <new> (<age> ago)` or `- CHANGED <id> revoked (<age> ago)`.
  Then a line `<N> active, <M> shown, newest first.`, then one line for each
  `active` grant, newest `granted_at` first: `- <grant_id>: <action>: <scope>`,
  cut to 140 characters. When the action equals the id, as for every imported
  grant, the line is `- <grant_id>: <scope>`. The body is at most 800 characters.
- **`queue_section`**, titled `Queued actions`. It shows `pending` and `claimed`
  rows, earliest `expires_at` first. The first line is
  `<N> pending or claimed, <M> shown, soonest expiry first.` Each row shown has
  one line, labels first and condition last:
  `- <queue_id> <state>[ PAST EXPIRY][ held by <claimed_by> until <central(lease_until)>] (grant <grant_id>) expires <central(expires_at)> when <when_json>`.
  ` PAST EXPIRY` appears when `expires_at` is before `now`, and the holder part
  when the row is claimed. Everything before ` when ` is the labels. `when_json`
  gets `170 - len(labels) - 6` characters. When fewer than 20 fit, ` when …` is
  left out, because a scrap of JSON tells a reader nothing. A line whose labels
  alone pass 170 is cut at 170. Every label fits when the queue id, the holder
  and the grant id together come to 76 characters or fewer. US3-S4's long case
  comes to 57. A 27-character queue id and grant id with a 29-character holder
  would not fit.
  The design's own example row (an 87-character `when`, grant
  `queue_271_and_274_overnight`) ran to 242 characters with the labels last,
  and a cut at 170 removed all of them. The body is at most 700 characters. With no rows, the body
  is `none pending`.
- **`work_section`**, titled `Work in progress`. It shows `open` work, newest
  `touched_at` first. The first line is `<N> open, <M> shown, latest first.` Each
  line is `- <work_id> (<age> ago, <touched_by>): <what>; next: <next_step> @ <location>`,
  cut to 200 characters. The next step comes before the location, because the
  imported row's location is the packet's 61-character path. The body is at most 800 characters.

**Ages.** `ago(seconds)` returns `<n> min` under an hour, `<n> h` under 48 hours,
and `<n> d` beyond that, with `n` rounded down.

**Limits and counts.** Each section builds its lines, then drops lines from the
end until the body fits its limit. The count line is rebuilt so that `M` is the
number of lines actually shown. The four limits add up to 3,800 characters,
against the 1,966 the packet section used. With every section full, the brief
comes to about 11,150 characters: 8,530 measured, less 1,969, plus 3,800, about
64 of section titles, and spec 280's 700 and its title. That is under spec
280's `MAX_CHARS` of 12,000, which this spec does not change, by about 850. The
other sections vary by hundreds of characters a day. When the brief does pass
the cap, the cut takes the end first, which is the away-log.

**Before the import.** When the file is missing, or has no `asks` table,
`asks_section` returns `Rows not imported yet; showing the packet.` and, on the
next line, what `packet_asks()` returns. The other three each return
`no rows yet`. Nothing is created.

**The README.** US3 adds `rows.py` to the file list at the top, and adds
`operator.db` to "What stays outside git". It adds a `## Rows` section, which
names the five tables and the verbs, and shows how to run the landed copy from
the operator checkout:

```bash
python3 -I -c "$(git show origin/ergane-buildout:operator/rows.py)" ask --id … --question … --by …
```

The section contains these four sentences, word for word, so that a test can
find them:
- `` `rows.py` is the only writer of the asks, grants, queue, work and claims rows in `operator.db`. ``
- `Importing the packet is an Operator step, run once on Bryan's word.`
- `Once the rows exist, the brief no longer reads the packet's asks.`
- `` The seat check still reads the packet's `ownership` until phase 2 removes it. ``

## Named traps

1. **Two schema versions, one file.** Spec 280's `schema_version` table belongs
   to the wake. Rows use `rows_schema_version`. Never write the wake's tables or
   its version row, and never change `SCHEMA` or `SCHEMA_VERSION` in
   `operator/wake.py`.
2. **One file, two writers, one journal.** The wake writes `operator.db` every
   two minutes. Connect with `timeout=10`, so that a write waits out the wake's
   transaction instead of failing. `CREATE TABLE IF NOT EXISTS` takes the write
   lock even when every table exists, so every `rows.py` run contends with the
   wake for a few milliseconds. The brief never calls `open_rows`. Keep the default rollback journal. WAL would
   leave `-wal` and `-shm` files beside the database, which spec 280's tests
   forbid.
3. **The landed copy runs as `-c`.** It has no `__file__`. Under `-I` the
   script's directory is not on `sys.path` either, so a sibling import would
   fail. That is why this is one script. Take every default from `OPS`.
4. **Commit, then append.** The row is the truth, and the away-log line is its
   history. If the append fails after the commit, exit 5 and say so. Never roll
   back a committed row for it.
5. **The away-log is append-only.** Open it with `O_APPEND` and write each line
   with one call. Never read it, truncate it, or rewrite it whole: it holds more
   than 2,000 lines of history. US1-S6 runs two writers at once to prove it.
6. **Never touch the real ops directory in a test.** `~/ergane-ops` holds the
   live packet and away-log. Every test passes `--db` and `--away-log` under
   `tmp_path`, and sets `ERGANE_OPS_DIR` to a temporary directory for every
   subprocess.
7. **The import never changes the packet.** Retiring it is Bryan's call, in
   phase 3. The seat check still reads its `ownership` section.
8. **Store the condition; never evaluate it.** Evaluating `when` and `requires`
   means reading the floor and deciding to act, which is phase 2.
9. **The brief's size.** On 2026-12-06 the brief was 8,513 characters, and the
   packet's asks section 1,966 of them. The four sections' limits add up to
   3,800. Do not raise `MAX_CHARS`: spec 280's US3 test asserts it is 12000.
10. **The brief runs as the landed copy.** The hook runs it with `-c`, so the
    sections take their path from `WAKE_DB`, never from `__file__`.
    `tests/test_operator_bounds.py` runs it that way, and must pass unedited.
11. **Later verbs must not break earlier tests.** US2 adds verbs to the same
    command line, and US1's tests must pass unedited. Do not assert the list of
    subcommands, or the help text. Assert row counts before and after a write,
    never that a table is empty.
12. **The hosted timing coverage floor.** This spec adds three test modules,
    after spec 280's three. Until 277 US1 lands,
    `tests/test_251_balanced_shards.py` fails when hosted timings cover fewer
    than 95% of modules. The Operator checks the margin before dispatch. If
    test_251 fails on coverage at your handoff, do not edit it or the hints
    file. Ask.
13. **Temporary directory names.** `_ergane_residue` flags any directory under
    the temp root whose name contains `ergane` and holds `specs/`. Never create
    a `specs/` directory in a test.
14. **A pid is checked only on its own host.** A pid recorded on another host
    cannot be checked from this one, so its lapsed lease is never reclaimed.
15. **The judge sees only the diff.** Paste the failing control and the passing
    runs into `specs/281-the-operator-keeps-its-state-in-rows/artifacts/usN-evidence.md`.
16. **Spec 280 is at your base.** `operator/wake.py`, `WAKE_DB` and
    `wake_daemon` must already exist. If they do not, stop and ask. Never
    recreate them.
17. **Spec 280's brief test is not yours to edit.** US3 removes the
    `Open asks (packet)` section from `main`. If spec 280's US3 test module
    asserts that section, or the whole section list, and fails, do not edit it.
    Stop and ask. The Operator rechecks that module when 280 lands, before this
    spec is flipped to ready.

## Refinement Record

```yaml
version: 1
reviewed_revision: d780d5c29e57860c76e07305cf960710dfb5c09b
stories:
  US1:
    tests:
    - path: tests/test_281_us1_asks_grants_and_work_are_rows.py
      status: new
      disposition: add
      assertion: An ask is recorded open with ROWS_SCHEMA at version 1 beside the wake's unchanged tables; a grant with --ask closes the ask as granted in one transaction; a second active grant with the same action is refused until it names the first with --supersedes, which marks the first superseded; grants close to spent or revoked, and closing or answering a row that is not open or active, or naming a missing id, is refused with nothing written; work upserts one open row and a closed id is refused; each write appends exactly one line in the stated form with earlier bytes unchanged, a refusal appends none, and two concurrent writers leave whole lines; import-packet maps approved, approval_required, pending_decision and next_transition in one transaction, leaves the packet unchanged, and is refused whole on a second run or an invalid entry; ids are checked; the script runs as a file and as -c source and imports only standard-library modules.
      decision: spec.md FR-001 to FR-006; docs/decisions.md D-094
    - path: tests/test_operator_bounds.py
      status: existing
      disposition: preserve
      assertion: The bounds parse with every section, and the brief injects nothing outside the operator checkout, including as the landed copy run with -c.
      decision: spec.md FR-006
    preserved_behavior:
    - operator/session-brief.py, operator/wake.py, operator/bounds.yaml and the packet are unchanged.
    - Spec 280's schema_version, wakes and events tables, and its rows, are unchanged by any rows.py write.
    - Spec 280's test modules pass unedited.
    checks:
      development:
      - uv run pytest -q tests/test_281_us1_asks_grants_and_work_are_rows.py tests/test_operator_bounds.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; the packet import runs once, on Bryan''s word, after the landing.'
    writes:
    - operator/rows.py
    - tests/test_281_us1_asks_grants_and_work_are_rows.py
    - specs/281-the-operator-keeps-its-state-in-rows/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
  US2:
    tests:
    - path: tests/test_281_us2_a_queued_action_is_claimed_once.py
      status: new
      disposition: add
      assertion: queue stores a pending row with canonical JSON for an active grant, and refuses a grant that is not active, malformed JSON, a bad time or a past expiry; claim writes the claim and moves the row to claimed in one transaction; of several concurrent claimers exactly one exits 0; a live lease, a lapsed lease whose pid is alive or on another host, an expired row, a row whose grant is not active, and a row that is not pending are refused; a lapsed lease with no pid or a gone pid is reclaimed and logged as such; finish by the holder records done or failed with its note and moves the row, and finish by anyone else or twice is refused; a wake event can be claimed without touching any queued row, and an unknown id is refused; every committed claim, reclaim or finish appends one away-log line.
      decision: spec.md FR-007 to FR-009; docs/decisions.md D-094
    preserved_behavior:
    - US1's verbs, exit statuses and away-log line form are unchanged, and US1's test module, tests/test_281_us1_asks_grants_and_work_are_rows.py, passes unedited once US1 has landed.
    - No verb evaluates a queued row's condition or runs its argv.
    checks:
      development:
      - uv run pytest -q tests/test_281_us2_a_queued_action_is_claimed_once.py tests/test_281_us1_asks_grants_and_work_are_rows.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; queued rows are recorded by hand until phase 2''s turns claim and run them.'
    writes:
    - operator/rows.py
    - tests/test_281_us2_a_queued_action_is_claimed_once.py
    - specs/281-the-operator-keeps-its-state-in-rows/artifacts/us2-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
  US3:
    tests:
    - path: tests/test_281_us3_the_brief_reads_rows.py
      status: new
      disposition: add
      assertion: main lists the Open asks, Grants, Queued actions and Work in progress sections in that order after Bounds and before Peer drops, and no longer lists the packet's asks section; each section shows its rows in the stated order and line form, with a count line whose shown number equals the lines kept, within its body limit; grants changed in the last 24 hours lead the grants section; claimed and expired queued rows are labelled; with no database or no asks table the asks section falls back to the packet and the others say no rows yet, creating nothing; every section opens the database read-only; the README carries the four stated sentences.
      decision: spec.md FR-010 and FR-011; docs/decisions.md D-094
    - path: tests/test_operator_bounds.py
      status: existing
      disposition: preserve
      assertion: The bounds parse with every section, and the brief, including its landed copy run with -c, injects nothing outside the operator checkout.
      decision: spec.md FR-010
    preserved_behavior:
    - Every other brief section, the seat check, the wake section and MAX_CHARS are unchanged, and spec 280's US3 test module passes unedited.
    - packet_asks is kept and used only as the fallback before the import.
    checks:
      development:
      - uv run pytest -q tests/test_281_us3_the_brief_reads_rows.py tests/test_operator_bounds.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; the brief shows rows only after the import, and the hook runs the landed copy after the next fetch.'
    writes:
    - operator/session-brief.py
    - operator/README.md
    - tests/test_281_us3_the_brief_reads_rows.py
    - specs/281-the-operator-keeps-its-state-in-rows/artifacts/us3-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: operator/session-brief.py
      other_spec: 280-the-floor-is-watched-with-no-session-open
      other_story: US3
      disposition: merge_order
      reason: 280 US3 adds the wake section, WAKE_DB and MAX_CHARS 12000; this story builds on them after 280 lands.
    - path: operator/README.md
      other_spec: 280-the-floor-is-watched-with-no-session-open
      other_story: US3
      disposition: merge_order
      reason: 280 US3 adds the wake section to the README; this story adds the rows section after 280 lands.
    open_questions: []
```
