# US2 activation evidence

Tested revision: `7ac424a7e5f657af55826face31336121356cdb2`; frozen base `a1599d37f0656d2b4826159bc470308002fd9bf3`.

- Focused: `uv run pytest -q tests/test_221_activation_patch.py` — exit 0, 9 passed.
- Handoff: `uv run pytest -q` — exit 0, 8,227 passed, 58 skipped, 0 failed, 1,456.98 seconds.
- Output: `uv run ergane check output . --base-ref a1599d37f0656d2b4826159bc470308002fd9bf3 --write-scope worktree --diff-size-limit 98304` — exit 0, PASS, `97,573` bytes.
- Controls: real PR/native tuple events; complete selected/deselected envelopes; four real workers; route, dependency, skip/missing, identity-fallback and four owner-policy negatives; exact forward/inverse restoration; protected push serial child.
- Hashes: `prepare_activation.py` `be2a1fdd39c16567acd19d1c2c143df743a68b2fdef5a28be5194ab8cf7a1462`; `activation-template.yml` `b58313798e7f09bed03825e24d5759955247f606e113a3c15fd4bf9942418ed4`; `activation-policy.md` `00cbbc21a32fcb32d91a04c80b409873a6bc0826f80637133969aca2cd22d28a`; `test_221_activation_patch.py` `88880e477696f054651e0f9ba762221820205ebdf11a8479592ebab69bb9b576`; baseline workflow `77bc6948cf1b2854ad5cbe5fa62231f3951051580685caa84b2b24de415e5314`; selector `652b6d68b6c797af72da7e3c5566fd30c1045ee53a634f76af73eb366ab8b9f3`.
- Authority: no live workflow, ruleset, dispatch, secret, required check, activation, or pilot action occurred.
