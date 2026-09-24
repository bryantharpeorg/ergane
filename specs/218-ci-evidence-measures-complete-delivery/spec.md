---
state: landed
depends_on_landed:
- 195-a-launch-proves-its-runtime-policy-and-capabilities
- 205-operator-context-and-memory-retain-scope-and-provenance
---

# CI-A — Complete delivery and profiling evidence

## Authority and evidence boundaries

`state: ready` records planning readiness for this trio. Selection in the
approved release graph and dispatch remain separate Operator decisions.
Read [the shared contracts](../../docs/ci-q07-refinement-2026-09-22/contracts.md)
and the story's plan before implementation. The existing smaller release remains
5 specs / 20 stories until an explicit graph revision is approved.

Implementer acceptance is demonstrated by committed code/tests and bounded artifacts.
Future PR, native merge-group, landed-tree and release evidence is collected by the
Operator after the node returns. Never require a future landing as a pre-PR judge
scenario. Historical accepted evidence and landed identities are immutable.

## User Scenarios & Testing

### User Story 1 - A serial run retains every phase and its actual identity (Priority: P1)

As an Operator, I can distinguish complete serial verification from a partial log without changing the required CI workflow.

**Independent Test**: Run a tiny disposable pytest suite through the recorder with setup, call and teardown failures, skips, xfails, collection errors and process interruption; compare its exit status and ordered inventory with an uninstrumented control.

**Exclusions**: No workflow, gate, test policy, installed CLI or dependency changes.

**Acceptance Scenarios**:

1. **Given** a disposable serial suite with known node ids and outcomes, **When** the committed recorder tests exercise it, **Then** ordered collection and setup/call/teardown results, phase durations, final process status and complete summary are retained without changing test selection or exit status.
2. **Given** setup failure, teardown failure, collection error, timeout or cancellation fixtures, **When** recording terminates, **Then** the packet is explicitly incomplete or failed and cannot become green because passing call reports exist.
3. **Given** explicit repository, checkout, runner, dependency lock and run inputs, **When** a recording starts, **Then** the schema binds actual checkout SHA, source head, event SHA, workflow/run/attempt/job identity and tool versions separately and refuses conflicting identity.
4. **Given** interrupted output or secret-bearing fixture diagnostics, **When** the packet is finalized, **Then** partial output lacks a completion seal, secrets are excluded and bounded summaries reference hashed full artifacts rather than silently truncating required outcomes.

### User Story 2 - Delivery and hosted cost are reconstructed without dropping failed work (Priority: P1)

As an Operator, I can see where PR, merge-group and push time went and what every merged PR consumed.

**Independent Test**: Feed exported GitHub runs/jobs/attempts, PR/queue events and bounded local verification records with known timelines into a read-only importer; assert interval and cost arithmetic independently.

**Exclusions**: No live API mutation, token storage, fabricated timestamps or dependency on spec 217.

**Acceptance Scenarios**:

1. **Given** fixtures with local return, gate, judge, PR creation, enqueue, merge-group and merged_at events, **When** the importer joins exact identities, **Then** implementation-return to merged_at is distinct from verification-start proxy, PR-to-merge and factory recognition delay; unknown intervals remain unknown.
2. **Given** overlapping jobs, retries, cancelled attempts, rebuilds and a shared merge group, **When** the cost fixtures are evaluated, **Then** elapsed time uses endpoints or interval unions, every actual job attempt including startup and collector time counts once, and shared group work is allocated once over the declared cohort.
3. **Given** missing pages, contradictory duplicates, wrong revision or unfinished push work, **When** an import is sealed, **Then** the cohort remains incomplete with named gaps and no zero-filled cost or successful comparison.
4. **Given** a zero-merge cohort or one-time shadow qualification, **When** the report is rendered, **Then** cost per merged PR is undefined at zero merges, unsuccessful work stays counted, and one-time qualification is reported separately from rollout cost.

### User Story 3 - A reproducible profile names waste before an optimization is chosen (Priority: P1)

As an Operator, I can reproduce validator cost and compare a complete baseline without changing CI behavior.

**Independent Test**: Profile the real validator over an enumerated corpus with cProfile and counted reads; repeat on a disposable growing corpus and test reproducible report commands against frozen exported run evidence.

**Exclusions**: No repair selected solely from a wall-clock gap, no CI activation, no heavy uncoordinated benchmark.

**Acceptance Scenarios**:

1. **Given** the actual current corpus and tests 089, 102 and 133, **When** the committed profiling harness runs, **Then** counts and cumulative time identify read_roadmap and _check_frontmatter work, actual corpus size and full command/revision/environment identity without treating log timestamp gaps as test durations.
2. **Given** unchanged inputs and a newly added corpus member, **When** the profiling fixture is repeated, **Then** enumeration remains fresh, every member is included and raw-read versus YAML-parse costs remain separate.
3. **Given** a frozen baseline selection and complete delivery inputs, **When** the report command is exercised by committed tests, **Then** sample counts, all outcomes, median, range, queue effects, unknown intervals and one-time cost are visible with immutable source hashes.
4. **Given** missing authentic hosted observations or insufficient matched samples, **When** the baseline report is evaluated, **Then** the report names evidence still required and cannot claim measured savings from fixtures or the 30–40 minute target.

## Functional Requirements

- **FR-001**: The implementation MUST capture an ordered complete inventory and all pytest phases without modifying default selection, skip/xfail policy, execution order or final exit status.
- **FR-002**: Bind schema-versioned immutable evidence to declared identity; incomplete, invalid or failed runs MUST remain distinguishable from complete success.
- **FR-003**: The implementation MUST import bounded read-only evidence for all PR, merge-group and push work including retries and rebuilds, without mutating stores or remote state.
- **FR-004**: Compute attributable wall-time and runner-minute metrics with explicit units, coverage and missingness; one-time qualification MUST be separate.
- **FR-005**: The implementation MUST provide reproducible stdlib profiling of complete real corpus validation and phase outcomes, with no reduction of assertions or corpus sampling.
- **FR-006**: The implementation MUST freeze baseline cohort, commands, identities and source hashes; report unknowns and require at least five matched observations before any rollout comparison.

## Work Graph

```yaml
US1:
  depends_on: []
  implements:
  - FR-001
  - FR-002
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements:
  - FR-003
  - FR-004
US3:
  depends_on: []
  implements:
  - FR-005
  - FR-006
  depends_on_merged:
  - US1
  - US2
```

## Post-return qualification and dispatch holds

After admission, the Operator collects authentic baseline observations and coordinates heavy profiles. CI-A does not change CI behavior.
