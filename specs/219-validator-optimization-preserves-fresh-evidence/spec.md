---
state: landed
# Attested landed 2026-09-27: US1 25e2b18a2e1a3b0de835f68101c0dfc37a742a6d (#659);
# US2 d13dedf47aecbdb7707d4b650ccbfe4c5556e9ad (#688);
# US3 339c9dcd93b01a2edbf11b3f41072ec964584786 (#692; implementation #690);
# US4 80a50a4c116d58c3e8bda4aaf94cb640bedfbb8e (#700; operator rescue).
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

### User Story 4 - Expensive deterministic proof runs at the boundary that needs it (Priority: P1)

As an Operator, I can qualify a bounded routine-admission lane while every deferred deterministic test remains required for the exact release candidate, ready for the existing downstream required-CI activation story.

**Independent Test**: Starting from the accepted US3 landing, collect and time the real suite under routine-admission, targeted-qualification and complete-regression policies; mutate markers, member inventory, changed paths, revision identity and result packets. Prove the independently collected routine, extended-regression and live-tier inventories are complete and disjoint, that new or unclassified deterministic tests enter routine admission by default, and that US3 serial/bounded execution signatures are unchanged.

**Exclusions**: No change to US3 batching, worker bounds, process reuse, real-CLI comparison or member assertions; no deleted, sampled, rewritten, skipped or xfailed coverage; no local-gate or active required-workflow change; no ruleset, live-service, publication execution or new software dependency; no classification from pre-US3 timings alone. Detector-timeout repair and heartbeat-test consolidation remain separate work.

**Acceptance Scenarios**:

1. **Given** the exact accepted US3 landing and repeated same-revision post-US3 timings, **When** the committed tier policy is built, **Then** only named deterministic families with measured cost, an owner and a qualification rationale enter extended regression; every other deterministic test, including every new or unclassified test, remains in routine admission, and a family made cheap by US3 remains routine rather than being deferred by stale evidence.
2. **Given** the real collected inventory, **When** routine-admission, extended-regression and existing `live_*` policies are evaluated independently, **Then** their union is the complete collection, their intersections are empty, missing, duplicate or foreign node identities and marker/policy drift refuse, and the complete deterministic run preserves the same outcomes, expected skips and exit semantics.
3. **Given** the landed US3 corpus-member cases and an explicit worker setting, **When** routing metadata and targeted qualification run, **Then** every member stays separately assignable, the exact member union and ordered full-channel library/real-CLI comparisons remain intact, one hosted partition still selects one internal worker, standalone execution remains bounded to one through four workers, and missing, duplicate, failed or foreign results still refuse.
4. **Given** pull-request or merge-group changed paths and an exact candidate identity, **When** the routing policy is evaluated, **Then** routine admission always runs, validator/container qualification is added only for its declared implementation or test paths, an absent or ambiguous base/head or stale policy selects all extended regression work, and complete same-revision regression evidence is required before downstream release qualification; missing, failed, incomplete, unexpectedly skipped or foreign evidence yields HOLD and grants no publication authority.

## Functional Requirements

- **FR-001**: The implementation MUST optimize only waste demonstrated by accepted 218 evidence; preserve every assertion, execution/layer order, corpus-wide dependency/cycle check, diagnostic channel and fresh-read boundary.
- **FR-002**: Any reusable pure intermediate MUST be keyed by complete content and parsing semantics, bounded, mutation-isolated and incapable of caching a validation verdict or suppressing a fresh read.
- **FR-003**: The implementation MUST preserve all existing 089/102/133 controls and enumerate the full corpus afresh for independent old/new comparison.
- **FR-004**: Report bounded attributable optimization evidence and require complete unchanged serial handoff verification; focused timing MUST NOT substitute for the declared gate.

