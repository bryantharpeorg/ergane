---
state: landed
depends_on_landed: [286-the-operator-serves-every-repository-ergane-builds, 291-a-node-cannot-plant-git-config-or-hooks-that-run-outside-its-sandbox]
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
spec supersedes 286's decisions 8 and 9 for what it builds.

At about 7:07 AM the same day he answered the first review's questions, in his
words "1. Rec", "2. Yes", "3. Yes". Two of those answers shape this spec:

- **Whose epic it is, and whose bounds to read, come from what the operator
  recorded.** Today an epic counts as Ergane's when its target clone's git
  `origin` matches the operator checkout's: git configuration that every
  factory node could write until spec 291 landed, that a node can still
  reach through the cases 291 leaves open, and that writers outside a
  node's sandbox still can. This spec attributes epics and names each
  repository's GitHub repository from values only the operator records, never
  from git configuration (US5). The pre-existing exposure is filed as the open
  finding
  `hardening/a-node-can-rewrite-its-targets-origin-and-change-whose-epic-the-operator-thinks-it-is`.
  Spec 291 has since stopped a node's configuration and hook writes to its
  target's `.git` from persisting, and pinned the worker's and the operator
  scripts' git against a planted `core.fsmonitor` or hook; the cases its own
  spec leaves open, two of them open critical findings by which a node still
  runs code as the account, are in the Assumptions.
- **Ergane's existing `escalation_buttons` entry allows both presses**: RETRY
  while the ladder has budget, and node-only KILL when it has none, as its
  scope says. Ergane's bounds need no edit. A repository's bounds may name the
  narrower `escalation_retry`.

How the spec builds these, its defaults included, is this draft's design, not
Bryan's words. Three of its choices were put to Bryan, who took the recommendation for
each on 2026-12-12: each repository runs at most 2 deadline turns
at a time (US1), the brief reads another repository's bounds from GitHub
(US6), and while Ergane has no recorded target every wake is unavailable
(US5). The plan's "Bryan's answers" gives each one's alternative.

**What the spec builds.** Six stories. The scenarios below give them as US1,
US5, US2, US3, US4 and US6. US1 and US5 start together; US2 follows both, US6
follows US5 alone, US3 follows US2, and US4 follows US3.

1. **Each repository has its own ordinary turn and limits** (US1). The one
   ordinary turn at a time, 6 an hour and 60 a day become each repository's,
   inside the one usage ceiling, which stays shared because it is read for the
   one Claude account (D-095). Each repository also runs at most 2 deadline
   turns at a time, with no usage read (Bryan, 2026-12-12).
2. **A turn cannot choose its repository** (US2). With `ERGANE_TURN_DIR` set,
   `act.py` takes the repository from the turn the wake started, found through
   the turn's own systemd unit, and refuses everything when it cannot find
   that unit. It never takes the repository from a value the turn's command
   line can set. Every `gh` read `act.py` makes runs with an environment
   `act.py` builds, never its caller's, so no variable a turn sets chooses
   which `gh` runs or what it reads.
3. **A turn presses and answers only as its own repository's landed bounds
   allow** (US3). `act.py` checks every press, answer and deferral against
   named entries in the landed `operator/bounds.yaml` of the turn's own
   repository, read from the GitHub repository the operator recorded for it,
   at its landing branch. A missing or unreadable file refuses, and nothing
   falls back to Ergane's.
4. **A queued row runs only as its own repository's landed bounds allow**
   (US4). `act.py run-row` checks another repository's queued row the same
   way, and `rows.py queue` accepts another repository's grant again. The
   turn template and the README then say what `act.py` checks for presses,
   answers and queued rows alike.
5. **A node cannot change whose epic it is** (US5). The wake and `act.py`
   attribute an epic by its dispatched target path, matched against what the
   operator recorded with `rows.py repo`, and read no `origin` to do it. No
   node confined to its sandbox and no turn can write either, so attribution
   no longer trusts git configuration, which anything with write access to a
   checkout can change.
   Its recorded `github` is what US3, US4 and US6 consume. The Operator kept
   this story at P1 after spec 291 landed, on 2026-12-18, and told Bryan, who
   can reopen it. While Ergane is installed with no recorded target, every wake records
   itself unavailable, saying that no repository's turn starts or is reaped
   until the command it names records one, so no Ergane escalation is lost
   unseen for want of a target. Where Ergane has no active row at all, no gap
   opens and Ergane's epics would be skipped as no repository's. On tharpebox
   Ergane has had an active row since 2026-12-12 at 9:16 PM Central
   (2026-12-13T03:16:45Z), so any worker deploy that
   carries this story opens the gap, loudly, until the Operator's first
   release step records Ergane's target; that step runs after this story
   merges and before the first deploy that carries it.
6. **The brief reads another repository's bounds from GitHub** (US6). A
   repository's brief shows its bounds from the GitHub repository the operator
   recorded for it, with the same `gh` read `act.py` makes, never from a ref a
   node can move, and every brief shows how many epic changes the wake skipped
   because no repository records their path.

**What stays with the Operator, on Bryan's word, after landing.** Recording
Ergane's GitHub repository and target path once US5 has merged, the target
taken from what dispatches Ergane's epics, a hard precondition that every
worker deploy of a build carrying US5 waits on until a read-only query shows
Ergane's active row and its recorded identity (286's step 3 installed Ergane
on 2026-12-12 at 9:16 PM Central, 2026-12-13T03:16:45Z, so the recording can
run as soon as US5 merges; until it has,
only a build from before US5's merge can be deployed, since a deploy that
carries US5 opens the identity gap), and checking it at the first
Ergane epic dispatched after that deploy; the worker deploy; the real-turn
check; plate-solver's first bounds, through Bryan's own pull request in
plate-solver's repository; and plate-solver's move from its packet seat onto
rows, which waits for this spec and, on Bryan's answer to the plan's
question 4 ("B", 2026-12-12), for the git-config hardening spec, landed and
deployed, as D-101 records. That spec is 291, landed on 2026-12-13 Central
and deployed on worker `8953a413` that evening, so that precondition is met
(plan: "Operator steps after landing"). The Ergane operator never acts
on plate-solver's floor and never writes its packet: plate-solver's own
operator records its rows and freezes its packet.

No story writes `operator/bounds.yaml` in any repository (286's US9 refuses a
node diff that does), and no story edits a settings file, a hook, a unit, an
installed skill or `operator.db` on this host.

## What happens today

Measured on tharpebox on 2026-12-12, read-only, before spec 286's deploy, and
re-checked against the tree at `d196cd6c`, where every story of spec 286 is
merged, and again on 2026-12-18 at `da9e7846`, after spec 291 landed. Where a
fact is spec 286's or spec 291's code, it is named as such.

- **Actions are coded from Ergane's bounds.** `act.py` presses RETRY while it
  is offered and KILL only when it is not, for any escalation whose event
  target is `ergane`, and reads no bounds file to do it. It answers any
  `ergane` question. It runs a queued row only when Ergane's landed bounds hold
  `- action: run_granted_queued_row`, which they have since 2026-12-11. Since
  286, `act.py` refuses `press`, `answer` and `run-row` outright for any other
  repository (`turns for <slug> observe and ask`), and `rows.py queue` refuses
  another repository's grant.
