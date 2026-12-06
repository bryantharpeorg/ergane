# 276 US1 evidence: the builder stops after its development checks

All runs below were made in this story's worktree on branch
`factory/276-a-builder-leaves-the-full-suite-to-the-factory/us1`, from base
`8d7885a1a01ee2db7750f51fa044e7964e35df65`.

**Where the tests live.** US1's ten tests are at the end of
`tests/test_prompt.py`, not in `tests/test_276_us1_the_builder_stops_after_its_development_checks.py`,
by the operator's ruling of 2026-12-06, which approved that move for US1. The
plan and `tasks.md` still name the separate module; read every mention of it as
`tests/test_prompt.py`. No such module was created, so the collected module
count is what it was at base.

## 1. Red run on the unchanged base (T001)

`factory/workgraph/prompt.py` and the existing tests in
`tests/test_prompt.py` were at the base revision (`git show` of the base was
written over both), and US1's ten tests were appended to that module. The outer
loop and the gate boundary were recorded in `_OUTER_LOOP_AT_BASE` and
`_GATE_BOUNDARY_AT_BASE` from the `prompt.py` of the base revision, before any
edit. A comparison of those two constants with the base revision, by `ast`,
reports `recorded == base: True` for each.

```console
$ uv run pytest -q tests/test_prompt.py --tb=no -rf
collected 39 items

tests/test_prompt.py::test_inner_loop_advises_development_checks_and_leaves_gates_to_the_factory[plain] FAILED [ 76%]
tests/test_prompt.py::test_inner_loop_advises_development_checks_and_leaves_gates_to_the_factory[output-check] FAILED [ 79%]
tests/test_prompt.py::test_inner_loop_advises_development_checks_and_leaves_gates_to_the_factory[output-ceiling] FAILED [ 82%]
tests/test_prompt.py::test_inner_loop_advises_development_checks_and_leaves_gates_to_the_factory[gates-task] FAILED [ 84%]
tests/test_prompt.py::test_a_task_asking_for_the_declared_gates_is_satisfied_by_the_factory_run FAILED [ 87%]
tests/test_prompt.py::test_exact_output_preflight_runs_after_the_development_command FAILED [ 89%]
========================= 6 failed, 33 passed in 0.25s =========================
```

The first failing assertion of each failing test, from a second run with
`--tb=line`. Each line is cut at 150 characters, because pytest prints the
whole section on a failed `in` assertion.

```console
$ uv run pytest -q tests/test_prompt.py --tb=line -k "leaves_gates_to_the_factory or satisfied_by_the_factory_run or runs_after_the_development_command" | grep '^E ' | cut -c1-150 | awk '!seen[$0]++'
E   assert "run the story's development command when the slice is ready" in "## The inner loop (advisory) This is how to make progress with fast feedb
E   assert 'A task that tells you to run the declared gates is satisfied by that run' in "## The inner loop (advisory) This is how to make progress wi
E   assert 'once your development command passes' in "## Exact output preflight Run the factory's exact read-only output-size and hygiene check before
```

The six failures are scenarios 1, 2 and 3, each on the text the base does not
yet carry. The four `test_outer_loop_and_gate_boundary_keep_their_bytes` cases
pass on the base: the outer loop and the gate boundary already equal the bytes
recorded from the base revision.

## 2. Passing run after T002, T003 and T004 (T005)

`factory/workgraph/prompt.py` has two changed constants, `_INNER_LOOP` (step 3
only) and `_OUTPUT_PREFLIGHT` (its first sentence only). In
`tests/test_prompt.py`, the diff against the base removes two lines, the two
assertions the plan marks `replace`, and adds ten tests at the end plus
`OutputCeiling` in the import. `tests/test_198_us1_testing_brief.py` has its
replaced assertion and the renamed test. The other four modules the development
command names were not edited.

