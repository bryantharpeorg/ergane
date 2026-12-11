---
state: landed
depends_on_landed: [284-the-launcher-test-checks-the-bit-git-records]
---

# Operator state stays current between sessions

## Why this spec exists

The stateless operator design, `operator/STATELESS-DESIGN.md`, set out to
stop the brief hiding rows, and to lose nothing when a session stops. Specs
280 to 282 built its phases 0 to 2. Both problems are still there, and the
alarm the design counts on is not running.

- **The brief still hides rows.** The design's section "4. State as rows;
  claims only where the floor has no guard" says that moving asks into rows
  "removes the 16 KiB ceiling and the 'N of M asks shown' truncation". But its
  "Failure modes" table still keeps a visible count of the asks shown, "N asks,
  M shown". Spec 281
  built that second reading. In `operator/session-brief.py`, `asks_section`
  hands its lines to `rows_body`, which drops the last ones until the section
  fits, under a count of `N open, M shown`. Then `main` cuts the whole brief at
  `MAX_CHARS`. So every ask is a row, but the brief still leaves some out.
- **A session's decisions can still be lost.** The design's goal, under "The
  goal", is that "nothing is lost when it stops". Its only way to get there is
  a session writing its own rows as it works. It names no backstop at `Stop` or
  `SessionEnd`, so nothing records a session when it stops or ends, and a
  decision the session did not write down is lost with it.
