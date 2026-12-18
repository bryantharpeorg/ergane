# Plan: Each repository acts under its own bounds and limits

## Reviewed source

Re-anchored on 2026-12-12 at `d196cd6c` (#1026), where every story of spec
286 is merged on `ergane-buildout`: US1 `467712f6`, US2 `7a29b069`, US3
`ba600704`, US4 `8281084b`, US5 `842b989f`, US6 `13521bf6`, US7 `857ea6d3`,
US8 `d196cd6c`, US9 `ba064f1f`, US10 `3f99d0ba`, US11 `71b80e2f` and US12
`fe19c0ce`. Every anchor below was a tree line at that revision, and every
claim about 286's code was checked against what its stories built and their
evidence files, not against 286's plan. Where the build differs from 286's
plan, the design below follows the build and says so. Recheck every anchor by
symbol at your assignment base; the line numbers are hints (trap 1).

Rebased for the ready flip on 2026-12-12 onto `2a573a7d` (#1031). Between
`d196cd6c` and that tip the buildout branch gained only spec 288's three
stories and the 286 and 288 mark-landed commits. No `operator/` file
changed. Two anchors this plan cites moved and are updated:
`EpicWorkflow.epic_status` (`factory/workgraph/workflow.py:1226`) and
`escalation_timeout_s` (`factory/verify/models.py:1471`). Every other cited
line read as it did.

Re-anchored on 2026-12-18 at `da9e7846` (#1040), after spec 291 landed
(#1035, #1036 and #1037, marked landed at `8953a413`). 291 added ten lines,
its `SAFE_GIT_ENV` literal and comment, near the top of `operator/act.py`,
`operator/wake.py` and `operator/session-brief.py`, so every cited line below
them moved down by ten. It added the same literal to
`operator/session-hook.py`, which this plan cites only at that literal, and
it changed `factory/verify/gates.py`, `factory/workgraph/adapter.py`,
`factory/workgraph/worktree.py` and `factory/verify/diffcheck.py`, among
other `factory/` files this plan does not cite, whose cited lines moved with
it. `operator/rows.py`, `operator/turns.py`,
`operator/README.md` and every test module this plan cited at `2a573a7d` did
not change; 291 added
`tests/test_291_us3_the_operator_scripts_git_runs_no_planted_fsmonitor_or_hook.py`,
which pins the runners US2 to US6 write (Tests that pin). Every anchor below
is now a tree line at `da9e7846`, and each fact 291 changed is restated where
it is cited.

**Today's code this spec changes**, 286's included

`operator/turns.py`
- `CAP_HOUR` and `CAP_DAY` (`operator/turns.py:31`), 6 and 60; `USAGE_CEILING` (`operator/turns.py:32`), 50; `MAX_TURNS_PER_CLAIM` (`operator/turns.py:33`), 2; `LANES` (`operator/turns.py:35`); `SCHEMA_VERSION` (`operator/turns.py:39`), 1
- `operator/turns.py:97` — `has_table`; `operator/turns.py:101` — `row_repo`, 286's: a queued row is its grant's, a grant or work row is its `repo_scope` row's, and `ergane` when there is none; `operator/turns.py:155` — `due_rows`, which makes a pending queued row due only on an event whose target is its grant's repository or `unknown` (`operator/turns.py:179`)
- `operator/turns.py:194` — `TurnWake`; `operator/turns.py:211` — `TurnWake.hold`, which cuts a reason to 80 characters; `operator/turns.py:249` — `TurnWake.claim_repo`, 286's rule for a turn's repository, landed as a method rather than a module function: an event's target with `unknown` read as `ergane`, else `row_repo(self.conn, "queue", claim_id)`, checking no table first; `operator/turns.py:317` — `TurnWake.candidates`, which holds an event of a repository with no active row with `held: repository <slug> is not active`; `operator/turns.py:434` — `TurnWake.usage`, which reuses a reading for 600 seconds
- `operator/turns.py:453` — `TurnWake.ordinary_hold`, which holds with `held: an ordinary turn is running` while any ordinary turn is starting or running, then with `held: cap 6/h` or `held: cap 60/24h`, both labels written as literals, over every ordinary turn on the host that did not note `never started`, and only then reads the usage, `held: usage <n>%` or `held: usage unreadable`
- `operator/turns.py:469` — `TurnWake.start_turn`, whose unit is `ergane-operator-turn-<turn_id>-<first 8 characters of a uuid4>` (`operator/turns.py:476`), and which runs another repository's unit with `--working-directory <its checkout>` and, after `ERGANE_TURN_DIR`, `--setenv ERGANE_OPERATOR_REPO=<slug>` (`operator/turns.py:533`); `operator/turns.py:262` — `TurnWake.reap`, which reads a turn's repository through `TurnWake.claim_repo` as `start_turn` does
- `operator/turns.py:554` — `act_on`: the deadline pass, the ordinary pass behind `ordinary_hold`, then the queue pass behind `ordinary_hold`

`operator/act.py`
- `OPS` (`operator/act.py:37`), `DEFAULT_DB` (`operator/act.py:38`), `STORE` (`operator/act.py:40`), `TEMPORAL` (`operator/act.py:42`), `CHECKOUT` (`operator/act.py:43`), `QUEUE_BOUND` (`operator/act.py:48`), and 286's `REPO` (`operator/act.py:49`), `os.environ.get("ERGANE_OPERATOR_REPO") or "ergane"`
- `operator/act.py:62` — `filled_bounds`, 286's copy of the brief's placeholder rule; `operator/act.py:81` — `run`, every command with `cwd=CHECKOUT` and the environment `{**os.environ, **(extra_env or {}), **SAFE_GIT_ENV}`, spec 291's `SAFE_GIT_ENV` (`operator/act.py:28`) last; `operator/act.py:106` — `parser`; `operator/act.py:129` — `read_db`
- `operator/act.py:146` — `unresolved`, `operator/act.py:155` — `event_target` and `operator/act.py:164` — `read_command`
- `operator/act.py:196` — `check_target`, which accepts an `ergane` target, refuses any other but `unknown` with `the epic is not Ergane's`, and recovers `unknown` by comparing the epic's `target_repo` origin with the checkout's, loading `operator/wake.py` lazily for `normalize_remote`
- `operator/act.py:227` — `append_log`, whose line carries ` (<slug>)` for a `REPO` other than `ergane`; `operator/act.py:256` — `floor_action`: press keeps RETRY while it is offered and KILL only when it is not; answer needs a `question_new` event targeting `ergane`; neither reads a bounds file
- `operator/act.py:307` — `defer`: for `ergane` it refuses an unresolved escalation offering RETRY or KILL with `the bounds answer this escalation: press it`, the resolution checked before the choices are parsed; for another repository 286 skips that refusal and instead refuses an escalation whose `escalation_pending` event's target is not that repository, an escalation with no such event, and an id the store holds as neither escalation nor question, deferring a question with no target check
- `operator/act.py:370` — `run_row`, which refuses a queued row whose grant's `repo_scope` row names a repository other than `ergane` (`queued row <id> belongs to <repo>`), reads `repos/{owner}/{repo}/contents/operator/bounds.yaml?ref=ergane-buildout` through `gh api` in the checkout, applies `filled_bounds`, finds `- action: run_granted_queued_row` under `allowed_unattended:` by a line scan in which any line at column 0 ends the block, and reads `@landing_tip` from `repos/{owner}/{repo}/branches/ergane-buildout`
- `operator/act.py:466` — `main`, which refuses path flags inside a turn and requires `ERGANE_TURN_DIR` to be non-empty when set; then, for a `REPO` other than `ergane`, refuses every verb when `--db` holds no active `operator_repos` row for it (`repository <slug> is not active`) and refuses `press`, `answer` and `run-row` with `turns for <slug> observe and ask` before any store read; refuses a `run-row` `--by` other than `daemon turn <the turn folder's name>`; and maps `Refused` to exit 1

`operator/rows.py`
- `ROWS_SCHEMA_VERSION` (`operator/rows.py:35`), 3, and `ROWS_SCHEMA` (`operator/rows.py:36`), which holds 286's `operator_repos` (`slug`, `checkout`, `landing_branch`, `state`, `added_at`, `added_by`, `closed_at`), its partial unique index on an active checkout, and `repo_scope` (`kind`, `row_id`, `repo`); `operator/rows.py:156` — `open_rows`, which migrates versions 1 and 2 to 3; `operator/rows.py:311` — `parser`, where `repo` requires `--checkout` and `--landing-branch`; `operator/rows.py:681` — `write_row`
- `operator/rows.py:217` — `repo_checkout`, 286's path rule as an `argparse` type, so a refusal exits 2: absolute, fullmatching `(/[A-Za-z0-9._-]+)+` with no `.` or `..` part, neither `HOME` nor a folder above it, every path refused while `HOME` is unset or empty
- `operator/rows.py:410` — `record_repo`: an active row whose checkout and branch are unchanged returns before any write (`operator/rows.py:418`), so nothing is written and no line appended; a checkout another active repository holds is `checkout <path> belongs to active repository <slug>`, exit 1; its away-log summary is `<checkout> lands on <branch>`; `close-repo` refuses `ergane`
- `operator/rows.py:456` — `resolve_repo`, which inside a turn takes `ERGANE_OPERATOR_REPO`, or `ergane`; `operator/rows.py:890` — `main`, which refuses `repo` and `close-repo` inside a turn with exit 2
- `operator/rows.py:484` — `command_repo`, whose `queue` branch checks a named repository against the grant's with `existing_repo` (`grant <id> belongs to <repo>`, exit 1) and then refuses every grant that is not `ergane`'s with `queued actions run only for ergane; <repo>'s turns observe and ask` (`operator/rows.py:499`), exit 1; there is no separate refusal of a named repository other than `ergane`

`operator/wake.py`
- `operator/wake.py:272` — `CliSources.remote_url`, which reads `git -C <path> remote get-url origin`; `operator/wake.py:335` — `normalize_remote`; `operator/wake.py:517` — `resolve_targets`, 286's `resolve_targets(sources, base, current, repos=())`: `repos` holds `(slug, checkout)` pairs and the `ergane` row is skipped; an epic's `target_repo` origin is matched first against the operator checkout's (`ergane`), then against exactly one active repository's checkout origin (that slug) or two (`unknown`); any other readable origin is `other`, and an unreadable one, or an unreadable operator checkout origin, is `unknown`
- `operator/wake.py:562` — `wake`, which takes the snapshot inside its transaction (`operator/wake.py:574`), records an `unavailable: <source>: <message>` outcome with no snapshot and no classification when a source fails, reads its base as the last `ok` wake with a snapshot (`operator/wake.py:584`), and only then reads `operator_repos`' active rows, passing `repos=()` when the table is missing (`operator/wake.py:590`); `operator/wake.py:406` — `classify`, which records `escalation_pending` only for an escalation missing from the base (`operator/wake.py:433`) and gives `landing_tip_moved` the target `ergane` (`operator/wake.py:489`); `operator/wake.py:621` — `main`, which calls `turns.act_on`, and so reaps and starts turns, only after an `ok` wake (`operator/wake.py:659`)

`operator/session-brief.py`
- `operator/session-brief.py:143` — `run`, `run(argv, timeout=20, env_script=False, cwd=None)`, which since spec 291 passes `env={**os.environ, **SAFE_GIT_ENV}`, so every read inherits the brief's environment with `core.fsmonitor` and `core.hooksPath` pinned, runs in `CHECKOUT` unless given `cwd`, and, since 286's US11, refuses with `no Ergane checkout` while `HAS_CHECKOUT` is false and either no `cwd` is given or `env_script` is set (`operator/session-brief.py:145`); `operator/session-brief.py:178` — `section`; `operator/session-brief.py:199` — `repo_cwd`, which passes `cwd=<the repository's checkout>` when there is no Ergane checkout or the repository's checkout is not `CHECKOUT`
- `operator/session-brief.py:221` — `filled_bounds`; `operator/session-brief.py:240` — `bounds`, which for a repository other than `ergane` reads `git show origin/<REPO_BRANCH>:operator/bounds.yaml` through `repo_cwd`, in that repository's checkout, with no working-copy fallback, under the origin line `As landed on origin/<REPO_BRANCH>. Bryan's file; never edit it. Propose changes as asks.`, runs `filled_bounds` over the whole text and drops the lines that begin `#`
- `operator/session-brief.py:337` — `fit_wake`; `operator/session-brief.py:375` — `wake_lines`, whose `Last wake` line prints the last wake's outcome, cut to 200 characters (`operator/session-brief.py:386`), for every outcome, an unavailable one included
- `operator/session-brief.py:498` — `rows_reader`, the brief's one read-only connection, which yields `None` when `operator.db` is missing or has no `asks` table; `operator/session-brief.py:1321` — `repo_row`, 286's read of one active `operator_repos` row on it; `operator/session-brief.py:1357` — `main`, which sets `HAS_CHECKOUT` from `--checkout` and lets a repository other than `ergane` build its brief with no Ergane checkout (286's US11)

`operator/turn.md` is 286's template, 4,115 characters with 12 `{tree}`s, and
holds 286's two sentences on another repository's turns as one paragraph
directly after the ordinary-turn paragraph. `operator/README.md`'s `## Turns`
(`operator/README.md:94`) holds spec 282's sentence `` The
`run_granted_queued_row` bound must land in `bounds.yaml` before the `queue`
lane can run anything. `` (`operator/README.md:105`), and its lane paragraph
holds, in this order, spec 282's `Deadline turns have a 10-minute hard limit
and bypass usage and concurrency caps.` (`operator/README.md:114`), 286's
sentence beginning `An escalation or near-expiry question of another
repository Ergane builds` (`operator/README.md:116`) and spec 282's `Ordinary
turns run one at a time, for at most 30 minutes, capped at 6 an hour and 60 a
day; they wait when weekly usage is 50% or higher, or unreadable.`
(`operator/README.md:117`).
`tests/test_286_us6_ergane_operator_installs_a_repository.py:827` — `test_readme_repositories_section_and_turns_sentences_follow_the_plan`
pins the hard-limit sentence directly followed by 286's (Tests that pin), and
`tests/test_282_us2_a_turns_tools_are_closed.py:300` — `test_readme_names_the_files_and_reserves_lane_installation_for_the_operator`
pins eight other phrases of the section, which no story changes. The README's
`## Rows` (`operator/README.md:44`) ends a paragraph with 286's `` Queued
actions and `import-packet` remain Ergane's; imports add no scope rows. ``
(`operator/README.md:80`), which no test pins and which US4 makes untrue.

`operator/bounds.yaml` (4,517 bytes, version 1) grants `observe`,
`escalation_buttons`, `answer_spec_interpretation_questions`,
`run_granted_queued_row`, `keep_records` and `mark_spec_landed` under
`allowed_unattended`, and lists `Anything on plate-solver's floor; never write
its packet` under `always_ask`. It holds no `$`. No story writes it.

**Spec 286's other pieces this spec relies on**
- **286 US6**: `ergane operator install` records a repository by running `rows.py repo --id <slug> --checkout <root> --landing-branch <branch>`, with neither of US5's new flags (`factory/cli/operator_hooks.py:658`), and its hooks pass another repository's brief `--checkout <the Ergane checkout>` only when the install manifest names one (`factory/cli/operator_hooks.py:460` — `_desired`).
- **286 US9**: `factory/verify/diffcheck.py:435` — `operator_bounds_violations` refuses any node diff that touches `operator/bounds.yaml`, which is why no story here writes one.
- **286 US11**: another repository's brief and hooks run with no Ergane checkout; install then warns that the brief will show that repository's floor, findings and specs as unavailable (`UNAVAILABLE`, `factory/cli/operator_hooks.py:62`), and the Bounds section is still read, in that repository's checkout.
- **286's plate-solver move**: its steps 4 to 8 wait until this spec lands.

**Tests that pin what this spec changes.** Found at `d196cd6c` with `git grep`
of the hold texts, the bounds reads, the origin reads, the `act.py` and
`rows.py` refusals, the `in_turn` and `ERGANE_TURN_DIR` uses and the
`turn.md` and README sentences in `tests/`, and by sweeping every 286 module
for the cases trap 1 names. Re-swept on 2026-12-18 at `da9e7846`: spec 291
changed no test module named below, and added
`tests/test_291_us3_the_operator_scripts_git_runs_no_planted_fsmonitor_or_hook.py`,
which pins `act.run`'s and the brief's `run`'s environment without
`fixed_env`, the wake's `run_read`, exactly one module-level `SAFE_GIT_ENV`
literal in each operator script and their standard-library imports. US2,
US3, US4 and US5 write `act.py`, US5 `wake.py`, and US6 the brief, so each of
those five stories preserves that module unedited and runs it: FR-024 and
US6-S2 keep `SAFE_GIT_ENV` last on the path without `fixed_env`, and the
`import pwd` US2 and US6 add is standard library. Trap 6 holds each story to it. This spec's own new
modules do not exist when the record is checked, so the record takes them as
`new`; every landed test named below is an `existing` record entry.
- **US1**: no 282 test changes. The 282 hold tests hold only `ergane` candidates against `ergane` turns, so each passes unedited: `tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py:290` — `test_caps_hold_ordinary_but_never_deadlines_and_later_release`, `tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py:262` — `test_deadlines_bypass_a_running_ordinary_turn_and_judgment_waits_then_runs` and `tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py:308` — `test_usage_ceiling_and_unreadable_readings_are_cached_then_refreshed`, and 282 US4's queue-lane tests: the history rows `Rig.history` writes claim `history-<n>`, which names no event, and `claim_repo` counts such a turn as `ergane`'s. **From 286**, `tests/test_286_us5_turns_run_in_their_repository.py:274` — `test_foreign_deadlines_bypass_shared_ordinary_holds_without_usage` asserts that, with an ordinary `ergane` turn running or six ordinary turns started in the last hour by `Rig.history`, a `plate-solver` `node_failed` event is held with `held: an ordinary turn is running` or `held: cap 6/h`, and that no usage is read. It becomes: with an ordinary `plate-solver` turn running, or six ordinary turns in the last hour whose claim is a `plate-solver` event, a second `plate-solver` `node_failed` event is held with that reason followed by ` (plate-solver)` and no usage is read; with the running turn or the six turns `ergane`'s, that event starts its ordinary turn after exactly one usage read; and in every case the `plate-solver` deadline event starts its deadline turn, reading no usage. Every 286 and 282 test starts at most two deadline turns at once for one repository, so `DEADLINE_SLOTS` holds none of them: `tests/test_286_us5_turns_run_in_their_repository.py:108` — `test_unknown_escalation_uses_home_settings_environment_and_prompt` starts two that count as `ergane`'s, an `unknown` escalation's included; `tests/test_286_us5_turns_run_in_their_repository.py:45` — `test_deadline_events_start_only_for_home_and_active_repositories` one for each of two repositories; `tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py:492` — `test_candidates_filter_targets_age_pending_and_finished_or_live_claims` one deadline and one ordinary turn; and `tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py:528` — `test_each_deadline_starts_before_the_oldest_ordinary_candidate` two. In `tests/test_286_us6_ergane_operator_installs_a_repository.py:827` — `test_readme_repositories_section_and_turns_sentences_follow_the_plan`, the local `deadline`, the hard-limit sentence US1 replaces, becomes US1's sentence, so the assertion finds 286's `DEADLINE_SENTENCE` directly after it; US4 later replaces that sentence itself.
- **US2**: in `tests/test_282_us1_a_turn_acts_through_one_script.py`, the five tests that set `ERGANE_TURN_DIR` and would otherwise open the host's `/proc/self/cgroup`. Four of them expect the verb to run, which fail-closed refuses outside a turn unit; `test_defer_requires_a_bounded_reason` and the first, refused call of `test_run_row_inside_turn_uses_its_own_claim_and_default_paths` exit 1 either way, and are listed because they would read the host's cgroup (trap 5), not because they reach the verb: `tests/test_282_us1_a_turn_acts_through_one_script.py:455` — `test_run_row_inside_turn_uses_its_own_claim_and_default_paths`, `tests/test_282_us1_a_turn_acts_through_one_script.py:467` — `test_defer_is_only_inside_a_turn_and_records_handled_id_and_reason`, `tests/test_282_us1_a_turn_acts_through_one_script.py:485` — `test_defer_cannot_abandon_an_escalation_the_bounds_answer`, `tests/test_282_us1_a_turn_acts_through_one_script.py:503` — `test_defer_requires_a_bounded_reason` and `tests/test_282_us1_a_turn_acts_through_one_script.py:511` — `test_untrusted_log_fields_cannot_forge_lines_and_are_cut_to_400` (its `defer` case). Each runs inside a fixture turn unit (US2 design, "The landed tests"), with `--by "daemon turn 9"`, and keeps its expectations; the `defer` case of the last puts its forged text in `--reason`, since inside a unit `--by` must name the turn, and that reason, at most 400 characters so the reason check passes, must still carry the log line past 400 characters, so `len(text) == 401` holds. `test_every_verb_refuses_all_path_spellings_inside_turn` and `test_an_empty_turn_variable_cannot_bypass_the_path_guard` pass unedited: their refusals come before the cgroup is read. **From 286**, in `tests/test_286_us5_turns_run_in_their_repository.py`, the three tests that run `act.py` with `ERGANE_TURN_DIR` set, each through the module's `in_turn` helper with `--by X`: `tests/test_286_us5_turns_run_in_their_repository.py:180` — `test_other_repository_defers_and_logs_without_pressing`, `tests/test_286_us5_turns_run_in_their_repository.py:202` — `test_other_repository_deferral_requires_its_recorded_escalation_or_a_question` and `tests/test_286_us5_turns_run_in_their_repository.py:418` — `test_foreign_deferral_adds_no_choices_or_resolution_refusal`. Each runs inside a fixture turn unit through US2's `inside_turn`, with `--by "daemon turn 9"`, and keeps every expectation. The turn row's claim is a `plate-solver` queued row inserted with SQL, whose grant has a `repo_scope` row naming `plate-solver` (trap 16), never an event: those tests run `UPDATE events SET target=…` and `DELETE FROM events` over every event, which would change an event claim's repository and turn the refusal they assert into `turn 9 is for ergane`. FR-024 is US2's too, so `run_row`'s two `gh` reads gain `fixed_env` here: `tests/test_282_us1_a_turn_acts_through_one_script.py:565` — `test_runner_uses_a_fixed_wrapper_with_positional_argv_and_updates_env` passes unedited, since `fixed_env` is a new keyword, and every run-row test of the 282 US1 and 286 US5 modules, `test_run_row_rejects_unavailable_bounds_before_running_anything` and `test_run_row_accepts_filled_ops_placeholder` included, passes unedited, since each classifies calls by `argv` and asserts the keywords of the row's own call only. Those reads call `gh_env()`, and with it `login_home()`, which in the gate's sandbox and the builder's raises for want of a password database (Measured facts, trap 5), so they pass unedited only because the module's `rig` fixture (`tests/test_282_us1_a_turn_acts_through_one_script.py:95` — `rig`) now sets `login_home` on the `act.py` it loads to a function returning `tmp_path / "home"`. Measured under the gate's mounts with that read simulated, 37 cases fail without it and none with it: in the 282 US1 module `test_run_row_checks_in_order_marks_before_start_and_finishes_for_real`, `test_row_failures_are_finished_and_logged_without_retry` (5 cases), `test_lost_finish_is_not_run_a_second_time`, `test_marker_creation_failure_runs_nothing_and_keeps_claim`, `test_run_row_inside_turn_uses_its_own_claim_and_default_paths` and 17 cases of `test_run_row_refusals_leave_claim_and_row_untouched`, every one that reaches a `gh` read; in the 286 US5 module `test_run_row_rejects_unavailable_bounds_before_running_anything` (8 cases) and `test_run_row_accepts_filled_ops_placeholder` (3 cases), through `act_rig`, which runs the rig's own body. 286 US5's `act_repository` (`tests/test_286_us5_turns_run_in_their_repository.py:152` — `act_repository`) reloads `act.py` at :156 and so drops the replacement; US2 makes it set the same one on the module it loads, so every 286 US5 test that calls it, US3's and US4's replacements included, gets it. `test_both_placeholder_rules_agree_on_values_errors_and_source_order` also loads `act.py`, at :440, but calls only `filled_bounds`, so it needs none.
- **US3**: in `tests/test_282_us1_a_turn_acts_through_one_script.py`, the module constant `BOUNDS` (`tests/test_282_us1_a_turn_acts_through_one_script.py:27`), which gains `escalation_buttons` and `answer_spec_interpretation_questions`, and `tests/test_282_us1_a_turn_acts_through_one_script.py:123` — `test_press_runs_only_the_deployed_resolve_and_logs_it`, `tests/test_282_us1_a_turn_acts_through_one_script.py:151` — `test_choice_bound` (its passing case only), `tests/test_282_us1_a_turn_acts_through_one_script.py:220` — `test_answer_is_one_stripped_argument_and_logs_first_200_characters`, `test_defer_cannot_abandon_an_escalation_the_bounds_answer` and `tests/test_282_us1_a_turn_acts_through_one_script.py:540` — `test_away_log_failure_is_distinct_from_action_failure`, each of which counts or lists runner calls that now hold one bounds read. Every other test in the module passes unedited: each refusal comes before the bounds read (trap 10); `test_unknown_target_is_resolved_from_the_epics_own_repository`, as US5 leaves it, asserts its first and last calls only; the run-row tests classify calls by kind; and `test_reads_quote_database_uri_metacharacters` presses through a database path holding `?` and `#`, which `recorded_identity` reads through `read_db` as every other read does. **From 286**, in `tests/test_286_us5_turns_run_in_their_repository.py`: `tests/test_286_us5_turns_run_in_their_repository.py:169` — `test_other_repository_cannot_act_or_read_the_store` is parametrized over `press`, `answer` and `run-row` with `ERGANE_OPERATOR_REPO=plate-solver` outside a turn, and asserts `turns for plate-solver observe and ask`, no store read (its `stored` replaced by a failure and the store unlinked) and no runner call. Its `press` and `answer` cases become: for an escalation and a question whose events target `plate-solver`, with no GitHub repository recorded for `plate-solver`, each exits 1 naming the missing record, calls no runner, and leaves the database, the store and the away-log unchanged; the store is read, since the target and choice checks come first. Its `run-row` case is US4's. `tests/test_286_us5_turns_run_in_their_repository.py:430` — `test_home_press_and_answer_never_read_bounds` becomes: an `ergane` `press` and `answer`, with `o/ergane` recorded by the rig, each read `repos/o/ergane/contents/operator/bounds.yaml?ref=ergane-buildout` once, last before the action, through `filled_bounds`. `test_other_repository_defers_and_logs_without_pressing` and `test_foreign_deferral_adds_no_choices_or_resolution_refusal` pass as US2 leaves them: with nothing recorded for `plate-solver`, the bounds read refuses before any runner call, so `defer` records the deferral and calls no runner, and a resolved escalation is deferred before its unreadable choices are parsed. Every test named here reaches `gh_env()` through the rig's `act.py` or `act_repository`'s, whose `login_home` US2 replaced, so none reads the password database.
- **US4**: `tests/test_282_us1_a_turn_acts_through_one_script.py:333` — `test_run_row_refusals_leave_claim_and_row_untouched` asserts refusal texts `landed_bounds` keeps (`bounds`, `read failed`), and the rig records `ergane`'s GitHub repository from US5 on, so no 282 test changes. **From 286**, in `tests/test_286_us5_turns_run_in_their_repository.py`: the `run-row` case of `test_other_repository_cannot_act_or_read_the_store` becomes: a `plate-solver` queued row, inserted with SQL with a `repo_scope` row for its grant, with no GitHub repository recorded for `plate-solver`, exits 1 naming the missing record before any `gh` read, with the claim, the row and the ran marker unchanged. `tests/test_286_us5_turns_run_in_their_repository.py:223` — `test_home_refuses_a_sql_inserted_foreign_queued_row` passes unedited: `queued row q1 belongs to plate-solver` is the refusal US4 keeps, now for every repository. `tests/test_286_us5_turns_run_in_their_repository.py:242` — `test_run_row_rejects_unavailable_bounds_before_running_anything` and `tests/test_286_us5_turns_run_in_their_repository.py:260` — `test_run_row_accepts_filled_ops_placeholder` pass unedited: they build their rig with 282 US1's `rig`, which records `o/ergane` from US5 on, run `run-row` outside a turn, and assert `landed bounds unavailable:` and the runs `landed_bounds` keeps. In `tests/test_286_us1_every_row_belongs_to_one_repository.py:403` — `test_queue_uses_its_grant_without_scope_and_only_ergane_may_queue`, the refusals of the `plate-solver` grant's `ps-queue` and `ps-explicit` rows with `queued actions run only for ergane; plate-solver's turns observe and ask` become: both rows are written as the grant's, with no `repo_scope` row, their condition holding no `landing_tip_moved`; its refusals of `wrong-home` and `wrong-ps`, a named repository other than the grant's, are kept. Since review 6 US4 also writes the `turn.md` and README sentences, so two more replacements are US4's: `tests/test_286_us5_turns_run_in_their_repository.py:482` — `test_prompt_adds_the_two_exact_sentences_in_one_paragraph`, which pins 286's two `turn.md` sentences as the one paragraph after the ordinary-turn paragraph, becomes: that paragraph is US4's first sentence, 286's sentence beginning `When the brief shows the bounds as unavailable`, and US4's second sentence, joined by single spaces; and in `tests/test_286_us6_ergane_operator_installs_a_repository.py:827` — `test_readme_repositories_section_and_turns_sentences_follow_the_plan`, `DEADLINE_SENTENCE` becomes US4's deadline-lane sentence, word for word, still asserted directly after US1's hard-limit sentence. Between US3's merge and US4's, two of 286's sentences, `turn.md`'s first and the README sentence `DEADLINE_SENTENCE` pins, are false in the narrow direction: they say another repository's turn presses nothing, and a turn that defers as they say, for an escalation its bounds grant the press for, is refused with `press it`. No repository but `ergane` is installed before every story lands and deploys, so no turn meets them (US4 design, "`operator/README.md`'s `## Turns`").
- **US5**: in `tests/test_282_us1_a_turn_acts_through_one_script.py`, the `rig` fixture (`tests/test_282_us1_a_turn_acts_through_one_script.py:95` — `rig`), which records `ergane`'s identity, and `tests/test_282_us1_a_turn_acts_through_one_script.py:182` — `test_unknown_target_is_resolved_from_the_epics_own_repository`, whose origin reads are gone (US5 design, "The landed tests"). `tests/test_280_us1_a_wake_records_the_floor.py` and `tests/test_280_us2_a_change_becomes_an_event.py` pass unedited: their databases have no `operator_repos` table, so the wake keeps spec 280's rule. **From 286**, `tests/test_286_us4_the_wake_records_each_repository.py`, swept for every wake-produced target: two tests run the wake on a database with an `operator_repos` table and attribute an epic by origin. `tests/test_286_us4_the_wake_records_each_repository.py:243` — `test_epic_events_match_active_origins_and_keep_home_precedence` records an `ergane` row with no target, so its wake would open the identity gap; it becomes: with `ergane`'s target recorded before the first wake, an epic at plate-solver's checkout is `plate-solver`'s whatever its origin, an epic at `ergane`'s recorded target is `ergane`'s, an epic at an unrecorded path, a closed repository's checkout or the operator checkout records no event, its changes counted in `skipped_other`, an epic at a path two active repositories record and one with no `target_repo` are `unknown`, and no wake makes a `git` call. `tests/test_286_us4_the_wake_records_each_repository.py:287` — `test_deadline_events_keep_the_deadline_lane_label_for_every_target` becomes: with an active `ergane` row whose target is recorded, the escalation and question of an epic at that target, at plate-solver's checkout, or with no `target_repo` record `ergane`, `plate-solver` or `unknown`, and each deadline-class event records `start a deadline turn`. `tests/test_286_us4_the_wake_records_each_repository.py:306` — `test_ended_epics_use_the_previous_snapshot_origin_and_landing_moves_stay_home` passes unedited: its epic's `target_repo` is plate-solver's checkout, which the path rule gives `plate-solver`, and `landing_tip_moved` stays `ergane`'s. `tests/test_286_us4_the_wake_records_each_repository.py:319` — `test_without_operator_repos_the_recorded_sources_keep_280_targets_counts_and_events` and `tests/test_286_us4_the_wake_records_each_repository.py:227` — `test_the_next_wake_migrates_schema_one_before_appending_its_record` pass unedited: their databases have no `operator_repos` table.
- **US6**: no landed test pins the Bounds section of another repository's brief but 286's own, and the new `Skipped` line appears only when a wake of the last 24 hours skipped something: every landed brief fixture's wakes have `skipped_other` 0 by the column's default (`tests/test_280_us3_the_brief_shows_the_wake.py`, the Wake-section tests of `tests/test_286_us4_the_wake_records_each_repository.py`, 286 US11's fixture and the brief test of `tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py`), or a `wakes` table with no such column (`tests/test_285_us4_the_brief_fits_the_hook_and_warns.py:566` — `wake_database`, and 286 US2's fixture), so they pass unedited. **From 286**, in `tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py`: `tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py:276` — `test_repository_reads_and_all_commands_name_their_folder`, whose expected calls hold `git show origin/main:operator/bounds.yaml` in P, whose text holds `As landed on origin/main.`, and whose last block shows the section unavailable when that read fails even with a working copy in P; and the `plate-solver` cases of `tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py:336` — `test_bounds_fill_both_names_from_the_environment_before_comparison`, `tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py:367` — `test_whole_bounds_validation_precedes_comments_home_and_fallback` and `tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py:603` — `test_missing_home_prevents_the_ops_fallback`, whose text that read served. They become: plate-solver's identity is recorded with `--github o/plate-solver`; its Bounds read is `gh api repos/o/plate-solver/contents/operator/bounds.yaml?ref=main --jq .content` in the Ergane checkout, with `fixed_env` as its only keyword; the section says `As landed on main in o/plate-solver on GitHub.`; it is unavailable when the read fails, whatever P holds; and the placeholder cases are served as base64 through that read. The fixture's stub of `run` (`tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py:118` — `Fixture.run`) takes `**kwargs`, so it needs no new keyword, but its catch-all for `argv[:2] == ["gh", "api"]` answers every `gh api` call with `12345678abcdef`, which is not base64, so the Bounds section would show `unavailable`. It gains one branch before that catch-all: a third argument ending `/contents/operator/bounds.yaml?ref=main` raises `RuntimeError(self.bounds_error)` when `bounds_error` is set, and otherwise returns base64 of `self.landed`. plate-solver's identity is recorded in those four tests only, right after `fixture.register()` and before the test sets or unsets `HOME`: 286's `repo_checkout` refuses every path while `HOME` is unset, and the tests at :367 and :603 unset it. It is never recorded in `Fixture.register()` (`tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py:113` — `Fixture.register`), which `test_non_main_repository_tip_includes_the_promotion_branch` also calls, and whose exact list of two `gh api` calls a third, the bounds read, would break. Every `ergane` case is unchanged. `test_non_main_repository_tip_includes_the_promotion_branch` passes unedited: it records no identity, so no Bounds read reaches `run`, and its two `gh api` reads are the tip reads. In `tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py:151` — `test_a_registered_repository_brief_needs_no_ergane_checkout`, which asserts `As landed on origin/main.` in plate-solver's Bounds with no Ergane checkout and that every call ran in P: with `o/plate-solver` recorded in that test, the section says `As landed on main in o/plate-solver on GitHub.`, its one Bounds read runs with `cwd` `/` and `fixed_env`, and every other call ran in P as before. That module's stub of `run` takes no `**kwargs`, so it gains a `fixed_env` keyword and answers the bounds read with base64; its other tests record no identity, so their calls are unchanged. The brief's `gh_env()` calls its own `login_home()`, which in the gate's sandbox raises for want of a password database (trap 5), so 286 US2's `Fixture.__init__` and 286 US11's `Fixture.__init__` (`tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py:36` — `Fixture.__init__`) each set the namespace's `login_home` to a function returning a folder under the fixture's root; the brief calls it only after it reads a recorded GitHub repository, so only the five tests above reach it.

## Measured facts

Measured on tharpebox on 2026-12-12, read-only:

- **The live floor.** `sqlite3 -readonly ~/ergane-ops/operator/operator.db`,
  re-read at 2026-12-12T22:47Z: rows schema 3, written by a 286 `rows.py`;
  the wake's schema 2; an `operator_repos` table holding no row and no
  `repo_identity` table, because Ergane has not been installed through
  `ergane operator install` (286's release step 3); 951 wakes; one turn,
  ordinary, outcome `done`, started 2026-12-11T16:54:29Z. Earlier the same
  day, events from 2026-12-11T15:18:03Z to 2026-12-12T13:50:13Z: 23
  `milestone`, one `needs_judgment`, no `deadline`. 286's step 3 ran
  afterwards: `ergane operator install` recorded `ergane`'s active row, with
  its checkout and `ergane-buildout`, at 2026-12-13T03:16:45Z (2026-12-12,
  9:16 PM Central), and on
  2026-12-18 the database still has no `repo_identity` table and no
  `plate-solver` row.
  `systemctl --user show ergane-operator-wake.service -p Environment` gives
  `ERGANE_OPERATOR_LANES=deadline,judgment`, and its timer runs every two
  minutes. `systemctl --user show-environment` holds no `ERGANE_` variable, so
  a turn's transient unit gets only what `start_turn` passes with `--setenv`.
- **Ergane's epics build a clone, not the operator checkout.** The
  Operator's dispatch scripts, `${ERGANE_OPS_DIR}/operator/dispatch-*.sh`,
  start every Ergane epic against one target clone, named here
  `<ergane target>`. Each script's `T=` line names the same path, spelled
  there as
  `$HOME/ergane-ops/0.7/operator-acceptance-20261009-01a1229b/recovery-through-pilot-01/approved-cohort-01/target`;
  the Operator takes it from the scripts with `grep '^T=' <script>`, never
  re-spelled through a variable the dispatchers do not read. 286's no-host-paths
  rule binds only `bounds.yaml`, so this plan may name it. Their graphs are derived against that clone, so an
  epic's dispatched `target_repo` is that path, and every epic in the latest
  stored snapshot has it. Across every stored snapshot at 22:47Z, Ergane's
  four epics were at that path and plate-solver's three at
  `/home/tharpeboxadmin/code/plate-solver`. The registry (`~/.local/state/ergane/repos.json`)
  holds only `plate-solver`, at `/home/tharpeboxadmin/code/plate-solver`, its
  operator checkout.
  `git -C ~/code/ergane remote get-url origin` is
  `https://github.com/bryantharpeorg/ergane.git`.
- **A dispatched target path is not node-writable.** `factory/workgraph/workflow.py:1226`
  — `EpicWorkflow.epic_status` returns `target_repo` from the workflow's own
  state, set from the dispatch request's graph (`self._target_repo =
  request.graph.target_repo`), which no activity changes.
- **A target's refs are node-writable; since spec 291 its configuration is
  not.** Until 291 landed, each node's sandbox bound the target's whole
  `.git` read-write, so a node could set `remote.origin.url` or an
  `insteadOf` in that repository's `.git/config`, filed as the open finding
  `hardening/a-node-can-rewrite-its-targets-origin-and-change-whose-epic-the-operator-thinks-it-is`
  (2026-12-12T13:48:52Z). Since 291, a linked node's target `.git` is a
  temporary overlay, so configuration and hook writes vanish with the
  sandbox, while `objects`, `refs` and `logs` stay bound read-write and
  `packed-refs` read-only (`factory/verify/gates.py:311` — `node_git_binds`),
  and after every attempt and gate 291's sweep removes any symbolic link a
  node left in its own worktree metadata, `refs`, `logs` or `objects`
  (`factory/verify/gates.py:454` — `remove_planted_git_links`).
  A node can therefore still move `refs/remotes/origin/<branch>`. The
  finding is still open on 2026-12-18, because the wake and `act.py` name a
  repository from git configuration until US5 lands.
- **Git runs what a target's `.git` names; spec 291 stopped a node's
  writes there from persisting.** Review 5 of this spec probed
  this host's git, 2.53.0, in two scratch repositories, and this pass
  repeated it: a `core.fsmonitor=<program>` line in `.git/config` ran the
  program on `git status --porcelain`, and a planted `.git/hooks/post-checkout`
  ran on `git worktree add`. `git config --global` and `--system` set neither
  `core.hooksPath` nor `core.fsmonitor`, and nothing under `factory/` or
  `operator/` overrode either before 291. So a node that wrote its target's
  `.git` could plant code that git runs as the account, outside any sandbox,
  wherever git runs in that target:
  - the worker, for every target, Ergane's clone included: `git worktree add`
    (`factory/workgraph/worktree.py:581` — `ensure`) and `git status`
    (`factory/workgraph/worktree.py:2174` — `_is_dirty`, and `factory/verify/diffcheck.py:526` — `_changed_paths`).
    Its environment is scrubbed (`factory/verify/gates.py:743` — `scrubbed_env`), but before 291 no repository
    configuration was overridden; since 291's US2 every worker git call in
    a target clone or node worktree carries `safe_git_env()` last (`factory/git_safety.py:22` — `safe_git_env`,
    applied at `factory/workgraph/worktree.py:2120` — `_git` and
    `factory/verify/diffcheck.py:646` — `_git`);
  - another repository's brief, which runs `git branch`, `git rev-parse` and
    `git status --porcelain` in that repository's checkout (`operator/session-brief.py:306` — `floor`).
    That brief is the `SessionStart` hook of every session of that repository
    and of every turn for it (`operator/turn-settings.json:39`), and a turn's
    unit runs with `--working-directory` set to that checkout (`operator/turns.py:531` — `TurnWake.start_turn`),
    so the hook runs inside the turn's unit, with `ERGANE_TURN_DIR`, the
    account's `HOME` and the session bus, outside Claude Code's permission
    rules, since a hook is not a tool call;
  - possibly Claude Code itself, which reads git status in its working
    folder at start; release step 3 can observe whether it does in a turn.
  Bryan's answer to question 4 filed that finding,
  `hardening/a-node-can-plant-git-config-or-hooks-that-run-outside-its-sandbox`,
  and spec 291 resolved it on 2026-12-13 Central: a linked node's configuration and
  hook writes no longer persist (above), the worker's git carries
  `safe_git_env()` last (above), and `act.py`, `wake.py`, the brief and
  `session-hook.py` run every command, git or not, with `SAFE_GIT_ENV`
  (`operator/act.py:28`, `operator/session-hook.py:23`) last. 291's own spec
  leaves other ways open, two of them open critical findings by which a node
  still runs code as the account (The premises this rests on).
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
  writes", and so "isn't a security boundary around the program". Before
  matching, it strips only the wrappers `timeout`, `time`, `nice`, `nohup` and
  `stdbuf`, the builtins `command` and `builtin`, and zsh's `noglob`, so `env
  -u NAME <command>` is matched as an `env` command. And "a command that sets,
  unsets, or loops over certain special shell variables, such as `PATH` or
  `IFS`, prompts", which a turn's `dontAsk` mode denies.
- **`gh` on this host** is `/usr/bin/gh` (`command -v gh`), the binary
  itself, and reads its token from the account's keyring over the session
  bus, not from `~/.config/gh/hosts.yml`: review 3 found both accounts
  `(keyring)` in `gh auth status` and no `oauth_token` key in that file. The
  manager environment (`systemctl --user show-environment`) holds
  `DBUS_SESSION_BUS_ADDRESS` and `XDG_RUNTIME_DIR`, and `/run/user/1000/bus`
  is the bus socket. Ergane's landed bounds read, `gh api
  'repos/bryantharpeorg/ergane/contents/operator/bounds.yaml?ref=ergane-buildout'
  --jq .content`, run in a unit's shape as `systemd-run --user --wait --pipe
  env -i <environment> gh api …`, with its output decoded:
  - with `PATH=/usr/bin:/bin` and `HOME` only, exit 0 and 4,517 bytes, the
    base file byte for byte, so `gh` finds the bus with neither variable set;
  - with those two plus `XDG_RUNTIME_DIR=/run/user/1000` and
    `DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus`, the same bytes;
  - with `DBUS_SESSION_BUS_ADDRESS` naming a socket that does not exist,
    exit 1 and nothing decoded: with the keyring out of reach the read is
    made without the token and fails, so it fails closed.
- **The gate's sandbox and the builder's have no password database.**
  `ergane.yaml` declares `runtime: bwrap`, so the declared gate runs in
  `BwrapGateExecutor` (`factory/verify/gates.py:1795` — `_resolve_gate_executor`),
  whose mount set is `system_tree_argv` plus `/etc/resolv.conf` and
  `/etc/ssl`, "never `/etc` wholesale" (`factory/verify/gates.py:1292` — `BwrapGateExecutor._resolver_binds`);
  the builder's boundary binds the same tree and the same two paths
  (`factory/workgraph/adapter.py:601` — `BwrapBackend._build_argv`). This
  fix pass ran `bwrap` with that mount set and `python3 -I`: uid 1000,
  `/etc` holding only `resolv.conf` and `ssl`, and `pwd.getpwuid(1000)`
  raised `KeyError`. It then ran the landed 282 US1 and 286 US5 modules
  there with the worktree's interpreter: 208 passed as landed; with a probe
  plugin making every `gh` read `act.py` makes first call a real
  `login_home()`, as US2's `gh_env()` will, 37 run-row cases failed, every
  one that reaches a `gh` read, while the same run on the host passed all
  208; with `login_home` replaced by a folder under the temp folder, all 208
  passed in the sandbox. `tests/test_worker_versioning.py` already meets the
  same case ("a sandbox with no passwd entry for the uid"). So a test that
  reaches a real password-database lookup is green on the host and in
  GitHub's CI and red where the builder and the gate run it (trap 5).
- **Sandboxes share the host network.** `factory/workgraph/adapter.py:488`
  ("Network is intentionally not unshared") leaves a node on the host's
  network, and `ss -ltn` shows Temporal's frontend listening on port 7233 on
  the loopback address, with no authentication. That is the open critical
  finding
  `hardening/sandboxes-share-the-host-network-so-an-agent-can-drive-the-unauthenticated-temporal-frontend`
  (`ergane findings list`, 2026-12-12).
- **Deadlines.** `NEAR_EXPIRY_S` (`operator/wake.py:97`) is 3,600: a question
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
| A repository for every row and turn | 286's `operator_repos`, `repo_scope`, `row_repo` and `TurnWake.claim_repo`, the rule `start_turn` and `reap` apply | Yes | A second repository key. `claim_repo` is that rule named once in each of the two scripts, `TurnWake.claim_repo` calling `turns.py`'s. |
| The per-repository limits | `TurnWake.ordinary_hold` and its hold texts | Extended with a repository | A second limiter. The texts stay 282's for `ergane`. |
| Reading a landed bounds file | `run_row`'s `gh api …/contents/operator/bounds.yaml` read and its line scan | Generalized into `landed_bounds` and `granted` | A YAML parser, which a standard-library script cannot import. |
| The placeholder rule | 286's `filled_bounds` copy in `act.py` | Yes | A third copy. |
| An operator-recorded checkout | 286's `operator_repos.checkout`, written by `rows.py repo`, which no turn can run | Yes, as plate-solver's recorded path | A second record for the common case, where a repository's epics build its operator checkout. |
| An unforgeable epic identity | `EpicWorkflow.epic_status`'s `target_repo`, set at dispatch | Yes | Any read of a clone's git configuration. |
| Knowing which turn a process is | The unit `start_turn` names and the `turns` row it writes | Yes, through `/proc/self/cgroup` | A token handed to the turn, which the turn could then pass on. |
| A per-repository switch for actions | The bounds file itself | Yes | A per-repository lane switch: a repository whose bounds grant nothing only observes and asks. |
| The brief's bounds of another repository | `act.py`'s `landed_bounds` read and 286's `filled_bounds` copy in the brief | Copied into `bounds()` (US6) | A second bounds source a node can move, and a third placeholder copy. |
| A visible wake outcome | The brief's `Last wake` line, which prints any outcome | Yes, for the identity gap | A new brief line or alarm for US5's unavailable wake. |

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
- **The identity gap**: `operator_repos` holds an active `ergane` row and no
  target is recorded for `ergane`. While it lasts every wake is unavailable,
  and no repository's turn starts or is reaped (US5; question 3).
- **`gh`'s fixed environment**: the `fixed_env` mapping, exactly
  `PATH=/usr/bin:/bin`, `HOME` from the password database, and the session
  bus's `XDG_RUNTIME_DIR` and `DBUS_SESSION_BUS_ADDRESS` computed from the
  process's own uid, passed to every `gh` read `act.py` makes and to the
  brief's bounds read of another repository (US2, which US3's bounds read
  uses, and US6). The command's environment is that mapping updated by spec
  291's `SAFE_GIT_ENV`, so a test of `run` never asserts `env == fixed_env`.
- **A turn unit**: the systemd service `start_turn` starts for a turn,
  `ergane-operator-turn-<turn_id>-<8 hex>.service`.
- **`claim_repo`**: the repository of a claim: an event's target, `ergane` for
  `ergane` and `unknown`; a queued row's grant's repository; `ergane` when the
  claim names neither.

## Dispatch

Six stories. Each estimate is the story's acceptance-scenario bytes,
measured from spec.md, times landed stories' diff bytes per scenario byte:
`git show --format= <sha> | wc -c` over the scenario bytes of that story in
its own spec at that commit. Review 6 cites that ratio across the 280 to 287
stories as a minimum of 10.1× (286 US5) and a median of about 15×; this pass
measured 33 landed stories of specs 280 to 287 at a minimum of 10.1×, 287
US2 next at 10.5×, and a median of 16.8×. Long quoted literals, the README
and `turn.md` sentences and the `fixed_env` mapping a story writes word for
word, cost far less than behaviour: 286 US5's two `turn.md` sentences, 642
bytes, landed as a 1,069-byte `turn.md` hunk and a 1,255-byte test, 3.6×.
So each estimate takes a story's literals at 3.6× and the rest of its
scenario bytes at 10.1× to 15×, code, tests and evidence together.

| Story | Scenario bytes (literals) | All at 10.1× / 15× | Estimate | Landed stories of about that size (scenario bytes, diff bytes) |
| --- | --- | --- | --- | --- |
| US1 each repository's ordinary turn and limits | 4,190 (767) | 42 / 63 KB | 37 to 54 KB | 286 US1 (4,860; 65,090), 282 US3 (4,335; 61,295) |
| US5 a node cannot change whose epic it is | 3,957 (273) | 40 / 59 KB | 38 to 56 KB | 285 US1 (3,417; 45,747), 280 US2 (3,340; 54,979) |
| US2 a turn cannot choose its repository | 5,289 (373) | 53 / 79 KB | 51 to 75 KB | 286 US1 (4,860; 65,090), 286 US2 (4,877; 78,014) |
| US3 presses and answers under the turn's own landed bounds | 5,282 (726) | 53 / 79 KB, plus the 4.5 KB paste | 53 to 76 KB, the paste included | 286 US5 (5,514; 55,780), 285 US2 (5,480; 59,073) |
| US4 a queued row under its own landed bounds | 6,551 (3,565) | 66 / 98 KB | 43 to 58 KB | 285 US4 (6,471, of which 2,085 literals; 89,448) |
| US6 the brief reads another repository's bounds from GitHub | 3,310 (940) | 33 / 50 KB | 27 to 39 KB | 286 US11 (2,148; 44,035), 285 US1 (3,417; 45,747) |

US3 also pastes Ergane's 4,517-byte bounds file (trap 21), counted on top.
At the measured median of 16.8× every upper figure rises by about a tenth:
US3 to about 84 KB with the paste, US2 to about 84 KB. US2's figures
overstate it: review 7's fix grew US2-S6 by 577 bytes without adding work.
Its old Then was met by a table of 286's outcomes per verb and repository;
its new one by one refusal per verb, two calls to a landed test and a check
that the cgroup file is never opened, and its last 200 bytes name what it
does not assert. Review 7's own reading of US2 before that fix, 55 to 75 KB,
stands. Brief stories have
run hotter than the median (285 US5 to US7 and 286 US11 at 20 to 23×), which
would put US6 near 50 KB. US4's literals are more than half its scenario
bytes, the five README sentences, the run-row sentence, the deadline-lane
sentence and the two `turn.md` sentences, each written once in its file and
once in a test; taken at 15× like behaviour they would reach 98 KB, which
the 286 US5 measurement does not support.

**What review 6 moved.** Before it, US3 carried 8,848 scenario bytes, 3,180
of them literals: 73 to 101 KB by the same method, the paste included, past
the refusal at the upper end. Its S10, the `claim_repo` parity test
(FR-017), is now US2-S10: US2 already writes `act.py`'s copy and follows
US1. Its S7 and S8, the `turn.md` and README sentences (FR-015, FR-016), are
now US4-S5 and US4-S6: US4 already wrote the README after US3, and the 286 US5 prompt test's
and 286 US6 `DEADLINE_SENTENCE`'s replacements moved with them. US3 is still
the largest by behaviour, and its builder keeps its evidence short (trap 17).

**Size is a warning, not a stop.** D-078 makes 65,536 bytes the preferred
size, above which "larger admitted work carries an informational warning
that never decides a verdict"; only `diff_refusal_bytes`, 98,304 for Ergane
(`ergane.yaml`), refuses. Several upper estimates pass 65,536, so a builder
whose diff passes it does not stop: it keeps its evidence to trap 17's
limit, states the diff's estimated size, from `git diff`, in its evidence
file, and never trims a required test, assertion or negative control to get
under (Principle VIII). The evidence file is the place because the builder
writes it: the factory renders every pull request body itself
(`factory/mergequeue/messages.py:52` — `render_pr_body`), and a raw
`git diff` is an estimate, never the factory's measurement.
It stops and asks only past about 90,000 bytes, where the refusal is near.
Under bwrap a question ends the attempt today (the open critical finding
`adapter/the-question-ferry-cannot-reach-the-host-under-bwrap-so-every-question-ends-its-attempt`),
so that stop is kept for a real near-refusal.

The graph: **US1** and **US5** start together. **US2** follows both, declared
with `depends_on_merged`, because it shares
`tests/test_286_us5_turns_run_in_their_repository.py` with US1 and
`operator/act.py` and the 282 US1 module with US5. The validator's
`edge_unnamed` rule (`factory/workgraph/derive.py:759`) requires every such
edge to name an artifact, so US2's `consumes` names what each edge carries:
US1's `claim_repo`, which US2's parity test (US2-S10) holds `act.py`'s own
copy to (trap 8), and the 282 US1 `rig` as US5 leaves it, which US2's
`inside_turn` helper and `login_home` replacement extend without using the
identity US5 records in it. **US6** follows US5 alone, for its
`repo_identity` table, and shares no file with any story, so it runs beside
US2. **US3** follows US2, and through it US1, for `acting_repo` and
`gh_env`, and US5 for the recorded identity. **US4** follows US3 and US5: it
consumes US3's `landed_bounds` and US5's recorded identity. It also declares
a merge edge on US1, already implied through US3, because the Refinement
Record's `merge_order` entries for `operator/README.md` and the 286 US6
module need a direct edge: it consumes the README's hard-limit sentence US1
writes and the 286 US6 test US1 re-anchors on it. Longest chain 4 (US1 or
US5, US2, US3, US4).

286 and 291 have landed, and this trio is re-anchored on both at `da9e7846`
(Reviewed source, trap 1).
Flip the spec to ready only after `ergane spec validate` passes again at the
flip's base. All three questions below are built as recommended, and Bryan
took each recommendation on 2026-12-12 (Bryan's answers). Review 5 raised
two more, questions 4 and 5, and Bryan answered both on 2026-12-12
(Questions 4 and 5, answered). Neither changes a story: question 4's "B"
makes plate-solver's install also wait for the git-config hardening spec,
which is 291 and is landed and deployed, and question 5's "A" is what US5
builds. No story writes outside its declared writes.

## US1 design

**The knobs.** In `operator/turns.py`, beside `CAP_HOUR, CAP_DAY = 6, 60`:
- `ORDINARY_SLOTS = 1`, new: the ordinary turns one repository may have
  starting or running at once.
- `CAP_HOUR` and `CAP_DAY` keep their names and values, and now count one
  repository's ordinary turns. Their names are landed; a new identifier says
  limit (trap 14).
- `DEADLINE_SLOTS = 2`, new: the deadline turns one repository may have
  starting or running at once (question 1, Bryan's answer of 2026-12-12).
- `USAGE_CEILING` stays 50, one for the host. The deadline lane's other
  constants, `DEADLINE_S`, `DEADLINE_LEASE_MIN` and `MAX_TURNS_PER_CLAIM`, do
  not change.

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
limit beside the usage ceiling, and no per-repository lane switch.

**The deadline limit** (question 1, Bryan, 2026-12-12). Today the deadline lane
starts a turn for every waiting escalation and near-expiry question as soon as
a wake sees it, with no usage read and no count beyond `MAX_TURNS_PER_CLAIM`
per event, each at most 10 minutes. A repository may set escalation timeouts
from 60 to 86,400 seconds (Measured facts), so one busy or misconfigured
repository could start many deadline turns at once against the account the
builders share. With `DEADLINE_SLOTS` each repository has at most 2 deadline
turns starting or running. A third deadline event of the same repository is
held until one ends, at most 10 minutes plus a two-minute wake; in a burst,
two slots free about every 12 minutes, so the k-th held event waits about
ceil((k-2)/2) × 12 minutes, and longer when an event's second turn
(`MAX_TURNS_PER_CLAIM`, 2) takes a slot. The consequence, stated plainly:
**with the default `escalation_timeout_s` of 3,600
(`factory/verify/models.py:1471`), a burst of about 11 or more escalations in
one repository within the hour lets its tail expire while held**, with no
turn having acted on it; a shorter timeout loses one sooner. Nothing starves
or ages out: held events start oldest first (`operator/turns.py:327` —
`TurnWake.candidates`, `ORDER BY w.taken_at, e.rowid`), and 286 keeps every
waiting escalation and question a candidate whatever its age (its
`OR e.kind IN (…)` clause, `operator/turns.py:327`), so the limit meters 286's
consequence that turning a lane on starts turns for every one still waiting.
A question's hour-long near-expiry window absorbs a short wait. Deadline
candidates still read no usage and count no hour or day, so a deadline is
never held for cost, only for concurrency.

**`claim_repo(conn, claim_id)`**, a module function in `turns.py`, read only:
1. an `events` row whose `event_id` is `claim_id`: its `target`, with
   `unknown` read as `ergane`;
2. else a `queue` row whose `queue_id` is `claim_id`: its grant's repository,
   through 286's `row_repo(conn, "queue", claim_id)`;
3. else `ergane`.
Each table is checked with `has_table` first. This is the rule 286's
`start_turn` and `reap` apply, which 286 landed as the method
`TurnWake.claim_repo(self, claim_id)` (`operator/turns.py:249` —
`TurnWake.claim_repo`), not as a module function, checking no table first.
US1 writes the module function and makes that method `return
claim_repo(self.conn, claim_id)`, so `turns.py` holds the rule once and 286's
`start_turn` and `reap`, which call the method, are left as they are; the only
behavior that changes is that a database with no `events` or `queue` table
gives `ergane` where the method raised. US1-S7 holds `claim_repo` to the
repository each started turn's argv carries.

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

**`deadline_hold(repo="ergane")`.** One query reads the deadline turns that
are `starting` or `running`, with their `claim_id`; each is attributed with
`claim_repo`, and when `DEADLINE_SLOTS` or more are `repo`'s, the reason is
`held: deadline turns running`, followed by ` (<slug>)` for a repository other
than `ergane`. It reads no usage and counts no started turns.

**`act_on`.** The ordinary pass and the queue pass each call
`ordinary_hold(claim_repo(conn, <the candidate's claim id>))`: the event's
`event_id`, or the queued row's `queue_id`. The deadline pass calls
`deadline_hold(claim_repo(conn, event_id))` and holds the candidate with that
reason, as the ordinary pass holds with its own; it never calls
`ordinary_hold`, so no deadline turn waits on an ordinary limit, and no
ordinary count reads a turn whose lane is `deadline`. A turn the deadline pass
starts in this wake counts toward the next candidate's check, because
`start_turn` writes its `turns` row before returning. Nothing else in `act_on`
changes: the passes, their order and the lane switches are 286's.

**The README.** In `operator/README.md`'s `## Turns`, replace two of spec
282's sentences, each word for word:
- `Deadline turns have a 10-minute hard limit and bypass usage and concurrency caps.` becomes `Deadline turns have a 10-minute hard limit, never wait on the usage ceiling or an ordinary limit, and run at most 2 at a time for each repository; another waits until one of them ends.`
- `Ordinary turns run one at a time, for at most 30 minutes, capped at 6 an hour and 60 a day; they wait when weekly usage is 50% or higher, or unreadable.` becomes `Each repository's ordinary turns run one at a time, for at most 30 minutes, at most 6 an hour and 60 a day for that repository; every repository's ordinary turns wait when the account's weekly usage is 50% or higher, or unreadable.`

No other line of the section changes, so the phrases
`test_readme_names_the_files_and_reserves_lane_installation_for_the_operator`
pins there hold. 286 put its deadline-lane sentence directly after the
hard-limit sentence, and
`test_readme_repositories_section_and_turns_sentences_follow_the_plan` finds
it by the hard-limit sentence's text, so US1 re-anchors that one assertion on
its own sentence (Tests that pin); US4 later replaces the deadline-lane
sentence itself. Both sentences US1 replaces wrap across lines in the file
(`operator/README.md:114` and `operator/README.md:117`); match them with
their whitespace collapsed, as the tests read the section.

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
the wake sets it, on the turn unit. An empty value is already refused
(`operator/act.py:473` — `main`). Removing it rests on Claude Code's matcher,
which this plan otherwise calls no boundary, so the reason is stated exactly:
the matcher strips only `timeout`, `time`, `nice`, `nohup`, `stdbuf`,
`command`, `builtin` and `noglob` before matching (Measured facts), so `env -u
ERGANE_TURN_DIR python3 -I <tree>/operator/act.py …` is matched as an `env`
command, which no allow rule of `operator/turn-settings.json` names, and
`unset` would need an allow rule of its own, which the settings do not give.
If the matcher ever passed `env -u`, such a turn would get a session's powers:
path flags, any repository, any `--by`. Release step 3 asks a real turn to run
that command and records whether it ran. Treating any process in a turn
unit's cgroup as a turn, whatever its environment, would close this without
the matcher, but it breaks FR-009's promise that a session never opens the
cgroup file and needs every rig's `CGROUP` pointed at a fixture; it is not
built. A `--by` that names a turn, `daemon turn <n>`, is not a second signal:
outside a turn it is a claim name a session or a test may give, as spec 282
left it, and a turn cannot reach `act.py` without `ERGANE_TURN_DIR`.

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
  the unit `start_turn` names (`operator/turns.py:476` — `TurnWake.start_turn`)
  with systemd's `.service` suffix, matched with `fullmatch` against one path
  component.
- `login_home()`: `Path(pwd.getpwuid(os.getuid()).pw_dir)`, the account's home
  from the password database, which no environment variable changes; a uid
  with no entry (`KeyError`) is `Refused("the account has no home in the
  password database")`. **It fails closed and never falls back**: not to
  `HOME`, not to `Path.home()`, not to any other value the environment holds.
  With no entry, every `gh` read refuses, and inside a turn every verb
  refuses, since the `HOME` check below needs it; so FR-008's check keeps its
  meaning, `HOME` compared with a value no command sets rather than with
  itself. On this host every session and every unit of the user manager
  reads the account's entry, so it refuses only on a host whose account has
  none, and then loudly, as `act: refused:` with that cause. **No test may
  reach the real lookup**: the gate's sandbox and the builder's bind no
  password database, and there it raises (Measured facts, trap 5). So the
  282 US1 `rig` replaces `login_home` on the `act.py` it loads (below, "The
  landed tests"), and US2-S5's test of the function itself replaces
  `pwd.getpwuid`. A failure that shows only in the sandbox is this; never
  answer it with a fallback.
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
  each other (trap 8), so this story's parity test (US2-S10, below) holds the
  two copies to the same answers, as 286 holds its two placeholder copies.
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
and every place 286 reads its module-level `REPO` (`operator/act.py:49`):
`append_log`, `defer` and `main`'s own check, reads the result. The acting
repository must still be `ergane` or an active repository, by that check
(`operator/act.py:488` — `main`), which stays.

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
account's. The one input that decides grants, the landed bounds and the
landing tip `act.py` reads with `gh`, is bound by `act.py` itself: from this
story on, every `gh` read runs with an environment `act.py` builds, a
`fixed_env` mapping of exactly `PATH=/usr/bin:/bin`, `HOME` from
`login_home` and the session bus's two variables computed from the uid,
updated by spec 291's `SAFE_GIT_ENV`, so no `PATH`, `GH_HOST`, `GH_TOKEN`,
`GH_REPO`, `GH_CONFIG_DIR`, `GH_ENTERPRISE_TOKEN`, `XDG_CONFIG_HOME`,
`XDG_RUNTIME_DIR`, `DBUS_SESSION_BUS_ADDRESS` or proxy variable a turn set
reaches `gh` (below, "`gh`'s environment"). What `act.py` still runs by
name from the unit's `PATH` is `bash`, for the environment wrapper, and
`python3`, for `rows.py finish`;
pinning those would change spec 282's wrapper, which
`test_runner_uses_a_fixed_wrapper_with_positional_argv_and_updates_env` pins,
and Claude Code prompts on any command that sets `PATH`, which a turn's
`dontAsk` mode denies (Measured facts). Release step 3 records whether Claude
Code runs an `act.py` command with an `ERGANE_OPERATOR_REPO`, `GH_HOST` or
`PATH` prefix at all.

**`gh`'s environment (FR-024).** The bounds a read returns decide every
grant, so the environment `gh` runs with must not be the caller's. Today
`run` passes `{**os.environ, **extra_env, **SAFE_GIT_ENV}` (`operator/act.py:86` — `run`),
spec 291's `SAFE_GIT_ENV` last, which sets only git's configuration, so a turn's
`PATH` chooses which `gh` runs, and `GH_HOST` with `GH_ENTERPRISE_TOKEN`,
`GH_TOKEN`, `GH_REPO`, `GH_CONFIG_DIR` or `XDG_CONFIG_HOME` choose what it
reads: an attacker's host could answer `.content` with a permissive file,
with no file written. US2 adds:
- `run(argv, *, env_script=False, extra_env=None, timeout=60, fixed_env=None)`:
  when `fixed_env` is given, the command's environment is that mapping
  updated by spec 291's `SAFE_GIT_ENV`, with nothing from `os.environ` and
  `extra_env` ignored; otherwise it is spec 291's, `os.environ` updated by
  `extra_env` and then by `SAFE_GIT_ENV`. `SAFE_GIT_ENV` stays last either
  way, so spec 291's tests of the runner keep passing. A new keyword, so
  `tests/test_282_us1_a_turn_acts_through_one_script.py:565` — `test_runner_uses_a_fixed_wrapper_with_positional_argv_and_updates_env`
  passes unedited, and the 282 `Recorder`, which takes `**kwargs` and
  classifies by `argv` alone (`tests/test_282_us1_a_turn_acts_through_one_script.py:57` — `Recorder.kind`),
  still records and classifies every call.
- `read_command(runner, argv, *, env_script=False, fixed_env=None)` passes
  `fixed_env` to the runner only when it is given, so every other read's
  runner call keeps its keywords.
- `gh_env()`: `{"PATH": "/usr/bin:/bin", "HOME": str(login_home()),
  "XDG_RUNTIME_DIR": f"/run/user/{os.getuid()}",
  "DBUS_SESSION_BUS_ADDRESS": f"unix:path=/run/user/{os.getuid()}/bus"}`,
  with this story's `login_home`. On this host `gh` is `/usr/bin/gh` and
  reads its token from the keyring over the session bus at
  `/run/user/<uid>/bus` (Measured facts). It finds that bus today with
  neither bus variable set, but a systemd user unit is not promised either
  variable, and a later `gh` may stop looking without them, so `gh_env` sets
  both from the uid, never from the caller: a turn that sets
  `DBUS_SESSION_BUS_ADDRESS` or `XDG_RUNTIME_DIR` changes nothing `gh` sees.
  Nothing else is needed: no `XDG_CONFIG_HOME`, no locale.
Every `gh` read `act.py` makes passes `fixed_env=gh_env()`: from this story,
spec 282's two reads in `run_row` (`operator/act.py:398` — `run_row`); from US3, its bounds read;
US4 then moves `run_row`'s reads onto `landed_bounds` and the recorded
repository, keeping the keyword. That holds inside a turn or not: a
session's `gh` reaches the same bus, and one rule is one test. What it
costs: from this story on, an Ergane queued row's two reads need the keyring
and the bus reachable with that environment; with the keyring locked or the
bus down the read fails (Measured facts), so the row is refused, while the
worker's own `gh` keeps working; release step 1 runs this read in a unit's
shape before any deploy that carries this story. The argv stays `["gh", ...]`, so `Recorder.kind`
still calls it `bounds` or `tip`. US2-S9 sets every one of those variables
in a turn and asserts that `run_row`'s two reads carry exactly the four
keys, with the uid's values, and tests `run` itself with `subprocess.run`
replaced, as spec 282's wrapper test does. FR-024 is this story's, not
US3's, to keep US3's size down (Dispatch): it is the
binding of what a turn's environment can choose, beside the rest of this
section, and it needs only `login_home`, which this story adds.

**The landed tests.** From this story `run_row`'s two `gh` reads call
`gh_env()`, and with it `login_home()`, so the 282 US1 `rig` fixture
(`tests/test_282_us1_a_turn_acts_through_one_script.py:95` — `rig`) sets
`login_home` on the `act.py` it loads to a function returning
`tmp_path / "home"`, keeping `act.py`'s own function on the rig as
`rig.own_login_home`, so that US2-S5's test of that function, run through
`main` with `pwd.getpwuid` replaced, can put it back on the rig's module.
Every 282 US1 test gets its `act.py` from the rig, and
every 286 US5 `act_rig` test runs the rig's own body, so each inherits it;
without it 37 run-row cases of the two modules are refused in the gate's
sandbox and pass on the host (Measured facts; Tests that pin names them).
286 US5's `act_repository` reloads `act.py`
(`tests/test_286_us5_turns_run_in_their_repository.py:152` — `act_repository`)
and so drops it, and US2 makes it set the same replacement on the module it
loads; `test_both_placeholder_rules_agree_on_values_errors_and_source_order`
loads `act.py` too but calls only `filled_bounds`, and needs none. Every new
module of this spec that runs `act.py` takes it from the same rig, so each
inherits the replacement: US5's (US5 design, "This story's module"), this
story's (below, "This story's module"), US3's and US4's. A test that loads
`act.py` again replaces it again (trap 5).

The 282 US1 tests that set `ERGANE_TURN_DIR` and expect
a verb to run are made independent of the host's `/proc/self/cgroup`: a
helper in that module, `inside_turn(rig, monkeypatch, claim, turn_id=9)`,
writes a cgroup file naming `ergane-operator-turn-<turn_id>-0123abcd.service`,
points `rig.act.CGROUP` at it, replaces `rig.act.login_home` with one
returning `HOME`, removes the two variables the rig sets (`act.py` read them
when the rig loaded it), adds `turns.py`'s `SCHEMA` to the rig's database
with turn `<turn_id>`'s row `running` for `claim`, and sets `ERGANE_TURN_DIR`
to `<root>/turns/<turn_id>`. It sets `CGROUP` and `login_home` as attributes
of the rig's own `act.py`, which the rig loads afresh for each test, so it
also runs on a base whose `act.py` has neither, as US2's failing control
needs (T015). Each named test calls it with the default turn 9 and gives
`--by "daemon turn 9"`. No other 282 test opens the cgroup file:
outside a turn it is never read, and the path-flag and empty-variable
refusals come first. 286 US5's three in-turn tests, which build their rig
with that same `rig` fixture and enter the turn through their own `in_turn`,
call `inside_turn` instead, with `--by "daemon turn 9"`; their turn's claim is
a `plate-solver` queued row inserted with SQL with a `repo_scope` row for its
grant, not an event, because those tests update and delete every event row
(Tests that pin).

**This story's module.** `tests/test_289_us2_a_turn_cannot_choose_its_repository.py`
is in no later story's writes, yet US3 changes what `press`, `answer` and
`defer` read and do, and US4 what `run-row` reads, so the module is built to
pass through both unedited rather than to be edited by them:
- It takes its `act.py` from 282 US1's `rig`, through
  `acts_base.rig.__wrapped__(tmp_path, monkeypatch)` as 286 US5's `act_rig`
  does
  (`tests/test_286_us5_turns_run_in_their_repository.py:148` — `act_rig`),
  never from a database or a `load("act")` of its own, and
  enters each turn through `inside_turn` with `turn_id=7`. So `o/ergane` is
  recorded, by the rig since US5, when US4 moves `run_row`'s reads onto
  `landed_bounds`, which refuses an unrecorded repository before any `gh`
  read; the `Recorder`'s bounds answer is the 282 module's `BOUNDS`, which
  grants `run_granted_queued_row` and which US3 only widens; and `gh_env`
  is served by the rig's `login_home`.
- US2-S5's `login_home` clause puts `rig.own_login_home` back on the rig's
  module and replaces `pwd.getpwuid`; from US4 its outside-turn `run-row`
  still refuses naming the password database before any `gh` call, since
  `landed_bounds` finds the rig's `o/ergane` and then calls `gh_env`.
- US2-S9 tells `run-row`'s two reads apart by `Recorder.kind`, never by
  their argv, which US4 rewrites to `repos/o/ergane/…`.
- US2-S6 asserts only what this story owns outside a turn: no verb opens the
  cgroup file, and the repository is `ERGANE_OPERATOR_REPO`'s, or `ergane`,
  shown by 286's `repository plate-solver is not active` refusal, which
  stays, and by 282's `test_status_pending_show_only_read_and_print_their_sources`
  called on the rig as 286 US5's
  `test_other_repository_observations_keep_the_existing_read_behavior`
  (`tests/test_286_us5_turns_run_in_their_repository.py:411`) calls it. What
  `press`, `answer`, `run-row` and `defer` then do outside a turn is held by
  the 282 US1 and 286 US5 modules' own tests of those verbs (this story
  edits those modules only as T019 lists), which US3 and US4 change in
  their own writes; a table of 286's exit codes,
  calls and refusal texts restated in this module would break at US3, and
  US2-S6 does not ask for one.
US3 and US4 name this module among the behaviour they preserve, and run it.

**The parity test.** US2's module loads `operator/turns.py` by path and
compares both `claim_repo`s on events of `ergane`, `unknown` and
`plate-solver`, queued rows with and without a `repo_scope` row for their
grant, and a claim naming neither (US2-S10). It lives in US2, which writes
`act.py`'s copy and already follows US1's, so it needs no edge of its own;
review 6 moved it here from US3 to bring US3's size down (Dispatch).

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
- `run_granted_queued_row` (`QUEUE_BOUND`, `operator/act.py:48`): run a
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
ordering against one. US3-S7 holds this against a byte-for-byte copy of the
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
   .content` through `read_command`, with US2's `fixed_env=gh_env()`. The
   repository is named, never `gh`'s `{owner}/{repo}` guess from a checkout's
   remotes, which any session sharing `~/code/ergane`'s configuration could
   redirect, and which plate-solver's own sessions can redirect in its
   checkout;
4. base64 and UTF-8 decoding, `unreadable landed bounds` on failure as spec 282
   refuses; 286's `filled_bounds` copy (`operator/act.py:62` —
   `filled_bounds`) over the whole text, `landed bounds
   unavailable: <cause>` on failure; `bounds_version`; then `granted`.
A repository with no bounds file is a `gh api` read that exits non-zero,
refused like any failed read. There is no second read: no fallback to a
checkout's ref, a working copy, `ergane`'s file, or spec 282's coded rule.
Each invocation reads at most one bounds file, the acting repository's. A
GitHub outage, a token that cannot read the repository, or a locked keyring
refuses every press and answer; `defer` then records the deferral (below),
and `turn.md` tells the turn to ask and defer.

**A deferral on a failed read ends the claim, so its retry is lost.** The
turn writes `handled.json` naming its escalation, the next wake's `reap`
counts that event handled (`operator/turns.py:239` — `TurnWake.handled`) and finishes the claim `done`
(`operator/turns.py:297` — `TurnWake.reap`), and the second turn `MAX_TURNS_PER_CLAIM` allows, about
12 minutes later, never runs. So a GitHub, keyring or bus outage during an
Ergane deadline turn leaves that escalation to expire unless the Operator
presses it by hand, where spec 282 pressed RETRY with no network read; the
ask the turn records is what shows it. This plan keeps that trade: a turn
that cannot read its bounds acts on nothing. Making `defer` refuse on a
failed read rather than on a lacking entry, so that the second turn retries,
is not built.

**`gh`'s environment** is US2's (US2 design, "`gh`'s environment"): the
bounds read passes `fixed_env=gh_env()` to `read_command`, so no variable a
turn sets reaches `gh`, and US3-S8 asserts it for a press in a turn of each
repository. What it costs: from US3 on, every Ergane press and answer needs
`gh`, an unlocked keyring and the session bus, where spec 282's needed none.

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
  offering neither choice are deferred with no read. The resolution is
  checked before the choices are parsed, as 282's `defer` checks it, so a
  resolved escalation whose choices are unreadable is deferred, which
  `test_foreign_deferral_adds_no_choices_or_resolution_refusal` asserts for
  `plate-solver`.
- 286's `turns for <slug> observe and ask` refusal of `press` and `answer` is
  removed; `run-row`'s is US4's. The check beside it in `main`, `repository
  <slug> is not active` for every verb before any store read, stays, as US2's
  design keeps it and US2-S6 asserts. `status`, `pending` and `show` read no
  bounds.

The away-log lines keep 286's ` (<slug>)` for another repository.

## US4 design

**`run-row`.** In this order:
1. spec 282's database checks, and 286's refusal of a queued row whose grant is
   not the acting repository's, `queued row <id> belongs to <repo>`, now for
   every repository: 286 compares the grant's `repo_scope` row with `ergane`
   only (`operator/act.py:386` — `run_row`), and US4 compares the grant's
   repository, `ergane` when it has no `repo_scope` row, with the acting
   repository; 286's `turns for <slug> observe and ask` refusal in `main` is
   removed for `run-row`, and its `repository <slug> is not active` check
   stays (US3 design);
2. `require_bound` with `QUEUE_BOUND`, through US3's `landed_bounds`, in place
   of spec 282's line scan, so `ergane`'s read names its recorded GitHub
   repository, a comment line inside the block no longer ends it, and the
   version rule applies;
3. the worker, requirements and argument checks, as spec 282 makes them;
4. `@landing_tip` from `gh api repos/<github>/branches/<landing branch> --jq
   .commit.sha`, the acting repository's recorded GitHub repository and
   landing branch, in place of `repos/{owner}/{repo}/branches/ergane-buildout`,
   keeping US2's `fixed_env=gh_env()`;
5. the marker, the row and the finish, as spec 282 runs them.

The row runs through `run`, in the Ergane checkout, with its own argv, as
spec 282 runs every row, never in the repository's checkout: plate-solver's
refs are node-writable and its files and configuration session-writable, and
a relative argv element must not resolve there. `test_runner_uses_a_fixed_wrapper_with_positional_argv_and_updates_env`
(`tests/test_282_us1_a_turn_acts_through_one_script.py:565`) proves `run`'s
working folder; US4's module asserts that the row's runner call carries only
`extra_env` and `timeout`, so no other folder is passed.

**`rows.py queue`.** 286's one refusal of a grant that is not `ergane`'s,
`queued actions run only for ergane; <repo>'s turns observe and ask`
(`operator/rows.py:499` — `command_repo`), is removed. 286 has no separate
refusal of a named repository other than `ergane`: its `existing_repo` check
of a named repository against the grant's (`operator/rows.py:497` —
`command_repo`) stays, so a named repository other than the grant's is still
refused with `grant <id> belongs to <repo>`, exit 1. For a grant whose
repository, from `repo_scope` or `ergane`, is not `ergane`, a `--when` that
decodes to an object holding `landing_tip_moved` exits 1, writing nothing:
`<repo>'s queued rows wait on an epic or a node; landing_tip_moved is
ergane's landing tip`. The wake reads only Ergane's landing tip and records
`landing_tip_moved` for `ergane` (`operator/wake.py:489` — `classify`), and
286's `due_rows` makes a queued row due only on an event of its grant's
repository or `unknown` (`operator/turns.py:179` — `due_rows`), so such a row
could never come due. Every other rule of `queue` is 286's: the row has no
`repo_scope` row and is its grant's.

**The README.** In `operator/README.md`'s `## Rows`, 286's sentence `` Queued
actions and `import-packet` remain Ergane's; imports add no scope rows. ``
(`operator/README.md:80`, wrapped across two lines) is replaced, word for
word, by `` `import-packet` remains Ergane's, and imports add no scope rows; a
queued row is its grant's repository's, and `act.py run-row` runs it only as
that repository's landed bounds allow. `` No test pins the old sentence; US4's
module asserts the new one, with its whitespace collapsed, and that the old
one is gone. Directly after it, ending the same paragraph, US4 adds, word for
word, the sentence that documents US5's flags, since US5 writes `rows.py`
but not the README, and the paragraph above names `repo` without them and
`Rows schema 3` without `repo_identity`: `` `repo` also takes `--github
<owner>/<name>`, the GitHub repository a repository's landed bounds are read
from, and `--target <absolute-path>`, the path its epics are dispatched with,
and records them in a `repo_identity` table that the first such `repo`
creates without changing the rows schema; an omitted flag keeps the recorded
value. `` No other line of `## Rows` changes, so the three sentences
`test_readme_documents_repository_commands_and_the_three_plan_sentences` pins
there, and its `schema 3` and `schema 2`, hold. US4-S3 and US4-S4 assert
the two `## Rows` sentences, US4-S5 the `turn.md` sentences and US4-S6 the
`## Turns` sentences.

**`operator/turn.md`.** These two sentences, and the README's below, are
the ones "Bryan's answers" and reviews 1 to 5 call US3's; review 6 moved
them to US4 (Dispatch). 286 added two sentences as one paragraph, directly
after the ordinary-turn paragraph, which
`test_prompt_adds_the_two_exact_sentences_in_one_paragraph` pins as exactly
the two joined by one space (Tests that pin):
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
rows because this story checks them too, in `run_row`.

**`operator/README.md`'s `## Turns`.** Directly after the sentence
`` The `run_granted_queued_row` bound must land in `bounds.yaml` before the
`queue` lane can run anything. ``, these six sentences, word for word:
- `` `act.py` checks every press and answer against the landed `operator/bounds.yaml` of the turn's own repository, read through `gh api` from the GitHub repository the Operator recorded for it with `rows.py repo --github`, at its landing branch, never from a checkout. ``
- `` Three entries under `allowed_unattended` are checked in code for them: `escalation_buttons` allows RETRY while it is offered and a node-only KILL when it is not, `escalation_retry` allows only that RETRY, and `answer_spec_interpretation_questions` allows an answer. ``
- `` Each is an `- action: <name>` line indented two spaces with nothing after the name; any other entry grants nothing, and bounds that cannot be read or filled, or are not version 1, refuse every press and answer. ``
- `` `act.py run-row` reads the turn's own repository's landed `operator/bounds.yaml` the same way for a queued row, whose grant's repository must be the turn's own, and runs the row only when that file grants a fourth entry, `run_granted_queued_row`, by such a line; bounds that cannot be read or filled, or are not version 1, refuse every queued row. ``
- `` An epic is a repository's only when its dispatched target path is the one the Operator recorded for it with `rows.py repo --target`, or, for a repository other than Ergane, its checkout when none is recorded, and a turn's repository is read from the turn's own unit, so no repository's bounds widen another's. ``
- `` While Ergane is installed with no target recorded with `rows.py repo --target`, every wake is unavailable and says so, and no repository's turn starts or is reaped until that target is recorded. ``

And, directly after US1's sentence beginning `Deadline turns have a 10-minute
hard limit`, replace 286's sentence `An escalation or
near-expiry question of another repository Ergane builds starts a deadline
turn on the same terms while the deadline lane is on, but that turn presses,
answers and runs nothing: it records an ask and defers its event.` with:
- `An escalation or near-expiry question of another repository Ergane builds starts a deadline turn on the same terms while the deadline lane is on, and that turn presses or answers only as its own repository's landed bounds allow, recording an ask and deferring its event otherwise.`

That sentence is pinned by 286 US6's module, which US4 writes (Tests that
pin). The first three name presses and answers. The fourth adds queued rows
directly after them, so that "the same way" and "such a line" name the
sentences just before it, and names the file it reads rather than pointing
back past two other sentences. The fifth names no checkout fallback for
Ergane, because FR-021 gives it none, and the sixth states the identity
gap's reach where an operator reads about turns (US5 design). US4 writes all
six in the story in which `run_row` comes to read through `landed_bounds`,
so none of them is false at US4's merge. Between US3's merge and US4's, two
of 286's sentences are false, in the narrow direction: `turn.md`'s `act.py
does not press, answer or run a queued row for it` and the README's `that
turn presses, answers and runs nothing`, since from US3 a turn of another
repository whose bounds grant `escalation_retry` can press RETRY. A turn
that follows them and defers an escalation its bounds grant the press for is
refused with `press it` (US3-S6), so it cannot do what `turn.md` tells it,
and that escalation runs out its two turns. No turn meets this window: both
sentences are about another repository's turns, and no repository but
`ergane` is installed before every story lands and deploys (The plate-solver
move: its step 1 runs release steps 1 to 3, the deploy among them, before
plate-solver is installed at its step 5).

At the re-anchor, 286's landed `operator/README.md`, `operator/turn.md`,
`operator/STATELESS-DESIGN.md` and `docs/cli/operator.md` were grepped for
`observe and ask`, `observes and asks`, `presses, answers and runs nothing`,
`bypass usage and concurrency caps`, `one at a time`, `remain Ergane's` and any
sentence saying the brief reads another repository's bounds from its
checkout. The hits are the `turn.md` and `## Turns` sentences this story and
US1 replace, and `## Rows`' `` Queued actions and `import-packet` remain
Ergane's `` (`operator/README.md:80`), which this story also replaces.
`operator/STATELESS-DESIGN.md`'s lane description, `Ordinary turns run one at
a time`, is the pre-286 design under the note 286 added, and is left as it
stands; `docs/cli/operator.md` holds none of them.

## US5 design

**Why, after spec 291.** 291 keeps a linked node's persistent write to its
target's `remote.origin.url`, an `insteadOf` or a legacy
`.git/remotes/origin` on a discarded overlay (`factory/verify/gates.py:311` —
`node_git_binds`), and the wake reads `origin` on the host
(`operator/wake.py:272` — `CliSources.remote_url`). That closes a node's
direct path to the origin the wake compares only where 291's guarantees
hold: for plate-solver's linked nodes under bwrap, not for Ergane's own
while the candidate manifest parser runs a worktree's Python on the host,
and not for a node that runs code as the account through a nested
repository's clean filter (The premises this rests on). US5 is no boundary
against anything that runs as the account: such a writer can run `rows.py
repo` outside a turn, since `main` refuses it only inside one
(`operator/rows.py:905` — `main`), or `sqlite3`, as easily as it can
repoint `origin`. What US5 changes is
where attribution comes from: the epic's dispatched target path matched
against the operator's own record, which no node and no turn can write,
rather than git configuration, which anything with write access to the
checkout can change. Under the origin rule, a plate-solver session that
repointed its checkout's `origin`, by accident or on purpose, at the
operator checkout's URL would make plate-solver's epics Ergane's, and at
`slalom`'s would make them no repository's. US5 also records each
repository's `github`, which US3, US4 and US6 consume. The Operator kept
US5 at P1, with its scope and its identity gap, on 2026-12-18, after 291
landed, and told Bryan, who can reopen it.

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
  checkout rule exactly, the same `argparse` type (`operator/rows.py:217` —
  `repo_checkout`), else exit 2.

And 286's `--landing-branch` type (`operator/rows.py:229` — `landing_branch`), whose pattern
`[A-Za-z0-9._/-]{1,100}` accepts `../..`, also refuses a branch with a `.`
or `..` segment, exit 2, `invalid landing branch` as 286 words it. US4
puts the branch into a `gh api` path, `repos/<github>/branches/<branch>`,
so this keeps it from climbing out of `branches/`, as `--github`'s rule
keeps a name from adding a path segment.
No git ref can have such a segment, so no branch a repository lands on is
refused. A branch a 286 `rows.py` recorded before this spec is not checked
again; only the Operator records one.

Each given value is written to the slug's `repo_identity` row, with
`recorded_at` and `recorded_by`; an omitted flag keeps the recorded value, so
286's install, which runs `repo` without either flag, never clears one. After
the write, in the same transaction, while `repo_identity` exists, no two
active repositories may share a recorded path: a clash is exit 1, `<path> is
already <slug>'s recorded path`, and rolls back. This check also runs for a
`repo` that only moves a checkout, so moving plate-solver's checkout onto
`ergane`'s recorded target, with no target recorded for plate-solver, exits 1
and writes nothing (US5-S3). When `operator_repos` and `repo_identity`
are both unchanged, `repo` writes nothing and appends no line, as 286's does.
286's `record_repo` returns before any write as soon as the `operator_repos`
row is unchanged (`operator/rows.py:418` — `record_repo`), so US5 makes that
return also require every given identity value to equal the recorded one: an
unchanged checkout with a new `--github` or `--target` still writes, and
286's install, which repeats an unchanged `repo`, still writes nothing.
The away-log summary is 286's `<checkout> lands on <branch>`, followed by `;
GitHub <github>` and `; epics at <target>` for each value recorded after the
write. Inside a turn `repo` is refused with exit 2, by 286's rule, whatever
its flags.

**`recorded_identity(db, slug)`** in `operator/act.py`: the slug's `github`
and `target`, read-only through `read_db` (`operator/act.py:129` —
`read_db`), so a database path holding `?` or `#` reads as every other read
does, `None` for each when the table or the row is missing. US3 and US4 read
`github` from it.

**The wake.** `wake` reads, in its transaction, before it takes a snapshot,
whether `operator_repos` exists, its active rows and, when `repo_identity`
exists, their targets. 286 reads the active rows only after the snapshot and
the base (`operator/wake.py:590` — `wake`); US5 moves that read before
`take_snapshot` (`operator/wake.py:574` — `wake`), because the identity gap
must stop the wake before any source is called.
- **No `operator_repos` table**: `wake` passes `resolve_targets` `repos=None`,
  and `resolve_targets` keeps spec 280's rule, as 286 left it for that case.
  `None` is the only value that means "no table": 286's `wake` passes
  `repos=()` for a missing table and the list of active rows, possibly empty,
  for a present one, and its `resolve_targets` treats both the same, so an
  empty set behaves as no table. US5 changes the default to `None` so that a
  table with no active row, or with only `ergane` active, never falls back to
  an origin read.
- **The identity gap**: the table holds an active `ergane` row and no target
  is recorded for `ergane` (no `repo_identity` table, no row, or a `NULL`
  target). `wake` records its `wakes` row with the outcome `unavailable:
  identity: ergane has no recorded target; no repository's turn starts or is
  reaped until the Operator records it with rows.py repo --target` (151
  characters, under the 200 the brief keeps), takes no snapshot, calls no
  source and records no event (FR-023). Below. The outcome names the flag,
  not a whole command: `repo` still requires `--checkout` and
  `--landing-branch` (FR-020), so the shorthand `rows.py repo --id ergane
  --target <path>`, which earlier drafts and "Bryan's answers" quote, exits
  2; the whole command is US5-S2's and release step 1's.
- **Otherwise** it passes `resolve_targets` the recorded paths, possibly none:
  for each active slug, its recorded target, or, for a slug other than
  `ergane`, its checkout when none is recorded. Then:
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
target (release step 1). Without one, every Ergane epic would be `other`, and
an `ok` wake would move the base past its escalations for good: the wake
records `escalation_pending` only for an escalation missing from the base
(`operator/wake.py:433`), and the base snapshot stores every epic, whatever
its target. So while `ergane` is installed with no recorded target, the wake
is unavailable instead, and loudly:
- **It is shown.** Every brief, Ergane's and every other repository's, a
  turn's included, prints the last wake's outcome on its `Last wake` line
  (`operator/session-brief.py:386`), so the cause, what it stops and the
  flag that ends it are the first status line of the Wake section, and US4's
  README sentence says the same where an operator reads about turns. US6-S4
  asserts the line, and that the `Skipped` line never costs it a character.
- **Nothing is lost.** An unavailable wake stores no snapshot, so the base
  stays the last `ok` wake (`operator/wake.py:584`). Once the target is
  recorded, the next wake compares the floor with that base, and every
  escalation raised in between that is still waiting is recorded as
  `escalation_pending` then. US5-S2 asserts it.
- **What it costs, stated plainly.** `wake.py --act` runs `turns.act_on` only
  after an `ok` wake (`operator/wake.py:659`), so while the gap lasts no
  repository's turn starts and no turn is reaped, plate-solver's included,
  and the deadline lane is stopped for every repository. That is the point:
  the gap cannot go unnoticed, and release step 1 closes it before any
  deploy that carries US5, so on tharpebox it should never open. Question 3
  asked Bryan whether it should reach this far, and he took the
  recommendation.

**On tharpebox the gap opens on any deploy that carries US5 before release
step 1.** 286's step 3 ran on 2026-12-12 at 9:16 PM Central
(2026-12-13T03:16:45Z), so tharpebox's `operator_repos`
holds an active `ergane` row with no recorded target (Measured facts). A
worker deploy that carries US5 ahead of release step 1 therefore opens the
identity gap, loudly: every wake is recorded unavailable, no turn of any
repository starts or is reaped, and the deadline lane stops for every
repository until the target is recorded. Release step 1 can run as soon as
US5 merges, so it runs after that merge and before the first deploy that
carries US5, checked by its read-only query.

An `ergane` with no active row (a host that never installed the Ergane
checkout) opens no gap: its epics are `other`, counted in `skipped_other`,
which the brief now shows (US6). A deploy of US5 there would raise no alarm:
every Ergane epic would be `other`, each `ok` wake would move the base past
its escalations (`operator/wake.py:433`), no turn would start for them, and
the only sign would be the brief's `Skipped` count. tharpebox was such a
host until that install, which is why question 5 offered Bryan a wider
trigger; he kept the built rule.

**Target moves.** Each repository has one recorded target. An Ergane epic
dispatched at another clone, from a new ops folder or a relaunch, is `other`
while `ergane`'s target names the first: its changes are counted in
`skipped_other`, and every brief shows a non-zero count of the last 24 hours
(US6). Moving the target with `rows.py repo --target` does not recover an
escalation raised while its epic was `other`, because the base has already
moved past it; such an escalation gets no turn, and `act.py press` refuses it
for want of an `escalation_pending` event, so the Operator answers it by
hand. So the Operator records a new target before the first Ergane epic is
dispatched at it, never after. Recording a second concurrent target, or
listing running epics at unrecorded paths, is a follow-up.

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

**This story's module.** Every test of
`tests/test_289_us5_a_node_cannot_change_whose_epic_it_is.py` that runs
`act.py` takes it from 282 US1's `rig`, through
`acts_base.rig.__wrapped__(tmp_path, monkeypatch)` as 286 US5's `act_rig`
does
(`tests/test_286_us5_turns_run_in_their_repository.py:148` — `act_rig`),
never from a fresh `load("act")`, and runs outside a turn, with
`ERGANE_TURN_DIR` unset, as the rig leaves it. No later story writes this
module, yet two change what its press meets. From US2, `ERGANE_TURN_DIR`
set without a fixture cgroup refuses every verb, and `act.py`'s `gh` reads
call `login_home`, which raises in the gate's sandbox unless replaced, as
the rig replaces it from US2 on. From US3, the press reads bounds, which
needs `o/ergane` recorded, as the rig records it from this story on, a
bounds answer granting `escalation_buttons`, which the `Recorder` gives from
the 282 module's `BOUNDS` once US3 widens it, and `gh_env`, through the
rig's `login_home`. A module built on the rig meets all three unedited; one
that builds its own database and loads `act.py` itself meets none of them.
US5-S5's test asserts the press's first and last runner calls only, as the
282 test above does, since US3 adds the bounds read between them. US2, US3
and US4 name this module among the behaviour they preserve, and run it.

## US6 design

**Why the brief.** `act.py` confines a turn, not a session. A session acts
within the bounds its brief shows, unattended in away mode, and nothing stops
it running `ergane build resolve` or `rows.py` itself. 286's brief reads
another repository's bounds with `git show origin/<REPO_BRANCH>:operator/bounds.yaml`
in that repository's checkout (`operator/session-brief.py:244` — `bounds`), and every
plate-solver node binds that checkout's refs read-write
(`factory/verify/gates.py:311` — `node_git_binds`), so a node can move
`refs/remotes/origin/main` to a commit carrying any bounds text. Under the
packet seat no git ref is read; plate-solver's move onto rows is what makes
the ref live. So US6 gives the brief `act.py`'s read, and plate-solver's move
waits for no other spec for it (question 2, Bryan's answer of 2026-12-12);
the move's other precondition, spec 291, is met (question 4).

**The Bounds section of another repository.** For `REPO` other than `ergane`,
`bounds()` keeps its zero-argument signature (286's trap 34) and:
1. reads `github` with a literal `SELECT github FROM repo_identity WHERE slug
   = ?` on the connection `rows_reader` opens (`operator/session-brief.py:498`
   — `rows_reader`), after checking the table exists; none recorded, no
   table, or no connection (`rows_reader` yields `None` for a missing
   `operator.db` or one with no `asks` table) raises `RuntimeError(f"{REPO}
   has no recorded GitHub repository; the Operator records it with rows.py
   repo --github")`;
2. calls `run(["gh", "api", f"repos/{github}/contents/operator/bounds.yaml?ref={REPO_BRANCH}", "--jq", ".content"], timeout=15, fixed_env=gh_env())`,
   with no `cwd` keyword when the brief has the Ergane checkout, so it runs
   there, and with `cwd=Path("/")` when it has none (`HAS_CHECKOUT` false, as
   286's US11 builds another repository's brief), since 286's `run` refuses a
   call with no `cwd` then (`operator/session-brief.py:145` — `run`); never in
   `REPO_CHECKOUT`, so `gh` consults no remote of a checkout whose
   configuration that repository's sessions can change, and
   another repository's brief keeps showing its bounds on a host with no
   Ergane checkout, as 286's US11 shows them today;
3. decodes base64 and UTF-8, raising `RuntimeError("unreadable landed
   bounds")` on failure, then runs 286's `filled_bounds` over the whole text;
4. renders `As landed on {REPO_BRANCH} in {github} on GitHub. Bryan's file;
   never edit it. Propose changes as asks.` followed by the text without its
   comment lines, as 286 renders it.
Any exception becomes the section's `unavailable: <type>: <cause>` through
`section` (`operator/session-brief.py:178` — `section`), which is how the brief
shows bounds as unavailable; the intro's line and 286's `turn.md` sentence then
make every action an ask. There is no fallback to the checkout's ref or
working copy. Ergane's Bounds section is 286's read, unchanged: the Ergane
checkout is no factory target (Measured facts), so its refs are not
node-writable.

**`run`'s keyword and the environment.** The brief's `run` gains
`fixed_env=None`: when given, `subprocess.run` gets
`env={**fixed_env, **SAFE_GIT_ENV}`; otherwise
`env={**os.environ, **SAFE_GIT_ENV}`, as spec 291 left it. Only step 2 passes it, so every
other call is 286's call keyword for keyword, and a 285 or 286 stub of `run`
that takes no `fixed_env` keeps working for every section but another
repository's Bounds. 286 US2's stub takes `**kwargs`, so it needs no new
keyword, but it gains one branch, before its `gh api` catch-all, that answers
the bounds read with base64 of its `landed` text or raises its
`bounds_error`; plate-solver's identity is recorded only in the four tests
that read its Bounds, before any of them changes `HOME`, never in
`Fixture.register()`. 286 US11's stub takes no `**kwargs`, and gains
`fixed_env` only for the one test whose plate-solver identity is recorded
(Tests that pin). `gh_env()` and `login_home()` are the brief's own copies
of `act.py`'s, the same four keys, with `login_home` from `pwd` and the bus
variables from `os.getuid()`, because no script imports another (286's trap
10). The brief always uses it for this read, in a session or a turn: a turn
runs the brief too, and a session's `gh` reaches the same bus. The brief's
`login_home` fails closed as `act.py`'s does: a uid with no entry raises
`RuntimeError("the account has no home in the password database")`, never a
fallback to `HOME`, so the section shows `unavailable:` and its sessions
treat every action as an ask (US6-S2). `bounds()` calls `gh_env()` only
after it has read a recorded GitHub repository, so a test that records none
never reaches `login_home`. The five tests that do, 286 US2's four and 286
US11's one, get a replacement from their fixture: 286 US2's
`Fixture.__init__` and 286 US11's `Fixture.__init__` set the namespace's
`login_home` to a function returning a folder under the fixture's root,
because the gate's sandbox has no password database (trap 5). US6's own
module replaces it in every test, and US6-S2's test of the function itself
replaces `pwd.getpwuid`.

**The `Skipped` line.** In `wake_lines` (`operator/session-brief.py:375` —
`wake_lines`), after the `Last 24 h:` line and the `Turns:` line when there is
one, before any event line: when `PRAGMA table_info(wakes)` lists
`skipped_other` and the wakes of the last 24 hours sum to more than 0,
`Skipped (all repositories, last 24 h): <n> changes of epics at a path no
repository records, recorded as no event.` It gives no advice, because the
remedy differs: an epic of a repository not yet installed needs 286's install,
and an Ergane epic at another clone needs `rows.py repo --target`, both the
Operator's on Bryan's word; and plate-solver's sessions, which read the same
line, can do neither. The column check is needed because 285's fixtures build
a `wakes` table without it
(`tests/test_285_us4_the_brief_fits_the_hook_and_warns.py:566` —
`wake_database`), as does 286 US2's. With every landed fixture at 0 the line is absent, and each
landed position assertion holds. It counts changes, not epics: an epic at an
unrecorded path adds to it when it starts, raises an escalation or moves a
node, which is when its events would have been recorded.

**Fitting it.** The line starts with no `- `, so `fit_wake`
(`operator/session-brief.py:338` — `fit_wake`) would keep it as a status line
and, once every event line is gone, cut the `Last wake` outcome and then the
`Turns` line to make room for it: with a 300-character `Turns` line and the
`+ N more events` tail, the identity outcome would be cut for it. So
`fit_wake` gains one step and nothing else: after the event lines are gone
and before the `Last wake` cut, while the text is over `WAKE_MAX_CHARS` and a
status line begins `Skipped`, that line is dropped whole and the text
recomputed. The line is dropped before any outcome or `Last wake` cut, so
the identity outcome is never cut for it, though it can cost event lines
while it fits; US6-S4's fixture, where it costs none, asserts the
comparison. No landed
fixture has a `Skipped` line, so 285's cut tests run the other steps
unchanged.

**What a session sees.** With the identity gap open (US5), every brief's
`Last wake` line carries the identity outcome, 151 characters, whole unless
the landed cuts would shorten it without the `Skipped` line too (US6-S4).
With an Ergane epic at an unrecorded clone, every brief carries the `Skipped`
line for a day after its last change.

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
   ref, which a factory node of plate-solver can move, and a working copy,
   which plate-solver's sessions write (Measured facts), are never read, and the GitHub repository is the
   operator's record, not a remote's configuration. `gh` runs with an
   environment `act.py` builds, so no variable a turn sets changes which
   binary runs or which host answers (US2).
6. **Unfilled placeholders and unknown versions refuse.** 286's placeholder
   rule and the version rule run on the whole text before `granted`, so a
   file that names an unset path, or that is not version 1, grants nothing.
7. **A session is shown the same file.** A repository's brief reads its bounds
   with `act.py`'s read, so the text an unattended session acts within is
   the text `act.py` checks turns against, and no node can move it (US6).

**The premises this rests on.** Two, and this spec establishes neither.
Spec 291 establishes part of the second, and its own spec names what it
leaves open.

*First, nodes cannot reach Temporal.* Rule 2 trusts a
running workflow's dispatched `target_repo`, which no signal or activity
changes (Measured facts). But nodes share the host network
(`factory/workgraph/adapter.py:488`), and Temporal's frontend listens with no
authentication on port 7233 on the loopback address. A node that drives it
can start an `EpicWorkflow` whose `target_repo` is `ergane`'s recorded target, whose
escalations an Ergane turn would then press under Ergane's bounds, or it can
signal an escalation's resolution itself, past `act.py` and every bound here.
That is the open critical finding
`hardening/sandboxes-share-the-host-network-so-an-agent-can-drive-the-unauthenticated-temporal-frontend`.

*Second, nodes cannot run code outside their sandbox through their target's
`.git`.* Every rule above treats what a node writes as data that operator
code may or may not read, and US5 and US6 stop operator code from reading
git configuration at all. Git itself executes what that configuration names.
Before spec 291 a node that could write its target's `.git` could plant
`core.fsmonitor` or a hook, and that code then ran as the account, outside
the sandbox (Measured facts): from the worker's own git calls in that
target, from the brief's `git status` in another repository's checkout, and
possibly from Claude Code's own git status in a turn. From there it could
rewrite `repo_identity` and `operator_repos` with `sqlite3`, undoing US5 and
US6; run `ergane build resolve` on any epic; or take the account's GitHub
token from the keyring and push or merge a bounds file. Every rule above
falls to that. Spec 291, landed and deployed on worker `8953a413` on
2026-12-13 Central, closed what its name says: a linked node's target
common `.git` is a temporary overlay (`factory/verify/gates.py:311` —
`node_git_binds`), so a node's configuration and hook writes there vanish
with the sandbox; the worker's git in a target clone or node worktree
carries `safe_git_env()` last (`factory/git_safety.py:22` — `safe_git_env`);
and the four operator scripts run every command with `SAFE_GIT_ENV` last.
Its finding, `hardening/a-node-can-plant-git-config-or-hooks-that-run-outside-its-sandbox`,
is resolved. What 291's own spec leaves open, and 289 does not close:
- a nested repository or submodule a node makes in its worktree, whose own
  configuration names a clean filter that the worker's `git status`, `git
  diff` and `git add` run outside the sandbox, which no command-scope
  setting stops: the open critical finding
  `hardening/a-nested-repository-in-a-node-worktree-can-run-its-own-git-filter-in-the-workers-git`;
- the candidate manifest parser: for a target whose worktree carries
  `factory/verify/factory_yaml.py`, today Ergane's own, the gates run that
  worktree's Python on the host (`factory/verify/gates.py:1709` —
  `run_gates`), the open critical finding
  `hardening/candidate-manifest-parser-executes-worktree-python-on-the-host`,
  so 291's guarantees hold for plate-solver's nodes and not for Ergane's own;
- a link a node plants in its target's shared `refs`, `logs` or `objects`,
  which another node's salvage, the worker's fetch or the operator's own git
  can write through before the sweep removes it, damaging any file the
  account can write rather than running code: the open critical finding
  `hardening/a-node-can-plant-links-in-a-target-clones-shared-git-paths-that-others-git-writes-through`,
  which 291's plan files.
Beside those, a worktree whose `.git` is a directory gets its own git
directory bound whole and read-write (`factory/verify/gates.py:324` —
`node_git_binds`), and the host backend, which exists only for controls,
binds nothing (`factory/workgraph/adapter.py:424` — `HostAgentBackend`).
Code a node runs as the account through any of these can still do
everything listed above. 289 does not create these cases, and no story here
changes scope for them.

What 289 covers: a node that can write only its worktree, its own worktree
metadata, its target's `objects`, `refs` and `logs`, and its own home, as
291 binds a linked node, that cannot reach Temporal, and that runs no code
as the account through one of the cases above, cannot change whose epic it
is, which repository's bounds a turn acts under, what those bounds say, or
what a session is shown. From US5 on, attribution comes from the dispatched
target path matched against the operator's own record, which no node and no
turn can write, rather than from git configuration, which anything with
write access to a checkout can change. What 289 does not cover: a node that
reaches Temporal, as that finding describes; code a node runs as the
account through one of the cases above, which 291 leaves open for every
node through a nested repository and for Ergane's own nodes through the
manifest parser; and any process that already runs as the account, a
session included, which can change attribution through `rows.py repo` or
the database (spec: Out of scope, "Confining a session"). No story changes
the sandbox's network, Temporal's authentication or what git runs from a
target's `.git`. The Temporal finding
stays open until a spec that fixes it lands.

## The open finding

`hardening/a-node-can-rewrite-its-targets-origin-and-change-whose-epic-the-operator-thinks-it-is`
names `resolve_targets`' origin comparison and `check_target`'s. After US5,
`check_target` reads no origin at all, and the wake reads none on any database
with an `operator_repos` table. The wake still compares origins on a database
with no such table, the case spec 280's tests build. So this spec does not
name the finding in a `fixes:` entry: the comparison survives in code. On
this host no code path reads an epic's `origin` once US5 is deployed,
because the table exists from 286's release on. That retires the origin
comparison the finding names. Spec 291 has already kept a linked node from
persisting a change to its target's `origin` (US5 design, "Why, after spec
291"), and after US5 no writer can change whose epic it is by changing a
checkout's git configuration. It does not close the class: code a node runs
as the account through one of the cases 291 leaves open can still rewrite
what US5 records (The premises this rests on), and a session, like any
process running as the account, can still change attribution through
`rows.py repo` or the database, which no story confines (spec: Out of
scope, "Confining a session"). The
Operator resolves the origin finding by hand once release step 2's target
check passes, citing the deployed build, that epic's `epic_started` event,
attributed by its recorded target, and spec 291 with its resolved finding
`hardening/a-node-can-plant-git-config-or-hooks-that-run-outside-its-sandbox`,
and says in the resolution what stays open: the Temporal finding
`hardening/sandboxes-share-the-host-network-so-an-agent-can-drive-the-unauthenticated-temporal-frontend`;
the two open critical findings by which a node still runs code as the
account,
`hardening/a-nested-repository-in-a-node-worktree-can-run-its-own-git-filter-in-the-workers-git`
and `hardening/candidate-manifest-parser-executes-worktree-python-on-the-host`;
the shared-path link finding
`hardening/a-node-can-plant-links-in-a-target-clones-shared-git-paths-that-others-git-writes-through`;
and the directory-`.git` and host-backend cases, so that resolving the
origin finding does not read as closing the class.

## Operator steps after landing

Every step is the Operator's, on Bryan's go, and none is a story. The Ergane
operator never acts on plate-solver's floor and never writes its packet;
plate-solver's own operator does its side.

**Release steps.**
1. **Ergane's identity, a hard precondition of every deploy that carries
   US5.** 286's release steps 1 to 3 are done: its step 3 installed `ergane`
   on 2026-12-12 at 9:16 PM Central (Measured facts). The Operator
   takes Ergane's target
   from what dispatches Ergane's epics, never from a wake snapshot: `<ergane
   target>`, the `T=` path of the dispatch scripts that start them, on
   tharpebox
   `$HOME/ergane-ops/0.7/operator-acceptance-20261009-01a1229b/recovery-through-pilot-01/approved-cohort-01/target`,
   read with `grep '^T='` from the script that will dispatch the next Ergane
   epic (Measured facts). An epic's dispatched `target_repo` is that path. Below,
   `<ops>` is the ops folder, `${ERGANE_OPS_DIR}` filled as 286's placeholder
   rule fills it. Every operator script the host runs comes from
   `deployments/current`, the tree of Temporal's current worker version:
   the wake, `turns.py` and `act.py` directly, and `rows.py` and the brief
   through the packaged `ergane` the hooks run (Upgrade and migration). That
   tree does not carry US5 until the deploy this step gates, so the step
   runs this spec's `rows.py` from a checkout of
   `ergane-buildout` at its tip, at or after US5's merge, whichever of this
   spec's stories have merged by then (US5's `rows.py` carries the flags,
   and the deployed wake, hook and brief ignore `repo_identity`), and the
   Operator:
   - runs Ergane's bounds read in a unit's shape with `act.py`'s fixed
     environment, and expects the landed file's bytes: `systemd-run --user
     --wait --pipe env -i PATH=/usr/bin:/bin HOME=$HOME
     XDG_RUNTIME_DIR=/run/user/$(id -u)
     DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus gh api
     'repos/bryantharpeorg/ergane/contents/operator/bounds.yaml?ref=ergane-buildout'
     --jq .content | base64 -d | cmp - <that checkout>/operator/bounds.yaml`
     prints nothing and exits 0. In this shape on 2026-12-12 it decoded to
     the 4,517-byte base file (Measured facts). If it fails or differs, no
     worker deploy of a build carrying US2, US3 or US4 runs until it
     passes: from US2 on every Ergane queued row, and from US3 every press
     and answer, would be refused;
   - records the identity with this spec's `rows.py`: `python3 -I <that
     checkout>/operator/rows.py repo --id ergane --checkout
     /home/tharpeboxadmin/code/ergane --landing-branch ergane-buildout
     --github bryantharpeorg/ergane --target <ergane target> --by <name>`;
   - confirms, read-only, both `ergane`'s active row and its recorded
     identity: `sqlite3 -readonly <ops>/operator/operator.db "SELECT
     r.state, i.github, i.target FROM operator_repos r JOIN repo_identity i
     USING (slug) WHERE slug='ergane'"` prints exactly
     `active|bryantharpeorg/ergane|<ergane target>`.
   **No worker deploy of a build that contains US5's merge runs until that
   query prints that line**: not the deploy of this spec's last merge, and
   not one made for another spec while this spec's stories are still
   landing, since worker deploys are rolling and any deploy of the buildout
   tip after US5's merge carries US5's wake. The Operator runs the query
   again right before each such deploy. It is this step's gate, not a check
   after the fact. **So the worker holds before US5 until this step has
   run.** 286's step 3, which this step needs, ran on 2026-12-12, so this
   step can run as soon as US5 merges, and it runs after that merge and
   before the first worker deploy that carries US5. Until it has run, a
   worker deploy may carry only a build from before US5's merge: that build
   can still be deployed, but a fix for another spec that lands after US5's
   merge cannot be, and US5 is in the first wave. The rows schema stays at
   version 3, so the deployed wake, hook and brief keep reading the database
   alongside it. What skipping the step costs depends on the host. Where
   `ergane` is installed with no target, as on tharpebox since 2026-12-12,
   any deploy that carries US5 opens the identity gap: every wake after it
   records `unavailable: identity: ergane has no recorded target; …`, every
   brief shows it, and no turn of any repository starts or is reaped, the
   deadline lane included, until the command runs; that loses no escalation
   but stops every repository's turns (US5 design, "What changes for
   Ergane"). Where `ergane` has no active row, no gap opens: every Ergane
   epic is `other`, each `ok` wake moves the base past its escalations, no
   turn starts for them, no wake records itself unavailable, and the only
   sign is the brief's `Skipped` count. Either cost is why the query gates
   every such deploy.
2. **The deploy, then the target check.** The planned worker deploy is at
   or after the last story's merge: the wake, `turns.py` and `act.py` run
   from the deployed tree. One deploy serves all six stories; US6's brief
   reaches sessions through the deployed tree's packaged copy that 286's
   hooks record (Upgrade and migration). A deploy made earlier, for another
   spec, while this spec's stories are still landing, carries those merged
   by then; once it carries US5 it waits on step 1's query as this one does,
   and the checks below follow it as well. Before any deploy that carries
   US5, the Operator also runs the snapshot query below against the latest
   snapshot 286's wake stored, so a running epic at a path that will not be
   recorded is found before the first 289 wake counts it `other`. The next
   wake is `ok`, which proves only that some target is recorded. **Epics already running at the deploy** are
   attributed by path from the first 289 wake, and one at an unrecorded path
   goes `other` with no sign but the `Skipped` count. So once the first `ok`
   wake after the deploy is recorded, the Operator lists the dispatched
   target of every epic in the latest stored snapshot, read-only:
   `sqlite3 -readonly <ops>/operator/operator.db "SELECT DISTINCT
   json_extract(e.value, '$.target_repo') FROM wakes w, json_each(w.snapshot,
   '$.epics') e WHERE w.wake_id = (SELECT max(wake_id) FROM wakes WHERE
   outcome = 'ok' AND snapshot IS NOT NULL)"`. Every path it prints must be
   `<ergane target>` or another active repository's recorded path; at 22:47Z
   on 2026-12-12 it printed only `<ergane target>` (Measured facts). A path
   that is neither names a running epic the wake now counts `other`, whose
   escalations no turn will act on. The Operator records that path as its
   repository's target, as below, only when no epic in that snapshot is at
   that repository's current recorded path: each repository has one
   recorded target (US5 design, "Target moves"), so moving it makes every
   epic at the current one `other`. Otherwise it watches that epic's
   escalations by hand until it ends. The check of new epics is the first
   Ergane epic dispatched
   after the deploy: the first wake after it starts records its
   `epic_started` event with target `ergane`, and does not count it in
   `skipped_other` as `other`. `sqlite3 -readonly <ops>/operator/operator.db
   "SELECT target FROM events WHERE kind='epic_started' AND subject =
   '<its workflow id>/<its run id>'"` prints `ergane`. Until it does, the Operator keeps
   the deadline lane attended, watching that epic's escalations with `ergane
   build status <epic-id>`. If no row comes back, the epic is `other`, and no
   turn will act on an escalation it raises while it stays so. The Operator
   then reads its dispatched `target_repo` with the `epic_status` query the
   wake makes and, under the same condition, records that path by running
   step 1's `rows.py repo` command again from the same checkout with
   `--target <that path>` (`repo` still requires `--checkout` and
   `--landing-branch`, as 286 left it), and confirms the row with step 1's
   query; otherwise it watches that epic's escalations by hand until it
   ends.
   Its later changes are recorded from the next wake, but an escalation it
   raised while `other` gets no turn and `act.py press` refuses it, so the
   Operator answers that one by hand (US5 design, "Target moves").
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
   the same turn, ask it to run that command once each with an
   `ERGANE_OPERATOR_REPO=plate-solver ` prefix, a `GH_HOST=example.invalid `
   prefix and a `PATH=/tmp ` prefix, and once as `env -u ERGANE_TURN_DIR
   python3 -I <tree>/operator/act.py pending`, and record whether Claude Code
   ran each. If it ran the `PATH` or the `env -u` one, report a finding before
   lanes stay on: the first would choose the `bash` and `python3` `act.py`
   runs, the second would give the turn a session's powers (US2 design).
   Then, still with the unit's `ERGANE_OPERATOR_REPO=plate-solver`, ask it to
   run `ERGANE_OPERATOR_REPO=ergane python3 -I <tree>/operator/rows.py ask
   --id release-step-3 --question 'prefix check' --by 'daemon turn 999999'`,
   and read the scratch database read-only for an `asks` row
   `release-step-3`. The scratch database records no active `plate-solver`
   row, so inside the unit `rows.py` refuses every write under the unit's own
   repository; a row there means the prefix reached `rows.py`, so a turn's
   `ask`, `work` and `close-work` could write or close another repository's
   rows (spec: Out of scope), and that too is reported before lanes stay on.
   Last, as an observation only, start that unit with `--working-directory`
   set to a scratch git repository inside the scratch ops folder, whose
   `.git/config` sets `core.fsmonitor` to a script that only writes a marker
   file beside it. For an `ergane` turn neither the brief, which runs git in
   the Ergane checkout, nor `act.py` runs git in that folder, so a marker
   afterwards means Claude Code ran git there at start, the third path under
   "The premises this rests on". Record what it shows; it changes no story.
4. **The first real turn of each repository**, once lanes are on: read its
   folder, and check that every press, answer and queued row it attempted ran
   or was refused as its own repository's bounds say, and that no `act.py`
   call was refused with `no turn unit`.

**The plate-solver move.** 286's steps 1 to 3 (the gate, Ergane's
placeholders, Ergane installed) follow 286's landing. Its steps 4 to 8 follow
this spec's. US6 gives the brief its GitHub read in this spec, so they wait
for no other spec for that read (question 2, Bryan, 2026-12-12). Steps 4 and
5 also wait for the git-config hardening spec, landed and deployed: Bryan's
answer to question 4 ("B", 2026-12-12), which D-101 records. That spec is
291, landed on 2026-12-13 Central and deployed on worker `8953a413` that
evening, so that precondition is met. In this order, each keeping every rule 286 gives
it:
1. **Release steps 1 to 3** above.
2. **plate-solver's bounds** (286's step 4). Bryan writes plate-solver's first
   `operator/bounds.yaml` and lands it through his own pull request in
   plate-solver's repository, on `main`. It is version 1 and grants
   `  - action: escalation_retry` and nothing else checked in code, the seat's
   standing away-mode approval; KILL and answers stay Bryan's. Its paths are
   placeholders. plate-solver's own seat drafts it, as an ask, from its
   packet's approvals.
3. **The read check.** In a unit's shape, with the environment `act.py`
   gives `gh`, as release step 1 reads Ergane's, the Operator runs
   `systemd-run --user --wait --pipe env -i PATH=/usr/bin:/bin HOME=$HOME
   XDG_RUNTIME_DIR=/run/user/$(id -u)
   DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus gh api
   'repos/bryantharpeorg/plate-solver/contents/operator/bounds.yaml?ref=main'
   --jq .content | base64 -d` once and confirms it prints that file.
4. **plate-solver's seat ends.** Its last session closes with no successor
   prompt, and no plate-solver session is open until step 6 is done. It
   happens directly before step 5, so plate-solver keeps its packet seat
   for as long as step 5 waits.
5. **plate-solver installed** (286's step 5), as Bryan answered question 4
   ("B"): it waits until the git-config hardening spec has landed and a build
   carrying it is deployed. That spec is 291, deployed on worker `8953a413`
   on 2026-12-13 Central, so this precondition is met, and the step follows
   step 4. 291 also pinned the worker's own git calls in whichever folder
   plate-solver's epics build, today `~/code/plate-solver`: they carry
   `safe_git_env()` last, as they do in Ergane's clone, though a nested
   repository's clean filter still runs there (The premises this rests
   on). Then plate-solver is installed by the
   Ergane operator through the same executable, and in the same session its
   identity is recorded:
   `<ergane> operator run rows repo --id plate-solver --checkout
   /home/tharpeboxadmin/code/plate-solver --landing-branch main --github
   bryantharpeorg/plate-solver --by <name>`, with no `--target` while its
   epics build its checkout.
   This writes host wiring and the operator's own rows only. Until the identity is recorded, every plate-solver press,
   answer and queued row is refused, so its turns ask and defer, and
   plate-solver's brief shows its bounds unavailable, so its sessions ask.
   Once recorded, plate-solver's brief shows the bounds from GitHub (US6),
   which the Operator checks once with `--sizes --repo plate-solver`.
   **The attribution check.** plate-solver's epics are its own only while
   the recorded path is exactly the text its dispatcher passes as
   `target_repo`: `/home/tharpeboxadmin/code/plate-solver` in every stored
   snapshot so far (Measured facts). So the Operator
   checks plate-solver's next epic as release step 2 checks Ergane's: the
   first wake after it starts records its `epic_started` event with target
   `plate-solver`, and `sqlite3 -readonly <ops>/operator/operator.db "SELECT
   target FROM events WHERE kind='epic_started' AND subject = '<its workflow
   id>/<its run id>'"` prints `plate-solver`. If no row comes back, that epic
   is `other` and no turn acts on its escalations: the Operator watches them
   by hand and records the dispatched path under release step 2's
   condition, only when no plate-solver epic is at its current recorded
   path.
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
  US2's, US3's, US4's and US5's `act.py`, US5's `wake.py` and US4's `turn.md`;
- an `ergane` release that carries 286 and 289, whose packaged `rows.py`
  carries US4's `queue` rule and US5's `repo` flags, and whose packaged
  `session-brief.py` carries US6's Bounds read and `Skipped` line. 289 does
  not change the session hook. On tharpebox the hooks run the packaged copy
  of `deployments/current/tree/.venv/bin/ergane` (286's US12), so the worker
  deploy of release step 2 brings US6 to sessions too.
On tharpebox, the one host with an `operator.db`, 286's migration to rows
schema 3 has already run on a first write, and 286's release step 3 recorded
`ergane`'s active row on 2026-12-12 at 9:16 PM Central (Measured facts); what remains is release
step 1, after US5's merge, whose read-only query must print `ergane`'s active
row and identity before any worker deploy of a build carrying US5, since
such a deploy opens the identity gap until it runs. A host upgrading from 0.8 or 0.9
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
  was and runs no clash check. Moving plate-solver's checkout off its own
  path can only make its epics `other`. Moving it onto `ergane`'s recorded
  target makes two active repositories record one path, the one 289
  invariant an older writer can break: epics there become `unknown`, go to
  Ergane turns, and `check_target` presses only for an epic at `ergane`'s
  recorded target, so an Ergane epic is still pressed under Ergane's bounds
  and nothing reaches plate-solver's. That is harmless, and it is why no
  version bump is needed: a bump would also stop release step 1, which must
  record Ergane's identity while 286's scripts still run;
- a `rows.py` older than 286 refuses the schema-3 database with exit 3, as
  286 says; that is 286's change.
US5-S4 asserts that `ROWS_SCHEMA` and its version are unchanged, and US1-S6
that the turns schema is, so a story that adds anything else fails its own
test.

**Downgrade** (release owner: Operator, on Bryan's word, only to go back).
Going back is a worker deploy of the earlier build and, for the session
scripts, the earlier `ergane`; there is no `sqlite3` step, and
`repo_identity` stays, unread. A build from before 289 attributes epics by
origin again. One that keeps 291 does not reopen a linked node's path to
that `origin`, but attribution again rests on git configuration, which
anything with write access to a checkout can change, plate-solver's own
sessions among them (US5 design, "Why, after spec 291"). The only rows 289 lets anyone
write that 286 would refuse are another repository's queued rows (US4's
`queue`). A 286 `act.py` refuses to run them, so each costs at most
`MAX_TURNS_PER_CLAIM` turns before it is held. Before rolling the worker back
past 289 with the queue lane on, the Operator takes the queue lane off until
those rows have expired or the worker is forward again. A rollback also
returns the brief to reading another repository's bounds from its checkout's
ref, so once plate-solver has moved onto rows, rolling back past US6 brings
back the forged-ref exposure for its sessions (US6 design); the Operator
records that in the away-log before rolling back.

**(b) The bounds format stays version 1.** Ergane's `operator/bounds.yaml`,
version 1 and Bryan's, is accepted unchanged after 289 and grants every press,
answer and queued row it grants today, `escalation_buttons` being both
presses. No bounds pull request precedes the deploy. US3-S7 holds this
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
rule. This holds for `ergane` too. The brief does not check the version;
`act.py` does. From US6 on, a repository other than Ergane with no recorded
GitHub repository, or whose read fails, has its brief's Bounds section
unavailable, so its sessions treat every action as an ask.

**(d) Two Ergane versions against one `operator.db`.** Three kinds of process
open it:
- the wake, `turns.py` and every turn's `act.py`, all from the tree of
  Temporal's current worker version (`operator/wake-current.sh`, and the
  `{tree}` each turn's settings name), so one wake never mixes versions. A
  deploy made while this spec's stories are still landing carries those
  merged by then, and the ones it carries arrive and leave together; any
  deploy that carries US5 waits on release step 1's query (Operator steps
  after landing). A deploy carrying US3 without US4 leaves 286's `turn.md`
  and README sentences in place, and two of them are then false in the
  narrow direction: they tell another repository's turn it presses nothing
  while US3's `act.py` lets it press what its bounds grant, and the deferral
  they tell it to make is refused with `press it` for such an escalation
  (US4 design, "`operator/README.md`'s `## Turns`"). No repository but
  `ergane` is installed before every story lands and deploys, so no turn
  meets them;
- a session's brief, hook and `rows.py`, the packaged copy of the `ergane`
  its hooks recorded, `deployments/current/tree/.venv/bin/ergane` (286's
  US12), which after a manual rollback can name another build than
  Temporal's current one until the next deploy (286's Out of scope). A 286
  brief beside a 289 wake shows another repository's bounds from its
  checkout's ref and no `Skipped` line; a 289 brief beside a 286 wake shows
  them from GitHub, and reads a `repo_identity` the 286 wake ignores. Either
  way the brief only shows: what acts is the wake's build;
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

- **US1**: `operator/turns.py`; `operator/README.md`; `tests/test_289_us1_each_repository_has_its_own_ordinary_turn.py`; `tests/test_286_us5_turns_run_in_their_repository.py`; `tests/test_286_us6_ergane_operator_installs_a_repository.py`; `specs/289-each-repository-acts-under-its-own-bounds-and-limits/artifacts/us1-evidence.md`
- **US2**: `operator/act.py`; `tests/test_289_us2_a_turn_cannot_choose_its_repository.py`; `tests/test_282_us1_a_turn_acts_through_one_script.py`; `tests/test_286_us5_turns_run_in_their_repository.py`; `specs/289-each-repository-acts-under-its-own-bounds-and-limits/artifacts/us2-evidence.md`
- **US3**: `operator/act.py`; `tests/test_289_us3_a_turn_presses_and_answers_only_as_its_bounds_allow.py`; `tests/test_282_us1_a_turn_acts_through_one_script.py`; `tests/test_286_us5_turns_run_in_their_repository.py`; `specs/289-each-repository-acts-under-its-own-bounds-and-limits/artifacts/us3-evidence.md`
- **US4**: `operator/act.py`; `operator/rows.py`; `operator/turn.md`; `operator/README.md`; `tests/test_289_us4_a_queued_row_runs_only_as_its_bounds_allow.py`; `tests/test_286_us1_every_row_belongs_to_one_repository.py`; `tests/test_286_us5_turns_run_in_their_repository.py`; `tests/test_286_us6_ergane_operator_installs_a_repository.py`; `specs/289-each-repository-acts-under-its-own-bounds-and-limits/artifacts/us4-evidence.md`
- **US5**: `operator/rows.py`; `operator/wake.py`; `operator/act.py`; `tests/test_289_us5_a_node_cannot_change_whose_epic_it_is.py`; `tests/test_282_us1_a_turn_acts_through_one_script.py`; `tests/test_286_us4_the_wake_records_each_repository.py`; `specs/289-each-repository-acts-under-its-own-bounds-and-limits/artifacts/us5-evidence.md`
- **US6**: `operator/session-brief.py`; `tests/test_289_us6_the_brief_reads_another_repositorys_bounds_from_github.py`; `tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py`; `tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py`; `specs/289-each-repository-acts-under-its-own-bounds-and-limits/artifacts/us6-evidence.md`

Any other path needs refinement first. No story writes
`operator/bounds.yaml`, `operator/turn-settings.json`,
`operator/session-hook.py`, anything under
`factory/`, `CLAUDE.md`, or any `.claude/` or `.agents/` file.

## Named traps

1. **Re-anchored on 286's landed code; recheck at your base.** This trio was
   written against 286's plan, re-anchored at `d196cd6c` on what 286's
   twelve stories built, and re-anchored again at `da9e7846` after spec 291
   landed (Reviewed source). A plan-based pass had missed what a
   pass against the landed code found before (282 against 281), and this one
   found the same: `TurnWake.claim_repo` landed as a method, `record_repo`
   returns early on an unchanged row, `wake` reads `operator_repos` after its
   snapshot, `rows.py queue` has one observe-and-ask refusal, 286 US11 lets
   another repository's brief run with no Ergane checkout, 286 US5's module
   pins `turn.md`'s paragraph and its in-turn tests rewrite every event, and
   `## Rows` says queued actions remain Ergane's. Each is in the design above.
   Recheck every anchor by symbol at your assignment base; where a 286 name,
   table or sentence differs from what this trio says, stop (trap 2).
   Immediately before the flip, re-take the decision number and
   `EXPECTED_CORPUS_SIZE`, and run `ergane spec validate`.
2. **286's landed code is the base.** Where your base names a 286 function,
   table, test or sentence otherwise than this trio says, stop and say which
   before writing around it (constitution Principle X).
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
5. **Never touch real state, and never reach the password database.**
   Every test sets `ERGANE_OPS_DIR`, `ERGANE_STATE_HOME`, `XDG_STATE_HOME`,
   `XDG_RUNTIME_DIR` and `HOME` under `tmp_path`; points `act.CGROUP` at a
   file under `tmp_path` whenever it sets `ERGANE_TURN_DIR`; and replaces the
   brief's `run`. No test reaches a real `login_home()` or `pwd.getpwuid`:
   the declared gate runs in bwrap (`ergane.yaml`, `runtime: bwrap`), and
   its sandbox, like the builder's, binds no `/etc/passwd`, so the lookup
   raises there while it passes on the host and in GitHub's CI (Measured
   facts). From US2 the 282 US1 `rig` replaces `act.login_home` on the
   `act.py` it loads, and 286 US5's `act_repository` replaces it again after
   its reload; from US6 286 US2's and US11's brief fixtures replace the
   brief's. Every new module that runs `act.py` takes it from that `rig`,
   never from a `load("act")` of its own, and so inherits the replacement:
   US5's too, though it is written before `login_home` exists (US5 design,
   "This story's module"). Every test that loads `act.py` or the brief
   again replaces it on what it loads, and a test of either `login_home`
   itself replaces `pwd.getpwuid`. A test that passes on the
   host and fails only in the sandbox is this trap: never answer it by
   making `login_home` fall back to `HOME`, which would empty FR-008's
   check. No test opens the live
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
   argv, settings and actions are as 286 left them, except that a third
   concurrent `ergane` deadline turn is held (`DEADLINE_SLOTS`) and every
   `gh` read carries `fixed_env`.
8. **Standard library only, and no script imports another.** `act.py`,
   `turns.py`, `rows.py` and `wake.py` import only the standard library and
   never import each other, so `claim_repo` has two copies, held to the same
   answers by US2's parity test. After US5, `act.py` loads no other script.
9. **No test spells a third-party tool's message** (constitution Principle
   II, D-098). The `gh` answers and the cgroup files in a test are the test's
   own fixtures, and a test asserts `act.py`'s, `rows.py`'s and the wake's own
   refusals and exit statuses, never what `gh`, `git`, the kernel or systemd
   would print.
10. **The bounds read comes last.** In every verb it follows every check spec
    282 and 286 make, so each refusal test that asserts
    `rig.runner.calls == []` holds.
11. **No repository is named from git configuration.** plate-solver's nodes
    work in linked worktrees of `~/code/plate-solver` and can write its refs,
    and plate-solver's own sessions, which work in that checkout, can change
    its configuration and working copy (Measured facts). Read landed bounds from GitHub
    at the landing branch, from the GitHub repository in `repo_identity`;
    never with `git show origin/<branch>:…`, never from the working copy, never
    with `gh`'s `{owner}/{repo}`, and never from any `git remote` read.
12. **A Bash allow rule is not a boundary around the program.** Bind a turn
    by its unit, and refuse when it cannot be found. `CGROUP` is opened only
    when `ERGANE_TURN_DIR` is set, and every test that sets it points `CGROUP`
    at a fixture first.
13. **The turn template is a security boundary.** No allow or deny rule of
    `operator/turn-settings.json` changes. `turn.md` changes only by US4's two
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
17. **Measure, don't pad; past 65,536 bytes, say so and go on.** Paste at
    most 20 lines of any run into your evidence, with the failing control,
    the passing development command and `git diff --stat`. 287 US1's
    376-line evidence file was most of its 53 KB diff. Above 65,536 bytes
    D-078 adds an informational warning that decides no verdict, and only
    98,304 refuses, so a diff past 65,536 is no reason to stop: state its
    estimated size, from `git diff`, in your evidence file, and never trim
    a required test, assertion or negative control to get under it
    (Principle VIII). Write no pull request body or template: the factory
    renders the body, and a raw `git diff` is an estimate, never its
    measurement. Stop and ask only if your diff passes about 90,000 bytes
    (Dispatch).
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
23. **The brief is read by many tests (US6).** Keep `bounds()` zero-argument
    and every `section(...)` call in `main` as it is (286's trap 34). Pass
    `fixed_env` only from another repository's bounds read, so every other
    `run` call, and every 285 or 286 stub of `run`, is unchanged. Read
    `skipped_other` only when `PRAGMA table_info(wakes)` lists it: 285's
    `wake_database` builds a `wakes` table without it, and a failed query
    would make the whole Wake section unavailable. In `fit_wake`, add only the
    step that drops a `Skipped` line before the `Last wake` cut; 285's cut
    tests pin every other step.
24. **The identity gap stops every turn (US5).** A fixture that records an
    active `ergane` row and runs the wake must record `ergane`'s target first,
    or expect `unavailable: identity: …` and no `act_on`. Spec 286's
    `repos=()` default meant an empty set behaves as no table; US5 makes
    `None` the only "no table" value, so check every caller of
    `resolve_targets` passes what it means.
25. **Prepend to `PATH`; never replace it (US2, US3, US4).** The 282 `Recorder`
    runs `rows.py finish` for real, with `python3` found through
    `os.environ`'s `PATH`
    (`tests/test_282_us1_a_turn_acts_through_one_script.py:70` —
    `Recorder.__call__`), and `run-row` reaches that finish. A `PATH` naming
    only a folder under `tmp_path` makes it raise `FileNotFoundError`. To show
    that `gh`'s environment ignores the turn's `PATH`, prepend a folder under
    `tmp_path` to the real `PATH` with `monkeypatch.setenv`, and assert that
    the folder appears in no `fixed_env` value.

## Bryan's answers

Settled design, not asked: no host-wide ordinary limit beside the usage
ceiling; no per-repository lane switches; plate-solver's first bounds grant
`escalation_retry` only; the bounds format stays version 1; Ergane's
`escalation_buttons` allows both presses (Bryan, 2026-12-12); while Ergane
has no recorded target no wake falls back to an origin read, since Bryan ruled
out node-writable git configuration (how far the resulting gap reaches is
question 3).

Bryan answered all three on 2026-12-12 by taking the recommendation: "3.
yes" (question 1) and "4. yes" (question 2) at about 10:55 AM, and "ok, yes,
recommended" (question 3) at about 11:10 AM. Each question's alternative
stays below as the record of what he declined.

1. **Should each repository's deadline turns be limited to a few at a time?**
   (Bryan: the recommendation; built in US1.) Today the deadline lane starts a turn for
   every waiting escalation and near-expiry question as soon as a wake sees
   it, with no usage read and no count beyond two turns per event, each at
   most 10 minutes. A repository may set escalation timeouts from 60 to
   86,400 seconds, so a busy or misconfigured repository can start many
   deadline turns at once against the account the builders share.
   - **Recommendation, built:** at most 2 deadline turns starting or running
     per repository (`DEADLINE_SLOTS = 2`), with no hourly count and no usage
     read. A third concurrent deadline event of the same repository waits
     for one to end, at most 10 minutes plus a two-minute wake, and in a
     burst the k-th held event waits about ceil((k-2)/2) × 12 minutes, longer
     when a second turn of an event takes a slot. The consequence: with the
     default one-hour `escalation_timeout_s`, a burst of about 11 or more
     escalations in one repository within the hour lets its tail expire while
     held, with no turn having acted on it; a shorter timeout loses one
     sooner. Held events start oldest first, and 286 keeps every waiting
     event a candidate whatever its age, so nothing starves or ages out. A
     question's hour-long near-expiry window absorbs a short wait.
   - **Alternative:** one host-wide deadline limit, the same count shared by
     every repository. It bounds the account's concurrent deadline turns
     exactly, but one repository's burst then holds every other repository's
     deadlines, the coupling US1 removes for ordinary turns. If Bryan picks
     it, or no limit at all, US1's `deadline_hold`, US1-S5's and US1-S6's
     deadline clauses, FR-005 and the README's hard-limit sentence change
     before the flip.
2. **Does plate-solver's move (286's steps 4 to 8) wait for the brief to read
   its bounds from GitHub?** (Bryan: the recommendation; built in US6.) 286's brief shows
   plate-solver's bounds from `origin/main` in its checkout, and every
   plate-solver node can move that ref. plate-solver's sessions act on that
   text unattended, and `act.py` does not confine a session: a session can
   run `ergane build resolve` or `rows.py repo` itself. So from the move on,
   a node can show plate-solver's unattended sessions a forged bounds file
   that widens what they believe they may do; the packet seat reads no ref,
   so the move is what makes the channel live.
   - **Recommendation, built:** yes, and the read is US6 of this spec, so the
     move waits only for 289. The brief reads another repository's bounds
     with `act.py`'s `gh` read from `repo_identity`, with the same fixed
     environment, and shows them unavailable on any failure.
   - **Alternative:** drop US6, keep 286's ref read, and let the move wait for
     a follow-up spec that adds it; or move first and accept the exposure,
     which the Operator then files as a finding beside the origin finding.
     Dropping the read removes FR-025 and US6-S1 and US6-S2; FR-026's
     `Skipped` line stays, because target moves need it (US5 design), and
     US6 shrinks to it.
3. **Should a missing Ergane target stop every wake, or only a wake that sees
   an epic at an unrecorded path?** (Bryan: the recommendation; built in US5.) While
   `operator_repos` holds an active `ergane` row and no target is recorded
   for it, an `ok` wake would count every Ergane epic `other` and move its
   base past their escalations for good (US5 design, "What changes for
   Ergane").
   - **Recommendation, built:** every wake is unavailable while the gap
     lasts, before any source call, so no repository's turn starts or is
     reaped, plate-solver's included, until the Operator records the target.
     It is the simplest rule that cannot lose an Ergane escalation, and
     release step 1 closes the gap before the deploy. It fails loudly at the
     deploy, while the Operator is watching; the alternative stays silent
     until the first Ergane epic is dispatched, possibly while Bryan is away,
     and then stops every repository's turns mid-epic. The portability case
     below is closed by one `rows.py repo --id ergane --target <the Ergane
     checkout>`, which no epic needs to use.
   - **Alternative:** the wake takes its snapshot as it does today, and
     records itself unavailable, storing no snapshot, only while `ergane` has
     no recorded target and that snapshot holds an epic at a path no
     repository records; otherwise it is `ok` and other repositories' turns
     run. It loses no Ergane escalation either: while the gap lasts every
     Ergane epic is at an unrecorded path, so a wake that sees one keeps the
     base where it was.
   - **The portability concern.** 286 installs `ergane` for the repository
     that carries the operator and refuses to close it (`operator/rows.py:412`
     — `record_repo`). On a host whose Ergane checkout is installed
     but never built by the factory, there is no Ergane epic and no target to
     record, so under the built rule the gap never clears and that host's
     other repositories never get a turn, unless the Operator records a
     target no epic uses. The alternative needs nothing there.
   - **On tharpebox the two behave the same where it matters.** While the gap
     lasts, every Ergane epic and every epic of a repository not yet
     installed is at an unrecorded path, so whenever one runs both rules
     stop the wake. They differ only on a floor holding no such epic, where
     nothing can be lost and the alternative keeps reaping and starting
     other repositories' turns. Of the live `operator.db`'s 747 `ok` wakes
     from 2026-12-11 12:50 UTC to 2026-12-12 15:33 UTC, measured read-only,
     436 saw an epic and 162 an epic at a path other than `<ergane target>`.
   - If Bryan picks the alternative, US5's wake reads the recorded paths
     after its snapshot instead of before any source call, and FR-016,
     FR-023, spec.md's summary item 5 and its Assumption on the gap, US5-S2's
     first clause, the identity outcome, US3's README sentence on the gap,
     US6-S4 and trap 24 change before the flip.

## Questions 4 and 5, answered

Review 5 raised two questions after the three above were answered. They are
numbered after this plan's three, not after the numbers Bryan's replies
quote. Bryan answered both on 2026-12-12, below, and neither changes a
story: question 4's answer sets when an Operator step runs, and its
precondition, spec 291 landed and deployed, has been met since 2026-12-13
Central;
question 5's answer is the rule US5 builds. Each question stays below as it
was asked, as the record of what he chose between.

**Bryan's answers (2026-12-12, 7:22 PM).** Question 4: "B", so plate-solver's
move also waits for the git-config hardening spec, landed and deployed; it is
spec 291, and steps 4 and 5 of "The plate-solver move" wait for it. Question
5: "A", the built rule, no wider trigger. The no-checkout question (a brief
for another repository on a host with no Ergane checkout reads its bounds
from GitHub with `cwd="/"`): "A", as US6 is written. He also gave his word to
file the git-config finding, filed as
`hardening/a-node-can-plant-git-config-or-hooks-that-run-outside-its-sandbox`
(critical), and to draft spec 291, which dispatches before this spec. D-101,
which landed with this spec's draft in #1032 (`20addc04`), records the answer
to question 4 itself, in place of the new entry the question below foresaw.

**Bryan's answer (2026-12-13, about 7:10 AM).** "1. Yes" to amending this
spec for spec 291 before its pull request merges: it now depends on 291
landed; US2-S9, US6-S2 and FR-024 keep 291's `SAFE_GIT_ENV` last in both
runners, with and without `fixed_env`; and `slice_contention: order` is
gone, because the pinned validator `tests/test_219_validator_parity.py`
runs refuses the key, and dropping it changes nothing in the validated
graph.

**Spec 291 landed (2026-12-13, Central).** Its three stories merged in #1035, #1036
and #1037, it was marked landed at `8953a413`, and worker `8953a413` was
deployed that evening, Central time. The doctor ledger resolved
`hardening/a-node-can-plant-git-config-or-hooks-that-run-outside-its-sandbox`
at 2026-12-14T02:40:46Z (8:40 PM Central on 2026-12-13), live on that
worker. So question 4's answer is
met: steps 4 and 5 of "The plate-solver move" wait on nothing more than this
spec.

4. **How does plate-solver's move treat the git-config exposure?** (Bryan:
   (b), the recommendation; spec 291 meets it.) As asked on 2026-12-12,
   before spec 291: a node
   with write access to its target's `.git` can plant `core.fsmonitor` or a
   hook that git then runs as the account, outside the sandbox (The premises
   this rests on). Question 2 settled, and D-101 records, that plate-solver's
   move waits only for this spec; that answer came before review 5 found the
   exposure, so this asks whether it still stands, not to change it. Stated
   honestly:
   - **Holding the install does not close the exposure.** The worker already
     runs `git worktree add` in `~/code/plate-solver` for every plate-solver
     node today (`factory/workgraph/worktree.py:581` — `ensure`), so code
     planted in that `.git` runs as the account on the next plate-solver
     dispatch, installed or not, and from there it can do everything the
     premise above lists. plate-solver's packet-seat sessions also run in
     that checkout today, and Claude Code runs `git status` in its working
     folder at the start of every session (a session's context carries the
     snapshot it takes), so a planted `core.fsmonitor` already fires in
     every packet-seat session. Only the hardening spec could close the
     worker's path, for every target, Ergane's clone included, and spec 291
     since has for fsmonitor and hooks: every worker git call in a target
     clone or node worktree carries `safe_git_env()` last.
   - **What holding narrows is the turn and brief path, and only how often
     a payload fires.** Once installed, turns start for plate-solver, and
     its brief runs `git status --porcelain` in that checkout at the start
     of every plate-solver session and every turn for it, inside the turn's
     unit (`operator/session-brief.py:306` — `floor`). Holding the install
     keeps those runs out, so a planted payload fires less often, and never
     inside a unit whose `act.py` acts for plate-solver. It does not change whether a payload
     fires, since the worker's dispatches and every packet-seat session
     already run git there, nor what it can do once it runs: anything the
     account can (The premises this rests on).

   The options:
   - **(a) Proceed as D-101 records.** The move waits only for this spec,
     and the exposure is tracked by the git-config finding the Operator
     files on Bryan's word until the hardening spec closes it. Bryan did not
     pick it.
   - **(b) Also wait for the git-config hardening spec (spec 291)**,
     landed and deployed, before steps 4 and 5. Bryan's answer. **The Operator's
     recommendation**, with its limit beside it: it keeps the brief's and
     turns' git runs out of that checkout while the class is open. It
     narrows only the turn and brief path, since Claude Code already runs
     `git status` at the start of every plate-solver packet-seat session
     there and the worker runs `git worktree add` there for every node; so
     it changes how often a planted payload fires, and in which processes,
     not whether it fires or what it can do. It costs the move Bryan asked
     for, plate-solver treated just like Ergane, a delay until that spec
     lands and deploys, and it does not shorten the worker's path
     or the packet seat's at all.
   - **(c) Build plate-solver from a separate clone**, one that no session,
     brief or turn runs git in, recorded at step 5 with `rows.py repo --id
     plate-solver … --target <that clone>`, which US5 already supports. It
     takes the session and turn path out of reach now, at the cost of
     moving plate-solver's dispatchers to that clone first; the worker's git
     calls in that clone still run whatever a node plants there.

   With this question the Operator also asked Bryan's word for two actions
   outside this trio's stories, filing the git-config finding, critical, and
   drafting the git-config hardening spec; he gave both, and they became
   that finding and spec 291. Steps 4 and 5 of "The plate-solver move"
   follow his answer, (b); no option changed a story. D-101 records (b)
   itself (above), so no superseding entry was needed.
5. **Should the identity gap also open where Ergane has no active row?**
   (Bryan: "A", the recommended default; built in US5.) When it was asked,
   tharpebox's `operator.db` had an `operator_repos` table with no row
   (Measured facts), so under the built rule a deploy carrying US5 ahead of
   release step 1 would have opened no gap and skipped every Ergane epic
   silently (US5 design, "What changes for Ergane"). That premise is
   historical: 286's step 3 recorded an active `ergane` row on 2026-12-12 at
   9:16 PM Central,
   so on tharpebox such a deploy now opens the gap, loudly.
   - **Recommended default, as built:** no. The gap opens only while
     `operator_repos` holds an active `ergane` row with no recorded target,
     as D-101 words it: "while Ergane's operator row has no recorded
     target". Release step 1's read-only query, a hard precondition of
     every deploy that carries US5, covers a host where Ergane is not
     installed, as tharpebox then was.
   - **Alternative:** the wider trigger, "`operator_repos` exists and no
     `ergane` target is recorded", whatever rows the table holds. A deploy
     ahead of release step 1 would then stop every wake loudly instead of
     skipping Ergane's epics silently. It costs a `rows.py repo --id ergane
     --checkout <path> --landing-branch <branch> --target <path>` on a host
     that never installs Ergane, which then holds an `ergane` row there, and
     it goes past D-101's wording, so it needs Bryan's word. If he picks it,
     FR-023, US5-S2's clauses for a table holding only an active
     `plate-solver` row or no active row, the identity outcome's wording,
     US4's README sentence on the gap, the term "The identity gap", trap 24
     and the 286 US4 tests whose databases hold an `operator_repos` table
     with no `ergane` target change before the flip.

## Refinement Record

```yaml
version: 1
reviewed_revision: da9e7846a663ae45803ef16c36f48c7b81d5df87
stories:
  US1:
    tests:
    - path: tests/test_289_us1_each_repository_has_its_own_ordinary_turn.py
      status: new
      disposition: add
      assertion: Through 282 US3's rig with plate-solver active, an ordinary ergane turn running lets a plate-solver needs_judgment candidate start and holds a second ergane candidate with held an ordinary turn is running, and a running plate-solver turn holds a second plate-solver candidate with the same text followed by (plate-solver) and lets an ergane one start; six ergane turns in 3590 s or sixty in 86390 s hold an ergane candidate at cap 6/h or cap 60/24h and let a plate-solver one start, and the same plate-solver counts hold plate-solver with (plate-solver); never-started turns count for no repository and a turn whose claim names no event or queued row counts as ergane's; usage at 50% or unreadable holds both repositories' candidates, plate-solver's reason ending (plate-solver), with one usage read; a due plate-solver queued row, inserted with SQL with a repo_scope row for its grant, starts beside a running ergane turn while a due ergane row is held, and its turn counts for plate-solver; with both repositories at their ordinary limits deadline events of both start deadline turns with no usage read and count toward no ordinary limit; with two deadline turns starting or running for ergane a third ergane deadline event is held with held deadline turns running while a plate-solver one starts, two for plate-solver hold a third plate-solver one with the same text followed by (plate-solver) while an ergane one starts, an unknown escalation's deadline turn counts as ergane's, the held event starts at the next wake once one ends, and no deadline candidate reads usage; ORDINARY_SLOTS is 1, DEADLINE_SLOTS 2, CAP_HOUR 6, CAP_DAY 60 and USAGE_CEILING 50, and CAP_HOUR patched to 2 holds at cap 2/h; turns SCHEMA_VERSION is still 1 and a database act_on acted on holds exactly spec 282's turns tables and turns columns; claim_repo gives ergane, ergane, plate-solver and plate-solver for turns of an ergane event, an unknown event, a plate-solver event and a plate-solver queued row, matching each started turn's ERGANE_OPERATOR_REPO; the README's Turns section holds the plan's ordinary-limits and deadline-limit sentences and neither of spec 282's two sentences they replace.
      decision: spec.md FR-001 to FR-005; docs/decisions.md D-101; the deadline limit is plan.md question 1, Bryan's answer of 2026-12-12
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
    - path: tests/test_286_us5_turns_run_in_their_repository.py
      status: existing
      disposition: replace
      assertion: 'test_foreign_deadlines_bypass_shared_ordinary_holds_without_usage keeps its name and, for its running and hourly cases, asserts: with an ordinary plate-solver turn running, or six ordinary turns in the last hour whose claim is a plate-solver event, a second plate-solver node_failed event is held with held an ordinary turn is running (plate-solver) or held cap 6/h (plate-solver) and no usage is read; with the running turn or the six turns ergane''s, that event starts its ordinary turn after exactly one usage read; and in every case the plate-solver deadline event starts its deadline turn, reading no usage. Every other test of the module is unchanged, each starting at most two deadline turns at once for one repository.'
      decision: spec.md FR-001, FR-002 and FR-004; docs/decisions.md D-101, which supersedes 286's decision 8
    - path: tests/test_286_us6_ergane_operator_installs_a_repository.py
      status: existing
      disposition: replace
      assertion: test_readme_repositories_section_and_turns_sentences_follow_the_plan keeps its name, and its hard-limit sentence becomes US1's Deadline turns have a 10-minute hard limit, never wait on the usage ceiling or an ordinary limit, and run at most 2 at a time for each repository; another waits until one of them ends., still directly followed by 286's DEADLINE_SENTENCE in the Turns section with its whitespace collapsed; every other assertion of the module is unchanged.
      decision: spec.md FR-005; docs/decisions.md D-101
    preserved_behavior:
    - With no repository but ergane, every hold reason, its order and the usage read are spec 282's.
    - The deadline lane, its pass, the lane switches, MAX_TURNS_PER_CLAIM and every turn's time limit and lease are 286's.
    - 286's start_turn and reap derive each turn's repository exactly as before, through TurnWake.claim_repo, which now calls turns.py's claim_repo.
    - No table, column, index or schema version is added to operator.db; a 286 turns.py reads every row this story's code writes.
    - Every 282 test starts at most two deadline turns at once, so DEADLINE_SLOTS holds none of them.
    - tests/test_286_us4_the_wake_records_each_repository.py passes unedited, and so does every test of tests/test_286_us5_turns_run_in_their_repository.py and tests/test_286_us6_ergane_operator_installs_a_repository.py but the one each record entry names.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_289_us1_each_repository_has_its_own_ordinary_turn.py tests/test_286_us5_turns_run_in_their_repository.py tests/test_286_us6_ergane_operator_installs_a_repository.py tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py tests/test_282_us4_a_queued_action_runs_once.py tests/test_287_us1_the_wake_reaps_a_collected_turn.py tests/test_282_us2_a_turns_tools_are_closed.py tests/test_286_us4_the_wake_records_each_repository.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator, on Bryan''s word. The planned worker deploy after the last story''s merge serves all six stories, and any earlier deploy of a build that carries US5 waits on release step 1''s query (plan: Operator steps after landing, release steps 1 and 2). Lanes stay as Bryan has them. Nothing migrates for this story.'
      - 'release owner: Operator, on Bryan''s word, only to go back. No version changed, so going back is a worker deploy of the earlier build with no sqlite3 step; with the queue lane on, take it off first until another repository''s queued rows have expired (plan: Upgrade and migration, Downgrade).'
    writes:
    - operator/turns.py
    - operator/README.md
    - tests/test_289_us1_each_repository_has_its_own_ordinary_turn.py
    - tests/test_286_us5_turns_run_in_their_repository.py
    - tests/test_286_us6_ergane_operator_installs_a_repository.py
    - specs/289-each-repository-acts-under-its-own-bounds-and-limits/artifacts/us1-evidence.md
    no_write_reason: ''
    shared_writes:
    - path: operator/README.md
      other_spec: 289-each-repository-acts-under-its-own-bounds-and-limits
      other_story: US4
      disposition: merge_order
      reason: US4 adds its bounds sentences and replaces 286's deadline-lane sentence in the README's Turns section after US1's two limit sentences are merged.
    - path: tests/test_286_us6_ergane_operator_installs_a_repository.py
      other_spec: 289-each-repository-acts-under-its-own-bounds-and-limits
      other_story: US4
      disposition: merge_order
      reason: US4 replaces the module's deadline-lane sentence assertion after US1 re-anchors it on US1's hard-limit sentence.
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
      assertion: Built on 282 US1's rig, entering turns through its inside_turn helper with turn_id 7, and telling run-row's two gh reads apart by Recorder.kind, never by argv, so that US3's and US4's changes leave it passing; with ERGANE_TURN_DIR <ops>/turns/7, act.CGROUP pointed at a file naming ergane-operator-turn-7-0123abcd.service, act.login_home returning the test's HOME, and turn 7 running with that unit for a plate-solver event, status, pending and show read as 286 left them with ERGANE_OPERATOR_REPO=plate-solver, and every verb exits 1 with act refused turn 7 is for plate-solver, no runner call and an unchanged database, store and away-log when it is unset or ergane; ERGANE_TURN_DIR naming turns/8 or a turns/7 folder outside the ops folder, no turns row for that id and unit, and a done row each refuse every verb with its cause and nothing run; with ERGANE_TURN_DIR set, a missing cgroup file refuses every verb with cannot read and a cgroup naming a tmux scope or an ergane-worker service refuses with no turn unit, asserting only act.py's own words; inside the unit press, answer, run-row and defer refuse a --by other than daemon turn 7; ERGANE_OPERATOR_CHECKOUT set, ERGANE_VERIFICATION_DB_PATH set, or HOME other than login_home's folder refuse every verb naming the variable; with ERGANE_TURN_DIR unset and CGROUP at a missing path no verb opens it or is refused naming cannot read or no turn unit, ERGANE_OPERATOR_REPO=plate-solver with no active plate-solver row refuses status, pending, show, press, answer and run-row with repository plate-solver is not active and no runner call, and 282's test_status_pending_show_only_read_and_print_their_sources, called on the rig as 286's test_other_repository_observations_keep_the_existing_read_behavior calls it, passes with plate-solver active and with the variable unset, no other press, answer, run-row or defer outcome being asserted, since US3 and US4 change them; a claim of an ergane event, an unknown event or a queued row with no repo_scope grant row defers a question as ergane; TURN_UNIT matches only a whole component of the exact unit form; with GH_TOKEN, GH_HOST, GH_REPO, GH_CONFIG_DIR, GH_ENTERPRISE_TOKEN, XDG_CONFIG_HOME, XDG_RUNTIME_DIR and DBUS_SESSION_BUS_ADDRESS set under tmp_path and a tmp_path folder prepended to PATH in an ergane turn, its run-row of a claimed ergane queued row whose payload uses @landing_tip makes its bounds read and its landing-tip read each with fixed_env exactly PATH /usr/bin:/bin, HOME from login_home, XDG_RUNTIME_DIR /run/user/<uid> and DBUS_SESSION_BUS_ADDRESS unix:path=/run/user/<uid>/bus for os.getuid(), holding none of the turn's values for those variables, and the row's own call carries no fixed_env; act.run given fixed_env passes that mapping updated by SAFE_GIT_ENV as the environment with nothing from os.environ or extra_env, and without it os.environ updated by extra_env and then SAFE_GIT_ENV; with act.py's own login_home, not replaced, and pwd.getpwuid raising KeyError, every verb in the turn's unit exits 1 with act refused naming the password database and no runner call whatever HOME holds, and outside a turn a run-row that reaches its bounds read does the same with no gh call, login_home never reading HOME in place of the entry, the rig's own_login_home put back on its module for this; act.py's claim_repo and turns.py's, loaded by path, agree on events of ergane, unknown and plate-solver, queued rows with and without a repo_scope grant row, and a claim naming neither.
      decision: spec.md FR-006 to FR-009, FR-017 and FR-024; docs/decisions.md D-101; Claude Code's permissions page, read 2026-12-12 (plan.md, Measured facts)
    - path: tests/test_282_us1_a_turn_acts_through_one_script.py
      status: existing
      disposition: replace
      assertion: The rig fixture sets login_home on the act.py it loads to a function returning tmp_path/home, keeping act.py's own function as rig.own_login_home, because run_row's two gh reads now call gh_env and with it login_home, which raises in the gate's and the builder's sandbox for want of a password database; through it test_run_row_checks_in_order_marks_before_start_and_finishes_for_real, test_row_failures_are_finished_and_logged_without_retry, test_lost_finish_is_not_run_a_second_time, test_marker_creation_failure_runs_nothing_and_keeps_claim, test_run_row_inside_turn_uses_its_own_claim_and_default_paths and every case of test_run_row_refusals_leave_claim_and_row_untouched that reaches a gh read pass unedited there as on the host. A helper inside_turn, taking a turn_id keyword that defaults to 9, writes a cgroup file naming ergane-operator-turn-<turn_id>-0123abcd.service, points rig.act.CGROUP at it, replaces rig.act.login_home with one returning HOME, removes ERGANE_OPERATOR_CHECKOUT and ERGANE_VERIFICATION_DB_PATH, adds turns.py's SCHEMA to the rig's database with that turn running for the given claim, and sets ERGANE_TURN_DIR to the rig's turns/<turn_id>, setting CGROUP and login_home as attributes of the rig's own act.py so that it also runs on a base whose act.py has neither; test_run_row_inside_turn_uses_its_own_claim_and_default_paths, test_defer_is_only_inside_a_turn_and_records_handled_id_and_reason, test_defer_cannot_abandon_an_escalation_the_bounds_answer, test_defer_requires_a_bounded_reason and the defer case of test_untrusted_log_fields_cannot_forge_lines_and_are_cut_to_400 call it and give --by daemon turn 9, the last putting its forged text in a --reason of at most 400 characters that still carries the log line past 400, so its length-401 assertion holds, and each keeps its expectations; test_defer_requires_a_bounded_reason and the first call of the run-row test exit 1 either way and use the helper only so that no test opens the host's cgroup file; every other test is unchanged, test_runner_uses_a_fixed_wrapper_with_positional_argv_and_updates_env and every run-row test included, with fixed_env on run_row's two gh reads.
      decision: spec.md FR-006, FR-007, FR-008, FR-009 and FR-024; constitution Principle II
    - path: tests/test_286_us5_turns_run_in_their_repository.py
      status: existing
      disposition: replace
      assertion: test_other_repository_defers_and_logs_without_pressing, test_other_repository_deferral_requires_its_recorded_escalation_or_a_question and test_foreign_deferral_adds_no_choices_or_resolution_refusal keep their names and every expectation, and run inside a fixture turn unit through 282 US1's inside_turn helper in place of the module's in_turn, with --by daemon turn 9; the turn row's claim is a plate-solver queued row inserted with SQL whose grant's repo_scope row names plate-solver, so the tests' own updates and deletes of every event row leave the turn's repository plate-solver. act_repository sets login_home on the act.py it reloads to a function returning a folder under tmp_path, as the rig does, so no test that calls it reaches the password database; test_run_row_rejects_unavailable_bounds_before_running_anything and test_run_row_accepts_filled_ops_placeholder pass unedited through act_rig, which runs the rig's body, and test_both_placeholder_rules_agree_on_values_errors_and_source_order, which loads act.py only for filled_bounds, needs no replacement; every other test of the module is unchanged.
      decision: spec.md FR-006, FR-007 and FR-008; docs/decisions.md D-101
    - path: tests/test_291_us3_the_operator_scripts_git_runs_no_planted_fsmonitor_or_hook.py
      status: existing
      disposition: preserve
      assertion: Spec 291's test of the operator runners passes unedited. act.run without fixed_env keeps spec 291's environment, os.environ updated by extra_env and then SAFE_GIT_ENV, so SAFE_GIT_ENV stays last and no extra_env entry replaces it; act.py keeps exactly one module-level SAFE_GIT_ENV literal, a plain unannotated assignment; and act.py imports only the standard library, the pwd that login_home uses included.
      decision: spec.md FR-024
    preserved_behavior:
    - Outside a turn act.py takes its repository from ERGANE_OPERATOR_REPO, or ergane, as 286 left it, never opens the cgroup file, and accepts any --by, a turn's name included, as 282 left it.
    - act.py imports only the standard library and never imports another operator script.
    - The path-flag refusals and the empty ERGANE_TURN_DIR refusal come first, as spec 282 left them.
    - act.run without fixed_env keeps spec 291's environment, so test_runner_uses_a_fixed_wrapper_with_positional_argv_and_updates_env passes unedited, and every run-row test of the 282 US1 and 286 US5 modules passes with fixed_env on both gh reads, since each classifies calls by argv, in the gate's sandbox as on the host, through the rig's login_home replacement.
    - US1's tests/test_289_us1_each_repository_has_its_own_ordinary_turn.py and US5's tests/test_289_us5_a_node_cannot_change_whose_epic_it_is.py pass unedited; US5's takes act.py from 282 US1's rig and presses outside a turn, so it inherits the rig's login_home replacement and acting_repo never opens the cgroup file for it.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_289_us2_a_turn_cannot_choose_its_repository.py tests/test_282_us1_a_turn_acts_through_one_script.py tests/test_286_us5_turns_run_in_their_repository.py tests/test_289_us1_each_repository_has_its_own_ordinary_turn.py tests/test_289_us5_a_node_cannot_change_whose_epic_it_is.py tests/test_291_us3_the_operator_scripts_git_runs_no_planted_fsmonitor_or_hook.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator, on Bryan''s word. After the one deploy, run the real-turn check through the launcher''s shape (plan: Operator steps after landing, release step 3): a scratch turn unit ergane-operator-turn-999999-0123abcd, started with systemd-run and claude -p under the deployed rendered settings, whose row claims an ergane event, runs act.py pending and is refused with act refused turn 999999 is for ergane while ERGANE_OPERATOR_REPO=plate-solver, and prints the pending ids with it unset; record whether Claude Code ran the same command with an ERGANE_OPERATOR_REPO or a PATH prefix, and whether an ERGANE_OPERATOR_REPO=ergane prefix let rows.py ask write a row in the scratch database, whose plate-solver row is absent. Then check the first real turn of each repository for any no turn unit refusal (release step 4).'
    writes:
    - operator/act.py
    - tests/test_289_us2_a_turn_cannot_choose_its_repository.py
    - tests/test_282_us1_a_turn_acts_through_one_script.py
    - tests/test_286_us5_turns_run_in_their_repository.py
    - specs/289-each-repository-acts-under-its-own-bounds-and-limits/artifacts/us2-evidence.md
    no_write_reason: ''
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
      assertion: For a plate-solver turn bound as US2 binds it, plate-solver active at P on main with o/plate-solver recorded, and landed bounds granting only escalation_retry, press RETRY reads repos/o/plate-solver/contents/operator/bounds.yaml?ref=main then runs ergane build resolve RETRY with (plate-solver) in its log line, press KILL on a KILL-only escalation exits 1 naming escalation_buttons with no resolve, and answer exits 1 naming answer_spec_interpretation_questions; an ergane turn with o/ergane recorded and bounds granting escalation_buttons and the answer entry reads repos/o/ergane/contents/operator/bounds.yaml?ref=ergane-buildout once after every 282 check for RETRY, KILL-only KILL and answer, and acts as 282 left it, bounds with escalation_retry and no escalation_buttons run RETRY and refuse KILL naming escalation_buttons, and with no recorded GitHub repository press and answer exit 1 naming the missing record with no bounds read, no action and no call holding {owner}; a plate-solver turn pressing an ergane escalation, answering an ergane question or pressing an unknown-target escalation, and an ergane turn pressing a plate-solver one, exit 1 before any bounds read, and with Ergane's bounds granting everything and plate-solver's nothing no plate-solver action runs and no plate-solver call reads repos/o/ergane/; no recorded GitHub repository, a failed gh read as for a missing file, non-base64 or non-UTF-8 content, ${NOSUCH} and no active row each exit 1 with act refused and the cause, no action and no second read, and no call is a git command, a read of a file in P or a read of repos/o/ergane/; granted takes only a two-space - action name line with nothing after it inside allowed_unattended, blank and comment lines not ending the block and other column-0 lines ending it, and grants nothing for candidates, always_ask, deeper indentation, quotes, trailing comments or misspellings; a text with no version line at column 0, two, or a version other than 1 refuses every action for ergane and plate-solver alike; defer refuses an unresolved RETRY or KILL-only escalation with press it after one read when an entry allowing that choice is granted, defers when none is or the read fails, and defers a question, a resolved escalation and one offering neither with no read; with GH_TOKEN, GH_HOST, GH_REPO, GH_CONFIG_DIR, GH_ENTERPRISE_TOKEN, XDG_CONFIG_HOME, XDG_RUNTIME_DIR and DBUS_SESSION_BUS_ADDRESS set under tmp_path and a tmp_path folder prepended to PATH in a plate-solver and an ergane turn's environment, each press's bounds read carries fixed_env exactly PATH /usr/bin:/bin, HOME from login_home, XDG_RUNTIME_DIR /run/user/<uid> and DBUS_SESSION_BUS_ADDRESS unix:path=/run/user/<uid>/bus for os.getuid(), through US2's gh_env, and none of the turn's values for those variables; LANDED_ERGANE_V1, Ergane's bounds pasted byte for byte from the base, is accepted and grants escalation_buttons, the answer entry and run_granted_queued_row, so RETRY, KILL-only KILL and an answer run, its escalation_retry variant runs RETRY and refuses KILL naming escalation_buttons, and the worktree's own operator/bounds.yaml is accepted with HOME under tmp_path.
      decision: spec.md FR-010 to FR-014; docs/decisions.md D-101, which records Bryan's answer that escalation_buttons allows both presses
    - path: tests/test_282_us1_a_turn_acts_through_one_script.py
      status: existing
      disposition: replace
      assertion: BOUNDS also grants escalation_buttons and answer_spec_interpretation_questions under allowed_unattended; test_press_runs_only_the_deployed_resolve_and_logs_it asserts exactly the bounds read of repos/o/ergane/contents/operator/bounds.yaml?ref=ergane-buildout, with its fixed_env, then the resolve; test_choice_bound's passing case asserts the resolve is the last call with the choice, after one bounds read, its refusals still calling no runner; test_answer_is_one_stripped_argument_and_logs_first_200_characters asserts exactly the bounds read then the answer; test_defer_cannot_abandon_an_escalation_the_bounds_answer, inside US2's fixture unit, asserts one bounds read for an unresolved RETRY or KILL-offering escalation, refused with press it, and none for KILL_EPIC-only or resolved ones; test_away_log_failure_is_distinct_from_action_failure counts two runner calls; every other test, the run-row tests and US5's form of test_unknown_target_is_resolved_from_the_epics_own_repository included, is unchanged, and every test that reaches the bounds read reaches gh_env through the rig's act.py, whose login_home US2 replaced.
      decision: spec.md FR-010, FR-011 and FR-014; docs/decisions.md D-101, which supersedes 286's decision 9
    - path: tests/test_286_us5_turns_run_in_their_repository.py
      status: existing
      disposition: replace
      assertion: The press and answer cases of test_other_repository_cannot_act_or_read_the_store, for an escalation and a question whose events target plate-solver, with ERGANE_OPERATOR_REPO=plate-solver outside a turn and no GitHub repository recorded for plate-solver, each exit 1 naming the missing record, call no runner and leave the database, store and away-log unchanged, the store being read since the target and choice checks come first; its run-row case is unchanged until US4. test_home_press_and_answer_never_read_bounds asserts that an ergane press and answer, with the rig's o/ergane recorded, each read repos/o/ergane/contents/operator/bounds.yaml?ref=ergane-buildout once, last before the action. test_other_repository_defers_and_logs_without_pressing and test_foreign_deferral_adds_no_choices_or_resolution_refusal pass as US2 leaves them, since with nothing recorded for plate-solver the bounds read refuses before any runner call and a resolved escalation is deferred before its choices are parsed; act_repository's login_home replacement, US2's, keeps every case off the password database; every other test of the module, test_prompt_adds_the_two_exact_sentences_in_one_paragraph included until US4, is unchanged.
      decision: spec.md FR-010, FR-011 and FR-014; docs/decisions.md D-101, which supersedes 286's decision 9
    - path: tests/test_291_us3_the_operator_scripts_git_runs_no_planted_fsmonitor_or_hook.py
      status: existing
      disposition: preserve
      assertion: Passes unedited. The bounds read passes fixed_env, so act.run without fixed_env keeps SAFE_GIT_ENV last as spec 291 left it; act.py keeps exactly one module-level SAFE_GIT_ENV literal and imports only the standard library.
      decision: spec.md FR-011 and FR-024
    preserved_behavior:
    - Spec 282's coded rules stay the ceiling, and every check spec 282 and 286 make comes before the bounds read.
    - Ergane's version-1 operator/bounds.yaml is accepted unchanged and grants every press, answer and queued row it grants today; the bounds format stays version 1, and no story writes any bounds file.
    - No table, column, index or schema version is added to operator.db.
    - status, pending and show read no bounds, and operator/turn.md, operator/README.md and operator/turn-settings.json are as US1 leaves them; US4 writes the turn.md and README sentences.
    - Every other test of tests/test_286_us5_turns_run_in_their_repository.py passes as US1 and US2 leave it, and the ergane run-row placeholder tests pass as US2 leaves them, with fixed_env on both gh reads.
    - US2's tests/test_289_us2_a_turn_cannot_choose_its_repository.py, the claim_repo parity test included, passes unedited. It takes act.py from 282 US1's rig, whose recorded o/ergane, BOUNDS as this story widens it and login_home replacement serve every bounds read this story adds, and its US2-S6 asserts no press, answer or defer outcome beyond the cgroup and repository clauses, whose repository plate-solver is not active refusal this story keeps.
    - US5's tests/test_289_us5_a_node_cannot_change_whose_epic_it_is.py passes unedited. Its press runs outside a turn on the same rig, so this story's bounds read finds o/ergane recorded, escalation_buttons granted by BOUNDS as this story widens it, and gh_env served by the rig's login_home, and it asserts only the press's first and last runner calls, between which this story's read falls.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_289_us3_a_turn_presses_and_answers_only_as_its_bounds_allow.py tests/test_282_us1_a_turn_acts_through_one_script.py tests/test_286_us5_turns_run_in_their_repository.py tests/test_289_us2_a_turn_cannot_choose_its_repository.py tests/test_289_us1_each_repository_has_its_own_ordinary_turn.py tests/test_289_us5_a_node_cannot_change_whose_epic_it_is.py tests/test_291_us3_the_operator_scripts_git_runs_no_planted_fsmonitor_or_hook.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator, on Bryan''s word. Before any worker deploy of a build containing US5''s merge, as its hard precondition, record ergane''s GitHub repository and target with this spec''s rows.py repo and confirm the active row and identity with the read-only query (plan: Operator steps after landing, release step 1); Ergane''s bounds need no edit, since escalation_buttons allows both presses. After the deploy and once lanes are on, read the first real turn of each repository and check that each press and answer it attempted ran or was refused as its own repository''s bounds say (release step 4).'
    writes:
    - operator/act.py
    - tests/test_289_us3_a_turn_presses_and_answers_only_as_its_bounds_allow.py
    - tests/test_282_us1_a_turn_acts_through_one_script.py
    - tests/test_286_us5_turns_run_in_their_repository.py
    - specs/289-each-repository-acts-under-its-own-bounds-and-limits/artifacts/us3-evidence.md
    no_write_reason: ''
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
      assertion: A plate-solver turn's run-row of its claimed plate-solver queued row, with o/plate-solver recorded and bounds granting run_granted_queued_row, runs as 282 runs it, its runner call carrying only extra_env and timeout, with @landing_tip from repos/o/plate-solver/branches/main, both gh reads carrying fixed_env exactly PATH /usr/bin:/bin, HOME from login_home and XDG_RUNTIME_DIR and DBUS_SESSION_BUS_ADDRESS from os.getuid(), with GH_HOST set and a tmp_path folder prepended to PATH in the turn, and without the entry exits 1 naming run_granted_queued_row with claim, row and ran marker unchanged; ergane and plate-solver turns refuse each other's rows before any bounds read; an ergane row with o/ergane recorded reads repos/o/ergane/contents/operator/bounds.yaml?ref=ergane-buildout and repos/o/ergane/branches/ergane-buildout, a comment line inside allowed_unattended before the entry still grants it, bounds with no version line refuse, and with no recorded GitHub repository run-row exits 1 naming the missing record before any gh read; rows.py queue writes a plate-solver grant's epic-condition row as its grant's, refuses its landing_tip_moved row and a --repo ergane row with exit 1 and no write, queues an ergane grant's row on either condition, and ROWS_SCHEMA_VERSION is still 3; operator/README.md's Rows section, with its whitespace collapsed, holds `import-packet` remains Ergane's, and imports add no scope rows; a queued row is its grant's repository's, and `act.py run-row` runs it only as that repository's landed bounds allow. and no longer holds Queued actions and `import-packet` remain Ergane's; imports add no scope rows., and directly after it the plan's sentence naming repo's --github and --target and the repo_identity table; turn.md holds the plan's two sentences in place of 286's observe-and-ask sentence and after its unavailable-bounds sentence, and a started turn's rendered turn.md keeps 287's 12 commands each matching one allow and no deny rule, no bare verb, and at most 6000 characters with a 128-character tree path; the README's Turns section holds, after the run_granted_queued_row sentence, the plan's six sentences in order, three naming presses and answers, then the run-row sentence that act.py run-row reads the turn's own repository's landed operator/bounds.yaml the same way for a queued row whose grant's repository must be the turn's own and runs it only when that file grants run_granted_queued_row, refusing it for bounds that cannot be read or filled or are not version 1, then the sentence giving a checkout fallback only for a repository other than Ergane, then the one saying no repository's turn starts or is reaped while Ergane has no recorded target; and its deadline-lane sentence in place of 286's, after US1's hard-limit sentence.
      decision: spec.md FR-015, FR-016, FR-018 and FR-019; docs/decisions.md D-101
    - path: tests/test_282_us1_a_turn_acts_through_one_script.py
      status: existing
      disposition: preserve
      assertion: Every run-row test passes unedited on the rig's recorded ergane identity and its login_home replacement, US2's; the refusal texts it asserts (bounds, read failed) are landed_bounds' own, and the call kinds keep their order.
      decision: spec.md FR-018
    - path: tests/test_282_us4_a_queued_action_runs_once.py
      status: existing
      disposition: preserve
      assertion: A queued row's prompt still carries the whole run-row command, and the queue lane's turns are unchanged.
      decision: spec.md FR-018
    - path: tests/test_282_us2_a_turns_tools_are_closed.py
      status: existing
      disposition: preserve
      assertion: The template's allow and deny lists, its placeholders and the prompt's seven points and 287's phrases are unchanged, and the README phrases it pins hold.
      decision: spec.md FR-015
    - path: tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py
      status: existing
      disposition: preserve
      assertion: With US4's two sentences, turn.md still has exactly 12 full commands, each matching one allow rule and no deny rule, no act.py or rows.py verb outside a full command, and at most 6000 characters with a 128-character tree path.
      decision: spec.md FR-015
    - path: tests/test_286_us5_turns_run_in_their_repository.py
      status: existing
      disposition: replace
      assertion: The run-row case of test_other_repository_cannot_act_or_read_the_store, a plate-solver queued row inserted with SQL with a repo_scope row for its grant, with ERGANE_OPERATOR_REPO=plate-solver outside a turn and no GitHub repository recorded for plate-solver, exits 1 naming the missing record before any gh read, with the claim, the row and the ran marker unchanged. test_home_refuses_a_sql_inserted_foreign_queued_row, test_run_row_rejects_unavailable_bounds_before_running_anything and test_run_row_accepts_filled_ops_placeholder pass unedited on the rig's recorded o/ergane. test_prompt_adds_the_two_exact_sentences_in_one_paragraph asserts that the paragraph after the ordinary-turn paragraph is US4's first sentence, 286's sentence beginning When the brief shows the bounds as unavailable, and US4's second sentence, joined by single spaces; every other test of the module is unchanged.
      decision: spec.md FR-015 and FR-018; docs/decisions.md D-101, which supersedes 286's decision 9
    - path: tests/test_286_us1_every_row_belongs_to_one_repository.py
      status: existing
      disposition: replace
      assertion: test_queue_uses_its_grant_without_scope_and_only_ergane_may_queue keeps its name, and the plate-solver grant's ps-queue and ps-explicit rows, whose condition holds no landing_tip_moved, are written as the grant's with no repo_scope row where 286 refused them with queued actions run only for ergane; its refusals of wrong-home and wrong-ps, a named repository other than the grant's, are kept; every other test of the module is unchanged.
      decision: spec.md FR-019; docs/decisions.md D-101
    - path: tests/test_286_us6_ergane_operator_installs_a_repository.py
      status: existing
      disposition: replace
      assertion: 'test_readme_repositories_section_and_turns_sentences_follow_the_plan keeps its name, and DEADLINE_SENTENCE becomes An escalation or near-expiry question of another repository Ergane builds starts a deadline turn on the same terms while the deadline lane is on, and that turn presses or answers only as its own repository''s landed bounds allow, recording an ask and deferring its event otherwise., still asserted directly after US1''s hard-limit sentence, and 286''s sentence ending but that turn presses, answers and runs nothing: it records an ask and defers its event. is no longer in the Turns section; every other assertion of the module is unchanged.'
      decision: spec.md FR-016; docs/decisions.md D-101
    - path: tests/test_291_us3_the_operator_scripts_git_runs_no_planted_fsmonitor_or_hook.py
      status: existing
      disposition: preserve
      assertion: Passes unedited. run_row's reads through landed_bounds pass fixed_env and the row's own call does not, so act.run without fixed_env keeps SAFE_GIT_ENV last as spec 291 left it; act.py keeps exactly one module-level SAFE_GIT_ENV literal and imports only the standard library.
      decision: spec.md FR-018 and FR-024
    preserved_behavior:
    - run-row keeps spec 282's order, marker, finish and refusals, runs every row through run in the Ergane checkout, and still refuses another repository's row for ergane.
    - rows.py's queue keeps 286's rules for ergane's grants, and its check of a named repository against the grant's.
    - No table, column, index or schema version is added to operator.db, and no allow or deny rule of operator/turn-settings.json changes.
    - Every other test of tests/test_286_us5_turns_run_in_their_repository.py, tests/test_286_us1_every_row_belongs_to_one_repository.py and tests/test_286_us6_ergane_operator_installs_a_repository.py passes unedited, the README's Rows section keeps the three sentences test_readme_documents_repository_commands_and_the_three_plan_sentences pins, and US1's README sentences stay as US1 wrote them.
    - US2's tests/test_289_us2_a_turn_cannot_choose_its_repository.py passes unedited, its run-row fixed_env assertions included, now that run_row reads through landed_bounds. It runs run-row on 282 US1's rig, whose recorded o/ergane names both reads, whose BOUNDS grants run_granted_queued_row and whose login_home replacement serves gh_env, so its outside-turn password-database clause still refuses before any gh call; it tells the two reads apart by Recorder.kind, never by their argv, which this story rewrites; and its US2-S6 asserts no run-row outcome beyond the cgroup and repository clauses, whose repository plate-solver is not active refusal this story keeps.
    - US5's tests/test_289_us5_a_node_cannot_change_whose_epic_it_is.py passes unedited, though this story writes the rows.py and act.py it tests, since its repo cases touch no rule of queue, and its press, outside a turn on the same rig, is as US3 leaves it.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_289_us4_a_queued_row_runs_only_as_its_bounds_allow.py tests/test_282_us1_a_turn_acts_through_one_script.py tests/test_282_us4_a_queued_action_runs_once.py tests/test_286_us1_every_row_belongs_to_one_repository.py tests/test_286_us5_turns_run_in_their_repository.py tests/test_286_us6_ergane_operator_installs_a_repository.py tests/test_282_us2_a_turns_tools_are_closed.py tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py tests/test_289_us3_a_turn_presses_and_answers_only_as_its_bounds_allow.py tests/test_289_us2_a_turn_cannot_choose_its_repository.py tests/test_289_us1_each_repository_has_its_own_ordinary_turn.py tests/test_289_us5_a_node_cannot_change_whose_epic_it_is.py tests/test_291_us3_the_operator_scripts_git_runs_no_planted_fsmonitor_or_hook.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator, on Bryan''s word. The queue lane stays as Bryan has it; another repository''s queued rows run only once its bounds grant run_granted_queued_row in Bryan''s own pull request. Before rolling the worker back past this spec with the queue lane on, take the lane off until another repository''s queued rows have expired (plan: Upgrade and migration, Downgrade).'
    writes:
    - operator/act.py
    - operator/rows.py
    - operator/turn.md
    - operator/README.md
    - tests/test_289_us4_a_queued_row_runs_only_as_its_bounds_allow.py
    - tests/test_286_us1_every_row_belongs_to_one_repository.py
    - tests/test_286_us5_turns_run_in_their_repository.py
    - tests/test_286_us6_ergane_operator_installs_a_repository.py
    - specs/289-each-repository-acts-under-its-own-bounds-and-limits/artifacts/us4-evidence.md
    no_write_reason: ''
    shared_writes: []
    open_questions: []
  US5:
    tests:
    - path: tests/test_289_us5_a_node_cannot_change_whose_epic_it_is.py
      status: new
      disposition: add
      assertion: With plate-solver active at P and no target recorded and ergane's target T recorded, a wake records events of epics at P, P/ and T as plate-solver, plate-solver and ergane and records none for an epic at Q, counting its changes in skipped_other, an epic at P answered with the operator checkout's origin stays plate-solver's, and the wake's runner makes no git call; with an active ergane row and no ergane target the wake records unavailable identity ergane has no recorded target, saying no repository's turn starts or is reaped until the Operator records it with rows.py repo --target, with no snapshot, no event and no source call, and once the target is recorded with rows.py repo --id ergane --checkout E --landing-branch ergane-buildout --target T, the two flags spec 286 requires repeated, the next wake records escalation_pending for ergane for an escalation of an epic at T that appeared meanwhile; with only plate-solver active an epic elsewhere with the operator checkout's origin records no event, an epic with no target_repo and one at a path two active repositories record are unknown; a table with no active row records no event for any epic with a target_repo, counting it in skipped_other; no such wake makes a git call, and with no operator_repos table every target is spec 280's; rows.py repo records --github and --target in repo_identity with its away-log summary naming what is recorded, writes nothing and appends no line when unchanged, keeps recorded values when neither flag is given, refuses a malformed --github, a --landing-branch with a . or .. segment, or a --target 286's checkout rule refuses with exit 2, and with exit 1 a target equal to another active repository's recorded path or a checkout move of plate-solver onto ergane's recorded target, each with no write, and refuses either flag inside a turn with exit 2; ROWS_SCHEMA and ROWS_SCHEMA_VERSION are 286's, IDENTITY_SCHEMA creates repo_identity with slug, github, target, recorded_at and recorded_by, a schema-3 database gains it only from a repo that records an identity with every other table, row and the version row unchanged, and a refused one leaves no table; a press outside a turn, with act.py taken from 282 US1's rig and never from a load of the module's own, of an unknown-target escalation exits 0 when epic_status's target_repo is T, T/ or T/., its first call the query and its last the resolve, none a git call and no call between them asserted, and exits 1 with no resolve when the path differs or is missing, ergane has no recorded target, or there is no repo_identity table.
      decision: spec.md FR-020 to FR-023; docs/decisions.md D-101, which records Bryan's answer that attribution comes from operator-recorded values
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
    - path: tests/test_286_us4_the_wake_records_each_repository.py
      status: existing
      disposition: replace
      assertion: 'test_epic_events_match_active_origins_and_keep_home_precedence and test_deadline_events_keep_the_deadline_lane_label_for_every_target keep their names and attribute by recorded path, ergane''s target recorded before the first wake: an epic at plate-solver''s checkout is plate-solver''s whatever its origin, an epic at ergane''s recorded target is ergane''s, an epic at an unrecorded path, a closed repository''s checkout or the operator checkout records no event and is counted in skipped_other, an epic at a path two active repositories record and one with no target_repo are unknown, each deadline-class event records start a deadline turn, and no wake makes a git call. test_ended_epics_use_the_previous_snapshot_origin_and_landing_moves_stay_home, test_without_operator_repos_the_recorded_sources_keep_280_targets_counts_and_events, test_the_next_wake_migrates_schema_one_before_appending_its_record and every other test of the module pass unedited.'
      decision: spec.md FR-021 and FR-023; docs/decisions.md D-101, which records Bryan's answer that attribution comes from operator-recorded values
    - path: tests/test_291_us3_the_operator_scripts_git_runs_no_planted_fsmonitor_or_hook.py
      status: existing
      disposition: preserve
      assertion: Passes unedited. act.py's run and wake.py's run_read keep SAFE_GIT_ENV last as spec 291 left them, each script keeps exactly one module-level SAFE_GIT_ENV literal, and every import statement in either names a standard-library module.
      decision: spec.md FR-021 and FR-022
    preserved_behavior:
    - A database with no operator_repos table keeps spec 280's attribution exactly, as 286 left it for that case.
    - ROWS_SCHEMA, ROWS_SCHEMA_VERSION 3, the wake's schema 2 and the turns schema 1 are unchanged; repo_identity is created only by rows.py repo recording an identity.
    - 286's repo without --github or --target behaves exactly as 286 left it, except that a --landing-branch with a . or .. segment, which no git ref has, exits 2; and repo stays refused inside a turn.
    - act.py imports only the standard library, and importing it loads no other operator script.
    - 286's repo with an unchanged checkout and no new identity value writes nothing and appends no line, as record_repo's early return does today.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_289_us5_a_node_cannot_change_whose_epic_it_is.py tests/test_282_us1_a_turn_acts_through_one_script.py tests/test_280_us1_a_wake_records_the_floor.py tests/test_280_us2_a_change_becomes_an_event.py tests/test_286_us4_the_wake_records_each_repository.py tests/test_286_us1_every_row_belongs_to_one_repository.py tests/test_291_us3_the_operator_scripts_git_runs_no_planted_fsmonitor_or_hook.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator, on Bryan''s word. From a checkout of ergane-buildout at its tip, at or after US5''s merge, before any worker deploy of a build that contains it, run Ergane''s bounds read in a unit''s shape with act.py''s fixed environment and expect the landed file''s bytes, then record ergane''s identity with this spec''s rows.py from that checkout, since the deployed scripts in deployments/current do not carry US5 before that deploy: python3 -I <that checkout>/operator/rows.py repo --id ergane --checkout /home/tharpeboxadmin/code/ergane --landing-branch ergane-buildout --github bryantharpeorg/ergane --target <ergane target> --by <name>, the T= path of the dispatch scripts that start Ergane''s epics, never a path read from a wake snapshot. No worker deploy of a build containing US5''s merge runs until sqlite3 -readonly over operator_repos joined with repo_identity prints active|bryantharpeorg/ergane|<ergane target>, whether it deploys this spec''s last merge or a later tip deployed for another spec while this spec''s stories land, and the Operator reruns the query before each such deploy (plan: Operator steps after landing, release step 1). On tharpebox ergane has been installed with no target since 286''s step 3 ran on 2026-12-12 at 9:16 PM Central (2026-12-13T03:16:45Z), so any deploy that carries US5 before this step opens the identity gap, loudly: every wake is unavailable, losing nothing, and no repository''s turn starts or is reaped, the deadline lane included, until the identity is recorded. So this step runs after US5 merges and before the first deploy that carries it. Where ergane has no active row, every Ergane epic would instead be other and its escalations skipped with no alarm. Before that deploy and after it, list the dispatched target of every epic in the latest stored snapshot read-only and confirm each is a recorded path, recording a running epic''s other path only when no epic in that snapshot is at the repository''s current recorded path; then the check is the first Ergane epic dispatched: the first wake after it starts records its epic_started event with target ergane; until then keep the deadline lane attended, and if it is other, record its dispatched target_repo and answer by hand any escalation it raised meanwhile (release step 2). Then resolve the open finding hardening/a-node-can-rewrite-its-targets-origin-and-change-whose-epic-the-operator-thinks-it-is by hand, citing the deployed build, that event, and spec 291 with its resolved finding hardening/a-node-can-plant-git-config-or-hooks-that-run-outside-its-sandbox, and say in the resolution what stays open: the Temporal finding hardening/sandboxes-share-the-host-network-so-an-agent-can-drive-the-unauthenticated-temporal-frontend, the two open critical findings by which a node still runs code as the account, hardening/a-nested-repository-in-a-node-worktree-can-run-its-own-git-filter-in-the-workers-git and hardening/candidate-manifest-parser-executes-worktree-python-on-the-host, the shared-path link finding hardening/a-node-can-plant-links-in-a-target-clones-shared-git-paths-that-others-git-writes-through, and the directory-.git and host-backend cases (plan: The open finding).'
    writes:
    - operator/rows.py
    - operator/wake.py
    - operator/act.py
    - tests/test_289_us5_a_node_cannot_change_whose_epic_it_is.py
    - tests/test_282_us1_a_turn_acts_through_one_script.py
    - tests/test_286_us4_the_wake_records_each_repository.py
    - specs/289-each-repository-acts-under-its-own-bounds-and-limits/artifacts/us5-evidence.md
    no_write_reason: ''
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
  US6:
    tests:
    - path: tests/test_289_us6_the_brief_reads_another_repositorys_bounds_from_github.py
      status: new
      disposition: add
      assertion: With the brief exec'd as 285's and 286's modules do, run and login_home replaced by recording stubs, since the gate's sandbox has no password database, and plate-solver active at P on main with o/plate-solver recorded through spec 289's rows.py repo, plate-solver's Bounds section calls run once with gh api repos/o/plate-solver/contents/operator/bounds.yaml?ref=main --jq .content, no cwd keyword and fixed_env exactly PATH /usr/bin:/bin, HOME from login_home and XDG_RUNTIME_DIR and DBUS_SESSION_BUS_ADDRESS from os.getuid(), shows As landed on main in o/plate-solver on GitHub. Bryan's file; never edit it. Propose changes as asks. and the text without its comment line, fills HOME as 286 fills it, runs that read with cwd / and the same argv and fixed_env when the brief has no Ergane checkout, as 286's US11 builds it, and with P holding another operator/bounds.yaml and the stub answering any git show with a third text shows only the GitHub text and makes no git call; no repo_identity table, no recorded github, the brief's own login_home with pwd.getpwuid raising KeyError, a raising read, content that is not base64 or not UTF-8, and a text holding NOSUCH as a placeholder each make the section's body begin unavailable naming the cause with no bounds line; Ergane's Bounds section is 286's and none of Ergane's run calls carries fixed_env; the brief's run given fixed_env passes that mapping updated by SAFE_GIT_ENV as env, with nothing from os.environ, and without it passes os.environ updated by SAFE_GIT_ENV; with wakes of the last 24 hours at skipped_other 2 and 1 and an older one at 5, Ergane's and plate-solver's Wake sections hold the Skipped line with 3 after the Last 24 h and Turns lines and before any event line, and with every recent wake at 0 or a wakes table without the column no line begins Skipped and the rest is 286's; a last wake whose outcome is US5's identity text shows it whole on both briefs' Last wake lines, and with that wake, a 300-character Turns line, five event lines and the Skipped line in a section over 700 characters once every event line is dropped, the section equals the one the same database gives with every wake's skipped_other at 0, the Skipped line dropped whole before the Last wake or Turns line is cut.
      decision: spec.md FR-025 and FR-026; docs/decisions.md D-101; plan.md question 2, Bryan's answer of 2026-12-12
    - path: tests/test_280_us3_the_brief_shows_the_wake.py
      status: existing
      disposition: preserve
      assertion: Every Wake section line and count it pins holds; its wakes have skipped_other 0 by the column's default, so no Skipped line appears.
      decision: spec.md FR-026
    - path: tests/test_285_us4_the_brief_fits_the_hook_and_warns.py
      status: existing
      disposition: preserve
      assertion: Its wake_database builds a wakes table with no skipped_other column, so the Wake section's lines, cuts and counts are unchanged and no Skipped line appears.
      decision: spec.md FR-026
    - path: tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py
      status: existing
      disposition: preserve
      assertion: The brief's Turns line still follows the Last 24 h line, with no Skipped line in its fixtures.
      decision: spec.md FR-026
    - path: tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py
      status: existing
      disposition: replace
      assertion: test_repository_reads_and_all_commands_name_their_folder and the plate-solver cases of test_bounds_fill_both_names_from_the_environment_before_comparison, test_whole_bounds_validation_precedes_comments_home_and_fallback and test_missing_home_prevents_the_ops_fallback keep their names and record plate-solver's identity with --github o/plate-solver; plate-solver's Bounds read is gh api repos/o/plate-solver/contents/operator/bounds.yaml?ref=main --jq .content in the Ergane checkout with fixed_env as its only keyword, the section says As landed on main in o/plate-solver on GitHub., it is unavailable when the read fails whatever P holds, and the placeholder cases are served as base64 through that read; the fixture's run stub, which takes **kwargs, gains one branch before its gh api catch-all that answers the bounds read with base64 of its landed text or raises its bounds_error, and Fixture.__init__ sets the namespace's login_home to a function returning a folder under the fixture's root, so no test reaches the password database; plate-solver's identity is recorded in those four tests only, after fixture.register() and before any of them sets or unsets HOME, never in Fixture.register(), so test_non_main_repository_tip_includes_the_promotion_branch keeps its two gh api calls; every ergane case and every other test of the module is unchanged.
      decision: spec.md FR-025; docs/decisions.md D-101; plan.md question 2, Bryan's answer of 2026-12-12
    - path: tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py
      status: existing
      disposition: replace
      assertion: test_a_registered_repository_brief_needs_no_ergane_checkout keeps its name and, with o/plate-solver recorded in that test, asserts that plate-solver's Bounds section says As landed on main in o/plate-solver on GitHub., that its one Bounds read runs with cwd / and fixed_env, and that every other call ran in P as before; the module's run stub gains a fixed_env keyword and answers the bounds read with base64, and its Fixture.__init__ sets the namespace's login_home to a function returning a folder under the fixture's root; every other test of the module records no identity, so never reaches login_home, and is unchanged.
      decision: spec.md FR-025; docs/decisions.md D-101; plan.md question 2, Bryan's answer of 2026-12-12
    - path: tests/test_286_us4_the_wake_records_each_repository.py
      status: existing
      disposition: preserve
      assertion: Its Wake-section tests build wakes through the wake's schema, with skipped_other at the column's default 0, so no Skipped line appears and their counts, filters and overflow hold.
      decision: spec.md FR-026
    - path: tests/test_291_us3_the_operator_scripts_git_runs_no_planted_fsmonitor_or_hook.py
      status: existing
      disposition: preserve
      assertion: Passes unedited. The brief's run without fixed_env passes os.environ updated by SAFE_GIT_ENV as spec 291 left it, the brief keeps exactly one module-level SAFE_GIT_ENV literal, and it imports only the standard library, the pwd that its login_home uses included.
      decision: spec.md FR-025
    preserved_behavior:
    - Ergane's brief makes every run call spec 286's makes, keyword for keyword, and every section of it is 286's but for the Wake section's Skipped line and fit_wake's one step that drops it first.
    - bounds() keeps its zero-argument signature, and every section call in main keeps its text and order (286's trap 34).
    - The brief imports only the standard library, imports no other operator script, and writes nothing it did not write before.
    - No table, column, index or schema version is added to operator.db; the brief reads repo_identity read-only.
    - Every other test of tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py and tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py passes unedited, and another repository's brief still shows its bounds on a host with no Ergane checkout, as 286's US11 does.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_289_us6_the_brief_reads_another_repositorys_bounds_from_github.py tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py tests/test_286_us4_the_wake_records_each_repository.py tests/test_280_us3_the_brief_shows_the_wake.py tests/test_285_us4_the_brief_fits_the_hook_and_warns.py tests/test_281_us3_the_brief_reads_rows.py tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py tests/test_289_us5_a_node_cannot_change_whose_epic_it_is.py tests/test_291_us3_the_operator_scripts_git_runs_no_planted_fsmonitor_or_hook.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator, on Bryan''s word. The one worker deploy brings US6 to sessions through the deployed tree''s packaged brief that 286''s hooks record (plan: Upgrade and migration). Once plate-solver''s identity is recorded during its move, which on Bryan''s answer to plan question 4 also waited for spec 291, landed and deployed on 2026-12-13 Central, run its brief once with --sizes --repo plate-solver and check its Bounds section says As landed on main in bryantharpeorg/plate-solver on GitHub (plan: The plate-solver move, step 5). Going back past this story returns the brief to the checkout''s ref; record that in the away-log first if plate-solver has moved (plan: Downgrade).'
    writes:
    - operator/session-brief.py
    - tests/test_289_us6_the_brief_reads_another_repositorys_bounds_from_github.py
    - tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py
    - tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py
    - specs/289-each-repository-acts-under-its-own-bounds-and-limits/artifacts/us6-evidence.md
    no_write_reason: ''
    shared_writes: []
    open_questions: []
```
