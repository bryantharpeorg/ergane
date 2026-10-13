# US1 execution evidence

Frozen assignment base: `f5afc4336ba4afc4842bff8b86be52da73605315`.
Planning accepted source: `45fb9089beb4a9e239853a9c84685538295c28c6`.
All plan symbols resolved by name at the assignment base; line hints have moved.
The original seven control files retain every original test function and assertion;
only owned storage fixtures and exact /tmp expectations change. New confinement
controls supplement them. Namespace/environment, toolchain/cache, credential masks,
Git permissions, descendant reaping, native outcomes and archives remain required.

Actual command/outcomes (2026-10-12, nested Linux Bubblewrap):

```text
$ uv run pytest -q tests/test_235_disk_backed_sandbox_temp.py   # before implementation
FAILED test_actual_tmp_mount_has_private_host_bytes[agent]
FAILED test_actual_tmp_mount_has_private_host_bytes[gate]
2 failed in 2.30s
# Both asserted: production /tmp must bind one owned disk leaf.
$ uv run pytest -q <eight plan development files>             # integration
2 failed, 62 passed, 1 skipped in 4.68s
# Two toolchain tests rejected the new owned inspection source. They now
# explicitly validate that source and preserve all other toolchain assertions.
$ uv run pytest -q <eight plan development files>             # subsequent
1 failed, 95 passed, 1 skipped in 6.76s
# New control lacked its MOUNT_CODE import; corrected without changing checks.
```

Real children use no provider or credential. Each writes bounded bytes; live
mountinfo and pinned host-file byte equality prove actual ext4 /tmp at both
production paths. Concurrent agent/gate leaves differ, and scratch-parent,
sibling, host-temp and owner canaries are inaccessible. Direct-/tmp worktree
controls cover mount ordering. Three pairs of 4096-byte executions retain six
unique lease paths and no change to the live sibling's path/inode inventory.
Lifecycle controls retain diagnostics and native exits (0, 7, timeout=None),
cancellation, spawn refusal and uncertainty separately. Replacement/symlink,
ENOSPC/EIO, inaccessible/unowned and real tmpfs controls refuse safely. No RSS
or latency threshold is asserted. Full raw logs stay in ignored `.cache/`.

Original inventory (AST comparison against frozen base):

```text
test_sandbox_mount_set.py: 9 original test functions retained; SHA256(test-name inventory)=cbd83c95f16b8e83a89e45e8438957d0e5ce080d3b7d1ec82ea12e4f9b287dcb
test_toolchain_discovery.py: 16 original test functions retained; SHA256(test-name inventory)=2d8a2d0bd30670a9ba79fbb7162805e51c89bdfbcdc584b0724ee0719f72d348
test_us3_boundary.py: 6 original test functions retained; SHA256(test-name inventory)=22bdc1c6624ec105aa77c04de9f0f2be460b4c8193b2b9a53c63306153358d46
test_us5_gates.py: 12 original test functions retained; SHA256(test-name inventory)=d4560311691a3966fe525c84815eac81786d17ec4aba2250bae2bc798fbfb373
test_164_us2_sandbox_launch.py: 3 original test functions retained; SHA256(test-name inventory)=0e4b0a4bf9221e733f25b42bdcacc9209d63c1547c9c28557d14914494488dda
test_161_us1_deployment.py: 9 original test functions retained; SHA256(test-name inventory)=40c6822b88f67b4f9bce3f6bb08e0da6277ccd4ca68015e7d44564e957ac1515
test_190_us2_confinement.py: 4 original test functions retained; SHA256(test-name inventory)=d9adefd14a73319ef03bb598f7e961bc46f4f92be947b23f4ad9c8798efd423a
```

The supported worker-host Operator qualification remains required after this
producing attempt finishes. This nested-host execution does not activate or
remount the worker. Independent declared pipeline judgment, protected source,
merge-group/push checks and factual attestation remain required before adoption;
this evidence grants no deployment, pilot, promotion or approval.

Additional actual outcomes, including every earlier failed development run
(full logs retained under the shown ignored `.cache/235-*.log` names):

