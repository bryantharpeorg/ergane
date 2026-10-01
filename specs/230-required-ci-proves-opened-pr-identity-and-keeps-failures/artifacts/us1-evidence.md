# US1 required-CI identity and failure evidence

**Scope**: local fixture and workflow evidence only. The independent pipeline,
judge, required head/native checks, protected-content reconciliation and actual
hosted route qualification remain outside this node. No PR731 failure attribution,
hosted speedup, pilot, shadow activation or release action is claimed.

## Identity and copied inputs

- Frozen base and current worktree HEAD: `fd21d80444edfb66273842a0d4681963bf3a22ea`.
- Branch: `factory/230-required-ci-proves-opened-pr-identity-and-keeps-failures/us1`.
- Router SHA-256: `35662796df66e83c50b0acec2511a5916a5dd190dbef79a6fc7cd51f597780c0`.
- Workflow SHA-256: `77bc6948cf1b2854ad5cbe5fa62231f3951051580685caa84b2b24de415e5314`.
- Exact protected trio hashes:
  `spec.md` `f5dcebe5399e2a30cf898319fef6fff29647f5b17018c0c7e485d11494ef8131`;
  `plan.md` `5beb0cf4c4c1df089777d51620ddf2bc09750d86dbc816ace93f4da1f316c3e0`;
  `tasks.md` `23c73e0204099bfb9e81e0df66437e126c7ea1e8cecb954b662ee122fccb1998`.
- The three worktree files matched the approved protected source byte-for-byte before
  implementation. The complete `spec.md` corpus count is `213`, and
  `tests/test_218_profile_validator.py` retained `EXPECTED_CORPUS_SIZE = 213`.

## Real controls

- Test-first command: `uv run pytest -q tests/test_230_required_ci_evidence.py`.
  RED result: `32 failed, 3 passed in 12.28s`; the failures were the intended
  missing identity, stream, workflow and upload controls.
- Focused command: `uv run pytest -q tests/test_230_required_ci_evidence.py
  tests/test_229_planning_only_ci.py tests/test_185_required_ci_headroom.py
  tests/test_220_shadow_workflow.py`.
  First result: `113 passed, 1 failed in 97.20s`; the old empty-diff assertion still
  expected unavailable identities. After aligning only that control, the targeted
  rerun passed (`1 passed in 2.14s`).
- Corpus command: `uv run pytest -q tests/test_218_profile_validator.py`.
  Result: `4 passed, 1 warning in 31.31s`.
- The new controls cover missing/null/present opened metadata, all three event
  domains, explicit-checkout agreement and contradiction, absent argument versus
  empty workflow output, malformed/unavailable/wrong/source inputs, reversed
  parents, dirty/untracked/stale checkout, planning refusal, non-planning fallback,
  and an independently mutated always-run report upload. The bounded fallback seed
  intercepted only the expensive invocation, ran one real failing pytest node, and
  proved the node, assertion, stdout/stderr and exit `1` reached the parent.
- The 185/220/220-preserved negative mutations still reject route skip/removal,
  command replacement, exit masking, setup/integrity loss, shallow checkout,
  deadline and trigger drift while resolving the route by id.

## Workflow and gates

- Pinned actionlint: `1.7.12`, release SHA-256
  `325e971b6ba9bfa504672e29be93c24981eeb1c07576d730e9f7c8805afff0c6`;
  command `.cache/actionlint/actionlint -shellcheck= -pyflakes= .github/workflows/test.yml`;
  exit `0`.
- Exact pre-full-gate command: `uv run ergane check output . --base-ref
  fd21d80444edfb66273842a0d4681963bf3a22ea --write-scope worktree
  --diff-size-limit 98304`.
  Result: PASS, `45616` bytes against `98304`.
- The same exact command was rerun immediately before return after evidence assembly;
  it passed under the unchanged `98304`-byte ceiling.
- Unchanged full gate command: `uv run pytest -q`.
  Result: PASS, `8183 passed, 58 skipped, 26 warnings in 1446.12s (0:24:06)`.
  Full log: `/tmp/ergane-230-us1-full-suite.log`.
- The unchanged declared independent pipeline and judge remain mandatory and were
  not invoked or substituted by the local gate.
