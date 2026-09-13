# Tasks: a wheel content check consumes the whole listing

Read the complete trio and every plan trap. This is a release-validation repair,
not a publication or release-candidate story. Do not change versioning,
dependencies, Docker, triggers, permissions, artifact scope or credentials.

## User Story 1 — A present wheel member cannot be reported missing

- [ ] T001 [US1] (US1-S1, US1-S2, FR-001, FR-003, FR-005) Add a dynamic
      regression at `_run_release_workflow_dry_run` whose controlled listing
      emits the exact member followed by enough output to expose early close.
      Add the same-seam missing-member control and prove both are red for the
      intended current behavior before implementing the repair.
- [ ] T002 [US1] (US1-S1, US1-S2, FR-001, FR-002, FR-003) Repair
      `_RELEASE_DRY_RUN_SCRIPT` so exact membership consumes the complete
      listing, a present member passes, and an absent member retains the named
      nonzero refusal. Do not ignore SIGPIPE or listing failures.
- [ ] T003 [US1] (US1-S3, FR-004, FR-006, FR-007) Apply the same minimal member
      check to `Validate wheel metadata and contents` in both release workflow
      files. Preserve all surrounding triggers, permissions, jobs, artifact
      scope, credentials and publication steps.
- [ ] T004 [US1] (US1-S4, FR-005, FR-006, FR-007) Run the focused dynamic
      controls and the complete `tests/test_release_path.py` module. Review the
      diff and prove only the owning test and two workflow files changed.
- [ ] T005 [US1] (US1-S4, FR-008) Run the repository's declared full test gate
      with no skip, retry or expected-failure waiver, record exact counts, and
      keep the assembled diff beneath the judge-input limit.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-007, FR-008]
```
