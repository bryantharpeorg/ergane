# US1 storage and lifecycle evidence

Current frozen base: `fc4b05fbf84acd40dbd39176816b749f9e3907be`.
Reviewed plan source: `45fb9089beb4a9e239853a9c84685538295c28c6`.
Restored non-salvage commits from
`archive/factory/235-sandbox-temporary-files-use-private-disk-storage/us1/aa4a4cbd47ab`:
`a14eb0b`, `44bf625`, `af969f6`, `7551e64`, `559db22`, `5e5bc85`.
This explicitly requested restoration includes the prior Operator-approved
fixture-only changes to `test_155_us4_codex_toolchain.py` and
`test_160_us2_codex_attempt_evidence.py`; no new scope is inferred.

Citations resolved by symbol; moved line hints were not edit targets:
`BwrapBackend`, `SharedAttemptPolicy.run_attempt`,
`SharedAttemptPolicy._finalize_current`, `BwrapGateExecutor`,
`build_confinement_profile`, `resolve_state_home` all exist in their named files.

Original contracts retained: environment allowlists, PID namespace and
parent-death flags, read-only parents, writable worktree/Git plumbing,
toolchain/interpreter/resolver/cache mounts, credential-owner and gate HOME
negative overlays, process-group reaping, deadlines, stdout/stderr/raw transcript
retention, exact confinement comparison, native gate outcomes and artifacts.
All original test IDs and assertions remain. `tests/conftest.py`, manifests,
CI workflows, routing, gate selection and deadlines are unchanged.

## Prior failures retained as historical facts

The imported evidence's earlier assignment bases were `a0dd9bcd` and `b82a30dc`.
These outcomes are historical, not proof for this assignment:

```text
Original test-first storage controls: 2 failed in 0.22s
Original focused run: 5 failed, 399 passed, 1 skipped in 52.62s
# Two toolchain fixtures needed owned source expectations; three native stdout
# comparisons found lifecycle records in stdout. Corrected without dropping assertions.
Next focused run: 1 failed, 437 passed, 1 skipped in 53.40s
# US4 timeout control observed signals=[]; isolated unchanged rerun: 1 passed in 3.35s.
Original real Codex controls: 2 failed in 0.18s
# SANDBOX_SCRATCH_STORAGE: unproven or memory backing 0x1021994
# 155/160 fixture Writes were approved; adapted rerun: 20 passed in 1.70s.
Incomplete original full gate: FAIL
{"status": "FAIL", "errors": ["supervisor cancelled or cancellation evidence absent"]}
# Cancelled after bounded scope ferry expiry; all owned executors reported remaining=[]
# and removed test_tmpdir; no gate waiver or successful result was invented.
Prior resumed full gate at 7551e64: {"status": "PASS", "errors": []}
# 8937 passed, 58 existing skips, all 34 storage controls executed.
Hosted run 38348186159, job 115134681606, tested ee77e996:
sandbox backend 'bwrap' not available: /usr/bin/bwrap missing on linux
18 failed, 1082 passed, 11 skipped, 2 warnings in 223.90s (0:03:43)
# Same hosted failure reported for run 38352063358 in the approved plan.
# Prior recovery asked about CI provisioning; current plan instead explicitly
# requires existing repository skipif convention and prohibits CI edits.
```

## Current commands and outcomes (2026-10-13)

Full raw logs and observer/simulation scripts are outside the patch under the
ignored worktree `.cache/235-logs/`. The absent-Bubblewrap reproduction changes
only this test process's binary constants and `shutil.which('bwrap')`, preserving
other discovery; it never changes the host binary or production behavior.

