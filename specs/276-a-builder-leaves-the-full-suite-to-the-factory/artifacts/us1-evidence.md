# 276 US1 evidence: the builder stops after its development checks

All runs below were made in this story's worktree on branch
`factory/276-a-builder-leaves-the-full-suite-to-the-factory/us1`, from base
`8d7885a1a01ee2db7750f51fa044e7964e35df65`.

## 1. Red run on the unchanged base (T001)

`factory/workgraph/prompt.py`, `tests/test_prompt.py` and
`tests/test_198_us1_testing_brief.py` were unedited (`git diff --quiet` on the
three returned 0), and the new test module was the only change in the
worktree. The outer loop and the gate boundary were recorded in that module
from the `prompt.py` of the base revision, before any edit.

```console
$ uv run pytest -q tests/test_276_us1_the_builder_stops_after_its_development_checks.py --tb=no -rf
collecting ... collected 10 items

tests/test_276_us1_the_builder_stops_after_its_development_checks.py::test_inner_loop_advises_development_checks_and_leaves_gates_to_the_factory[plain] FAILED [ 10%]
tests/test_276_us1_the_builder_stops_after_its_development_checks.py::test_inner_loop_advises_development_checks_and_leaves_gates_to_the_factory[output-check] FAILED [ 20%]
tests/test_276_us1_the_builder_stops_after_its_development_checks.py::test_inner_loop_advises_development_checks_and_leaves_gates_to_the_factory[output-ceiling] FAILED [ 30%]
tests/test_276_us1_the_builder_stops_after_its_development_checks.py::test_inner_loop_advises_development_checks_and_leaves_gates_to_the_factory[gates-task] FAILED [ 40%]
tests/test_276_us1_the_builder_stops_after_its_development_checks.py::test_a_task_asking_for_the_declared_gates_is_satisfied_by_the_factory_run FAILED [ 50%]
tests/test_276_us1_the_builder_stops_after_its_development_checks.py::test_exact_output_preflight_runs_after_the_development_command FAILED [ 60%]
tests/test_276_us1_the_builder_stops_after_its_development_checks.py::test_outer_loop_and_gate_boundary_keep_their_bytes[plain] PASSED [ 70%]
tests/test_276_us1_the_builder_stops_after_its_development_checks.py::test_outer_loop_and_gate_boundary_keep_their_bytes[output-check] PASSED [ 80%]
tests/test_276_us1_the_builder_stops_after_its_development_checks.py::test_outer_loop_and_gate_boundary_keep_their_bytes[output-ceiling] PASSED [ 90%]
tests/test_276_us1_the_builder_stops_after_its_development_checks.py::test_outer_loop_and_gate_boundary_keep_their_bytes[gates-task] PASSED [100%]
[... the session's "live tiers" and "slowest 20 durations" blocks, which name no test outcome ...]
FAILED tests/test_276_us1_the_builder_stops_after_its_development_checks.py::test_inner_loop_advises_development_checks_and_leaves_gates_to_the_factory[plain]
FAILED tests/test_276_us1_the_builder_stops_after_its_development_checks.py::test_inner_loop_advises_development_checks_and_leaves_gates_to_the_factory[output-check]
FAILED tests/test_276_us1_the_builder_stops_after_its_development_checks.py::test_inner_loop_advises_development_checks_and_leaves_gates_to_the_factory[output-ceiling]
FAILED tests/test_276_us1_the_builder_stops_after_its_development_checks.py::test_inner_loop_advises_development_checks_and_leaves_gates_to_the_factory[gates-task]
FAILED tests/test_276_us1_the_builder_stops_after_its_development_checks.py::test_a_task_asking_for_the_declared_gates_is_satisfied_by_the_factory_run
FAILED tests/test_276_us1_the_builder_stops_after_its_development_checks.py::test_exact_output_preflight_runs_after_the_development_command
========================= 6 failed, 4 passed in 0.08s ==========================
```

The first failing assertion of each failing test, from a second run with
`--tb=line`. Each line is cut at 150 characters, because pytest prints the
whole section on a failed `in` assertion.

```console
$ uv run pytest -q tests/test_276_us1_the_builder_stops_after_its_development_checks.py --tb=line | grep '^E ' | cut -c1-150 | awk '!seen[$0]++'
E   assert "run the story's development command when the slice is ready" in "## The inner loop (advisory) This is how to make progress with fast feedba
E   assert 'A task that tells you to run the declared gates is satisfied by that run' in "## The inner loop (advisory) This is how to make p
E   assert 'once your development command passes' in "## Exact output preflight Run the factory's exact read-only output-size and hygiene check before the comp
```

The six failures are scenarios 1, 2 and 3, each on the text the base does not
yet carry. The four passes are scenario 4: on the base, the outer loop and the
gate boundary already equal the bytes recorded from the base revision.

## 2. Passing run after T002, T003 and T004 (T005)

`factory/workgraph/prompt.py` has two changed constants, `_INNER_LOOP` (step 3
only) and `_OUTPUT_PREFLIGHT` (its first sentence only). `tests/test_prompt.py`
and `tests/test_198_us1_testing_brief.py` have the three replaced assertions
and the one renamed test, and nothing else: `git diff --stat` over the three
files reports `3 files changed, 11 insertions(+), 8 deletions(-)`. The other four modules the
development command names were not edited.

