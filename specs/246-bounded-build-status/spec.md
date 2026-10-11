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

1. **Given** owned connect, query and describe operations that separately never finish, **When** each supported build-status surface executes, **Then** it terminates within a declared finite application deadline and names the failed read using its existing transport exit contract.
2. **Given** successful workflow responses and the existing supported query-refusal contract, **When** the same JSON and human status paths run, **Then** facts and degraded-query behavior remain truthful and compatible.
3. **Given** an owned optional live-spend read that stalls or an outer cancellation, **When** the status operation finishes or is canceled, **Then** total waiting stays bounded, owned pending operations are released, and optional unavailable figures stay unavailable.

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
