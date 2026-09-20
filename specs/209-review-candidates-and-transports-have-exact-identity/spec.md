---
state: ready
depends_on_landed:
- 201-runtime-bindings-and-readiness-evidence-are-reusable
---

# Review candidate and delivery foundations

## Outcome and scope

This implementation spec delivers **review candidate and delivery foundations** within the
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

### User Story 1 - Pending review retains the exact candidate and its evidence (Priority: P1)

As an operator, I can inspect why a candidate is pending, retrieve the work after
restart and distinguish its review lifecycle from a recorded PASS/FAIL.

**Independent Test**: Real snapshot and temporary-store fixtures exercise useful
uncommitted/untracked output, duplicate records, colliding ids and readback
without a provider or live factory.

**Acceptance Scenarios**:

1. **Given** passed deterministic checks and an unavailable required reviewer,
   **When** a review binding is retained, **Then** it identifies the actual
   target/run/node/attempt, reachable candidate bytes, criteria, gate evidence,
   verification policy and frozen reviewer; a hash without retained work is
   rejected as preservation.
2. **Given** pending lifecycle events and old verification rows, **When** records
   are appended/read, **Then** duplicates are idempotent, conflicting identity
   reuse refuses and historical PASS/FAIL rows remain unchanged; a pending
   lifecycle cannot appear as either an approval or a code rejection.
3. **Given** old gate evidence, **When** reuse is evaluated, **Then** identical
   candidate/inputs within declared validity permit reuse, while changed,
   expired or unprovable inputs require fresh affected evidence; a long pause
   alone invents no expiry and a prior PASS cannot transfer to another target.
4. **Given** a snapshot operation fails or an existing snapshot has been lost,
   **When** review is prepared/resumed, **Then** preserve remaining useful work,
   expose the exact failure and refuse reuse without a rebuild or cleanup that
   discards the only copy; fixture proof includes an unchanged working index.

### User Story 2 - One transport delivery cannot multiply into hidden retries (Priority: P1)

As an operator, I can account for each physical reviewer invocation and its time
without nested transport retries consuming the quiet wait invisibly.

**Independent Test**: Fake HTTP transports and real scorer process-control test
seams exercise single-delivery mode, legacy mode, cleanup and exact call counts.

**Acceptance Scenarios**:

1. **Given** new review policy, **When** a gateway delivery fails temporarily,
   **Then** the transport performs at most one HTTP attempt and the activity
   has one Temporal attempt; only the durable review owner can schedule another
   delivery. Legacy retry behavior remains covered separately.
2. **Given** a subscription scorer, qualification and cleanup, **When** a delivery
   reaches its budget or is cancelled, **Then** qualification and exchange use
   the remaining budget, cleanup/fence state is reported honestly and no second
   scorer overlaps an unfenced first one; retain 191's tool isolation.
3. **Given** malformed output, contradicted evidence or concrete code findings,
   **When** the result is classified, **Then** bounded semantic re-asks remain
   distinct from transport retries; standing code findings reach normal rework,
   while exhausted review ambiguity cannot become independent approval.
4. **Given** retries and unknown billing detail, **When** evaluations are recorded,
   **Then** each actual invocation/delivery has correct route/model/candidate
   attribution and observed usage; missing usage is not zero and no paid or
   alternative route is selected.

## Functional Requirements

- **FR-001**: Pending review MUST retain an exact retrievable candidate and its evidence/route/policy binding.
- **FR-002**: Review lifecycle records MUST preserve historical verification rows and exact idempotent attribution.
- **FR-003**: Gate reuse MUST require unchanged provable inputs and unexpired declared validity.
- **FR-004**: New-policy transport deliveries MUST have one retry owner and bounded calls/cleanup without overlapping scorers.
- **FR-005**: Semantic re-asks and actual code findings MUST retain their distinct meaning and attribution.

## Work Graph

```yaml
US1:
  depends_on: []
  implements:
  - FR-001
  - FR-002
  - FR-003
US2:
  depends_on: []
  implements:
  - FR-004
  - FR-005
```

## Boundaries and qualification

Keep unrelated work, installed configuration, frozen factory routes, legacy
histories and existing quality checks intact. Consumer wiring and new-policy
activation remain assigned to their named owning stories; no foundation package
may report a downstream feature active. Production changes are factory tasks,
not authority for the refinement session to modify live services.