- **The design's alarm for a brief near its limit is not live.** Its "Failure
  modes" table has the wake daemon flag a brief within 5% of `MAX_CHARS`. The
  wake is not installed on this host: `operator.db` holds rows but no wake
  tables, so the brief's Wake section reports `unavailable: OperationalError:
  no such table: wakes`. `operator/wake.py` has no such check either.

## Scope and authority

On 2026-12-09 Bryan set these requirements, in his words. D-097 records them,
and his seven answers below, as decided.

- "I don't want handoff files. The new Ergane design replaces the operator with
  database state, and that's the path I want."
- "I want to be sure that any time a session is ending or going idle, it also
  writes its current state into Ergane's database, so nothing is lost between
  sessions. ... for example writing each decision, answer and grant to the rows
  as it happens, with SessionEnd and Stop hooks as a backstop."
- "The brief caps at 12 asks and 3 work rows, so 5 asks and a work item are
  hidden today. I don't want any information to not show up. I also want it to
  show only current, active information, and the brief must not keep growing
  over time: things pop off when they're finished. ... no hidden cap, a short
  line per open item, finished asks, spent grants and closed work dropping out
  on their own, and stale items flagged for me to close or keep."
- "The brief measures its own size as it's built. If it passes a configurable
  percent of the total available context window, it prints a loud warning at the
  top. The warning shows which sections or kinds of items take the most context,
  with sizes, and lists stale items that could be closed. Nothing is hidden or
  dropped because of the warning."
- "Like /context shows how a context window is filled, I want a command or skill
  I can run on demand that prints everything in the Ergane session brief ... It
  should show every section and item, with each section's size, and work with
  any provider, not only Claude Code."

The ask Bryan granted that day, `operator_state_spec`, and the grant
`draft_operator_state_spec` approved drafting this spec. They name rows schema 2
with a sessions table and a reconcile verb, a brief with no hidden rows, "stale
and done-by-live-check flags", a Stop and SessionEnd hook script, and, after
landing, the hook settings change, "Bryan's bounds.yaml edit and a CLAUDE.md
line for record-as-it-happens".

**Decided by Bryan on 2026-12-09.** The draft put seven choices to Bryan, each
with its default and the reason for it; `plan.md` keeps them under "Bryan's
answers (2026-12-09)". He answered all seven that day:

1. a prompt's text is not stored, only its session, time and Claude Code's
   `prompt_id` (the draft's default), and the alternative, a switch that
   stores it, is not built;
2. a reconciled prompt is kept 30 days (the default);
3. the done check makes live reads (the default);
4. only the estimated tokens passing the percent of the window fire the size
   warning (the default);
5. only an explicit `reconcile` reconciles a session (the default);
6. the brief may write its two derived files, `brief.md` and `brief-rows.md`, as
   a last resort, on Bryan's condition that each is an ephemeral file in a
   temporary folder, which the session reads and he never has to use (FR-022);
7. every prompt is recorded through a `UserPromptSubmit` hook (the default).

Every requirement below that depends on one of these cites it as "decision N".

**What the spec builds.** Seven stories:

1. **Rows keep their real time, their session, a review date and a done
   condition** (US1). `operator/rows.py` moves to rows schema 2 and migrates a
   schema-1 `operator.db` in place, adding tables and altering none.
2. **Each prompt submission is recorded, and a session is reminded once to
   reconcile before it stops** (US2), through `operator/session-hook.py` on
   `UserPromptSubmit`, `Stop` and `SessionEnd`, which writes only through
   `rows.py`.
3. **Every open row has one line, and nothing finished shows** (US3).
4. **The brief fits Claude Code's hook limit in parts, and warns about its
   size** (US4).
5. **Stale and done items come first** (US5).
6. **Sessions that ended with prompts not reconciled are listed for the next
   session** (US6).
7. **The whole brief prints on demand, with every section's size** (US7), from
   any provider with a shell.

**What stays with the Operator, on Bryan's word, after landing.**
- Bryan's `operator/bounds.yaml` edit, so that `how_to_ask` and `keep_records`
  name `rows.py`, `reconcile` and `keep` instead of the packet. It comes before
  the `Stop` hook is wired, so the bounds and the Stop reminder never disagree.
- Wiring `UserPromptSubmit` (decision 7), `Stop`, `SessionEnd` and the
  brief's three `SessionStart` parts into the operator checkout's
  `.claude/settings.local.json`.
- A `CLAUDE.md` line for recording each decision, answer and grant as it
  happens, keeping current or closing the work rows the session records or
  touches, and reconciling through the last operator prompt before a turn ends.
- Retiring or rewriting the installed `ergane-operator-handoff` skill, whose
  checkpoint mode still refreshes the operator packet.
- Installing the inspection skill under `~/.agents/skills` and `~/.claude/skills`.

No story edits a settings file, a hook, `operator/bounds.yaml`, `CLAUDE.md` or
an installed skill, and no story installs anything.

## What happens today

Measured on tharpebox on 2026-12-09 at `6dd8847f`:

- **The brief hides rows.** Built read-only, it was 9,300 characters. Its
  `Open asks` section showed 12 of 16 open asks, and `Work in progress` 3 of 4.
  `rows_body` (`operator/session-brief.py`) drops a section's last lines to fit
  its own limit, and `main` cuts the whole brief at `MAX_CHARS`, 12,000.
- **12,000 is already past Claude Code's limit.** Claude Code limits each
  hook's `additionalContext` string to 10,000 characters, measured string by
  string even when several hooks run for one event. A longer string is saved to
  a file and replaced by its path and a 2,000-character preview, and Claude is
  not asked to read the file.
- **Finished grants linger, and history crowds the state.** A superseded or
  revoked grant leads `Grants` for 24 hours. The away-log's last six lines took
  1,464 characters, and the bounds 2,635.
- **The live `operator.db` is rows schema 1.** It held 24 asks (16 open), 9
  grants (4 active) and 5 work rows (4 open), no queued rows, claims or wake
  tables. Every imported ask's `asked_at` is 14:32 UTC that day, the import's
  time, because `rows.py` stamps every row with the write time.
- **Nothing remembers a decision a session did not write down.** A decision
  reaches `operator.db` only if the model runs `rows.py`. A session that ends
  first loses it, and nothing tells the next one.
- **The bounds still name the packet.** `operator/bounds.yaml`'s `how_to_ask`
  and `keep_records` say to record asks in the packet, which has been frozen
  since its import.
- **The brief exists only for Claude Code.** A Codex session gets none, and
  nothing prints the whole brief with its sizes.

## User Scenarios & Testing

### User Story 1 - Rows keep their real time, their session and a review date (Priority: P1)

As the Operator, I want each ask, grant and work row to carry the time it really
happened, the session that recorded it, an optional condition that says when it
is done, and an optional date until which it is kept, in a database migrated in
place from schema 1 with no row lost.

**Independent Test**: Build a schema-1 database from the schema-1 DDL with rows
in every table, and run `operator/rows.py` against it and against fresh
databases, in-process and as `python3 -I -c` source. Assert the tables, rows,
away-log lines and exit statuses.

**Acceptance Scenarios**:

1. **Given** a database built with the schema-1 DDL, holding open and closed rows in `asks`, `grants`, `queue`, `work` and `claims` beside the wake's tables, **When** `rows.py ask` writes to it, **Then** `rows_schema_version` is 2, `row_lifecycle`, `sessions` and `prompts` exist, every schema-1 table's `CREATE` statement and every earlier row other than the version row is unchanged, the wake's tables are unchanged, and the new ask and its lifecycle row are the only rows added.
2. **Given** the same schema-1 database, **When** a write is refused, **Then** it exits 1 and the database's dump is unchanged, still schema 1. **And** **Given** a database that records rows version 3, any write exits 3 and leaves its dump unchanged.
3. **Given** `ask`, `grant` or a new `work` row with `--at 2026-12-01T09:00:00Z`, earlier than now, **When** it runs, **Then** the row's own time (`asked_at`, `granted_at`, or `touched_at`) and its lifecycle `created_at` are that time. **And** **Given** an update of an open work row with an `--at`, **Then** only `touched_at` takes it, `created_at` is unchanged, and an `--at` earlier than the stored `touched_at` exits 1. **And** an `--at` after now exits 1, and one not in the form `YYYY-MM-DDTHH:MM:SSZ` exits 2, each writing nothing.
4. **Given** any verb with `--session 0f6c2a1e-1111-4a2b-9c3d-123456789abc`, or `ask`, `grant` or `work` with `--at`, **When** it writes, **Then** an ask, grant or work row's lifecycle `session_id` is that id, and the away-log line ends ` (at <time>)` and ` [session <id>]`, whole, even for a 632-character question, because the summary is cut to leave room for them within 400 characters. **And** a session id that does not match `SESSION_PATTERN` exits 2.
5. **Given** `grant` or `work` with `--done-when` holding `{"epic":"epic-284-x","status":"COMPLETED"}`, `{"pr":994,"state":"MERGED"}` or `{"spec":"284-the-launcher-test-checks-the-bit-git-records","state":"landed"}`, **When** it runs, **Then** the lifecycle `done_when` is that object as canonical JSON. **And** any other form, including the ten that `tests/test_282_us4_a_queued_action_runs_once.py` calls unknown, the node form, `{"pr":true,"state":"MERGED"}` and `{"landing_tip_moved":true}`, exits 2 and writes nothing. **And** a later `work` update without `--done-when` or `--session` keeps the stored ones.
6. **Given** an open ask, an active grant or an open work row, **When** `rows.py keep --kind ask --id <id> --until <a time after now> --note "waiting on 278" --by Bryan` runs, **Then** its lifecycle `review_after` is that time and `review_note` the note, and one away-log line says `rows keep <id>: ask until <time>: waiting on 278`. **And** a closed or unknown row, an `--until` not after now, or an empty note exits 1 or 2 and writes nothing. **And** an ask and a grant that share one id are kept separately by `--kind`.
7. **Given** a schema-1 row with no lifecycle row, **When** it is kept or its work is updated, **Then** a lifecycle row is written whose `created_at` is the row's own schema-1 time.
8. **Given** `operator/rows.py`, **When** it is run as a file and as `python3 -I -c` source, **Then** both migrate a schema-1 copy the same way, and its imports are all in `sys.stdlib_module_names`. **And** **Given** `ERGANE_TURN_DIR`, `keep` with `--db`, `--away-log`, `--db=`, `--away-log=` or an abbreviation of either exits 2 and writes nothing, as every older verb does.

### User Story 2 - Each prompt submission is recorded, and a session is reminded once to reconcile (Priority: P1)

As the Operator, I want every `UserPromptSubmit` in an operator session recorded
in `operator.db`, a stop blocked once while any of the session's prompts is not
reconciled, the session's liveness and end recorded, and nothing recorded as
authority that Bryan did not say, so that a decision made in a session that ends
first is not lost without trace. Recording every `UserPromptSubmit` is
decision 7; Bryan chose it over running only the `Stop` and `SessionEnd` hooks
he named.

**Independent Test**: Run `operator/session-hook.py` with hook JSON on stdin,
`--rows-file operator/rows.py` and an explicit environment, against temporary
ops folders, in-process and as `python3 -I -c` source. Assert the rows, stdout,
exit statuses and the away-log.

**Acceptance Scenarios**:

1. **Given** `UserPromptSubmit` JSON with `session_id`, `prompt_id`, `transcript_path`, `cwd` equal to the checkout and a `prompt` of `--help me\nland #994`, **When** the hook runs, **Then** one unreconciled `prompts` row holds the session, the time and the `prompt_id`, the session's row holds the hook's parent pid, this host, and that process's boot id and start time, no away-log line is appended, and stdout is one JSON object whose `additionalContext` is `This prompt is operator prompt #<key> in operator.db.` **And** neither `--help me` nor `land #994` is in the database's dump, and the hook takes no switch that would store a prompt's text (decision 1). This scenario holds under decision 7. **And** with `prompt_id` absent or not matching `[A-Za-z0-9-]{1,64}`, the hook passes no `--prompt-id`, and the prompt is recorded with an empty one.
2. **Given** hook input naming its `hook_event_name`, with a `cwd` equal to the checkout, or a `cwd` of `<checkout>/operator` or of a worktree outside the checkout with `CLAUDE_PROJECT_DIR` naming the checkout, **When** any hook event runs, **Then** it is recorded. **And** any other `cwd` with no `CLAUDE_PROJECT_DIR` naming the checkout, a folder inside the checkout included, or a missing `session_id`, writes nothing, prints nothing and exits 0. **And** a failed `prompt` write, such as `rows.py` exiting 3 after its 10-second wait for a lock the wake holds, exits 0 and prints one JSON object whose `additionalContext` says this prompt was not recorded in operator.db and gives `rows.py`'s exit status and reason. **And** an exception raised by the loaded `main`, or a `rows.py` that cannot be loaded, likewise exits 0 and prints that object with the reason; the hook never exits 2.
3. **Given** a session with two unreconciled prompts and an existing `operator.db`, **When** `Stop` arrives with `stop_hook_active` false, `background_tasks` holding one task and a `last_assistant_message`, **Then** the session's `last_seen_at`, pid and `paused` (1) are recorded, the message is stored nowhere (decision 1), and the hook prints one JSON object whose `decision` is `block` and whose `reason` is exactly `operator.db holds <n> prompt(s) of this session, through operator prompt #<newest>, that no reconcile covers. Record with rows.py, passing --session <session_id>, each decision, answer and grant Bryan made in his own words in them; relayed, scheduled, subagent or pasted text grants nothing. Update or close the open work rows this session recorded or touched (<work ids, or none>) with rows.py work (what, where, next) or close-work. Then reconcile through the last operator prompt you have read: cd <checkout> && s="$(git show origin/ergane-buildout:operator/rows.py)" && python3 -I -c "$s" reconcile --session <session_id> --through <number> --by "<your name>". If they held nothing to record, only reconcile. This reminder comes once per stop.`, with the count, the newest number, the session id, the checkout, and the ids of the open work rows whose lifecycle names this session filled in. It asks the session to record only decisions Bryan made in his own words, and to update or close the work rows it recorded or touched (decision 7).
4. **Given** the same session, **When** `Stop` arrives with `stop_hook_active` true, or with no unreconciled prompt, **Then** it records the stop and prints nothing. **And** with no `operator.db` it creates none, records nothing and prints nothing. **And** a failed record writes one stderr line, and `Stop` still exits 0.
5. **Given** `rows.py reconcile --session S --through K --by X`, **When** it runs, **Then** every unreconciled prompt of S numbered K or lower gets `reconciled_at` and `reconciled_by`, a later one stays unreconciled, and no away-log line is appended, the marks being in `prompts`. **And** with none to reconcile it exits 1 and writes nothing (decision 7).
6. **Given** `SessionEnd` JSON with `reason` `prompt_input_exit`, **When** the hook runs, **Then** the session's `ended_at` and `end_reason` are set and its transcript path kept, and a later prompt in that session clears `ended_at`.
7. **Given** `operator/session-hook.py`, **When** its source is read, **Then** it imports only the standard library, never uses `__file__`, writes only by calling the loaded `rows.py`'s `main`, and without `--rows-file` loads `rows.py` with `git show origin/ergane-buildout:operator/rows.py` in the checkout. **And** **Given** `ERGANE_TURN_DIR`, each of `prompt`, `seen`, `session-end` and `reconcile` with `--db`, `--away-log` or an abbreviation of either exits 2 and writes nothing.
8. **Given** `operator/README.md` and `operator/rows.py`'s docstring, **When** they are read, **Then** the README lists `session-hook.py`, shows the three hook entries with a 20-second timeout, says wiring them is an Operator step after landing, and says what a prompt record holds and that it never holds the prompt's text. **And** neither says that every write appends an away-log line.
9. **Given** a prompt reconciled 31 days ago, one reconciled 29 days ago, an unreconciled prompt submitted 90 days ago, a session last seen 31 days ago with no prompt left, and the 90-day prompt's session, last seen as long ago, **When** `rows.py prompt` records a new prompt, **Then** the prompt reconciled 31 days ago and the empty session are deleted in the same transaction, and every other prompt and session stays (decision 2). **And** no other verb deletes a prompt or a session (decision 7).

