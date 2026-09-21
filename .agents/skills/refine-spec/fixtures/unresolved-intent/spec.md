---
state: draft
---

# Feature Specification: Unresolved intent fixture

## Requirements *(mandatory)*

- **FR-001**: The product choice MUST be exposed before implementation.

### User Story 1 - Unresolved intent (Priority: P1)

As the operator, I want an unresolved product choice to block readiness.

**Acceptance Scenarios**:

1. **Given** no accepted decision, **When** refinement runs, **Then** it asks the named product question.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001]
```
