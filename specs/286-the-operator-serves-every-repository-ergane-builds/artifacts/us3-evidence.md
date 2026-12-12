# US3 evidence

Assignment base: `7a29b06958cc67c88a02d01196f8bb521e75ca0c`.
Resolved source anchors by symbol; US2 has moved the brief's line numbers.
Only the four US3 paths are changed. All state used below is temporary.

Before implementation, the new control ran against the unchanged brief and
hook, with rows written through rows.py, a fixed clock and stubbed live reads:

```sh
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us3_each_repository_sees_its_own_rows.py
```

```text
tests/test_286_us3_each_repository_sees_its_own_rows.py::test_open_asks_are_scoped_before_the_brief_counts_them[in-process] FAILED [ 50%]
tests/test_286_us3_each_repository_sees_its_own_rows.py::test_open_asks_are_scoped_before_the_brief_counts_them[isolated-source] FAILED [100%]
>       assert body.splitlines()[0] == "1 open, oldest first."
E       AssertionError: assert '3 open, oldest first.' == '1 open, oldest first.'
============================== 2 failed in 0.22s ===============================
```
