---
state: ready
depends_on_landed:
- 162-away-mode-has-one-owner-and-an-explicit-policy
- 198-refinement-reconciles-instructions-tests-and-shared-ownership
---

# CLI and LAN batch controls

## Outcome and scope

This implementation spec delivers **cli and lan batch controls** within the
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

### User Story 1 - CLI controls and packaged skills use the same batch owner (Priority: P1)

As an operator, I can start, inspect, amend and stop batches, see earlier batches
and reconnect without remembering client-specific scheduling tools.

**Independent Test**: Invoke the real CLI parser/handlers against fake owner
transport and a built package installed into a temporary environment.

**Acceptance Scenarios**:

1. **Given** explicit batch commands from either supported client,
   **When** start/status/list/amend/stop/resume executes, **Then** both reach the same
   guarded service and show exact batch/project/host, authority and outcome;
   status/history reads cannot create or resume work.
2. **Given** stop versus deadline drain, missing transport or stale revision,
   **When** text/JSON output is rendered, **Then** it distinguishes accepted from
   completed, names the unresolved condition and supplies current decision ids
   without claiming that a rendered definition or sent request executed.
3. **Given** installed operator skills, **When** away mode is invoked,
   **Then** it attaches to or explicitly creates approved host-owned work through
   the common CLI; it no longer depends on invented universal wakeup tools,
   changes a held decision or requires a deadline.
4. **Given** a freshly built wheel/sdist and compatible temporary installation,
   **When** commands and skill inventory are checked, **Then** required files
   and entry points resolve without source-tree imports; historical CLI behavior
   remains covered and no live automation, deployment or batch is created.

### User Story 2 - The ordinary LAN page uses the CLI's guarded controls (Priority: P1)

As an operator on my phone or desktop browser, I can inspect and control batches
and answer their decisions through the same authority as the CLI.

**Independent Test**: Launch the packaged server on a disposable local socket and
exercise real HTTP requests, authentication, forged/stale replies, two clients,
static assets and the shared action service with external transports faked.

**Acceptance Scenarios**:

1. **Given** an authenticated browser session, **When** batches and decisions
   are displayed, **Then** current status, history, pending actions and gaps are
   readable on phone/desktop widths without exposing secrets, private reasoning
   or a custom terminal; unavailable state never appears current.
2. **Given** a start, stop, resume, amendment or decision reply from the page,
   **When** it is submitted, **Then** it uses the same current revision,
   authorization and idempotent action service as CLI; a second browser, stale
   page or repeated click cannot duplicate an effect or revive stopped work.
3. **Given** an unauthenticated, cross-origin, forged, stale or oversized
   request, **When** the server handles it, **Then** it refuses before any
   effect; GET requests are read-only and client-supplied identity never
   substitutes for an authenticated operator.
4. **Given** a built package, server restart or browser closure,
   **When** the page is opened again, **Then** its bundled assets and commands
   work without the source checkout, current owner state is refreshed and
   closing/restarting the page does not stop or recreate a batch.

## Functional Requirements

- **FR-001**: CLI and packaged skills MUST use one guarded owner with accurate status and historical batch access.
- **FR-002**: Packaged commands MUST work independently of the checkout and MUST preserve existing client/legacy behavior.
- **FR-003**: The packaged LAN page MUST expose core batch controls and decisions through the same guarded service as CLI.
- **FR-004**: Browser transport MUST authenticate access, reject forged/stale mutations and remain independent of host continuation.

## Work Graph

```yaml
US1:
  depends_on: []
  implements:
  - FR-001
  - FR-002
US2:
  depends_on: []
  depends_on_merged:
  - US1
  implements:
  - FR-003
  - FR-004
```

## Boundaries and qualification

Keep unrelated work, installed configuration, frozen factory routes, legacy
histories and existing quality checks intact. Consumer wiring and new-policy
activation remain assigned to their named owning stories; no foundation package
may report a downstream feature active. Production changes are factory tasks,
not authority for the refinement session to modify live services.
