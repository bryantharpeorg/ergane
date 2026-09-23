# US6 receipt readback evidence

## Source and commands

- Source revision: `e69436704e63f088345b7385bc6dd08421603b4d`.
- Focused command: `uv run pytest -q tests/test_195_us5_scorer_boundary.py
  tests/test_195_us6_receipt_readback.py tests/test_attestation_cli.py
  tests/test_attestation_judge_history.py tests/test_188_us1_revision_filtering.py
  tests/test_181_us4_selected_launch.py
  tests/test_201_us2_receipt_provenance.py tests/test_201_us4_receipt_readback.py`.
- Focused result: `93 passed, 1 warning in 5.28s`.
- Command: `uv run pytest -q`.
- Final full handoff result: `7439 passed, 58 skipped, 21 warnings in 853.40s
  (0:14:13)`.

## Readback contract

`show_subject` now reads receipts after its existing exact subject/revision
launch filtering. Every receipt query supplies canonical target plus invocation
and delivery identifiers; receipts retain their own target, runner role,
execution delivery, and policy provenance in the response. JSON exposes
`readiness_receipts.available`, `unavailable_reason`, and projected `receipts`.

The same `attestation show` verb keeps JSON as its default and accepts
`--format text`; the text fixture prints:

```text
receipt alpha-receipt
schema_version: 1
observation_time: 2026-09-20T00:00:00Z
scope: execution
target: alpha/repo
role: builder
runner: claude-code
route: gateway
boot_identity: boot-1 (source: worker)
deployment_identity: unavailable (deployment identity was not frozen)
invocation_id: local-1
delivery_id: delivery-1
policy_version: alpha-policy (source: manifest)
manifest_fingerprint: aaaa…aaaa (source: manifest)
standards_fingerprint: bbbb…bbbb (source: standards)
verification_diff_limit: 65536 (source: factory.yaml)
common_uncertainty: unavailable (common uncertainty was not supplied)
check tool-present: satisfied (executable found)
diff_bound: 65536 (source: factory.yaml)
```

## Negative controls

- Colliding delivery identifiers across `alpha/repo` and `beta/repo` stay
  separated by the canonical target; the alpha read contains neither
  `beta/repo` nor `beta-policy`.
- Dropping `readiness_receipts` reports
  `readiness_receipts table is absent`, leaves the receipt list empty, and the
  test proves the journal bytes, launches, and table set are unchanged.
- An externally inserted receipt with `checks[0].status: failed` raises
  `malformed readiness receipt` and leaves the journal state unchanged.
- A prompt-bearing direct projection becomes `[REDACTED PROMPT]`; unavailable
  host and policy values keep `value: null` and their reasons instead of
  becoming zero or invented known values.
- Revision filtering still selects `201-attempt-1` and only receipts belonging
  to that selected launch.

## Candidate size

Final measured size is `11219` implementation bytes, `11386` test bytes, plus
this artifact. The total is below the `65536`-byte refusal bound.
