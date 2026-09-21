# US3 readiness checks

## Source and commands

- Source revision: `b97bf7feb7a0f773513707e50f463d7cbb107092` before this node's commit.
- Focused gate: `uv run pytest -q tests/test_201_us3_readiness_checks.py` — `39 passed in 0.13s`.
- Parser/init compatibility: `uv run pytest -q tests/test_120_rewrite_carries_forward.py tests/test_factory_yaml.py tests/test_201_us3_readiness_checks.py` — `229 passed in 1.61s`.
- Declared handoff gate: `uv run pytest -q` — `7252 passed, 58 skipped, 21 warnings in 843.26s (0:14:03)`.
- A first complete run exposed one init carry-forward invariant: `1 failed, 7251 passed`. The expected v2 carry set was updated for the additive `readiness` key and the same complete gate was rerun.

## Cache and provider controls

- Unchanged static evidence within the bound reuses all three static checks: reused `3`, invalidated `0`.
- Each identity invalidator is covered individually: manifest fingerprint, standards fingerprint, boot identity, credential-owner generation and credential expiry. Each changed observation is invalidated, not reused.
- Executable identity changes invalidate the required-tool result: invalidated `1`, reused `2`.
- `static_cache_ttl_s: 0` resolves from the manifest and causes reused `0` on the immediate repeat.
- Unavailable boot or deployment identity causes reused `0` on the repeat.
- Eviction is bounded to `128` entries; a 129th distinct observation leaves the cache at `128`.
- Owner/admission callbacks run once for each collection; two calls with changed state produced `2` calls and an explicit mismatch on the second.
- Zero-provider controls report `provider_calls: 0` and `probe_calls: 0`; the negative-control test patches subprocess, subprocess-exec and the Codex scoring completion seam so any invocation fails immediately.
- Account qualification from offline credential status remains `unavailable` for eligible/recoverable states and `mismatch` for missing/locally ineligible states; unknown and unqualified outcomes remain distinct.
- The empty-floor collector reports unavailable boot and deployment identities without inventing an observed host value.
