# Plan: CI-C — Hosted correctness qualification

## Source and architecture

Rechecked cited source and line anchors on accepted `ergane-buildout` at
`948542ec1f6b9385faac341388fe60cc23629f36`. The original refinement review used `6f6ce13150e91f921eff953bc37226275b829e0e`;
symbol names govern and line numbers remain checked hints. Existing sources:

- `tests/test_185_required_ci_headroom.py:49` — `_protected_workflow_surface`. Reuse only its inspected responsibility.
- `scripts/ci_evidence/record_serial.py:109` — `_parse_args` is the landed recorder CLI; `_declared_identity` at line 162 constructs its existing identity schema.
- `scripts/ci_evidence/record_serial.py:501` — `_finalize` seals a summary and binds the raw event artifact; its per-node phase map overwrites repeated phases.
- `scripts/ci_evidence/pytest_record.py:88` — `pytest_collection` records collected node IDs and duration, not a complete marker/deselection policy inventory.

The current workflow is `.github/workflows/test.yml`; the manifest retains
`uv run pytest -q` and its 1800-second local boundary. New paths below are
planned outputs, not claimed existing APIs. Standard library and existing pytest/
PyYAML suffice; no new dependency is implicitly approved.

## Dependency and performance refinement

Build against accepted 218 independently of 219 qualification. No task imports or
writes the 219 driver/tests. US1 identifies any newly collected member cases through
pytest inventory and a declared grouping rule; a missing rule leaves the module whole.
Post-return correctness uses the actual candidate including the final 219 corpus
layout. 221 consumes all accepted inputs before activation. Two active epics and two
stories per epic remain the factory limit; this refinement changes no live dispatch.

Report per-group weights, planned worker sums, observed startup/collection/execution/
aggregation time and the longest indivisible group. A four-runner label alone is not
benefit evidence. Keep local handoff serial and restrict each hosted worker's parity
subprocess fanout to one; the four workers are the single parallelism owner. Pin the
partition grouping policy in artifacts and test changed/unsafe grouping as a refusal.

## US1: approach, ownership and checks

Use deterministic longest-measured-group-first balancing with stable lexical tie breaks; preserve collected order within each worker. Default grouping is a whole test module. An explicit reviewed group rule may split dynamically parametrized corpus-member cases only after proving separate temporary roots, stores and mutable state; keep the completeness and coupled controls intact. Explicitly group modules that share session/process/order state after inspecting conftest and fixtures; if coupling cannot be bounded, retain the coupled suite in one group. Collection must occur in the same locked environment as execution and include deselection/marker policy. Reject duplicate node ids instead of set-deduplicating them. A collection-only success is not test success.

Own the fresh collection-policy inventory in this story's declared paths. The
218 recorder's collection event contains node IDs and duration; it cannot prove
markers or deselections that it did not record. Exercise the real collector
with changed marker/selection policy and bind those facts to the manifest.

**Writes**: `scripts/ci_evidence/partition.py`, `scripts/ci_evidence/groups.json`, `tests/test_220_partition_inventory.py`, `specs/220-hosted-partitions-prove-complete-execution/artifacts/us1-evidence.md`.

**Excluded**: No xdist/new package, no splitting a coupled group to reach an advertised time.

**Sizing**: 30–48 KiB estimated code/tests plus up to 8 KiB compact evidence, below the 64 KiB total diff bound. Split before dispatch if the real patch will exceed it; never drop controls.

**Development checks**: `uv run pytest -q tests/test_220_partition_inventory.py`; then relevant preserved controls listed in the record. Full declared handoff gate and independent pipeline remain mandatory. Evidence records exact command, revision, output/exit and source-artifact hashes; full logs stay outside the judged diff.

## US2: approach, ownership and checks

Build on 218 record_serial/pytest_record without rewriting their schemas. Invoke the selected node ids in the assigned collection order and prove the resulting collection equals assignment. Session duplication is an explicit qualification risk; compare with the full serial control. Make upload transport unable to synthesize a completion seal. Use the parent subprocess status as evidence independent of the pytest plugin. Keep per-partition results distinct from the GitHub job conclusion.

Adapt the worker's declared inputs to the landed recorder, not the shared
planning table's proposed `--identity/--output` sketch. Its actual CLI requires
`--record-dir`, `--repo`, `--checkout-sha`, `--source-head`, `--event-sha`,
`--workflow`, `--run-id`, `--attempt`, `--job-id`, `--runner` and
`--dependency-lock`; arguments after `--` are pytest arguments. It prints the
packet path and returns process status. Reuse its identity/schema construction
and binding; there is no existing `scripts/ci_evidence/schema.py`. Keep the new
worker's documented interface while testing the real recorder subprocess,
actual collection, phase artifacts and exit status. Independently verify the
actual checkout and declared policy before accepting the recorder's identity.

