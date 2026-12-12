# Plan: Each repository acts under its own bounds and limits

## Reviewed source

Drafted on 2026-12-12 at `01602660`, the head of spec 286's draft branch.
Between `11ac0c34` (#1010, spec 287 marked landed) and `01602660` only spec
286's trio, `docs/decisions.md` (D-099) and `EXPECTED_CORPUS_SIZE` changed, so
every `operator/` and `tests/` anchor below is the code spec 287 left. Spec 286
is not landed: a fixer is editing it while this draft is written, and the
Operator rebases this trio onto 286's fixed head. Code that only 286 creates is
cited as a 286 plan reference, never as a tree line. Recheck every anchor by
symbol at your assignment base; the line numbers are hints (trap 1).

**Today's code this spec changes**

`operator/turns.py`
- `CAP_HOUR` and `CAP_DAY` (`operator/turns.py:31`), 6 and 60; `USAGE_CEILING` (`operator/turns.py:32`), 50; `MAX_TURNS_PER_CLAIM` (`operator/turns.py:33`), 2; `LANES` (`operator/turns.py:35`)
- `operator/turns.py:97` — `has_table`, and `operator/turns.py:141` — `due_rows`
- `operator/turns.py:179` — `TurnWake`; `operator/turns.py:196` — `TurnWake.hold`, which cuts a reason to 80 characters; `operator/turns.py:286` — `TurnWake.candidates`; `operator/turns.py:385` — `TurnWake.queue_candidates`; `operator/turns.py:395` — `TurnWake.usage`, which reuses a reading for 600 seconds
- `operator/turns.py:414` — `TurnWake.ordinary_hold`, which holds with `held: an ordinary turn is running` while any ordinary turn is starting or running, then with `held: cap 6/h` or `held: cap 60/24h` over every ordinary turn on the host that did not note `never started`, and only then reads the usage, `held: usage <n>%` or `held: usage unreadable`
- `operator/turns.py:430` — `TurnWake.start_turn`, whose unit is `ergane-operator-turn-<turn_id>-<first 8 characters of a uuid4>`
- `operator/turns.py:497` — `act_on`: the deadline pass, the ordinary pass behind `ordinary_hold`, then the queue pass behind `ordinary_hold`

`operator/act.py`
- `TREE` (`operator/act.py:25`), `OPS` (`operator/act.py:26`), `DEFAULT_DB` (`operator/act.py:27`), `CHECKOUT` (`operator/act.py:32`) and `QUEUE_BOUND` (`operator/act.py:37`)
- `operator/act.py:44` — `run`, every command with `cwd=CHECKOUT`; `operator/act.py:69` — `parser`; `operator/act.py:92` — `read_db`
- `operator/act.py:109` — `unresolved`, `operator/act.py:118` — `event_target` and `operator/act.py:127` — `read_command`
- `operator/act.py:159` — `check_target`, which accepts an `ergane` target, refuses any other but `unknown` with `the epic is not Ergane's`, and recovers `unknown` by comparing the epic's `target_repo` origin with the checkout's, loading `operator/wake.py` lazily for `normalize_remote`
- `operator/act.py:218` — `floor_action`: press keeps RETRY while it is offered and KILL only when it is not; answer needs a `question_new` event targeting `ergane`; neither reads a bounds file
- `operator/act.py:269` — `defer`, which refuses an unresolved escalation offering RETRY or KILL with `the bounds answer this escalation: press it`
- `operator/act.py:326` — `run_row`, which reads `repos/{owner}/{repo}/contents/operator/bounds.yaml?ref=ergane-buildout` through `gh api` in the checkout, finds `- action: run_granted_queued_row` under `allowed_unattended:` by a line scan, and reads `@landing_tip` from `repos/{owner}/{repo}/branches/ergane-buildout`
- `operator/act.py:412` — `main`, which refuses path flags inside a turn, requires `ERGANE_TURN_DIR` to be non-empty when set, and maps `Refused` to exit 1

`operator/rows.py`
- `operator/rows.py:270` — `parser`, whose `queue` takes `--grant` and a canonical JSON `--when`; `operator/rows.py:528` — `write_row`, whose `queue` branch requires an active grant

`operator/wake.py`
- `operator/wake.py:306` — `normalize_remote`, which reduces every form of a remote to lower-case `host/owner/repo`; `operator/wake.py:243` — `CliSources.remote_url`, which reads `git -C <path> remote get-url origin`; `operator/wake.py:488` — `resolve_targets`

`operator/turn.md` is spec 287's template, 3,470 characters with 12 `{tree}`s.
`operator/README.md`'s `## Turns` ends its lane paragraph with spec 282's
sentence `Ordinary turns run one at a time, for at most 30 minutes, capped at 6
an hour and 60 a day; they wait when weekly usage is 50% or higher, or
unreadable.` No test pins that sentence; `test_readme_names_the_files_and_reserves_lane_installation_for_the_operator`
pins eight other phrases of the section, which no story changes.

`operator/bounds.yaml` grants `escalation_buttons` and
`answer_spec_interpretation_questions` under `allowed_unattended`, and lists
`Anything on plate-solver's floor; never write its packet` under `always_ask`.
No story writes it.

**Spec 286's code this spec changes** (286 plan references; recheck each by
name in 286's landed code before the flip, trap 1)
- 286 US1 (286 plan, US1 design): `operator_repos` (`slug`, `checkout`, `landing_branch`, `state`) and `repo_scope`; `rows.py repo`; and the `queue` refusal under decision 9, `queued actions run only for ergane; <repo>'s turns observe and ask`, which US3 replaces.
- 286 US4 (286 plan, US4 design, "The due rule"): `row_repo(conn, kind, row_id)` in `operator/turns.py`, a grant's or work row's repository from `repo_scope`, `ergane` when there is none, and a queued row's its grant's.
- 286 US5 (286 plan, US5 design): `TurnWake.candidates`, which takes events of `ergane` and of active repositories; `start_turn`, which runs another repository's turn in its checkout with `--setenv ERGANE_OPERATOR_REPO=<slug>`; `reap`, which reads a turn's repository from its claim as `start_turn` does; and in `act.py`, `REPO` read from `ERGANE_OPERATOR_REPO`, another repository's active row read from `--db`, the refusal `turns for <slug> observe and ask` of `press`, `answer` and `run-row`, `defer`'s target check for another repository, `run_row`'s refusal of another repository's queued row, and `act.py`'s own copy of `BOUND_PLACEHOLDERS` and `filled_bounds`. In `turn.md`, its two sentences, the first of which US3 replaces.
- 286's changes in flight, assumed here: another repository's deadline-class events start turns in `act_on`'s deadline pass under the deadline lane's rules, gated by the `deadline` switch (286's decision 6 superseded); and an event stays a turn candidate while it is still waiting in the latest snapshot, not only for `FRESH_S` after first seen.
- 286 US9: the diff check refuses any node diff that touches `operator/bounds.yaml`, which is why no story here writes one.

**Tests that pin what this spec changes.** Found with `git grep` of the hold
texts, the bounds read and the act.py refusals in `tests/`, and from 286's
Refinement Record for the modules 286 adds. Trap 6 holds each story to it.
286's modules do not exist at this spec's reviewed revision, and neither do
US1's and US2's new modules when the record is checked, so the validator
cannot take them as `existing` record entries. Their dispositions are written
here and in each story's `preserved_behavior`; at the re-anchor on 286's
landed code, each 286 assertion named below becomes a `replace` entry under
its real test name (trap 1).
- **US1**: no landed test. `tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py:290` — `test_caps_hold_ordinary_but_never_deadlines_and_later_release`, `tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py:262` — `test_deadlines_bypass_a_running_ordinary_turn_and_judgment_waits_then_runs`, `tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py:308` — `test_usage_ceiling_and_unreadable_readings_are_cached_then_refreshed`, `tests/test_282_us4_a_queued_action_runs_once.py:295` — `test_queue_uses_the_ordinary_lane_caps` and `tests/test_282_us4_a_queued_action_runs_once.py:316` — `test_judgment_runs_before_queued_actions_and_queue_starts_count_against_caps` hold only `ergane` candidates against `ergane` turns, so each passes unedited: the history rows `Rig.history` writes claim `history-<n>`, which names no event, and `claim_repo` counts such a turn as `ergane`'s. From 286: the assertions in `tests/test_286_us5_turns_run_in_their_repository.py` that an ordinary `plate-solver` candidate waits while an ordinary `ergane` turn runs, or is held at `cap 6/h` by `ergane`'s turns.
- **US2**: no landed test. The 282 and 286 tests that run `act.py` with `ERGANE_TURN_DIR` set run outside any turn unit, so `act.py` finds none in the real cgroup and keeps spec 286's rule (trap 12).
- **US3**: in `tests/test_282_us1_a_turn_acts_through_one_script.py`, the module constant `BOUNDS` (`tests/test_282_us1_a_turn_acts_through_one_script.py:27`), and `tests/test_282_us1_a_turn_acts_through_one_script.py:123` — `test_press_runs_only_the_deployed_resolve_and_logs_it`, `tests/test_282_us1_a_turn_acts_through_one_script.py:151` — `test_choice_bound` (its passing case only), `tests/test_282_us1_a_turn_acts_through_one_script.py:220` — `test_answer_is_one_stripped_argument_and_logs_first_200_characters`, `tests/test_282_us1_a_turn_acts_through_one_script.py:485` — `test_defer_cannot_abandon_an_escalation_the_bounds_answer` and `tests/test_282_us1_a_turn_acts_through_one_script.py:540` — `test_away_log_failure_is_distinct_from_action_failure`, each of which counts or lists runner calls that now hold one bounds read, or presses with bounds that grant no press. Every other test in the module passes unedited once `BOUNDS` grants the four entries: `tests/test_282_us1_a_turn_acts_through_one_script.py:182` — `test_unknown_target_is_resolved_from_the_epics_own_repository` reads `calls[0]`, `calls[1:3]` and `calls[-1]`, which keep their places because the bounds read comes after the target check; the run-row tests classify calls by kind, and the Ergane read keeps spec 282's argv. From 286: in `tests/test_286_us1_every_row_belongs_to_one_repository.py`, the assertion that `queue` refuses a `plate-solver` grant; in `tests/test_286_us5_turns_run_in_their_repository.py`, the assertions that `act.py` refuses `press`, `answer` and `run-row` for `plate-solver` with `turns for plate-solver observe and ask`, that `press` and `answer` read no bounds file, and that `defer` records a deferral for a `plate-solver` escalation offering RETRY whatever the bounds say.

## Measured facts

Measured on tharpebox on 2026-12-12, read-only:

- **The live floor.** `sqlite3 -readonly ~/ergane-ops/operator/operator.db`:
  rows schema 2; one turn, ordinary, outcome `done`, started
  2026-12-11T16:54:29Z; events from 2026-12-11T15:18:03Z to
  2026-12-12T06:43:53Z: 20 `milestone`, one `needs_judgment`, no `deadline`.
- **plate-solver's checkout has two remotes.** `git -C ~/code/plate-solver
  remote -v`: `origin` is `https://github.com/bryantharpeorg/plate-solver.git`
  and `slalom` is `https://github.com/tharpeslalom/plate-solver`. `gh` would
  resolve `{owner}/{repo}` to `origin` only because
  `remote.origin.gh-resolved` is `base`, a setting any `gh repo set-default`
  changes. `~/code/ergane` has `origin` only and no `gh-resolved` setting.
- **A factory target shares its checkout.** `factory/workgraph/worktree.py:443`
  — `ensure` creates each node's worktree with `git worktree add` in the
  target repository, and plate-solver's registered target is
  `/home/tharpeboxadmin/code/plate-solver`, its operator checkout. Every node
  of a plate-solver epic therefore shares that checkout's refs, configuration
  and hooks. Ergane's epics build a clone under `~/ergane-ops/0.7/`, not
  `~/code/ergane`.
- **The cgroup.** `/proc/self/cgroup` on this host is cgroup v2, one line
  `0::/user.slice/user-1000.slice/user@1000.service/app.slice/<unit>`. A
  `systemd-run --user --unit <name>` service runs its processes in
  `<name>.service`, and a process cannot leave its cgroup without writing
  `cgroup.procs`, `systemctl` or `systemd-run`.
- **Claude Code's permission rules**, read on 2026-12-12 from
  `https://code.claude.com/docs/en/permissions.md`: "Environment variable
  assignments: an allow rule matches past only certain known-safe variables,
  so `Bash(npm test *)` matches `NODE_ENV=test npm test`." The page does not
  list them. It also says that a Bash rule "matches the command text Claude
  writes", and so "isn't a security boundary around the program".
- **Story sizes**, `git show --format= <sha> | wc -c`: 282 US1 58,472 (act.py
  from nothing); 282 US2 32,625; 282 US3 61,295 (turns.py from nothing); 282
  US4 46,321 (run-row and the due rule, in act.py and turns.py); 287 US1
  53,021, of which a 376-line evidence file is most; 287 US2 25,185 (one
  turns.py change, a new module on 282 US3's rig, two 282 test edits); 137 US1
  17,445 (one function beside an existing rule, and its tests).

## What already exists, and what it saves

| Need | Existing piece | Used? | What it saves |
| --- | --- | --- | --- |
| A repository for every row and turn | 286's `operator_repos`, `repo_scope`, `row_repo` and its reap's claim rule | Yes | A second repository key. `claim_repo` is that rule named once in each of the two scripts. |
| The per-repository limits | `TurnWake.ordinary_hold` and its hold texts | Extended with a repository | A second limiter. The texts stay 282's for `ergane`. |
| Reading a landed bounds file | `run_row`'s `gh api …/contents/operator/bounds.yaml` read and its line scan | Generalized into `landed_bounds` and `granted` | A YAML parser, which a standard-library script cannot import. |
| The placeholder rule | 286's `filled_bounds` copy in `act.py` | Yes | A third copy. |
| Naming a GitHub repository from a checkout | `normalize_remote`, which `check_target` already loads lazily | Yes | A second remote parser. |
| Knowing which turn a process is | The unit `start_turn` names and the `turns` row it writes | Yes, through `/proc/self/cgroup` | A token handed to the turn, which the turn could then pass on. |
| A per-repository switch for actions | The bounds file itself | Yes | A per-repository lane switch: a repository whose bounds grant nothing only observes and asks. |

## Terms

- **The acting repository**: the repository `act.py` acts for. Inside a turn
  unit it is the turn's, from the wake's records (US2); otherwise
  `ERGANE_OPERATOR_REPO`, or `ergane`, as spec 286 left it.
- **A bound entry**: one of four names a landed bounds file grants by a line
  `  - action: <name>` under `allowed_unattended:`. `escalation_retry`,
  `escalation_kill_node`, `answer_spec_interpretation_questions` and
  `run_granted_queued_row`. Every other entry is prose, and grants nothing in
  code.
- **Landed bounds**: a repository's `operator/bounds.yaml` as GitHub serves it
  at the repository's landing branch, with 286's placeholders filled.
- **A turn unit**: the systemd service `start_turn` starts for a turn,
  `ergane-operator-turn-<turn_id>-<8 hex>.service`.
- **`claim_repo`**: the repository of a claim: an event's target, `ergane` for
  `ergane` and `unknown`; a queued row's grant's repository; `ergane` when the
  claim names neither.

## Dispatch

Three stories, each estimated under the preferred 65,536 bytes (constitution
Principle VIII), code, tests and evidence together, against the landed stories
under "Measured facts".

| Story | Estimate | Comparable |
| --- | --- | --- |
| US1 each repository's ordinary turn and limits | 20 to 28 KB | 287 US2 (25,185): one `turns.py` change and a new module on 282 US3's rig; plus `claim_repo`, one README sentence and one 286 assertion's replacement |
| US2 a turn cannot choose its repository | 16 to 24 KB | 137 US1 (17,445): one rule beside an existing check, and its tests; plus the parity test |
| US3 actions under the turn's own landed bounds | 46 to 58 KB | 282 US4 (46,321), which changed `run_row` and the due rule in two scripts; plus the `rows.py queue` rule, the version rule, two `turn.md` sentences, four README sentences, six 282 assertions' replacements and the 3.2 KB pasted copy of Ergane's bounds |

US3's code is about 6 to 8 KB (`landed_bounds`, `bounds_version` and
`granted` 3.5, the four verbs 2 to 3, `rows.py` 1, `turn.md` and the README
1.5), its new module 27 to 34 KB with `LANDED_ERGANE_V1`, the 282 and 286
replacements 5 to 7 KB, and its evidence 3 KB. It is the largest story and
stays under the preferred bound only if the evidence stays short (trap 17). A
builder whose diff passes 65,536 bytes stops and asks: this spec carries no
owner exception to Principle VIII.

- **US1** starts first. It touches only `turns.py`, the README's limits
  sentence and its own tests.
- **US2** starts once US1 is merged: its parity test loads US1's `claim_repo`.
- **US3** starts once US1 and US2 are merged: it changes `act.py` after US2,
  builds on US2's `acting_repo`, and writes the README's `## Turns` and 286's
  US5 module after US1.

Flip the spec to ready only after 286 has landed and this trio is re-anchored
on it (trap 1). No story writes outside its declared writes.

## US1 design

**The knobs.** In `operator/turns.py`, beside `CAP_HOUR, CAP_DAY = 6, 60`:
- `ORDINARY_SLOTS = 1`, new: the ordinary turns one repository may have
  starting or running at once.
- `CAP_HOUR` and `CAP_DAY` keep their names and values, and now count one
  repository's ordinary turns. Their names are landed; a new identifier says
  limit (trap 14).
- `USAGE_CEILING` stays 50, one for the host. The deadline lane's constants,
  `DEADLINE_S`, `DEADLINE_LEASE_MIN` and `MAX_TURNS_PER_CLAIM`, do not change.

They stay module constants, changed only by a reviewed pull request, as spec
282 set them, rather than a setting the service or a repository's bounds can
change: they bound what unattended turns spend of the account the builders
share (D-095).

**Why these defaults.** Spec 282 sized 6 an hour and 60 a day for one floor,
Ergane's. They are not a throughput target: Ergane's floor raised one
`needs_judgment` event in 15.5 hours of recording and no deadline event
(Measured facts), so a limit binds only on a runaway, such as one event raised
again and again. Shared, one repository's runaway would hold every other
repository's turns as well, oldest first; kept per repository, it holds only
its own. The one usage ceiling still stops every repository's ordinary turns
together once the week reads 50%, which is the bound on what they cost. With
two repositories the worst case is two ordinary turns at once and 12 an hour,
each still at most 30 minutes. A host-wide limit beside the ceiling is
question 2 for Bryan.

**`claim_repo(conn, claim_id)`**, a module function in `turns.py`, read only:
1. an `events` row whose `event_id` is `claim_id`: its `target`, with
   `unknown` read as `ergane`;
2. else a `queue` row whose `queue_id` is `claim_id`: its grant's repository,
   through 286's `row_repo(conn, "queue", claim_id)`;
3. else `ergane`.
Each table is checked with `has_table` first. This is the rule 286's
`start_turn` and `reap` apply (286 plan, US5 design, "Which repository a turn
is for" and "Reaping"). If 286 landed that rule as a named function with this
signature, `claim_repo` calls it; otherwise `claim_repo` is written here and
286's `start_turn` and `reap` are left as they are. US1-S7 holds `claim_repo`
to the repository each started turn's argv carries.

**`ordinary_hold(repo="ergane")`.** One query reads the ordinary turns that
are `starting` or `running`, or started in the last 86,400 seconds, with their
`claim_id`, `started_at`, `outcome` and `note`; each is attributed with
`claim_repo`, and only `repo`'s count:
1. `ORDINARY_SLOTS` or more `starting` or `running`: `held: an ordinary turn
   is running`;
2. for `(3600, CAP_HOUR, f"{CAP_HOUR}/h")` and `(86400, CAP_DAY,
   f"{CAP_DAY}/24h")`: that many or more started since, not noting `never
   started`: `held: cap <label>`;
3. the usage, exactly as today, through `TurnWake.usage`, which reuses one
   reading for 600 seconds, so one wake reads it once for every repository.
For a repository other than `ergane`, the reason is followed by ` (<slug>)`,
as 286's away-log lines name a repository. For `ergane` each reason is 282's
text, so the 282 tests that pin it pass unedited. The order is 282's: the
running and count checks before the usage, so a held candidate reads no usage.

**`act_on`.** The ordinary pass and the queue pass each call
`ordinary_hold(claim_repo(conn, <the candidate's claim id>))`: the event's
`event_id`, or the queued row's `queue_id`. The deadline pass never calls
`ordinary_hold`, so no deadline turn waits on an ordinary limit, and no count
reads a turn whose lane is `deadline`. Nothing else in `act_on` changes: the
passes, their order and the lane switches are 286's.

**The README.** In `operator/README.md`'s `## Turns`, replace spec 282's
sentence `Ordinary turns run one at a time, for at most 30 minutes, capped at
6 an hour and 60 a day; they wait when weekly usage is 50% or higher, or
unreadable.` with this sentence, word for word:
- `Each repository's ordinary turns run one at a time, for at most 30 minutes, at most 6 an hour and 60 a day for that repository; every repository's ordinary turns wait when the account's weekly usage is 50% or higher, or unreadable.`

No other line of the section changes, so the phrases
`test_readme_names_the_files_and_reserves_lane_installation_for_the_operator`
pins there hold.

## US2 design

**Why the unit.** Under 286, a turn's repository is `ERGANE_OPERATOR_REPO`,
which the wake sets on the turn's unit. A command written as
`ERGANE_OPERATOR_REPO=ergane python3 -I <tree>/operator/act.py press …` would
act as Ergane if Claude Code's allow rule matched past that assignment. Its
documentation says an allow rule matches past only "certain known-safe
variables", does not list them, and calls a Bash rule no security boundary
around the program (Measured facts). With each repository now holding its own
ordinary turn (US1), an Ergane turn and a plate-solver turn can run at once,
so a turn that names another repository could act on a live floor that is not
its own. The repository must therefore come from something no command the
turn writes can change: the systemd unit it runs in. A process cannot leave
its unit's cgroup without `systemd-run`, `systemctl` or a write to
`cgroup.procs`, and a turn has none of them: its settings deny `Bash(systemd-run *)`,
`Bash(systemctl *)`, `Write` and `Edit`, and allow nothing else that writes.

**The pieces**, in `operator/act.py`:
- `CGROUP = Path("/proc/self/cgroup")`, a module constant a test points at a
  file under `tmp_path`.
- `TURN_UNIT = re.compile(r"ergane-operator-turn-([0-9]+)-[0-9a-f]{8}\.service")`,
  the unit `start_turn` names (`operator/turns.py:430` — `TurnWake.start_turn`)
  with systemd's `.service` suffix, matched with `fullmatch` against one path
  component.
- `own_turn()`: reads `CGROUP`; for each line, takes the path after its
  second `:`, splits it on `/`, and returns `(turn_id, unit)` for the first
  component `TURN_UNIT` matches, `unit` being the component without
  `.service`, as the `turns` row stores it; `None` when no component matches.
  An `OSError` is `Refused(f"cannot read {CGROUP}: {error}")`.
- `claim_repo(conn, claim_id)`: `act.py`'s own copy of US1's rule, in SQL on
  the read-only connection: the event's target with `unknown` as `ergane`;
  else the queued row's grant's `repo_scope` row, `ergane` when there is none
  or no `repo_scope` table; else `ergane`. `act.py` and `turns.py` never import
  each other (trap 8), so the two copies are held to the same answers by
  US2-S6's parity test, as 286 holds its two placeholder copies.
- `acting_repo(args, turn_dir)`: the acting repository.
  - `turn_dir` is `None` (no `ERGANE_TURN_DIR`): spec 286's rule, and `CGROUP`
    is not opened, so nothing outside a turn reads host state.
  - `own_turn()` is `None`: spec 286's rule.
  - Otherwise, each refused with `Refused`, exit 1, before any verb reads or
    runs anything:
    - `Path(turn_dir).name` is not the turn id, or its parent's name is not
      `turns`: `ERGANE_TURN_DIR does not name turn <id>'s folder`;
    - no `turns` table, or no row with that `turn_id` and `unit`: `turn <id>
      has no row for its unit`;
    - its `outcome` is neither `starting` nor `running`: `turn <id> is
      <outcome>`;
    - `os.environ.get("ERGANE_OPERATOR_REPO") or "ergane"` is not
      `claim_repo` of its `claim_id`: `turn <id> is for <repo>`.
  - It returns the repository, and the turn id for the `--by` check.
- **`--by`.** Inside a turn unit, `press`, `answer`, `run-row` and `defer`
  refuse a `--by` other than `daemon turn <id>`: `inside turn <id>, --by is
  daemon turn <id>`. `run-row` already refuses another turn's name against
  `ERGANE_TURN_DIR` (`operator/act.py:412` — `main`); this holds the other
  three to the same name, so the away-log names the turn that acted.

`main` calls `acting_repo` once, after the parse and its path-flag refusals
and inside the `try` that maps `Refused` to exit 1, and every place 286 reads
its module-level `REPO` (286 plan, US5 design, `act.py`) reads the result. The
acting repository must still be `ergane` or an active repository, by 286's
own check, which stays.

**Why only when `ERGANE_TURN_DIR` is set.** Only the wake sets it, on the turn
unit. A turn cannot unset it with any command its settings allow: an empty
value is already refused (`main`), and unsetting needs `env -u` or `unset`,
which no allow rule matches. A process outside a unit, a session or a test,
never opens `CGROUP`. And a process inside a unit that names no turn, such as
the factory's gate running pytest inside `ergane-worker@<build>.service`,
keeps 286's rule, which is why the 282 and 286 modules pass unedited (trap
12).

**Where the unit is not visible.** In a cgroup namespace that hides the path,
`own_turn` finds nothing and 286's rule applies. A turn cannot create one with
its allowed commands, and US2's release step proves the unit is visible to
`act.py` in a real unit on this host.

## US3 design

**The entries.** Four names, each the narrowest thing `act.py` can already do:
- `escalation_retry` (`RETRY_BOUND`): press RETRY, only while RETRY is offered.
- `escalation_kill_node` (`KILL_BOUND`): press KILL, only when RETRY is not
  offered and KILL is. KILL_EPIC and PAUSE_EPIC stay out of `act.py`'s parser.
- `answer_spec_interpretation_questions` (`ANSWER_BOUND`): answer a question,
  1 to 4,000 characters, as spec 282 checks it. Ergane's bounds already carry
  this name, so its meaning is unchanged.
- `run_granted_queued_row` (`QUEUE_BOUND`, `operator/act.py:37`): run a
  granted, claimed, unexpired queued row, with every check spec 282 makes.

Spec 282's coded rules stay the ceiling: an entry lets `act.py` do what the
rule already allows, and never more. A bounds file can only take an action
away. Ergane's prose entry `escalation_buttons` grants nothing in code
(question 1 for Bryan).

**`granted(text)`**, the grammar, over the filled text:
- the line `allowed_unattended:`, exactly, opens the block;
- a blank line, or one whose first non-space character is `#`, neither ends
  the block nor grants;
- any other line beginning with a non-space character ends the block;
- inside the block, a line that `fullmatch`es
  `BOUND_ENTRY = re.compile(r"  - action: ([a-z][a-z0-9_]*)")` grants its
  name: two spaces, `- action: `, the name, and nothing after it.
A name under `candidates:` or `always_ask:`, a prose line inside a `scope: >`
(indented six spaces in Ergane's file), a quoted name, or one followed by a
comment grants nothing, so every mistake narrows. Unlike spec 282's scan, a
comment line inside the block no longer ends it, as YAML reads it. `granted`
returns every name the block holds, prose names such as `observe` included;
only `require_bound` decides what a name lets `act.py` do.

**The version.** Before `granted`, `bounds_version(text)` requires exactly
one line at column 0 that `fullmatch`es `version: (.*)`, whose value is `1`.
No such line, two, or any other value (`2`, `"1"`, `1.0`) is
`Refused(f"landed bounds of {repo} have version {value}; act.py reads version 1")`,
or `... name no version` when there is none. The format stays version 1:
every entry is additive, a version-1 file without the entries grants less,
and an older `act.py` ignores them (see "Upgrade and migration").

**Ergane's own file.** Ergane's `operator/bounds.yaml` at this base, version
1, is accepted unchanged: of the four entries it grants only
`answer_spec_interpretation_questions`, so after US3's deploy an Ergane turn
answers but presses nothing until Bryan's pull request lands this edit, and
nothing else: directly after the `escalation_buttons` entry's line
`    since: 2026-08-30` (its line 31 at `01602660`), insert the two lines
`  - action: escalation_retry` and `  - action: escalation_kill_node`. Scope
lines under them are his to add and grant nothing. No story writes that file
(286's US9 refuses it); US3's test holds the edit's exact text against a
byte-for-byte copy of the file (trap 21).

**`landed_bounds(args, repo, runner)`** returns the granted set, or refuses:
- For `ergane`: spec 282's read, unchanged: `gh api
  repos/{owner}/{repo}/contents/operator/bounds.yaml?ref=ergane-buildout --jq
  .content` through `read_command`, in the Ergane checkout, whose one remote
  `gh` resolves (Measured facts).
- For another repository: its active row (286); then `git -C <checkout> remote
  get-url origin` through `read_command`; then `normalize_remote`, loaded from
  `operator/wake.py` as `check_target` loads it, which must `fullmatch`
  `github\.com/([a-z0-9-]+)/([a-z0-9._-]+)`, else `<repo>'s origin is not a
  GitHub repository`; then `gh api
  repos/<owner>/<name>/contents/operator/bounds.yaml?ref=<landing branch>
  --jq .content`. The repository is named, not left to `gh`'s choice of
  remote, because plate-solver's checkout has two (trap 11).
- Then, for every repository: base64 and UTF-8 decoding, `unreadable landed
  bounds` on failure as spec 282 refuses; 286's `filled_bounds` copy over the
  whole text, `landed bounds unavailable: <cause>` on failure; then
  `bounds_version`; then `granted`. A repository with no bounds file is a
  `gh api` read that exits non-zero, refused like any failed read.
Every failure is a `Refused`, exit 1, and no action runs. There is no second
read: no fallback to the checkout's ref, to its working copy, to `ergane`'s
file, or to spec 282's coded rule. Each invocation reads at most one bounds
file, the acting repository's.

**`require_bound(args, repo, name, runner)`**: `landed_bounds`, then
`Refused(f"landed bounds of {repo} lack {name}")` when `name` is not granted.

**Each verb**, with the acting repository from US2:
- **`press`**: `unresolved`, then the target: for `ergane`, spec 282's
  `check_target`, its `unknown` recovery included; for another repository,
  the `escalation_pending` event's target must be that repository, else `the
  epic is not <repo>'s`, `unknown` included. Then spec 282's choice rule.
  Then `require_bound` with `RETRY_BOUND` or `KILL_BOUND`. Then `ergane build
  resolve`. The bounds read is last before the action, so every refusal spec
  282 tests still calls no runner (trap 10).
- **`answer`**: spec 282's checks, the `question_new` event's target being the
  acting repository; then `require_bound` with `ANSWER_BOUND`; then `ergane
  build answer`.
- **`run-row`**: spec 282's database checks and 286's refusal of a queued row
  whose grant is not the acting repository's, now for every repository; then
  `landed_bounds` and `QUEUE_BOUND`, in place of spec 282's scan; then the
  worker, requirements and argument checks; `@landing_tip` from
  `repos/{owner}/{repo}/branches/ergane-buildout` for `ergane`, as today, and
  from `repos/<owner>/<name>/branches/<landing branch>` for another
  repository; then the marker and the row, which runs in the Ergane checkout
  with its own argv, as spec 282 runs every row.
- **`defer`**: the reason check; 286's target check for another repository;
  then, for an unresolved escalation offering RETRY, or offering KILL and not
  RETRY, the choice spec 282's rule allows is computed and `landed_bounds`
  read: when its entry is granted, spec 282's `the bounds answer this
  escalation: press it`; when it is not, or the read refuses, the deferral is
  recorded. A question, a resolved escalation and one offering neither choice
  are deferred with no read.
- 286's `turns for <slug> observe and ask` refusal is removed. `status`,
  `pending` and `show` read no bounds.

The away-log lines keep 286's ` (<slug>)` for another repository.

**`rows.py queue`.** 286's refusal of another repository's grant is removed.
For a grant whose repository, from `repo_scope` or `ergane`, is not `ergane`,
a `--when` that decodes to an object holding `landing_tip_moved` exits 1,
writing nothing: `<repo>'s queued rows wait on an epic or a node;
landing_tip_moved is ergane's landing tip`, because the wake reads only
Ergane's landing tip (286's Out of scope). Every other rule of `queue` is
286's: the row has no `repo_scope` row and is its grant's.

**`operator/turn.md`.** Replace 286's sentence `` A turn for another
repository runs in its checkout, records its rows there, and observes and
asks: act.py does not press, answer or run a queued row for it. `` with the
first sentence below, and add the second after 286's sentence on unavailable
bounds, in the same paragraph, word for word:
- `` A turn for another repository runs in its checkout and records its rows there. act.py checks every press, answer and queued row against the landed bounds of the repository the wake started you for, never another repository's. ``
- `` If act.py refuses a press, an answer or a queued row because those bounds lack it, do not try another choice: record an ask with the `ask` command, run the `defer` command for your event with the ask id as its reason, and stop. ``

They follow spec 287's rules: they name commands by verb, `act.py checks` and
`act.py refuses` name no verb of `act.py`, and they add 297 characters to
286's 3,928, so `turn.md` is 4,225 characters and 5,689 rendered with a
128-character tree path, under 6000 (trap 13). Measure at your base: if 286
landed `turn.md` longer than its plan says, stop and ask before trimming
anything.

**`operator/README.md`.** In `## Turns`, directly after the sentence `The
\`run_granted_queued_row\` bound must land in \`bounds.yaml\` before the
\`queue\` lane can run anything.`, these four sentences, word for word:
- `` `act.py` checks every press, answer and queued row against the landed `operator/bounds.yaml` of the turn's own repository, read from GitHub at that repository's landing branch, never from a checkout. ``
- `` Four entries under `allowed_unattended` are checked in code: `escalation_retry` allows RETRY while it is offered, `escalation_kill_node` allows a node-only KILL when RETRY is not offered, `answer_spec_interpretation_questions` allows an answer, and `run_granted_queued_row` allows a granted queued row. ``
- `` Each is an `- action: <name>` line indented two spaces with nothing after the name; any other entry grants nothing, and bounds that cannot be read or filled refuse every action. ``
- `A turn's repository is the one the wake started it for, read from the turn's own unit, so no repository's bounds widen another's.`

## Why no repository's bounds widen another's

Each rule closes one path; together they are the security argument.

1. **One file per action.** `landed_bounds` reads only the acting repository's
   file, named from that repository's own row and `origin`. No code path
   reads another repository's file for it, and a failed read refuses: nothing
   falls back to Ergane's file or to spec 282's coded rule.
2. **Its own floor only.** `press` and `answer` act only on an event the wake
   recorded for the acting repository, and `run-row` only on a queued row
   whose grant is that repository's. A plate-solver turn cannot reach an
   Ergane escalation, and an Ergane turn cannot reach plate-solver's, whatever
   either file grants. For turns, that is how the Ergane operator never acts
   on plate-solver's floor: its bounds' `always_ask` line becomes code.
3. **The turn does not choose.** The acting repository comes from the turn the
   wake started, through its unit (US2), not from any value the turn's
   command line can carry.
4. **The coded ceiling.** An entry enables what spec 282's rule already
   allows, never more; KILL_EPIC and PAUSE_EPIC are not in the parser, and KILL
   is refused while RETRY is offered. A misspelled or unknown entry grants
   nothing.
5. **Only Bryan writes a bounds file.** The file is read from GitHub at the
   landing branch, which moves only through the merge queue or Bryan's own
   pull request, and 286's US9 refuses any node diff that touches it. A local
   ref, which a factory node of plate-solver shares (Measured facts), and a
   working copy are never read.
6. **Unfilled placeholders and unknown versions refuse.** 286's placeholder
   rule and the version rule run on the whole text before `granted`, so a
   file that names an unset path, or that is not version 1, grants nothing.

## Operator steps after landing

Every step is the Operator's, on Bryan's go, and none is a story. The Ergane
operator never acts on plate-solver's floor and never writes its packet;
plate-solver's own operator does its side.

**Release steps.**
1. **Ergane's bounds carry the entries before the deploy.** Bryan's own pull
   request to Ergane's `operator/bounds.yaml` makes the edit US3's design
   names, and nothing else is needed: the two lines `  - action:
   escalation_retry` and `  - action: escalation_kill_node` directly after
   the `escalation_buttons` entry, with `run_granted_queued_row` added only if
   he wants the queue lane. The file stays version 1. It may be the same pull
   request as 286's placeholder conversion. It lands on `ergane-buildout`
   before the deploy that carries US3; without it, after that deploy, Ergane's
   turns answer but press nothing, and record asks and defer instead.
2. **One deploy.** The worker is redeployed at or after US3's merge, on a quiet
   floor: the wake, `turns.py` and `act.py` run from the deployed tree. One
   deploy serves all three stories.
3. **The real-unit check** (US2). Against a scratch ops folder whose
   `operator/operator.db` holds only an empty `turns` table, created from the
   deployed tree's `operator/turns.py` `SCHEMA`, run
   `act.py pending` from the deployed tree inside a transient unit named
   `ergane-operator-turn-999999-00000000`, with `ERGANE_OPS_DIR` set to the
   scratch folder and `ERGANE_TURN_DIR` to its `turns/999999`. It exits 1 with
   `act: refused: turn 999999 has no row for its unit`, which proves `act.py`
   sees its unit on this host. Run outside a unit, the same command does not
   refuse for the turn.
4. **The first real turn of each repository**, once lanes are on: read its
   folder, and check that every press, answer and queued row it attempted ran
   or was refused as its own repository's bounds say.

**The plate-solver move.** This list supersedes the order of 286's `The
plate-solver move` once this spec lands, and keeps every rule 286 gives each
step.
1. **286's first steps.** 286's gate deploy, Ergane's placeholder conversion
   (with release step 1's entries) and plate-solver's first bounds file. That
   file grants `escalation_retry` only, the seat's standing away-mode approval
   (question 4 for Bryan). plate-solver's own seat drafts it, as an ask, from
   its packet's approvals, and Bryan lands it through his own pull request in
   plate-solver's repository, on `main`.
2. **The deploy** of a build carrying every story of 286 and of this spec
   (release step 2), then 286's link step.
3. **The real-unit check** (release step 3).
4. **Ergane installed** through `deployments/current`, as 286 gives it, by the
   Ergane operator.
5. **plate-solver's seat ends.** Its last session closes with no successor
   prompt, and no plate-solver session is open until step 6 is done.
6. **plate-solver installed**, as 286 gives it, by the Ergane operator through
   the same executable. This writes host wiring only: plate-solver's untracked
   `.claude/settings.local.json` and its `operator_repos` row. It reads and
   writes nothing on plate-solver's floor or in its packet.
7. **plate-solver's rows, by plate-solver's operator.** The first plate-solver
   session on rows records the packet's open asks, active grants and open work
   with `--repo plate-solver`, by 286's rules (by hand, 285's `--at`, `pr` or
   `epic` done conditions, a `ps_` prefix on a colliding id, never
   `import-packet`). The packet is read and never written. The Ergane operator
   records none of these rows.
8. **The handoff skill retired**, in that same session, immediately after step
   7, as 286 gives it.
9. **Turns.** Once lanes are on, plate-solver's turns press RETRY on its own
   escalations and nothing else, as its bounds grant; KILL and answers stay
   Bryan's. Each repository has its own ordinary turn and limits (US1), and
   deadline events take the deadline lane (286).

## Upgrade and migration

**Who has an operator to upgrade.** The v0.9.0 wheel ships only the
`factory` package, so no 0.8 or 0.9 install off this host has any operator
script. The session scripts reach a wheel install only through 286's US10 and
US6 (`ergane operator install`), and the wake, `turns.py` and `act.py` run
only from a worker deployment's tree (286's Out of scope). So 289 reaches a
host by two paths:
- a worker deploy of a build that carries it, which brings US1's `turns.py`,
  US2's and US3's `act.py`, and US3's `turn.md`;
- an `ergane` release that carries 286 and 289, whose packaged `rows.py`
  carries US3's `queue` rule. 289 changes neither the brief nor the session
  hook.
On tharpebox, the one host with an `operator.db` (rows schema 2, Measured
facts), upgrading from 0.9 is 286's own migration on first write, as 286's
release steps give it, and then 289's deploy, which migrates nothing. A host
upgrading from 0.8 or 0.9 with no operator gets 286 and 289 together, at
`ergane operator install`.

**(a) Schema: none changes.** No story adds a table, a column, an index or a
version: rows stay at 286's schema 3, the wake at 286's schema 2, and the
turns tables at `SCHEMA_VERSION` (`operator/turns.py:39`), 1. Per-repository
limits need no repository column, because `claim_repo` derives each turn's
repository from what the wake already recorded when it claimed: the event's
target, or the queued row's grant and that grant's `repo_scope` row (286),
each written once and never changed. The cost is reading at most
`CAP_DAY + ORDINARY_SLOTS` recent ordinary turns per repository, per
candidate. So:
- nothing migrates on first use, and no story's release step touches the
  database;
- an older `rows.py`, `wake.py`, `turns.py`, `act.py` or brief from 286 opens
  a database a 289 build wrote exactly as it opens one 286 wrote: the same
  versions, so no exit 3 and no column misread. A `rows.py` older than 286
  refuses the schema-3 database with exit 3, as 286 says; that is 286's change;
- US1-S6 and US3-S8 assert that the turns and rows schemas and versions are
  unchanged, so a story that adds one fails its own test.

**Downgrade** (release owner: Operator, on Bryan's word, only to go back).
289 adds no schema, so going back is a worker deploy of the earlier build,
and, for the session scripts, the earlier `ergane`; there is no `sqlite3`
step. Rows written under 289 stay. The only rows 289 lets anyone write that
286 would refuse are another repository's queued rows (US3's `queue`). A 286
`act.py` refuses to run them, so each costs at most `MAX_TURNS_PER_CLAIM`
turns before it is held. Before rolling the worker back past 289 with the
queue lane on, the Operator takes the queue lane off until those rows have
expired or the worker is forward again.

**(b) The bounds format stays version 1.** Ergane's `operator/bounds.yaml`,
version 1 and Bryan's, is accepted unchanged after 289: it grants answers and
no press until the two-line edit US3's design names, which lands only as
Bryan's own pull request (release step 1), never as a story's write, and
which 286's US9 would refuse from any node. US3-S10 holds both: a
byte-for-byte copy of the landed file is accepted and grants only
`answer_spec_interpretation_questions` of the four entries, the copy with the
edit grants the three press and answer entries, and the worktree's own file,
whatever Bryan has landed by then, is accepted. Read by an older `act.py`, a
file carrying the new lines works as before: spec 282's scan looks only for
`run_granted_queued_row`, and 286's brief shows the lines as text.

**(c) No file, or another version.** After the upgrade, a repository with no
`operator/bounds.yaml` on its landing branch, or one whose `version:` line is
missing, doubled or not `1`, has every press, answer and queued row refused
with `act: refused:` and the cause. Its turns can still record asks and
defer, so they observe and ask. Nothing falls back to Ergane's file or to
spec 282's coded rule (US3-S4, US3-S5). This holds for `ergane` too: Ergane's
turns lose their presses if its file is removed. 286's brief does not check
the version; `act.py` does.

**(d) Two Ergane versions against one `operator.db`.** Three kinds of process
open it:
- the wake, `turns.py` and every turn's `act.py`, all from the tree of
  Temporal's current worker version (`operator/wake-current.sh`, and the
  `{tree}` each turn's settings name), so one wake never mixes versions: US1's
  limits, US2's binding and US3's checks arrive and leave together;
- a session's brief, hook and `rows.py`, the packaged copy of the `ergane`
  its hooks recorded, `deployments/current/tree/.venv/bin/ergane` (286's
  US12), which after a manual rollback can name another build than
  Temporal's current one until the next deploy (286's Out of scope);
- `rows.py` run by hand from another checkout or release.

With no schema change, any two builds from 286 on open the database alike.
What each pair does:

| Wake build | Session `rows.py` | What happens |
| --- | --- | --- |
| 289 | 289 | As this spec designs it. |
| 289 | 286 | A session's `queue` refuses another repository's grant, as 286 does. Nothing else a session runs differs. |
| 286 | 289 | A session can queue another repository's row that the 286 wake's `act.py` refuses to run: at most two turns each, then held; the queue lane goes off for a rollback (above). The 286 wake shares one ordinary turn and one set of limits, presses for `ergane` by spec 282's coded rule whatever its bounds grant, and keeps another repository's turns to observing and asking. |
| 286 | 286 | As 286 designs it. |

The build that acts is always the wake's, so a turn acts by 286's rules or by
289's, never a mix of the two, and never more than the build that runs it
allows. Two writers at once take SQLite's lock, as every operator script
already does.

## Writes

- **US1**: `operator/turns.py`; `operator/README.md`; `tests/test_289_us1_each_repository_has_its_own_ordinary_turn.py`; `tests/test_286_us5_turns_run_in_their_repository.py`; `specs/289-each-repository-acts-under-its-own-bounds-and-limits/artifacts/us1-evidence.md`
- **US2**: `operator/act.py`; `tests/test_289_us2_a_turn_cannot_choose_its_repository.py`; `specs/289-each-repository-acts-under-its-own-bounds-and-limits/artifacts/us2-evidence.md`
- **US3**: `operator/act.py`; `operator/rows.py`; `operator/turn.md`; `operator/README.md`; `tests/test_289_us3_a_turn_acts_only_as_its_bounds_allow.py`; `tests/test_282_us1_a_turn_acts_through_one_script.py`; `tests/test_286_us1_every_row_belongs_to_one_repository.py`; `tests/test_286_us5_turns_run_in_their_repository.py`; `specs/289-each-repository-acts-under-its-own-bounds-and-limits/artifacts/us3-evidence.md`

Any other path needs refinement first. No story writes
`operator/bounds.yaml`, `operator/turn-settings.json`, `operator/wake.py`,
`operator/session-brief.py`, `operator/session-hook.py`, `CLAUDE.md`, or any
`.claude/` or `.agents/` file.

## Named traps

1. **Re-anchor on 286's landed code before the flip.** This trio was drafted
   against 286's plan while 286 was being edited, and a spec drafted against
   another spec's plan has needed a review against that spec's code before:
   282's plan-based passes missed what a review against 281's code found.
   Before the flip, once 286 has landed: re-read every 286 name under
   "Reviewed source" in its code (`row_repo`, the claim rule of `start_turn`
   and `reap`, `act.py`'s `REPO`, its observe-and-ask refusal, its `defer`
   and `run_row` rules, `filled_bounds`, the `queue` refusal, `turn.md`'s
   sentences and length); replace each "286 plan" reference with a tree
   anchor; replace the 286 test assertions this plan names with their real
   test names; remap every tree anchor; re-take the decision number and
   `EXPECTED_CORPUS_SIZE`; and run `ergane spec validate` immediately before
   the flip.
2. **286's changes in flight are assumed.** Another repository's deadline
   events start in the deadline pass, and an event stays a candidate while it
   waits in the latest snapshot. If 286 lands otherwise, US1-S5 and the
   candidate rules are re-checked before the flip.
3. **Rename no test.** A module's hosted timing hint is keyed by its test node
   ids. Change a test's body and keep its name, with a one-line comment saying
   what it checks since 289. Do not refresh
   `scripts/ci_evidence/hosted-timings.json`.
4. **Run pytest with the temp-folder recipe.** Leftover pytest folders have
   exhausted `/tmp`'s inodes four times. Run every pytest command as `mkdir -p
   .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q
   -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" <modules>`.
   Each story ends at its development command; the factory runs the declared
   gate after you stop (D-090).
5. **Never touch real state.** Every test sets `ERGANE_OPS_DIR`,
   `ERGANE_STATE_HOME`, `XDG_STATE_HOME`, `XDG_RUNTIME_DIR` and `HOME` under
   `tmp_path`, and points `act.CGROUP` at a file under `tmp_path`. No test
   opens the live `operator.db`, `~/code/plate-solver`, `~/ergane-ops` or a
   real `/proc` file it asserts on, and no test runs `git`, `gh`,
   `systemd-run`, `systemctl` or `claude`: every external read goes through
   the recording runner.
6. **The pinned tests are listed; edit only those.** "Tests that pin what this
   spec changes" names, story by story, every test that pins a value a story
   changes. Change only those, and only the assertions named. If a test
   outside the list fails because of your change, stop and ask.
7. **With one repository, nothing changes but the bounds read.** With no
   repository but `ergane`, every 282, 285, 286 and 287 module passes except
   the assertions listed, and an `ergane` turn's holds, argv, settings and
   `turn.md` are as 286 left them.
8. **Standard library only, and no script imports another.** `act.py`,
   `turns.py` and `rows.py` import only the standard library and never import
   each other, so `claim_repo` has two copies, one in each of `act.py` and
   `turns.py`, held to the same answers by US2's parity test. `act.py` loads
   `operator/wake.py` lazily only for `normalize_remote`, as `check_target`
   already does, and
   `tests/test_282_us1_a_turn_acts_through_one_script.py:585` — `test_module_imports_only_standard_library_and_loads_wake_only_lazily`
   keeps that.
9. **No test spells a third-party tool's message** (constitution Principle
   II, D-098). The `git` and `gh` answers in a test are the test's own
   fixtures, and a test asserts `act.py`'s and `rows.py`'s own refusals and
   exit statuses, never what `git`, `gh` or systemd would print.
10. **The bounds read comes last.** In every verb it follows every check spec
    282 and 286 make, so each refusal test that asserts
    `rig.runner.calls == []` holds, and
    `test_unknown_target_is_resolved_from_the_epics_own_repository` keeps its
    call positions.
11. **A factory target's checkout is not a trust boundary.** plate-solver's
    nodes work in linked worktrees of `~/code/plate-solver`, sharing its refs
    and configuration (Measured facts). Read landed bounds from GitHub at the
    landing branch, never with `git show origin/<branch>:…` and never from the
    working copy, and name `repos/<owner>/<repo>` from `origin`, the remote
    the wake attributes events by, because that checkout has a second remote.
12. **A Bash allow rule is not a boundary around the program.** Bind a turn
    by its unit. `CGROUP` is opened only when `ERGANE_TURN_DIR` is set, and
    the 282 and 286 modules that set it run outside any turn unit, so the real
    cgroup names none and 286's rule holds for them; US2's own module always
    points `CGROUP` at a fixture.
13. **The turn template is a security boundary.** No allow or deny rule of
    `operator/turn-settings.json` changes. `turn.md` changes only by US3's two
    sentences, and spec 287's checks of it hold: exactly 12 full commands,
    each matching one allow rule and no deny rule, no `act.py` or `rows.py`
    verb named outside a full command, and at most 6000 characters rendered
    with a 128-character tree path.
14. **Say limit, not cap, in what you add.** `CONTEXT.md` reserves "cap",
    "budget" and "quota". The landed `CAP_HOUR`, `CAP_DAY` and the hold texts
    keep their words; a new identifier or string says limit.
15. **Fixtures.** Ids are host-wide, so every row in a fixture with two
    repositories has its own id. `plate-solver` is a name in fixtures only:
    record it with 286's `rows.py repo`, its checkout a folder under
    `tmp_path` below `HOME`, never a real path.
16. **Another repository's queued row before US3.** 286's `queue` refuses one
    until US3, so US1 and US2 insert it with SQL, with a `repo_scope` row for
    its grant.
17. **Measure, don't pad.** Paste at most 20 lines of any run into your
    evidence, with the failing control, the passing development command and
    `git diff --stat`. 287 US1's 376-line evidence file was most of its 53 KB
    diff. If your diff passes 65,536 bytes, stop and ask.
18. **Every Then clause is a test, and the judge sees only the diff** (D-037).
    No scenario asks for a command on a real host; each is asserted in the
    story's own module, so the gate proves it.
19. **Edit nothing while a gate runs.** The parallel gate snapshots each
    worker's checkout as it starts. Finish every edit, evidence included,
    before you run anything long.
20. **A hold reason is cut at 80 characters.** `TurnWake.hold` keeps the first
    80; with a 64-character slug, `held: an ordinary turn is running (<slug>)`
    is cut. Assert full reasons only with short fixture slugs.
21. **Paste Ergane's bounds byte for byte (US3).** Before editing anything,
    copy `operator/bounds.yaml` from your base into US3's module as
    `LANDED_ERGANE_V1`, byte for byte, and apply the plan's two-line edit to
    that constant in the test, never to the file. A separate test reads the
    worktree's own `operator/bounds.yaml` and asserts only that it is
    accepted, because Bryan's pull requests may change it before you run; set
    `HOME` under `tmp_path`, since 286's placeholders may be in it by then.
22. **No schema change.** No story adds a table, a column, an index or a
    version to `operator.db`, and US1-S6 and US3-S8 assert that. If your design
    seems to need one, stop and ask: "Upgrade and migration" rests on there
    being none.

## Questions for Bryan

None blocks a story; each changes a default or an Operator step.

1. **Does Ergane's `escalation_buttons` count as both press entries?**
   Recommendation: no. Name the two entries in your own pull request to
   Ergane's bounds before the deploy (release step 1). A prose name made
   machine-binding would leave no way to write a RETRY-only repository with
   the same word.
2. **A host-wide limit on ordinary turns, beside the usage ceiling?**
   Recommendation: none now. The usage ceiling is the shared bound, and with
   two repositories the worst case is two turns at once and 12 an hour.
   Revisit when a third repository is installed.
3. **Per-repository lane switches?** Recommendation: no. A repository's
   bounds now decide what its turns may do, and one whose bounds grant
   nothing only observes and asks, within its own limits.
4. **plate-solver's first bounds: RETRY only?** Recommendation: yes,
   `escalation_retry` alone, matching the seat's standing approval. KILL and
   answers stay yours until you add them.
5. **Does the bounds format stay version 1?** Recommendation: yes. The four
   entries are additive: a version-1 file without them grants less, never
   more, and an older `act.py` ignores them, so Ergane's file needs only the
   two lines and no version edit, and a rollback reads it as before. A
   version 2 would make every existing file refuse every action until it was
   rewritten.
6. **Ergane's two lines: before the deploy, or accept a gap?**
   Recommendation: land your pull request with the two lines before the
   deploy that carries US3 (release step 1). Deployed without them, Ergane's
   turns answer but press nothing, and an escalation they would have pressed
   waits for you or expires.

## Refinement Record

```yaml
version: 1
reviewed_revision: 01602660d565e16b28e4065e6eca23caf156c8bd
stories:
  US1:
    tests:
    - path: tests/test_289_us1_each_repository_has_its_own_ordinary_turn.py
      status: new
      disposition: add
      assertion: Through 282 US3's rig with plate-solver active, an ordinary ergane turn running lets a plate-solver needs_judgment candidate start and holds a second ergane candidate with held an ordinary turn is running, and a running plate-solver turn holds a second plate-solver candidate with the same text followed by (plate-solver) and lets an ergane one start; six ergane turns in 3590 s or sixty in 86390 s hold an ergane candidate at cap 6/h or cap 60/24h and let a plate-solver one start, and the same plate-solver counts hold plate-solver with (plate-solver); never-started turns count for no repository and a turn whose claim names no event or queued row counts as ergane's; usage at 50% or unreadable holds both repositories' candidates, plate-solver's reason ending (plate-solver), with one usage read; a due plate-solver queued row, inserted with SQL with a repo_scope row for its grant, starts beside a running ergane turn while a due ergane row is held, and its turn counts for plate-solver; with both repositories at their limits deadline events of both start deadline turns with no usage read and count toward no ordinary limit; ORDINARY_SLOTS is 1, CAP_HOUR 6, CAP_DAY 60 and USAGE_CEILING 50, and CAP_HOUR patched to 2 holds at cap 2/h; turns SCHEMA_VERSION is still 1 and a database act_on acted on holds exactly spec 282's turns tables and turns columns; claim_repo gives ergane, ergane, plate-solver and plate-solver for turns of an ergane event, an unknown event, a plate-solver event and a plate-solver queued row, matching each started turn's ERGANE_OPERATOR_REPO; the README's Turns section holds the plan's sentence and not spec 282's.
      decision: spec.md FR-001 to FR-005; docs/decisions.md D-101
    - path: tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py
      status: existing
      disposition: preserve
      assertion: Every hold, cap, usage, reap and argv assertion passes unedited; its history rows claim history-<n>, which claim_repo counts as ergane's, so held an ordinary turn is running, held cap 6/h, held cap 60/24h and the usage holds read as before.
      decision: spec.md FR-004
    - path: tests/test_282_us4_a_queued_action_runs_once.py
      status: existing
      disposition: preserve
      assertion: The queue lane still uses the ordinary lane's slot, counts and usage ceiling for ergane's rows, and judgment still runs before queued actions.
      decision: spec.md FR-001
    - path: tests/test_287_us1_the_wake_reaps_a_collected_turn.py
      status: existing
      disposition: preserve
      assertion: The reap of a collected turn is unchanged, and the README still names TimeoutStartSec=90 and says a oneshot service ignores RuntimeMaxSec.
      decision: spec.md FR-005
    - path: tests/test_282_us2_a_turns_tools_are_closed.py
      status: existing
      disposition: preserve
      assertion: The README's Turns phrases it pins hold beside the replaced limits sentence.
      decision: spec.md FR-005
    preserved_behavior:
    - With no repository but ergane, every hold reason, its order and the usage read are spec 282's.
    - The deadline lane, its pass, the lane switches, MAX_TURNS_PER_CLAIM and every turn's time limit and lease are 286's.
    - 286's start_turn and reap derive each turn's repository exactly as before.
    - No table, column, index or schema version is added to operator.db; a 286 turns.py reads every row this story's code writes.
    - Once 286 has landed, tests/test_286_us4_the_wake_records_each_repository.py passes unedited, and every assertion of tests/test_286_us5_turns_run_in_their_repository.py but the two plan.md names for US1 passes unedited; those two become replace entries at the re-anchor (trap 1).
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_289_us1_each_repository_has_its_own_ordinary_turn.py tests/test_286_us5_turns_run_in_their_repository.py tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py tests/test_282_us4_a_queued_action_runs_once.py tests/test_287_us1_the_wake_reaps_a_collected_turn.py tests/test_282_us2_a_turns_tools_are_closed.py tests/test_286_us4_the_wake_records_each_repository.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator, on Bryan''s word. One worker deploy at or after US3''s merge serves all three stories (plan: Operator steps after landing, release step 2). Lanes stay as Bryan has them. Nothing migrates.'
      - 'release owner: Operator, on Bryan''s word, only to go back. No schema changed, so going back is a worker deploy of the earlier build with no sqlite3 step; with the queue lane on, take it off first until another repository''s queued rows have expired (plan: Upgrade and migration, Downgrade).'
    writes:
    - operator/turns.py
    - operator/README.md
    - tests/test_289_us1_each_repository_has_its_own_ordinary_turn.py
    - tests/test_286_us5_turns_run_in_their_repository.py
    - specs/289-each-repository-acts-under-its-own-bounds-and-limits/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: operator/README.md
      other_spec: 289-each-repository-acts-under-its-own-bounds-and-limits
      other_story: US3
      disposition: merge_order
      reason: US3 adds its four bounds sentences to the README's Turns section after US1's limits sentence is merged.
    - path: tests/test_286_us5_turns_run_in_their_repository.py
      other_spec: 289-each-repository-acts-under-its-own-bounds-and-limits
      other_story: US3
      disposition: merge_order
      reason: US3 replaces the module's act.py assertions after US1's limits assertions are merged.
    open_questions: []
  US2:
    tests:
    - path: tests/test_289_us2_a_turn_cannot_choose_its_repository.py
      status: new
      disposition: add
      assertion: With ERGANE_TURN_DIR <ops>/turns/7, act.CGROUP pointed at a file naming ergane-operator-turn-7-0123abcd.service and turn 7 running with that unit for a plate-solver event, status, pending and show read as 286 left them with ERGANE_OPERATOR_REPO=plate-solver, and every verb exits 1 with act refused turn 7 is for plate-solver, no runner call and an unchanged database, store and away-log when it is unset or ergane; ERGANE_TURN_DIR naming turns/8, no turns row for that id and unit, a done row, and an unreadable cgroup file each refuse every verb with its cause and nothing run; inside the unit press, answer, run-row and defer refuse a --by other than daemon turn 7; a claim of an ergane event, an unknown event or a queued row with no repo_scope grant row defers a question as ergane; a cgroup file naming a tmux scope or an ergane-worker service keeps 286's rule with ERGANE_TURN_DIR set, and with it unset the cgroup file is never opened; TURN_UNIT matches only a whole component of the exact unit form; act.py's claim_repo and turns.py's agree on events of ergane, unknown and plate-solver, queued rows with and without a repo_scope grant row, and a claim naming neither.
      decision: spec.md FR-006 to FR-008; docs/decisions.md D-101; Claude Code's permissions page, read 2026-12-12 (plan.md, Measured facts)
    - path: tests/test_282_us1_a_turn_acts_through_one_script.py
      status: existing
      disposition: preserve
      assertion: Every test that sets ERGANE_TURN_DIR runs outside a turn unit, so the repository is ergane by 286's rule and every exit status, call list and state comparison holds unedited.
      decision: spec.md FR-008
    preserved_behavior:
    - Outside a turn unit act.py takes its repository from ERGANE_OPERATOR_REPO, or ergane, as 286 left it, and never opens the cgroup file when ERGANE_TURN_DIR is unset.
    - act.py imports only the standard library and loads wake.py only lazily.
    - The path-flag refusals and the empty ERGANE_TURN_DIR refusal come first, as spec 282 left them.
    - Once 286 has landed, tests/test_286_us5_turns_run_in_their_repository.py, which runs act.py outside any turn unit, passes unedited.
    - US1's tests/test_289_us1_each_repository_has_its_own_ordinary_turn.py passes unedited, and the parity test compares its claim_repo with act.py's copy.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_289_us2_a_turn_cannot_choose_its_repository.py tests/test_282_us1_a_turn_acts_through_one_script.py tests/test_286_us5_turns_run_in_their_repository.py tests/test_289_us1_each_repository_has_its_own_ordinary_turn.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator, on Bryan''s word. After the one deploy, run the real-unit check (plan: Operator steps after landing, release step 3): act.py pending from the deployed tree inside a transient unit named ergane-operator-turn-999999-00000000, against a scratch ops folder whose operator.db holds an empty turns table, exits 1 with act refused turn 999999 has no row for its unit; outside a unit the same command does not refuse for the turn.'
    writes:
    - operator/act.py
    - tests/test_289_us2_a_turn_cannot_choose_its_repository.py
    - specs/289-each-repository-acts-under-its-own-bounds-and-limits/artifacts/us2-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: operator/act.py
      other_spec: 289-each-repository-acts-under-its-own-bounds-and-limits
      other_story: US3
      disposition: merge_order
      reason: US3 adds the bounds checks to act.py's verbs after US2's acting_repo is merged.
    open_questions: []
  US3:
    tests:
    - path: tests/test_289_us3_a_turn_acts_only_as_its_bounds_allow.py
      status: new
      disposition: add
      assertion: For a plate-solver turn bound as US2 binds it, plate-solver active at P on main with origin https://github.com/o/plate-solver.git, and landed bounds granting only escalation_retry, press RETRY reads P's origin then repos/o/plate-solver/contents/operator/bounds.yaml?ref=main then runs ergane build resolve RETRY with (plate-solver) in its log line, press KILL on a KILL-only escalation exits 1 naming escalation_kill_node with no resolve, and answer exits 1 naming answer_spec_interpretation_questions; an ergane turn with Ergane's bounds granting the three press and answer entries reads spec 282's bounds argv once after every 282 check and acts as 282 left it, and bounds with escalation_buttons and no escalation_retry refuse RETRY naming escalation_retry; a plate-solver turn pressing an ergane escalation, answering an ergane question or pressing an unknown-target escalation, and an ergane turn pressing a plate-solver one, exit 1 before any bounds read, and with Ergane's bounds granting all four entries and plate-solver's none no plate-solver action runs and no plate-solver call is Ergane's bounds read; an unreadable origin, a non-GitHub origin, a failed gh read as for a missing file, non-base64 or non-UTF-8 content, ${NOSUCH}, and no active row each exit 1 with act refused and the cause, no action and no second read, and no call is a git show, a file read in P or Ergane's bounds read; a text with no version line at column 0, two, or a version other than 1 refuses every action for ergane and plate-solver alike; LANDED_ERGANE_V1, Ergane's bounds pasted byte for byte from the base, is accepted and of the four entries grants only answer_spec_interpretation_questions, so RETRY is refused naming escalation_retry and an answer runs, and with the plan's two-line edit applied in the test it grants the three press and answer entries and the press runs, while the worktree's own operator/bounds.yaml is accepted with HOME under tmp_path; granted takes only a two-space - action name line with nothing after it inside allowed_unattended, blank and comment lines not ending the block and other column-0 lines ending it, and grants nothing for candidates, always_ask, deeper indentation, quotes, trailing comments or misspellings; a plate-solver queued row runs with run_granted_queued_row and @landing_tip from repos/o/plate-solver/branches/main, is refused without it with claim, row and marker unchanged, and ergane and plate-solver turns refuse each other's rows before any read; defer refuses an unresolved RETRY or KILL-only escalation with press it after one read when the bounds grant that press, and defers when they lack it or the read fails, and defers a question, a resolved escalation and one offering neither with no read; rows.py queue writes a plate-solver grant's epic-condition row and refuses its landing_tip_moved row with exit 1 and no write, ergane's queuing either, and ROWS_SCHEMA_VERSION is still 3 with ROWS_SCHEMA unchanged; turn.md holds the plan's two sentences and not 286's observe-and-ask sentence, a started turn's rendered turn.md keeps 287's 12 commands each matching one allow and no deny rule, no bare verb, and at most 6000 characters with a 128-character tree path; the README's Turns section holds the plan's four sentences.
      decision: spec.md FR-009 to FR-016; docs/decisions.md D-101
    - path: tests/test_282_us1_a_turn_acts_through_one_script.py
      status: existing
      disposition: replace
      assertion: BOUNDS grants escalation_retry, escalation_kill_node, answer_spec_interpretation_questions and run_granted_queued_row under allowed_unattended; test_press_runs_only_the_deployed_resolve_and_logs_it asserts exactly spec 282's bounds read then the resolve; test_choice_bound's passing case asserts the resolve is the last call with the choice, after one bounds read, its refusals still calling no runner; test_answer_is_one_stripped_argument_and_logs_first_200_characters asserts exactly the bounds read then the answer; test_defer_cannot_abandon_an_escalation_the_bounds_answer asserts one bounds read for an unresolved RETRY or KILL-offering escalation, refused with press it, and none for KILL_EPIC-only or resolved ones; test_away_log_failure_is_distinct_from_action_failure counts two runner calls; every other test, the run-row order and refusals included, is unchanged.
      decision: spec.md FR-009, FR-010 and FR-014; docs/decisions.md D-101, which supersedes 286's decision 9
    - path: tests/test_282_us2_a_turns_tools_are_closed.py
      status: existing
      disposition: preserve
      assertion: The template's allow and deny lists, its placeholders and the prompt's seven points and 287's phrases are unchanged, and the README phrases it pins hold.
      decision: spec.md FR-016
    - path: tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py
      status: existing
      disposition: preserve
      assertion: With US3's two sentences, turn.md still has exactly 12 full commands, each matching one allow rule and no deny rule, no act.py or rows.py verb outside a full command, and at most 6000 characters with a 128-character tree path.
      decision: spec.md FR-016
    - path: tests/test_282_us4_a_queued_action_runs_once.py
      status: existing
      disposition: preserve
      assertion: A queued row's prompt still carries the whole run-row command, and the queue lane's turns are unchanged.
      decision: spec.md FR-013
    preserved_behavior:
    - Spec 282's coded rules stay the ceiling, and every check spec 282 and 286 make comes before the bounds read.
    - Ergane's version-1 operator/bounds.yaml is accepted unchanged; the bounds format stays version 1, and no story writes any bounds file.
    - No table, column, index or schema version is added to operator.db.
    - Ergane's bounds read keeps spec 282's argv in the Ergane checkout, and run-row keeps its order, marker and finish.
    - No allow or deny rule of operator/turn-settings.json changes.
    - rows.py's queue keeps 286's rules for ergane's grants and for a named repository.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_289_us3_a_turn_acts_only_as_its_bounds_allow.py tests/test_282_us1_a_turn_acts_through_one_script.py tests/test_286_us1_every_row_belongs_to_one_repository.py tests/test_286_us5_turns_run_in_their_repository.py tests/test_282_us2_a_turns_tools_are_closed.py tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py tests/test_282_us4_a_queued_action_runs_once.py tests/test_289_us2_a_turn_cannot_choose_its_repository.py tests/test_289_us1_each_repository_has_its_own_ordinary_turn.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator, on Bryan''s word. Before the deploy that carries US3, Bryan''s own pull request inserts the two lines   - action: escalation_retry and   - action: escalation_kill_node directly after the escalation_buttons entry of Ergane''s operator/bounds.yaml, adding run_granted_queued_row only if he wants the queue lane, and leaves it version 1 (plan: US3 design, Ergane''s own file; release step 1). After the deploy and once lanes are on, read the first real turn of each repository and check that each press, answer and queued row it attempted ran or was refused as its own repository''s bounds say.'
    writes:
    - operator/act.py
    - operator/rows.py
    - operator/turn.md
    - operator/README.md
    - tests/test_289_us3_a_turn_acts_only_as_its_bounds_allow.py
    - tests/test_282_us1_a_turn_acts_through_one_script.py
    - tests/test_286_us1_every_row_belongs_to_one_repository.py
    - tests/test_286_us5_turns_run_in_their_repository.py
    - specs/289-each-repository-acts-under-its-own-bounds-and-limits/artifacts/us3-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
