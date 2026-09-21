---
state: draft
---

# Feature Specification: Independent writers fixture

## Requirements *(mandatory)*

- **FR-001**: The first story MUST write only its file.
- **FR-002**: The second story MUST write only its own file.

### User Story 1 - First writer (Priority: P1)

As the operator, I want bounded parallel work.

**Acceptance Scenarios**:

1. **Given** unrelated files, **When** the stories run, **Then** parallelism remains available.

### User Story 2 - Second writer (Priority: P1)

As the operator, I want an unrelated bounded slice.

**Acceptance Scenarios**:

1. **Given** no common file, **When** the stories run, **Then** no contention edge is needed.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001]
US2:
  depends_on: []
  implements: [FR-002]
```
