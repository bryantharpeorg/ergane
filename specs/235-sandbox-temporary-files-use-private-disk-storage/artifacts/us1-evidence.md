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

Actual supported-boundary observation (retention-only pytest observer; no
launcher, mount, outcome or test modification):

```text
PYTHONPATH="$PWD/.cache/235-logs:$PWD" uv run pytest -q -s -p storage_evidence tests/test_235_disk_backed_sandbox_temp.py::test_actual_agent_live_mount_bytes_isolation_and_cleanup tests/test_235_disk_backed_sandbox_temp.py::test_actual_gate_live_mount_bytes_and_diagnostics
ACTUAL_MOUNT 8692 8680 259:2 /home/admin/code/ergane/.factory/worktrees/235-sandbox-temporary-files-use-private-disk-storage/us1/.cache/235-state-nyi_5bmg/ergane/sandbox-scratch/agent-eb000ad5259d4e4291798a6e7224b6aa /tmp rw,nosuid,nodev,relatime master:1 - ext4 /dev/nvme0n1p2 rw,errors=remount-ro
LIFECYCLE {"device": 66306, "filesystem": "ext", "inode": 79454485, "path": "<owned-test-state>/ergane/sandbox-scratch/agent-eb000ad5259d4e4291798a6e7224b6aa", "status": "removed"}
HOST_BYTE_ASSERTIONS passed; diagnostics readable after scratch removal
ACTUAL_MOUNT 8692 8680 259:2 /home/admin/code/ergane/.factory/worktrees/235-sandbox-temporary-files-use-private-disk-storage/us1/.cache/235-state-g4jiu9a5/ergane/sandbox-scratch/gate-9bd8bed2b13f4113887ace3ef0df0743 /tmp rw,nosuid,nodev,relatime master:1 - ext4 /dev/nvme0n1p2 rw,errors=remount-ro
LIFECYCLE {"device": 66306, "filesystem": "ext", "inode": 79454485, "path": "<owned-test-state>/ergane/sandbox-scratch/gate-9bd8bed2b13f4113887ace3ef0df0743", "status": "removed"}
HOST_BYTE_ASSERTIONS passed; diagnostics readable after scratch removal
2 passed in 0.16s
```

## Prior attempt: blocking scope discovery and incomplete handoff

The unchanged complete gate was launched at implementation revision
`44bf6257366452d6ce9c86ce0fb6a50994b1a09f`:

```text
uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 2400
parallel gate records: .cache/parallel-ebdeaaca24394932bf2f64eedb9acaa0
# Fresh plan: 8995 tests, four partitions.
```

Raw worker phases reported two original real-launch failures outside the
approved Writes. Their isolated reproduction is:

```text
uv run pytest -q tests/test_155_us4_codex_toolchain.py::test_a_codex_node_launches_under_the_standing_boundary_and_writes_its_worktree tests/test_160_us2_codex_attempt_evidence.py::test_bwrap_backend_separates_codex_stdout_from_stderr
factory.workgraph.adapter.AdapterError: SANDBOX_SCRATCH_STORAGE: unproven or memory backing 0x1021994
2 failed in 0.18s
```

These tests inherit tmpfs registry state and bypass the shared attempt policy.
They need the same owned disk-state fixture and explicit direct-launch lease
reaping already applied to admitted modules. Neither additional file was
edited. A question requested exactly those two bounded test-file Writes via
`ATTEMPT_ARCHIVE/question`; no answer arrived within the four-minute ferry
window. T008 is blocked; complete original verification remains required.

The incomplete gate was cancelled through its exact owned supervisor's SIGTERM
handler after that window. No gate, timeout, inventory or assertion was
weakened. Its retained records explicitly refuse acceptance:

