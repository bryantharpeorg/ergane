---
state: deferred
---

# Feature Specification: an attempt number says what it counts

**Created**: 2026-09-15
**Refinement status**: TBD; preserved for post-0.6 refinement and not eligible
for dispatch.

## Observation

Recent operator views appeared to show stories taking six or seven build
attempts even though the configured ladder allows two ordinary attempts, one
closer promotion cycle and one debugger cycle before escalation.

The configuration had not drifted. The displayed count combined several
different things: agent launches, question continuations, ladder-consuming
ordinary attempts, promotion/debugger cycles, different stories, and distinct
immutable workflow runs.

Spec 185 exposed the sharpest case. Its launch ordinals reached six, while only
attempts 2 and 4 consumed the two ordinary judge-retry rungs. Attempts 1 and 3
paused for questions; attempt 5 was the closer and paused for another question;
attempt 6 resumed that closer cycle. The current word `attempt` makes the
ladder look unbounded even when its configured counters behave correctly.

## User Scenarios & Testing

### User Story 1 - Every counter names its accounting unit (Priority: P2)

As an operator, I can tell whether a number counts launches, verification
rungs, continuations, stories or workflows before deciding that the retry
ladder drifted.

**Independent Test**: Project the retained six-launch spec-185 shape and
multi-story/multi-run controls through every detailed and aggregate surface,
then compare each displayed value with an independently computed source set.

**Acceptance Scenarios**:

1. **Given** an agent launch, question continuation, ordinary verified attempt,
   closer/debugger cycle, story and workflow run, **When** operator state is
   rendered, **Then** each counter labels exactly which unit it counts and no
   cumulative launch ordinal is presented as the ordinary retry count.
2. **Given** spec 185's six launches with only two ordinary rung-consuming
   results, **When** detailed and aggregate views render it, **Then** both
   numbers remain visible, reconcile to immutable records, and cannot be
   mistaken for one six-attempt retry ladder.
3. **Given** multi-story and replacement-run histories such as specs 180 and
   181, **When** totals are computed, **Then** launches are not collapsed across
   story or workflow identities and historical records are never renumbered.
4. **Given** questions resumed on the same rung and promotion/debugger launches,
   **When** accounting is projected, **Then** continuations and exceptional
   cycles remain separately attributable without changing configured ladder
   consumption.
5. **Given** refinement of this deferred work, **When** an absolute total-launch
   ceiling is considered, **Then** its value, counted events, exhaustion
   behavior and compatibility contract require an explicit operator decision;
   this placeholder authorizes no ceiling.

## Functional Requirements

- **FR-001**: Every operator-visible attempt counter MUST name whether it counts
  launches, ordinary verification rungs, continuations, promotion/debugger
  cycles, stories or immutable workflow runs.
- **FR-002**: Detail and aggregate views MUST derive from the same immutable
  identities and MUST NOT label a launch ordinal as a retry-ladder count.
- **FR-003**: Existing records MUST remain immutable and MUST NOT be renumbered,
  collapsed across stories or collapsed across workflow runs.
- **FR-004**: The six-launch spec-185 history and multi-story/multi-run controls
  MUST prove the distinction.
- **FR-005**: No absolute launch ceiling is approved. A future ceiling MUST be
  separately specified with exact counted events and exhaustion semantics.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005]
```

## Boundary

This is observability and retry-policy follow-up, not a 0.6.0 prerequisite. It
does not change the current ladder, reinterpret completed workflows, authorize
redispatch, or alter any running worker, route, model, service or agent. Before
readying it, refinement must check the landed contracts from specs 095, 147,
187 and 188 and obtain the explicit ceiling decision described above.
