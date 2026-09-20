# Tasks: Coherent refinement and testing

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Test first and complete the declared handoff gates for every story.
No live deployment or external account/service changes are authorized by tests.

## Phase 1: User Story 1 - The builder receives one coherent testing brief

- [ ] T001 [US1-S1] Add an initially failing assembled-prompt case in `tests/test_198_us1_testing_brief.py` for focused checks, full handoff and reruns after relevant change/failure.
- [ ] T002 [US1-S2] Add a negative control in that test module proving independent verdict authority, required gates and judge evidence dependencies remain explicit.
- [ ] T003 [US1-S3] Cover an explicit checkpoint contract and the default useful-checkpoint advice without fixed commit count; run existing worktree/salvage tests unchanged.
- [ ] T004 [US1-S4] Exercise the real prompt assembly caller with a fake adapter and verify story/task/source/answer/evidence preservation without any provider call.
- [ ] T005 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Update only the conflicting advisory sections of `factory/workgraph/prompt.py` and directly affected assertions in `tests/test_prompt.py`; retain all unrelated prompt behavior.
- [ ] T006 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Run the focused prompt suite and complete declared handoff gate; commit exact bounded command output and negative-control evidence in `specs/198-refinement-reconciles-instructions-tests-and-shared-ownership/artifacts/us1-prompt-boundary.md`.

## Phase 2: User Story 2 - Validation exposes missing refinement decisions honestly

- [ ] T007 [US2-S1] Add temporary opted-in trio fixtures and library/CLI equivalence plus no-write/no-command/no-network tests in `tests/test_198_us2_refinement_record.py`.
- [ ] T008 [US2-S2] Add the full malformed/duplicate/version/coverage/path/replacement/open-question refusal matrix and independent-error accumulation cases in the same module, with unique files under `tests/fixtures/refinement_record/` where a filesystem fixture is necessary.
- [ ] T009 [US2-S3] Add full-boundary markers, pass-edge versus merge-edge, single integration writer, justified concurrency, cross-spec prerequisite and missing-corpus cases using the existing graph semantics.
- [ ] T010 [US2-S4] Add legacy-absence, missing-target and semantically contradictory-but-structurally-complete controls; assert the report's exact limits and unchanged legacy eligibility.
- [ ] T011 [US2-S5] Add invalid-record, changed-after-validation and legacy-absence cases at the direct-build and roadmap preflight callers, with actual attempt starts replaced by rejecting fakes.
- [ ] T012 [US2-S1] [US2-S2] [US2-S3] [US2-S4] Implement the plan's bounded closed record parser/reference checks in `factory/spec/refinement.py` and integrate through `factory/spec/composition.py` and the shared `factory/workgraph/preflight.py` wrapper, reusing one checker; never execute declaration text or mutate a graph to hide a refusal.
- [ ] T013 [US2-S1] [US2-S4] Update `docs/cli/spec.md` and directly affected files under `tests/golden/spec_validate/` for the new honest skipped/checked reporting; preserve all prior report channels and existing tests.
- [ ] T014 [US2-S1] [US2-S2] [US2-S3] [US2-S4] [US2-S5] Run focused validation/composition tests and the full declared handoff gate; commit exact compact reports and before/after hashes in `specs/198-refinement-reconciles-instructions-tests-and-shared-ownership/artifacts/us2-validation.md`.

## Phase 3: User Story 3 - Installed clients receive the same refinement contract

- [ ] T015 [US3-S1] Add failing source/archive/sdist-rebuild/temporary-install checks in `tests/test_198_us3_refinement_delivery.py`, reusing existing packaging and collision fixtures.
- [ ] T016 [US3-S2] [US3-S3] Add compact packaged examples for accepted replacement, unresolved intent, stale reference, shared decision writes and independent files; run them through the real validator and actual task-aware deriver.
- [ ] T017 [US3-S4] Cover the declared workflow's source/decision/authority boundaries, actual command resolution and capability-evidence labels in the same test module; do not treat text inspection as observed model compliance.
- [ ] T018 [US3-S1] [US3-S2] [US3-S3] [US3-S4] Author `.agents/skills/refine-spec/SKILL.md`, `.agents/skills/refine-spec/references/review-record.md` and its unique fixture tree according to the plan; add the portable `.claude/skills/refine-spec` entry.
- [ ] T019 [US3-S1] Register the payload in `factory/cli/skills.py` and `pyproject.toml` using the existing inventory/install/status/teardown mechanisms; preserve existing user-owned files and six other skill payloads.
- [ ] T020 [US3-S4] Reconcile directly conflicting generic advice in `.specify/templates/plan-template.md` and `.specify/templates/tasks-template.md` with the canonical guidance and target standards, without editing global skill installations or changing implementation authority.
- [ ] T021 [US3-S1] [US3-S2] [US3-S3] [US3-S4] Run archive/rebuild/install and validator fixtures, existing skill lifecycle tests and the complete declared handoff gate; commit exact compact output in `specs/198-refinement-reconciles-instructions-tests-and-shared-ownership/artifacts/us3-payload.md`.

## Dependency and integration review

Use this spec's graph and exact declared prerequisite packages. Each task
remains assigned to one story. All common runtime-file writers are ordered
across packages; independent modules may run in parallel. The final activation
owner must prove its actual callers and registration, not just helper tests.
