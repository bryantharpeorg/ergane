---
state: ready
depends_on_landed: []
---

# Preserve original first-run signal behavior during legacy replay

This proposes new US4 work on frozen factory-authored commit ab4b33f59573111562266e21d1551d46b46a74b9. Native and Kimi passed that candidate, but an authentic old first-run replay fails. This specification grants no execution authority; a separate explicit one-attempt approval is required.

## User Scenarios & Testing

### User Story 4 - Replay old first-run signal histories without changing commands (Priority: P1)

**Acceptance Scenarios**:

1. **Given** the authentic old first-run history with no carry-over and pause
   recorded before its first workflow task, **When** the repaired workflow
   replays it, **Then** replay completes deterministically and retains the old
   pause/resume scheduling behavior.
2. **Given** a corrected new run with carried state and ordered early operator
   signals, **When** restoration completes, **Then** those signals win in order
   without losing carried state or changing ordinary operator behavior.
3. **Given** old histories on either side of initialization, **When** replay
   runs, **Then** original immediate signal effects and original carry
   restoration behavior remain; absence of a new patch marker cannot discard
   an effect that the old first-run workflow preserved.
4. **Given** all US3 source and tests, **When** the complete gate runs, **Then**
   every original test ID, assertion, deadline, historical fixture and policy
   remains, with new cases explicitly accounted for.

## Requirements

### Functional Requirements

- **FR-001**: The repair MUST preserve immediate old handler effects for pause_roadmap,
  resume_roadmap, promote_spec, unpark_spec and rescan. Retain ordered early
  effects for versioned reapplication after carry restoration on corrected
  runs. No old-history command sequence may change.
- **FR-002**: The repair MUST add the authentic old no-carry early-pause fixture unchanged.
  Demonstrate baseline replay PASS, returned-US3 replay FAIL, then repaired
  replay PASS. Both supplied US3 fixtures must still replay.
- **FR-003**: The repair MUST add meaningful no-carry early-pause/promotion/rescan controls and
  retain all US3 controls for carry restoration and ordered intent. Assert
  history order at the real SDK seam; no arbitrary sleep proves ordering.
- **FR-004**: The repair MUST preserve all 8580 current IDs, original assertions/deadlines,
  real-server fixture contract, query/payload compatibility, source owners,
  skip policy, historical exact inverse and negative path refusal.
- **FR-005**: The repair MUST admit only the exact reviewed new paths in the composed guard;
  commit bounded verbatim replay/focused evidence. Fit the ordinary98304-byte
  output/judgment contract without trimming required review.

## Work Graph

```yaml
US4:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005]
  timeout: 3600
  persona: implementer
```
