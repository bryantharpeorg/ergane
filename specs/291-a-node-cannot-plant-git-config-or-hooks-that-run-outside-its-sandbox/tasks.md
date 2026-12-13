# Tasks: A node cannot plant git config or hooks that run outside its sandbox

Three independent stories. Each story's development command is in `plan.md`,
under its Refinement Record entry, and already carries the temp-folder recipe
(plan trap 3). Do not run `ergane`, `claude`, `codex` or `temporal` at any
point, not even `--help` (plan trap 2). Do not edit `docs/decisions.md` or
`.specify/memory/constitution.md` (plan trap 15), and edit no existing test
(plan trap 12). Anchors were read at `2a573a7d`; recheck each by symbol at your
base (plan trap 1). Each story ends at its development command, and the factory
runs the declared gates after you stop.

## Phase 1: User Story 1 - A node's sandboxes write only the git paths a commit needs

- [ ] T001 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] [US1-S6] Write the failing tests first in `tests/test_291_us1_a_nodes_sandboxes_write_only_the_git_paths_a_commit_needs.py`, as `plan.md`'s US1 design lists them: function-level and argv-level tests with no bwrap, and real-bwrap tests guarded as `tests/test_us3_boundary.py` guards its own, reusing that module's target, worktree and stub-agent helpers by import (plan traps 4 and 13). Run the development command on your unchanged base with `--tb=line`, and paste only its summary and failing test ids into `specs/291-a-node-cannot-plant-git-config-or-hooks-that-run-outside-its-sandbox/artifacts/us1-evidence.md` (plan trap 14).
- [ ] T002 [US1-S1] [US1-S4] [US1-S5] [US1-S6] (FR-001 to FR-003) In `factory/verify/gates.py`, add `GitLinkError` and `node_git_binds` next to `ordered_binds` as `plan.md` gives them, in the plan's order of checks, and delete `_resolve_target_git_dir` (plan traps 5, 6 and 7).
- [ ] T003 [US1-S1] [US1-S3] [US1-S4] (FR-004 to FR-006) In `BwrapGateExecutor._build_argv`, replace the "Git plumbing" block with the plan's call to `node_git_binds`, keeping its working-tree skip rule, and rewrite its comment. Change no `except` clause (plan trap 8).
- [ ] T004 [US1-S1] [US1-S2] [US1-S4] (FR-001, FR-004 to FR-006) In `factory/workgraph/adapter.py`'s `BwrapBackend._build_argv`, take `target_git_dir` and the git binds from `node_git_binds`, keep the working-tree line with its `(worktree.parent, home)` skip rule, extend `binds` with the git binds in place of the writable `.git` bind, delete `BwrapBackend._resolve_target_git_dir`, and import `node_git_binds` from `factory.verify.gates`. Rewrite the block's comment.
- [ ] T005 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] [US1-S6] Run the development command. Paste the green run's `pytest -q` summary and `git status --short` into `specs/291-a-node-cannot-plant-git-config-or-hooks-that-run-outside-its-sandbox/artifacts/us1-evidence.md`, keeping the file to about 4 KB (plan trap 14). Then stop.

## Phase 2: User Story 2 - The worker's git runs no planted fsmonitor or hook

- [ ] T006 [US2-S1] [US2-S2] [US2-S3] [US2-S4] [US2-S5] Write the failing tests first in `tests/test_291_us2_the_workers_git_runs_no_planted_fsmonitor_or_hook.py`, as `plan.md`'s US2 design lists them, with a control test that shows each plant live under plain git (plan trap 13). Run the development command on your unchanged base with `--tb=line`, and paste only its summary and failing test ids into `specs/291-a-node-cannot-plant-git-config-or-hooks-that-run-outside-its-sandbox/artifacts/us2-evidence.md` (plan trap 14).
- [ ] T007 [US2-S1] (FR-007) Write `factory/git_safety.py` exactly as `plan.md` gives it.
- [ ] T008 [US2-S2] [US2-S3] [US2-S4] [US2-S5] (FR-008) Add `safe_git_env()` as the last entry of the environment at each site in `plan.md`'s table: `factory/workgraph/worktree.py` (eight functions), `factory/workgraph/detector.py`, `factory/verify/diffcheck.py`, `factory/verify/worktree_snapshot.py`, `factory/verify/git_evidence.py` (which passes no environment today) and `factory/spec/refinement.py`. Change nothing else in each environment, and update each helper's docstring sentence about its environment where it has one (plan trap 10).
- [ ] T009 [US2-S1] [US2-S2] [US2-S3] [US2-S4] [US2-S5] Run the development command. Paste the green run's `pytest -q` summary and `git status --short` into `specs/291-a-node-cannot-plant-git-config-or-hooks-that-run-outside-its-sandbox/artifacts/us2-evidence.md` (plan trap 14). Then stop.

## Phase 3: User Story 3 - The operator scripts' git runs no planted fsmonitor or hook

- [ ] T010 [US3-S1] [US3-S2] [US3-S3] Write the failing tests first in `tests/test_291_us3_the_operator_scripts_git_runs_no_planted_fsmonitor_or_hook.py`, as `plan.md`'s US3 design lists them, loading each script the way its existing tests do, with the same control test as US2 (plan trap 13). Run the development command on your unchanged base with `--tb=line`, and paste only its summary and failing test ids into `specs/291-a-node-cannot-plant-git-config-or-hooks-that-run-outside-its-sandbox/artifacts/us3-evidence.md` (plan trap 14).
- [ ] T011 [US3-S1] [US3-S2] [US3-S3] (FR-009, FR-010) In `operator/session-brief.py`, `operator/wake.py`, `operator/act.py` and `operator/session-hook.py`, define `SAFE_GIT_ENV` as `plan.md` gives it, and pass the environment in the plan's table at each runner's one `subprocess.run`, with `SAFE_GIT_ENV` last. Add no import beyond the standard library and no shared module (plan traps 10 and 11).
- [ ] T012 [US3-S1] [US3-S2] [US3-S3] Run the development command. Paste the green run's `pytest -q` summary and `git status --short` into `specs/291-a-node-cannot-plant-git-config-or-hooks-that-run-outside-its-sandbox/artifacts/us3-evidence.md` (plan trap 14). Then stop.