```text
uv run pytest -q tests/test_235_disk_backed_sandbox_temp.py
# After restoring test-first commit, before restoring implementation:
2 failed in 0.21s
# ScratchLease missing; original argv had no /tmp disk bind.
# After restoring the implementation, before hosted guards:
34 passed in 1.70s

PYTHONPATH="$PWD" uv run python .cache/235-logs/no_bwrap.py
# Before guards:
18 failed, 16 passed in 0.40s
# After guards and explicit availability seams for the three injected refusals:
19 passed, 15 skipped in 0.17s
# Only real Bubblewrap launches skip. All injected filesystem/process controls run.

uv run pytest -q tests/test_235_disk_backed_sandbox_temp.py tests/test_sandbox_mount_set.py tests/test_toolchain_discovery.py tests/test_us3_boundary.py tests/test_us5_gates.py tests/test_164_us2_sandbox_launch.py tests/test_161_us1_deployment.py tests/test_190_us2_confinement.py tests/test_a_gate_that_writes_does_not_pass.py tests/test_verify_activities.py tests/test_verification_sweep.py tests/test_237_parallel_gate.py tests/test_codex_declared_runtime_wiring.py tests/test_gates.py tests/test_us4_boundary.py
438 passed, 1 skipped in 54.15s
# Skip: original unavailable agent-runner control. All 34 storage controls ran.

/usr/bin/bwrap --version
bubblewrap 0.9.0
PYTHONPATH="$PWD/.cache/235-logs:$PWD" uv run pytest -q -s -p storage_evidence tests/test_235_disk_backed_sandbox_temp.py::test_actual_agent_live_mount_bytes_isolation_and_cleanup tests/test_235_disk_backed_sandbox_temp.py::test_actual_gate_live_mount_bytes_and_diagnostics
ACTUAL_MOUNT 8692 8680 259:2 /home/admin/code/ergane/.factory/worktrees/235-sandbox-temporary-files-use-private-disk-storage/us1/.cache/235-state-3ehouygt/ergane/sandbox-scratch/agent-74235d10d03f4079b740b8fb05044ae7 /tmp rw,nosuid,nodev,relatime master:1 - ext4 /dev/nvme0n1p2 rw,errors=remount-ro
LIFECYCLE {"device": 66306, "filesystem": "ext", "inode": 79442661, "path": "/home/admin/code/ergane/.factory/worktrees/235-sandbox-temporary-files-use-private-disk-storage/us1/.cache/235-state-3ehouygt/ergane/sandbox-scratch/agent-74235d10d03f4079b740b8fb05044ae7", "status": "removed"}
HOST_BYTE_ASSERTIONS passed; diagnostics readable after scratch removal
ACTUAL_MOUNT 8692 8680 259:2 /home/admin/code/ergane/.factory/worktrees/235-sandbox-temporary-files-use-private-disk-storage/us1/.cache/235-state-l4jbxjz0/ergane/sandbox-scratch/gate-70e64c2ccfa94413ae3d586e0a58811f /tmp rw,nosuid,nodev,relatime master:1 - ext4 /dev/nvme0n1p2 rw,errors=remount-ro
LIFECYCLE {"device": 66306, "filesystem": "ext", "inode": 79442661, "path": "/home/admin/code/ergane/.factory/worktrees/235-sandbox-temporary-files-use-private-disk-storage/us1/.cache/235-state-l4jbxjz0/ergane/sandbox-scratch/gate-70e64c2ccfa94413ae3d586e0a58811f", "status": "removed"}
HOST_BYTE_ASSERTIONS passed; diagnostics readable after scratch removal
2 passed in 0.17s
```

These actual mount rows prove ext4 storage at device `259:2`; live child files
match host bytes `disk-fixture` and `gate-fixture`. Concurrent production launches
prove distinct initially empty leaves and preservation of the other live leaf.
Repeated runs write 8192 bytes per child across six unique execution identities,
remove completed owned leaves, and retain readable diagnostics. Host, sibling
and credential-owner sentinels survive. Tmpfs is still refused. Full/unavailable
storage, directory/symlink replacement, independent mount substitution, timeout,
cancellation, spawn refusal and ownership/process/cleanup uncertainty are retained
negative controls. Outcomes and diagnostic evidence remain separate from scratch;
no temporary fixture archive, memory-performance threshold or latency claim is made.

Independent judge, protected source/merge-group/push checks and factual attestation
remain required. Independent supported-worker-host qualification must run after
this producing attempt ends. This local evidence grants no activation, promotion,
CI provisioning or delivery authority. Complete current handoff evidence follows.
