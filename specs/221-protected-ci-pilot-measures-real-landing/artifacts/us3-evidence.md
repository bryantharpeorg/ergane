# US3 evidence

- Base/attempt revision: `8d69d78b37696c910521cac4fc964c5c248cbd34`.
- Output check: `ergane check output . --base-ref 8d69d78b37696c910521cac4fc964c5c248cbd34 --write-scope worktree --diff-size-limit 98304`; exit 0, pre-evidence `patch_bytes: 34754`.
- Focused check: `uv run pytest -q tests/test_221_pilot_protocol.py`; exit 0, `9 passed in 0.24s`.
- Preserved controls: `uv run pytest -q tests/test_221_pilot_decision.py tests/test_221_activation_patch.py`; exit 0, `17 passed, 1 warning in 10.92s`.
- Full declared gate: `uv run pytest -q`; exit 0, `8236 passed, 58 skipped, 26 warnings in 1462.12s (0:24:22)`.
- CLI control executed through `python -m scripts.ci_evidence.pilot_preflight` in the focused tests; the positive wrote `{"status":"AUTHORIZED"}` to stdout and the stale packet produced exit 2 with no stdout.
- Source hashes: pilot_preflight `6cab47c2295a95c4ac9ab3ef97a6aa7f4c92698ce39eedf5e52d4960e7a5aaaa`, test `398ea814dfb7e82337042ce73abd606f0bd56a358bf572103a48a80838a5b4d6`, runbook `556da56b5a56a059a7e561f135f13073f90b45310f97b8cf3f343ee9dd04d6d9`.
- Scope: offline fixture and packet rehearsal only. No real pilot, activation, renew, promote, tag, publish, merge, or protected mutation was requested.
