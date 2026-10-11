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

1. **Given** the actual required test context with CANCELLED or TIMED_OUT conclusion in owned forge observations, **When** the production parser, classifier and landing poller process that observation, **Then** terminal non-success and its exact context/conclusion are retained promptly before the stall timer.
2. **Given** ordinary FAILURE, mixed assertion/execution failures, pending, success, absent and deliberately unneeded check controls, **When** the same boundary classifies and records them, **Then** meaningful prior outcomes and real assertion failures remain visible, and no skipped mandatory gate is accepted.
3. **Given** a terminal required-check execution failure plus legacy typed/history controls, **When** the actual workflow landing consumer handles rejection and evidence, **Then** the execution cause is retained without automatically blaming story code, accepting the change or requeuing unchanged work, while old records decode and replay meaningfully.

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
