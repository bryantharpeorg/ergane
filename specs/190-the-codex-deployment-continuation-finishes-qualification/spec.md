---
state: landed
depends_on_landed:
  - 159-a-subscription-credential-has-one-durable-owner
  - 160-each-codex-attempt-owns-its-evidence
  - 180-subscription-ownership-reaches-every-release-boundary
# Source-attested 2026-09-15. The continuation's four immutable stories landed
# through the native queue at US1 7365d52c (#596), US2 caba2553 (#597), US3
# 96ef1d4c (#598), and US4 01b999d1 (#599). The final US4 attempt passed its
# complete deterministic gate and independent judge; pull-request run
# 34986347950 and merge-group run 34988649877 both passed. GitHub merged the
# exact verified merge-group commit 01b999d1, whose parent is 96ef1d4c and
# whose tree is bef01ec4. Independent landed qualification passed all twelve
# focused packet/event/public-landing controls. This attests the immutable 190
# continuation; spec 161 remains deferred history and is neither replayed nor
# rewritten.
---

# Feature Specification: the Codex deployment continuation finishes qualification

**Created**: 2026-09-15

## Why this continuation exists

Spec 161 US2 landed through PR 594 as
`04d104d87cc021bbda2af357102a22f6b1b1ff8e` and is never replayed. US1 passed
the factory gate and independent judge on its first attempt, but its first
hosted check froze and timed out. An unchanged retry then supplied the missing
deterministic evidence: 6,840 tests passed and the new
`test_regeneration_and_uninstall_preserve_durable_owner_files` failed because
it called production `uninstall` without injecting the `open_epics` seam.
Hosted CI therefore attempted to connect to localhost port 7233.

US2 moved the base while that retry ran. The factory correctly classified US1
as `BASE_MOVED` and started its one debugger recovery, but that recovery
merged only the landed US2 files. Neither the failing test nor
`factory/supervision/units.py` changed, so another hosted failure was certain.
The operator used the already-granted kill/retry authority to stop the doomed
gate. Existing story numbers are immutable: this continuation gives repaired
US1 and the three never-started slices new identities.

This spec preserves spec 161's approved scope and decisions. It targets only
the current systemd-user worker, host `BwrapBackend`, selected installed
standalone Codex, and the approved private non-landing PaperPelican pilot.
It does not change the live worker, unit, model, route, credential, container
deployment, merge-queue eligibility, release workflow or future default.

## User Scenarios & Testing

### User Story 1 - The declared owner deployment is hermetic in hosted CI (Priority: P1)

As an installer, I receive the already-built narrow owner declaration without
a regression test depending on an ambient Temporal service.

**Independent Test**: Reconstruct the exact spec-161 US1 source diff on the
landed US2 base, run its deployment/uninstall tests with every Temporal address
closed, then run the full repository gate under the same no-service condition.

**Acceptance Scenarios**:

1. **Given** the spec-161 US1 salvage and landed US2 tree, **When** the
   continuation integrates them, **Then** the resulting production diff
   preserves the declared read-only bootstrap source, host-global owner state,
   one staged child copy, and negative owner/home boundary without duplicating
   or weakening US2's toolchain contract.
2. **Given** gateway-only or Claude-only deployment, absent/inaccessible/
   wrong-mode/mismounted sources, and generated-artifact verification, **When**
   the recovered implementation is tested, **Then** the original spec-161 US1
   acceptance matrix remains green with stable redacted refusal codes and no
   secret-bearing environment value.
3. **Given** regeneration and uninstall tests in a process with no Temporal
   server, **When** lifecycle behavior is exercised, **Then** the test injects
   the supported open-epic seam, preserves operator credentials and valid
   durable generations, removes only digest-owned declarations, and performs
   no network connection.
4. **Given** the exact hosted failure and a clean service-free checkout, **When**
   focused tests and the declared full gate run, **Then** the former
   localhost-port-7233 failure is green and no test result depends on whether a
   developer machine happens to run Temporal.

### User Story 2 - Startup proves confinement before dispatch (Priority: P1)

As an operator, I know the actual worker process path confines Codex even though
the CLI receives a permission-bypass flag inside that outer boundary.

**Independent Test**: Run a synthetic task through the real production launch
builder and process-group path, proving allowed worktree/node-home behavior,
denied owner/outside reads, archive finalization and descendant reap.

**Acceptance Scenarios**:

1. **Given** the selected systemd-user worker and host-bwrap deployment, **When**
   the production launch builder runs a harmless local probe, **Then** the child
   can use its worktree and declared tools but cannot read the owner store or an
   outside canary.
2. **Given** one changed confinement profile, mount, executable, payload fact
   or worker revision, **When** preflight evaluates it, **Then** dispatch refuses
   with the mismatched fact and adds no bypass or unconfined fallback.
3. **Given** cancellation with a spawned descendant, **When** the production
   termination path runs, **Then** the process group is reaped, current-attempt
   evidence is finalized, and owner fencing completes only after no child
   remains.

### User Story 3 - Governance permits execution but never private landing (Priority: P1)

As an operator, I can authorize the exact private account-backed pilot without
claiming that PaperPelican can use GitHub's native merge queue.

**Independent Test**: Apply the approved governance amendment and evaluate the
complete declared/observed target matrix with every forge mutation seam denied.

**Acceptance Scenarios**:

1. **Given** the decision log still ends at D-056, **When** the approved
   amendment lands, **Then** it appends the next immutable decision and derived
   constitution minor version while preserving all earlier bytes, separating
   runner from credential route, retaining unknown subscription cost,
   independent gateway judging, and Claude/gateway rollback.
