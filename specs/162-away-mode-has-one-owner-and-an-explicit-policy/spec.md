---
state: ready
depends_on_landed:
- 195-a-launch-proves-its-runtime-policy-and-capabilities
- 202-batch-records-and-quiet-observation-have-durable-identity
---

# Host ownership and batch lifecycle

## Outcome and scope

This implementation spec delivers **host ownership and batch lifecycle** within the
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

### User Story 3 - One host owner survives client closure and worker restart (Priority: P1)

As an operator, I can attach either supported client to the same host owner
without making an open chat window the prerequisite for continued supervision.

**Independent Test**: Construct the production worker registration and exercise
the host workflow with time-skipping, duplicate starts, client detachment,
continue-as-new and wrong-host activities.

**Acceptance Scenarios**:

1. **Given** concurrent client starts on one factory host, **When** both request
   attachment, **Then** one durable host owner is selected and both receive its
   identity; a second client cannot steal ownership or create a second executor.
2. **Given** a client closes or the host worker restarts, **When** the compatible
   worker returns, **Then** monitoring resumes from durable state with pending
   decisions, action fences and admitted work intact; no client wakeup is needed.
3. **Given** a wrong-host or incompatible worker, **When** host-bound work would
   execute, **Then** actual host/capability checks refuse before effects and no
   default queue silently moves the batch to another factory.
4. **Given** an in-doubt effect or ownership change, **When** continuation resumes,
   **Then** the journal is reconciled before effects and old owner generations
   cannot act; future wakes after a revoked mandate remain observational.
5. **Given** historical payloads and bounded history rotation, **When** workflows
   replay or continue as new, **Then** legacy semantics remain unchanged and new
   ownership, stop, cursor and pending-effect state survives without loss.

### User Story 6 - Temporal admits only approved batch work (Priority: P1)

As an operator, the approved list controls real epic and story admission, while
normal readiness, dependencies and execution capacity still apply.

**Independent Test**: Exercise the real RoadmapWorkflow dispatch and EpicWorkflow
admission paths with fake activities, competing owners and raced amendments.

**Acceptance Scenarios**:

1. **Given** approved and unapproved ready specs, **When** the roadmap dispatches,
   **Then** only approved eligible specs start, through normal derivation,
   readiness, dependency, capacity and frozen-route checks; no missing dependency
   is automatically added or bypassed.
2. **Given** an explicit add/remove request racing with epic admission,
   **When** the authoritative owner orders them, **Then** either removal wins
   and no epic starts or admission wins and removal refuses as started; a stale
   listing cannot authorize removing running work.
3. **Given** an existing unscoped legacy scheduler or overlapping spec ownership, **When** batch ownership is requested, **Then** conflict is reported
   without silently stopping, adopting or duplicating an owner; disjoint batches
   on the same project may share its one roadmap with separate authority.
4. **Given** batch revision changes or continue-as-new, **When** dispatch resumes,
   **Then** the exact selected set, admitted epics/nodes and prior outcomes remain
   known, and amendments do not invalidate unrelated running-work authority.
5. **Given** a selected spec changes after approval, **When** it reaches dispatch,
   **Then** compare the approved judgeable scope and refuse unapproved material
   changes with their reason; a changed timestamp alone is not an amendment.

### User Story 4 - Explicit stop preserves work and reports incomplete stopping (Priority: P1)

As an operator, stopping a batch stops its owned work without discarding it or
pretending a remote execution or queued merge has already stopped.

**Independent Test**: Actual interpreter cancellation/landing paths, fake queue
responses and retained work fixtures cover stop races and preservation.

**Acceptance Scenarios**:

1. **Given** running agents, reviews or recovery actions in a named batch,
   **When** explicit stop is accepted, **Then** revoke new/continuing authority,
   safely stop its owned execution and preserve useful committed, uncommitted
   and untracked work; unrelated batches and interactive sessions keep running.
2. **Given** an unreachable host, incomplete preservation or an unfenced action,
   **When** stop is queried after restart, **Then** show accepted but incomplete
   stopping with exact outstanding effects, retaining the only useful copy;
   never manufacture a successful stop or relaunch the action.
3. **Given** a queued landing races with stop, **When** withdrawal is reconciled,
   **Then** record actual cancellation, uncertainty or a completed merge honestly;
   a failed withdrawal cannot appear stopped and a completed merge is not
   automatically reversed.
4. **Given** a duplicate stop, late PASS or stale decision reply, **When** it
   arrives, **Then** no second stop effect or new work is authorized under the
   revoked mandate and the preserved outcome remains visible.

