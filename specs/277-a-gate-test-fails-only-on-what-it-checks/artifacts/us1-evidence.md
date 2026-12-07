# 277 US1 evidence: test_251 flags short hosted coverage instead of failing

Runs were made in this story's worktree, from base `b6db011`, on
`uv run pytest` with no hosted run, no refresh and no model call.

## Red: the new tests on the base's behaviour

Four tests were written first at the end of `tests/test_251_balanced_shards.py`.
With the base's names still absent they fail on the missing names:

```
FAILED tests/test_251_balanced_shards.py::test_a_short_hosted_coverage_is_flagged_not_failed
  NameError: name 'HostedCoverageWarning' is not defined
FAILED tests/test_251_balanced_shards.py::test_modules_added_since_the_refresh_flag_and_still_plan
  NameError: name '_copy_current_source' is not defined
FAILED tests/test_251_balanced_shards.py::test_no_declared_hosted_observation_still_fails
  NameError: name '_copy_current_source' is not defined
FAILED tests/test_251_balanced_shards.py::test_a_staged_file_deleted_from_the_tree_is_left_out_of_the_copy
  NameError: name '_commit_scratch' is not defined
4 failed, 1 passed, 9 deselected
```

With the names and the copy helper in place and `_committed_plans` still
holding its floor assertion, the added-modules test fails on that assertion.
This is the failure the story removes:

```
coverage before: 527 of 528; modules added: 27
>       assert len(covered & modules) / len(modules) >= .95
E       AssertionError: assert (527 / 555) >= 0.95
tests/test_251_balanced_shards.py:170: AssertionError
```

## Green: the development command

```
$ uv run pytest -q tests/test_251_balanced_shards.py tests/test_237_timing_history.py tests/test_220_partition_inventory.py tests/test_253_local_gate_width.py
...
tests/test_253_local_gate_width.py::test_production_local_plan_uses_hosted_weights_and_reviewed_splits[12] PASSED [100%]
=============================== warnings summary ===============================
tests/test_251_balanced_shards.py::test_modules_added_since_the_refresh_flag_and_still_plan
  tests/test_251_balanced_shards.py:186: HostedBudgetWarning: committed policy: planned hosted max worker 922.719s exceeds the 780s budget; refresh scripts/ci_evidence/hosted-timings.json (251 FR-003)
    _flag_hosted_budget(max(plans['hosted']['report']['worker_seconds']), 'committed policy')
================== 157 passed, 1 warning in 96.11s (0:01:36) ===================
```

`pytest.warns` captures the coverage warning, so this run prints it. The
`test_277_added_since_refresh_<n>.py` files exist only in the scratch copy:

```
$ uv run pytest -q -o addopts= -rP -s tests/test_251_balanced_shards.py -k 'added_since or extra_spec'
unchanged live check: 11 passed, 3 deselected in 5.88s
extra-spec live check: 11 passed, 3 deselected in 5.71s
scratch hosted-8: before=720.219s after=721.192s added_cases=2 allowance=624.432s
coverage before: 527 of 528; modules added: 27
HostedCoverageWarning: committed policy: committed hosted timings cover 527 of 555 collected test modules (0.9495), under the 0.95 floor; refresh scripts/ci_evidence/hosted-timings.json (251 FR-003)
2 passed, 12 deselected, 1 warning in 43.58s
```

The extra-spec test's scratch run still exits 0 with the new tests present,
and its growth allowance still asserts.

## Rerun at the merged base

The branch was then merged forward to `785cf49`, which adds one test module,
so the same commands were run again on that tree. The test module itself is
unchanged since the run above.

```
$ uv run pytest -q -o addopts= tests/test_251_balanced_shards.py tests/test_237_timing_history.py tests/test_220_partition_inventory.py tests/test_253_local_gate_width.py
tests/test_251_balanced_shards.py::test_modules_added_since_the_refresh_flag_and_still_plan
  tests/test_251_balanced_shards.py:186: HostedBudgetWarning: committed policy: planned hosted max worker 926.282s exceeds the 780s budget; refresh scripts/ci_evidence/hosted-timings.json (251 FR-003)
    _flag_hosted_budget(max(plans['hosted']['report']['worker_seconds']), 'committed policy')
157 passed, 1 warning in 76.08s (0:01:16)

$ uv run pytest -q -o addopts= -rP -s tests/test_251_balanced_shards.py -k 'added_since or extra_spec'
unchanged live check: 11 passed, 3 deselected in 4.88s
extra-spec live check: 11 passed, 3 deselected in 4.82s
scratch hosted-8: before=731.283s after=732.294s added_cases=2 allowance=624.432s
coverage before: 527 of 529; modules added: 26
HostedCoverageWarning: committed policy: committed hosted timings cover 527 of 555 collected test modules (0.9495), under the 0.95 floor; refresh scripts/ci_evidence/hosted-timings.json (251 FR-003)
2 passed, 12 deselected, 1 warning in 34.87s
```

At that base `git status --short` prints nothing, and `git diff
--name-status 785cf49 -- tests` lists no added or removed file.

## No new test module

```
$ git status --short
 M tests/test_251_balanced_shards.py
```

The only other change is this evidence file. The factory's output check is not
run here and its CLI was not used (D-081).