```text
{"status": "FAIL", "errors": ["supervisor cancelled or cancellation evidence absent"]}
{"cancelled": true, "tested_head": "44bf6257366452d6ce9c86ce0fb6a50994b1a09f", "workers": [{"exit_code": 124, "index": 0}, {"exit_code": 124, "index": 1}, {"exit_code": 124, "index": 2}]}
worker-0 {"reason": "cancelled", "remaining": [], "test_tmpdir_error": null, "test_tmpdir_removed": true}
worker-1 {"reason": "cancelled", "remaining": [], "test_tmpdir_error": null, "test_tmpdir_removed": true}
worker-2 {"reason": "cancelled", "remaining": [], "test_tmpdir_error": null, "test_tmpdir_removed": true}
```

This is salvaged implementation and bounded evidence, not completed US1, a
complete-gate PASS, independent judgment or permission to adopt. Resume needs
the bounded scope decision, relevant controls, complete unchanged gates and
the original external verification/delivery requirements.

## Resumed attempt: approved fixture scope

The Operator approved Writes for `tests/test_155_us4_codex_toolchain.py` and
`tests/test_160_us2_codex_attempt_evidence.py` solely for owned disk scratch/state
fixtures and direct-launch lease cleanup, preserving every assertion and test
ID with no deadline or gate changes. This supplements the seven modules
already admitted by plan.md: `test_a_gate_that_writes_does_not_pass.py`,
`test_verify_activities.py`, `test_verification_sweep.py`,
`test_237_parallel_gate.py`, `test_codex_declared_runtime_wiring.py`,
`test_gates.py` and `test_us4_boundary.py`.

Both newly admitted modules reuse the unique owned disk-state fixture. Their
direct launches reclaim the process group and prove death before release,
including on wait failure. All original assertions and IDs are unchanged.

Actual resumed controls (2026-10-13):

```text
uv run pytest -q tests/test_155_us4_codex_toolchain.py::test_a_codex_node_launches_under_the_standing_boundary_and_writes_its_worktree tests/test_160_us2_codex_attempt_evidence.py::test_bwrap_backend_separates_codex_stdout_from_stderr
# Before fixture adaptation: SANDBOX_SCRATCH_STORAGE, tmpfs magic 0x1021994
2 failed in 0.19s

uv run pytest -q tests/test_155_us4_codex_toolchain.py tests/test_160_us2_codex_attempt_evidence.py
20 passed in 1.70s
```

Raw resumed logs are retained in ignored `.cache/235-logs/`.

The full fifteen-module Development command printed in plan.md ran unchanged:

```text
438 passed, 1 skipped in 53.56s
```

The skip is the original `test_a_gate_can_launch_the_agent_runner_inside_the_boundary`
control (`agent runner not installed on this host`); all 34 new disk-storage
controls executed and passed.

```text
# Exact output preflight initially could not start: ergane absent from shell PATH.
# The existing worktree .venv/bin/ergane supplies the declared entry point.
export PATH="$PWD/.venv/bin:$PATH"
ergane check output . --base-ref a0dd9bcd0a784f07f4a1a1200c4c77658b1c0d38 --write-scope worktree --diff-size-limit 98304
output: PASS
has_diff: yes
patch_bytes: 79693
limit_bytes: 98304
```

## Resumed complete handoff evidence

After the approved fixture checkpoint, the factory-identical preflight ran
again before the unchanged complete gate:

```text
export PATH="$PWD/.venv/bin:$PATH"
ergane check output . --base-ref a0dd9bcd0a784f07f4a1a1200c4c77658b1c0d38 --write-scope worktree --diff-size-limit 98304
output: PASS
has_diff: yes
patch_bytes: 80360
limit_bytes: 98304

uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 2400
parallel gate records: .cache/parallel-c2ab57ee1ec24f8a9a358e591eb6d005
{"status": "PASS", "errors": []}
```

Exact tested checkpoint: `7551e64415c359d280ce360e5a803963821b8f2b`.
Source file identity SHA-256:
`137c30ab5826f8cfd08344597421d7d317d1bde4729e71d06cff043001c98016`.
Fresh inventory SHA-256:
`0a44d308684844cc3ef4b4407175a6a6acb0345f31c2d966b99dae75361a5698`.
The retained aggregate contains all 8995 outcomes, zero failed phases,
`cancelled: false`, four maximum workers and CPU budget `[0, 1, 2, 3]`.
The four raw pytest summaries are:

