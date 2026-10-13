---
state: landed
depends_on_landed:
- 195-a-launch-proves-its-runtime-policy-and-capabilities
---

# Sandbox temporary files use private disk storage

## Approved scope and evidence

The Operator approved the Bubblewrap move to disk-backed temporary storage on
2026-10-04. Keep the existing runtime and isolation; replace the agent and
verification gate's RAM-backed `/tmp` with a private disk-backed directory
owned by that individual execution. Preserve diagnostic evidence and clean
completed scratch only after its process tree is proven dead.

During #233 attempt 1, 64 private pytest temporary directories occupied
42,808,184,832 bytes. The worker charged approximately 31.7 GB of resident
shared memory plus 11.4 GB swapped memory. Its shared service group crossed
its 32 GiB soft limit; the actual test process waited in
`mem_cgroup_handle_over_high`, while Temporal database operations timed out.
These observations justify this storage correction, not a claim that every
failed test is caused by memory pressure. All earlier failed outcomes remain.

Production implementation is factory-delivered as one of the two remaining
0.7 stories (D-069); no attempt is in flight at dispatch. No live namespace is remounted, no memory limit is raised,
and no active attempt, old evidence, verification history or credential store
is changed by planning admission. Existing gates, deadlines, model routing,
independent judgment, protected delivery and factual attestation remain.

## User Scenarios & Testing

### User Story 1 - Temporary test data lives on private disk with an owned lifecycle (Priority: P1)

As an Operator, I can run agents and complete verification suites without
retained temporary fixture files consuming their entire size in RAM, while
preserving each execution's confinement, termination and evidence contracts.

**Independent Test**: Exercise both actual production Bubblewrap launch paths
with small credential-free children on a proven disk-backed fixture root.
Inspect their actual mount facts and host-side byte identity, exercise
concurrent isolation and terminal cleanup, and retain exact outcomes and
negative controls. No model or provider call is needed by the tests.

**Acceptance Scenarios**:

1. **Given** a valid private disk-backed scratch root, **When** an agent attempt or verification gate launches through its actual production Bubblewrap path and writes a bounded file under `/tmp`, **Then** the file exists with identical bytes in that execution's unique host scratch directory, the actual `/tmp` backing is disk-backed, and the other execution gets a distinct initially empty directory.
2. **Given** two live executions and planted sibling, host and credential-owner sentinels, **When** each child reads and writes its own temporary files, **Then** neither can access the other's scratch or unrelated host temporary files, existing read-only parents and credential-owner masking remain effective, and confinement qualification still detects an independently substituted scratch source or mount.
3. **Given** successful, failed, timed-out, cancelled and spawn-refused launches, **When** the existing lifecycle finishes, **Then** original exit and termination facts plus existing diagnostic evidence are retained outside scratch, only the proven-dead execution's owned scratch is removed, and no running sibling or unrelated directory is changed; cleanup failure or uncertain ownership is reported without inventing successful cleanup or changing the original test outcome.
4. **Given** a memory-backed, inaccessible, unowned or replaced scratch root/leaf, **When** allocation, launch or cleanup checks it, **Then** the operation refuses with an attributable non-secret diagnostic before unsafe use, never falls back to shared host `/tmp`, tmpfs or unsandboxed execution, and never follows a replacement symlink to delete foreign bytes.
5. **Given** repeated bounded child runs that create real temporary fixture data, **When** they finish in one worker lifetime, **Then** completed owned scratch directories do not accumulate, retained diagnostics remain readable, measured filesystem facts prove disk storage, and tests inspect only paths created by their own run rather than global host residue or a fabricated memory-performance threshold.
6. **Given** the complete correction, **When** original launch, toolchain, credential-owner, process-reaping, confinement and gate controls plus the unchanged complete gates and independent judge execute, **Then** every original meaningful contract remains enforced, a real supported-host launch proves the new storage path for both boundaries, and protected source/merge-group/push delivery and factual attestation remain required before adoption.

## Functional Requirements

- **FR-001**: Agent and verification sandboxes MUST use separate private disk-backed `/tmp` directories for each actual execution.
- **FR-002**: Existing namespace, filesystem, credential-owner and exact confinement checks MUST remain effective.
- **FR-003**: Scratch ownership and lifecycle MUST be explicit; cleanup MUST follow process-tree termination and preservation of existing required evidence.
- **FR-004**: Unsafe or unavailable storage and cleanup uncertainty MUST fail closed without an implicit runtime or storage fallback.
- **FR-005**: Repeated completed executions MUST release their owned scratch without deleting unrelated or still-live state.
- **FR-006**: Complete original verification, independent judgment, protected delivery and actual supported-host storage evidence MUST remain required.

## Work Graph

```yaml
US1:
  depends_on: []
  implements:
  - FR-001
  - FR-002
  - FR-003
  - FR-004
  - FR-005
  - FR-006
```
