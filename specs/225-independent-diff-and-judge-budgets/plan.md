# Plan: Independent diff admission and judge evidence budgets

> **D-062 baseline:** Before dispatch, re-anchor every source identity below to
> the exact landed revision carrying the base-seeded scratch index, Ergane's
> output-first/post-gate output checks and `ergane check output`. Reuse and extend
> those seams. Do not add a second preflight or revert their regressions while
> implementing the remaining independent preferred/hard/evidence budgets.

## Source and reproduced mechanism

Reviewed accepted `ergane-buildout` at
`b1e633577b3773c2ae5a1452ffcbb9c3480faf2f`. Symbols govern; line anchors are
checked hints. Current source identities include:

- `factory/verify/diffbounds.py` (`101c01f437fac9154f33a62ed8ca17b01ace87234c51ffc7dff73b387505c92a`) — `DIFF_INPUT_LIMIT`, `DIFF_REFUSAL_THRESHOLD`, `assembled`, `abridgement` and `size_refusal` currently make the default threshold an alias of the judge input cap.
- `factory/verify/factory_yaml.py` (`0dea029e56be79414ce1bfc3ae54d99123e9e10b014c9e17f6786d8b33143ffe`) — `_read_diff_refusal_bytes` rejects a ceiling below `DIFF_INPUT_LIMIT`, explicitly preserving the coupling this hotfix removes.
- `factory/verify/diffcheck.py` (`9703d2c16e9c3ee65c4ec4e5a5262f59074fde6ad857d919fc43f0ac07654365`) — `judge_input`, `check_output` and `diff_size_refusal` already use the canonical scratch-index diff including untracked files.
- `factory/verify/judge.py` (`691077284678d902ab879f270ea7df3da082f8d45ec0145c9000a4d6e2d4a6f9`) — `build_prompt` currently spends gate bytes by reducing `prepare_diff`'s allowance, so a larger admitted diff is silently abridged.
- `factory/workgraph/workflow.py` (`1553d593d1581d9a655bc8cab7655b11216e43840b796b37480135e158815192`) and `factory/activities/verify_activities.py` (`5466c2d26c0b0840db723ce64e626538cbee3a7c67538a5d3b0ac96898890e1e`) — verification orchestration and activity seams where a deterministic size precheck can precede gates.
- `factory/verify/models.py` (`c98a23e9201471bd1c77d0a28a6a0ebe08c1d314b4bb6215cd4a6373e9b25233`) — durable output-check and refusal evidence; extend existing shapes rather than inventing an untracked warning channel.
- `ergane.yaml` (`90c95d69d83cdcd8db47a839b4625e07d7b4e137ead66ee35f4f847b192e0d45`) and `personas.yaml` (`99158ea073dc1b83e6706aefbd54bd4b8836b3a03fc92982633f4401d4c0a939`) — Ergane's manifest and unchanged Moonshot judge route.

The observed 219 candidate measured 71,083 assembled bytes, including a
reproduced 5,581-byte false deletion from the empty scratch index, while its
four owned files were being reduced around the configured 65,536-byte refusal
ceiling. Repeated shrinking and long reruns occurred because the hard default
was also the judge's old evidence cap. That observation motivates this 0.8
change. D-062 addresses the measurement and late-suite incident separately in
0.7; committed 0.8 regressions must retain that baseline and derive their own
exact boundary payloads for the remaining independent budgets.

## US1 approach

Keep one canonical measurement. Give it three independent policies:

1. A preferred size of 65,536 assembled bytes. Above it, an admitted change
   carries a durable warning with total bytes, preferred bytes and the bounded
   largest-file list. At or below it there is no warning.
2. A repository hard ceiling. The default remains 65,536 bytes. Ergane declares
   `diff_refusal_bytes: 98304`; the parser accepts a positive bounded integer
   without comparing it to the judge budget. Above the resolved ceiling, the
   same assembled measurement produces an actionable refusal.
3. A complete judge evidence budget of 131,072 bytes for diff plus gate blocks.
   Prompt assembly includes the admitted diff in full, then admits complete gate
   evidence only if the combined evidence fits. It must refuse or return an
   explicit unavailable/overflow outcome before transport when complete evidence
   cannot fit. Never turn an abridged prompt into a complete-review PASS.

Do not add a second git reader or hand-build a raw patch in the workflow. Reuse
`diffcheck.judge_input`, whose worktree reader uses a disposable scratch index
without mutating the node index, and pass its text through `diffbounds.assembled`.
Correct the scratch index so it begins with the frozen base tree before `add -A`:
that retains unchanged base-tracked paths even when current ignore rules match
them while still staging real tracked changes and untracked files. The warning
and refusal are two comparisons over that single result. Keep
`OVERSIZE_FILES_NAMED` for bounded largest contributors.