### User Story 3 - Every open row has one line, and nothing finished shows (Priority: P1)

As the Operator, I want every open ask, active grant, pending or claimed queued
action and open work row on one short line, nothing finished, no section read
from the frozen packet or the away-log, and every live summary stating its full
count and the command that lists everything.

**Independent Test**: Build each section from temporary databases and stubbed
live sources. Build the brief through `main()` with rows stamped from the real
clock.

**Acceptance Scenarios**:

1. **Given** 40 open asks with 200-character questions, 2 answered asks, 9 active grants, a superseded, a revoked and a spent grant, and 8 open work rows, **When** each section is built, **Then** it has one line per open or active row, in today's order and line form, under a count line of `40 open, oldest first.`, `9 active, newest first.` or `8 open, latest first.`, and no finished row. **And** each grant line is `- <grant_id> (<age> old): <action>: <scope>`, without `<action>: ` when it equals the id, cut to 140 characters.
2. **Given** no `operator.db`, or one with no `asks` table, **When** the brief is built, **Then** each row section says `no rows yet`, no packet is read, and no file is created or changed.
3. **Given** stubbed live sources, **When** the Floor, Open PRs, Findings, Specs and Peer drops sections are built, **Then** each states its full count, `1000+` or `200+` when the listing reached its limit, and the command that lists everything: for workflows `eval "$(scripts/ergane-env.sh)" && ~/.temporalio/bin/temporal workflow list --namespace factory --query "ExecutionStatus='Running'"`, for pull requests `gh pr list --state open --limit 1000`, for findings `eval "$(scripts/ergane-env.sh)" && uv run ergane findings list`, for specs `eval "$(scripts/ergane-env.sh)" && uv run ergane spec list specs`, and for peer drops `ls -lt <peer drops folder>`.
4. **Given** a `SessionStart` input whose `cwd` is the checkout, or one that names `hook_event_name` with a `cwd` of `<checkout>/operator` or of a worktree outside the checkout while `CLAUDE_PROJECT_DIR` names the checkout, **When** the brief runs, **Then** it injects the brief. **And** any other `cwd` with no hook event named, a folder inside the checkout included, injects nothing, as before.
5. **Given** `operator/session-brief.py`, **When** its source is read, **Then** it defines no `packet_asks`, `away_log`, `PACKET` or `AWAY_LOG`, `main` lists no away-log section, and every section still opens `operator.db` read-only, `queue_section` through exactly one connection.

