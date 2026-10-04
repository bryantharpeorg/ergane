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

## Supported debugger recovery after hosted failure

The prior run is terminal KILLED; no acceptance was granted. Preserve
all failed attempts and their timings. The exact final archived source is
`f3b267c47a72899128a9fb013a0e54c682900b4e` on prior accepted base `1967c78df2934ba21e2b5b9e652dceafbfb33728`.
Local and remote branch `codex/archive-234-us1-f3b267c47a72` preserve it.
Source and every native verification table are proven in `/home/admin/ergane-ops/0.7/pipeline-recovery-review-20261003/stage-b/234/debugger-recovery-01/terminal-source-history-proof.json`.
Restore only this story's three declared Writes from that archived source
into the fresh accepted worktree; do not restore historical planning files.
The standing failed-implementer recovery grant selects the existing
debugger persona (GPT-6.1 Sol, dedicated subscription), with the original
finite story allowance and all ordinary gates and Kimi judgment retained.

**Trap — a passing first case does not mean the hanging case started.**
PR #777, source `3fda3581e504b778b708dacb5f4a4a9643f5fc0c`, failed required
GitHub run `37165576595`, job `111327670362`, attempt 1. The tested checkout
was `bc85c480d3a4a739618ae46bb0a1a5e569954406`. The complete hosted suite
reported 1 failed, 8230 passed, 76 skipped in 2738.27 seconds. The exact
failure is:

```text
tests/test_234_partition_result_capacity.py:436
test_large_failed_and_interrupted_results_stay_fail_closed
interrupted_result["outcomes"]["test_generated_capacity.py::test_interrupted_control"]["setup"]
KeyError: 'test_generated_capacity.py::test_interrupted_control'
```

Earlier assertions in this control passed: both results exceeded the old
1 MiB ceiling; the real failed child retained its failure, the interrupted
child retained timeout/observed exit 124 and incomplete status, and raw
hashes and absence of complete seals were preserved. The failure must be
repaired without removing or weakening these assertions or the intended
hanging-node setup assertion.

The returned `_interrupted_suite` appends the hanging node after 6000 cheap
passing tests. `_run_non_success` passes the same path to `--ready-file`
and `--arm-timeout-on`, then arms a 5-second timeout. The unchanged hook in
`scripts/ci_evidence/pytest_record.py` touches its ready marker after the
FIRST passing call event is fsynced. That marker does not prove that the
last node has reached setup. Check these symbols against the fresh tree.

Leading hypothesis: on the hosted runner the deadline expires before the
last case starts. Distinguish it from missing/reordered collection and from
lost phase writes after entry. First obtain a bounded focused reproduction
using the real recorder/worker and retained raw evidence. A deliberately
slowed prefix can discriminate early arming without needing an entire
repository suite. Then use fixture-owned synchronization tied to the intended
control reaching its execution boundary, with a bounded safety deadline.
Use existing recorder synchronization inputs; recorder and hook production
paths remain outside this story's Writes. Increasing an arbitrary sleep or
removing the expected setup record does not resolve the demonstrated race.

Keep the scalable evidence genuine and above the required existing limits.
Prove collection includes the intended node, setup is durably present before
interruption, actual non-success exit and incomplete/unsealed state survive,
raw hashes still match, and the real aggregator refuses the result. Include
a bounded slow-prefix regression in the existing new test module so runner
throughput no longer determines whether the intended control is exercised.
Re-use suitable existing fixtures without changing older test modules.

**Trap — rerunning an unchanged suite is not a repair.** Attempt 2 could not
read GitHub logs (`gh` lacked authentication), reran the unchanged complete
local suite for 1528.88 seconds, and returned only two evidence lines. Both
the publisher and test file were byte-identical to the hosted-failed source.
The exact failure above and the local receipts below are provided directly;
do not depend on external CLI authentication or change credentials. Resolve
the focused reproduction before the required complete handoff gate. Preserve
the normal declared handoff gate and independent native/Kimi/protected gates.

**Trap — source history and claimed bytes are different facts.** Restore only
the final archived factory return identified after stop/salvage, on the fresh
accepted base. Preserve the old failure and test receipts as history; do not
claim an earlier pass qualifies a revised source. The original artifact's
oversized-input claim of 67,108,865 bytes is inaccurate: its six-byte JSON
escape construction plus framing writes 402,653,203 bytes. Correct the factual
measurement in the allowed artifact, or report the actual new construction
if this same-scope test changes. Do not disguise it as a consumer-bound change.

All existing scope remains fixed: one story, six scenarios, eight tasks;
only the publisher ceiling changes from 1 MiB to 8 MiB; unchanged wire schema,
identity checks, consumer bounds, original tests, 96 KiB judged-input limit,
complete gates, independent Kimi judgment, protected delivery and attestation.
The three Writes remain `scripts/ci_evidence/run_partition.py`,
`tests/test_234_partition_result_capacity.py`, and this story's
`artifacts/us1-evidence.md`. The separate Stage A SIGTERM failure remains an
independent qualification hold; this repair must not be claimed to explain it.

Local evidence, under
`/home/admin/ergane-ops/0.7/pipeline-recovery-review-20261003/stage-b/234/`:

- `head-failure-required-proof.json` and `head-failure-extract.json`.
- `hosted-interruption-diagnosis-01.json` (ranked hypotheses, not a proved cause).
- `attempt2-uncorrected-return/proof.json` and saved source/patch.
- `attempt2-tool-observations.jsonl` (sanitized execution receipts).

Recalled lessons are indexed in this recovery's
`recall-before-refinement.json`: inspect actual assertion failures despite
timeout labels; independently test the preserved evidence contracts; use
fixture-owned paths without deleting unrelated shared-host state.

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
