# Plan: Operator state stays current between sessions

## Reviewed source

Reviewed at `6dd8847f0967592fb4f10efcc6adcc09dd0a5ab3` on `ergane-buildout`
(#993, spec 284 at ready). Specs 280, 281 and 282 are landed. Spec 284's one
story writes `tests/test_280_us3_the_brief_shows_the_wake.py`, which US4 also
writes, so this spec depends on 284 having landed. Recheck every anchor by
symbol at your assignment base; the line numbers are hints.

**`operator/rows.py`**
- `OPS` (`operator/rows.py:23`), `DEFAULT_DB` (`operator/rows.py:24`) and `DEFAULT_AWAY_LOG` (`operator/rows.py:25`)
- `ID_PATTERN` (`operator/rows.py:28`) and `TIME_PATTERN` (`operator/rows.py:29`)
- `ROWS_SCHEMA_VERSION` (`operator/rows.py:30`), 1, and `ROWS_SCHEMA` (`operator/rows.py:31`), the schema-1 DDL
- `operator/rows.py:100` — `open_rows`, which runs `ROWS_SCHEMA`, inserts the version once and raises `SchemaMismatch` on any other version, inside the command's one transaction
- `operator/rows.py:139` — `append_log`, which cuts the whole line at 400 characters and writes it with one `O_APPEND` write
- `operator/rows.py:161` — `canonical_json`, `operator/rows.py:183` — `expiry_time`, and `operator/rows.py:189` — `positive_integer`
- `operator/rows.py:197` — `parser`, which adds `--db`, `--away-log`, `--by` and, except for `import-packet`, `--id` to every verb
- `operator/rows.py:269` — `record_grant`, and `operator/rows.py:370` — `write_row`, where `work` upserts with `ON CONFLICT (work_id) DO UPDATE`
- `operator/rows.py:307` — `alive`, and `operator/rows.py:317` — `record_claim`, which records `socket.gethostname()` and a pid
- `operator/rows.py:548` — `main`, which takes an optional `now`, refuses path flags inside a turn, commits, then appends the away-log line; exit 1 is a refusal, 3 a database error

**`operator/session-brief.py`**
- `OPS` (`operator/session-brief.py:37`), `PACKET` (`operator/session-brief.py:38`), `AWAY_LOG` (`operator/session-brief.py:39`), `WAKE_DB` (`operator/session-brief.py:41`) and `MAX_CHARS` (`operator/session-brief.py:51`), 12000
- `operator/session-brief.py:54` — `run`, the one way the brief runs a command
- `operator/session-brief.py:69` — `section`, which reports a failed source as `unavailable:`
- `operator/session-brief.py:102` — `floor`, which asks temporal for `--limit 50`, so its workflow count stops at 50, and lists the first 10 escalations and 12 workflows
- `operator/session-brief.py:133` — `wake_daemon`, spec 280's section, which drops its last lines to stay within `WAKE_MAX_CHARS` (700), and `operator/session-brief.py:161` — `wake_lines`, which lists at most five deadline and needs-judgment events, with no count of the rest
- `operator/session-brief.py:197` — `pull_requests`, which asks `gh pr list` for `--limit 30`, so its count stops at 30
- `operator/session-brief.py:215` — `findings`, `operator/session-brief.py:234` — `specs`, and `operator/session-brief.py:249` — `peer_drops`
- `operator/session-brief.py:262` — `packet_asks`, the fallback before the import
- `operator/session-brief.py:285` — `rows_reader`, read-only, `None` when there is no `asks` table
- `operator/session-brief.py:299` — `rows_body`, which drops a section's last lines to fit its limit
- `operator/session-brief.py:316` — `asks_section` (1,500 characters), `operator/session-brief.py:331` — `grants_section` (800, with `CHANGED` lines for 24 hours), `operator/session-brief.py:404` — `queue_section` (700) and `operator/session-brief.py:435` — `work_section` (800)
- `operator/session-brief.py:356` — `pending_due`, the brief's own copy of the due rule
- `operator/session-brief.py:451` — `away_log`
- `operator/session-brief.py:463` — `main`, which injects only when the hook's `cwd` equals the checkout exactly, joins the sections, cuts at `MAX_CHARS`, and prints the hook JSON or, with `--text`, the text. Every section's `now` comes from `datetime.now`.

**Elsewhere**
- `operator/wake.py:205` — `describe`, which reads a workflow's `workflowExecutionInfo` with `temporal workflow describe`, and `operator/wake.py:196` — `epic_status`, which runs `temporal workflow query --type epic_status` and takes `queryResult[0]`
- `operator/wake.py:350` — `_ended_event`, which calls an epic completed only when its execution status (`EXECUTION_STATUS` (`operator/wake.py:88`)) is completed and `epic_status` reports `epic_state` `COMPLETED`, and killed when `epic_state` is `KILLED`
- `factory/workgraph/workflow.py:1293` — `run`, the epic workflow, whose kill branch sets `EpicState.KILLED` and then returns `epic_status()` normally, so Temporal records a killed epic's execution as completed
- `operator/turns.py:101` — `known_when`, the three condition forms a queued row may use
- `operator/README.md`, "Hooking it up", which shows the brief's one `SessionStart` entry running the landed copy with `git show`, with a 45-second timeout
- `DECLARED_SKILLS` (`factory/cli/skills.py:27`), the seven packaged skills
- `factory/cli/skills.py:428` — `source_inventory`, which refuses any other directory under `.agents/skills` as `UNDECLARED-COLLECTION`
- `factory/cli/skills.py:405` — `_validate_compatibility_aliases`, which refuses any other entry under `.claude/skills` as `COMPAT-UNDECLARED`
- `EXPECTED_CORPUS_SIZE` (`tests/test_218_profile_validator.py:18`): 254 before this spec, 255 with it. This spec's pull request moves it, not a story.

**Tests that pin today's behaviour.** Each is named again in its story's
Refinement Record entry with its disposition.
- `tests/test_281_us1_asks_grants_and_work_are_rows.py:95` — `test_an_ask_is_an_open_row` asserts rows version 1, and `tests/test_281_us1_asks_grants_and_work_are_rows.py:323` — `test_schema_version_mismatch_refuses_without_schema_changes` uses version 2 as the unknown version.
- `tests/test_281_us1_asks_grants_and_work_are_rows.py:245` — `test_work_upserts_open_row_and_never_reopens_closed_row` and `tests/test_281_us1_asks_grants_and_work_are_rows.py:380` — `test_packet_maps_every_row_and_second_import_changes_nothing` compare whole schema-1 rows. Neither changes, because no schema-1 table gains a column.
- `tests/test_282_us1_a_turn_acts_through_one_script.py` and `tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py` run the real `rows.py`, and the first builds its database from `wake.SCHEMA + rows.ROWS_SCHEMA`.
- In `tests/test_281_us3_the_brief_reads_rows.py`: the asks test (`:44`), both grants tests (`:103`, `:131`), the three queue tests (`:162`, `:195`, `:213`), both work tests (`:230`, `:255`), the packet fallback tests (`:271`, `:300`) and the landed-source test (`:342`) assert dropped lines, `M shown` counts, `CHANGED` lines or the packet fallback. The read-only test (`:314`) asserts `MAX_CHARS` at `:339`. The work fixture at `:255` is `stamp(72)`, exactly three days before the test's `NOW`, and the landed-source test builds the brief through `main()`, which reads the real clock.
- `tests/test_280_us3_the_brief_shows_the_wake.py:88` — `test_the_section_shows_the_last_wake_and_its_latest_events`, `tests/test_280_us3_the_brief_shows_the_wake.py:110` — `test_at_most_five_events_are_listed_newest_first` and `tests/test_280_us3_the_brief_shows_the_wake.py:174` — `test_a_long_section_keeps_its_first_lines_and_drops_events_from_the_end` assert the exact event lines, with nothing after them.
- `tests/test_281_us3_the_brief_reads_rows.py:69` — `test_main_lists_the_four_sections_after_bounds_and_before_peer_drops` and `tests/test_280_us3_the_brief_shows_the_wake.py:190` — `test_the_section_is_after_floor_and_takes_no_path_from_the_file` find literal `section("…", …)` calls in `main`. The second also asserts `MAX_CHARS == 12000` at `:197`.
- `tests/test_282_us2_a_turns_tools_are_closed.py:130` — `test_the_landed_brief_has_operators_for_every_session_without_reading_ownership` asserts that `## Operators` is the first `## ` heading, that the packet's ask still shows (`:165`), and `MAX_CHARS == 12000` (`:166`). It replaces `run` with a function that fails the test.
- `tests/test_282_us4_a_queued_action_runs_once.py:146` — `test_without_queue_lane_the_brief_labels_due_through_one_read_only_connection` asserts that `queue_section` opens exactly one connection, and `tests/test_282_us4_a_queued_action_runs_once.py:206` — `test_unknown_conditions_are_not_due_are_held_and_get_no_brief_label` lists ten condition forms that are not known.
- `tests/test_operator_bounds.py:44` — `test_the_brief_injects_nothing_outside_the_operator_checkout` runs the brief with `cwd` at pytest's `tmp_path` and the test's own environment inherited, with no `hook_event_name` in the input, and expects empty stdout. `tests/test_operator_bounds.py:56` — `test_the_landed_copy_honours_the_named_checkout` does the same with `--checkout`. Under trap 2's recipe `tmp_path` is inside the builder's worktree, which is the checkout; under the declared gate it is under `/tmp`. Only a rule that requires `cwd` to equal the checkout gives both runs the same answer.
- The README tests in `tests/test_280_us3_the_brief_shows_the_wake.py`, `tests/test_281_us3_the_brief_reads_rows.py` and `tests/test_282_us2_a_turns_tools_are_closed.py`, and `tests/test_operator_instructions.py`, hold the README's sentences and `CLAUDE.md`. This spec keeps every sentence they assert.

`git grep -lE "MAX_CHARS|rows_body|packet_asks|away_log|AWAY_LOG|PACKET" -- tests/`
at the reviewed source also lists `tests/test_101_prompt_states_the_rule.py`,
`tests/test_190_us4_composite_packet.py`, `tests/test_220_partition_inventory.py`,
`tests/test_234_partition_result_capacity.py`,
`tests/test_274_us4_a_landed_spec_gets_its_rollup.py`,
`tests/test_282_us1_a_turn_acts_through_one_script.py` and
`tests/test_temporal_payload_shape.py`. Each matches an unrelated name, such as
`GUIDANCE_MAX_CHARS`, `PACKET_PATH` or an away-log test of `act.py`.

## Measured facts

Measured on tharpebox on 2026-12-09, read-only:

- `python3 operator/session-brief.py --text` at the reviewed source printed
  9,300 characters. By section: header 272, Operators 171, Floor 450, Wake 78,
  Bounds 2,635, Open asks 1,490 (12 of 16 shown), Grants 607, Queued actions
  32, Work in progress 655 (3 of 4 shown), Peer drops 183, Open PRs 322,
  Findings 625, Specs 316, Away-log 1,464. The head part this plan defines
  (title, Operators, Floor, Wake, Bounds) is about 3,600 characters.
- With every open row on one line, the rows that day take about 3,400
  characters: asks 1,953, grants 593, work 833.
- `sqlite3 -readonly` on `~/ergane-ops/operator/operator.db`: rows schema 1;
  asks 16 open, 7 granted, 1 withdrawn; grants 4 active, 5 spent; work 4 open,
  1 done; no queued rows or claims; no wake tables, because the wake's timer is
  not installed. Questions run from 65 to 632 characters. Every imported ask's
  `asked_at` is 14:32:37 or 14:32:38 UTC, the import's time.
- `XDG_RUNTIME_DIR` is `/run/user/1000`: a per-user tmpfs, mode 0700, owned by
  the operator's user. Linger is on for that user, so the folder is cleared at
  reboot rather than at logout. `/tmp` is a tmpfs, mode 1777. `/var/tmp` is on
  the root ext4 filesystem and survives a reboot. `TMPDIR` is unset, but
  `tempfile.gettempdir()` would honour it, and would fall back to `/var/tmp`
  and then the current directory when `/tmp` cannot be written, as when its
  inodes run out; so the brief never calls it.

**Claude Code's hooks, as documented at `code.claude.com/docs/en/hooks.md` and
`sessions.md` on 2026-12-09.**
- A hook's `additionalContext`, `systemMessage` and plain stdout are each
  limited to 10,000 characters, and Claude Code measures each string on its own,
  even when several hooks run for one event. A longer string is saved to a file
  and replaced by its path and a 2,000-character preview, and Claude Code does
  not ask Claude to read the file. The docs ask for `additionalContext` written
  as factual statements, not imperative instructions.
- Every hook's input carries `session_id`, `transcript_path`, `cwd` and
  `hook_event_name`. `cwd` follows Claude after a `cd` or into a worktree;
  `CLAUDE_PROJECT_DIR`, given to the hook as an environment variable, stays at
  the project. Input from a prompt also carries `prompt_id`, a UUID for the
  prompt being processed.
- `SessionStart` input carries `source` and an optional `model`. Nothing in it,
  and no environment variable, gives the context window, so the brief's window is
  configured, not detected.
- `UserPromptSubmit` input carries `prompt`. It fires on typed prompts and also
  on a scheduled task or `/loop` iteration, a background subagent's report and a
  message from another session. Pasted text arrives expanded; in sessions that
  mark it, it sits between `<pasted_content id=…>` lines, and no field names
  the source of the prompt itself. On exit 0 its `additionalContext` is added to the
  conversation, exit 2 blocks the prompt, and on a timeout the output is
  discarded and the prompt goes through.
- `Stop` input carries `stop_hook_active`, `last_assistant_message`,
  `background_tasks` and `session_crons`; the last two tell a session that is
  done from one paused for background work. `{"decision": "block", "reason": …}`
  keeps Claude going. `Stop` does not run when the user interrupts the turn or
  when the turn ends in an API error.
- `SessionEnd` input carries `reason` (`clear`, `resume`, `logout`,
  `prompt_input_exit` or `other`). It cannot block, its output is discarded, and
  its 1.5-second budget is raised by a per-hook `timeout`, up to 60 seconds.
  Whether it runs when a session is killed is not documented.
- The transcript's entry format "is internal to Claude Code and changes between
  versions"; transcripts are kept 30 days by default, and `claude --resume
  <session-id>` reopens a session. On this host they are mode 0600 under
  `~/.claude`; the docs do not state a mode.
- A turn that ends in an API error fires `StopFailure`, not `Stop`, so it records
  no `seen` and gets no reminder; the brief's list of sessions with prompts not
  reconciled still covers it.
- When several hooks give `additionalContext` for one event, "Claude receives
  all of the values"; the order is not documented.

## Why new tables and not new columns

Schema 2 adds three tables and changes none. A column added to `asks`, `grants`
or `work` would change every schema-1 row's shape. Two 281 tests compare whole
rows, a third inserts by position, and the deployed `act.py` and `turns.py`
read those tables. A new table leaves all of them as they are. It also makes
the migration provably lossless: `CREATE TABLE IF NOT EXISTS` for three tables
and one version update, in the command's own transaction.

`row_lifecycle` is keyed by the kind of row and its id, because an ask and a
grant may share an id, as `run_284` does in the live file.

## Dispatch

Seven stories. The preferred assembled change is 65,536 bytes, and the refusal
is above 98,304 (constitution Principle VIII). Each estimate below is code,
tests and evidence, set against landed stories of the same shape, measured with
`git show --format= <sha> | wc -c`: 281 US1 (rows.py from nothing) 53,542; 281
US3 (the row sections) 37,066; 282 US2 32,625; 282 US3 61,295; 282 US4 46,321;
280 US3 39,385.

| Story | Estimate | Comparable |
| --- | --- | --- |
| US1 rows schema 2 | 35 to 42 KB | 281 US1, less the verbs it already has |
| US2 hook script and session verbs | 40 to 48 KB | 282 US4, less the text switch decision 1 declined |
| US3 one line per row, summary counts, membership | 45 to 55 KB | 282 US3, of similar breadth |
| US4 parts, fit, warning, wake count, brief folders | 52 to 63 KB | 280 US3 plus its own three wake tests, the two folders opened by descriptor, and the cleanup rules and their cases |
| US5 stale, keep, done | 28 to 36 KB | 282 US2 |
| US6 unreconciled sessions | 22 to 30 KB | 282 US2, less its README |
| US7 `--sizes`, skill, README | 22 to 30 KB | 282 US2 |

Evidence files carry sizes and the first 20 lines of any brief, never a whole
brief (trap 18), so no estimate includes a 9 KB paste.

US4 is the largest. Its folder rules add about 4 KB of code and tests to the
earlier 48 to 60 KB: two folders opened through a descriptor, `private_folder`,
the cleanup at every session start, and their cases. That is 52 to 63 KB, under
the preferred 65,536 with little room and far under the 98,304 refusal; a
change a little over 65,536 only warns.

US3 is next. Set against 282 US3 (61,295 bytes): it changes about 11 KB
of the brief, counting removed lines; it replaces 13 tests in a 16,420-byte
module, about 12 KB of diff; it adds a module of about 18 KB and evidence of
about 5 KB. That is 45 to 55 KB, under the preferred 65,536, so FR-011 stays in
US3. The Wake count, which would have added about 5 KB, is in US4 (FR-021),
which already writes that test module.

- **US1** and **US3** start together. They write different files.
- **US2** starts once US1 is merged; it adds verbs to the same `rows.py`.
- **US4** starts once US3 is merged; it changes US3's brief.
- **US5** starts once US1 and US4 are merged. It reads US1's lifecycle table.
- **US6** starts once US2 and US5 are merged. It reads the sessions and prompts
  US2's verbs write.
- **US7** starts once US2 and US6 are merged. It documents the README after US2.

Flip the spec to ready only after 284 is marked landed. Bryan answered every
question below on 2026-12-09. Build every story on the registry's implementer. No story
writes under `factory/`.

## US1 design

**Schema 2.** `ROWS_SCHEMA_VERSION` becomes 2. `ROWS_SCHEMA` keeps the five
schema-1 `CREATE TABLE IF NOT EXISTS` statements byte for byte and appends:

```sql
CREATE TABLE IF NOT EXISTS row_lifecycle (
    kind TEXT NOT NULL CHECK (kind IN ('ask', 'grant', 'work')),
    row_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    session_id TEXT,
    done_when TEXT,
    review_after TEXT,
    review_note TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (kind, row_id)
);
CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    transcript_path TEXT NOT NULL DEFAULT '',
    holder_host TEXT NOT NULL DEFAULT '',
    holder_pid INTEGER,
    holder_start TEXT NOT NULL DEFAULT '',
    paused INTEGER NOT NULL DEFAULT 0 CHECK (paused IN (0, 1)),
    ended_at TEXT,
    end_reason TEXT
);
CREATE TABLE IF NOT EXISTS prompts (
    prompt_key INTEGER PRIMARY KEY,
    session_id TEXT NOT NULL,
    prompt_id TEXT NOT NULL DEFAULT '',
    submitted_at TEXT NOT NULL,
    reconciled_at TEXT,
    reconciled_by TEXT
);
```

US1 creates `sessions` and `prompts`, which US2 fills and US6 reads, so the
schema moves once. `holder_start` is `<boot id>:<start time>`, the host's
`/proc/sys/kernel/random/boot_id` and field 22 of `/proc/<pid>/stat`, so a pid
the kernel has reused, or a pid from before a reboot, never reads as the
session's process. No column holds a prompt's text or a session's last
message (decision 1). `prompt_key` is a
plain `INTEGER PRIMARY KEY`, not `AUTOINCREMENT`, so no `sqlite_sequence` row
appears beside the wake's.

**The migration.** In `open_rows`, after `ROWS_SCHEMA` has run in the open
transaction:
- no version row: insert 2;
- `[(1,)]`: `UPDATE rows_schema_version SET version = 2`;
- `[(2,)]`: nothing;
- anything else: raise `SchemaMismatch`, whose message names the version found
  and says 2 is expected and 1 migrates.

Because a command keeps this transaction open, a refused command rolls the
migration back with it, and a committed one commits both. The rollback journal
stays the default.

**New arguments.**
- `SESSION_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")`, matched
  with `fullmatch`. Every verb takes an optional `--session`; a value that does
  not match exits 2.
