---
state: ready
depends_on_landed:
- 210-factory-recovery-preserves-the-original-coding-contract
- 213-bounded-interpretation-produces-evidence-without-authority
- 211-all-decision-channels-settle-the-same-guarded-hold
- 193-a-live-attempt-proves-progress-or-names-its-wait
- 209-review-candidates-and-transports-have-exact-identity
---

# Guidance grants and factual answers

## Outcome and scope

This implementation spec delivers **guidance grants and factual answers** within the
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

### User Story 1 - One extra coding attempt carries genuinely new failure guidance (Priority: P1)

As an operator, an exhausted story gets one useful further attempt when Ergane
has supplied relevant new information, rather than asking me to repeat that
obvious instruction or retrying indefinitely.

**Independent Test**: Actual ladder and assembled builder prompt through the
workflow caller with one physical launch and preserved human-reply provenance.

**Acceptance Scenarios**:

1. **Given** an exhausted ordinary ladder and new relevant guidance addressing
   its latest failure, **When** the delegated grant is evaluated, **Then** one
   typed grant supplies one actual extra coding attempt and the guidance reaches
   its real prompt with exact provenance.
2. **Given** repeated/reformatted advice, stale/wrong-target failure, invented
   facts, changed acceptance or unavailable relevance proof, **When** a grant is
   proposed, **Then** no extra attempt or synthetic operator reply is created.
3. **Given** an already-used grant, restart, new workflow id, batch resume or
   later extra context, **When** exhaustion recurs, **Then** the same approved
   work receives no second automatic coding grant.
4. **Given** an open hold, explicit stop, unknown launch or route/gate restriction,
   **When** a grant is offered/consumed, **Then** it cannot bypass the condition;
   reservation and physical-start consumption survive crash reconciliation.

### User Story 2 - Clear factual questions are answered without interrupting the human (Priority: P1)

As an operator, I am not asked to repeat facts the current spec or repository
already establishes. I still decide conflicts, product intent and extra authority.

**Independent Test**: Actual question detection, owned interpretation, guarded
question record and next assembled builder prompt; old/new workflow fixtures.

**Acceptance Scenarios**:

1. **Given** a factory question clearly answered by current scoped spec/source
   evidence, **When** the new question policy runs, **Then** the Operator agent
   supplies a cited answer automatically before a human page, with distinct
   agent provenance in the retained exchange and actual next builder prompt.
2. **Given** conflicting or stale evidence, missing facts, a new product choice
   or a request for more authority, **When** answering is assessed, **Then** no
   automatic answer invents intent or settles a human decision; the exact
   unresolved question reaches the operator through its normal guarded path.
3. **Given** duplicate requests/results, a human reply, changed authority or a
   restarted host, **When** settlement and continuation race, **Then** one current
   answer wins, no competing attempt starts and no agent text is recorded as
   a human reply, acceptance change or independent approval.
4. **Given** the same blocked factual question recurs after its clear answer
   demonstrably reached the resumed agent, **When** evidence is unchanged,
   **Then** it does not mint repeated free question retries or interpretation
   turns; the qualified loop follows existing bounded recovery and eventual
   affected-work hold with preserved cause history.
5. **Given** old question histories, unrelated eligible work, an open independent
   hold or an exhausted coding ladder, **When** the new path operates,
   **Then** old semantics replay unchanged, only affected new-policy work waits,
   every hold/route/fence remains enforced and a factual answer alone cannot
   replenish coding credit or bypass required gates and review.

## Functional Requirements

- **FR-001**: Guidance-qualified extra coding work MUST be one distinct provenance-bound grant under D32.
- **FR-002**: Clear factual questions MUST receive current cited automatic answers with agent provenance, reserved human choices and bounded recurrence handling.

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
