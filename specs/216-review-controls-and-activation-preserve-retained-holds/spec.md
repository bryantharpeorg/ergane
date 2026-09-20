---
state: ready
depends_on_landed:
- 194-independent-review-stays-pending-until-it-actually-approves
- 196-delegated-recovery-stops-at-its-authority-and-reports-the-outcome
---

# Review controls and final activation

## Outcome and scope

This implementation spec delivers **review controls and final activation** within the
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

### User Story 1 - Operator controls and new-policy activation preserve the hold (Priority: P1)

As an operator, I see pending review consistently and can resume its exact held
decision without an outage being mistaken for approval or a silent timeout kill.

**Independent Test**: Actual CLI/query/signal and versioned decision fixtures,
manifest parser and legacy/new replay histories prove the control path; no real
Telegram message, provider request or deployment is needed.

**Acceptance Scenarios**:

1. **Given** a held review, **When** status is read through CLI or the shared
   decision surface, **Then** it shows candidate, elapsed wait, current evidence,
   last failure, retry pause and the exact pending decision without mutation;
   ordinary epic resume alone does not consume that decision.
2. **Given** an explicit valid reply to that decision, **When** it permits resume,
   **Then** validate current authority and evidence, reconcile any old scorer,
   resume the same review under a new recorded quiet window and report the
   outcome; duplicate/stale/wrong-target replies cannot start another call.
   Fresh approval of a stopped/expired batch preserves the logical hold and
   rebinds its consumer generation; it does not answer the review decision or
   reuse an old reply. Candidate/input freshness still governs evidence reuse.
3. **Given** a new dispatch after activation or a historical payload,
   **When** it executes/replays, **Then** new required-review work uses the strict
   pending policy across both backends and all three callers, while historical
   commands and rows retain their original behavior.
4. **Given** unsupported worker capability, rollback or lost notification delivery,
   **When** work is admitted or a hold is restored, **Then** refuse incompatible
   new admission, preserve pending work/decisions and never translate the hold
   into approval, old expiry-to-kill, or background retries without a reply.

## Functional Requirements

- **FR-001**: Operator reads/replies MUST identify the exact candidate/decision and prevent stale or duplicate effects.
- **FR-002**: New-policy activation and rollback MUST preserve strict eligibility, compatible replay and retained holds.

## Work Graph

```yaml
US1:
  depends_on: []
  implements:
  - FR-001
  - FR-002
```

## Boundaries and qualification

Keep unrelated work, installed configuration, frozen factory routes, legacy
histories and existing quality checks intact. Consumer wiring and new-policy
activation remain assigned to their named owning stories; no foundation package
may report a downstream feature active. Production changes are factory tasks,
not authority for the refinement session to modify live services.
