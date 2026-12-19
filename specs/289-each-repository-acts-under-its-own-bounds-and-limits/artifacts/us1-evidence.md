# US1 evidence: each repository has its own ordinary turn and limits

Development command, from the plan's US1 checks (temp-folder recipe, plan trap 4):

```
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider \
  --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_289_us1_each_repository_has_its_own_ordinary_turn.py \
  tests/test_286_us5_turns_run_in_their_repository.py tests/test_286_us6_ergane_operator_installs_a_repository.py \
  tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py tests/test_282_us4_a_queued_action_runs_once.py \
  tests/test_287_us1_the_wake_reaps_a_collected_turn.py tests/test_282_us2_a_turns_tools_are_closed.py \
  tests/test_286_us4_the_wake_records_each_repository.py
```

Every citation in the plan resolved by its symbol in the files it names (`TurnWake.claim_repo`,
`TurnWake.ordinary_hold`, `act_on`, `row_repo`, `due_rows`); none had to be worked around.

## Failing control (T001), unchanged `operator/turns.py`

The new module alone, run before any edit to `operator/turns.py` or the README: an ordinary turn running
for an `ergane` `needs_judgment` event, then a `plate-solver` `needs_judgment` event with the `judgment` lane on.

```
FAILED test_an_ordinary_turn_running_holds_only_its_own_repository[ergane-plate-solver]
>       assert started(rig, other) == ["ordinary"] and not held(rig, other)
E       AssertionError: assert ([] == ['ordinary']
E         Right contains one more item: 'ordinary'
hold written for the plate-solver event on that base:
  [{'subject': '9ca38e6c…', 'reason': 'held: an ordinary turn is running'}]
16 failed, 8 passed in 4.76s
```

The 8 that passed there pin behavior that must not change: a turn noting `never started` counts for
no repository (4), deadline turns count toward no ordinary limit (2), a deadline wake reads no usage and holds
nothing (1), and no table, column or schema version is added (1).

## Passing run (T008), after the change

```
test_an_ordinary_turn_running_holds_only_its_own_repository[ergane-plate-solver] PASSED
test_an_ordinary_turn_running_holds_only_its_own_repository[plate-solver-ergane] PASSED
test_each_repository_counts_only_its_own_ordinary_turns[...] PASSED          (4 cases)
test_a_turn_that_never_started_counts_for_no_repository[...] PASSED          (4 cases)
test_deadline_turns_count_toward_no_ordinary_limit[ergane|plate-solver] PASSED
test_one_usage_ceiling_holds_every_repository_with_one_read[50%|unreadable] PASSED
test_a_queued_row_runs_under_its_grants_repository_and_counts_for_it PASSED
test_deadline_turns_wait_on_neither_the_usage_ceiling_nor_an_ordinary_limit PASSED
test_each_repository_runs_at_most_two_deadline_turns_at_a_time[...] PASSED   (3 cases)
test_the_limits_are_module_constants_that_the_labels_follow PASSED
test_no_table_column_or_version_is_added PASSED
test_claim_repo_matches_the_repository_each_started_turn_runs_in PASSED
test_claim_repo_without_events_or_queue_tables_is_ergane PASSED
test_the_readme_states_each_repositorys_limits_and_drops_the_shared_ones PASSED
============================= 319 passed in 40.31s =============================
```

The other 295 are the 282, 286 and 287 modules the command names; the replaced
`test_foreign_deadlines_bypass_shared_ordinary_holds_without_usage` keeps its two node ids and gains
`running-ergane` and `hourly-ergane`.

## Diff

```
 operator/README.md                                 | 12 +++--
 operator/turns.py                                  | 56 +++++++++++++++-------
 tests/test_286_us5_turns_run_in_their_repository.py | 32 +++++++++----
 tests/test_286_us6_ergane_operator_installs_a_repository.py | 6 ++-
 tests/test_289_us1_each_repository_has_its_own_ordinary_turn.py (new)
```

Estimated size from `git diff` (tracked changes 11,614 bytes, the new test module 12,528 bytes, this file
about 4 KB): roughly 28 KB, under the 65,536-byte preferred size. This is an estimate; the factory's own
measurement is the one that counts, and I did not run its CLI.
