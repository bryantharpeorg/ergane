---
state: landed
depends_on_landed:
- 201-runtime-bindings-and-readiness-evidence-are-reusable
---

# Batch records and quiet observation

## Outcome and scope

This implementation spec delivers **batch records and quiet observation** within the
operator-focused 0.7 release. Its assigned stories and acceptance scenarios
below are the complete implementation scope for this package.

The [release allocation](../../docs/operator-release-2026-09-19/story-allocation.md)
records every original story and its current owner. Shared interface producers
must land before their consumers; a planned interface is not an implemented
capability. Preserve the accepted behavior, quality gates and activation
boundaries in the [integration review](../../docs/operator-release-2026-09-19/integration-review.md).

The [accepted feature outcomes and exclusions](../../docs/operator-release-2026-09-19/feature-boundaries.md)
apply to these assigned slices (feature 162). Read them with this trio;
end-to-end release outcomes do not widen this package's story assignment.

## User Scenarios & Testing

### User Story 1 - An approved batch has exact durable scope (Priority: P1)

As an operator, I approve named specs on one project/host without granting every
ready spec permission or requiring an arbitrary end time.

**Independent Test**: Pure policy and temporary-store tests cover explicit scope,
history, duplicates, revisions and hostile/ambiguous input without a live service.

**Acceptance Scenarios**:

1. **Given** an explicit approved spec selection and one project/host,
   **When** a batch is recorded, **Then** its identity, target, approved revisions,
   mandate, policy and optional deadline are durable; an absent deadline is valid
   and omitted or other ready specs remain outside the selection.
2. **Given** repeated creation or a stale/conflicting membership amendment,
   **When** it is submitted, **Then** one logical accepted request is recorded,
   conflicts refuse visibly and no accepted revision is silently overwritten;
   adding work cannot reset running-work identity or recovery history.
3. **Given** several batches or unavailable current state, **When** history is
   read, **Then** prior membership, outcomes and unstarted remainder remain
   attributable to each batch; unavailable live readings remain unavailable and
   inspection creates no store, new mandate or execution.
4. **Given** cross-host/project scope or an unsupported action, **When** authority
   is validated, **Then** it refuses with a bounded reason and does not treat
   prose, a memory record or a client attachment as permission.

### User Story 2 - Continuation effects have one durable intent and outcome (Priority: P1)

As an operator, a restart or lost acknowledgement does not cause an action to be
performed twice or silently lose its uncertain outcome.

**Independent Test**: An actual temporary journal and fake external effect
exercise every crash point, identity conflict, stale owner and read-only access.

**Acceptance Scenarios**:

1. **Given** an authorized typed action, **When** execution is attempted,
   **Then** an exact target/mandate/work-generation intent is durable first;
   result and evidence append afterward under the same stable effect identity.
2. **Given** a crash after an external effect or an acknowledgement loss,
   **When** the owner recovers, **Then** it reconciles the owning system before
   any second effect; an unprovable outcome stays in doubt and cannot be retried
   under a new id just because a client or provider changed.
3. **Given** duplicates, colliding local ids, stale authority or a denied action,
   **When** the journal/executor handles them, **Then** the existing outcome is
   returned or the request refuses without another effect or widened authority.
4. **Given** an observer or journal failure, **When** status is requested,
   **Then** the missing evidence is explicit, existing work/evidence is preserved
   and no synthetic success or zero usage is recorded.

### User Story 3 - Unchanged waiting stays quiet (Priority: P1)

As an operator, stable waits consume bounded deterministic monitoring and I hear
about a meaningful change or required decision once.

**Independent Test**: The real projection/watch consumer replays a 138-minute
unchanged wait, changing facts, delivery failures and cursor gaps with fake time.

**Acceptance Scenarios**:

1. **Given** unchanged non-actionable observations, **When** monitoring repeats,
   **Then** no model interpretation, notification or rewritten monitor is
   scheduled; only bounded health/cursor state changes.
2. **Given** a changed decision, urgency, failure or completion, **When** it is
   observed, **Then** one logical redacted event carries current evidence and
   a stable identity; duplicates do not schedule repeated interpretations.
3. **Given** a lost event, rotated source, restart or partial observation,
   **When** bounded reconciliation runs, **Then** it recovers available facts
   without scanning an unbounded transcript, fabricating progress or treating a
   source gap as a successful completion.
4. **Given** notification delivery fails or all operator providers are unavailable,
   **When** monitoring continues, **Then** deterministic observations remain
   available, delivery state stays honest and unavailable interpretation does
   not grant a substitute action or paid fallback.

## Functional Requirements

- **FR-001**: Batch scope MUST bind one project/host and explicit approved spec revisions with an optional deadline.
- **FR-002**: Batch records and history MUST preserve revisions, remainder and unavailable evidence without writes during reads.
- **FR-003**: Effects MUST use durable exact intent, current authority and guarded outcome recording.
- **FR-004**: Unknown effects MUST be reconciled before retry; duplicate or stale requests MUST NOT widen authority.
- **FR-005**: Unchanged waiting MUST use bounded deterministic observations without model turns or notifications.
- **FR-006**: Meaningful transitions MUST retain deduplicated evidence and honest gap/delivery status.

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
US3:
  depends_on: []
  depends_on_merged:
  - US2
  implements:
  - FR-005
  - FR-006
```

## Boundaries and qualification

Keep unrelated work, installed configuration, frozen factory routes, legacy
histories and existing quality checks intact. Consumer wiring and new-policy
activation remain assigned to their named owning stories; no foundation package
may report a downstream feature active. Production changes are factory tasks,
not authority for the refinement session to modify live services.
