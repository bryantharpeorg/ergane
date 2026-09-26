---
state: ready
depends_on_landed:
- 218-ci-evidence-measures-complete-delivery
---

# CI-B — Measured validator optimization

## Authority and evidence boundaries

`state: ready` records planning readiness for this trio. Selection in the
approved release graph and dispatch remain separate Operator decisions.
Read [the shared contracts](../../docs/ci-q07-refinement-2026-09-22/contracts.md)
and the story's plan before implementation. The selected and deferred scope is recorded in the release manifest;
the user-approved September 26 continuation requires protected planning landing
and fresh Operator dispatch before implementation.

Implementer acceptance is demonstrated by committed code/tests and bounded artifacts.
Future PR, native merge-group, landed-tree and release evidence is collected by the
Operator after the node returns. Never require a future landing as a pre-PR judge
scenario. Historical accepted evidence and landed identities are immutable.

## User Scenarios & Testing

### User Story 1 - Measured validator waste is removed without reusing a stale answer (Priority: P1)

As an Operator, I receive the same current validation result while the measured redundant computation is reduced.

**Independent Test**: Run differential validation against a frozen baseline implementation using fresh independent inputs; count the proven hotspot work and mutate specs, source, registry and corpus between calls.

**Exclusions**: No process-wide verdict cache, frozen corpus list, changed diagnostics, test sample, concurrency or CLI relocation.

**Acceptance Scenarios**:

1. **Given** an accepted CI-A profile bound to the proposed input revision, **When** the optimization is exercised by committed tests, **Then** the evidence names the hotspot, measured old/new work and unchanged public results, with a narrower repeatable improvement and no invented overall latency guarantee.
2. **Given** a file edit with identical size and restored mtime, add/remove/rename, changed dependency or new cycle, **When** a subsequent validation runs, **Then** it reads the current corpus and reports the same ordered errors as a fresh uncached reference rather than trusting path/mtime or a previous verdict.
3. **Given** source, manifest, personas, tasks, findings or monkeypatched reader behavior changes, **When** the same process validates again, **Then** all affected layers observe the change, exception attribution and error order remain identical, and expected and actual computations share no cached verdict.
4. **Given** concurrent callers, cached mutable parse results or malformed YAML fixtures, **When** the regression tests exercise reuse, **Then** one caller cannot mutate another result, bounded reuse cannot leak across roots or parsing semantics, and failure behavior is unchanged.

### User Story 2 - The complete validator corpus proves semantic parity and actual benefit (Priority: P1)

As an Operator, I can assess the optimization from an independent comparison that can fail.

**Independent Test**: Exercise the real library and CLI over every corpus member, compare all report channels to a separate baseline checkout and deliberately corrupt a result; run before/after profiles on matched inputs.

**Exclusions**: No modifications to legacy corpus tests or generic runtime configuration.

**Acceptance Scenarios**:

1. **Given** a complete dynamically enumerated corpus, **When** the committed parity harness compares reference and optimized executions, **Then** refusals, advisories, information, skipped, checked order, findings, judge evidence and CLI stdout/stderr/exit status agree under equivalent isolated inputs.
2. **Given** a severity flip, missing layer, invented finding or removed corpus member, **When** negative controls run, **Then** each comparison fails for the intended mismatch instead of comparing two views of one cached object.
3. **Given** matched locked environments and equal workload inputs, **When** the compact committed profile evidence is evaluated, **Then** read and parse counts, time distributions and variance show the selected redundant work reduced without claiming the later 30 percent delivery target already passed.
4. **Given** a focused test passes but a full serial run is incomplete or fails, **When** qualification fixtures are evaluated, **Then** the optimization is held and earlier assertion failures remain visible alongside timeout or contention evidence.

### User Story 3 - Complete corpus proof can be distributed without repeating qualification work (Priority: P1)

As an Operator, I can verify every corpus member without making one indivisible parity test dominate each required build.

**Independent Test**: Compare complete serial and bounded parallel execution through the landed US2 driver and real CLI, inspect dynamically collected member cases, inject missing/duplicate/failed results and measure process launches plus phase durations.