- `ask`, `grant` and `work` take `--at`, in the stored form
  `YYYY-MM-DDTHH:MM:SSZ`, checked like `expiry_time` (exit 2). In `write_row`,
  an `--at` later than the write time is refused (exit 1, `--at <t> is after
  now`).
  - `ask`, `grant` and a `work` row that does not exist yet: the row's own time
    (`asked_at`, `granted_at` or `touched_at`) and its lifecycle `created_at`
    take `--at`.
  - A `work` update: only `touched_at` takes `--at`, and an `--at` earlier than
    the stored `touched_at` is refused (exit 1). `created_at` never changes.
  - Every other time the command writes, such as a superseded grant's
    `closed_at`, is the write time.
- `grant` and `work` take `--done-when`, parsed with `canonical_json`'s rules
  into canonical JSON and accepted only in the three forms the done check reads
  (decision 3), else exit 2:
  - `{"epic": E, "status": "COMPLETED"}`, `E` a nonempty string, the epic's
    workflow id. This is the queue's own epic form, and it means what the
    wake's `epic_completed` means: completed, not killed.
  - `{"pr": N, "state": "MERGED"}`, `N` a positive integer and not a JSON
    boolean: `true` parses as a Python `int`, so a `bool` is refused first.
  - `{"spec": D, "state": "landed"}`, `D` matching `[0-9]{3}-[a-z0-9-]+`.

  The queue's node form and `{"landing_tip_moved": true}` are refused, because
  no live read the brief makes answers them. `rows.py` never evaluates a
  condition.

**`row_lifecycle` writes.** One helper writes it inside the command's
transaction.
- `ask` and `grant` insert a lifecycle row with `created_at` equal to the row's
  own time, and `session_id` and `done_when` as given.
- `work` inserting a row does the same. `work` updating an open row upserts:
  `session_id` and `done_when` take the new values when given and keep the old
  ones otherwise (`COALESCE(excluded.x, row_lifecycle.x)`). A schema-1 work row
  with no lifecycle row gets one whose `created_at` is its `touched_at` from
  before the update.
- `import-packet` writes no lifecycle rows.

**Every new verb joins `parser`'s loop.** `keep` here, and US2's four session
verbs, are added to the loop's verb tuple, so each gets `allow_abbrev=False`,
`--db`, `--away-log` and `--by` exactly as the older verbs do, and `main`'s
turn refusal covers them. US1's and US2's modules run the path-flag refusal of
`tests/test_282_us2_a_turns_tools_are_closed.py` over their new verbs.

**`keep --kind ask|grant|work --id ID --until TIME --note TEXT`.** `--until` has
the stored form (exit 2 otherwise), and an empty or blank `--note` exits 2. In
the transaction, the row must exist and be `open` (ask, work) or `active`
(grant), and `--until` must be after now; otherwise the write is refused with
exit 1. It upserts `review_after` and `review_note`. A row with no lifecycle row
gets one whose `created_at` is the row's own schema-1 time. The away-log summary
is `<kind> until <until>: <note>`.

**The away-log line.** `append_log` takes a `suffix`: ` (at <at>)` when `--at`
was given, then ` [session <id>]` when `--session` was given. It cuts the
prefix and summary to `400 - len(suffix)` characters and then appends the
suffix, so the line stays within 400 characters and the suffix is always whole.
With no suffix the line is exactly today's. The four session verbs append no
line (US2), so none carries the suffix.

## US2 design

**Four verbs in `rows.py`.** None takes `--id`, and each requires `--session`,
which `main` uses where it uses the row id.

| Verb | Arguments | Effect | Away-log |
| --- | --- | --- | --- |
| `prompt` | `--pid N [--start S] [--prompt-id P] [--transcript PATH]` | upserts the session (`last_seen_at` now, `holder_host` this host, `holder_pid` N, `holder_start` S or `''`, `paused` 0, `ended_at` and `end_reason` cleared, the transcript kept unless a new one is given); inserts one unreconciled `prompts` row with the time and `P` or `''`; prints the new `prompt_key` on stdout; then applies the retention rule | none |
| `seen` | `--pid N [--start S] [--paused 0\|1] [--transcript PATH]` | upserts the session's `last_seen_at`, host, pid, start and `paused` | none |
| `session-end` | `--reason R [--transcript PATH]` | upserts the session and sets `ended_at` and `end_reason`; `R` must match `ID_PATTERN` (exit 2) | none |
| `reconcile` | `--through K` | sets `reconciled_at` and `reconciled_by` on every unreconciled prompt of the session whose `prompt_key` is at most `K`; refused when there is none (exit 1) | none; its marks are in `prompts` |

- **Silent verbs.** `prompt`, `seen`, `session-end` and `reconcile` are listed
  in `SILENT_VERBS`, and `main` appends no away-log line for them.
  `reconcile`'s marks are in `prompts`, and a line on every turn would bury the
  decisions the away-log exists to show.
- **Patterns.** `P` matches `[A-Za-z0-9-]{1,64}`; `--pid` uses
  `positive_integer`. No verb takes a prompt's text or a message (decision 1).
- **Retention (FR-006, decision 2).** `PROMPT_KEEP_DAYS = 30`. In the `prompt`
  transaction, after the insert: delete each prompt reconciled more than 30 days
  ago, then each session last seen more than 30 days ago that has no prompt
  left. An unreconciled prompt is never deleted, and no other verb deletes.
  `PROMPT_KEEP_DAYS = None` deletes nothing, and any other number of days
  changes only the constant; that is the whole switch.
- **Reconcile is explicit (decision 5).** No other verb marks a prompt
  reconciled.

**`operator/session-hook.py`.** It is standard library only and runs as the
landed copy, the way the brief runs:

```bash
cd /path/to/ergane && s="$(git show origin/ergane-buildout:operator/session-hook.py)" && exec python3 -I -c "$s" --checkout "$PWD"
```

- **Its arguments.** `--checkout PATH` is required. `--rows-file PATH` names a
  `rows.py` to load; without it the hook runs `git show
  origin/ergane-buildout:operator/rows.py` in the checkout. There is no switch
  that stores a prompt's text or the last message (decision 1).
- **Loading `rows.py`.** It compiles the source, `exec`s it into a fresh
  namespace whose `__name__` is `landed_rows`, and calls that namespace's
  `main(argv)`, with `contextlib.redirect_stdout` and
  `contextlib.redirect_stderr`, capturing both, to read the `prompt` key and a
  failure's last stderr line. It never imports a sibling and never uses `__file__`. Every write goes through
  that `main` with `--by session-hook` and no `--db` or `--away-log`, so the
  paths come from `ERGANE_OPS_DIR`.
- **Membership.** It acts when the input's `cwd` resolves to the checkout
  itself, or when the input names `hook_event_name` and `CLAUDE_PROJECT_DIR`
  resolves to the checkout. A folder inside the checkout is not the checkout:
  Claude Code keeps `CLAUDE_PROJECT_DIR` at the project after a `cd` or into a
  worktree, so the variable covers those sessions. Otherwise, or when the JSON
  is invalid or `session_id` is missing, it exits 0 and prints nothing.
- **Its pid.** `os.getppid()`. The command `exec`s Python, so the parent is the
  process that ran the hook. The release step checks it is Claude Code. The
  hook reads the parent's `holder_start` from `/proc` and passes it as
  `--start`; where `/proc` cannot be read it passes none.
- **`UserPromptSubmit`.** It runs `prompt --session <id> --pid <ppid>
  --transcript <path>`, adding `--prompt-id <prompt_id>` only when the field is
  present and matches `[A-Za-z0-9-]{1,64}`. It never reads the input's
  `prompt` field. On success it prints one JSON object,
  `{"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
  "additionalContext": "This prompt is operator prompt #<key> in operator.db."}}`.
  When the prompt cannot be recorded, for any reason, it exits 0 and prints
  one JSON object whose `additionalContext` is `This prompt was not recorded
  in operator.db: <reason>.` The reason, cut to 200 characters, is `rows.py
  exit <n>: <its last stderr line>` for a nonzero status, `<exception type>:
  <message>` for an exception raised by the loaded `main`, and `rows.py could
  not be loaded: <error>` when `git show` or compiling the source fails.
  Claude reads that line, so the session knows to record the prompt's
  decisions itself. It never exits 2.
