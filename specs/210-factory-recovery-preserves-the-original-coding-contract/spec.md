---
state: ready
depends_on_landed:
- 124-the-factory-emits-what-it-just-did
- 208-recovery-policy-and-shared-holds-preserve-authority
---

# Preserved factory-agent recovery

## Outcome and scope

This implementation spec delivers **preserved factory-agent recovery** within the
operator-focused 0.7 release. Its assigned stories and acceptance scenarios
below are the complete implementation scope for this package.

The [release allocation](../../docs/operator-release-2026-09-19/story-allocation.md)
records every original story and its current owner. Shared interface producers
must land before their consumers; a planned interface is not an implemented
capability. Preserve the accepted behavior, quality gates and activation
boundaries in the [integration review](../../docs/operator-release-2026-09-19/integration-review.md).

The [accepted feature outcomes and exclusions](../../docs/operator-release-2026-09-19/feature-boundaries.md)
apply to these assigned slices (feature 196). Read them with this trio;
end-to-end release outcomes do not widen this package's story assignment.

## User Scenarios & Testing

### User Story 1 - Factory-agent recovery preserves work and the original coding contract (Priority: P1)

As an operator, a confirmed broken factory execution can restart in isolation
without discarding edits, granting extra coding budget or changing its route.

**Independent Test**: Actual EpicWorkflow/agent activity/adapter/worktree path
with disposable agents, tracked/untracked edits and failures at each stop/start
receipt boundary.

**Acceptance Scenarios**:

1. **Given** an authorized qualified factory recovery, **When** it runs,
   **Then** owned execution is stopped/proven fenced, tracked and untracked work
   is durably preserved and a new physical invocation resumes the same scoped
   coding work with its frozen route and original time/budget limits.
2. **Given** partial salvage, unproved stop or a lost launch acknowledgement,
   **When** recovery is reconciled, **Then** the outcome stays held/in doubt and
   no duplicate process, cleanup or fabricated successful recovery occurs.
3. **Given** a restarted agent repeats the cause or the remedy itself fails,
   **When** current evidence returns, **Then** exactly one failed recovery is
   charged to that cause; a successful restart alone cannot reset the count.
4. **Given** a confirmed temporary start failure, **When** retries continue,
   **Then** the original five-minute startup clock persists without spending
   recovery failures; expiry asks and preserves work without a fresh quiet window.
5. **Given** unrelated work, an explicit stop or a deadline-expired batch,
   **When** recovery competes with admission, **Then** other eligible work is
   unaffected, revoked work cannot restart and only already-admitted stories
   may continue under deadline drain.

## Functional Requirements

- **FR-001**: Factory recovery MUST prove preservation/fencing and retain original coding route, budget and authority.

## Work Graph

```yaml
US1:
  depends_on: []
  implements:
  - FR-001
```

## Boundaries and qualification

Keep unrelated work, installed configuration, frozen factory routes, legacy
histories and existing quality checks intact. Consumer wiring and new-policy
activation remain assigned to their named owning stories; no foundation package
may report a downstream feature active. Production changes are factory tasks,
not authority for the refinement session to modify live services.
