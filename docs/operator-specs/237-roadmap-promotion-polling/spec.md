---
state: ready
depends_on_landed: []
---

# Wait through legal empty promotion-query snapshots

New US5 work on frozen factory-authored commit 12d0b43767ce62ac58f2f305915b965fe76b814b. US4 native and Kimi passed; operator qualification reproduced a race in its new promotion test. This review grants no execution authority.

## User Scenarios & Testing

### User Story 5 - Make promotion verification tolerate the first asynchronous corpus read (Priority: P1)

**Acceptance Scenarios**:

1. **Given** a real roadmap run whose first corpus read is held by a deterministic test barrier, **When** the existing promotion polling path receives an empty specs snapshot, **Then** it keeps waiting within the existing deadline, and after release verifies promotion, dispatchability and landing.
2. **Given** the ordinary no-carry early-promotion case, **When** the repaired test runs, **Then** it still proves the signal precedes the first workflow task and verifies the same final promoted and landed state.
3. **Given** the frozen US4 production repair and authentic histories, **When** verification runs, **Then** production and history bytes are unchanged, all three legacy histories replay, and all 8584 existing case IDs and policies are preserved.
4. **Given** the composed candidate, **When** its path and inverse guards and full native verification run, **Then** only the exact new documentation/planning owners are admitted, unapproved paths are refused, original assertions remain and independent judgment receives the whole bounded input.

## Requirements

### Functional Requirements

- **FR-001**: The promotion polling path MUST wait for the matching spec row before reading its promoted field. Preserve its 30-second deadline, 0.01-second polling interval, real SDK fixture and all history/final assertions.
- **FR-002**: A new committed real-SDK regression MUST hold the first corpus activity, prove an actual empty query response reaches the same polling path, prove the waiter remains pending, then release and verify promotion and landing. It MUST fail on the frozen old poll and pass on the repaired poll. Cleanup releases barriers in finally blocks; no fixed sleep or synthetic status alone proves ordering.
- **FR-003**: All factory production bytes, all three authentic history fixtures, original 8584 case IDs and policy entries MUST remain unchanged. Only the existing US4 promotion test may be refactored to share the polling/scenario helper; retain all its assertions and deadlines. Other existing test bodies remain unchanged except the exact additive composed owner/required extension.
- **FR-004**: The repair MUST preserve the historical 0662a44 inverse, all original required paths and actual negative owner refusal; add only the reviewed US5 evidence/planning owners. No gate, manifest, route, skip or deadline relaxation is permitted.
- **FR-005**: The repair MUST retain RED/GREEN, ordinary/delayed repeated controls, complete affected modules, payload compatibility and three authentic replays. Preserve full native and independent Kimi with the ordinary 98304-byte review limit; stop before delivery.

## Work Graph

```yaml
US5:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005]
  timeout: 3600
  persona: implementer
```
