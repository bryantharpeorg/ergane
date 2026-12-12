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