**Exclusions**: No reimplementation of US1 optimization or US2 qualification, no weakening or sampling of coverage, no legacy corpus test edits, no active workflow or local-gate change, no new dependency.

**Acceptance Scenarios**:

1. **Given** identical freshly enumerated corpus inputs and isolated reference/candidate sides, **When** committed controls compare one-worker and bounded parallel member batches, **Then** every member receives independent full-channel library and real CLI checks, ordered combined results agree, and missing, duplicate, failed or foreign member results refuse.
2. **Given** the full corpus and an explicit one-to-four worker setting, **When** committed execution and pytest-collection controls run, **Then** separate reference/candidate library processes are reused only within one invocation with at most two library launches per requested worker, every member is a separately assignable isolated pytest case, the collected member union is exact, and hosted execution cannot create nested parallel pools.
3. **Given** changed same-size/mtime bytes, added/removed/renamed members and mutable results, **When** repeated and concurrent invocation controls run, **Then** current inputs are reread, reference/candidate and invocation state remain isolated, no cached verdict or previous output supplies the expected result, and all predecessor corruption, Git transport, phase-failure and cleanup controls remain effective.
4. **Given** a pinned predecessor and candidate with equal workload and locked environment, **When** compact committed evidence from repeated full-corpus runs is inspected, **Then** startup, per-member, merge and longest-batch times plus process counts expose actual work reduction, every failure remains visible, cheap prerequisite controls precede expensive development checks, and no fixture timing claims that the later hosted pilot has passed.

## Functional Requirements

- **FR-001**: The implementation MUST optimize only waste demonstrated by accepted 218 evidence; preserve every assertion, execution/layer order, corpus-wide dependency/cycle check, diagnostic channel and fresh-read boundary.
- **FR-002**: Any reusable pure intermediate MUST be keyed by complete content and parsing semantics, bounded, mutation-isolated and incapable of caching a validation verdict or suppressing a fresh read.
- **FR-003**: The implementation MUST preserve all existing 089/102/133 controls and enumerate the full corpus afresh for independent old/new comparison.
- **FR-004**: Report bounded attributable optimization evidence and require complete unchanged serial handoff verification; focused timing MUST NOT substitute for the declared gate.

- **FR-005**: The follow-up MUST reuse the landed US2 implementation and preserve its complete independent full-channel library/CLI comparison, baseline identity/transport, phase-failure and cleanup contracts; no accepted story is reopened.
- **FR-006**: The parity driver MUST default to one worker, accept only explicit integer worker counts 1..4, reuse side-isolated library processes only within an invocation, expose independent freshly enumerated member cases and refuse incomplete, repeated or foreign work. Hosted partitions MUST use one internal execution worker.
- **FR-007**: Committed controls and bounded evidence MUST prove serial/parallel equivalence, fresh-state isolation, bounded library-process launches and measured phase/critical-path work with the complete declared serial gate; no noisy per-test speed assertion or narrower subset may replace that gate.

## Work Graph

```yaml
US1:
  depends_on: []
  implements:
  - FR-001
  - FR-002
US2:
  depends_on: []
  implements:
  - FR-003
  - FR-004
  depends_on_merged:
  - US1
US3:
  depends_on: []
  implements:
  - FR-005
  - FR-006
  - FR-007
  depends_on_merged:
  - US2
```

## Post-return qualification and dispatch holds

Do not dispatch until CI-A profile evidence is accepted and the selected bounded repair in evidence-selection.md is confirmed against that evidence before graph compilation. If the profile contradicts the candidate approach, refine this unstarted trio. Passing syntax alone is not evidence selection.

## September 26 follow-up boundary

US3 is new scope authorized through the coordinated concurrency refinement. US1 and
US2 criteria, requirement assignments and task slices remain unchanged. The current
US2 attempt/PR finishes under its own compiled contract. US3 begins only from the
accepted US2 landing, reuses its code and qualifies only the execution improvement
plus preserved behavior. Before fresh delta derivation, the sole Operator reconciles
US1/US2 landing fingerprints on the declared landing branch; the resulting follow-up
graph must contain only US3 with those predecessors satisfied. No active graph, worker,
gate, merge setting, pilot or release is changed by this planning package.
