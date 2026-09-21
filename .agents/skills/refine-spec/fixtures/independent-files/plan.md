# Plan

## Refinement Record

```yaml
version: 1
reviewed_revision: HEAD
stories:
  US1:
    tests:
      - path: tests/test_first.py
        status: existing
        disposition: preserve
        assertion: the first bounded behavior remains covered
        decision: spec.md:FR-001
    preserved_behavior:
      - the first behavior remains deterministic
    checks:
      development: ['uv run pytest tests/test_first.py']
      handoff: declared_gates
      independent: declared_pipeline
      release: ['release owner: docs/decisions.md']
    writes: [factory/first.py]
    no_write_reason: ""
    shared_writes: []
    open_questions: []
  US2:
    tests:
      - path: tests/test_second.py
        status: existing
        disposition: preserve
        assertion: the second bounded behavior remains covered
        decision: spec.md:FR-002
    preserved_behavior:
      - the second behavior remains deterministic
    checks:
      development: ['uv run pytest tests/test_second.py']
      handoff: declared_gates
      independent: declared_pipeline
      release: ['release owner: docs/decisions.md']
    writes: [factory/second.py]
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