Run a cheap deterministic size-only activity before `run_gates`. This precheck
must use the node's frozen base and resolved repository ceiling, emit/record the
preferred warning when applicable, and stop the attempt before any gate or judge
activity when refused. The ordinary output check remains authoritative for
hygiene, write scope and artifacts and may reuse the precheck result or
revalidate the same bytes; do not weaken declared `verify_order`, gate semantics
or the final verdict truth table. Tests must prove zero gate and judge starts for
98,305 bytes and normal gate/judge progression for 98,304 bytes.

Replace the old prompt strategy that subtracts gate bytes by truncating the diff.
Render gate blocks completely, measure `assembled(diff)` plus their exact encoded
cost against 131,072, and preserve the full diff for every admitted Ergane
attempt. If the combined evidence exceeds the budget, name actual diff bytes,
gate bytes, total evidence bytes and the budget. This is a deterministic
pre-transport failure/unavailability, never a prompt with hidden omissions.
`prepare_diff` may remain as a defensive helper for legacy/direct callers, but
the production admitted path cannot use it to claim complete review after
truncation.

Verify model fit without changing routing. Use the current `judge` declaration
and supported model-capability/readiness surface to compare the maximum complete
prompt, including system text, worst supported criteria envelope and 131,072
bytes of evidence, with the active model's context. Committed controls must
refuse unknown or insufficient context and prove the check does not rewrite
model, route, fallback or reasoning settings. The Operator will repeat the
supported real judge-sized canary on the exact returned revision; synthetic
fixtures do not authorize a route edit.

Update the existing evidence descriptions, CLI/status rendering and receipts
only where needed to distinguish preferred warning, hard refusal and complete
judge evidence. Preserve historical rows and additive decoding defaults. Do not
rename old fields merely for style.

## Owned writes and exclusions

Expected implementation writes:

- `factory/verify/diffbounds.py`
- `factory/verify/diffcheck.py`
- `factory/verify/judge.py`
- `factory/verify/factory_yaml.py`
- `factory/verify/models.py`
- `factory/activities/verify_activities.py`
- `factory/workgraph/workflow.py`
- `factory/workgraph/worktree.py`
- existing narrow render/readback surfaces only if the new warning or overflow must round-trip
- `ergane.yaml`
- `.specify/memory/constitution.md`
- `docs/decisions.md`
- `tests/test_190_us3_governance.py`
- `tests/test_225_independent_diff_and_judge_budgets.py`
- `tests/test_worktree.py`
- narrowly necessary updates to `tests/test_092_two_limits.py`, `tests/test_092_manifest_threshold.py`, `tests/test_116_judge_sees_gates.py` and their exact golden evidence
- `specs/225-independent-diff-and-judge-budgets/artifacts/us1-evidence.md`

The Operator has approved the normative requirements and assigned their
implementation to 0.8. When that story executes, land the Principle VIII
amendment, new immutable D-060 entry and pinned governance regression atomically
with the working implementation; do not leave the standards claiming limits
the runtime does not yet enforce.

Excluded: model/persona/route changes, a new judge invocation, a second diff
assembly, file-type or directory exemptions, generated-file discounts, a new
service/dependency, release-DAG edits, active workflow changes, unrelated test
cleanup and instructions to compress readable code merely to satisfy a number.

## Development and independent checks

Add one literal boundary matrix over exact assembled sizes 65,536, 65,537,
98,304 and 98,305. Include tracked-only and untracked-file cases through the
real worktree reader, plus a base-tracked file matched by current ignore rules
that remains unchanged and absent from the patch; assert raw patch size is not
substituted. Run an actual
workflow/activity script proving oversize refusal precedes gates and judge.
Exercise the real prompt builder with maximum admitted diff, complete bounded
gate evidence, one-byte-over evidence and unchanged current routing metadata.

Development command:

`uv run pytest -q tests/test_225_independent_diff_and_judge_budgets.py tests/test_092_two_limits.py tests/test_092_manifest_threshold.py tests/test_116_judge_sees_gates.py tests/test_diff_size.py tests/test_worktree.py`

Then run the complete declared gate and factory judge. Record base/head, exact
source hashes, boundary sizes, activity start counts, full-evidence prompt bytes,
model-fit evidence and route identity in the bounded artifact. Raw logs stay
outside the diff.

## Named traps

- **Raw patch bytes are not assembled bytes**: headers and the always-complete
  file listing count. Every threshold assertion uses `assembled` over the
  scratch-index output.
- **Untracked work is still work**: use the existing staged scratch index; a
  committed-only `git diff` makes the early check and judge disagree.
- **An empty scratch index fabricates deletions**: initialize it from the frozen
  base before staging the worktree. Otherwise an unchanged base-tracked file
  matched by today's ignore rules disappears from the index and is charged to
  the attempt as a deletion.
