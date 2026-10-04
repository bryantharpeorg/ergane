# US1 execution evidence

- Source: worktree branch `factory/234-partition-results-fit-current-suite/us1`, base `1967c78df2934ba21e2b5b9e652dceafbfb33728`.
- Repair: `scripts/ci_evidence/run_partition.py` changes only `MAX_RESULT_BYTES` from `1048576` to `8388608`.
- Red control: `uv run pytest -q tests/test_234_partition_result_capacity.py` exited `1` with `refusal: partition result exceeds 1048576 bytes`.
- Focused control: `uv run pytest -q tests/test_234_partition_result_capacity.py` exited `0`; `5 passed` (latest non-success control replay also exited `0`; `1 passed`).
- Real worker control: `uv run python - <<'PY' ... _lab/_worker ...` generated 6,000 disposable tests, recorded the full serial reference, and exited `0`.
- Published result: `3283514` bytes; SHA-256 `7b840617a3fab7243e61c8a1d6691f593502aef0e61768c726a5a68d61be6b6b`; terminal `complete`; packet seal `complete`.
- Raw evidence: events SHA-256 `5715a532f7694b208cb752d0c839de78efb6817c01077fce22c987fbf834ec09`; packet SHA-256 `13638781f2d32b4589149e86bb76364f0d7fd875bba4f5510b2593ff89f339a5`.
- Actual aggregate consumer returned `PASS`; all 6,000 identities, 18,000 phase rows, per-phase outcomes, millisecond duration values, source identity, and artifact digests matched.
- Negative controls: wrong `source_head` returned `FAIL` naming `source_head`; a removed raw test returned `FAIL` with `missing-test-id`; a foreign assignment returned `FAIL` because it did not equal the trusted plan.
- Bound controls: exactly `8388608` bytes were preserved byte for byte; `8388609` bytes were refused without creating a result; malformed JSON and a `67108865`-byte aggregate manifest were refused; cumulative parser input remained refused.
- Publication controls: identical replay was idempotent; different bytes were refused and left the original result unchanged; refused writes left no partial output or staging residue.
- Failure controls: a real failed 6,001-test run exited `1`, remained `failed`, retained raw digests, had no complete seal, and the aggregate returned `FAIL` because the raw evidence was not complete.
- Interrupted control: a real timed-out run exited `124`, remained `incomplete`, retained raw digests, had no complete seal, and the aggregate returned `FAIL` because the raw evidence was not complete.

## Gate record

- Exact output/hygiene preflight before complete gate: `PASS`; diff `22138` bytes, limit `98304`.
- Complete declared gate (`uv run pytest -q`): `PASS`; `8249 passed, 58 skipped, 26 warnings in 1545.83s`.
- Exact output/hygiene preflight before return: `PASS`.
- Revalidated exact output/hygiene preflight: `PASS`; diff `22222` bytes.
- Revalidated complete declared gate (`uv run pytest -q`): `PASS`; `8249 passed, 58 skipped, 25 warnings in 1528.88s`.
