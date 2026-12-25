---
state: deferred
fixes:
- verify/the-gateway-probe-discards-the-upstream-error-body-so-a-failed-alias-names-no-cause
---

# Retain a bounded, sanitized upstream failure cause

> **Retired 2026-12-24, never built.** Pull request #1054 (`7ac0aadf`) fixed this spec's
> only finding, so there is nothing left to build.

## Scope and authority

Approved with the ten-fix pilot workload, and dispatched as ordinary 0.8 maintenance through the normal factory (D-069). Spec 239's pilot admission is deferred and is not a dependency of this fix.

## User Scenarios & Testing

### User Story 1 - A failing gateway completion retains a useful safe upstream cause (Priority: P1)

As an Operator, I can trust this boundary's result while its meaningful refusals remain.

**Independent Test**: Exercise the actual boundary with owned fixtures, independent expectations, the retained counterexample and true refusal/legacy controls; no live provider.

**Acceptance Scenarios**:

1. **Given** an owned gateway transport returning HTTP503 with a useful synthetic error body, **When** the actual LLM probe evaluates its completion failure, **Then** the finding stays failed and retains HTTP status and a bounded redacted upstream cause.
2. **Given** synthetic credentials embedded in large, malformed, HTML or ordinary error responses, **When** the real failure formatter renders them, **Then** credential values stay absent, diagnostics remain bounded, and success, timeout and unusable-response controls retain their meaningful results.
3. **Given** owned key-management and completion transports, **When** completion succeeds or fails after a key was issued, **Then** the existing teardown and per-alias attribution remain intact without a live provider call.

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
