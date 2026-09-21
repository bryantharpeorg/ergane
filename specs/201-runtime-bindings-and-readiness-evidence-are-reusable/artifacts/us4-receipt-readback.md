# US4 receipt-readback handoff

- Source: checked source `7cfa628139718fe79b13624b1f157d01c166c994`; implementation base `6d93f38`.
- Focused: `uv run pytest -q tests/test_201_us4_receipt_readback.py tests/test_201_us2_receipt.py tests/test_201_us2_receipt_storage.py tests/test_201_us2_receipt_provenance.py tests/test_201_us2_receipt_fixtures.py`
- Focused result: exit `0`; `88 passed` in `0.32s`.
- Handoff: `uv run pytest -q`
- Handoff result: exit `0`; `7192 passed, 58 skipped, 21 warnings in 843.56s (0:14:03)`.
- Round trips: one canonical version-1 execution receipt was decoded as a dictionary, decoded from canonical JSON, returned by exact duplicate recording, and loaded through the read-only store. Every path returned the same receipt and canonical serializer bytes as the source; launch rows remained unchanged.
- Journal evidence: after recording the valid receipt, the fixture truncates/checkpoints WAL state before capturing exact journal bytes. The idempotent duplicate and read-only store observations leave those bytes identical. The external malformed-row fixture captures exact bytes after insertion/checkpoint; readback refuses with one bounded typed error and those bytes remain identical, with launch records unchanged and no partial receipt returned.
- Negative controls: unknown keys at the receipt, host, target, runner, execution, judge, policy, receipt value, resolved policy value, check, and refinement-estimate mapping levels; top-level missing fields; missing nested mappings; wrong arrays/scalars/booleans; unsupported schema, scope, check status, and role; duplicate check ids; secret-bearing receipt/check evidence; oversized bounded evidence; inconsistent unavailable policy evidence; non-judge judge identity; and malformed externally inserted journal rows.
- Readback strictness: unknown mappings are rejected, the typed receipt is constructed, and the shared semantic validator runs with strict bounded-evidence checking. Canonical receipts whose reasons were already redacted or bounded by the serializer still round trip.
- No live provider, Temporal, Telegram, forge, operator store, browser, or private-target qualification was exercised.
- Story diff measured after this artifact: 24290 bytes; below `DIFF_INPUT_LIMIT` (65536).