2. **Given** the exact declared `bryantharpeorg/paperpelican` target, observed
   organization ownership, private visibility, subscription route and frozen
   `halt_after_pass: true`, **When** readiness runs, **Then** account execution
   is allowed but every proposal, push, PR, ruleset, queue and landing mutation
   remains unreachable.
3. **Given** a non-halting private run, user-owned target, public
   account-backed target, mismatch, unavailable facts or undeclared pilot,
   **When** readiness runs, **Then** it refuses before mutation and unchanged
   D-007/D-049 merge-queue eligibility still accepts only organization-owned
   public repositories.
4. **Given** an existing public gateway-routed target, **When** the same controls
   run, **Then** its behavior remains unchanged.

### User Story 4 - The private pilot and public landing proof remain separate (Priority: P1)

As the release operator, I receive one redacted account-backed execution record
and one independently derived public gateway landing record without conflating
them.

**Independent Test**: Re-derive every private field from the named halting
PaperPelican execution and every landing field from the separately named public
native merge group, with no credential or private repository content exposed.

**Acceptance Scenarios**:

1. **Given** the approved isolated PaperPelican clone, settled owner, exact
   deployed worker/toolchain/model and immutable `halt_after_pass: true`,
   **When** one small account-backed story runs, **Then** Codex searches, edits,
   gates, commits, archives, persists any refreshed generation, passes the
   independent judge, stops at `PASSED`, creates no proposal/PR/push/queue/
   landing action, and removes its worktree.
2. **Given** controlled startup refusal, ordinary retry, auth refusal, question,
   timeout/cancel and route-transition exercises, **When** the pilot matrix
   completes, **Then** each outcome belongs to the correct attempt and leaves no
   credential, rollout, unexplained charge or route residue.
3. **Given** controlled ordinary gateway failures, **When** the configured
   ladder selects the approved Codex subscription upper rung, **Then** the
   declared persona/model/route runs within existing bounds, retains the
   independent judge and non-landing stop, and needs no per-use approval;
   absent/disabled/exhausted controls retain existing behavior.
4. **Given** the supported Codex version's redacted event stream, **When**
   accepted by spec 160's decoder, **Then** stdout/stderr separation, current
   thread/turn, final message, failure/question classes and usage completeness
   are proven without raw private content.
5. **Given** a separately selected public gateway execution, **When** the final
   packet is assembled, **Then** its exact PR head, native merge-group candidate,
   required check and merged git identity are independently re-derived and the
   packet states explicitly that no account-backed private execution landed.
6. **Given** any missing account, target, model, confinement, refresh,
   non-landing stop or public landing identity, **When** qualification evaluates
   the packet, **Then** it remains held/failed and cannot switch defaults.

## Functional Requirements

- **FR-001**: The landed spec-161 US2 tree MUST remain the baseline and MUST NOT
  be replayed.
- **FR-002**: The recovered US1 implementation MUST preserve the narrow
  host-policy/staged-child credential boundary and all original regression
  cells.
- **FR-003**: Regeneration and uninstall tests MUST inject open-epic state and
  MUST pass with Temporal unavailable; factory gates MUST NOT depend on an
  ambient live service.
- **FR-004**: Regeneration and uninstall MUST preserve operator credentials and
  valid durable generations while removing only digest-owned declarations.
- **FR-005**: Synthetic qualification MUST exercise the production launch
  builder and prove allowed access, denied owner/outside access, payload facts
  and exact worker revision.
- **FR-006**: Deployment mismatch MUST refuse without weakening confinement or
  adding a bypass.
- **FR-007**: Cancellation MUST reap descendants, finalize current-attempt
  evidence and satisfy owner fencing.
- **FR-008**: The approved governance change MUST append rather than edit
  history, distinguish runner from route, retain unknown subscription usage,
  independent judging and rollback, and authorize only the exact private
  non-landing pilot.
- **FR-009**: Private account execution MUST require the exact declaration,
  observed organization/private facts, subscription route and frozen halt;
  it MUST confer no landing eligibility.
- **FR-010**: D-007/D-049 and `repository_can_host_merge_queue` MUST remain
  unchanged; every non-approved matrix cell MUST refuse before mutation.
- **FR-011**: The real pilot MUST use the approved isolated target, exact
  deployment and account-backed route and MUST terminate at `PASSED` before
  every landing action.
- **FR-012**: Pilot evidence MUST name immutable worker, CLI, model, route,
  target, story, attempt, judge and non-landing identities while excluding
  credentials and private repository content.
- **FR-013**: The pilot matrix MUST prove refusal, retry, auth, question,
  timeout/cancel and automatic ladder-transition behavior within existing
  bounds.
- **FR-014**: The supported-version event artifact MUST satisfy spec 160's
  current-attempt decoding contract.
- **FR-015**: Public gateway landing evidence MUST be independently re-derived
  and labelled as a separate execution; no account-backed private attempt may
  be described as landed.
- **FR-016**: Missing evidence MUST hold rollout and MUST NOT cause a default
  switch.
- **FR-017**: This epic MUST NOT modify a live worker/unit, container route,
  model, provider route, release workflow or package publication state.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-017]
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-005, FR-006, FR-007, FR-017]
US3:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-008, FR-009, FR-010, FR-017]
US4:
  depends_on: []
  depends_on_merged: [US2, US3]
  implements: [FR-011, FR-012, FR-013, FR-014, FR-015, FR-016, FR-017]
```

Run this graph with one active node. The merge edges protect shared deployment
and governance surfaces; they do not authorize any private landing or live
worker mutation.
