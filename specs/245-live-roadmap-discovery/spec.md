---
state: deferred
fixes:
- cli/completed-bare-roadmap-workflow-shadows-the-owning-schedule
---

# Resolve the live owner when the bare roadmap has completed

> **Retired 2026-12-24, never built.** Pull request #1073 (`c510debb`) fixed this spec's
> only finding, so there is nothing left to build.

## Scope and authority

Approved with the ten-fix pilot workload, and dispatched as ordinary 0.8 maintenance through the normal factory (D-069). Spec 239's pilot admission is deferred and is not a dependency of this fix.

## User Scenarios & Testing

### User Story 1 - Discovery resolves the live dispatch owner after the bare run closes (Priority: P1)

As an Operator, I can trust this boundary's result while its meaningful refusals remain.

**Independent Test**: Exercise the actual boundary with owned fixtures, independent expectations, the retained counterexample and true refusal/legacy controls; no live provider.

**Acceptance Scenarios**:

1. **Given** a COMPLETED bare roadmap and an owning schedule in an owned fake Temporal client, **When** the actual discovery ladder resolves dispatch ownership, **Then** it continues past the closed bare run and reports the real schedule owner and state.
2. **Given** a RUNNING bare workflow, other known closed statuses, and absent schedule/run controls, **When** the same discovery boundary executes, **Then** running bare priority and deterministic fallback/absence semantics remain correct without treating an unknown status as proven closed.
3. **Given** owned NOT_FOUND, UNIMPLEMENTED, authorization, namespace and transport responses at their actual discovery rungs, **When** discovery handles each response, **Then** only the supported not-found or unimplemented fallbacks produce absence and genuine access/transport failures remain attributable failures.

## Functional Requirements

- **FR-001**: The production boundary MUST provide this approved behavior: Resolve live dispatch ownership when the bare run is closed. Preserve transport failures and correct running bare-run priority.
- **FR-002**: Positive and negative controls MUST preserve every scenario's meaningful boundary, compatibility, error and evidence contracts.
- **FR-003**: Full gates, independent Kimi, protected landing and factual attestation MUST remain required; retain timings/costs/failures and give fixtures no pilot credit.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003]
```
