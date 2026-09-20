---
state: ready
depends_on_landed:
- 206-native-session-ownership-consumes-terminal-results-once
- 205-operator-context-and-memory-retain-scope-and-provenance
- 203-batch-controls-use-one-service-in-cli-and-lan
---

# Native bindings, memory pause and delegation

## Outcome and scope

This implementation spec delivers **native bindings, memory pause and delegation** within the
operator-focused 0.7 release. Its assigned stories and acceptance scenarios
below are the complete implementation scope for this package.

The [release allocation](../../docs/operator-release-2026-09-19/story-allocation.md)
records every original story and its current owner. Shared interface producers
must land before their consumers; a planned interface is not an implemented
capability. Preserve the accepted behavior, quality gates and activation
boundaries in the [integration review](../../docs/operator-release-2026-09-19/integration-review.md).

The [accepted feature outcomes and exclusions](../../docs/operator-release-2026-09-19/feature-boundaries.md)
apply to these assigned slices (feature 192). Read them with this trio;
end-to-end release outcomes do not widen this package's story assignment.

## User Scenarios & Testing

### User Story 4 - Codex launches with current context and exact native identity (Priority: P1)

As an operator, I use the official Codex terminal client with current project
facts and recoverable visible history.

**Independent Test**: Native binding with documented hook fixtures and owned
process transport, followed by separately authorized real-version qualification.

**Acceptance Scenarios**:

1. **Given** a selected project and supported Codex binding, **When** a session
   opens, **Then** the compact brief separates current facts, remembered context,
   capability evidence and current authority, with unavailable facts labelled.
2. **Given** an existing native session or a new session, **When** it resumes/
   starts, **Then** the exact id is persisted and scoped; global last-session
   selection and control of an unrelated TUI are never used.
3. **Given** user/assistant visible messages, compaction, interruption or
   source rotation, **When** capture advances, **Then** qualified incremental
   parsing retains visible history and explicit gaps without hidden reasoning
   or full-transcript rereads per turn.
4. **Given** unsupported hooks/transcript version, a session identity mismatch
   or pending pause, **When** the binding is requested, **Then** support is
   refused/reported precisely and no prompt advice substitutes for enforced
   ownership or pause.

### User Story 5 - Claude provides the same contract through its actual native binding (Priority: P1)

As an operator, choosing Claude changes the official client, not context scope,
history, authority or work-preservation guarantees.

**Independent Test**: Claude-specific native hook/session fixtures and real
owned-home/terminal path, with later actual-version qualification.

**Acceptance Scenarios**:

1. **Given** supported Claude configuration, **When** the native session
   starts/resumes, **Then** it receives the same scoped brief and exact native
   identity without pretending print-mode JSON is an interactive TUI.
2. **Given** prompt/response hooks and delayed transcript flush, **When**
   history is captured, **Then** visible message coverage and gaps are honest,
   duplicate hooks are harmless and Stop does not mean all background work ended.
3. **Given** disconnect/reconnect and owned stop, **When** the binding is
   exercised, **Then** the same work survives/reattaches and scoped teardown
   preserves it without importing unrelated personal hook configuration.
4. **Given** unqualified version/capability or a durable pause, **When** launch/
   continuation is attempted, **Then** behavior is refused or held explicitly;
   another provider's session id and paid credentials are not substituted.

### User Story 6 - Memory failure pauses the work and offers a grounded decision (Priority: P1)

As an operator, I learn what context failed and whether continuing is sensible
before the operator agent stops and waits for my answer.

**Independent Test**: Actual owner, both native bindings and memory adapter
with an outage during two different tasks, delegates and an in-doubt effect.

**Acceptance Scenarios**:

1. **Given** Hindsight failure during current work, **When** it is detected,
   **Then** one prominent report identifies affected context, available local/
   live evidence and a task-specific recommendation, then all operator-agent
   work is paused.
2. **Given** ongoing delegated work or an uncertain effect, **When** the pause
   is enforced, **Then** owned execution is preserved/fenced, no new task or
   model turn starts and uncertain effects are reconciled rather than repeated.
