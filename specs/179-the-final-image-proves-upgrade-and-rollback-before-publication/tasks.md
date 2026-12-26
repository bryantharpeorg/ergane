# Tasks: the final image proves upgrade and rollback before publication

Read the full trio, constitution, specs 174/178 and the current release workflow
before implementation. Test first. Factory gates use parsers, disposable Git
fixtures and captured children only; no node may contact Docker, credentials,
providers, live services, Temporal or publication endpoints.

## Phase 1: User Story 1 — Qualification cannot publish

- [ ] T001 [US1] (US1-S1, US1-S5) Add failing workflow-input and mode-partition
      tests preserving `.github/workflows/test-release.yml` and the rehearsal
      job order while requiring explicit `publish-rehearsal` mode.
- [ ] T002 [US1] (US1-S2) Add a failing executable-job graph test covering
      permissions, conditions, needs, `uses` and `run`; prove qualification has
      no OIDC/package-write/login/publish/push/release/artifact-upload path.
- [ ] T003 [US1] (US1-S3, US1-S4) Add failing full-SHA, checkout equality, tree
      identity and clean-worktree preflight tests with Docker-contact sentinels.
- [ ] T004 [US1] (US1-S1, US1-S2, US1-S3, US1-S4, US1-S5) Implement the typed
      dispatch inputs, job conditions, read-only qualification job and exact-SHA
      preflight without renaming the trusted-publisher workflow.
- [ ] T005 [US1] Run focused workflow/release-path tests and the full gate; record
      a compact mode/reachability matrix in `evidence/us1.md`.

## Phase 2: User Story 2 — Prove the exact candidate starts

- [ ] T006 [US2] (US2-S1) Add failing hosted-runner ownership matrices for
      missing/spoofed run identity, invalid runner temp and pre-existing labeled
      residue; assert refusal precedes the first Docker child and has no force.
- [ ] T007 [US2] (US2-S2) Add failing artifact-plan tests for source, wheel,
      sdist, local image tag/digest, PATH, UID, home and CLI identity; include a
      denied push/login sentinel.
- [ ] T008 [US2] (US2-S3) Add captured generated-project/CLI tests proving the
      harness cannot substitute a hand-written Compose file and uses only
      synthetic local endpoints and job-owned roots.
- [ ] T009 [US2] (US2-S4, US2-S5) Add captured named-service, endpoint,
      in-engine nested-bwrap, controlled-crash, bounded-redaction and recovery
      ordering tests.
- [ ] T010 [US2] (US2-S1, US2-S2, US2-S3, US2-S4, US2-S5) Implement the pure
      lifecycle planner plus narrow captured-child/live entrypoint, exact
      run-labeled resource vocabulary and clean candidate sequence.
- [ ] T011 [US2] Run focused harness/container suites and the full gate; record a
      synthetic command/state matrix with no environment values in
      `evidence/us2.md`.

## Phase 3: User Story 3 — Upgrade, rollback and re-upgrade

- [ ] T012 [US3] (US3-S1) Add failing predecessor/candidate manifest tests for
      exact repository, immutable digest, missing/cross-repository/mutable input
      and before-state inventory.
- [ ] T013 [US3] (US3-S2, US3-S3) Add captured drained-upgrade tests requiring
      zero open epics, the public engine-upgrade CLI, candidate liveness before
      cleanup, exact predecessor retention and no unrelated image removal.
- [ ] T014 [US3] (US3-S4) Add rollback/re-upgrade state-machine tests requiring
      exact owned-snapshot restoration, predecessor liveness and return to the
      identical candidate digest.
- [ ] T015 [US3] (US3-S5) Add crash-point cleanup tests plus a bounded JSON schema
      retaining commands/statuses/digests/service states and excluding secrets,
      environments, host-private paths, unbounded logs and artifact upload.
- [ ] T016 [US3] (US3-S1, US3-S2, US3-S3, US3-S4, US3-S5) Implement the narrow
      predecessor, upgrade, rollback, re-upgrade, evidence and exact-label
      cleanup flow by reusing 174/178 boundaries rather than duplicating them.
- [ ] T017 [US3] Run focused lifecycle/release suites and the full gate; record
      the final synthetic state transition table in `evidence/us3.md`.

## Operator future-container candidate qualification after landing

- [ ] T018 Confirm 178 and the future release spec that explicitly restores
      container support are landed; select the exact full buildout candidate
      SHA and verify the manual workflow definition is present without changing
      main or creating a tag.
- [ ] T019 Dispatch only `container-qualification` mode on `ergane-buildout`
      with that SHA; do not run `publish-rehearsal` or any release workflow.
- [ ] T020 Observe the exact GitHub run to completion and reconcile its bounded
      JSON evidence, commit/tree, artifact version, image digests, lifecycle
      states and empty cleanup inventory into the release audit.
- [ ] T021 On any failure, preserve the run/evidence, keep promotion blocked and
      refine new immutable work; never rerun with a mutable branch, shared daemon,
      real credential, force flag or weakened check.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-014]
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-004, FR-005, FR-006, FR-007, FR-010, FR-012]
US3:
  depends_on: []
  depends_on_merged: [US2]
  implements: [FR-008, FR-009, FR-010, FR-011, FR-013]
```

T018–T021 are operator tasks and intentionally belong to no story slice. If any
story cannot keep code, tests and evidence under the refusal ceiling, split the
remaining work under new immutable story numbers before dispatch.
