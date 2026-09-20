---
state: ready
depends_on_landed:
- 192-one-launch-restores-the-operators-working-context
- 207-progress-evidence-distinguishes-loops-from-legitimate-waits
- 210-factory-recovery-preserves-the-original-coding-contract
- 206-native-session-ownership-consumes-terminal-results-once
---

# Live progress consumers

## Outcome and scope

This implementation spec delivers **live progress consumers** within the
operator-focused 0.7 release. Its assigned stories and acceptance scenarios
below are the complete implementation scope for this package.

The [release allocation](../../docs/operator-release-2026-09-19/story-allocation.md)
records every original story and its current owner. Shared interface producers
must land before their consumers; a planned interface is not an implemented
capability. Preserve the accepted behavior, quality gates and activation
boundaries in the [integration review](../../docs/operator-release-2026-09-19/integration-review.md).

The [accepted feature outcomes and exclusions](../../docs/operator-release-2026-09-19/feature-boundaries.md)
apply to these assigned slices (feature 193). Read them with this trio;
end-to-end release outcomes do not widen this package's story assignment.

## User Scenarios & Testing

### User Story 5 - Both agent roles expose actionable evidence through real consumers (Priority: P1)

As an operator, the assessment reaches the existing supervisor and status views
with enough evidence for bounded recovery or a useful decision.

**Independent Test**: Actual factory adapter and192 operator agent owner with162
supervision, fake providers, durable restart and guarded consumers.

**Acceptance Scenarios**:

1. **Given** supported factory and operator agent executions, **When** a detector
   transition occurs, **Then** the supervisor receives the exact role, work
   generation, operation, reason and qualified control reference once; it does
   not spawn a second owner or inspect an unrelated interactive client.
2. **Given** detector error, journal outage or malformed model-provided evidence,
   **When** monitoring continues, **Then** existing heartbeat, work preservation,
   gate/review authority and unrelated work remain intact; degraded detection
   is visible.
3. **Given** a confirmed incident or uncertainty attention request, **When** CLI
   and ordinary LAN status read it, **Then** both show the same evidence, gaps,
   timer and outcome;196 receives typed proposals, never executable payloads.
4. **Given** an unsupported client version or an old workflow history,
   **When** detection is enabled or replayed, **Then** capability/replay limits
   are explicit; support and recovery success are never claimed from prompt
   advice, fake fixtures or a successful restart command alone.

## Functional Requirements

- **FR-007**: Both roles' actual supervisor/status consumers MUST receive qualified typed evidence with failure isolation and compatibility.

## Work Graph

```yaml
US5:
  depends_on: []
  implements:
  - FR-007
```

## Boundaries and qualification

Keep unrelated work, installed configuration, frozen factory routes, legacy
histories and existing quality checks intact. Consumer wiring and new-policy
activation remain assigned to their named owning stories; no foundation package
may report a downstream feature active. Production changes are factory tasks,
not authority for the refinement session to modify live services.
