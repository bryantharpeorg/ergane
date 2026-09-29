---
state: landed
# Attested landed 2026-09-28: US1 975b774e4d474a2b8490807e4f3ea7f662eabeab (#695);
# US2 2eb5e9f06f3d1aaa2f5903afb85dfe39f5173616 (#710);
# US3 f300b2fe1bd479bbddb7cbd1ab1b6bc4d0f56969 (#711);
# US4 a701b2eac583b2e1f3b9fe656be5b635ede9e911 (#712).
depends_on_landed:
- 218-ci-evidence-measures-complete-delivery
---

# CI-C — Hosted correctness qualification

## Authority and evidence boundaries

`state: landed` records the protected landing attested above. Release acceptance
of hosted correctness remains held for the separately approved 227 correction;
selection in the approved release graph and dispatch remain separate Operator
decisions.
Read [the shared contracts](../../docs/ci-q07-refinement-2026-09-22/contracts.md)
and the story's plan before implementation. The selected and deferred scope is recorded in the release manifest;
the user-approved September 26 continuation requires protected planning landing
and fresh Operator dispatch before implementation.

Implementer acceptance is demonstrated by committed code/tests and bounded artifacts.
Future PR, native merge-group, landed-tree and release evidence is collected by the
Operator after the node returns. Never require a future landing as a pre-PR judge
scenario. Historical accepted evidence and landed identities are immutable.

## User Scenarios & Testing

### User Story 1 - Every collected test has one deterministic hosted owner (Priority: P1)

As an Operator, I can inspect a complete partition plan and know that a new test cannot disappear.

**Independent Test**: Collect a fixture suite and the real repository inventory using existing pytest; partition with timing and semantic-group fixtures and mutate inventory/membership.

**Exclusions**: No xdist/new package, no splitting a coupled group to reach an advertised time.

**Acceptance Scenarios**:

1. **Given** an ordered collected inventory and timing records, **When** the committed planner tests distribute work, **Then** every node id belongs to exactly one of at most four nonempty partitions, deterministic ties preserve stable ordering and the inventory/configuration digests are recorded.
2. **Given** new tests, unknown durations, stale timing or duplicate identifiers, **When** the planner tests run, **Then** new work is assigned conservatively or refused explicitly, unknown duration is never exclusion, and duplicate or missing membership prevents a valid plan.
3. **Given** session-, fixture-, module- or order-sensitive groups, **When** partitioning runs, **Then** declared coupled groups stay together, independently proved parametrized corpus-member cases may form separate groups, within-group collection order is preserved, and longest-group/worker imbalance is reported so an indivisible bottleneck cannot masquerade as four-way speedup.
4. **Given** a changed checkout, lock, collector configuration or group declaration, **When** a prior plan is supplied to the committed validator, **Then** the plan is refused rather than applied to a different execution.

### User Story 2 - A worker proves its assigned phases and real termination (Priority: P1)

As an Operator, I receive complete attributable evidence for a partition, including failures outside its test bodies.

**Independent Test**: Execute partition fixtures with the 218 recorder under process kill, setup/teardown errors and changed collection; compare serial and partition outcome signatures.

**Exclusions**: No retry loop, no continue-on-error success conversion, no changed local gate.

**Acceptance Scenarios**:

1. **Given** an exact validated assignment, **When** the committed worker tests run, **Then** checkout identity and assigned inventory are checked before execution, collected order is preserved and setup/call/teardown plus final process status are sealed under the exact partition identity.
2. **Given** setup failure, teardown failure, cancellation, timeout or upload interruption, **When** the worker fixture terminates, **Then** failure or absent seal survives and cannot be replaced by passing call counts.
3. **Given** expected skips/xfails and an unexpected skip, deselection or changed outcome, **When** the equivalence fixtures compare serial and partition signatures, **Then** expected policy remains explicit, drift is refused and the complete outcome multiset is compared.
4. **Given** stale assignment, unexpected test id, duplicate execution or a wrong run attempt, **When** worker evidence is checked, **Then** the mismatch is rejected with a bounded attributable reason.

### User Story 3 - Aggregation fails closed on every incomplete or foreign result (Priority: P1)

As an Operator, I can trust an aggregate only when all expected work succeeded on this exact revision.

**Independent Test**: Drive the aggregator with exhaustive malformed/missing/stale/duplicate phase and identity fixtures plus independently supplied job conclusions.

**Exclusions**: No success on empty results, partial output or skipped required work.

**Acceptance Scenarios**:

