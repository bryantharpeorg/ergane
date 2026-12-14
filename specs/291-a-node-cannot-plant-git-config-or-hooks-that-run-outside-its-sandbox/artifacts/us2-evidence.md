# US2 development evidence

Failing first: the declared US2 development command, with `--tb=line`, before production edits.

```text
FAILED tests/test_291_us2_the_workers_git_runs_no_planted_fsmonitor_or_hook.py::test_safe_git_env_is_exact_and_fresh
FAILED tests/test_291_us2_the_workers_git_runs_no_planted_fsmonitor_or_hook.py::test_prepare_inspect_and_salvage_run_no_plant
FAILED tests/test_291_us2_the_workers_git_runs_no_planted_fsmonitor_or_hook.py::test_verification_and_detector_run_no_plant[diffcheck]
FAILED tests/test_291_us2_the_workers_git_runs_no_planted_fsmonitor_or_hook.py::test_verification_and_detector_run_no_plant[worktree_snapshot]
FAILED tests/test_291_us2_the_workers_git_runs_no_planted_fsmonitor_or_hook.py::test_verification_and_detector_run_no_plant[detector]
FAILED tests/test_291_us2_the_workers_git_runs_no_planted_fsmonitor_or_hook.py::test_verification_and_detector_run_no_plant[git_evidence]
FAILED tests/test_291_us2_the_workers_git_runs_no_planted_fsmonitor_or_hook.py::test_every_git_subprocess_applies_safety_last[factory/workgraph/worktree.py]
FAILED tests/test_291_us2_the_workers_git_runs_no_planted_fsmonitor_or_hook.py::test_every_git_subprocess_applies_safety_last[factory/workgraph/detector.py]
FAILED tests/test_291_us2_the_workers_git_runs_no_planted_fsmonitor_or_hook.py::test_every_git_subprocess_applies_safety_last[factory/verify/diffcheck.py]
FAILED tests/test_291_us2_the_workers_git_runs_no_planted_fsmonitor_or_hook.py::test_every_git_subprocess_applies_safety_last[factory/verify/worktree_snapshot.py]
FAILED tests/test_291_us2_the_workers_git_runs_no_planted_fsmonitor_or_hook.py::test_every_git_subprocess_applies_safety_last[factory/verify/git_evidence.py]
FAILED tests/test_291_us2_the_workers_git_runs_no_planted_fsmonitor_or_hook.py::test_env_extra_preserves_allowlist_and_cannot_override_safety[_git]
FAILED tests/test_291_us2_the_workers_git_runs_no_planted_fsmonitor_or_hook.py::test_env_extra_preserves_allowlist_and_cannot_override_safety[_git_bytes]
FAILED tests/test_291_us2_the_workers_git_runs_no_planted_fsmonitor_or_hook.py::test_snapshot_index_entries_cannot_override_safety
FAILED tests/test_291_us2_the_workers_git_runs_no_planted_fsmonitor_or_hook.py::test_git_evidence_keeps_parent_environment_with_safety_last
FAILED tests/test_worktree_ownership.py::test_the_refusal_reads_exactly_as_the_operator_will_meet_it
FAILED tests/test_worktree_ownership.py::test_a_directory_outside_every_repository_is_an_answer_not_an_exception
FAILED tests/test_diffcheck.py::test_a_directory_git_cannot_read_is_not_a_clean_worktree
FAILED tests/test_diffcheck.py::test_a_read_node_needs_no_git_at_all
============= 19 failed, 263 passed, 1 warning in 97.97s (0:01:37) =============
```

The four preserved-test failures came from git discovering the containing checkout through the in-tree temp root. An ignored `.factory-tmp/pytest/.git` containing `gitdir: /dev/null` bounds discovery. Those four tests, rerun before production edits:

```text
============================== 4 passed in 0.12s ===============================
```

Green run: the declared US2 development command, with the same in-tree temp recipe and discovery boundary above.

```text
================== 282 passed, 1 warning in 96.75s (0:01:36) ===================
```

`git status --short` after the green run:

```text
 M factory/verify/diffcheck.py
 M factory/verify/git_evidence.py
 M factory/verify/worktree_snapshot.py
 M factory/workgraph/detector.py
 M factory/workgraph/worktree.py
 M specs/291-a-node-cannot-plant-git-config-or-hooks-that-run-outside-its-sandbox/artifacts/us2-evidence.md
?? factory/git_safety.py
```
