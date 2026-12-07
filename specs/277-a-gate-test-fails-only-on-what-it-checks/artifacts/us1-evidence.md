# 277 US1 — evidence: test_251 flags stale timings and survives a stale index

Run in the worktree from base `be2bdf6`, with `uv run pytest` (Python 3.14.4,
pytest 9.1.1). The factory's output check was not run: no implementer is given
the factory's CLI (D-081).

## T001 — the new tests on the unchanged base (red)

Four new tests sit at the end of `tests/test_251_balanced_shards.py`. Run with
the rest of the module untouched and `-o addopts=`:

```text
$ uv run pytest -q -o addopts= tests/test_251_balanced_shards.py -k 'short_hosted_coverage or added_since or no_declared or staged_file'
E       NameError: name 'HostedCoverageWarning' is not defined
E       NameError: name '_copy_current_source' is not defined
E       NameError: name '_copy_current_source' is not defined
E       NameError: name '_commit_scratch' is not defined
FAILED tests/test_251_balanced_shards.py::test_a_short_hosted_coverage_is_flagged_not_failed
FAILED tests/test_251_balanced_shards.py::test_modules_added_since_the_refresh_flag_and_still_plan
FAILED tests/test_251_balanced_shards.py::test_no_declared_hosted_observation_still_fails
FAILED tests/test_251_balanced_shards.py::test_a_staged_file_deleted_from_the_tree_is_left_out_of_the_copy
4 failed, 10 deselected in 0.12s
```

Each failure is a missing name, so this run does not show the old defects. It
was repeated after two additions that fix nothing: the constant
`HOSTED_COVERAGE_FLOOR`, and the extra-spec test's copy and commit steps moved
into `_copy_current_source` and `_commit_scratch`, with no skip in the copy.

```text
$ uv run pytest -q -o addopts= tests/test_251_balanced_shards.py -k 'short_hosted_coverage or added_since or no_declared or staged_file'
>       with pytest.raises(AssertionError, match='no hosted timing observation is declared'):
E       AssertionError: Regex pattern did not match.
E         Expected regex: 'no hosted timing observation is declared'
E         Actual message: "assert (0 / 530) >= 0.95\n +  where 0 = len((set() & {'tests/test_023_us2_dispatch_pin.py', ...

>       with pytest.warns(HostedCoverageWarning, match='501 of 528 collected test modules'):
E       NameError: name 'HostedCoverageWarning' is not defined

E           FileNotFoundError: [Errno 2] No such file or directory: '/tmp/pytest-ergane-_72lct9v/test_a_staged_file_deleted_fro0/repository/gone.txt'
/usr/lib/python3.14/shutil.py:313: FileNotFoundError
FAILED tests/test_251_balanced_shards.py::test_a_short_hosted_coverage_is_flagged_not_failed
FAILED tests/test_251_balanced_shards.py::test_modules_added_since_the_refresh_flag_and_still_plan
FAILED tests/test_251_balanced_shards.py::test_no_declared_hosted_observation_still_fails
FAILED tests/test_251_balanced_shards.py::test_a_staged_file_deleted_from_the_tree_is_left_out_of_the_copy
4 failed, 10 deselected in 17.93s
```

Three of the old behaviors are there: the floor fails a tree that declares no
hosted observation, with a message that does not say why, and the copy raises
`FileNotFoundError` for a staged file deleted from the tree.

The added-modules test still stops at the missing flag before it reaches the
floor. To show the floor, the same command was run in a throwaway scratch copy
of the worktree, outside it, holding the 25 added modules. One stub line,
`HostedCoverageWarning = UserWarning`, let the test reach `_committed_plans`:

```text
>           plans = _committed_plans(scratch, tmp_path / 'plans')
>       assert len(covered & modules) / len(modules) >= .95
E       AssertionError: assert (527 / 555) >= 0.95
tests/test_251_balanced_shards.py:123: AssertionError
FAILED tests/test_251_balanced_shards.py::test_modules_added_since_the_refresh_flag_and_still_plan
1 failed, 13 deselected in 11.20s
```

The old gate refused a tree whose only fault is 25 modules newer than the
refresh.

## T002 to T004 — the change

- `HOSTED_COVERAGE_FLOOR`, `HostedCoverageWarning` and `_flag_hosted_coverage`
  sit after `_flag_hosted_budget`, in the plan's text.
- `_committed_plans` holds `assert hosted, 'no hosted timing observation is
  declared'` and the flag call where its floor assertion was. Nothing else in
  the function changed.
- `_copy_current_source(repo, scratch)` holds the extra-spec test's copy and
  commit steps. It skips a name that `os.path.lexists` does not find. The
  extra-spec test calls it; its assertions, its `-k 'not extra_spec'`
  subprocess and its prints are unchanged.

The new scratch tests are not excluded by that `-k`, so each runs again inside
the extra-spec test's two scratch copies. Each copies its own repository and
calls `_committed_plans` on the copy. Neither starts pytest there, and the
subprocess still exits 0.

## T005 — the development command (green)

