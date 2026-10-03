# US2 activation evidence

Tested revision `e351051ba7ba5bf2ca59faa5b04aa13413e628bd`. All results below are from this worktree.

- Focused: `uv run pytest -q tests/test_221_activation_patch.py` — exit 0, 9 passed.
- Preserved controls: 185, 220, 229, 230, release-headroom, release-path, and gates — exit 0, 177 passed, 1 warning.
- Handoff: `uv run pytest -q` — exit 0, 8,227 passed, 58 skipped, 0 failed, 26 warnings, 1,456.91 seconds.
- Output final CLI: `uv run ergane check output . --base-ref e351051ba7ba5bf2ca59faa5b04aa13413e628bd --write-scope worktree --diff-size-limit 98304` — exit 0, PASS, 89,623 bytes.
- Controls exercised: real PR and native tuple events; accepted selection and exact selected/deselected complement; four real workers before aggregate; skipped, cancelled, missing, failed, corrupted, foreign, and post-filtered evidence refusals; identity fallback; planning failure on PR/native/push; exact forward and inverse policy restoration; all four policy-owner entrypoints, including complete 220 `_shadow_policy`.
- Full logs and generated bulky patches stayed outside the judged patch; only bounded results and hashes are committed.
- Hashes: `prepare_activation.py` `fed80da74d9b128a25842a6fc6fe08344a05485799c8e05f1b24874a91676c67`; `activation-template.yml` `6598c7988087c139bea17b7af8e6bf3c9e69b9947a919a21a213db6ca7d7c37a`; `activation-policy.md` `00cbbc21a32fcb32d91a04c80b409873a6bc0826f80637133969aca2cd22d28a`; `test_221_activation_patch.py` `0b7fb52bbb966dd4ba4bcee9d148abbf18d0b48359bf29266cc5f6c6f1acdc6d`; baseline workflow `77bc6948cf1b2854ad5cbe5fa62231f3951051580685caa84b2b24de415e5314`; selector `652b6d68b6c797af72da7e3c5566fd30c1045ee53a634f76af73eb366ab8b9f3`.
- Authority: no live workflow, ruleset, dispatch, secret, required check, activation, pilot, or publication action occurred.
