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