```console
$ uv run pytest -q tests/test_prompt.py tests/test_198_us1_testing_brief.py tests/test_269_us1_prompt_names_no_factory_cli.py tests/test_prompt_assembly.py tests/test_workgraph_sweep.py tests/test_final_sweep.py
collecting ... collected 1060 items
[... 1060 per-test PASSED lines, counted by module below ...]
======================= 1060 passed, 1 warning in 21.38s ========================
```

No test failed or errored. The one warning is a `DeprecationWarning` raised by
unmodified code in `factory/verify/factory_yaml.py` from an unmodified test.

| Module | Passed |
| --- | --- |
| `tests/test_prompt.py` | 39 (29 existing, 10 US1) |
| `tests/test_198_us1_testing_brief.py` | 5 |
| `tests/test_269_us1_prompt_names_no_factory_cli.py` | 8 |
| `tests/test_prompt_assembly.py` | 11 |
| `tests/test_workgraph_sweep.py` | 140 |
| `tests/test_final_sweep.py` | 857 |

## 3. Which tests prove the outer loop unchanged (plan trap 8)

The diff touches nothing after the builder stops: `git diff` against the base
changes `_INNER_LOOP` and `_OUTPUT_PREFLIGHT` in `factory/workgraph/prompt.py`
and no other symbol.

- **Byte for byte.** `test_outer_loop_and_gate_boundary_keep_their_bytes`, over
  all four trios, compares `_OUTER_LOOP` and `_GATE_BOUNDARY` in each assembled
  prompt with the bytes recorded from `prompt.py` at base `8d7885a`. It passed
  on the unchanged base (section 1) and after the edits (section 2).
- **In words.** Unedited tests that passed in section 2:
  `test_outer_loop_is_stated_as_the_authoritative_verdict` in
  `tests/test_prompt.py`, and
  `test_outer_loop_retains_independent_verdict_and_evidence_dependencies` in
  `tests/test_198_us1_testing_brief.py`.
- **Assembly over the fixture trios.** `tests/test_prompt_assembly.py` was not
  edited and passed whole, so the order and rendering of the sections did not
  move.
- **Sweeps.** `tests/test_workgraph_sweep.py`, `tests/test_final_sweep.py` and
  `tests/test_269_us1_prompt_names_no_factory_cli.py` were not edited and
  passed whole. The last shows the output size section, which replaces the
  exact output preflight when a ceiling is given, is unchanged.

## 4. What each scenario is proven by

| Scenario | Test |
| --- | --- |
| 1 | `test_inner_loop_advises_development_checks_and_leaves_gates_to_the_factory`, over the `plain`, `output-check`, `output-ceiling` and `gates-task` trios; `test_inner_loop_is_stated_as_advisory_fast_feedback` |
| 2 | `test_a_task_asking_for_the_declared_gates_is_satisfied_by_the_factory_run`, which gives a task slice saying "run the declared gates before you stop" |
| 3 | `test_exact_output_preflight_runs_after_the_development_command`; `test_exact_output_preflight_is_optional_and_precedes_handoff_context` |
| 4 | `test_outer_loop_and_gate_boundary_keep_their_bytes` |
| 5 | Section 2: every module the development command names passed, with only the three assertions the plan marks `replace` changed |

## 5. The factory's gate on attempt 1

Its gate `test` returned FAIL in three modules. `tests/test_251_balanced_shards.py`
required at least 95% of collected test modules in the hosted observations, and
the separate test module the plan named took the ratio from 501 of 527 to 501
of 528. Moving the tests into `tests/test_prompt.py` removes that cause; rerun
alone in this worktree, after the move:

```console
$ uv run pytest -q tests/test_251_balanced_shards.py
================== 10 passed, 4 warnings in 63.53s (0:01:03) =======================
```

`tests/test_256_us1_landing_rides_out_a_forge_outage.py` and
`tests/test_234_partition_result_capacity.py` are not this story's and were not
edited.

## 6. Not run

The builder ran the development command and the one rerun above. The complete
declared gates and the merge-group checks are run by the factory after this
builder stops. The factory's CLI was not run (D-081).
