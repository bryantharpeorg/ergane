# US3 local context correction proof

## UTF-8 chunk boundary

The exact 16,388-byte input (`U+1F600` repeated 4,097 times) was run in a
bounded Python subprocess against the corrected store. It terminated with two
chunks of 16,384 and 4 UTF-8 bytes, reassembled byte-for-byte. The passing
repository control is
`tests/test_205_us3_boundaries.py::test_utf8_chunks_terminate_at_exact_boundary`.

The landed pre-correction store command was bounded to one second and completed
because it used character slicing. The rejected byte-trim candidate was also
reproduced separately in a bounded one-second check; it never reached a complete
character at the boundary. The final test now requires nonempty chunks, exact
reassembly, byte caps, and termination for the same input.

## Brief byte-cap boundary

Pre-fix reproduction with 100 three-head conflict keys, including the last key
with 1,221 extra ASCII characters:

```text
reported=32765
actual=32769
cap=32768
```

The final implementation measures the serialized envelope after filling
`bytes_used`, truncates conflict metadata when required, and records a truthful
`bytes_used`. The repository test drives a one-conflict envelope to exactly
32,768 final bytes with `bytes_used=32,764`:

```text
edge final serialized bytes=32768
edge bytes_used=32764
```

## Handoff checks

Focused US3 module, both original 205 modules, and affected compile checks:

```text
20 passed in 0.30s
uv run pytest -q tests/test_205_us1_context.py tests/test_205_us2_memory.py tests/test_205_us3_boundaries.py
compileall factory/operator: pass
git diff --check: pass
```

Full declared handoff gate:

```text
uv run pytest -q
7444 passed, 58 skipped in 853.76s (0:14:13)
```

The story diff is approximately 53.7 KiB, below the 64 KiB refusal bound.
