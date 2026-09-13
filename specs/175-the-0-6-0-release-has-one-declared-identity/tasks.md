# Tasks: the 0.6.0 release has one declared identity

Read the complete trio and every plan trap. These stories create a package
candidate only. Do not push a tag, dispatch a release workflow, publish an
artifact, contact Docker, touch a provider/credential, alter a worker or change
the held dependency states.

## Phase 1: User Story 1 — Package identity and portable artifacts

- [ ] T001 [US1] (US1-S1, US1-S3) Add red tests proving
      `[project].version` is exactly 0.6.0 and every current-version package,
      CLI and skill surface derives installed metadata. Classify every retained
      0.5.0/0.6.0 literal as historical, mismatch or transition data.
- [ ] T002 [US1] (US1-S1, US1-S3) Change the project version and only generated
      root-version metadata that requires it. Convert assertions that mean
      “current” to metadata without rewriting valid old/new fixtures.
- [ ] T003 [US1] (US1-S2) Build wheel and source distribution into disposable
      directories; assert filename/METADATA version 0.6.0 and validate canonical
      skills, compatibility aliases and supported package data.
- [ ] T004 [US1] (US1-S2) Install the wheel with the checkout hidden and a
      disposable home; prove `ergane --version` and skill status report the
      installed release. Do not invoke Docker or treat packaged container
      resources as support evidence.
- [ ] T005 [US1] (US1-S1, US1-S2, US1-S3, US1-S4) Run focused
      version/distribution/install/skill suites and the full gate; record compact
      evidence, denied side effects and a diff below 65,536 bytes.

## Phase 2: User Story 2 — Notes, support boundary and onboarding

- [ ] T006 [US2] (US2-S1) Add failing structured release-note tests for the
      verified client-neutral operator/Codex path, portable skills, audit
      packets, resilience, compatibility and package upgrade entry points.
- [ ] T007 [US2] (US2-S2) Add failing support-boundary tests requiring explicit
      absence of Docker/container support, a 0.6.0 image and a Compose release
      asset, while identifying 178/179 as deferred future work.
- [ ] T008 [US2] (US2-S1, US2-S2) Create the public release-note index and
      `docs/releases/0.6.0.md` from the actual delta; point package Changelog
      metadata at the index without exposing private evidence.
- [ ] T009 [US2] (US2-S3, US2-S4) Reconcile only current version examples and
      release links; preserve README/onboarding commands and historical 0.5.0
      records, validate changed links/commands, and run a public secret/path and
      unsupported-claim scan.
- [ ] T010 [US2] (US2-S1, US2-S2, US2-S3, US2-S4) Run focused docs/onboarding
      regressions and the full gate; record a compact claim matrix and a diff
      below 65,536 bytes.

## Phase 3: User Story 3 — Package-only release graph

- [ ] T011 [US3] (US3-S1, US3-S2) Add failing executable-graph and captured-tag
      tests preserving tag/version refusal, artifact validation, PyPI OIDC
      isolation and ordinary-CI non-publication.
- [ ] T012 [US3] (US3-S3) Add a failing denylist over executable jobs,
      permissions, actions and shell commands proving no Docker, Buildx, QEMU,
      GHCR login/write, cosign, image push or Compose asset path is reachable.
- [ ] T013 [US3] (US3-S1, US3-S3) Remove the Docker preflight dependency and
      image/Compose publication chain while preserving the package build,
      validation and trusted PyPI publisher.
- [ ] T014 [US3] (US3-S1, US3-S2) Add the narrow post-package GitHub release
      job using the committed canonical notes and verified pushed tag; prove
      mismatch/non-tag refusal and prohibit release assets.
- [ ] T015 [US3] (US3-S1, US3-S2, US3-S3, US3-S4) Run focused release-path
      tests, local captured matching/mismatching tag rehearsals and the full
      gate; record reachability, denied side effects and a diff below 65,536
      bytes. Leave the exact landing SHA for the operator.

## Operator final package release after landing

- [ ] T016 Confirm 159, 161 and 167 plus every required continuation are landed;
      select the exact 175 landing SHA and verify all three stories there.
- [ ] T017 Rebuild wheel/source twice, compare identities and contents, install
      the wheel outside the checkout, validate skills and onboarding, and prove
      the release graph contains no Docker/GHCR/Compose publication path.
- [ ] T018 Reconcile findings and the release audit, then promote that exact
      buildout candidate to `main` through the normal operator path only if
      every non-container 0.6.0 prerequisite passes.
- [ ] T019 Create/push `v0.6.0` only from the exact promoted commit; observe
      PyPI and canonical GitHub release publication without an image or Compose
      asset, preserving exact payload evidence.
- [ ] T020 From a clean public install, verify registry metadata, CLI version,
      packaged skills, README/onboarding commands and audit-packet behavior;
      close the goal only after these post-publication checks pass.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-009, FR-010, FR-011]
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-006, FR-007, FR-008, FR-010, FR-011]
US3:
  depends_on: []
  depends_on_merged: [US2]
  implements: [FR-004, FR-005, FR-010, FR-011, FR-012]
```

T016–T020 are operator tasks and intentionally belong to no factory story.
