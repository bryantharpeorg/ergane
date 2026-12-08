---
state: landed
depends_on_landed: []
---

# The floor is watched with no session open

## Scope and authority

Bryan approved the stateless-operator design on 2026-12-06 ("i approve of the
design"), with no MCP server for now, and asked for it to be broken into specs.
He then asked for this draft ("Yes, draft 280"), and later that evening granted
pushing it and moving it to ready once it passes validation ("Proceed with
pushing a PR for the spec and then moving it to ready if it passes all of the
validation"). The design lands with this spec's pull request as
`operator/STATELESS-DESIGN.md`, and D-094 records it.

This spec is the design's phase 0, the first of four. It adds a model-free wake
that reads Ergane's floor, records what it saw in a store outside git, and
records each change as an event with a class and with what an operator turn
would do about it. It acts on nothing. It writes no away-log line and no packet,
and it starts no model. Phase 1 (rows replace the packet), phase 2 (headless
turns act) and phase 3 (the seat is retired) are later specs.

Installing the timer and repointing the session hook are Operator actions on
Bryan's word. They are not stories.

## What happens today

**Every watcher lives in a session.** On 2026-12-06 each wait on the floor was
a background shell inside the seat session: an epic ending, a PR merging, a
question arriving. `operator/README.md` says so in its limits: "Nothing watches
the floor while no operator session is open." When the session ends, nothing
watches. An escalation then expires after its hour, and expiry kills the node.
269 US1 on 2026-10-31 and plate-solver 063 us15 on 2026-12-05 both died that
way, unseen.

**There is no record of the floor between sessions.** The brief that
`operator/session-brief.py` builds at session start is a snapshot that is thrown
away. Nothing records when a node merged, an escalation appeared or an epic
ended, except the seat's own away-log lines.

**The sources already answer everything a wake needs, without a model:**
- `temporal workflow list` names every running workflow, with its run id.
- The `epic_status` query answers for a running or a completed epic. It carries
  the epic's state, every node's state, attempt, landing state and pull request
  number, the worker revision, and `target_repo` (118-US2).
- The verification store's `escalations` and `questions` tables carry each
  pending item's epic, node and `expires_at`. Measured on 2026-12-06, an item's
  id is also its workflow id, and the store's `epic_id` is the spec directory
  without the `epic-` prefix.

**Two targets share one namespace.** Ergane's and plate-solver's epics run on
the same worker. Spec numbers collide across the two repositories, so no id
pattern tells them apart. `target_repo` does: measured on 2026-12-06, Ergane's
target clone and the operator checkout both have the origin
`https://github.com/bryantharpeorg/ergane.git`.

**The brief is close to its cap.** On 2026-12-06 it was about 8.8k characters,
against `MAX_CHARS = 9000`. Anything past the cap is cut from the end, and the
away-log is the last section.

## User Scenarios & Testing

### User Story 1 - A wake records the floor (Priority: P1)

As the Operator, I want one run of `operator/wake.py --dry-run` to read Ergane's
floor from live sources and record it in `operator.db`, so that the floor has a
record that does not depend on any session being open.

**Independent Test**: Run `wake` against fake sources and a temporary database.
Assert the rows it writes, the commands it ran and what it did not touch. Import
the module in a fresh isolated interpreter.

**Acceptance Scenarios**:

1. **Given** fake sources reporting two running `EpicWorkflow`s, one running `EscalationWorkflow` whose store row is unresolved, and a landing tip, **When** `wake` runs, **Then** `operator.db` holds one `wakes` row with outcome `ok`, the given `taken_at` and a 64-character hexadecimal `digest`. **And** its `snapshot` is canonical JSON holding: each epic's run id, `epic_state`, `target_repo`, `worker_revision`, and each node's `state`, `attempt`, `landing_state` and `pr_number`; the escalation's epic workflow id, node and `expires_at`; and the landing tip.
2. **Given** a second wake whose sources report the same floor, **When** it runs, **Then** a second `wakes` row is written with the same `digest` and a NULL `snapshot`, and the second wake adds no row to the `events` table.
3. **Given** a source that fails (the workflow list exits nonzero, an `epic_status` query times out, or the store cannot be opened), **When** the wake runs, **Then** its row's outcome starts with `unavailable: ` and names that source, its `digest` and `snapshot` are NULL, and the failed wake adds no row to the `events` table. **And** the next successful wake is compared with the last `ok` snapshot, never with the failed wake.
4. **Given** a running `EscalationWorkflow` with no store row, **When** the wake runs, **Then** the snapshot still records it, with its epic and node as null. **And** an unresolved store row with no running workflow is not recorded as pending.
5. **Given** no `operator.db`, **When** the first wake runs, **Then** it creates the file, its parent directory and `SCHEMA` at `SCHEMA_VERSION` 1. **And** a second run leaves the schema and earlier rows as they were.
6. **Given** `operator/wake.py` run without `--dry-run`, **When** it starts, **Then** it exits with status 2, says that only `--dry-run` exists until the operator can act, and writes nothing.
7. **Given** a wake over `CliSources` with a recording runner, **When** it runs, **Then** every command it ran is a read: `temporal workflow list`, `temporal workflow query` with `--type epic_status`, `temporal workflow describe`, `gh api` with no method flag, or `git -C <path> remote get-url origin`. **And** the directory holding the database holds nothing else afterwards. It wrote no away-log, no packet and nothing under the checkout.
8. **Given** `operator/wake.py`, **When** it is imported in a fresh `python3 -I` interpreter, **Then** the import succeeds. **And** every module it imports is in `sys.stdlib_module_names`.

### User Story 2 - A change becomes an event with a class (Priority: P1)

As the Operator, I want each change between two recorded floors classified as
noise, milestone, needs judgment or deadline, for Ergane's epics only, and
recorded with what an operator turn would do about it, so that one night of
these events can be compared with the away-log before anything is allowed to
act.

**Independent Test**: Call `classify` on pairs of snapshots, and run `wake`
twice against fake sources whose floor changes between the runs. Assert the
event rows and the counters on the wake row.

**Acceptance Scenarios**:

1. **Given** a snapshot with a new pending escalation, **When** it is classified against the previous snapshot, **Then** one `deadline` event of kind `escalation_pending` is recorded, saying it would start a deadline turn. **And** on the next wake, with the escalation still pending, no new event is recorded.
2. **Given** a new pending question, **When** it is classified, **Then** one `needs_judgment` event of kind `question_new` is recorded. **And** on the first wake at which the question is within 60 minutes of its `expires_at`, one `deadline` event of kind `question_near_expiry` is recorded, and never a second.
3. **Given** a node whose state becomes `MERGED`, **When** classified, **Then** a `milestone` event of kind `node_merged` is recorded. **And** a node that becomes `KILLED` or `FAILED` gives a `needs_judgment` event of kind `node_killed` or `node_failed`. **And** every other node change, such as `RUNNING` to `VERIFYING` or a new attempt number, records no event and adds one to the wake row's `noise`.
4. **Given** an epic that has left the running list, **When** classified, **Then** the wake describes it and reads its final `epic_status`, and the first rule that matches decides. An unreadable final status gives a `needs_judgment` event of kind `epic_ended_unreadable`. A final `epic_state` of `KILLED` gives a `needs_judgment` event of kind `epic_killed`, whatever the execution status. A `COMPLETED` execution with a final `epic_state` of `COMPLETED` gives a `milestone` event of kind `epic_completed`. Anything else gives a `needs_judgment` event of kind `epic_ended_` followed by the execution status in lower case, such as `epic_ended_terminated`, or `epic_ended_completed` for a `COMPLETED` execution whose final state is neither. **And** the nodes' final states are classified as scenario 3 says. **And** a new epic in the running list gives a `milestone` event of kind `epic_started`.
5. **Given** an epic whose state becomes `PAUSED`, **When** classified, **Then** it gives a `needs_judgment` event of kind `epic_paused` when none of that epic's questions is pending, and adds one to `noise` when one is.
6. **Given** a moved landing tip, **When** classified, **Then** one `milestone` event of kind `landing_tip_moved` is recorded.
7. **Given** an epic whose `target_repo` has an origin naming the same GitHub repository as the operator checkout's origin, **Then** its events are recorded with target `ergane`. **And** given another repository, no event is recorded, and the wake row's `skipped_other` counts the change. **And** given an empty `target_repo` or one whose origin cannot be read, its events are recorded with target `unknown`, never dropped. **And** an escalation or question takes the target of the epic it belongs to, so an escalation for another repository's spec with the same number as an Ergane spec is skipped.
8. **Given** the same change recorded twice, for example by a wake run again, **When** it is recorded, **Then** only one row exists, because `event_id` is the SHA-256 of the event's kind and subject, and the subject carries the epic's run id.
9. **Given** the first `ok` wake, with no earlier `ok` snapshot, **When** it is classified, **Then** each pending escalation and question gives its event as in scenarios 1 and 2. **And** running epics, nodes and the landing tip give none.

### User Story 3 - The brief shows the wake, and the timer is ready to install (Priority: P2)

As the Operator, I want every session's brief to say when the floor was last
recorded and what the wake would have done, and I want the timer and its
launcher in the tree, so that installing the wake is one documented operator
step and a stopped wake is visible.

**Independent Test**: Build the brief's wake section from temporary databases.
Parse the unit files. Run the launcher against a fake `temporal`, a fake
checkout and a fake deployment tree.

**Acceptance Scenarios**:

1. **Given** an `operator.db` whose last wake was 3 minutes ago, with events in the last 24 hours, **When** the brief is built, **Then** a section titled `Wake daemon (dry-run)` follows the `Floor` section: in `operator/session-brief.py`'s source, `section("Wake daemon (dry-run)", wake_daemon)` comes after `section("Floor", floor)` and before the `Bounds` section. **And** it gives the last wake's time in Central and its age, the event count for each class in the last 24 hours, and up to 5 of the latest `deadline` and `needs_judgment` events, with kind, subject and what the wake would do. **And** the section's body is at most 700 characters.
2. **Given** a last wake more than 10 minutes old, **When** the brief is built, **Then** the section's first line starts with `STALE:` and gives the age in minutes. **And** given a last wake whose outcome is `unavailable`, the section names that outcome.
3. **Given** no `operator.db`, **When** the brief is built, **Then** the section says the wake is not installed and that nothing watches the floor while no operator session is open. **And** no file is created.
4. **Given** the brief's wake section, **When** it reads `operator.db`, **Then** it opens the file read-only, so a brief never creates or changes it.
5. **Given** `operator/session-brief.py`, **When** it is read, **Then** `MAX_CHARS` is `12000`.
6. **Given** `operator/systemd/ergane-operator-wake.service` and `operator/systemd/ergane-operator-wake.timer`, **When** each is parsed as an INI file, **Then** the service is `Type=oneshot` with `RuntimeMaxSec=90`, its `ExecStart` runs the installed launcher under `flock -n`, and it has no `[Install]` section. **And** the timer has `OnBootSec=90s`, `OnUnitActiveSec=2min`, `AccuracySec=15s`, `Unit=ergane-operator-wake.service` and `WantedBy=timers.target`.
7. **Given** a fake `temporal` that reports a current version, and a fake deployment tree for it whose `operator/wake.py` records its arguments, **When** `operator/wake-current.sh` runs, **Then** it runs that tree's `operator/wake.py` with `python3 -I`, `--dry-run` and `--checkout`. **And** given a `temporal` that reports no current version, or a tree with no `operator/wake.py`, it exits with status 4 and names what is missing, without running the wake.
8. **Given** `operator/README.md`, **When** it is read, **Then** its limits no longer say that nothing watches the floor while no session is open. **And** it describes the wake, that it acts on nothing, and the install steps as operator steps. **And** `tests/test_operator_bounds.py` passes unedited.

## Functional Requirements

- **FR-001**: `operator/wake.py` MUST read the floor through a sources object whose every command is a read: the running workflows, `epic_status` for each running epic and for each epic that has left the list, `describe` for each epic that has left the list, the verification store opened read-only, the landing tip through `gh api`, and a target repository's origin through `git -C <path> remote get-url origin`. It MUST NOT signal, terminate, reset, fetch, push, merge or answer anything.
- **FR-002**: Each wake MUST write one `wakes` row in a single transaction. The row MUST record `taken_at`, an outcome, the digest of the canonical snapshot, and the snapshot itself only when the digest differs from the last `ok` wake's.
- **FR-003**: A failed source MUST make the wake's outcome `unavailable` and name the source. Such a wake MUST record no digest, snapshot or event, and MUST never serve as the base of a later comparison.
- **FR-004**: `operator/wake.py` MUST import only the standard library and MUST refuse to run without `--dry-run`. It MUST write nothing except its database: no away-log line, no packet and nothing under the checkout.
- **FR-005**: `operator.db` MUST default to `operator/operator.db` under `$ERGANE_OPS_DIR`, or under `~/ergane-ops` when that is unset, the same directory the brief reads. `--db` MUST override it. The schema MUST be `SCHEMA` at `SCHEMA_VERSION` 1, created if absent.
- **FR-006**: `classify` MUST turn the difference between the last `ok` snapshot and the new one into events of class `milestone`, `needs_judgment` or `deadline`, with kinds as US2's scenarios name them. It MUST count every other change as noise. Each event MUST carry what an operator turn would do: a deadline turn for `deadline`, an ordinary turn for `needs_judgment`, and re-evaluating queued actions for `milestone`.
- **FR-007**: An epic's events MUST be recorded only when its `target_repo` resolves to the operator checkout's GitHub repository, or with target `unknown` when it cannot be resolved. Events of any other repository MUST NOT be recorded, and MUST be counted in `skipped_other`. Escalations and questions MUST take their epic's target.
- **FR-008**: An event's `event_id` MUST be the SHA-256 of its kind and subject. The subject of an epic or node event MUST carry the epic's run id. Recording an event that exists MUST change nothing.
- **FR-009**: The brief MUST show the wake section after the `Floor` section, from `operator.db` opened read-only. It MUST flag a last wake more than 10 minutes old, MUST name an `unavailable` outcome, and MUST say when no database exists. Its body MUST be at most 700 characters. `MAX_CHARS` MUST be `12000`.
- **FR-010**: `operator/systemd/` MUST hold a oneshot service, run under `flock -n` with `RuntimeMaxSec=90`, and a two-minute timer. `operator/wake-current.sh` MUST run the current worker version's deployed `operator/wake.py`, and MUST exit with status 4, without running the wake, when that version or file cannot be found.
- **FR-011**: `operator/README.md` MUST describe the wake, its dry-run status and its install steps as operator steps, and MUST drop the limit this spec removes.

## Out of scope

- **Acting.** Starting turns, pressing escalations and running queued actions
  are phase 2. The events' `would` text is a prediction, and nothing reads it
  as an instruction. An escalation is recorded once, on first sight, which is
  right for a dry-run night; phase 2's deadline lane re-arms from the pending
  escalations themselves, not from this event.
- **Rows for asks, grants, queued actions, work and claims.** These are
  phase 1. The packet and the seat check stay as they are.
- **Installing anything.** Copying the launcher, linking the units, enabling
  the timer and repointing the session hook at the landed brief are Operator
  actions on Bryan's word. They come after this spec lands and a worker
  carrying it is deployed.
- **Detecting stalls.** The epic's own stall timer stands. Deciding what the
  operator does about a quiet epic belongs to phase 2.
- **Retention.** Snapshots are stored only on change, and events are few.
  Pruning comes later, if the file grows.
- **Telling Bryan.** Telegram already carries escalations and questions. The
  wake sends nothing. Design decision 3 is open.
- **plate-solver's floor.** It is read only to be skipped.
- **An MCP server and a Temporal Schedule.** These are a later phase and the
  in-factory end state.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005]
  consumes: {}
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-006, FR-007, FR-008]
  consumes:
    US1: [operator/wake.py::wake]
US3:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-009, FR-010, FR-011]
  consumes:
    US1: [operator/wake.py::SCHEMA]
```
