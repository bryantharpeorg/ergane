# Plan

## Refinement Record

```yaml
version: 1
reviewed_revision: HEAD
stories:
  US1:
    tests:
      - path: tests/test_decisions.py
        status: existing
        disposition: preserve
        assertion: old entries remain byte-for-byte
        decision: spec.md:FR-001
    preserved_behavior:
      - landed decision entries remain byte-for-byte
    checks:
      development: ['uv run pytest tests/test_decisions.py']
      handoff: declared_gates
      independent: declared_pipeline
      release: ['release owner: docs/decisions.md']
    writes: [docs/decisions.md, factory/decision.py]
    no_write_reason: ""
    shared_writes:
      - path: docs/decisions.md
        other_spec: 001-refinement
        other_story: US2
        disposition: integration_owner
        reason: US2 supplies a distinct input and does not write the shared log
    open_questions: []
  US2:
    tests:
      - path: tests/test_decisions.py
        status: existing
        disposition: preserve
        assertion: the input remains covered
        decision: spec.md:FR-002
    preserved_behavior:
      - the input remains bounded and deterministic
    checks:
      development: ['uv run pytest tests/test_decisions.py']
      handoff: declared_gates
      independent: declared_pipeline
      release: ['release owner: docs/decisions.md']
    writes: [factory/integration-input.py]
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
