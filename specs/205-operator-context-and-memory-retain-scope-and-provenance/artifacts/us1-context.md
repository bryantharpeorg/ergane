# US1 context proof

## Commands

```text
uv run pytest -q tests/test_205_us1_context.py
uv run pytest -q
```

## Evidence

- Focused context: 4 passed.
- Full handoff gate: 7,377 passed, 58 skipped, 21 warnings in 842.23s.
- Final US1 source/test/artifact payload: about 39 KiB, below the configured
  64 KiB refusal bound.

## Coverage

- Exact project/host/provider provenance with colliding source, session, and
  native names; project target/runtime references are retained.
- 16 KiB chunks; 100-message/256 KiB pages; 32 KiB brief; old-history paging.
- Immutable correction parents; visible concurrent heads; tombstones; queued
  retain cancellation; local/provider/factory deletion coverage.
- Hidden reasoning/tool secret refusal; capture conflict; interrupted status;
  disk-exhaustion notification/hold and explicit release.
