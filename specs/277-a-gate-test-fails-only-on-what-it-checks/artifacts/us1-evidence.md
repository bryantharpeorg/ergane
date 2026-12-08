# 277 US1 evidence — test_251 flags short hosted coverage instead of failing it

All runs were made in this story's worktree at base `c4e80d8` with
`uv run pytest`. No `ergane` command was run (D-081).

## T001 — the new tests on the unchanged base

`uv run pytest -q -o addopts= tests/test_251_balanced_shards.py -k 'coverage_is_flagged or added_since or no_declared or staged_file_deleted'`

```
E               NameError: name 'HostedCoverageWarning' is not defined
tests/test_251_balanced_shards.py:256: NameError
E       NameError: name '_copy_current_source' is not defined
tests/test_251_balanced_shards.py:269: NameError
E       NameError: name '_copy_current_source' is not defined
tests/test_251_balanced_shards.py:299: NameError
E       NameError: name '_copy_current_source' is not defined
tests/test_251_balanced_shards.py:325: NameError
FAILED tests/test_251_balanced_shards.py::test_a_short_hosted_coverage_is_flagged_not_failed
FAILED tests/test_251_balanced_shards.py::test_modules_added_since_the_refresh_flag_and_still_plan
FAILED tests/test_251_balanced_shards.py::test_no_declared_hosted_observation_still_fails
FAILED tests/test_251_balanced_shards.py::test_a_staged_file_deleted_from_the_tree_is_left_out_of_the_copy
4 failed, 10 deselected in 0.12s
```

## The old floor, observed red on correct work

After T002 and T004, with `_committed_plans` still holding its old line
`assert len(covered & modules) / len(modules) >= .95`, the same command gave
`2 failed, 2 passed`. The scratch tree of the added-modules test is a correct
tree: 17 trivial modules were added and committed, nothing else changed.

```
>           plans = _committed_plans(scratch, tmp_path / 'plans')
>       assert len(covered & modules) / len(modules) >= .95
E       AssertionError: assert (527 / 555) >= 0.95
tests/test_251_balanced_shards.py:146: AssertionError
E               Failed: DID NOT WARN. No warnings of type (<class 'tests.test_251_balanced_shards.HostedCoverageWarning'>,) were emitted.
>       with pytest.raises(AssertionError, match='no hosted timing observation is declared'):
E         Actual message: "assert (0 / 538) >= 0.95\n"
tests/test_251_balanced_shards.py:342: AssertionError
```

The two that passed were the flag's own wording test and the staged-file
copy test, whose helper was already in place.

## T005 — the development command, passing

`uv run pytest -q tests/test_251_balanced_shards.py tests/test_237_timing_history.py tests/test_220_partition_inventory.py tests/test_253_local_gate_width.py`

```
================== 157 passed, 5 warnings in 75.50s (0:01:15) ==================
```

The same command with `-rP` added, so the warning the added-modules test
catches with `pytest.warns` and prints reaches the output (exit status 0, no
`FAILED` or `ERROR` line):

```
================== 157 passed, 5 warnings in 75.01s (0:01:15) ==================
HostedCoverageWarning: committed policy: committed hosted timings cover 527 of 555 collected test modules (0.9495), under the 0.95 floor; refresh scripts/ci_evidence/hosted-timings.json (251 FR-003)
```

`527 of 555`: the 17 added modules plus `test_251_balanced_shards.py` itself
count as collected, and the warning names the refresh pointer.

`tests/test_251_balanced_shards.py` alone, where the unchanged tree's two
other tests still raise the budget flag that was already there:

```
tests/test_251_balanced_shards.py:162: HostedBudgetWarning: committed policy: planned hosted max worker 822.709s exceeds the 780s budget; refresh scripts/ci_evidence/hosted-timings.json (251 FR-003)
tests/test_251_balanced_shards.py:162: HostedBudgetWarning: committed policy: planned hosted max worker 950.209s exceeds the 780s budget; refresh scripts/ci_evidence/hosted-timings.json (251 FR-003)
======================= 14 passed, 5 warnings in 47.52s ========================
```

## What the tests prove

| Scenario | Test | Result |
| --- | --- | --- |
| US1-S1, S2 | `test_modules_added_since_the_refresh_flag_and_still_plan` | passes |
| US1-S3 | `test_a_short_hosted_coverage_is_flagged_not_failed` (95 of 100 and 528 of 528 raise nothing under `simplefilter('error')`) | passes |
| US1-S4 | `test_no_declared_hosted_observation_still_fails` | passes |
| US1-S5 | the four tests that were in the module before this story | pass, their assertions unchanged |
| US1-S6 | `test_a_staged_file_deleted_from_the_tree_is_left_out_of_the_copy` | passes |

The extra-spec test now calls `_copy_current_source`. What it asserts and
prints is unchanged. Its `-k` inside each scratch copy is
`not extra_spec and not added_since and not no_declared`, so the two new
scratch-copy tests are left out there too and that subprocess still exits 0.

## Scope

`git status --short` after T005:

```
 M tests/test_251_balanced_shards.py
```

`git diff c4e80d8 --stat`: `tests/test_251_balanced_shards.py` only, plus this
evidence file. No new test module is in the worktree; the
`tests/test_277_added_since_refresh_<n>.py` files exist only in the `tmp_path`
scratch copy. `scripts/ci_evidence/`, `groups.json`, `hosted-timings.json`,
the CI workflows and every other test module are untouched.