- **A warning is not a refusal**: 65,537 through the applicable ceiling continues
  through gates and judge while retaining an actionable notice.
- **A larger evidence budget is not a larger PR default**: changing 131,072 must
  not move the undeclared 65,536 ceiling; changing a repository ceiling must not
  move the judge evidence budget.
- **Complete means complete**: no full-review PASS may carry an abridged diff or
  gate section. Overflow is a named deterministic outcome before transport.
- **Early means before cost**: an oversize attempt starts zero gate and judge
  activities. A later refusal after green gates does not satisfy this hotfix.
- **Model fit is route preserving**: measure the declared current judge; do not
  solve a fit defect by selecting another model or increasing a route limit.
- **The limits are guardrails, not formatting goals**: preserve readable code,
  tests and evidence. No exemptions or cosmetic shrinking guidance.
- **Activation is not landing**: the landed code remains inactive for workers
  until the Operator proves an empty floor and performs the supported exact-revision refresh.

## Refinement Record

```yaml
version: 1
reviewed_revision: b1e633577b3773c2ae5a1452ffcbb9c3480faf2f
stories:
  US1:
    tests:
    - path: tests/test_225_independent_diff_and_judge_budgets.py
      status: new
      disposition: add
      assertion: Prove exact preferred/hard/evidence boundaries, scratch-index inclusion of untracked files without fabricated deletion of unchanged base-tracked ignored paths, early refusal before gates, complete prompt evidence, explicit overflow and unchanged current judge route/model fit through production seams.
      decision: specs/225-independent-diff-and-judge-budgets/spec.md US1
    - path: tests/test_worktree.py
      status: existing
      disposition: preserve
      assertion: Pin the disposable scratch index to the frozen base so unchanged base-tracked paths matched by current ignore rules do not appear as deletions while real untracked files still appear.
      decision: Live 219 canonical measurement reproduced the empty-index false deletion on 2026-09-25.
    - path: tests/test_092_two_limits.py
      status: existing
      disposition: replace
      assertion: Preserve one assembled measurement while removing the equality and abridged-between-limits assumptions superseded by the approved complete-review policy.
      decision: Operator-approved 225 hotfix supersedes the old coupled/abridged behavior.
    - path: tests/test_092_manifest_threshold.py
      status: existing
      disposition: replace
      assertion: Preserve strict integer parsing and manifest threading while removing the refusal-greater-than-judge floor; prove 65,536 default and 98,304 Ergane declaration independently.
      decision: Operator-approved 225 hotfix supersedes the old parser floor.
    - path: tests/test_116_judge_sees_gates.py
      status: existing
      disposition: replace
      assertion: Replace gate-spends-by-abridging-diff expectations with full diff plus complete bounded gate evidence and explicit overflow.
      decision: Operator-approved 225 complete-review requirement.
    - path: tests/test_190_us3_governance.py
      status: existing
      disposition: replace
      assertion: Preserve prior governance assertions while pinning constitution 2.11.0 and the immutable D-060 amendment for independent preferred, hard and complete-evidence budgets.
      decision: Operator-approved 225 constitution amendment.
    preserved_behavior:
    - Canonical assembled measurement, scratch-index inclusion of untracked files, preservation of unchanged base-tracked paths, hygiene checks and bounded largest-file reporting remain authoritative.
    - Repositories without an override retain a 65,536-byte hard refusal default.
    - Existing gate commands, verdict truth table, judge parser, retry count, model alias, route and merge-queue process remain unchanged.
    - Historical verification rows and receipts remain readable through additive defaults.
    - No file type, generated path or evidence artifact receives an exemption.
    checks:
      development:
      - uv run pytest -q tests/test_225_independent_diff_and_judge_budgets.py tests/test_092_two_limits.py tests/test_092_manifest_threshold.py tests/test_116_judge_sees_gates.py tests/test_diff_size.py tests/test_worktree.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - During 0.8 execution, the sole Operator proves exact-head and native merge-group gates, exact landed content, a real current-model maximum-prompt canary, and a fresh empty-floor safe refresh before later dispatches.
    writes:
    - factory/verify/diffbounds.py
    - factory/verify/diffcheck.py
    - factory/verify/judge.py
    - factory/verify/factory_yaml.py
    - factory/verify/models.py
    - factory/activities/verify_activities.py
    - factory/workgraph/workflow.py
    - factory/workgraph/worktree.py
    - ergane.yaml
    - .specify/memory/constitution.md
    - docs/decisions.md
    - tests/test_190_us3_governance.py
    - tests/test_225_independent_diff_and_judge_budgets.py
    - tests/test_worktree.py
    - tests/test_092_two_limits.py
    - tests/test_092_manifest_threshold.py
    - tests/test_116_judge_sees_gates.py
    - specs/225-independent-diff-and-judge-budgets/artifacts/us1-evidence.md
    shared_writes: []
    open_questions: []
```
