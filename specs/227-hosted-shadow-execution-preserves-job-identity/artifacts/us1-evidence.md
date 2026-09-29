# US1 evidence

- Revision under test: `3f8581b0b25ac92b4f412a7324ebacf35945e7fb`
- Focused controls: `uv run pytest -q tests/test_227_hosted_shadow_execution.py tests/test_220_shadow_workflow.py tests/test_220_aggregate_evidence.py tests/test_220_partition_execution.py tests/test_185_required_ci_headroom.py` — 76 passed, 0 failed.
- Executable workflow controls passed for distinct space-bearing runner values, complete four-partition parity, independent provider identity, equal merge-group/push source and checkout revisions, and a scaled timeout with attributable incomplete evidence; restored hosted cutoff, provider mutations, forged worker identity, stale metadata and context-scope regressions refused.
- actionlint v1.7.12: official Linux arm64 release SHA-256 `325e971b6ba9bfa504672e29be93c24981eeb1c07576d730e9f7c8805afff0c6`; `.cache/227-actionlint/actionlint -shellcheck= -pyflakes= .github/workflows/test.yml` — exit 0.
- Factory output/hygiene preflight: base `3f8581b0b25ac92b4f412a7324ebacf35945e7fb`, worktree scope, limit 98,304 bytes; before the full suite measured 67,357 bytes, before return measured 69,631 bytes; no hygiene violations.
- Declared handoff gate: `uv run pytest -q` — 8,079 passed, 58 skipped, 26 warnings, in 1,346.81 seconds; the unchanged 1800-second local deadline was observed with 453.19 seconds remaining.
- Return actionlint: the same checksum-verified v1.7.12 command exited 0.
- Changed artifact SHA-256 values:
  - `.github/workflows/test.yml` — `8ca5aa421069e086821d870634e2cbd166bc2b0646b1b6151573e4cb96b21366`
  - `scripts/ci_evidence/aggregate.py` — `176d1ea7b6abc4bbc6405113cadb46cde71d6d73c8c52f2caa73ba3891ea37a6`
  - `scripts/ci_evidence/shadow_manifest.py` — `972245b538374c4e73222883e20098a5bd448fca951d806c806d6c33a76864a7`
  - `tests/test_227_hosted_shadow_execution.py` — `12325efbd165b6403714360e221bbbfe0288769ba73103364e29a6d199fb0054`
  - `tests/test_220_shadow_workflow.py` — `3909516b2fe0dafeb9c247f7f36e3af3aad523aaf02973a04fbf600eab9258a5`
  - `docs/ci/hosted-qualification.md` — `d4b840a26c6eb19ba51d057328383b0cb66c20ceaf71691bb2b07b910560a94b`
