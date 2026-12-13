# US1 development evidence

Base: `cb7b663c97e1c3fabcca16af6cf2fdbb38f864e2`. The plan’s development command was run with `--tb=line`, before production edits.

```text
ImportError while importing test module '/home/tharpeboxadmin/code/ergane/.factory/worktrees/291-a-node-cannot-plant-git-config-or-hooks-that-run-outside-its-sandbox/us1/tests/test_291_us1_a_nodes_sandboxes_cannot_change_the_targets_git_configuration.py'.
E   ImportError: cannot import name 'GitLinkError' from 'factory.verify.gates' (/home/tharpeboxadmin/code/ergane/.factory/worktrees/291-a-node-cannot-plant-git-config-or-hooks-that-run-outside-its-sandbox/us1/factory/verify/gates.py)
ERROR tests/test_291_us1_a_nodes_sandboxes_cannot_change_the_targets_git_configuration.py
=============================== 1 error in 0.64s ===============================
```

The new test module cannot collect until the shared API exists. Full logs remain in ignored `.factory-tmp/`. No declared gates or factory CLI are run by this node.

The first complete development run exposed an existing environment-sensitive test: this shell exports `TERM=dumb`, while the unchanged Antigravity test expects only PATH and LANG.

```text
FAILED tests/test_config.py::test_antigravity_child_environment_is_the_home_and_passthrough_only
================== 1 failed, 397 passed, 1 skipped in 53.26s ===================
```

Reran the plan’s complete development command with `env -u TERM` prefixed; its TMPDIR and --basetemp remained the plan’s worktree-local paths. No test or production environment contract was changed to address this shell setting.

```text
======================= 398 passed, 1 skipped in 53.31s ========================
```

All 67 new US1 tests passed, including the three real-bwrap overlay tests (no new test skipped). Existing test modules are unedited. The linked-worktree operations, abort completion, configuration isolation and geometric-maintenance ref preservation ran inside real sandboxes.

`git status --short` before the handoff checkpoint:

```text
 M factory/verify/gates.py
 M factory/workgraph/adapter.py
?? specs/291-a-node-cannot-plant-git-config-or-hooks-that-run-outside-its-sandbox/artifacts/
?? tests/test_291_us1_a_nodes_sandboxes_cannot_change_the_targets_git_configuration.py
```

Citations were resolved by their named symbols; no missing symbol blocked this slice. Independent handoff gates, judge and merge-group checks remain the factory’s responsibility.

## US1-S7 retry

The strengthened regression requires both the 1,100-level and the over-PATH_MAX link to be removed and their complete paths logged, under a 64-descriptor limit. Before changing production code, the focused check with `--tb=line` reproduced the prior verdict:

```text
FAILED tests/test_291_us1_a_nodes_sandboxes_cannot_change_the_targets_git_configuration.py::test_sweep_is_iterative_and_uses_bounded_descriptors[deep]
================== 1 failed, 1 passed, 65 deselected in 0.51s ==================
```

Removed the path-length cutoff and its constant. Descent remains iterative through directory descriptors, with bounded open descriptors. Logging uses the lexical path without resolving or opening it.

Complete development command after the fix, with the same `env -u TERM` prefix:

```text
======================= 398 passed, 1 skipped in 53.24s ========================
```

`git status --short` before the retry checkpoint:

```text
 M factory/verify/gates.py
 M specs/291-a-node-cannot-plant-git-config-or-hooks-that-run-outside-its-sandbox/artifacts/us1-evidence.md
 M tests/test_291_us1_a_nodes_sandboxes_cannot_change_the_targets_git_configuration.py
```
