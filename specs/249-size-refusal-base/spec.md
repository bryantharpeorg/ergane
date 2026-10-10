---
state: ready
depends_on_landed:
- 239-recovery-pilot-admission
fixes:
- verify/a-size-refusal-names-no-base-so-two-failures-with-opposite-causes-print-the-same-message
---

# Record the actual base of a size refusal

## Scope and authority

Approved with the ten-fix pilot workload. This is additional maintenance, outside the selected47-story release. Manual pilot admission still requires239, frozen matching, finite controls and Full/Sol/Kimi. The roadmap and Bubblewrap235 stay deferred.

## User Scenarios & Testing

### User Story 1 - Size refusal diagnostics and saved evidence name the true measured base (Priority: P1)

As an Operator, I can trust this boundary's result while its meaningful refusals remain.

**Independent Test**: Exercise the actual boundary with owned fixtures, independent expectations, the retained counterexample and true refusal/legacy controls; no live provider.

**Acceptance Scenarios**:

1. **Given** the declared size_refusal_provenance input/control, **When** two actual distinct immutable Git bases have the same tree and produce the reproduced same size refusal, **Then** each refusal identifies the actual base used by the production diff reader.
2. **Given** the declared size_refusal_provenance input/control, **When** a symbolic or omitted base is resolved or historical provenance is absent, **Then** the result retains the real immutable measured identity or an explicit unavailable value rather than guessing a revision.
3. **Given** the declared size_refusal_provenance input/control, **When** refusal evidence is rendered, **Then** persisted, exported and decoded from old/new records, base provenance survives while byte measurement, ordinary98304 refusal, complete independent review and legacy unknown readings remain correct.

## Functional Requirements

- **FR-001**: The production boundary MUST provide this approved behavior: Carry the actual immutable measured base, or explicit unavailable provenance, through refusal output and persisted evidence. Preserve the production byte threshold and complete-review measurement. Fixture limit1 is only a private diagnostic seam.
- **FR-002**: Positive and negative controls MUST preserve every scenario's meaningful boundary, compatibility, error and evidence contracts.
- **FR-003**: Full gates, independent Kimi, protected landing and factual attestation MUST remain required; retain timings/costs/failures and give fixtures no pilot credit.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003]
```