### User Story 7 - A deadline drains admitted stories without admitting more (Priority: P1)

As an operator, an optional deadline limits new work while letting stories
already running finish under their existing rules.

**Independent Test**: Time-skipping production scheduler tests cover admission
races, paused review, dependencies, restart and stop during draining.

**Acceptance Scenarios**:

1. **Given** an optional deadline and concurrent admission, **When** it is
   reached, **Then** the durable authoritative ordering fixes the admitted set;
   no later story starts, including dependents inside an already-running epic.
2. **Given** an admitted story awaiting review or recovery, **When** the batch
   enters drain, **Then** it retains existing bounded continuation and any
   required operator reply, without extra attempts or automatic answers.
3. **Given** restart or a membership amendment after expiry, **When** the batch
   is evaluated, **Then** admission stays closed, the same drain set remains
   authoritative and unstarted work is recorded as remainder rather than done.
4. **Given** explicit stop during drain or natural completion, **When** the
   transition occurs, **Then** explicit stop invokes safe stopping; normal
   completed status requires the approved work's actual landings and required
   attestation evidence, not merely an empty running list.

### User Story 10 - Fresh approval resumes the same batch's preserved remainder (Priority: P1)

As an operator, I can continue stopped or expired work without losing its batch
history, repeating completed work or resetting previously consumed allowances.

**Independent Test**: The actual owner/interpreter continuation path restores
temporary retained work and candidate/history fixtures across duplicate approval,
closed-epic, stale-base and still-unresolved effect cases.

**Acceptance Scenarios**:

1. **Given** a stopped or expired batch with preserved remainder, **When** the
   operator explicitly resumes its current scope, **Then** the same batch gains
   a new mandate generation with the requested optional deadline, retains prior
   outcomes and continues only work not already completed.
2. **Given** consumed coding/recovery allowances and pending decisions, **When**
   the remaining work resumes, **Then** the same approved work retains those
   counts and holds; a new run or native session cannot replenish grants or
   silently answer a paused review/recovery decision.
3. **Given** incomplete stopping, a missing snapshot or changed verification
   inputs, **When** resume is requested, **Then** reconcile the old execution
   fence and preserved-work provenance first, refresh affected evidence and
   refuse an unprovable continuation without discarding or rebuilding the only
   useful copy merely to bypass the refusal.
4. **Given** two resume requests, a stale scope revision or a concurrent stop,
   **When** the owner orders them, **Then** one current authority transition
   wins, old replies cannot act under it and actual closed epic histories remain
   immutable with any new continuation linked to their retained work/evidence.

## Functional Requirements

- **FR-007**: One host owner MUST survive client closure and compatible worker restart with exact host routing.
- **FR-008**: New owner behavior MUST preserve legacy replay and bounded durable continuation.
- **FR-009**: Only explicitly selected eligible specs/stories MUST be admitted through Temporal's existing scheduler.
- **FR-010**: Amendments MUST serialize against admission and MUST NOT remove started specs or reset running authority.
- **FR-011**: Explicit stop MUST revoke continuation, safely stop owned execution and preserve useful work.
- **FR-012**: Stop outcomes MUST distinguish confirmed completion, unresolved effects and completed merge races.
- **FR-013**: Deadline expiry MUST close story admission and preserve existing authority only for the admitted set.
- **FR-014**: Drain/completion MUST preserve holds and remainder and require actual landing/attestation evidence.
- **FR-019**: Resume MUST retain the same batch/history and require fresh explicit authority for the preserved remainder.
- **FR-020**: Resume MUST reconcile prior effects, evidence and consumed grants without rewriting closed histories or clearing separate holds.

## Work Graph

```yaml
US3:
  depends_on: []
  implements:
  - FR-007
  - FR-008
US6:
  depends_on: []
  depends_on_merged:
  - US3
  implements:
  - FR-009
  - FR-010
US4:
  depends_on: []
  depends_on_merged:
  - US6
  implements:
  - FR-011
  - FR-012
US7:
  depends_on: []
  depends_on_merged:
  - US4
  implements:
  - FR-013
  - FR-014
US10:
  depends_on: []
  depends_on_merged:
  - US7
  implements:
  - FR-019
  - FR-020
```

## Boundaries and qualification

Keep unrelated work, installed configuration, frozen factory routes, legacy
histories and existing quality checks intact. Consumer wiring and new-policy
activation remain assigned to their named owning stories; no foundation package
may report a downstream feature active. Production changes are factory tasks,
not authority for the refinement session to modify live services.
