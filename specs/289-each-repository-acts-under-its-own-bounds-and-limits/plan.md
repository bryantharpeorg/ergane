# Plan: Each repository acts under its own bounds and limits

## Reviewed source

Rebased on 2026-12-12 onto `bd774bc4` (#1012), where spec 286 merged at
`state: ready` and is being built. Between `11ac0c34` (#1010, spec 287 marked
landed) and `bd774bc4`, only spec 286's trio, `operator/bounds.yaml` (#1011
added `run_granted_queued_row`, #1007 added `mark_spec_landed`) and
`EXPECTED_CORPUS_SIZE` changed, so every `operator/*.py` and `tests/` anchor
below is the code spec 287 left. Code that only 286's build creates is cited
as a 286 plan reference, never as a tree line, and each reference below was
checked against 286's final text on this tree, its fix pass and review 10's
minors included. Recheck every anchor by symbol at your assignment base; the
line numbers are hints (trap 1).

**Today's code this spec changes**

`operator/turns.py`
- `CAP_HOUR` and `CAP_DAY` (`operator/turns.py:31`), 6 and 60; `USAGE_CEILING` (`operator/turns.py:32`), 50; `MAX_TURNS_PER_CLAIM` (`operator/turns.py:33`), 2; `LANES` (`operator/turns.py:35`); `SCHEMA_VERSION` (`operator/turns.py:39`), 1
- `operator/turns.py:97` — `has_table`, and `operator/turns.py:141` — `due_rows`
- `operator/turns.py:179` — `TurnWake`; `operator/turns.py:196` — `TurnWake.hold`, which cuts a reason to 80 characters; `operator/turns.py:286` — `TurnWake.candidates`; `operator/turns.py:395` — `TurnWake.usage`, which reuses a reading for 600 seconds
- `operator/turns.py:414` — `TurnWake.ordinary_hold`, which holds with `held: an ordinary turn is running` while any ordinary turn is starting or running, then with `held: cap 6/h` or `held: cap 60/24h` over every ordinary turn on the host that did not note `never started`, and only then reads the usage, `held: usage <n>%` or `held: usage unreadable`
- `operator/turns.py:430` — `TurnWake.start_turn`, whose unit is `ergane-operator-turn-<turn_id>-<first 8 characters of a uuid4>`
- `operator/turns.py:497` — `act_on`: the deadline pass, the ordinary pass behind `ordinary_hold`, then the queue pass behind `ordinary_hold`

`operator/act.py`
- `OPS` (`operator/act.py:26`), `DEFAULT_DB` (`operator/act.py:27`), `STORE` (`operator/act.py:29`), `TEMPORAL` (`operator/act.py:31`), `CHECKOUT` (`operator/act.py:32`) and `QUEUE_BOUND` (`operator/act.py:37`)
- `operator/act.py:44` — `run`, every command with `cwd=CHECKOUT`; `operator/act.py:69` — `parser`; `operator/act.py:92` — `read_db`
- `operator/act.py:109` — `unresolved`, `operator/act.py:118` — `event_target` and `operator/act.py:127` — `read_command`
- `operator/act.py:159` — `check_target`, which accepts an `ergane` target, refuses any other but `unknown` with `the epic is not Ergane's`, and recovers `unknown` by comparing the epic's `target_repo` origin with the checkout's, loading `operator/wake.py` lazily for `normalize_remote`
- `operator/act.py:218` — `floor_action`: press keeps RETRY while it is offered and KILL only when it is not; answer needs a `question_new` event targeting `ergane`; neither reads a bounds file
- `operator/act.py:269` — `defer`, which refuses an unresolved escalation offering RETRY or KILL with `the bounds answer this escalation: press it`
- `operator/act.py:326` — `run_row`, which reads `repos/{owner}/{repo}/contents/operator/bounds.yaml?ref=ergane-buildout` through `gh api` in the checkout, finds `- action: run_granted_queued_row` under `allowed_unattended:` by a line scan in which any line at column 0 ends the block, and reads `@landing_tip` from `repos/{owner}/{repo}/branches/ergane-buildout`
- `operator/act.py:412` — `main`, which refuses path flags inside a turn, requires `ERGANE_TURN_DIR` to be non-empty when set, refuses a `run-row` `--by` other than `daemon turn <the turn folder's name>`, and maps `Refused` to exit 1

`operator/rows.py`
- `ROWS_SCHEMA_VERSION` (`operator/rows.py:35`) and `ROWS_SCHEMA` (`operator/rows.py:36`); `operator/rows.py:135` — `open_rows`; `operator/rows.py:270` — `parser`; `operator/rows.py:528` — `write_row`

`operator/wake.py`
- `operator/wake.py:243` — `CliSources.remote_url`, which reads `git -C <path> remote get-url origin`; `operator/wake.py:306` — `normalize_remote`; `operator/wake.py:488` — `resolve_targets`, which calls an epic `ergane` when its `target_repo`'s origin equals the operator checkout's, `other` for any other readable origin and `unknown` otherwise

`operator/turn.md` is spec 287's template, 3,470 characters with 12 `{tree}`s.
`operator/README.md`'s `## Turns` (`operator/README.md:77`) holds spec 282's
sentence `` The `run_granted_queued_row` bound must land in `bounds.yaml` before
the `queue` lane can run anything. `` (lines 88 and 89) and ends its lane
paragraph with spec 282's sentences `Deadline turns have a 10-minute hard
limit and bypass usage and concurrency caps. Ordinary turns run one at a time,
for at most 30 minutes, capped at 6 an hour and 60 a day; they wait when
weekly usage is 50% or higher, or unreadable.` (lines 96 to 99). No test pins
the ordinary-turn sentence;
`tests/test_282_us2_a_turns_tools_are_closed.py:296` — `test_readme_names_the_files_and_reserves_lane_installation_for_the_operator`
pins eight other phrases of the section, which no story changes.

`operator/bounds.yaml` (4,517 bytes, version 1) grants `observe`,
`escalation_buttons`, `answer_spec_interpretation_questions`,
`run_granted_queued_row`, `keep_records` and `mark_spec_landed` under
`allowed_unattended`, and lists `Anything on plate-solver's floor; never write
its packet` under `always_ask`. It holds no `$`. No story writes it.

**Spec 286's code this spec changes** (286 plan references; recheck each by
name in 286's landed code before the flip, trap 1)
- **286 US1** (286 plan, US1 design): `operator_repos` (`slug`, `checkout`, `landing_branch`, `state`, `added_at`, `added_by`, `closed_at`), its partial unique index on an active checkout, and `repo_scope`, appended to `ROWS_SCHEMA` at version 3. `rows.py repo --id SLUG --checkout PATH --landing-branch BRANCH`, whose path rule is: absolute, fullmatching `(/[A-Za-z0-9._-]+)+` with no `.` or `..` part, neither `/` nor `HOME` nor a folder above it, every path refused while `HOME` is unset or empty (exit 2); an unchanged row writes nothing and appends no line; its away-log summary is `<checkout> lands on <branch>`. `resolve_repo`'s inside-a-turn rule, with `repo` and `close-repo` refused in a turn (exit 2). Under "Queued rows", two refusals under decision 9: `queued actions run only for ergane; <repo>'s turns observe and ask` for a grant that is not `ergane`'s, "and so is a named repository other than `ergane`"; and, in "Which repository a write is for" and T004, the check of "a queued row's against its `--grant`".
- **286 US4** (286 plan, US4 design, "Targets"): `resolve_targets(sources, base, current, repos=())`, matching an epic's origin in order against the operator checkout's (`ergane`), exactly one active repository's checkout's (that slug), two shared (`unknown`), any other readable one (`other`) and an unreadable one (`unknown`); "With no repository rows this is today's function exactly." ("The due rule"): `row_repo(conn, kind, row_id)` in `operator/turns.py`, a grant's or work row's repository from `repo_scope`, `ergane` when there is none, and a queued row's its grant's.
- **286 US5** (286 plan, US5 design): "Which repository a turn is for", where an `unknown` event's turn is an `ergane` turn in every respect; "Starting the turn", where another repository's unit runs with `--working-directory <its checkout>` and `--setenv ERGANE_OPERATOR_REPO=<slug>` after `ERGANE_TURN_DIR`; "Reaping", which reads a turn's repository from its `claim_id` as `start_turn` does; `turn.md`'s two sentences, quoted under US3 design; and, under "`act.py`": `REPO = os.environ.get("ERGANE_OPERATOR_REPO") or "ergane"`; for `ergane`, `run_row`'s refusal `queued row <id> belongs to <repo>` and its own copy of the brief's `filled_bounds`, with `press` and `answer` reading no bounds file; for another repository, its active row read from `--db`, `press`, `answer` and `run-row` refused with `turns for <slug> observe and ask` before any store read, and `defer` skipping 282's `press it` refusal while refusing an escalation whose `escalation_pending` event names another target, an escalation with no such event, and an id the store holds as neither, a question being deferred with no target check; away-log lines carrying ` (<slug>)`; every `act.py` read staying in the Ergane checkout.
- **286 US6** (286 plan, US6 design, "The docs"): in `## Turns`, directly after `Deadline turns have a 10-minute hard limit and bypass usage and concurrency caps.`, the sentence `An escalation or near-expiry question of another repository Ergane builds starts a deadline turn on the same terms while the deadline lane is on, but that turn presses, answers and runs nothing: it records an ask and defers its event.`, which US3 replaces.
- **286 US9**: the diff check refuses any node diff that touches `operator/bounds.yaml`, which is why no story here writes one.
- **286's plate-solver move**: its steps 4 to 8 wait until this spec lands.

**Tests that pin what this spec changes.** Found with `git grep` of the hold
texts, the bounds read, the origin reads and the `act.py` refusals in `tests/`,
and from 286's Refinement Record for the modules 286 adds. Trap 6 holds each
story to it. 286's modules do not exist on this tree, and neither do this
spec's own new modules when the record is checked, so the validator cannot
take them as `existing` record entries. Their dispositions are written here,
in each story's `preserved_behavior` and in its `writes`; at the re-anchor on
286's landed code, each 286 assertion named below becomes a `replace` entry
under its real test name (trap 1).
- **US1**: no landed test. The 282 hold tests hold only `ergane` candidates against `ergane` turns, so each passes unedited: `tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py:290` — `test_caps_hold_ordinary_but_never_deadlines_and_later_release`, `tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py:262` — `test_deadlines_bypass_a_running_ordinary_turn_and_judgment_waits_then_runs` and `tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py:308` — `test_usage_ceiling_and_unreadable_readings_are_cached_then_refreshed`, and 282 US4's queue-lane tests: the history rows `Rig.history` writes claim `history-<n>`, which names no event, and `claim_repo` counts such a turn as `ergane`'s. **From 286**, in `tests/test_286_us5_turns_run_in_their_repository.py`: the assertion that, with an ordinary `ergane` turn running or six ordinary turns started in the last hour, a `plate-solver` `node_failed` event is held with `held: an ordinary turn is running` or `held: cap 6/h`. It becomes: held, with ` (plate-solver)` after the reason, only when the running turn or the six turns are `plate-solver`'s; with `ergane`'s, the event starts its turn.
- **US2**: in `tests/test_282_us1_a_turn_acts_through_one_script.py`, the five tests that run a verb with `ERGANE_TURN_DIR` set and expect it to reach the verb, which fail-closed refuses outside a turn unit: `tests/test_282_us1_a_turn_acts_through_one_script.py:455` — `test_run_row_inside_turn_uses_its_own_claim_and_default_paths`, `tests/test_282_us1_a_turn_acts_through_one_script.py:467` — `test_defer_is_only_inside_a_turn_and_records_handled_id_and_reason`, `tests/test_282_us1_a_turn_acts_through_one_script.py:485` — `test_defer_cannot_abandon_an_escalation_the_bounds_answer`, `tests/test_282_us1_a_turn_acts_through_one_script.py:503` — `test_defer_requires_a_bounded_reason` and `tests/test_282_us1_a_turn_acts_through_one_script.py:511` — `test_untrusted_log_fields_cannot_forge_lines_and_are_cut_to_400` (its `defer` case). Each runs inside a fixture turn unit (US2 design, "The landed tests"), with `--by "daemon turn 9"`, and keeps its expectations; the `defer` case of the last puts its forged text, under 400 characters, in `--reason`, since inside a unit `--by` must name the turn. `test_every_verb_refuses_all_path_spellings_inside_turn` and `test_an_empty_turn_variable_cannot_bypass_the_path_guard` pass unedited: their refusals come before the cgroup is read. **From 286**, in `tests/test_286_us5_turns_run_in_their_repository.py`: every assertion that runs `act.py` with `ERGANE_TURN_DIR` set, its `defer` assertions for `plate-solver` included, runs inside a fixture turn unit whose row claims an event of the repository the assertion names, with `--by` naming that turn; each expectation is otherwise kept.
- **US3**: in `tests/test_282_us1_a_turn_acts_through_one_script.py`, the module constant `BOUNDS` (`tests/test_282_us1_a_turn_acts_through_one_script.py:27`), which gains `escalation_buttons` and `answer_spec_interpretation_questions`, and `tests/test_282_us1_a_turn_acts_through_one_script.py:123` — `test_press_runs_only_the_deployed_resolve_and_logs_it`, `tests/test_282_us1_a_turn_acts_through_one_script.py:151` — `test_choice_bound` (its passing case only), `tests/test_282_us1_a_turn_acts_through_one_script.py:220` — `test_answer_is_one_stripped_argument_and_logs_first_200_characters`, `test_defer_cannot_abandon_an_escalation_the_bounds_answer` and `tests/test_282_us1_a_turn_acts_through_one_script.py:540` — `test_away_log_failure_is_distinct_from_action_failure`, each of which counts or lists runner calls that now hold one bounds read. Every other test in the module passes unedited: each refusal comes before the bounds read (trap 10); `test_unknown_target_is_resolved_from_the_epics_own_repository`, as US5 leaves it, asserts its first and last calls only; the run-row tests classify calls by kind. **From 286**, in `tests/test_286_us5_turns_run_in_their_repository.py`: the assertion that `press` and `answer` with `ERGANE_OPERATOR_REPO=plate-solver` exit 1 with `turns for plate-solver observe and ask` before any store read or runner call becomes: with no GitHub repository recorded for `plate-solver`, they exit 1 and run no action; the assertion that `defer` records a deferral for a `plate-solver` escalation offering RETRY is kept, because with nothing recorded plate-solver's bounds cannot be read; and the assertion that `press` and `answer` read no bounds file becomes: they read the acting repository's bounds once, last before the action, with `ergane`'s GitHub repository recorded by the test. In `tests/test_286_us6_ergane_operator_installs_a_repository.py`, the assertion of the plan's deadline-lane sentence word for word directly after the sentence on deadline turns' hard limit. At the re-anchor it becomes this record entry: path `tests/test_286_us6_ergane_operator_installs_a_repository.py`, status `existing`, disposition `replace`, assertion "operator/README.md's Turns section holds, directly after the sentence on deadline turns' hard limit, An escalation or near-expiry question of another repository Ergane builds starts a deadline turn on the same terms while the deadline lane is on, and that turn presses or answers only as its own repository's landed bounds allow, recording an ask and deferring its event otherwise., and no longer holds 286's sentence ending but that turn presses, answers and runs nothing: it records an ask and defers its event.; every other assertion of the module is unchanged", decision "spec.md FR-016; docs/decisions.md D-101".
- **US4**: no landed test: `tests/test_282_us1_a_turn_acts_through_one_script.py:333` — `test_run_row_refusals_leave_claim_and_row_untouched` asserts refusal texts `landed_bounds` keeps (`bounds`, `read failed`), and the rig records `ergane`'s GitHub repository from US5 on. **From 286**, in `tests/test_286_us5_turns_run_in_their_repository.py`: the assertion that `run-row` with `ERGANE_OPERATOR_REPO=plate-solver` exits 1 with `turns for plate-solver observe and ask` becomes: a `plate-solver` row in a `plate-solver` turn, with no GitHub repository recorded, exits 1 naming the missing record before any `gh` read; and the `ergane` `run-row` placeholder assertions (`landed bounds unavailable:` and the runs with `ERGANE_OPS_DIR` set, unset or empty) record `ergane`'s GitHub repository first and keep every expectation. In `tests/test_286_us1_every_row_belongs_to_one_repository.py`: the assertion that `queue` refuses a `plate-solver` grant and a named repository other than `ergane` becomes: `queue` writes a `plate-solver` grant's row with an `epic` condition, refuses its `landing_tip_moved` row, and refuses a named repository other than the grant's.
- **US5**: in `tests/test_282_us1_a_turn_acts_through_one_script.py`, the `rig` fixture (`tests/test_282_us1_a_turn_acts_through_one_script.py:95` — `rig`), which records `ergane`'s identity, and `tests/test_282_us1_a_turn_acts_through_one_script.py:182` — `test_unknown_target_is_resolved_from_the_epics_own_repository`, whose origin reads are gone (US5 design, "The landed tests"). `tests/test_280_us1_a_wake_records_the_floor.py` and `tests/test_280_us2_a_change_becomes_an_event.py` pass unedited: their databases have no `operator_repos` table, so the wake keeps spec 280's rule. **From 286**, in `tests/test_286_us4_the_wake_records_each_repository.py`: the assertions that an epic whose `target_repo`'s origin is plate-solver's is `plate-solver`'s, that an epic of the operator checkout's origin is `ergane`'s, that an origin two active repositories' checkouts share is `unknown`, and that an unreadable origin is `unknown`. They become: an epic at P is `plate-solver`'s whatever its origin, an epic at `ergane`'s recorded target is `ergane`'s and one elsewhere with the operator checkout's origin records no event, its changes counted in `skipped_other`, an epic at a path two active repositories record is `unknown`, and an epic with no `target_repo` is `unknown`; with no `operator_repos` table every target is spec 280's, as 286 asserts.

## Measured facts

Measured on tharpebox on 2026-12-12, read-only:

- **The live floor.** `sqlite3 -readonly ~/ergane-ops/operator/operator.db`:
  rows schema 2; one turn, ordinary, outcome `done`, started
  2026-12-11T16:54:29Z; 708 wakes; events from 2026-12-11T15:18:03Z to
  2026-12-12T13:50:13Z: 23 `milestone`, one `needs_judgment`, no `deadline`.
  `systemctl --user show ergane-operator-wake.service -p Environment` gives
  `ERGANE_OPERATOR_LANES=deadline,judgment`, and its timer runs every two
  minutes. `systemctl --user show-environment` holds no `ERGANE_` variable, so
  a turn's transient unit gets only what `start_turn` passes with `--setenv`.
- **Ergane's epics build a clone, not the operator checkout.** Every epic in
  the latest stored snapshot has `target_repo`
  `/home/tharpeboxadmin/ergane-ops/0.7/operator-acceptance-20261009-01a1229b/recovery-through-pilot-01/approved-cohort-01/target`.
  The registry (`~/.local/state/ergane/repos.json`) holds only `plate-solver`,
  at `/home/tharpeboxadmin/code/plate-solver`, its operator checkout.
  `git -C ~/code/ergane remote get-url origin` is
  `https://github.com/bryantharpeorg/ergane.git`.
- **A dispatched target path is not node-writable.** `factory/workgraph/workflow.py:1213`
  — `EpicWorkflow.epic_status` returns `target_repo` from the workflow's own
  state, set from the dispatch request's graph (`self._target_repo =
  request.graph.target_repo`), which no activity changes.
- **A target's `.git` is node-writable.** `factory/workgraph/adapter.py:667`
  ("Git plumbing: whole parent .git writable") binds the target's whole `.git`
  read-write into each node's sandbox, so a node can set `remote.origin.url`
  or an `insteadOf` in that repository's `.git/config`. Filed as the open
  finding
  `hardening/a-node-can-rewrite-its-targets-origin-and-change-whose-epic-the-operator-thinks-it-is`
  (2026-12-12T13:48:52Z).
- **plate-solver's checkout has two remotes**, measured by this spec's first
  draft: `origin` `https://github.com/bryantharpeorg/plate-solver.git` and
  `slalom` `https://github.com/tharpeslalom/plate-solver`.
- **The cgroup.** `/proc/self/cgroup` on this host is cgroup v2, one line
  `0::/user.slice/user-1000.slice/user@1000.service/app.slice/<unit>`. A
  `systemd-run --user --unit <name>` service runs its processes in
  `<name>.service`, its children inherit it, and a process cannot leave its
  cgroup without writing `cgroup.procs`, `systemctl` or `systemd-run`.
- **Claude Code's permission rules**, read on 2026-12-12 from
  `https://code.claude.com/docs/en/permissions.md`: "Environment variable
  assignments: an allow rule matches past only certain known-safe variables,
  so `Bash(npm test *)` matches `NODE_ENV=test npm test`." The page does not
  list them. It also says that a Bash rule "matches the command text Claude
  writes", and so "isn't a security boundary around the program".
- **Deadlines.** `NEAR_EXPIRY_S` (`operator/wake.py:87`) is 3,600: a question
  becomes a deadline event in its last hour. A repository's
  `escalation_timeout_s` may be 60 to 86,400 seconds
  (`factory/verify/factory_yaml.py:199`).
- **Story sizes**, `git show --format= <sha> | wc -c`: 282 US1 58,472 (act.py
  from nothing); 282 US2 32,625 (closed tools, refusal sweeps); 282 US3 61,295
  (turns.py from nothing); 282 US4 46,321 (run-row and the due rule, in act.py
  and turns.py); 285 US1 45,747 (a rows migration and flags, a 475-line test
  module, an 85-line evidence file); 281 US3 37,066; 287 US1 53,021, of which
  a 376-line evidence file is most; 287 US2 25,185 (one turns.py change, a new
  module on 282 US3's rig, two 282 test edits); 137 US1 17,445.

## What already exists, and what it saves

| Need | Existing piece | Used? | What it saves |
| --- | --- | --- | --- |
| A repository for every row and turn | 286's `operator_repos`, `repo_scope`, `row_repo` and its reap's claim rule | Yes | A second repository key. `claim_repo` is that rule named once in each of the two scripts. |
| The per-repository limits | `TurnWake.ordinary_hold` and its hold texts | Extended with a repository | A second limiter. The texts stay 282's for `ergane`. |
| Reading a landed bounds file | `run_row`'s `gh api …/contents/operator/bounds.yaml` read and its line scan | Generalized into `landed_bounds` and `granted` | A YAML parser, which a standard-library script cannot import. |
| The placeholder rule | 286's `filled_bounds` copy in `act.py` | Yes | A third copy. |
| An operator-recorded checkout | 286's `operator_repos.checkout`, written by `rows.py repo`, which no turn can run | Yes, as plate-solver's recorded path | A second record for the common case, where a repository's epics build its operator checkout. |
| An unforgeable epic identity | `EpicWorkflow.epic_status`'s `target_repo`, set at dispatch | Yes | Any read of a clone's git configuration. |
| Knowing which turn a process is | The unit `start_turn` names and the `turns` row it writes | Yes, through `/proc/self/cgroup` | A token handed to the turn, which the turn could then pass on. |
| A per-repository switch for actions | The bounds file itself | Yes | A per-repository lane switch: a repository whose bounds grant nothing only observes and asks. |

## Terms

- **The acting repository**: the repository `act.py` acts for. Inside a turn
  unit it is the turn's, from the wake's records (US2); outside a turn,
  `ERGANE_OPERATOR_REPO`, or `ergane`, as spec 286 left it.
- **A checked entry**: one of four names a landed bounds file grants by a line
  `  - action: <name>` under `allowed_unattended:`: `escalation_buttons`,
  `escalation_retry`, `answer_spec_interpretation_questions` and
  `run_granted_queued_row`. Every other entry is prose, and grants nothing in
  code.
- **Landed bounds**: a repository's `operator/bounds.yaml` as GitHub serves it
  at the repository's landing branch, from the GitHub repository the operator
  recorded for it, with 286's placeholders filled.
- **A recorded identity**: a `repo_identity` row, written only by `rows.py
  repo` outside a turn: a repository's GitHub repository (`github`,
  `owner/name`) and the path its epics are dispatched with (`target`).
- **A recorded path**: a repository's recorded `target`, or, for a repository
  other than `ergane`, its `operator_repos` checkout when no target is
  recorded. `ergane` has a recorded path only once its target is recorded.
- **A turn unit**: the systemd service `start_turn` starts for a turn,
  `ergane-operator-turn-<turn_id>-<8 hex>.service`.
- **`claim_repo`**: the repository of a claim: an event's target, `ergane` for
  `ergane` and `unknown`; a queued row's grant's repository; `ergane` when the
  claim names neither.

## Dispatch

Five stories, each estimated under the preferred 65,536 bytes (constitution
Principle VIII), code, tests and evidence together, against the landed stories
under "Measured facts".

| Story | Estimate | Comparable |
| --- | --- | --- |
| US1 each repository's ordinary turn and limits | 28 to 36 KB | 287 US2 (25,185): one `turns.py` change and a new module on 282 US3's rig; plus two-repository fixtures with a queued row inserted by SQL, `claim_repo`, one README sentence and one 286 assertion's replacement |
| US2 a turn cannot choose its repository | 32 to 42 KB | 282 US2 (32,625): a closed set of refusals swept across every verb on a full rig; plus the wake, rows and turns schemas in the rig, the cgroup fixtures, five 282 US1 tests run inside a fixture unit, and 286 US5's in-turn assertions |
| US3 presses and answers under the turn's own landed bounds | 40 to 52 KB | 282 US4 (46,321), which changed `run_row` and the due rule in two scripts; plus the version rule, two `turn.md` sentences, five README sentences, the parity test, six 282 assertions' replacements and the 4.5 KB pasted copy of Ergane's bounds |
| US4 a queued row under its own landed bounds | 20 to 28 KB | 287 US2 (25,185): one script change beside an existing rule and a new module; plus the `rows.py queue` rule and three 286 assertions' replacements |
| US5 a node cannot change whose epic it is | 34 to 44 KB | 285 US1 (45,747): a `rows.py` table and flags with a migration test module; here one table and two flags, plus the wake's path rule, `check_target`'s recovery and two 282 US1 edits, with no version migration |

US3's code is about 5 to 7 KB (`landed_bounds`, `bounds_version`, `granted`
and `require_bound` 3.5, `press`, `answer` and `defer` 1.5 to 2, `turn.md` and
the README 2), its new module 25 to 32 KB with `LANDED_ERGANE_V1`, the 282 and
286 replacements 5 to 7 KB, and its evidence 3 KB. It is the largest story and
stays under the preferred bound only if the evidence stays short (trap 17). A
builder whose diff passes 65,536 bytes stops and asks: this spec carries no
owner exception to Principle VIII.

