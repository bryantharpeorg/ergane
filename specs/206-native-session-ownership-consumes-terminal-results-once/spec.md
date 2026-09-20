---
state: ready
depends_on_landed:
- 124-the-factory-emits-what-it-just-did
- 205-operator-context-and-memory-retain-scope-and-provenance
---

# Native owner and terminal results

## Outcome and scope

This implementation spec delivers **native owner and terminal results** within the
operator-focused 0.7 release. Its assigned stories and acceptance scenarios
below are the complete implementation scope for this package.

The [release allocation](../../docs/operator-release-2026-09-19/story-allocation.md)
records every original story and its current owner. Shared interface producers
must land before their consumers; a planned interface is not an implemented
capability. Preserve the accepted behavior, quality gates and activation
boundaries in the [integration review](../../docs/operator-release-2026-09-19/integration-review.md).

The [accepted feature outcomes and exclusions](../../docs/operator-release-2026-09-19/feature-boundaries.md)
apply to these assigned slices (feature 192, 193). Read them with this trio;
end-to-end release outcomes do not widen this package's story assignment.

## User Scenarios & Testing

### User Story 1 - The host owns the native session independently of its terminal (Priority: P1)

As an operator, closing my terminal does not abandon authorized research or
refinement, and reconnecting does not create a second agent.

**Independent Test**: Real host session owner and terminal attachment using
disposable native-process stubs, competing attachments and owner restart.

**Acceptance Scenarios**:

1. **Given** an authorized session launch, **When** the host starts it,
   **Then** one recorded owner holds the native process, project, work generation
   and authority; the terminal is only an attachment.
2. **Given** terminal/transport closure during authorized work, **When** it
   disconnects, **Then** work continues within the same scope and history remains
   captured; no batch or agent stop is inferred.
3. **Given** reconnect or two attachments, **When** they target the session,
   **Then** the exact existing native process/session is used with one input
   writer, no replayed keystrokes and no competing supervisor.
4. **Given** owner/host restart or uncertain process identity, **When** ownership
   is reconciled, **Then** a live qualified owner is reattached or preserved work
   is resumed only after confirmed old stop; PID reuse never causes adoption or
   a second execution.
5. **Given** a scoped stop/pause request, **When** the qualified owner acts,
   **Then** it preserves owned work, fences only its execution and reports
   actual stopped versus uncertain outcome without killing unrelated work.

### User Story 2 - An owned completed operation is consumed once (Priority: P1)

As an operator, work moves on from a completed owned operation instead of
repeatedly asking the same terminal handle for a result.

**Independent Test**: Actual supervisor/operator agent owned-operation caller with
disposable processes and repeated terminal notification, asserting wait calls
and continuation effects by handle generation.

**Acceptance Scenarios**:

1. **Given** an owned operation with a terminal outcome, **When** its result is
   delivered, **Then** the owning continuation receives that exact outcome
   once and no further wait is scheduled for that handle generation.
2. **Given** duplicate completion, a reused handle or a restarted owner,
   **When** consumption resumes, **Then** identity/generation and durable receipt
   prevent duplicate continuation or reuse of another operation's result.
3. **Given** a lost completion message and currently authoritative terminal
   state, **When** bounded reconciliation runs, **Then** it consumes the result
   once while preserving failure output, cancellation or timeout status.
4. **Given** a provider-native item without a qualified control handle,
   **When** it is observed, **Then** it remains evidence only; the system does
   not invent a PID, stop authority or control capability.

## Functional Requirements

- **FR-001**: Host-owned sessions MUST outlive terminal attachment and prevent competing native execution.
- **FR-002**: Owned terminal-result consumption MUST be generation-bound, once-only and reconciled before repeating effects.

## Work Graph

```yaml
US1:
  depends_on: []
  implements:
  - FR-001
US2:
  depends_on: []
  depends_on_merged:
  - US1
  implements:
  - FR-002
```

## Boundaries and qualification

Keep unrelated work, installed configuration, frozen factory routes, legacy
histories and existing quality checks intact. Consumer wiring and new-policy
activation remain assigned to their named owning stories; no foundation package
may report a downstream feature active. Production changes are factory tasks,
not authority for the refinement session to modify live services.