Validate the hash-bound raw phase stream before claiming unique execution.
For one assigned node, the existing finalizer maps both three phase rows
(setup/call/teardown once) and six rows (the same phases twice) into one sealed
summarized pass. Commit that negative control with strictly increasing event
timestamps and otherwise valid identity, collection, process and job inputs;
refuse the duplicate execution for that cause rather than relying on a second
accidental mismatch. Preserve the single-execution positive control. Do not
alter the predecessor recorder to make these new consumer checks pass.

**Writes**: `scripts/ci_evidence/run_partition.py`, `tests/test_220_partition_execution.py`, `specs/220-hosted-partitions-prove-complete-execution/artifacts/us2-evidence.md`.

**Excluded**: No retry loop, no continue-on-error success conversion, no changed local gate.

**Sizing**: 30–48 KiB estimated code/tests plus up to 8 KiB compact evidence, with 64 KiB as the preferred total diff size and 96 KiB (98,304 bytes) as the hard ceiling for the complete assembled diff and judge input, including code, tests and evidence. Exceeding 64 KiB alone does not require an exception. Split before dispatch if the complete patch cannot fit within 96 KiB; never truncate evidence or drop controls. All acceptance criteria and verification gates remain required.

**Development checks**: `uv run pytest -q tests/test_220_partition_execution.py`; then relevant preserved controls listed in the record. Full declared handoff gate and independent pipeline remain mandatory. Evidence records exact command, revision, output/exit and source-artifact hashes; full logs stay outside the judged diff.

## US3: approach, ownership and checks

Expected identity is derived from the trusted current event and collection job, not from worker payloads. Validate exact schema before joining. GitHub job conclusions/needs results and process exit are independent requirements. The collector starts after ALL partition jobs are terminal; use always() with explicit failure checking so a dependency failure produces a failed aggregate. A collector that never starts has no successful required check. Empty inventories refuse. Do not retrieve artifacts by name from another run or accept prior-attempt artifacts on a rerun.

Independently check the raw events and their hashes as well as the summarized
packet. Repeat the duplicate-phase control above through aggregation: a valid
summary, seal and successful job cannot hide a repeated execution. Malformed
or truncated event rows remain refusals under the existing bounded-input
contract; ignoring a row cannot yield complete evidence. Reuse the worker's
validated representations after US2 lands, without assuming its prior PASS
protects the aggregate from a substituted input artifact.

**Writes**: `scripts/ci_evidence/aggregate.py`, `tests/test_220_aggregate_evidence.py`, `specs/220-hosted-partitions-prove-complete-execution/artifacts/us3-evidence.md`.

**Excluded**: No success on empty results, partial output or skipped required work.

**Sizing**: 30–48 KiB estimated code/tests plus up to 8 KiB compact evidence, with 64 KiB as the preferred total diff size and 96 KiB (98,304 bytes) as the hard ceiling for the complete assembled diff and judge input, including code, tests and evidence. Exceeding 64 KiB alone does not require an exception. Split before dispatch if the complete patch cannot fit within 96 KiB; never truncate evidence or drop controls. All acceptance criteria and verification gates remain required.

**Development checks**: `uv run pytest -q tests/test_220_aggregate_evidence.py`; then relevant preserved controls listed in the record. Full declared handoff gate and independent pipeline remain mandatory. Evidence records exact command, revision, output/exit and source-artifact hashes; full logs stay outside the judged diff.

## US4: approach, ownership and checks

US4 is the only CI-C workflow and immutable-log integration writer. Shadow phases require `vars.CI_SHADOW_QUALIFICATION == 'enabled'` on every shadow job, including its always-run collector; absence defaults disabled; enabling a correctness window is a separate Operator action after this story returns. Keep job test unchanged and add explicit test -> instrumented serial-control -> collect -> matrix(max-parallel: 4, fail-fast: false) -> shadow-result edges. With the shadow disabled there is no collection/matrix work. Keep contents:read and only the minimal artifact read/write channel; no secrets or privileged workflow_run/pull_request_target execution. Use run/attempt-specific artifact names, seven-day retention and event-bound checkout identity. Existing checkout and setup action versions remain. Use actions/upload-artifact@v4 and actions/download-artifact@v4 under the user approval recorded on 2026-09-22 in decision-proposals.md; pin reviewed full commit SHAs at implementation. No other dependency is approved. Inspect the duplicate _protected_workflow_surface definitions in the existing test; update the effective policy coherently, preserving both 30-minute and omitted-timeout refusal controls. Append proposed CI-C decision from this refinement package with the next free D-number at implementation time; never edit spec 185.