```text
1191 passed, 17 warnings in 1503.78s (0:25:03)
3951 passed, 34 skipped, 12 warnings in 1584.91s (0:26:24)
3521 passed, 12 skipped, 19 warnings in 1612.93s (0:26:52)
274 passed, 12 skipped in 105.19s (0:01:45)
```

All four ownership records report `reason: completed`, `remaining: []`,
`test_tmpdir_removed: true`, `test_tmpdir_error: null`; every independently
observed executor exit is 0. This is 8937 passed and 58 existing skips, with
all 34 new storage controls executing successfully. Warnings and post-session
local Temporal polling diagnostics remain in the raw logs; they do not replace
the recorded phase or exit outcomes. No selection, deadline, assertion, gate,
manifest, route or process ownership policy changed.

These are local development/handoff facts at the stated checkpoint, not an
independent judge verdict or protected delivery evidence. The independent
supported-worker-host qualification after this attempt, unchanged independent
judge, protected source/merge-group/push checks and factual attestation remain
required before adoption. The final checkpoint adds only this bounded evidence.

Post-gate exact output/hygiene check, after the evidence above and before this
closing result was appended (same frozen inputs and unchanged 98304 ceiling):

```text
ergane check output . --base-ref a0dd9bcd0a784f07f4a1a1200c4c77658b1c0d38 --write-scope worktree --diff-size-limit 98304
output: PASS
has_diff: yes
patch_bytes: 82607
limit_bytes: 98304
```

The identical check is repeated after the evidence commit immediately before
return; full logs remain outside the judged patch.

## Landing recovery: hosted runtime unavailable (2026-10-13)

Current assignment base: `b82a30dc09e9d227707cc3307ea8dd8bb13e0be9`.
Inspected branch checkpoint: `65668388c5c051bc93231e6aa751cafd6b9e1f11`.
The connected GitHub reader recovered job `115134681606` of run
`38348186159` and retained artifact `11789679269` (ZIP SHA-256
`bc83566904231882238aeea59a7bfae764fa01fcad976a90085d9de461a3a525`).
Its tested checkout is `ee77e99633be0ecf3d95e20e393049324061f327`.
The artifact's `record/artifacts/child-output.txt` reports:

```text
sandbox backend 'bwrap' not available: /usr/bin/bwrap missing on linux
18 failed, 1082 passed, 11 skipped, 2 warnings in 223.90s (0:03:43)
```

All 18 failures are in the new storage module. The parent observed exit 1;
the ownership record says `reason: completed`, `remaining: []`,
`test_tmpdir_removed: true`. This is a real hosted failure, not a stale base,
a timeout, or incomplete process cleanup. Local reproduction changed only
the two launcher binary constants to an absent owned fixture path, then ran
`pytest.main(['-q', 'tests/test_235_disk_backed_sandbox_temp.py'])`:

```text
18 failed, 16 passed in 0.42s
```

The unchanged complete development command listed in the plan executed on
this supported host: `438 passed, 1 skipped in 53.90s`. The skip remains the
original unavailable agent-runner control; every new storage control ran.
The exact current-base output preflight reported `output: PASS`,
`has_diff: yes`, `patch_bytes: 83107`, `limit_bytes: 98304`.

Recovery is blocked on permission to provision the existing Bubblewrap
runtime in hosted CI. A bounded question is in `ATTEMPT_ARCHIVE/question`.
Proposed Writes are `.github/workflows/test.yml` and its byte-identical
owner `docs/ci/activation-template.yml`, adding only runtime provisioning
and capability preflight to `worker` and `full`. An unapplied draft passed
the existing parallel workflow policy validator; raw evidence and the draft
remain under ignored `.cache/235-logs/`. No tests were skipped or weakened,
no production code or workflow was changed, and this recovery supplies no
new complete-gate PASS, independent judgment, protected delivery, or adoption.