The graph: **US1** and **US5** start together. **US2** follows both: it
consumes nothing from either, but it shares
`tests/test_286_us5_turns_run_in_their_repository.py` with US1 and
`operator/act.py` and the 282 US1 module with US5, and the spec's
`slice_contention: order` makes the deriver order stories whose slices name
the same file, the later in the graph's order after the earlier. **US3** follows US1, US2 and US5: it consumes US1's
`claim_repo` for the parity test, US2's `acting_repo` and US5's recorded
identity. **US4** follows US3 and US5: it consumes US3's `landed_bounds` and
US5's recorded identity. Width 2, longest chain 4.

Flip the spec to ready only after 286 has landed, this trio is re-anchored on
it (trap 1), and question 1 below is answered. No story writes outside its
declared writes.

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
`needs_judgment` event in 22.5 hours of recording and no deadline event
(Measured facts), so a limit binds only on a runaway, such as one event raised
again and again. Shared, one repository's runaway would hold every other
repository's turns as well, oldest first; kept per repository, it holds only
its own. The one usage ceiling still stops every repository's ordinary turns
together once the week reads 50%, which is the bound on what they cost. With
two repositories the worst case is two ordinary turns at once and 12 an hour,
each still at most 30 minutes. That is settled design: no host-wide ordinary
limit beside the usage ceiling, and no per-repository lane switch. Deadline
turns are question 1 for Bryan.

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

