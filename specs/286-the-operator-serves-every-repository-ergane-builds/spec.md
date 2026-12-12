---
state: landed
depends_on_landed: [285-operator-state-stays-current-between-sessions, 287-a-turn-can-act-and-the-wake-reaps-it]
---

# The operator serves every repository Ergane builds

## Scope and authority

On 2026-12-09 Bryan asked for this spec, in his words:

- "Yes, draft it. that was the primary point of this was to help me with
  plate-solver ha. but it should work like this for ergane AND any other repo
  that ergane builds"

"It" is the database-backed operator that specs 280 to 282 built, spec 285
extends and spec 287 fixed: the bounds; the asks, grants, queued actions and
work as rows in `operator.db`; the `SessionStart` brief built fresh from those
rows; 285's `UserPromptSubmit`, `Stop` and `SessionEnd` hooks; and the wake's
events and the bounded turns. Today all of it serves the Ergane repository
alone. D-099 records Bryan's requirement, and only that.

His earlier rules still bind:
- "I don't want handoff files. The new Ergane design replaces the operator with
  database state" (D-097).
- A file passed from the database to a session is acceptable only "as long as
  its in a temp directory and is an ephemeral file" (D-097). He never uses such
  files himself.

**The home repository.** Ergane is the home repository: slug `ergane`, served
from the Ergane checkout that `--checkout` names today. Every row written
before this spec, and every row with no repository, is the home repository's.
The slug `ergane` belongs to the Ergane checkout alone, and the home repository
is never closed.

**What the spec builds.** Twelve stories:

1. **Every row belongs to one repository** (US1). `operator/rows.py` moves to
   rows schema 3: a table of operator repositories, and each ask, grant, work
   row and session scoped to one of them. Row ids stay host-wide.
2. **A repository's brief is built from its own checkout, bounds and landing
   branch** (US2), with its own ephemeral brief files.
3. **Each repository's sessions see their own rows and record into them**
   (US3), in the brief and through 285's session hook.
4. **The wake records each operator repository's events** (US4), and a queued
   action becomes due only on its own repository's events.
5. **Turns run in their event's repository** (US5). Another repository's turns
   observe and ask; its escalations and near-expiry questions start deadline
   turns as Ergane's do, and an escalation or question stays a candidate for
   a turn for as long as it still waits.
6. **`ergane operator install` wires a repository** (US6).
7. **`ergane operator uninstall` unwires it, and `status` reports it** (US7).
8. **`ergane uninstall` removes the operator hooks install wrote** (US8).
9. **A factory node cannot change a repository's bounds** (US9): the diff
   check refuses any node diff that touches `operator/bounds.yaml`, in every
   repository Ergane builds, Ergane included.
10. **The operator's session scripts ship in the package** (US10), and
    `ergane operator run` runs the packaged copy.
11. **The brief and the session hook run without an Ergane checkout** (US11),
    and the commands they print name the packaged copy, so a host with only
    the installed CLI can run a repository's hooks.
12. **A worker deploy keeps a stable link to the build it deployed** (US12):
    `deployments/current`, which the reaper spares and which install runs
    through, so the hooks follow every deploy.

**Bryan's decisions.** Bryan answered the plan's first ten questions on
2026-12-09 by picking options. The plan, under "Bryan's answers", gives each
question, its reasoning and his pick. For eight he picked the draft's default,
labelled: "One shared (draft default)" (decision 1), "Separate verb (draft
default)" (4), "No Codex hooks (draft default)" (5), "Counts only (draft
default)" (6), "Seat moves itself (draft default)" (7), "One shared set
(draft default)" (8), "Observe and ask (draft default)" (9) and "Merged
settings (draft default)" (10). For two he picked another option:
- **Decision 2.** He first wrote: "minus the path getting exposed, B sounds
  better? Your thoughts? coudl we put the actual path in an environment
  variable/secret/etc?" Asked again, he picked "In repo, env paths
  (Recommended)": "operator/bounds.yaml in each repo, with no host paths:
  placeholders like ${ERGANE_OPS_DIR} filled from the environment at read
  time. Plus a gate refusing any factory node diff that touches
  operator/bounds.yaml. The policy text becomes public; it holds no secrets."
- **Decision 3.** He picked "Ship in the package": "Package operator/ into the
  wheel and run it via an `ergane operator` verb, so a wheel-only host works.
  About one more story (~30 KB)."

The draft then raised question 11. On 2026-12-10 Bryan answered it "A":
option (a), the draft's default.

On 2026-12-11 he settled eight points of the reviewed draft. The plan lists
them at the end of "Bryan's answers", and each is applied where it names.

On 2026-12-12 he answered the two questions that draft left open, in his
words: "1. A" and "2. B. Go ahead and draft the follow up spec as soon as you
can". The first puts another repository's escalations and near-expiry
questions in the deadline pass under the deadline lane's rules, superseding
the 2026-12-11 point that put them on the ordinary lane. The second lands
this spec with that rule and with an escalation or question staying a
candidate while it still waits, moves each repository's own checked actions
and turn limits to a follow-up spec, 289, and holds plate-solver's move onto
rows until 289 lands. The plan records both after the 2026-12-11 points.

**The draft's design under those picks.** What follows is this draft's
design, not Bryan's words.
- Under decision 2: each repository's bounds are its own
  `operator/bounds.yaml` on its landing branch. The placeholders are `${HOME}`
  and `${ERGANE_OPS_DIR}`, the second filled with `HOME/ergane-ops`, the
  scripts' own default, when it is unset or empty. An unknown placeholder, a
  `$` that begins no placeholder, or, in a file holding any placeholder, an
  unset or empty `HOME`, checked before any fallback, makes the bounds
  unavailable (US2, US5). Unavailable bounds stop `run-row` in code, and the
  brief and `turn.md` tell a session or a turn to act on nothing; `press` and
  `answer` keep spec 282's coded rules. The gate is US9.
- Under decision 3: the package carries three scripts, the brief, the session
  hook and `rows.py`, and `ergane operator run` runs them (US10) on every
  host, Ergane included, so there is one code path. Install records the
  absolute path of the `ergane` executable it runs from and needs no Ergane
  checkout (US6). The brief and the hook run without one (US11). A change to
  those scripts reaches a host when the `ergane` its hooks run changes.
- Under question 11: `ergane worker deploy` keeps `deployments/current`, a
  link to the build it made current, and the reaper spares the build it names
  (US12). Install records an editable `ergane` only as
  `deployments/current/tree/.venv/bin/ergane`, so the hooks follow every
  deploy (US6). A non-editable `ergane` installs from any absolute path.

**What stays with the Operator, on Bryan's word, after landing.**
- Moving plate-solver from its seat and packet to rows, its packet frozen and
  never written, and then retiring the installed `ergane-operator-handoff`
  skill, which is kept only for plate-solver. On Bryan's word of 2026-12-12
  this waits until spec 289 lands: after this spec lands, plate-solver keeps
  its packet seat and the skill, and is not installed. Every step is an
  Operator step on Bryan's word, in the plan's order. No story reads, writes or
  acts on plate-solver's repository, its floor or
  `~/ergane-ops/plate-solver`.
- Writing each repository's bounds. Bryan owns each one and changes it only
  through his own pull request in that repository: Ergane's, converted to
  placeholders, and, after spec 289 lands, plate-solver's first, in its own
  public repository.
- Redeploying the worker after US9 lands. The diff check runs in the deployed
  worker, so the bounds gate binds only from that deploy on.
- Pointing `deployments/current` after US12 lands. A deploy runs the code of
  the `ergane` that runs it, and the Operator deploys with the current
  worker's CLI, so the deploy that makes a build carrying US12 current makes
  no link. Once that build is current, its own CLI deploys it again, which
  only points the link. From then on, every deploy runs through
  `deployments/current/tree/.venv/bin/ergane`, never the current worker's
  CLI, which after a manual rollback may predate US12.
- Keeping `~/code/ergane` at or after US12 for as long as any hooks run
  through the link. The probe's sweep runs that checkout's code, and only code
  carrying US12 spares the linked build after a manual rollback.
- Running `ergane operator install`, through
  `deployments/current/tree/.venv/bin/ergane`: for the Ergane checkout, once a
  deploy of a build that carries every story of this spec has pointed the
  link at it, and after removing the six hand-written entries 285's Operator
  step puts in the Ergane checkout's `.claude/settings.local.json`; for
  plate-solver, only after spec 289 lands.
- Enabling any turn lane. Under decision 8 the lanes stay one host-wide set in
  this spec.

No story edits a settings file, a hook, a bounds file, `CLAUDE.md`, an
installed skill or `operator.db` on this host, and no story installs or
deploys anything.
No story writes `operator/bounds.yaml` in any repository; after US9 the
factory refuses a diff that does. The install verb US6 builds writes a
repository's settings only when an Operator runs it.

