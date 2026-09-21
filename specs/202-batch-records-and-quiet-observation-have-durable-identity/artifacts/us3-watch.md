# 202-US3 watch evidence

- Commands: `uv run pytest -q tests/test_202_us3_quiet_watch.py tests/test_202_us3_supervision_setting.py`; `uv run pytest -q`.
- Source revision checked: `7cfa628139718fe79b13624b1f157d01c166c994`.
- Focused result: `22 passed` (`12` quiet-watch, `10` parser).
- Full handoff gate: `7349 passed, 58 skipped`; no external provider, live Temporal, live store, or service change.
- Clock evidence: 276 controlled ticks, 30 seconds each, `8280` seconds total; cursor ticks `276`, semantic fingerprint unchanged, `0` events.
- Tick/read bounds: `256` envelopes, `262144` bytes, `5` seconds; overflow/read timeout become explicit cursor gaps.
- Diff budget: `63036` assembled bytes measured against the `65536`-byte story refusal bound.
- Delivery controls: explicit `failed`, unproved `unknown`, and unavailable provider `unavailable`; one stable notification identity per stable event identity.
