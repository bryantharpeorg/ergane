# Plan: private disk scratch for both Bubblewrap execution boundaries

## Source review and existing owners

Reviewed accepted source: `45fb9089beb4a9e239853a9c84685538295c28c6`; anchors
re-validated by symbol at `e223beea` on 2026-10-12. Recheck these symbols at the
assignment base.
The selected, landed #195 readiness contract is the dependency. Accepted
source already contains #190 confinement qualification; preserve its controls
without adding historical #190 stories to this release selection.

- `factory/workgraph/adapter.py:430` — `BwrapBackend`; `_build_argv` currently mounts `/tmp` with `--tmpfs`, and `launch` owns the actual async spawn.
- `factory/workgraph/adapter.py:1247` — `SharedAttemptPolicy.run_attempt`; existing monitoring, finalization, archival and process reaping own termination semantics. Resolve the enclosing lifecycle class by this method if a line moves.
- `factory/workgraph/adapter.py:1850` — `SharedAttemptPolicy._finalize_current`; retain its credential ownership and process-death fences.
- `factory/verify/gates.py:555` — `BwrapGateExecutor`; `run`, `_reclaim` and `_build_argv` own the synchronous gate's process and mount lifecycle.
- `factory/workgraph/confinement.py:64` — `build_confinement_profile`; qualification is derived from actual launcher arguments and compares exact mount facts through `preflight_confinement_profile`.
- `factory/registry.py:159` — `resolve_state_home`; use the existing resolved engine state-home authority for a factory-owned scratch parent. Do not derive the parent from host `/tmp`, the target's writable worktree or a child-provided environment value.
- `tests/conftest.py:756` — `pytest_configure`; its unique session bases prevent nested pytest cleanup from deleting a live parent's fixtures. This file and that protection are outside implementation Writes.

## US1 design

Add one shared, small lifecycle owner in `factory/sandbox_scratch.py` and use
it for both production boundaries. Resolve the private scratch parent as
`resolve_state_home() / "ergane" / "sandbox-scratch"`, consistent with the
existing registry and supervision state layout; the resolver returns the XDG
state base, not an already suffixed Ergane directory. Validate its actual
filesystem backing and allocate a unique mode-0700 leaf for each execution. The trusted host-side
launcher selects it. A leaf is never reused for another attempt or gate.
Injection seams for unit tests must not become a child-controlled production
path override. A RAM-backed or unprovable root is an explicit refusal, not a
reason to silently restore tmpfs. Handle unavailable/full storage through the
existing infrastructure-error surfaces and retain the true child outcome.

Replace only the general `/tmp` tmpfs mount with a bind of that owned leaf.
Keep the small, intentional negative overlays that mask the subscription
owner and the existing gate-home credential boundary. Preserve environment
construction, namespace flags, read-only parent mounts, writable worktree
and Git plumbing, toolchain/cache binds and target isolation. The scratch
parent and sibling leaves must not become writable or readable to the child.
Inspect actual mount ordering where a test worktree itself lies below `/tmp`.

Allocation and release belong to the actual execution lifecycle, not to
argv inspection. `_build_argv` and confinement profile construction must not
leak directories or allocate a different identity on every comparison. Bind
the exact scratch lease into the launch/profile relationship; do not ignore
all `/tmp` mount mismatches or replace exact source checking with a wildcard.
Existing calls that inspect the mount set need an explicit inspectable lease
or equivalent pure representation. A production launch proves the allocated
leaf identity again before using it.

For agents, integrate release into existing normal, exception, cancellation,
pre-agent refusal and retained-owner branches. For gates, use a finally path
around spawn/wait/reap/drain. Preserve current process-group termination and
prove the tree is dead before cleanup. Parent-process exit alone is not proof
that all descendants stopped. Preserve stdout/stderr/transcripts, native
gate results and declared diagnostic artifacts under their existing retention
contracts, outside scratch, and record compact non-secret scratch lifecycle
facts there. Do not archive all temporary fixtures as diagnostic evidence.
Cleanup removes only the allocated leaf whose ownership/identity is still
proven, using symlink-safe operations. It never scans or prunes host `/tmp` or
other attempts. If ownership or process death is uncertain, retain the leaf
and report the reason. A worker crash may leave such an explicitly owned
orphan for later reconciliation; this story does not add an automatic global
janitor or change retry policy.

No test, selection, timeout, memory ceiling, model, runner, credential route,
manifest schema, verification database or workflow policy changes are allowed.
Host-backend semantics remain unchanged. This correction changes disk scratch
storage and its bounded lifecycle, not the scope of what the child may reach.

## Verification and cost

Add `tests/test_235_disk_backed_sandbox_temp.py` for shared ownership and both
real launch paths. Use tiny deterministic credential-free children and bounded
files; do not reproduce the incident by allocating tens of gigabytes. Positive
controls read the child's actual mount facts and match bytes in its host leaf
while the child is live; cleanup controls inspect after-minus-before path
identities. Include two simultaneous leases, distinct attempt/gate identities,
normal failure, timeout, cancellation, spawn failure, symlink/root replacement,
full/unavailable storage, and retained-owner uncertainty. Confirm diagnostics
survive removal and a sibling sentinel survives every negative case.