## What happens today

Measured on tharpebox on 2026-12-09 at `34933f75`, read-only:

- **Everything is Ergane's.** `operator/STATELESS-DESIGN.md` scopes the design
  to Ergane ("plate-solver stays with its own seat"). The wake records an epic's
  events only when its `target_repo`'s origin is the operator checkout's, and
  counts every other repository's as `skipped_other`. The brief injects only
  when the session's working folder is the Ergane checkout. Every row in
  `operator.db` is the Ergane operator's, the three about replying to the
  plate-solver seat included (`ps_074_us5_stall`,
  `ps_074_us5_reply_and_finding`, `ps_074_us5_reply`).
- **One hook, hand-written.** The only `SessionStart` hook is in
  `/home/tharpeboxadmin/code/ergane/.claude/settings.local.json`. It runs the
  landed `operator/session-brief.py` with `git show` and `--checkout "$PWD"`,
  under `/home/tharpeboxadmin/miniconda/bin/python3`. `~/.claude/settings.json`
  has no `hooks` key, and there is no `~/.codex/hooks.json`. One plugin is
  installed, `impeccable@impeccable` 4.0.2 at user scope, and its `PostToolUse`
  and `Stop` hooks run in every session on the host.
- **plate-solver runs on a seat, in a public repository.** `gh api
  repos/bryantharpeorg/plate-solver` reports `"visibility": "public"`, and its
  `.gitignore` calls it "this public repo"; the Ergane repository is private.
  `~/code/plate-solver/.claude` holds `launch.json`, `skills/` and
  `worktrees/`, and no settings file or hook. Its operator is a long-lived
  session with a packet, `~/ergane-ops/plate-solver/operator-packet.json`,
  whose approvals hold 7 approved and 7 awaiting approval, and 25
  `successor-prompt*.md` handoff files in the same folder. Its standing
  away-mode approval lets the seat press RETRY only; KILL stays Bryan's. It
  has no bounds file and no `operator.db`. Its manifest declares
  `landing_branch: main`.
- **Nothing installs an operator.** `ergane init` writes the manifest, a
  `.gitignore` entry, `.ergane/` and `specs/`, seeds the standards document,
  registers the repository and reconciles its roadmap schedule. It sets up
  nothing for an operator. `ergane skills install` installs the packaged skills
  under `HOME`, and `ergane uninstall` removes them in its fifth step.
- **The operator's scripts need an Ergane checkout.** The wheel packages
  `factory` and a few named files, and no `operator/` script. The hook, the
  brief and `rows.py` run as the landed copy through `git show` in the Ergane
  checkout, and the wake's launcher evaluates that checkout's
  `scripts/ergane-env.sh`. On this host `ergane` is not on `PATH`; it runs as
  `uv run ergane` from the checkout. Every `ergane` here is an editable
  install of a git tree: the operator checkout's `.venv` runs that checkout's
  working tree, and the deployed worker's runs its deployment tree.
- **Nothing on disk names the deployed build.** `ergane worker deploy`
  freezes each build into `deployments/<build-id>/tree` under the supervision
  state home, and the reaper removes a drained build's tree, so every path
  into a deployment ends with a later deploy. The wake's launcher asks
  Temporal for the current version each time it runs.
- **Bounds name host paths, and nothing keeps a node out of them.** Ergane's
  `operator/bounds.yaml` names `~/ergane-ops` and `~/.cache`. The diff check
  refuses a node diff that carries the dispatched spec's three documents or a
  frozen contract file, and nothing else by name, so a node may edit the
  bounds file the operator is governed by. No `ERGANE_*` variable is set in this host's
  operator session.
- **The registry knows plate-solver, not Ergane.** `ergane repo list` lists
  only `plate-solver`, at `/home/tharpeboxadmin/code/plate-solver`. Ergane's
  epics build a clone under `~/ergane-ops/0.7/`, not the operator checkout.
- **The live `operator.db` is rows schema 1**, with 16 open asks, 4 active
  grants and 5 open work rows, and no wake tables, because the wake's timer is
  not installed. Grant actions are one namespace: `rows.py grant` refuses a new
  grant while any active grant has the same action.

## User Scenarios & Testing

### User Story 1 - Every row belongs to one repository (Priority: P1)

As the Operator, I want each ask, grant, work row and session in `operator.db`
to belong to one operator repository, a database migrated in place with no row
lost, and no row filed under a repository nobody named, so that every
repository's operator keeps its own state in the one database.

**Independent Test**: Build schema-1 and schema-2 databases from DDL constants
pasted into the tests, and run `operator/rows.py` against them and against fresh
databases, in-process and as `python3 -I -c` source. Assert the tables, rows,
away-log lines and exit statuses.

**Acceptance Scenarios**:

1. **Given** a schema-1 database and a schema-2 database, each holding rows in every table beside the wake's tables, **When** `rows.py repo` writes to each, **Then** `rows_schema_version` is 3, `operator_repos`, `repo_scope` and the index `operator_repos_active_checkout` exist, every earlier table's `CREATE` statement and every earlier row other than the version row is unchanged, and the new repository row and its away-log line are the only additions. **And** **Given** a database that records rows version 4, any write exits 3 and leaves its dump unchanged.
2. **Given** a fresh database, **When** `rows.py repo --id plate-solver --checkout /srv/plate-solver --landing-branch main --by X` runs, **Then** one active `operator_repos` row holds that slug, checkout and branch, and one away-log line reads `rows repo plate-solver: /srv/plate-solver lands on main`. **And** the same command again writes nothing and appends no line, a `repo` with another checkout or branch updates the row, and one that names a closed repository makes it active again. **And** another id with the same checkout as an active row exits 1, a relative checkout, a checkout holding a character outside `A-Z`, `a-z`, `0-9`, `.`, `_`, `-` and `/` (such as `"` or a space) or a `.` or `..` part, the checkout `/`, `HOME` or a folder above `HOME`, or an empty branch exits 2, and each writes nothing. **And** `close-repo --id plate-solver` marks it closed and keeps every row scoped to it, closing an unknown or closed repository exits 1, and `close-repo --id ergane` exits 1. **And** `operator/README.md` documents `repo`, `close-repo` and `--repo` with the three sentences the plan gives under US1, word for word.
3. **Given** no active repository other than `ergane`, **When** `ask`, `grant` or a new `work` row is written with no `--repo`, **Then** its `repo_scope` row names `ergane`. **And** **Given** `plate-solver` active, the same write with no `--repo`, no `--session` with a recorded repository and no `ERGANE_OPERATOR_REPO` exits 2 and writes nothing, `--repo plate-solver` scopes it to `plate-solver`, and `--repo nosuch` exits 1. **And** an `ask` whose id is already an ask of another repository exits 1, because ids are host-wide.
4. **Given** an open ask, an active grant and an open work row scoped to `plate-solver`, **When** `answer`, `close-grant`, `close-work`, `keep` or a `work` update names it with `--repo ergane`, **Then** it exits 1, names the row's repository, and writes nothing. **And** with no repository named it acts on the row. **And** a row with no `repo_scope` row belongs to `ergane`.
5. **Given** a `grant` with `--ask A`, **When** no repository is named, **Then** the grant takes A's repository. **And** a named repository other than A's exits 1, as does `--supersedes` naming another repository's grant. **And** **Given** an active `ergane` grant with action `worker_restart`, a `plate-solver` grant with the same action is recorded without `--supersedes`, and a second `ergane` one still needs it. **And** **Given** `queue --grant G` for an `ergane` grant, the queued row has no `repo_scope` row, and a named repository other than `ergane` exits 1. **And** under decision 9, `queue` for a grant whose repository is not `ergane` exits 1 and writes nothing.
6. **Given** `prompt --session S --repo plate-solver`, **When** it runs, **Then** `repo_scope` holds `('session', S, 'plate-solver')`. **And** a later `ask --session S` with no `--repo` belongs to `plate-solver`, an explicit `--repo ergane` wins over the session's, and `reconcile --session S` ignores repositories.
7. **Given** `ERGANE_TURN_DIR` set, `plate-solver` active and `ERGANE_OPERATOR_REPO` unset, **When** `ask` runs with no `--repo`, **Then** it belongs to `ergane`, and `close-work` on a `plate-solver` work row exits 1 and writes nothing. **And** with `ERGANE_OPERATOR_REPO=plate-solver`, `ask` belongs to `plate-solver`, `close-work` on an `ergane` work row exits 1, and `--repo ergane` exits 2 and writes nothing. **And** `ERGANE_OPERATOR_REPO` naming no active repository exits 1, `repo` and `close-repo` exit 2 and write nothing, and `repo`, `close-repo` and `--repo` refuse `--db` and `--away-log` in every spelling and abbreviation the 282 refusal test uses.
8. **Given** `import-packet`, **When** it runs, **Then** it writes no `repo_scope` row, and with `--repo` or `ERGANE_OPERATOR_REPO` naming any repository other than `ergane` it exits 2 and writes nothing.
9. **Given** `operator/rows.py`, **When** it runs as a file and as `python3 -I -c` source, **Then** both migrate a schema-1 copy the same way, and its imports are all in `sys.stdlib_module_names`.
10. **Given** an ask written for `plate-solver`, **When** its away-log line is appended, **Then** it reads `rows ask <id> (plate-solver): <question>`. **And** every `ergane` row's line is exactly as spec 285 left it.