### User Story 4 - The brief fits the hook in parts, and warns about its size (Priority: P1)

As the Operator, I want the whole brief injected through up to three
`SessionStart` strings, each under Claude Code's limit, Bryan's bounds always
among them, a file used only as the last resort, and a loud warning at the top
when the brief passes the configured share of the context window.

**Independent Test**: Build the brief whole and by part, with few rows and with
hundreds, every live source stubbed and the clock fixed. Assert the injected
strings, the file, the notice and the warning.

**Acceptance Scenarios**:

1. **Given** `--part head`, `--part rows` and `--part summaries`, **When** each runs, **Then** each prints one string of at most `INJECT_LIMIT_CHARS` (9,500), counting the title, the intro, every notice and every line under the title, with only the warning inside its reserved 800. Head holds the title, the warning, the notices, Operators, Floor, Wake and Bounds; rows holds the row sections; summaries holds Peer drops, Open PRs, Findings and Specs. Together they hold every section once. **And** the head string has, under its title, the line `This is part 1 of 3; part 2 (open rows) and part 3 (live summaries) arrive as separate strings, and a missing one means its hook failed.`, and no other run has it. **And** with no `--part` the brief is one string, in today's section order.
2. **Given** a part or a whole brief that fits, **When** it is built, **Then** it is printed at full length and no file is written.
3. **Given** a rows part longer than its limit, **When** it is built, **Then** every row line is shortened to 80 characters, then to its id, before any row leaves the string. Only when ids alone do not fit are the last rows listed in `brief-rows.md` in the brief folder (decision 6, FR-022), each shortened section ending `+ <k> more in <file>`. A plain notice under the title states what was shortened and what is in the file, and ends with the fact that what is only in the file is not in this context until the file is read. **And** **Given** a whole brief longer than its limit, the same row tiers come first, then Specs, Findings, Open PRs and Peer drops move to `brief.md` in the brief folder in that order, and only then do rows leave the string (decision 6). **And** when no file is written, in a turn, with no usable brief folder or after a failed write, a moved section's body says it is not in this string and that `--sizes` prints it, and the notice counts the moved sections. Operators, Floor, Wake and Bounds are never moved.
4. **Given** 1,500 open asks, **When** the rows part is built, **Then** it is at most 9,500 characters, and the file is `$XDG_RUNTIME_DIR/ergane-brief/brief-rows.md`, in a folder of mode 0700; the file is mode 0600, written atomically, holds every row's full line, and has no line that names a session; a whole run's `brief.md` is likewise built with no session; and nothing under `$ERGANE_OPS_DIR` or the checkout is written (decision 6). **And** with `XDG_RUNTIME_DIR` unset, naming a folder open to group or others, or naming a private folder under `$ERGANE_OPS_DIR`, the folder is `/tmp/ergane-brief-<uid>`, made mode 0700; `TMPDIR` changes nothing. **And** **Given** both brief folders unusable, because each is a symlink, belongs to another user, is open to group or others, or lies under `$ERGANE_OPS_DIR` or the checkout, nothing in either changes, no file is written, and the notice says why for each folder, how many rows are not in this string, and the `--sizes` command that prints them, and each row section that lost lines ends `+ <k> more, not in this string; --sizes prints them.` **And** **Given** a usable folder in which the file cannot be written, the notice says the file could not be written and why, with the same counts and command, and no temporary file is left.
5. **Given** a full brief whose estimated tokens, `ceil(chars / 3.5)`, pass `ERGANE_BRIEF_WARN_PERCENT` (default 1) of `ERGANE_BRIEF_WINDOW_TOKENS` (default 500,000), **When** the head part or the whole brief is built, **Then** warning lines, the first starting `!! BRIEF SIZE WARNING:` and every one starting `!!`, at most `WARNING_LIMIT_CHARS` (800) characters in all, sit under the title and name the total, the five largest sections and each kind of row, with characters and estimated tokens (decision 4). **And** a brief over 9,500 characters but under the percent has no warning. **And** everything below the warning is identical to the same brief built with a window large enough that no warning fires.
6. **Given** an invalid knob, **When** the brief is built, **Then** a notice names it and its default is used, and it is not part of the full brief. **And** **Given** `ERGANE_TURN_DIR`, no file is written.
7. **Given** a live source that would run past the brief's 35-second deadline, **When** the brief is built, **Then** that section says `unavailable:` and names the deadline, including when the source started in time and the deadline cut its own timeout short, and every other section is printed.
8. **Given** a wake database with more deadline and needs-judgment events than the Wake section lists, **When** the section is built, **Then** its last line is `+ <k> more events; all: sqlite3 -readonly <path> "SELECT * FROM events ORDER BY rowid DESC"`, with `<path>` the path the section was given, the section is still at most 700 characters, and no event leaves it without being counted. **And** **Given** a STALE line, a last-wake line with a 200-character outcome, the `Last 24 h` line and a 300-character Turns line, with the database given as `wake.db` in the working folder, the section keeps all four, drops event lines only, and cuts the outcome so that it is still at most 700 characters. **And** with the same lines and a database path of about 210 characters, the outcome is cut to `…`, the Turns line is cut from its end, ending `…`, the count line is whole, and the section is still at most 700 characters.
9. **Given** a brief folder holding a `brief.md` last modified 25 hours before the brief's clock, a leftover `.brief.md.4242.tmp` 25 hours old, a leftover `.brief-rows.md.4243.tmp` 23 hours old, a `notes.txt`, a file named `brief.md` followed by a newline and a symlink named `.brief.md.4244.tmp`, each 25 hours old, the other brief folder holding a `brief-rows.md` 25 hours old, and a 25-hour-old `$ERGANE_OPS_DIR/operator/brief.md`, **When** a rows run writes `brief-rows.md` into the first folder under a clock more than 24 hours after the real time, **Then** the old `brief.md`, `.brief.md.4242.tmp` and the other folder's `brief-rows.md` are removed; `.brief-rows.md.4243.tmp`, `notes.txt`, the newline-named file, the symlink and `$ERGANE_OPS_DIR/operator/brief.md` are unchanged; and the `brief-rows.md` the run wrote is kept and is the only file it wrote (decision 6). **And** a head run, a rows run that writes no file and a run inside a turn remove the same files, write nothing, and create no folder. **And** `--sizes`, `--text` and a summaries run create, write and remove nothing.

