# US1 storage and lifecycle evidence

Frozen assignment base: `a0dd9bcd0a784f07f4a1a1200c4c77658b1c0d38`.
Reviewed plan source: `45fb9089beb4a9e239853a9c84685538295c28c6`.
Symbols resolved in the assignment tree: `BwrapBackend`,
`SharedAttemptPolicy.run_attempt`, `SharedAttemptPolicy._finalize_current`,
`BwrapGateExecutor`, `build_confinement_profile`, `resolve_state_home`.

Original contracts retained: environment allowlists, PID namespace and
parent-death flags, read-only parents, writable worktree/Git plumbing,
toolchain/interpreter/resolver/cache mounts, credential-owner negative overlay,
gate HOME negative overlay, deadline/process-group reaping, stdout/stderr/raw
transcript retention, exact confinement comparison, gate outcomes and diagnostic
artifacts. All existing test IDs and meaningful assertions remain required.
`tests/conftest.py`, manifests, routing, gate selection and deadlines are unchanged.
Independent judge, protected source/merge-group/push checks and factual
attestation remain external requirements. This work grants no activation.

Actual commands and outcomes (2026-10-13, this attempt):

```text
uv run pytest -q tests/test_235_disk_backed_sandbox_temp.py  # before implementation
2 failed in 0.22s
# ScratchLease missing; both original launchers lacked a disk /tmp bind.

# First original focused run:
5 failed, 399 passed, 1 skipped in 52.62s
# Two toolchain fixtures needed to admit their owned scratch source.
# Three output comparisons detected lifecycle facts contaminating gate stdout.
# Corrected: original assertions retained; lifecycle record separated from stdout.

# Complete declared focused command from plan:
1 failed, 437 passed, 1 skipped in 53.40s
# Original US4 timeout control: SIGTERM not delivered; signals=[]
uv run pytest -q tests/test_us4_boundary.py::test_hanging_agent_is_killed_at_deadline_with_no_survivors
1 passed in 3.35s
# No signal, timeout, test assertion or selection change was made.

uv run pytest -q tests/test_235_disk_backed_sandbox_temp.py
34 passed in 1.67s

ergane check output . --base-ref a0dd9bcd0a784f07f4a1a1200c4c77658b1c0d38 --write-scope worktree --diff-size-limit 98304
output: PASS
has_diff: yes
patch_bytes: 67937
limit_bytes: 98304
```

The storage controls execute `/usr/bin/bwrap` through `BwrapBackend.launch`
and `BwrapGateExecutor.run`, with credential-free children. The allocator
measures the owned leaf using `fstatfs`; probes read actual `/proc/self/mountinfo`
and compare its `/tmp` major:minor with the host leaf's `st_dev`. Live files
contain exactly `disk-fixture`, `gate-fixture`, `agent-bytes` and `gate-bytes`
on their respective host leaves. Repeated children each write 8192 bytes;
six distinct completed agent/gate identities disappear, retained JSON records
remain readable, and the sibling sentinel remains unchanged. Actual `/dev/shm`
backing is refused as memory storage. Injected full/inaccessible/unknown storage,
replacement directories/symlinks, spawn refusal and process/cleanup uncertainty
are explicit negative controls. Cancellation is checked through the shared
attempt lifecycle and an interrupted real gate wait.

The source for `/tmp` is an inherited open leaf descriptor, not a pathname
that a replacement symlink can redirect. Profiles retain the exact descriptor
source and disk/path/device/inode facts; an independently substituted source
produces `CONFINEMENT_MOUNT_MISMATCH`. Pure inspection allocates nothing.
Small owner-store, scratch-parent and gate-home masks remain tmpfs overlays;
the general fixture storage does not. Gate stdout and native exit facts remain
exact; lifecycle records are outside scratch in private host diagnostics.
Unproven process death retains the owned leaf and reports the reason.

This host can execute both real boundaries, including worktrees below tmpfs
`/tmp`, with disk fixture state under the ignored worktree cache. These tests
establish actual storage here. The Operator's independent worker-host
qualification after this producing attempt ends, unchanged independent judge,
protected source/merge-group/push delivery and factual attestation still precede
adoption. No worker activation, promotion, model/provider call, memory threshold
or latency claim is supplied by this evidence. Full raw logs remain in ignored
`.cache/235-logs/`; only bounded outcomes are committed.