### User Story 2 - A repository's brief is built from its own checkout, bounds and landing branch (Priority: P1)

As the Operator in any operator repository, I want the brief to name that
repository, inject only in its checkout, show its bounds, read its pull
requests, specs and landing tip from it, and keep its ephemeral files apart
from every other repository's, so that a plate-solver session starts from
plate-solver's state.

**Independent Test**: Exec the brief's source in-process with `--checkout E`,
`--repo` and stubbed live sources that record each command and the folder it
ran in, against a temporary `operator.db` holding operator repositories, with
the clock fixed and 285's brief folders under `tmp_path`.

**Acceptance Scenarios**:

1. **Given** `plate-solver` active with checkout P and landing branch `main`, and the Ergane checkout E, **When** the brief runs with `--checkout E --repo plate-solver` and a `SessionStart` input whose `cwd` is P, **Then** it injects a brief titled `# plate-solver operator brief, <time> (SessionStart: <source>)`. **And** a `cwd` of E, or of a folder inside P with no `hook_event_name`, injects nothing, and a `cwd` inside P with `hook_event_name` and `CLAUDE_PROJECT_DIR` naming P injects the brief.
2. **Given** `--repo plate-solver` with no active row for it, **When** the brief runs as a hook, **Then** it injects nothing, exits 0 and writes one stderr line naming `ergane operator install`. **And** with `--sizes` it exits 2 with that line.
3. **Given** no `--repo` and no `--repo-dir`, or `--repo ergane` with or without an `ergane` row, **When** the brief runs, **Then** it serves `ergane` with checkout E and landing branch `ergane-buildout`, exactly as spec 285 left it except for the file names in US2-S9.
4. **Given** `plate-solver` at P on `main`, **When** the Bounds section is built, **Then** it is read with `git show origin/main:operator/bounds.yaml` in P and begins `As landed on origin/main.` **And** when that read fails it is `unavailable:`, under the intro's line to treat every action as an ask, even when `P/operator/bounds.yaml` exists in the working copy. **And** for `plate-solver` and `ergane` alike, `${HOME}` and `${ERGANE_OPS_DIR}` are filled from the brief's environment, `${ERGANE_OPS_DIR}` with `HOME/ergane-ops` when it is unset or empty, and a file holding any other `${...}` or a `$` that begins no placeholder is `unavailable:`, naming the first such placeholder. **And** a file whose every `$` begins `${HOME}` or `${ERGANE_OPS_DIR}`, while `HOME` is unset or empty, is `unavailable: HOME is not set`, before any fallback, so `${ERGANE_OPS_DIR}` alone never fills from a missing `HOME`. **And** the rule reads the whole file, comments included, before anything else does. **And** for `ergane`, the checkout's copy is filled by the same rule before it is compared with the filled landed text, so `This checkout's copy differs` appears only when the two filled texts differ, and not for a copy that holds the paths the landed placeholders fill to, nor for a copy byte-identical to a landed text that holds `${ERGANE_OPS_DIR}`. **And** a copy holding a placeholder the rule cannot fill, such as `${NOSUCH}`, shows it.
5. **Given** `plate-solver`, **When** the Floor section is built, **Then** the worker, escalation and running-workflow lines are read in E through `scripts/ergane-env.sh` and say they are host-wide, the tip line reads `- main tip on GitHub: <sha>` from a `gh api` read in P with no second branch named, and the checkout line describes P.
6. **Given** `plate-solver`, **When** the summaries are built, **Then** Open PRs is read in P, Specs runs `uv run --quiet ergane spec list P/specs` in E, Findings runs in E and says it is host-wide, and each `all:` command begins `cd <folder> && `, naming where it runs. **And** a `plate-solver` work row whose done condition is `{"pr": 12, "state": "MERGED"}` is read with `gh pr view 12` in P, and is not marked done when the Ergane repository's PR 12 is merged and plate-solver's is open; a `spec` condition is read with `git show origin/main:specs/<D>/spec.md` in P, and is not marked done while that spec is not `landed`. **And** the Peer drops section is not in the brief. **And** **Given** `ergane`, every command and section is as spec 285 left it.
7. **Given** `--repo-dir D`, **When** the brief runs, **Then** it serves the active repository whose checkout is D or the nearest folder above D, and `ergane` otherwise: for D inside E, for an Ergane worktree outside E, and for `/`.
8. **Given** `--sizes --repo plate-solver`, **When** it runs from any folder, **Then** it prints plate-solver's size table and brief, whose title names `plate-solver`, and writes nothing.
9. **Given** a brief that does not fit the hook, **When** it runs for `plate-solver` and for `ergane` in the same brief folder, **Then** plate-solver's files are `brief.plate-solver.md` and `brief-rows.plate-solver.md`, Ergane's are `brief.ergane.md` and `brief-rows.ergane.md`, each notice names its own repository's file, and neither run writes, reads or removes the other's file younger than 24 hours. **And** every `--sizes` command plate-solver's notices print, in the written-file notice and the no-folder notice alike, carries `--repo plate-solver`, and Ergane's carry no `--repo`. **And** the cleanup removes any slugged brief file, and either of spec 285's unslugged names, older than 24 hours, and nothing else, with 285's folders and modes unchanged. **And** `operator/README.md` names the two files `brief.<slug>.md` and `brief-rows.<slug>.md` where spec 285's text named `brief.md` and `brief-rows.md`.

### User Story 3 - Each repository's sessions see their own rows and record into them (Priority: P1)

As the Operator, I want each repository's brief to list only that repository's
open rows and sessions, to say how many asks wait in the other repositories,
and 285's session hook to record each session under its repository, so that a
decision made in a plate-solver session lands in plate-solver's rows.

**Independent Test**: Build the brief's row sections and run
`operator/session-hook.py` with hook JSON on stdin, `--rows-file
operator/rows.py` and an explicit environment, against temporary databases
holding rows of two repositories, in-process and as `python3 -I -c` source.

**Acceptance Scenarios**:

1. **Given** open asks, active grants, a pending queued row and open work rows scoped to `ergane`, to `plate-solver` and to no repository, the `plate-solver` queued row inserted with SQL because US1 refuses one under decision 9, **When** each repository's brief is built, **Then** each row section lists only that repository's rows, under count lines counting only them, the queued row by its grant's repository, and the unscoped rows only in Ergane's brief.
2. **Given** `plate-solver` active with 7 open asks and `old-repo` closed with 2, **When** Ergane's brief is built, **Then** one line under its title reads `Other repositories' open asks: plate-solver 7. Each repository's brief lists its own; --sizes --repo <slug> prints one.` **And** **Given** 16 open asks of `ergane`, 15 of them with no `repo_scope` row, plate-solver's brief reads `Other repositories' open asks: ergane 16. Each repository's brief lists its own; --sizes --repo <slug> prints one.` **And** with no open ask in another repository there is no such line.
3. **Given** unreconciled prompts in sessions scoped to `ergane`, to `plate-solver` and to none, **When** each repository's brief is built, **Then** `## Unreconciled prompts` lists only its own sessions, with the unscoped ones in Ergane's.
4. **Given** `plate-solver` active at P, **When** `session-hook.py --checkout E --repo plate-solver` receives `UserPromptSubmit`, `Stop` and `SessionEnd` with `cwd` P, **Then** it records the prompt, the stop and the end with `--repo plate-solver`, and `repo_scope` holds the session under `plate-solver`. **And** a `cwd` of E, or `--repo` naming no active repository, records nothing, prints nothing and exits 0.
5. **Given** a session recorded under `plate-solver`, **When** it blocks a stop, **Then** the reason is spec 285's text exactly. **And** an `ask` written with that `--session` and no `--repo` belongs to `plate-solver`.
6. **Given** no `--repo`, **When** the hook runs, **Then** it behaves exactly as spec 285 left it, and 285's hook tests pass unedited.

### User Story 4 - The wake records each operator repository's events (Priority: P2)

