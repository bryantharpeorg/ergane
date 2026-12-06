# US2 evidence: scaffolds end a story at their development command

Base: `8d7885a1a01ee2db7750f51fa044e7964e35df65`. The output-size and hygiene
check is the factory's own (D-081); it was not run here.

## Where the tests live

By operator ruling (Bryan, 2026-12-06, "Yes, move the tests"), US2's new
tests are at the end of `tests/test_doctor_scaffold.py`, and
`tests/test_276_us2_scaffolds_end_at_the_development_command.py` is not
created. That ruling replaces the new-file path the plan and T006/T009 name.
Reason given: one new module put `test_251`'s hosted-timing coverage under
its floor at this base, and `tests/test_doctor_scaffold.py` is already in
the hosted timings. `test_251`, `scripts/ci_evidence` and the timing history
are unedited. The two `test_251` tests attempt 1's `test` gate reported failed
pass on this tree:

```
$ uv run pytest -q "tests/test_251_balanced_shards.py::test_committed_policy_balances_hosted_inventory_and_splits_local_219_237_only" "tests/test_251_balanced_shards.py::test_extra_spec_keeps_hosted_balance_and_live_repository_check"
=================== 2 passed, 4 warnings in 62.85s (0:01:02) ==================
```

Every test there covers a scenario of US2-S1 to US2-S5:

| Test | Scenario |
| --- | --- |
| `test_scaffold_without_findings_ends_at_the_development_command` | US2-S1 |
| `test_scaffold_from_findings_ends_at_the_development_command` | US2-S2 |
| `test_demonstration_scaffold_is_byte_for_byte_unchanged` | US2-S3 |
| `test_refine_spec_skill_leaves_the_declared_gates_to_the_factory` | US2-S4 |
| `test_refinement_record_still_refuses_a_boundary_other_than_its_literal`, `test_refinement_record_still_accepts_the_declared_boundary_literals` | US2-S5: both `handoff` and `independent` |

## The demonstration scaffold's bytes, recorded before any edit

From `factory/doctor/scaffold.py` and the skill at base, with no edit:

```
$ uv run python -c "scaffold_spec(slug='276-demo', title='Demo title', anchor='factory/doctor/scaffold.py:33 — scaffold_spec', fixes=<fixes>, demonstration=True); print sha256 of each of spec, plan, tasks"
fixes=[]                      ['48b2a7f6285db387014de057665b1b25498ba4b0b279b229724aac8b3ce028cb', 'a58725586aa0412b19088f6f201a3fed73ecfb92ccf34acd1598bdef0fc83c76', '2429127963bba7e162b1b276f8bf09c4f6a2313680545e60629bb181337b4822']
fixes=['a declared fix']      ['dc3dbf26b2084b4c11ae83fc79ae9948f7e18192d13a4b36d2a2ba977801d66b', 'a58725586aa0412b19088f6f201a3fed73ecfb92ccf34acd1598bdef0fc83c76', '2429127963bba7e162b1b276f8bf09c4f6a2313680545e60629bb181337b4822']
```

The order in each list is `spec.md`, `plan.md`, `tasks.md`. The test pins
the `tasks.md` digest as its expected value, for both `fixes` values.

## The failing run, before any edit

The plan's development command minus the new-module path the ruling removes.
`factory/doctor/scaffold.py` and `.agents/skills/refine-spec/SKILL.md` were
at base (`git diff 8d7885a1 -- factory .agents` was empty):

```
$ uv run pytest -q --tb=line tests/test_doctor_scaffold.py tests/test_ergane_scaffold.py tests/test_ergane_spec_new.py tests/test_089_spec_new_fixes.py tests/test_slice_coverage.py tests/test_198_us3_refinement_delivery.py tests/test_final_sweep.py
FAILED tests/test_doctor_scaffold.py::test_scaffold_without_findings_ends_at_the_development_command[fixes0]
FAILED tests/test_doctor_scaffold.py::test_scaffold_without_findings_ends_at_the_development_command[fixes1]
FAILED tests/test_doctor_scaffold.py::test_scaffold_from_findings_ends_at_the_development_command
FAILED tests/test_doctor_scaffold.py::test_refine_spec_skill_leaves_the_declared_gates_to_the_factory
================== 4 failed, 918 passed, 1 warning in 18.44s ==================
```

The four failures are the intended ones: both slot scaffolds still wrote
`Final gate command passes green`, the findings scaffold still said
`run the gate command`, and the skill still carried the old `checks.handoff`
bullet. The demonstration tests and the `check_refinement_record` tests
passed at base: they pin behaviour this story preserves.

## The passing run, after the edits

The same command, unedited:

```
$ uv run pytest -q tests/test_doctor_scaffold.py tests/test_ergane_scaffold.py tests/test_ergane_spec_new.py tests/test_089_spec_new_fixes.py tests/test_slice_coverage.py tests/test_198_us3_refinement_delivery.py tests/test_final_sweep.py
======================= 922 passed, 1 warning in 24.87s ==================
```

`tests/test_doctor_scaffold.py` differs from base only by four imports and
the tests appended after its last existing test. Every existing test in it is
unchanged.

Neighbouring consumers of `scaffold_spec` outside the declared command were
run once as a sanity check, not as a gate:

```
$ uv run pytest -q tests/test_ergane_spec.py tests/test_ergane_install_closing_step.py tests/test_089_promote_declares_fixes.py tests/test_198_us2_refinement_record.py tests/test_derive_specs_root_default.py
======================== 91 passed, 1 warning in 6.05s ==================
```

## Attempt 4: preserve both literals and commit the test relocation

The inherited attempt-3 gate log at
`.cache/parallel-513005aee9bf415fbcde8f8bedc4f236/worker-5/record/artifacts/child-output.txt`
shows that its remaining failure was the scratch-copy test reading a removed
file still tracked by the gate clone's HEAD:

```text
>           shutil.copy2(source, target, follow_symlinks=False)
E           FileNotFoundError: [Errno 2] No such file or directory: '/home/tharpeboxadmin/code/ergane/.factory/worktrees/276-a-builder-leaves-the-full-suite-to-the-factory/us2/.cache/parallel-513005aee9bf415fbcde8f8bedc4f236/worker-5/checkout/tests/test_276_us2_scaffolds_end_at_the_development_command.py'
FAILED tests/test_251_balanced_shards.py::test_extra_spec_keeps_hosted_balance_and_live_repository_check
1 failed, 1132 passed, 11 skipped, 5 warnings in 368.32s (0:06:08)
```

Committed the already authorized relocation before handoff so the gate clone's
index also records the deletion. No change to the scratch-copy test or gate
runner was needed. Added acceptance and refusal cases for `checks.independent`
alongside the existing `checks.handoff` cases; `factory/spec/refinement.py`
remains unedited. Current development run:

```text
$ uv run pytest -q tests/test_doctor_scaffold.py tests/test_ergane_scaffold.py tests/test_ergane_spec_new.py tests/test_089_spec_new_fixes.py tests/test_slice_coverage.py tests/test_198_us3_refinement_delivery.py tests/test_final_sweep.py
======================= 927 passed, 1 warning in 15.93s ========================
```

The unedited module containing attempt 3's failure, after that checkpoint:

```text
$ uv run pytest -q tests/test_251_balanced_shards.py
======================= 10 passed, 4 warnings in 30.12s ========================
```

The warnings flag the existing hosted time estimate. The test module, timing
history and gate runner are unchanged. A source comparison also confirmed
that all nine original fixture/test definitions in `test_doctor_scaffold.py`
are unchanged, and the committed HEAD no longer tracks the relocated module.
Declared gates remain for the factory to run after stopping.
