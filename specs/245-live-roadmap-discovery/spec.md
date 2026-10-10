---
state: ready
depends_on_landed:
- 239-recovery-pilot-admission
fixes:
- cli/completed-bare-roadmap-workflow-shadows-the-owning-schedule
---

# Resolve the live owner when the bare roadmap has completed

## Scope and authority

Approved with the ten-fix pilot workload. This is additional maintenance, outside the selected47-story release. Manual pilot admission still requires239, frozen matching, finite controls and Full/Sol/Kimi. The roadmap and Bubblewrap235 stay deferred.

## User Scenarios & Testing

### User Story 1 - Discovery resolves the live dispatch owner after the bare run closes (Priority: P1)

As an Operator, I can trust this boundary's result while its meaningful refusals remain.

**Independent Test**: Exercise the actual boundary with owned fixtures, independent expectations, the retained counterexample and true refusal/legacy controls; no live provider.

**Acceptance Scenarios**:

1. **Given** the declared closed_bare_roadmap input/control, **When** the bare roadmap is completed and an owning schedule exists, **Then** discovery continues to that schedule and reports its actual owner and state.
2. **Given** the declared closed_bare_roadmap input/control, **When** the bare roadmap is running or a current schedule/run is absent, **Then** running bare priority and existing deterministic fallback/absence semantics remain correct.
3. **Given** the declared closed_bare_roadmap input/control, **When** namespace, **Then** authorization and transport failures occur, they remain failures where required and are not fabricated as absence; supported not-found or unimplemented fallback remains explicit.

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
