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
        disposition: replace
        assertion: the replacement behavior is asserted
        decision: spec.md:FR-001
    preserved_behavior:
      - the prior decision citation and decision identity are preserved
    checks:
      development:
        - uv run pytest tests/test_example.py
      handoff: declared_gates
      independent: declared_pipeline
      release: ['release owner: docs/decisions.md']
    writes:
      - factory/behavior.py
      - tests/test_example.py
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
