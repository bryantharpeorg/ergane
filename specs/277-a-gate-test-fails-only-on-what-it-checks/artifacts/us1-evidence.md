# 277 US1 — evidence: test_251 fails only on what it checks

Run in the worktree from base `3d88604`, with `uv run pytest`. The factory's
own output check was not run: no implementer is given the factory's CLI (D-081).

## T001 — the new tests on the unchanged base (red)

`uv run pytest -q -o addopts= tests/test_251_balanced_shards.py -k "short_hosted_coverage or added_since or no_declared or staged_file"`,
with only the four new tests appended and no other change:

```text
>       _flag_hosted_coverage(501, 528, 'control')
E       NameError: name '_flag_hosted_coverage' is not defined
>       _copy_current_source(repo, scratch)
E       NameError: name '_copy_current_source' is not defined
>       os.symlink('kept.txt', repo / 'link')
E       NameError: name 'os' is not defined. Did you forget to import 'os'?
FAILED tests/test_251_balanced_shards.py::test_a_short_hosted_coverage_is_flagged_not_failed
FAILED tests/test_251_balanced_shards.py::test_modules_added_since_the_refresh_flag_and_still_plan
FAILED tests/test_251_balanced_shards.py::test_no_declared_hosted_observation_still_fails
FAILED tests/test_251_balanced_shards.py::test_a_staged_file_deleted_from_the_tree_is_left_out_of_the_copy
4 failed, 10 deselected in 0.12s
```

