---
state: draft
---

# Feature Specification: Shared decision write fixture

## Requirements *(mandatory)*

- **FR-001**: The first story MUST prepare the accepted decision.
- **FR-002**: The second story MUST append without changing landed entries.

### User Story 1 - Decision input (Priority: P1)

As the operator, I want a bounded decision input.

**Acceptance Scenarios**:

1. **Given** the decision source, **When** story 1 runs, **Then** it provides the integration input.

### User Story 2 - Decision append (Priority: P1)

As the operator, I want one append-only integration writer.

**Acceptance Scenarios**:

1. **Given** story 1 is merged, **When** story 2 runs, **Then** it preserves landed entries byte-for-byte.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001]
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-002]
```