As the Operator, I want the one wake to record the events of every active
operator repository under that repository's name, and each queued action to
become due only on its own repository's events, so that plate-solver's floor
is watched the way Ergane's is.

**Independent Test**: Drive `operator/wake.py` with the recorded sources the
280 tests use, adding operator repositories to the database and their origins
to the sources. Read the due rules and the Wake section from temporary
databases.

**Acceptance Scenarios**:

1. **Given** a wake database at schema 1 with wakes and events, **When** the next wake opens it, **Then** its `schema_version` is 2, every `events` row and column is as before, the `wakes` rows are unchanged, and `events.target` accepts a repository's slug. **And** a database at wake schema 3 raises `SchemaMismatch` and is unchanged.
2. **Given** `plate-solver` active at P, whose origin is `https://github.com/o/plate-solver.git`, **When** a wake sees an epic whose `target_repo`'s origin is `git@github.com:o/plate-solver`, **Then** its events are recorded with target `plate-solver`. **And** an epic of the operator checkout's origin is `ergane`, an epic of a closed repository or of a repository with no `operator_repos` row is counted as `skipped_other`, an epic whose origin two active repositories' checkouts share is `unknown`, and one whose origin cannot be read is `unknown`. **And** a `deadline`-class event with target `plate-solver` records `would` as `start a deadline turn`, the lane US5 starts it on, as one with target `ergane` or `unknown` does under spec 280.
3. **Given** a database with no `operator_repos` table, **When** a wake runs, **Then** every target, count and event is as spec 280 left it, and the 280 tests pass with only the schema version changed.
4. **Given** the landing tip moved, **When** it is classified, **Then** its event's target is `ergane`.
5. **Given** a queued row of a `plate-solver` grant, inserted with SQL because US1 refuses one under decision 9, waiting on `{"epic": "epic-12-x", "status": "COMPLETED"}`, **When** `epic_completed` for `epic-12-x` is recorded with target `ergane`, **Then** neither `turns.due_rows` nor the brief's `pending_due` finds it due. **And** the same event with target `plate-solver` or `unknown` makes it due in both. **And** an `ergane` row is due on an `ergane` or `unknown` event, as today, and a `landing_tip_moved` event never makes another repository's row due.
6. **Given** events of `ergane`, `plate-solver` and `unknown`, **When** each repository's Wake section is built, **Then** it lists and counts only its own events and the `unknown` ones.

### User Story 5 - Turns run in their event's repository (Priority: P2)

As the Operator, I want a turn started for a repository's event to run in that
repository's checkout and under its settings, and another repository's turns
to observe and ask without pressing, answering or running anything, so that
plate-solver's floor gets the bounded turns without Ergane's coded rules acting
on it; and I want no escalation or question of any repository to age out of
the turns while it still waits.

**Independent Test**: Drive `turns.act_on` and `act.py` with stubbed runners, a
temporary database holding operator repositories, rows and events, and fixed
clocks, as the 282 tests do.

**Acceptance Scenarios**:

1. **Given** deadline events targeting `ergane`, `plate-solver` (active), `old-repo` (closed) and `nosuch` (no `operator_repos` row), **When** a wake acts with only the `deadline` lane switch on, **Then** `act_on`'s deadline pass starts a deadline turn for each of the first two, the `plate-solver` one on the same lane terms as spec 282 starts the `ergane` one: its `turns` row has `lane = 'deadline'`, its unit `RuntimeMaxSec=600` (a turn unit is a `systemd-run` service of `Type=simple`, where the limit holds), its claim a 12-minute lease, and its prompt begins `Lane: deadline.`, and no usage is read; the third is held with `held: repository old-repo is not active`, and the fourth with `held: repository nosuch is not active`. **And** with the `deadline` and `judgment` lane switches on, and an ordinary `ergane` turn running or six ordinary turns started in the last hour, a `plate-solver` deadline event still starts its deadline turn and no usage is read, while a `plate-solver` `node_failed` event is held with `held: an ordinary turn is running` or `held: cap 6/h`, as any ordinary candidate is under spec 282. **And** with the `judgment` lane switch on and `deadline` off, no `plate-solver` deadline event starts a turn.
2. **Given** an event of any repository, **When** its turn is chosen, **Then** no repository's bounds are read before it starts. **And** an `unknown` escalation goes to an `ergane` turn, as spec 282 left it, whose argv and rendered settings are what an `ergane` turn's are for that event: it runs in E with no `ERGANE_OPERATOR_REPO`, its prompt has no `Repository:` line, and its settings run the brief with `--repo ergane`.
3. **Given** a turn started for a `plate-solver` event, **When** its unit is started, **Then** its settings allow `Read(/P/**)` and run the brief with `--repo plate-solver --checkout E`, the unit runs in P with `ERGANE_OPERATOR_REPO=plate-solver`, and the prompt has a line `Repository: plate-solver (P).` **And** reaping copies its transcript from P's Claude projects folder, the repository read from the claimed event's target and the checkout from `operator_repos`, even after the repository was closed. **And** a checkout holding a dot, such as `/srv/plate.solver`, is reaped from the folder `-srv-plate-solver`.
4. **Given** `turn-settings.json`, **When** it is read, **Then** its placeholders are `tree`, `checkout`, `ops`, `repo` and `repo_checkout`, `rows.py repo` and `close-repo` are denied, and rendered for `ergane` with E for both checkouts it allows and denies what the landed template does, spec 282's, which spec 287 left unchanged, plus those two denials. **And** `operator/turn.md` holds the plan's two sentences word for word, as one paragraph between its ordinary-turn paragraph and `You never record a grant.`: the one telling another repository's turn, a deadline turn included, to ask and defer in place of pressing or answering, and the one telling a turn to act on nothing when the brief shows the bounds as unavailable. **And** spec 287's checks of a started turn's rendered `turn.md` still hold: its only full commands are its 12 listed ones, each matching one allow rule and no deny rule of the turn's rendered settings, no `act.py` or `rows.py` verb is named in any other form, and rendered with a 128-character tree path it is at most 6000 characters.
5. **Given** `act.py` with `ERGANE_OPERATOR_REPO=plate-solver`, **When** `press`, `answer` or `run-row` runs, **Then** it exits 1 with `turns for plate-solver observe and ask`, and runs nothing. **And** `defer` records a deferral for a `plate-solver` escalation even when it offers RETRY, and exits 1 for another repository's. **And** `status`, `pending` and `show` read as before, and its away-log lines carry `(plate-solver)` after the id. **And** with `ERGANE_OPERATOR_REPO` unset, every check is as spec 282 left it, except that `run-row` refuses a queued row whose grant belongs to another repository, which the test inserts with SQL because US1 refuses one under decision 9.
6. **Given** an `ergane` queued row and landed bounds that grant `run_granted_queued_row` and hold `${NOSUCH}`, a bare `$HOME`, `${HOME}` with `HOME` empty, `${ERGANE_OPS_DIR}` with `HOME` empty and `ERGANE_OPS_DIR` unset, or any of these only in a comment, **When** `run-row` runs, **Then** it exits 1 with `landed bounds unavailable:` and the cause, and runs nothing. **And** with `${ERGANE_OPS_DIR}` set, unset or empty and `HOME` set, it runs the row as spec 282 left it. **And** `act.py`'s and the brief's placeholder rules give the same answer for every text the test lists. **And** `press` and `answer` read no bounds file, as spec 282 left them.
7. **Given** an escalation of `ergane` and one of `plate-solver`, each recorded by a wake taken more than 3600 seconds before the acting wake's clock and still waiting in the latest stored snapshot, **When** a wake acts with only the `deadline` lane switch on, **Then** each starts a deadline turn. **And** with the `judgment` lane switch on and usage under the ceiling, an `ergane` question recorded that long ago and still waiting starts an ordinary turn. **And** none of the three starts a turn once its subject is gone from the latest stored snapshot, nor once two turns not noted `never started` have run for it. **And** with the `judgment` lane switch on and usage under the ceiling, an `ergane` `node_failed` event, a kind with no waiting table, recorded more than 3600 seconds before starts no turn and is not held, as spec 282 left it.

### User Story 6 - `ergane operator install` wires a repository (Priority: P1)

As the Operator, I want one explicit verb that records a repository as an
operator repository, under a slug tied to its registry entry, and writes hooks
that run the installed CLI's packaged scripts into that repository's untracked
Claude Code settings, so that any repository Ergane builds can get the same
operator, with or without an Ergane checkout on the host.

