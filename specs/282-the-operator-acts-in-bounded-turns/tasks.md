# Tasks: The operator acts in short, bounded turns

## Phase 1: User Story 1 - A turn acts only through one checked script

- [ ] T001 [US1-S1] Write the failing control first in `tests/test_282_us1_a_turn_acts_through_one_script.py`: load `operator/act.py` with `importlib.util.spec_from_file_location`, and call `main(["press", …], now=…, runner=<recording runner>)` with a store, an away-log and `operator.db` under `tmp_path`, the database at `tmp_path / "operator" / "operator.db"` (trap 9). Run it on your unchanged base and paste the failure into `specs/282-the-operator-acts-in-bounded-turns/artifacts/us1-evidence.md`. Never touch `~/ergane-ops` or the runtime stores (trap 9).
- [ ] T002 [US1-S8] (FR-001) Create `operator/act.py` with its module docstring, the constants from `plan.md`, `TREE` from `__file__`, `TEMPORAL`, the runner (no `shell=True`, the one fixed `bash -c` wrapper copied from `run_read`) and `ergane(*args)`, which runs the deployed tree's `.venv/bin/ergane`, never `python -m`. Import only the standard library.
- [ ] T003 [US1-S9] [US1-S11] (FR-013) Add the turn guard on parsed values (`allow_abbrev=False` on the parser and on every subparser, options defaulting to `None`): with `ERGANE_TURN_DIR` set, `--db`, `--store` and `--away-log` in any spelling exit 2, and `run-row` takes `--by` only as `daemon turn <the turn directory's name>`. Collapse whitespace and cut every away-log line to 400 characters.
- [ ] T004 [US1-S1] [US1-S2] [US1-S3] (FR-002) Add `press`: read the store row read-only, find its `escalation_pending` event, settle an `unknown` target as `plan.md` gives it (loading `normalize_remote` from the deployed `wake.py`), apply the choice rule, run `build resolve`, and append the away-log line.
- [ ] T005 [US1-S4] (FR-003) Add `answer` with its checks, passing the stripped text as one argument to `build answer`.
- [ ] T006 [US1-S5] [US1-S10] Add the read verbs `status`, `pending` and `show`, which write nothing, and `defer`, which only inside a turn writes `handled.json` into `ERGANE_TURN_DIR`, and exits 1 for an unresolved escalation whose `choices` hold `RETRY` or `KILL`.
- [ ] T007 [US1-S6] [US1-S7] (FR-004) Add `run-row`, following the nine steps in `plan.md` in order. Read the landed bounds through `gh api` (trap 6), and the current worker version from the text line `CurrentVersionBuildID`. Refuse `~` argv elements and unknown `@` values. Create the ran marker (step 7) before the argv runs, and refuse a row already marked. Record the outcome through `rows.py finish`, passing `--db` and `--away-log` outside a turn. Every refusal runs nothing and leaves the claim held.
- [ ] T008 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] [US1-S6] [US1-S7] [US1-S8] [US1-S9] [US1-S10] [US1-S11] Assert every scenario in `tests/test_282_us1_a_turn_acts_through_one_script.py`.
  - **Fixtures.** Build the store with the `escalations` and `questions` columns `plan.md` cites. Build `operator.db` with spec 280's `SCHEMA` and spec 281's `ROWS_SCHEMA`, loading their modules the way their tests do.
  - **The runner.** Use a hybrid runner (trap 9): it answers `gh`, `temporal`, `git` and the factory CLI from a table, and runs `rows.py` for real against the temporary database, with `ERGANE_OPS_DIR` set to a temporary directory.
  - **Checks.** Every recorded argv is a list, and no call used `shell=True`. The module's imports are all in `sys.stdlib_module_names`. For US1-S9, try `--db=x` and `--away x` as well as the full flags.
- [ ] T009 [US1-S9] Run the development command from `plan.md`. Paste the passing run, as `pytest -q` output only, into `specs/282-the-operator-acts-in-bounded-turns/artifacts/us1-evidence.md`. Run the unchanged `declared_gates`, then return for the unchanged pipeline, judge and protected landing.

## Phase 2: User Story 2 - A turn's tools are closed, and no session is the seat

