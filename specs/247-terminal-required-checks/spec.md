---
state: ready
depends_on_landed:
- 239-recovery-pilot-admission
fixes:
- landing/a-cancelled-required-check-is-not-a-failing-check-so-a-verified-node-waits-out-the-stall-timer-and-dies
---

# Retain terminal non-success of required checks

## Scope and authority

Approved with the ten-fix pilot workload. This is additional maintenance, outside the selected47-story release. Manual pilot admission still requires239, frozen matching, finite controls and Full/Sol/Kimi. The roadmap and Bubblewrap235 stay deferred.

## User Scenarios & Testing

### User Story 1 - Cancelled and timed-out required checks retain terminal non-success promptly (Priority: P1)

As an Operator, I can trust this boundary's result while its meaningful refusals remain.

**Independent Test**: Exercise the actual boundary with owned fixtures, independent expectations, the retained counterexample and true refusal/legacy controls; no live provider.

**Acceptance Scenarios**:

1. **Given** the declared terminal_required_check input/control, **When** the actual required test context concludes CANCELLED or TIMED_OUT, **Then** the parsed snapshot and classifier retain terminal non-success promptly instead of waiting until a stall timer.
2. **Given** the declared terminal_required_check input/control, **When** ordinary FAILURE, **Then** in-progress, successful, absent or deliberately unneeded checks are observed, prior meaningful outcomes remain and no skipped mandatory gate is accepted.
3. **Given** the declared terminal_required_check input/control, **When** terminal execution failure reaches rejection classification and evidence, **Then** the cause is preserved without automatically blaming story code, accepting the change or requeuing unchanged work; old typed records still decode and replay meaningfully.

## Functional Requirements

- **FR-001**: The production boundary MUST provide this approved behavior: Represent terminal non-success of the actual required test context without blaming node code by default, accepting a skipped gate, or automatically requeuing unchanged failed work.
- **FR-002**: Positive and negative controls MUST preserve every scenario's meaningful boundary, compatibility, error and evidence contracts.
- **FR-003**: Full gates, independent Kimi, protected landing and factual attestation MUST remain required; retain timings/costs/failures and give fixtures no pilot credit.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003]
```