**Independent Test**: Run `ergane operator install` in-process against
temporary git repositories: a registered target with a manifest, and a fake
Ergane checkout whose `origin/ergane-buildout` ref holds `operator/rows.py`.
The executable install records is a file named `ergane` under `tmp_path`, the
running CLI's `direct_url.json` comes from a stubbed
`importlib.metadata.distribution`, and the packaged copy is the worktree's own
`operator/`. Isolate `HOME`, the state
home, the registry and git's global configuration.

**Acceptance Scenarios**:

1. **Given** a repository at P registered as `plate-solver`, with a valid manifest declaring `landing_branch: main` and a `.claude/settings.local.json` git ignores, and the install manifest already recording the Ergane checkout E as `ergane`, **When** `ergane operator install P --by X` runs through the executable `/opt/t/bin/ergane`, **Then** the packaged `rows.py` records `plate-solver` as an operator repository at P on `main`, the settings file gains six hook entries (three `SessionStart` parts, `UserPromptSubmit`, `Stop` and `SessionEnd`) whose commands are exactly the plan's, each running `/opt/t/bin/ergane operator run` with `--checkout E` and ending ` || exit 1`, every other key and entry is kept, and the install manifest under the state home records the executable, E, and each entry and its digest. **And** with no `ergane` repository in the install manifest, the six commands carry no `--checkout`, and install prints that plate-solver's brief will show its floor, findings and specs as unavailable. **And** each written command, run with `sh -c` against a stub executable that exits 2, exits 1.
2. **Given** a repository with no manifest, one with no registry entry whose landing branch holds no `operator/rows.py`, a registry entry named `ergane` whose landing branch holds no `operator/rows.py`, an `ergane` install when the install manifest already records another root as `ergane`, an executable that is not an absolute regular file named `ergane`, an installed package that carries no operator scripts, a settings file git does not ignore, a settings file that is a symlink or not a JSON object, an entry the manifest does not own that runs the brief or the session hook, or a `rows.py` refusal, **When** install runs, **Then** it exits 1 naming the cause, and no settings file, manifest or row changes.
3. **Given** a repository E, unregistered or registered as `ergane`, whose `origin/ergane-buildout` holds `operator/rows.py`, **When** `ergane operator install E --by X` runs, **Then** the repository is recorded as `ergane` at E on `ergane-buildout`, and its six commands carry `--checkout E`.
4. **Given** an installed repository, **When** install runs again with the same values, **Then** no settings file, manifest, row or away-log line changes. **And** run through another executable, only its own current entries are replaced. **And** a settings file's mode is kept.
5. **Given** any install, **When** it runs, **Then** nothing under `.codex`, `.agents` or `HOME/.claude` changes.
6. **Given** `docs/cli/operator.md`, `operator/README.md` and `operator/STATELESS-DESIGN.md`, **When** they are read, **Then** they document install, its six entries, its refusals, its manifest, where each repository's bounds live, when a change to the scripts reaches a host, and the Operator steps, with the plan's sentences word for word, and the design note says spec 286 supersedes its Ergane-only scope. **And** the README's `## Turns` says, in the plan's sentence word for word, that the real-turn release check proves a turn's allowed commands get through, not only that its denied ones are blocked, and, in another of the plan's sentences word for word, that another repository's escalations and near-expiry questions start deadline turns on the same terms that press, answer and run nothing.
7. **Given** a running `ergane` whose `direct_url.json` marks it an editable install of a build's tree, and `deployments/current` in `resolve_layout().deployments_dir` naming that build, **When** install runs through `<deployments>/current/tree/.venv/bin/ergane`, **Then** it installs and records that path, through the link. **And** an editable `ergane` run through any other path, such as an operator checkout's `.venv/bin/ergane` or the build's own `deployments/<build-id>/tree/.venv/bin/ergane`, or with no link, or with the link naming another build, exits 1 naming `deployments/current/tree/.venv/bin/ergane`, and no settings file, manifest or row changes. **And** a non-editable `ergane`, whose distribution has no `direct_url.json` or one without `dir_info.editable`, installs from any absolute path, while a `direct_url.json` that is not a JSON object, or a running CLI with no `ergane-cli` distribution, exits 1 naming the cause.

### User Story 7 - `ergane operator uninstall` unwires a repository, and `status` reports it (Priority: P1)

As the Operator, I want a verb that removes exactly what install wrote and
closes the repository, and one that reports every installed repository, so
that a repository loses its operator cleanly and I can see what is wired.

