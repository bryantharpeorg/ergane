# US1 evidence

## Failing control, before implementation

Command: `uv run pytest -q tests/test_281_us1_asks_grants_and_work_are_rows.py`

Output excerpt (exit 1):

```text
tests/test_281_us1_asks_grants_and_work_are_rows.py::test_an_ask_is_an_open_row FAILED [100%]

    def test_an_ask_is_an_open_row(tmp_path, monkeypatch):
        monkeypatch.setenv("ERGANE_OPS_DIR", str(tmp_path))
>       rows = load_rows()
               ^^^^^^^^^^^

tests/test_281_us1_asks_grants_and_work_are_rows.py:23:
tests/test_281_us1_asks_grants_and_work_are_rows.py:17: in load_rows
    spec.loader.exec_module(module)
<frozen importlib._bootstrap_external>:755: in exec_module
<frozen importlib._bootstrap_external>:892: in get_code
<frozen importlib._bootstrap_external>:950: FileNotFoundError
E   FileNotFoundError: [Errno 2] No such file or directory: '/home/tharpeboxadmin/code/ergane/.factory/worktrees/281-the-operator-keeps-its-state-in-rows/us1/operator/rows.py'

FAILED tests/test_281_us1_asks_grants_and_work_are_rows.py::test_an_ask_is_an_open_row
============================== 1 failed in 0.18s ===============================
```

The prerequisite symbols `SCHEMA`, `SCHEMA_VERSION`, `open_db`, `WAKE_DB`
and `wake_daemon` exist at this base. Citations were resolved by symbol.

The complete declared gates and native output measurement are left to the
factory, as the dispatched inner-loop contract requires. No factory CLI was run.

## Additional rollback control

Before joining schema setup to the command's transaction:
`uv run pytest -q tests/test_281_us1_asks_grants_and_work_are_rows.py -k first_refusal`

Output excerpt (exit 1):

```text
tests/test_281_us1_asks_grants_and_work_are_rows.py::test_first_refusal_leaves_the_wake_database_unchanged FAILED [100%]
>       assert snapshot(db) == before
E       assert ['BEGIN TRANS...ULL\n);', ...] == ['BEGIN TRANS...L,0,0);', ...]
----------------------------- Captured stderr call -----------------------------
rows: refused: unknown ask_id missing
FAILED tests/test_281_us1_asks_grants_and_work_are_rows.py::test_first_refusal_leaves_the_wake_database_unchanged
======================= 1 failed, 67 deselected in 0.16s =======================
```

`main` now keeps schema setup and the requested write in one `BEGIN IMMEDIATE`
transaction. A first refusal rolls back the new schema and version row too.
Standalone `open_rows(path)` still returns a committed, initialized connection.

## Development check

Command: `uv run pytest -q tests/test_281_us1_asks_grants_and_work_are_rows.py tests/test_operator_bounds.py`

Output excerpt (exit 0):

```text
collecting ... collected 72 items
tests/test_281_us1_asks_grants_and_work_are_rows.py::test_an_ask_is_an_open_row PASSED [  1%]
tests/test_281_us1_asks_grants_and_work_are_rows.py::test_grant_answers_ask_in_one_immediate_transaction PASSED [  2%]
tests/test_281_us1_asks_grants_and_work_are_rows.py::test_database_failure_rolls_back_the_whole_grant PASSED [  4%]
tests/test_281_us1_asks_grants_and_work_are_rows.py::test_first_refusal_leaves_the_wake_database_unchanged PASSED [ 33%]
tests/test_281_us1_asks_grants_and_work_are_rows.py::test_packet_maps_every_row_and_second_import_changes_nothing PASSED [ 34%]
tests/test_281_us1_asks_grants_and_work_are_rows.py::test_isolated_file_and_source_write_equivalent_rows PASSED [ 93%]
tests/test_281_us1_asks_grants_and_work_are_rows.py::test_two_processes_append_100_whole_lines PASSED [ 94%]
tests/test_operator_bounds.py::test_the_bounds_parse_with_every_section PASSED [ 95%]
tests/test_operator_bounds.py::test_the_brief_injects_nothing_outside_the_operator_checkout PASSED [ 97%]
tests/test_operator_bounds.py::test_the_landed_copy_run_without_a_file_needs_the_checkout_named PASSED [ 98%]
tests/test_operator_bounds.py::test_the_landed_copy_honours_the_named_checkout PASSED [100%]
============================== 72 passed in 1.76s ==============================
```

