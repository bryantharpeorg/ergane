# US2 activation evidence

Tested revision `1b5ac3b1a1b69cc7319d6ae3a5499af6f5c8865f`; frozen base is identical. All results below are from this worktree.

- Focused: `uv run pytest -q tests/test_221_activation_patch.py` — exit 0, 9 passed.
- Preserved controls: 185, 220, 229, 230, release-headroom, release-path, gates, and US2 tests — exit 0, 186 passed.
- Handoff: `uv run pytest -q` — exit 0, 8,227 passed, 58 skipped, 0 failed, 1,454.93 seconds.
- Output final CLI: `uv run ergane check output . --base-ref 1b5ac3b1a1b69cc7319d6ae3a5499af6f5c8865f --write-scope worktree --diff-size-limit 98304` — exit 0, PASS, 89,771 bytes.
- Controls exercised: real PR and native tuple events; accepted selection and exact selected/deselected complement; four real workers before aggregate; skipped, cancelled, missing, failed, corrupted, foreign, and post-filtered evidence refusals; identity fallback; planning failure on PR/native/push; exact forward and inverse policy restoration; all four policy-owner entrypoints, including complete 220 `_shadow_policy`.
- Full logs and generated bulky patches stayed outside the judged patch; only bounded results and hashes are committed.
- Hashes: `prepare_activation.py` `ed47459d91d9652e23f5a21076ee7817e7549af6c38754bc25212eec4379cc13`; `activation-template.yml` `6598c7988087c139bea17b7af8e6bf3c9e69b9947a919a21a213db6ca7d7c37a`; `activation-policy.md` `00cbbc21a32fcb32d91a04c80b409873a6bc0826f80637133969aca2cd22d28a`; `test_221_activation_patch.py` `acf5600acb78f3e41ba217e2513ebb94ca2041dd94c556ecfa8ab44cbb8d8bf9`; baseline workflow `77bc6948cf1b2854ad5cbe5fa62231f3951051580685caa84b2b24de415e5314`; selector `652b6d68b6c797af72da7e3c5566fd30c1045ee53a634f76af73eb366ab8b9f3`.
- Authority: no live workflow, ruleset, dispatch, secret, required check, activation, pilot, or publication action occurred.