```text
235-first.log:         1 failed, 1 passed in 1.21s
235-dev.log:           18 failed, 46 passed, 1 skipped in 8.42s
235-dev2.log:          2 failed, 62 passed, 1 skipped in 4.68s
235-expanded.log:      26 passed in 3.99s
235-dev3.log:          1 failed, 95 passed, 1 skipped in 6.76s
235-dev4.log:          96 passed, 1 skipped in 6.80s
235-focused.log:       1 failed, 97 passed, 1 skipped in 6.89s
235-direct.log:        3 passed in 0.16s
235-final-control.log: 35 passed in 4.48s
```

The first agent integration attempted assignment to a frozen invocation; it now
uses an immutable replacement and carries the lease on the returned process.
The 18 initial integration failures were tmpfs-backed original ownership fixtures;
they now select owned disk fixtures within the allowed seven files. The direct
/tmp control once retained scratch because its immediate process-death reading
was unproven; it now waits up to one second for actual death. `/proc` ESRCH also
means a vanished process, while inaccessible/ambiguous facts still retain scratch.

A separate after-validation directory-substitution negative control exposed a
real cleanup race, rather than a symlink-only case:

```text
$ python3 <bounded .cache replacement-race probe>  # original implementation
cleanup_status: removed
foreign_sentinel_preserved: False
$ uv run pytest -q tests/test_235_disk_backed_sandbox_temp.py::test_directory_substitution_at_removal_cannot_delete_foreign_bytes
1 failed, 1 error in 0.18s
$ uv run pytest -q <eight plan development files>  # pinned-fd removal
99 passed, 1 skipped, 1 error in 6.82s
$ uv run pytest -q tests/test_235_disk_backed_sandbox_temp.py tests/test_sandbox_mount_set.py tests/test_toolchain_discovery.py tests/test_us3_boundary.py tests/test_us5_gates.py tests/test_164_us2_sandbox_launch.py tests/test_161_us1_deployment.py tests/test_190_us2_confinement.py
99 passed, 1 skipped in 6.89s
```

The two teardown errors were the negative-control wrapper intercepting its own
fixture removal; it now delegates calls without a directory descriptor. The
production correction traverses the pinned leaf fd, then rechecks the detached
name before rmdir. Swapping in a foreign directory after the earlier check now
retains uncertainty and preserves its sentinel. The new assertion remains intact.

Complete declared gate, at checkpoint `a5b716bc92e83d114fff8c3477cecf84256c91d9`:

```text
$ ergane check output . --base-ref f5afc4336ba4afc4842bff8b86be52da73605315 --write-scope worktree --diff-size-limit 98304
output: PASS
has_diff: yes
patch_bytes: 72520
limit_bytes: 98304
$ uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 2400
parallel gate records: .cache/parallel-b3badef8419d4e13936aa4cbf25bc64f
{"status": "FAIL", "errors": ["supervisor cancelled or cancellation evidence absent"]}
```

The implementer cancelled that run after the replacement-race probe found the
unsafe removal. Its supervisor records `cancelled: true`; all three worker
ownership records show `remaining: []`, `reason: cancelled`, and
`test_tmpdir_removed: true`. It supplies no completed gate proof.

After the correction, preserving additional original real-launch controls found
a scope blocker (no assertions changed and no fallback added):

```text
$ uv run pytest -q tests/test_codex_declared_runtime_wiring.py tests/test_a_gate_that_writes_does_not_pass.py tests/test_us1_long_lived_token.py
FAILED tests/test_codex_declared_runtime_wiring.py::test_resolved_production_boundary_runs_sibling_and_hides_owner[True]
FAILED tests/test_codex_declared_runtime_wiring.py::test_resolved_production_boundary_runs_sibling_and_hides_owner[False]
FAILED tests/test_a_gate_that_writes_does_not_pass.py::test_a_dirtying_gate_is_refused_under_every_executor[BwrapGateExecutor]
3 failed, 29 passed in 1.21s
sandbox scratch: memory-backed or unproven filesystem 0x1021994
```