That red names the missing seams. The base's own code was also run on the two
scenarios (a throwaway script outside the worktree: the base module from
`git show HEAD:tests/test_251_balanced_shards.py`, a scratch copy with 21
trivial `tests/test_277_added_since_refresh_<n>.py` modules committed, and the
base test's inline copy steps on a tree whose staged `gone.txt` was deleted):

```text
US1-S6, base copy steps: FileNotFoundError [Errno 2] No such file or directory: '.../small/gone.txt'
  File "base_251.py", line 120, in _committed_plans
    assert len(covered & modules) / len(modules) >= .95
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
US1-S1, base _committed_plans: AssertionError:
```

The base fails a tree that covers 527 of 555 modules (0.9495) with a bare
assertion that names nothing.

## T002 to T005 — US1's development command (green)

`uv run pytest -q tests/test_251_balanced_shards.py tests/test_237_timing_history.py tests/test_220_partition_inventory.py tests/test_253_local_gate_width.py`:

```text
platform linux -- Python 3.14.4, pytest-9.1.1, pluggy-1.6.0
collected 157 items
tests/test_251_balanced_shards.py::test_declared_module_splits_plain_and_parametrized_cases_with_individual_weights PASSED
tests/test_251_balanced_shards.py::test_invalid_declarations_refuse_attributably[policy0-unknown split module] PASSED
tests/test_251_balanced_shards.py::test_invalid_declarations_refuse_attributably[policy1-duplicate split module] PASSED
tests/test_251_balanced_shards.py::test_invalid_declarations_refuse_attributably[policy2-split module.*coupled] PASSED
tests/test_251_balanced_shards.py::test_invalid_declarations_refuse_attributably[policy3-undeclared.*split] PASSED
tests/test_251_balanced_shards.py::test_invalid_declarations_refuse_attributably[policy4-more than one group] PASSED
tests/test_251_balanced_shards.py::test_local_profile_applies_declared_splits_and_keeps_other_modules_whole PASSED
tests/test_251_balanced_shards.py::test_committed_policy_balances_hosted_inventory_and_splits_local_219_237_only PASSED
tests/test_251_balanced_shards.py::test_extra_spec_keeps_hosted_balance_and_live_repository_check PASSED
tests/test_251_balanced_shards.py::test_an_over_budget_hosted_plan_is_flagged_not_failed PASSED
tests/test_251_balanced_shards.py::test_a_short_hosted_coverage_is_flagged_not_failed PASSED
tests/test_251_balanced_shards.py::test_modules_added_since_the_refresh_flag_and_still_plan PASSED
tests/test_251_balanced_shards.py::test_no_declared_hosted_observation_still_fails PASSED
tests/test_251_balanced_shards.py::test_a_staged_file_deleted_from_the_tree_is_left_out_of_the_copy PASSED
[143 more lines, each ending PASSED: the rest of tests/test_220_partition_inventory.py and tests/test_253_local_gate_width.py; 157 of 157 lines end PASSED]

=============================== warnings summary ===============================
tests/test_251_balanced_shards.py::test_committed_policy_balances_hosted_inventory_and_splits_local_219_237_only
  tests/test_251_balanced_shards.py:161: HostedBudgetWarning: committed policy: planned hosted max worker 785.388s exceeds the 780s budget; refresh scripts/ci_evidence/hosted-timings.json (251 FR-003)
    _flag_hosted_budget(max(plans['hosted']['report']['worker_seconds']), 'committed policy')

  tests/test_251_balanced_shards.py:161: HostedBudgetWarning: committed policy: planned hosted max worker 788.327s exceeds the 780s budget; refresh scripts/ci_evidence/hosted-timings.json (251 FR-003)
    _flag_hosted_budget(max(plans['hosted']['report']['worker_seconds']), 'committed policy')

tests/test_251_balanced_shards.py::test_extra_spec_keeps_hosted_balance_and_live_repository_check
  tests/test_251_balanced_shards.py:263: HostedBudgetWarning: extra spec: planned hosted max worker 788.327s exceeds the 780s budget; refresh scripts/ci_evidence/hosted-timings.json (251 FR-003)
    _flag_hosted_budget(after_max, 'extra spec')

tests/test_251_balanced_shards.py::test_modules_added_since_the_refresh_flag_and_still_plan
  tests/test_251_balanced_shards.py:161: HostedBudgetWarning: committed policy: planned hosted max worker 942.888s exceeds the 780s budget; refresh scripts/ci_evidence/hosted-timings.json (251 FR-003)
    _flag_hosted_budget(max(plans['hosted']['report']['worker_seconds']), 'committed policy')

================== 157 passed, 5 warnings in 98.79s (0:01:38) ==================
46.93s call     tests/test_251_balanced_shards.py::test_extra_spec_keeps_hosted_balance_and_live_repository_check
11.57s call     tests/test_251_balanced_shards.py::test_modules_added_since_the_refresh_flag_and_still_plan
 7.92s call     tests/test_251_balanced_shards.py::test_no_declared_hosted_observation_still_fails
 3.80s call     tests/test_251_balanced_shards.py::test_committed_policy_balances_hosted_inventory_and_splits_local_219_237_only
```

### The HostedCoverageWarning line

The added-modules test catches the warning with `pytest.warns` and prints it,
so it does not appear in the summary above. `uv run pytest -q -o addopts= -s
tests/test_251_balanced_shards.py -k added_since`, after the change:

```text
added 21 modules: committed policy: committed hosted timings cover 527 of 555 collected test modules (0.9495), under the 0.95 floor; refresh scripts/ci_evidence/hosted-timings.json (251 FR-003)
.
1 passed, 13 deselected, 1 warning in 11.97s
```

The same call under `_committed_plans` then passed its own exact-assignment and
validation checks for the hosted and local plans, and each of the 21 added
modules was planned as its own group at `unknown_group_seconds`. One fewer
added module (20, 527 of 554) leaves coverage at 0.9513, above the floor.

### US1-S4 and US1-S5

- `test_no_declared_hosted_observation_still_fails` passed: a scratch tree whose
  `groups.json` has no `timing_history_file` key raises `AssertionError`
  matching `no hosted timing observation is declared`.
- The seven tests the base already had pass with their assertions unchanged. In
  particular the 780 s budget is still flagged (`785.388s exceeds the 780s
  budget`), the extra-spec test's growth allowance still asserts, and its
  subprocess over this module inside each scratch copy still exits 0. That
  subprocess now also deselects the two new scratch-copy tests by name, so it
  makes no copy of a copy. What it prints did not change.

### No new test module (plan trap 2)

`git status --short` and `git diff --stat` after the run:

```text
 M tests/test_251_balanced_shards.py
 tests/test_251_balanced_shards.py | 130 ++++++++++++++++++++++++++++++++++++--
 1 file changed, 123 insertions(+ 7 deletions(-)
```

This was taken before this evidence file was written; it is the only other
change (`?? specs/277-a-gate-test-fails-only-on-what-it-checks/artifacts/us1-evidence.md`).

`ls tests | grep -c test_277` printed `0`. The
`tests/test_277_added_since_refresh_<n>.py` files exist only in the scratch
copy under `tmp_path`. `git diff 3d88604 -- scripts .github` is empty, and the
planner, the timing history, `groups.json`, `hosted-timings.json` and every
workflow are unchanged.

## Attempt 2 — re-verified on the merged base after the queue's CHECKS_FAILED

The merge queue removed the first landing with `CHECKS_FAILED` (`failed_checks`,
2026-12-07T09:25:26Z). It named no check, and this attempt could not read one:
no `gh` login is available in the worktree. The cause of that failure is
therefore **not identified**, and nothing below claims otherwise. Nothing in
this story's diff changed in this attempt: `tests/test_251_balanced_shards.py`
is as attempt 1 left it, and this section is the only edit.

What was checked on the current tree, which is attempt 1's work merged with
`e090819` (`28d5f22`):

- The story's development command passes (below). The planned hosted max worker
  and the added-module figures moved slightly from attempt 1's run, because
  the base moved: `785.388s` became `786.057s` and `942.888s` became
  `943.557s`. The coverage warning line is identical.
- The sibling stories' modules, `tests/test_234_partition_result_capacity.py`
  and `tests/test_release_path.py`, also passed on this tree (23 passed in
  563.43s). So no test in this tree reproduces the failed check for me. The
  plan anticipates that a story's merge-group run can fail on a race another
  story removes; whether that is what happened here is not known.
- A hosted-specific hazard in the new scratch tests was ruled out on this
  machine only: a scratch copy holds 2,327 paths, 34.9 MB. A hosted worker's
  `.cache/` is excluded by `/.cache/` in `.gitignore`, so it is not copied. The
  three scratch-copy tests add roughly 21 s of call time to their module
  (`49.20s + 12.23s + 8.36s + 4.01s`). That was not measured on a hosted
  runner.

`uv run pytest -q tests/test_251_balanced_shards.py tests/test_237_timing_history.py tests/test_220_partition_inventory.py tests/test_253_local_gate_width.py`:

```text
platform linux -- Python 3.14.4, pytest-9.1.1, pluggy-1.6.0
collected 157 items
tests/test_251_balanced_shards.py::test_declared_module_splits_plain_and_parametrized_cases_with_individual_weights PASSED
tests/test_251_balanced_shards.py::test_invalid_declarations_refuse_attributably[policy0-unknown split module] PASSED
tests/test_251_balanced_shards.py::test_invalid_declarations_refuse_attributably[policy1-duplicate split module] PASSED
tests/test_251_balanced_shards.py::test_invalid_declarations_refuse_attributably[policy2-split module.*coupled] PASSED
tests/test_251_balanced_shards.py::test_invalid_declarations_refuse_attributably[policy3-undeclared.*split] PASSED
tests/test_251_balanced_shards.py::test_invalid_declarations_refuse_attributably[policy4-more than one group] PASSED
tests/test_251_balanced_shards.py::test_local_profile_applies_declared_splits_and_keeps_other_modules_whole PASSED
tests/test_251_balanced_shards.py::test_committed_policy_balances_hosted_inventory_and_splits_local_219_237_only PASSED
tests/test_251_balanced_shards.py::test_extra_spec_keeps_hosted_balance_and_live_repository_check PASSED
tests/test_251_balanced_shards.py::test_an_over_budget_hosted_plan_is_flagged_not_failed PASSED
tests/test_251_balanced_shards.py::test_a_short_hosted_coverage_is_flagged_not_failed PASSED
tests/test_251_balanced_shards.py::test_modules_added_since_the_refresh_flag_and_still_plan PASSED
tests/test_251_balanced_shards.py::test_no_declared_hosted_observation_still_fails PASSED
tests/test_251_balanced_shards.py::test_a_staged_file_deleted_from_the_tree_is_left_out_of_the_copy PASSED
[143 more lines, each ending PASSED: the rest of tests/test_237_timing_history.py, tests/test_220_partition_inventory.py and tests/test_253_local_gate_width.py; 157 of 157 lines end PASSED]

=============================== warnings summary ===============================
tests/test_251_balanced_shards.py::test_committed_policy_balances_hosted_inventory_and_splits_local_219_237_only
tests/test_251_balanced_shards.py::test_extra_spec_keeps_hosted_balance_and_live_repository_check
  tests/test_251_balanced_shards.py:161: HostedBudgetWarning: committed policy: planned hosted max worker 786.057s exceeds the 780s budget; refresh scripts/ci_evidence/hosted-timings.json (251 FR-003)
    _flag_hosted_budget(max(plans['hosted']['report']['worker_seconds']), 'committed policy')

tests/test_251_balanced_shards.py::test_extra_spec_keeps_hosted_balance_and_live_repository_check
  tests/test_251_balanced_shards.py:161: HostedBudgetWarning: committed policy: planned hosted max worker 788.997s exceeds the 780s budget; refresh scripts/ci_evidence/hosted-timings.json (251 FR-003)
    _flag_hosted_budget(max(plans['hosted']['report']['worker_seconds']), 'committed policy')

tests/test_251_balanced_shards.py::test_extra_spec_keeps_hosted_balance_and_live_repository_check
  tests/test_251_balanced_shards.py:263: HostedBudgetWarning: extra spec: planned hosted max worker 788.997s exceeds the 780s budget; refresh scripts/ci_evidence/hosted-timings.json (251 FR-003)
    _flag_hosted_budget(after_max, 'extra spec')

tests/test_251_balanced_shards.py::test_modules_added_since_the_refresh_flag_and_still_plan
  tests/test_251_balanced_shards.py:161: HostedBudgetWarning: committed policy: planned hosted max worker 943.557s exceeds the 780s budget; refresh scripts/ci_evidence/hosted-timings.json (251 FR-003)
    _flag_hosted_budget(max(plans['hosted']['report']['worker_seconds']), 'committed policy')

================== 157 passed, 5 warnings in 102.98s (0:01:42) ==================
49.20s call     tests/test_251_balanced_shards.py::test_extra_spec_keeps_hosted_balance_and_live_repository_check
12.23s call     tests/test_251_balanced_shards.py::test_modules_added_since_the_refresh_flag_and_still_plan
 8.36s call     tests/test_251_balanced_shards.py::test_no_declared_hosted_observation_still_fails
 4.01s call     tests/test_251_balanced_shards.py::test_committed_policy_balances_hosted_inventory_and_splits_local_219_237_only
```

### The HostedCoverageWarning line, on this base

`uv run pytest -q -o addopts= -s tests/test_251_balanced_shards.py -k added_since`:

```text
added 21 modules: committed policy: committed hosted timings cover 527 of 555 collected test modules (0.9495), under the 0.95 floor; refresh scripts/ci_evidence/hosted-timings.json (251 FR-003)
```

### No new test module; protected paths unchanged (FR-005, FR-006)

`git status --short` before this section was appended printed nothing: the
worktree was clean at `28d5f22`. `ls tests | grep -c test_277` printed `0`.
`git diff --stat e090819a9e01a31b2e4458f8b0526da9ba38bdaf -- scripts .github
docs/ci tests/test_220_partition_execution.py tests/test_237_timing_history.py
tests/test_220_partition_inventory.py tests/test_253_local_gate_width.py`
is empty. The factory's own output check was again not run (D-081).
