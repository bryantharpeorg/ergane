# Plan: CI-A — Complete delivery and profiling evidence

## Source and architecture

Rechecked cited source and line anchors on accepted `ergane-buildout` at
`170642f0e6ff70753489605f41dcbabf788a4577`. The original refinement review used
`6f6ce13150e91f921eff953bc37226275b829e0e`; symbol names govern and line
numbers remain checked hints. Existing sources:

- `factory/spec/layers.py:121` — `_check_frontmatter`. Reuse only its inspected responsibility.
- `factory/roadmap/models.py:534` — `read_roadmap`. Reuse only its inspected responsibility.
- `factory/spec/composition.py:65` — `validate_spec`. Reuse only its inspected responsibility.

The current workflow is `.github/workflows/test.yml`; the manifest retains
`uv run pytest -q` and its 1800-second local boundary. New paths below are
planned outputs, not claimed existing APIs. Standard library and existing pytest/
PyYAML suffice; no new dependency is implicitly approved.

## US1: approach, ownership and checks

Use pytest hook reports and a standard-library subprocess wrapper. The wrapper owns the real process exit and final seal; the hook cannot certify its own process succeeded. Keep the default workflow and ergane.yaml byte-identical. Raw node ids and report phases are authoritative; durations are monotonic per process, UTC only for cross-system event boundaries. A missing setup/call because setup failed is failure, not a missing-test success. Preserve expected strict/non-strict xfail semantics and their markers in the inventory.

The interruption acceptance fixture must establish readiness from durable event
evidence, not from elapsed time since process launch: observe at least one passing
call-phase report, then trigger a real timeout or cancellation while later work is
incomplete. Any synchronization seam added solely for the fixture must be explicit
and inert in ordinary recorder use. Do not replace this boundary with a wider
startup sleep, weaken the required passing-call assertion, or change production
timeout/cancellation semantics.

**Writes**: `scripts/ci_evidence/pytest_record.py`, `scripts/ci_evidence/record_serial.py`, `tests/test_218_serial_evidence.py`, `specs/218-ci-evidence-measures-complete-delivery/artifacts/us1-evidence.md`.

**Excluded**: No workflow, gate, test policy, installed CLI or dependency changes.

**Sizing**: 20–40 KiB estimated code/tests plus up to 8 KiB compact evidence, below the 64 KiB total diff bound. Split before dispatch if the real patch will exceed it; never drop controls.

**Development checks**: `uv run pytest -q tests/test_218_serial_evidence.py`; then relevant preserved controls listed in the record. Full declared handoff gate and independent pipeline remain mandatory. Evidence records exact command, revision, output/exit and source-artifact hashes; full logs stay outside the judged diff.

## US2: approach, ownership and checks

Consume US1's landed execution-identity parser through the explicit merge edge. Accept explicit exported JSON files and a cohort manifest, never scrape mutable operator stores by default. Normalize GitHub job start/completion consumption (seconds / 60), including cancelled attempts. Keep wall consumption distinct from any billed rounding or runner multiplier. Capture actual runner labels/image and lock digest. Exact duplicate transport copies deduplicate by repository/run/attempt/job identity; conflicting copies refuse. PR source head, synthetic PR merge, native merge-group SHA and landed commit require separate fields and an explicit relationship; equality is never assumed. Retain the run list pagination/cutoff proof and pushed-commit association.

**Writes**: `scripts/ci_evidence/delivery.py`, `tests/test_218_delivery_accounting.py`, `specs/218-ci-evidence-measures-complete-delivery/artifacts/us2-evidence.md`.

**Excluded**: No live API mutation, token storage, fabricated timestamps or dependency on spec 217.

**Sizing**: 20–40 KiB estimated code/tests plus up to 8 KiB compact evidence, below the 64 KiB total diff bound. Split before dispatch if the real patch will exceed it; never drop controls.

**Development checks**: `uv run pytest -q tests/test_218_delivery_accounting.py`; then relevant preserved controls listed in the record. Full declared handoff gate and independent pipeline remain mandatory. Evidence records exact command, revision, output/exit and source-artifact hashes; full logs stay outside the judged diff.

## US3: approach, ownership and checks

Read real source at the pinned revision. Profile repeated _check_frontmatter/read_roadmap and existing in-process CLI/library corpus controls. Keep expected and actual calculations independent. Small fixture profiles test the harness; a full local profile needs an Operator-coordinated idle/capacity window, and hosted baseline exports are post-return Operator evidence. Do not run a full suite on the shared worker as part of refinement. US3 consumes US1 phase schema and US2 accounting. Capture at least five baseline observations for later matching; two historical implementation examples and a specs-only PR are leads, not the cohort.

**Writes**: `scripts/ci_evidence/profile_validator.py`, `docs/ci/measurement.md`, `tests/test_218_profile_validator.py`, `specs/218-ci-evidence-measures-complete-delivery/artifacts/us3-evidence.md`.

**Excluded**: No repair selected solely from a wall-clock gap, no CI activation, no heavy uncoordinated benchmark.

**Sizing**: 20–40 KiB estimated code/tests plus up to 8 KiB compact evidence, below the 64 KiB total diff bound. Split before dispatch if the real patch will exceed it; never drop controls.

