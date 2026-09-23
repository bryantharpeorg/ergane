# Tasks: Actual builder and scorer readiness

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Test first and complete the declared handoff gates for every story.
No live deployment or external account/service changes are authorized by tests.

## Phase 1: User Story 4 - The builder checks its actual execution environment

- [ ] T001 [US4-S1] Add direct-build/roadmap snapshot equivalence and existing-preflight preservation cases in `tests/test_195_us4_builder_boundary.py`, retaining 198 record enforcement.
- [ ] T002 [US4-S2] Exercise the actual builder activity with distinct hosts, drift and a rejecting fake adapter; prove mismatches refuse before launch and valid fixtures reach the adapter once.
- [ ] T003 [US4-S3] Exercise real workflow exception/teardown handling for readiness refusals after key/owner admission, retained fences, attribution and zero ordinary failed-attempt/recovery charges.
- [ ] T004 [US4-S4] Add legacy/new payload, deterministic replay, changed-worker redelivery and boot-identity fixtures.
- [ ] T005 [US4-S1] [US4-S2] Wire common preflight/snapshots through `factory/cli/nouns/build.py`, `factory/activities/roadmap_activities.py` and `factory/workgraph/preflight.py`; add actual worker boot provider in `factory/supervision/worker_readiness.py` and `factory/worker.py`.
- [ ] T006 [US4-S2] [US4-S3] [US4-S4] Wire receipt checks before the builder adapter in `factory/activities/agent_activities.py`, carry additive snapshot fields through `factory/workgraph/models.py` and `factory/workgraph/workflow.py`, and preserve existing launch-refusal/cleanup semantics.
- [ ] T007 [US4-S1] [US4-S2] [US4-S3] [US4-S4] Run focused caller/workflow/registration tests and complete handoff gates; capture replay/caller evidence in `specs/195-a-launch-proves-its-runtime-policy-and-capabilities/artifacts/us4-builder.md`.

## Phase 2: User Story 5 - Scoring checks its own contract and reports unavailability honestly

- [ ] T008 [US5-S1] Add actual gateway/subscription scoring boundary cases in `tests/test_195_us5_scorer_boundary.py`, with exact job/candidate/delivery checks and fake providers.
- [ ] T009 [US5-S2] Cover inactive legacy behavior, typed readiness unavailability and refusal to activate without pending-review handling; use an explicit fake consumer for the future 194 contract.
- [ ] T010 [US5-S3] Cover cancellation/cleanup, owner fences, duplicate delivery and legacy replay through the real caller seams. Bound every wait in the cancellation fixture so a pre-provider refusal fails promptly with observed workflow state while retaining teardown and receipt assertions.
- [ ] T011 [US5-S1] [US5-S2] [US5-S3] Extend `RunJudgeInput` and guard both backends in `factory/activities/verify_activities.py`; propagate the exact binding and versioned activation gate through `factory/workgraph/workflow.py` without adding retries or provider fallback.
- [ ] T012 [US5-S1] [US5-S2] [US5-S3] Run the bounded cancellation fixture first, including a negative pre-provider refusal control, then focused scorer, credential cleanup and replay tests plus complete handoff gates; capture exact output, candidate size and the remaining 194 activation prerequisite in `specs/195-a-launch-proves-its-runtime-policy-and-capabilities/artifacts/us5-scorer.md`.

## Phase 3: User Story 6 - Receipt readback preserves exact provenance without mutation

- [ ] T013 [US6-S1] Add text/JSON readback, missing table, redaction, malformed receipt and cross-target selection fixtures in `tests/test_195_us6_receipt_readback.py` using temporary stores; prove no writes during reads.
- [ ] T014 [US6-S1] Extend `show_subject` in `factory/attestation/archive.py`, the receipt projection/renderer in `factory/supervision/readiness_receipt.py`, the noun in `factory/cli/nouns/attestation.py` and `docs/attestation-packets.md`; preserve default JSON and read-only exact-target selection, adding explicit text formatting to the same show verb.
- [ ] T015 [US6-S1] Run focused archive/CLI/readback tests plus complete handoff gates; capture exact output, negative controls and candidate size in `specs/195-a-launch-proves-its-runtime-policy-and-capabilities/artifacts/us6-receipt-readback.md`.

