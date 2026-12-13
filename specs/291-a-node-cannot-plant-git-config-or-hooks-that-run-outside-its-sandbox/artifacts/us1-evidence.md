# US1 development evidence

Initial failing-first development command, unchanged implementation, `--tb=line`,
`env -u TERM` (inherited TERM=dumb fails an existing environment assertion).
IDs below are relative to the new US1 test module unless a module is named.

```text
test_exact_git_mounts_and_creation
test_refuses_bad_links[outside]
test_refuses_bad_links[backlink]
test_refuses_bad_links[commondir-inside]
test_refuses_bad_links[fake]
test_refuses_bad_links[other-target]
test_refuses_bad_links[common-commondir]
test_refuses_bad_links[worktree-config-content]
test_refuses_bad_links[worktree-config-symlink]
test_refuses_bad_links[worktree-config-fifo]
test_refuses_bad_links[missing-config]
test_refuses_bad_links[reftable]
test_refuses_bad_links[two-lines]
test_refuses_bad_links[no-prefix]
test_refuses_bad_links[non-utf8]
test_refuses_bad_links[nul]
test_refuses_bad_links[loop]
test_refuses_bad_links[symlink-dotgit]
test_refuses_bad_links[missing-commondir]
test_refuses_bad_links[packed-directory]
test_refuses_bad_links[gitdir-directory]
test_refuses_bad_links[dotgit-directory-file]
test_refuses_bad_links[symlink:config]
test_refuses_bad_links[symlink:packed-refs]
test_refuses_bad_links[symlink:hooks]
test_refuses_bad_links[symlink:hook]
test_refuses_bad_links[symlink:objects]
test_refuses_bad_links[symlink:refs]
test_refuses_bad_links[symlink:logs]
test_refuses_bad_links[symlink:gitdir]
test_refuses_bad_links[symlink:commondir]
test_refuses_bad_links[hardlink:config]
test_refuses_bad_links[hardlink:packed-refs]
test_refuses_bad_links[hardlink:hook]
test_refuses_bad_links[hardlink:gitdir]
test_refuses_bad_links[hardlink:commondir]
test_refuses_bad_links[hardlink:config.worktree]
test_refuses_bad_links[hardlink:.git]
test_fifo_refusal_cannot_hang[gitdir]
test_fifo_refusal_cannot_hang[commondir]
test_fifo_refusal_cannot_hang[.git]
test_fifo_refusal_cannot_hang[config]
test_relative_links_and_unchanged_nonlinked_cases
test_sweep_removes_only_links_and_logs_each
test_vanishing_link_does_not_stop_the_sweep
test_unreadable_folders_cannot_hide_links[logs]
test_unreadable_folders_cannot_hide_links[.]
test_walk_is_iterative_and_uses_bounded_descriptors[deep]
test_walk_is_iterative_and_uses_bounded_descriptors[wide]
test_lost_climb_logs_and_still_sweeps_next_root
test_swapped_directory_is_never_followed[listing]
test_swapped_directory_is_never_followed[lstat-chmod]
test_swapped_directory_is_never_followed[chmod-open]
test_deep_worktree_reflog_is_clean_before_salvage
test_both_argv_builders_use_the_shared_mounts
test_gate_refusal_is_never_started
test_agent_refuses_before_starting[backlink]
test_agent_refuses_before_starting[no-target]
test_agent_refuses_before_starting[other-target]
test_gate_post_run_sweep_reaches_a_link_planted_after_argv[true]
test_gate_post_run_sweep_reaches_a_link_planted_after_argv[exit
test_gate_post_run_sweep_reaches_a_link_planted_after_argv[sleep
test_host_agent_also_sweeps_after_run
test_attempt_finally_sweeps_on_error_or_cancellation[RuntimeError]
test_attempt_finally_sweeps_on_error_or_cancellation[CancelledError]
test_seeded_home_quiets_maintenance_beside_salvage_identity
test_invocation_carries_the_declaration[combined]
test_invocation_carries_the_declaration[separate]
test_real_agent_git_work_lands_and_plants_vanish
test_real_gate_plants_vanish
test_real_refs_survive_maintenance_and_explicit_packing
tests/test_us4_boundary.py::test_hanging_agent_is_killed_at_deadline_with_no_survivors
72 failed, 330 passed, 1 skipped in 51.62s
```

Retry regressions before the fix, same temp recipe, `--tb=line`,
`-k 'walk_is_iterative or link_replaced_by_a_regular_file'`:

```text
test_link_replaced_by_a_regular_file_is_left_alone
test_walk_is_iterative_and_uses_bounded_descriptors[deep]
================== 2 failed, 1 passed, 69 deselected in 0.53s ==================
```

After removing the depth cutoff and rechecking listed links:

```text
======================= 3 passed, 69 deselected in 0.48s =======================
```

Final plan development command, `env -u TERM`, worktree-local `UV_CACHE_DIR`;
all three new real-bwrap tests passed:

```text
======================= 403 passed, 1 skipped in 52.30s ========================
```

`git status --short` before the retry checkpoint:

```text
 M factory/verify/gates.py
 M specs/291-a-node-cannot-plant-git-config-or-hooks-that-run-outside-its-sandbox/artifacts/us1-evidence.md
 M tests/test_291_us1_a_nodes_sandboxes_cannot_change_the_targets_git_configuration.py
```

Declared gates and native output/hygiene measurement remain with the factory; no factory CLI was invoked.