**Independent Test**: Install with US6's functions, then run `ergane operator
uninstall` and `status` in-process against the same temporary repositories.

**Acceptance Scenarios**:

1. **Given** an installed repository where one owned entry was edited by hand, **When** `ergane operator uninstall P --by X` runs, **Then** the packaged `rows.py close-repo` closes the repository first, the unchanged entries are removed, the edited one is kept and named, the manifest keeps only the edited entry, and a settings file install created and that is now empty is removed. **And** a second uninstall says there is nothing to remove.
2. **Given** an installed repository where one of the three `SessionStart` parts was deleted by hand, **When** uninstall runs, **Then** that entry is missing, not changed, and leaves the manifest.
3. **Given** the Ergane checkout installed, **When** it is uninstalled, **Then** its entries are removed and `ergane` stays active.
4. **Given** two installed repositories, one whose recorded executable no longer exists, **When** `ergane operator status` runs, **Then** it prints one line for each with its slug, path, entries current, changed or missing, its repository row's state and whether its recorded executable is present, and writes nothing.
5. **Given** `docs/cli/operator.md`, **When** it is read, **Then** it documents uninstall and status with the plan's sentences.

### User Story 8 - `ergane uninstall` removes the operator hooks install wrote (Priority: P2)

As the Operator, I want host teardown to remove every operator hook entry the
install verb wrote, in its own named step, and to keep `operator.db`, so that
taking Ergane off a host leaves no hook that runs a script that is gone.

**Independent Test**: Drive `run_teardown` with the seams the teardown tests
use, against an isolated state home holding an operator install manifest and
temporary repositories.

**Acceptance Scenarios**:

1. **Given** the teardown step table, **When** it is read, **Then** it holds eight steps, `operator hook teardown` directly before `skill teardown`.
2. **Given** two installed repositories, one with an entry edited by hand, **When** `ergane uninstall` runs, **Then** its operator hook step removes every unchanged owned entry, keeps and names the edited one, names `operator.db` as kept, and runs no `rows.py`. **And** `--check` lists the entries it would remove and changes nothing.
3. **Given** an unreadable operator install manifest, or a recorded settings file that is now a symlink or holds no JSON object, **When** `ergane uninstall` runs, **Then** the step refuses, naming the file, and no later step acts. **And** with no manifest the step says it has nothing to do.
4. **Given** a kept edited entry, **When** `ergane uninstall --purge` runs, **Then** `clear state` keeps the operator install manifest that records it and names it as kept, as it keeps a retained skill manifest.
5. **Given** `docs/cli/uninstall.md`, **When** it is read, **Then** it lists the eight steps in order.

### User Story 9 - A factory node cannot change a repository's bounds (Priority: P1)

As Bryan, I want the factory's diff check to refuse any node diff that touches
`operator/bounds.yaml`, in every repository Ergane builds, Ergane included, so
that only my own pull requests change what the operator may do there.

**Independent Test**: Call `check_output` on temporary git repositories whose
committed and uncommitted changes touch `operator/bounds.yaml` and paths beside
it, as the diff-check tests do.

**Acceptance Scenarios**:

1. **Given** a worktree-scope node whose diff adds, edits or deletes `operator/bounds.yaml`, committed or not, with no `dispatched_spec_dir` and no `frozen_files`, **When** `check_output` runs, **Then** `passed` is false and `hygiene_violations` holds one violation for `operator/bounds.yaml` whose rule begins `operator bounds:` and says a node never changes the file. **And** a docs-scope node is refused the same way, and so is a repository whose manifest declares `landing_branch: main`.
2. **Given** a diff touching `operator/repos/x/bounds.yaml`, `docs/operator/bounds.yaml` or `operator/bounds.yaml.example`, **When** `check_output` runs, **Then** this rule refuses none of them.
3. **Given** a read-scope node, **When** `check_output` runs, **Then** no bounds violation is recorded, as for every other hygiene rule. **And** a diff that touches both a dispatched spec's `plan.md` and `operator/bounds.yaml` records both violations.
4. **Given** a node that commits `git mv operator/bounds.yaml operator/old-bounds.yaml`, **When** `check_output` runs, **Then** it is refused with the bounds violation, although `_changed_paths` lists only `operator/old-bounds.yaml`. **And** a committed rename onto `operator/bounds.yaml` and an uncommitted rename either way are refused. **And** when git cannot read the rule's own diff, `check_output` raises `WorktreeMissingError`, as it does when `judge_input` cannot read the diff, so an infrastructure failure is retried and never charged to the attempt.

### User Story 10 - The operator's session scripts ship in the package (Priority: P1)

As the Operator on any host, I want the installed `ergane` to carry the
operator's brief, session hook and `rows.py` and to run them, so that a
repository's hooks need only the installed CLI.

**Independent Test**: Read `pyproject.toml`; build one wheel the way
`tests/test_release_path.py` does and list it; and call `ergane operator run`
in-process against the worktree's own `operator/` and against a fake installed
layout under `tmp_path`, recording the subprocess it starts, its stdin and its
environment.

**Acceptance Scenarios**:

1. **Given** `pyproject.toml`, **When** it is read, **Then** the wheel's force-include maps `operator/rows.py`, `operator/session-brief.py` and `operator/session-hook.py` to `factory/operator-scripts/`, the sdist includes the same three files, and neither names `operator/bounds.yaml`. **And** a wheel built from the tree holds those three files under `factory/operator-scripts/` and no `bounds.yaml`.
2. **Given** a package with `factory/operator-scripts/`, and an editable one with only `operator/` beside the package, **When** `ergane operator run rows <args>` runs, **Then** it runs `[sys.executable, "-I", "-c", <that rows.py's source>, <args>]` with stdin passed through and `ERGANE_OPERATOR_EXE` set to the running executable's absolute path, and exits with its status. **And** a script name other than `rows`, `session-brief` and `session-hook` exits 1, and a package with neither folder exits 1 naming both paths.
3. **Given** `ergane operator run session-hook` with no `--rows-file`, **When** it runs, **Then** it passes `--rows-file <scripts folder>/rows.py`; given one, it passes that one only.
4. **Given** `docs/cli/operator.md` and `docs/cli/README.md`, **When** they are read, **Then** they document `ergane operator run`, the first with the plan's sentence word for word.

### User Story 11 - The brief and the session hook run without an Ergane checkout (Priority: P1)

As the Operator on a host with only the installed CLI, I want the brief and
the session hook to serve a repository without an Ergane checkout, and every
command they print to name the packaged copy they ran from, so that a session
in that repository starts from its rows and can follow its own fallback.

**Independent Test**: Run the brief and the hook in-process with stubbed
sources, a recording runner and a fixed clock, as US2 and US3 do, with and
without `--checkout` and `ERGANE_OPERATOR_EXE`.

**Acceptance Scenarios**:

1. **Given** `plate-solver` active at P and no `--checkout`, **When** the brief runs with `--repo plate-solver`, or with `--repo-dir` naming a folder in P, **Then** the Floor's worker, escalation and workflow lines, Findings and Specs read `unavailable: no Ergane checkout`, every other section is built from P and `operator.db`, and nothing runs `scripts/ergane-env.sh` or `uv`. **And** with no `--checkout` and `--repo ergane`, with `--repo-dir` falling back to `ergane`, or with neither option, the brief exits 2 as spec 285 left it. **And** the hook with no `--checkout`, `--repo plate-solver` and `--rows-file` records the prompt, the stop and the end with `cwd` P.
2. **Given** `ERGANE_OPERATOR_EXE` set, **When** the brief prints a `--sizes` command in any notice, or the hook prints its Stop reason, **Then** each command that ran a script through `git show` names `<exe> operator run <script>` instead, with the same arguments; the brief's `--sizes` command carries `--checkout <checkout>` only when the run had one, and the Stop reason's `rows` command never carries `--checkout`. **And** with `ERGANE_OPERATOR_EXE` unset and a checkout, each is spec 285's text, with US2's `--repo`, exactly. **And** with `ERGANE_OPERATOR_EXE` unset and no checkout (`checkout_from` returned none; for the hook, no `--checkout`), each names the installed command, `ergane operator run <script>`, with the same arguments, no `--checkout` and no `cd <checkout>`.
3. **Given** `operator/skills/ergane-brief/SKILL.md`, **When** it is read, **Then** its command runs `ergane operator run session-brief` with `${ERGANE_OPERATOR_CHECKOUT:+--checkout "$ERGANE_OPERATOR_CHECKOUT"}`, `--repo-dir` set to the folder the skill was called from, and `--sizes`; it says which executable to use where `ergane` is not on `PATH`; in place of spec 285's sentence about `/path/to/ergane`, the plan's sentence on adding `--checkout` when `ERGANE_OPERATOR_CHECKOUT` is unset, word for word; and, in place of spec 285's intro line and its sentence on the `s=… &&` guard, which describe the `git show` command, the plan's two sentences describing the new command, word for word.

### User Story 12 - A worker deploy keeps a stable link to the build it deployed (Priority: P1)

As the Operator, I want `ergane worker deploy` to keep one path that always
leads to the build it last made current, and the reaper never to take that
build, so that hooks installed through that path run landed, deployed code
and follow every deploy, as Bryan's answer to question 11 chose.

**Independent Test**: Run `deploy`, `sweep`, `reapable` and
`deployed_instances` against a layout under `tmp_path`, with the fake host and
the fake Temporal deployment directory the deploy tests use, and read
`docs/cli/worker.md`.

**Acceptance Scenarios**:

1. **Given** a deploy whose version registers, **When** it makes that version current, **Then** `deployments/current` is a symlink whose target is the build id, relative, made by renaming a temporary link over it after `set-current` and before the deploy's sweep, and `InstallLayout.current_ergane` is `deployments/current/tree/.venv/bin/ergane`. **And** deploying the already-current revision again leaves the link naming it, and makes the link where there was none.
2. **Given** a deploy whose version never registers, or whose `set-current` Temporal refuses, **When** the deploy ends, **Then** the link is as it was: absent, or naming the previous build.
3. **Given** a `deployments/current` that is a real folder, **When** a deploy makes its version current, **Then** the deploy exits 1 naming the link and saying to move it aside, the version stays current, and no `.current.*` entry is left.
4. **Given** the link naming build D, Temporal's current version R, and D and a third build O both drained with no open pinned work, **When** the probe's `sweep` runs, **Then** it reaps O and neither D nor R. **And** with no link, `reapable` returns what it returns today.
5. **Given** a deployments folder holding two build folders and the link, **When** `deployed_instances` runs, as host teardown does, **Then** it names the two builds' instances and not `ergane-worker@current.service`.
6. **Given** `docs/cli/worker.md`, **When** it is read, **Then** under `ergane worker deploy` it carries the plan's sentence about the link word for word.

## Functional Requirements

- **FR-001**: `operator/rows.py` MUST record rows schema 3, adding `operator_repos`, `repo_scope` and a unique index on an active repository's checkout. Opening a schema-1 or schema-2 database MUST add the missing tables and set version 3 in the command's transaction, MUST NOT alter any earlier table or row other than the version row, and MUST refuse any other version.
- **FR-002**: `repo` MUST record or update an active operator repository with an absolute checkout and a landing branch, refusing a checkout another active repository has, and MUST write nothing when the row already holds those values. `close-repo` MUST close one, keeping every row scoped to it, and MUST refuse `ergane`.
- **FR-003**: Ask, grant and work ids MUST stay host-wide. Outside a turn, `ask`, `answer`, `grant`, `close-grant`, `work`, `close-work`, `queue`, `import-packet`, `keep`, `prompt`, `seen`, `session-end` and `reconcile` MUST accept `--repo`, and `repo`, `close-repo`, `claim`, `finish` and `expire` MUST NOT. A new ask, grant or work row MUST take the repository named by `--repo`, else by `ERGANE_OPERATOR_REPO`, else by its `--session`'s recorded repository, else `ergane` when no other repository is active, and MUST otherwise be refused. A verb on an existing row MUST refuse a named repository other than the row's. A grant MUST share its ask's and superseded grants' repository, and a queued row its grant's. The same-action rule MUST apply among one repository's active grants.
- **FR-004**: Inside a turn, the repository MUST be `ERGANE_OPERATOR_REPO`, or `ergane` when it is unset, for new and existing rows alike; `ERGANE_OPERATOR_REPO` MUST name `ergane` or an active repository; and `--repo` naming another repository, `repo` and `close-repo` MUST be refused. `import-packet` MUST write unscoped rows and refuse any other repository.
- **FR-005**: `prompt`, `seen` and `session-end` MUST record the session's repository when `--repo` is given.
- **FR-006**: An away-log line MUST name its row's repository when it is not `ergane`. Under decision 9, `queue` MUST refuse a grant whose repository is not `ergane`. `operator/README.md` MUST document `repo`, `close-repo` and `--repo`.
- **FR-007**: The brief MUST serve the repository `--repo` or `--repo-dir` names, `--repo-dir` falling back to `ergane` when no active repository's checkout holds the folder; MUST inject only for sessions in that repository's checkout, by spec 285's membership rule; and MUST inject nothing for a repository with no active row other than `ergane`. With neither option it MUST behave exactly as spec 285 left it, except for FR-010's file names.
- **FR-008**: The brief MUST read each repository's bounds from its own `operator/bounds.yaml` as landed on `origin/<landing branch>` in the repository's checkout, `ergane`'s as spec 285 reads it and every other repository's with no working-copy fallback. It MUST fill `${HOME}` and `${ERGANE_OPS_DIR}` from its environment, `${ERGANE_OPS_DIR}` with `HOME/ergane-ops` when it is unset or empty, over the whole file text, comments included, before anything else reads it, and MUST show the bounds as unavailable when the file holds any other `${...}`, a `$` that begins no placeholder, or any placeholder while `HOME` is unset or empty, that last checked before any fallback. For `ergane` it MUST fill the checkout's copy by the same rule before comparing it with the filled landed text, and say the copy differs only when the two filled texts differ, so that a copy byte-identical to a landed text holding `${ERGANE_OPS_DIR}` does not differ and a copy the rule cannot fill, such as one holding `${NOSUCH}`, does.
- **FR-009**: The brief's title, Floor tip and checkout lines, Open PRs, Specs, and the done checks of `pr` and `spec` conditions MUST read the repository, on its landing branch; its worker, escalation, workflow and findings reads MUST run in the Ergane checkout, and the Floor's host-wide lines and Findings MUST say so in another repository's brief; and every `all:` command MUST name the folder it runs in whenever the two checkouts differ. The Peer drops section MUST appear only in the Ergane checkout's brief.
- **FR-010**: The brief's two ephemeral files MUST carry the repository's slug in their names, and its cleanup MUST match those names and spec 285's unslugged ones, with 285's folders, modes and 24-hour rule unchanged. Every `--sizes` command the brief prints for a repository other than `ergane` MUST carry `--repo <slug>`, and `operator/README.md` MUST name the slugged files.
- **FR-011**: `operator/skills/ergane-brief/SKILL.md` MUST run the brief through `ergane operator run`, passing the folder it is called from as `--repo-dir`, and its two sentences that described spec 285's `git show` command MUST describe the new command.
- **FR-012**: Each row section and the unreconciled prompts section MUST list only the brief's repository's rows and sessions, unscoped ones counting as `ergane`'s, and the brief MUST give a line counting the open asks of `ergane` and of every other active repository that has any, `ergane`'s unscoped asks counted as `ergane`'s.
- **FR-013**: `operator/session-hook.py` MUST take `--repo`, act only for sessions in that repository's checkout, and pass `--repo` on every write. With no `--repo` it MUST behave exactly as spec 285 left it.
- **FR-014**: `operator/wake.py` MUST record wake schema 2, whose `events.target` holds a repository's slug or `unknown`, migrating a schema-1 database in place in its transaction and refusing any other version.
- **FR-015**: The wake MUST record an epic's events under `ergane` when its `target_repo`'s origin is the operator checkout's, else under the one active operator repository whose checkout has that origin, `unknown` when two do; MUST count every other repository's as `skipped_other`; and MUST record the landing tip's move under `ergane`.
- **FR-016**: A queued row MUST be due only on an event whose target is its grant's repository or `unknown`, in `turns.due_rows` and the brief's `pending_due` alike. The Wake section MUST list and count only its repository's events and `unknown` ones.
- **FR-017**: A turn MUST start only for an event of `ergane` or of an active operator repository, or for a queued row, which under decision 9 is always `ergane`'s, under the one set of lanes and limits spec 282 set, reading no repository's bounds before it starts. A deadline-class event of an active repository other than `ergane` MUST start its turn as an `ergane` deadline event does: in `act_on`'s deadline pass, on the deadline lane, under no ordinary hold and with no usage read, at most two turns that started for the event (a turn that never started is not counted, as spec 282 left it), and none while the `deadline` lane switch is off; `act_on`'s passes and `ordinary_hold` keep spec 282's code, and the deadline pass now also takes those events because the candidates include them. An escalation or question, a kind the wake keeps a waiting table for, MUST stay a candidate for as long as its subject is still waiting in the latest stored snapshot, however long ago a wake first recorded it; every other event MUST stay a candidate only for 3600 seconds after the wake that first recorded it, as spec 282 left it.
- **FR-018**: A turn MUST run in its repository's checkout, with `ERGANE_OPERATOR_REPO` set when it is not `ergane` and settings rendered for it, an `unknown` event's turn being an `ergane` turn, and its transcript MUST be reaped from that checkout's Claude projects folder, the repository derived from the claim as `start_turn` derives it, and the folder named by replacing every character of the checkout outside `[A-Za-z0-9]` with `-`. The template MUST deny `rows.py repo` and `close-repo`. `start_turn` MUST keep spec 287's own rendering of `operator/turn.md`, and `turn.md` MUST keep spec 287's rules: every command whole and only in its list, and at most 6000 characters rendered with a 128-character tree path.
- **FR-019**: `act.py` MUST refuse `press`, `answer` and `run-row` for a repository other than `ergane`; for that repository `defer` MUST keep spec 282's reason check, MUST NOT refuse because an escalation offers RETRY or KILL, and the one refusal it adds beyond act.py's refusal of a slug with no active row MUST be of an id whose recorded target it cannot read as that repository: an escalation whose `escalation_pending` event names another target or is missing, or an id the store holds as neither an escalation nor a question, each refused with its cause; `act.py` MUST name that repository in its away-log lines, and otherwise act exactly as spec 282 left it, refusing in `run-row` a queued row of another repository, and refusing in `run-row` landed bounds that FR-008's placeholder rule finds unavailable. `operator/turn.md` MUST tell another repository's turn, a deadline turn included, to record an ask and defer its event in place of pressing or answering, and MUST tell a turn to act on nothing when its brief shows the bounds as unavailable.
- **FR-020**: `ergane operator install` MUST take its slug from the registry, or `ergane` for an unregistered repository whose landing branch holds `operator/rows.py`, accepting a registry slug of `ergane` only for such a repository and refusing an `ergane` root other than the one the install manifest records; record the absolute path of the `ergane` executable it runs from; give the hooks `--checkout` naming the Ergane checkout when the repository is `ergane` or the install manifest records an `ergane` repository, and none otherwise; record the repository through the packaged `rows.py`; write the six hook entries, each running the recorded executable's `operator run` and ending ` || exit 1` so that no failure of the executable reaches Claude Code as exit 2, into the git-ignored `.claude/settings.local.json`, keeping every other key, entry and the file's mode; and record the executable, the Ergane checkout and each entry's digest in a manifest under the state home. It MUST refuse, changing nothing, on every cause US6-S2 names, and MUST NOT require an Ergane checkout.
- **FR-021**: A second install with the same values MUST change nothing.
- **FR-022**: `docs/cli/operator.md`, `operator/README.md` and `operator/STATELESS-DESIGN.md` MUST document install, its entries, refusals and manifest, where each repository's bounds live, when a change to the scripts reaches a host, the Operator steps, and the superseded Ergane-only scope; `operator/README.md` MUST also say that the real-turn release check proves the allowed commands get through, not only that the denied ones are blocked, and that another repository's escalations and near-expiry questions start deadline turns that press, answer and run nothing.
- **FR-023**: `ergane operator uninstall` MUST close a repository other than `ergane` through the packaged `rows.py` before any write, remove only unchanged owned entries, keep and name changed ones, drop missing ones from the manifest, and remove a settings file only when install created it and it is empty.
- **FR-024**: `ergane operator status` MUST report every installed repository, whether its recorded executable is present, and write nothing.
- **FR-025**: `ergane uninstall` MUST remove the install manifest's unchanged owned entries in an `operator hook teardown` step directly before `skill teardown`, keeping changed entries and `operator.db`, and refusing before any later step on an unreadable manifest or a recorded settings file that is a symlink or holds no JSON object.
- **FR-026**: `ergane uninstall --purge` MUST keep an operator install manifest that still records kept entries.
- **FR-027**: The diff check MUST refuse, for every diff scope and every target repository, a node diff that touches `operator/bounds.yaml`, as a hygiene violation beside the dispatched-spec and frozen-contract refusals, so that the attempt fails before the judge. It MUST read the committed half with rename detection off, so that a rename away from the path is refused, and MUST raise `WorktreeMissingError`, not record a violation, when that read fails.
- **FR-028**: The wheel MUST carry `operator/rows.py`, `operator/session-brief.py` and `operator/session-hook.py` under `factory/operator-scripts/`, and the sdist the same three files; neither MUST carry `operator/bounds.yaml`.
- **FR-029**: `ergane operator run` MUST run one of those three scripts, from the installed package or, in an editable install, from `operator/` beside it, as `-I -c` source under the CLI's own interpreter, passing its arguments, stdin and exit status through and setting `ERGANE_OPERATOR_EXE` to the running executable's absolute path; for `session-hook` it MUST pass the packaged `rows.py` as `--rows-file` unless one is given; and it MUST exit 1, not 2, for a script it does not carry.
- **FR-030**: With no `--checkout`, the brief and the hook MUST serve a repository other than `ergane` that `--repo` names or, for the brief, `--repo-dir` finds, the brief showing the sections that read through an Ergane checkout as unavailable and running nothing there; for `ergane`, including `--repo-dir`'s fallback to it, or with neither option, they MUST refuse as spec 285 left them.
- **FR-031**: With `ERGANE_OPERATOR_EXE` set, every command the brief and the hook print that runs one of the three scripts MUST name `<exe> operator run <script>`, only the brief's `--sizes` command carrying `--checkout`; with it unset, spec 285's text when the run has a checkout, and with no checkout (`checkout_from` returned none; for the hook, no `--checkout`) `ergane operator run <script>`, the installed command, with no `cd <checkout>`.
- **FR-032**: `ergane operator install` MUST refuse, changing nothing, an editable `ergane`, as its distribution's `direct_url.json` records it, unless it runs as `current/tree/.venv/bin/ergane` under `resolve_layout().deployments_dir`, symlinks kept, and its editable source is the tree the link names. It MUST accept a non-editable `ergane` at any absolute path, and MUST refuse a `direct_url.json` that is not a JSON object or a running CLI with no `ergane-cli` distribution.
- **FR-033**: `ergane worker deploy` MUST point `deployments/current`, a symlink whose target is the build id, relative, at the build it makes current, by an atomic rename after that build is current and before the deploy's sweep, an already-current build included; MUST leave it unchanged when the build does not become current; and MUST exit 1 naming the link, with the build left current, when it cannot point it.
- **FR-034**: The reap decision MUST spare the build `deployments/current` names as well as Temporal's current version, its result otherwise unchanged; `deployed_instances` MUST NOT name the link as an instance; and `docs/cli/worker.md` MUST document the link.

## Assumptions

- **Story size is Bryan's owner exception to Principle VIII.** Principle
  VIII asks the spec author to check, before dispatch, that each story's work
  fits comfortably in the 65,536-byte preferred change, and to reopen
  refinement when it grows substantially. The constitution's Governance
  section asks that complexity beyond what a principle allows be justified
  here. On 2026-12-11 Bryan decided that no story of this spec is split in
  advance, though US6's estimate reaches that preferred bound and US2 and US5
  may approach it. A builder whose diff passes 65,536 bytes carries on and
  records the diff size it measured in its evidence, as an estimate: the
  factory's own check is the measurement (D-081). The factory still refuses
  any diff above 98,304 bytes (`diff_refusal_bytes` in `ergane.yaml`). A story
  stalls only when the factory refuses it above 98,304 bytes, or when it fails
  two attempts for its size; only then is it split, and Bryan is asked before
  it is dispatched again (plan: Dispatch, trap 22, decision 5 of 2026-12-11).
  Nothing else in Principle VIII is excepted: the refusal, the evidence limit
  and the rule never to remove a required test or negative control to make
  room all stand.

## Out of scope

- **The wake and the turns without a worker deployment** (the draft's design under decision 3). They
  run from the deployed worker's tree and evaluate the Ergane checkout's
  `scripts/ergane-env.sh`, as spec 282 left them; the package carries only the
  three session scripts. A host with only the installed CLI gets the brief and
  the session hooks, without the floor, findings and specs sections that read
  through an Ergane checkout.
- **`press` and `answer` reading the bounds file.** Their rules stay coded in
  `act.py`, which reads no bounds file for them (spec 282). Unavailable bounds
  stop `run-row`, the brief tells a session to treat every action as an ask,
  and `turn.md` tells a turn to act on nothing.
- **Searching a bounds file for host paths.** The reader fills the three
  placeholders and refuses anything else that starts with `$`; it does not
  look for a literal path. Bryan's own pull request is that review.
- **Codex hooks** (decision 5). A Codex session records rows by running
  `rows.py` with `--repo` or `--session`, and prints the brief with `--sizes`.
- **`ergane init` and `ergane repo forget`** (decision 4). Neither changes.
- **Landing-tip events for other repositories.** The wake reads one landing
  tip, the operator checkout's. Under decision 9 `queue` refuses every queued
  row of another repository (US1-S5), so none can wait on it.
- **Pressing, answering, or queuing and running a row, for another repository**
  (decision 9). Its turns observe and ask, and `rows.py queue` refuses its
  grants, until its bounds can be checked in code, which is spec 289's.
- **Each repository's own checked actions and turn limits: spec 289.** On
  Bryan's word of 2026-12-12 a follow-up spec, 289, makes `act.py` check each
  repository's machine-checkable actions against that repository's own
  `operator/bounds.yaml`, lifting decision 9, and gives each repository its
  own turn limits inside the shared usage ceiling, replacing decision 8's
  shared limits; the usage ceiling stays one per account. This spec keeps
  decisions 8 and 9 as picked.
- **Moving a row between repositories.** A row filed under the wrong
  repository is closed and recorded again. The three rows the Ergane operator
  keeps about replying to the plate-solver seat stay Ergane's, because they are
  the Ergane operator's own work.
- **Moving plate-solver, and writing any repository's bounds.** Operator steps
  on Bryan's word, in the plan's order: Ergane's bounds converted to
  placeholders and plate-solver's first bounds file, each through Bryan's own
  pull request in its repository. plate-solver's half of the move, from its
  bounds file to the handoff skill's retirement, waits until spec 289 lands
  (Bryan, 2026-12-12); this spec still ships everything that installs a second
  repository.
- **The user-level "wrong folder, start in <path>" notice.** It is not part of
  this spec; it is a separate follow-up spec.
- **A check on uninstall's or status's executable.** Only install refuses an
  editable `ergane` off `deployments/current` (FR-032). Uninstall runs the
  packaged `rows.py` of whichever `ergane` runs it, and the Operator runs it
  through the same link.
- **Pointing the wake at the link.** `operator/wake-current.sh` keeps building
  the wake's tree from Temporal's current version, so after a manual rollback
  the wake runs the rolled-back build and the hooks the linked one, until the
  next deploy.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006]
  consumes: {}
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-007, FR-008, FR-009, FR-010]
  consumes:
    US1: [operator/rows.py::ROWS_SCHEMA]
