# US1 development evidence

Command (append `--tb=line` for the unchanged-base run):

```bash
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_317_us1_an_uncommitted_nested_repository_is_saved.py tests/test_nested_repository_filter.py tests/test_a_gate_that_writes_does_not_pass.py tests/test_291_us2_the_workers_git_runs_no_planted_fsmonitor_or_hook.py tests/test_diffcheck.py tests/test_286_us9_a_node_cannot_change_operator_bounds.py tests/test_worktree.py tests/test_attestation_git_evidence.py tests/test_final_sweep.py
```

Prior attempt, unchanged-base run (retained evidence). Failing IDs share prefix
`tests/test_317_us1_an_uncommitted_nested_repository_is_saved.py::` unless another module is named.

```text
FAILED test_us1_s1_salvage_saves_files_and_is_idempotent
FAILED test_us1_s2_patch_snapshot_and_salvage_agree[files]
FAILED test_us1_s2_patch_snapshot_and_salvage_agree[empty]
FAILED test_us1_s2_patch_snapshot_and_salvage_agree[ignored-only]
FAILED test_us1_s2_patch_snapshot_and_salvage_agree[recursive-unborn]
FAILED test_us1_s2_patch_snapshot_and_salvage_agree[recursive-committed]
FAILED test_us1_s2_patch_snapshot_and_salvage_agree[info-exclude]
FAILED test_us1_s2_patch_snapshot_and_salvage_agree[invalid-config]
FAILED test_us1_s2_patch_snapshot_and_salvage_agree[unborn-head]
FAILED test_us1_s2_patch_snapshot_and_salvage_agree[byte-paths]
FAILED test_us1_s2_patch_snapshot_and_salvage_agree[branch-files]
FAILED test_us1_s2_patch_snapshot_and_salvage_agree[previous-gitlink]
FAILED test_us1_s2_patch_snapshot_and_salvage_agree[tracked-folder]
FAILED test_us1_s2_patch_snapshot_and_salvage_agree[replaced-file]
FAILED test_us1_s2_patch_snapshot_and_salvage_agree[replaced-symlink]
FAILED test_us1_s2_patch_snapshot_and_salvage_agree[replaced-then-committed]
FAILED test_us1_s3_branch_files_remain_visible_after_nested_commit
FAILED test_us1_s4_output_rules_see_each_file[operator]
FAILED test_us1_s4_output_rules_see_each_file[nested]
FAILED test_us1_s5_empty_repository_is_no_work[empty]
FAILED test_us1_s5_empty_repository_is_no_work[ignored-only]
FAILED test_us1_s6_gates_and_attempt_evidence_read_nested_files
FAILED test_us1_s8_nested_configuration_never_runs_and_excludes_nothing
FAILED test_us1_s9_refusal_preserves_words_and_never_leaves_invented_entries
FAILED test_us1_s10_invisible_replacement_is_named_and_survives_remove[index-link]
FAILED test_us1_s10_invisible_replacement_is_named_and_survives_remove[base-link]
FAILED test_us1_s10_invisible_replacement_is_named_and_survives_remove[file]
FAILED tests/test_diffcheck.py::test_a_directory_git_cannot_read_is_not_a_clean_worktree
FAILED tests/test_diffcheck.py::test_a_read_node_needs_no_git_at_all - Assert...
======================= 29 failed, 1179 passed in 9.60s ========================
```

The prior base run passed the committed layout row and scenario 7.
Two existing diffcheck tests also failed: git discovers the enclosing repository
when their non-repository fixtures live under the prescribed in-worktree basetemp.

The final run used this ignored test-only discovery barrier so non-repository
fixtures cannot discover the enclosing checkout (no source or test altered):

```bash
printf 'gitdir: /nonexistent-ergane-317-test-barrier\n' > .factory-tmp/pytest/.git
```

Attempt 4: development command above, without `--tb=line`. Output:

```text
============================ 1213 passed in 11.44s =============================
```

Attempt 4: run the new story tests before the findings module and the reported
lifecycle failure, in one process with empty `HOME` and the gate's git identity
(no manifest `caches` declared), to check for state leaking from this story:

```bash
env -i PATH="$PATH" ${LANG:+LANG="$LANG"} ${UV_CACHE_DIR:+UV_CACHE_DIR="$UV_CACHE_DIR"} HOME="$(mktemp -d "$PWD/.factory-tmp/gate-home.XXXXXX")" GIT_AUTHOR_NAME="Ergane Gate" GIT_AUTHOR_EMAIL=gate@ergane.local GIT_COMMITTER_NAME="Ergane Gate" GIT_COMMITTER_EMAIL=gate@ergane.local bash -c 'uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/isolated-order" tests/test_317_us1_an_uncommitted_nested_repository_is_saved.py tests/test_runtime_root_findings.py tests/test_attestation_lifecycle.py::test_terminal_lifecycle_captures_then_finalizes_the_node_packet[merged-MERGED]'
```

```text
============================== 36 passed in 2.21s ==============================
```

Both tests are unchanged. The runtime-root resolver is unchanged; the lifecycle
test scripts its diff, snapshot, output and salvage activities, and packet
collection lists plain files without using the changed readers. No connection
to this story's changes was found. Attempt 4, `git status --short` before commit:

```text
 M specs/317-an-uncommitted-nested-repository-loses-no-work/artifacts/us1-evidence.md
```

Full declared gates and the factory output measurement are left to the factory.