```text
$ uv run pytest -q tests/test_251_balanced_shards.py tests/test_237_timing_history.py tests/test_220_partition_inventory.py tests/test_253_local_gate_width.py
tests/test_251_balanced_shards.py::test_committed_policy_balances_hosted_inventory_and_splits_local_219_237_only PASSED [  5%]
tests/test_251_balanced_shards.py::test_extra_spec_keeps_hosted_balance_and_live_repository_check PASSED [  5%]
tests/test_251_balanced_shards.py::test_an_over_budget_hosted_plan_is_flagged_not_failed PASSED [  6%]
tests/test_251_balanced_shards.py::test_a_short_hosted_coverage_is_flagged_not_failed PASSED [  7%]
tests/test_251_balanced_shards.py::test_modules_added_since_the_refresh_flag_and_still_plan PASSED [  7%]
tests/test_251_balanced_shards.py::test_no_declared_hosted_observation_still_fails PASSED [  8%]
tests/test_251_balanced_shards.py::test_a_staged_file_deleted_from_the_tree_is_left_out_of_the_copy PASSED [  8%]

=============================== warnings summary ===============================
tests/test_251_balanced_shards.py::test_modules_added_since_the_refresh_flag_and_still_plan
  /home/tharpeboxadmin/code/ergane/.factory/worktrees/277-a-gate-test-fails-only-on-what-it-checks/us1/tests/test_251_balanced_shards.py:159: HostedBudgetWarning: committed policy: planned hosted max worker 931.603s exceeds the 780s budget; refresh scripts/ci_evidence/hosted-timings.json (251 FR-003)
    _flag_hosted_budget(max(plans['hosted']['report']['worker_seconds']), 'committed policy')

============================= slowest 20 durations =========================
66.61s call     tests/test_251_balanced_shards.py::test_extra_spec_keeps_hosted_balance_and_live_repository_check
12.08s call     tests/test_251_balanced_shards.py::test_modules_added_since_the_refresh_flag_and_still_plan
8.30s call     tests/test_251_balanced_shards.py::test_no_declared_hosted_observation_still_fails
3.91s call     tests/test_251_balanced_shards.py::test_committed_policy_balances_hosted_inventory_and_splits_local_219_237_only
================== 157 passed, 1 warning in 120.17s (0:02:00) ==================
```

That summary holds no `HostedCoverageWarning` line:

- This tree is not stale. Its committed timings cover 527 of 530 modules, so
  the two tests that plan this repository do not flag.
- The added-modules test does flag, and asserts the flag. `pytest.warns` records
  the warning, and the summary does not repeat a recorded one.

So the flag was read once more outside `pytest.warns`. A throwaway scratch copy
of the worktree holds `tests/test_277_added_since_refresh_0.py` to `_24.py`,
added and committed. Its committed-plan test was run alone:

```text
$ python -m pytest -q -o addopts= tests/test_251_balanced_shards.py -k committed_policy_balances
  /tmp/us1-stale-4h0Q/repository/tests/test_251_balanced_shards.py:144: HostedCoverageWarning: committed policy: committed hosted timings cover 527 of 555 collected test modules (0.9495), under the 0.95 floor; refresh scripts/ci_evidence/hosted-timings.json (251 FR-003)
  /tmp/us1-stale-4h0Q/repository/tests/test_251_balanced_shards.py:159: HostedBudgetWarning: committed policy: planned hosted max worker 931.603s exceeds the 780s budget; refresh scripts/ci_evidence/hosted-timings.json (251 FR-003)
1 passed, 13 deselected, 2 warnings in 12.72s
```

On a stale tree the committed-plan check warns with both counts, the ratio, the
floor and the refresh pointer, and passes.

## Scope

`git status` after the run lists two paths: `tests/test_251_balanced_shards.py`
and this file. The added modules exist only in the scratch copies under `tmp`.

## The merge queue's first rejection (attempt 2)

The queue refused this branch with `CHECKS_FAILED`: one hosted worker of the
`test` job failed (`required dependency worker was failure`). The notice
carries only the aggregate step's log tail, which does not name the failing
test, and this repository is private, so the worker's log was not readable
here. The cause is not identified.

What could be checked was, on the committed module bytes (sha256 `f7d2834d`):

- The factory's gate record for attempt 1, `.cache/parallel-3e1d34c9fad1411bbe2c868020f8f9f6/aggregate.json`,
  is `PASS` with no failed outcome among its 9,888 recorded test outcomes, and it records that same hash for
  `tests/test_251_balanced_shards.py`. Its worker 5 ran this module's 14 tests,
  and all 14 passed; the extra-spec test took 106.1 s.
- A fresh `git clone` of this branch, as a hosted checkout would be, with an
  empty `HOME` and the worktree's interpreter, with default `addopts`:

```text
$ python -m pytest -q -rA tests/test_251_balanced_shards.py
14 passed, 1 warning in 95.43s (0:01:35)
```

The 14 lines above it are one `PASSED` line per test of this module. The one
warning is the `HostedBudgetWarning` the committed-plan check raises at line
159, which the earlier run also shows.

No test outside this module reads it, so nothing here says which hosted test
failed or why. The code is unchanged in this attempt. If the queue refuses
again, the worker's pytest output is what names the failing test.