Real mount qualification must run on a supported host with Bubblewrap and a
proven disk-backed test root. Nested sandbox limitations or unavailable host
capabilities are explicitly recorded; they are not counted as proof. The
independent Operator release check must execute both production boundaries
on the supported worker host after the in-flight attempt is over. In ordinary
unit controls inject owned filesystem/process seams without inspecting or
mutating shared host state. Keep all original test IDs and meaningful checks;
adapt only the declared tmp-storage expectation and ownership fixtures in
existing tests. A tmpfs policy fixture must still refuse rather than be relabeled
disk-backed. Do not introduce skips that hide the new storage behavior.

On 2026-10-12 the Operator widened Writes by seven existing test modules
(`test_a_gate_that_writes_does_not_pass.py`, `test_verify_activities.py`,
`test_verification_sweep.py`, `test_237_parallel_gate.py`,
`test_codex_declared_runtime_wiring.py`, `test_gates.py`, `test_us4_boundary.py`).
The first 235 epic proved their fixtures root scratch or state under a tmpfs
`tmp_path` that the new disk-only check correctly refuses. In them, adapt only
those owned disk fixtures and the direct-launch lease cleanup. Keep every
original assertion and test ID.

One story, six scenarios, nine tasks. Prefer complete judged output below
65,536 bytes; the existing 98,304-byte hard limit remains. Keep raw logs outside
the patch and commit concise actual commands, outcomes, filesystem/source
identities and lifecycle evidence. Stop for scope refinement before changing
additional production behavior; do not weaken old controls to fit the patch.

**Writes**:
- `factory/sandbox_scratch.py`
- `factory/workgraph/adapter.py`
- `factory/verify/gates.py`
- `factory/workgraph/confinement.py`
- `tests/test_235_disk_backed_sandbox_temp.py`
- `tests/test_sandbox_mount_set.py`
- `tests/test_toolchain_discovery.py`
- `tests/test_us3_boundary.py`
- `tests/test_us5_gates.py`
- `tests/test_164_us2_sandbox_launch.py`
- `tests/test_161_us1_deployment.py`
- `tests/test_190_us2_confinement.py`
- `tests/test_a_gate_that_writes_does_not_pass.py`
- `tests/test_verify_activities.py`
- `tests/test_verification_sweep.py`
- `tests/test_237_parallel_gate.py`
- `tests/test_codex_declared_runtime_wiring.py`
- `tests/test_gates.py`
- `tests/test_us4_boundary.py`
- `specs/235-sandbox-temporary-files-use-private-disk-storage/artifacts/us1-evidence.md`