### User Story 5 - Stale and done items come first (Priority: P2)

As the Operator, I want items past their age flagged stale and listed first, a
way to keep one quiet until a date on Bryan's word, and items whose done
condition a live check finds true listed first as done, so that I can close what
is finished.

**Independent Test**: Build the brief from temporary databases created with
US1's schema, with live sources stubbed and the clock fixed. Also build it from
a schema-1 database.

**Acceptance Scenarios**:

1. **Given** an ask open 8 days, a grant active 15 days and a work row untouched 4 days, **When** the brief is built with the default thresholds, **Then** each line reads `- <id> STALE — close or keep (...)`, comes before its section's other rows, and the size warning, when it fires, lists it among the stale items within its 800 characters. **And** with `ERGANE_BRIEF_STALE_ASK_DAYS=10` the ask is not stale. **And** a work row exactly 3 days old is not stale.
2. **Given** a stale ask kept until tomorrow, **When** the brief is built, **Then** its line reads `- <id> kept to <date> (...)` and it is not stale, and after that date it is stale again.
3. **Given** grants whose `done_when` names an epic whose execution `temporal workflow describe` reports completed and whose result, read with `temporal workflow result`, has `epic_state` `COMPLETED`, a pull request `gh pr view` reports merged, and a spec whose frontmatter on `origin/ergane-buildout` says `state: landed`, **When** the brief is built, **Then** each leads its section as `- <id> DONE — close it (...)`, before any stale row, and the database is unchanged (decision 3). **And** an epic whose execution completed but whose result has `epic_state` `KILLED` is not done. **And** each done read has a 5-second timeout, so a read that hangs costs at most 5 seconds and counts as not read. **And** a read that raises any error, the brief's deadline error included, counts as not read, and every row of the section is still printed. **And** once a build's done reads have taken 10 seconds in total, every condition left counts as not read. **And** a check that says otherwise, or cannot be read, leaves the row as it was, and the section says how many checks could not be read.
4. **Given** any done or stale item, **When** the brief is built, **Then** a line under the title gives the counts, says they are closed or kept on Bryan's word, and names the `rows.py` verbs. **And** **Given** `ERGANE_TURN_DIR`, the line gives the counts and names no verb. **And** the shortened and id tiers keep `DONE` and `STALE` beside the id.
5. **Given** a schema-1 database with no `row_lifecycle` table, **When** the brief is built, **Then** every row shows, staleness uses the schema-1 times, and nothing is kept or done.

