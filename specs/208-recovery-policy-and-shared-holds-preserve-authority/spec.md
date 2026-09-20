---
state: ready
depends_on_landed:
- 207-progress-evidence-distinguishes-loops-from-legitimate-waits
- 202-batch-records-and-quiet-observation-have-durable-identity
- 209-review-candidates-and-transports-have-exact-identity
---

# Recovery policy and shared holds

## Outcome and scope

This implementation spec delivers **recovery policy and shared holds** within the
operator-focused 0.7 release. Its assigned stories and acceptance scenarios
below are the complete implementation scope for this package.

The [release allocation](../../docs/operator-release-2026-09-19/story-allocation.md)
records every original story and its current owner. Shared interface producers
must land before their consumers; a planned interface is not an implemented
capability. Preserve the accepted behavior, quality gates and activation
boundaries in the [integration review](../../docs/operator-release-2026-09-19/integration-review.md).

The [accepted feature outcomes and exclusions](../../docs/operator-release-2026-09-19/feature-boundaries.md)
apply to these assigned slices (feature 196). Read them with this trio;
end-to-end release outcomes do not widen this package's story assignment.

## User Scenarios & Testing

### User Story 1 - Deterministic recovery policy preserves cause history and authority (Priority: P1)

As an operator, the system can state exactly what it may recover and why another
automatic action is or is not allowed.

**Independent Test**: Versioned policy/state transitions with duplicate evidence,
cause changes, blocked-step completion and reserved-action negative controls.

**Acceptance Scenarios**:

1. **Given** a qualified193 incident and current mandate, **When** a remedy is
   proposed, **Then** deterministic policy permits only an isolated approved
   action with exact identity, preservation and control preconditions; broader
   service/install/credential/product/discard actions remain human decisions.
2. **Given** two executed failed remedies for the same cause, **When** another
   is proposed, **Then** it is refused and held; distinct proven causes retain
   separate histories and renamed symptoms cannot mint another allowance.
3. **Given** restart, fresh output, partial progress or provider/batch resume,
   **When** history is reconciled, **Then** counts persist; only trusted evidence
   of passing the declared blocked step closes/reset its cause histories.
4. **Given** confirmed non-start, unknown execution or remedy start without
   established progress, **When** outcomes are classified, **Then** startup wait,
   in-doubt action and running recovery remain distinct from a failed or
   successful completed recovery.

### User Story 2 - New hold policies preserve work and settle one exact decision (Priority: P1)

As an operator, an exhausted or deliberately paused operation stays safely held
until I answer, without an old expiry rule killing it.

**Independent Test**: Actual escalation workflow/store/client under replay and
time-skipping with undelivered decisions, duplicate/stale replies and old history.

**Acceptance Scenarios**:

1. **Given** a new recovery/review/memory hold, **When** it is created, **Then**
   work/consumer generation and offered actions are persisted before delivery,
   and repeated creation returns the same pending decision.
2. **Given** failed notification or prolonged silence, **When** time passes,
   **Then** new-policy work remains preserved and held; old expiry/undelivered
   histories retain their original versioned outcome.
3. **Given** a reply duplicated across CLI/Telegram/LAN or bound to stale/
   wrong-target authority, **When** settlement occurs, **Then** only one current
   offered choice can settle and the consumer rechecks authority before any effect.
4. **Given** stop, deadline drain, fresh batch approval or another independent
   hold, **When** a reply arrives, **Then** its own exact continuation is allowed
   or refused without reviving revoked work or answering another decision.

## Functional Requirements

- **FR-001**: Recovery authorization MUST be deterministic, scoped and restricted to the accepted action set.
- **FR-002**: Per-cause two-failure history/reset MUST follow D16/D18 and distinguish startup, execution and uncertainty.
- **FR-003**: Versioned holds MUST preserve affected work and settle current exact offered decisions once.

## Work Graph

```yaml
US1:
  depends_on: []
  implements:
  - FR-001
  - FR-002
US2:
  depends_on: []
  depends_on_merged:
  - US1
  implements:
  - FR-003
```

## Boundaries and qualification

Keep unrelated work, installed configuration, frozen factory routes, legacy
histories and existing quality checks intact. Consumer wiring and new-policy
activation remain assigned to their named owning stories; no foundation package
may report a downstream feature active. Production changes are factory tasks,
not authority for the refinement session to modify live services.