**Writes**: `.github/workflows/test.yml`, `tests/test_185_required_ci_headroom.py`, `docs/decisions.md`, `docs/ci/hosted-qualification.md`, `tests/test_220_shadow_workflow.py`, `specs/220-hosted-partitions-prove-complete-execution/artifacts/us4-evidence.md`.

**Excluded**: No required-context/ruleset change, no active aggregate gate, no public latency claim.

**Sizing**: 30–48 KiB estimated code/tests plus up to 8 KiB compact evidence, with 64 KiB as the preferred total diff size and 96 KiB (98,304 bytes) as the hard ceiling for the complete assembled diff and judge input, including code, tests and evidence. Exceeding 64 KiB alone does not require an exception. Split before dispatch if the complete patch cannot fit within 96 KiB; never truncate evidence or drop controls. All acceptance criteria and verification gates remain required.

**Development checks**: `uv run pytest -q tests/test_220_shadow_workflow.py`; then relevant preserved controls listed in the record. Full declared handoff gate and independent pipeline remain mandatory. Evidence records exact command, revision, output/exit and source-artifact hashes; full logs stay outside the judged diff.

## Named traps and independent review

- **A generated pytest ID can exceed a planning guess**: actual collection found a
  70,098-byte ID in the accepted spec-198 bounds test. The Operator approved
  128 KiB UTF-8 per ID on 2026-09-27. Preserve exact complete real inventory,
  test the UTF-8 byte boundary and an oversized real collector refusal, and
  retain all other shared input bounds. Never rename or drop a predecessor test.
- **Capacity is not usable concurrency** (memory 259eac7c-fe6f-4298-9494-106013ae3c0d): independent nodes need disjoint writes and explicit content edges; keep the shared workflow/log with US4 and preserve cross-spec ordering to 222.
- **A giant group fixes the runtime floor**: report the longest indivisible group and only split corpus-member cases whose isolation is proved; a successful plan is not proof that the pilot speed target can pass.
- **Nested parallelism oversubscribes the host**: four hosted partitions each use one internal parity worker; test the effective command/configuration, not only max-parallel in YAML.

- **Timeout masks failure** (memory 4c38d1c7-47ec-497b-9ca9-a1d9189154b0): retain earlier FAILED/ERROR evidence and require a complete terminal summary; timeout is never speed-only proof.
- **Shared-host residue** (memory 3157c0b3-9356-4999-ae27-ff968c118f87): isolate temporary stores and compare before/after path identities; never clean unrelated operator data to make a test pass.
- **Candidate is not landing** (memory c42042d6-409a-4d08-b244-de4b52a6ee80): a green shipped suite has missed reserved controls; require independently failing counterexamples and requalification of the exact final tree.
- **Speculative merge is its own revision**: PR source head, synthetic PR checkout, merge-group SHA and landed SHA differ. Each phase checks actual checkout and event identity; no artifact reuse across revisions/attempts.
- **Same computation is not independent evidence**: compare independent frozen inputs and intentionally corrupted results, not two readers of one cached verdict.
- **A planning sketch is not a landed interface**: exercise the actual recorder arguments, schema and subprocess result before building a consumer; do not invent a predecessor module or replace its contract.
- **A summary loses repeated phases**: a sealed one-pass summary can represent duplicate raw execution; validate the bounded hash-bound event stream at both worker and aggregate boundaries.
- **Node IDs do not prove selection policy**: collect marker/deselection facts independently and bind them to the manifest rather than attributing unrecorded facts to the recorder.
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
reviewed_revision: 948542ec1f6b9385faac341388fe60cc23629f36
stories:
  US1:
    tests:
    - path: tests/test_220_partition_inventory.py
      status: new
      disposition: add
      assertion: Collect a fixture suite and the real repository inventory using existing pytest; bind
        fresh marker/deselection policy, partition with timing and semantic-group fixtures and mutate
        inventory/membership. Prove isolated parametrized-member grouping, keep coupled cases together
        and report longest-group/worker imbalance. Preserve the existing 70,098-byte real ID,
        enforce 128 KiB UTF-8 per ID with an oversized collector refusal and keep other bounds unchanged.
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
      assertion: Execute partition fixtures through the real landed 218 recorder subprocess under process
        kill, setup/teardown errors and changed collection; compare serial/partition signatures and reject
        duplicate raw execution even when the summary and seal look complete.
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
      assertion: Drive the aggregator with exhaustive malformed/missing/stale/duplicate raw phase and
        identity fixtures plus independent job conclusions; a valid one-pass summary and seal cannot hide
        repeated execution.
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
        fixtures; preserve serial policy negative controls and prepare post-return hosted checks. Refuse
        nested parity fanout beyond the single four-worker envelope.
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
