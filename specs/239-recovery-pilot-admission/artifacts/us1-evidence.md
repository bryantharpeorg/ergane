# US1 implementation evidence

This note records the actual local checks run for the US1 slice. It grants no
activation, dispatch, landing, pilot, or publication authority.

## Focused verification

```text
$ uv run pytest -q tests/test_239_prospective_pilot.py
4 passed in 1.07s
```

The run covers the closed pre-assignment freeze, append-only bindings for
failed/unfinished/rejected/bound attempts, owned Git source-chain advancement,
replay/duplicate/foreign/drift/missing-provenance/expiry/allowance refusals,
schema-2 derivation, and final schema-1/2 evaluation with unchanged thresholds.

```text
$ uv run pytest -q tests/test_221_pilot_protocol.py tests/test_221_pilot_decision.py tests/test_237_combined_pipeline.py tests/test_218_profile_validator.py
49 passed, 1 warning in 457.01s (0:07:37)
```

This affected-control run preserves the historical schema-1/2 authorities,
237 parallel owner controls, final evaluator boundaries, and corpus profile
behavior.

## Handoff checks

```text
$ uv run ergane check output . --base-ref 8445ea0bddb002934b60e1fb13c6718a5cb868cc --write-scope worktree --diff-size-limit 98304
output: PASS
has_diff: yes
patch_bytes: 62117
limit_bytes: 98304
```

```text
$ uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 2400
parallel gate records: .cache/parallel-3f5bb02e177d4c26870bf9cb8d655db1
{"status": "PASS", "errors": []}
```