### User Story 6 - Sessions that ended with prompts not reconciled are listed for the next session (Priority: P2)

As the Operator, I want every session that has prompts not reconciled listed with
its state, judged by its process rather than a clock where the process is known,
its transcript path and the command that reopens it, so that the next session
can recover what was lost, and nothing it reads there counts as authority. The
section exists because decision 7 records every prompt.

**Independent Test**: Build the brief from temporary databases created with
US1's schema, holding sessions and prompts, with `alive` replaced, live sources
stubbed and the clock fixed.

**Acceptance Scenarios**:

1. **Given** unreconciled prompts in this session, in a session that ended, in one whose recorded pid is gone on this host, in one whose pid is alive but belongs to a process with another start time or boot, in one whose pid and start time a session on this host seen later also holds, in one that is paused, and in one recorded on another host and last seen 2 hours ago, **When** the brief is built for this session, **Then** `## Unreconciled prompts` follows `## Work in progress` and gives each session one line with its state (`this session`, `ended (<reason>)`, `gone` for the dead pid, the reused pid and the process a later session took over, `paused`, or `last seen 2 h ago`), its count, its prompt numbers, its transcript path and `claude --resume <session_id>`. **And** no reconciled prompt is counted, and no line holds a prompt's text (decision 1). **And** **Given** a running session recorded with this session's own process, the process the brief's hook runs under, while this session has no row yet, as at the `SessionStart` after `/clear`, **When** the brief is built in hook mode, **Then** that session reads `gone` and counts as stopped.
2. **Given** a session that ended, is gone, or was last seen more than 60 minutes ago with no pid known, **When** the brief is built, **Then** a line under the title says those sessions stopped with prompts not reconciled, that their decisions may not be in the rows, and that only decisions Bryan made in his own words are recorded from them.
3. **Given** a hook `session_id`, **When** the brief is built, **Then** a line under the title names the session and says each decision, answer and grant Bryan makes is recorded with `rows.py --session <id>` as it happens, that the work rows this session records or touches are kept current with `rows.py work` (what, where, next) or closed, and that the session reconciles through the last operator prompt before it ends a turn. **And** every string still stays at most 9,500 characters with that line in it. **And** **Given** `ERGANE_TURN_DIR`, neither this line, the sessions line nor the section appears.
4. **Given** a schema-1 database, **When** the brief is built, **Then** the section says the prompts table does not exist yet.
5. **Given** any session other than this one whose transcript file no longer exists, or that was last seen more than 30 days ago, whatever its process check says, **When** the brief is built, **Then** its line reads `- <session_id> STALE — reconcile on Bryan's word (...)`, leads the section, and counts among the stale items in the line under the title and in the warning.

### User Story 7 - The whole brief prints on demand, with its sizes (Priority: P2)

As the Operator, I want one command, and a skill that runs it, that prints every
section and every item of the brief with each section's size, the totals and
what the hook would inject, from any provider with a shell.

**Independent Test**: Exec the brief's source in-process, as the landed copy
with no `__file__`, with `--sizes`, stubbed sources and a fixed clock. Read the
skill and the README.

**Acceptance Scenarios**:

1. **Given** a brief that the hook would shorten, **When** `--sizes` runs, **Then** it prints a table of every part's and section's characters, estimated tokens and items, the totals, the 10,000-character hook limit, the 9,500 injected limit, the window percent, and what each `SessionStart` string would shorten or list in a file, then the whole brief with every line at full length.
2. **Given** `--sizes`, **When** it runs from any folder, **Then** it exits 0, creates, writes and removes no file or folder, and the brief it prints equals the `brief.md` a whole hook run writes for the same rows and clock, whose title names no hook source (decision 6).
3. **Given** `operator/skills/ergane-brief/SKILL.md`, **When** it is read, **Then** its frontmatter names `ergane-brief`; it runs `cd "${ERGANE_OPERATOR_CHECKOUT:-/path/to/ergane}" && s="$(git show origin/ergane-buildout:operator/session-brief.py)" && python3 -I -c "$s" --checkout "$PWD" --sizes < /dev/null`, which fails rather than printing nothing when `git show` fails; this `ERGANE_OPERATOR_CHECKOUT` form is the one asserted, and the skill says to replace `/path/to/ergane` with the operator checkout when the variable is not set; it prints the size table, everything through the `| Total` row, unchanged, and when the output is longer than the tool shows, it gives Bryan that command to run himself; and it names no tool that only one provider has.
4. **Given** `operator/README.md`, **When** it is read, **Then** it documents the three `SessionStart` parts as an Operator step, each matching `startup|resume|clear|compact|fork`, says the warning sits at the top of the head string and that Claude Code does not document which string Claude reads first, the limits, the files with their two temporary folders, mode and 24-hour cleanup at each session start, and that the session reads them and Bryan never opens or manages them, the warning and its knobs, the token estimate, the stale knobs, `rows.py keep` on Bryan's word, `--sizes` and the skill's install. **And** it no longer says the asks fall back to the packet or that the brief never writes, and its file list still says `the operators, the floor`.

