# Plan: CI-C — Hosted correctness qualification

## Source and architecture

Rechecked cited source and line anchors on accepted `ergane-buildout` at
`283464e0c2154205146857f261a7cbe452ee312d`. The original refinement review used `6f6ce13150e91f921eff953bc37226275b829e0e`;
symbol names govern and line numbers remain checked hints. Existing sources:

- `tests/test_185_required_ci_headroom.py:54` — `_protected_workflow_surface`. Reuse only its inspected responsibility.

The current workflow is `.github/workflows/test.yml`; the manifest retains
`uv run pytest -q` and its 1800-second local boundary. New paths below are
planned outputs, not claimed existing APIs. Standard library and existing pytest/
PyYAML suffice; no new dependency is implicitly approved.

## US1: approach, ownership and checks

Use deterministic longest-measured-group-first balancing with stable lexical tie breaks; preserve collected order within each worker. Default grouping is a whole test module. Explicitly group modules that share session/process/order state after inspecting conftest and fixtures; if coupling cannot be bounded, retain the coupled suite in one group. Collection must occur in the same locked environment as execution and include deselection/marker policy. Reject duplicate node ids instead of set-deduplicating them. A collection-only success is not test success.

**Writes**: `scripts/ci_evidence/partition.py`, `scripts/ci_evidence/groups.json`, `tests/test_220_partition_inventory.py`, `specs/220-hosted-partitions-prove-complete-execution/artifacts/us1-evidence.md`.

**Excluded**: No xdist/new package, no splitting a coupled group to reach an advertised time.

**Sizing**: 30–48 KiB estimated code/tests plus up to 8 KiB compact evidence, below the 64 KiB total diff bound. Split before dispatch if the real patch will exceed it; never drop controls.

**Development checks**: `uv run pytest -q tests/test_220_partition_inventory.py`; then relevant preserved controls listed in the record. Full declared handoff gate and independent pipeline remain mandatory. Evidence records exact command, revision, output/exit and source-artifact hashes; full logs stay outside the judged diff.

## US2: approach, ownership and checks

Build on 218 record_serial/pytest_record without rewriting their schemas. Invoke the selected node ids in the assigned collection order and prove the resulting collection equals assignment. Session duplication is an explicit qualification risk; compare with the full serial control. Make upload transport unable to synthesize a completion seal. Use the parent subprocess status as evidence independent of the pytest plugin. Keep per-partition results distinct from the GitHub job conclusion.

**Writes**: `scripts/ci_evidence/run_partition.py`, `tests/test_220_partition_execution.py`, `specs/220-hosted-partitions-prove-complete-execution/artifacts/us2-evidence.md`.

**Excluded**: No retry loop, no continue-on-error success conversion, no changed local gate.

**Sizing**: 30–48 KiB estimated code/tests plus up to 8 KiB compact evidence, below the 64 KiB total diff bound. Split before dispatch if the real patch will exceed it; never drop controls.

**Development checks**: `uv run pytest -q tests/test_220_partition_execution.py`; then relevant preserved controls listed in the record. Full declared handoff gate and independent pipeline remain mandatory. Evidence records exact command, revision, output/exit and source-artifact hashes; full logs stay outside the judged diff.

## US3: approach, ownership and checks

Expected identity is derived from the trusted current event and collection job, not from worker payloads. Validate exact schema before joining. GitHub job conclusions/needs results and process exit are independent requirements. The collector starts after ALL partition jobs are terminal; use always() with explicit failure checking so a dependency failure produces a failed aggregate. A collector that never starts has no successful required check. Empty inventories refuse. Do not retrieve artifacts by name from another run or accept prior-attempt artifacts on a rerun.

**Writes**: `scripts/ci_evidence/aggregate.py`, `tests/test_220_aggregate_evidence.py`, `specs/220-hosted-partitions-prove-complete-execution/artifacts/us3-evidence.md`.

**Excluded**: No success on empty results, partial output or skipped required work.

**Sizing**: 30–48 KiB estimated code/tests plus up to 8 KiB compact evidence, below the 64 KiB total diff bound. Split before dispatch if the real patch will exceed it; never drop controls.

