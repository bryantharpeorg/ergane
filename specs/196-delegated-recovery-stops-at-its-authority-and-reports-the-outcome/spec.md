---
state: ready
depends_on_landed:
- 214-guidance-and-factual-answers-use-current-evidence
- 215-operator-agent-recovery-preserves-native-owner-fences
---

# Recovery integration and activation

## Outcome and scope

This implementation spec delivers **recovery integration and activation** within the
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

### User Story 7 - Integrated recovery obeys the same policy through restart and release (Priority: P1)

As an operator, automatic recovery reduces intervention without weakening
review, batch control, preservation or meaningful escalation.

**Independent Test**: Actual integrated workflows/owners with replay, race and
policy compatibility tests, followed by199's later authorized pilot.

**Acceptance Scenarios**:

1. **Given** both agent roles and all accepted incident classes, **When** the
   registered consumers run, **Then** assessments, actions, counters, startup
   clocks and holds form one attributable chain with no duplicate owner.
2. **Given** stop/deadline/resume, provider recovery, late review PASS or multiple
   holds racing, **When** continuation is evaluated, **Then** each current
   authority/hold is honored and preserved work/consumed grants survive.
3. **Given** old histories and new-policy rollout/rollback, **When** workers
   serve them, **Then** recorded semantics remain replayable and disabling new
   automation cannot kill held work or restore an expired grant.
4. **Given** the exact release candidate, **When** qualification is prepared,
   **Then** actual owning-boundary negative controls, all required gates/review/
   landing evidence and the D39 pilot remain required; fewer alerts alone is
   insufficient.

## Functional Requirements

- **FR-008**: Integrated recovery MUST preserve replay/rollout compatibility, quality and exact release qualification.

## Work Graph

```yaml
US7:
  depends_on: []
  implements:
  - FR-008
```

## Boundaries and qualification

Keep unrelated work, installed configuration, frozen factory routes, legacy
histories and existing quality checks intact. Consumer wiring and new-policy
activation remain assigned to their named owning stories; no foundation package
may report a downstream feature active. Production changes are factory tasks,
not authority for the refinement session to modify live services.