- [ ] T010 [US2-S1] Write the failing control first in `tests/test_282_us2_a_turns_tools_are_closed.py`: read `operator/turn-settings.json`, render its three placeholders with `tmp_path` paths, and parse it. Paste the failure into `specs/282-the-operator-acts-in-bounded-turns/artifacts/us2-evidence.md`.
- [ ] T011 [US2-S1] [US2-S2] [US2-S3] (FR-005) Create `operator/turn-settings.json` exactly as `plan.md` gives it, with the absolute `Read(/{…}/…)` rules.
- [ ] T012 [US2-S4] Create `operator/turn.md` with the seven points `plan.md` lists, in that order, in at most 6000 characters.
- [ ] T013 [US2-S6] (FR-014) In `operator/rows.py`'s `parser()`, build every verb's subparser with `allow_abbrev=False` and default `--db` and `--away-log` to `None`. In its `main`, resolve them after parsing, and return 2 for either when `ERGANE_TURN_DIR` is set, before `open_rows`. Change nothing else in `rows.py`.
- [ ] T014 [US2-S5] (FR-006) In `operator/session-brief.py`, replace `seat` with `operators` and `section("Seat", …)` with `section("Operators", operators)` in the same place. Read nothing from the packet's `ownership`. Leave every other section, their order and `MAX_CHARS` as they are (trap 11).
- [ ] T015 [US2-S7] In `operator/README.md`, add the three file entries, make the three seat edits `plan.md` lists, and add the `## Turns` section. In `tests/test_281_us3_the_brief_reads_rows.py`'s `test_readme_describes_rows_the_operator_import_and_the_remaining_seat_check`, replace only the seat-check sentence's assertion, as US2's record gives it (trap 11).
- [ ] T016 [US2-S1] [US2-S2] [US2-S3] [US2-S4] [US2-S5] [US2-S6] [US2-S7] Assert every scenario in `tests/test_282_us2_a_turns_tools_are_closed.py`.
  - **The template.** Compare `permissions.allow` with the list in `plan.md` as a set and as a count.
  - **The brief.** Never run it as a subprocess: its `main` reads live sources (systemctl, temporal, `gh`, `ergane`). Build it as `test_281_us3_the_brief_reads_rows.py`'s landed-source test does: set `ERGANE_OPS_DIR` to a temporary directory whose packet names another owner, exec the source, stub every section that reads outside the file, and call `main` with `--text`, once with a fixture session id on stdin and once with `{}`.
  - **`rows.py`.** Run it as a subprocess with and without `ERGANE_TURN_DIR`.
  - **No `claude`.** No `claude` process runs in this test (trap 8).
- [ ] T017 [US2-S7] Run the development command from `plan.md` with `tests/test_operator_bounds.py` unedited. Paste the passing run into `specs/282-the-operator-acts-in-bounded-turns/artifacts/us2-evidence.md`. Run the unchanged `declared_gates`, then return for the unchanged pipeline, judge and protected landing.

## Phase 3: User Story 3 - The wake runs turns in two lanes

- [ ] T018 [US3-S1] Write the failing control first in `tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py`: load `operator/turns.py` and call `act_on` on a temporary `operator.db` at `tmp_path / "operator" / "operator.db"`, with `ops=tmp_path`, holding one fresh `deadline` event, with a hybrid runner (trap 9). Paste the failure into `specs/282-the-operator-acts-in-bounded-turns/artifacts/us3-evidence.md`.
- [ ] T019 [US3-S1] [US3-S5] (FR-007, FR-009) Create `operator/turns.py` with the constants, the `turns`, `holds` and `usage_reads` tables and `start_turn`, as `plan.md` gives them:
  - commit the `starting` row before the claim subprocess;
  - claim with no `--pid`, passing `--db` and `--away-log`, and treat the claim's exit statuses as `plan.md` gives them;
  - run every `temporal` command as `str(TEMPORAL)`;
  - render the template into `<ops>/turns/<turn_id>/` (trap 7);
  - start the transient unit with the exact `claude -p` argv (trap 2), including the two Bash timeout variables (trap 7).
- [ ] T020 [US3-S2] [US3-S3] [US3-S4] [US3-S9] (FR-008) Add `act_on`'s candidates step and both lanes:
  - candidates are every unclaimed or lapsed event within `FRESH_S`, oldest first (trap 5), with the target and still-pending rules from `plan.md`;
  - deadline turns start with no cap and no usage read;
  - ordinary turns run one at a time, under the two caps and the usage ceiling, reusing a reading under 10 minutes old;
  - every hold is recorded.
- [ ] T021 [US3-S6] [US3-S7] Add the reap step from `plan.md`:
  - `systemctl --user is-active` exiting 3 is an answer, not an error;
  - a turn is `done` only when its event was handled, and a store resolution of `EXPIRED` is not handled;
  - the counts, denials and transcript are recorded;
  - the claim is finished `done`, left to lapse, or finished `failed` after `MAX_TURNS_PER_CLAIM` turns.
- [ ] T022 [US3-S8] (FR-010) In `operator/wake.py`'s `main`:
  - accept `--act` with lanes, and with it require `--db` to name `<dir>/operator/operator.db`, passing `<dir>` as `ops`;
  - refuse it with exit 2 when there is no `__file__`;
  - record the wake through the unchanged `wake()`, then call `act_on`, whose errors give exit 6;
  - replace the no-flag message with the one `plan.md` gives.

  Do not touch `wake()` or `CliSources` (trap 1). In `operator/wake-current.sh`, pass `--act "$ERGANE_OPERATOR_LANES"` in place of `--dry-run` when that variable is set and nonempty, and keep its mode `0755` (trap 17).
