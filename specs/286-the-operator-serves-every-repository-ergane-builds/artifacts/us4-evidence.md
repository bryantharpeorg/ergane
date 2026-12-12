# US4 evidence

Assignment base: `ba600704d7e3e07eb62b9aae09180934b26b4887`.
Source anchors were resolved by symbol; the brief's lines moved after US2/US3.
Only the six US4 paths change. All fixture state is temporary and live reads
are stubbed. The wake schema-1 DDL was copied before editing wake.py.

The prescribed development command ran on the unchanged implementation with
the new migration control. Full output: `.factory-tmp/us4-base.log`.

```text
FAILED tests/test_286_us4_the_wake_records_each_repository.py::test_schema_one_migrates_in_place_without_changing_events_columns_or_wakes
>       assert rows(db, "SELECT version FROM schema_version") == [(2,)]
E       AssertionError: assert [(1,)] == [(2,)]
E         
E         At index 0 diff: (1,) != (2,)
E         
E         Full diff:
E           [
E               (
E         -         2,...
E         
E         ...Full output truncated (5 lines hidden), use '-vv' to show
======================== 1 failed, 646 passed in 42.57s ========================
```

The implementation covers the schema-1 rebuild and rollback on a refused
rename, schema-3 refusal, normalized origin matching with home precedence,
ambiguous and unreadable origins, unchanged deadline labels, scoped due rules
and scoped Wake counts/listing/overflow. Queue fixtures for other repositories
are inserted with SQL under decision 9. Legacy rows and a Wake fixture with no
target column remain covered. `classify`, `event()` and `WOULD` are unchanged.

Focused check after implementation:

```text
============================== 53 passed in 6.59s ==============================
```

The prescribed development command ran with every preserved module unedited
except the three version pins and explanatory comment in 280 US1. Full output:
`.factory-tmp/us4-development.log`.

```sh
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us4_the_wake_records_each_repository.py tests/test_280_us1_a_wake_records_the_floor.py tests/test_280_us2_a_change_becomes_an_event.py tests/test_280_us3_the_brief_shows_the_wake.py tests/test_281_us1_asks_grants_and_work_are_rows.py tests/test_281_us2_a_queued_action_is_claimed_once.py tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py tests/test_282_us4_a_queued_action_runs_once.py tests/test_285_us4_the_brief_fits_the_hook_and_warns.py tests/test_286_us3_each_repository_sees_its_own_rows.py tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py tests/test_285_us3_every_open_row_has_one_line.py tests/test_285_us5_stale_and_done_items_come_first.py tests/test_285_us6_unreconciled_sessions_are_listed.py tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py tests/test_281_us3_the_brief_reads_rows.py tests/test_287_us1_the_wake_reaps_a_collected_turn.py tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py > .factory-tmp/us4-development.log 2>&1
```

All 53 new parameter cells passed. One cell per new test is excerpted below:

```text
tests/test_286_us4_the_wake_records_each_repository.py::test_schema_one_migrates_in_place_without_changing_events_columns_or_wakes PASSED [  0%]
tests/test_286_us4_the_wake_records_each_repository.py::test_schema_three_is_refused_without_changing_the_database[version-only] PASSED [  0%]
tests/test_286_us4_the_wake_records_each_repository.py::test_a_failed_schema_one_rebuild_rolls_back_every_step PASSED [  0%]
tests/test_286_us4_the_wake_records_each_repository.py::test_schema_two_accepts_slugs_but_refuses_empty_and_other_targets[fresh] PASSED [  0%]
tests/test_286_us4_the_wake_records_each_repository.py::test_the_next_wake_migrates_schema_one_before_appending_its_record PASSED [  1%]
tests/test_286_us4_the_wake_records_each_repository.py::test_epic_events_match_active_origins_and_keep_home_precedence PASSED [  1%]
tests/test_286_us4_the_wake_records_each_repository.py::test_deadline_events_keep_the_deadline_lane_label_for_every_target[ergane] PASSED [  1%]
tests/test_286_us4_the_wake_records_each_repository.py::test_ended_epics_use_the_previous_snapshot_origin_and_landing_moves_stay_home PASSED [  1%]
tests/test_286_us4_the_wake_records_each_repository.py::test_without_operator_repos_the_recorded_sources_keep_280_targets_counts_and_events PASSED [  1%]
tests/test_286_us4_the_wake_records_each_repository.py::test_both_due_rules_require_the_grant_repository_or_unknown[epic-ergane-home-scoped] PASSED [  2%]
tests/test_286_us4_the_wake_records_each_repository.py::test_the_home_landing_tip_event_never_makes_another_repository_queue_due[ergane] PASSED [  5%]
tests/test_286_us4_the_wake_records_each_repository.py::test_both_due_rules_ignore_wrong_repository_events_before_the_eligible_one[ergane] PASSED [  5%]
tests/test_286_us4_the_wake_records_each_repository.py::test_unknown_does_not_bypass_the_due_condition_or_event_time[different-epic-ergane] PASSED [  6%]
tests/test_286_us4_the_wake_records_each_repository.py::test_row_repo_reads_work_scope_and_defaults_missing_scope_to_home PASSED [  7%]
tests/test_286_us4_the_wake_records_each_repository.py::test_wake_section_filters_counts_newest_events_and_overflow_by_repository[ergane-milestone 3, deadline 6, needs_judgment 6-13] PASSED [  7%]
tests/test_286_us4_the_wake_records_each_repository.py::test_wake_section_without_a_target_column_remains_unfiltered[ergane] PASSED [  7%]
============================= 699 passed in 54.57s =============================
```

The frozen `WAKE_SCHEMA_1_DDL` was also compared with the base's evaluated
`SCHEMA` and matches byte for byte; `classify`, `event()` and `WOULD` match the
base. No real operator state was read or written.

`git diff ba600704d7e3e07eb62b9aae09180934b26b4887 --stat`:

```text
 operator/session-brief.py                          |  32 +-
 operator/turns.py                                  |  17 +-
 operator/wake.py                                   |  85 +++-
 .../artifacts/us4-evidence.md                      |  90 ++++
 tests/test_280_us1_a_wake_records_the_floor.py     |   7 +-
 ...est_286_us4_the_wake_records_each_repository.py | 523 +++++++++++++++++++++
 6 files changed, 720 insertions(+), 34 deletions(-)
```

Raw diff estimate: 47588 bytes (`git diff <base> | wc -c`), below the
preferred 65,536 bytes. This is an estimate; the factory's native output/hygiene
check supplies the measurement. No factory CLI or full declared gate was run.
The independent pipeline and the Operator's deployment/migration release check
remain outside this development run.