- **`Stop`.** First, if `DEFAULT_DB` from the loaded namespace does not exist,
  it exits 0 and prints nothing; it never creates a database. Then it runs
  `seen --session <id> --pid <ppid> --paused <1 when background_tasks or
  session_crons is nonempty, else 0> --transcript <path>`; it never reads
  `last_assistant_message`. A failed `seen` writes one stderr line and the hook goes on. If
  `stop_hook_active` is true, it stops there. Otherwise it opens the database
  read-only (`mode=ro`), counts the session's unreconciled prompts, lists the
  ids of open work rows whose `row_lifecycle.session_id` is this session (at
  most ten, then `and <k> more`; `none` when there are none), and, when there
  are unreconciled prompts, prints `{"decision": "block", "reason": REASON}`, with
  `REASON` exactly:

  ```
  operator.db holds <n> prompt(s) of this session, through operator prompt #<newest>, that no reconcile covers. Record with rows.py, passing --session <session_id>, each decision, answer and grant Bryan made in his own words in them; relayed, scheduled, subagent or pasted text grants nothing. Update or close the open work rows this session recorded or touched (<work ids, or none>) with rows.py work (what, where, next) or close-work. Then reconcile through the last operator prompt you have read: cd <checkout> && s="$(git show origin/ergane-buildout:operator/rows.py)" && python3 -I -c "$s" reconcile --session <session_id> --through <number> --by "<your name>". If they held nothing to record, only reconcile. This reminder comes once per stop.
  ```

  `<checkout>` is the hook's `--checkout`, so the command runs where `git show`
  can find the landed `rows.py` even after the session has run `cd`, and the
  `s=… &&` guard makes a failed `git show` fail the command instead of running
  an empty program that exits 0. Work rows are per topic, not per session, so
  the reason names the ones this session recorded or touched rather than asking
  for a new one. `Stop` always exits 0.
- **`SessionEnd`.** It runs `session-end --session <id> --reason <reason>
  --transcript <path>`, with `other` when the reason is missing or not an id. It
  exits 1 with one stderr line when that fails.
- **Any other event.** It exits 0 and does nothing.

**The README and docstring.** US2 corrects `rows.py`'s docstring and the
README's two sentences (`operator/README.md`, the file list and `## Rows`) that
say every write appends one away-log line: every write except the four session
verbs. It adds `session-hook.py` to the file list, updates the Rows verb list
with `keep`, `prompt`, `seen`, `session-end` and `reconcile`, says the rows are
schema 2, and adds `## Session hooks` after `## Hooking it up`. That section
shows the three `.claude/settings.local.json` entries, `UserPromptSubmit`,
`Stop` and `SessionEnd`, each running the command above with `"timeout": 20`,
and contains these sentences word for word:

- `` `session-hook.py` records each `UserPromptSubmit` in an operator session, reminds the session once before it stops to reconcile its prompts, and records the session's end. ``
- `` It writes only through `rows.py`. ``
- `Wiring these hooks is an Operator step after landing; no story edits a settings file.`
- `` A prompt record holds the session, the time and Claude Code's `prompt_id`, never the prompt's text. ``
- `Prompt text is not authority: only decisions Bryan made in his own words are recorded from it.`

## US3 design

**The clock.** `clock()` returns `datetime.now(timezone.utc)`. Every row
section's `now` default and `main`'s time read it, so a test fixes the brief's
time by replacing `clock` (trap 14).

**Membership.** `member(hook)` is true when the input's `cwd` (or the working
directory) resolves to `CHECKOUT` itself, or when the input names a
`hook_event_name` and `CLAUDE_PROJECT_DIR` resolves to `CHECKOUT`. A folder
inside the checkout is not the checkout. `main` injects nothing when it is
false, outside `--text`. Both conditions keep `tests/test_operator_bounds.py`
empty under the development command and the declared gate alike: its `cwd` is a
`tmp_path`, inside the worktree under trap 2's recipe and under `/tmp` under the
gate, and its input names no hook event, so an inherited `CLAUDE_PROJECT_DIR`
does not count.

**Rows.** `Item = namedtuple("Item", "id full short tiny flag", defaults=("",))`.
`short` is `full` when it is at most `SHORT_CHARS` (80) characters, and
otherwise its first 79 characters and `…`. `tiny` is `- <id>`, and `flag` is
for US5. `class Rows(str)` has the text of the count line followed by every
item's `full` line, and carries `count_line` and `items`, so every caller that
reads a section as text sees the full body.

**The row sections.** Each returns a `Rows` holding every open or active row and
never a finished one. With no database or no `asks` table, each returns
`no rows yet`, and nothing reads the packet.

| Section | Count line | `full` line |
| --- | --- | --- |
| `asks_section` | `<N> open, oldest first.` | today's, cut to 120 |
| `grants_section` | `<N> active, newest first.` | `- <grant_id> (<age> old): <action>: <scope>`, without `<action>: ` when it equals the id, cut to 140; `age` from `granted_at` |
| `queue_section` | `<N> pending or claimed, soonest expiry first.` | today's, cut to 170; `none pending` when there are none |
| `work_section` | `<N> open, latest first.` | today's, cut to 200 |

`grants_section` no longer reads superseded or revoked grants. `rows_body`,
`packet_asks`, `PACKET`, `away_log`, `AWAY_LOG` and the away-log section go.
`queue_section` keeps one connection. `main`'s cut at `MAX_CHARS` stays for US4
to replace.

**Summaries.** Each live summary states its full count and the command that
lists everything:
- **Floor.** Temporal is asked for `--limit 1000`, and the count reads `1000+`
  when the list reached it. The escalation and workflow lines say `showing 10 of
  <N>` or `showing 12 of <N>` when they list fewer, and a line follows:
  `- All running workflows: <ALL_WORKFLOWS>`, with `ALL_WORKFLOWS` =
  `eval "$(scripts/ergane-env.sh)" && ~/.temporalio/bin/temporal workflow list
  --namespace factory --query "ExecutionStatus='Running'"`.
- **Open PRs.** `gh pr list` is asked for `--limit 200`, and the count reads
  `200+` when the list reached it. The first line becomes `<N> open; all:
  <ALL_PRS>. Touched in the last 30 days, newest first:`, with `ALL_PRS` =
  `gh pr list --state open --limit 1000`.
- **Findings.** The first line ends `; all: <ALL_FINDINGS>`, with
  `ALL_FINDINGS` = `eval "$(scripts/ergane-env.sh)" && uv run ergane findings
  list`.
- **Specs.** The counts line ends `; all: <ALL_SPECS>`, with `ALL_SPECS` =
  `eval "$(scripts/ergane-env.sh)" && uv run ergane spec list specs`. The draft
  line reads `Draft, the last 15 of <N>:`.
- **Peer drops.** The section starts `<N> in the last 14 days, newest first;
  all: ls -lt <PEER_DROPS>`.

## US4 design

**Constants.**
- `HOOK_LIMIT_CHARS = 10000`, Claude Code's limit on one hook string.
- `INJECT_LIMIT_CHARS = 9500`, the most one string the brief prints may hold.
  The 500 characters of room cover the documented limit's unstated way of
  counting characters.
- `WARNING_LIMIT_CHARS = 800`, the most the warning may take.
- `CHARS_PER_TOKEN = 3.5`, and `DEADLINE_S = 35`.
- `BRIEF_NAME = "brief.md"`, `ROWS_NAME = "brief-rows.md"`, `BRIEF_DIR_NAME =
  "ergane-brief"`, `BRIEF_FALLBACK_ROOT = Path("/tmp")`,
  `BRIEF_FILE_MAX_AGE_S = 86400` and `BRIEF_FILE_PATTERN =
  re.compile(r"(brief|brief-rows)\.md|\.(brief|brief-rows)\.md\.[0-9]+\.tmp")`,
  the brief's four name forms, always applied with `fullmatch`. `BRIEF_FILE`
  and `ROWS_FILE` below mean `BRIEF_NAME` and `ROWS_NAME` in the folder the
  run opened, or, in text about a file not written, in the first folder
  `brief_dirs()` names. Nothing about a folder is worked out at import
  (decision 6).
- `PARTS = {"head": ("Operators", "Floor", "Wake daemon", "Bounds"), "rows":
  ("Open asks", "Grants", "Queued actions", "Work in progress"), "summaries":
  ("Peer drops", "Open PRs", "Findings", "Specs")}`, matched against section
  titles with `startswith`. US6 adds its section to `rows`.
- `MOVABLE = ("Specs", "Findings", "Open PRs", "Peer drops")`, in moving order.
  Operators, Floor, Wake and Bounds never move.

**The full brief, defined once.** The text the brief would print with no line
shortened, nothing moved and nothing listed elsewhere, built with no session
and no process (US6):
the title line `# Ergane operator brief, <central time>`, with no hook source,
the intro, every section, and the lines US5 puts under the title. It excludes
the warning, the notices and any line that names a session. Knob lines are
notices. The measure, `--sizes` and `BRIEF_FILE` all use it.

**Sections, parts and `--part`.** `section(title, build)` returns `Part`, a
`str` subclass whose text is today's `## <title>\n<body>\n` and which carries
`title` and `body`. `main` keeps its literal `section(...)` calls in today's
order. `--part head|rows|summaries` selects the sections a run prints, and
`section` skips building any section no run needs. A `head` run builds every
section, because it measures the full brief; `rows` builds the row sections;
`summaries` builds the four summaries. With no `--part` the brief prints every
section as one string, in today's order.

Each string starts with its own title line. Head keeps today's title, which
names the hook's source, and intro;
the others are `# Ergane operator brief, part 2 of 3: open rows` and `# Ergane
operator brief, part 3 of 3: live summaries`. Claude Code does not document the
order in which several strings are added, so each part names itself, and the
warning sits in the head part.

Under its title and intro, a head run adds the fixed line `This is part 1 of 3;
part 2 (open rows) and part 3 (live summaries) arrive as separate strings, and
a missing one means its hook failed.` No other run has it, and it is one of the
title lines `fit_brief` measures. Claude Code discards a string whose hook fails
or times out, so this line tells Claude that open rows exist when only the head
arrives.

**The measure and the warning.** In a head run or a whole run, `main` measures
the full brief in characters and in estimated tokens,
`math.ceil(chars / CHARS_PER_TOKEN)`, by section and by kind of row.
- **Knobs.** `ERGANE_BRIEF_WINDOW_TOKENS`, an integer from 1,000 to 10,000,000,
  default 500,000; `ERGANE_BRIEF_WARN_PERCENT`, a number above 0 and at most
  100, default 1. An invalid value adds the notice `Ignored <NAME>=<raw>:
  <rule>; using <default>.` under the title, and the default is used.
- **Trigger (decision 4).** The warning fires only when the estimated
  tokens pass the percent of the window. A brief longer than one hook string
  but under the percent gets no warning; the fit's notice reports that.
- **Where.** At the top of the head string, or of the one string. Claude Code
  does not document the order of several hooks' strings, so "the top" is the
  head string's top, not necessarily the first text Claude reads.
- **Text.** Lines directly under the title, the first starting `!! BRIEF SIZE
  WARNING:` and every one starting `!!`:

  ```
  !! BRIEF SIZE WARNING: the full brief is 21,400 characters, about 6,115 tokens: 1.22% of the 500,000-token window, over the 1% warning line (ERGANE_BRIEF_WARN_PERCENT).
  !! Largest sections: Open asks 9,100 characters (~2,600 tokens), Bounds 2,635 (~753), Work in progress 1,950 (~558), Findings 725 (~208), Grants 700 (~200).
  !! By kind of row: 71 asks 9,050 characters (~2,586 tokens), 9 grants 1,300 (~372), 0 queued 0 (~0), 9 work 1,900 (~543).
  ```

  The lines are built whole and cut at the last whole entry so that all of them
  take at most `WARNING_LIMIT_CHARS`.
- **It moves nothing.** A head or whole string is fitted against
  `INJECT_LIMIT_CHARS - WARNING_LIMIT_CHARS` (8,700) whether or not the warning
  fires, and the warning is added after the fit. What follows it is therefore
  the text the same rows give with no warning.

**Fitting.** `fit_brief(title, parts, limit, movable)` returns
`Fit(text, notice, moved, tier, listed)`. `title` is every line above the first
section except the warning: the title line, the intro, every notice, knob
notices included, and every line US5 and US6 put under the title, the session
line included. So `limit` covers the whole string but the warning, which has
its reserved 800. It tries these states in order and returns the first whose
text, notice included, is at most `limit`:
1. Everything at full length.
2. Every `Rows` item as `short`.
3. Every `Rows` item as `tiny`.
4. Move the sections named in `movable`, one more in each state. A moved part
   keeps its heading, and its body becomes `In <BRIEF_FILE> (<n> characters).`
   When no file is written, in a turn, with no usable folder or after a failed
   write, the body is instead `Not in this string; --sizes prints it.`
5. Leave out tiny lines, the last item of the last row section first, until the
   text fits. Each row section that lost lines ends `+ <k> more in <file>`,
   or, when no file is written, `+ <k> more, not in this string; --sizes
   prints them.`
6. Nothing fits, because the head sections alone are too long: the text is
   printed whole, and the notice says it is longer than one hook string and
   that Claude Code shows the first 2,000 characters of a longer one.

A head run uses `movable=()` and only states 1 and 6. A rows run fits against
9,500, uses `movable=()`, and its file is `ROWS_FILE`. A summaries run fits against 9,500
with states 1 and 6, because each summary lists a bounded number of lines. A
whole run uses `MOVABLE` and `BRIEF_FILE`.

**The write comes before states 4 to 6.** States 1 to 3 never write. When state
3 does not fit, a rows or whole run writes its file first, since the file holds
the full brief, or its row sections, and does not depend on the fit. It then
tries states 4 to 6 with the forms for a written file, or, when nothing was
written, with the forms for an unwritten one, the reason or OS error included.
So the fit always measures the text it prints.

From state 2 on, a plain notice follows the title (never `!!`, never `## `). It
states facts, for example:

```
Shortened to fit Claude Code's 10,000-character hook limit: row lines to ids; Specs and Findings moved. 3 rows are listed only in /run/user/1000/ergane-brief/brief.md (14,210 characters), which holds the whole brief with every line in full. What is only in that file is not in this context until the file is read. --sizes prints it: cd <checkout> && s="$(git show origin/ergane-buildout:operator/session-brief.py)" && python3 -I -c "$s" --checkout "$PWD" --sizes < /dev/null
```

Each clause appears only when it applies. Whenever a file was written, the
notice has the sentence `What is only in that file is not in this context until
the file is read.`: a fact, as the hooks docs ask, that tells the session the
rows it lacks are one read away.

**The files (decision 6, FR-022).** A rows or whole run writes its file when
state 3 does not fit, outside a turn; no other run writes one. A rows run
writes `ROWS_FILE`, the row sections of the full brief; a whole run writes
`BRIEF_FILE`, the full brief. States 4 and 5 name the file. State 6 names none,
because its string holds everything; a file written for it stays unnamed until
a cleanup removes it. Every file is built from the full brief, which
has no session, never from the string being injected. The files are plumbing
from the database to the session, which reads them; Bryan never opens or
manages them, and no text the brief prints asks him to. Each rule below is
stated here once.
- **Which runs touch the folders.** Head, rows and whole runs in hook mode that
  inject the brief, a turn's included, clean both folders, whether or not they
  write. Rows and whole runs also write their file when state 3 does not fit,
  outside a turn. A
  summaries run, `--text`, `--sizes` and a run that is not a member resolve no
  folder: they create, write and remove nothing. `--text` fits with the forms
  for an unwritten file. It resolves no folder because two preserved tests run
  it in-process with the caller's environment:
  `test_the_landed_source_can_build_the_sections_without_a_file` in
  `tests/test_281_us3_the_brief_reads_rows.py` and
  `test_the_landed_brief_has_operators_for_every_session_without_reading_ownership`
  in `tests/test_282_us2_a_turns_tools_are_closed.py`.
