# Review record format

Place exactly one `## Refinement Record` section and exactly one YAML fence in
the plan. Version 1 has only `version: 1`, `reviewed_revision`, and
`stories`. `reviewed_revision` is a revision that resolves locally in the
declared target; a later revision is a review input, not proof of identity.
`stories` keys exactly match the declared stories. The validator checks
structure and references, not the semantic truth of assertions or the authority
of citations.

```yaml
version: 1
reviewed_revision: HEAD
stories:
  US1:
    tests:
      - path: tests/example.py
        status: existing
        disposition: replace
        assertion: the accepted replacement behavior is asserted
        decision: spec.md:FR-001
    preserved_behavior:
      - the previous decision source and landed entries remain identified
    checks:
      development:
        - uv run pytest tests/example.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
        - 'release owner: docs/decisions.md'
    writes:
      - factory/example.py
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```

For replacement, the decision is a source citation, the assertion names the
replacement behavior, and `preserved_behavior` names the behavior, citation, or
landed bytes that must remain. Empty tests require a nonempty
`no_test_change_reason`; empty writes require a nonempty `no_write_reason`.
An unresolved product choice goes in `open_questions` and blocks readiness
instead of being settled by preference.

For one shared immutable decision log, derive the writer set from actual task
text. A `merge_order` entry must match an actual edge. Under advice, the
default, that edge is a declared `depends_on_merged`. Inferred edges exist only
where the target declares `slice_contention: order`. An `integration_owner`
entry is valid only when exactly one story declares the final shared-file write
and the other supplies distinct integration inputs. Preserve landed entries
byte-for-byte. A cross-spec `concurrent` entry is advisory only; the final
release DAG resolves it.
