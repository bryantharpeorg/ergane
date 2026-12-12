---
state: draft
depends_on_landed: [286-the-operator-serves-every-repository-ergane-builds]
---

# Each repository acts under its own bounds and limits

## Scope and authority

Spec 286 gives every repository Ergane builds the same operator: its own rows,
brief, bounds file, checkout, session hooks and wake events. Bryan asked why
plate-solver's operator is still not treated just like Ergane's, and said he
expects each repository to be kept apart from the others. Two things in 286
stay unequal:

1. **Actions.** Only Ergane's turns may press an escalation button, answer a
   question or run a queued row. Another repository's turns observe and ask
   (286's decision 9). `operator/act.py`'s rules are coded from Ergane's own
   `operator/bounds.yaml`, and `rows.py queue` refuses another repository's
   grant.
2. **Limits.** Every repository shares one ordinary turn at a time and one
   hourly and daily limit (286's decision 8).

On 2026-12-12 at 5:42 AM Bryan chose to land 286 first and to put both into a
focused follow-up, in his words: "Go ahead and draft the follow up spec as soon
as you can". This is that spec. D-101 records his requirement, and that this
spec supersedes 286's decisions 8 and 9 for what it builds. How it builds them,
its defaults included, is this draft's design, not Bryan's words.

**What the spec builds.** Three stories:

1. **Each repository has its own ordinary turn and limits** (US1). The one
   ordinary turn at a time, 6 an hour and 60 a day become each repository's,
   inside the one usage ceiling, which stays shared because it is read for the
   one Claude account (D-095).
2. **A turn cannot choose its repository** (US2). Inside a turn, `act.py`
   takes the repository from the turn the wake started, found through the
   turn's own systemd unit, and never from a value the turn's command line can
   set.
3. **A turn acts only as its own repository's landed bounds allow** (US3).
   `act.py` checks every press, answer and queued row against four named
   entries in the landed `operator/bounds.yaml` of the turn's own repository,
   read from GitHub at that repository's landing branch. A missing or
   unreadable file refuses; nothing falls back to Ergane's. `rows.py queue`
   accepts another repository's grant again.

**What stays with the Operator, on Bryan's word, after landing.** Adding the
two press entries the plan names to Ergane's bounds, through Bryan's own pull
request, before the deploy that carries US3; plate-solver's first bounds, through Bryan's own
pull request in plate-solver's repository; the worker deploy; the real-unit
check; and plate-solver's move from its packet seat onto rows, which waits for
this spec (plan: "Operator steps after landing"). The Ergane operator never
acts on plate-solver's floor and never writes its packet: plate-solver's own
operator records its rows and freezes its packet.

No story writes `operator/bounds.yaml` in any repository (286's US9 refuses a
node diff that does), and no story edits a settings file, a hook, a unit, an
installed skill or `operator.db` on this host.

## What happens today

Measured on tharpebox on 2026-12-12, read-only, at `01602660` (spec 287
landed, spec 286 a draft). Spec 286 is not landed; where it changes what
follows, its design is named as such.

- **Actions are coded from Ergane's bounds.** `act.py` presses RETRY while it
  is offered and KILL only when it is not, for any escalation whose event
  target is `ergane`, and reads no bounds file to do it. It answers any
  `ergane` question. It runs a queued row only when Ergane's landed bounds hold
  `- action: run_granted_queued_row`, which they do not today. 286 makes
  `act.py` refuse `press`, `answer` and `run-row` outright for any other
  repository (`turns for <slug> observe and ask`) and makes `rows.py queue`
  refuse another repository's grant.
- **Ergane's bounds name actions only in prose.** `operator/bounds.yaml` grants
  `escalation_buttons` ("RETRY while the ladder has budget; node-only KILL when
  it has none") and `answer_spec_interpretation_questions`, with no entry a
  script reads except `run_granted_queued_row`. plate-solver's seat holds a
  standing approval to press RETRY only; KILL stays Bryan's.
- **One ordinary turn and one set of limits for the host.** The ordinary and
  queue lanes start a turn only when no ordinary turn is running and fewer than
  6 started in the last hour and 60 in the last day, all repositories counted
  together, and the week's usage reads under 50%. The deadline lane has none of
  these limits.
- **A turn's repository is an environment variable.** Under 286 the wake starts
  another repository's turn with `ERGANE_OPERATOR_REPO=<slug>`, and `act.py`
  and `rows.py` take the repository from it. Claude Code documents that an
  allow rule "matches past only certain known-safe variables" and does not list
  them, and that a Bash rule "isn't a security boundary around the program".
- **A factory target's checkout is not private to the operator.** plate-solver
  is its own factory target, so every node of its epics works in a linked
  worktree of `~/code/plate-solver`, sharing its refs and configuration. That
  checkout has two remotes, `origin` (`bryantharpeorg/plate-solver`) and
  `slalom` (`tharpeslalom/plate-solver`), and `gh` picks `origin` only because
  `remote.origin.gh-resolved` is `base`.
- **Turns are rare.** The live `operator.db`, at rows schema 2, holds one turn
  (ordinary, done, 2026-12-11) and, from 2026-12-11 15:18 UTC to 2026-12-12
  06:43 UTC, 20 milestone events, one `needs_judgment` event and no deadline
  event.

## User Scenarios & Testing

### User Story 1 - Each repository has its own ordinary turn and limits (Priority: P1)

As the Operator, I want each repository's ordinary turns to wait only for that
repository's own running turn and its own hourly and daily counts, with every
repository still stopped by the one usage ceiling, so that a busy floor in one
repository never holds another's turns.

**Independent Test**: Drive `turns.act_on` with spec 282 US3's rig: stubbed
runners, a temporary `operator.db` holding operator repositories, events, turns
history and queued rows, and fixed clocks. No `systemd-run`, `systemctl` or
`claude` process runs.

**Acceptance Scenarios**:

1. **Given** the `judgment` lane on, `plate-solver` active, and an ordinary turn running for an `ergane` `needs_judgment` event, **When** a wake acts, **Then** a `plate-solver` `needs_judgment` candidate starts an ordinary turn, and a second `ergane` candidate is held with `held: an ordinary turn is running`. **And** with an ordinary turn running for `plate-solver`, a second `plate-solver` candidate is held with `held: an ordinary turn is running (plate-solver)`, and an `ergane` candidate starts.
2. **Given** six ordinary `ergane` turns started 3,590 seconds ago, or sixty started 86,390 seconds ago, **When** a wake acts, **Then** an `ergane` candidate is held with `held: cap 6/h` or `held: cap 60/24h`, and a `plate-solver` candidate starts. **And** the same counts of `plate-solver` turns hold a `plate-solver` candidate with `held: cap 6/h (plate-solver)` or `held: cap 60/24h (plate-solver)`, and an `ergane` candidate starts. **And** a turn whose note begins `never started` counts for no repository, and a turn whose claim names no event and no queued row counts as `ergane`'s.
3. **Given** the week's usage reading 50%, or unreadable, **When** ordinary candidates of `ergane` and `plate-solver` are due, **Then** each is held with `held: usage 50%` or `held: usage unreadable`, the `plate-solver` reason ending ` (plate-solver)`, and the usage is read once for both.
4. **Given** the `queue` lane on, a due queued row whose grant is scoped to `plate-solver`, and an ordinary turn running for `ergane`, **When** a wake acts, **Then** the row's turn starts, and a due `ergane` queued row is held with `held: an ordinary turn is running`. **And** a turn started for a queued row counts toward its grant's repository's limits.
5. **Given** an ordinary turn running for each repository and each at 6 turns in the last hour, **When** deadline events of `ergane` and `plate-solver` are due with the `deadline` lane on, **Then** each starts a deadline turn, no usage is read for them, and no deadline turn counts toward any repository's ordinary limits.
6. **Given** `operator/turns.py`, **When** it is read, **Then** `ORDINARY_SLOTS` is 1, `CAP_HOUR` 6, `CAP_DAY` 60 and `USAGE_CEILING` 50. **And** with `CAP_HOUR` set to 2 by the test and two ordinary `ergane` turns in the last hour, an `ergane` candidate is held with `held: cap 2/h`. **And** `SCHEMA_VERSION` is still 1, and a database `act_on` has acted on holds exactly the turns tables and `turns` columns spec 282 creates. **And** `operator/README.md`'s `## Turns` holds the plan's sentence on each repository's limits word for word, in place of spec 282's sentence on ordinary turns.
7. **Given** turns the wake started for an `ergane` event, an `unknown` event, a `plate-solver` event and a `plate-solver` queued row, **When** `claim_repo` reads each turn's claim, **Then** it gives `ergane`, `ergane`, `plate-solver` and `plate-solver`, matching each turn's argv: no `ERGANE_OPERATOR_REPO` for the first two and `ERGANE_OPERATOR_REPO=plate-solver` for the others.

### User Story 2 - A turn cannot choose its repository (Priority: P1)

As Bryan, I want `act.py` to take a turn's repository from the turn the wake
started, through the systemd unit the turn runs in, so that no command a turn
writes can make it act as another repository.

**Independent Test**: Call `act.main` in-process with spec 282 US1's recording
runner, a temporary `operator.db` holding operator repositories, events, queued
rows and `turns` rows, and the module's `CGROUP` pointed at a file under
`tmp_path`. No real `/proc` file is asserted on.

**Acceptance Scenarios**:

1. **Given** `ERGANE_TURN_DIR` set to `<ops>/turns/7`, a cgroup file whose path names the unit `ergane-operator-turn-7-0123abcd.service`, and turn 7's row `running` with unit `ergane-operator-turn-7-0123abcd` and the claim of a `plate-solver` event, **When** `status`, `pending` or `show` runs with `ERGANE_OPERATOR_REPO=plate-solver`, **Then** it reads as spec 286 left it. **And** with `ERGANE_OPERATOR_REPO` unset or `ergane`, every verb exits 1 with `act: refused: turn 7 is for plate-solver`, calls no runner, and leaves the database, the store and the away-log unchanged.
2. **Given** that cgroup file, **When** `ERGANE_TURN_DIR` names `<ops>/turns/8`, or no `turns` row has id 7 and that unit, or turn 7's outcome is `done`, **Then** every verb exits 1 naming the cause, calls no runner and changes nothing. **And** with `ERGANE_TURN_DIR` set and the cgroup file unreadable, every verb exits 1 the same way.
3. **Given** turn 7 for `plate-solver`, **When** `press`, `answer`, `run-row` or `defer` gives a `--by` other than `daemon turn 7`, **Then** it exits 1 and calls no runner.
4. **Given** turn 7's claim names an `ergane` event, an `unknown` event, or a queued row whose grant has no `repo_scope` row, with `ERGANE_OPERATOR_REPO` unset, **When** `defer` runs for a question with `--by "daemon turn 7"`, **Then** it records the deferral as spec 286 left `defer` for `ergane`.
5. **Given** a cgroup file whose path names no turn unit, such as one ending `app.slice/tmux-spawn-1.scope` or `app.slice/ergane-worker@abcdef12.service`, **When** any verb runs with `ERGANE_TURN_DIR` set, **Then** the repository is `ERGANE_OPERATOR_REPO`, or `ergane` when it is unset, as spec 286 left it. **And** with `ERGANE_TURN_DIR` unset the cgroup file is not opened.
6. **Given** `act.py`'s `TURN_UNIT`, **When** path components are matched, **Then** `ergane-operator-turn-7-0123abcd.service` matches with turn id 7, and `ergane-operator-turn-7-0123abcd.scope`, `ergane-operator-turn-7-0123ABCD.service`, `ergane-operator-turn-x-0123abcd.service` and `my-ergane-operator-turn-7-0123abcd.service` do not, nor does a match inside a longer component. **And** `act.py`'s `claim_repo` and `operator/turns.py`'s `claim_repo` give the same repository for every claim the test builds: events of `ergane`, `unknown` and `plate-solver`, queued rows with and without a `repo_scope` row for their grant, and a claim naming neither.

### User Story 3 - A turn acts only as its own repository's landed bounds allow (Priority: P1)

As Bryan, I want `act.py` to press, answer or run a queued row only when the
landed bounds of the turn's own repository grant it, by name, read from GitHub
at that repository's landing branch, so that a plate-solver turn does exactly
what plate-solver's bounds allow and nothing that only Ergane's allow.

**Independent Test**: Call `act.main` in-process with spec 282 US1's recording
runner, whose stubbed `git` and `gh` answers are the test's own fixtures, a
temporary `operator.db` and store, and turns bound as US2 binds them. Run
`rows.py` against temporary databases. Read `operator/turn.md` and
`operator/README.md`, and render a started turn's `turn.md` as spec 287's
tests do.

**Acceptance Scenarios**:

1. **Given** a `plate-solver` turn, `plate-solver` active at P on `main`, P's origin `https://github.com/o/plate-solver.git`, and landed bounds granting only `escalation_retry`, **When** `press <id> RETRY` runs for a `plate-solver` escalation that offers RETRY, **Then** `act.py` reads P's origin, then `repos/o/plate-solver/contents/operator/bounds.yaml?ref=main`, then runs `ergane build resolve` with RETRY, and its away-log line carries `(plate-solver)`. **And** for an escalation offering KILL and not RETRY, `press <id> KILL` exits 1 naming `escalation_kill_node` and runs no resolve. **And** `answer` on a `plate-solver` question exits 1 naming `answer_spec_interpretation_questions` and runs no answer.
2. **Given** an `ergane` turn and Ergane's landed bounds granting `escalation_retry`, `escalation_kill_node` and `answer_spec_interpretation_questions`, **When** `press` and `answer` run, **Then** each reads the bounds once, with spec 282's `gh api repos/{owner}/{repo}/contents/operator/bounds.yaml?ref=ergane-buildout` read in the Ergane checkout, after every check spec 282 makes, and then acts as spec 282 left it. **And** bounds holding `escalation_buttons` and no `escalation_retry` refuse a RETRY press naming `escalation_retry`.
3. **Given** a `plate-solver` turn, **When** it presses an `ergane` escalation, answers an `ergane` question, or presses an escalation whose event target is `unknown`, **Then** it exits 1 naming the event's target before any bounds read. **And** an `ergane` turn pressing a `plate-solver` escalation exits 1 before any bounds read. **And** with Ergane's bounds granting all four entries and plate-solver's granting none, no `plate-solver` press, answer or queued row runs, and no runner call made for a `plate-solver` turn is Ergane's bounds read.
4. **Given** a `plate-solver` press that every other check allows, **When** P's origin cannot be read, the origin is not `github.com/<owner>/<repo>`, the bounds read exits non-zero (as it does for a repository with no bounds file), its content is not base64 or not UTF-8, the bounds hold `${NOSUCH}`, or `plate-solver` has no active row, **Then** `act.py` exits 1 with `act: refused:` and the cause, runs no action, and makes no other bounds read. **And** no runner call reads the bounds from a local ref or from a file in P, and none reads Ergane's bounds.
5. **Given** a landed bounds text, **When** its grants are read, **Then** a name is granted only by a line `  - action: <name>`, indented two spaces with nothing after the name, inside the `allowed_unattended:` block. **And** blank and comment lines do not end the block and any other line at column 0 does. **And** the same name under `candidates:` or `always_ask:`, indented further, in quotes, followed by a comment, or misspelled grants nothing. **And** a text with no `version:` line at column 0, with two, or whose version is anything but `1` (such as `2` or `"1"`) refuses every action with `act: refused:` naming the version, for `ergane` and `plate-solver` alike.
6. **Given** a `plate-solver` turn that claimed a `plate-solver` queued row, **When** `run-row` runs with bounds granting `run_granted_queued_row`, **Then** the row runs as spec 282 runs it, with `@landing_tip` read from `repos/o/plate-solver/branches/main`. **And** without that entry it exits 1 naming `run_granted_queued_row` and leaves the claim, the row and the ran marker as they were. **And** an `ergane` turn's `run-row` of a `plate-solver` row, and a `plate-solver` turn's of an `ergane` row, exit 1 before any bounds read.
7. **Given** an unresolved escalation offering RETRY, or offering KILL and not RETRY, **When** `defer` runs for it in a turn of its repository, **Then** it exits 1 with spec 282's `press it` refusal when that repository's bounds grant the press spec 282's rule allows, after one bounds read, and records the deferral when they lack it or cannot be read. **And** a question, a resolved escalation and an escalation offering neither choice are deferred with no bounds read.
8. **Given** an active `plate-solver` grant, **When** `rows.py queue --grant <it>` runs with an `epic` condition, **Then** the queued row is written and is its grant's repository's. **And** with a `landing_tip_moved` condition it exits 1 and writes nothing. **And** an `ergane` grant's row queues on either condition as spec 286 left it. **And** `ROWS_SCHEMA_VERSION` is still 3, and `ROWS_SCHEMA` is unchanged.
9. **Given** `operator/turn.md` and `operator/README.md`, **When** they are read, **Then** `turn.md` holds the plan's two sentences word for word, the first in place of spec 286's sentence that another repository's turns observe and ask, and spec 287's checks of a started turn's rendered `turn.md` hold: its 12 full commands each match one allow rule and no deny rule, no `act.py` or `rows.py` verb is named in another form, and rendered with a 128-character tree path it is at most 6000 characters. **And** the README's `## Turns` holds the plan's four sentences word for word.
10. **Given** Ergane's `operator/bounds.yaml` as landed at this spec's base, version 1, pasted byte for byte into the test, **When** an `ergane` turn reads it as its landed bounds, **Then** it is accepted with no refusal and, of the four entries, grants exactly `answer_spec_interpretation_questions`, so a RETRY press is refused naming `escalation_retry` and an answer runs. **And** with the plan's two-line edit applied to that text, of the four it grants `escalation_retry`, `escalation_kill_node` and `answer_spec_interpretation_questions`, and the press runs. **And** the worktree's own `operator/bounds.yaml`, read the same way with `HOME` set under `tmp_path`, is accepted with no refusal.

## Functional Requirements

- **FR-001**: The ordinary and queue lanes MUST hold a candidate while its repository has `ORDINARY_SLOTS` ordinary turns starting or running, or `CAP_HOUR` ordinary turns started in the last 3,600 seconds, or `CAP_DAY` in the last 86,400 seconds, counting only that repository's turns and never one whose note begins `never started`. `ORDINARY_SLOTS` MUST be 1, `CAP_HOUR` 6 and `CAP_DAY` 60.
- **FR-002**: The usage ceiling MUST stay one for the host: `USAGE_CEILING` 50, read and reused as spec 282 reads it, holding every repository's ordinary candidates alike.
- **FR-003**: A turn's repository for these counts MUST be `claim_repo` of its claim: an event's target, `ergane` for `ergane` and `unknown`; a queued row's grant's repository; and `ergane` when the claim names neither. It MUST equal the repository the wake started the turn for.
- **FR-004**: A hold for `ergane` MUST read as spec 282's text exactly; a hold for another repository MUST be the same text followed by ` (<slug>)`. The hourly and daily labels MUST follow `CAP_HOUR` and `CAP_DAY`.
- **FR-005**: The deadline lane, its pass, the lane switches, `MAX_TURNS_PER_CLAIM` and the turn time limits MUST stay as spec 286 left them; a deadline turn MUST neither wait on nor count toward any ordinary limit. `operator/README.md` MUST say that each repository has its own ordinary turn and limits under the one usage ceiling.
- **FR-006**: With `ERGANE_TURN_DIR` set, `act.py` MUST read its own cgroup, and when a component of its path names a turn unit, MUST take the repository from that turn's `turns` row, as `claim_repo` of its claim. It MUST refuse every verb, running nothing, when no row has that turn id and unit, the row is not `starting` or `running`, `ERGANE_TURN_DIR` does not name that turn's folder, `ERGANE_OPERATOR_REPO`, or `ergane` when it is unset, is not that repository, or the cgroup cannot be read.
- **FR-007**: Inside a turn unit, `press`, `answer`, `run-row` and `defer` MUST refuse a `--by` other than `daemon turn <turn id>`.
- **FR-008**: With `ERGANE_TURN_DIR` unset, or set while the cgroup names no turn unit, `act.py` MUST take the repository as spec 286 left it. `act.py`'s `claim_repo` MUST give the same answers as `operator/turns.py`'s.
- **FR-009**: `act.py` MUST press RETRY only when the acting repository's landed bounds grant `escalation_retry`, press KILL only when they grant `escalation_kill_node`, answer only when they grant `answer_spec_interpretation_questions`, and run a queued row only when they grant `run_granted_queued_row`, each after every check spec 282 and spec 286 make, which stay its ceiling.
- **FR-010**: `act.py` MUST read `ergane`'s landed bounds with spec 282's read, and another repository's as `repos/<owner>/<repo>/contents/operator/bounds.yaml?ref=<landing branch>` through `gh api`, `<owner>/<repo>` taken from that repository's checkout's `origin` and refused unless it is a GitHub repository. It MUST apply spec 286's placeholder rule to the decoded text, MUST refuse on any failed read, decoding or placeholder, MUST NOT read the bounds from a local ref or a working copy, and MUST NOT read any repository's bounds but the acting one's.
- **FR-011**: A name MUST be granted only by a line that is exactly two spaces, `- action: `, and the name, inside a top-level `allowed_unattended:` block, which a blank or comment line does not end and any other line at column 0 does. No other entry grants anything. A landed bounds text MUST hold exactly one `version:` line at column 0, whose value is `1`; any other text MUST refuse every action. Ergane's version-1 file as landed at this spec's base MUST be accepted unchanged.
- **FR-012**: `press` and `answer` MUST act only on an event recorded for the acting repository. For `ergane` an `unknown` escalation keeps spec 282's recovery against the Ergane checkout's origin; another repository MUST refuse an `unknown` target.
- **FR-013**: `run-row` MUST refuse a queued row whose grant is not the acting repository's, and MUST read `@landing_tip` from that repository's landing branch. The row MUST otherwise run exactly as spec 282 runs it.
- **FR-014**: `defer` MUST refuse an unresolved escalation only when the acting repository's landed bounds grant the press spec 282's rule allows for it, and MUST read no bounds for a question, a resolved escalation or an escalation offering neither RETRY nor KILL. Spec 286's refusal of every press, answer and run-row for another repository MUST be gone.
- **FR-015**: `rows.py queue` MUST accept an active grant of any repository, and MUST refuse, writing nothing, a `--when` holding `landing_tip_moved` for a grant that is not `ergane`'s.
- **FR-016**: `operator/turn.md` MUST tell a turn for another repository that `act.py` checks its actions against that repository's landed bounds, and that a refusal for a missing entry is followed by an ask and a deferral, within spec 287's rules for `turn.md`. `operator/README.md` MUST name the four entries, where they are read from, and what a missing or unreadable file does.

## Assumptions

- **Each story fits the preferred change.** The plan estimates every story
  under 64 KB against a landed story of the same shape (plan: Dispatch). No
  exception to Principle VIII is asked for.
- **No schema changes.** No story adds a table, a column or a version to
  `operator.db`: rows, wake and turns schemas stay as spec 286 leaves them,
  and each repository's counts are derived from claims already recorded. A
  downgrade is a worker deploy of an earlier build, with no database step
  (plan: "Upgrade and migration").
- **The bounds format stays version 1.** Ergane's file keeps working
  unchanged: it is accepted, and grants answers and no press until Bryan's own
  pull request adds the two lines the plan names. A repository with no bounds
  file, or one of another version, acts on nothing; nothing falls back to
  Ergane's.
- **Spec 286 lands as its fixer leaves it.** This draft assumes 286's two
  changes in flight: another repository's deadline-class events start turns in
  the deadline pass under the deadline lane's rules, and an event stays a turn
  candidate while it is still waiting in the latest snapshot. Where 289 names
  286's code, it names 286's plan, not a tree line (plan: trap 1).

## Out of scope

- **`rows.py` inside a turn.** A turn's `ask`, `work` and `close-work` record
  rows and act on nothing; they keep spec 286's `ERGANE_OPERATOR_REPO` rule.
- **A session's repository.** `act.py` run by a session, outside a turn, takes
  its repository from `ERGANE_OPERATOR_REPO` as spec 286 left it. Ergane's
  bounds already make anything on plate-solver's floor an ask for an Ergane
  session.
- **The brief.** It keeps showing each repository's bounds as spec 286 reads
  them, from the checkout's landed ref. `act.py` enforces GitHub's landing
  branch, so a change Bryan lands binds turns before a fetch shows it.
- **Per-repository lane switches and per-repository limit values.** The lanes
  stay one host-wide set, and the limit values are one set of constants applied
  to each repository (plan: Questions for Bryan).
- **New actions.** No entry grants KILL_EPIC or PAUSE_EPIC, a KILL while RETRY
  is offered, or anything `act.py` has no verb for.
- **Writing any bounds file, deploying, enabling a lane, installing hooks, and
  moving plate-solver.** Operator steps on Bryan's word (plan: "Operator steps
  after landing").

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
    US1: [operator/turns.py::claim_repo]
US3:
  depends_on: []
  depends_on_merged: [US1, US2]
  implements: [FR-009, FR-010, FR-011, FR-012, FR-013, FR-014, FR-015, FR-016]
  consumes:
    US1: [operator/README.md]
    US2: [operator/act.py::acting_repo]
```
