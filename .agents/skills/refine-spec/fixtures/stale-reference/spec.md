---
state: draft
---

# Feature Specification: Stale reference fixture

## Requirements *(mandatory)*

- **FR-001**: A stale test reference MUST be refused.

### User Story 1 - Stale reference (Priority: P1)

As the operator, I want stale references to fail by name.

**Acceptance Scenarios**:

1. **Given** a missing referenced test, **When** validation runs, **Then** it refuses the reference.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001]
```
