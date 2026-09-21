---
state: draft
---

# Feature Specification: Integration owner fixture

## Requirements *(mandatory)*

- **FR-001**: The integration writer MUST be the single final writer.
- **FR-002**: The other story MUST provide a distinct integration input.

### User Story 1 - Integration owner (Priority: P1)

As the operator, I want exactly one final decision writer.

**Acceptance Scenarios**:

1. **Given** a distinct input, **When** story 1 runs, **Then** it preserves the immutable log.

### User Story 2 - Integration input (Priority: P1)

As the operator, I want a separate bounded input.

**Acceptance Scenarios**:

1. **Given** the decision log, **When** story 2 runs, **Then** it writes only its input file.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001]
US2:
  depends_on: []
  implements: [FR-002]
```