- **Ergane's bounds name presses only in prose.** `operator/bounds.yaml`
  grants `escalation_buttons` ("RETRY while the ladder has budget; node-only
  KILL when it has none"), `answer_spec_interpretation_questions`,
  `run_granted_queued_row` and four other entries. plate-solver's seat holds a
  standing approval to press RETRY only; KILL stays Bryan's.
- **An epic is Ergane's by its clone's `origin`.** The wake calls an epic
  `ergane` when its `target_repo`'s `origin` matches the operator checkout's,
  and `act.py` repeats that comparison before pressing an escalation whose
  target is `unknown`. Until spec 291 landed, every node bound its target's
  whole `.git` read-write, so a node could rewrite that `origin`. Since 291,
  a linked node's writes to its target's configuration land on a temporary
  overlay and do not persist, but the comparison still trusts git
  configuration that writers outside a node's sandbox can change, such as
  plate-solver's own sessions, which work in its checkout, and the finding
  that names it is still open.
- **One ordinary turn and one set of limits for the host.** The ordinary and
  queue lanes start a turn only when no ordinary turn is running and fewer than
  6 started in the last hour and 60 in the last day, all repositories counted
  together, and the week's usage reads under 50%. The deadline lane has none of
  these limits. The wake runs every two minutes with the `deadline` and
  `judgment` lanes on.
- **A turn's repository is an environment variable.** Since 286 the wake starts
  another repository's turn with `ERGANE_OPERATOR_REPO=<slug>`, and `act.py`
  and `rows.py` take the repository from it. Claude Code documents that an
  allow rule "matches past only certain known-safe variables" and does not list
  them, and that a Bash rule "isn't a security boundary around the program".
- **A factory target's checkout is not private to the operator.** plate-solver
  is its own factory target, so every node of its epics works in a linked
  worktree of `~/code/plate-solver`, sharing its objects and refs, and its
  refs are node-writable. Since spec 291 a node's writes to that checkout's
  configuration do not persist, while plate-solver's own sessions, which work
  in that checkout, can still change it. That checkout has two remotes,
  `origin` and `slalom`.
- **286's brief shows another repository's bounds from that checkout.** It
  reads plate-solver's bounds with `git show origin/main:operator/bounds.yaml`
  in `~/code/plate-solver`, whose `refs/remotes/origin/main` any plate-solver
  node can move, and it does so with or without an Ergane checkout on the host
  (286's US11). plate-solver's sessions act unattended within that text, and
  `act.py` does not confine a session: a session can run `ergane build
  resolve` or `rows.py` itself.
- **`act.py`'s `gh` inherits its caller's environment.** Every `gh api` read
  `act.py` makes runs with the whole environment of whoever ran it, so `PATH`
  chooses the `gh` binary and `GH_HOST`, `GH_TOKEN` or `GH_CONFIG_DIR` choose
  what it reads. On this host `gh` is `/usr/bin/gh`, and it reads its token
  from the account's keyring over the session bus, `/run/user/<uid>/bus`, not
  from a file under the account's home; it finds that bus with neither
  `DBUS_SESSION_BUS_ADDRESS` nor `XDG_RUNTIME_DIR` set, and with the bus out
  of reach its read of a private repository fails.
- **Sandboxes reach Temporal.** Nodes share the host network, and Temporal's
  frontend listens unauthenticated on port 7233 on the loopback address, so a
  node can start a workflow or signal one directly: the open critical finding
  `hardening/sandboxes-share-the-host-network-so-an-agent-can-drive-the-unauthenticated-temporal-frontend`.
- **Spec 291 closed a node's persistent writes to its target's `.git`, not
  every way a node runs code outside its sandbox.** Git runs what a
  repository's configuration names. With
  this host's git 2.53.0, a `core.fsmonitor` line in `.git/config` runs its
  program on `git status`, and a hook under `.git/hooks` runs on
  `git worktree add`. Before 291 every node could write its target's `.git`
  and so plant either, for git to run as the account outside any sandbox.
  Spec 291, landed on 2026-12-13 Central, mounts a linked node's target
  `.git` as a temporary overlay, so configuration and hook writes do not
  persist; the worker's git calls in a target clone or node worktree carry
  `safe_git_env()`, and the four operator scripts,
  `act.py`, `wake.py`, `session-brief.py` and `session-hook.py`, run every
  command, git or not, with `SAFE_GIT_ENV` (`operator/act.py:28`), each
  last, and both pin `core.fsmonitor` off and `core.hooksPath` to
  `/dev/null`; and after every attempt and gate a sweep removes any symbolic
  link a node left in its worktree metadata, `refs`, `logs` or `objects`.
  Its finding,
  `hardening/a-node-can-plant-git-config-or-hooks-that-run-outside-its-sandbox`,
  is resolved. 291's own spec leaves other paths open, two of them open
  critical findings by which a node still runs code as the account
  (Assumptions). A node still writes its target's `objects`, `refs` and
  `logs`, so it can still move `refs/remotes/origin/<branch>`.
- **Turns are rare.** The live `operator.db` holds one turn (ordinary, done,
  2026-12-11) and, from 2026-12-11 15:18 UTC to 2026-12-12 13:50 UTC, 23
  milestone events, one `needs_judgment` event and no deadline event.
- **Only Ergane is recorded.** On 2026-12-12 at 22:47 UTC the live
  `operator.db` held an empty `operator_repos` table. `ergane operator
  install` recorded one active row at 2026-12-13T03:16:45Z: `ergane`, with
  its checkout and `ergane-buildout`. On 2026-12-18 there is still no
  `repo_identity` table, so no target is recorded for Ergane, and there is
  no row for plate-solver.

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
5. **Given** an ordinary turn running for each repository and each at 6 turns in the last hour, **When** deadline events of `ergane` and `plate-solver` are due with the `deadline` lane on, **Then** each starts a deadline turn, no usage is read for them, and no deadline turn counts toward any repository's ordinary limits. **And** with two deadline turns starting or running for `ergane`, a third `ergane` deadline event is held with `held: deadline turns running` and a `plate-solver` deadline event starts; with two running for `plate-solver`, a third `plate-solver` one is held with `held: deadline turns running (plate-solver)` and an `ergane` one starts; an `unknown` escalation's deadline turn counts as `ergane`'s; once one of the two ends, the held event starts at the next wake; and no usage is read for any deadline candidate, held or started.
6. **Given** `operator/turns.py`, **When** it is read, **Then** `ORDINARY_SLOTS` is 1, `DEADLINE_SLOTS` 2, `CAP_HOUR` 6, `CAP_DAY` 60 and `USAGE_CEILING` 50. **And** with `CAP_HOUR` set to 2 by the test and two ordinary `ergane` turns in the last hour, an `ergane` candidate is held with `held: cap 2/h`. **And** `SCHEMA_VERSION` is still 1, and a database `act_on` has acted on holds exactly the turns tables and `turns` columns spec 282 creates. **And** `operator/README.md`'s `## Turns`, with its whitespace collapsed, holds `Each repository's ordinary turns run one at a time, for at most 30 minutes, at most 6 an hour and 60 a day for that repository; every repository's ordinary turns wait when the account's weekly usage is 50% or higher, or unreadable.` and `Deadline turns have a 10-minute hard limit, never wait on the usage ceiling or an ordinary limit, and run at most 2 at a time for each repository; another waits until one of them ends.`, and no longer holds `Ordinary turns run one at a time, for at most 30 minutes, capped at 6 an hour and 60 a day; they wait when weekly usage is 50% or higher, or unreadable.` or `Deadline turns have a 10-minute hard limit and bypass usage and concurrency caps.`
7. **Given** turns the wake started for an `ergane` event, an `unknown` event, a `plate-solver` event and a `plate-solver` queued row, **When** `claim_repo` reads each turn's claim, **Then** it gives `ergane`, `ergane`, `plate-solver` and `plate-solver`, matching each turn's argv: no `ERGANE_OPERATOR_REPO` for the first two and `ERGANE_OPERATOR_REPO=plate-solver` for the others.

### User Story 5 - A node cannot change whose epic it is (Priority: P1)

As Bryan, I want the wake and `act.py` to decide which repository an epic
belongs to from the target path it was dispatched with, matched against what
the operator recorded, and to name each repository's GitHub repository from
the operator's own record, so that no repository's escalation can be made to
look like Ergane's by rewriting a clone's `origin`, whether by a node or by a
writer outside any node's sandbox.

**Independent Test**: Drive `operator/wake.py` with the recorded sources the
280 tests use and an `operator.db` holding operator repositories and recorded
identities. Run `rows.py` against temporary databases. Call `act.main`
in-process on spec 282 US1's `rig`, outside a turn.

**Acceptance Scenarios**:

1. **Given** an `operator.db` where `plate-solver` is active at P with no recorded target, and `ergane` has the target T recorded, **When** a wake sees epics whose `target_repo` is P, `P/`, T and another path Q, **Then** the first three record their events with targets `plate-solver`, `plate-solver` and `ergane`, and Q's epic records none, its changes counted in `skipped_other`. **And** an epic at P whose origin the recorded sources answer with the operator checkout's origin is still `plate-solver`'s. **And** the wake makes no `git` call.
2. **Given** an `operator.db` with an active `ergane` row and no target recorded for `ergane`, `plate-solver` active or not, **When** a wake runs, **Then** it records a `wakes` row whose outcome is `unavailable: identity: ergane has no recorded target; no repository's turn starts or is reaped until the Operator records it with rows.py repo --target`, with no snapshot and no event, and calls no source. **And** after `rows.py repo --id ergane --checkout E --landing-branch ergane-buildout --target T`, E and `ergane-buildout` being the `ergane` row's recorded checkout and branch, the next wake records an `escalation_pending` event with target `ergane` for an escalation of an epic at T that first appeared while the wakes were unavailable. **And** with `operator_repos` holding only an active `plate-solver` row, an epic whose `target_repo` is not P, with the operator checkout's origin, records no event, its changes counted in `skipped_other`; an epic with no `target_repo` is `unknown`; and an epic at a path two active repositories record, written with SQL, is `unknown`. **And** with an `operator_repos` table holding no active row, every epic with a `target_repo` records no event, its changes counted in `skipped_other`. **And** none of these wakes makes a `git` call, and with no `operator_repos` table every target is as spec 280 left it.
3. **Given** `rows.py repo` outside a turn, **When** it records `plate-solver` with `--github bryantharpeorg/plate-solver`, or `ergane` with `--github o/ergane --target T`, **Then** a `repo_identity` row holds each value given, the away-log summary is `<checkout> lands on <branch>; GitHub <github>; epics at <target>`, naming only what is recorded, and the same command again writes nothing and appends no line. **And** `repo` with neither flag keeps the recorded values. **And** a `--github` that is not a lower-case `owner/name`, or whose name is `.` or `..`, exits 2; a `--landing-branch` such as `a/../b` or `./main`, with a `.` or `..` segment, exits 2; a `--target` that 286's checkout rule refuses exits 2; a target equal to another active repository's recorded path exits 1; and, with `ergane`'s target T recorded, `repo --id plate-solver --checkout T --landing-branch main` with no `--target` exits 1, each writing nothing. **And** inside a turn `repo` with either flag exits 2 and writes nothing.
4. **Given** `operator/rows.py`, **When** it is read, **Then** `ROWS_SCHEMA` and `ROWS_SCHEMA_VERSION` are as spec 286 left them, and `IDENTITY_SCHEMA` creates a `repo_identity` table with the columns `slug`, `github`, `target`, `recorded_at` and `recorded_by`. **And** a schema-3 database gains `repo_identity` only from a `repo` command that records `--github` or `--target`, with every other table, row and the version row unchanged, and a refused one leaves no table.
5. **Given** `press <id> RETRY` run outside a turn, with `ERGANE_OPERATOR_REPO` unset, on an escalation whose event target is `unknown`, **When** `epic_status` gives a `target_repo` equal to `ergane`'s recorded target T, written as `T/` or `T/.`, **Then** the press exits 0, the first runner call is the `epic_status` query, the last is the resolve, and none is a `git` call. **And** when `target_repo` is another path or missing, no target is recorded for `ergane`, or the database has no `repo_identity` table, it exits 1 with `act: refused:` and the cause and runs no resolve.

### User Story 2 - A turn cannot choose its repository (Priority: P1)

As Bryan, I want `act.py` to take a turn's repository from the turn the wake
started, through the systemd unit the turn runs in, to refuse everything when
it cannot see that unit, and to run every `gh` read with an environment it
builds, so that no command a turn writes can make it act as another
repository or choose what its `gh` reads.

**Independent Test**: Call `act.main` in-process on spec 282 US1's `rig`: its
recording runner and a temporary `operator.db` holding operator repositories,
events and queued rows, to which the `inside_turn` helper this story adds to
that module writes `turns` rows, pointing the module's `CGROUP` at a file
under `tmp_path` and replacing the module's `login_home`, since the gate's
sandbox has no password database. Test `act.run` itself with `subprocess.run`
replaced by a recorder. No real `/proc` file is opened by any test that sets
`ERGANE_TURN_DIR`.

**Acceptance Scenarios**:

1. **Given** `ERGANE_TURN_DIR` set to `<ops>/turns/7`, a cgroup file whose path names the unit `ergane-operator-turn-7-0123abcd.service`, `plate-solver` active, and turn 7's row `running` with unit `ergane-operator-turn-7-0123abcd` and the claim of a `plate-solver` event, **When** `status`, `pending` or `show` runs with `ERGANE_OPERATOR_REPO=plate-solver`, **Then** it reads as spec 286 left it. **And** with `ERGANE_OPERATOR_REPO` unset or `ergane`, every verb exits 1 with `act: refused: turn 7 is for plate-solver`, calls no runner, and leaves the database, the store and the away-log unchanged.
2. **Given** that cgroup file, **When** `ERGANE_TURN_DIR` names `<ops>/turns/8`, or a folder named `7` under a `turns` folder outside `<ops>`, or no `turns` row has id 7 and that unit, or turn 7's outcome is `done`, **Then** every verb exits 1 with `act: refused:` naming the cause, calls no runner and changes nothing.
3. **Given** `ERGANE_TURN_DIR` set, **When** the cgroup file does not exist, or its path names no turn unit, such as one ending `app.slice/tmux-spawn-1.scope` or `app.slice/ergane-worker@abcdef12.service`, **Then** every verb exits 1 with `act: refused:` and `cannot read` or `no turn unit`, calls no runner and changes nothing.
4. **Given** turn 7 for `plate-solver`, **When** `press`, `answer`, `run-row` or `defer` gives a `--by` other than `daemon turn 7`, **Then** it exits 1 with `act: refused:` naming `daemon turn 7`, and calls no runner.
5. **Given** turn 7's unit and row, **When** any verb runs with `ERGANE_OPERATOR_CHECKOUT` set, with `ERGANE_VERIFICATION_DB_PATH` set, or with `HOME` other than the folder `login_home` returns, **Then** it exits 1 with `act: refused:` naming that variable, calls no runner and changes nothing. **And** with `act.py`'s own `login_home`, not replaced, and `pwd.getpwuid` replaced by one raising `KeyError`, every verb in turn 7's unit exits 1 with `act: refused:` naming the password database and calls no runner, whatever `HOME` holds, and outside a turn a `run-row` that reaches its bounds read does the same and calls no `gh`.
6. **Given** `ERGANE_TURN_DIR` unset and `CGROUP` pointed at a path that does not exist, **When** each verb runs, **Then** none opens the cgroup file, and none is refused naming `cannot read` or `no turn unit`. **And** the repository is the one `ERGANE_OPERATOR_REPO` names, or `ergane` when it is unset: with `ERGANE_OPERATOR_REPO=plate-solver` and no active `plate-solver` row, `status`, `pending`, `show`, `press`, `answer` and `run-row` each exit 1 with `act: refused: repository plate-solver is not active` and call no runner; and with `plate-solver` active, and again with the variable unset, spec 282's `test_status_pending_show_only_read_and_print_their_sources`, called on this story's rig as spec 286's `test_other_repository_observations_keep_the_existing_read_behavior` calls it, passes. **And** no other exit status, runner call or output of `press`, `answer`, `run-row` or `defer` is asserted here: spec 282's and 286's tests of those verbs hold them, and US3 and US4 change them.
7. **Given** turn 7's claim names an `ergane` event, an `unknown` event, or a queued row whose grant has no `repo_scope` row, with `ERGANE_OPERATOR_REPO` unset, **When** `defer` runs for a question with `--by "daemon turn 7"`, **Then** it records the deferral as spec 286 left `defer` for `ergane`.
8. **Given** `act.py`'s `TURN_UNIT`, **When** path components are matched, **Then** `ergane-operator-turn-7-0123abcd.service` matches with turn id 7, and `ergane-operator-turn-7-0123abcd.scope`, `ergane-operator-turn-7-0123ABCD.service`, `ergane-operator-turn-x-0123abcd.service` and `my-ergane-operator-turn-7-0123abcd.service` do not, nor does a match inside a longer component.
9. **Given** an `ergane` turn bound as this story binds it, that claimed an `ergane` queued row whose payload sets a variable to `@landing_tip`, with landed bounds granting `run_granted_queued_row`, and whose own environment also holds `GH_TOKEN`, `GH_HOST`, `GH_REPO`, `GH_CONFIG_DIR`, `GH_ENTERPRISE_TOKEN`, `XDG_CONFIG_HOME`, `XDG_RUNTIME_DIR` and `DBUS_SESSION_BUS_ADDRESS` set to values under `tmp_path`, and a folder under `tmp_path` prepended to `PATH`, **When** `run-row` runs, **Then** its bounds read's and its landing-tip read's runner calls each carry the keyword `fixed_env` equal to exactly `{"PATH": "/usr/bin:/bin", "HOME": <the folder login_home returns>, "XDG_RUNTIME_DIR": "/run/user/<uid>", "DBUS_SESSION_BUS_ADDRESS": "unix:path=/run/user/<uid>/bus"}`, `<uid>` being `os.getuid()`, no value the turn's environment holds for any of those variables, `PATH` included, appears in either, and the row's own runner call carries no `fixed_env`. **And** `act.run` given `fixed_env` passes that mapping updated by spec 291's `SAFE_GIT_ENV` as the command's environment, with nothing from `os.environ` and nothing from `extra_env`, while without it the environment is `os.environ` updated by `extra_env` and then by `SAFE_GIT_ENV`, as spec 291 left it.
10. **Given** claims of events targeting `ergane`, `unknown` and `plate-solver`, queued rows with and without a `repo_scope` row for their grant, and a claim naming neither, **When** `act.py`'s `claim_repo` and `operator/turns.py`'s `claim_repo` read each, **Then** they give the same repository.

### User Story 3 - A turn presses and answers only as its own repository's landed bounds allow (Priority: P1)

As Bryan, I want `act.py` to press or answer only when the landed bounds of
the turn's own repository grant it, by name, read from the GitHub repository
the operator recorded for that repository, so that a plate-solver turn does
exactly what plate-solver's bounds allow and nothing that only Ergane's allow.

**Independent Test**: Call `act.main` in-process with spec 282 US1's recording
runner, whose `gh` answers are the test's own fixtures, a temporary
`operator.db` holding operator repositories and recorded identities, a store,
and turns bound as US2 binds them.

**Acceptance Scenarios**:

1. **Given** a `plate-solver` turn, `plate-solver` active at P on `main` with the GitHub repository `o/plate-solver` recorded, and landed bounds granting only `escalation_retry`, **When** `press <id> RETRY` runs for a `plate-solver` escalation that offers RETRY, **Then** `act.py` reads `gh api repos/o/plate-solver/contents/operator/bounds.yaml?ref=main --jq .content`, then runs `ergane build resolve` with RETRY, and its away-log line carries `(plate-solver)`. **And** for an escalation offering KILL and not RETRY, `press <id> KILL` exits 1 naming `escalation_buttons` and runs no resolve. **And** `answer` on a `plate-solver` question exits 1 naming `answer_spec_interpretation_questions` and runs no answer.
2. **Given** an `ergane` turn, the GitHub repository `o/ergane` recorded for `ergane`, and landed bounds granting `escalation_buttons` and `answer_spec_interpretation_questions`, **When** `press` RETRY, `press` KILL on an escalation offering KILL and not RETRY, and `answer` run, **Then** each reads `gh api repos/o/ergane/contents/operator/bounds.yaml?ref=ergane-buildout --jq .content` once, after every check spec 282 makes, and then acts as spec 282 left it. **And** bounds granting `escalation_retry` and not `escalation_buttons` let RETRY run and refuse KILL naming `escalation_buttons`. **And** with no GitHub repository recorded for `ergane`, `press` and `answer` exit 1 naming the missing record, read no bounds and run no action, and no runner call holds `{owner}`.
3. **Given** a `plate-solver` turn, **When** it presses an `ergane` escalation, answers an `ergane` question, or presses an escalation whose event target is `unknown`, **Then** it exits 1 naming the event's target before any bounds read. **And** an `ergane` turn pressing a `plate-solver` escalation exits 1 before any bounds read. **And** with Ergane's bounds granting every entry and plate-solver's granting none, no `plate-solver` press or answer runs, and no runner call made for a `plate-solver` turn reads `repos/o/ergane/`.
4. **Given** a `plate-solver` press that every other check allows, **When** `plate-solver` has no recorded GitHub repository, the bounds read exits non-zero (as it does for a repository with no bounds file), its content is not base64 or not UTF-8, the bounds hold `${NOSUCH}`, or `plate-solver` has no active row, **Then** `act.py` exits 1 with `act: refused:` and the cause, runs no action, and makes no other bounds read. **And** no runner call is a `git` command, reads a file in P, or reads `repos/o/ergane/`.
5. **Given** a landed bounds text, **When** its grants are read, **Then** a name is granted only by a line `  - action: <name>`, indented two spaces with nothing after the name, inside the `allowed_unattended:` block. **And** blank and comment lines do not end the block and any other line at column 0 does. **And** the same name under `candidates:` or `always_ask:`, indented further, in quotes, followed by a comment, or misspelled grants nothing. **And** a text with no `version:` line at column 0, with two, or whose version is anything but `1` (such as `2` or `"1"`) refuses every action with `act: refused:` naming the version, for `ergane` and `plate-solver` alike.
6. **Given** an unresolved escalation offering RETRY, or offering KILL and not RETRY, **When** `defer` runs for it in a turn of its repository, **Then** it exits 1 with spec 282's `press it` refusal after one bounds read when that repository's bounds grant the press spec 282's rule allows (`escalation_buttons` or `escalation_retry` for RETRY, `escalation_buttons` for KILL), and records the deferral when they lack it or cannot be read. **And** a question, a resolved escalation and an escalation offering neither choice are deferred with no bounds read.
7. **Given** Ergane's `operator/bounds.yaml` as landed at this spec's base, version 1, pasted byte for byte into the test, **When** an `ergane` turn reads it as its landed bounds, **Then** it is accepted with no refusal and grants `escalation_buttons`, `answer_spec_interpretation_questions` and `run_granted_queued_row`, so a RETRY press, a KILL press on an escalation offering KILL and not RETRY, and an answer each run. **And** the same text with `escalation_buttons` replaced by `escalation_retry` lets the RETRY press run and refuses the KILL press naming `escalation_buttons`. **And** the worktree's own `operator/bounds.yaml`, read the same way with `HOME` set under `tmp_path`, is accepted with no refusal.
8. **Given** a `plate-solver` turn and an `ergane` turn, each bound as US2 binds it, whose environment also holds `GH_TOKEN`, `GH_HOST`, `GH_REPO`, `GH_CONFIG_DIR`, `GH_ENTERPRISE_TOKEN`, `XDG_CONFIG_HOME`, `XDG_RUNTIME_DIR` and `DBUS_SESSION_BUS_ADDRESS` set to values under `tmp_path`, and a folder under `tmp_path` prepended to `PATH`, **When** each presses RETRY on its own escalation, **Then** its bounds read's runner call carries the keyword `fixed_env` equal to exactly `{"PATH": "/usr/bin:/bin", "HOME": <the folder login_home returns>, "XDG_RUNTIME_DIR": "/run/user/<uid>", "DBUS_SESSION_BUS_ADDRESS": "unix:path=/run/user/<uid>/bus"}`, `<uid>` being `os.getuid()`, through US2's `gh_env`, and no value the turn's environment holds for any of those variables, `PATH` included, appears in it.

### User Story 4 - A queued row runs only as its own repository's landed bounds allow (Priority: P2)

As the Operator, I want `act.py run-row` to run another repository's queued row
only when that repository's landed bounds grant it, and `rows.py queue` to
accept that repository's grants again, so that a plate-solver grant can be
queued and run the way an Ergane grant is, once Bryan's bounds allow it.

**Independent Test**: Call `act.main` in-process with spec 282 US1's recording
runner, a temporary `operator.db` holding operator repositories, recorded
identities, grants, queued rows and claims, and turns bound as US2 binds them.
Run `rows.py` against temporary databases. Read `operator/turn.md` and
`operator/README.md`, and render a started turn's `turn.md` as spec 287's tests
do.

**Acceptance Scenarios**:

1. **Given** a `plate-solver` turn that claimed a `plate-solver` queued row, and the GitHub repository `o/plate-solver` recorded, **When** `run-row` runs with bounds granting `run_granted_queued_row`, **Then** the row runs as spec 282 runs it, its runner call carrying only the row's `extra_env` and `timeout`, with `@landing_tip` read from `gh api repos/o/plate-solver/branches/main --jq .commit.sha`. **And** the bounds read and the landing-tip read each carry `fixed_env` equal to exactly `{"PATH": "/usr/bin:/bin", "HOME": <the folder login_home returns>, "XDG_RUNTIME_DIR": "/run/user/<uid>", "DBUS_SESSION_BUS_ADDRESS": "unix:path=/run/user/<uid>/bus"}`, `<uid>` being `os.getuid()`, with `GH_HOST` set and a folder under `tmp_path` prepended to `PATH` in the turn's environment. **And** without that entry it exits 1 naming `run_granted_queued_row` and leaves the claim, the row and the ran marker as they were. **And** an `ergane` turn's `run-row` of a `plate-solver` row, and a `plate-solver` turn's of an `ergane` row, exit 1 before any bounds read.
2. **Given** an `ergane` queued row and the GitHub repository `o/ergane` recorded for `ergane`, **When** `run-row` runs, **Then** its bounds read is `repos/o/ergane/contents/operator/bounds.yaml?ref=ergane-buildout` and its landing tip read `repos/o/ergane/branches/ergane-buildout`. **And** bounds holding a comment line inside `allowed_unattended:` before the entry still grant it, and bounds with no `version:` line refuse it. **And** with no GitHub repository recorded for `ergane`, `run-row` exits 1 naming the missing record before any `gh` read.
3. **Given** an active `plate-solver` grant, **When** `rows.py queue --grant <it>` runs with an `epic` condition, **Then** the queued row is written and is its grant's repository's. **And** with a `landing_tip_moved` condition it exits 1 and writes nothing. **And** with `--repo ergane` it exits 1 and writes nothing. **And** an `ergane` grant's row queues on either condition as spec 286 left it. **And** `ROWS_SCHEMA_VERSION` is still 3. **And** `operator/README.md`'s `## Rows`, with its whitespace collapsed, holds `` `import-packet` remains Ergane's, and imports add no scope rows; a queued row is its grant's repository's, and `act.py run-row` runs it only as that repository's landed bounds allow. `` and no longer holds `` Queued actions and `import-packet` remain Ergane's; imports add no scope rows. ``
4. **Given** `operator/README.md`, **When** its `## Rows` is read with its whitespace collapsed, **Then** directly after the sentence US4-S3 quotes, it holds `` `repo` also takes `--github <owner>/<name>`, the GitHub repository a repository's landed bounds are read from, and `--target <absolute-path>`, the path its epics are dispatched with, and records them in a `repo_identity` table that the first such `repo` creates without changing the rows schema; an omitted flag keeps the recorded value. ``
5. **Given** `operator/turn.md`, **When** it is read with its whitespace collapsed, **Then** it holds `` A turn for another repository, a deadline turn included, runs in its checkout and records its rows there; act.py checks every press, answer and queued row against the landed bounds of the repository the wake started you for, never another repository's. `` in place of spec 286's sentence beginning `A turn for another repository, a deadline turn included, runs in its checkout, records its rows there, and observes and asks:`, and directly after spec 286's sentence beginning `When the brief shows the bounds as unavailable`, holds `` If act.py refuses a press, an answer or a queued row because those bounds lack it or cannot be read, do not try another choice: record an ask with the `ask` command for what you would have done, run the `defer` command for your escalation or question with the ask id as its reason, and stop. `` **And** spec 287's checks of a started turn's rendered `turn.md` hold: its 12 full commands each match one allow rule and no deny rule, no `act.py` or `rows.py` verb is named in another form, and rendered with a 128-character tree path it is at most 6000 characters.
6. **Given** `operator/README.md`, **When** its `## Turns` is read with its whitespace collapsed, **Then** directly after the landed sentence `` The `run_granted_queued_row` bound must land in `bounds.yaml` before the `queue` lane can run anything. ``, it holds, in order: `` `act.py` checks every press and answer against the landed `operator/bounds.yaml` of the turn's own repository, read through `gh api` from the GitHub repository the Operator recorded for it with `rows.py repo --github`, at its landing branch, never from a checkout. ``; `` Three entries under `allowed_unattended` are checked in code for them: `escalation_buttons` allows RETRY while it is offered and a node-only KILL when it is not, `escalation_retry` allows only that RETRY, and `answer_spec_interpretation_questions` allows an answer. ``; `` Each is an `- action: <name>` line indented two spaces with nothing after the name; any other entry grants nothing, and bounds that cannot be read or filled, or are not version 1, refuse every press and answer. ``; `` `act.py run-row` reads the turn's own repository's landed `operator/bounds.yaml` the same way for a queued row, whose grant's repository must be the turn's own, and runs the row only when that file grants a fourth entry, `run_granted_queued_row`, by such a line; bounds that cannot be read or filled, or are not version 1, refuse every queued row. ``; `` An epic is a repository's only when its dispatched target path is the one the Operator recorded for it with `rows.py repo --target`, or, for a repository other than Ergane, its checkout when none is recorded, and a turn's repository is read from the turn's own unit, so no repository's bounds widen another's. ``; `` While Ergane is installed with no target recorded with `rows.py repo --target`, every wake is unavailable and says so, and no repository's turn starts or is reaped until that target is recorded. `` **And** directly after the sentence beginning `Deadline turns have a 10-minute hard limit`, `An escalation or near-expiry question of another repository Ergane builds starts a deadline turn on the same terms while the deadline lane is on, and that turn presses or answers only as its own repository's landed bounds allow, recording an ask and deferring its event otherwise.` stands in place of spec 286's sentence ending `but that turn presses, answers and runs nothing: it records an ask and defers its event.`

### User Story 6 - The brief reads another repository's bounds from GitHub (Priority: P1)

As Bryan, I want a repository's brief to show its bounds from the GitHub
repository the operator recorded for it, read the way `act.py` reads them, and
every brief to say when the wake skipped epics no repository records, so that
no node can widen what that repository's unattended sessions believe they may
do, and no epic goes unwatched without a line saying so.

**Independent Test**: Exec `operator/session-brief.py` as spec 285's and spec
286's modules do, with its `run` and `login_home` replaced by the test's own
recording stubs, a temporary `operator.db` holding operator repositories and
identities written with spec 289's `rows.py repo`, and a fixed clock. No `gh`,
`git` or network call is made.

**Acceptance Scenarios**:

1. **Given** `plate-solver` active at P on `main` with `o/plate-solver` recorded, and the stub answering the bounds read with base64 of a version-1 text that has a comment line, **When** plate-solver's brief builds its Bounds section, **Then** it calls `run` once for the section, with `["gh", "api", "repos/o/plate-solver/contents/operator/bounds.yaml?ref=main", "--jq", ".content"]`, no `cwd` keyword and `fixed_env` equal to exactly `{"PATH": "/usr/bin:/bin", "HOME": <the folder login_home returns>, "XDG_RUNTIME_DIR": "/run/user/<uid>", "DBUS_SESSION_BUS_ADDRESS": "unix:path=/run/user/<uid>/bus"}`, `<uid>` being `os.getuid()`, and the section holds `As landed on main in o/plate-solver on GitHub. Bryan's file; never edit it. Propose changes as asks.` and the text without its comment line. **And** with P holding an `operator/bounds.yaml` of another text and the stub answering any `git show` with a third, the section shows only the GitHub text and no `run` call is a `git` command. **And** a text holding `${HOME}` shows with `HOME` filled, as spec 286 fills it. **And** with no Ergane checkout, as spec 286's US11 builds another repository's brief, that one call carries `cwd` `/` beside the same argv and `fixed_env`, and the section holds the same GitHub text.
2. **Given** that brief, **When** `operator.db` has no `repo_identity` table, `plate-solver` has no recorded GitHub repository, the brief's own `login_home`, not replaced, finds no password-database entry because `pwd.getpwuid` is replaced by one raising `KeyError`, the read raises, its content is not base64 or not UTF-8, or the text holds `${NOSUCH}`, **Then** the section's body begins `unavailable:` and names the cause, and holds no line of any bounds text. **And** Ergane's brief builds its Bounds section as spec 286 left it, no `run` call of Ergane's brief carrying `fixed_env`. **And** the brief's own `run` given `fixed_env` passes that mapping updated by spec 291's `SAFE_GIT_ENV` as the command's environment, with nothing from `os.environ`, and without it passes `os.environ` updated by `SAFE_GIT_ENV`, as spec 291 left it.
3. **Given** a wake database whose wakes of the last 24 hours have `skipped_other` 2 and 1, and an older wake 5, **When** Ergane's or plate-solver's Wake section is built, **Then** it holds `Skipped (all repositories, last 24 h): 3 changes of epics at a path no repository records, recorded as no event.` after its `Last 24 h:` line and its `Turns:` line, before any event line. **And** with every wake of the last 24 hours at 0, or a `wakes` table with no `skipped_other` column, no line begins `Skipped`, and every other line is as spec 286 left it.
4. **Given** a last wake whose outcome is `unavailable: identity: ergane has no recorded target; no repository's turn starts or is reaped until the Operator records it with rows.py repo --target`, **When** Ergane's and plate-solver's Wake sections are built, **Then** each one's `Last wake` line holds that outcome whole. **And** with that last wake, a 300-character `Turns` line, five event lines and a `Skipped` line, in a database whose Wake section passes 700 characters once every event line is dropped, the section is exactly the one the same database gives with every wake's `skipped_other` at 0: the `Skipped` line is dropped whole before the `Last wake` outcome or the `Turns` line is cut, so it never costs either a character.

## Functional Requirements

- **FR-001**: The ordinary and queue lanes MUST hold a candidate while its repository has `ORDINARY_SLOTS` ordinary turns starting or running, or `CAP_HOUR` ordinary turns started in the last 3,600 seconds, or `CAP_DAY` in the last 86,400 seconds, counting only that repository's turns and never one whose note begins `never started`. `ORDINARY_SLOTS` MUST be 1, `CAP_HOUR` 6 and `CAP_DAY` 60.
- **FR-002**: The usage ceiling MUST stay one for the host: `USAGE_CEILING` 50, read and reused as spec 282 reads it, holding every repository's ordinary candidates alike.
- **FR-003**: A turn's repository for these counts MUST be `claim_repo` of its claim: an event's target, `ergane` for `ergane` and `unknown`; a queued row's grant's repository; and `ergane` when the claim names neither. It MUST equal the repository the wake started the turn for.
- **FR-004**: A hold for `ergane` MUST read as spec 282's text exactly; a hold for another repository MUST be the same text followed by ` (<slug>)`. The hourly and daily labels MUST follow `CAP_HOUR` and `CAP_DAY`.
- **FR-005**: The deadline lane, its pass, the lane switches, `MAX_TURNS_PER_CLAIM` and the turn time limits MUST stay as spec 286 left them, except that a deadline candidate MUST be held while its repository, by `claim_repo`, has `DEADLINE_SLOTS` deadline turns starting or running, with `held: deadline turns running`, followed by ` (<slug>)` for a repository other than `ergane`. `DEADLINE_SLOTS` MUST be 2. A deadline candidate MUST NOT read the usage, and a deadline turn MUST neither wait on nor count toward any ordinary limit. `operator/README.md` MUST say that each repository has its own ordinary turn and limits under the one usage ceiling, and that each repository runs at most 2 deadline turns at a time.
- **FR-006**: With `ERGANE_TURN_DIR` set, `act.py` MUST read the cgroup file `CGROUP` names before any verb reads or runs anything, and MUST refuse every verb when it cannot be read or no component of its path names a turn unit. When one does, `act.py` MUST take the repository from that turn's `turns` row, as `claim_repo` of its claim, and MUST refuse every verb when no row has that turn id and unit, the row is not `starting` or `running`, `ERGANE_TURN_DIR` does not resolve to `<ops>/turns/<turn id>`, or `ERGANE_OPERATOR_REPO`, or `ergane` when it is unset, is not that repository.
- **FR-007**: Inside a turn unit, `press`, `answer`, `run-row` and `defer` MUST refuse a `--by` other than `daemon turn <turn id>`.
- **FR-008**: Inside a turn unit, `act.py` MUST refuse every verb while `ERGANE_OPERATOR_CHECKOUT` or `ERGANE_VERIFICATION_DB_PATH` is set, or `HOME` is not the account's home from the password database, as `login_home` reads it. `login_home` MUST refuse when the password database has no entry for the process's uid, and MUST NOT fall back to `HOME`, `Path.home()` or any other value from the environment.
- **FR-009**: With `ERGANE_TURN_DIR` unset, `act.py` MUST take the repository as spec 286 left it, and MUST NOT open the cgroup file.
- **FR-010**: `act.py` MUST press RETRY only when the acting repository's landed bounds grant `escalation_buttons` or `escalation_retry`, press KILL only when they grant `escalation_buttons`, and answer only when they grant `answer_spec_interpretation_questions`, each after every check spec 282 and spec 286 make, which stay its ceiling.
- **FR-011**: `act.py` MUST read the acting repository's landed bounds as `gh api repos/<github>/contents/operator/bounds.yaml?ref=<landing branch> --jq .content`, with FR-024's environment, `<github>` being the GitHub repository recorded for that repository in `repo_identity` and the landing branch `ergane-buildout` for `ergane` and the repository's `operator_repos` branch otherwise, and MUST refuse, reading nothing, when no GitHub repository is recorded. It MUST apply spec 286's placeholder rule to the decoded text, MUST refuse on any failed read, decoding or placeholder, MUST NOT read bounds from a local ref, a working copy or a remote's configuration, and MUST NOT read any repository's bounds but the acting one's.
- **FR-012**: A name MUST be granted only by a line that is exactly two spaces, `- action: `, and the name, inside a top-level `allowed_unattended:` block, which a blank or comment line does not end and any other line at column 0 does. No other entry grants anything. A landed bounds text MUST hold exactly one `version:` line at column 0, whose value is `1`; any other text MUST refuse every action. Ergane's version-1 file as landed at this spec's base MUST be accepted unchanged.
- **FR-013**: `press` and `answer` MUST act only on an event recorded for the acting repository. For `ergane` an `unknown` escalation keeps US5's recovery; another repository MUST refuse an `unknown` target.
- **FR-014**: `defer` MUST refuse an unresolved escalation only when the acting repository's landed bounds grant the press spec 282's rule allows for it, and MUST read no bounds for a question, a resolved escalation or an escalation offering neither RETRY nor KILL. Spec 286's refusal of every press and answer for another repository MUST be gone.
- **FR-015**: `operator/turn.md` MUST tell a turn for another repository that `act.py` checks its actions against that repository's landed bounds, and that a refusal for a missing or unreadable entry is followed by an ask and a deferral, within spec 287's rules for `turn.md`.
- **FR-016**: `operator/README.md` MUST name the three entries checked for presses and answers, where the bounds are read from, what a missing or unreadable file does, how an epic's repository is decided, and that no repository's turn starts or is reaped while Ergane is installed with no recorded target, and MUST say that another repository's deadline turns press and answer as its own bounds allow.
- **FR-017**: `act.py`'s `claim_repo` MUST give the same answers as `operator/turns.py`'s.
- **FR-018**: `run-row` MUST refuse a queued row whose grant is not the acting repository's, MUST run a row only when the acting repository's landed bounds, read as FR-011 reads them, grant `run_granted_queued_row`, and MUST read `@landing_tip` as `gh api repos/<github>/branches/<landing branch> --jq .commit.sha` for the acting repository, both `gh` reads with FR-024's environment. The row MUST otherwise run exactly as spec 282 runs it, in the Ergane checkout. Spec 286's refusal of every `run-row` for another repository MUST be gone. `operator/README.md` MUST say that `run-row` reads the same file the same way, for its grant's repository, and runs a row only when that file grants `run_granted_queued_row`.
- **FR-019**: `rows.py queue` MUST accept an active grant of any repository, MUST refuse, writing nothing, a `--when` holding `landing_tip_moved` for a grant that is not `ergane`'s, and MUST keep spec 286's refusal of a named repository other than the grant's. `operator/README.md` MUST no longer say that queued actions remain Ergane's, and its `## Rows` MUST name `repo`'s `--github` and `--target` and the `repo_identity` table they write.
- **FR-020**: `rows.py repo` MUST take `--github OWNER/NAME` and `--target PATH`, while `--checkout` and `--landing-branch` stay required, as spec 286 left them, record each given value in `repo_identity` for the slug, keep a recorded value when its flag is omitted, refuse a malformed value, and a `--landing-branch` with a `.` or `..` segment, with exit 2 and a target equal to another active repository's recorded path with exit 1, writing nothing on any refusal and nothing when every value is unchanged. `repo_identity` MUST be created only by such a write; `ROWS_SCHEMA` and `ROWS_SCHEMA_VERSION` MUST stay as spec 286 left them.
- **FR-021**: When `operator_repos` exists, whatever rows it holds, the wake MUST attribute an epic only by its `target_repo`, normalized, equal to exactly one active repository's recorded path: its `repo_identity` target, or, for a repository other than `ergane`, its checkout when no target is recorded. It MUST record two or more matches and a missing `target_repo` as `unknown`, MUST record no event of any other epic, counting its changes in `skipped_other`, and MUST read no `origin`. With no `operator_repos` table it MUST keep spec 280's rule.
- **FR-022**: `act.py` MUST recover an `unknown` escalation for `ergane` only when `epic_status`'s `target_repo`, normalized, equals `ergane`'s recorded target, refusing otherwise, and MUST read no `origin` and load no `operator/wake.py` to do it.
- **FR-023**: While `operator_repos` holds an active `ergane` row and no target is recorded for `ergane`, the wake MUST record its row as `unavailable: identity: ergane has no recorded target; no repository's turn starts or is reaped until the Operator records it with rows.py repo --target`, before taking a snapshot, storing no snapshot, recording no event and calling no source, so that the last `ok` wake stays the base.
- **FR-024**: Every `gh` read `act.py` makes MUST pass `run`'s `fixed_env` keyword equal to exactly `PATH=/usr/bin:/bin`, `HOME` from the password database, as `login_home` reads it, `XDG_RUNTIME_DIR=/run/user/<uid>` and `DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/<uid>/bus`, `<uid>` being the process's own uid, inside a turn or not, with no value taken from the caller's environment. `run` given `fixed_env` MUST pass that mapping updated by spec 291's `SAFE_GIT_ENV` as the command's environment, with nothing from the caller's environment or `extra_env`; without it, `run` MUST keep spec 291's environment, the caller's updated by `extra_env` and then by `SAFE_GIT_ENV`.
- **FR-025**: For a repository other than `ergane`, the brief's Bounds section MUST read the landed bounds as `gh api repos/<github>/contents/operator/bounds.yaml?ref=<landing branch> --jq .content`, `<github>` read from `repo_identity` on the brief's read-only connection, in the Ergane checkout, or in `/` when the brief runs with no Ergane checkout, never in that repository's checkout, and with FR-024's environment, its `HOME` from the brief's own `login_home`, and MUST apply spec 286's placeholder rule. It MUST show the section `unavailable:` with the cause when no GitHub repository is recorded, `login_home` finds no password-database entry, or the read, the decoding or the placeholder rule fails, and MUST NOT read that repository's bounds from a local ref, a working copy or a remote's configuration. Ergane's Bounds section MUST stay as spec 286 left it.
- **FR-026**: Every repository's Wake section MUST show the sum of `skipped_other` over the wakes of the last 24 hours, labelled for all repositories and saying those changes were recorded as no event, when that sum is above 0 and `wakes` has that column, and MUST show nothing for it otherwise. When the section passes its limit with every event line dropped, that line MUST be dropped whole before any other line is cut.

## Assumptions

- **Each story stays well under the refusal.** The plan estimates every
  story from its scenario bytes and the landed stories' diff bytes per
  scenario byte (plan: Dispatch). Some may pass the preferred 65,536 bytes,
  which D-078 makes an informational warning that decides no verdict; only
  98,304 refuses, and a builder stops and asks only past about 90,000 bytes.
  `gh`'s fixed environment (FR-024) and the `claim_repo` parity test
  (FR-017) are US2's, and the `turn.md` and README sentences (FR-015,
  FR-016) are US4's, so that US3 is no longer the largest story by far.
- **One new table, no version change.** `rows.py repo` creates
  `repo_identity` the first time it records a GitHub repository or a target.
  `ROWS_SCHEMA`, the rows version 3, the wake's schema 2 and the turns schema
  1 stay as spec 286 leaves them, and no script older than this spec reads
  the new table (plan: "Upgrade and migration").
- **The bounds format stays version 1.** Ergane's file keeps working
  unchanged: `escalation_buttons` grants both presses, as its scope says. A
  repository with no bounds file, or one of another version, acts on nothing;
  nothing falls back to Ergane's.
- **Specs 286 and 291 are landed.** 289 names their code by tree anchors at
  `da9e7846`, checked against what each of 286's stories built rather than
  against 286's plan, and its design follows the build where the two differ
  (plan: Reviewed source, trap 1).
- **Three choices are Bryan's (2026-12-12)**: the deadline limit in US1, the
  brief's GitHub read in US6, and how far US5's identity gap reaches. He took
  the recommendation for each (plan: Bryan's answers).
- **Nodes cannot reach Temporal.** Attribution trusts a running workflow's
  dispatched `target_repo`. A node that drives Temporal's unauthenticated
  frontend can start a workflow with any `target_repo`, or resolve an
  escalation itself, past every check here; that is the open critical finding
  named under "What happens today", which this spec does not fix.
- **Nodes cannot run code outside their sandbox through their target's
  `.git`.** US5 and US6 stop operator code from reading git configuration,
  but they cannot stop git, or anything else on the host, from running code
  a node planted. Spec 291, landed on 2026-12-13 Central, closed what its
  name says: a node's configuration and hook writes to its target's `.git`
  no longer persist, and the worker's and the operator scripts' git ignore a
  planted `core.fsmonitor` or hook (What happens today). Its finding,
  `hardening/a-node-can-plant-git-config-or-hooks-that-run-outside-its-sandbox`,
  is resolved. 291's own spec leaves these open. A node can make a nested
  repository or submodule in its worktree whose own configuration names a
  clean filter, which the worker's `git status`, `git diff` and `git add`
  then run outside the sandbox: the open critical finding
  `hardening/a-nested-repository-in-a-node-worktree-can-run-its-own-git-filter-in-the-workers-git`.
  The gates run a worktree's `factory/verify/factory_yaml.py` on the host
  whenever that file exists, and any node can write it in its own worktree,
  plate-solver's included: the open critical finding
  `hardening/candidate-manifest-parser-executes-worktree-python-on-the-host`.
  And a link a node plants in its target's shared `refs`, `logs` or
  `objects` can be written through by other git before the sweep removes
  it, which damages files (291 found no way to run code through it):
  `hardening/a-node-can-plant-links-in-a-target-clones-shared-git-paths-that-others-git-writes-through`.
  Beside those, a worktree whose `.git` is a directory gets its own git
  directory bound whole and read-write, and the host backend, which runs only
  controls, binds nothing. Code a node runs as the account through any of
  them can rewrite `repo_identity` and `operator_repos`, run `ergane build
  resolve`, or use the account's GitHub token, past every check here. This
  spec does not change them, and no story's scope changes for them.
- **Both of the plan's later questions are answered** (plan: Questions 4 and
  5, answered). Bryan answered on 2026-12-12 that plate-solver's move also
  waits for the git-config hardening spec, landed and deployed ("B"), which
  D-101 records and spec 291 has met, and that the identity gap opens only
  where Ergane has an active row ("A"), as US5 builds it.

## Out of scope

- **`rows.py` inside a turn.** A turn's `ask`, `work` and `close-work` record
  rows and act on no floor; they keep spec 286's `ERGANE_OPERATOR_REPO` rule.
  That rule holds only while Claude Code's allow rule does not match past an
  `ERGANE_OPERATOR_REPO=` prefix: if it does, a plate-solver turn can record
  or close Ergane's work rows. Release step 3 measures it for `rows.py` as
  well as for `act.py`.
- **Confining a session.** `act.py` run by a session, outside a turn, takes
  its repository from `ERGANE_OPERATOR_REPO` as spec 286 left it, and a
  session is not confined to `act.py` at all: it can run `ergane build
  resolve` or `rows.py` itself, `rows.py repo` included, which changes whose
  epic it is, since `rows.py` refuses `repo` only inside a turn. A session
  acts within the bounds its brief shows, which is why US6 reads them from
  GitHub.
- **Ergane's brief bounds and the brief's other reads.** Ergane's Bounds
  section keeps spec 285's read of `origin/ergane-buildout` in the Ergane
  checkout, which is no factory target. A repository's tip line, open pull
  requests and done checks keep spec 286's reads in its checkout. Their text
  grants nothing, and since spec 291 the brief runs them with `SAFE_GIT_ENV`
  last.
- **What git runs from a target's `.git`.** No story changes it. Spec 291
  pins `core.fsmonitor` and `core.hooksPath` in the worker's and the operator
  scripts' git, and its overlay keeps a linked node's configuration writes
  from persisting; the cases its own spec leaves open, a nested repository's
  clean filter and the candidate manifest parser among them, are in the
  Assumptions.
- **Temporal's open frontend.** The finding
  `hardening/sandboxes-share-the-host-network-so-an-agent-can-drive-the-unauthenticated-temporal-frontend`
  stays open; no story changes the sandbox's network or Temporal's
  authentication.
- **Per-repository lane switches and per-repository limit values.** The lanes
  stay one host-wide set, and the limit values are one set of constants applied
  to each repository.
- **New actions.** No entry grants KILL_EPIC or PAUSE_EPIC, a KILL while RETRY
  is offered, or anything `act.py` has no verb for.
- **Writing any bounds file, deploying, enabling a lane, installing hooks,
  recording identities and moving plate-solver.** Operator steps on Bryan's
  word (plan: "Operator steps after landing").

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005]
  consumes: {}
