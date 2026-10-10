---
state: ready
depends_on_landed:
- 239-recovery-pilot-admission
fixes:
- verify/direct-mode-config-raises-instead-of-reporting
---

# Report parser-accepted direct mode explicitly

## Scope and authority

Approved with the ten-fix pilot workload. This is additional maintenance, outside the selected47-story release. Manual pilot admission still requires239, frozen matching, finite controls and Full/Sol/Kimi. The roadmap and Bubblewrap235 stay deferred.

## User Scenarios & Testing

### User Story 1 - Parser-accepted direct mode produces an explicit verification finding (Priority: P1)

As an Operator, I can trust this boundary's result while its meaningful refusals remain.

**Independent Test**: Exercise the actual boundary with owned fixtures, independent expectations, the retained counterexample and true refusal/legacy controls; no live provider.

**Acceptance Scenarios**:

1. **Given** the declared direct_probe input/control, **When** the parser accepts the reproduced direct configuration without a gateway, **Then** the probe returns an explicit attributable direct-mode verification capability finding rather than asserting a gateway exists.
2. **Given** the declared direct_probe input/control, **When** the public verify driver evaluates that finding, **Then** it reports that gateway key-management verification is unavailable for direct mode and does not invent a successful gateway capability or issue a gateway request.
3. **Given** the declared direct_probe input/control, **When** ordinary supported gateway configuration, **Then** missing credentials and provider failures execute, their prior meaningful verification and cleanup contracts remain intact.

## Functional Requirements

- **FR-001**: The production boundary MUST provide this approved behavior: Handle parser-accepted direct configuration explicitly; do not change deployed gateway routing or manufacture gateway key capability.
- **FR-002**: Positive and negative controls MUST preserve every scenario's meaningful boundary, compatibility, error and evidence contracts.
- **FR-003**: Full gates, independent Kimi, protected landing and factual attestation MUST remain required; retain timings/costs/failures and give fixtures no pilot credit.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003]
```