- **The two folders.** `brief_dirs()` returns them from the environment when it
  is called, and creates, opens and checks nothing:
  1. `$XDG_RUNTIME_DIR/ergane-brief`, only when `XDG_RUNTIME_DIR` is set to an
     absolute path;
  2. `BRIEF_FALLBACK_ROOT / f"ergane-brief-{os.getuid()}"`, which is exactly
     `/tmp/ergane-brief-<uid>`.

  Nothing else is ever used: not `tempfile.gettempdir()`, not `TMPDIR`, `TEMP`
  or `TMP`, not `/var/tmp` and not the current directory. `--sizes` and the
  in-turn notice name the first folder in the list.
- **Opening a folder.** `open_brief_dir(path, create)` returns an open
  descriptor for the folder, or the reason it cannot be used. In order:
  1. It opens the parent, `$XDG_RUNTIME_DIR` or `BRIEF_FALLBACK_ROOT`, with
     `os.O_RDONLY | os.O_DIRECTORY`, and checks it with `os.fstat`.
     `$XDG_RUNTIME_DIR` must be owned by this user with no group or other
     bits. `BRIEF_FALLBACK_ROOT` must be owned by root or this user and, when
     group or others may write it, have the sticky bit, as `/tmp` does.
  2. It refuses the folder when its `os.path.realpath` is, or is under, the
     real path of `$ERGANE_OPS_DIR` or of the checkout.
  3. Only with `create`, it runs `os.mkdir(name, 0o700, dir_fd=parent_fd)`,
     ignoring `FileExistsError`. Only a run about to write its file passes
     `create`. A run that only cleans skips a folder that does not exist, so it
     never creates one.
  4. It opens the folder once, `os.open(name, os.O_RDONLY | os.O_DIRECTORY |
     os.O_NOFOLLOW, dir_fd=parent_fd)`, and closes the parent. A symlink fails
     here.
  5. `private_folder(os.fstat(fd))` returns `''` for a directory owned by
     `os.getuid()` with no group or other bits, and otherwise the reason, such
     as `owned by uid 4242` or `mode 0755`. It is a module-level function, the
     one seam a test uses for another user's folder (trap 7).

  The writer tries the first folder, then the second. A folder refused at any
  step is left as it was. When neither can be used, no file is written, and
  the notice says `No brief file was written: <folder 1>: <reason>; <folder
  2>: <reason>.`
- **The write.** Every step goes through the folder's descriptor. The run opens
  `.<name>.<pid>.tmp` with `os.O_WRONLY | os.O_CREAT | os.O_EXCL |
  os.O_NOFOLLOW` and mode `0o600`, writes it, closes it, and `os.replace`s it
  onto `<name>` with `src_dir_fd` and `dst_dir_fd`. When any step fails, it
  removes the temporary file through the descriptor only when this run created
  it, never an entry its `O_EXCL` open found already there, and gives the
  failed-write notice. Both files are session-neutral, so concurrent
  sessions replace them with the same kind of text. A file the brief did not
  just write is never named as holding rows.
- **The cleanup.** After the string is printed and flushed, the run cleans each
  of the two folders that opens: the one it wrote through, by the descriptor it
  already holds, and any other by `open_brief_dir(path, create=False)`. Through
  the descriptor it lists the names with `os.listdir(fd)`. For each name that
  `BRIEF_FILE_PATTERN.fullmatch` accepts, other than the file this run just
  wrote, it reads `os.stat(name, dir_fd=fd, follow_symlinks=False)`, an
  `fstatat` on the descriptor, and runs
  `os.unlink(name, dir_fd=fd)` only when that shows a regular file whose
  `st_mtime` is more than `BRIEF_FILE_MAX_AGE_S` (24 hours) before `clock()`.
  It never recurses and never follows a symlink. Any error skips that entry,
  or the whole folder when opening or listing it fails, and nothing in the
  cleanup changes the printed string or the exit status. Every session start
  runs a head part, so a brief file outlives 24 hours only until the next
  session starts; a reboot also clears both folders on this host.
- **An accepted race.** `unlink` acts on a name. If a concurrent run's
  `os.replace` puts a fresh file at that name between this run's `os.stat` and
  its `unlink`, the fresh file is removed, and the writing run's notice names a
  file that is gone; its `--sizes` command still prints the rows. This needs a
  brief file more than 24 hours old and a concurrent writer in the same
  instant. It is accepted: build no rename-and-recheck.

With `ERGANE_TURN_DIR` set, no file is written. When the write
fails, the notice says `<file> could not be written: <error>. <k> rows and
<m> sections are not in this string.`; inside a turn, where the write is
skipped, it says `<file> not written inside a turn.` in place of the error;
with `--text`, which writes nothing, it says `<file> not written by --text.`
in place of the error; with no usable folder, the `No brief file was written`
sentence takes the place of the first sentence. Each keeps the counts and
gives the `--sizes` command.

**The deadline.** `main` sets a module-level deadline `DEADLINE_S` seconds
ahead. `run` uses the smaller of its own timeout and the time left. It raises
`TimeoutError("the brief's 35-second deadline passed")` when none is left, and
also when the command times out while the time left was the smaller limit,
instead of `subprocess.TimeoutExpired`. `section` reports either as
`unavailable:`. The hook's timeout is 45 seconds, so the
output is always printed before Claude Code would discard it.

**The Wake count (FR-021).** `wake_daemon` keeps its 700 characters and
`wake_lines` its five events, but nothing leaves the section uncounted. It
counts the deadline and needs-judgment events in `events`; when that is more
than it lists, or when the 700 characters leave lines out, its last line is
`+ <k> more events; all: sqlite3 -readonly <path> "SELECT * FROM events
ORDER BY rowid DESC"`, where `<path>` is the database path the section was
given, which a test may pass in place of `WAKE_DB`, printed as given and never
resolved. The lines above it are fitted to
700 less that line by dropping event lines first, oldest first, and never a
non-event line: the STALE line, the last-wake line, `Last 24 h` and the Turns
line always stay, and every event dropped is counted. Those four and the
count line can pass 700: without the outcome and the path they take about
536 characters, so a 200-character outcome and a 300-character Turns line
pass it, and so does a long path. When they alone do not fit, each cut is
computed once, never found by a loop:
1. the last wake's outcome is cut to the room left, ending `…`;
2. when the section still passes 700 with the outcome at `…`, the Turns line
   is cut from its end to the room left, ending `…`;
3. the count line is never cut. A section still over 700 with both cut to
   `…`, which takes a database path of more than about 450 characters, is
   printed as it is.

In production the path is about 50 characters, so only a test or a long
`ERGANE_OPS_DIR` reaches step 2. The tests pass a short relative path,
`wake.db` after `monkeypatch.chdir(tmp_path)`, so their 700 characters do not
depend on the worktree's depth (trap 2), and reach step 2 with a relative path
of about 210 characters, a 200-character folder name under `tmp_path`.
This changes three of spec 280's tests,
`tests/test_280_us3_the_brief_shows_the_wake.py:88`,
`tests/test_280_us3_the_brief_shows_the_wake.py:110` and
`tests/test_280_us3_the_brief_shows_the_wake.py:174`, each of which asserts
exact event lines with nothing after them. Bryan's "no hidden cap" justifies
it. Events still list newest first; the count line is added, and with a long
path fewer events may fit beside it, so each test asserts the rule, not a fixed
number.

**Output.** In hook mode the JSON is as today, with `additionalContext` the
fitted string. `systemMessage` is `Ergane operator brief loaded (<n> chars)`,
followed by `; part <name>`, `; SIZE WARNING` and `; shortened` when they
apply. `--text` prints the fitted string, with the forms for an unwritten
file; it creates, writes and removes nothing.
US4 also corrects the module docstring, which says nothing in the brief writes.

## US5 design

**Knobs.** `ERGANE_BRIEF_STALE_ASK_DAYS` (default 7),
`ERGANE_BRIEF_STALE_GRANT_DAYS` (14) and `ERGANE_BRIEF_STALE_WORK_DAYS` (3),
integers from 1 to 365, read and reported as US4 reads its knobs.

**Reading the lifecycle.** When `row_lifecycle` exists, the asks, grants and
work sections left-join it on kind and id, in the connection they already open,
for `review_after` and `done_when`. Without it every such field is absent.

**Flags.** Each is set in an item's `flag` and written straight after the id in
`full` and `short`.

| Flag | When | Label | `tiny` |
| --- | --- | --- | --- |
| done | a grant or work row whose `done_when` a live read finds true | `DONE — close it` | `- <id> DONE` |
| stale | not done, not kept, and strictly older than its threshold: an ask by `asked_at`, a grant by `granted_at`, work by `touched_at` | `STALE — close or keep` | `- <id> STALE` |
| kept | `review_after` later than now | `kept to <Mon D>` | `- <id>` |

Within a section, done items come first, then stale ones, then the rest, each
group in the section's order.

**The done check (decision 3).** `done_checks(conditions)` reads each
distinct condition once per build, through `run` with a timeout of the smaller
of 5 seconds (`DONE_READ_TIMEOUT_S`) and what is left of the build's done
budget, so one read that hangs costs at most 5 seconds and counts as not read,
and the deadline still applies:
- an epic: `temporal workflow describe -w <E> --namespace factory -o json` with
  the env script, as `describe` does. Only when `workflowExecutionInfo.status`
  is `WORKFLOW_EXECUTION_STATUS_COMPLETED`, a second read, `temporal workflow
  result -w <E> --namespace factory -o json`, whose top-level `result` holds the
  run's return value. Done only when `result.epic_state` is `COMPLETED`, the
  wake's rule for `epic_completed` in `_ended_event`. A killed epic's execution
  also completes, and its result says `KILLED` (the run returns
  `epic_status()`), so it is not done. The result is read rather than the
  `epic_status` query because a query on a closed workflow needs a worker of
  the epic's pinned version, and each redeploy retires one: on 2026-12-09 a
  query on epics pinned to `747885d4` gave no answer in 25 seconds, while
  `workflow result` answered at once with no worker. A running epic is never
  asked for its result, which would wait for it to end;
- a pull request: `gh pr view <N> --json state`; done when `state` is `MERGED`;
- a spec: `git show origin/ergane-buildout:specs/<D>/spec.md`; done when its
  frontmatter says `state: landed`.

At most `DONE_CHECKS_LIMIT = 20` conditions are read per build, and all of a
build's done reads share one budget, `DONE_CHECKS_BUDGET_S = 10` seconds in
total. Once the budget is spent, every condition left counts as not read, so
the done checks never take more than 10 of the 35 seconds and the summaries
after them still run. A condition that fails to read, is past the limit, or
is left when the budget is spent, leaves its row as it was, and the section
ends `<k> done checks could not be read.` `done_checks` catches every
exception a read raises, the deadline's `TimeoutError` included, and counts
that condition as not read, so a late read never makes a whole Grants or Work
section `unavailable:`. The brief never writes the database.

**`attention_lines`.** Under the title, in head and whole runs, after any knob
line: when anything is done or stale, `<d> done and <s> stale items lead their
sections. They are closed or kept on Bryan's word: rows.py answer, close-grant
or close-work closes one; rows.py keep --kind <ask|grant|work> --id <id>
--until <UTC time> --note <why> keeps it.` The line is part of the full brief.
With `ERGANE_TURN_DIR` set, the line stops after its first sentence: a turn's
template allows only `ask`, `work` and `close-work`, so it names no verb.

**The warning gains the stale list.** `!! Stale, could be closed: asks a1, a2;
grants g1; work w1.`, cut at the last whole id with `and <k> more` so that the
warning stays within `WARNING_LIMIT_CHARS`.

## US6 design

**`prompts_section`**, titled `Unreconciled prompts`. It takes `(db_path=None,
now=None, session_id=None, process=None)`; `session_id` defaults to the module
global `SESSION_ID`, which `main` sets from the hook's input, and `process` to
`SESSION_PROCESS`. `main` lists
`section("Unreconciled prompts", prompts_section)` after `Work in progress`, and
`PARTS["rows"]` gains it.
- **Its count line.** `<N> not reconciled, in <S> session(s), oldest first.`
- **Its lines.** One item per session, ordered by its oldest unreconciled
  prompt: `- <session_id> (<state>): <n> prompt(s), #<k1>, #<k2>; transcript
  <path>; reopen: claude --resume <session_id>`. More than five numbers are
  written `#<first> to #<last>`. No reconciled prompt is counted.
- **This session's process.** In hook mode with a `session_id`, `main` sets
  `SESSION_PROCESS` from `session_process()`, a module-level function that
  returns `(<this host>, os.getppid(), <boot id>:<start time>)`, read from
  `/proc` as `session-hook.py` reads its `--start`, or `None` when `/proc`
  cannot be read. The hook command
  `exec`s Python, so the parent is the Claude Code process that runs this
  session, the same process `session-hook.py` records. `SESSION_PROCESS` stays
  `None` in a turn, with `--text` and `--sizes`, and when `/proc` cannot be
  read.
- **Its state.** `this session` when the id is `session_id`; `ended
  (<end_reason>)` when `ended_at` is set; then, when `holder_host` is this host
  and `holder_pid` and `holder_start` are known, `gone` if any of these holds:
  - the pid is not alive;
  - its current `<boot id>:<start time>` differs from `holder_start`: a reused
    pid, or one from before a reboot;
  - `(holder_host, holder_pid, holder_start)` equals `process`: this session
    now holds that process. After `/clear`, `/resume` or a fork, the session
    that was switched away from is still recorded with the process, and this
    session has no row yet when its brief is built, so the next rule cannot
    see it;
  - another session on this host has the same `holder_pid` and `holder_start`
    and a later `last_seen_at`: `/clear` or interactive `/resume` ended it
    inside the same Claude Code process, and its `session-end` write failed.

  Otherwise it is `paused` if `paused` is 1, and `running` if not. A session
  on another host, or with no pid or start known, is `last seen <age> ago`. The brief copies `alive` from
  `rows.py` and reads `/proc` itself (trap 6). A test replaces
  `session_process` in the exec'd namespace, as it replaces `private_folder`,
  or passes `process` to `prompts_section`; trap 7's loader replaces it with
  one that returns `None` by default, so no test reads the real parent.
- **Stopped.** A session is stopped when it ended, is gone, or, with no pid or
  host known here, was last seen more than `SILENT_AFTER` (60 minutes) ago.
