---
state: ready
depends_on_landed:
- 197-an-operator-session-survives-a-subscription-outage-without-paid-fallback
- 208-recovery-policy-and-shared-holds-preserve-authority
---

# Preserved Operator-agent recovery

## Outcome and scope

This implementation spec delivers **preserved operator-agent recovery** within the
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

### User Story 1 - Operator-agent recovery uses the actual native owner (Priority: P1)

As an operator, the same bounded recovery policy repairs my owned Operator agent
without killing other clients or losing its conversation and delegated work.

**Independent Test**: Actual192 owner with both qualified native bindings,
197 transition state, detached sessions and child-task preservation.

**Acceptance Scenarios**:

1. **Given** a confirmed qualified operator-agent incident, **When** recovery
   is authorized, **Then**192's exact owned generation is stopped/preserved and
   resumed once with current context and the same authorized task.
2. **Given** terminal closure or a different live native client, **When** the
   target is resolved, **Then** detached authorized work remains recoverable and
   an unrelated TUI/process can never be seized or killed.
3. **Given** memory pause, provider transition, pending decision or uncertain
   external action, **When** a restart is considered, **Then** those independent
   states remain intact and no new execution starts until its fence/authority
   conditions are satisfied.
4. **Given** failure, partial progress or true blocked-step completion after
   restart, **When** outcomes are observed, **Then** the same per-cause accounting/
   reset rules apply and child artifacts/history remain attributable.

## Functional Requirements

- **FR-001**: Operator-agent recovery MUST use the qualified native owner and preserve context, children and independent holds.

## Work Graph

```yaml
US1:
  depends_on: []
  implements:
  - FR-001
```

## Boundaries and qualification

Keep unrelated work, installed configuration, frozen factory routes, legacy
histories and existing quality checks intact. Consumer wiring and new-policy
activation remain assigned to their named owning stories; no foundation package
may report a downstream feature active. Production changes are factory tasks,
not authority for the refinement session to modify live services.