- **FR-005**: The follow-up MUST reuse the landed US2 implementation and preserve its complete independent full-channel library/CLI comparison, baseline identity/transport, phase-failure and cleanup contracts; no accepted story is reopened.
- **FR-006**: The parity driver MUST default to one worker, accept only explicit integer worker counts 1..4, reuse side-isolated library processes only within an invocation, expose independent freshly enumerated member cases and refuse incomplete, repeated or foreign work. Hosted partitions MUST use one internal execution worker.
- **FR-007**: Committed controls and bounded evidence MUST prove serial/parallel equivalence, fresh-state isolation, bounded library-process launches and measured phase/critical-path work with the complete declared serial gate; no noisy per-test speed assertion or narrower subset may replace that gate.
- **FR-008**: US4 MUST start from the accepted US3 landing and consume its actual collected member identities and public execution interface; it MUST NOT alter US3 batching, worker bounds, side isolation, launch accounting, real-CLI coverage, assertion behavior or accepted evidence.
- **FR-009**: The committed policy MUST classify deterministic tests as routine admission by default or explicitly named extended regression, retain existing `live_*` tiers separately, and require a known family, measured post-US3 cost, owner, rationale and source evidence for every deferred test. Unknown and newly collected deterministic tests MUST default to routine admission.
- **FR-010**: Independent collection MUST prove that routine, extended-regression and live role inventories are complete and disjoint, while each execution envelope MUST name its exact role union including expected live-tier skips and bind its permitted deselections to the exact complement in the complete inventory. Missing, duplicate, unexpectedly deselected, foreign, zero-test or changed-marker selections MUST fail closed; test counts alone are insufficient proof.
- **FR-011**: Initial post-US3 candidates MUST be remeasured and limited to the US3 full-corpus member-parity family, 218's full-corpus profiler scenario, the real-corpus controls in 089/102/133 and the four real-image tests. Cheap 219 corruption, transport, phase-failure and cleanup controls MUST remain in routine admission. The detector's real timeout wait remains routine work to repair separately, not coverage to defer.
- **FR-012**: Changed-path routing MUST keep routine admission unconditional, take an explicit repository, verify its checked-out commit/tree and locally available base/head identities, bind the event and policy digest, select declared validator/container families for their implementation or test paths, and select all extended regression work when identity or classification is unavailable or ambiguous.
- **FR-013**: Complete qualification MUST execute the full deterministic routine-plus-extended inventory on one exact candidate, name expected live-tier non-execution separately, and emit a closed packet binding raw node identities/outcomes/durations, terminal summary, pytest exit, candidate commit/tree, policy digest and workflow run attempt. Verification MUST always run and HOLD on any absent, inconsistent, stale, failed, incomplete, unexpectedly skipped or foreign evidence.
- **FR-014**: US4 MUST emit only the measured tier policy, marker metadata, selector/validator, nonpublishing complete-regression route, release prerequisite, documentation, committed controls and compact evidence. It MUST NOT activate the required PR/merge workflow. Accepted 221 owns protected activation of routine admission; accepted 222 consumes the exact-candidate complete-regression result. PASS grants no release or publication authority.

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
US4:
  persona: debugger
  depends_on: []
  implements:
  - FR-008
  - FR-009
  - FR-010
  - FR-011
  - FR-012
  - FR-013
  - FR-014
  depends_on_merged:
  - US3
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

## Post-US3 test-cadence boundary

US4 is separately authorized planning scope and is not part of the September 26
US3-only continuation. It neither changes US3's compiled contract nor inherits its
automatic-dispatch authority. This US4 planning patch must remain separate until the
actual US3 landing is accepted. A later fresh delta must select only US4 with US1-US3
satisfied and must reconcile post-US3 node identities and timings before dispatch.
This planning work performs no workflow activation, dispatch, release qualification,
tagging or publication.

On September 27 the Operator separately approved adopting US4 and its coordinated
221/222 contract changes. After protected planning acceptance, derive US4 alone
against the then-current accepted branch and automatically dispatch only after
the dedicated-factory-owner GPT-5.6 Sol/xhigh qualification and safe supported
worker boundary pass. This explicit successor approval does not reopen US1-US3,
activate required CI, or authorize a pilot, promotion, tagging or publication.
