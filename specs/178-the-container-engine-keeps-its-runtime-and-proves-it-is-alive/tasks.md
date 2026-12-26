# Tasks: the container engine keeps its runtime and proves it is alive

Read the complete trio, constitution and current finding rows before
implementation. Test first. All factory evidence uses parser-only or captured
child seams; no gate may contact Docker, live services, credentials, providers,
Temporal or the active native worker.

## Phase 1: User Story 1 — Preserve the image runtime path

- [ ] T001 [US1] (US1-S1) Add failing reference/operational Compose parser controls with
      hostile host PATH, explicit empty env file and nonexistent Docker socket.
- [ ] T002 [US1] (US1-S2) Add retarget controls proving unrelated environment,
      mounts and 174 ownership bytes are unchanged.
- [ ] T003 [US1] (US1-S1, US1-S2) Remove host runtime defaults from generated
      services without changing owned image/version retargeting.
- [ ] T004 [US1] Run focused project/manifest/upgrade regressions and commit only
      compact synthetic resolved-JSON evidence.

## Phase 2: User Story 2 — Forward declared credential names

- [ ] T005 [US2] (US2-S1) Add custom configured credential-name matrices for
      gateway, direct, memory and optional integrations; assert strict name
      validation, exact forwarding and zero persisted values.
- [ ] T006 [US2] (US2-S2, US2-S3) Add required/optional absence controls for
      direct Compose and engine upgrade; required refusal precedes stop/create.
- [ ] T007 [US2] (US2-S1, US2-S2, US2-S3) Implement typed environment-name
      declarations in `factory/supervision/container_project.py` and the narrow
      config/upgrade adapters without accepting ambient credential-shaped names.
- [ ] T008 [US2] Run focused render/config/upgrade regressions and commit a
      compact synthetic name/absence matrix.

## Phase 3: User Story 3 — Separate endpoint views

- [ ] T009 [US3] (US3-S1) Add failing host/engine view tests for external
      gateway, direct, memory and Temporal endpoints, including loopback refusal
      and no guessed bridge address.
- [ ] T010 [US3] (US3-S2) Add managed same-project service-DNS tests that keep
      the host's published endpoint distinct.
- [ ] T011 [US3] (US3-S1, US3-S2) Implement one typed endpoint projection through
      existing control-plane and installed-container configuration boundaries.
- [ ] T012 [US3] Run focused control-plane/project regressions and record a
      compact synthetic endpoint matrix without host-private addresses.

## Phase 4: User Story 4 — Enforce selected-tier ownership

- [ ] T013 [US4] (US4-S1) Add captured active-native-tier conflict tests covering
      port, namespace, notifier, registry and landing ownership; refusal precedes
      every project/lifecycle write and has no force bypass.
- [ ] T014 [US4] (US4-S2, US4-S3) Add host CLI resolution tests proving installed
      container selection outranks stale `TEMPORAL_ADDRESS`, while native-only
      behavior remains compatible.
- [ ] T015 [US4] (US4-S1, US4-S2, US4-S3) Implement the narrow selected-tier
      preflight and connection resolution without stopping either tier.
- [ ] T016 [US4] Run focused install/connect/ownership regressions and record the
      refusal/selection matrix.

## Phase 5: User Story 5 — Match nested sandbox launch

- [ ] T017 [US5] (US5-S1) Add generated-project drift tests requiring
      `systempaths=unconfined` with the equals separator in every supported
      nested-bwrap variant and excluding the rejected colon form.
- [ ] T018 [US5] (US5-S2) Add a probe-versus-real-launch regression reproducing
      weak-probe success followed by `/proc` mount refusal.
- [ ] T019 [US5] (US5-S1, US5-S2) Make effective verification use the real launch
      shape and return a named remedy without changing host policy.
- [ ] T020 [US5] Run focused project/sandbox regressions and commit bounded
      synthetic launch evidence.

## Phase 6: User Story 6 — Record image identity

- [ ] T021 [US6] (US6-S1, US6-S2) Add supervisor/identity tests for full
      repository/tag, observed digest, unavailable digest and the current bare-
      version counterexample.
- [ ] T022 [US6] (US6-S3) Re-run all 166/174 predecessor, retention, cleanup and
      atomic-retarget controls.
- [ ] T023 [US6] (US6-S1, US6-S2, US6-S3) Implement the typed image-reference and
      observed-digest flow without deriving or fabricating identity from version.
- [ ] T024 [US6] Run focused supervisor/identity/upgrade regressions and commit
      bounded synthetic identity evidence.

## Phase 7: User Story 7 — Prove named-service liveness

- [ ] T025 [US7] (US7-S1, US7-S2) Add captured `compose ps --format json`
      matrices for starting, running, exited and absent services; terminal state
      ends readiness before the full wait bound.
- [ ] T026 [US7] (US7-S2, US7-S3) Add endpoint/service mismatch and failed in-
      engine verification controls; no message may call unknown/exited running.
- [ ] T027 [US7] (US7-S1, US7-S2, US7-S3, US7-S4) Implement service-state-aware
      readiness in `factory/supervision/container_engine.py` through the existing
      captured runner, preserving success and non-destructive retry behavior.
- [ ] T028 [US7] Run focused bring-up/readiness/onboarding regressions and record
      a compact service/endpoint/verification matrix.

## Phase 8: User Story 8 — Bound diagnostics and preserve guidance

- [ ] T029 [US8] (US8-S1) Add malformed, multi-row, timed-out and failed `ps`/log
      controls plus bounded redaction cases for credential-shaped text,
      environment/label material and huge output.
- [ ] T030 [US8] (US8-S1) Implement bounded structured diagnostics through the
      captured runner; unavailable or malformed evidence remains non-successful.
- [ ] T031 [US8] (US8-S2) Reconcile `docs/container.md` and `docs/cli/engine.md`,
      preserve README/onboarding commands and state the gateway, subscription
      and final-image qualification boundaries.
- [ ] T032 [US8] Run focused diagnostics/docs regressions and the full gate;
      record the final diff bound and public secret/path sweep.

## Operator qualification after future scheduling and landing

- [ ] T033 Select an exact final candidate and a uniquely owned isolated
      container environment; inventory ownership before any lifecycle action.
- [ ] T034 Build/inspect the candidate image, prove image PATH and identity,
      perform clean install, nested-bwrap launch and controlled crash diagnosis.
- [ ] T035 With the candidate drained, upgrade from the released predecessor,
      verify retained rollback image, roll back, verify again, then re-upgrade;
      record exact image digests and leave unrelated services/artifacts alone.
- [ ] T036 Reconcile only the finding keys this spec names when their exact
      mechanisms have sufficient evidence. Do not bulk-close the remaining
      container ledger or treat source matches as new runtime occurrences.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-011, FR-013]
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-002, FR-003, FR-011, FR-013]
US3:
  depends_on: []
  depends_on_merged: [US2]
  implements: [FR-004, FR-013]
US4:
  depends_on: []
  depends_on_merged: [US3]
  implements: [FR-005, FR-006, FR-013]
US5:
  depends_on: []
  depends_on_merged: [US4]
  implements: [FR-007, FR-013]
US6:
  depends_on: []
  depends_on_merged: [US5]
  implements: [FR-008, FR-011, FR-013]
US7:
  depends_on: []
  depends_on_merged: [US6]
  implements: [FR-009, FR-011, FR-013]
US8:
  depends_on: []
  depends_on_merged: [US7]
  implements: [FR-010, FR-012, FR-013]
```

If one story cannot keep its implementation, tests and evidence below 64 KiB,
split the remaining work under new immutable story numbers before dispatch.