3. **Given** service recovery, reconnect, host restart or provider change,
   **When** the session is inspected, **Then** the same unresolved pause remains;
   separate approved factory work and urgent factory decisions still proceed.
4. **Given** a bound operator reply or duplicate/stale reply, **When**
   continuation is considered, **Then** current authority and acknowledged
   context limits are checked once; a response cannot clear another hold or
   grant blanket permission for future outages.

### User Story 7 - Delegation carries bounded research authority and returns evidence (Priority: P1)

As an operator, the operator agent can delegate research, refinement or review
without turning those helpers into uncontrolled production implementers.

**Independent Test**: Actual owned child-task service with fake native clients,
isolated planning workspaces and conflicting/duplicate results.

**Acceptance Scenarios**:

1. **Given** an authorized research/refinement/review task, **When** delegation
   starts, **Then** its purpose, scope, inputs, capability/route and parent work
   generation are explicit and bounded; it receives no production-build grant.
2. **Given** useful returned artifacts, **When** they are accepted, **Then**
   source/revision/provenance and unresolved questions are visible, and duplicate
   completion cannot apply a result twice.
3. **Given** concurrent delegated edits, forbidden production writes or a
   request to publish/dispatch, **When** the boundary is exercised, **Then**
   isolation prevents collateral edits and ungranted effects; unresolved product
   choices still reach the operator.
4. **Given** parent pause/stop, terminal closure or a child crash,
   **When** ownership is reconciled, **Then** closure alone does not stop
   authorized work, while an actual pause/stop propagates and preserves child
   work with one observable outcome.

### User Story 8 - Installed local and remote clients receive one coherent contract (Priority: P1)

As an operator, one packaged launcher works on the selected local or remote
factory with the same terminology, capabilities and retained context.

**Independent Test**: Built wheel/rebuilt sdist temporary installs, local and
fake-SSH host boundaries, exact native-session reconnect and protected-config
collision checks; later real-host/client acceptance matrix.

**Acceptance Scenarios**:

1. **Given** an installed package outside the checkout, **When** the launch/
   attach/history/pause commands and skill are invoked, **Then** all resources
   resolve and user-owned settings/authentication remain intact.
2. **Given** an explicitly selected remote factory, **When** the client
   connects/reconnects, **Then** host identity and current remote bindings are
   verified; no local cwd/store assumption or new public server is introduced.
3. **Given** available or unavailable tools, browser, delegation and artifact
   bindings, **When** the operator agent forms its brief, **Then** supported
   capability evidence is explicit; skill metadata and this desktop task's
   tools are not treated as shipped capabilities.
4. **Given** the old157/162 memory/capability wording and the new implementation,
   **When** documentation is installed/read, **Then** it consistently says
   Operator agent and reflects actual supported behavior without rewriting
   immutable decisions or expanding factory implementation authority.

## Functional Requirements

- **FR-004**: Codex native launch/history/control MUST use qualified exact identity and current scoped context.
- **FR-005**: Claude native launch/history/control MUST satisfy the same contract through its own qualified interface.
- **FR-006**: Memory failure MUST report task-specific feasibility and durably pause all operator-agent work until a valid reply.
- **FR-007**: Delegation MUST be bounded to authorized research/refinement/review with preserved artifacts and parent holds.
- **FR-008**: Installed local/remote launch and documentation MUST expose actual capabilities, use accepted terminology and preserve user configuration.

## Work Graph

```yaml
US4:
  depends_on: []
  implements:
  - FR-004
US5:
  depends_on: []
  implements:
  - FR-005
US6:
  depends_on: []
  depends_on_merged:
  - US4
  - US5
  implements:
  - FR-006
US7:
  depends_on: []
  depends_on_merged:
  - US6
  implements:
  - FR-007
US8:
  depends_on: []
  depends_on_merged:
  - US7
  implements:
  - FR-008
```

## Boundaries and qualification

Keep unrelated work, installed configuration, frozen factory routes, legacy
histories and existing quality checks intact. Consumer wiring and new-policy
activation remain assigned to their named owning stories; no foundation package
may report a downstream feature active. Production changes are factory tasks,
not authority for the refinement session to modify live services.
