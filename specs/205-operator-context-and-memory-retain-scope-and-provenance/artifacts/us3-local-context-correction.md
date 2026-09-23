# US3 local context correction

## Proof

```text
$ uv run pytest -q tests/test_205_us1_context.py tests/test_205_us2_memory.py tests/test_205_us3_boundaries.py
21 passed in 0.59s

$ uv run pytest -q
7428 passed, 58 skipped in 854.66s
```

## Controls

- Colliding operator/project/source/session/provider/native identities stayed in scope; corrections exposed unresolved heads without selecting clock order, and brief authority was reference-only.
- UTF-8 chunking measured encoded bytes, pages enforced 100 messages and 256 KiB regardless of caller arguments, and the serialized brief envelope stayed at 32 KiB with scope, correction, authority, omission, truncation and history pointers.
- Deletion matched the exact operator/project/host/session/provider/native conversation, preserved unrelated messages/revisions/retains byte-for-byte, was tombstone-idempotent, blocked late capture, and required exact acknowledgement per managed store.
- The original US1 assertions and the existing US2 memory suite were preserved and passed; the migration test proves a landed v1 store can adopt exact acknowledgement identity without initialization of an absent store.