**Development**: `uv run pytest -q tests/test_235_disk_backed_sandbox_temp.py tests/test_sandbox_mount_set.py tests/test_toolchain_discovery.py tests/test_us3_boundary.py tests/test_us5_gates.py tests/test_164_us2_sandbox_launch.py tests/test_161_us1_deployment.py tests/test_190_us2_confinement.py tests/test_a_gate_that_writes_does_not_pass.py tests/test_verify_activities.py tests/test_verification_sweep.py tests/test_237_parallel_gate.py tests/test_codex_declared_runtime_wiring.py tests/test_gates.py tests/test_us4_boundary.py`.
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline` and actual supported-host storage qualification.

## Named traps

- **Hosted runners have no Bubblewrap.** The first two 235 epics' live-mount tests in `tests/test_235_disk_backed_sandbox_temp.py` passed on this factory host, then failed 18 cases on hosted shard `full-6` with exit 127, "sandbox backend 'bwrap' not available: /usr/bin/bwrap missing" (PR #826, runs 38348186159 and 38352063358). Follow the repository's existing convention for live Bubblewrap tests, `@pytest.mark.skipif(not BWRAP_PRESENT, reason="bwrap not installed")` as `tests/test_us5_gates.py`, `tests/test_155_us4_codex_toolchain.py` and `tests/test_160_us2_codex_attempt_evidence.py` already do. Guard only the cases that execute real Bubblewrap; every injected-seam control stays unguarded. Real-mount proof comes from the factory's local full gate on this supported host, which has Bubblewrap; record that host fact in the evidence. Do not provision Bubblewrap in CI or edit `.github/workflows/*` or `docs/ci/activation-template.yml`.
- **Start from the prior implementation.** The second 235 epic's work passed the local full gate and the judge twice and failed only the hosted cases above. It is kept at `archive/factory/235-sandbox-temporary-files-use-private-disk-storage/us1/aa4a4cbd47ab` in the target repository and on origin. Begin by bringing over its non-`salvage` commits onto your base, re-verify them, then add the guards. Do not re-derive the storage change from scratch.

- **tmpfs bytes count as memory**: a private namespace does not make its temporary files disk-backed. Inspect real filesystem backing and host-side byte identity.
- **Reclaimable cache is not zero memory**: disk storage still uses process memory and reclaimable page cache. Do not invent a global-RSS performance threshold or claim restored story latency from this change.
- **Parent exit is not child-tree death**: reap through the existing lifecycle before removing scratch; uncertainty retains ownership and evidence.
- **Profile construction must not allocate another mount**: reuse an exact invocation lease and preserve independent mount-substitution refusals.
- **A new /tmp cannot erase the owner mask**: preserve the small negative tmpfs overlays for durable credentials and gate home.
- **Only owned residue may be removed**: recalled lesson `3157c0b3-9356-4999-ae27-ff968c118f87` requires identity-based before/after controls; unrelated qualification clones are never cleanup targets.
- **Timeout can contain earlier assertion failures**: recalled lesson `4c38d1c7-47ec-497b-9ca9-a1d9189154b0`; retain failure and resource-pressure facts separately.
- **Planning is not a hot patch**: no current attempt is restarted or remounted; deploy the accepted change only through the supported path after an empty producing/decision floor is proven.

## Approved planning admission

Admitted on 2026-10-12 as one of the two remaining 0.7 stories (D-069), beside
251. It no longer waits on 233 (deferred to 0.8) and is not a prerequisite of
222, which the release checklist replaces. Live activation/pilot, keep-active
and promotion stay outside this story.

## Refinement Record

```yaml
version: 1
reviewed_revision: 45fb9089beb4a9e239853a9c84685538295c28c6
stories:
  US1:
    tests:
    - path: tests/test_235_disk_backed_sandbox_temp.py
      status: new
      disposition: add
      assertion: Both real disk-backed launch paths, exact confinement, lifecycle and evidence retention.
      decision: Add the approved storage/lifecycle regression.
    - path: tests/test_sandbox_mount_set.py
      status: existing
      disposition: preserve
      assertion: Preserve all existing meaningful launch, mount, credential and termination controls.
      decision: Adapt only tmp-storage and owned test-fixture expectations; do not remove protection assertions.
    - path: tests/test_toolchain_discovery.py
      status: existing
      disposition: preserve
      assertion: Preserve all existing meaningful launch, mount, credential and termination controls.
      decision: Adapt only tmp-storage and owned test-fixture expectations; do not remove protection assertions.
    - path: tests/test_us3_boundary.py
      status: existing
      disposition: preserve
      assertion: Preserve all existing meaningful launch, mount, credential and termination controls.
      decision: Adapt only tmp-storage and owned test-fixture expectations; do not remove protection assertions.
    - path: tests/test_us5_gates.py
      status: existing
      disposition: preserve
      assertion: Preserve all existing meaningful launch, mount, credential and termination controls.
      decision: Adapt only tmp-storage and owned test-fixture expectations; do not remove protection assertions.
    - path: tests/test_164_us2_sandbox_launch.py
      status: existing
      disposition: preserve
      assertion: Preserve all existing meaningful launch, mount, credential and termination controls.
      decision: Adapt only tmp-storage and owned test-fixture expectations; do not remove protection assertions.
    - path: tests/test_161_us1_deployment.py
      status: existing
      disposition: preserve
      assertion: Preserve all existing meaningful launch, mount, credential and termination controls.
      decision: Adapt only tmp-storage and owned test-fixture expectations; do not remove protection assertions.
    - path: tests/test_190_us2_confinement.py
      status: existing
      disposition: preserve
      assertion: Preserve all existing meaningful launch, mount, credential and termination controls.
      decision: Adapt only tmp-storage and owned test-fixture expectations; do not remove protection assertions.
    preserved_behavior:
    - Bubblewrap confinement, credential owner masking, complete process reaping and exact mount identity.
    - Original gate/model/deadline/routing/evidence/verification and protected delivery contracts.
    - Every prior release story, scenario, task, failure and retained source identity.
    checks:
      development:
      - uv run pytest -q tests/test_235_disk_backed_sandbox_temp.py tests/test_sandbox_mount_set.py tests/test_toolchain_discovery.py
        tests/test_us3_boundary.py tests/test_us5_gates.py tests/test_164_us2_sandbox_launch.py tests/test_161_us1_deployment.py
        tests/test_190_us2_confinement.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - Actual supported-host agent and gate mounts, disk bytes, private isolation and post-termination cleanup.
    writes:
    - factory/sandbox_scratch.py
    - factory/workgraph/adapter.py
    - factory/verify/gates.py
    - factory/workgraph/confinement.py
    - tests/test_235_disk_backed_sandbox_temp.py
    - tests/test_sandbox_mount_set.py
    - tests/test_toolchain_discovery.py
    - tests/test_us3_boundary.py
    - tests/test_us5_gates.py
    - tests/test_164_us2_sandbox_launch.py
    - tests/test_161_us1_deployment.py
    - tests/test_190_us2_confinement.py
    - specs/235-sandbox-temporary-files-use-private-disk-storage/artifacts/us1-evidence.md
    shared_writes: []
    open_questions: []
```
