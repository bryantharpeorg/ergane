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
and the story's plan before implementation. The existing smaller release remains
5 specs / 19 stories until an explicit graph revision is approved.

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

## Functional Requirements

- **FR-001**: The implementation MUST optimize only waste demonstrated by accepted 218 evidence; preserve every assertion, execution/layer order, corpus-wide dependency/cycle check, diagnostic channel and fresh-read boundary.
- **FR-002**: Any reusable pure intermediate MUST be keyed by complete content and parsing semantics, bounded, mutation-isolated and incapable of caching a validation verdict or suppressing a fresh read.
- **FR-003**: The implementation MUST preserve all existing 089/102/133 controls and enumerate the full corpus afresh for independent old/new comparison.
- **FR-004**: Report bounded attributable optimization evidence and require complete unchanged serial handoff verification; focused timing MUST NOT substitute for the declared gate.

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
```

## Post-return qualification and dispatch holds

Do not dispatch until CI-A profile evidence is accepted and the selected bounded repair in evidence-selection.md is confirmed against that evidence before graph compilation. If the profile contradicts the candidate approach, refine this unstarted trio. Passing syntax alone is not evidence selection.