`tests/conftest.py` isolates every test's state-home under the pytest temp base,
which is tmpfs here. The two failed files are outside the approved Writes and
still need the same owned disk fixture import as the seven approved files.
Changing storage policy to accept that tmpfs would weaken a required control;
changing conftest is explicitly excluded. The concrete operator fork is to admit
those two fixture imports or reopen refinement. The attempt archive question path
was unavailable (`FileNotFoundError`); no ferry file was written elsewhere.
US1 therefore stops at that scope boundary. Complete gates, independent judgment
and supported worker-host qualification remain outstanding; no adoption or PASS
is claimed.

Retry audit (2026-10-13), starting at `4552df3`:

```text
$ uv run pytest -q <eight plan development files>
99 passed, 1 skipped in 6.80s
$ uv run pytest -q tests/test_codex_declared_runtime_wiring.py tests/test_a_gate_that_writes_does_not_pass.py tests/test_verification_sweep.py::test_no_byte_this_component_persists_carries_either_credential tests/test_verification_sweep.py::test_a_failing_gate_records_fail_and_never_spends_a_completion tests/test_verification_sweep.py::test_a_clean_worktree_records_fail_however_green_everything_else_is
6 failed, 21 passed in 0.72s
```

The returned prior gate's raw records under
`.cache/parallel-dfcc98d05dd2442aac7809641a3ae760` contain additional failures
behind its aggregate cancellation diagnostic; none is treated as completion:

```text
worker 0: exit=1, reason=completed, elapsed_s=1569.51
8 failed, 3087 passed, 35 skipped, 11 warnings in 1548.92s (0:25:48)
worker 1: exit=124, reason=timeout, elapsed_s=2401.98
worker 2: exit=1, reason=completed, elapsed_s=1156.19
3 failed, 1323 passed, 16 warnings in 1146.65s (0:19:06)
supervisor: cancelled=true
all workers: remaining=[], test_tmpdir_removed=true
```

Worker 0 contains five more state-home fixture failures in
`tests/test_verify_activities.py`, plus both new direct-/tmp controls. The latter
had honored `TMPDIR`, placing the supposedly direct-/tmp worktree and host
canary in the same mounted parent. Both now explicitly select `/tmp`; their
canaries and assertions remain. Worker 2 contains the three verification-sweep
fixture failures reproduced above. No timeout, partition, selection or gate
command was changed, and no unexplained timeout is represented as a PASS.

An additional bounded negative control exposed unsafe allocation rollback:
after a leaf was replaced by an empty foreign directory, the allocator blindly
removed its name on validation failure. Rollback now uses the same pinned lease
release fence as terminal cleanup, retaining uncertainty. A failure before a
complete lease exists also retains and reports the unproven allocation.

```text
$ uv run pytest -q tests/test_235_disk_backed_sandbox_temp.py::test_allocation_rollback_cannot_remove_a_replaced_leaf
1 failed, 1 passed in 0.16s  # before correction: foreign empty directory removed
$ uv run pytest -q <eight plan development files>
101 passed, 1 skipped in 6.98s
$ TMPDIR="$PWD/.cache/235-retry-original-disk" uv run pytest -q tests/test_235_disk_backed_sandbox_temp.py::test_worktree_directly_below_tmp_does_not_overlay_private_tmp
2 passed in 0.23s
```

Disk `--basetemp` alone was also checked: the original probe set produced
`3 failed, 24 passed in 0.99s`. Those three passed their gate assertions but
correctly refused evidence-store writes outside `tempfile.gettempdir()`;
a separate diagnostic probe reproduced `1 failed in 0.33s`. The guarded store
was left intact. Selecting an owned disk **TMPDIR**, within this checkout and
with no test/source edits, proves the fixture diagnosis:

```text
$ TMPDIR="$PWD/.cache/235-retry-disk-temp" uv run pytest -q tests/test_codex_declared_runtime_wiring.py tests/test_a_gate_that_writes_does_not_pass.py tests/test_verification_sweep.py::test_no_byte_this_component_persists_carries_either_credential tests/test_verification_sweep.py::test_a_failing_gate_records_fail_and_never_spends_a_completion tests/test_verification_sweep.py::test_a_clean_worktree_records_fail_however_green_everything_else_is tests/test_verify_activities.py
104 passed in 4.59s
```

