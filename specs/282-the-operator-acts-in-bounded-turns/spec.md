---
state: landed
depends_on_landed: [280-the-floor-is-watched-with-no-session-open, 281-the-operator-keeps-its-state-in-rows]
---

# The operator acts in short, bounded turns

## Scope and authority

Bryan approved the stateless-operator design on 2026-12-06 ("i approve of the
design") and asked for it to be broken into specs. D-094 records that design,
in four phases. Spec 280 is phase 0, and spec 281 is phase 1. This spec is
phase 2. On 2026-12-08 at 8:39 AM CST, Bryan answered the design's open
decisions ("yes agree with your recommendations", and Opus 5.5 at xhigh as the
model). D-095 records those answers.

Before this spec, the wake only records the floor, and the rows only hold what
the Operator was granted. Acting still needs a long-lived session, the seat.
This spec makes the wake start a fresh, headless `claude -p` turn when an event
needs one, and closes what such a turn can touch:

- A turn reaches the floor only through one checked script, `operator/act.py`,
  which holds the bounds in code:
  - It presses only the escalation choice the bounds allow.
  - It answers only questions the wake recorded for Ergane.
  - It runs only queued rows that a landed bound allows.
- A turn loads no settings file from the host. Its whole permission surface is
  one landed template: `dontAsk`, an allowlist of `act.py` and `rows.py` verbs,
  narrow reads, deny rules, no MCP servers and no edit tools. Inside a turn,
  neither script accepts a path to write to.
- The seat check goes, before any turn acts. No session is special.
- The wake runs turns in two lanes:
  - A deadline turn (an escalation, or a question near its expiry) never waits.
  - Ordinary turns run one at a time, at most 6 an hour and 60 a day. They stop
    when the week's usage reaches 50%.
  - A turn that does not handle its event is retried once, then given up on.
- A queued row whose condition the floor now meets starts an ordinary turn,
  which runs it once.

**What stays with the Operator, on Bryan's word.**
- **Host installs.** These remain Operator steps: the timer's lanes, the hook
  repoint, and retiring the `away-mode` skill.
- **The bounds change.** So does the change to `operator/bounds.yaml` that lets
  a queued row run unattended (design decision 4). Bryan owns that file, and it
  changes only through a pull request he approves. No story edits it.
  `act.py` reads the landed copy, and refuses to run a queued row until the
  bound is there.
- **Release checks.** One real turn proves the allowlist denies what it should.
  A measurement confirms which account the turns draw on.

**Telling Bryan by Telegram** (design decision 3) is a factory change of its
own, and is out of scope here. Until it lands, asks reach Bryan through the
brief.

## What happens today

**Acting needs the seat.** Every press, answer and dispatch since 2026-11-29
has come from one session, the seat. When it ends, nothing acts. An escalation
then expires after its hour, and expiry kills the node, as it did for 269 US1
on 2026-10-31. The brief's `seat()` (`operator/session-brief.py`) tells every
other session to stay read-only until Bryan appoints it, and that appointment
is the handoff.

**The wake records what a turn would do, and nothing does it.** Spec 280's wake
writes events of class `deadline`, `needs_judgment` or `milestone`, each saying
what a turn `would` do, and its `main` refuses to run without `--dry-run`.

**A grant that waits on a condition is a row nobody runs.** Spec 281 stores
queued rows with a condition, an argv and an expiry, and lets one claimer hold
each. Nothing evaluates the condition or runs the argv.

**A headless turn would inherit this host's defaults.**
- `~/.claude/settings.json` sets `defaultMode: auto`.
- The checkout's `.claude/settings.local.json` holds the brief's hook and one
  allow rule.
- On 2026-12-08, `claude -p` (2.1.330) accepted `--setting-sources ""`, which
  loads no settings file, and `--permission-prompts none`, which denies anything
  that would prompt.
- Under `-p`, a settings file that fails validation is silently ignored.

**The usage window can be read without a model.** On 2026-12-08,
`claude -p "/usage"` printed `Current week (all models): 11% used · resets Dec 13,
7:59pm (America/Chicago)` and made no model request. This account shows no
five-hour line, so its window is the week.

That window counts every session on the account the login's credentials name:
Bryan's sessions and the operator turns. The subscription builders authenticate
with `CLAUDE_CODE_OAUTH_TOKEN`, which `scripts/ergane-env.sh` exports. Whether
that token is the same account was not measured.

## User Scenarios & Testing

### User Story 1 - A turn acts only through one checked script (Priority: P1)

As the Operator, I want every action a turn may take on the floor to go through
one script that checks it against the bounds, so that the bounds stop a wrong
action instead of relying on the model to avoid it.

**Independent Test**: Run `operator/act.py` against a temporary store,
`operator.db`, away-log and recording runner. Assert the commands it runs, the
rows it reads, the lines it appends and its exit statuses.

**Acceptance Scenarios**:

1. **Given** an unresolved escalation whose `choices` include `RETRY`, and an `escalation_pending` event for its workflow with target `ergane`, **When** `act.py press <escalation_id> RETRY --by "daemon turn 7"` runs, **Then** it runs exactly `build resolve <epic_id> <escalation_id> RETRY` through the deployed tree's CLI, exits 0, and appends one away-log line naming the escalation, its epic and node, and `RETRY`.
2. **Given** the same escalation, **When** `act.py press <escalation_id> KILL --by X` runs, **Then** it exits 1, says RETRY is offered so the bounds allow only RETRY, and runs nothing. **And** **Given** an escalation whose `choices` hold `KILL` but not `RETRY`, `KILL` is pressed and `RETRY` is refused. **And** `KILL_EPIC`, `PAUSE_EPIC` or any other choice exits 2 and runs nothing.
3. **Given** an escalation whose event has target `unknown`, **When** `press` runs, **Then** `act.py` resolves the epic's target itself, and presses only when the epic's `target_repo` has the same GitHub repository as the checkout's origin. **And** **Given** an escalation that is resolved, not in the store, has no `escalation_pending` event, or resolves to another repository, it exits 1, says why, and runs nothing.
4. **Given** an unresolved question with a `question_new` event for its workflow with target `ergane`, **When** `act.py answer <question_id> "<text>" --by X` runs, **Then** it runs `build answer <epic_id> <question_id> <text>` with the text as one argument, exits 0, and appends one away-log line with the question id and the first 200 characters of the answer. **And** an empty answer, one over 4000 characters, a resolved question, or one with no such event exits 1 or 2 and runs nothing.
5. **Given** `act.py status <epic_id>`, `act.py pending` or `act.py show <id>`, **When** it runs, **Then** it prints what it read, runs only read commands, and writes nothing. **And** `show` prints an escalation's choices and history, or a question's text, whichever the id names.
6. **Given** a queued row claimed as `daemon turn 9`, an active grant, an unexpired row, a landed `operator/bounds.yaml` whose `allowed_unattended` holds `action: run_granted_queued_row`, and `requires` that all hold, **When** `act.py run-row <queue_id> --by "daemon turn 9"` runs, **Then** it replaces `@landing_tip` with the landing tip's sha and `@current_worker` with the current worker version, runs the row's argv with that environment, records the outcome through `rows.py finish`, and appends one away-log line with the script's name and exit status.
7. **Given** any of these, **When** `run-row` runs, **Then** it exits 1, says which, runs nothing, and leaves the claim held:
   - the claim is held by someone else, or has finished;
   - the grant is not active;
   - the row is past its expiry;
   - the landed bounds lack `run_granted_queued_row`;
   - a `requires` entry is unknown or does not hold (the only known entry is `no_draining_pinned_epics`);
   - an argv element starts with `~`;
   - an `env` value starts with `@` and is neither known name;
   - the row's ran marker already exists: it ran before, and its outcome was not recorded.

   **And** a `--db` not named `<dir>/operator/operator.db` exits 2.
8. **Given** any command `act.py` runs, **When** it runs, **Then** it is an argv list, never run with `shell=True`, and no argument is put into a command string. The one fixed `bash -c` wrapper that evaluates `scripts/ergane-env.sh` passes the argv on as positional arguments. **And** `act.py` imports only the standard library.
9. **Given** `ERGANE_TURN_DIR` is set, as it is inside a turn, **When** any verb is given `--db`, `--store` or `--away-log`, in any spelling (`--db=x`, or a prefix such as `--away`), **Then** it exits 2 and does nothing: inside a turn every path comes from `ERGANE_OPS_DIR`. **And** `run-row` with a `--by` other than `daemon turn <the name of ERGANE_TURN_DIR's directory>` exits 1.
10. **Given** a turn that decides its event is beyond the bounds and records an ask for it, **When** `act.py defer <id> --reason "<text>" --by X` runs inside the turn, **Then** it writes `handled.json` into `ERGANE_TURN_DIR`, naming the id and the reason, and appends one away-log line. **And** outside a turn, `defer` exits 2. **And** an unresolved escalation whose `choices` hold `RETRY` or `KILL` cannot be deferred: `defer` exits 1 and says to press it.
11. **Given** a `--by`, a reason or an answer holding newlines, **When** `act.py` appends its away-log line, **Then** every run of whitespace becomes one space and the line is cut to 400 characters, so one write is always one line.

### User Story 2 - A turn's tools are closed, and no session is the seat (Priority: P1)

As the Operator, I want one landed settings template that gives a headless turn
nothing but `act.py`, a few `rows.py` verbs and narrow reads, and a brief that no
longer tells sessions to wait for an appointment, so that a turn can act safely
with nobody watching and no session has to be handed the seat.

**Independent Test**: Read `operator/turn-settings.json`, `operator/turn.md` and
`operator/session-brief.py` as text and as parsed data, and render the template
with fixture paths. Run `rows.py` with `ERGANE_TURN_DIR` set. No `claude`
process runs in this test.

**Acceptance Scenarios**:

1. **Given** `operator/turn-settings.json`, **When** it is parsed as JSON after rendering `{tree}`, `{checkout}` and `{ops}`, **Then** `permissions.defaultMode` is `dontAsk`, and `permissions.allow` is exactly the list in `plan.md`. That covers the `act.py` verbs `press`, `answer`, `run-row`, `defer`, `status`, `pending` and `show`; the `rows.py` verbs `ask`, `work` and `close-work`; and `Read` of the away-log, `<ops>/operator/**`, `<ops>/turns/**` and the checkout, each as an absolute path rule starting `//`.
2. **Given** the same file, **Then** every `Bash` allow rule starts `Bash(python3 -I {tree}/operator/` followed by `act.py ` or `rows.py `, then one verb and ` *)`. **And** no allow rule names `Write`, `Edit`, `NotebookEdit`, `Agent`, `Skill`, `WebFetch`, `WebSearch`, `EnterWorktree`, `ExitWorktree`, an MCP tool, `bash`, `sh`, `uv`, `git`, `gh`, `temporal`, `systemctl` or `systemd-run`. **And** `permissions.deny` holds each of those, and the `rows.py` verbs `grant`, `close-grant`, `answer`, `import-packet`, `queue`, `claim`, `finish` and `expire`.
3. **Given** the same file, **Then** its only hook is `SessionStart`, which runs `python3 -I {tree}/operator/session-brief.py --checkout {checkout}`. **And** it names no other placeholder, and sets `enableAllProjectMcpServers` to `false`.
4. **Given** `operator/turn.md`, **When** it is read, **Then** it is at most 6000 characters, and says:
   - a turn acts only through the allowed commands, and a denial means stop and record an ask;
   - a deadline turn presses or answers first, and reasons after;
   - a turn never records a grant;
   - anything beyond the bounds is recorded with `rows.py ask`, then marked with `act.py defer`;
   - a queued row is run with `act.py run-row` under the claim name in the prompt;
   - a turn stops when its event is handled.
5. **Given** `operator/session-brief.py`, **When** the brief is built for any session id, or none, **Then** it contains no sentence telling a session it is not the seat or must stay read-only, and does not read the packet's `ownership`. **And** the `Seat` section is replaced, in the same place, by `Operators`, which says every session in the checkout acts within the bounds, and that queued actions are claimed through `rows.py`.
6. **Given** `ERGANE_TURN_DIR` is set, **When** any `rows.py` verb is given `--db` or `--away-log`, in any spelling argparse accepts (`--db=x`, or a prefix such as `--away`), **Then** it exits 2 and writes nothing. **And** with `ERGANE_TURN_DIR` unset, both flags work as before.
7. **Given** `operator/README.md`, **When** it is read, **Then** it lists `act.py`, `turn-settings.json` and `turn.md`, says the seat check is gone, and says installing the turn lanes is an Operator step.

### User Story 3 - The wake runs turns in two lanes (Priority: P1)

As the Operator, I want the wake to start a headless turn for each event that
needs one, with deadline turns never waiting and ordinary turns capped, timed
and stopped at the usage ceiling, so that the floor is handled with no session
open and no turn runs away.

**Independent Test**: Call `operator/turns.py` with a temporary `operator.db`
holding wake events, and a runner that records `systemd-run`, `systemctl` and
`claude` and answers them from a table, while `rows.py` calls run for real
against the temporary database. Use fixture result files. Assert the turns
rows, the claims, the argv started and the reasons recorded.

**Acceptance Scenarios**:

1. **Given** an unclaimed `deadline` event whose wake is less than an hour old, **When** `act_on(db, now, lanes={"deadline"})` runs, **Then** it records a `turns` row with lane `deadline`, claims the event as `daemon turn <turn_id>` through `rows.py claim` with a 12-minute lease, starts one transient unit whose `RuntimeMaxSec` is 600, and the row's outcome is `running`.
2. **Given** an ordinary turn already running, **When** a new `deadline` event arrives, **Then** a deadline turn still starts. **And** **Given** a new `needs_judgment` event, no second ordinary turn starts, and the wake records `held: an ordinary turn is running` for it.
3. **Given** 6 ordinary turns started in the last 60 minutes, or 60 in the last 24 hours, **When** a `needs_judgment` event has no claim, **Then** no turn starts, and the wake records `held: cap 6/h` or `held: cap 60/24h` for it. **And** deadline turns are never held by a cap. **And** an event held on one wake starts a turn on a later one, once nothing holds it, while its wake is less than an hour old.
4. **Given** `claude -p /usage` printing `Current week (all models): 50% used`, a percentage above that, or text with no such line, **When** an ordinary turn would start, **Then** it does not start, and the wake records `held: usage 50%` or `held: usage unreadable`. **And** **Given** `49% used`, it starts. **And** a reading less than 10 minutes old is reused rather than read again. **And** a deadline turn starts without the usage being read.
5. **Given** a started turn, **When** its argv is read, **Then** it is the `claude -p` command in `plan.md`. That covers `--model claude-opus-5-5`, `--effort xhigh`, `--permission-mode dontAsk`, `--permission-prompts none`, `--setting-sources ""`, `--settings` naming the rendered template, `--strict-mcp-config` with no servers, `--append-system-prompt-file` naming the deployed `turn.md`, `--output-format json` and `--session-id`, in a unit whose environment sets `BASH_DEFAULT_TIMEOUT_MS` and `BASH_MAX_TIMEOUT_MS` to 1800000. **And** its prompt names the lane, the claim name, and the event's class, kind, subject and detail.
6. **Given** a turn whose unit has stopped, whose result holds `is_error` false, and whose event is handled, **When** the next wake runs, **Then** the `turns` row records `ended_at`, the session id, the token counts, the number of permission denials and outcome `done`. **And** the claim is finished `done`. **And** the session's transcript is copied to `$ERGANE_OPS_DIR/turns/<turn_id>/transcript.jsonl`. An escalation or question event is handled when its store row is resolved, or when the turn's `handled.json` names it (US1-S10). Any other event is handled when its turn ends without an error.
7. **Given** a turn whose unit has stopped with no result, with `is_error` true, or with its event not handled, **When** the next wake runs, **Then** the row's outcome is `killed`, `failed` or `unhandled`, and the claim is left unfinished. Once its lease lapses, a later wake reclaims it and starts one more turn. **And** after two turns for one claim, not counting a turn that never started, the claim is finished `failed` and the wake records `held: 2 turns did not handle it`.
8. **Given** `wake.py --act deadline,judgment --checkout <c>`, **When** it runs, **Then** it records the wake exactly as `--dry-run` does, then runs `act_on` with those lanes. **And** `wake()` itself is unchanged. **And** with neither `--dry-run` nor `--act`, it exits 2, names both, and writes nothing. **And** a lane name other than `queue`, `deadline` or `judgment` exits 2. **And** `--act` run from source with `-c`, where there is no file to find `turns.py` beside, exits 2. **And** `--act` with a `--db` that is not named `<dir>/operator/operator.db` exits 2 and writes nothing.
9. **Given** events of target `unknown`, events whose wake is more than an hour old, and `deadline` events for an escalation or question no longer pending in the last stored snapshot, **When** `act_on` runs, **Then** no turn starts for them, except that an `escalation_pending` event of target `unknown` still gets a deadline turn.
10. **Given** the brief's wake section, **When** a `turns` table exists, **Then** it adds one line with the running turns, the last 24 hours by lane and outcome, and the latest `held:` reason, and its title is unchanged.

### User Story 4 - A queued action runs once, when its condition is met (Priority: P2)

As the Operator, I want the wake to notice when the floor meets a queued row's
condition and start an ordinary turn to run it, so that a grant like "after 280
lands, dispatch 281" happens without anyone watching for it.

**Independent Test**: Fill `operator.db` with grants, queued rows and wake
snapshots and events. Call `due_rows` and `act_on` with the `queue` lane.
Assert which rows are due, which expire and which turns start.

**Acceptance Scenarios**:

1. **Given** a pending row with `when` `{"epic": "epic-280-x", "status": "COMPLETED"}` and an `epic_completed` event for `epic-280-x`, **When** `due_rows(db, now)` runs, **Then** it returns that row. **And** with no such event, it does not.
2. **Given** a `when` of `{"node": "us3", "epic": "epic-280-x", "state": "MERGED"}` and a `node_merged` event for that node, **Then** the row is due. **And** a `when` of `{"landing_tip_moved": true}` is due after a `landing_tip_moved` event.
3. **Given** a `when` with any other key, or an event whose wake is older than the row's `created_at`, **Then** the row is not due. **And** with the `queue` lane, a pending row with an unknown `when` form is held as `held: unreadable when` and never claimed.
4. **Given** a pending row past its `expires_at`, **When** `act_on` runs with the `queue` lane, **Then** `rows.py expire --id <queue_id> --by daemon` sets it to `expired`, one away-log line says so, and no turn starts. **And** `rows.py expire` refuses a row that is not `pending` or not yet past its expiry, and writes nothing.
5. **Given** a due row with an active grant and the `queue` lane, **When** `act_on` runs, **Then** the wake claims the row as `daemon turn <turn_id>` through `rows.py claim`, and an ordinary turn starts whose prompt names the queue id and the exact `act.py run-row <queue_id> --by "daemon turn <turn_id>"` command. **And** that turn counts against the ordinary lane's caps and usage ceiling. **And** a due row whose grant is not active starts no turn.
6. **Given** a queued row's turn has ended and the row's claim is still unfinished, **When** the next wake reaps it, **Then** the turn is `unhandled`, and once the claim lapses the `claimed` row is due again and retried as US3-S7 describes, unless its ran marker exists: then its claim is finished `failed` with the note `ran, outcome not recorded`, and it is never retried. After two turns, its claim is finished `failed` with the note `turn ended without run-row`, which moves the row to `failed`. **And** a `claimed` row past its expiry whose claim has lapsed is finished `failed` with the note `expired while claimed`.
7. **Given** the `queue` lane is not in `--act`, **When** a row is due, **Then** no turn starts for it, and the brief labels it `due`.
8. **Given** a due row whose `requires` holds `no_draining_pinned_epics` while a running epic's `worker_revision` differs from the current version, or holds an unknown entry, **When** `act_on` runs with the `queue` lane, **Then** the row is not claimed, keeps its state, and is held as `held: requires no_draining_pinned_epics` or `held: requires unknown <entry>`. **And** once every running epic is on the current version, it starts a turn.

## Functional Requirements

- **FR-001**: `operator/act.py` MUST be the only path by which a turn presses an escalation, answers a question or runs a queued row. It MUST never use `shell=True` or put an argument into a command string, MUST import only the standard library, and MUST append one away-log line for each write it makes.
- **FR-002**: `press` MUST allow `RETRY` only when the escalation offers it, and `KILL` only when it offers `KILL` and not `RETRY`. It MUST refuse every other choice, any resolved escalation, and any whose epic is not Ergane's.
- **FR-003**: `answer` MUST answer only an unresolved question that has a `question_new` event with target `ergane`, with a nonempty answer of at most 4000 characters, passed as one argument.
- **FR-004**: `run-row` MUST run a queued row only when the caller holds its unfinished claim, its grant is active, it is unexpired, every `requires` entry is known and holds, and the landed `operator/bounds.yaml` lists `run_granted_queued_row` under `allowed_unattended`. It MUST mark the row as run before its argv starts, refuse a row already marked, and record the outcome through `rows.py finish`.
- **FR-005**: `operator/turn-settings.json` MUST set `dontAsk`, and MUST allow exactly the `act.py` and `rows.py` verbs and the reads `plan.md` lists. It MUST deny the edit, agent, skill, worktree and web tools, the raw shell verbs, and the `rows.py` verbs a turn may not use. It MUST set no hook but the brief's `SessionStart`.
- **FR-006**: The brief MUST NOT gate on a seat. It MUST NOT read the packet's `ownership`, and MUST say that every session in the checkout acts within the bounds.
- **FR-007**: `operator/turns.py` MUST start each turn as a transient user unit with a hard runtime limit: 600 seconds for a deadline turn and 1800 for an ordinary one. It MUST claim the event or queued row before starting, and finish the claim `done` only when the event was handled. A turn that does not handle its event MUST leave the claim to lapse and be retried once. After a second such turn, the claim MUST be finished `failed`.
- **FR-008**: Deadline turns MUST NOT wait for an ordinary turn, a cap or the usage reading. Ordinary turns MUST run one at a time, at most 6 in any 60 minutes and 60 in any 24 hours, and MUST NOT start while the week's usage reads 50% or more, or cannot be read.
- **FR-009**: Every turn MUST run `claude -p` with the model, effort, permission and settings flags `plan.md` gives, loading no settings file from the host.
- **FR-010**: `wake()` MUST stay unchanged. `main` MUST accept `--act` with lanes from `queue`, `deadline` and `judgment`, and MUST record the wake before acting.
- **FR-011**: `due_rows` MUST treat a queued row as due only when a wake event recorded after the row's `created_at` meets its `when`. A due row whose `requires` fails MUST NOT be claimed, and MUST keep its state. A pending row past its expiry MUST be set to `expired` by a new `rows.py expire` verb, which keeps `rows.py` the only writer of the `queue` table, and MUST start no turn. A `claimed` row whose daemon-turn claim lapsed unfinished MUST be due again until it has had two turns, unless it is marked as run; a marked row whose outcome was not recorded MUST be finished `failed` and never run again. Once past its expiry, a claimed row with a lapsed claim MUST be finished `failed`.
- **FR-012**: The `turns` table MUST record each turn's lane, claim, unit, times, session id, token counts, permission denials and outcome. The brief MUST show the running turns, the last 24 hours by lane and outcome, and the latest held reason.
- **FR-013**: Inside a turn (`ERGANE_TURN_DIR` set), `act.py` MUST refuse every path flag in any spelling, and `run-row` MUST accept only the turn's own claim name. Its away-log lines MUST be one line each, at most 400 characters.
- **FR-014**: Inside a turn, `rows.py` MUST refuse `--db` and `--away-log` in any spelling, and outside one it MUST behave as before.

## Out of scope

- **Installing the lanes.** These are Operator steps on Bryan's word:
  - adding `ERGANE_OPERATOR_LANES` to the installed service;
  - repointing the hook at the landed brief;
  - retiring or rewriting the `away-mode` skill;
  - the bounds change that lets a queued row run unattended.
- **Telegram for operator asks** (design decision 3). It is a factory change,
  and a spec of its own.
- **`mode: direct`.** A queued row with mode `direct` is run by a turn here,
  like a `model` row. Running one with no model waits until the dispatch scripts
  are trimmed.
- **Retiring the seat** (phase 3): deleting the packet, the handoff skills and
  the seat memory. Those are removals on Bryan's word.
- **plate-solver.** Its events are never recorded by the wake, and `act.py`
  refuses its escalations and questions.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-013]
  consumes: {}
US2:
  depends_on: []
  implements: [FR-005, FR-006, FR-014]
  consumes: {}
US3:
  depends_on: []
  depends_on_merged: [US2]
  implements: [FR-007, FR-008, FR-009, FR-010, FR-012]
  consumes:
    US2: [operator/turn-settings.json]
US4:
  depends_on: []
  depends_on_merged: [US3]
  implements: [FR-011]
  consumes:
    US3: [operator/turns.py::act_on]
```
