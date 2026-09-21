# Plan

## Refinement Record

```yaml
version: 1
reviewed_revision: HEAD
stories:
  US1:
    tests:
      - path: tests/missing.py
        status: existing
        disposition: preserve
        assertion: the referenced behavior remains covered
        decision: spec.md:FR-001
    preserved_behavior:
      - the referenced behavior remains covered
    checks:
      development:
        - uv run pytest tests/missing.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
        - release owner: docs/decisions.md
    writes:
      - factory/behavior.py
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
