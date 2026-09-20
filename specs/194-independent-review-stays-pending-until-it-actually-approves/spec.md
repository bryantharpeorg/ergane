---
state: ready
depends_on_landed:
- 214-guidance-and-factual-answers-use-current-evidence
- 209-review-candidates-and-transports-have-exact-identity
- 195-a-launch-proves-its-runtime-policy-and-capabilities
---

# Pending review in all factory callers

## Outcome and scope

This implementation spec delivers **pending review in all factory callers** within the
operator-focused 0.7 release. Its assigned stories and acceptance scenarios
below are the complete implementation scope for this package.

The [release allocation](../../docs/operator-release-2026-09-19/story-allocation.md)
records every original story and its current owner. Shared interface producers
must land before their consumers; a planned interface is not an implemented
capability. Preserve the accepted behavior, quality gates and activation
boundaries in the [integration review](../../docs/operator-release-2026-09-19/integration-review.md).

The [accepted feature outcomes and exclusions](../../docs/operator-release-2026-09-19/feature-boundaries.md)
apply to these assigned slices (feature 194). Read them with this trio;
end-to-end release outcomes do not widen this package's story assignment.

## User Scenarios & Testing

### User Story 3 - A normal attempt waits for review without rebuilding or blocking unrelated work (Priority: P1)

As an operator, I can leave a finished candidate awaiting review while unrelated
approved work continues, and receive one actionable decision at the wait limit.

**Independent Test**: The real interpreter with time-skipping/fake activities
exercises outage, recovery, fifteen-minute boundary, capacity, restart and stale
results. Test the production workflow, not only the reference verification flow.

**Acceptance Scenarios**:

1. **Given** green gates and temporary reviewer failure on a normal attempt,
   **When** the workflow enters pending review, **Then** retain its candidate,
   schedule retries through one owner and do not add a builder failure, relaunch
   the builder, unlock dependent work or create a landing.
2. **Given** continuing temporary failure, **When** fifteen minutes from the first
   confirmed failure elapse, **Then** stop scheduling retries, preserve the
   candidate and open one decision through 196's durable hold contract; repeated
   errors, reconnects and provider recovery do not reset or silently resume it.
3. **Given** one node awaiting review and another independent approved node,
   **When** execution capacity is available, **Then** the scheduler can run the
   independent node without broad epic pause; waiting alone holds no execution
   slot, while actual resumed scoring still obeys capacity and owner limits.
4. **Given** reviewer recovery within the quiet window and unchanged valid
   evidence, **When** a matching actual PASS arrives, **Then** compose one final
   eligible result and continue normal landing without another builder or
   unnecessary gate run; real RETRY/FAIL with standing findings retains normal
   rework behavior.
5. **Given** a stale, duplicated, wrong-target or late outcome or authority
   revocation, **When** it is reconciled, **Then** it cannot approve a changed
   binding, create a second scorer or authorize new work after revocation;
   preserve all evidence and enforce the current action fence. Explicit batch
   stop revokes this continuation and safely stops its scorer; optional deadline
   expiry retains review authority for already-admitted stories only, including
   the existing operator-reply requirement for a paused review.

### User Story 4 - External completion and landing recovery obey the same review lifecycle (Priority: P1)

As an operator, I receive the same pending behavior for explicitly completed work
and a repaired landing candidate, without consuming another grant just to review.

**Independent Test**: Invoke both actual interpreter callers with outages and
resumption; assert provenance, attempt/landing counts, retained output and cleanup.

**Acceptance Scenarios**:

1. **Given** a valid explicit external completion, **When** required review is
   unavailable, **Then** preserve the supplied provenance and candidate, remain
   pending and neither accept nor kill it solely for the outage; a resumed review
   does not record another human implementation.
2. **Given** a completed landing-recovery attempt, **When** its reviewer is
   unavailable, **Then** keep that recovery's candidate pending without spending
   another landing recovery, opening a new builder attempt or re-enqueuing it.
3. **Given** a later actual verdict or invalidated evidence in either caller,
   **When** continuation occurs, **Then** the same identity/freshness/authority
   rules apply and final history/counters update exactly once at their proper
   boundary; existing deterministic failures remain failures.
4. **Given** host restart, explicit cancellation or uncertain scorer cleanup,
   **When** these non-normal callers resume or close, **Then** useful committed,
   uncommitted and untracked work remains retrievable and no competing execution
   starts before the existing owner fence is resolved.

## Functional Requirements

- **FR-006**: Normal review outages MUST not trigger builder rework or independent approval.
- **FR-007**: Temporary unavailability MUST retry quietly for fifteen minutes, then pause awaiting the exact operator reply.
- **FR-008**: Waiting review MUST not pause unrelated eligible work or bypass execution/credential capacity on resumption.
- **FR-009**: External completion and landing recovery MUST use the same lifecycle without repeated implementation or grants.

## Work Graph

```yaml
US3:
  depends_on: []
  implements:
  - FR-006
  - FR-007
  - FR-008
US4:
  depends_on: []
  depends_on_merged:
  - US3
  implements:
  - FR-009
```

## Boundaries and qualification

Keep unrelated work, installed configuration, frozen factory routes, legacy
histories and existing quality checks intact. Consumer wiring and new-policy
activation remain assigned to their named owning stories; no foundation package
may report a downstream feature active. Production changes are factory tasks,
not authority for the refinement session to modify live services.
