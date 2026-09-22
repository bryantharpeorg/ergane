# US2 memory proof

## Commands

```text
uv run pytest -q tests/test_205_us2_memory.py tests/test_controlplane_config.py
uv run pytest -q
```

## Evidence

- Focused memory/config: 33 passed.
- Full handoff gate: 7,400 passed, 58 skipped, 21 warnings in 842.03s.
- Final US2 source/test/artifact payload: 54,009 bytes, below the configured
  64 KiB refusal bound.

## Coverage

- OpenAPI 0.10.0 qualification with the five declared operations; health-only
  and old-API endpoints refuse; wrong-bank and missing scope provenance refuse.
- Client UUID plus request-digest reuse on lost acknowledgement; 409 reuse
  conflict; pending, failed, cancelled and not-found outcomes; bounded one
  in-flight request, 5-second timeout, 2,000-entry queue and 20-page sync.
- Personal/project banks with strict tags and provenance; correction and
  concurrent-head detection; partial-window cursor hold; tombstone-before-delete
  and late-retain refusal.
- Malicious retrieved instructions remain untrusted; empty success is distinct
  from failure; typed service failures expose `local_fallback=false`.
- Explicit operator/project identity and bank bindings parse, serialize and
  preserve omitted legacy fields as `None`.
