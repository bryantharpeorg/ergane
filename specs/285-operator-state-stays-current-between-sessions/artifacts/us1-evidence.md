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
