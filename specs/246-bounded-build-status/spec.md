---
state: ready
depends_on_landed:
- 239-recovery-pilot-admission
fixes:
- cli/build-status-can-hang-indefinitely
---

# Bound status reads and report transport failures

## Scope and authority

Approved with the ten-fix pilot workload. This is additional maintenance, outside the selected47-story release. Manual pilot admission still requires239, frozen matching, finite controls and Full/Sol/Kimi. The roadmap and Bubblewrap235 stay deferred.

## User Scenarios & Testing

### User Story 1 - Status reads finish with useful facts or bounded transport errors (Priority: P1)

As an Operator, I can trust this boundary's result while its meaningful refusals remain.

**Independent Test**: Exercise the actual boundary with owned fixtures, independent expectations, the retained counterexample and true refusal/legacy controls; no live provider.

**Acceptance Scenarios**:

1. **Given** the declared status_read_bound input/control, **When** an owned fake connection, **Then** query or describe never completes, each supported build-status surface terminates within its declared application-level deadline and reports the failed read with the existing transport exit contract.
2. **Given** the declared status_read_bound input/control, **When** the workflow answers successfully or refuses its query under the existing supported contract, **Then** JSON and human facts and existing degraded-query semantics remain truthful.
3. **Given** the declared status_read_bound input/control, **When** optional live-spend reads stall or cancellation occurs, **Then** total status waiting stays bounded, cancellation releases owned pending operations and unavailable optional figures are not invented.

## Functional Requirements

- **FR-001**: The production boundary MUST provide this approved behavior: Bound connect/query/describe with explicit client deadlines and useful transport errors. The mock establishes missing application-level containment; this does not claim a measured infinite wait of the real SDK.
- **FR-002**: Positive and negative controls MUST preserve every scenario's meaningful boundary, compatibility, error and evidence contracts.
- **FR-003**: Full gates, independent Kimi, protected landing and factual attestation MUST remain required; retain timings/costs/failures and give fixtures no pilot credit.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003]
```
