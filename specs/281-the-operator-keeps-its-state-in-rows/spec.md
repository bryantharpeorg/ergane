---
state: landed
depends_on_landed: [280-the-floor-is-watched-with-no-session-open]
---

# The operator keeps its state in rows

## Scope and authority

Bryan approved the stateless-operator design on 2026-12-06 ("i approve of the
design") and asked for it to be broken into specs. D-094 records that design,
in four phases. Spec 280 is phase 0. That evening Bryan asked for this one too
("Yes begin refining 281"). This spec is phase 1.

It moves what the Operator knows and was granted out of the packet, which is one
JSON file rewritten whole, and into rows in `operator.db`, the store spec 280
creates. It adds one standard-library script, `operator/rows.py`, as the only
writer of those rows, with a lease-based claim so that two sessions never run
the same queued action. The brief reads the rows instead of the packet's asks.
The packet's current contents are imported once.

Nothing here acts on the floor. Evaluating a queued action's condition and
running it are phase 2. The seat check stays until phase 2 removes it, and the
packet keeps its `ownership` section until then. Running the import, and
retiring the packet afterwards, are Operator actions on Bryan's word. They are
not stories.

The design names two writers, `record.py` and `claim.py`. Here they are one
script, `rows.py`, because the landed copy runs as `-c` source with no file path
to find a sibling by. Phase 2's allowlist therefore names `rows.py` verbs, not
two files. The design also asks for a claim before a record write. Here an ask,
grant or work write needs none: each is serialized by its transaction and
refused on an existing id. What keeps two turns from handling one event is the
claim on that event (US2-S8).

## What happens today

**One file holds every grant.** `~/ergane-ops/operator/operator-packet.json`
holds the asks (`authorizations.approval_required`), the grants
(`authorizations.approved`), the next human decision (`pending_decision`) and
the next conditional step (`next_transition`). Each is prose in a JSON field.
The seat rewrites the file whole after every change. Two sessions that both
write it overwrite each other, which is one reason only the appointed seat may
act.

**The file is near its bound.** On 2026-12-06 the packet was about 15.8 KB
against its 16 KiB limit. The brief shows its first 12 asks, of 18 that night,
with no sign that 6 were left out.

**A grant has no state.** A grant that was used stays in `approved` until
someone edits the prose. A later grant that contradicts an earlier one sits
beside it, and the reader picks. On the evening of 2026-12-06, two entries in
`approval_required`, `specs_277_279_review` and `next_specs_after_276`, carried
"GRANTED" in their scope, so a granted ask still read as open.

**Half-done work lives in prose and in one session's context.** That night,
274's preparation was rebased locally in `~/code/ergane-wt-274`, unpushed,
waiting for corpus 249. The packet's `next_transition` was the only record a
second session could read.

**Spec 280 builds the store.** Its wake creates `operator.db` under
`$ERGANE_OPS_DIR/operator/` (default `~/ergane-ops/operator/`), with
`schema_version`, `wakes` and `events` tables, and the brief reads it
read-only. Nothing yet stores asks, grants or work there.

## User Scenarios & Testing

### User Story 1 - Asks, grants and work are rows (Priority: P1)

As the Operator, I want every ask, grant and piece of half-done work recorded as
a row in `operator.db` by one script, with one away-log line for each write, so
that any session reads the same state and no write overwrites another.

**Independent Test**: Run `operator/rows.py` against a temporary database and
away-log. Assert the rows, the away-log lines and the exit statuses. Import a
fixture packet. Run the script as a file and as `-c` source.

**Acceptance Scenarios**:

1. **Given** no rows tables in `operator.db`, **When** `rows.py ask --id land_959 --question "Land #959?" --by "Claude 7dffbd47"` runs, **Then** it exits 0, the `asks` table holds one row with that id, state `open`, `asked_by` and an `asked_at` in UTC ending in `Z`. **And** the database has `ROWS_SCHEMA` at `ROWS_SCHEMA_VERSION` 1, and every table spec 280's wake created is unchanged.
2. **Given** an open ask, **When** `rows.py grant --id g1 --action land_pr --scope "#959 only" --source "Bryan: yes, 10:40 PM" --ask land_959 --by Bryan` runs, **Then** the grant is `active`, and the ask's state is `granted`, with `closed_at` and `closed_by` set, all in one transaction.
3. **Given** an active grant `g1` with action `land_pr`, **When** a second grant with the same action is recorded without naming `g1`, **Then** it exits 1, says that active grant `g1` has the same action and must be named with `--supersedes`, and writes nothing. **And** **Given** the same command with `--supersedes g1`, **Then** `g2` is `active`, `g1` is `superseded` with `superseded_by` `g2`, and one away-log line names both.
4. **Given** an active grant, **When** `rows.py close-grant --id g2 --state spent --by X` runs, **Then** its state is `spent`, with `closed_at` set. **And** closing a grant that is not `active`, answering an ask that is not `open`, or naming a `--supersedes` or `--ask` id that does not exist exits 1 and writes nothing.
5. **Given** `rows.py work --id prep_274 --what "274 rebased" --where "~/code/ergane-wt-274" --next "set corpus to 250, then push" --by X`, **When** it runs twice with a different `--next` the second time, **Then** one `open` row exists, holding the second `next_step` and the second `touched_at`. **And** `close-work --id prep_274 --state done --by X` closes it, and a later `work` with that id exits 1.
6. **Given** any successful write, **When** it commits, **Then** exactly one line is appended to the away-log, in the form `- <YYYY-MM-DD h:mm AM/PM> <zone> (<by>): rows <verb> <id>: <summary>`, on one line. **And** the away-log's earlier bytes are unchanged. **And** a refused write appends nothing. **And** two processes that each write 50 rows at once leave 100 whole lines.
7. **Given** a packet holding 2 `approved` entries, 3 `approval_required` entries, a `pending_decision` and a `next_transition`, **When** `rows.py import-packet --packet <path> --by X` runs, **Then** it records 2 active grants, 4 open asks (one with id `pending_decision`) and 1 open work row with id `next_transition`, in one transaction, and appends one away-log line with the counts and the packet's SHA-256 prefix. **And** the packet file is unchanged. **And** running the import a second time exits 1, names the first id that already exists, and writes nothing.
8. **Given** an id that does not match `^[a-z0-9][a-z0-9_.-]{0,63}$`, a missing `--by`, or a packet entry whose `action` is not a valid id, **When** the write runs, **Then** it exits 2 for a usage error and 1 for a refused packet, and writes nothing.
9. **Given** `operator/rows.py`, **When** it is run as `python3 -I operator/rows.py` and as `python3 -I -c "<its source>"`, **Then** both forms write the same rows. **And** its imports are all in `sys.stdlib_module_names`.

### User Story 2 - A queued action is claimed once (Priority: P1)

As the Operator, I want a grant that waits on a condition stored as a queued
row, and claimed with a lease before anything runs it, so that two sessions, or
later two turns, never run the same action twice.

**Independent Test**: Record a grant and queued rows in a temporary database.
Claim them from one process, from two at once, and after a lease has lapsed.
Assert the claims, the queue states and the exit statuses.

**Acceptance Scenarios**:

1. **Given** an active grant `g1`, **When** `rows.py queue --id q1 --grant g1 --when '{"epic": "epic-275-x", "status": "COMPLETED"}' --run '["bash", "/x/dispatch.sh"]' --env '{"GO": "1"}' --expires <a UTC time one day after now> --by X` runs, **Then** one `queue` row exists with state `pending`, mode `model`, `requires` `[]`, and `when`, `run` and `env` stored as canonical JSON.
2. **Given** a `--grant` that is not active, a `--run` that is not a nonempty JSON list of strings, an `--env` that is not a JSON object of strings, a `--when` that is not a nonempty JSON object, or an `--expires` that is not a UTC time after now, **When** `queue` runs, **Then** it exits 1 or 2 and writes nothing.
3. **Given** a pending queued row, **When** `rows.py claim --id q1 --by "turn A" --lease-min 30 --pid 4242` runs, **Then** in one transaction a `claims` row is written with `claimed_by`, `claimed_at`, `lease_until` 30 minutes later, the holder's host and pid, and a NULL outcome, and the queued row's state becomes `claimed`.
4. **Given** two processes that claim the same pending row at the same moment, **When** both finish, **Then** exactly one exits 0, the other exits 1 and names the holder, and one `claims` row exists.
5. **Given** a claim whose lease has not lapsed, **When** another claimer tries, **Then** it exits 1 and names the holder and `lease_until`. **And** given a lapsed lease whose holder pid is still alive on this host, or whose host is another host, it exits 1. **And** given a lapsed lease with no pid, or whose pid is gone on this host, the claim passes to the new claimer, the row stays `claimed`, and the away-log line says it was reclaimed and from whom.
6. **Given** a held claim, **When** `rows.py finish --id q1 --by "turn A" --outcome done` runs, **Then** the claim's outcome is `done` with `finished_at` set, and the queued row's state is `done`. **And** `--outcome failed --note "exit 4"` records `failed: exit 4` and state `failed`. **And** a `finish` by anyone other than the holder, or of a claim that has finished, exits 1.
7. **Given** a queued row whose `expires_at` has passed, whose grant is no longer `active`, or whose state is not `pending`, **When** a claim is tried with no existing claim, **Then** it exits 1, says why, and writes nothing. **And** a reclaim of a queued row is refused for the same first two reasons.
8. **Given** an event recorded by spec 280's wake in the `events` table, **When** `rows.py claim --id <event_id> --by X` runs, **Then** a claim is written for it and no queued row changes. **And** an id that is neither a queued row nor an event exits 1.
9. **Given** any claim, reclaim or finish that commits, **Then** one away-log line is appended, as US1 describes. **And** US1's test module passes unedited.

### User Story 3 - The brief reads rows (Priority: P2)

As the Operator, I want every session's brief to show the open asks, the active
and recently changed grants, the queued actions and the work in progress from
`operator.db`, with counts that make a cut visible, so that any session starts
from the same state without reading the packet.

**Independent Test**: Build each new brief section from temporary databases,
filled with SQL using US1's schema. Check the section order in the source.

**Acceptance Scenarios**:

1. **Given** `operator/session-brief.py`, **When** its source is read, **Then** `main` lists `section("Open asks", asks_section)`, `section("Grants", grants_section)`, `section("Queued actions", queue_section)` and `section("Work in progress", work_section)`, in that order, after the `Bounds` section and before the `Peer drops` section, and no longer lists `section("Open asks (packet)", packet_asks)`.
2. **Given** 14 open asks and 2 answered ones, **When** the asks section is built, **Then** its first line is `14 open, M shown, oldest first.`, where M is the number of ask lines that follow, and M is at least 12 when every question is 120 characters or longer. **And** the lines are the oldest open asks, each `- <ask_id> (<age> old): <question>` and at most 120 characters. **And** the section's body is at most 1500 characters. **And** no answered ask appears.
3. **Given** 9 active grants, one grant superseded 2 hours ago and one revoked 3 days ago, **When** the grants section is built, **Then** a line `- CHANGED <old> superseded by <new> (2 h ago)` comes first, the 3-day-old revocation is not shown, and then `9 active, M shown, newest first.` and the newest active grants follow, each `- <grant_id>: <action>: <scope>`, with `<action>: ` left out when it equals the id, and at most 140 characters. **And** the body is at most 800 characters.
4. **Given** a pending queued row, a claimed one and one past its `expires_at`, **When** the queue section is built, **Then** its first line is `3 pending or claimed, M shown, soonest expiry first.`, and each row shown has one line, at most 170 characters, with its id, state, grant and expiry in Central time, then as much of `when` as fits. **And** the claimed row's line names its holder and `lease_until`, and the expired row's line says `PAST EXPIRY`, both straight after the state. **And** given a canonical `when` of 87 characters, a queue id of 15, a grant id of 27 and a holder of 15, the holder, the lease and `PAST EXPIRY` are still in the line, because only the `when` is cut. **And** finished rows are not shown, and the body is at most 700 characters.
5. **Given** 3 open work rows and 1 done, **When** the work section is built, **Then** its first line is `3 open, M shown, latest first.`, and each line is `- <work_id> (<age> ago, <by>): <what>; next: <next_step> @ <where>`, at most 200 characters. **And** the body is at most 800 characters.
6. **Given** no `operator.db`, or one with no `asks` table, **When** the brief is built, **Then** the asks section starts `Rows not imported yet; showing the packet.` and then shows what `packet_asks` shows today. **And** each of the other three sections says there are no rows yet. **And** no file is created or changed.
7. **Given** any of the four sections, **When** it reads `operator.db`, **Then** it opens the file read-only. **And** `MAX_CHARS` is unchanged. **And** `tests/test_operator_bounds.py` passes unedited.
8. **Given** `operator/README.md`, **When** it is read, **Then** it lists `rows.py` and what it writes, says the one-time import is an Operator step on Bryan's word, says the brief no longer reads the packet's asks once rows exist, and says the seat check still reads the packet until phase 2.

## Functional Requirements

- **FR-001**: `operator/rows.py` MUST be the only code that writes the `asks`, `grants`, `queue`, `work` and `claims` tables. It MUST create them in `operator.db` as `ROWS_SCHEMA` at `ROWS_SCHEMA_VERSION` 1, recorded in its own `rows_schema_version` table, and MUST leave the tables spec 280's wake owns unchanged.
- **FR-002**: Each write MUST commit in one `BEGIN IMMEDIATE` transaction and then append exactly one line to the away-log, through a file opened with `O_APPEND` and written in one call. A refused write MUST change no row and append nothing.
- **FR-003**: A grant MUST be refused while another active grant has the same action, unless the new grant names it with `--supersedes`. A superseded grant MUST record the grant that superseded it.
- **FR-004**: Asks MUST move only from `open` to `granted`, `declined` or `withdrawn`. Grants MUST move only from `active` to `spent`, `superseded` or `revoked`. Work rows MUST move only from `open` to `done` or `dropped`.
- **FR-005**: `import-packet` MUST map the packet's `approved` entries to grants, its `approval_required` entries and `pending_decision` to asks, and its `next_transition` to a work row, in one transaction. It MUST refuse the whole import when any id exists already or any entry is invalid, and MUST NOT change the packet.
- **FR-006**: `operator/rows.py` MUST import only the standard library, and MUST run both as a file and as `-c` source, taking every default path from `$ERGANE_OPS_DIR` (or `~/ergane-ops`) and never from `__file__`.
- **FR-007**: A queued row MUST name an active grant, a nonempty JSON object condition, a nonempty JSON argv, a JSON environment of strings, a mode of `model` or `direct`, and an expiry after now. `rows.py` MUST store the condition and never evaluate it.
- **FR-008**: A claim MUST be written, and its queued row moved to `claimed`, in one transaction, and only while the row is unexpired and its grant is active. Only one claimer MUST succeed. A lapsed lease MUST pass to a new claimer only when the holder recorded no pid, or its pid is gone on this host.
- **FR-009**: `finish` MUST be accepted only from the holder of an unfinished claim, and MUST move its queued row to `done` or `failed`.
- **FR-010**: The brief MUST show the open asks, the grants, the queued actions and the work in progress from `operator.db` opened read-only, in place of the packet's asks, with the counts, orders, line forms and body limits US3 names. It MUST fall back to the packet's asks while no `asks` table exists.
- **FR-011**: `operator/README.md` MUST describe the rows, `rows.py`, the import as an Operator step, and the seat check's remaining use of the packet.

## Out of scope

- **Evaluating and running queued actions.** Checking `when` and `requires`
  against the floor and running a claimed row are phase 2, as is expiring rows
  automatically. The brief only labels a row that is past its expiry.
- **Removing the seat check.** `seat()` keeps reading the packet's `ownership`
  section until phase 2 removes the gate. So does the brief's reach into
  worktree sessions, which is a settings change.
- **Running the import, and retiring the packet.** Both are Operator actions
  on Bryan's word after this spec lands. Deleting the packet, the handoff
  skills and the seat memory is phase 3.
- **Telling Bryan.** Asks reach him through the brief and the session he has
  open, as today. Telegram for operator asks is design decision 3.
- **Retention.** Rows are few. Pruning closed rows comes later, if the file
  grows.
- **plate-solver.** Its seat keeps its own packet.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006]
  consumes: {}
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-007, FR-008, FR-009]
  consumes:
    US1: [operator/rows.py::main]
US3:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-010, FR-011]
  consumes:
    US1: [operator/rows.py::ROWS_SCHEMA]
```
