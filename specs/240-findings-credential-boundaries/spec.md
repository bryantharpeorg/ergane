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

1. **Given** a private findings store and the benign name `task-cleanup-queue-transition`, **When** the actual `ergane findings report` command receives it in summary, notes or refs, **Then** it accepts and stores the original text without redaction; ordinary prose and too-short token-like text remain accepted.
2. **Given** synthetic credential tokens matching the existing token format, **When** standalone tokens, punctuation-adjacent tokens or tokens embedded in ordinary prose reach the live command and retained legacy report/sanitization helpers, **Then** credential-bearing evidence is refused or redacted as appropriate without emitting the token bytes; the benign name stays accepted. Cover Unicode prose and boundaries with independent expected outcomes.
3. **Given** a private batch with valid entries and a credential-bearing entry first or last, **When** the real findings command refuses the batch, **Then** no finding, event or occurrence update from that batch remains; all-valid batches and existing legacy/historical redaction controls retain their meaningful behavior.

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
