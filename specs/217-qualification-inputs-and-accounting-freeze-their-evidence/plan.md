# Implementation Plan: Qualification evidence and accounting

**Checked source**: `7cfa628139718fe79b13624b1f157d01c166c994`
**Spec**: [spec.md](spec.md) · **Tasks**: [tasks.md](tasks.md)

## Assignment and prerequisite contracts

This package is one independently dispatchable portion of the accepted 0.7
behavior. Implement only its assigned story slices, with the complete original
acceptance strength, required tests and preserved runtime boundaries.

| Local story | Previous planning identity | Deliverable |
| --- | --- | --- |
| US1 | 199-US1 | A frozen comparison preserves identity, units and missing evidence |

Required landed packages:

- [201: Runtime and readiness foundations](../201-runtime-bindings-and-readiness-evidence-are-reusable/spec.md).

The dependencies above replace the former whole-feature sequence. Do not
restore that sequence from old research notes. Check actual task paths for
shared writers; a file conflict cannot be removed by omitting its declaration.
The [concurrency review](../../docs/operator-release-2026-09-19/concurrency-review.md)
names the retained integration ordering and producer/consumer boundaries.

## Source and architecture: Scope and checked reuse

Add a prospective, read-only qualification package using approved Python/stdlib
dependencies. It evaluates explicit local evidence; it neither runs a pilot nor
starts commands supplied in a packet. Preserve spec190's separate private,
non-landing pilot contract in `factory/workgraph/qualification.py`. Its
`evaluate_qualification_packet` contains target/private-route assumptions that
must not be generalized away for this release.

| Story | Checked existing reference | Owned changes |
| --- | --- | --- |
| US1 | `MetricEvidence`, `UsageEvidence`, `UsageObservation` in `factory/attestation/usage.py`; `connect_readonly` in `factory/attestation/journal.py`; `resolve_spec_rollup` in `factory/attestation/rollup.py`; `BundleEvent`, `BundleInput` in `factory/observability/bundle.py` | New `factory/operator_qualification/__init__.py`, `models.py`, `readers.py`, `metrics.py`; `tests/test_217_us1_metrics.py` |

## US1: frozen packet and bounded accounting

Introduce immutable version-1 dataclasses with strict JSON parsing. A
`QualificationInput` contains:

- `identity`: packet schema/catalogue versions; candidate commit/tree; target
  identity; host/runtime/client versions; manifest/standards/policy digests;
  builder and judge route receipts; collection start/end/cutoff.
- `cohort`: ordered 6–10 target-qualified story/spec revision identities,
  selection timestamp, selection evidence and complete outcome inventory.
  Baseline-only metric packets may have another cohort but cannot pass a pilot.
- `sources`: named source kind, immutable snapshot digest, relative evidence
  reference, recorded window, capture time, coverage and conflicts. Legacy
  missing fields remain unknown; names and paths are not revision digests.
- `cases`, `interventions`, `client_evidence`, `quality_evidence`: typed
  result records defined below, with attributable immutable references.
- `metrics`: typed values with unit, population, completeness, source,
  unavailable reason and calculation version. Ratios preserve numerator and
  denominator; zero denominator means undefined.

Store source data as minimal allowlisted projections. No prompt, private
reasoning, credential, arbitrary environment dump or complete conversation
belongs in qualification packets. Redaction is applied before serialization,
including parse errors. Evidence references must resolve under an explicit input
root after symlink resolution; refuse traversal, devices, sockets and remote
URLs. Output cannot overwrite an input. File digests prove bytes, not truthful
execution: provenance and actual caller evidence are separately required.

Read only explicit stores/windows, using existing runtime binding to identify
them. Open SQLite read-only, verify expected table/columns, select named columns,
use stable keyset pages of at most 500 rows and a bounded query deadline. Never
create/migrate a missing database or infer identity from cwd. Snapshot consistency
uses one read transaction and recorded source revision/cutoff; mutable file reads
must detect change and report incomplete capture. Handle WAL correctly with
SQLite rather than copying a live main file alone.

