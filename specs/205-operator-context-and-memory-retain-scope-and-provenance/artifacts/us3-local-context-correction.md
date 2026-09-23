# US3 local context correction proof

## UTF-8 chunk progress

- Initial T014 run refused the missing public helper with:
  `ImportError: cannot import name 'encode_utf8_chunks' from 'factory.operator.context_models'`.
- The retained bounded subprocess feeds `\U0001f600` repeated 4,097 times
  (16,388 bytes), uses a 2-second timeout, asserts nonempty chunks, a maximum
  of 16,384 UTF-8 bytes per chunk, and byte-for-byte reassembly.
- The direct control also covers the input ending exactly on the 16,384-byte
  boundary (4,096 copies) and the crossing input (4,097 copies).
- `tests/test_205_us3_boundaries.py::test_utf8_chunking_terminates_at_multibyte_boundary_and_reassembles`
  passed in the focused rerun below.

## Brief-size boundary

The rejected serializer measured a pre-replacement draft and then inserted its
own size. This isolated counterexample reproduced the reported/actual split:

```python
payload = {"scope_headers": ["operator:o", "project:p"], "conflicts": {"k": ["a", "b"]}, "bytes_used": 0}
draft_size = len(json.dumps(payload, separators=(",", ":"), ensure_ascii=False))  # 32765
payload["bytes_used"] = draft_size
final_size = len(json.dumps(payload, separators=(",", ":"), ensure_ascii=False))  # 32769
```

The corrected final test drives 100 three-head conflict keys (the last key has
1,221 extra ASCII bytes and the first has 281), truncates to 98 retained conflict
keys, and measures the final native envelope:

```text
serialized_brief_utf8_bytes = 32768
retained_conflict_keys = 98
brief.bytes_used = 32768
```

## Focused result

```text
uv run pytest -q tests/test_205_us3_boundaries.py tests/test_205_us1_context.py tests/test_205_us2_memory.py
24 passed in 0.35s
```

## Full declared gate

The final full `uv run pytest -q` run reported:

```text
1 failed, 7447 passed, 58 skipped in 854.44s (0:14:14)
FAILED tests/test_attestation_cli.py::test_show_and_verify_do_not_change_the_evidence_root
```

The failure is outside this slice and no attestation file is changed. The same
test passes in isolation (`1 passed in 0.22s`), but it remains the full gate's
one failure under the normal suite order.
