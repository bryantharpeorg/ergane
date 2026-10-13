# Tasks: Heavy test modules split across balanced shards

## Phase 1: User Story 1 - The slowest shard is close to the ideal share

- [ ] T001 [US1-S2] [US1-S3] Write failing tests in `tests/test_251_balanced_shards.py` for declared-module splitting (parametrized and non-parametrized), undeclared refusal, unknown-module refusal and coupled-group overlap refusal.
- [ ] T002 [US1-S2] [US1-S3] Implement declared module splits in `scripts/ci_evidence/partition.py`, retire the commit-bound proof path for them, and replace the pinned old-proof tests in `tests/test_220_partition_inventory.py` with controls for the new rule.
- [ ] T003 [US1-S4] Add the deterministic JUnit-to-hosted-observation command to `scripts/ci_evidence/timing_history.py` with tests in `tests/test_237_timing_history.py`. Regenerate hints from a real green hosted push run and commit them where `declared` reads them.
- [ ] T004 [US1-S1] [US1-S5] Declare `test_219_validator_parity` and `test_237_combined_pipeline` (not `test_233`) in `scripts/ci_evidence/groups.json`, keep declared splits out of the local profile plan with a control in `tests/test_251_balanced_shards.py`, build the hosted-8 plan at the story head, and confirm every node is assigned once with the largest predicted partition ≤ 780 s.
- [ ] T005 [US1-S1] [US1-S4] Write `specs/251-heavy-test-modules-split-across-balanced-shards/artifacts/us1-evidence.md` with the regeneration command, its source run id, the eight predicted partition totals, and the focused test results.
- [ ] T006 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] Run the unchanged `declared_gates` and return for the unchanged pipeline, judge and protected landing.
