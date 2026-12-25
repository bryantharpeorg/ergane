---
state: deferred
fixes:
- verify/the-scaffold-sentinel-check-cannot-tell-a-blank-from-a-mention
---

# Distinguish scaffold blanks from documentation mentions

> **Retired 2026-12-24, never built.** Pull request #1064 (`e500ae11`) fixed this spec's
> only finding, so there is nothing left to build.

## Scope and authority

Approved with the ten-fix pilot workload, and dispatched as ordinary 0.8 maintenance through the normal factory (D-069). Spec 239's pilot admission is deferred and is not a dependency of this fix.

## User Scenarios & Testing

### User Story 1 - Mandatory scaffold blanks refuse while documented mentions remain valid (Priority: P1)

As an Operator, I can trust this boundary's result while its meaningful refusals remain.

**Independent Test**: Exercise the actual boundary with owned fixtures, independent expectations, the retained counterexample and true refusal/legacy controls; no live provider.

**Acceptance Scenarios**:

1. **Given** the actual generated worked/partial/skeletal trio with unresolved mandatory blanks, **When** the scanner, validation library and real derive command inspect it, **Then** each real blank retains its document and line in validation's informational channel and derive refuses until the blanks are resolved; sentinel information alone does not become a new validation refusal.
2. **Given** an otherwise complete trio that documents the marker constructed from `"ERGANE-" + "TODO" + ":"` in prose, inline quotes or a closed fenced example, **When** the same scanner, validator and derive command run, **Then** those mentions produce no unfinished-blank information or sentinel-based derive refusal.
3. **Given** current generated mandatory-blank syntax alongside clean text, documentation examples and demonstration output, **When** owned fixtures exercise all three authored documents, **Then** every actual blank remains detectable, examples cannot suppress later real blanks, clean/demo output remains accepted and existing structure, scenario-coverage and derive controls remain meaningful.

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
