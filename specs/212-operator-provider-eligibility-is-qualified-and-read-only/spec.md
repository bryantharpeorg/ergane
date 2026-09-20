---
state: ready
depends_on_landed:
- 192-one-launch-restores-the-operators-working-context
- 207-progress-evidence-distinguishes-loops-from-legitimate-waits
---

# Qualified operator provider eligibility

## Outcome and scope

This implementation spec delivers **qualified operator provider eligibility** within the
operator-focused 0.7 release. Its assigned stories and acceptance scenarios
below are the complete implementation scope for this package.

The [release allocation](../../docs/operator-release-2026-09-19/story-allocation.md)
records every original story and its current owner. Shared interface producers
must land before their consumers; a planned interface is not an implemented
capability. Preserve the accepted behavior, quality gates and activation
boundaries in the [integration review](../../docs/operator-release-2026-09-19/integration-review.md).

The [accepted feature outcomes and exclusions](../../docs/operator-release-2026-09-19/feature-boundaries.md)
apply to these assigned slices (feature 197). Read them with this trio;
end-to-end release outcomes do not widen this package's story assignment.

## User Scenarios & Testing

### User Story 1 - Availability proves the permitted route without changing credentials (Priority: P1)

As an operator, I can see why a provider is usable, blocked or unknown without
Ergane logging me out, spending a model turn or treating Console access as a
subscription.

**Independent Test**: Actual read-only provider status adapters and launch
environment qualification with versioned fake status/error sources.

**Acceptance Scenarios**:

1. **Given** declared ordered operator providers, **When** status is resolved,
   **Then** role, native client/account route, provenance and freshness are
   explicit; login alone or absence of an API key cannot prove subscription.
2. **Given** wrong billing route, missing/expired login, unsupported capability,
   owner contention or unknown status, **When** readiness is checked, **Then**
   those remain distinct and none silently qualifies a provider as usable.
3. **Given** a confirmed quota/transport failure or reset signal, **When** it
   is assessed, **Then** only qualified structured evidence changes availability;
   arbitrary model prose and stale reset data cannot trigger switching.
4. **Given** checks of shared native profiles and ambient API variables,
   **When** the adapter executes, **Then** it makes no paid/model probe,
   login/logout/refresh/configuration mutation or secret-bearing diagnostic.

## Functional Requirements

- **FR-001**: Provider eligibility MUST be role-scoped, configured, subscription-qualified, fresh and read-only to inspect.
- **FR-002**: Provider status MUST distinguish outage, unknown, unsupported, wrong route and credential-owner contention.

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