**Development checks**: `uv run pytest -q tests/test_220_aggregate_evidence.py`; then relevant preserved controls listed in the record. Full declared handoff gate and independent pipeline remain mandatory. Evidence records exact command, revision, output/exit and source-artifact hashes; full logs stay outside the judged diff.

## US4: approach, ownership and checks

US4 is the only CI-C workflow and immutable-log integration writer. Shadow phases require `vars.CI_SHADOW_QUALIFICATION == 'enabled'` on every shadow job, including its always-run collector; absence defaults disabled; enabling a correctness window is a separate Operator action after this story returns. Keep job test unchanged and add explicit test -> instrumented serial-control -> collect -> matrix(max-parallel: 4, fail-fast: false) -> shadow-result edges. With the shadow disabled there is no collection/matrix work. Keep contents:read and only the minimal artifact read/write channel; no secrets or privileged workflow_run/pull_request_target execution. Use run/attempt-specific artifact names, seven-day retention and event-bound checkout identity. Existing checkout and setup action versions remain. Use actions/upload-artifact@v4 and actions/download-artifact@v4 under the user approval recorded on 2026-09-22 in decision-proposals.md; pin reviewed full commit SHAs at implementation. No other dependency is approved. Inspect the duplicate _protected_workflow_surface definitions in the existing test; update the effective policy coherently, preserving both 30-minute and omitted-timeout refusal controls. Append proposed CI-C decision from this refinement package with the next free D-number at implementation time; never edit spec 185.

**Writes**: `.github/workflows/test.yml`, `tests/test_185_required_ci_headroom.py`, `docs/decisions.md`, `docs/ci/hosted-qualification.md`, `tests/test_220_shadow_workflow.py`, `specs/220-hosted-partitions-prove-complete-execution/artifacts/us4-evidence.md`.

**Excluded**: No required-context/ruleset change, no active aggregate gate, no public latency claim.

**Sizing**: 30–48 KiB estimated code/tests plus up to 8 KiB compact evidence, below the 64 KiB total diff bound. Split before dispatch if the real patch will exceed it; never drop controls.

**Development checks**: `uv run pytest -q tests/test_220_shadow_workflow.py`; then relevant preserved controls listed in the record. Full declared handoff gate and independent pipeline remain mandatory. Evidence records exact command, revision, output/exit and source-artifact hashes; full logs stay outside the judged diff.

## Named traps and independent review

- **Timeout masks failure** (memory 4c38d1c7-47ec-497b-9ca9-a1d9189154b0): retain earlier FAILED/ERROR evidence and require a complete terminal summary; timeout is never speed-only proof.
- **Shared-host residue** (memory 3157c0b3-9356-4999-ae27-ff968c118f87): isolate temporary stores and compare before/after path identities; never clean unrelated operator data to make a test pass.
- **Candidate is not landing** (memory c42042d6-409a-4d08-b244-de4b52a6ee80): a green shipped suite has missed reserved controls; require independently failing counterexamples and requalification of the exact final tree.
- **Speculative merge is its own revision**: PR source head, synthetic PR checkout, merge-group SHA and landed SHA differ. Each phase checks actual checkout and event identity; no artifact reuse across revisions/attempts.
- **Same computation is not independent evidence**: compare independent frozen inputs and intentionally corrupted results, not two readers of one cached verdict.
- **Local and hosted deadlines are different**: preserve the 1800-second local pin, 60-minute hosted job policy and separately evaluate the queue's end-to-end 60-minute response allowance.
- **Planning readiness is not admission**: branch-local ready frontmatter does not authorize the shared roadmap, pilot, worker refresh or release action.
- **Future observations cannot be pre-PR criteria**: commit bounded local tests/evidence now; the Operator collects genuine hosted/landing proof after return.
- **Four workers can accidentally become five**: the user clarified four per workflow run; collection, serial control and aggregate phases must not overlap the four-worker phase. Multiple runs are not a repository-wide quota claim.

## Verification and checkpoints

