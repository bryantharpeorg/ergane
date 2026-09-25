# Tasks: A delta preflight preserves complete refinement coverage

## Phase 1: User Story 1 - A reconciled remainder carries every declared story to dispatch

- [ ] T001 [US1-S1] Add a failing real-chain regression in `tests/test_223_delta_refinement_preflight.py`: derive a two-story delta with US1 landed, serialize/load it through both loaders and Temporal DataConverter, then invoke shipped `build.start_command` and production roadmap/preflight with intercepted child starts; prove the complete record passes, only US2 is runnable and the valid remainder starts once.
- [ ] T002 [US1-S2] Add negative controls for an omitted story without provenance, malformed landing revision and runnable/satisfied overlap; run the actual caller and roadmap child-start controls from the plan and assert zero child starts/model invocations, not just a standalone graph-validator exception.
- [ ] T003 [US1-S3] Add missing and invented refinement-record story controls and prove actual direct-build and roadmap preflight callers return the same stable coverage finding without weakening other record checks or reaching workflow creation.
- [ ] T004 [US1-S4] Add compatibility controls proving an existing complete graph loads unchanged while a legacy unexplained remainder continues to refuse rather than guessing that omitted work landed.
- [ ] T005 [US1-S1] Extend the compiled graph with the bounded satisfied-story account, populate it only from `derive_delta`'s accepted baseline, and preserve it through both loaders and Temporal graph transport.
- [ ] T006 [US1-S2] Enforce pure graph-shape invariants for satisfied identity and prevent satisfied stories from reaching prompt assembly or any runnable-node path.
- [ ] T007 [US1-S3] Make refinement coverage use the exact runnable-plus-satisfied declaration while preserving structure, reference, contention and question checks.
- [ ] T008 [US1-S4] Run focused controls and the complete declared gate, inspect the final diff/serialization boundary and untracked files, keep all scratch scripts outside worktrees, and write bounded evidence to `specs/223-delta-preflight-preserves-complete-refinement-coverage/artifacts/us1-evidence.md`; future landing and 219 recovery proof remain Operator work.