1. **Given** one current manifest and successful jobs for every declared partition, **When** the committed aggregate tests run, **Then** the union equals the independent complete inventory, partitions are disjoint, all phases and process/job conclusions satisfy policy, and one attributable result is produced.
2. **Given** missing, duplicate, unexpected, stale, wrong-revision or wrong-run-attempt artifacts, **When** aggregation runs in committed tests, **Then** each case fails even when filenames and passing totals match their expected values.
3. **Given** incomplete collection, cancellation, timeout, setup failure, teardown failure or missing final seal, **When** aggregation runs in committed tests, **Then** the aggregate fails and names the failing partition/phase instead of treating skipped jobs or absent data as success.
4. **Given** malformed or oversized JSON, unsafe paths, an altered plan or an absent expected job, **When** the committed negative tests exercise input handling, **Then** parsing is bounded and fails closed; neither a forged artifact nor successful uploader overrides an independently failed job.

### User Story 4 - Hosted shadow qualification preserves the serial required gate (Priority: P1)

As an Operator, I can qualify partition correctness without changing what currently authorizes a landing.

**Independent Test**: Parse the real workflow and exercise controlled copies plus offline job-DAG/evidence fixtures; preserve serial policy negative controls and prepare post-return hosted checks.

**Exclusions**: No required-context/ruleset change, no active aggregate gate, no public latency claim.

**Acceptance Scenarios**:

1. **Given** the committed shadow workflow change and policy tests, **When** the workflow is inspected, **Then** required test remains the full serial ubuntu-latest 60-minute job on pull_request, merge_group and buildout/main pushes with unchanged locked setup and suite command.
2. **Given** the serial control completes and shadow collection/worker/collector phases run, **When** committed DAG tests evaluate dependencies, **Then** collection runs before at most four simultaneous workers per workflow run, collection does not overlap them, aggregation runs only after all workers terminate, and a partition cannot multiply that envelope through nested parity fanout.
3. **Given** a controlled deadline/trigger/selection/phase-order regression or five-worker copy, **When** policy tests evaluate it, **Then** the replacement behavioral policy refuses every regression while permitting only the explicitly declared shadow jobs.
4. **Given** historical spec 185 and existing immutable decisions, **When** the new policy is committed, **Then** a new appended decision explicitly supersedes the exact single-job assertion for shadow qualification, preserves landed history byte-for-byte and states that shadow timing cannot establish faster real landing.

## Functional Requirements

- **FR-001**: The implementation MUST partition complete fresh collection deterministically into at most four standard-hosted workers, preserving semantic groups and exact complete disjoint membership.
- **FR-002**: Bind partitions to checkout, lock, collection/selection configuration and group policy; unknown timings MUST NOT drop tests. The implementation MUST preserve exact node IDs up to 128 KiB UTF-8 each and refuse larger IDs explicitly, with the shared contract's other input limits unchanged.
- **FR-003**: The implementation MUST execute only a validated complete assignment and retain real per-phase results and process termination under exact run/attempt/checkout/partition identity.
- **FR-004**: The implementation MUST preserve serial outcome semantics and refuse unknown collection, unexpected skip/deselection drift and incomplete termination evidence.
- **FR-005**: The implementation MUST require exact manifest and run-attempt identity, complete disjoint inventory, all phase outcomes, final exit and independent job success before aggregate success.
- **FR-006**: Refuse every missing, stale, duplicate, foreign, incomplete, cancelled, timed-out, setup-failed or teardown-failed result; unsafe evidence MUST never be interpreted as success.
- **FR-007**: The implementation MUST append a new immutable decision before replacing spec 185 structural assertions with behavioral coverage; preserve all deadline, trigger, protection and negative-control intent.
- **FR-008**: Retain required serial test until correctness qualification is accepted; shadow phases MUST respect four concurrent workers per workflow run and expose independent correctness without claiming rollout.

## Work Graph

```yaml
US1:
  depends_on: []
  implements:
  - FR-001
  - FR-002
US2:
  depends_on: []
  persona: canary-implementer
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
  depends_on_merged:
  - US2
US4:
  depends_on: []
  implements:
  - FR-007
  - FR-008
  depends_on_merged:
  - US3
```

## Implementation independence

218 supplies all production interfaces required by this spec. No 219 module or
unfinished criterion is an implementation prerequisite. The generic planner and
worker consume current pytest node IDs; corpus-case grouping is enabled only after
actual independence is proved on the accepted candidate. 221 joins accepted 219,
220 and 224 before the protected pilot. The user-approved dependency amendment
takes effect through protected planning landing and fresh Operator dispatch,
without altering accepted US2.

## Post-return qualification and dispatch holds

After the stories return, the Operator authorizes a shadow-correctness window and requires full serial/partition outcome parity, order/isolation controls and real PR plus native merge-group evidence. Keep serial test required throughout.