Test first at the owning boundary; keep useful incremental checkpoints before risky
or long work. A focused development check is not the full handoff gate. Rerun relevant
checks after changes/failures, then complete the declared gate and independent pipeline.
Retain selected exact output in story artifacts, full raw evidence outside the diff.
The validator checks record structure, not semantics; this refinement's adversarial
review and post-return Operator checks remain distinct. No model/provider or shared
service is required for deterministic fixtures. Rollback preserves evidence and uses
normal protected changes; a failed gate never authorizes bypass.

## Refinement Record

```yaml
version: 1
reviewed_revision: 283464e0c2154205146857f261a7cbe452ee312d
stories:
  US1:
    tests:
    - path: tests/test_220_partition_inventory.py
      status: new
      disposition: add
      assertion: Collect a fixture suite and the real repository inventory using existing pytest; partition
        with timing and semantic-group fixtures and mutate inventory/membership.
      decision: specs/220-hosted-partitions-prove-complete-execution/spec.md US1
    - path: tests/test_184_declared_release_headroom.py
      status: existing
      disposition: preserve
      assertion: The real manifest keeps uv run pytest -q, the 1800-second dispatch pin and 1860-second
        workflow heartbeat grace; an existing 900-second input remains immutable after the manifest changes.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_185_required_ci_headroom.py
      status: existing
      disposition: preserve
      assertion: The effective current CI policy retains required test identity, locked setup, PR/native
        merge-group/buildout-main push coverage, 60-minute deadline and 30-minute/missing-deadline negative
        controls; stage-specific approved structural replacements remain explicit.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_gates.py
      status: existing
      disposition: preserve
      assertion: Declared command/order/worktree remain exact; nonzero exits, hangs and termination failures
        preserve gate statuses and bounded output, and one failed gate does not hide later gates.
      decision: Existing gate contract; no weakening authorized.
    preserved_behavior:
    - Local serial test and its 1800-second declaration remain unchanged.
    - Required test context, native merge-group checks and pre-CI judge remain authoritative.
    - No accepted evidence, landed story identity, deferred activation or publication authority is altered.
    checks:
      development:
      - uv run pytest -q tests/test_220_partition_inventory.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - Sole Operator collects exact candidate, native merge-group and landed evidence under docs/ci-q07-refinement-2026-09-22/contracts.md.
    writes:
    - scripts/ci_evidence/partition.py
    - scripts/ci_evidence/groups.json
    - tests/test_220_partition_inventory.py
    - specs/220-hosted-partitions-prove-complete-execution/artifacts/us1-evidence.md
    shared_writes: []
    open_questions: []
  US2:
    tests:
    - path: tests/test_220_partition_execution.py
      status: new
      disposition: add
      assertion: Execute partition fixtures with the 218 recorder under process kill, setup/teardown errors
        and changed collection; compare serial and partition outcome signatures.
      decision: specs/220-hosted-partitions-prove-complete-execution/spec.md US2
    - path: tests/test_184_declared_release_headroom.py
      status: existing
      disposition: preserve
      assertion: The real manifest keeps uv run pytest -q, the 1800-second dispatch pin and 1860-second
        workflow heartbeat grace; an existing 900-second input remains immutable after the manifest changes.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_185_required_ci_headroom.py
      status: existing
      disposition: preserve
      assertion: The effective current CI policy retains required test identity, locked setup, PR/native
        merge-group/buildout-main push coverage, 60-minute deadline and 30-minute/missing-deadline negative
        controls; stage-specific approved structural replacements remain explicit.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_gates.py
      status: existing
      disposition: preserve
      assertion: Declared command/order/worktree remain exact; nonzero exits, hangs and termination failures
        preserve gate statuses and bounded output, and one failed gate does not hide later gates.
      decision: Existing gate contract; no weakening authorized.
    preserved_behavior:
    - Local serial test and its 1800-second declaration remain unchanged.
    - Required test context, native merge-group checks and pre-CI judge remain authoritative.
    - No accepted evidence, landed story identity, deferred activation or publication authority is altered.
    checks:
      development:
      - uv run pytest -q tests/test_220_partition_execution.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - Sole Operator collects exact candidate, native merge-group and landed evidence under docs/ci-q07-refinement-2026-09-22/contracts.md.
    writes:
    - scripts/ci_evidence/run_partition.py
    - tests/test_220_partition_execution.py
    - specs/220-hosted-partitions-prove-complete-execution/artifacts/us2-evidence.md
    shared_writes: []
    open_questions: []
  US3:
    tests:
    - path: tests/test_220_aggregate_evidence.py
      status: new
      disposition: add
      assertion: Drive the aggregator with exhaustive malformed/missing/stale/duplicate phase and identity
        fixtures plus independently supplied job conclusions.
      decision: specs/220-hosted-partitions-prove-complete-execution/spec.md US3
    - path: tests/test_184_declared_release_headroom.py
      status: existing
      disposition: preserve
      assertion: The real manifest keeps uv run pytest -q, the 1800-second dispatch pin and 1860-second
        workflow heartbeat grace; an existing 900-second input remains immutable after the manifest changes.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_185_required_ci_headroom.py
      status: existing
      disposition: preserve
      assertion: The effective current CI policy retains required test identity, locked setup, PR/native
        merge-group/buildout-main push coverage, 60-minute deadline and 30-minute/missing-deadline negative
        controls; stage-specific approved structural replacements remain explicit.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_gates.py
      status: existing
      disposition: preserve
      assertion: Declared command/order/worktree remain exact; nonzero exits, hangs and termination failures
        preserve gate statuses and bounded output, and one failed gate does not hide later gates.
      decision: Existing gate contract; no weakening authorized.
    preserved_behavior:
    - Local serial test and its 1800-second declaration remain unchanged.
    - Required test context, native merge-group checks and pre-CI judge remain authoritative.
    - No accepted evidence, landed story identity, deferred activation or publication authority is altered.
    checks:
      development:
      - uv run pytest -q tests/test_220_aggregate_evidence.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - Sole Operator collects exact candidate, native merge-group and landed evidence under docs/ci-q07-refinement-2026-09-22/contracts.md.
    writes:
    - scripts/ci_evidence/aggregate.py
    - tests/test_220_aggregate_evidence.py
    - specs/220-hosted-partitions-prove-complete-execution/artifacts/us3-evidence.md
    shared_writes: []
    open_questions: []
  US4:
    tests:
    - path: tests/test_220_shadow_workflow.py
      status: new
      disposition: add
      assertion: Parse the real workflow and exercise controlled copies plus offline job-DAG/evidence
        fixtures; preserve serial policy negative controls and prepare post-return hosted checks.
      decision: specs/220-hosted-partitions-prove-complete-execution/spec.md US4
    - path: tests/test_184_declared_release_headroom.py
      status: existing
      disposition: preserve
      assertion: The real manifest keeps uv run pytest -q, the 1800-second dispatch pin and 1860-second
        workflow heartbeat grace; an existing 900-second input remains immutable after the manifest changes.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_185_required_ci_headroom.py
      status: existing
      disposition: replace
      assertion: Permit declared shadow jobs while keeping serial test, locked setup, triggers, 60-minute
        deadline and both negative deadline controls.
      decision: docs/ci-q07-refinement-2026-09-22/decision-proposals.md CI-C; append accepted successor
        during implementation
    - path: tests/test_gates.py
      status: existing
      disposition: preserve
      assertion: Declared command/order/worktree remain exact; nonzero exits, hangs and termination failures
        preserve gate statuses and bounded output, and one failed gate does not hide later gates.
      decision: Existing gate contract; no weakening authorized.
    preserved_behavior:
    - Local serial test and its 1800-second declaration remain unchanged.
    - Required test context, native merge-group checks and pre-CI judge remain authoritative.
    - No accepted evidence, landed story identity, deferred activation or publication authority is altered.
    checks:
      development:
      - uv run pytest -q tests/test_220_shadow_workflow.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - Sole Operator collects exact candidate, native merge-group and landed evidence under docs/ci-q07-refinement-2026-09-22/contracts.md.
    writes:
    - .github/workflows/test.yml
    - tests/test_185_required_ci_headroom.py
    - docs/decisions.md
    - docs/ci/hosted-qualification.md
    - tests/test_220_shadow_workflow.py
    - specs/220-hosted-partitions-prove-complete-execution/artifacts/us4-evidence.md
    shared_writes: []
    open_questions: []
```