## Functional Requirements

- **FR-001**: `operator/rows.py` MUST record rows schema 2. Opening a schema-1 database MUST create `row_lifecycle`, `sessions` and `prompts` and set the version to 2 in the command's transaction, MUST NOT alter any schema-1 table or any row other than the version row, and MUST refuse any other version. A refused command MUST leave a schema-1 file unchanged.
- **FR-002**: `ask`, `grant` and a new `work` row MUST accept `--at`, a UTC time no later than now, as the row's own time and its lifecycle `created_at`. A `work` update MUST apply `--at` to `touched_at` only, and MUST refuse one earlier than the stored value.
- **FR-003**: Every verb MUST accept `--session`. `ask`, `grant` and `work` MUST store it in the row's lifecycle, and every verb that appends an away-log line MUST end it with it, keeping the line within 400 characters by cutting the summary. The four session verbs, `prompt`, `seen`, `session-end` and `reconcile`, append none (FR-006, FR-007), so none carries the ` [session <id>]` suffix.
- **FR-004**: Every verb this spec adds MUST refuse `--db` and `--away-log`, in any spelling or abbreviation, inside a turn, as the older verbs do. `keep` MUST set `review_after` and `review_note` on an open ask, an active grant or an open work row, named by `--kind` and `--id`, only for an `--until` after now and a nonempty note.
- **FR-005**: `grant` and `work` MUST accept `--done-when` only in the forms the done check reads (an epic completed, a pull request merged, a spec landed; decision 3), stored as canonical JSON. `rows.py` MUST NOT evaluate it.
- **FR-006**: `prompt` (decision 7), `seen` and `session-end` MUST record a session's prompt submissions, its activity, its process (pid, host, boot id and start time) and pause, and its end, and MUST append no away-log line. A prompt record MUST hold the session, the time and Claude Code's `prompt_id`, and these verbs MUST NOT store a prompt's text or a session's last message (decision 1). `prompt` MUST delete each prompt reconciled more than 30 days ago, and each session last seen more than 30 days ago that has no prompt left, and MUST NOT delete an unreconciled prompt; no other verb deletes a prompt or a session (decision 2).
- **FR-007**: `reconcile` MUST mark a session's unreconciled prompts up to `--through` as reconciled, refuse when there are none, and append no away-log line, its marks being in `prompts`. Writing any other row MUST NOT reconcile (decisions 5 and 7).
- **FR-008**: `operator/session-hook.py` MUST record each `UserPromptSubmit` (decision 7), record each `Stop` and block it once while the session has unreconciled prompts (decision 5), and record each `SessionEnd`. It MUST act for a session whose `cwd` is the operator checkout, or whose input names `hook_event_name` while `CLAUDE_PROJECT_DIR` is the checkout, and for no other, MUST write only through the loaded `rows.py`, MUST create no database on `Stop`, and MUST never exit 2. When a prompt cannot be recorded it MUST exit 0 and tell the session so in `additionalContext`, with the reason. Its texts MUST say that only decisions Bryan made in his own words are recorded, and MUST ask the session to update or close the work rows it recorded or touched.
- **FR-009**: `operator/README.md` MUST describe the session hooks, what a prompt record holds, and their wiring as an Operator step after landing. No document MUST say that every write appends an away-log line.
- **FR-010**: The brief MUST show every open ask, active grant, pending or claimed queued row and open work row on one line, MUST NOT show an answered ask, a closed grant or closed work, and MUST NOT read the packet or the away-log.
- **FR-011**: The brief MUST inject sessions whose `cwd` is the checkout, or whose input names `hook_event_name` while `CLAUDE_PROJECT_DIR` names the checkout, and no other.
- **FR-012**: The Floor, Open PRs, Findings, Specs and Peer drops sections MUST each state their full count, or that their listing reached its limit, and the command that lists everything.
- **FR-013**: Each string the brief prints MUST be at most 9,500 characters, counting its title, intro, notices and every line under its title, with only the warning inside a reserved 800, unless Operators, Floor, Wake and Bounds alone are longer, which its notice MUST then state. `--part head|rows|summaries` MUST print one third of the brief, together they MUST hold every section once, and the head part MUST say that two more parts arrive as separate strings and that a missing one means its hook failed. Row lines MUST be shortened before anything leaves a string. Only rows that do not fit as ids, and in the whole brief the four summaries, MUST go to a file (decision 6); when no file is written, a moved section MUST say it is not in the string. Bounds MUST NOT leave the head. Every shortening or file MUST be stated in a plain notice, which, when a file was written, MUST say that what is only in the file is not in this context until the file is read; every file MUST be built from the full brief with no session, mode 0600, written atomically, in the folder FR-022 names.
- **FR-014**: The brief MUST measure its full size in characters and estimated tokens, and MUST print a warning of at most 800 characters at the top only when the full brief passes the configured percent of the configured window (decision 4). The warning MUST name the largest sections and the kinds of row with sizes, and MUST NOT hide or move anything.
- **FR-015**: The brief MUST finish within a 35-second deadline, marking any section it could not finish unavailable.
- **FR-016**: Asks open longer than `ERGANE_BRIEF_STALE_ASK_DAYS` (7), grants active longer than `ERGANE_BRIEF_STALE_GRANT_DAYS` (14) and work untouched longer than `ERGANE_BRIEF_STALE_WORK_DAYS` (3) MUST be flagged and listed first in their sections, unless kept until a later time, and the size warning MUST list them within its limit.
- **FR-017**: A grant or work row whose `done_when` a live read finds true MUST lead its section as done. An epic is done only when its execution completed and its workflow result's `epic_state` is `COMPLETED`, the wake's rule, read from the result because a query needs a worker of the epic's pinned version. Each done read MUST have a 5-second timeout, and all of a build's done reads together MUST take at most 10 seconds, every condition left after that counting as not read. A read that raises any error, the brief's deadline error included, MUST count as not read and MUST NOT make the section unavailable. The brief MUST NOT change the database (decision 3).
- **FR-018**: The brief MUST list every session with unreconciled prompts (decision 7), its state judged by its recorded process where known, a reused pid, a process a session on this host seen later also holds, or, in hook mode, the process the brief's own hook runs under, counting as gone, its transcript path and the command that reopens it, and MUST flag any session other than this one whose transcript is gone or that was last seen more than 30 days ago as stale. It MUST NOT show a prompt's text (decision 1). The line naming a session MUST ask it to keep current or close the work rows it records or touches, and to reconcile before a turn ends.
- **FR-019**: `session-brief.py --sizes` MUST print every part's and section's size and the whole brief at full length, and MUST write nothing.
- **FR-020**: `operator/skills/ergane-brief/SKILL.md` MUST run the landed `--sizes` command so that a failed `git show` fails the command, print the size table unchanged, and give Bryan the command when the output is longer than the tool shows, and `operator/README.md` MUST document the brief's parts, limits, knobs, files and inspection.
- **FR-021**: The Wake section MUST count the deadline and needs-judgment events it does not list and name the command that lists them, within its 700 characters. To fit, it MUST drop event lines only, never the STALE, last-wake, `Last 24 h` or Turns line, cutting the last wake's outcome shorter when those lines and the count line alone pass 700. When they still pass 700 with the outcome cut to `…`, the Turns line MUST be cut from its end too, ending `…`. The count line MUST never be cut, and every cut MUST be computed once, never found by a loop. A section still over 700 with both cut to `…`, which takes a database path of more than about 450 characters, is printed as it is.
- **FR-022**: The brief's files MUST be ephemeral, in a private temporary folder, and never under `$ERGANE_OPS_DIR` or the checkout (decision 6). The brief MUST try `$XDG_RUNTIME_DIR/ergane-brief` when `XDG_RUNTIME_DIR` is an absolute path to a directory this user owns with no group or other access, then exactly `/tmp/ergane-brief-<uid>`, using the first that can be used. The brief MUST NOT use any other folder: not `tempfile.gettempdir()`, `TMPDIR`, `/var/tmp` or the current directory. A folder MUST be made mode 0700, opened once without following a symlink, and used only when it is a directory this user owns with no group or other access and its resolved path is under neither `$ERGANE_OPS_DIR` nor the checkout; every write, check and removal in it MUST go through that open folder. When neither folder can be used, the brief MUST write no file, and the notice MUST say why and give the `--sizes` command. Every head, rows or whole hook run that injects the brief, a turn's included, MUST clean both folders whether or not it writes: it removes each regular file whose whole name is one of the brief's four name forms and that was last modified more than 24 hours before its clock, never the file it just wrote, and MUST remove nothing else, in those folders or outside them. `--text`, `--sizes` and a summaries run MUST create, write and remove nothing. The session reads the files; the brief MUST NOT print text that asks Bryan to open or manage them.

