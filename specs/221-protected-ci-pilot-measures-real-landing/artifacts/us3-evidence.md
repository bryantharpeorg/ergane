# US3 evidence

- Base/attempt revision: `8da7e62bfd39bd688100b79789e38426efa7a24f`; work is limited to the four declared US3 writes.
- Focused check: `uv run pytest -q tests/test_221_pilot_protocol.py`; exit 0, `15 passed in 1.45s`.
- Preserved controls: `uv run pytest -q tests/test_221_pilot_protocol.py tests/test_221_pilot_decision.py tests/test_221_activation_patch.py`; exit 0, `32 passed, 1 warning in 11.94s`.
- Output preflight before the full gate: `PATH="$PWD/.venv/bin:$PATH" ergane check output . --base-ref 8da7e62bfd39bd688100b79789e38426efa7a24f --write-scope worktree --diff-size-limit 98304`; exit 0, `patch_bytes: 82505`.
- Full declared gate: `uv run pytest -q`; exit 0, `8242 passed, 58 skipped, 25 warnings in 1447.69s (0:24:07)`. Live-tier checks remained skipped because their declared live prerequisites were not supplied.
- Exact final output preflight: `PATH="$PWD/.venv/bin:$PATH" ergane check output . --base-ref 8da7e62bfd39bd688100b79789e38426efa7a24f --write-scope worktree --diff-size-limit 98304`; exit 0, `patch_bytes: 82498`.
- Hygiene check: `git diff --check`; exit 0.
- Source hashes: pilot preflight `852531bac75d888baac7ff43467178b086fcfe2628fdff72f8bbf83fa4853e8a`; protocol tests `9a4efec1da91770ac3d0184042beaca5a677ac73d56e1b22a0fd1b724170262f`; runbook `92531d3b0f4b81c2ee5b29881105d2bb77cbe3530d7adc487434e7310c173183`.
- Offline controls covered hash-bound inert review bytes, exact cohort labels and PR identities, declared native merge identity, expiry equality, missing/invalid baseline/candidate/matches evidence, sealed 901-second HOLD, finite-attempt accounting, protected rollback, and no automatic renewal, retry, promotion, tagging, or publication.
- Scope: offline rehearsal only. No real pilot, activation, authority renewal, promotion, tag, publication, merge, or protected mutation was requested.
