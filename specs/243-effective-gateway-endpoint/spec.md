---
state: ready
depends_on_landed:
- 239-recovery-pilot-admission
fixes:
- verify/probe-mints-against-the-resolved-env-gateway-not-the-declared-one
---

# Use one effective gateway for the complete probe

## Scope and authority

Approved with the ten-fix pilot workload. This is additional maintenance, outside the selected47-story release. Manual pilot admission still requires239, frozen matching, finite controls and Full/Sol/Kimi. The roadmap and Bubblewrap235 stay deferred.

## User Scenarios & Testing

### User Story 1 - Gateway administration and completion use one resolved endpoint (Priority: P1)

As an Operator, I can trust this boundary's result while its meaningful refusals remain.

**Independent Test**: Exercise the actual boundary with owned fixtures, independent expectations, the retained counterexample and true refusal/legacy controls; no live provider.

**Acceptance Scenarios**:

1. **Given** the declared gateway_split input/control, **When** environment and declared gateway URLs differ as in the reproduction, **Then** administration and every completion use the same effective environment-first endpoint.
2. **Given** the declared gateway_split input/control, **When** no environment override exists, **Then** both operations use the declared endpoint while missing or unusable configuration retains an attributable failure.
3. **Given** the declared gateway_split input/control, **When** multiple aliases, **Then** completion failures and key teardown are exercised through owned transports, every alias and cleanup belongs to that same resolved endpoint without changing model routing or leaking credentials.

## Functional Requirements

- **FR-001**: The production boundary MUST provide this approved behavior: Use one effective resolved gateway for administration and completion, preserving environment-first precedence. Do not merely force config over environment.
- **FR-002**: Positive and negative controls MUST preserve every scenario's meaningful boundary, compatibility, error and evidence contracts.
- **FR-003**: Full gates, independent Kimi, protected landing and factual attestation MUST remain required; retain timings/costs/failures and give fixtures no pilot credit.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003]
```
