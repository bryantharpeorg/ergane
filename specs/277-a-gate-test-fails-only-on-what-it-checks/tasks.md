# Tasks: A gate test fails only on what it checks

Three independent stories. The development commands are in
`plan.md`, under each story's Refinement Record entry. A slice names only the
files its own story writes. Do not run `ergane` at any point (plan trap
7). Each story ends at its development command, and the factory runs the
declared gates after you stop.

## Phase 1: User Story 1 - test_251 passes correct work, whatever the timings' age or the index's state

- [ ] T001 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S6] Write the failing tests first, at the end of `tests/test_251_balanced_shards.py`, as the plan's US1 design names them. Run them on your unchanged base. Paste the failure into `specs/277-a-gate-test-fails-only-on-what-it-checks/artifacts/us1-evidence.md`.
- [ ] T002 [US1-S1] [US1-S3] In `tests/test_251_balanced_shards.py`, add `HOSTED_COVERAGE_FLOOR`, `HostedCoverageWarning` and `_flag_hosted_coverage` beside the budget flag. Use the exact text in the plan's US1 design.
- [ ] T003 [US1-S1] [US1-S4] In `_committed_plans`, replace the coverage assertion with the two lines in the plan's US1 design. Change nothing else in the function (plan trap 4).
- [ ] T004 [US1-S5] [US1-S6] Move the scratch copy into `_copy_current_source` and leave out a name the tree no longer has, as the plan's US1 design shows, and add its test. Keep the extra-spec test's `-k` subprocess exiting 0 with the new tests present (plan trap 5). If you move the scratch-copy steps into a helper, keep what that test asserts and prints.
- [ ] T005 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] [US1-S6] Run the story's development command from the plan. Paste the passing run into `specs/277-a-gate-test-fails-only-on-what-it-checks/artifacts/us1-evidence.md`, including the `HostedCoverageWarning` line, and confirm with `git status` that you created no new test module (plan trap 2). Then stop. The factory runs the declared gates on your worktree.

## Phase 2: User Story 2 - test_234 interrupts its run only from the control, however busy the host

- [ ] T006 [US2-S2] Write the failing test first, `test_a_backstop_that_ends_the_run_before_the_control_says_so`, at the end of `tests/test_234_partition_result_capacity.py`, as the plan's US2 design names it. Run it on your unchanged base. Paste the failure into `specs/277-a-gate-test-fails-only-on-what-it-checks/artifacts/us2-evidence.md`.
- [ ] T007 [US2-S1] Add `INTERRUPTED_BACKSTOP_SECONDS`, and pass it from `_run_non_success` in place of the 120 second deadline, with a `backstop_seconds` keyword (plan traps 8 and 9).
- [ ] T008 [US2-S1] [US2-S2] [US2-S3] Add `_require_control_entered`, and call it in the large-results test before it reads the control's outcome and at the top of `_assert_interrupted_entry`. Change no other assertion.
- [ ] T009 [US2-S1] [US2-S2] [US2-S3] [US2-S4] Run US2's development command from the plan. Paste the passing run into `specs/277-a-gate-test-fails-only-on-what-it-checks/artifacts/us2-evidence.md`. Then stop. The factory runs the declared gates on your worktree.

## Phase 3: User Story 3 - The release path reads the wheel's name without racing its own pipe

- [ ] T010 [US3-S1] [US3-S2] [US3-S3] [US3-S4] Write the failing tests first in `tests/test_release_path.py`: the `metadata_producer` seam, `_write_long_metadata_producer`, and the four tests the plan's US3 design names. Run them on your unchanged base, and paste the failure into `specs/277-a-gate-test-fails-only-on-what-it-checks/artifacts/us3-evidence.md`.
- [ ] T011 [US3-S1] [US3-S2] [US3-S3] [US3-S4] Replace the name read in `_RELEASE_DRY_RUN_SCRIPT` with the plan's block, in the mirror's style.
- [ ] T012 [US3-S4] [US3-S5] Replace the name read in `.github/workflows/release.yml`'s `Validate wheel and source distribution` step with the plan's block. Change nothing else in the file (plan traps 10 and 11).
- [ ] T013 [US3-S1] [US3-S2] [US3-S3] [US3-S4] [US3-S5] Run US3's development command from the plan. Paste the passing run into `specs/277-a-gate-test-fails-only-on-what-it-checks/artifacts/us3-evidence.md`. Then stop. The factory runs the declared gates on your worktree.
