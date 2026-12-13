# US3 development evidence

Failing first: prescribed development command with `--tb=line`, before changing any operator script.
Failure IDs are within `tests/test_291_us3_the_operator_scripts_git_runs_no_planted_fsmonitor_or_hook.py`.

```text
FAILED test_safe_git_env_is_exactly_the_declared_module_literal[session-brief]
FAILED test_safe_git_env_is_exactly_the_declared_module_literal[wake]
FAILED test_safe_git_env_is_exactly_the_declared_module_literal[act]
FAILED test_safe_git_env_is_exactly_the_declared_module_literal[session-hook]
FAILED test_git_runner_runs_no_plant[session-brief-status]
FAILED test_git_runner_runs_no_plant[session-brief-worktree]
FAILED test_git_runner_runs_no_plant[wake-status]
FAILED test_git_runner_runs_no_plant[wake-worktree]
FAILED test_git_runner_runs_no_plant[act-status]
FAILED test_git_runner_runs_no_plant[act-worktree]
FAILED test_git_runner_runs_no_plant[session-hook-status]
FAILED test_git_runner_runs_no_plant[session-hook-worktree]
FAILED test_every_command_gets_parent_environment_with_safety_last[session-brief-direct]
FAILED test_every_command_gets_parent_environment_with_safety_last[session-brief-env-script]
FAILED test_every_command_gets_parent_environment_with_safety_last[wake-direct]
FAILED test_every_command_gets_parent_environment_with_safety_last[wake-env-script]
FAILED test_every_command_gets_parent_environment_with_safety_last[act-direct]
FAILED test_every_command_gets_parent_environment_with_safety_last[act-env-script]
FAILED test_every_command_gets_parent_environment_with_safety_last[session-hook-direct]
FAILED test_every_command_gets_parent_environment_with_safety_last[session-hook-env-script]
FAILED test_act_extra_env_reaches_child_but_cannot_replace_any_safety_entry
======================= 21 failed, 440 passed in 57.09s ========================
```

Green: prescribed development command, with all seven preserved test modules unedited.

```text
======================== 461 passed in 62.61s (0:01:02) ========================
```

`git status --short` before checkpoint:

```text
 M operator/act.py
 M operator/session-brief.py
 M operator/session-hook.py
 M operator/wake.py
?? specs/291-a-node-cannot-plant-git-config-or-hooks-that-run-outside-its-sandbox/artifacts/
?? tests/test_291_us3_the_operator_scripts_git_runs_no_planted_fsmonitor_or_hook.py
```

The factory output-size check and complete declared gates were left to the factory.