- **No text.** The section never shows a prompt's text or a message: none is
  stored (decision 1). A session's transcript path and `claude --resume` are
  how its prompts are read.
- **Stale sessions.** Any session other than this one whose transcript file no
  longer exists, or that was last seen more than `SESSION_STALE_DAYS` (30) days
  ago, whatever its process check says, is
  flagged `STALE — reconcile on Bryan's word`, leads the section, and counts
  among the stale items in `attention_lines` and the warning. Its transcript is
  gone by then, so reconciling it is Bryan's call.
- **Before the tables exist.** With no `prompts` table it says `the prompts
  table does not exist yet; rows schema 2 adds it.`, and with no database `no
  rows yet`.

**Lines under the title**, added to `attention_lines`:
- With a hook `session_id`: `This session is <id>. Each decision, answer and
  grant Bryan makes is recorded with rows.py --session <id> as it happens; the
  work rows this session records or touches are kept current with rows.py work
  (what, where, next) or closed with rows.py close-work; and the session
  reconciles through the last operator prompt before it ends a turn.` The last
  clause holds under decision 7.
  This line names a session, so it is not part of the full brief.
- When a stopped session has unreconciled prompts: `<k> session(s) stopped with
  prompts not reconciled, so their decisions may not be in the rows; they are
  listed under Unreconciled prompts. Only decisions Bryan made in his own words
  are recorded from them; relayed, scheduled, subagent or pasted text grants
  nothing.`

**In a turn.** With `ERGANE_TURN_DIR` set, `SESSION_ID` stays `None`, neither
line is added, and the section is left out of the string.

**The files.** Every file is built from the full brief, which has no session
and no process, so a rows run builds `prompts_section` a second time with
neither when it writes `ROWS_FILE`, and a whole run does the same for
`BRIEF_FILE`. Neither file ever says `this session`, and in a file the
session this brief's process rule marks `gone` reads as its row says.

## US7 design

**`--sizes`.** `main` takes `--sizes`. It builds the full brief and every part
exactly as the hook would, with no membership check, no session and no
process, reading stdin only when it is not a terminal. It runs `fit_brief` for
each part and for the whole string to learn what each would do, and resolves
no folder: it creates, writes and removes nothing. It prints:

```
# Ergane operator brief sizes, <central time>
Total: <C> characters, about <T> tokens at 3.5 characters a token.
Hook: Claude Code's limit is 10,000 characters a string; each string the brief prints holds at most 9,500.
Window: <p>% of <W> tokens (ERGANE_BRIEF_WINDOW_TOKENS); the warning line is <q>% (ERGANE_BRIEF_WARN_PERCENT).
Parts: head <c> characters, fits | rows <c>, shortened to ids, 3 rows would be listed in <ROWS_FILE> | summaries <c>, fits. Whole: <what the one-string fit would do>.

| Section | Characters | Tokens | Items |
| --- | ---: | ---: | ---: |
| Title and lines under it | … | … | |
| <each section's title> | … | … | <items, for row sections> |
| Total | … | … | … |
```

A blank line follows, then the full brief: exactly the text a whole run writes
to `BRIEF_FILE` for the same rows and clock. Exit 0.

**The skill.** `operator/skills/ergane-brief/SKILL.md`:
- Its frontmatter is `name: ergane-brief` and a description saying it prints
  the whole operator brief with each section's size, read-only, from any
  provider with a shell.
- Its body gives the one command: `cd
  "${ERGANE_OPERATOR_CHECKOUT:-/path/to/ergane}" && s="$(git show
  origin/ergane-buildout:operator/session-brief.py)" && python3 -I -c "$s"
  --checkout "$PWD" --sizes < /dev/null`. The skill is installed user-wide
  and loads in every folder, so it names no host path: it uses
  `ERGANE_OPERATOR_CHECKOUT` when that is set, and otherwise the README's
  `/path/to/ergane` convention, saying to replace `/path/to/ergane` with the
  operator checkout. The `s=… &&` guard makes a failed `git show` fail the
  command, rather than run an empty program that prints nothing and exits 0.
- It says to print the size table, everything through the `| Total` row,
  unchanged. A brief that fires the warning is at least 17,500 characters, and
  a tool may show only the start of a long output, so when the output is longer
  than the tool shows, the skill gives Bryan the same command to run himself
  (in Claude Code, prefixed `!`). It changes no row and no file because of it,
  and names no tool that only one provider has.

**Why the skill is not in `.agents/skills`.** Codex reads the repository's
`.agents/skills` and Claude Code its `.claude/skills`, but both are the packaged
skill roots. `source_inventory` (`factory/cli/skills.py:428`) refuses an
undeclared directory there, and declaring it would ship an operator-checkout
skill to every `ergane skills install`. The skill therefore lives under
`operator/`, and installing it is an Operator step: copy the landed `SKILL.md`
to `~/.agents/skills/ergane-brief/`, which Codex reads, and link
`~/.claude/skills/ergane-brief` to `../../.agents/skills/ergane-brief`, which
Claude Code reads, the alias convention `ergane skills install` already uses.

**The README.** US7:
- changes the brief's file-list entry to name its parts and the unreconciled
  prompts instead of the away-log, keeping the phrase `the operators, the
  floor`, which `tests/test_282_us2_a_turns_tools_are_closed.py` asserts, and
  adds the skill;
- in `## What stays outside git`, replaces "The brief reads them and never
  writes them." with a sentence saying the brief reads the seat's drops, no
  longer reads the packet or the away-log, and writes nothing there, its two
  files being ephemeral, in a temporary folder;
- removes, from `## Rows`, "with counts showing how many fit" and the sentence
  saying the asks section falls back to the packet;
- in `## Hooking it up`, shows three `SessionStart` entries running the landed
  brief with `--part head`, `--part rows` and `--part summaries`, each with the
  matcher `startup|resume|clear|compact|fork` and a 45-second timeout, and says the one entry without `--part` still works as one
  string until the Operator rewires it;
- in `## Limits`, adds that a Codex operator can print the brief with
  `--sizes`;
- adds `## The brief's size`, which says the warning sits at the top of the
  head string and that Claude Code does not document which of several strings
  Claude reads first, and gives the two limits, the parts, the two files with
  their two temporary folders, `$XDG_RUNTIME_DIR/ergane-brief` and
  `/tmp/ergane-brief-<uid>`, their mode, and the cleanup of files older than 24
  hours at each session start, the fitting order and the notice, the warning and its knobs with
  their defaults, the token estimate, the stale knobs, `rows.py keep` on Bryan's
  word, `--sizes`, and the skill's install as an Operator step. It shows the
  knobs set in the hook command, as `exec env ERGANE_BRIEF_WINDOW_TOKENS=500000
  ERGANE_BRIEF_WARN_PERCENT=1 python3 -I -c "$s" --checkout "$PWD" --part
  head`, and contains these sentences word for word:
  - `Nothing is hidden or dropped because of the warning.`
  - `Each string the brief prints holds at most 9,500 characters, under Claude Code's limit of 10,000.`
  - `A stale item is closed or kept on Bryan's word.`
  - `Installing the skill is an Operator step.`
  - `The brief's two files are temporary plumbing from the database to the session, which reads them; Bryan never opens or manages them.`

## Writes

- **US1**: `operator/rows.py`; `tests/test_285_us1_rows_keep_their_time_session_and_review.py`; `tests/test_281_us1_asks_grants_and_work_are_rows.py`; `specs/285-operator-state-stays-current-between-sessions/artifacts/us1-evidence.md`
- **US2**: `operator/rows.py`; `operator/session-hook.py`; `operator/README.md`; `tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py`; `specs/285-operator-state-stays-current-between-sessions/artifacts/us2-evidence.md`
- **US3**: `operator/session-brief.py`; `tests/test_285_us3_every_open_row_has_one_line.py`; `tests/test_281_us3_the_brief_reads_rows.py`; `tests/test_282_us2_a_turns_tools_are_closed.py`; `specs/285-operator-state-stays-current-between-sessions/artifacts/us3-evidence.md`
- **US4**: `operator/session-brief.py`; `tests/test_285_us4_the_brief_fits_the_hook_and_warns.py`; `tests/test_281_us3_the_brief_reads_rows.py`; `tests/test_280_us3_the_brief_shows_the_wake.py`; `tests/test_282_us2_a_turns_tools_are_closed.py`; `specs/285-operator-state-stays-current-between-sessions/artifacts/us4-evidence.md`
- **US5**: `operator/session-brief.py`; `tests/test_285_us5_stale_and_done_items_come_first.py`; `specs/285-operator-state-stays-current-between-sessions/artifacts/us5-evidence.md`
- **US6**: `operator/session-brief.py`; `tests/test_285_us6_unreconciled_sessions_are_listed.py`; `specs/285-operator-state-stays-current-between-sessions/artifacts/us6-evidence.md`
- **US7**: `operator/session-brief.py`; `operator/skills/ergane-brief/SKILL.md`; `operator/README.md`; `tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py`; `specs/285-operator-state-stays-current-between-sessions/artifacts/us7-evidence.md`

Any other path needs refinement first. No story writes `operator/bounds.yaml`,
`CLAUDE.md`, any `.claude/` file, `operator/turn-settings.json`,
`operator/act.py`, `operator/turns.py`, `operator/wake.py`, or anything under
`factory/` or `.agents/`.

## Named traps

1. **Rename no test.** A module's hosted timing hint is keyed by its test node
   ids. Where a test's behaviour changes, change its body and keep its name,
   with a one-line comment saying what it checks since 285. Do not refresh
   `scripts/ci_evidence/hosted-timings.json`; a timing file written by a builder
   is invented evidence.
2. **Run pytest with the temp-folder recipe.** Leftover pytest folders have
   exhausted `/tmp`'s inodes four times. Run every pytest command as
   `mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run
   pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base"
   <modules>`. `.factory-tmp/` is ignored by git. Keep `--basetemp` inside
   `TMPDIR`. This puts every `tmp_path` inside your worktree, while the declared
   gate puts it under `/tmp`; a folder inside the checkout is never the
   checkout, so `tests/test_operator_bounds.py` gets the same answer under both.
   A `tmp_path` path is about 90 characters longer under this recipe than under
   the gate, so no assertion may depend on its length: the Wake tests pass
   `wake.db` after `monkeypatch.chdir(tmp_path)` (US4-S8).
3. **Never touch the real ops directory.** Every test sets `ERGANE_OPS_DIR` to a
   temporary folder, for itself and every subprocess. Prove the migration only on
   a database the test builds. Never copy or open the live `operator.db`;
   migrating it is the Operator's release step.
4. **The schema-1 DDL has one source (US1, US5, US6).** Before editing
   `rows.py`, paste `ROWS_SCHEMA` from your base into US1's test module as
   `SCHEMA_1_DDL`, byte for byte. US5 and US6 build schema-1 databases from that
   constant, loading US1's module by path; never from `rows.py`, which is schema
   2 by then.
5. **Add tables, never columns (US1).** No schema-1 table may change.
6. **`rows.py`, `session-hook.py` and the brief stay standard library only, and
   run as `-c` source.** None may use `__file__` or import a sibling: under `-I`
   the script's folder is not on `sys.path`. The brief copies `alive`; `rows.py`
   writes the three `--done-when` forms itself.