```console
$ uv run pytest -q tests/test_276_us1_the_builder_stops_after_its_development_checks.py tests/test_prompt.py tests/test_198_us1_testing_brief.py tests/test_269_us1_prompt_names_no_factory_cli.py tests/test_prompt_assembly.py tests/test_workgraph_sweep.py tests/test_final_sweep.py
[... 1060 per-test PASSED lines, counted by module below ...]

tests/test_final_sweep.py::test_an_enormous_spend_still_only_gets_an_uncapped_key PASSED [100%]

=============================== warnings summary ===============================
tests/test_prompt_assembly.py::test_a_well_formed_trio_reports_prompt_assembly_checked_and_no_finding
  /home/.../us1/factory/verify/factory_yaml.py:1429: DeprecationWarning: factory.yaml is ignored in favor of ergane.yaml
    _warn_legacy_once(
-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
[... the session's "live tiers" and "slowest 20 durations" blocks, which name no test outcome ...]
======================= 1060 passed, 1 warning in 17.48s ==========================
```

No test failed or errored. The one warning is a `DeprecationWarning` raised by
unmodified code in `factory/verify/factory_yaml.py` from an unmodified test.

Tests that passed in the run, by module:

| Module | Passed |
| --- | --- |
| `tests/test_276_us1_the_builder_stops_after_its_development_checks.py` | 10 |
| `tests/test_prompt.py` | 29 |
| `tests/test_198_us1_testing_brief.py` | 5 |
| `tests/test_269_us1_prompt_names_no_factory_cli.py` | 8 |
| `tests/test_prompt_assembly.py` | 11 |
| `tests/test_workgraph_sweep.py` | 140 |
| `tests/test_final_sweep.py` | 857 |

## 3. Which tests prove the outer loop unchanged (plan trap 8)

The diff touches nothing after the builder stops: `git diff` against the base
shows changes in `_INNER_LOOP` and `_OUTPUT_PREFLIGHT` only.

- **Byte for byte.** `test_outer_loop_and_gate_boundary_keep_their_bytes` in the
  new module, over all four trios, compares `_OUTER_LOOP` and `_GATE_BOUNDARY`
  in each assembled prompt with the bytes recorded from `prompt.py` at base
  `8d7885a`. It passed on the unchanged base (section 1) and after the edits
  (section 2).
- **In words.** Unedited tests that passed in section 2: `test_prompt.py`'s
  `test_outer_loop_is_stated_as_the_authoritative_verdict`, and
  `tests/test_198_us1_testing_brief.py`'s
  `test_outer_loop_retains_independent_verdict_and_evidence_dependencies`.
- **Assembly over the fixture trios.** `tests/test_prompt_assembly.py` was not
  edited and passed whole, so the order and rendering of the sections did not
  move.
- **Sweeps.** `tests/test_workgraph_sweep.py`, `tests/test_final_sweep.py` and
  `tests/test_269_us1_prompt_names_no_factory_cli.py` were not edited and
  passed whole. The last shows the output size section, which replaces the
  exact output preflight when a ceiling is given, is unchanged.

## 4. What each scenario is proven by

| Scenario | Test in the new module |
| --- | --- |
| 1 | `test_inner_loop_advises_development_checks_and_leaves_gates_to_the_factory`, over the `plain`, `output-check`, `output-ceiling` and `gates-task` trios; `tests/test_prompt.py`'s `test_inner_loop_is_stated_as_advisory_fast_feedback` |
| 2 | `test_a_task_asking_for_the_declared_gates_is_satisfied_by_the_factory_run`, which gives a task slice saying "run the declared gates before you stop" |
| 3 | `test_exact_output_preflight_runs_after_the_development_command`; `tests/test_prompt.py`'s `test_exact_output_preflight_is_optional_and_precedes_handoff_context` |
| 4 | `test_outer_loop_and_gate_boundary_keep_their_bytes` |
| 5 | Section 2: every module the development command names passed, with only the three assertions the plan marks `replace` changed |

## 5. Not run

The builder ran only the development command above. The complete declared gates
and the merge-group checks are run by the factory after this builder stops.

## 6. The factory's gate on attempt 1

The factory's gate `test` ran on attempt 1's worktree, which holds the same
five files as this diff, and returned FAIL in three modules. None of them is a
prompt suite, and none reads a file this diff touches. The numbers below were
recomputed in this worktree with `partition.collect_inventory` and
`timing_history.declared`; the gate's worker 5 printed the same ones.

| Module | Result | Cause |
| --- | --- | --- |
| `tests/test_251_balanced_shards.py` (2 tests) | Fails | It requires at least 95% of the collected test modules in the hosted observations of `scripts/ci_evidence/hosted-timings.json`. At base `8d7885a` that is 501 of 527 (0.9507). With the new module `tests/test_276_us1_the_builder_stops_after_its_development_checks.py`, which the plan's refinement record says to add, it is 501 of 528 (0.9489). |
| `tests/test_256_us1_landing_rides_out_a_forge_outage.py` (1 test) | Fails in the gate, passes alone | `test_retry_restarts_the_bound_without_resending_work` paged twice under eight workers; rerun alone in this worktree it passed. |
| `tests/test_234_partition_result_capacity.py` (1 test) | Fails in the gate and alone | `test_large_failed_and_interrupted_results_stay_fail_closed` ends with `KeyError: 'test_generated_capacity.py::test_interrupted_control'`. It runs a generated suite in a temporary directory. |

The first row fails for every attempt of this story, because the plan requires
the new module. Refreshing `scripts/ci_evidence/hosted-timings.json` is outside
this story's writes, and a timing must be observed, so this attempt did not
touch it. The builder asked the operator which way to go and kept the slice as
the plan specifies.
