---
state: ready
depends_on_landed:
- 239-recovery-pilot-admission
fixes:
- spec/an-unclosed-frontmatter-fence-reads-as-no-frontmatter-while-validate-reports-frontmatter-passes
---

# Diagnose an unclosed frontmatter fence

## Scope and authority

Approved with the ten-fix pilot workload. This is additional maintenance, outside the selected47-story release. Manual pilot admission still requires239, frozen matching, finite controls and Full/Sol/Kimi. The roadmap and Bubblewrap235 stay deferred.

## User Scenarios & Testing

### User Story 1 - The validator refuses a malformed leading header without changing Draft fallback (Priority: P1)

As an Operator, I can trust this boundary's result while its meaningful refusals remain.

**Independent Test**: Exercise the actual boundary with owned fixtures, independent expectations, the retained counterexample and true refusal/legacy controls; no live provider.

**Acceptance Scenarios**:

1. **Given** the declared unclosed_frontmatter input/control, **When** a spec starts a frontmatter fence without closing it, **Then** the actual frontmatter validation layer gives an attributable refusal instead of silently reporting no frontmatter problem.
2. **Given** the declared unclosed_frontmatter input/control, **When** frontmatter is legitimately absent or correctly closed, **Then** existing accepted cases and subsequent layer checks remain intact.
3. **Given** the declared unclosed_frontmatter input/control, **When** the roadmap reads malformed or absent frontmatter and the full validator reads bounded complete fixtures, **Then** conservative Draft behavior remains and only actually executed layers receive credit.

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
