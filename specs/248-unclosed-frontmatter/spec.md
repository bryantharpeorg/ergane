---
state: deferred
fixes:
- spec/an-unclosed-frontmatter-fence-reads-as-no-frontmatter-while-validate-reports-frontmatter-passes
---

# Diagnose an unclosed frontmatter fence

> **Retired 2026-12-24, never built.** Pull request #1068 (`6971e7ba`) fixed this spec's
> only finding, so there is nothing left to build.

## Scope and authority

Approved with the ten-fix pilot workload, and dispatched as ordinary 0.8 maintenance through the normal factory (D-069). Spec 239's pilot admission is deferred and is not a dependency of this fix.

## User Scenarios & Testing

### User Story 1 - The validator refuses a malformed leading header without changing Draft fallback (Priority: P1)

As an Operator, I can trust this boundary's result while its meaningful refusals remain.

**Independent Test**: Exercise the actual boundary with owned fixtures, independent expectations, the retained counterexample and true refusal/legacy controls; no live provider.

**Acceptance Scenarios**:

1. **Given** a spec beginning with a frontmatter fence that has no closing fence, **When** the actual frontmatter validation layer reads it, **Then** it gives an attributable malformed-header refusal rather than silently reporting no frontmatter problem.
2. **Given** legitimately absent or correctly closed frontmatter in complete owned trios, **When** the actual validator executes, **Then** existing accepted cases and subsequent layer checks remain intact.
3. **Given** malformed and absent frontmatter read by the roadmap alongside bounded complete validator fixtures, **When** the real readers execute, **Then** conservative Draft fallback remains and only actually executed validation layers receive credit.

## Functional Requirements

- **FR-001**: The production boundary MUST provide this approved behavior: Validator diagnoses an unclosed leading fence. Keep conservative roadmap handling and legitimate absence of frontmatter; this probe does not claim whole-trio validation passes.
- **FR-002**: Positive and negative controls MUST preserve every scenario's meaningful boundary, compatibility, error and evidence contracts.
- **FR-003**: Full gates, independent Kimi, protected landing and factual attestation MUST remain required; retain timings/costs/failures and give fixtures no pilot credit.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003]
```
