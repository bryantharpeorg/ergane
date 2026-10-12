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

Verbatim bounded live storage and ownership output:

```text
$ uv run pytest -q -s tests/test_235_disk_backed_sandbox_temp.py tests/test_sandbox_mount_set.py tests/test_toolchain_discovery.py tests/test_us3_boundary.py tests/test_us5_gates.py tests/test_164_us2_sandbox_launch.py tests/test_161_us1_deployment.py tests/test_190_us2_confinement.py
{"boundary": "agent", "source": "/home/admin/code/ergane/.factory/worktrees/235-sandbox-temporary-files-use-private-disk-storage/us1/.cache/235-ucyv944v/state/ergane/sandbox-scratch/execution-3c7c5d1dbb6c4f1a958f23ff1d9ad9d1", "mountinfo": "8695 8683 259:2 /home/admin/code/ergane/.factory/worktrees/235-sandbox-temporary-files-use-private-disk-storage/us1/.cache/235-ucyv944v/state/ergane/sandbox-scratch/execution-3c7c5d1dbb6c4f1a958f23ff1d9ad9d1 /tmp rw,nosuid,nodev,relatime master:1 - ext4 /dev/nvme0n1p2 rw,errors=remount-ro", "bytes_hex": "626f756e6465642d66697874757265"}
{"boundary": "agent", "cleanup": "removed", "child_exit": 0}
{"boundary": "gate", "source": "/home/admin/code/ergane/.factory/worktrees/235-sandbox-temporary-files-use-private-disk-storage/us1/.cache/235-uaqipe7y/state/ergane/sandbox-scratch/execution-ef5cb07eb2e44986990d7dbe9c1f00c7", "mountinfo": "8692 8680 259:2 /home/admin/code/ergane/.factory/worktrees/235-sandbox-temporary-files-use-private-disk-storage/us1/.cache/235-uaqipe7y/state/ergane/sandbox-scratch/execution-ef5cb07eb2e44986990d7dbe9c1f00c7 /tmp rw,nosuid,nodev,relatime master:1 - ext4 /dev/nvme0n1p2 rw,errors=remount-ro", "bytes_hex": "626f756e6465642d66697874757265"}
{"boundary": "gate", "cleanup": "removed", "child_exit": 0}
{"agent_outcome": "retained", "scratch": {"device": 66306, "filesystem": "ext4", "inode": 79438418, "path": "/home/admin/code/ergane/.factory/worktrees/235-sandbox-temporary-files-use-private-disk-storage/us1/.cache/235-lyosihnu/state/ergane/sandbox-scratch/execution-c68046f5ec2e4bd2be8d354c42bd83b5", "reason": "process-tree death unproven", "retained_path": "/home/admin/code/ergane/.factory/worktrees/235-sandbox-temporary-files-use-private-disk-storage/us1/.cache/235-lyosihnu/state/ergane/sandbox-scratch/execution-c68046f5ec2e4bd2be8d354c42bd83b5", "status": "retained"}}
98 passed, 1 skipped in 6.84s
# The existing skip is the real agent-runner-install visibility control; the
# new 235 controls all executed. That capability remains unavailable here.
```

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
