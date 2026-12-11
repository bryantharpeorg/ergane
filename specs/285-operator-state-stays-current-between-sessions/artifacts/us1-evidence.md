# US1 development evidence

## Unchanged implementation control

`operator/rows.py` was unchanged from assignment base `512a969a952a93231a6fdaafb68b84f5f2a39518`. The schema-1 DDL was captured before editing it. At this run the new module contained the migration test; the remaining scenario tests were added afterward. All databases and logs were test fixtures under the worktree.

Development command:

```bash
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_285_us1_rows_keep_their_time_session_and_review.py tests/test_281_us1_asks_grants_and_work_are_rows.py tests/test_281_us2_a_queued_action_is_claimed_once.py tests/test_282_us1_a_turn_acts_through_one_script.py tests/test_282_us2_a_turns_tools_are_closed.py tests/test_282_us4_a_queued_action_runs_once.py
```

Actual failing test output and run summary:

```text
=================================== FAILURES ===================================
_____ test_first_write_migrates_only_version_and_adds_new_tables_and_rows ______

tmp_path = PosixPath('/home/tharpeboxadmin/code/ergane/.factory/worktrees/285-operator-state-stays-current-between-sessions/us1/.factory-tmp/pytest/base/test_first_write_migrates_only0')

    def test_first_write_migrates_only_version_and_adds_new_tables_and_rows(tmp_path):
        rows = load_rows()
        db, log = legacy_db(tmp_path / "legacy.db"), tmp_path / "away-log.md"
        definitions = tables(db)
        earlier = {table: records(db, table) for table in definitions if table != "rows_schema_version"}
        invoke(rows, db, log, "ask", "--id", "new", "--question", "New question?")
>       assert records(db, "rows_schema_version") == [(2,)]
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

tests/test_285_us1_rows_keep_their_time_session_and_review.py:169: AssertionError
=========================== short test summary info ============================
FAILED tests/test_285_us1_rows_keep_their_time_session_and_review.py::test_first_write_migrates_only_version_and_adds_new_tables_and_rows
======================== 1 failed, 363 passed in 34.87s ========================
```

The complete declared gates and the native output-size/hygiene check belong to the factory and were not run here.

## Passing development run

The same development command above ran all six modules on the implementation. The output below is an excerpt with each new test function by name (the first parameter case for parameterized tests), followed by the actual final summary. Full local logs are excluded from the patch.

```text
tests/test_285_us1_rows_keep_their_time_session_and_review.py::test_first_write_migrates_only_version_and_adds_new_tables_and_rows PASSED [  0%]
tests/test_285_us1_rows_keep_their_time_session_and_review.py::test_refusal_rolls_back_schema_1_migration[command0] PASSED [  0%]
tests/test_285_us1_rows_keep_their_time_session_and_review.py::test_other_versions_refuse_without_changes[versions0] PASSED [  0%]
tests/test_285_us1_rows_keep_their_time_session_and_review.py::test_fresh_schema_and_missing_version_create_version_2 PASSED [  1%]
tests/test_285_us1_rows_keep_their_time_session_and_review.py::test_new_row_stores_its_time_and_session_with_whole_log_suffix[options0-ask-asked_at] PASSED [  1%]
tests/test_285_us1_rows_keep_their_time_session_and_review.py::test_invalid_or_future_at_writes_nothing[2026-12-07T12:00:01Z-1-ask] PASSED [  3%]
tests/test_285_us1_rows_keep_their_time_session_and_review.py::test_at_now_is_allowed_and_other_grant_transitions_use_write_time PASSED [  6%]
tests/test_285_us1_rows_keep_their_time_session_and_review.py::test_work_updates_touch_time_without_replacing_created_at_or_unnamed_metadata PASSED [  6%]
tests/test_285_us1_rows_keep_their_time_session_and_review.py::test_done_when_accepts_only_the_three_live_read_forms_as_canonical_json[condition0-grant] PASSED [  6%]
tests/test_285_us1_rows_keep_their_time_session_and_review.py::test_unknown_done_when_exits_2_without_writes[{"ready": true}-grant] PASSED [  7%]
tests/test_285_us1_rows_keep_their_time_session_and_review.py::test_keep_sets_review_on_legacy_rows_using_the_original_time[ask-shared] PASSED [ 17%]
tests/test_285_us1_rows_keep_their_time_session_and_review.py::test_keep_is_keyed_by_kind_and_work_updates_preserve_review PASSED [ 18%]
tests/test_285_us1_rows_keep_their_time_session_and_review.py::test_keep_refusals_write_nothing_including_no_migration[closed-2026-12-08T12:00:00Z-review-1-ask] PASSED [ 18%]
tests/test_285_us1_rows_keep_their_time_session_and_review.py::test_every_verb_accepts_session_and_preserves_the_log_suffix[ask] PASSED [ 22%]
tests/test_285_us1_rows_keep_their_time_session_and_review.py::test_every_verb_refuses_invalid_session_before_writing[-ask] PASSED [ 24%]
tests/test_285_us1_rows_keep_their_time_session_and_review.py::test_session_pattern_accepts_full_length_and_uppercase PASSED [ 37%]
tests/test_285_us1_rows_keep_their_time_session_and_review.py::test_file_and_isolated_source_migrate_schema_1_identically PASSED [ 37%]
tests/test_285_us1_rows_keep_their_time_session_and_review.py::test_keep_refuses_every_turn_path_flag_spelling_without_writes[False] PASSED [ 37%]
============================= 581 passed in 50.26s =============================
```

Only the two named legacy tests changed their version assertions; queue, claim, turn and unknown-condition tests were preserved. No live database or operator state was opened, no dependency was added, and no factory CLI or full declared gate was run.

## Diff stat

`git diff 512a969a952a93231a6fdaafb68b84f5f2a39518 --stat`, captured before appending this stat block:

```text
 operator/rows.py                                   | 140 +++++-
 .../artifacts/us1-evidence.md                      |  73 ++++
 .../test_281_us1_asks_grants_and_work_are_rows.py  |   8 +-
 ..._us1_rows_keep_their_time_session_and_review.py | 475 +++++++++++++++++++++
 4 files changed, 679 insertions(+), 17 deletions(-)
```
