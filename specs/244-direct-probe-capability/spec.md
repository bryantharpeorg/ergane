---
state: deferred
fixes:
- verify/direct-mode-config-raises-instead-of-reporting
---

# Report parser-accepted direct mode explicitly

> **Retired 2026-12-24, never built.** Pull request #1054 (`7ac0aadf`) fixed this spec's
> only finding, so there is nothing left to build.

## Scope and authority

Approved with the ten-fix pilot workload, and dispatched as ordinary 0.8 maintenance through the normal factory (D-069). Spec 239's pilot admission is deferred and is not a dependency of this fix.

## User Scenarios & Testing

### User Story 1 - Parser-accepted direct mode produces an explicit verification finding (Priority: P1)

As an Operator, I can trust this boundary's result while its meaningful refusals remain.

**Independent Test**: Exercise the actual boundary with owned fixtures, independent expectations, the retained counterexample and true refusal/legacy controls; no live provider.

**Acceptance Scenarios**:

1. **Given** the parser-accepted direct configuration with no gateway, **When** the actual LLM probe gathers verification facts, **Then** it returns an explicit attributable direct-mode capability finding rather than asserting a gateway exists.
2. **Given** that direct-mode finding, **When** the actual public verify driver renders and evaluates it, **Then** gateway key-management verification is reported unavailable, with no successful gateway claim and no gateway or direct-provider request.
3. **Given** ordinary supported gateway, missing-credential and provider-failure fixtures, **When** the same probe and public driver execute, **Then** their meaningful verification, failure and key-cleanup contracts remain intact.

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