The tests cover all US1 scenarios, compare wake schema and data before/after,
and keep every database, packet and log under `tmp_path`. File/source invocation
compares row contents while validating each real-time UTC timestamp separately.
Concurrent writers retain the earlier log bytes and append 100 complete lines.
The bounds and spec 280 test modules remain unedited.

## Spec 280 compatibility

Command: `uv run pytest -q tests/test_280_us1_a_wake_records_the_floor.py tests/test_280_us2_a_change_becomes_an_event.py tests/test_280_us3_the_brief_shows_the_wake.py`

The first run found checkout metadata drift, with this output (exit 1):

```text
____________ test_the_launcher_is_an_executable_posix_shell_script _____________
    def test_the_launcher_is_an_executable_posix_shell_script():
>       assert stat.S_IMODE(LAUNCHER.stat().st_mode) == 0o755
E       AssertionError: assert 509 == 493
========================= 1 failed, 61 passed in 5.25s =========================
```

`git ls-tree HEAD operator/wake-current.sh` and `stat` showed:

```text
100755 blob b108b71a5c4fcd1447cf2125f2ff0aa43b256b97	operator/wake-current.sh
775 operator/wake-current.sh
```

Restored the tracked permission with `chmod 0755 operator/wake-current.sh`;
`git diff --exit-code -- operator/wake-current.sh` exited 0. No source or test
changed. Repeated the same compatibility command, with output (exit 0):

```text
collecting ... collected 62 items
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_launcher_is_an_executable_posix_shell_script PASSED [ 98%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_readme_drops_the_old_limit_and_documents_the_wake_and_its_install PASSED [100%]
============================== 62 passed in 5.21s ==============================
```

## Attempt 2: focused recheck after the factory gate failure

The factory's prior complete gate failed in the unchanged
`tests/test_220_partition_inventory.py::test_collection_timeout_stops_actual_descendant`.
Its saved `worker-0/record/artifacts/child-output.txt` contains:

```text
>           assert not state.exists() or state.read_text().split(") ", 1)[1][0] == "Z", "collector left a live child"
E           AssertionError: collector left a live child
E           assert (not True or 'R' == 'Z'
tests/test_220_partition_inventory.py:494: AssertionError
1 failed, 1098 passed, 17 warnings in 503.67s (0:08:23)
```

Focused rerun, with that test and its implementation unedited:
`uv run pytest -q tests/test_220_partition_inventory.py::test_collection_timeout_stops_actual_descendant`

Output excerpt (exit 0):

```text
collecting ... collected 1 item
tests/test_220_partition_inventory.py::test_collection_timeout_stops_actual_descendant PASSED [100%]
============================== 1 passed in 2.10s ===============================
```

Repeated the story's development command:
`uv run pytest -q tests/test_281_us1_asks_grants_and_work_are_rows.py tests/test_operator_bounds.py`

Output excerpt (exit 0):

```text
collecting ... collected 72 items
tests/test_281_us1_asks_grants_and_work_are_rows.py::test_isolated_file_and_source_write_equivalent_rows PASSED [ 93%]
tests/test_281_us1_asks_grants_and_work_are_rows.py::test_two_processes_append_100_whole_lines PASSED [ 94%]
tests/test_operator_bounds.py::test_the_bounds_parse_with_every_section PASSED [ 95%]
tests/test_operator_bounds.py::test_the_brief_injects_nothing_outside_the_operator_checkout PASSED [ 97%]
tests/test_operator_bounds.py::test_the_landed_copy_run_without_a_file_needs_the_checkout_named PASSED [ 98%]
tests/test_operator_bounds.py::test_the_landed_copy_honours_the_named_checkout PASSED [100%]
============================== 72 passed in 1.51s ==============================
```

No code or tests changed during this recheck. The focused result does not
replace the failed complete gate; the factory must rerun the unchanged gates.