## Out of scope

- **Wiring and installs, Bryan's edits.** Everything listed under "What stays
  with the Operator" above.
- **Codex hooks.** A Codex session records its decisions only by running
  `rows.py` as it goes, and can print the brief with `--sizes`. Codex 0.160 on
  this host has a hooks engine, so this is a draft default Bryan may change
  (plan, "Other defaults the draft chose").
- **The Wake section's 700 characters and five events.** They stay, as a
  summary, but no event leaves the section uncounted (US4-S8, FR-021).
- **Retiring the packet file, and the turn template.** A headless turn gets none
  of the new verbs, and the brief gives it no session or prompt lines.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005]
  consumes: {}
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-006, FR-007, FR-008, FR-009]
  consumes:
    US1: [operator/rows.py::ROWS_SCHEMA]
US3:
  depends_on: []
  implements: [FR-010, FR-011, FR-012]
  consumes: {}
US4:
  depends_on: []
  depends_on_merged: [US3]
  implements: [FR-013, FR-014, FR-015, FR-021, FR-022]
  consumes:
    US3: [operator/session-brief.py::Rows]
US5:
  depends_on: []
  depends_on_merged: [US1, US4]
  implements: [FR-016, FR-017]
  consumes:
    US1: [operator/rows.py::ROWS_SCHEMA]
    US4: [operator/session-brief.py::fit_brief]
US6:
  depends_on: []
  depends_on_merged: [US2, US5]
  implements: [FR-018]
  consumes:
    US2: [operator/session-hook.py]
    US5: [operator/session-brief.py::attention_lines]
US7:
  depends_on: []
  depends_on_merged: [US2, US6]
  implements: [FR-019, FR-020]
  consumes:
    US2: [operator/README.md]
    US6: [operator/session-brief.py::prompts_section]
```
