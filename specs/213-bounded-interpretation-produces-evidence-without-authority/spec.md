---
state: ready
depends_on_landed:
- 212-operator-provider-eligibility-is-qualified-and-read-only
- 192-one-launch-restores-the-operators-working-context
- 208-recovery-policy-and-shared-holds-preserve-authority
---

# Bounded evidence interpretation

## Outcome and scope

This implementation spec delivers **bounded evidence interpretation** within the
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

### User Story 1 - Bounded interpretation produces evidence without granting authority (Priority: P1)

As an operator, changed work can receive a useful diagnosis or explanation from
my configured Operator-agent subscription without repeated quiet-state model
turns or a model becoming the scheduler.

**Independent Test**: Actual owned read-only delegate runner, activity and durable
request caller with disposable native-client fixtures, no provider requests.

**Acceptance Scenarios**:

1. **Given** a new authorized assessment or failure evidence revision, **When**
   interpretation is requested, **Then** one bounded request uses the qualified
   operator subscription, retained source references and actual owned execution;
   the typed result is evidence or a proposal and cannot execute an action.
2. **Given** unchanged evidence, duplicate requests or lost acknowledgement,
   **When** the owner reconciles, **Then** it reuses the exact request/outcome or
   reports uncertainty without a second physical turn or fabricated success.
3. **Given** invalid output, stale/conflicting sources, a tool/effect request or
   exceeded input/output/deadline bounds, **When** the result is assessed,
   **Then** it grants no authority, records the precise unavailable/invalid reason
   and preserves deterministic monitoring and evidence.
4. **Given** memory pause, provider outage, explicit stop or another owner,
   **When** a request starts or continues, **Then** current scope, qualification,
   holds and process fences apply; no paid fallback, builder/judge route change
   or use of an unrelated interactive session occurs.

## Functional Requirements

- **FR-001**: Bounded interpretation MUST use one attributed owned request per changed evidence and return only validated evidence/proposals under current authority.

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
