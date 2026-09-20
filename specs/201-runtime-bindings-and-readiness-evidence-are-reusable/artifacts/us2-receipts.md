# US2 receipt handoff

- Source: `7cfa628139718fe79b13624b1f157d01c166c994`; implementation at `14b8274`.
- Focused: `uv run pytest -q tests/test_201_us2_receipt.py tests/test_201_us2_receipt_storage.py tests/test_201_us2_receipt_provenance.py tests/test_attestation_identity.py tests/test_attestation_judge_history.py tests/test_attestation_usage.py tests/test_final_sweep.py::test_the_component_cannot_even_spell_a_cap -q`
- Focused result: exit `0`; `229 passed, 1 warning in 12.99s`.
- Handoff: `uv run pytest -q`
- Handoff result: exit `0`; `7075 passed, 58 skipped, 21 warnings in 834.67s (0:13:54)`.
- Negative controls: unsupported schema, unknown scope, incomplete identity, duplicate check id, check count 129, secret-bearing receipt id, secret-bearing fingerprint, oversized/secret-bearing check reason, exact duplicate, conflicting duplicate, reused receipt id with changed delivery, colliding target-local delivery, old journal read, absent journal read.
- Secret-field controls: host value, target value, policy value, resolved policy value and source, runner route/backend/model, receipt/check observation time, check expiry time, refinement estimate source, prompt-bearing check time, and binding name.
- Persistence: `record_readiness_receipt` appends to an existing launch journal, rejects a changed identity or content, preserves distinct chronological deliveries, and `read_receipt_store` opens read-only and returns unavailable without initializing an old or absent store.
- Provenance: serialized schema, scope, host/boot identity, target/base/spec revision, role/route, resolved policy values with sources, 193 common uncertainty, resolved diff bound, and separately labelled refinement estimate are represented. Unavailable fields carry reasons and no source/value.
- No live provider, Temporal, Telegram, forge, operator store, browser, or private-target qualification was exercised.
- Story diff measured after this artifact: 53455 bytes; below `DIFF_INPUT_LIMIT` (65536).
