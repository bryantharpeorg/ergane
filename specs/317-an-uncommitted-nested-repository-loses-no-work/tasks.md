# Tasks: An uncommitted nested repository loses no work

One story. Its development command is in `plan.md`, in the Refinement Record.
Do not run `ergane`, `claude` or `codex` at any point (plan trap 12). The story
ends at the development command, and the factory runs the declared gates after you
stop.

## Phase 1: User Story 1 - A folder made by `git init` costs a story nothing

- [ ] T001 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] [US1-S6] [US1-S7] [US1-S8] [US1-S9] [US1-S10] Write the failing tests first in `tests/test_317_us1_an_uncommitted_nested_repository_is_saved.py`: one per scenario over real worktrees made with `worktree.ensure`, named after the scenario, with scenario 2 parametrized over every row of `plan.md`'s layout table (plan traps 8, 10 and 13). Run the development command on your unchanged base with `--tb=line`, and paste only its summary and failing test ids into `specs/317-an-uncommitted-nested-repository-loses-no-work/artifacts/us1-evidence.md`. The rows and scenarios that already hold today pass on the base; say which.
- [ ] T002 [US1-S1] [US1-S2] [US1-S3] [US1-S8] [US1-S10] (FR-001, FR-002, FR-006, FR-008) Add `factory/nested_repositories.py` with the one rule and its two operations, open and expand, as `plan.md` gives them. It takes the caller's git helper, by the one contract the plan states, and starts no process of its own (plan traps 1 to 4, 14 and 15).
- [ ] T003 [US1-S1] [US1-S2] [US1-S3] [US1-S7] [US1-S9] (FR-003, FR-006, FR-007) In `factory/workgraph/worktree.py`'s `_stage_everything`, open the folders in the index it was given before the existing work, and take out any placeholder that is left, also when git refuses the tree (plan traps 4, 5, 7 and 15). Change nothing else about how a nested repository with a commit is staged.
- [ ] T004 [US1-S2] [US1-S6] [US1-S9] (FR-003, FR-007) Do the same in `factory/verify/worktree_snapshot.py`'s `snapshot_tree`, in its temporary index, reading paths as bytes and keeping the refusal's words (plan traps 1, 3 and 7).
- [ ] T005 [US1-S1] [US1-S5] [US1-S10] (FR-004, FR-005) In `factory/workgraph/worktree.py`'s `_is_dirty`, answer true when any opened folder has a path beneath it, whatever `git status` says, and do not count one that holds nothing to record. Ask on a temporary copy of the index (plan trap 8).
- [ ] T006 [US1-S4] [US1-S5] [US1-S10] (FR-004, FR-005) In `factory/verify/diffcheck.py`'s `_changed_paths`, once `git status` has answered, add the paths beneath every opened folder whether or not status named it, and drop only the folder's slash-ended entry (plan trap 8).
- [ ] T007 [US1-S7] Rewrite the docstrings `plan.md` names in `factory/workgraph/worktree.py`, `factory/verify/worktree_snapshot.py` and `factory/verify/diffcheck.py` to state the rule.
- [ ] T008 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] [US1-S6] [US1-S7] [US1-S8] [US1-S9] [US1-S10] Run the development command. Paste the green run's `pytest -q` summary and `git status --short` into `specs/317-an-uncommitted-nested-repository-loses-no-work/artifacts/us1-evidence.md`, keeping the file to about 4 KB. Then stop.