This focused diagnostic is not the unchanged complete handoff gate: its
watcher deliberately selects `/tmp` for fixture roots, and the installed outer
sandbox still backs `/tmp` with tmpfs (`fstatfs=0x1021994`). The checkout is ext4.
The concrete blocking request now names **four** original test files above,
all outside Writes: admit only owned disk fixtures and explicit lease release
for the direct agent launch, or reopen refinement. None was edited. The ferry
again refused with `errno=2` because the declared archive directory is absent;
no alternate ferry location was written. Complete handoff, independent judge,
supported worker-host qualification and protected delivery remain outstanding.
Raw retry logs are ignored `.cache/235-retry-*.log` files.

```text
$ uv run pytest -q <eight plan development files>  # final current code
101 passed, 1 skipped in 6.91s
$ ergane check output . --base-ref f5afc4336ba4afc4842bff8b86be52da73605315 --write-scope worktree --diff-size-limit 98304
bash: ergane: command not found  # initial shell PATH, exit 127
# With the existing worktree .venv/bin on PATH; identical pinned arguments:
output: PASS
has_diff: yes
patch_bytes: 85529
limit_bytes: 98304
$ git diff --check
# exit 0
```

Attempt 3 (2026-10-13), starting at `c60770b`: the complete command must be
exercised through the corrected production `BwrapGateExecutor`. Running directly
inside the old outer attempt's tmpfs makes the existing per-test state-home
fixtures memory-backed. No out-of-scope test fixture, conftest, gate, selection,
timeout or manifest was changed. A bounded diagnostic through the new executor
uses a trusted engine state declaration at `.cache/235-current/state`; its
children receive private disk `/tmp` through the production mount path:

```text
$ ERGANE_STATE_HOME="$PWD/.cache/235-current/state" uv run python <diagnostic driver>
# BwrapGateExecutor.run(GateInvocation(..., timeout_s=120, env=scrubbed_env()))
# command: uv run pytest -q tests/test_codex_declared_runtime_wiring.py
# tests/test_a_gate_that_writes_does_not_pass.py tests/test_verify_activities.py
# tests/test_verification_sweep.py tests/test_gates.py tests/test_us4_boundary.py
# tests/test_237_parallel_gate.py::test_scaled_command_through_real_declared_backend
318 passed in 22.23s
ExecutionOutcome: exit_code=0, timed_out=False, duration_s=22.86658916505985
$ uv run pytest -q 'tests/test_235_disk_backed_sandbox_temp.py::test_agent_lifecycle_preserves_outcome_diagnostics_and_sibling[unreadable]'
1 failed in 0.18s
# Before correction: completed exit retained no ownership when strict
# process-tree facts were unavailable, and removed its lease.
```

The new control supplements the existing credential death fence with a strict
scratch-only process-tree check before finalization succeeds. Unavailable facts
retain scratch and ownership, keeping the original completed classification.
Host-backend finalization continues through its original fence. The diagnostic
above is focused evidence, not complete-gate or operator adoption evidence.

Final attempt-3 checks and blocking fork (no complete-gate PASS):

