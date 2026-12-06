# 277 US2 — evidence: test_234 interrupts its run only from the control

Run in the worktree from base `b6db011`, with `uv run pytest`. The factory's
own output check was not run: no implementer is given the factory's CLI (D-081).

## T006 — the new test on the unchanged base (red)

`uv run pytest -q tests/test_234_partition_result_capacity.py -k test_a_backstop`,
with only T006's test added and no other change:

```text
    def test_a_backstop_that_ends_the_run_before_the_control_says_so(tmp_path: Path):
>       interrupted, process = _run_non_success(
            tmp_path,
            suite=_interrupted_suite(count=3, slow_prefix_seconds=3),
            interrupted=True,
            backstop_seconds=1,
        )
E       TypeError: _run_non_success() got an unexpected keyword argument 'backstop_seconds'

tests/test_234_partition_result_capacity.py:550: TypeError
FAILED tests/test_234_partition_result_capacity.py::test_a_backstop_that_ends_the_run_before_the_control_says_so
======================= 1 failed, 6 deselected in 0.24s ========================
```

This red shows the missing seam, not the old defect: the base hard-codes its
120 second deadline and cannot be given a shorter one.

## T009 — US2's development command (green)

`uv run pytest -q tests/test_234_partition_result_capacity.py tests/test_220_partition_execution.py`:

```text
platform linux -- Python 3.14.4, pytest-9.1.1, pluggy-1.6.0 -- /home/tharpeboxadmin/code/ergane/.factory/worktrees/277-a-gate-test-fails-only-on-what-it-checks/us2/.venv/bin/python
rootdir: /home/tharpeboxadmin/code/ergane/.factory/worktrees/277-a-gate-test-fails-only-on-what-it-checks/us2
collecting ... collected 37 items
194.27s call    tests/test_234_partition_result_capacity.py::test_large_failed_and_interrupted_results_stay_fail_closed
12.32s call     tests/test_234_partition_result_capacity.py::test_interruption_waits_for_control_after_slow_prefix
1.78s call      tests/test_234_partition_result_capacity.py::test_a_backstop_that_ends_the_run_before_the_control_says_so
======================== 37 passed in 377.06s (0:06:17) ========================
```

In the 1.78 second call the one second backstop ended the run, the process
returned 124, and `_require_control_entered` raised `AssertionError` matching
`never entered before the 1 second backstop`.

The 194 second call is the large-results test, on the 600 second backstop. Its
every assertion passed, the new entry check among them.