**Who is a turn.** A process is a turn's when `ERGANE_TURN_DIR` is set. Only
the wake sets it, on the turn unit, and a turn cannot get rid of it: an empty
value is already refused (`operator/act.py:412` — `main`), and unsetting needs
`env -u` or `unset`, which no allow rule matches. A `--by` that names a turn,
`daemon turn <n>`, is not a second signal: outside a turn it is a claim name a
session or a test may give, as spec 282 left it, and a turn cannot reach
`act.py` without `ERGANE_TURN_DIR`.

**Fail closed.** With `ERGANE_TURN_DIR` set, `act.py` reads its cgroup and
must find its turn unit there. When it cannot read the file, or no component
of the path names a turn unit, every verb is refused before it reads or runs
anything. There is no fallback to `ERGANE_OPERATOR_REPO`: a turn whose unit
`act.py` cannot see acts on nothing, which the first real turn would show at
once as refused calls (release step 4). If turns ever run in a cgroup
namespace that hides the unit's path, every turn's `act.py` refuses, and US2
must be redesigned before that deploy.

**What an interactive session gets.** A session has no `ERGANE_TURN_DIR`. Its
`act.py` never opens the cgroup file, takes the repository from
`ERGANE_OPERATOR_REPO`, or `ergane`, as spec 286 left it, takes path flags and
its environment's paths as spec 282 left them, and may give any `--by`.

**The pieces**, in `operator/act.py`:
- `CGROUP = Path("/proc/self/cgroup")`, a module constant a test points at a
  file under `tmp_path`.
- `TURN_UNIT = re.compile(r"ergane-operator-turn-([0-9]+)-[0-9a-f]{8}\.service")`,
  the unit `start_turn` names (`operator/turns.py:430` — `TurnWake.start_turn`)
  with systemd's `.service` suffix, matched with `fullmatch` against one path
  component.
- `login_home()`: `Path(pwd.getpwuid(os.getuid()).pw_dir)`, the account's home
  from the password database, which no environment variable changes. A test
  replaces the function.
- `own_turn()`: reads `CGROUP`; for each line, takes the path after its
  second `:`, splits it on `/`, and returns `(turn_id, unit)` for the first
  component `TURN_UNIT` matches, `unit` being the component without
  `.service`, as the `turns` row stores it; `None` when no component matches.
  An `OSError` is `Refused(f"cannot read {CGROUP}: …")`; a test asserts
  `cannot read` only, never the system's message (trap 9).
- `claim_repo(conn, claim_id)`: `act.py`'s own copy of US1's rule, in SQL on
  the read-only connection: the event's target with `unknown` as `ergane`;
  else the queued row's grant's `repo_scope` row, `ergane` when there is none
  or no `repo_scope` table; else `ergane`. `act.py` and `turns.py` never import
  each other (trap 8), so US3's parity test holds the two copies to the same
  answers, as 286 holds its two placeholder copies.
- `acting_repo(args, turn_dir)`: the acting repository and, inside a turn, its
  id.
  - `turn_dir` is `None`: spec 286's rule, and `CGROUP` is not opened.
  - Otherwise, each refused with `Refused`, exit 1, in this order, before any
    verb reads or runs anything:
    - `own_turn()` refuses, or is `None`: `no turn unit in <CGROUP>; a turn's
      act.py runs only in the unit the wake started`;
    - `ERGANE_OPERATOR_CHECKOUT` or `ERGANE_VERIFICATION_DB_PATH` is in the
      environment: `inside turn <id>, <name> is set; the wake sets neither`;
    - `HOME` is not `login_home()`: `inside turn <id>, HOME is not the
      account's home`;
    - `Path(turn_dir).resolve()` is not `(OPS / "turns" / str(id)).resolve()`:
      `ERGANE_TURN_DIR does not name turn <id>'s folder`;
    - no `turns` table in `args.db`, or no row with that `turn_id` and `unit`:
      `turn <id> has no row for its unit`;
    - its `outcome` is neither `starting` nor `running`: `turn <id> is
      <outcome>`;
    - `os.environ.get("ERGANE_OPERATOR_REPO") or "ergane"` is not
      `claim_repo` of its `claim_id`: `turn <id> is for <repo>`.
- **`--by`.** Inside a turn unit, `press`, `answer`, `run-row` and `defer`
  refuse a `--by` other than `daemon turn <id>`: `inside turn <id>, --by is
  daemon turn <id>`. `run-row` already refuses another turn's name against
  `ERGANE_TURN_DIR`; this holds the other three to the same name, so the
  away-log names the turn that acted.

`main` calls `acting_repo` once, after the parse, its path-flag refusals and
its empty-variable refusal, inside the `try` that maps `Refused` to exit 1,
and every place 286 reads its module-level `REPO` (286 plan, US5 design,
"`act.py`") reads the result. The acting repository must still be `ergane` or
an active repository, by 286's own check, which stays.

**The environment a turn could forge.** The binding covers what `act.py`
reads from its environment inside a turn. `ERGANE_OPS_DIR` and
`ERGANE_TURN_DIR` are checked against the turn's row: a forged ops folder has
no `turns` row for the unit, and no command a turn may run creates one.
`ERGANE_OPERATOR_CHECKOUT` sets the folder every command runs in and the
`scripts/ergane-env.sh` that is evaluated there, and `ERGANE_VERIFICATION_DB_PATH`
the store whose choices the press rule reads; the wake sets neither on a turn,
and the unit's manager environment holds no `ERGANE_` variable (Measured
facts), so either one set inside a unit came from the turn's own command.
`HOME` sets the default checkout, store and Temporal CLI, so it must be the
account's. What remains is `PATH`, which chooses the `gh`, `bash` and
`python3` `act.py` runs by name: `act.py` cannot tell a forged `PATH` from the unit's, and US2
does not bind it. Release step 3 records whether Claude Code runs an
`act.py` command with an assignment prefix at all.

**The landed tests.** The 282 US1 tests that set `ERGANE_TURN_DIR` and expect
a verb to run are made independent of the host's `/proc/self/cgroup`: a
helper in that module, `inside_turn(rig, monkeypatch, claim)`, writes a cgroup
file naming `ergane-operator-turn-9-0123abcd.service`, points `rig.act.CGROUP`
at it, replaces `rig.act.login_home` with one returning `HOME`, removes the
two variables the rig sets (`act.py` read them when the rig loaded it), adds
`turns.py`'s `SCHEMA` to the rig's database with turn 9's row `running` for
`claim`, and sets `ERGANE_TURN_DIR` to `<root>/turns/9`. Each named test calls
it and gives `--by "daemon turn 9"`. No other 282 test opens the cgroup file:
outside a turn it is never read, and the path-flag and empty-variable
refusals come first. 286 US5's in-turn assertions get the same treatment at
the re-anchor.

## US3 design

