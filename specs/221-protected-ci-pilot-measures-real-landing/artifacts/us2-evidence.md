# US2 evidence

## Run identity

- Base and worktree revision: `88b57153af9fb4d33c0276ca0119a312a06dad15`.
- Command: `uv run pytest -q` — exit 0; `8214 passed, 58 skipped` in `1465.46s`.
- Focused command: `uv run pytest -q tests/test_221_activation_patch.py` — exit 0; 4 passed.
- Exact output/hygiene command: `ergane check output . --base-ref 88b57153af9fb4d33c0276ca0119a312a06dad15 --write-scope worktree --diff-size-limit 98304` — before evidence, exit 0; `PASS`; 73,104 bytes.
- Live inputs and generated-source SHA-256:
  - workflow `77bc6948cf1b2854ad5cbe5fa62231f3951051580685caa84b2b24de415e5314`
  - accepted policy `652b6d68b6c797af72da7e3c5566fd30c1045ee53a634f76af73eb366ab8b9f3`
  - adapter `9497a010a71284ba64cf9bc32afa5d87ec82836babe695a52a6c3010b1339b0d`
  - template `27d0b7a8b152dddf795f5c2ca8af38acbbc9c60632a7a10510d867f658f7a059`
  - policy document `623c1177e321e6f10ba96ba63750283ba6bf8e9eaa70ba4c5346a4b97f99090c`

## Covered controls

- Preparation consumes an approved Operator proposal with pinned hashes and
  exact workflow/policy bytes. It refuses approval status, baseline drift, or
  absent correctness/plausibility proof. Generated forward and inverse patches
  are inert artifacts; activation is confined to disposable Git copies.
- Selection preserves accepted 219-US4 interfaces and policy. PR controls
  require distinct source and tested checkout identity; merge-group controls
  allow their supported identity equality. Routine admission includes a new
  test, retained live selections are exact, path/identity ambiguity and stale
  selection select the full extended envelope, and the complete
  selected-plus-deselected inventory must match the literal fresh collection
  inventory. Post-filtered and foreign inventories are rejected.
- The generated DAG has one `test` context and preserves the exact serial
  command on both protected push branches. PR and native merge-group tests are
  fail-closed, depend on the collector and every exactly-four worker finishing,
  and contain no workflow-level concurrency rule. Dependency controls exercise
  success, failure, skipped/cancelled/missing work, and identity mismatch.
- Positive execution uses the rendered `collect-plan`, four `worker-test`, and
  `test-aggregate` commands with the declared checkout/environment and exact
  run, attempt, job, source, tested, event and runner identities. Raw and lane
  phase evidence are reconciled; valid declared skips are accepted, while real
  undeclared runtime skips and xfail are refused. Collector, four worker, and
  aggregate controls use separate roots and artifact-transfer semantics.
- The four 185, 220, 229, and 230 stage owners retain their negative controls;
  active structural replacements are stage-aware and the inverse restores the
  exact workflow and required-context, merge-queue, local-gate, and
  publication assertions. No live workflow, ruleset, secret, dispatch, or
  required check is changed.

Activation and measured pilot qualification remain post-return Operator
authority. No generated patch may be applied automatically.
