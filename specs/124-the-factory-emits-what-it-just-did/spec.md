---
state: ready
depends_on_landed:
- 162-away-mode-has-one-owner-and-an-explicit-policy
- 204-bounded-native-events-have-one-journal
---

# Workflow events and isolated webhooks

## Outcome and scope

This implementation spec delivers **workflow events and isolated webhooks** within the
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

### User Story 4 - Actual factory transitions reach the live journal before completion (Priority: P1)

As an operator, I can observe an epic's current transitions while it runs and
reconcile missed observations against authoritative state.

**Independent Test**: Real EpicWorkflow under Temporal time-skipping and replay,
with journal activity effects replaced only at the storage boundary, compared
with status, verification and launch receipts.

**Acceptance Scenarios**:

1. **Given** an opted-in epic, **When** dispatch, agent, gate, judge, decision,
   landing and terminal paths execute, **Then** the published state observations
   match actual owning records and arrive before epic termination where the
   operation remains active long enough for the bounded flush.
2. **Given** replay, activity redelivery, early refusal, cancellation or restart,
   **When** events are captured, **Then** logical ids remain stable and attempted
   starts are not mislabeled as physical starts; exceptional terminal paths
   retain their actual outcome.
3. **Given** capture storage failure or overflow, **When** the producer cannot
   retain an observation, **Then** it records degraded coverage/gap evidence and
   continues bounded operation; the supervisor reconciles authoritative state
   and does not infer success, health or a new action from the gap.
4. **Given** all four combinations of legacy bundle export and live capture,
   **When** the epic runs or old history replays, **Then** each configured
   surface works independently and legacy outcomes/history compatibility are
   preserved without I/O or nondeterministic clocks inside workflow code.

### User Story 3 - A declared webhook receives events without controlling the attempt (Priority: P1)

As an operator, I receive lifecycle events at an explicitly registered endpoint
while its outage, response or slowness cannot spend attempts or direct work.

**Independent Test**: Disposable slow/error/ack-loss HTTP peers and the actual
delivery activity, with concurrent attempt/heartbeat and installed status reads.

**Acceptance Scenarios**:

1. **Given** a validated webhook registration, **When** matching journal
   entries arrive, **Then** isolated bounded delivery sends the versioned
   allowlisted envelope with stable event id, listener revision and a retrievable
   delivery receipt; absent registrations create no network traffic.
2. **Given** lost acknowledgements, worker restart or HTTP failure, **When**
   delivery is retried within its declared bound, **Then** repeated physical
   requests retain the same event id, uncertain delivery stays visible and
   exhausted delivery does not delete the event or silently disable the listener.
3. **Given** a hung/flooding destination, full outbox or one failing listener,
   **When** work continues, **Then** concurrency, bytes, timeout and queue
   bounds hold; other listeners, agent heartbeat, gates, review and salvage
   continue without a listener-induced failure or consumed coding attempt.
4. **Given** a response containing commands, permission or a fake PASS, **When**
   it is received, **Then** no orchestration effect follows; secrets and raw
   reasoning/transcripts stay absent from payloads, receipts and errors.
5. **Given** an endpoint/configuration change or a local-command registration,
   **When** the registry is loaded or delivery status queried, **Then** revision
   changes are explicit, stale secrets are not reused, unsupported executable
   fields are refused and status shows lag/failures/gaps from the selected runtime.

## Functional Requirements

- **FR-006**: Live factory events MUST reflect actual owners, preserve replay compatibility and operate independently of retrospective export.
- **FR-004**: Registered webhook delivery MUST be isolated, bounded and observable with honest at-least-once uncertainty.
- **FR-005**: Event payloads/responses MUST confer no authority and exclude protected content; executable listener registrations MUST be refused.
- **FR-008**: Installed runtime/CLI support MUST resolve explicit target identity and expose source/delivery health without a new scheduler.

## Work Graph

```yaml
US4:
  depends_on: []
  implements:
  - FR-006
US3:
  depends_on: []
  depends_on_merged:
  - US4
  implements:
  - FR-004
  - FR-005
  - FR-008
```

## Boundaries and qualification

Keep unrelated work, installed configuration, frozen factory routes, legacy
histories and existing quality checks intact. Consumer wiring and new-policy
activation remain assigned to their named owning stories; no foundation package
may report a downstream feature active. Production changes are factory tasks,
not authority for the refinement session to modify live services.
