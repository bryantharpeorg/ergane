---
state: ready
depends_on_landed:
- 201-runtime-bindings-and-readiness-evidence-are-reusable
- 202-batch-records-and-quiet-observation-have-durable-identity
---

# Event journal and native capture

## Outcome and scope

This implementation spec delivers **event journal and native capture** within the
operator-focused 0.7 release. Its assigned stories and acceptance scenarios
below are the complete implementation scope for this package.

The [release allocation](../../docs/operator-release-2026-09-19/story-allocation.md)
records every original story and its current owner. Shared interface producers
must land before their consumers; a planned interface is not an implemented
capability. Preserve the accepted behavior, quality gates and activation
boundaries in the [integration review](../../docs/operator-release-2026-09-19/integration-review.md).

The [accepted feature outcomes and exclusions](../../docs/operator-release-2026-09-19/feature-boundaries.md)
apply to these assigned slices (feature 124). Read them with this trio;
end-to-end release outcomes do not widen this package's story assignment.

## User Scenarios & Testing

### User Story 1 - A cursor reads bounded attributable events and visible gaps (Priority: P1)

As an operator or supervisor, I can read new observations once from the selected
runtime and distinguish a quiet source from missing evidence.

**Independent Test**: Real temporary journal and installed event-read command
with duplicate/conflicting identities, two targets, pruning and a missing store.

**Acceptance Scenarios**:

1. **Given** accepted observations from two targets/runs, **When** a reader
   advances its cursor, **Then** each event retains exact source identity and
   order within its source; equal local node/attempt names never collide.
2. **Given** retried ingestion with the same id, **When** content is identical
   or conflicts, **Then** identical content is idempotent and conflicting
   content is refused/reported without overwriting the original.
3. **Given** retention pressure, a stale cursor, malformed input or a lost
   producer, **When** the consumer reads, **Then** bounds and explicit gaps/
   coverage are visible; no gap becomes healthy silence or a terminal claim.
4. **Given** an absent or legacy runtime and an installed CLI outside the
   checkout, **When** events are queried, **Then** the operation is bounded,
   read-only and honest about capability without creating/migrating a store,
   calling a provider or disclosing protected content.

### User Story 2 - Codex turn and tool metadata arrives without whole-file polling (Priority: P1)

As an operator, I receive qualified Codex turn/tool observations attributable
to the actual invocation while the agent is running.

**Independent Test**: Drive the real Codex adapter with a disposable stub event
producer, then compare the bounded reader with native structured fixture
boundaries after final drain.

**Acceptance Scenarios**:

1. **Given** a supported structured Codex source, **When** turns/tools start,
   end or fail, **Then** allowlisted observations preserve native identity,
   owning invocation and source offset without equating a tool item to a
   controllable operating-system process.
2. **Given** a growing stream, **When** monitoring advances, **Then** it reads
   only bounded new bytes, retains bounded state and consumes terminal evidence
   once; it never restarts parsing from byte zero on every heartbeat.
3. **Given** partial lines, rotation/truncation, unknown events, duplicates or
   malformed/oversized records, **When** capture continues, **Then** it reports
   coverage/gaps, rejects cross-invocation evidence and preserves heartbeat,
   final evidence, cancellation and salvage.
4. **Given** no live-capture policy or unsupported source capability, **When**
   an attempt runs, **Then** legacy behavior is preserved or support is reported
   unavailable; absence of a qualified event never proves a wedge.

### User Story 3 - Claude turn hooks provide bounded observation only (Priority: P1)

As an operator, I receive qualified Claude turn/tool evidence through a
factory-owned collector without importing personal hooks or granting them
control of the attempt.

**Independent Test**: Actual owned-home seeding and Linux sandbox/process path
with disposable Claude hook fixtures, followed by later supported-version
qualification rather than treating help output as proof.

**Acceptance Scenarios**:

1. **Given** a qualified Claude version and owned node home, **When** documented
   turn/tool completion or failure hooks fire, **Then** the bounded collector
   records attributable allowlisted observations and returns no model context,
   continuation instruction, decision or blocking response.
2. **Given** interruption, API failure, delayed transcript flush or a cancelled
   hook, **When** final evidence is reconciled, **Then** missing support stays
   explicit; Stop is never relabeled as all background work or epic completion.
3. **Given** concurrent/oversized hook input or a stuck collector, **When**
   collection is attempted, **Then** process, input, time and owned-directory
   bounds hold; teardown contains descendants and preserves attempt work.
4. **Given** malicious source fields, personal hook configuration or attempted
   inclusion of node-home artifacts in a commit, **When** capture and boundary
   checks run, **Then** protected content and arbitrary listeners are excluded,
   and the existing ephemeral-home diff refusal remains effective.

## Functional Requirements

- **FR-001**: Event identity, schema, source sequence and cursor semantics MUST be stable, attributable and duplicate-safe.
- **FR-002**: Capture, journal reads and retention MUST be bounded, with explicit gaps, conflict and unavailable states.
- **FR-003**: Installed runtime/CLI support MUST resolve explicit target identity and expose source/delivery health without a new scheduler.
- **FR-004**: Codex live metadata MUST be incremental, bounded and separate from existing final-evidence semantics.
- **FR-005**: Claude capture MUST be qualified, owned, bounded and observational, retaining unsupported/gap states.

## Work Graph

```yaml
US1:
  depends_on: []
  implements:
  - FR-001
  - FR-002
  - FR-003
US2:
  depends_on: []
  depends_on_merged:
  - US1
  implements:
  - FR-004
US3:
  depends_on: []
  depends_on_merged:
  - US2
  implements:
  - FR-005
```

## Boundaries and qualification

Keep unrelated work, installed configuration, frozen factory routes, legacy
histories and existing quality checks intact. Consumer wiring and new-policy
activation remain assigned to their named owning stories; no foundation package
may report a downstream feature active. Production changes are factory tasks,
not authority for the refinement session to modify live services.