- [ ] T023 [US3-S8] In `tests/test_280_us1_a_wake_records_the_floor.py`, replace only the message assertion in `test_without_dry_run_the_command_refuses_before_writing_anything`, so that it checks the new message names `--dry-run` and `--act`. Keep its exit status and nothing-written assertions, and change nothing else in the module.
- [ ] T024 [US3-S10] (FR-012) In `operator/session-brief.py`'s `wake_lines`, add the turns line from `plan.md` straight after the `Last 24 h:` line, keeping the section's title and its 700 characters. In `operator/README.md`, describe `ERGANE_OPERATOR_LANES` in `## Turns`.
- [ ] T025 [US3-S1] [US3-S2] [US3-S3] [US3-S4] [US3-S5] [US3-S6] [US3-S7] [US3-S8] [US3-S9] [US3-S10] Assert every scenario in `tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py`.
  - **Time.** Pass `now`, and build wakes and events with times relative to it.
  - **Fixtures.** Answer `claude -p /usage` with fixture text. Write fixture result files and transcripts under `tmp_path`, and pass `transcripts=` pointing there.
  - **The store.** Give the reap a fixture verification store with resolved and unresolved rows, through `store=`.
  - **Lapsed leases.** `rows.py` judges a lease against the wall clock, not the test's `now`. Make a lease lapse by setting `claims.lease_until` in the past with SQL, never by moving `now`.
  - **Deferred.** Write a `handled.json` fixture to show a deferred event counts as handled.
  - **Assertions.** Assert counts before and after, never that a table is empty (trap 10).
- [ ] T026 [US3-S8] Run the development command from `plan.md`. Paste the passing run, as `pytest -q` output only, into `specs/282-the-operator-acts-in-bounded-turns/artifacts/us3-evidence.md`. Run the unchanged `declared_gates`, then return for the unchanged pipeline, judge and protected landing.

## Phase 4: User Story 4 - A queued action runs once, when its condition is met

- [ ] T027 [US4-S1] Write the failing control first in `tests/test_282_us4_a_queued_action_runs_once.py`: with the database at `tmp_path / "operator" / "operator.db"`, record a grant and a queued row through `rows.py`, add an `epic_completed` event from a later wake, and call `due_rows`. Paste the failure into `specs/282-the-operator-acts-in-bounded-turns/artifacts/us4-evidence.md`.
- [ ] T028 [US4-S1] [US4-S2] [US4-S3] (FR-011) Add `due_rows` and `known_when` to `operator/turns.py`, with the three `when` forms in `plan.md`, read from `when_json`. Only an event from a wake later than the row's `created_at` counts. A `claimed` row whose `daemon turn` claim lapsed unfinished, with no ran marker and under `MAX_TURNS_PER_CLAIM` turns, is due again. With each pending row, return the event that met it.
- [ ] T029 [US4-S4] In `operator/rows.py`, add the `expire` verb as `plan.md` gives it, and add `expire` to the README's `## Rows` verb list. Leave every other verb as it is.
- [ ] T030 [US4-S4] [US4-S5] [US4-S6] [US4-S7] [US4-S8] Add the `queue` lane to `act_on`:
  - expire pending rows past their expiry, and finish `failed` (`expired while claimed`) each claimed row past its expiry whose claim lapsed;
  - hold a pending row whose `when` fails `known_when` as `held: unreadable when`;
  - in the reap, finish `failed` (`ran, outcome not recorded`) a queued row's claim left unfinished with a ran marker, and never retry it;
  - make each due row with an active grant an ordinary-lane candidate after the `needs_judgment` events, with the prompt `plan.md` gives;
  - check `requires` before claiming, and hold a row whose requirement fails without claiming it;
  - retry its claim as US3's reap does.

  In `operator/session-brief.py`'s queue section, label due pending rows `due`, with the brief's own copy of the due rule, inside the section's one `rows_reader` connection. With no `events` or `wakes` table, label nothing; with no `turns` table, no turn is running. Give unknown `when` forms no label, so spec 281's queue tests pass unedited.
- [ ] T031 [US4-S1] [US4-S2] [US4-S3] [US4-S4] [US4-S5] [US4-S6] [US4-S7] [US4-S8] Assert every scenario in `tests/test_282_us4_a_queued_action_runs_once.py`. Leave US3's test module and spec 281's test modules unedited.
- [ ] T032 [US4-S7] Run the development command from `plan.md` with US3's test module unedited. Paste the passing run into `specs/282-the-operator-acts-in-bounded-turns/artifacts/us4-evidence.md`. Run the unchanged `declared_gates`, then return for the unchanged pipeline, judge and protected landing.
