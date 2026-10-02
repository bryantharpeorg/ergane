# US2 activation preparation evidence

Revision: `e641ce72b74f42fb471c9fd7a0486a1286e747d3`

## Commands and outcomes

| Command | Exit | Result |
| --- | ---: | --- |
| `uv run pytest -q tests/test_221_activation_patch.py` | 0 | 6 passed in 2.86s |
| `uv run pytest -q tests/test_185_required_ci_headroom.py tests/test_220_shadow_workflow.py tests/test_229_planning_only_ci.py tests/test_230_required_ci_evidence.py` | 0 | 114 passed, 1 warning in 95.15s |
| `uv run pytest -q` | 0 | 8216 passed, 58 skipped, 26 warnings in 1455.77s |
| `uv run ergane check output . --base-ref e641ce72b74f42fb471c9fd7a0486a1286e747d3 --write-scope worktree --diff-size-limit 98304` | 0 | `PASS`, `patch_bytes: 62407`, `limit_bytes: 98304` |

The focused controls prove inert hash-bound preparation, missing/changed
authority refusal, complete selection/envelope fail-closed behavior, worker
fail-closed aggregation, and exact inverse restoration. The staged controls
preserve the 185, 220, 229, and 230 deadline, trigger, planning, parity,
identity, and failure contracts. The complete local gate is not hosted evidence.

## Artifact and source hashes

- Live workflow SHA-256: `77bc6948cf1b2854ad5cbe5fa62231f3951051580685caa84b2b24de415e5314`
- Accepted lane policy SHA-256: `652b6d68b6c797af72da7e3c5566fd30c1045ee53a634f76af73eb366ab8b9f3`
- Candidate template SHA-256: `c37d35433f9e30fda6917d80ee4d265dc460e4a11786b8f50241c414db6e92fd`
- Review policy SHA-256: `7c465b3d49b7d130ee473daecf582a70e4422288f8d47d37bedc71e63a135b91`
- Patch builder SHA-256: `0575d2a222f0b3266da3f17638e4f959930bba3154acf59333981f8f6ce0a298`
- Focused test SHA-256: `8bc85d2faec46a8ebb0f0e28910996e1f16b3bf89d8d1d8a36efbba2529b0bc6`

## Authority boundary

Only the four declared US2 files existed in the focused work-tree status before
this evidence artifact. The live workflow, lane policy, rulesets, secrets,
required checks, triggers, manifest gate, publication workflows, and planning
route were not edited. The generated patches are inert review outputs and are
not applied or execution-authorized. Post-return hosted qualification and the
Operator's activation decision remain pending.
