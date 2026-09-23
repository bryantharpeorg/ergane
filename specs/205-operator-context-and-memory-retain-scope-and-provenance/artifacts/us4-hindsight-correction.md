# US4 Hindsight correction proof

Run date: 2026-09-23.

## Independent controls

`uv run pytest -q tests/test_205_us4_memory_boundaries.py` passed all five controls:

1. OpenAPI 3.1 dialect is separate from Hindsight `info.version=0.10.0`; required methods and filter/pagination response semantics are qualified.
2. Recall rejects response or entry provenance whose operator, project, bank or scope is wrong even when strict tags were requested.
3. Pending operations continue polling through bounded backoff; a retained operation remains honestly pending at deadline, while direct status polling reports a typed timeout.
4. Injected duplicate windows deduplicate, malformed metadata preserves explicit partial state, and an incomplete window leaves the cursor incomplete.
5. Real document pagination respects 100/page and 20-page bounds, deduplicates across cursor pages, freezes the same `window` end cutoff, and advances only after complete validation.

## Regression checks

- `uv run pytest -q tests/test_controlplane_verify.py tests/test_controlplane_config.py tests/test_205_us1_context.py tests/test_205_us2_memory.py tests/test_205_us3_boundaries.py tests/test_205_us4_memory_boundaries.py`: 61 passed.
- `uv run pytest -q`: 7,449 passed, 58 skipped.
- `git diff --check`: no whitespace errors.

The diff stayed below the 64 KiB judge-input bound; compact command summaries are retained here rather than full gate output.