US3:
  depends_on: []
  depends_on_merged: [US1, US2]
  implements: [FR-012, FR-013]
  consumes:
    US1: [operator/rows.py::ROWS_SCHEMA]
    US2: [operator/session-brief.py::repo_row]
US4:
  depends_on: []
  depends_on_merged: [US1, US3]
  implements: [FR-014, FR-015, FR-016]
  consumes:
    US1: [operator/rows.py::ROWS_SCHEMA]
    US3: [operator/session-brief.py::repo_scope_clause]
US5:
  depends_on: []
  depends_on_merged: [US4]
  implements: [FR-017, FR-018, FR-019]
  consumes:
    US4: [operator/turns.py::row_repo]
US6:
  depends_on: []
  depends_on_merged: [US1, US2, US3, US10, US12]
  implements: [FR-020, FR-021, FR-022, FR-032]
  consumes:
    US1: [operator/rows.py::ROWS_SCHEMA]
    US2: [operator/session-brief.py::repo_row]
    US3: [operator/session-hook.py]
    US10: [factory/cli/operator_run.py::run_script]
    US12: [factory/supervision/units.py::InstallLayout.current_ergane, factory/supervision/units.py::InstallLayout.current_link]
US7:
  depends_on: []
  depends_on_merged: [US6]
  implements: [FR-023, FR-024]
  consumes:
    US6: [factory/cli/operator_hooks.py::entry_states]
US8:
  depends_on: []
  depends_on_merged: [US7]
  implements: [FR-025, FR-026]
  consumes:
    US7: [factory/cli/operator_hooks.py::remove_entries]
US9:
  depends_on: []
  implements: [FR-027]
  consumes: {}
US10:
  depends_on: []
  implements: [FR-028, FR-029]
  consumes: {}
US11:
  depends_on: []
  depends_on_merged: [US2, US3, US4, US10]
  implements: [FR-011, FR-030, FR-031]
  consumes:
    US10: [factory/cli/operator_run.py::run_script]
    US2: [operator/session-brief.py::repo_row]
    US3: [operator/session-hook.py]
    US4: [operator/session-brief.py::wake_lines]
US12:
  depends_on: []
  implements: [FR-033, FR-034]
  consumes: {}
```