US5:
  depends_on: []
  implements: [FR-020, FR-021, FR-022, FR-023]
  consumes: {}
US2:
  depends_on: []
  depends_on_merged: [US1, US5]
  implements: [FR-006, FR-007, FR-008, FR-009, FR-017, FR-024]
  consumes:
    US1: [operator/turns.py::claim_repo]
    US5: [tests/test_282_us1_a_turn_acts_through_one_script.py::rig]
US6:
  depends_on: []
  depends_on_merged: [US5]
  implements: [FR-025, FR-026]
  consumes:
    US5: [operator/rows.py::IDENTITY_SCHEMA]
US3:
  depends_on: []
  depends_on_merged: [US2, US5]
  implements: [FR-010, FR-011, FR-012, FR-013, FR-014]
  consumes:
    US2: [operator/act.py::acting_repo, operator/act.py::gh_env]
    US5: [operator/act.py::recorded_identity]
US4:
  depends_on: []
  depends_on_merged: [US1, US3, US5]
  implements: [FR-015, FR-016, FR-018, FR-019]
  consumes:
    US1: [operator/README.md, tests/test_286_us6_ergane_operator_installs_a_repository.py::test_readme_repositories_section_and_turns_sentences_follow_the_plan]
    US3: [operator/act.py::landed_bounds]
    US5: [operator/act.py::recorded_identity]
```

US2 is declared to merge after US1 and US5 for the files it shares with them:
`tests/test_286_us5_turns_run_in_their_repository.py` with US1, and
`operator/act.py` and `tests/test_282_us1_a_turn_acts_through_one_script.py`
with US5. The validator requires each such edge to name an artifact, so US2's
`consumes` names what each edge carries: US1's `claim_repo`, which US2's
parity test (US2-S10) holds `act.py`'s own copy to, and the 282 US1 `rig` as
US5 leaves it, which US2's `inside_turn` helper extends without using what
US5 adds to it.
US3 follows US2, and through it US1, for `acting_repo` and `gh_env`, and US5
for the recorded identity; it shares no file with US1 that US2 does not
already order. US4 follows US3 for `landed_bounds`, and is declared to merge
after US1 as well, for the two files it shares with US1: `operator/README.md`,
whose deadline-lane sentence US4 replaces directly after US1's hard-limit
sentence, and the 286 US6 test that US1 re-anchors on that sentence.
US6 shares no file with any other story; it waits only for US5's
`repo_identity` table.
