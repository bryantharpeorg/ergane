# Tasks: The launcher test checks the bit git records

One story. The development command is in `plan.md`, under the story's
Refinement Record entry. Do not run `ergane` at any point. The story ends at its
development command, and the factory runs the declared gates after you stop.

## Phase 1: User Story 1 - The launcher test passes under the worker's umask

- [ ] T001 [US1-S1] Record `umask` and `stat -c %a operator/wake-current.sh`, and run the development command on your unchanged base. Paste all three into `specs/284-the-launcher-test-checks-the-bit-git-records/artifacts/us1-evidence.md` (plan traps 1 and 2).
- [ ] T002 [US1-S3] [US1-S4] In `tests/test_280_us3_the_brief_shows_the_wake.py`, replace the launcher test's exact-mode assertion with the owner-execute check and comment from the plan. Change nothing else (plan traps 3, 4 and 5).
- [ ] T003 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Run the development command and the plan's scratch-file mode check, and paste both results and `git status --short` into the evidence (plan trap 6). Then stop. The factory runs the declared gates on your worktree.
