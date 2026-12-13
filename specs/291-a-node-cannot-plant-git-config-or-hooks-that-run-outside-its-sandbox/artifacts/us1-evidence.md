# US1 development evidence

Base: `cb7b663c97e1c3fabcca16af6cf2fdbb38f864e2`. The plan’s development command was run with `--tb=line`, before production edits.

```text
ERROR tests/test_291_us1_a_nodes_sandboxes_cannot_change_the_targets_git_configuration.py
=============================== 1 error in 0.64s ===============================
```

Collection failed because `GitLinkError` did not exist. Full logs remain in ignored `.factory-tmp/`. This node runs no declared gates or factory CLI.

The first complete development run exposed an existing environment-sensitive test: this shell exports `TERM=dumb`, while the unchanged Antigravity test expects only PATH and LANG.

```text
FAILED tests/test_config.py::test_antigravity_child_environment_is_the_home_and_passthrough_only
================== 1 failed, 397 passed, 1 skipped in 53.26s ===================
```

Reran the plan’s complete development command with `env -u TERM` prefixed; its TMPDIR and --basetemp remained the plan’s worktree-local paths. No test or production environment contract was changed to address this shell setting.

```text
======================= 398 passed, 1 skipped in 53.31s ========================
```

All 67 new tests passed, including all three real-bwrap overlay tests. Existing test modules are unedited.

`git status --short` before the handoff checkpoint:

```text
 M factory/verify/gates.py
 M factory/workgraph/adapter.py
?? specs/291-a-node-cannot-plant-git-config-or-hooks-that-run-outside-its-sandbox/artifacts/
?? tests/test_291_us1_a_nodes_sandboxes_cannot_change_the_targets_git_configuration.py
```

Citations were resolved by symbol. Independent gates and judgment remain the factory’s responsibility.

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

## Latest gate retry

The saved gate log shows the forge-outage test recorded two escalation pages instead of one. Its isolated rerun passed:

```text
============================== 1 passed in 1.22s ===============================
```

The whole `tests/test_256_us1_landing_rides_out_a_forge_outage.py` module also passed:

```text
============================== 17 passed in 3.72s ==============================
```

The first development rerun hit the existing timeout test's empty signal-record assertion:

```text
FAILED tests/test_us4_boundary.py::test_hanging_agent_is_killed_at_deadline_with_no_survivors
================== 1 failed, 397 passed, 1 skipped in 53.21s ===================
```

That test passed alone, without edits:

```text
============================== 1 passed in 3.32s ===============================
```

The complete development command then passed, with `env -u TERM` as above. All 67 US1 tests ran, including the real sandboxes. No production or test changes were needed in this retry:

```text
======================= 398 passed, 1 skipped in 53.37s ========================
```

`git status --short` before the evidence checkpoint:

```text
 M specs/291-a-node-cannot-plant-git-config-or-hooks-that-run-outside-its-sandbox/artifacts/us1-evidence.md
```
