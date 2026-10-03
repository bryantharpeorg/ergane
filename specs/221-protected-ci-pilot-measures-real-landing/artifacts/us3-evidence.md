# US3 evidence

- Base/attempt revision: `1dca9e4192f54e8fa41fcb59962472c6369f5154`; work is limited to the four declared US3 writes.
- Output preflight: `ergane check output . --base-ref 1dca9e4192f54e8fa41fcb59962472c6369f5154 --write-scope worktree --diff-size-limit 98304`; exit 0, pre-evidence `patch_bytes: 59509`.
- Focused check: `uv run pytest -q tests/test_221_pilot_protocol.py`; exit 0, `11 passed in 0.70s`.
- Preserved controls: `uv run pytest -q tests/test_221_pilot_decision.py tests/test_221_activation_patch.py`; exit 0, `17 passed, 1 warning in 11.46s`.
- Combined US1/US2/US3 controls: `uv run pytest -q tests/test_221_pilot_protocol.py tests/test_221_pilot_decision.py tests/test_221_activation_patch.py`; exit 0, `28 passed, 1 warning in 11.28s`.
- Full declared gate: `uv run pytest -q`; exit 0, `8238 passed, 58 skipped, 26 warnings in 1460.94s (0:24:20)`. Live-tier checks remained skipped because no live service credentials were supplied; the process exited 0.
- Exact final output preflight: `ergane check output . --base-ref 1dca9e4192f54e8fa41fcb59962472c6369f5154 --write-scope worktree --diff-size-limit 98304`; exit 0, final `patch_bytes: 61802`.
- Source hashes: pilot preflight `9bc4b39e56de3305a5142d784b657c820d200a80d1dca673b539d4a0f941e9d1`; protocol tests `ab81f5001bcde26698408eb73000c2d73ea66378803a0fecf630938d722ecf6e`; runbook `be36b7aacdeec3a0d677b3f14f520bb5ed2c3ba94f59465222d86ee50d330a56`.
- Hygiene check: `git diff --check`; exit 0.
- Offline CLI controls covered authorization, duplicate-key refusal, `SAFETY_STOP` with exit 1, expired-window `KEEP_ACTIVE_REQUESTED`, actual US1 producer reports, and the hash-bound inert US2 review packet.
- Scope: offline fixture and packet rehearsal only. No real pilot, activation, authority renewal, promotion, tag, publication, merge, or protected mutation was requested.
