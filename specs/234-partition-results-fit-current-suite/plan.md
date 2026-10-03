# Plan: complete bounded partition-result publication

## US1 approach and ownership

The accepted worker in `scripts/ci_evidence/run_partition.py` declares
`MAX_RESULT_BYTES` at line 68 and enforces it in `_publish` at line 803.
`_build_result` at line 731 retains repeated identity and per-phase facts.
`scripts/ci_evidence/aggregate.py` reads through `_decode_result` at line 103
and validates the closed result in `_validate_result` at line 219. Its
input reader in `scripts/ci_evidence/partition.py` has a 64 MiB per-input
bound and 256 MiB cumulative bound. Recheck these symbols at refinement.

Change only the worker publication ceiling from 1 MiB to an explicit 8 MiB.
Eight MiB is about 3.56 times the largest observed 2,354,293-byte report and
remains below the existing individual consumer bound. Preserve the current
serialization, schema, all fields, raw artifacts and consumer checks. Larger
future workloads still fail closed; this is a bounded current-scale repair.
The proposed scope does not compact, externalize or redesign the evidence
format, which would introduce a separate compatibility change.

Add one compact executable regression module. Reuse the disposable recording
and planning patterns from `tests/test_220_partition_execution.py` and the
consumer controls from `tests/test_220_aggregate_evidence.py`; do not alter
either module's original assertions. Generate enough cheap test identities
to produce a genuine result larger than the largest observed report. The
generated suite is data built inside the test's own temporary repository,
not thousands of checked-in tests or padded fabricated proof. Record a real
full serial reference and actual partition process. Compare emitted bytes
and independently derived facts, then exercise the real result consumer.

Reuse the same real recording within a test session when its inputs remain
identical. Real failure and cancellation controls execute a bounded child;
they cannot be constructed by relabelling a passing packet. Use retained
raw events for mutations of independent identity and missing-test controls.
The 8 MiB boundary check can exercise the publisher directly; do not label
that byte-level check as a passing test-evidence document. No production
provider calls, installed-agent dependence, Docker daemon or network is
required by the new fixture. Keep integration execution cheap enough for
the unchanged local gate.

**Writes**:
- `scripts/ci_evidence/run_partition.py`
- `tests/test_234_partition_result_capacity.py`
- `specs/234-partition-results-fit-current-suite/artifacts/us1-evidence.md`

One story, six scenarios, eight tasks. Estimated complete judged output is
8–24 KiB; the existing 98,304-byte refusal stays fixed. Commit concise actual
commands, byte counts, hashes, process exits and negative-control outcomes
in the evidence artifact. Keep large JSON and raw events outside the patch.
Run the exact declared output-size and hygiene check before the full gate
and before return. If the repair needs other production paths, a new wire
format or broader behavior, stop for refinement.

**Development**: `uv run pytest -q tests/test_234_partition_result_capacity.py tests/test_220_partition_execution.py tests/test_220_aggregate_evidence.py`.
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`.

## Named traps

- **Different byte budgets**: the 1 MiB worker-result cap and 96 KiB judged-story cap govern different artifacts. Raising the former does not change the latter.
- **A passing worker can still lose its report**: execute the real publication and consumer path; an in-memory result builder alone does not prove delivery.
- **An oversized failure is still a failure**: preserve failed and incomplete status even when the document now fits.
- **Timeout can conceal an assertion**: inspect the raw phases and actual process exit, as recalled in operator memory `4c38d1c7-47ec-497b-9ca9-a1d9189154b0`; do not classify every timeout as performance-only.
- **No cross-target proof**: wrong source, tested checkout, worker identity and foreign assignment remain refusals; recalled target-isolation lessons are carried into executable negative controls.
- **Shared-host fixtures own their residue**: use the fixture's own temporary paths and before/after ownership evidence; do not inspect or delete unrelated host state.
- **Focused replay does not erase a full-run failure**: Stage A's SIGTERM assertion failed once and passed five focused replays. It remains an independent qualification hold and is outside these Writes.
- **Publication alone is not a pilot**: cold/warm complete and selected comparisons, source/active/restored correctness and actual landing measurements remain independent Operator work.

## Approved planning admission

Stage B approval on 2026-10-03 admits this new immutable story through
normal protected planning, with its release/DAG prerequisite before live
activation. Delivery order is 234, then the separately approved 233 correction. Preserve earlier criteria and all standing grants. Adjust
only the existing corpus-count snapshot to the independently counted corpus
after admitted new trios; never rewrite landed story numbers. Reconcile
the exact accepted base, paused empty producing floor and supported worker
before dispatch. Use the current Full/Sol/Kimi routes and a distinct finite
story-specific Sol allowance through the existing procedure.

## Refinement Record

```yaml
version: 1
reviewed_revision: 48d181824d97ce8e77a4bf41014f3645adea79cf
stories:
  US1:
    tests:
    - path: tests/test_234_partition_result_capacity.py
      status: new
      disposition: add
      assertion: Real scalable publication and consumption preserve complete, failed and incomplete evidence; finite byte bounds, identity refusals and atomic replacement contracts remain enforced.
      decision: Use generated cheap tests in isolated repositories and compact committed actual outcomes; no giant checked-in fixture.
    - path: tests/test_220_partition_execution.py
      status: existing
      disposition: preserve
      assertion: Existing assignment, outcome, cancellation and source-binding controls remain unchanged.
      decision: Reuse their fixture patterns without weakening or editing original cases.
    - path: tests/test_220_aggregate_evidence.py
      status: existing
      disposition: preserve
      assertion: Existing missing-worker, foreign evidence and bounded consumer controls remain unchanged.
      decision: Exercise the actual consumer from the new scalable control.
    preserved_behavior:
    - Closed wire schema and every identity, raw artifact digest, phase outcome and duration.
    - Finite parser and aggregate budgets, atomic publication and fail-closed evidence verification.
    - All model routes, verification gates, judgment, native merge checks and genuine attestation.
    checks:
      development:
      - uv run pytest -q tests/test_234_partition_result_capacity.py tests/test_220_partition_execution.py tests/test_220_aggregate_evidence.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - Operator requires a complete passing current-inventory parallel aggregate and source/active/restored correctness before separate pilot approval.
    writes:
    - scripts/ci_evidence/run_partition.py
    - tests/test_234_partition_result_capacity.py
    - specs/234-partition-results-fit-current-suite/artifacts/us1-evidence.md
    shared_writes:
    - path: scripts/ci_evidence/run_partition.py
      other_spec: 220-hosted-partitions-prove-complete-execution
      other_story: US2
      disposition: merge_order
      reason: Accepted worker precedes this bounded correction; preserve its schema and all existing proof contracts.
    open_questions: []
```
