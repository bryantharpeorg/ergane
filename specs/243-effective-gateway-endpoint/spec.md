---
state: deferred
fixes:
- verify/probe-mints-against-the-resolved-env-gateway-not-the-declared-one
---

# Use one effective gateway for the complete probe

> **Retired 2026-12-24, never built.** Pull request #1054 (`7ac0aadf`) fixed this spec's
> only finding, so there is nothing left to build.

## Scope and authority

Approved with the ten-fix pilot workload, and dispatched as ordinary 0.8 maintenance through the normal factory (D-069). Spec 239's pilot admission is deferred and is not a dependency of this fix.

## User Scenarios & Testing

### User Story 1 - Gateway administration and completion use one resolved endpoint (Priority: P1)

As an Operator, I can trust this boundary's result while its meaningful refusals remain.

**Independent Test**: Exercise the actual boundary with owned fixtures, independent expectations, the retained counterexample and true refusal/legacy controls; no live provider.

**Acceptance Scenarios**:

1. **Given** distinct declared and environment gateway URLs in an owned environment, **When** the actual probe issues keys and completions, **Then** administration and every completion use the same effective environment-first endpoint and corresponding credential context.
2. **Given** no environment override or missing/unusable gateway configuration, **When** the real probe resolves its gateway, **Then** the declared endpoint is used when valid and unavailable configuration retains an attributable failure.
3. **Given** multiple aliases and owned completion/teardown failures, **When** the complete probe runs through the real resolver and injected transports, **Then** every alias and key teardown stays on the same resolved endpoint without changing model routing, leaking credentials or globally mutating configuration.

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
