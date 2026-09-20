# Tasks: Host ownership and batch lifecycle

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Test first and complete the declared handoff gates for every story.
No live deployment or external account/service changes are authorized by tests.

## Phase 1: User Story 3 - One host owner survives client closure and worker restart

- [ ] T001 [US3-S1] [US3-S2] Add concurrent attachment/client closure and real workflow restart tests in `tests/test_162_us3_host_owner.py`.
- [ ] T002 [US3-S3] Construct the production worker registrations with host-qualified routing, wrong-host guards and shutdown/error propagation; include actual registered activity/workflow completeness.
- [ ] T003 [US3-S4] [US3-S5] Add in-doubt ownership, request/response crash, historical payload/replay and continue-as-new state tests.
- [ ] T004 [US3-S1] [US3-S2] [US3-S4] [US3-S5] Implement `factory/supervision/host_workflow.py` and `factory/supervision/client.py` with typed signals/queries and deterministic authority; host reads stay in activities.
- [ ] T005 [US3-S2] [US3-S3] [US3-S5] Register the host workflow/activities and queue in `factory/worker.py`, retaining existing boot/deployment/cancellation behavior and 195 host receipts.
- [ ] T006 [US3-S1] [US3-S2] [US3-S3] [US3-S4] [US3-S5] Run registration/owner/replay tests and all handoff gates; capture exact results in `specs/162-away-mode-has-one-owner-and-an-explicit-policy/artifacts/us3-owner.md`.

## Phase 2: User Story 6 - Temporal admits only approved batch work

- [ ] T007 [US6-S1] Add approved-versus-unapproved actual roadmap/epic admission cases in `tests/test_162_us6_admission.py`; retain preflight, readiness, dependency, route and capacity checks.
- [ ] T008 [US6-S2] [US6-S3] Cover start-versus-amend races, overlapping ownership, disjoint batches sharing one managed project scheduler and unscoped legacy-owner refusal.
- [ ] T009 [US6-S4] [US6-S5] Cover material approved-scope drift, unrelated membership change, lost authorization response, carry-over and signal wake while a child remains in flight.
- [ ] T010 [US6-S1] [US6-S2] [US6-S3] [US6-S4] [US6-S5] Implement `factory/supervision/admission.py` and integrate typed grants with `factory/supervision/host_workflow.py`, `factory/roadmap/workflow.py`, `factory/workgraph/workflow.py` and `factory/workgraph/models.py`.
- [ ] T011 [US6-S1] [US6-S3] [US6-S4] Carry exact authority/host binding through `factory/cli/nouns/build.py` and `factory/activities/roadmap_activities.py`; preserve 195 readiness, 198 refinement enforcement and legacy payload absence.
- [ ] T012 [US6-S1] [US6-S2] [US6-S3] [US6-S4] [US6-S5] Run actual scheduler/caller/replay tests and all handoff gates; record exact selected/start sets in `specs/162-away-mode-has-one-owner-and-an-explicit-policy/artifacts/us6-admission.md`.

## Phase 3: User Story 4 - Explicit stop preserves work and reports incomplete stopping

- [ ] T013 [US4-S1] Add real interpreter stop/teardown fixtures with tracked/untracked useful output and unrelated work in `tests/test_162_us4_batch_stop.py`.
- [ ] T014 [US4-S2] [US4-S3] Cover unreachable owner, partial preservation, unknown process fence, queue withdrawal failure and merge-winning-stop race.
- [ ] T015 [US4-S4] Cover duplicate stop, stale reply/late result and crash after accepted revocation with no resumed effect.
- [ ] T016 [US4-S1] [US4-S2] [US4-S3] [US4-S4] Implement versioned stop lifecycle in `factory/supervision/host_workflow.py`, `factory/supervision/admission.py` and actual `factory/workgraph/workflow.py` cancellation/landing paths; extend `factory/activities/merge_activities.py` only for required typed withdrawal/reconciliation evidence.
- [ ] T017 [US4-S1] [US4-S2] [US4-S3] [US4-S4] Run interpreter, queue and preservation tests plus all handoff gates; retain exact stopped/unknown/completed effect evidence in `specs/162-away-mode-has-one-owner-and-an-explicit-policy/artifacts/us4-stop.md`.

## Phase 4: User Story 7 - A deadline drains admitted stories without admitting more

- [ ] T018 [US7-S1] Add actual scheduler deadline-versus-admission tests in `tests/test_162_us7_deadline_drain.py`, including new downstream nodes in an existing epic.
- [ ] T019 [US7-S2] [US7-S3] Cover held/admitted work, restart, optional/no deadline, duplicate expiry and amendment after expiry without reopened admission.
- [ ] T020 [US7-S4] Cover explicit stop during drain and actual landing/attestation versus empty-floor, missing-packet and remainder outcomes.
- [ ] T021 [US7-S1] [US7-S2] [US7-S3] [US7-S4] Integrate deadline/drain/completion in `factory/supervision/host_workflow.py`, `factory/supervision/admission.py`, `factory/roadmap/workflow.py` and `factory/workgraph/workflow.py`; consume existing packet finalization/rollup evidence without rebuilding.
- [ ] T022 [US7-S1] [US7-S2] [US7-S3] [US7-S4] Run controlled-clock scheduler/replay/completion tests and all handoff gates; capture admitted/remainder sets in `specs/162-away-mode-has-one-owner-and-an-explicit-policy/artifacts/us7-drain.md`.

## Phase 5: User Story 10 - Fresh approval resumes the same batch's preserved remainder

- [ ] T023 [US10-S1] Add same-batch new-authority and exact remainder tests in `tests/test_162_us10_resume.py`, including already-completed landings and renewed/absent deadline.
- [ ] T024 [US10-S2] Cover retained consumed ladder/recovery/grant state and unanswered holds with typed fake 194/196 consumers; new run ids cannot mint more authority.
- [ ] T025 [US10-S3] Cover incomplete process stop, missing/corrupt retained work, changed verification inputs and incompatible base without destructive fallback.
- [ ] T026 [US10-S4] Exercise actual owner/interpreter concurrent resume/stop, duplicate requests, stale revisions and immutable closed-epic history.
- [ ] T027 [US10-S1] [US10-S2] [US10-S3] [US10-S4] Add `factory/supervision/continuation.py` and integrate versioned resume through `factory/supervision/host_workflow.py`, `factory/supervision/admission.py`, `factory/workgraph/workflow.py` and `factory/workgraph/models.py`, using current retained-work/readiness/ladder boundaries.
- [ ] T028 [US10-S1] [US10-S2] [US10-S3] [US10-S4] Run actual continuation/replay/preservation tests and all handoff gates; capture exact lineage and count evidence in `specs/202-batch-records-and-quiet-observation-have-durable-identity/artifacts/us10-resume.md`.

## Dependency and integration review

Use this spec's graph and exact declared prerequisite packages. Each task
remains assigned to one story. All common runtime-file writers are ordered
across packages; independent modules may run in parallel. The final activation
owner must prove its actual callers and registration, not just helper tests.