Defaults: 8 MiB per JSON input, 64 MiB total projected evidence, 100,000 rows,
30 seconds per input source, 256 cases, 10,000 interventions. CLI may lower these;
raising a limit requires an explicit finite argument. Streaming readers stop at
a boundary and report partial evidence. Evaluation holds when a required
dimension is incomplete. Do not silently truncate into PASS.

Counter semantics: use an explicit reset epoch where present. Within an epoch,
sort by source sequence; duplicate equal identity/value is one observation and
different values are a conflict. Consecutive cumulative values contribute their
nonnegative difference. A trustworthy new epoch starts with its first value;
an unexplained decrease creates uncertainty rather than a guessed reset total.
A window with no preceding baseline reports observed increments as a lower
bound. Never add cache reads to total input or reasoning to total output.
Preserve unknown/partial dimensions individually. Cost requires actual billing
evidence and a declared basis, never a token-price guess for a subscription.

Interval identity includes target, run, node, physical invocation and phase.
Clip complete intervals to the frozen window; union them for elapsed time and
sum explicitly independent worker intervals only for accumulated worker time.
Missing/negative pairs, clock-domain skew and overlapping duplicate identities
remain gaps/conflicts. A heartbeat, output growth and elapsed time are not
productive-work time. Keep attempted/landed/attested/held/killed work distinct.
Reconcile live logs against immutable receipts; unresolved disagreement cannot
be resolved by selecting the more favorable source.

## Preserved checks: Traps, checks and story size

- **Partial-as-complete**: remembered167/181 defects are leads, not claims about
  this baseline. Negative controls must prove immutable revision, target-scoped
  joins, final launch outcome, source namespaces, zero ordinal and partial usage.
- **Timeout conceals assertions**: preserve failed test evidence before a timeout;
  never classify TIMEOUT as performance-only from the summary verdict.
- **Shared-host residue**: before/after identity sets of owned paths, not global
  directory counts or deletion of unrelated work.
- **Green helper, broken caller**: offline cases exercise real boundaries and
  installed CLI; the future live matrix is additional required release proof.
- **Reclassification improves the score**: preserve frozen rubric and failures.
- **Read-only accidentally migrates**: use explicit read-only connection and
  byte/schema snapshots in negative controls, including missing stores.
- **Publication ambiguity**: local artifact creation is the report operation;
  external sharing/promotion/deployment is never performed.

Test first per constitution. Development runs the owning US test module and
affected existing accounting/CLI/qualification tests. Every story then runs full
declared gates and the independent pipeline with compact artifacts; focused
tests never substitute for the handoff. No live paid calls are required by the
implementation suite. Later pilot/client execution uses separately authorized
qualification work.

Estimated implementation plus tests/evidence: US1 35–50 KiB, 199-US2 35–55 KiB,
199-US3 30–45 KiB, 199-US4 25–40 KiB. Inspect actual diff against the configured story
bound before dispatch; split a growing matrix by owned caller rather than
dropping negative controls or bundling all runtime implementation into199.
US1→199-US2→199-US3→199-US4 are merge dependencies. All nine feature epics must land first,
so their actual API bindings can be rechecked;200 is not a dependency.

Rollout is additive offline reporting, then separately authorized real pilot.
Rollback removes the command from use and retains immutable evidence. No
workflow replay changes, store migration, runtime default flip or service
restart is needed for this reporting package. Bind to the reviewed prerequisite
interfaces and recheck their actual landed symbols before dispatch.

## Release integration and activation

Use the current [interface review](../../docs/operator-release-2026-09-19/integration-review.md),
[story allocation](../../docs/operator-release-2026-09-19/story-allocation.md) and
[release DAG](../../docs/operator-release-2026-09-19/release-dag.md). Keep runtime
upgrade, explicit worker-refresh approval, policy activation and the final pilot
separate from implementation landing. Rerun affected checks after relevant
edits; complete handoff gates, independent review and merge-group checks remain
required. Recheck implementation plus tests/evidence against the64KiB refusal
bound before dispatch; do not shrink required assertions to fit.
