# Plan

## Refinement Record

```yaml
version: 1
reviewed_revision: HEAD
stories:
  US1:
    tests:
      - path: tests/test_example.py
        status: existing
        disposition: preserve
        assertion: the current behavior remains observable
        decision: spec.md:FR-001
    preserved_behavior:
      - the current test remains unchanged
    checks:
      development:
        - uv run pytest tests/test_example.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
        - release owner: docs/decisions.md
    writes: []
    no_write_reason: no product choice is accepted
    shared_writes: []
    open_questions:
      - Which product behavior wins?
```
