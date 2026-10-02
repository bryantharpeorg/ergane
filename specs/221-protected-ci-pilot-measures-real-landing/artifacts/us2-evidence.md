# US2 activation preparation evidence

Revision: `1ab27a8e14b7a1d8898a2c8547c7bd090c84dc90`

## Commands and outcomes

| Command | Exit | Result |
| --- | ---: | --- |
| `uv run pytest -q tests/test_221_activation_patch.py` | 0 | 6 passed in 2.81s |
| `uv run pytest -q tests/test_185_required_ci_headroom.py tests/test_229_planning_only_ci.py tests/test_220_shadow_workflow.py tests/test_230_required_ci_evidence.py` | 0 | 114 passed, 1 warning in 95.29s |
| `uv run pytest -q` | 0 | 8216 passed, 58 skipped, 25 warnings in 1445.46s |
| `uv run --no-sync ergane check output . --base-ref 1ab27a8e14b7a1d8898a2c8547c7bd090c84dc90 --write-scope worktree --diff-size-limit 98304` | 0 | `PASS`; 69,095 bytes including this evidence |

The focused controls exercise inert hash-bound preparation, all missing or
changed authority states, exact selected and retained envelopes, the live
worker pipeline, raw/lane reconciliation, aggregate completion, dependency
failure containment, and exact inverse restoration. The staged controls retain
the 185, 220, 229, and 230 deadline, trigger, planning, parity, identity, and
failure contracts. The complete local gate is not hosted evidence.

## Artifact and source hashes

- Live workflow SHA-256: `77bc6948cf1b2854ad5cbe5fa62231f3951051580685caa84b2b24de415e5314`
- Accepted lane policy SHA-256: `652b6d68b6c797af72da7e3c5566fd30c1045ee53a634f76af73eb366ab8b9f3`
- Candidate template SHA-256: `52dd1018b891ec7d9a474f31ce23fdee74912083807768f6e1605e59b55ccd46`
- Review policy SHA-256: `7c465b3d49b7d130ee473daecf582a70e4422288f8d47d37bedc71e63a135b91`
- Patch builder SHA-256: `0575d2a222f0b3266da3f17638e4f959930bba3154acf59333981f8f6ce0a298`
- Focused test SHA-256: `8abca223d4689914d654aefcb7b80d3eb2e9a249ca9fa97d2f681f8cd2501ac2`

## Authority boundary

Only the five declared US2 paths exist in the work-tree status. The live
workflow, lane policy, rulesets, secrets, required checks, triggers, manifest
gate, publication workflows, and planning route were not edited. The generated
patches are inert review outputs and are not applied or execution-authorized.
Post-return hosted qualification and the Operator's activation decision remain
pending.