**Development checks**: `uv run pytest -q tests/test_218_profile_validator.py`; then relevant preserved controls listed in the record. Full declared handoff gate and independent pipeline remain mandatory. Evidence records exact command, revision, output/exit and source-artifact hashes; full logs stay outside the judged diff.

## Named traps and independent review

- **Timeout masks failure** (memory 4c38d1c7-47ec-497b-9ca9-a1d9189154b0): retain earlier FAILED/ERROR evidence and require a complete terminal summary; timeout is never speed-only proof.
- **Process launch is not recorder readiness**: the first US1 candidate armed a 0.2-second interruption at process launch, so a hosted runner could stop during Python/pytest startup before the intentionally passing call emitted its report. Synchronize on the persisted passing phase event before interruption, and retain both the pass and the incomplete terminal proof.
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
reviewed_revision: f15cad77acfe091ab693ce2a5d18601b4b1d084e
stories:
  US1:
    tests:
    - path: tests/test_218_serial_evidence.py
      status: new
      disposition: add
      assertion: Run a tiny disposable pytest suite through the recorder with setup, call and teardown
        failures, skips, xfails, collection errors and process interruption; compare its exit status and
        ordered inventory with an uninstrumented control.
      decision: specs/218-ci-evidence-measures-complete-delivery/spec.md US1
    - path: tests/test_133_us4_corpus_parity.py
      status: existing
      disposition: preserve
      assertion: CLI/library parity compares every dynamically globbed corpus spec and all report channels;
        corrupted reports fail; the CLI runs in-process and a newly minted spec is included.
      decision: Existing landed contract; no behavior change authorized
    preserved_behavior:
    - Local serial test and its 1800-second declaration remain unchanged.
    - Required test context, native merge-group checks and pre-CI judge remain authoritative.
    - No accepted evidence, landed story identity, deferred activation or publication authority is altered.
    checks:
      development:
      - uv run pytest -q tests/test_218_serial_evidence.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - Sole Operator collects exact candidate, native merge-group and landed evidence under docs/ci-q07-refinement-2026-09-22/contracts.md.
    writes:
    - scripts/ci_evidence/pytest_record.py
    - scripts/ci_evidence/record_serial.py
    - tests/test_218_serial_evidence.py
    - specs/218-ci-evidence-measures-complete-delivery/artifacts/us1-evidence.md
    shared_writes: []
    open_questions: []
  US2:
    tests:
    - path: tests/test_218_delivery_accounting.py
      status: new
      disposition: add
      assertion: Feed exported GitHub runs/jobs/attempts, PR/queue events and bounded local verification
        records with known timelines into a read-only importer; assert interval and cost arithmetic independently.
      decision: specs/218-ci-evidence-measures-complete-delivery/spec.md US2
    - path: tests/test_133_us4_corpus_parity.py
      status: existing
      disposition: preserve
      assertion: CLI/library parity compares every dynamically globbed corpus spec and all report channels;
        corrupted reports fail; the CLI runs in-process and a newly minted spec is included.
      decision: Existing landed contract; no behavior change authorized
    preserved_behavior:
    - Local serial test and its 1800-second declaration remain unchanged.
    - Required test context, native merge-group checks and pre-CI judge remain authoritative.
    - No accepted evidence, landed story identity, deferred activation or publication authority is altered.
    checks:
      development:
      - uv run pytest -q tests/test_218_delivery_accounting.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - Sole Operator collects exact candidate, native merge-group and landed evidence under docs/ci-q07-refinement-2026-09-22/contracts.md.
    writes:
    - scripts/ci_evidence/delivery.py
    - tests/test_218_delivery_accounting.py
    - specs/218-ci-evidence-measures-complete-delivery/artifacts/us2-evidence.md
    shared_writes: []
    open_questions: []
  US3:
    tests:
    - path: tests/test_218_profile_validator.py
      status: new
      disposition: add
      assertion: Profile the real validator over an enumerated corpus with cProfile and counted reads;
        repeat on a disposable growing corpus and test reproducible report commands against frozen exported
        run evidence.
      decision: specs/218-ci-evidence-measures-complete-delivery/spec.md US3
    - path: tests/test_133_us4_corpus_parity.py
      status: existing
      disposition: preserve
      assertion: CLI/library parity compares every dynamically globbed corpus spec and all report channels;
        corrupted reports fail; the CLI runs in-process and a newly minted spec is included.
      decision: Existing landed contract; no behavior change authorized
    preserved_behavior:
    - Local serial test and its 1800-second declaration remain unchanged.
    - Required test context, native merge-group checks and pre-CI judge remain authoritative.
    - No accepted evidence, landed story identity, deferred activation or publication authority is altered.
    checks:
      development:
      - uv run pytest -q tests/test_218_profile_validator.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - Sole Operator collects exact candidate, native merge-group and landed evidence under docs/ci-q07-refinement-2026-09-22/contracts.md.
    writes:
    - scripts/ci_evidence/profile_validator.py
    - docs/ci/measurement.md
    - tests/test_218_profile_validator.py
    - specs/218-ci-evidence-measures-complete-delivery/artifacts/us3-evidence.md
    shared_writes: []
    open_questions: []
```
