---
state: ready
depends_on_landed:
- 239-recovery-pilot-admission
fixes:
- verify/the-scaffold-sentinel-check-cannot-tell-a-blank-from-a-mention
---

# Distinguish scaffold blanks from documentation mentions

## Scope and authority

Approved with the ten-fix pilot workload. This is additional maintenance, outside the selected47-story release. Manual pilot admission still requires239, frozen matching, finite controls and Full/Sol/Kimi. The roadmap and Bubblewrap235 stay deferred.

## User Scenarios & Testing

### User Story 1 - Mandatory scaffold blanks refuse while documented mentions remain valid (Priority: P1)

As an Operator, I can trust this boundary's result while its meaningful refusals remain.

**Independent Test**: Exercise the actual boundary with owned fixtures, independent expectations, the retained counterexample and true refusal/legacy controls; no live provider.

**Acceptance Scenarios**:

1. **Given** the declared scaffold_mention input/control, **When** the actual generated scaffold retains unresolved mandatory blanks, **Then** validation still names and refuses every real blank with its document and line.
2. **Given** the declared scaffold_mention input/control, **When** a complete trio documents or quotes the marker without declaring a blank, **Then** the scanner and actual validator do not report that documentation as unfinished work.
3. **Given** the declared scaffold_mention input/control, **When** worked, **Then** partial and skeletal generator output plus clean text, prose and quoted/code examples are exercised, every true blank remains detectable and existing scaffold structure and coverage controls remain meaningful.

## Functional Requirements

- **FR-001**: The production boundary MUST provide this approved behavior: Distinguish actual scaffold placeholders from documented mentions while retaining refusal for unresolved mandatory blanks.
- **FR-002**: Positive and negative controls MUST preserve every scenario's meaningful boundary, compatibility, error and evidence contracts.
- **FR-003**: Full gates, independent Kimi, protected landing and factual attestation MUST remain required; retain timings/costs/failures and give fixtures no pilot credit.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003]
```