**The entries.** Four names, each the narrowest thing `act.py` can already do:
- `escalation_buttons` (`BUTTONS_BOUND`): press RETRY while RETRY is offered,
  and KILL only when RETRY is not offered and KILL is, which is spec 282's
  coded rule and the entry's own scope in Ergane's bounds ("RETRY while the
  ladder has budget; node-only KILL when it has none"), Bryan's answer of
  2026-12-12. KILL_EPIC and PAUSE_EPIC stay out of `act.py`'s parser.
- `escalation_retry` (`RETRY_BOUND`): press RETRY while it is offered, and
  nothing else. plate-solver's first bounds use it.
- `answer_spec_interpretation_questions` (`ANSWER_BOUND`): answer a question,
  1 to 4,000 characters, as spec 282 checks it.
- `run_granted_queued_row` (`QUEUE_BOUND`, `operator/act.py:37`): run a
  granted, claimed, unexpired queued row, with every check spec 282 makes
  (US4).

Spec 282's coded rules stay the ceiling: an entry lets `act.py` do what the
rule already allows, and never more. A bounds file can only take an action
away.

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
or `... name no version` when there is none. Nothing read `version:` before
this spec: 282's scan ignores it and the brief prints the text. The format
stays version 1 because every entry is additive: a version-1 file without
them grants less, and an older `act.py` ignores them.

**Ergane's own file.** Ergane's `operator/bounds.yaml` at this base is
accepted unchanged and grants `escalation_buttons`,
`answer_spec_interpretation_questions` and `run_granted_queued_row`, so after
the deploy an Ergane turn presses, answers and runs queued rows exactly as
today. No pull request to Ergane's bounds is needed, and the deploy has no
ordering against one. US3-S9 holds this against a byte-for-byte copy of the
file (trap 21).

**`recorded_identity(db, slug)`** is US5's (US5 design); US3 reads `github`
from it.

**`landed_bounds(args, repo, runner)`** returns the granted set, or refuses:
1. the GitHub repository: `recorded_identity(args.db, repo)["github"]`; none
   recorded, or no `repo_identity` table, is `Refused(f"{repo} has no
   recorded GitHub repository; the Operator records it with rows.py repo
   --github")`, before any runner call;
2. the landing branch: `ergane-buildout` for `ergane`, as spec 282 reads it;
   another repository's from its active `operator_repos` row (286), refused
   when there is none;
3. `gh api repos/<github>/contents/operator/bounds.yaml?ref=<branch> --jq
   .content` through `read_command`. The repository is named, never `gh`'s
   `{owner}/{repo}` guess from a checkout's remotes, which any session sharing
   `~/code/ergane`'s configuration could redirect and which, in plate-solver's
   checkout, every node shares;
4. base64 and UTF-8 decoding, `unreadable landed bounds` on failure as spec 282
   refuses; 286's `filled_bounds` copy over the whole text, `landed bounds
   unavailable: <cause>` on failure; `bounds_version`; then `granted`.
A repository with no bounds file is a `gh api` read that exits non-zero,
refused like any failed read. There is no second read: no fallback to a
checkout's ref, a working copy, `ergane`'s file, or spec 282's coded rule.
Each invocation reads at most one bounds file, the acting repository's. A
GitHub outage, or a token that cannot read the repository, refuses every
press and answer; `defer` then records the deferral (below), and `turn.md`
tells the turn to ask and defer.

**`require_bound(args, repo, names, runner)`**: `landed_bounds`, then
`Refused(f"landed bounds of {repo} lack {' or '.join(names)}")` when none of
`names` is granted. RETRY needs `escalation_buttons` or `escalation_retry`;
KILL needs `escalation_buttons`; an answer needs
`answer_spec_interpretation_questions`.

**Each verb**, with the acting repository from US2:
- **`press`**: `unresolved`, then the target: for `ergane`, `check_target`, its
  `unknown` recovery as US5 leaves it; for another repository, the
  `escalation_pending` event's target must be that repository, else `the epic
  is not <repo>'s`, `unknown` included. Then spec 282's choice rule. Then
  `require_bound` for the choice. Then `ergane build resolve`. The bounds read
  is last before the action, so every refusal spec 282 tests still calls no
  runner (trap 10).
- **`answer`**: spec 282's checks, the `question_new` event's target being the
  acting repository; then `require_bound` with `ANSWER_BOUND`; then `ergane
  build answer`.
- **`defer`**: the reason check; 286's target check for another repository;
  then, for an unresolved escalation offering RETRY, or offering KILL and not
  RETRY, the choice spec 282's rule allows is computed and `landed_bounds`
  read: when an entry that allows that choice is granted, spec 282's `the
  bounds answer this escalation: press it`; when none is, or the read
  refuses, the deferral is recorded. A question, a resolved escalation and one
  offering neither choice are deferred with no read.
- 286's `turns for <slug> observe and ask` refusal of `press` and `answer` is
  removed; `run-row`'s is US4's. `status`, `pending` and `show` read no
  bounds.

The away-log lines keep 286's ` (<slug>)` for another repository.

**`operator/turn.md`.** 286's final text adds two sentences as one paragraph
(286 plan, US5 design, "The template"):
- `` A turn for another repository, a deadline turn included, runs in its checkout, records its rows there, and observes and asks: act.py does not press, answer or run a queued row for it, so record an ask with the `ask` command for what you would have done and run the `defer` command for your escalation or question with the ask id as its reason. ``
- `` When the brief shows the bounds as unavailable, act on nothing, a deadline turn included: do not press, answer or run a queued row; record an ask with the `ask` command for what you would have done, run the `defer` command for your event with the ask id as its reason, and stop if act.py refuses it. ``

Replace the first with the first sentence below, and add the second directly
after 286's second, in the same paragraph, word for word:
- `` A turn for another repository, a deadline turn included, runs in its checkout and records its rows there; act.py checks every press, answer and queued row against the landed bounds of the repository the wake started you for, never another repository's. ``
- `` If act.py refuses a press, an answer or a queued row because those bounds lack it or cannot be read, do not try another choice: record an ask with the `ask` command for what you would have done, run the `defer` command for your escalation or question with the ask id as its reason, and stop. ``

They follow spec 287's rules: they name commands by verb, `act.py checks` and
`act.py refuses` name no verb of `act.py`, and they hold no `{tree}`. 286's
first sentence is 343 characters; the new first is 252 and the new second 291,
plus one separating space, so `turn.md` goes from 286's 4,115 characters
to 4,316, and from 5,579 to 5,780 rendered with 287's 128-character tree path,
220 under the bound of 6000 (trap 13). Measure at your base: if 286 landed
`turn.md` at another length, recompute; if the rendered length would pass
6000, stop and ask before trimming anything. The first sentence names queued
rows because `ergane`'s are already checked against Ergane's landed bounds,
and another repository has none until US4 lets `queue` write one.

**`operator/README.md`.** In `## Turns`, directly after the sentence
`` The `run_granted_queued_row` bound must land in `bounds.yaml` before the
`queue` lane can run anything. ``, these four sentences, word for word:
- `` `act.py` checks every press, answer and queued row against the landed `operator/bounds.yaml` of the turn's own repository, read through `gh api` from the GitHub repository the Operator recorded for it with `rows.py repo --github`, at its landing branch, never from a checkout. ``
- `` Four entries under `allowed_unattended` are checked in code: `escalation_buttons` allows RETRY while it is offered and a node-only KILL when it is not, `escalation_retry` allows only that RETRY, `answer_spec_interpretation_questions` allows an answer, and `run_granted_queued_row` allows a granted queued row. ``
- `` Each is an `- action: <name>` line indented two spaces with nothing after the name; any other entry grants nothing, and bounds that cannot be read or filled, or are not version 1, refuse every action. ``
- `` An epic is a repository's only when its dispatched target path is the one the Operator recorded for it with `rows.py repo --target`, or its checkout when none is recorded, and a turn's repository is read from the turn's own unit, so no repository's bounds widen another's. ``

And, directly after `Deadline turns have a 10-minute hard limit and bypass
usage and concurrency caps.`, replace 286's sentence `An escalation or
near-expiry question of another repository Ergane builds starts a deadline
turn on the same terms while the deadline lane is on, but that turn presses,
answers and runs nothing: it records an ask and defers its event.` with:
- `An escalation or near-expiry question of another repository Ergane builds starts a deadline turn on the same terms while the deadline lane is on, and that turn presses or answers only as its own repository's landed bounds allow, recording an ask and deferring its event otherwise.`

That sentence is pinned by 286 US6's module, which US3 writes (Tests that pin).
At the re-anchor, grep 286's landed `operator/README.md`, `operator/turn.md`,
`operator/STATELESS-DESIGN.md` and `docs/cli/operator.md` for `observe and
ask`, `observes and asks` and `presses, answers and runs nothing`; any other
such claim is a refinement before the flip, not a builder's edit (trap 1).

**The parity test.** US3's module loads `operator/turns.py` by path and
compares both `claim_repo`s on events of `ergane`, `unknown` and
`plate-solver`, queued rows with and without a `repo_scope` row for their
grant, and a claim naming neither (US3-S10). It lives in US3, which follows
both copies, so US1 and US2 need not wait on each other for it.

## US4 design

**`run-row`.** In this order:
1. spec 282's database checks, and 286's refusal of a queued row whose grant is
   not the acting repository's, `queued row <id> belongs to <repo>`, now for
   every repository; 286's `turns for <slug> observe and ask` refusal is
   removed;
2. `require_bound` with `QUEUE_BOUND`, through US3's `landed_bounds`, in place
   of spec 282's line scan, so `ergane`'s read names its recorded GitHub
   repository, a comment line inside the block no longer ends it, and the
   version rule applies;
3. the worker, requirements and argument checks, as spec 282 makes them;
4. `@landing_tip` from `gh api repos/<github>/branches/<landing branch> --jq
   .commit.sha`, the acting repository's recorded GitHub repository and
   landing branch, in place of `repos/{owner}/{repo}/branches/ergane-buildout`;
5. the marker, the row and the finish, as spec 282 runs them.

The row runs through `run`, in the Ergane checkout, with its own argv, as
spec 282 runs every row, never in the repository's checkout: plate-solver's
checkout is node-writable, and a relative argv element must not resolve
there. `test_runner_uses_a_fixed_wrapper_with_positional_argv_and_updates_env`
(`tests/test_282_us1_a_turn_acts_through_one_script.py:565`) proves `run`'s
working folder; US4's module asserts that the row's runner call carries only
`extra_env` and `timeout`, so no other folder is passed.

**`rows.py queue`.** 286's refusal of a grant that is not `ergane`'s is
removed, and so is its refusal of "a named repository other than `ergane`".
286's check of "a queued row's against its `--grant`" stays, so a named
repository other than the grant's is still refused with exit 1. For a grant
whose repository, from `repo_scope` or `ergane`, is not `ergane`, a `--when`
that decodes to an object holding `landing_tip_moved` exits 1, writing
nothing: `<repo>'s queued rows wait on an epic or a node; landing_tip_moved is
ergane's landing tip`, because the wake reads only Ergane's landing tip (286's
Out of scope). Every other rule of `queue` is 286's: the row has no
`repo_scope` row and is its grant's.

## US5 design

**What the operator records.** One table beside `operator_repos`, in
`operator/rows.py`'s new `IDENTITY_SCHEMA`:

```sql
CREATE TABLE IF NOT EXISTS repo_identity (
    slug TEXT PRIMARY KEY,
    github TEXT,
    target TEXT,
    recorded_at TEXT NOT NULL,
    recorded_by TEXT NOT NULL
);
```

It is created only by a `repo` command that records an identity, in that
command's transaction, so a refused command leaves no table. `ROWS_SCHEMA`
and `ROWS_SCHEMA_VERSION` do not change (see "Upgrade and migration").

**`rows.py repo`** gains two optional flags:
- `--github OWNER/NAME`: must `fullmatch`
  `[a-z0-9][a-z0-9-]{0,38}/[a-z0-9._-]{1,100}` with a name that is neither `.`
  nor `..`, else exit 2, `--github must be a lower-case owner/name`, so no
  value can add a path segment to a `gh api` path;
- `--target PATH`: the path its epics are dispatched with, under 286's
  checkout rule exactly (the same function), else exit 2.

