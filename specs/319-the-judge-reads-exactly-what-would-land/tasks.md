# Tasks: The judge reads exactly what would land

Two stories, one after the other: both change `factory/workgraph/worktree.py`,
`factory/verify/diffcheck.py` and `factory/verify/worktree_snapshot.py`. Each
one's development command is in `plan.md`, in the Refinement Record. Do not run
`ergane`, `temporal`, `claude` or `codex` at any point (plan trap 12). Each story ends
at its development command, and the factory runs the declared gates after you stop.

## Phase 1: User Story 1 - The judge is shown what the branch will carry

- [ ] T001 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] [US1-S6] [US1-S7] [US1-S8] Write the failing tests first in `tests/test_319_us1_the_patch_is_what_would_land.py`, one per scenario and named after it, with scenarios 1 and 4 parametrized over every case letter of scenario 1, as `plan.md`'s table builds them (plan traps 2, 13, 16, 17, 18 and 19). Run them on your unchanged base with `--tb=line`, and paste only the summary and the failing test ids into `specs/319-the-judge-reads-exactly-what-would-land/artifacts/us1-evidence.md`. Say which already pass on the base.
- [ ] T002 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] [US1-S8] (FR-001, FR-002, FR-003) In `factory/workgraph/worktree.py`, let `diff` compare the base with the tree that salvage would commit, built from a copy of the own index and read with the base's `.gitattributes`, and correct the docstring and the comment there (plan traps 1, 2, 14 and 19).
- [ ] T003 [US1-S6] [US1-S7] (FR-009) In `factory/workgraph/worktree.py`, add the function that names the marked files that would not land as they are on disk, and call it from `check_output` in `factory/verify/diffcheck.py` (plan traps 15 and 18). Correct the docstrings of `factory/git_safety.py` and `factory/verify/worktree_snapshot.py`, as the plan's point 4 says.
- [ ] T004 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] [US1-S6] [US1-S7] [US1-S8] Run US1's development command. Paste the `pytest -q` summary and `git status --short` into `specs/319-the-judge-reads-exactly-what-would-land/artifacts/us1-evidence.md`, keeping the file to about 3 KB. Then stop.

## Phase 2: User Story 2 - A file that is not UTF-8 is read like any other

- [ ] T005 [US2-S1] [US2-S2] [US2-S3] [US2-S4] [US2-S5] [US2-S6] [US2-S7] [US2-S8] [US2-S9] [US2-S10] (FR-008) Write the failing tests first in `tests/test_319_us2_a_file_that_is_not_utf8.py`, one per scenario and named after it (plan traps 5, 8 and 13). Run them on your unchanged base with `--tb=line`, and paste only the summary and the failing test ids into `specs/319-the-judge-reads-exactly-what-would-land/artifacts/us2-evidence.md`. Say which already pass on the base.
- [ ] T006 [US2-S5] (FR-005) In `factory/nested_repositories.py`, add `printable` (plan trap 3).
- [ ] T007 [US2-S1] [US2-S2] (FR-004, FR-005, FR-006) In `factory/verify/diffcheck.py`, let `_git` keep names without loss, and write the names and the rules down where `check_output` builds its record (plan traps 4 and 6).
- [ ] T008 [US2-S3] [US2-S7] [US2-S8] [US2-S9] (FR-004, FR-005, FR-006, FR-007) In `factory/workgraph/worktree.py`, decode the ordinary patch and `_git`'s output with escapes, leave the strict patch alone, and read the two `git worktree list` answers without loss.
- [ ] T009 [US2-S4] (FR-004, FR-005) In `factory/verify/worktree_snapshot.py`, decode `_git`'s output with escapes.
- [ ] T010 [US2-S5] (FR-005) In `factory/verify/git_evidence.py`, record the written form of each name.
- [ ] T011 [US2-S6] (FR-004, FR-005, FR-006) In `factory/workgraph/detector.py`, let `_git` keep names without loss, and write them down in the finding (plan trap 4).
- [ ] T012 [US2-S1] [US2-S2] [US2-S3] [US2-S4] [US2-S5] [US2-S6] [US2-S7] [US2-S8] [US2-S9] [US2-S10] Run US2's development command. Paste the `pytest -q` summary and `git status --short` into `specs/319-the-judge-reads-exactly-what-would-land/artifacts/us2-evidence.md`, keeping the file to about 3 KB. Then stop.
