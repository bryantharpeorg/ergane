---
state: ready
depends_on_landed:
- 239-recovery-pilot-admission
fixes:
- verify/the-gateway-probe-discards-the-upstream-error-body-so-a-failed-alias-names-no-cause
---

# Retain a bounded, sanitized upstream failure cause

## Scope and authority

Approved with the ten-fix pilot workload. This is additional maintenance, outside the selected47-story release. Manual pilot admission still requires239, frozen matching, finite controls and Full/Sol/Kimi. The roadmap and Bubblewrap235 stay deferred.

## User Scenarios & Testing

### User Story 1 - A failing gateway completion retains a useful safe upstream cause (Priority: P1)

As an Operator, I can trust this boundary's result while its meaningful refusals remain.

**Independent Test**: Exercise the actual boundary with owned fixtures, independent expectations, the retained counterexample and true refusal/legacy controls; no live provider.

**Acceptance Scenarios**:

1. **Given** the declared gateway_diagnostic input/control, **When** a mocked completion returns the reproduced HTTP503 body, **Then** the actual probe retains its meaningful bounded cause and failed outcome.
2. **Given** the declared gateway_diagnostic input/control, **When** upstream bodies contain synthetic credentials, **Then** large text, malformed JSON, HTML or non-text bytes, diagnostics remain bounded and sanitized without exposing credentials or replacing failure with success.
3. **Given** the declared gateway_diagnostic input/control, **When** successful completion, **Then** key lifecycle and absent response/transport failure controls execute, prior success semantics, key teardown and explicit unavailable cause remain intact.

## Functional Requirements

- **FR-001**: The production boundary MUST provide this approved behavior: Retain a bounded sanitized upstream cause in a failing probe; preserve credential redaction and failure status.
- **FR-002**: Positive and negative controls MUST preserve every scenario's meaningful boundary, compatibility, error and evidence contracts.
- **FR-003**: Full gates, independent Kimi, protected landing and factual attestation MUST remain required; retain timings/costs/failures and give fixtures no pilot credit.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003]
```
