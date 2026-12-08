# US3 evidence

## Failing control, before implementation

Command: `uv run pytest -q tests/test_281_us3_the_brief_reads_rows.py`

```text
collected 1 item

tests/test_281_us3_the_brief_reads_rows.py::test_asks_keep_at_least_twelve_oldest_open_rows_with_an_exact_count FAILED [100%]

=================================== FAILURES ===================================
_____ test_asks_keep_at_least_twelve_oldest_open_rows_with_an_exact_count ______

rig = (<module 'brief_281_us3' from '/home/tharpeboxadmin/code/ergane/.factory/worktrees/281-the-operator-keeps-its-state-in...ator/session-brief.py'>, PosixPath('/tmp/pytest-ergane-gqr54rqa/test_asks_keep_at_least_twelve0/operator/operator.db'))

    def test_asks_keep_at_least_twelve_oldest_open_rows_with_an_exact_count(rig):
        brief, db = rig
        with sqlite3.connect(db) as conn:
            conn.executemany(
                "INSERT INTO asks (ask_id, question, asked_by, asked_at, state) VALUES (?, ?, 'Bryan', ?, ?)",
                [(f"ask-{i:02}", "a long question " * 12, stamp(24 - i), "open") for i in reversed(range(14))]
                + [(f"answered-{i}", "answered", stamp(48), state)
                   for i, state in enumerate(("granted", "declined"))],
            )
    
>       body = brief.asks_section(db, NOW)
               ^^^^^^^^^^^^^^^^^^
E       AttributeError: module 'brief_281_us3' has no attribute 'asks_section'

tests/test_281_us3_the_brief_reads_rows.py:50: AttributeError
```

```text
=========================== short test summary info ============================
FAILED tests/test_281_us3_the_brief_reads_rows.py::test_asks_keep_at_least_twelve_oldest_open_rows_with_an_exact_count
============================== 1 failed in 0.23s ===============================
```

The plan's citations were resolved by symbol; the base already supplies US1's
`ROWS_SCHEMA` and spec 280's `WAKE_DB`, `wake_daemon` and `MAX_CHARS = 12000`.
