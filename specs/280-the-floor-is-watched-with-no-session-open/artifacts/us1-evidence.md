# US1 evidence: a wake records the floor

All runs are against fake sources (plan trap 9). No test here calls `temporal`,
`gh` or `ergane`. The store is a SQLite file built with `factory.verify.store`'s
own DDL, in a sibling of the database's directory.

## The failing control, on the unchanged base (T001)

`tests/test_280_us1_a_wake_records_the_floor.py` was written first. Run at
`57d24d9`, with `operator/wake.py` absent:

```
uv run pytest -q tests/test_280_us1_a_wake_records_the_floor.py -x

self = <_frozen_importlib_external.SourceFileLoader object at 0x7e4dfeae5fd0>
path = '.../us1/operator/wake.py'

>   ???
E   FileNotFoundError: [Errno 2] No such file or directory: '.../us1/operator/wake.py'

<frozen_importlib._bootstrap_external>:950: FileNotFoundError
ERROR tests/test_280_us1_a_wake_records_the_floor.py::test_a_wake_records_the_floor
!!!!!!!!!!!!!!!!!!!!!!!!!! stopping after 1 failures !!!!!!!!!!!!!!!!!!!!!!!!!!!
=============================== 1 error in 0.19s ===============================
```

The first test loads the module with `importlib.util.spec_from_file_location` and
calls `wake` over `CliSources` with a recording runner, so the missing module is
the failure.

## The passing run (T007)

The plan's development command, with `tests/test_operator_bounds.py` unedited:

```
uv run pytest -q tests/test_280_us1_a_wake_records_the_floor.py tests/test_operator_bounds.py

tests/test_280_us1_a_wake_records_the_floor.py::test_a_wake_records_the_floor PASSED
tests/test_280_us1_a_wake_records_the_floor.py::test_an_unchanged_floor_keeps_the_digest_and_stores_no_snapshot PASSED
tests/test_280_us1_a_wake_records_the_floor.py::test_a_changed_floor_stores_its_snapshot PASSED
tests/test_280_us1_a_wake_records_the_floor.py::test_a_failed_source_is_unavailable_and_never_a_comparison_base PASSED
tests/test_280_us1_a_wake_records_the_floor.py::test_a_workflow_with_no_store_row_is_kept_and_a_row_with_no_workflow_is_not PASSED
tests/test_280_us1_a_wake_records_the_floor.py::test_the_first_wake_creates_the_database_and_the_schema_once PASSED
tests/test_280_us1_a_wake_records_the_floor.py::test_without_dry_run_the_command_refuses_before_writing_anything PASSED
tests/test_280_us1_a_wake_records_the_floor.py::test_the_database_defaults_under_the_ops_dir_and_db_overrides_it PASSED
tests/test_280_us1_a_wake_records_the_floor.py::test_every_command_is_a_read_and_nothing_else_is_written PASSED
tests/test_280_us1_a_wake_records_the_floor.py::test_the_read_allowlist_refuses_everything_but_the_reads PASSED
tests/test_280_us1_a_wake_records_the_floor.py::test_the_default_runner_reads_in_the_checkout_through_the_env_script PASSED
tests/test_280_us1_a_wake_records_the_floor.py::test_the_module_imports_alone_with_only_the_standard_library PASSED
tests/test_operator_bounds.py::test_the_bounds_parse_with_every_section PASSED
tests/test_operator_bounds.py::test_the_brief_injects_nothing_outside_the_operator_checkout PASSED
tests/test_operator_bounds.py::test_the_landed_copy_run_without_a_file_needs_the_checkout_named PASSED
tests/test_operator_bounds.py::test_the_landed_copy_honours_the_named_checkout PASSED
============================== 16 passed in 1.38s ==============================
```

## What holds each scenario

| Scenario | Test |
| --- | --- |
| US1-S1 | `test_a_wake_records_the_floor`: one `ok` row, `taken_at`, a 64-hex digest equal to the SHA-256 of the canonical text, and the snapshot's epics, nodes, escalation and landing tip |
| US1-S2 | `test_an_unchanged_floor_keeps_the_digest_and_stores_no_snapshot`, `test_a_changed_floor_stores_its_snapshot` |
| US1-S3 | `test_a_failed_source_is_unavailable_and_never_a_comparison_base`: a nonzero list, a timed-out `epic_status` query and a store that cannot be opened; the next good wake is compared with the last `ok` wake |
| US1-S4 | `test_a_workflow_with_no_store_row_is_kept_and_a_row_with_no_workflow_is_not` |
| US1-S5 | `test_the_first_wake_creates_the_database_and_the_schema_once`, which also refuses another schema version |
| US1-S6 | `test_without_dry_run_the_command_refuses_before_writing_anything`: `python3 -I operator/wake.py` exits 2 and creates nothing |
| US1-S7 | `test_every_command_is_a_read_and_nothing_else_is_written`, `test_the_read_allowlist_refuses_everything_but_the_reads` |
| US1-S8 | `test_the_module_imports_alone_with_only_the_standard_library` |
| FR-005 | `test_the_database_defaults_under_the_ops_dir_and_db_overrides_it` |

`events` is checked as a count before and after each wake under test, never as
an empty table.

## Control: the S7 check fails when it should

`is_a_read` is the test's own copy of the allowlist, so a passing run of it
alone shows little. Weakened in memory, in two ways, the control test failed
each time (run by hand, not a committed test):

```
as written: passes
weakened to verb-only: fails: [['/where/temporal', 'workflow', 'query', '-w', 'epic-1', '--signal', 's', ...
weakened gh api:        fails: [['gh', 'api', 'repos/{owner}/{repo}/branches/ergane-buildout', '-X', 'POST'], ...
```

An earlier draft of that allowlist accepted any command whose verb was
`workflow query`, whatever rode along, and `--signal` slipped through it. The
control was written after that. The allowlist now compares each temporal command
with its whole shape, where a workflow id and a run id are the only free values.

## Two things the plan does not record

- **A read-only open of a WAL store creates its side files.** The verification
  store is in WAL mode (`factory/verify/store.py`, `PRAGMA journal_mode = WAL`).
  Opened with `mode=ro`, it reads in every state tried. With no other
  connection open, SQLite created `verification.db-shm` and `verification.db-wal`
  beside the store. On the host the worker holds the store open, so those
  files are already there. The wake's own directory still held only
  `operator.db`.
- **`--type epic_status` is taken from the plan, not measured here.** The task
  forbids running `temporal`, so the flag was not tried against a server.
