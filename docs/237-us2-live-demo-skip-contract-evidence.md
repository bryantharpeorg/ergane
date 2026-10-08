# US2 live demo skip-contract evidence

## Fresh focused regression

Source identity:

- US2 worktree base commit: `b40a55ee9d0625f0e851ed80d3896fc885320028`
- Policy SHA-256 after correction: `911bf57af62f54570f6614710687a1462172739f04c37c130b7edb5acbcafc9e`
- Focused test SHA-256: `482577ee44531f392b715fd36757be2cfcd6d5cbb1bb25fba0d283bff838240f`
- Production reader SHA-256: `a3479c9dc60ca19cab07abfaabc2768ccac82e8efd0d35e7bc144442fe366b4c`

Command:

```text
uv run pytest -q tests/test_219_test_lanes.py
```

Actual output (final summary):

```text
======================== 58 passed in 68.30s (0:01:08) =========================
```

This was a fresh focused run in this US2 worktree. It does not replace the factory's final full native manifest gate or independent judgment.

## Retained original-source reader replay

Command:

```text
uv run python /home/admin/ergane-ops/0.7/pipeline-recovery-review-20261003/237-consolidated-recovery-20261006/delivery-policy-correction-20261008-01/native-target/.factory/operator-admissions/237-delivery-skip-contract-20261008-01/replay_retained.py
```

Actual output:

```json
{"state": "RETAINED_ORIGINAL_RAW_POLICY_REPLAY_PASS", "original_source": "fd647da7b76cb6bcbed59d00c518cc575a662da6", "run": 37700499525, "attempt": 3, "original_nodes": 8566, "original_outcomes": {"passed": 8490, "skipped": 76}, "original_raw_outcomes_preserved": true, "synthetic_unrelated_reason_rejected": true, "test_bodies_executed": false, "new_source_CI_PASS_claimed": false}
```

The replay uses the committed production policy loader, classifier, and outcome reader against the retained raw packet from original source `fd647da7b76cb6bcbed59d00c518cc575a662da6`, GitHub Actions run `37700499525`, attempt `3`. It did not execute any test body. The historical `8490 passed / 76 skipped` outcomes prove only that the corrected reader accepts the retained original outcomes and rejects a synthetic unrelated reason; they are not evidence that a successor CI run passed. Fresh successor full verification remains the factory's final full native manifest gate and independent judgment.

## Fresh guard verification

Source identity:

- Worktree base commit: `617a8fd11b7b0194f0c316b83f5e8e3bd6c1bd08`
- Policy SHA-256: `911bf57af62f54570f6614710687a1462172739f04c37c130b7edb5acbcafc9e`
- Focused test SHA-256: `482577ee44531f392b715fd36757be2cfcd6d5cbb1bb25fba0d283bff838240f`
- Combined-pipeline guard SHA-256: `3c3ad24f453d365d288146db4a96ba0962e0937a3ee5ea41ee3d1eee8f8d2239`

Command:

```text
uv run pytest -q tests/test_219_test_lanes.py tests/test_237_combined_pipeline.py::test_selector_and_landed_decision_bytes_stay_immutable tests/test_237_combined_pipeline.py::test_complete_candidate_patch_has_only_owned_paths_and_exact_inverse tests/test_237_combined_pipeline.py::test_selector_guard_refuses_unrelated_wrong_reason_and_routing_policy_changes tests/test_237_combined_pipeline.py::test_complete_patch_guard_refuses_unapproved_path
```

Actual output (final summary):

```text
======================== 62 passed in 68.75s (0:01:08) =========================
```

This fresh run covers the complete `tests/test_219_test_lanes.py` module (58 tests), both original failed `tests/test_237_combined_pipeline.py` guards, and both new refusal controls. The earlier 58-test focused PASS in the preceding section is historical; the prior full gate failed with `8513 passed, 57 skipped, 2 failed`, and neither result proves this fresh candidate passed.

Newly executed retained replay:

```json
{"state": "RETAINED_ORIGINAL_RAW_POLICY_REPLAY_PASS", "original_source": "fd647da7b76cb6bcbed59d00c518cc575a662da6", "run": 37700499525, "attempt": 3, "original_nodes": 8566, "original_outcomes": {"passed": 8490, "skipped": 76}, "original_raw_outcomes_preserved": true, "synthetic_unrelated_reason_rejected": true, "test_bodies_executed": false, "new_source_CI_PASS_claimed": false}
```

The 8566-node replay is historical reader verification against retained raw outcomes and executes no test bodies. It is distinct from the 62-test fresh focused run and from any full successor gate.