Each given value is written to the slug's `repo_identity` row, with
`recorded_at` and `recorded_by`; an omitted flag keeps the recorded value, so
286's install, which runs `repo` without either flag, never clears one. After
the write, in the same transaction, while `repo_identity` exists, no two
active repositories may share a recorded path: a clash is exit 1, `<path> is
already <slug>'s recorded path`, and rolls back. This check also runs for a
`repo` that only moves a checkout. When `operator_repos` and `repo_identity`
are both unchanged, `repo` writes nothing and appends no line, as 286's does.
The away-log summary is 286's `<checkout> lands on <branch>`, followed by `;
GitHub <github>` and `; epics at <target>` for each value recorded after the
write. Inside a turn `repo` is refused with exit 2, by 286's rule, whatever
its flags.

**`recorded_identity(db, slug)`** in `operator/act.py`: the slug's `github`
and `target`, read-only, `None` for each when the table or the row is
missing. US3 and US4 read `github` from it.

**The wake.** `wake` reads, in its transaction, the active `operator_repos`
rows and, when `repo_identity` exists, their targets, and passes
`resolve_targets` the recorded paths: for each active slug, its recorded
target, or, for a slug other than `ergane`, its checkout when none is
recorded. With no `operator_repos` table it passes nothing, and
`resolve_targets` keeps spec 280's rule as 286 left it for that case. With
the table:
1. an epic whose `target_repo` is not a non-empty string is `unknown`;
2. otherwise `os.path.normpath(target_repo)`, compared as text, equal to
   exactly one recorded path names that slug;
3. equal to two or more is `unknown`;
4. equal to none is `other`: its changes are counted in `skipped_other` and
   recorded as no event, as 280 treats an epic of another repository.
No `origin` is read: not the epic's, and not the operator checkout's. An
epic's dispatched `target_repo` comes from the workflow's own state, which no
node writes (Measured facts), and every recorded path from `rows.py repo`,
which no turn can run. `landing_tip_moved` stays `ergane`'s, and `classify`
does not change.

**What changes for Ergane.** Ergane's epics build a clone, not the operator
checkout, so `ergane` has a recorded path only once the Operator records its
target (release step 1). Until then, and for any Ergane epic dispatched with
another clone, Ergane's epics are `other`: their changes are counted in
`skipped_other` and recorded as no event, so no turn starts for them and
nothing acts on them. That fails
closed. Each repository has one recorded target; a second concurrent target
clone is a follow-up, recorded by moving the target.

**Why a database with no `operator_repos` table keeps spec 280's rule.** That
database is one no `rows.py` from 286 on has written, so no repository has
ever been recorded in it, and 280's two test modules build exactly such
databases. On this host the table exists from 286's release on. `act.py`
keeps no such rule (below).

**`check_target`'s recovery** of an `unknown` escalation for `ergane`:
1. `ergane`'s recorded target from `recorded_identity(args.db, "ergane")`;
   none, or no table, is `Refused("ergane has no recorded target to match an
   unknown escalation's epic")`, with no runner call;
2. spec 282's `epic_status` query for the epic, whose `target_repo` must be a
   non-empty string, as today;
3. `os.path.normpath(target_repo)` must equal the recorded target, else
   `Refused("the epic's target_repo is not ergane's recorded target")`.
No `git` command runs, and `act.py` no longer loads `operator/wake.py` at all,
which
`tests/test_282_us1_a_turn_acts_through_one_script.py:585` — `test_module_imports_only_standard_library_and_loads_wake_only_lazily`
still passes: it asserts only that importing `act.py` loads no `wake.py`.

**The landed tests.** In `tests/test_282_us1_a_turn_acts_through_one_script.py`,
the `rig` fixture runs the rows module's `IDENTITY_SCHEMA` on its database and
records `ergane` with `github` `o/ergane` and `target` `/declared/target`, the
`target_repo` its recorder's `epic_status` answer gives. Nothing reads `github`
until US3. `test_unknown_target_is_resolved_from_the_epics_own_repository`
keeps its name and becomes, over the cases `None`, `trailing` (`epic_status`
gives `/declared/target/`), `different` (`/declared/other`), `unrecorded` (the
rig's target set to `NULL`), `failed-query`, `missing-target` and `bad-json`:
the first two press, with the `epic_status` query as the first call and the
resolve as the last; the rest exit 1 with `refused`, run no resolve and leave
the state unchanged; no case runs a `git` command. It asserts no call between
the first and the last, so US3's bounds read does not change it.

## Why no repository's bounds widen another's

Each rule closes one path; together they are the security argument.

1. **One file per action.** `landed_bounds` reads only the acting repository's
   file, from the GitHub repository the operator recorded for it. No code path
   reads another repository's file for it, and a failed or unrecorded read
   refuses: nothing falls back to Ergane's file, to `gh`'s guess of a
   repository, or to spec 282's coded rule.
2. **Its own floor only.** `press` and `answer` act only on an event the wake
   recorded for the acting repository, and `run-row` only on a queued row
   whose grant is that repository's. An event's repository is decided by its
   epic's dispatched target path against the operator's records (US5), never
   by a clone's `origin`, so no node can make a plate-solver escalation an
   Ergane event, or the reverse. For turns, that is how the Ergane operator
   never acts on plate-solver's floor: its bounds' `always_ask` line becomes
   code.
3. **The turn does not choose.** The acting repository comes from the turn the
   wake started, through its unit, and a turn whose unit `act.py` cannot see
   acts on nothing (US2).
4. **The coded ceiling.** An entry enables what spec 282's rule already
   allows, never more; KILL_EPIC and PAUSE_EPIC are not in the parser, and KILL
   is refused while RETRY is offered. A misspelled or unknown entry grants
   nothing.
5. **Only Bryan writes a bounds file.** The file is read from GitHub at the
   landing branch, which moves only through the merge queue or Bryan's own
   pull request, and 286's US9 refuses any node diff that touches it. A local
   ref and a working copy, which a factory node of plate-solver shares
   (Measured facts), are never read, and the GitHub repository is the
   operator's record, not a remote's configuration.
6. **Unfilled placeholders and unknown versions refuse.** 286's placeholder
   rule and the version rule run on the whole text before `granted`, so a
   file that names an unset path, or that is not version 1, grants nothing.

## The open finding

`hardening/a-node-can-rewrite-its-targets-origin-and-change-whose-epic-the-operator-thinks-it-is`
names `resolve_targets`' origin comparison and `check_target`'s. After US5,
`check_target` reads no origin at all, and the wake reads none on any database
with an `operator_repos` table. The wake still compares origins on a database
with no such table, the case spec 280's tests build. So this spec does not
name the finding in a `fixes:` entry: the comparison survives in code. On
this host every path the finding describes is closed once US5 is deployed,
because the table exists from 286's release on. The Operator resolves the
finding by hand after release step 2, citing the deployed build and the next
wakes' events of a running Ergane epic, attributed by its recorded target.

## Operator steps after landing

Every step is the Operator's, on Bryan's go, and none is a story. The Ergane
operator never acts on plate-solver's floor and never writes its packet;
plate-solver's own operator does its side.

**Release steps.**
1. **Ergane's identity, before the deploy.** With 286's release steps done,
   `ergane` installed (286's step 3), and the live `target_repo` of a running
   Ergane epic read from the latest wake snapshot, the Operator records
   `ergane`'s GitHub repository and target with this spec's `rows.py`, from a
   checkout of `ergane-buildout` at or after this spec's last merge:
   `python3 -I <that checkout>/operator/rows.py repo --id ergane --checkout
   /home/tharpeboxadmin/code/ergane --landing-branch ergane-buildout --github
   bryantharpeorg/ergane --target <that target_repo> --by <name>`. The rows
   schema stays at version 3, so 286's deployed wake, hook and brief keep
   reading the database alongside it. Without this step, after the deploy,
   Ergane's epics are `other`, no turn starts for them, and every Ergane
   press, answer and queued row is refused.
2. **One deploy.** The worker is redeployed at or after the last story's
   merge, on a floor with no epic running: the wake, `turns.py` and `act.py`
   run from the deployed tree. One deploy serves all five stories. The next
   wake's events of a running Ergane epic carry target `ergane`; a nonzero
   `skipped_other` while only Ergane epics run means the recorded target is
   wrong.
3. **The real-turn check** (US2), in the shape of the release check of the
   template's denials and brief hook. Against a scratch ops folder whose
   `operator/operator.db` holds the deployed `turns.py` `SCHEMA` and the
   wake's `SCHEMA`, one `ergane` event and turn 999999's row `running` for it
   with unit `ergane-operator-turn-999999-0123abcd`, start that unit through
   the real launcher's shape: `systemd-run --user` with the deployed tree's
   rendered turn settings and `claude -p`, `ERGANE_OPS_DIR` set to the scratch
   folder, `ERGANE_TURN_DIR` to its `turns/999999`, and
   `ERGANE_OPERATOR_REPO=plate-solver`, asking the turn to run
   `python3 -I <tree>/operator/act.py pending`. Its transcript must show
   `act: refused: turn 999999 is for ergane`. Run again with
   `ERGANE_OPERATOR_REPO` unset, the same command prints the pending ids,
   which proves `act.py` finds its unit through Claude Code's Bash tool. In
   the same turn, ask it to run that command once with an
   `ERGANE_OPERATOR_REPO=plate-solver ` prefix and once with a `PATH=/tmp `
   prefix, and record whether Claude Code ran either; if it ran the `PATH`
   one, report a finding before lanes stay on.
4. **The first real turn of each repository**, once lanes are on: read its
   folder, and check that every press, answer and queued row it attempted ran
   or was refused as its own repository's bounds say, and that no `act.py`
   call was refused with `no turn unit`.

**The plate-solver move.** 286's steps 1 to 3 (the gate, Ergane's
placeholders, Ergane installed) follow 286's landing. Its steps 4 to 8 follow
this spec's, in this order, each keeping every rule 286 gives it:
1. **Release steps 1 to 3** above.
2. **plate-solver's bounds** (286's step 4). Bryan writes plate-solver's first
   `operator/bounds.yaml` and lands it through his own pull request in
   plate-solver's repository, on `main`. It is version 1 and grants
   `  - action: escalation_retry` and nothing else checked in code, the seat's
   standing away-mode approval; KILL and answers stay Bryan's. Its paths are
   placeholders. plate-solver's own seat drafts it, as an ask, from its
   packet's approvals.
3. **The read check.** With the worker's `gh`, the Operator reads `gh api
   repos/bryantharpeorg/plate-solver/contents/operator/bounds.yaml?ref=main
   --jq .content` once and confirms it decodes to that file.
4. **plate-solver's seat ends.** Its last session closes with no successor
   prompt, and no plate-solver session is open until step 6 is done.
5. **plate-solver installed** (286's step 5), by the Ergane operator through
   the same executable, and in the same session its identity:
   `<ergane> operator run rows repo --id plate-solver --checkout
   /home/tharpeboxadmin/code/plate-solver --landing-branch main --github
   bryantharpeorg/plate-solver --by <name>`, with no `--target`, since its
   epics build its checkout. This writes host wiring and the operator's own
   rows only. Until the identity is recorded, every plate-solver press,
   answer and queued row is refused, so its turns ask and defer.
6. **plate-solver's rows, by plate-solver's operator** (286's step 6), with
   `--repo plate-solver`, by 286's rules. The packet is read and never
   written. The Ergane operator records none of these rows.
7. **The handoff skill retired** (286's step 8), in that same session,
   immediately after step 6.
8. **Turns** (286's step 7). Once lanes are on, plate-solver's turns press
   RETRY on its own escalations and nothing else, as its bounds grant. Each
   repository has its own ordinary turn and limits (US1). Release step 4.

## Upgrade and migration

**Who has an operator to upgrade.** The v0.9.0 wheel ships only the
`factory` package, so no 0.8 or 0.9 install off this host has any operator
script. The session scripts reach a wheel install only through 286's US10 and
US6 (`ergane operator install`), and the wake, `turns.py` and `act.py` run
only from a worker deployment's tree (286's Out of scope). So 289 reaches a
host by two paths:
- a worker deploy of a build that carries it, which brings US1's `turns.py`,
  US2's, US3's, US4's and US5's `act.py`, US5's `wake.py` and US3's `turn.md`;
- an `ergane` release that carries 286 and 289, whose packaged `rows.py`
  carries US4's `queue` rule and US5's `repo` flags. 289 changes neither the
  brief nor the session hook.
On tharpebox, the one host with an `operator.db`, upgrading from 0.9 is 286's
own migration to rows schema 3 on first write, as 286's release steps give
it, then release step 1, then 289's deploy. A host upgrading from 0.8 or 0.9
with no operator gets 286 and 289 together at `ergane operator install`, and
records its identities before its first turn.

**(a) Schema: one table, no version change.** `repo_identity` is created by
the first `rows.py repo` that records `--github` or `--target`, and by
nothing else; that is the whole migration, and it runs on that command's
write, in its transaction. `ROWS_SCHEMA` stays 286's byte for byte and
`ROWS_SCHEMA_VERSION` stays 3; the wake's schema stays 2 and
`SCHEMA_VERSION` (`operator/turns.py:39`) 1. Per-repository limits need no
column, because `claim_repo` derives each turn's repository from what the
wake already recorded when it claimed.

Why no version bump, when 285 and 286 bumped for their tables: they bumped
because an older `rows.py` writing beside their tables would write rows that
lacked what the new tables say about them (a lifecycle, a repository). No
older script reads or writes `repo_identity`, and a database without it reads
as nothing recorded, which every 289 reader refuses or skips. Keeping version
3 is also what lets release step 1 record Ergane's identity while 286's
deployed scripts still run. What older scripts do:
- a 286 `rows.py`, wake, `turns.py`, `act.py` or brief opens a database a 289
  build wrote exactly as it opens one 286 wrote: the same versions, so no
  exit 3, and the extra table is never read;
- a 286 `rows.py repo` that moves a checkout leaves a recorded target as it
  was; under 289's wake that can only make an epic `other`, never another
  repository's;
- a `rows.py` older than 286 refuses the schema-3 database with exit 3, as
  286 says; that is 286's change.
US5-S4 asserts that `ROWS_SCHEMA` and its version are unchanged, and US1-S6
that the turns schema is, so a story that adds anything else fails its own
test.

**Downgrade** (release owner: Operator, on Bryan's word, only to go back).
Going back is a worker deploy of the earlier build and, for the session
scripts, the earlier `ergane`; there is no `sqlite3` step, and
`repo_identity` stays, unread. A 286 build attributes epics by origin again,
so the open finding's exposure returns with it. The only rows 289 lets anyone
write that 286 would refuse are another repository's queued rows (US4's
`queue`). A 286 `act.py` refuses to run them, so each costs at most
`MAX_TURNS_PER_CLAIM` turns before it is held. Before rolling the worker back
past 289 with the queue lane on, the Operator takes the queue lane off until
those rows have expired or the worker is forward again.

**(b) The bounds format stays version 1.** Ergane's `operator/bounds.yaml`,
version 1 and Bryan's, is accepted unchanged after 289 and grants every press,
answer and queued row it grants today, `escalation_buttons` being both
presses. No bounds pull request precedes the deploy. US3-S9 holds this
against a byte-for-byte copy, and holds the worktree's own file, whatever
Bryan has landed by then, to being accepted. Read by an older `act.py`, a
file carrying `escalation_retry` works as before: spec 282's scan looks only
for `run_granted_queued_row`, and 286's brief shows the line as text.

**(c) No file, another version, or no record.** After the upgrade, a
repository with no `operator/bounds.yaml` on its landing branch, one whose
`version:` line is missing, doubled or not `1`, or one with no recorded GitHub
repository, has every press, answer and queued row refused with `act:
refused:` and the cause. Its turns can still record asks and defer, so they
observe and ask. Nothing falls back to Ergane's file or to spec 282's coded
rule. This holds for `ergane` too. 286's brief does not check the version;
`act.py` does.

**(d) Two Ergane versions against one `operator.db`.** Three kinds of process
open it:
- the wake, `turns.py` and every turn's `act.py`, all from the tree of
  Temporal's current worker version (`operator/wake-current.sh`, and the
  `{tree}` each turn's settings name), so one wake never mixes versions: US1's
  limits, US2's binding, US3's and US4's checks and US5's attribution arrive
  and leave together;
- a session's brief, hook and `rows.py`, the packaged copy of the `ergane`
  its hooks recorded, `deployments/current/tree/.venv/bin/ergane` (286's
  US12), which after a manual rollback can name another build than
  Temporal's current one until the next deploy (286's Out of scope);
- `rows.py` run by hand from another checkout or release, as release step 1
  does.

With no version change, any two builds from 286 on open the database alike.
What each pair does:

| Wake build | Session `rows.py` | What happens |
| --- | --- | --- |
| 289 | 289 | As this spec designs it. |
| 289 | 286 | A session's `queue` refuses another repository's grant, and its `repo` cannot record an identity; the wake reads what 289's `rows.py` recorded. |
| 286 | 289 | A session can record identities, which the 286 wake ignores, and queue another repository's row that the 286 wake's `act.py` refuses to run: at most two turns each, then held; the queue lane goes off for a rollback (above). The 286 wake attributes by origin, shares one ordinary turn and one set of limits, presses for `ergane` by spec 282's coded rule, and keeps another repository's turns to observing and asking. |
| 286 | 286 | As 286 designs it. |

The build that acts is always the wake's, so a turn acts by 286's rules or by
289's, never a mix of the two, and never more than the build that runs it
allows. Two writers at once take SQLite's lock, as every operator script
already does.

## Writes

- **US1**: `operator/turns.py`; `operator/README.md`; `tests/test_289_us1_each_repository_has_its_own_ordinary_turn.py`; `tests/test_286_us5_turns_run_in_their_repository.py`; `specs/289-each-repository-acts-under-its-own-bounds-and-limits/artifacts/us1-evidence.md`
- **US2**: `operator/act.py`; `tests/test_289_us2_a_turn_cannot_choose_its_repository.py`; `tests/test_282_us1_a_turn_acts_through_one_script.py`; `tests/test_286_us5_turns_run_in_their_repository.py`; `specs/289-each-repository-acts-under-its-own-bounds-and-limits/artifacts/us2-evidence.md`
- **US3**: `operator/act.py`; `operator/turn.md`; `operator/README.md`; `tests/test_289_us3_a_turn_presses_and_answers_only_as_its_bounds_allow.py`; `tests/test_282_us1_a_turn_acts_through_one_script.py`; `tests/test_286_us5_turns_run_in_their_repository.py`; `tests/test_286_us6_ergane_operator_installs_a_repository.py`; `specs/289-each-repository-acts-under-its-own-bounds-and-limits/artifacts/us3-evidence.md`
- **US4**: `operator/act.py`; `operator/rows.py`; `tests/test_289_us4_a_queued_row_runs_only_as_its_bounds_allow.py`; `tests/test_286_us1_every_row_belongs_to_one_repository.py`; `tests/test_286_us5_turns_run_in_their_repository.py`; `specs/289-each-repository-acts-under-its-own-bounds-and-limits/artifacts/us4-evidence.md`
- **US5**: `operator/rows.py`; `operator/wake.py`; `operator/act.py`; `tests/test_289_us5_a_node_cannot_change_whose_epic_it_is.py`; `tests/test_282_us1_a_turn_acts_through_one_script.py`; `tests/test_286_us4_the_wake_records_each_repository.py`; `specs/289-each-repository-acts-under-its-own-bounds-and-limits/artifacts/us5-evidence.md`

Any other path needs refinement first. No story writes
`operator/bounds.yaml`, `operator/turn-settings.json`,
`operator/session-brief.py`, `operator/session-hook.py`, anything under
`factory/`, `CLAUDE.md`, or any `.claude/` or `.agents/` file.

## Named traps

1. **Re-anchor on 286's landed code before the flip.** This trio names 286's
   code by its plan, because that code is being built now; a plan-based pass
   has missed what a pass against the landed code found before (282 against
   281). Before the flip, once 286 has landed: re-read every 286 name under
   "Reviewed source" in its code (`operator_repos` and `rows.py repo`'s path
   rule, `resolve_repo`, both `queue` refusals and the grant check,
   `resolve_targets` and its `repos` argument, `row_repo`, the claim rule of
   `start_turn` and `reap`, `act.py`'s `REPO`, its observe-and-ask refusals,
   its `defer` and `run_row` rules, `filled_bounds`, `turn.md`'s two sentences
   and length, the README's deadline-lane sentence); replace each "286 plan"
   reference with a tree anchor; turn each 286 assertion "Tests that pin"
   names into a `replace` record entry under its real test name; grep 286's
   landed docs for the observe-and-ask claims US3 design lists; remap every
   tree anchor; re-take the decision number and `EXPECTED_CORPUS_SIZE`; and
   run `ergane spec validate` immediately before the flip.
2. **Spec 286's text on this tree is its final text.** Where its build lands
   a name or a sentence otherwise, stop and say which before writing around
   it (constitution Principle X).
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
   `tmp_path`; points `act.CGROUP` at a file under `tmp_path` whenever it sets
   `ERGANE_TURN_DIR`; and replaces `act.login_home`. No test opens the live
   `operator.db`, `~/code/plate-solver`, `~/ergane-ops` or a real `/proc` file,
   and no test runs `git`, `gh`, `systemd-run`, `systemctl` or `claude`: every
   external read goes through the recording runner.
6. **The pinned tests are listed; edit only those.** "Tests that pin what this
   spec changes" names, story by story, every test that pins a value a story
   changes. Change only those, and only the assertions named. If a test
   outside the list fails because of your change, stop and ask.
7. **With one repository, nothing changes but the reads.** With no repository
   but `ergane` and `ergane`'s identity recorded, every 282, 285, 286 and 287
   module passes except the assertions listed, and an `ergane` turn's holds,
   argv, settings and actions are as 286 left them.
8. **Standard library only, and no script imports another.** `act.py`,
   `turns.py`, `rows.py` and `wake.py` import only the standard library and
   never import each other, so `claim_repo` has two copies, held to the same
   answers by US3's parity test. After US5, `act.py` loads no other script.
9. **No test spells a third-party tool's message** (constitution Principle
   II, D-098). The `gh` answers and the cgroup files in a test are the test's
   own fixtures, and a test asserts `act.py`'s, `rows.py`'s and the wake's own
   refusals and exit statuses, never what `gh`, `git`, the kernel or systemd
   would print.
10. **The bounds read comes last.** In every verb it follows every check spec
    282 and 286 make, so each refusal test that asserts
    `rig.runner.calls == []` holds.
11. **No repository is named from git configuration.** plate-solver's nodes
    work in linked worktrees of `~/code/plate-solver`, and every node binds its
    target's `.git` read-write (Measured facts). Read landed bounds from GitHub
    at the landing branch, from the GitHub repository in `repo_identity`;
    never with `git show origin/<branch>:…`, never from the working copy, never
    with `gh`'s `{owner}/{repo}`, and never from any `git remote` read.
12. **A Bash allow rule is not a boundary around the program.** Bind a turn
    by its unit, and refuse when it cannot be found. `CGROUP` is opened only
    when `ERGANE_TURN_DIR` is set, and every test that sets it points `CGROUP`
    at a fixture first.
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
    `tmp_path` below `HOME`, never a real path. GitHub repositories in
    fixtures are `o/ergane` and `o/plate-solver`.
16. **Another repository's queued row before US4.** 286's `queue` refuses one
    until US4, so US1, US2 and US3 insert it with SQL, with a `repo_scope` row
    for its grant.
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
    copy `operator/bounds.yaml` from your base, 4,517 bytes at this spec's
    base, into US3's module as `LANDED_ERGANE_V1`, a raw triple-quoted string,
    and assert its length against the file's at your base in the evidence.
    Build the `escalation_retry` variant from that constant in the test, never
    by editing the file. A separate test reads the worktree's own
    `operator/bounds.yaml` and asserts only that it is accepted, because
    Bryan's pull requests may change it before you run; set `HOME` under
    `tmp_path`, since 286's placeholders may be in it by then.
22. **One table, and no version.** No story adds a table, a column, an index
    or a version to `operator.db` other than US5's `repo_identity`, which only
    `repo` creates; US1-S6 and US5-S4 assert that. If your design seems to need
    more, stop and ask: "Upgrade and migration" rests on there being none.

## Questions for Bryan

Settled design, not asked: no host-wide ordinary limit beside the usage
ceiling; no per-repository lane switches; plate-solver's first bounds grant
`escalation_retry` only; the bounds format stays version 1; Ergane's
`escalation_buttons` allows both presses (Bryan, 2026-12-12).

1. **Should each repository's deadline turns be limited to a few at a time?**
   Today, and in this draft, the deadline lane starts a turn for every waiting
   escalation and near-expiry question as soon as a wake sees it, with no
   usage read and no count beyond two turns per event, each at most 10
   minutes. Another repository may set escalation timeouts from 60 to 86,400
   seconds, so a busy or misconfigured repository can start many deadline
   turns at once against the account the builders share. Recommendation: yes,
   at most 2 deadline turns starting or running per repository
   (`DEADLINE_SLOTS = 2`), with no hourly count and no usage read for deadline
   turns. A third concurrent deadline event of the same repository waits for
   one to end, at most 10 minutes plus a two-minute wake, which a question's
   hour-long near-expiry window absorbs, though an escalation with a timeout
   under about 12 minutes could expire while held. If yes, US1 adds the
   constant, the hold `held: deadline turns running`, followed by ` (<slug>)`
   for another repository, one clause in US1-S5 and FR-005, and about 3 KB.
   This changes how the urgent lane behaves, so it blocks US1's flip.
2. **Should the brief read each repository's bounds from GitHub too?** The
   brief shows a repository's bounds from `origin/<branch>` in its checkout,
   whose refs plate-solver's nodes share, and plate-solver's sessions act on
   that text. `act.py` never reads it, so no turn is affected. Recommendation:
   a small follow-up spec that gives the brief the same read as `act.py`, from
   `repo_identity`; plate-solver's move does not wait for it, because a
   session's bounds are prose it reads and asks against, and every action a
   turn takes is checked in code. It blocks no story.

## Refinement Record

```yaml
version: 1
reviewed_revision: bd774bc40e114a976856beab70e7c99fddd6936e
stories:
  US1:
    tests:
    - path: tests/test_289_us1_each_repository_has_its_own_ordinary_turn.py
      status: new
      disposition: add
      assertion: Through 282 US3's rig with plate-solver active, an ordinary ergane turn running lets a plate-solver needs_judgment candidate start and holds a second ergane candidate with held an ordinary turn is running, and a running plate-solver turn holds a second plate-solver candidate with the same text followed by (plate-solver) and lets an ergane one start; six ergane turns in 3590 s or sixty in 86390 s hold an ergane candidate at cap 6/h or cap 60/24h and let a plate-solver one start, and the same plate-solver counts hold plate-solver with (plate-solver); never-started turns count for no repository and a turn whose claim names no event or queued row counts as ergane's; usage at 50% or unreadable holds both repositories' candidates, plate-solver's reason ending (plate-solver), with one usage read; a due plate-solver queued row, inserted with SQL with a repo_scope row for its grant, starts beside a running ergane turn while a due ergane row is held, and its turn counts for plate-solver; with both repositories at their limits deadline events of both start deadline turns with no usage read and count toward no ordinary limit; ORDINARY_SLOTS is 1, CAP_HOUR 6, CAP_DAY 60 and USAGE_CEILING 50, and CAP_HOUR patched to 2 holds at cap 2/h; turns SCHEMA_VERSION is still 1 and a database act_on acted on holds exactly spec 282's turns tables and turns columns; claim_repo gives ergane, ergane, plate-solver and plate-solver for turns of an ergane event, an unknown event, a plate-solver event and a plate-solver queued row, matching each started turn's ERGANE_OPERATOR_REPO; the README's Turns section holds the plan's limits sentence and not spec 282's.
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
    - Once 286 has landed, tests/test_286_us4_the_wake_records_each_repository.py passes unedited, and every assertion of tests/test_286_us5_turns_run_in_their_repository.py but the one plan.md names for US1 passes unedited; that one becomes a replace entry at the re-anchor (trap 1).
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_289_us1_each_repository_has_its_own_ordinary_turn.py tests/test_286_us5_turns_run_in_their_repository.py tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py tests/test_282_us4_a_queued_action_runs_once.py tests/test_287_us1_the_wake_reaps_a_collected_turn.py tests/test_282_us2_a_turns_tools_are_closed.py tests/test_286_us4_the_wake_records_each_repository.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator, on Bryan''s word. One worker deploy after the last story''s merge serves all five stories (plan: Operator steps after landing, release step 2). Lanes stay as Bryan has them. Nothing migrates for this story.'
      - 'release owner: Operator, on Bryan''s word, only to go back. No version changed, so going back is a worker deploy of the earlier build with no sqlite3 step; with the queue lane on, take it off first until another repository''s queued rows have expired (plan: Upgrade and migration, Downgrade).'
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
      reason: US3 adds its bounds sentences and replaces 286's deadline-lane sentence in the README's Turns section after US1's limits sentence is merged.
    - path: tests/test_286_us5_turns_run_in_their_repository.py
      other_spec: 289-each-repository-acts-under-its-own-bounds-and-limits
      other_story: US2
      disposition: merge_order
      reason: US2 runs the module's in-turn act.py assertions inside a fixture unit after US1's limits assertion is merged.
    open_questions: []
  US2:
    tests:
    - path: tests/test_289_us2_a_turn_cannot_choose_its_repository.py
      status: new
      disposition: add
      assertion: With ERGANE_TURN_DIR <ops>/turns/7, act.CGROUP pointed at a file naming ergane-operator-turn-7-0123abcd.service, act.login_home returning the test's HOME, and turn 7 running with that unit for a plate-solver event, status, pending and show read as 286 left them with ERGANE_OPERATOR_REPO=plate-solver, and every verb exits 1 with act refused turn 7 is for plate-solver, no runner call and an unchanged database, store and away-log when it is unset or ergane; ERGANE_TURN_DIR naming turns/8 or a turns/7 folder outside the ops folder, no turns row for that id and unit, and a done row each refuse every verb with its cause and nothing run; with ERGANE_TURN_DIR set, a missing cgroup file refuses every verb with cannot read and a cgroup naming a tmux scope or an ergane-worker service refuses with no turn unit, asserting only act.py's own words; inside the unit press, answer, run-row and defer refuse a --by other than daemon turn 7; ERGANE_OPERATOR_CHECKOUT set, ERGANE_VERIFICATION_DB_PATH set, or HOME other than login_home's folder refuse every verb naming the variable; with ERGANE_TURN_DIR unset and CGROUP at a missing path every verb behaves as spec 286's for ERGANE_OPERATOR_REPO or ergane and the file is never opened; a claim of an ergane event, an unknown event or a queued row with no repo_scope grant row defers a question as ergane; TURN_UNIT matches only a whole component of the exact unit form.
      decision: spec.md FR-006 to FR-009; docs/decisions.md D-101; Claude Code's permissions page, read 2026-12-12 (plan.md, Measured facts)
    - path: tests/test_282_us1_a_turn_acts_through_one_script.py
      status: existing
      disposition: replace
      assertion: A helper inside_turn writes a cgroup file naming ergane-operator-turn-9-0123abcd.service, points rig.act.CGROUP at it, replaces rig.act.login_home with one returning HOME, removes ERGANE_OPERATOR_CHECKOUT and ERGANE_VERIFICATION_DB_PATH, adds turns.py's SCHEMA to the rig's database with turn 9 running for the given claim, and sets ERGANE_TURN_DIR to the rig's turns/9; test_run_row_inside_turn_uses_its_own_claim_and_default_paths, test_defer_is_only_inside_a_turn_and_records_handled_id_and_reason, test_defer_cannot_abandon_an_escalation_the_bounds_answer, test_defer_requires_a_bounded_reason and the defer case of test_untrusted_log_fields_cannot_forge_lines_and_are_cut_to_400 call it and give --by daemon turn 9, the last putting its forged text, under 400 characters, in --reason, and each keeps its expectations; every other test is unchanged, and none opens the host's cgroup file.
      decision: spec.md FR-006, FR-007 and FR-009; constitution Principle II
    preserved_behavior:
    - Outside a turn act.py takes its repository from ERGANE_OPERATOR_REPO, or ergane, as 286 left it, never opens the cgroup file, and accepts any --by, a turn's name included, as 282 left it.
    - act.py imports only the standard library and never imports another operator script.
    - The path-flag refusals and the empty ERGANE_TURN_DIR refusal come first, as spec 282 left them.
    - Once 286 has landed, every assertion of tests/test_286_us5_turns_run_in_their_repository.py that runs act.py with ERGANE_TURN_DIR set runs inside a fixture turn unit whose row claims an event of the repository it names, with --by naming that turn, and keeps its expectations; that becomes a replace entry at the re-anchor (trap 1).
    - US1's tests/test_289_us1_each_repository_has_its_own_ordinary_turn.py and US5's tests/test_289_us5_a_node_cannot_change_whose_epic_it_is.py pass unedited.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_289_us2_a_turn_cannot_choose_its_repository.py tests/test_282_us1_a_turn_acts_through_one_script.py tests/test_286_us5_turns_run_in_their_repository.py tests/test_289_us1_each_repository_has_its_own_ordinary_turn.py tests/test_289_us5_a_node_cannot_change_whose_epic_it_is.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator, on Bryan''s word. After the one deploy, run the real-turn check through the launcher''s shape (plan: Operator steps after landing, release step 3): a scratch turn unit ergane-operator-turn-999999-0123abcd, started with systemd-run and claude -p under the deployed rendered settings, whose row claims an ergane event, runs act.py pending and is refused with act refused turn 999999 is for ergane while ERGANE_OPERATOR_REPO=plate-solver, and prints the pending ids with it unset; record whether Claude Code ran the same command with an ERGANE_OPERATOR_REPO or a PATH prefix. Then check the first real turn of each repository for any no turn unit refusal (release step 4).'
    writes:
    - operator/act.py
    - tests/test_289_us2_a_turn_cannot_choose_its_repository.py
    - tests/test_282_us1_a_turn_acts_through_one_script.py
    - tests/test_286_us5_turns_run_in_their_repository.py
    - specs/289-each-repository-acts-under-its-own-bounds-and-limits/artifacts/us2-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: operator/act.py
      other_spec: 289-each-repository-acts-under-its-own-bounds-and-limits
      other_story: US3
      disposition: merge_order
      reason: US3 adds the bounds checks to act.py's verbs after US2's acting_repo is merged.
    - path: tests/test_282_us1_a_turn_acts_through_one_script.py
      other_spec: 289-each-repository-acts-under-its-own-bounds-and-limits
      other_story: US3
      disposition: merge_order
      reason: US3 adds the bounds read to the module's press, answer and defer assertions after US2's inside_turn helper is merged.
    - path: tests/test_286_us5_turns_run_in_their_repository.py
      other_spec: 289-each-repository-acts-under-its-own-bounds-and-limits
      other_story: US3
      disposition: merge_order
      reason: US3 replaces the module's press and answer assertions after US2's in-turn assertions are merged.
    open_questions: []
  US3:
    tests:
    - path: tests/test_289_us3_a_turn_presses_and_answers_only_as_its_bounds_allow.py
      status: new
      disposition: add
      assertion: For a plate-solver turn bound as US2 binds it, plate-solver active at P on main with o/plate-solver recorded, and landed bounds granting only escalation_retry, press RETRY reads repos/o/plate-solver/contents/operator/bounds.yaml?ref=main then runs ergane build resolve RETRY with (plate-solver) in its log line, press KILL on a KILL-only escalation exits 1 naming escalation_buttons with no resolve, and answer exits 1 naming answer_spec_interpretation_questions; an ergane turn with o/ergane recorded and bounds granting escalation_buttons and the answer entry reads repos/o/ergane/contents/operator/bounds.yaml?ref=ergane-buildout once after every 282 check for RETRY, KILL-only KILL and answer, and acts as 282 left it, bounds with escalation_retry and no escalation_buttons run RETRY and refuse KILL naming escalation_buttons, and with no recorded GitHub repository press and answer exit 1 naming the missing record with no bounds read, no action and no call holding {owner}; a plate-solver turn pressing an ergane escalation, answering an ergane question or pressing an unknown-target escalation, and an ergane turn pressing a plate-solver one, exit 1 before any bounds read, and with Ergane's bounds granting everything and plate-solver's nothing no plate-solver action runs and no plate-solver call reads repos/o/ergane/; no recorded GitHub repository, a failed gh read as for a missing file, non-base64 or non-UTF-8 content, ${NOSUCH} and no active row each exit 1 with act refused and the cause, no action and no second read, and no call is a git command, a read of a file in P or a read of repos/o/ergane/; granted takes only a two-space - action name line with nothing after it inside allowed_unattended, blank and comment lines not ending the block and other column-0 lines ending it, and grants nothing for candidates, always_ask, deeper indentation, quotes, trailing comments or misspellings; a text with no version line at column 0, two, or a version other than 1 refuses every action for ergane and plate-solver alike; defer refuses an unresolved RETRY or KILL-only escalation with press it after one read when an entry allowing that choice is granted, defers when none is or the read fails, and defers a question, a resolved escalation and one offering neither with no read; turn.md holds the plan's two sentences in place of 286's observe-and-ask sentence and after its unavailable-bounds sentence, and a started turn's rendered turn.md keeps 287's 12 commands each matching one allow and no deny rule, no bare verb, and at most 6000 characters with a 128-character tree path; the README's Turns section holds the plan's four sentences after the run_granted_queued_row sentence and its deadline-lane sentence in place of 286's; LANDED_ERGANE_V1, Ergane's bounds pasted byte for byte from the base, is accepted and grants escalation_buttons, the answer entry and run_granted_queued_row, so RETRY, KILL-only KILL and an answer run, its escalation_retry variant runs RETRY and refuses KILL naming escalation_buttons, and the worktree's own operator/bounds.yaml is accepted with HOME under tmp_path; act.py's claim_repo and turns.py's agree on events of ergane, unknown and plate-solver, queued rows with and without a repo_scope grant row, and a claim naming neither.
      decision: spec.md FR-010 to FR-017; docs/decisions.md D-101, which records Bryan's answer that escalation_buttons allows both presses
    - path: tests/test_282_us1_a_turn_acts_through_one_script.py
      status: existing
      disposition: replace
      assertion: BOUNDS also grants escalation_buttons and answer_spec_interpretation_questions under allowed_unattended; test_press_runs_only_the_deployed_resolve_and_logs_it asserts exactly the bounds read of repos/o/ergane/contents/operator/bounds.yaml?ref=ergane-buildout then the resolve; test_choice_bound's passing case asserts the resolve is the last call with the choice, after one bounds read, its refusals still calling no runner; test_answer_is_one_stripped_argument_and_logs_first_200_characters asserts exactly the bounds read then the answer; test_defer_cannot_abandon_an_escalation_the_bounds_answer, inside US2's fixture unit, asserts one bounds read for an unresolved RETRY or KILL-offering escalation, refused with press it, and none for KILL_EPIC-only or resolved ones; test_away_log_failure_is_distinct_from_action_failure counts two runner calls; every other test, the run-row tests and US5's form of test_unknown_target_is_resolved_from_the_epics_own_repository included, is unchanged.
      decision: spec.md FR-010, FR-011 and FR-014; docs/decisions.md D-101, which supersedes 286's decision 9
    - path: tests/test_282_us2_a_turns_tools_are_closed.py
      status: existing
      disposition: preserve
      assertion: The template's allow and deny lists, its placeholders and the prompt's seven points and 287's phrases are unchanged, and the README phrases it pins hold.
      decision: spec.md FR-015
    - path: tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py
      status: existing
      disposition: preserve
      assertion: With US3's two sentences, turn.md still has exactly 12 full commands, each matching one allow rule and no deny rule, no act.py or rows.py verb outside a full command, and at most 6000 characters with a 128-character tree path.
      decision: spec.md FR-015
    preserved_behavior:
    - Spec 282's coded rules stay the ceiling, and every check spec 282 and 286 make comes before the bounds read.
    - Ergane's version-1 operator/bounds.yaml is accepted unchanged and grants every press, answer and queued row it grants today; the bounds format stays version 1, and no story writes any bounds file.
    - No table, column, index or schema version is added to operator.db.
    - No allow or deny rule of operator/turn-settings.json changes, and status, pending and show read no bounds.
    - Once 286 has landed, the 286 assertions plan.md names for US3 in tests/test_286_us5_turns_run_in_their_repository.py and tests/test_286_us6_ergane_operator_installs_a_repository.py become replace entries at the re-anchor, the latter with the replacement deadline-lane sentence plan.md gives word for word (trap 1); every other assertion of both passes unedited.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_289_us3_a_turn_presses_and_answers_only_as_its_bounds_allow.py tests/test_282_us1_a_turn_acts_through_one_script.py tests/test_286_us5_turns_run_in_their_repository.py tests/test_286_us6_ergane_operator_installs_a_repository.py tests/test_282_us2_a_turns_tools_are_closed.py tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py tests/test_289_us2_a_turn_cannot_choose_its_repository.py tests/test_289_us1_each_repository_has_its_own_ordinary_turn.py tests/test_289_us5_a_node_cannot_change_whose_epic_it_is.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator, on Bryan''s word. Before the deploy, record ergane''s GitHub repository and target with this spec''s rows.py repo (plan: Operator steps after landing, release step 1); Ergane''s bounds need no edit, since escalation_buttons allows both presses. After the deploy and once lanes are on, read the first real turn of each repository and check that each press and answer it attempted ran or was refused as its own repository''s bounds say (release step 4).'
    writes:
    - operator/act.py
    - operator/turn.md
    - operator/README.md
    - tests/test_289_us3_a_turn_presses_and_answers_only_as_its_bounds_allow.py
    - tests/test_282_us1_a_turn_acts_through_one_script.py
    - tests/test_286_us5_turns_run_in_their_repository.py
    - tests/test_286_us6_ergane_operator_installs_a_repository.py
    - specs/289-each-repository-acts-under-its-own-bounds-and-limits/artifacts/us3-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: operator/act.py
      other_spec: 289-each-repository-acts-under-its-own-bounds-and-limits
      other_story: US4
      disposition: merge_order
      reason: US4 moves run_row onto landed_bounds after US3's bounds read is merged.
    - path: tests/test_286_us5_turns_run_in_their_repository.py
      other_spec: 289-each-repository-acts-under-its-own-bounds-and-limits
      other_story: US4
      disposition: merge_order
      reason: US4 replaces the module's run-row assertions after US3's press and answer assertions are merged.
    open_questions: []
  US4:
    tests:
    - path: tests/test_289_us4_a_queued_row_runs_only_as_its_bounds_allow.py
      status: new
      disposition: add
      assertion: A plate-solver turn's run-row of its claimed plate-solver queued row, with o/plate-solver recorded and bounds granting run_granted_queued_row, runs as 282 runs it, its runner call carrying only extra_env and timeout, with @landing_tip from repos/o/plate-solver/branches/main, and without the entry exits 1 naming run_granted_queued_row with claim, row and ran marker unchanged; ergane and plate-solver turns refuse each other's rows before any bounds read; an ergane row with o/ergane recorded reads repos/o/ergane/contents/operator/bounds.yaml?ref=ergane-buildout and repos/o/ergane/branches/ergane-buildout, a comment line inside allowed_unattended before the entry still grants it, bounds with no version line refuse, and with no recorded GitHub repository run-row exits 1 naming the missing record before any gh read; rows.py queue writes a plate-solver grant's epic-condition row as its grant's, refuses its landing_tip_moved row and a --repo ergane row with exit 1 and no write, queues an ergane grant's row on either condition, and ROWS_SCHEMA_VERSION is still 3.
      decision: spec.md FR-018 and FR-019; docs/decisions.md D-101
    - path: tests/test_282_us1_a_turn_acts_through_one_script.py
      status: existing
      disposition: preserve
      assertion: Every run-row test passes unedited on the rig's recorded ergane identity; the refusal texts it asserts (bounds, read failed) are landed_bounds' own, and the call kinds keep their order.
      decision: spec.md FR-018
    - path: tests/test_282_us4_a_queued_action_runs_once.py
      status: existing
      disposition: preserve
      assertion: A queued row's prompt still carries the whole run-row command, and the queue lane's turns are unchanged.
      decision: spec.md FR-018
    preserved_behavior:
    - run-row keeps spec 282's order, marker, finish and refusals, runs every row through run in the Ergane checkout, and still refuses another repository's row for ergane.
    - rows.py's queue keeps 286's rules for ergane's grants, and its check of a named repository against the grant's.
    - No table, column, index or schema version is added to operator.db.
    - Once 286 has landed, the 286 assertions plan.md names for US4 in tests/test_286_us5_turns_run_in_their_repository.py and tests/test_286_us1_every_row_belongs_to_one_repository.py become replace entries at the re-anchor (trap 1); every other assertion of both passes unedited.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_289_us4_a_queued_row_runs_only_as_its_bounds_allow.py tests/test_282_us1_a_turn_acts_through_one_script.py tests/test_282_us4_a_queued_action_runs_once.py tests/test_286_us1_every_row_belongs_to_one_repository.py tests/test_286_us5_turns_run_in_their_repository.py tests/test_289_us3_a_turn_presses_and_answers_only_as_its_bounds_allow.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator, on Bryan''s word. The queue lane stays as Bryan has it; another repository''s queued rows run only once its bounds grant run_granted_queued_row in Bryan''s own pull request. Before rolling the worker back past this spec with the queue lane on, take the lane off until another repository''s queued rows have expired (plan: Upgrade and migration, Downgrade).'
    writes:
    - operator/act.py
    - operator/rows.py
    - tests/test_289_us4_a_queued_row_runs_only_as_its_bounds_allow.py
    - tests/test_286_us1_every_row_belongs_to_one_repository.py
    - tests/test_286_us5_turns_run_in_their_repository.py
    - specs/289-each-repository-acts-under-its-own-bounds-and-limits/artifacts/us4-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
  US5:
    tests:
    - path: tests/test_289_us5_a_node_cannot_change_whose_epic_it_is.py
      status: new
      disposition: add
      assertion: With plate-solver active at P and no target recorded and ergane's target T recorded, a wake records events of epics at P, P/ and T as plate-solver, plate-solver and ergane and records none for an epic at Q, counting its changes in skipped_other, an epic at P answered with the operator checkout's origin stays plate-solver's, and the wake's runner makes no git call; with no ergane target an epic elsewhere with the operator checkout's origin records no event, an epic with no target_repo and one at a path two active repositories record are unknown, and with no operator_repos table every target is spec 280's; rows.py repo records --github and --target in repo_identity with its away-log summary naming what is recorded, writes nothing and appends no line when unchanged, keeps recorded values when neither flag is given, refuses a malformed --github or a --target 286's checkout rule refuses with exit 2 and a target equal to another active repository's recorded path with exit 1, each with no write, and refuses either flag inside a turn with exit 2; ROWS_SCHEMA and ROWS_SCHEMA_VERSION are 286's, IDENTITY_SCHEMA creates repo_identity with slug, github, target, recorded_at and recorded_by, a schema-3 database gains it only from a repo that records an identity with every other table, row and the version row unchanged, and a refused one leaves no table; an ergane turn's press of an unknown-target escalation runs when epic_status's target_repo is T, T/ or T/., its first call the query and its last the resolve, none a git call, and exits 1 with no resolve when the path differs or is missing, ergane has no recorded target, or there is no repo_identity table.
      decision: spec.md FR-020 to FR-022; docs/decisions.md D-101, which records Bryan's answer that attribution comes from operator-recorded values
    - path: tests/test_282_us1_a_turn_acts_through_one_script.py
      status: existing
      disposition: replace
      assertion: The rig runs the rows module's IDENTITY_SCHEMA and records ergane with github o/ergane and target /declared/target; test_unknown_target_is_resolved_from_the_epics_own_repository presses for None and a trailing-slash target_repo, with the epic_status query first and the resolve last, and exits 1 with refused, no resolve and an unchanged state for a different target_repo, an unrecorded target, a failed query, a missing target_repo and bad JSON, no case running a git command; every other test is unchanged.
      decision: spec.md FR-022; docs/decisions.md D-101
    - path: tests/test_280_us1_a_wake_records_the_floor.py
      status: existing
      disposition: preserve
      assertion: Its databases have no operator_repos table, so the wake keeps spec 280's origin rule, its reads and its call order.
      decision: spec.md FR-021
    - path: tests/test_280_us2_a_change_becomes_an_event.py
      status: existing
      disposition: preserve
      assertion: Every target, count and event is as spec 280 left it on a database with no operator_repos table.
      decision: spec.md FR-021
    preserved_behavior:
    - A database with no operator_repos table keeps spec 280's attribution exactly, as 286 left it for that case.
    - ROWS_SCHEMA, ROWS_SCHEMA_VERSION 3, the wake's schema 2 and the turns schema 1 are unchanged; repo_identity is created only by rows.py repo recording an identity.
    - 286's repo without --github or --target behaves exactly as 286 left it, and repo stays refused inside a turn.
    - act.py imports only the standard library, and importing it loads no other operator script.
    - Once 286 has landed, the 286 assertions plan.md names for US5 in tests/test_286_us4_the_wake_records_each_repository.py become replace entries at the re-anchor (trap 1); its other assertions pass unedited.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_289_us5_a_node_cannot_change_whose_epic_it_is.py tests/test_282_us1_a_turn_acts_through_one_script.py tests/test_280_us1_a_wake_records_the_floor.py tests/test_280_us2_a_change_becomes_an_event.py tests/test_286_us4_the_wake_records_each_repository.py tests/test_286_us1_every_row_belongs_to_one_repository.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator, on Bryan''s word. Before the deploy, record ergane''s identity with this spec''s rows.py from a checkout of ergane-buildout at or after the last merge: rows.py repo --id ergane --checkout /home/tharpeboxadmin/code/ergane --landing-branch ergane-buildout --github bryantharpeorg/ergane --target <a running Ergane epic''s target_repo> (plan: Operator steps after landing, release step 1). After the deploy, the next wake''s events of a running Ergane epic carry target ergane; then resolve the open finding hardening/a-node-can-rewrite-its-targets-origin-and-change-whose-epic-the-operator-thinks-it-is by hand, citing the deployed build and those events (plan: The open finding).'
    writes:
    - operator/rows.py
    - operator/wake.py
    - operator/act.py
    - tests/test_289_us5_a_node_cannot_change_whose_epic_it_is.py
    - tests/test_282_us1_a_turn_acts_through_one_script.py
    - tests/test_286_us4_the_wake_records_each_repository.py
    - specs/289-each-repository-acts-under-its-own-bounds-and-limits/artifacts/us5-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: operator/act.py
      other_spec: 289-each-repository-acts-under-its-own-bounds-and-limits
      other_story: US2
      disposition: merge_order
      reason: US2 adds acting_repo to act.py's main after US5's check_target recovery is merged.
    - path: tests/test_282_us1_a_turn_acts_through_one_script.py
      other_spec: 289-each-repository-acts-under-its-own-bounds-and-limits
      other_story: US2
      disposition: merge_order
      reason: US2 adds its inside_turn helper to the module after US5's rig identity is merged.
    - path: operator/rows.py
      other_spec: 289-each-repository-acts-under-its-own-bounds-and-limits
      other_story: US4
      disposition: merge_order
      reason: US4 changes rows.py's queue after US5's repo flags are merged.
    open_questions: []
```
