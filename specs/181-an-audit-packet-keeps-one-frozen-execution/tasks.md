# Tasks: an audit packet keeps one frozen execution

Read the complete trio and every plan trap. Work test-first with temporary
stores and synthetic identities. Do not inspect an operator account, contact a
provider or registry, change a live route, touch Docker, deploy a worker,
publish bytes or edit any factory-owned active worktree.

## User Story 1 — Workflow evidence names what ran and ended

- [ ] T001 [US1] (US1-S1, FR-001, FR-009, FR-010) Add a real workflow/activity
      regression that snapshots criteria, prepares a pinned target worktree and
      proves the exact spec bytes exist at the recorded 40-hex revision. Cover
      matching bytes plus absent, dirty/untracked and mismatching source copies;
      refuse before key issuance rather than recording a path or guessed base.
- [ ] T002 [US1] (US1-S2, FR-003, FR-010) Drive the real judge issuance and
      scoring boundary with a captured transport. Require the launch and every
      evaluation to agree on the actual HTTP backend, frozen effective route,
      invocation and scoring job without launching or claiming a CLI process.
- [ ] T003 [US1] (US1-S3, FR-002, FR-010, FR-011) Parameterize ordinary builder,
      question, kill, timeout, pre-agent, judge and landing-recovery teardown.
      Assert normalized outcomes and available bounded reasons reach the exact
      launch while revocation, attempt charging and judge retries are unchanged.
- [ ] T004 [US1] (US1-S4, FR-009, FR-011) Add Temporal replay and old-payload
      controls around the new source-provenance activity/result and route fields;
      old histories perform no current Git or registry lookup.
- [ ] T005 [US1] (FR-001, FR-002, FR-003, FR-009) Implement the bounded
      revision proof and thread its result, judge backend/route and launch ending
      through existing typed payloads. Run focused workflow, lifecycle, identity
      and judge-history tests, measure the assembled diff and run the full gate.

## User Story 2 — Redelivery cannot rewrite frozen ownership

- [ ] T006 [US2] (US2-S1, US2-S2, FR-004, FR-010) Add real SQLite controls for
      identical and conflicting `record_launch` redelivery. Change each frozen
      field individually, reopen the store and prove atomic refusal leaves every
      original identity, usage link and outcome intact.
- [ ] T007 [US2] (US2-S3, FR-005, FR-010) Add observation controls where one
      `source_id` is delivered identically, for another invocation/source and
      with null-to-known or known-to-different values. Require the explicitly
      allowed same-owner monotonic case and refuse every ownership/fact rewrite.
- [ ] T008 [US2] (US2-S4, FR-006, FR-009) Add key-issuance and Temporal payload
      round trips for new ordinal zero, later rungs and an absent legacy ordinal;
      require fallback only for explicit legacy absence.
- [ ] T009 [US2] (FR-004, FR-005, FR-006, FR-011) Implement immutable conflict
      handling, separate monotonic lifecycle updates and explicit ordinal
      absence. Run identity, lifecycle, usage-observation, payload-shape and
      activity regressions, measure the assembled diff and run the full gate.

## User Story 3 — Partial usage remains partial per dimension

- [ ] T010 [US3] (US3-S1, US3-S2, FR-007, FR-010) Add current gateway rows with
      identical non-null token values under partial and complete source status.
      Require known values in both, complete flags/totals only in the latter,
      and optional missing dimensions explicitly unavailable.
- [ ] T011 [US3] (US3-S3, FR-007, FR-011) Add partial and complete Codex
      corroboration beside gateway evidence. Require per-source completeness,
      no relabelling or summing and no complete token total from partial rows.
- [ ] T012 [US3] (US3-S4, FR-007, FR-009) Reopen populated schema-v2 stores,
      assert the existing legacy interpretation and exact unchanged database
      bytes, then cover mixed legacy/current rows without guessed joins.
- [ ] T013 [US3] (FR-007, FR-009, FR-011) Implement source-aware metric and
      derived-total completeness in the read-only projection. Run attestation
      usage/report/rollup regressions, measure the assembled diff and run the
      full gate.

## User Story 4 — A packet contains only its selected subject

- [ ] T014 [US4] (US4-S1, FR-008, FR-010) Add two target-qualified builder/judge
      launch sets whose distinct raw targets (`org/repo` and `org-repo`) collide
      after filename sanitization, with the same epic/node aliases, distinct
      invocation IDs and planted evaluation/usage markers. Export both packets
      and prove strict two-way report/manifest isolation plus relocated offline
      verification; sanitized equality must not qualify a launch.
- [ ] T015 [US4] (US4-S2, US4-S3, US4-S5, FR-008) Add a matching-alias evaluation with
      no selected launch and multiple real calls for one selected judge launch.
      Require explicit missing/unattributed evidence for the orphan and ordered
      inclusion of every selected call without alias fallback or deduplication.
      At the `show_subject` seam, also prove that one selected launch plus one
      foreign launch is not ambiguous, and that foreign launches with no
      selected launch raise typed no-subject rather than indexing an empty
      selected set. Absence, ambiguity, revision matching, returned launches and
      latest-launch selection must all use `selected_launches`, never the
      journal-wide launch collection.
- [ ] T016 [US4] (US4-S4, FR-011) Preserve unsafe-subject refusal, source
      containment, output-collision refusal, unrelated-usage exclusion,
      deterministic ZIP identity, revision selection and offline integrity.
- [ ] T017 [US4] (FR-008, FR-010, FR-011) Implement one target-qualified
      invocation join shared by `show_subject` and `export_packet`, with exact
      raw target comparison before filename sanitization; update fixtures to
      record judge launches. Run archive/CLI/rollup suites, measure the assembled
      diff and run the full gate.

## Operator qualification after all stories land

- [ ] T018 From a disposable exact landing snapshot, run all 12 shipped
      `tests/test_attestation_*.py` modules, the seven reserved final-head
      controls and the two-target evaluation-isolation probe. Record the exact
      landed SHA and distinguish product failures from stale harness failures.
- [ ] T019 Produce and independently verify the required 134/167 story/spec
      packets using deployed supported paths, then resolve only promoted
      findings whose exact controls pass. Preserve private evidence and every
      publication/account hold.
- [ ] T020 Keep 181 as a landed prerequisite of package-only spec 175. Do not
      add it to held 161: 161's named private pilot and account qualification
      remain a separate operator decision.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-009, FR-010, FR-011, FR-012, FR-013]
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-004, FR-005, FR-006, FR-009, FR-010, FR-011, FR-012, FR-013]
US3:
  depends_on: []
  depends_on_merged: [US2]
  implements: [FR-007, FR-009, FR-010, FR-011, FR-012, FR-013]
US4:
  depends_on: []
  depends_on_merged: [US3]
  implements: [FR-008, FR-010, FR-011, FR-012, FR-013]
```