## Phase 4: User Story 7 - Builder receipts bind the real Temporal activity execution

- [ ] T016 [US7-S1] [US7-S2] Reproduce the builder refusal with Temporal Python SDK 1.31's concrete `activity.Info` contract, including `workflow_run_id`, absent `run_id`, and missing real workflow-run provenance; prove the adapter does not start on missing provenance.
- [ ] T017 [US7-S3] [US7-S4] Add satisfied, mismatch, cancellation and redelivery caller regressions that fail on the nonexistent alias, record exact execution/delivery identity, preserve teardown/no-retry behavior and retain the explicit non-activity fallback.
- [ ] T018 [US7-S1] [US7-S2] Correct only the execution-identity seam in `factory/activities/agent_activities.py`; preserve receipt schema, routing, key ownership, retry classification and every landed US4 boundary.
- [ ] T019 [US7-S1] [US7-S2] [US7-S3] [US7-S4] Run focused readiness/workflow tests and complete declared handoff gates; capture concrete SDK shape, exact receipt identity, negative controls and candidate size in `specs/195-a-launch-proves-its-runtime-policy-and-capabilities/artifacts/us7-activity-execution.md`.

## Phase 5: User Story 8 - Builder tool identities cross the JSON boundary without losing provenance

- [ ] T020 [US8-S1] [US8-S2] Add real `Path`, exact primitive projection, single-probe, missing/replaced/disappearing tool, and unsupported-type negative controls in `tests/test_195_us8_executable_identity.py`.
- [ ] T021 [US8-S3] Add an actual `run_agent_attempt` satisfied-path regression with non-null requirements, concrete execution identity, fake adapter and mutation/control proving raw `Path` encoding fails.
- [ ] T022 [US8-S1] [US8-S2] [US8-S3] [US8-S4] Implement the narrow single-observation projection in `factory/supervision/worker_readiness.py`; preserve all US4/US7 mismatch, cleanup, redelivery and legacy behavior.
- [ ] T023 [US8-S1] [US8-S2] [US8-S3] [US8-S4] Run focused and full gates, record exact candidate size and negative-control evidence in `specs/195-a-launch-proves-its-runtime-policy-and-capabilities/artifacts/us8-executable-identity.md`, and prove no provider/model call is made by the regression.

## Phase 6: User Story 9 - A versioned builder records a scalar deployment identity

- [ ] T024 [US9-S1] [US9-S2] Reproduce the exact versioned `WorkerDeploymentVersion` receipt refusal and test its supported canonical string, unversioned unavailability and malformed/unsupported-value refusals without a generic conversion fallback.
- [ ] T025 [US9-S1] [US9-S3] Exercise `run_agent_attempt` with non-null frozen requirements, concrete versioned boot and executable identity, actual receipt validation, fake external effects and a fake adapter; prove one persisted valid receipt and exactly one adapter call. Mutate the projection to pass the raw typed object and require this regression to fail before success.
- [ ] T026 [US9-S1] [US9-S2] [US9-S3] [US9-S4] Correct the frozen boot/projection seam in `factory/worker.py` and the narrow caller only if needed. Preserve typed SDK registration, receipt schema, US4/US7/US8 mismatch/provenance/cleanup, owner fences, redelivery and no-retry behavior.
- [ ] T027 [US9-S1] [US9-S2] [US9-S3] [US9-S4] Run focused versioning/readiness/activity controls and full handoff gates; record exact candidate size, canonical identity, failing mutation, absence of provider/model calls and the remaining US5/US6/205-US3 boundary in `specs/195-a-launch-proves-its-runtime-policy-and-capabilities/artifacts/us9-deployment-identity.md`.

## Dependency and integration review

Use this spec's graph and exact declared prerequisite packages. Each task
remains assigned to one story. All common runtime-file writers are ordered
across packages; independent modules may run in parallel. The final activation
owner must prove its actual callers and registration, not just helper tests.