7. **The brief's files and folders (US3 to US7).** The brief opens
   `operator.db` read-only, always. It writes only `BRIEF_FILE` or
   `ROWS_FILE`, only when state 3 does not fit and never in a turn, and its
   cleanup removes only brief files older than 24 hours, in the two folders
   `brief_dirs()` names (FR-022). Every head, rows or whole run that injects
   the brief cleans those folders, so a test that only builds a brief through
   `main()` reaches them too. No test may create, write or remove anything in
   the real brief folders, `/run/user/<uid>/ergane-brief` and
   `/tmp/ergane-brief-<uid>`.
   - Every 285 test module that execs the brief, from US3 on, has an autouse
     fixture that sets `XDG_RUNTIME_DIR` to `tmp_path / "run"`, made mode
     0700, and `ERGANE_OPS_DIR` to `tmp_path / "ops"`. It loads the brief
     through one loader, which sets `BRIEF_FALLBACK_ROOT` to `tmp_path /
     "tmp"`, made mode 0700, and replaces `session_process` with a function
     that returns `None` unless the test gives its own, in every namespace it
     execs. US3's loader sets both although US4 and US6 add them, so US3's
     module passes unedited after US4 and US6.
   - A test names `tmp_path / "checkout"` as the checkout, never the
     repository. Under trap 2's recipe `tmp_path` is inside your worktree, so
     a test that named the worktree as the checkout would find both folders
     refused under the development command but not under the gate.
   - A brief run as a subprocess is never a member run (trap 15), so it
     resolves no folder. `--text` and `--sizes` resolve none either, which
     keeps the two preserved tests that run `--text` in-process with the
     caller's environment away from the real folders.
   - A test of the owner rule builds an `os.stat_result` with another
     `st_uid` and passes it to `private_folder`, and replaces
     `private_folder` in the exec'd namespace to make a folder read as another
     user's. No test chowns a file or patches `os.getuid`, which would also
     change the fallback folder's name.
   - A cleanup test sets each file's mtime with `os.utime(...,
     follow_symlinks=False)` relative to the fixed clock (trap 14).
8. **Keep the section calls literal (US3 to US6).** Two preserved tests find
   `section("Floor", floor)`, `section("Wake daemon (dry-run)", wake_daemon)`,
   `section(f"Bounds`, `section("Open asks", asks_section)`, `section("Grants",
   grants_section)`, `section("Queued actions", queue_section)`, `section("Work
   in progress", work_section)` and `section("Peer drops` in `main`'s source, in
   that order. `## Operators` must stay the first `## ` heading of a whole
   string: no line under a title starts with `## `.
9. **`queue_section` opens one connection, and `pending_due` keeps its rule.**
   `tests/test_282_us4_a_queued_action_runs_once.py` asserts both, unedited. No
   story changes `pending_due`.
10. **No prompt text, anywhere (US1, US2, US6).** Bryan declined storing it
    (decision 1). No table has a column for a prompt's text or a session's
    last message, no verb takes one, and the hook never reads the input's
    `prompt` or `last_assistant_message` field and has no switch to store
    them. US2-S1 sends a prompt of `--help me\nland #994` and asserts that
    neither `--help me` nor `land #994` is in the database's dump.
11. **`UserPromptSubmit` never blocks (US2).** Exit 2 blocks and discards
    Bryan's prompt. Never exit 2. When the prompt cannot be recorded, for
    any reason including an exception, exit 0 and print the not-recorded
    `additionalContext`.
12. **Block a stop once (US2).** Never block when `stop_hook_active` is true.
    `Stop` does not run when Bryan interrupts a turn, and `SessionEnd` may not
    run when a session is killed; the brief's `Unreconciled prompts` section is
    the backstop for both. Never read the transcript; its format is internal.
13. **284's test file (US4).** `tests/test_280_us3_the_brief_shows_the_wake.py`
    is spec 284's, and 284 is landed at your base. US4 changes only the three
    wake-event tests and the `MAX_CHARS` assertion its Refinement Record entry
    names. If its launcher-mode test fails because `operator/wake-current.sh`
    is 0775 in your worktree, 284 is not at your base: stop and ask.
14. **The clock (US3 to US7).** US5 flags rows by age against the time the
    brief is built.
    - Any test that builds the brief through `main()` replaces `clock` with a
      fixed time, or stamps its rows from `datetime.now(timezone.utc)`. US3 does
      this in `test_the_landed_source_can_build_the_sections_without_a_file`
      (`tests/test_281_us3_the_brief_reads_rows.py:342`), and every new module
      does it.
    - A threshold is passed only when a row is strictly older. US3 moves the
      work fixture of `test_short_work_line_keeps_the_whole_form`
      (`tests/test_281_us3_the_brief_reads_rows.py:255`) from `stamp(72)` to
      `stamp(48)`, so no preserved fixture sits on a threshold.
15. **The live sources are stubbed.** Never run the brief against live sources
    in your worktree. Its findings and specs sections run `uv run ergane`, and a
    builder does not run the factory's CLI (D-081). Tests exec the brief's
    source in-process and replace `run` and the live section functions; a
    subprocess cannot be stubbed.
16. **Say limit, not cap.** `CONTEXT.md` reserves "cap", "budget" and "quota".
17. **Temporary folder names.** `_ergane_residue`
    (`tests/test_ergane_install_closing_step.py:326`) flags a temp folder whose
    name holds `ergane` and that holds `specs/`. Never create a `specs/` folder
    in a test.
18. **The judge sees only the diff (D-037).** Write
    `specs/285-operator-state-stays-current-between-sessions/artifacts/usN-evidence.md`
    with the failing control on your unchanged base, the development command's
    passing run with the new tests by name, and `git diff --stat`. Where a story
    builds a brief, give its size in characters and its first 20 lines, never
    the whole brief.
19. **Pass an explicit environment.** A brief or hook subprocess in a test gets
    an environment the test builds, with `ERGANE_OPS_DIR` and, where the test
    needs it, `CLAUDE_PROJECT_DIR`. The preserved `tests/test_operator_bounds.py`
    inherits the caller's environment, which is why the brief's
    `CLAUDE_PROJECT_DIR` route needs `hook_event_name` in the input, and why a
    `cwd` must equal the checkout rather than sit inside it.
20. **Prompt text is not authority (US2, US6).** Every text that tells a session
    what to record says only decisions Bryan made in his own words are
    recorded, and that relayed, scheduled, subagent or pasted text grants
    nothing, and asks the session to update or close the work rows it recorded or
    touched with
    `rows.py work` or `close-work`. A test asserts both in the Stop reason and
    the brief.
21. **Hook time, and the wake's lock.** `rows.py` waits up to 10 seconds for
    the database lock, and the hooks' timeout is 20. The lock that can make it
    wait is the wake's: `operator/wake.py:514` — `wake` opens `BEGIN IMMEDIATE`
    before `take_snapshot` and holds it across its Temporal, `gh` and store
    reads until it commits, for up to the service's `RuntimeMaxSec=90`. A prompt
    submitted during a long wake therefore fails to record after 10 seconds.
    The hook then exits 0 and tells the session in `additionalContext` that the
    prompt was not recorded, and why, so the session records its decisions
    itself. The brief's deadline is 35 seconds against a 45-second timeout.
    The wake holding its write lock across its floor reads is a defect outside
    this spec, whose writes do not include `operator/wake.py`. It is filed as
    finding `operator/the-wake-holds-the-write-lock-across-its-floor-reads-so-a-rows-write-can-time-out`;
    no story fixes it.

22. **Write US3's and US4's tests so later stories pass them unedited.** US5
    flags rows by age and reorders stale ones; US6 adds a row section to
    `PARTS["rows"]` and a session line under the title. US5 and US6 may not edit
    `tests/test_285_us3_every_open_row_has_one_line.py` or
    `tests/test_285_us4_the_brief_fits_the_hook_and_warns.py`, so in those
    modules:
    - stamp every fixture row less than 24 hours before the fixed clock;
    - assert `PARTS` and section lists by inclusion, never by equality;
    - build without a hook `session_id` unless the test is about it;
    - load the brief through trap 7's loader and fixture.

## Bryan's answers (2026-12-09)

These were Bryan's calls. Each question below keeps the draft's default and the
reasoning put to him, followed by his answer. He answered all seven on
2026-12-09: the default for questions 1 to 5 and 7, and yes on a condition for
question 6. The requirements cite each as "decision N".

1. **Is a prompt's text stored?** Default: no. A prompt record holds the
   session, the time and Claude Code's `prompt_id`; the brief lists each session
   with prompts not reconciled, its transcript path and `claude --resume
   <session_id>`. Reason: the transcript already holds the text, at mode 0600 and
   for 30 days, and storing a second copy widens who can read it. The
   alternative, `--store-text` on the hook, stores the prompt and the session's
   last message, so the next session can recover a decision after a crash
   without reading the transcript's internal format. Against it: privacy (the
   database is mode 0644 under a 0775 folder, and the text reaches later
   sessions through the brief), secrets (a pasted secret is stored verbatim, and
   the brief injects up to 200 characters of each text into every later
   operator session, whose transcript saves the injected text again, so each
   session adds a copy), authority (the text includes relayed, scheduled,
   subagent and pasted messages, so it is labelled not authority), and growth.
   Spec 205's `ContextStore` (`factory/operator/context_store.py:79`) stores
   sessions and captured messages with provenance and excludes protected
   content, but it is not reused: it imports the `factory` package, while every
   `operator/` script is standard library only and runs as `-c` source from
   `git show`, and it is not wired on this host.

   **Bryan's answer (2026-12-09):** the draft's default. The `--store-text`
   alternative is declined, and nothing of it is built.
2. **How long are prompt records kept?** Default: a reconciled prompt is removed
   30 days after it was reconciled, and a session with no prompts left 30 days
   after it was last seen; an unreconciled prompt is kept until it is
   reconciled. Reason: after 30 days the transcript it points to is gone by
   default. The alternatives are to keep everything (`PROMPT_KEEP_DAYS = None`)
   or to keep them a different number of days (another value of the constant).
   FR-006 and US2-S9 carry the default.

   **Bryan's answer (2026-12-09):** the draft's default.
3. **What does the done check read?** Default: live reads beside the brief's
   own, each with a 5-second timeout: `temporal workflow describe`, then
   `temporal workflow result` once it has completed, for an epic; `gh pr view`
   for a pull request; and the spec's frontmatter on `origin/ergane-buildout`. Reason: the
   wake's events, the other source, do not exist on this host, because its timer
   is not installed. The alternative is the wake's events, alone or as well,
   which needs the timer.

   **Bryan's answer (2026-12-09):** the draft's default.
4. **What fires the size warning?** Default: only the estimated tokens passing
   `ERGANE_BRIEF_WARN_PERCENT` (1) of `ERGANE_BRIEF_WINDOW_TOKENS` (500,000), at
   3.5 characters a token. Reason: that is the trigger Bryan named; 500,000
   tokens is the operator sessions' auto-compact window, and 1% is about 17,500
   characters, nearly twice today's brief. The warning sits at the top of the
   head string; Claude Code does not document the order of several hooks'
   strings. The alternative is to also warn when the brief no longer fits one
   hook string, which today's rows reach within days.

   **Bryan's answer (2026-12-09):** the draft's default.
5. **Does writing a row reconcile a session?** Default: no; only `rows.py
   reconcile` does. Reason: one row proves one thing was recorded, not
   everything the session's prompts held. Its cost: a stop blocked once on each
   turn that has a prompt not reconciled, which is one more request, including
   turns started by `/loop`, a scheduled task or a subagent's report. The
   alternative treats any row written with `--session` as reconciling that
   session's earlier prompts.

   **Bryan's answer (2026-12-09):** the draft's default.

6. **May the brief write two derived files?** Default: yes, as a last resort.
   `~/ergane-ops/operator/brief.md` and `brief-rows.md` (a folder replaced by
   his answer below) are written only when
   rows do not fit as ids or a whole brief moves its summaries, at mode 0600,
   session-neutral, rebuilt by each run and named only by the run that wrote
   them. Reason: they are derived from the rows, not handed from one session to
   the next, and they keep every row line reachable in the session. The
   alternative writes no file: rows that do not fit are left out of the string,
   and the notice gives their count and the `--sizes` command that prints them.

   **Bryan's answer (2026-12-09):** yes, on a condition, in his words:
   - "for further clarification. if its more efficient for you to pass via a temp handoff file from db to session tahts fine, i dont want to have to use them myself"
   - "as long as its in a temp directory and is an ephemeral file"

   So the files no longer live under `~/ergane-ops/operator/`, and they are
   no longer kept until replaced. Each is an ephemeral file in a private
   temporary folder, `$XDG_RUNTIME_DIR/ergane-brief` or exactly
   `/tmp/ergane-brief-<uid>`, and every head, rows or whole run at a session
   start removes both folders' brief files older than 24 hours, so a file outlives 24 hours
   only until the next session starts (FR-022, US4-S4, US4-S9). They are
   plumbing from the database to the session, which reads them; Bryan never
   opens or manages them. The rest of the default stays: last resort only,
   no session lines, and named only by the run that wrote them.

7. **Is every prompt recorded, or only the hooks Bryan named?** Bryan named
   "SessionEnd and Stop hooks as a backstop"; the draft adds a third,
   `UserPromptSubmit`.
   - **Default: record every prompt with `UserPromptSubmit`.** Per prompt: one
     `rows.py` write (about 0.02 seconds, up to 10 more when the wake holds the
     lock) and one line of about 60 characters in the context. Per turn with a
     prompt not reconciled: one blocked stop, one more model request, unless the
     session reconciled first. That includes `/loop`, scheduled and subagent
     turns. Crash coverage: every submitted prompt has a row before the model
     reads it, so a session killed at any point, interrupted, or ended by an API
     error (`StopFailure`, which no `Stop` hook sees) leaves countable prompts
     that the next brief lists with their numbers.
   - **Alternative: only `Stop` and `SessionEnd`.** No per-prompt write and no
     per-prompt line. `Stop` records the session and blocks once while no
     reconcile mark follows its previous stop, so the per-turn cost is about the
     same. The brief lists sessions that ended without a reconcile since their
     last stop, and recovery uses `claude -p --resume <session-id>`. Crash
     coverage is narrower: a turn killed, interrupted or ended by an API error
     after the last `Stop` leaves no trace of its prompts, and a session that
     dies in its first turn leaves no row at all.
   - Under the alternative, the `prompts` table, the `prompt` and `reconcile`
     verbs' prompt numbers, US2-S1, US2-S9 and US6's per-prompt listing give
     way to a per-stop mark; the hook script, the sessions table and the
     liveness rules stay.

   **Bryan's answer (2026-12-09):** the draft's default.

**Other defaults the draft chose**, which Bryan may change without a new
question:
- stale after 7 days for an ask, 14 for a grant and 3 for work, and 30 for any
  session other than this one;
- 9,500 characters a string, and 5 seconds a done read;
- the Wake section's 700 characters and five events, now with a count of the
  rest;
- the skill under `operator/` with an Operator install;
- no hooks and no brief for Codex sessions. Codex 0.160 on this host has a
  hooks engine (its binary names `hooks.json`, `SessionStart`,
  `UserPromptSubmit`, `Stop` and `additionalContext`), so wiring the same
  script for Codex is possible; the draft leaves it out, and a Codex session
  records its decisions by running `rows.py` and prints the brief with
  `--sizes`.

## Refinement Record

