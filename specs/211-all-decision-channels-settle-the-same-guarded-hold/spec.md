---
state: ready
depends_on_landed:
- 203-batch-controls-use-one-service-in-cli-and-lan
- 208-recovery-policy-and-shared-holds-preserve-authority
---

# Guarded decisions across channels

## Outcome and scope

This implementation spec delivers **guarded decisions across channels** within the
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

### User Story 1 - Telegram, CLI and LAN show one actionable question and its outcome (Priority: P1)

As an operator, I receive a useful brief and can answer the exact decision once,
then see what actually happened.

**Independent Test**: Actual notification/callback bridge and CLI/LAN action
service with fake transports, delivery retries and competing replies.

**Acceptance Scenarios**:

1. **Given** a new material decision, **When** it is delivered, **Then** the
   brief names affected work, evidence, attempted remedies/counts, preserved
   state, offered choices and why human input is needed.
2. **Given** unchanged waiting, failed delivery or material changed urgency,
   **When** notifications are considered, **Then** unchanged state stays quiet,
   bounded delivery retries keep the same decision identity and real changes
   update its history rather than create duplicate permission.
3. **Given** a valid exact reply, **When** the owning consumer executes,
   **Then** receipt, actual outcome or unresolved effect is reported on that
   same decision history; delivery acknowledgement is not action completion.
4. **Given** forged/expired/stale/unoffered or cross-target callback data,
   **When** it arrives from any surface, **Then** authentication, generation
   and offered-choice checks refuse it without effect or secret disclosure.

## Functional Requirements

- **FR-001**: Decision delivery/reply/outcome MUST share identity and authority across Telegram, CLI and LAN with quiet unchanged state.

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
