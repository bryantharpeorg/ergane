# US5 scorer evidence

- Source revision: `056ea00c47a118792c43329f36f7435b8ebbbaa1`.
- Branch: `factory/195-a-launch-proves-its-runtime-policy-and-capabilities/us5`.
- Evidence captured: 2026-09-21T20:43:36Z UTC.

## Exact checks

```text
uv run pytest tests/test_195_us5_scorer_boundary.py -q
15 passed, 3 warnings in 2.52s

uv run pytest tests/test_interpreter.py -q
94 passed in 92.68s

uv run pytest tests/test_195_us5_scorer_boundary.py tests/test_verify_activities.py tests/test_judge.py tests/test_subscription_judge_workflow.py tests/test_codex_judge.py tests/test_201_us2_receipt_storage.py tests/test_201_us2_receipt_provenance.py tests/test_201_us4_receipt_readback.py tests/test_attestation_cli.py tests/test_188_us1_revision_filtering.py -q
290 passed, 7 warnings in 9.11s

uv run pytest -q
7305 passed, 58 skipped, 23 warnings in 851.44s
```

The focused negative controls include gateway and subscription guards before the
provider call, candidate mismatch, unavailable required capability, legacy
ungating, real strict activation refusal without the pending-review contract,
real unavailability consumption by the explicit policy, cancellation cleanup,
owner teardown, duplicate deliveries, legacy replay, cross-target readback, and
read-only text rendering.

## Gate and qualification boundary

Strict activation requires the versioned 194 pending-review policy. A readiness
refusal is typed unavailable and is consumed by that policy without changing
route, spending a provider retry, or producing an approval. The 194/199 real
combined-policy and deployed-capability qualification remains outside this
story's fixtures and remains required before activation.
