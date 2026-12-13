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