```yaml
version: 1
reviewed_revision: 6dd8847f0967592fb4f10efcc6adcc09dd0a5ab3
stories:
  US1:
    tests:
    - path: tests/test_285_us1_rows_keep_their_time_session_and_review.py
      status: new
      disposition: add
      assertion: A schema-1 database built from SCHEMA_1_DDL, with rows in all five tables and the wake's tables, is migrated by the first write to version 2 with row_lifecycle, sessions (with holder_start) and prompts added and every schema-1 CREATE statement and every row other than the version row unchanged; a refused write leaves its dump unchanged at version 1, and version 3 exits 3 unchanged; the file and the python3 -I -c copy migrate the same way; --at sets a new row's own time and created_at, on a work update sets only touched_at and refuses one earlier than stored, and a future --at exits 1 and a malformed one 2; --session is stored in the lifecycle and the away-log line ends with the whole suffix even for a 632-character question; --done-when stores the epic, pr and spec forms canonically and refuses the ten unknown forms, the node form, a boolean pr and landing_tip_moved; a work update keeps an unnamed done_when and session; keep sets review_after and review_note by kind and id, refuses closed, unknown, past and empty-note cases, and gives a schema-1 row a lifecycle row with its own time; inside a turn keep refuses --db and --away-log in every spelling and abbreviation the 282 refusal test uses.
      decision: spec.md FR-001 to FR-005; docs/decisions.md D-097
    - path: tests/test_281_us1_asks_grants_and_work_are_rows.py
      status: existing
      disposition: replace
      assertion: test_an_ask_is_an_open_row asserts rows version 2 and ROWS_SCHEMA_VERSION 2, and test_schema_version_mismatch_refuses_without_schema_changes uses version 3 as the unknown version; every other test, including the whole-row comparisons, is unchanged.
      decision: spec.md FR-001
    - path: tests/test_281_us2_a_queued_action_is_claimed_once.py
      status: existing
      disposition: preserve
      assertion: Queue, claim, finish and expire behave as before on a schema-2 database.
      decision: spec.md FR-001
    - path: tests/test_282_us1_a_turn_acts_through_one_script.py
      status: existing
      disposition: preserve
      assertion: act.py's real rows.py writes, their exit statuses and the distinct away-log failure are unchanged on a database built from wake.SCHEMA and the schema-2 ROWS_SCHEMA.
      decision: spec.md FR-001 and FR-003
    - path: tests/test_282_us2_a_turns_tools_are_closed.py
      status: existing
      disposition: preserve
      assertion: Inside a turn every rows.py verb still refuses --db and --away-log in any spelling, and the turn template allows no new verb.
      decision: spec.md FR-004
    - path: tests/test_282_us4_a_queued_action_runs_once.py
      status: existing
      disposition: preserve
      assertion: The ten unknown condition forms and the due rule are unchanged.
      decision: spec.md FR-005
    preserved_behavior:
    - Every schema-1 table's definition and rows are unchanged by the migration and by every later write.
    - Every existing verb's arguments, exit statuses, refusals and away-log line are unchanged when --at and --session are not given.
    - import-packet maps the packet exactly as before and writes no lifecycle row.
    - rows.py imports only the standard library and runs as -c source.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_285_us1_rows_keep_their_time_session_and_review.py tests/test_281_us1_asks_grants_and_work_are_rows.py tests/test_281_us2_a_queued_action_is_claimed_once.py tests/test_282_us1_a_turn_acts_through_one_script.py tests/test_282_us2_a_turns_tools_are_closed.py tests/test_282_us4_a_queued_action_runs_once.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator. Before the first rows.py write after the fetch that brings US1, back up ~/ergane-ops/operator/operator.db with sqlite3 .backup into a scratch file, run one rows.py write with --db against a second copy, and compare every schema-1 table with the backup; the next real write then migrates the live file. Redeploy the worker at or after US1''s merge before any turn lane is enabled, because a deployed schema-1 rows.py refuses a schema-2 database with exit 3.'
      - 'release owner: Operator, on Bryan''s word, only to go back. Schema 2 only adds tables, so after restoring a schema-1 rows.py the downgrade is sqlite3 ~/ergane-ops/operator/operator.db "UPDATE rows_schema_version SET version = 1"; the three new tables stay and schema 1 ignores them.'
    writes:
    - operator/rows.py
    - tests/test_285_us1_rows_keep_their_time_session_and_review.py
    - tests/test_281_us1_asks_grants_and_work_are_rows.py
    - specs/285-operator-state-stays-current-between-sessions/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: operator/rows.py
      other_spec: 285-operator-state-stays-current-between-sessions
      other_story: US2
      disposition: merge_order
      reason: US2 adds the session verbs to rows.py after US1's schema 2 is merged.
    open_questions: []
  US2:
    tests:
    - path: tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py
      status: new
      disposition: add
      assertion: UserPromptSubmit records the session, time, prompt_id, parent pid, host and the parent's boot id and start time, leaves out a missing or malformed prompt_id, prints the one additionalContext object naming the prompt's number, and appends no away-log line; neither --help me nor land #994 from the prompt, nor Stop's last_assistant_message, is in the database's dump, and the hook has no switch that stores them; input naming hook_event_name with a cwd equal to the checkout, or with a cwd of checkout/operator or a worktree and CLAUDE_PROJECT_DIR naming the checkout, is recorded, while any other cwd with no such CLAUDE_PROJECT_DIR, a folder inside the checkout included, or a missing session id does nothing; a failed prompt write exits 0 and prints additionalContext saying the prompt was not recorded, with rows.py's exit status and reason, an exception from the loaded main or a rows.py that cannot be loaded does the same with its reason, and the hook never exits 2; Stop with no operator.db creates none and prints nothing, records seen and paused from background_tasks and session_crons, blocks once with the exact reason, which asks for Bryan's own decisions, names the open work rows whose lifecycle names this session, and reconciles with cd to the checkout and the s= guard, prints nothing when stop_hook_active is true or nothing is unreconciled, and exits 0 when seen fails; reconcile marks prompts through --through, leaves later ones, appends no away-log line and refuses when none remain; the prompt verb deletes a prompt reconciled 31 days ago and an empty session last seen 31 days ago, keeps one reconciled 29 days ago, an unreconciled 90-day prompt and its session, and no other verb deletes; inside a turn prompt, seen, session-end and reconcile refuse --db and --away-log in every spelling; SessionEnd records the end and a later prompt clears it; the hook runs as -c source with --rows-file, loads rows.py with git show without it, imports only the standard library and writes only through the loaded main; the README carries the five stated sentences and three entries with a 20-second timeout, and neither it nor the rows.py docstring says every write appends an away-log line.
      decision: spec.md FR-006 to FR-009; docs/decisions.md D-097
    - path: tests/test_281_us1_asks_grants_and_work_are_rows.py
      status: existing
      disposition: preserve
      assertion: Every write verb that existed before still appends exactly one away-log line.
      decision: spec.md FR-006
    - path: tests/test_281_us3_the_brief_reads_rows.py
      status: existing
      disposition: preserve
      assertion: The README's Rows section keeps its four sentences, its verbs and its landed-copy command.
      decision: spec.md FR-009
    - path: tests/test_282_us2_a_turns_tools_are_closed.py
      status: existing
      disposition: preserve
      assertion: The README still names act.py, turn-settings.json and turn.md, says there is no seat, and keeps the Turns section's sentences.
      decision: spec.md FR-009
    - path: tests/test_280_us3_the_brief_shows_the_wake.py
      status: existing
      disposition: preserve
      assertion: The README's Limits and wake sections are unchanged.
      decision: spec.md FR-009
    - path: tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py
      status: existing
      disposition: preserve
      assertion: The wake's lanes still write through the real rows.py and see the same exit statuses.
      decision: spec.md FR-006
    preserved_behavior:
    - Every verb US1 left keeps its arguments, exit statuses and away-log line, and tests/test_285_us1_rows_keep_their_time_session_and_review.py passes unedited.
    - No settings file, hook or turn template changes; wiring the hooks is an Operator step.
    - rows.py and session-hook.py import only the standard library and run as -c source.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py tests/test_285_us1_rows_keep_their_time_session_and_review.py tests/test_281_us1_asks_grants_and_work_are_rows.py tests/test_281_us3_the_brief_reads_rows.py tests/test_282_us2_a_turns_tools_are_closed.py tests/test_280_us3_the_brief_shows_the_wake.py tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator, on Bryan''s word, and only after Bryan''s operator/bounds.yaml edit (US7''s release step) has landed, so the bounds name rows.py before the Stop reminder asks for row writes. Wire UserPromptSubmit (decision 7), Stop and SessionEnd in the operator checkout''s .claude/settings.local.json as operator/README.md shows, with a 20-second timeout. Then, in one real session, submit a prompt and see its prompts row; check with ps -o comm= -p <holder_pid> that the recorded pid is the Claude Code process; see the stop blocked once, reconcile, and see the next stop pass.'
    writes:
    - operator/rows.py
    - operator/session-hook.py
    - operator/README.md
    - tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py
    - specs/285-operator-state-stays-current-between-sessions/artifacts/us2-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: operator/README.md
      other_spec: 285-operator-state-stays-current-between-sessions
      other_story: US7
      disposition: merge_order
      reason: US7 documents the brief's parts and size in the README after US2's hook section is merged.
    open_questions: []
  US3:
    tests:
    - path: tests/test_285_us3_every_open_row_has_one_line.py
      status: new
      disposition: add
      assertion: With 40 open asks of 200-character questions, 2 answered asks, 9 active grants, a superseded, a revoked and a spent grant, and 8 open work rows, each section has one line per open or active row in today's order under the new count line and no finished row, and each grant line carries its age; with no database or no asks table every row section says no rows yet and no file is created or changed; the Floor, Open PRs, Findings, Specs and Peer drops sections state their full count, 1000+ or 200+ at their listing limits, and their commands; a SessionStart input whose cwd is the checkout, or that names hook_event_name with a cwd of checkout/operator or a worktree while CLAUDE_PROJECT_DIR names the checkout, injects the brief, and any other cwd with no hook event named, a folder inside the checkout included, injects nothing; the source defines no packet_asks, away_log, PACKET or AWAY_LOG and main lists no away-log section; every test that builds through main() replaces clock, every fixture row is stamped less than 24 hours before it, PARTS and section lists are asserted by inclusion, no hook session_id is given unless the test is about it, and the brief is loaded through trap 7's loader, with XDG_RUNTIME_DIR, ERGANE_OPS_DIR and BRIEF_FALLBACK_ROOT under tmp_path and tmp_path/checkout as the checkout.
      decision: spec.md FR-010 to FR-012; docs/decisions.md D-097
    - path: tests/test_281_us3_the_brief_reads_rows.py
      status: existing
      disposition: replace
      assertion: The asks, grants, queue and work tests (lines 44, 103, 131, 162, 195, 213, 230, 255) assert every open or active row with the new count lines, no dropped line and grant ages; test_short_work_line_keeps_the_whole_form stamps its row at stamp(48) and expects 2 d ago; the two packet tests (271, 300) assert no rows yet with no packet read and the new zero count lines; test_the_landed_source_can_build_the_sections_without_a_file replaces clock with NOW and asserts the new count lines; the section-order, age, read-only and README tests are unchanged.
      decision: spec.md FR-010; docs/decisions.md D-097
    - path: tests/test_282_us2_a_turns_tools_are_closed.py
      status: existing
      disposition: replace
      assertion: test_the_landed_brief_has_operators_for_every_session_without_reading_ownership asserts that the packet's ask is not shown and the asks section says no rows yet; its Operators, ownership and MAX_CHARS assertions and every other test are unchanged.
      decision: spec.md FR-010
    - path: tests/test_282_us4_a_queued_action_runs_once.py
      status: existing
      disposition: preserve
      assertion: The queue section labels due rows through exactly one read-only connection.
      decision: spec.md FR-010
    - path: tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py
      status: existing
      disposition: preserve
      assertion: The wake section keeps its title, its turns line of at most 300 characters and its body of at most 700.
      decision: spec.md FR-021, which US4 implements
    - path: tests/test_280_us3_the_brief_shows_the_wake.py
      status: existing
      disposition: preserve
      assertion: The wake section's lines, its order after Floor and before Bounds, and MAX_CHARS 12000 are unchanged until US4.
      decision: spec.md FR-021, which US4 implements
    - path: tests/test_operator_bounds.py
      status: existing
      disposition: preserve
      assertion: The brief injects nothing for a cwd at tmp_path with no hook event named, under trap 2's recipe, where tmp_path is inside the worktree, and under the declared gate, including as the landed copy run with -c and --checkout.
      decision: spec.md FR-011
    preserved_behavior:
    - Every section still opens operator.db read-only, and queue_section through exactly one connection.
    - The Operators, Wake and Bounds sections keep their titles, order and content, and the Floor keeps its lines apart from the counts and the command line.
    - The queue and work line forms and the asks line form are unchanged.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_285_us3_every_open_row_has_one_line.py tests/test_281_us3_the_brief_reads_rows.py tests/test_282_us2_a_turns_tools_are_closed.py tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py tests/test_282_us4_a_queued_action_runs_once.py tests/test_280_us3_the_brief_shows_the_wake.py tests/test_operator_bounds.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator. After the next fetch, run the landed brief with --text against the live operator.db and check that every open ask, active grant and open work row has a line and that no section reads the packet or the away-log.'
    writes:
    - operator/session-brief.py
    - tests/test_285_us3_every_open_row_has_one_line.py
    - tests/test_281_us3_the_brief_reads_rows.py
    - tests/test_282_us2_a_turns_tools_are_closed.py
    - specs/285-operator-state-stays-current-between-sessions/artifacts/us3-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: operator/session-brief.py
      other_spec: 285-operator-state-stays-current-between-sessions
      other_story: US4
      disposition: merge_order
      reason: US4 adds the parts, the fit and the warning after US3's row sections are merged.
    - path: tests/test_281_us3_the_brief_reads_rows.py
      other_spec: 285-operator-state-stays-current-between-sessions
      other_story: US4
      disposition: merge_order
      reason: US4 changes only the read-only test's MAX_CHARS line after US3's row assertions are merged.
    - path: tests/test_282_us2_a_turns_tools_are_closed.py
      other_spec: 285-operator-state-stays-current-between-sessions
      other_story: US4
      disposition: merge_order
      reason: US4 changes only the MAX_CHARS line after US3's packet assertion is merged.
    open_questions: []
  US4:
    tests:
    - path: tests/test_285_us4_the_brief_fits_the_hook_and_warns.py
      status: new
      disposition: add
      assertion: The head, rows and summaries runs each print one string of at most 9,500 characters, counting title, intro, notices and every line under the title with only the warning in its reserved 800, that together hold every section once, with Bounds in head and the part-1-of-3 line under the head's title and in no other run, and a run with no --part prints one string in today's order; a string that fits is printed whole with no file; a long rows part shortens every row to 80 characters, then to ids, before any row leaves it, and only rows that do not fit as ids go to brief-rows.md in $XDG_RUNTIME_DIR/ergane-brief, a 0700 folder, mode 0600, session-neutral, holding every full line, with nothing written under ERGANE_OPS_DIR or the checkout, and the notice says what is only in the file is not in this context until it is read; the file is written before states 4 to 6 are tried, so the printed string is fitted with the forms that apply; with XDG_RUNTIME_DIR unset, open to group or others, or under ERGANE_OPS_DIR, the folder is ergane-brief-<uid> under BRIEF_FALLBACK_ROOT, made 0700, and TMPDIR changes nothing; with both folders a symlink, another user's through private_folder, open to group or others, or under ERGANE_OPS_DIR or the checkout, neither is touched, no file is written and the notice gives each folder's reason; with 1,500 asks the rows part is at most 9,500 characters; a long whole brief moves Specs, Findings, Open PRs and Peer drops in order after the row tiers and never Bounds; an unwritable usable folder gives the failed-write notice with the counts of rows and sections and the --sizes command, leaves no temporary file, and a moved section then says it is not in this string and each row section that lost lines ends + <k> more, not in this string; --sizes prints them; inside a turn the notice says the file was not written inside a turn; every file is built from the full brief with no session; a rows run under a clock more than 24 hours after the real time keeps the brief-rows.md it wrote and removes, from both folders, only brief.md, brief-rows.md and leftover temporary files that are regular files last modified more than 24 hours before its clock, keeping a 23-hour leftover, an unrelated file, a file named brief.md followed by a newline, a symlink with a brief name and $ERGANE_OPS_DIR/operator/brief.md; a head run, a rows run that writes nothing and a turn remove the same files, write nothing and create no folder, and --sizes, --text and a summaries run create, write and remove nothing; no test touches the real /run/user/<uid>/ergane-brief or /tmp/ergane-brief-<uid> (trap 7); the warning fires only past the configured percent, is at most 800 characters, names the total, the five largest sections and each kind of row with characters and tokens, and the text below it equals the same brief built with a window too large to warn; a brief over 9,500 characters under the percent has no warning; invalid knobs are named in notices, defaulted and left out of the full brief; a rows run fits against 9,500; ERGANE_TURN_DIR writes no file; a source past the 35-second deadline, or one whose own timeout the deadline cut short, is unavailable naming the deadline and every other section prints; the full brief's title names no hook source; a wake database with more deadline and needs-judgment events than the section lists ends the Wake section with the count line and its sqlite3 command naming the path the section was given, within 700 characters; with a STALE line, a 200-character outcome, the Last 24 h line, a 300-character Turns line and the database given as wake.db after monkeypatch.chdir(tmp_path), only event lines leave, the outcome is cut, and the section is still within 700 characters; with a relative database path of about 210 characters the outcome is cut to …, the Turns line is cut ending …, the count line is whole and the section is within 700 characters; the docstring no longer says nothing writes; every fixture row is stamped less than 24 hours before the fixed clock, PARTS and section lists are asserted by inclusion, and no hook session_id is given unless the test is about it.
      decision: spec.md FR-013 to FR-015, FR-021 and FR-022; docs/decisions.md D-097
    - path: tests/test_281_us3_the_brief_reads_rows.py
      status: existing
      disposition: replace
      assertion: test_each_reader_defaults_to_wake_db_and_opens_it_read_only asserts INJECT_LIMIT_CHARS 9500 and HOOK_LIMIT_CHARS 10000 in place of MAX_CHARS; every other test is as US3 left it.
      decision: spec.md FR-013
    - path: tests/test_280_us3_the_brief_shows_the_wake.py
      status: existing
      disposition: replace
      assertion: test_the_section_is_after_floor_and_takes_no_path_from_the_file asserts INJECT_LIMIT_CHARS 9500 in place of MAX_CHARS 12000; test_the_section_shows_the_last_wake_and_its_latest_events, test_at_most_five_events_are_listed_newest_first and test_a_long_section_keeps_its_first_lines_and_drops_events_from_the_end assert the listed events newest first, then the + k more events line with k the deadline and needs-judgment events not listed, and the body at most 700 characters; the launcher tests and every other assertion are unchanged.
      decision: spec.md FR-013 and FR-021
    - path: tests/test_282_us2_a_turns_tools_are_closed.py
      status: existing
      disposition: replace
      assertion: test_the_landed_brief_has_operators_for_every_session_without_reading_ownership asserts INJECT_LIMIT_CHARS 9500 in place of MAX_CHARS; its Operators and packet assertions as US3 left them and every other test are unchanged.
      decision: spec.md FR-013
    - path: tests/test_operator_bounds.py
      status: existing
      disposition: preserve
      assertion: The brief still injects nothing outside the checkout, with and without --part.
      decision: spec.md FR-011
    - path: tests/test_282_us4_a_queued_action_runs_once.py
      status: existing
      disposition: preserve
      assertion: The queue section still opens exactly one read-only connection.
      decision: spec.md FR-010
    preserved_behavior:
    - The brief opens operator.db read-only, writes only brief.md or brief-rows.md, in one of its two private temporary folders, and removes only those folders' brief files older than 24 hours.
    - A whole run's sections keep today's order, with Operators the first heading.
    - tests/test_285_us3_every_open_row_has_one_line.py passes unedited.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_285_us4_the_brief_fits_the_hook_and_warns.py tests/test_285_us3_every_open_row_has_one_line.py tests/test_281_us3_the_brief_reads_rows.py tests/test_280_us3_the_brief_shows_the_wake.py tests/test_282_us2_a_turns_tools_are_closed.py tests/test_282_us4_a_queued_action_runs_once.py tests/test_operator_bounds.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator, on Bryan''s word. Replace the one SessionStart entry in the operator checkout''s .claude/settings.local.json with the three --part entries operator/README.md shows, each matching startup|resume|clear|compact|fork. Start a session and check that each injected string is at most 9,500 characters and that Bounds are in the head part.'
    writes:
    - operator/session-brief.py
    - tests/test_285_us4_the_brief_fits_the_hook_and_warns.py
    - tests/test_281_us3_the_brief_reads_rows.py
    - tests/test_280_us3_the_brief_shows_the_wake.py
    - tests/test_282_us2_a_turns_tools_are_closed.py
    - specs/285-operator-state-stays-current-between-sessions/artifacts/us4-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: tests/test_280_us3_the_brief_shows_the_wake.py
      other_spec: 284-the-launcher-test-checks-the-bit-git-records
      other_story: US1
      disposition: merge_order
      reason: 284 US1 changes the launcher-mode assertion in this module; this story changes its MAX_CHARS assertion and the three wake-event tests, after 284 has landed.
    - path: operator/session-brief.py
      other_spec: 285-operator-state-stays-current-between-sessions
      other_story: US5
      disposition: merge_order
      reason: US5 adds the stale and done flags after US4's fit is merged.
    open_questions: []
  US5:
    tests:
    - path: tests/test_285_us5_stale_and_done_items_come_first.py
      status: new
      disposition: add
      assertion: An ask open 8 days, a grant active 15 days and work untouched 4 days are labelled STALE and lead their sections, a work row exactly 3 days old is not, and ERGANE_BRIEF_STALE_ASK_DAYS=10 unflags the ask; a kept row reads kept to its date until it passes; grants whose done_when names an epic whose describe says completed and whose workflow result has epic_state COMPLETED, a merged pull request or a landed spec, read through a stubbed run with a 5-second timeout, lead as DONE before stale rows and the database dump is unchanged, while an epic whose execution completed with result epic_state KILLED is not done, a running epic's result is never read, and a read that times out counts as not read, as does a read that raises, the deadline's TimeoutError included, without making the section unavailable, and every condition left once the 10-second done budget is spent, while a read that says otherwise or fails leaves the row and the section counts the unread checks; the attention line gives the counts, says on Bryan's word and names the verbs, and in a turn names no verb; the short and id tiers keep DONE and STALE; the warning lists the stale ids within 800 characters; a schema-1 database from SCHEMA_1_DDL shows every row with schema-1 ages and nothing kept or done; the clock is fixed in every test.
      decision: spec.md FR-016 and FR-017; docs/decisions.md D-097
    - path: tests/test_282_us4_a_queued_action_runs_once.py
      status: existing
      disposition: preserve
      assertion: pending_due and the queue section's due labels are unchanged.
      decision: spec.md FR-017
    - path: tests/test_281_us3_the_brief_reads_rows.py
      status: existing
      disposition: preserve
      assertion: The section order and line forms hold, with no fixture old enough to be stale against NOW or the fixed clock.
      decision: spec.md FR-016
    - path: tests/test_282_us2_a_turns_tools_are_closed.py
      status: existing
      disposition: preserve
      assertion: Operators is still the first heading of the landed brief, and no live command runs when no row has a done condition.
      decision: spec.md FR-017
    preserved_behavior:
    - The brief never writes operator.db.
    - pending_due's due rule is unchanged.
    - A brief built from a schema-1 database shows every open row.
    - tests/test_285_us3_every_open_row_has_one_line.py and tests/test_285_us4_the_brief_fits_the_hook_and_warns.py pass unedited.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_285_us5_stale_and_done_items_come_first.py tests/test_285_us4_the_brief_fits_the_hook_and_warns.py tests/test_285_us3_every_open_row_has_one_line.py tests/test_285_us1_rows_keep_their_time_session_and_review.py tests/test_281_us3_the_brief_reads_rows.py tests/test_282_us4_a_queued_action_runs_once.py tests/test_282_us2_a_turns_tools_are_closed.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator. Run the landed brief against the live operator.db after the next fetch and confirm the stale labels and the attention line; given the import time, no ask is stale before 2026-12-16 14:32 UTC. Record one grant with --done-when naming a merged pull request and see it lead as DONE.'
    writes:
    - operator/session-brief.py
    - tests/test_285_us5_stale_and_done_items_come_first.py
    - specs/285-operator-state-stays-current-between-sessions/artifacts/us5-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: operator/session-brief.py
      other_spec: 285-operator-state-stays-current-between-sessions
      other_story: US6
      disposition: merge_order
      reason: US6 adds the unreconciled prompts section and its lines after US5's flags are merged.
    open_questions: []
  US6:
    tests:
    - path: tests/test_285_us6_unreconciled_sessions_are_listed.py
      status: new
      disposition: add
      assertion: Unreconciled prompts written by rows.py prompt in this session, an ended one, one whose pid is gone on this host, one whose pid is alive with another start time or boot, one whose pid and start time a session on this host seen later also holds, a paused one and one on another host last seen 2 hours ago give one line each after Work in progress with the right state, count, numbers, transcript and claude --resume, no reconciled prompt is counted and no line holds prompt text; a running session recorded with the process session_process is replaced to return reads gone and counts as stopped while this session has no row, as after /clear; any session other than this one whose transcript is gone or that was last seen over 30 days ago, running or not, is flagged STALE, leads the section and is counted among the stale items; the stopped-sessions line appears for ended, gone and clock-stopped sessions and names only Bryan's own words as recordable; a hook session id gives the session line, which also asks for the work rows the session records or touches to be kept current or closed and for a reconcile before a turn ends, and every string stays at most 9,500 characters with it; ERGANE_TURN_DIR leaves out both lines and the section; the rows file, written under trap 7's fixture, never says this session; a schema-1 database says the prompts table does not exist yet; alive is replaced, session_process is replaced or the process passed to prompts_section, and the clock fixed in every test.
      decision: spec.md FR-018; docs/decisions.md D-097
    - path: tests/test_281_us3_the_brief_reads_rows.py
      status: existing
      disposition: preserve
      assertion: The section-order test still finds the six literal calls in order.
      decision: spec.md FR-018
    - path: tests/test_282_us2_a_turns_tools_are_closed.py
      status: existing
      disposition: preserve
      assertion: With a hook session id, Operators is still the first heading of the landed brief.
      decision: spec.md FR-018
    preserved_behavior:
    - The brief never writes operator.db.
    - tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py, tests/test_285_us4_the_brief_fits_the_hook_and_warns.py and tests/test_285_us5_stale_and_done_items_come_first.py pass unedited.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_285_us6_unreconciled_sessions_are_listed.py tests/test_285_us5_stale_and_done_items_come_first.py tests/test_285_us4_the_brief_fits_the_hook_and_warns.py tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py tests/test_281_us3_the_brief_reads_rows.py tests/test_282_us2_a_turns_tools_are_closed.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator. Once the hooks are wired, end one session without reconciling and start another; check that Unreconciled prompts lists the first with state ended, its transcript path and claude --resume.'
    writes:
    - operator/session-brief.py
    - tests/test_285_us6_unreconciled_sessions_are_listed.py
    - specs/285-operator-state-stays-current-between-sessions/artifacts/us6-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: operator/session-brief.py
      other_spec: 285-operator-state-stays-current-between-sessions
      other_story: US7
      disposition: merge_order
      reason: US7 adds the --sizes mode after US6's section is merged.
    open_questions: []
  US7:
    tests:
    - path: tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py
      status: new
      disposition: add
      assertion: --sizes, exec'd in-process as the landed source with no __file__, stubbed sources and a fixed clock, for a brief the hook would shorten, exits 0, creates, writes and removes nothing under trap 7's fixture, and prints every part's and section's characters, tokens and items, the totals, the 10,000 and 9,500 limits, the window percent and what each string would shorten or list, then the full brief equal to the brief.md a whole hook run writes, under trap 7's fixture, for the same rows and clock, its title naming no hook source; the skill's frontmatter names ergane-brief, its body runs the landed --sizes command through cd "${ERGANE_OPERATOR_CHECKOUT:-/path/to/ergane}" and the s= guard and says to replace /path/to/ergane when the variable is not set, prints the size table through the | Total row, gives the command for Bryan to run when the output is longer than the tool shows, and names no single-provider tool; the README shows the three --part entries with the matcher startup|resume|clear|compact|fork, keeps the phrase the operators, the floor in its file list, says the warning sits at the top of the head string and that Claude Code does not document which string Claude reads first, documents the limits, files, their two temporary folders, mode and 24-hour cleanup at each session start, warning, knobs, token estimate, stale knobs, keep on Bryan's word, --sizes and the skill's install with the five stated sentences, and no longer says the asks fall back to the packet or that the brief never writes.
      decision: spec.md FR-019 and FR-020; docs/decisions.md D-097
    - path: tests/test_281_us3_the_brief_reads_rows.py
      status: existing
      disposition: preserve
      assertion: The README's Rows section keeps its four sentences and verbs.
      decision: spec.md FR-020
    - path: tests/test_282_us2_a_turns_tools_are_closed.py
      status: existing
      disposition: preserve
      assertion: The README keeps the file list entries, the seat's drops and the Turns section.
      decision: spec.md FR-020
    - path: tests/test_280_us3_the_brief_shows_the_wake.py
      status: existing
      disposition: preserve
      assertion: The README's Limits section still says the wake records every two minutes in dry-run and acts on nothing.
      decision: spec.md FR-020
    - path: tests/test_operator_bounds.py
      status: existing
      disposition: preserve
      assertion: The brief still injects nothing outside the checkout in hook mode.
      decision: spec.md FR-011
    preserved_behavior:
    - Hook mode, --part and --text are unchanged by --sizes.
    - Nothing is installed, and no file under .agents or .claude changes.
    - tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py and the US3 to US6 modules pass unedited.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py tests/test_285_us6_unreconciled_sessions_are_listed.py tests/test_285_us5_stale_and_done_items_come_first.py tests/test_285_us4_the_brief_fits_the_hook_and_warns.py tests/test_285_us3_every_open_row_has_one_line.py tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py tests/test_281_us3_the_brief_reads_rows.py tests/test_282_us2_a_turns_tools_are_closed.py tests/test_280_us3_the_brief_shows_the_wake.py tests/test_operator_bounds.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator, on Bryan''s word. Copy the landed operator/skills/ergane-brief/SKILL.md to ~/.agents/skills/ergane-brief/ and link ~/.claude/skills/ergane-brief to ../../.agents/skills/ergane-brief; then run the skill from Claude Code and from Codex in the operator checkout against the live operator.db, and check that Codex''s sandbox lets Floor, Open PRs, Findings and Specs read the network and the uv cache.'
      - 'release owner: Operator, on Bryan''s word. Retire or rewrite the installed ergane-operator-handoff skill under ~/.agents/skills, whose checkpoint mode still refreshes the operator packet; no story touches it.'
      - 'release owner: Bryan. His edit to operator/bounds.yaml, so that how_to_ask and keep_records name rows.py, reconcile and keep instead of the packet; the Operator proposes the text as an ask and never edits the file.'
      - 'release owner: Operator, on Bryan''s word. A CLAUDE.md line saying each decision, answer and grant is recorded with rows.py as it happens, the work rows the session records or touches are kept current with rows.py work (what, where, next) or closed, and the session reconciles through the last operator prompt before it ends a turn; tests/test_operator_instructions.py must still pass.'
    writes:
    - operator/session-brief.py
    - operator/skills/ergane-brief/SKILL.md
    - operator/README.md
    - tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py
    - specs/285-operator-state-stays-current-between-sessions/artifacts/us7-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
