---
state: ready
depends_on_landed:
- 239-recovery-pilot-admission
fixes:
- doctor/the-credential-sweep-on-findings-report-refuses-a-note-that-names-the-repositorys-own-epic
---

# Accept benign task names in findings notes

## Scope and authority

Approved with the ten-fix pilot workload. This is additional maintenance, outside the selected47-story release. Manual pilot admission still requires239, frozen matching, finite controls and Full/Sol/Kimi. The roadmap and Bubblewrap235 stay deferred.

## User Scenarios & Testing

### User Story 1 - Benign task names are accepted while credential tokens remain refused (Priority: P1)

As an Operator, I can trust this boundary's result while its meaningful refusals remain.

**Independent Test**: Exercise the actual boundary with owned fixtures, independent expectations, the retained counterexample and true refusal/legacy controls; no live provider.

**Acceptance Scenarios**:

1. **Given** the declared credential_substring input/control, **When** the existing findings-report boundary receives the benign task name from the reproduction, **Then** it accepts the note without redaction or refusal.
2. **Given** the declared credential_substring input/control, **When** the same boundary receives standalone, **Then** adjacent-punctuation or embedded real-format synthetic credential tokens, it preserves refusal and redaction without logging their bytes.
3. **Given** the declared credential_substring input/control, **When** ordinary prose, **Then** Unicode boundaries and too-short token-like text are exercised alongside existing report/redaction controls, results distinguish benign names from actual token syntax and preserve atomic batch refusal.

## Functional Requirements

- **FR-001**: The production boundary MUST provide this approved behavior: Accept benign names without weakening refusal/redaction of actual credential tokens. No real credentials were read or used by this probe.
- **FR-002**: Positive and negative controls MUST preserve every scenario's meaningful boundary, compatibility, error and evidence contracts.
- **FR-003**: Full gates, independent Kimi, protected landing and factual attestation MUST remain required; retain timings/costs/failures and give fixtures no pilot credit.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003]
```
