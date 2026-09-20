---
state: ready
depends_on_landed:
- 212-operator-provider-eligibility-is-qualified-and-read-only
- 193-a-live-attempt-proves-progress-or-names-its-wait
---

# Provider switching and outage continuity

## Outcome and scope

This implementation spec delivers **provider switching and outage continuity** within the
operator-focused 0.7 release. Its assigned stories and acceptance scenarios
below are the complete implementation scope for this package.

The [release allocation](../../docs/operator-release-2026-09-19/story-allocation.md)
records every original story and its current owner. Shared interface producers
must land before their consumers; a planned interface is not an implemented
capability. Preserve the accepted behavior, quality gates and activation
boundaries in the [integration review](../../docs/operator-release-2026-09-19/integration-review.md).

The [accepted feature outcomes and exclusions](../../docs/operator-release-2026-09-19/feature-boundaries.md)
apply to these assigned slices (feature 197). Read them with this trio;
end-to-end release outcomes do not widen this package's story assignment.

## User Scenarios & Testing

### User Story 2 - One fenced switch restores the same authorized work (Priority: P1)

As an operator, a subscription outage changes the provider without duplicating
work, losing context or altering factory roles.

**Independent Test**: Actual192 owner and162 effect journal with fake native
providers, lost acknowledgements and frozen factory-route controls.

**Acceptance Scenarios**:

1. **Given** confirmed failure and a qualified configured alternative, **When**
   failover runs, **Then** it stops/reconciles the old owned execution before
   starting exactly one fresh provider-native session with the scoped brief and
   retrievable history.
2. **Given** an uncertain prior action or unproved stop, **When** transition is
   requested, **Then** work stays preserved/in doubt and no competing provider
   execution starts.
3. **Given** pending holds, recovery counts, extra coding credit and a batch
   mandate, **When** a switch completes, **Then** their identities and limits
   remain intact and builder/judge routes cannot change.
4. **Given** preferred-provider recovery during a working fallback session,
   **When** availability updates, **Then** no automatic switch-back occurs;
   an explicit switch or new session uses fresh checks and authority.

### User Story 3 - All-provider outage stays quiet and resumes only current authority (Priority: P1)

As an operator, one actionable notice explains lost operator-agent capacity
while deterministic monitoring continues, and work resumes when appropriate
without another routine interruption.

**Independent Test**: Actual host owner with time-skipping, many unchanged
checks, provider recovery, memory/review/recovery holds and stopped mandates.

**Acceptance Scenarios**:

1. **Given** all configured subscriptions unavailable, **When** the state is
   entered and repeatedly checked, **Then** one logical alert records affected
   roles, no model probes or paid fallback occur and available deterministic
   monitoring continues.
2. **Given** a qualified provider becomes usable, **When** the owner reconciles,
   **Then** it automatically resumes only currently authorized work after
   confirming old execution stopped and preserving exact work generation.
3. **Given** memory/review/recovery hold, explicit batch stop or non-admitted
   deadline-expired work, **When** a provider recovers, **Then** that independent
   condition remains blocked and no old reply/mandate is revived.
4. **Given** restart, alternating availability, stale evidence or duplicate
   recovery delivery, **When** checks continue, **Then** bounded backoff and
   durable transition identity prevent switch storms, reset budgets or duplicate
   effects.

### User Story 4 - Installed controls expose provider state and actual outcomes (Priority: P1)

As an operator, I can inspect or explicitly change the operator provider through
the same guarded service and see why a transition succeeded or remains held.

**Independent Test**: Installed CLI and shared ordinary-LAN status projection
against disposable session state and protected native profiles.

**Acceptance Scenarios**:

1. **Given** an active or unavailable session, **When** provider status is read,
   **Then** both surfaces agree on actual provider/route, evidence age,
   transition/hold reason and next check; reads cannot start work.
2. **Given** an explicit operator-provider switch, **When** it is submitted,
   **Then** exact session/revision/idempotency and current authority checks match
   automatic switching, and outcome is recorded without changing builder/judge.
3. **Given** old configuration/history, unqualified client or packaged install,
   **When** the feature loads, **Then** compatibility/unsupported state is honest,
   resources resolve and existing credentials/user configuration remain unchanged.
4. **Given** a later real supported-client qualification, **When** its evidence
   is evaluated, **Then** actual subscription route, owned stop, restored context
   and no paid fallback are proven for the exact version/candidate; synthetic
   tests/help output alone cannot satisfy that release requirement.

## Functional Requirements

- **FR-003**: A switch MUST fence/reconcile prior execution and restore exact scoped work once.
- **FR-004**: Fallback MUST remain sticky and preserve independent authority, limits and frozen factory routes.
- **FR-005**: All-provider outage MUST alert once, monitor without model probes and automatically resume only eligible authorized work.
- **FR-006**: Durable transition identity/backoff MUST prevent storms, duplicate actions and hold resets.
- **FR-007**: Installed controls and qualification MUST expose actual outcomes, preserve compatibility and reject paid/unknown routes.

## Work Graph

```yaml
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
US4:
  depends_on: []
  depends_on_merged:
  - US3
  implements:
  - FR-007
```

## Boundaries and qualification

Keep unrelated work, installed configuration, frozen factory routes, legacy
histories and existing quality checks intact. Consumer wiring and new-policy
activation remain assigned to their named owning stories; no foundation package
may report a downstream feature active. Production changes are factory tasks,
not authority for the refinement session to modify live services.
