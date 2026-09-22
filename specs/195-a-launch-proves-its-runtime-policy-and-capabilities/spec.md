---
state: ready
depends_on_landed:
- 198-refinement-reconciles-instructions-tests-and-shared-ownership
- 201-runtime-bindings-and-readiness-evidence-are-reusable
---

# Actual builder and scorer readiness

## Outcome and scope

This implementation spec delivers **actual builder and scorer readiness** within the
operator-focused 0.7 release. Its assigned stories and acceptance scenarios
below are the complete implementation scope for this package.

The [release allocation](../../docs/operator-release-2026-09-19/story-allocation.md)
records every original story and its current owner. Shared interface producers
must land before their consumers; a planned interface is not an implemented
capability. Preserve the accepted behavior, quality gates and activation
boundaries in the [integration review](../../docs/operator-release-2026-09-19/integration-review.md).

The [accepted feature outcomes and exclusions](../../docs/operator-release-2026-09-19/feature-boundaries.md)
apply to these assigned slices (feature 195). Read them with this trio;
end-to-end release outcomes do not widen this package's story assignment.

## User Scenarios & Testing

### User Story 4 - The builder checks its actual execution environment (Priority: P1)

As an operator, I get early diagnosis from both dispatch paths and a final guard
on the worker that will run the builder.

**Independent Test**: Direct-build, roadmap, actual builder activity and workflow
caller fixtures replace external effects with fakes. Simulate distinct hosts,
configuration drift, redelivery and teardown.

**Acceptance Scenarios**:

1. **Given** either dispatch path, **When** a new receipt-policy execution starts,
   **Then** both freeze the same requirements and retain existing preflight,
   including 198's refinement checks; preliminary evidence cannot waive the
   final worker check.
2. **Given** a good preliminary receipt followed by changed worker, executable,
   configuration or owner state, **When** the actual builder reaches its adapter
   boundary, **Then** it checks that host against the frozen requirements, records
   the outcome and refuses a known mismatch before the adapter starts.
3. **Given** readiness refusal after key/owner admission, **When** the workflow
   handles it, **Then** existing teardown/fence duties finish, useful work survives,
   and no builder success, ordinary failed attempt, recovery charge or duplicate
   retry loop is invented; tests exercise the actual exception path.
4. **Given** legacy payloads and new executions with duplicate delivery,
   **When** histories replay or workers restart, **Then** old command sequences
   retain their policy, new executions keep their snapshot, and delivery-specific
   receipts cannot bypass existing execution fences.

### User Story 5 - Scoring checks its own contract and reports unavailability honestly (Priority: P1)

As an operator, I see scorer readiness separately from an actual verdict and can
trace it to the exact candidate and frozen independent reviewer.

**Independent Test**: Actual scorer callers and journal fixtures use fake gateway
and subscription providers, cancellation and replay controls.

**Acceptance Scenarios**:

1. **Given** a frozen scoring job, candidate, criteria and route, **When** either
   backend is about to execute, **Then** readiness binds that exact invocation,
   delivery, candidate and actual host before the provider call; a builder or
   CLI receipt is insufficient.
2. **Given** scorer refusal or unavailable required capability, **When** the real
   caller handles it under the new policy, **Then** it records unavailable review
   without claiming approval or changing route; 194's pending-review contract
   consumes the distinct result without a rebuild solely for that outage.
3. **Given** cancellation, redelivery or a retained subscription-owner fence,
   **When** readiness or cleanup fails, **Then** existing ownership rules prevent
   overlapping scorers, outcomes/usage stay attributable, and legacy histories
   preserve their original behavior.

### User Story 6 - Receipt readback preserves exact provenance without mutation (Priority: P1)

As an operator, I can inspect scorer-readiness evidence without creating state
or confusing receipts that reuse local identifiers across targets.

**Independent Test**: Archive-service and CLI fixtures use temporary stores,
colliding target-local identifiers, missing tables and malformed receipts; no
external provider or live operator store is touched.

**Acceptance Scenarios**:

1. **Given** receipts with colliding local ids across targets, **When** operator
   text/JSON reads retrieve them through the existing evidence path, **Then**
   target, role, delivery and policy differences remain visible, absent receipts
   remain unavailable and reads do not mutate stores.

## Functional Requirements

- **FR-007**: Both dispatch paths MUST preserve existing checks and freeze the same requirements.
- **FR-008**: The actual builder MUST refuse known mismatch before execution, preserving cleanup, attribution and legacy replay.
- **FR-009**: The scorer MUST bind candidate/role/route and distinguish readiness unavailability from independent approval.
- **FR-010**: Receipt reads MUST expose target/delivery provenance without mutating stores or treating cached evidence as authority.

## Work Graph

```yaml
US4:
  depends_on: []
  implements:
  - FR-007
  - FR-008
US5:
  depends_on: []
  depends_on_merged:
  - US4
  implements:
  - FR-009
US6:
  depends_on: []
  depends_on_merged:
  - US5
  implements:
  - FR-010
```

## Boundaries and qualification

Keep unrelated work, installed configuration, frozen factory routes, legacy
histories and existing quality checks intact. Consumer wiring and new-policy
activation remain assigned to their named owning stories; no foundation package
may report a downstream feature active. Production changes are factory tasks,
not authority for the refinement session to modify live services.
