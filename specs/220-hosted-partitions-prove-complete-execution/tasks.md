# Tasks: CI-C — Hosted correctness qualification

## Phase 1: User Story 1 - Every collected test has one deterministic hosted owner

- [ ] T001 [US1-S1] Add a failing test in `tests/test_220_partition_inventory.py` for scenario 1: every node id belongs to exactly one of at most four nonempty partitions, deterministic ties preserve stable ordering and the inventory/configuration digests bind fresh marker/deselection facts from the real collector rather than the recorder's node-ID-only event. Preserve the existing 70,098-byte real node ID, enforce the approved 128 KiB UTF-8 per-ID boundary with an oversized real collector refusal and retain every other shared input bound.
- [ ] T002 [US1-S2] Add a failing test in `tests/test_220_partition_inventory.py` for scenario 2: new work is assigned conservatively or refused explicitly, unknown duration is never exclusion, and duplicate or missing membership prevents a valid plan.
- [ ] T003 [US1-S3] Add a failing test in `tests/test_220_partition_inventory.py` for scenario 3: coupled groups stay together; only independently proved parametrized corpus-member cases split across groups; collection order stays stable and longest-group/worker imbalance is reported with missing/unsafe grouping controls.
- [ ] T004 [US1-S4] Add a failing test in `tests/test_220_partition_inventory.py` for scenario 4: the plan is refused rather than applied to a different execution.
- [ ] T005 [US1-S1] Implement the bounded US1 contract in `scripts/ci_evidence/partition.py`, `scripts/ci_evidence/groups.json`; follow the plan ownership and authority exclusions.
- [ ] T006 [US1-S4] Run focused controls and the complete declared handoff gate, review failures and diff size, and write exact bounded evidence to `specs/220-hosted-partitions-prove-complete-execution/artifacts/us1-evidence.md`; future Operator qualification remains post-return.

## Phase 2: User Story 2 - A worker proves its assigned phases and real termination

- [ ] T007 [US2-S1] Add a failing test in `tests/test_220_partition_execution.py` for scenario 1: invoke the real landed recorder subprocess with its actual CLI/schema, check checkout identity and assigned inventory before execution, preserve collection order and retain setup/call/teardown plus final process status under exact partition identity.
- [ ] T008 [US2-S2] Add a failing test in `tests/test_220_partition_execution.py` for scenario 2: failure or absent seal survives and cannot be replaced by passing call counts.
- [ ] T009 [US2-S3] Add a failing test in `tests/test_220_partition_execution.py` for scenario 3: expected policy remains explicit, drift is refused and the complete outcome multiset is compared.
- [ ] T010 [US2-S4] Add a failing test in `tests/test_220_partition_execution.py` for scenario 4: the mismatch is rejected with a bounded attributable reason; include the plan's three-versus-six raw-phase control with increasing timestamps and an otherwise valid sealed one-pass summary, refusing specifically the duplicated execution.
- [ ] T011 [US2-S1] Implement the bounded US2 contract in `scripts/ci_evidence/run_partition.py`; follow the plan ownership and authority exclusions.
- [ ] T012 [US2-S4] Run focused controls and the complete declared handoff gate, review failures and diff size, and write exact bounded evidence to `specs/220-hosted-partitions-prove-complete-execution/artifacts/us2-evidence.md`; future Operator qualification remains post-return.

## Phase 3: User Story 3 - Aggregation fails closed on every incomplete or foreign result

- [ ] T013 [US3-S1] Add a failing test in `tests/test_220_aggregate_evidence.py` for scenario 1: the union equals the independent complete inventory, partitions are disjoint, all phases and process/job conclusions satisfy policy, and one attributable result is produced.
- [ ] T014 [US3-S2] Add a failing test in `tests/test_220_aggregate_evidence.py` for scenario 2: each case fails even if artifact filenames and passing counts look correct; inspect hash-bound raw events and repeat the duplicate-execution control despite a valid summary/seal and successful independent job.
- [ ] T015 [US3-S3] Add a failing test in `tests/test_220_aggregate_evidence.py` for scenario 3: the aggregate fails and names the failing partition/phase instead of treating skipped jobs or absent data as success.
- [ ] T016 [US3-S4] Add a failing test in `tests/test_220_aggregate_evidence.py` for scenario 4: parsing is bounded and fails closed; neither a forged artifact nor successful uploader overrides an independently failed job.
- [ ] T017 [US3-S1] Implement the bounded US3 contract in `scripts/ci_evidence/aggregate.py`; follow the plan ownership and authority exclusions.
- [ ] T018 [US3-S4] Run focused controls and the complete declared handoff gate, review failures and diff size, and write exact bounded evidence to `specs/220-hosted-partitions-prove-complete-execution/artifacts/us3-evidence.md`; future Operator qualification remains post-return.

## Phase 4: User Story 4 - Hosted shadow qualification preserves the serial required gate

- [ ] T019 [US4-S1] Add a failing test in `tests/test_220_shadow_workflow.py` for scenario 1: required test remains the full serial ubuntu-latest 60-minute job on pull_request, merge_group and buildout/main pushes with unchanged locked setup and suite command.
- [ ] T020 [US4-S2] Add a failing test in `tests/test_220_shadow_workflow.py` for scenario 2: collection runs before at most four simultaneous workers per workflow run, collection does not overlap them, and aggregation runs only after all workers terminate; each hosted partition has one internal parity worker and cannot create nested four-by-four fanout.
- [ ] T021 [US4-S3] Add a failing test in `tests/test_220_shadow_workflow.py` for scenario 3: the replacement behavioral policy refuses every regression while permitting only the explicitly declared shadow jobs.
- [ ] T022 [US4-S4] Add a failing test in `tests/test_220_shadow_workflow.py` for scenario 4: a new appended decision explicitly supersedes the exact single-job assertion for shadow qualification, preserves landed history byte-for-byte and states that shadow timing cannot establish faster real landing.
- [ ] T023 [US4-S1] Implement the bounded US4 contract in `.github/workflows/test.yml`, `tests/test_185_required_ci_headroom.py`, `docs/decisions.md`, `docs/ci/hosted-qualification.md`; follow the plan ownership and authority exclusions.
- [ ] T024 [US4-S4] Run focused controls and the complete declared handoff gate, review failures and diff size, and write exact bounded evidence to `specs/220-hosted-partitions-prove-complete-execution/artifacts/us4-evidence.md`; future Operator qualification remains post-return.
