# US2 evidence: scaffolds end a story at its development command

Base: `8d7885a1a01ee2db7750f51fa044e7964e35df65`. The output-size and hygiene
check is the factory's own (D-081); it was not run here.

## T006: the demonstration scaffold's bytes, recorded before any edit

`scaffold_spec(slug="276-demo", title="Demo title",
anchor="factory/doctor/scaffold.py:33 — scaffold_spec", demonstration=True)`
with `fixes` empty and with one fix. Recorded from the unedited base:

```
tasks.md sha256  2429127963bba7e162b1b276f8bf09c4f6a2313680545e60629bb181337b4822
spec.md   sha256  48b2a7f6285db387014de057665b1b25498ba4b0b279b229724aac8b3ce028cb
plan.md   sha256  a58725586aa0412b19088f6f201a3fed73ecfb92ccf34acd1598bdef0fc83c76
```

The test pins the `tasks.md` digest as its expected value.

## T006: the failing run, before any edit

US2's development command, with every source file still unedited:

```
$ uv run pytest -q tests/test_276_us2_scaffolds_end_at_the_development_command.py tests/test_doctor_scaffold.py tests/test_ergane_scaffold.py tests/test_ergane_spec_new.py tests/test_089_spec_new_fixes.py tests/test_slice_coverage.py tests/test_198_us3_refinement_delivery.py tests/test_final_sweep.py
  E       assert False
  E        +  where False = <built-in method endswith of str object at 0x41998130>('## Verification\n\n- [ ] Dev…
  E        +    where <built-in method endswith of str object at 0x41998130> = "# Tasks: 276-demo\n\n## Phase 1:…
  E        +  where False = <built-in method endswith of str object at 0x41b4d6d0>('## Verification\n\n- [ ] Dev…
  E        +    where <built-in method endswith of str object at 0x41b4d6d0> = "# Tasks: 276-demo\n\n## Phase 1:…
  E       AssertionError: assert '- [ ] T001 Implement the fix for `interpreter/fire-and-forget-node-tasks` and …
  E       assert "- `checks.handoff` is the literal `declared_gates`: the gates the factory runs on the worktree…
  FAILED tests/test_276_us2_scaffolds_end_at_the_development_command.py::test_scaffold_without_findings_ends_at_the_development_command[fixes0]
  FAILED tests/test_276_us2_scaffolds_end_at_the_development_command.py::test_scaffold_without_findings_ends_at_the_development_command[fixes1]
  FAILED tests/test_276_us2_scaffolds_end_at_the_development_command.py::test_scaffold_from_findings_ends_at_the_development_command
  FAILED tests/test_276_us2_scaffolds_end_at_the_development_command.py::test_refine_spec_skill_leaves_the_declared_gates_to_the_factory
  ================== 4 failed, 918 passed, 1 warning in 16.23s ===================
```

The four failures are the intended ones: both slot scaffolds still wrote
`Final gate command passes green`, the findings scaffold still said
`run the gate command`, and the skill still carried the old `checks.handoff`
bullet. The demonstration tests and the five `check_refinement_record` tests
passed at base: they pin behaviour this story preserves, not behaviour it
changes.

## T009: the passing run, after the edits

The same command, unedited:

```
$ uv run pytest -q tests/test_276_us2_scaffolds_end_at_the_development_command.py tests/test_doctor_scaffold.py tests/test_ergane_scaffold.py tests/test_ergane_spec_new.py tests/test_089_spec_new_fixes.py tests/test_slice_coverage.py tests/test_198_us3_refinement_delivery.py tests/test_final_sweep.py
  ======================= 922 passed, 1 warning in 16.78s ========================
```

Every module it names was left unedited; only
`tests/test_276_us2_scaffolds_end_at_the_development_command.py` is new.

Neighbouring consumers of `scaffold_spec` outside the declared command
were also run once, as a sanity check and not as a gate:

```
$ uv run pytest -q tests/test_ergane_spec.py tests/test_ergane_install_closing_step.py tests/test_089_promote_declares_fixes.py tests/test_198_us2_refinement_record.py tests/test_derive_specs_root_default.py
======================== 91 passed, 1 warning in 2.03s ==================
```

## Full-suite neighbours outside this story's write scope

A previous attempt's `test` gate failed in three modules this story does not
edit. Rerun on this tree, with this story's test module present:

```
$ uv run pytest -q tests/test_234_partition_result_capacity.py tests/test_251_balanced_shards.py tests/test_release_path.py
FAILED tests/test_234_partition_result_capacity.py::test_large_failed_and_interrupted_results_stay_fail_closed
FAILED tests/test_251_balanced_shards.py::test_committed_policy_balances_hosted_inventory_and_splits_local_219_237_only
FAILED tests/test_251_balanced_shards.py::test_extra_spec_keeps_hosted_balance_and_live_repository_check
=================== 3 failed, 25 passed in 641.89s (0:10:41) ====================
$ uv run pytest -q tests/test_234_partition_result_capacity.py::test_large_failed_and_interrupted_results_stay_fail_closed   (at base, sources unedited)
FAILED tests/test_234_partition_result_capacity.py::test_large_failed_and_interrupted_results_stay_fail_closed
======================== 1 failed in 298.63s (0:04:58) ====================
```

- `test_234` fails at base as well, with
  `KeyError: 'test_generated_capacity.py::test_interrupted_control'`. The
  gate's two `test_release_path` failures did not repeat.
- `test_251` is caused by this story's required new test module.
  `_committed_plans` (`tests/test_251_balanced_shards.py:120`) needs 95% of the
  collected modules in the hosted timing history. Measured at base with
  `partition.collect_inventory` and `timing_history.declared`: 501 of 527
  modules covered. With the new module: 501 of 528, and 502 are needed. This
  was raised to the operator rather than answered by editing out of scope.
