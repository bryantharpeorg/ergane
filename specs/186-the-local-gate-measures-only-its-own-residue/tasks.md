# Tasks: the local gate measures only its own residue

## User Story 1 - A lookalike Git marker is not a repository

- [ ] T001 [US1-S1] Add a failing production-path status regression for a
  corpus below an empty invalid `.git` directory; require successful,
  read-only attestation-only output.
- [ ] T002 [US1-S2] Add a control with an invalid nearer marker below a valid
  outer repository and require discovery to continue to the valid ancestor.
- [ ] T003 [US1-S3] Preserve ordinary-checkout and linked-worktree discovery,
  including declared landing branch and no-fetch observed evidence.
- [ ] T004 [US1-S1] Make status repository discovery accept only candidates
  Git recognizes, without writes, fetches or runtime-store creation.
- [ ] T005 [US1-S4] Preserve the conservative visible basis when branch or
  landing-head evidence cannot be read from a valid repository.

## User Story 2 - A closing-step check measures only new residue

- [ ] T006 [US2-S1] Seed a pre-existing Ergane-named directory containing
  `specs/` under a controlled temp root and add a failing control proving the
  current global-absence assertion rejects unrelated state.
- [ ] T007 [US2-S1] Snapshot relevant path identities before the closing-step
  seam and assert only on new survivors afterward; leave all pre-existing paths
  untouched.
- [ ] T008 [US2-S2] Add a new-survivor negative control whose failure names the
  exact leaked path.
- [ ] T009 [US2-S3] Add the equal-count replacement control so a disappearing
  old path cannot mask a different new survivor.
- [ ] T010 [US2-S4] Preserve the existing no-schedule, no-registration and
  byte-identical registry assertions.

## Verification

- [ ] T011 Run both focused modules and their existing controls.
- [ ] T012 With historical Ergane temp directories preserved, run the exact
  complete `uv run pytest -q` gate to exit code 0 and retain its final summary.
- [ ] T013 Require normal pull-request head and native merge-group success on
  the exact candidate before resolving the finding.