```text
$ uv run pytest -q <eight plan development files>  # strict death-fact correction
102 passed, 1 skipped in 6.91s
$ uv run pytest -q tests/test_235_disk_backed_sandbox_temp.py::test_replacement_during_detach_never_overwrites_new_foreign_bytes
1 failed in 0.16s
# Before correction: restoring a raced symlink overwrote bytes newly planted
# at the original name. Detached mismatches now remain at their reported path.
$ uv run pytest -q <eight plan development files>  # after both corrections
103 passed, 1 skipped in 6.94s
$ uv run pytest -q <eight plan development files>  # final retention assertions
103 passed, 1 skipped in 6.99s
$ uv run pytest -q -s tests/test_235_disk_backed_sandbox_temp.py::test_actual_tmp_mount_has_private_host_bytes
{"boundary": "agent", "source": "/home/admin/code/ergane/.factory/worktrees/235-sandbox-temporary-files-use-private-disk-storage/us1/.cache/235-anmxzlrx/state/ergane/sandbox-scratch/execution-61c3d271b68f47dc8b23db9662d58d15", "mountinfo": "8693 8681 259:2 /home/admin/code/ergane/.factory/worktrees/235-sandbox-temporary-files-use-private-disk-storage/us1/.cache/235-anmxzlrx/state/ergane/sandbox-scratch/execution-61c3d271b68f47dc8b23db9662d58d15 /tmp rw,nosuid,nodev,relatime master:1 - ext4 /dev/nvme0n1p2 rw,errors=remount-ro", "bytes_hex": "626f756e6465642d66697874757265"}
{"boundary": "agent", "cleanup": "removed", "child_exit": 0}
{"boundary": "gate", "source": "/home/admin/code/ergane/.factory/worktrees/235-sandbox-temporary-files-use-private-disk-storage/us1/.cache/235-4_z4x2fo/state/ergane/sandbox-scratch/execution-f73b5f78afa04ae6a8be7be9c085a87a", "mountinfo": "8693 8681 259:2 /home/admin/code/ergane/.factory/worktrees/235-sandbox-temporary-files-use-private-disk-storage/us1/.cache/235-4_z4x2fo/state/ergane/sandbox-scratch/execution-f73b5f78afa04ae6a8be7be9c085a87a /tmp rw,nosuid,nodev,relatime master:1 - ext4 /dev/nvme0n1p2 rw,errors=remount-ro", "bytes_hex": "626f756e6465642d66697874757265"}
{"boundary": "gate", "cleanup": "removed", "child_exit": 0}
2 passed in 2.21s
```

The unchanged declared command was invoked by `run_gates(Path.cwd())`, with
`ERGANE_STATE_HOME="$PWD/.cache/235-current/state"`, at checkpoint `7d63128`:

```text
uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 2400
parallel gate records: .cache/parallel-1202d7ae2c414f868255cffdb06d037e
# Scope-boundary cancellation of the identified owned driver, followed by
# production executor reclaim/drain/cleanup; no timeout or gate changed.
KeyboardInterrupt
# driver exit: 130; incomplete worker records; no complete aggregate PASS
this driver scratch leaves remaining: []
```

The installed outer sandbox still supplies tmpfs `/tmp`. A separate bounded
original-control reproduction there returned `7 failed, 12 passed in 0.89s`,
with one failure from each file below. Their state-home fixture roots are
memory-backed and correctly refuse the new allocator. The same original files
passed through the corrected production executor in the 318-test diagnostic
above. Neither observation authorizes live worker changes or substitutes for
complete independent verification on the final code.

The blocking scope request is to admit **only owned disk fixture adaptations**
(and proven-dead release for direct agent launch callers) in these original
files, preserving every test, assertion and failure control:

- `tests/test_a_gate_that_writes_does_not_pass.py`
- `tests/test_verify_activities.py`
- `tests/test_verification_sweep.py`
- `tests/test_237_parallel_gate.py`
- `tests/test_codex_declared_runtime_wiring.py`
- `tests/test_gates.py`
- `tests/test_us4_boundary.py`

All seven remain outside Writes and unedited. The alternative is refinement of
an explicit verification/bootstrap contract; accepting tmpfs, altering conftest,
changing gate policy or activating the live worker is not authorized. The
attempt-3 ferry write failed with `errno=2`; no alternate question path was
written. Complete unchanged gates, independent judge, supported worker-host
qualification, protected source/merge-group/push delivery and factual attestation
remain required. This is blocked work, not an adoption or verification claim.
Raw current logs and incomplete records remain in ignored `.cache/235-current/`
and the exact parallel record directory above.

Exact output preflight before the complete gate: `output: PASS`,
`patch_bytes: 88876`, `limit_bytes: 98304`. After the final code and evidence:

```text
$ ergane check output . --base-ref f5afc4336ba4afc4842bff8b86be52da73605315 --write-scope worktree --diff-size-limit 98304
output: PASS
has_diff: yes
patch_bytes: 92099
limit_bytes: 98304
$ git diff --check
# exit 0
```
